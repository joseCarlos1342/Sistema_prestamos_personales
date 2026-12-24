//! Portal PWA aislado para clientes (`/p/{token}`), gestión de identidad por
//! celular WhatsApp y bandeja de solicitudes de crédito con aviso push al admin.
//!
//! Seguridad por diseño:
//! - Las sesiones del portal viven en `portal_sessions` y usan su propia cookie
//!   (`__Host-portal` / `portal_session`), nunca `active_sessions` ni la cookie
//!   del administrador: un cliente jamás puede acceder a rutas administrativas.
//! - Ningún dato privado del negocio (`alias`, `observaciones`, `observaciones_cliente`,
//!   otros clientes) se expone al portal.
//! - La verificación de dispositivo exige los últimos 4 dígitos del celular
//!   registrado o el PIN personalizado de 4 dígitos, con rate limiting por IP
//!   real (`TRUSTED_PROXIES`).

use std::net::SocketAddr;

use axum::Extension;
use axum::extract::{ConnectInfo, Form, Path, Query, State};
use axum::http::header::{CONTENT_TYPE, HOST, SET_COOKIE, USER_AGENT};
use axum::http::{HeaderMap, HeaderValue, StatusCode};
use axum::response::{Html, IntoResponse, Redirect, Response};
use base64::Engine as _;
use chrono::{NaiveDate, NaiveDateTime};
use loan_app::client_service::ClientService;
use loan_app::format::format_amount;
use loan_app::loan_service::{CreateLoanInput, LoanService};
use loan_app::risk_service::RiskService;
use loan_domain::entities::LoanStatus;
use loan_storage::loan_repo::{LoanFilter, LoanOrder};
use loan_storage::log_repo::LogRepository;
use loan_storage::payment_repo::PaymentRepository;
use loan_storage::portal_repo::{ClientIdentity, NewLoanRequest, PortalRepository};
use loan_storage::user_repo::UserRepository;
use rand::RngCore;
use rust_decimal::Decimal;
use serde::Deserialize;
use serde_json::json;

use crate::auth::{CurrentUser, generate_token, hash_token};
use crate::config::WebConfig;
use crate::error::WebError;
use crate::routes::loan_pages::{encode_path_segment, encode_query_public, installment_schedule};
use crate::state::{AppState, with_db};
use crate::templates::render;

const PORTAL_COOKIE: &str = "portal_session";
const HOST_PORTAL_COOKIE: &str = "__Host-portal";
const PORTAL_SESSION_DAYS: i64 = 30;
const PORTAL_VERIFY_ENDPOINT: &str = "portal_verify";
const PORTAL_VERIFY_GLOBAL_ENDPOINT: &str = "portal_verify_global";
const PORTAL_GLOBAL_MAX_ATTEMPTS: i64 = 15;
const PORTAL_GLOBAL_WINDOW_SECS: f64 = 3600.0;
const PORTAL_PIN_CHANGE_ENDPOINT: &str = "portal_pin_change";

fn portal_cookie_name(config: &WebConfig) -> &'static str {
    if config.cookie_secure {
        HOST_PORTAL_COOKIE
    } else {
        PORTAL_COOKIE
    }
}

fn portal_cookie_header(config: &WebConfig, token: &str) -> String {
    let name = portal_cookie_name(config);
    let max_age = PORTAL_SESSION_DAYS * 86_400;
    let mut header = format!("{name}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}");
    if config.cookie_secure {
        header.push_str("; Secure");
    }
    header
}

fn clear_portal_cookie_header(config: &WebConfig) -> String {
    let name = portal_cookie_name(config);
    let mut header = format!("{name}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0");
    if config.cookie_secure {
        header.push_str("; Secure");
    }
    header
}

fn generate_portal_token() -> String {
    let mut bytes = [0u8; 24];
    rand::rng().fill_bytes(&mut bytes);
    base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(bytes)
}

fn ct_eq(a: &str, b: &str) -> bool {
    if a.len() != b.len() {
        return false;
    }
    a.bytes()
        .zip(b.bytes())
        .fold(0u8, |acc, (x, y)| acc | (x ^ y))
        == 0
}

fn client_back(name: &str, ok: bool, message: &str) -> Response {
    let key = if ok { "ok" } else { "error" };
    Redirect::to(&format!(
        "/clientes/{}?{key}={}",
        encode_path_segment(name),
        encode_query_public(message)
    ))
    .into_response()
}

pub(crate) fn portal_back(token: &str, ok: bool, message: &str) -> Response {
    portal_back_tab(token, None, ok, message)
}

pub(crate) fn portal_back_tab(token: &str, tab: Option<&str>, ok: bool, message: &str) -> Response {
    let key = if ok { "ok" } else { "error" };
    let tab_param = tab.map(|t| format!("tab={t}&")).unwrap_or_default();
    Redirect::to(&format!(
        "/p/{}?{tab_param}{key}={}",
        encode_path_segment(token),
        encode_query_public(message)
    ))
    .into_response()
}

fn requests_back(ok: bool, message: &str) -> Response {
    let key = if ok { "ok" } else { "error" };
    Redirect::to(&format!(
        "/solicitudes?{key}={}",
        encode_query_public(message)
    ))
    .into_response()
}

/// Construye el origen público (`https://host`) para enlaces compartibles.
pub(crate) fn public_origin(config: &WebConfig, headers: &HeaderMap) -> String {
    if let Some(ref origin) = config.webauthn_origin {
        return origin.trim_end_matches('/').to_string();
    }
    if let Some(host) = headers.get(HOST).and_then(|v| v.to_str().ok()) {
        let scheme = if config.cookie_secure {
            "https"
        } else {
            "http"
        };
        return format!("{scheme}://{host}");
    }
    String::new()
}

/// Mensajes de retorno para el portal y bandeja de solicitudes.
#[derive(Debug, Default, Deserialize)]
pub struct FlashQuery {
    pub ok: Option<String>,
    pub error: Option<String>,
    pub estado: Option<String>,
    pub tab: Option<String>,
}

/// Formulario de identidad del cliente (celular WhatsApp + alias privado).
#[derive(Debug, Deserialize)]
pub struct IdentityForm {
    #[serde(default)]
    pub telefono: String,
    #[serde(default)]
    pub alias: String,
}

/// Formulario de verificación en el portal PWA (4 dígitos).
#[derive(Debug, Deserialize)]
pub struct PortalVerifyForm {
    pub codigo: String,
}

/// Formulario de solicitud de préstamo desde la PWA del cliente.
#[derive(Debug, Deserialize)]
pub struct PortalLoanRequestForm {
    pub monto: String,
    pub cuotas: String,
    #[serde(default)]
    pub frecuencia: Option<String>,
    #[serde(default)]
    pub motivo: String,
}

/// Formulario de cambio de PIN en la PWA del cliente.
#[derive(Debug, Deserialize)]
pub struct PortalPinForm {
    #[serde(default)]
    pub codigo_actual: String,
    pub pin: String,
    pub confirmar_pin: String,
}

/// Formulario del admin para aprobar una solicitud y crear el préstamo.
#[derive(Debug, Deserialize)]
pub struct ApproveRequestForm {
    pub monto: String,
    pub interes: String,
    pub cuotas: String,
    #[serde(default)]
    pub frecuencia: Option<String>,
    pub fecha: String,
    #[serde(default)]
    pub notas_admin: String,
}

/// Formulario del admin para rechazar una solicitud.
#[derive(Debug, Deserialize)]
pub struct RejectRequestForm {
    #[serde(default)]
    pub notas_admin: String,
}

// =========================================================================
// Gestión de identidad y portal desde el panel administrativo
// =========================================================================

/// POST /clientes/{name}/identidad
pub async fn update_identity(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
    Form(form): Form<IdentityForm>,
) -> Result<Response, WebError> {
    let name_for_db = name.clone();
    let result = with_db(&state, move |db| {
        let conn = db.connection();
        let Some(client) = ClientService::get_by_name(conn, &name_for_db)? else {
            return Err(WebError::NotFound);
        };
        PortalRepository::new(conn).update_identity(
            client.id,
            Some(&form.telefono),
            &form.alias,
        )?;
        let _ = LogRepository::new(conn).append(
            "CLIENTE_IDENTIDAD",
            &format!(
                "Identidad/contacto actualizado para {} (#{})",
                client.name, client.id
            ),
            None,
        );
        Ok(())
    })
    .await;
    match result {
        Ok(()) => Ok(client_back(&name, true, "Celular y alias actualizados")),
        Err(WebError::NotFound) => Err(WebError::NotFound),
        Err(error) => Ok(client_back(&name, false, &error.user_message())),
    }
}

/// POST /clientes/{name}/portal/activar
pub async fn enable_portal(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Response, WebError> {
    let candidate = generate_portal_token();
    let name_for_db = name.clone();
    let result = with_db(&state, move |db| {
        let conn = db.connection();
        let Some(client) = ClientService::get_by_name(conn, &name_for_db)? else {
            return Err(WebError::NotFound);
        };
        let repo = PortalRepository::new(conn);
        let identity = repo.identity(client.id)?.ok_or(WebError::NotFound)?;
        if identity.phone_last4().is_none() && !identity.has_custom_pin {
            return Err(loan_app::AppError::Business(
                "Registra primero el celular WhatsApp del cliente para activar su portal PWA."
                    .into(),
            )
            .into());
        }
        repo.enable_portal(client.id, &candidate)?;
        let _ = LogRepository::new(conn).append(
            "PORTAL_ACTIVADO",
            &format!("Portal PWA activado para {} (#{})", client.name, client.id),
            None,
        );
        Ok(())
    })
    .await;
    match result {
        Ok(()) => Ok(client_back(
            &name,
            true,
            "Portal PWA activado para el cliente",
        )),
        Err(WebError::NotFound) => Err(WebError::NotFound),
        Err(error) => Ok(client_back(&name, false, &error.user_message())),
    }
}

/// POST /clientes/{name}/portal/rotar
pub async fn rotate_portal(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Response, WebError> {
    let new_token = generate_portal_token();
    let name_for_db = name.clone();
    with_db(&state, move |db| {
        let conn = db.connection();
        let Some(client) = ClientService::get_by_name(conn, &name_for_db)? else {
            return Err(WebError::NotFound);
        };
        PortalRepository::new(conn).rotate_token(client.id, &new_token)?;
        let _ = LogRepository::new(conn).append(
            "PORTAL_ROTADO",
            &format!(
                "Enlace del portal PWA rotado y sesiones cerradas para {} (#{})",
                client.name, client.id
            ),
            None,
        );
        Ok(())
    })
    .await?;
    Ok(client_back(
        &name,
        true,
        "Nuevo enlace generado; el enlace anterior dejó de funcionar",
    ))
}

/// POST /clientes/{name}/portal/desactivar
pub async fn disable_portal(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Response, WebError> {
    let name_for_db = name.clone();
    with_db(&state, move |db| {
        let conn = db.connection();
        let Some(client) = ClientService::get_by_name(conn, &name_for_db)? else {
            return Err(WebError::NotFound);
        };
        PortalRepository::new(conn).disable_portal(client.id)?;
        let _ = LogRepository::new(conn).append(
            "PORTAL_DESACTIVADO",
            &format!(
                "Portal PWA desactivado para {} (#{})",
                client.name, client.id
            ),
            None,
        );
        Ok(())
    })
    .await?;
    Ok(client_back(&name, true, "Portal PWA desactivado"))
}

/// POST /clientes/{name}/portal/reset-pin
pub async fn reset_portal_pin(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Response, WebError> {
    let name_for_db = name.clone();
    with_db(&state, move |db| {
        let conn = db.connection();
        let Some(client) = ClientService::get_by_name(conn, &name_for_db)? else {
            return Err(WebError::NotFound);
        };
        PortalRepository::new(conn).set_pin_hash(client.id, None)?;
        let _ = LogRepository::new(conn).append(
            "PORTAL_PIN_RESET",
            &format!(
                "PIN personalizado del portal restablecido para {} (#{})",
                client.name, client.id
            ),
            None,
        );
        Ok(())
    })
    .await?;
    Ok(client_back(
        &name,
        true,
        "PIN restablecido (el cliente volverá a ingresar con los últimos 4 dígitos de su celular)",
    ))
}

// =========================================================================
// Portal PWA aislado del cliente (`/p/{token}`)
// =========================================================================

pub(crate) async fn load_portal_context(
    state: &AppState,
    token: &str,
    headers: &HeaderMap,
    now: NaiveDateTime,
) -> Result<(ClientIdentity, Option<String>, bool), WebError> {
    let cookie_val = crate::middleware::cookie_value(headers, portal_cookie_name(&state.config));
    let token_owned = token.to_string();
    with_db(state, move |db| {
        let repo = PortalRepository::new(db.connection());
        let Some((identity, pin_hash)) = repo.active_by_token(&token_owned)? else {
            return Err(WebError::NotFound);
        };
        let verified = match cookie_val {
            Some(raw) => repo.is_session_valid(identity.client_id, &hash_token(&raw), now)?,
            None => false,
        };
        Ok((identity, pin_hash, verified))
    })
    .await
}

/// GET /p/{token}/manifest.webmanifest
pub async fn manifest(
    State(state): State<AppState>,
    Path(token): Path<String>,
) -> Result<Response, WebError> {
    let token_for_db = token.clone();
    let found = with_db(&state, move |db| {
        Ok(PortalRepository::new(db.connection())
            .active_by_token(&token_for_db)?
            .is_some())
    })
    .await?;
    if !found {
        return Err(WebError::NotFound);
    }
    let body = json!({
        "name": "Mi Crédito",
        "short_name": "Mi Crédito",
        "description": "Consulta tus créditos activos, cuotas, puntaje y cupo disponible.",
        "lang": "es",
        "start_url": format!("/p/{token}"),
        "scope": "/p/",
        "display": "standalone",
        "background_color": "#0b1220",
        "theme_color": "#0f172a",
        "icons": [
            { "src": "/static/icons/icon-192x192.png", "sizes": "192x192", "type": "image/png", "purpose": "any" },
            { "src": "/static/icons/icon-512x512.png", "sizes": "512x512", "type": "image/png", "purpose": "any" },
            { "src": "/static/icons/icon-maskable-512x512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
        ]
    });
    Ok((
        StatusCode::OK,
        [(CONTENT_TYPE, "application/manifest+json; charset=utf-8")],
        body.to_string(),
    )
        .into_response())
}

/// GET /p/{token}
pub async fn portal_home(
    State(state): State<AppState>,
    Path(token): Path<String>,
    headers: HeaderMap,
    Query(query): Query<FlashQuery>,
) -> Result<Html<String>, WebError> {
    let now = state.now();
    let today = state.today();
    let (identity, _pin_hash, verified) =
        load_portal_context(&state, &token, &headers, now).await?;

    let first_name = identity
        .client_name
        .split_whitespace()
        .next()
        .unwrap_or(&identity.client_name)
        .to_string();

    if !verified {
        return render(
            &state.templates,
            "portal/verify.html",
            json!({
                "token": token,
                "first_name": first_name,
                "has_custom_pin": identity.has_custom_pin,
                "ok": query.ok,
                "error": query.error,
            }),
        );
    }

    let client_id = identity.client_id;
    let client_name = identity.client_name.clone();
    let data = with_db(&state, move |db| {
        let conn = db.connection();
        let _ = PortalRepository::new(conn).touch_access(client_id, now);
        let analysis = RiskService::analyze_client(conn, &client_name, today)?;
        let active_loans = LoanService::list_with_balances(
            conn,
            &LoanFilter {
                client: Some(client_name.clone()),
                status: Some(LoanStatus::Active),
                limit: 100,
                order: LoanOrder::RecentFirst,
                ..Default::default()
            },
            today,
        )?;
        let payment_repo = PaymentRepository::new(conn);
        let mut loan_cards = Vec::with_capacity(active_loans.len());
        let mut total_pending_sum = Decimal::ZERO;
        let mut total_paid_active_sum = Decimal::ZERO;
        let mut next_due_date: Option<NaiveDate> = None;

        for item in active_loans {
            let payments = payment_repo.list_by_loan(item.loan.id)?;
            let schedule = installment_schedule(&item.loan, item.balance.total(), &payments);
            let paid_on_loan: Decimal = payments
                .iter()
                .filter(|p| {
                    matches!(
                        p.kind,
                        loan_domain::entities::PaymentKind::Capital
                            | loan_domain::entities::PaymentKind::Interest
                            | loan_domain::entities::PaymentKind::Total
                            | loan_domain::entities::PaymentKind::CapitalInterest
                            | loan_domain::entities::PaymentKind::Mixed
                    )
                })
                .map(|p| p.amount.value())
                .sum();
            total_paid_active_sum += paid_on_loan;
            total_pending_sum += item.balance.total().value();
            if let Some(due) = item.loan.due_date {
                next_due_date = Some(match next_due_date {
                    Some(prev) => prev.min(due),
                    None => due,
                });
            }
            // Historial de abonos sanitizado: NUNCA se exponen notas privadas.
            let history: Vec<_> = payments
                .iter()
                .filter(|p| {
                    matches!(
                        p.kind,
                        loan_domain::entities::PaymentKind::Capital
                            | loan_domain::entities::PaymentKind::Interest
                            | loan_domain::entities::PaymentKind::Total
                            | loan_domain::entities::PaymentKind::CapitalInterest
                            | loan_domain::entities::PaymentKind::Mixed
                    )
                })
                .map(|p| {
                    json!({
                        "date": p.date.to_string(),
                        "amount": p.amount.to_string(),
                        "capital": p.capital.to_string(),
                        "interest": (p.interest + p.late_interest).to_string(),
                    })
                })
                .collect();

            loan_cards.push(json!({
                "id": item.loan.id,
                "principal": item.loan.principal.to_string(),
                "rate_percent": (item.loan.monthly_rate.value() * Decimal::ONE_HUNDRED).to_string(),
                "start_date": item.loan.start_date.to_string(),
                "frequency": item.loan.frequency.as_db(),
                "installments": item.loan.installments,
                "due_date": item.loan.due_date.map(|d| d.to_string()),
                "capital_pending": item.balance.capital_pending.to_string(),
                "interest_pending": item.balance.current_interest.to_string(),
                "late_interest": item.balance.late_interest.to_string(),
                "late_positive": item.balance.late_interest.is_positive(),
                "days_overdue": item.balance.days_overdue,
                "total_pending": item.balance.total().to_string(),
                "paid_total": loan_domain::money::Money::new(paid_on_loan).to_string(),
                "schedule": schedule,
                "payments": history,
            }));
        }

        let portal_repo = PortalRepository::new(conn);
        let has_pending = portal_repo.has_pending_request(client_id)?;
        let requests = portal_repo.list_requests_by_client(client_id, 10)?;
        let proofs =
            loan_storage::proof_repo::ProofRepository::new(conn).list_for_client(client_id, 10)?;
        Ok((
            analysis,
            loan_cards,
            total_pending_sum,
            total_paid_active_sum,
            next_due_date,
            has_pending,
            requests,
            proofs,
        ))
    })
    .await?;

    let (
        analysis,
        loan_cards,
        total_pending_sum,
        total_paid_active_sum,
        next_due_date,
        has_pending,
        requests,
        proofs,
    ) = data;

    let (limit_json, breakdown_json) = match analysis {
        Some(value) => (
            Some(json!({
                "suggested": value.limit.suggested,
                "eligible": value.limit.eligible,
                "block_reason": value.limit.block_reason,
                "justification": value.limit.justification,
                "tips": value.limit.tips,
            })),
            Some(json!({
                "score": value.breakdown.score,
                "band": value.breakdown.band.label(),
                "factors": value.breakdown.factors,
                "penalties": value.breakdown.penalties,
                "total_penalty": value.breakdown.total_penalty,
            })),
        ),
        None => (None, None),
    };

    let requests_json: Vec<_> = requests
        .iter()
        .map(|req| {
            json!({
                "id": req.id,
                "amount": req.amount,
                "installments": req.installments,
                "frequency": req.frequency,
                "status": req.status,
                "admin_notes": req.admin_notes,
                "created_at": req.created_at,
            })
        })
        .collect();

    let proofs_json: Vec<_> = proofs
        .iter()
        .map(|p| {
            json!({
                "id": p.id,
                "loan_id": p.loan_id,
                "amount": p.declared_amount.to_string(),
                "date": p.declared_date.to_string(),
                "channel": p.channel,
                "status": p.status,
                "admin_notes": p.admin_notes,
                "created_at": p.created_at,
            })
        })
        .collect();

    let active_tab = match query.tab.as_deref() {
        Some("creditos") => "creditos",
        Some("cupo") => "cupo",
        Some("cuenta") => "cuenta",
        _ => "inicio",
    };

    let initials = {
        let words: Vec<&str> = identity.client_name.split_whitespace().collect();
        let first = words.first().and_then(|w| w.chars().next()).unwrap_or('C');
        let second = words
            .last()
            .filter(|_| words.len() > 1)
            .and_then(|w| w.chars().next());
        match second {
            Some(ch) => format!("{}{}", first.to_uppercase(), ch.to_uppercase()),
            None => first.to_uppercase().to_string(),
        }
    };

    let max_overdue_days = loan_cards
        .iter()
        .filter_map(|card| card["days_overdue"].as_i64())
        .max()
        .unwrap_or(0);

    let pending_proofs_count = proofs.iter().filter(|p| p.status == "pendiente").count();

    render(
        &state.templates,
        "portal/dashboard.html",
        json!({
            "token": token,
            "today": today.to_string(),
            "active_tab": active_tab,
            "client_name": identity.client_name,
            "first_name": first_name,
            "initials": initials,
            "has_custom_pin": identity.has_custom_pin,
            "loans": loan_cards,
            "max_overdue_days": max_overdue_days,
            "pending_proofs_count": pending_proofs_count,
            "total_pending": loan_domain::money::Money::new(total_pending_sum).to_string(),
            "total_paid_active": loan_domain::money::Money::new(total_paid_active_sum).to_string(),
            "next_due_date": next_due_date.map(|d| d.to_string()),
            "credit_limit": limit_json,
            "score_breakdown": breakdown_json,
            "has_pending_request": has_pending,
            "requests": requests_json,
            "proofs": proofs_json,
            "onesignal_app_id": state.config.onesignal_app_id,
            "portal_push_alias": format!("cliente:{}", identity.client_id),
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// POST /p/{token}/verificar
pub async fn portal_verify(
    State(state): State<AppState>,
    Path(token): Path<String>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<PortalVerifyForm>,
) -> Result<Response, WebError> {
    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let user_agent: String = headers
        .get(USER_AGENT)
        .and_then(|v| v.to_str().ok())
        .unwrap_or_default()
        .chars()
        .take(300)
        .collect();
    let code = form.codigo.trim().to_string();
    let token_for_db = token.clone();
    let config = state.config.clone();

    let loaded = with_db(&state, {
        let ip = ip.clone();
        move |db| {
            let conn = db.connection();
            let repo = PortalRepository::new(conn);
            let Some((identity, pin_hash)) = repo.active_by_token(&token_for_db)? else {
                return Err(WebError::NotFound);
            };
            let rate_key = format!("{ip}|portal:{}", identity.client_id);
            let global_key = format!("portal_global:{}", identity.client_id);
            let now_epoch = now.and_utc().timestamp() as f64;
            let since_epoch = now_epoch - (config.login_window_minutes.max(1) as f64) * 60.0;
            let user_repo = UserRepository::new(conn);
            let attempts = user_repo.record_rate_event(
                &rate_key,
                PORTAL_VERIFY_ENDPOINT,
                now_epoch,
                since_epoch,
            )?;
            let global_attempts = user_repo.record_rate_event(
                &global_key,
                PORTAL_VERIFY_GLOBAL_ENDPOINT,
                now_epoch,
                now_epoch - PORTAL_GLOBAL_WINDOW_SECS,
            )?;
            let allowed = attempts <= config.login_max_attempts
                && global_attempts <= PORTAL_GLOBAL_MAX_ATTEMPTS;
            Ok((identity, pin_hash, allowed, rate_key, global_key))
        }
    })
    .await?;

    let (identity, pin_hash, allowed, rate_key, global_key) = loaded;
    if !allowed {
        return Ok(portal_back(
            &token,
            false,
            "Demasiados intentos. Espera unos minutos antes de reintentar.",
        ));
    }

    let valid = if let Some(stored_hash) = pin_hash.filter(|v| !v.is_empty()) {
        let candidate = code.clone();
        tokio::task::spawn_blocking(move || {
            crate::password::verify_password(&candidate, &stored_hash)
        })
        .await
        .unwrap_or(false)
    } else if let Some(last4) = identity.phone_last4() {
        ct_eq(&code, last4)
    } else {
        false
    };

    if !valid {
        let client_id = identity.client_id;
        with_db(&state, move |db| {
            crate::audit::record(
                db.connection(),
                crate::audit::actions::PORTAL_VERIFY_FAILED,
                None,
                &ip,
                &user_agent,
                false,
                &format!("código incorrecto en portal del cliente #{client_id}"),
                now,
            );
            Ok(())
        })
        .await?;
        return Ok(portal_back(
            &token,
            false,
            "El código de 4 dígitos no coincide. Verifica e inténtalo de nuevo.",
        ));
    }

    let session_token = generate_token();
    let token_hash = hash_token(&session_token);
    let expires_at = now + chrono::Duration::days(PORTAL_SESSION_DAYS);
    let client_id = identity.client_id;
    with_db(&state, move |db| {
        let conn = db.connection();
        PortalRepository::new(conn).create_session(
            client_id,
            &token_hash,
            &ip,
            &user_agent,
            now,
            expires_at,
        )?;
        let _ = PortalRepository::new(conn).touch_access(client_id, now);
        let user_repo = UserRepository::new(conn);
        let _ = user_repo.clear_rate_events(&rate_key, PORTAL_VERIFY_ENDPOINT);
        let _ = user_repo.clear_rate_events(&global_key, PORTAL_VERIFY_GLOBAL_ENDPOINT);
        crate::audit::record(
            conn,
            crate::audit::actions::PORTAL_VERIFY_SUCCESS,
            None,
            &ip,
            &user_agent,
            true,
            &format!("acceso verificado al portal del cliente #{client_id}"),
            now,
        );
        Ok(())
    })
    .await?;

    let mut response = Redirect::to(&format!("/p/{}", encode_path_segment(&token))).into_response();
    if let Ok(value) = HeaderValue::from_str(&portal_cookie_header(&state.config, &session_token)) {
        response.headers_mut().append(SET_COOKIE, value);
    }
    Ok(response)
}

/// POST /p/{token}/solicitar
pub async fn portal_request_loan(
    State(state): State<AppState>,
    Path(token): Path<String>,
    headers: HeaderMap,
    Form(form): Form<PortalLoanRequestForm>,
) -> Result<Response, WebError> {
    let now = state.now();
    let today = state.today();
    let (identity, _pin_hash, verified) =
        load_portal_context(&state, &token, &headers, now).await?;
    if !verified {
        return Ok(portal_back(&token, false, "Verifica tu acceso primero."));
    }

    let amount: f64 = match form.monto.trim().replace(',', ".").parse::<f64>() {
        Ok(v) if v.is_finite() && v > 0.0 => v.round(),
        _ => return Ok(portal_back(&token, false, "Ingresa un monto válido.")),
    };
    let installments: i64 = match form.cuotas.trim().parse::<i64>() {
        Ok(v) if (1..=24).contains(&v) => v,
        _ => {
            return Ok(portal_back(
                &token,
                false,
                "Las cuotas deben estar entre 1 y 24.",
            ));
        }
    };
    let frequency = match form
        .frecuencia
        .as_deref()
        .unwrap_or("mensual")
        .trim()
        .to_lowercase()
        .as_str()
    {
        "quincenal" => "quincenal".to_string(),
        "semanal" => "semanal".to_string(),
        _ => "mensual".to_string(),
    };
    let reason: String = form.motivo.trim().chars().take(200).collect();

    let client_id = identity.client_id;
    let client_name = identity.client_name.clone();
    let created = with_db(&state, move |db| {
        let conn = db.connection();
        let portal_repo = PortalRepository::new(conn);
        if portal_repo.has_pending_request(client_id)? {
            return Err(loan_app::AppError::Business(
                "Ya tienes una solicitud pendiente de revisión.".into(),
            )
            .into());
        }
        let Some(analysis) = RiskService::analyze_client(conn, &client_name, today)? else {
            return Err(WebError::NotFound);
        };
        if !analysis.limit.eligible || analysis.limit.suggested <= 0.0 {
            return Err(loan_app::AppError::Business(
                analysis
                    .limit
                    .block_reason
                    .unwrap_or_else(|| "Actualmente no tienes cupo disponible.".into()),
            )
            .into());
        }
        if amount < analysis.policy.min_suggested_amount {
            return Err(loan_app::AppError::Business(format!(
                "El monto mínimo de solicitud es ${:.0}.",
                analysis.policy.min_suggested_amount
            ))
            .into());
        }
        if amount > analysis.limit.suggested {
            return Err(loan_app::AppError::Business(format!(
                "El monto solicitado supera tu cupo disponible de ${:.0}.",
                analysis.limit.suggested
            ))
            .into());
        }
        let req_id = portal_repo.create_request(&NewLoanRequest {
            client_id,
            amount,
            installments,
            frequency: frequency.clone(),
            reason: reason.clone(),
            score_at_request: analysis.breakdown.score,
            limit_at_request: analysis.limit.suggested,
            created_at: now,
        })?;
        let _ = LogRepository::new(conn).append(
            "SOLICITUD_CREDITO",
            &format!(
                "Solicitud #{req_id} de {client_name} por ${} en {installments} cuota(s) ({frequency})",
                format_amount(Decimal::from(amount as i64))
            ),
            None,
        );
        Ok((req_id, client_name, amount, installments, frequency))
    })
    .await;

    let (req_id, client_name, amount, installments, frequency) = match created {
        Ok(val) => val,
        Err(WebError::NotFound) => return Err(WebError::NotFound),
        Err(error) => return Ok(portal_back(&token, false, &error.user_message())),
    };

    // Notificación push inmediata al administrador vía OneSignal (aislada de clientes).
    let origin = public_origin(&state.config, &headers);
    let target_url = if origin.is_empty() {
        "/solicitudes".to_string()
    } else {
        format!("{origin}/solicitudes")
    };
    let amount_fmt = format_amount(Decimal::from(amount as i64));
    crate::vision::spawn_admin_push(
        state.config.onesignal_app_id.clone(),
        state.config.onesignal_rest_api_key.clone(),
        "Nueva solicitud de préstamo".to_string(),
        format!(
            "{client_name} solicitó ${amount_fmt} en {installments} cuota(s) ({frequency}) · #{req_id}"
        ),
        target_url,
    );

    Ok(portal_back_tab(
        &token,
        Some("cupo"),
        true,
        "¡Solicitud enviada! Te avisaremos en cuanto sea revisada.",
    ))
}

/// POST /p/{token}/pin
pub async fn portal_set_pin(
    State(state): State<AppState>,
    Path(token): Path<String>,
    headers: HeaderMap,
    Form(form): Form<PortalPinForm>,
) -> Result<Response, WebError> {
    let now = state.now();
    let (identity, pin_hash, verified) = load_portal_context(&state, &token, &headers, now).await?;
    if !verified {
        return Ok(portal_back(&token, false, "Verifica tu acceso primero."));
    }
    let current_code = form.codigo_actual.trim().to_string();
    if current_code.len() != 4 || !current_code.chars().all(|c| c.is_ascii_digit()) {
        return Ok(portal_back_tab(
            &token,
            Some("cuenta"),
            false,
            "Ingresa tu código actual de 4 dígitos para confirmar el cambio.",
        ));
    }
    let pin = form.pin.trim().to_string();
    if pin.len() != 4 || !pin.chars().all(|c| c.is_ascii_digit()) {
        return Ok(portal_back_tab(
            &token,
            Some("cuenta"),
            false,
            "El PIN debe tener exactamente 4 dígitos numéricos.",
        ));
    }
    if pin != form.confirmar_pin.trim() {
        return Ok(portal_back_tab(
            &token,
            Some("cuenta"),
            false,
            "Los dos PIN no coinciden.",
        ));
    }

    let client_id = identity.client_id;
    let rate_key = format!("portal_pin:{client_id}");
    let max_attempts = state.config.login_max_attempts;
    let window_secs = (state.config.login_window_minutes.max(1) as f64) * 60.0;
    let allowed = with_db(&state, {
        let rate_key = rate_key.clone();
        move |db| {
            let now_epoch = now.and_utc().timestamp() as f64;
            let attempts = UserRepository::new(db.connection()).record_rate_event(
                &rate_key,
                PORTAL_PIN_CHANGE_ENDPOINT,
                now_epoch,
                now_epoch - window_secs,
            )?;
            Ok(attempts <= max_attempts)
        }
    })
    .await?;
    if !allowed {
        return Ok(portal_back_tab(
            &token,
            Some("cuenta"),
            false,
            "Demasiados intentos de cambio de PIN. Espera unos minutos.",
        ));
    }

    let current_valid = if let Some(stored_hash) = pin_hash.filter(|v| !v.is_empty()) {
        let candidate = current_code.clone();
        tokio::task::spawn_blocking(move || {
            crate::password::verify_password(&candidate, &stored_hash)
        })
        .await
        .unwrap_or(false)
    } else if let Some(last4) = identity.phone_last4() {
        ct_eq(&current_code, last4)
    } else {
        false
    };
    if !current_valid {
        return Ok(portal_back_tab(
            &token,
            Some("cuenta"),
            false,
            "El código actual no coincide. Verifica e inténtalo de nuevo.",
        ));
    }

    let pin_cost = state.config.bcrypt_cost.clamp(4, 10);
    let hashed =
        tokio::task::spawn_blocking(move || crate::password::hash_password(&pin, pin_cost))
            .await
            .map_err(|e| WebError::Internal(format!("bcrypt pin join: {e}")))?
            .map_err(|e| WebError::Internal(format!("bcrypt pin: {e}")))?;
    let current_session_hash =
        crate::middleware::cookie_value(&headers, portal_cookie_name(&state.config))
            .map(|raw| hash_token(&raw));
    with_db(&state, move |db| {
        let conn = db.connection();
        let repo = PortalRepository::new(conn);
        repo.set_pin_hash(client_id, Some(&hashed))?;
        if let Some(ref keep_hash) = current_session_hash {
            let _ = repo.revoke_other_sessions(client_id, keep_hash);
        }
        let _ = UserRepository::new(conn).clear_rate_events(&rate_key, PORTAL_PIN_CHANGE_ENDPOINT);
        Ok(())
    })
    .await?;
    Ok(portal_back_tab(
        &token,
        Some("cuenta"),
        true,
        "PIN de 4 dígitos guardado. Se cerraron otras sesiones por seguridad.",
    ))
}

/// POST /p/{token}/salir
pub async fn portal_logout(
    State(state): State<AppState>,
    Path(token): Path<String>,
    headers: HeaderMap,
) -> Result<Response, WebError> {
    if let Some(raw) = crate::middleware::cookie_value(&headers, portal_cookie_name(&state.config))
    {
        let hashed = hash_token(&raw);
        let _ = with_db(&state, move |db| {
            PortalRepository::new(db.connection()).revoke_session(&hashed)?;
            Ok(())
        })
        .await;
    }
    let mut response = portal_back(&token, true, "Sesión cerrada en este dispositivo.");
    if let Ok(value) = HeaderValue::from_str(&clear_portal_cookie_header(&state.config)) {
        response.headers_mut().append(SET_COOKIE, value);
    }
    Ok(response)
}

// =========================================================================
// Bandeja administrativa de solicitudes de crédito (`/solicitudes`)
// =========================================================================

/// GET /solicitudes
pub async fn requests_list(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<FlashQuery>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let status_filter = query
        .estado
        .as_deref()
        .map(str::trim)
        .filter(|s| matches!(*s, "pendiente" | "aprobada" | "rechazada"))
        .map(str::to_string);
    let status_for_db = status_filter.clone();
    let (requests, pending_count) = with_db(&state, move |db| {
        let repo = PortalRepository::new(db.connection());
        let list = repo.list_requests(status_for_db.as_deref(), 100)?;
        let pending = repo.count_pending_requests()?;
        Ok((list, pending))
    })
    .await?;

    let items: Vec<_> = requests
        .iter()
        .map(|req| {
            json!({
                "id": req.id,
                "client_id": req.client_id,
                "client_name": req.client_name,
                "client_phone": req.client_phone,
                "amount": req.amount,
                "amount_int": req.amount.round() as i64,
                "installments": req.installments,
                "frequency": req.frequency,
                "reason": req.reason,
                "score": req.score_at_request,
                "limit": req.limit_at_request,
                "status": req.status,
                "admin_notes": req.admin_notes,
                "created_loan_id": req.created_loan_id,
                "created_at": req.created_at,
                "resolved_at": req.resolved_at,
            })
        })
        .collect();

    render(
        &state.templates,
        "requests/list.html",
        json!({
            "current": "/solicitudes",
            "is_admin": user.is_admin,
            "requests": items,
            "pending_count": pending_count,
            "estado": status_filter.unwrap_or_default(),
            "today": today.to_string(),
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// POST /solicitudes/{id}/aprobar
pub async fn approve_request(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(id): Path<i64>,
    Form(form): Form<ApproveRequestForm>,
) -> Result<Response, WebError> {
    let now = state.now();
    let amount = match Decimal::from_str_exact(form.monto.trim())
        .or_else(|_| Decimal::from_str_exact(&form.monto.trim().replace(',', ".")))
    {
        Ok(v) if v > Decimal::ZERO => v,
        _ => {
            return Ok(requests_back(
                false,
                "El monto debe ser un número positivo.",
            ));
        }
    };
    let rate_pct = match Decimal::from_str_exact(&form.interes.trim().replace(',', ".")) {
        Ok(v) if v >= Decimal::ZERO && v <= Decimal::ONE_HUNDRED => v,
        _ => {
            return Ok(requests_back(
                false,
                "La tasa mensual debe estar entre 0 y 100 %.",
            ));
        }
    };
    let installments = match form.cuotas.trim().parse::<i64>() {
        Ok(v) if (1..=360).contains(&v) => v,
        _ => return Ok(requests_back(false, "Número de cuotas inválido.")),
    };
    let start_date = match NaiveDate::parse_from_str(form.fecha.trim(), "%Y-%m-%d") {
        Ok(d) => d,
        Err(_) => return Ok(requests_back(false, "Fecha de desembolso inválida.")),
    };
    let frequency = form
        .frecuencia
        .unwrap_or_else(|| "mensual".into())
        .trim()
        .to_lowercase();
    let admin_notes: String = form.notas_admin.trim().chars().take(200).collect();

    let result = with_db(&state, move |db| {
        let conn = db.connection();
        let repo = PortalRepository::new(conn);
        let Some(req) = repo.get_request(id)? else {
            return Err(WebError::NotFound);
        };
        if req.status != "pendiente" {
            return Err(loan_app::AppError::Business(
                "Esta solicitud ya fue resuelta anteriormente.".into(),
            )
            .into());
        }
        let loan_id = LoanService::create(
            conn,
            &CreateLoanInput {
                client_name: req.client_name.clone(),
                principal: amount,
                monthly_rate: rate_pct / Decimal::ONE_HUNDRED,
                start_date,
                notes: if admin_notes.is_empty() {
                    format!("Aprobado desde solicitud portal #{id}")
                } else {
                    admin_notes.clone()
                },
                installments: Some(installments),
                frequency,
                due_date: None,
            },
        )?;
        let resolved = repo.resolve_request(id, "aprobada", &admin_notes, Some(loan_id), now)?;
        if !resolved {
            return Err(loan_app::AppError::Business(
                "La solicitud cambió de estado concurrentemente.".into(),
            )
            .into());
        }
        let _ = LogRepository::new(conn).append(
            "SOLICITUD_APROBADA",
            &format!(
                "Solicitud #{id} de {} aprobada → Préstamo #{loan_id}",
                req.client_name
            ),
            None,
        );
        Ok(loan_id)
    })
    .await;

    match result {
        Ok(loan_id) => Ok(Redirect::to(&format!(
            "/prestamos/{loan_id}?ok={}",
            encode_query_public(&format!("Solicitud #{id} aprobada y préstamo creado"))
        ))
        .into_response()),
        Err(WebError::NotFound) => Err(WebError::NotFound),
        Err(error) => Ok(requests_back(false, &error.user_message())),
    }
}

/// POST /solicitudes/{id}/rechazar
pub async fn reject_request(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(id): Path<i64>,
    Form(form): Form<RejectRequestForm>,
) -> Result<Response, WebError> {
    let now = state.now();
    let admin_notes: String = form.notas_admin.trim().chars().take(200).collect();
    let result = with_db(&state, move |db| {
        let conn = db.connection();
        let repo = PortalRepository::new(conn);
        let Some(req) = repo.get_request(id)? else {
            return Err(WebError::NotFound);
        };
        let resolved = repo.resolve_request(id, "rechazada", &admin_notes, None, now)?;
        if !resolved {
            return Err(loan_app::AppError::Business(
                "Esta solicitud ya fue resuelta anteriormente.".into(),
            )
            .into());
        }
        let _ = LogRepository::new(conn).append(
            "SOLICITUD_RECHAZADA",
            &format!("Solicitud #{id} de {} rechazada", req.client_name),
            None,
        );
        Ok(())
    })
    .await;
    match result {
        Ok(()) => Ok(requests_back(true, "Solicitud rechazada")),
        Err(WebError::NotFound) => Err(WebError::NotFound),
        Err(error) => Ok(requests_back(false, &error.user_message())),
    }
}
