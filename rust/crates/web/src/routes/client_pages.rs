//! Páginas de clientes: lista, perfil con historial de puntaje y
//! actualización manual del puntaje.

use axum::Extension;
use axum::extract::{Form, Path, Query, State};
use axum::http::HeaderMap;
use axum::response::{Html, IntoResponse, Redirect, Response};
use loan_app::client_service::ClientService;
use loan_app::loan_service::LoanService;
use loan_app::risk_service::RiskService;
use loan_domain::money::Money;
use loan_storage::client_repo::ClientRepository;
use loan_storage::loan_repo::{LoanFilter, LoanOrder};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::OptionalExtension;
use serde::Deserialize;
use serde_json::json;
use std::collections::BTreeMap;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Query de la lista.
#[derive(Debug, Default, Deserialize)]
pub struct ClientQuery {
    pub ok: Option<String>,
    pub error: Option<String>,
    #[serde(default)]
    pub buscar: Option<String>,
}

/// Formulario de puntaje.
#[derive(Debug, Deserialize)]
pub struct ScoreForm {
    pub puntaje: String,
    #[serde(default)]
    pub motivo: Option<String>,
}

/// Formulario de tope personalizado de cupo (vacío = usar tope global).
#[derive(Debug, Deserialize)]
pub struct ClientCapForm {
    #[serde(default)]
    pub tope: String,
}

fn analysis_to_json(
    analysis: Option<loan_app::risk_service::ClientCreditAnalysis>,
) -> (Option<serde_json::Value>, Option<serde_json::Value>) {
    match analysis {
        Some(value) => (
            Some(json!({
                "suggested": value.limit.suggested,
                "personal_available": value.limit.personal_available,
                "total_ceiling": value.limit.total_ceiling,
                "proven_baseline": value.limit.max_paid,
                "active_debt": value.limit.active_debt,
                "multiplier": format!("{:.2}", value.limit.effective_multiplier),
                "confidence": value.limit.confidence,
                "eligible": value.limit.eligible,
                "limited_by_liquidity": value.limit.limited_by_liquidity,
                "growth_frozen": value.limit.growth_frozen,
                "block_reason": value.limit.block_reason,
                "justification": value.limit.justification,
                "tips": value.limit.tips,
            })),
            Some(json!({
                "score": value.breakdown.score,
                "band": value.breakdown.band.label(),
                "risk": value.breakdown.risk_category,
                "base_score": value.breakdown.base_score,
                "total_penalty": value.breakdown.total_penalty,
                "factors": value.breakdown.factors,
                "penalties": value.breakdown.penalties,
            })),
        ),
        None => (None, None),
    }
}

/// GET /clientes
pub async fn list(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<ClientQuery>,
) -> Result<Html<String>, WebError> {
    let (clients, identities) = with_db(&state, |db| {
        let clients = ClientService::list(db.connection(), 500, 0)?;
        let identities = loan_storage::portal_repo::PortalRepository::new(db.connection())
            .identity_map()
            .unwrap_or_default();
        Ok((clients, identities))
    })
    .await?;
    let search = query
        .buscar
        .as_deref()
        .map(str::trim)
        .filter(|value| !value.is_empty())
        .map(loan_domain::normalization::normalize_string);
    let items: Vec<_> = clients
        .iter()
        .filter(|client| match &search {
            Some(search) => {
                let name_match =
                    loan_domain::normalization::normalize_string(&client.name).contains(search);
                let id_match = identities.get(&client.id).is_some_and(|summary| {
                    summary.phone.as_deref().is_some_and(|p| p.contains(search))
                        || loan_domain::normalization::normalize_string(&summary.alias)
                            .contains(search)
                });
                name_match || id_match
            }
            None => true,
        })
        .map(|client| {
            let summary = identities.get(&client.id);
            let phone = summary.and_then(|s| s.phone.clone());
            let alias = summary.map(|s| s.alias.clone()).unwrap_or_default();
            let portal_enabled = summary.is_some_and(|s| s.portal_enabled);
            json!({
                "id": client.id,
                "name": client.name,
                "phone": phone,
                "alias": alias,
                "portal_enabled": portal_enabled,
                "score": client.credit_score,
                "level": client.confidence_level(),
                "risk": client.risk_category.as_db(),
                "active_loans": client.active_loans,
                "finished_loans": client.finished_loans,
                "historical_paid": client.historical_paid.to_string(),
            })
        })
        .collect();
    render(
        &state.templates,
        "clients/list.html",
        json!({ "current": "/clientes",
            "is_admin": user.is_admin, "clients": items, "ok": query.ok, "error": query.error,
            "buscar": query.buscar.unwrap_or_default() }),
    )
}

/// GET /clientes/{name}
pub async fn detail(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(name): Path<String>,
    headers: HeaderMap,
    Query(query): Query<ClientQuery>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let name_for_db = name.clone();
    let data = with_db(&state, move |db| {
        let client = match ClientService::get_by_name(db.connection(), &name_for_db)? {
            Some(client) => client,
            None => {
                // Datos históricos: préstamos cuyo cliente no tiene fila
                // propia. El sistema original crea la ficha al navegar
                // (auditoría ME-01); se replica con el nombre del préstamo.
                let loan_client: Option<String> = db
                    .connection()
                    .query_row(
                        "SELECT nombre_cliente FROM prestamos
                         WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?1)
                         ORDER BY id LIMIT 1",
                        [&name_for_db],
                        |row| row.get(0),
                    )
                    .optional()?;
                let Some(loan_client) = loan_client else {
                    return Err(WebError::NotFound);
                };
                ClientService::get_or_create(db.connection(), &loan_client, today)?;
                ClientService::get_by_name(db.connection(), &loan_client)?
                    .ok_or(WebError::NotFound)?
            }
        };
        let loans =
            loan_storage::loan_repo::LoanRepository::new(db.connection()).list(&LoanFilter {
                client: Some(name_for_db.clone()),
                limit: 500,
                order: LoanOrder::RecentFirst,
                ..Default::default()
            })?;
        let history = ClientRepository::new(db.connection()).score_history(client.id)?;
        let analysis = RiskService::analyze_client(db.connection(), &name_for_db, today)?;
        let cap_override = RiskService::client_cap_override(db.connection(), client.id);
        let identity = loan_storage::portal_repo::PortalRepository::new(db.connection())
            .identity(client.id)?;
        Ok((client, loans, history, analysis, cap_override, identity))
    })
    .await?;
    let (client, loans, history, analysis, cap_override, identity) = data;

    let loans_json: Vec<_> = loans
        .iter()
        .map(|loan| {
            json!({
                "id": loan.id,
                "date": loan.start_date.to_string(),
                "status": loan.status.as_db(),
                "principal": loan.principal.to_string(),
                "rate": (loan.monthly_rate.value() * rust_decimal::Decimal::ONE_HUNDRED).to_string(),
            })
        })
        .collect();
    let history_json: Vec<_> = history
        .iter()
        .map(|change| {
            json!({
                "previous": change.previous,
                "new": change.new,
                "reason": change.reason,
                "date": change.date,
            })
        })
        .collect();

    let (credit_limit_json, breakdown_json) = analysis_to_json(analysis);
    let origin = crate::routes::portal_pages::public_origin(&state.config, &headers);
    let identity_json = identity.map(|id| {
        let portal_path = id
            .portal_token
            .as_deref()
            .filter(|_| id.portal_enabled)
            .map(|tok| format!("/p/{tok}"));
        let portal_full_url = portal_path.as_ref().map(|path| {
            if origin.is_empty() {
                path.clone()
            } else {
                format!("{origin}{path}")
            }
        });
        let whatsapp_url = match (&portal_full_url, id.whatsapp_digits()) {
            (Some(link), Some(wa)) => {
                let first = id
                    .client_name
                    .split_whitespace()
                    .next()
                    .unwrap_or(&id.client_name);
                let msg = format!(
                    "Hola {first}, aquí puedes consultar tu crédito, tus cuotas y tu cupo disponible (instálalo como app en tu celular): {link} — Para entrar ingresa los últimos 4 dígitos de tu celular."
                );
                Some(format!(
                    "https://wa.me/{wa}?text={}",
                    crate::routes::loan_pages::encode_query_public(&msg)
                ))
            }
            _ => None,
        };
        json!({
            "phone": id.phone,
            "phone_last4": id.phone_last4(),
            "alias": id.alias,
            "portal_enabled": id.portal_enabled,
            "has_custom_pin": id.has_custom_pin,
            "portal_path": portal_path,
            "portal_url": portal_full_url,
            "whatsapp_url": whatsapp_url,
            "last_access": id.portal_last_access,
        })
    });

    render(
        &state.templates,
        "clients/detail.html",
        json!({
            "current": "/clientes",
            "is_admin": user.is_admin,
            "name": client.name,
            "score": client.credit_score,
            "level": client.confidence_level(),
            "risk": client.risk_category.as_db(),
            "active_loans": client.active_loans,
            "finished_loans": client.finished_loans,
            "historical_paid": client.historical_paid.to_string(),
            "average_days": client.average_payment_days,
            "loans": loans_json,
            "history": history_json,
            "credit_limit": credit_limit_json,
            "score_breakdown": breakdown_json,
            "cap_override": cap_override.map(|v| v.round() as i64),
            "identity": identity_json,
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// GET /clientes/{name}/detalle
///
/// Dashboard de análisis crediticio: estadísticas, distribución de pagos,
/// recomendaciones, préstamos con saldo y consolidaciones del cliente.
pub async fn analysis(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let name_for_db = name.clone();
    let data = with_db(&state, move |db| {
        let conn = db.connection();
        let client = ClientService::get_by_name(conn, &name_for_db)?.ok_or(WebError::NotFound)?;
        let loans = LoanService::list_with_balances(
            conn,
            &LoanFilter {
                client: Some(name_for_db.clone()),
                limit: 500,
                order: LoanOrder::RecentFirst,
                ..Default::default()
            },
            today,
        )?;
        let payments = PaymentRepository::new(conn);
        let mut all_payments = Vec::new();
        for item in &loans {
            all_payments.extend(payments.list_by_loan(item.loan.id)?);
        }
        let history = ClientRepository::new(conn).score_history(client.id)?;
        let recommendations = RiskService::recommendations(conn, &name_for_db, today)?;
        let analysis = RiskService::analyze_client(conn, &name_for_db, today)?;
        let mut stmt = conn.prepare(
            "SELECT c.id, c.fecha_consolidacion, c.total_prestamos_originales,
                    c.total_saldo_original, c.nuevo_capital, c.nueva_tasa_interes,
                    c.nuevas_cuotas
             FROM consolidaciones c
             JOIN prestamos p ON p.id = c.prestamo_consolidado_id
             WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?1)
             ORDER BY c.id DESC",
        )?;
        let consolidations = stmt
            .query_map([&name_for_db], |row| {
                let cuotas_value: rusqlite::types::Value = row.get(6)?;
                Ok((
                    row.get::<_, i64>(0)?,
                    row.get::<_, String>(1)?,
                    row.get::<_, i64>(2)?,
                    row.get::<_, f64>(3)?,
                    row.get::<_, f64>(4)?,
                    row.get::<_, f64>(5)?,
                    loan_storage::mappers::int_from_value(Some(cuotas_value)),
                ))
            })?
            .collect::<Result<Vec<_>, _>>()?;
        Ok((
            client,
            loans,
            all_payments,
            history,
            recommendations,
            consolidations,
            analysis,
        ))
    })
    .await?;
    let (client, loans, payments, history, recommendations, consolidations, analysis) = data;
    let (credit_limit_json, breakdown_json) = analysis_to_json(analysis);

    let principal = loans
        .iter()
        .fold(Money::ZERO, |acc, item| acc + item.loan.principal);
    let pending = loans
        .iter()
        .fold(Money::ZERO, |acc, item| acc + item.balance.total());
    let paid = payments
        .iter()
        .fold(Money::ZERO, |acc, payment| acc + payment.amount);

    let mut distribution: BTreeMap<String, (usize, Money)> = BTreeMap::new();
    for payment in &payments {
        let entry = distribution
            .entry(payment.kind.as_db())
            .or_insert((0, Money::ZERO));
        entry.0 += 1;
        entry.1 += payment.amount;
    }

    let loans_json: Vec<_> = loans
        .iter()
        .map(|item| {
            json!({
                "id": item.loan.id,
                "date": item.loan.start_date.to_string(),
                "status": item.loan.status.as_db(),
                "principal": item.loan.principal.to_string(),
                "rate": (item.loan.monthly_rate.value() * rust_decimal::Decimal::ONE_HUNDRED).to_string(),
                "capital": item.balance.capital_pending.to_string(),
                "interest": item.balance.current_interest.to_string(),
                "late": item.balance.late_interest.to_string(),
                "total": item.balance.total().to_string(),
            })
        })
        .collect();
    let distribution_json: Vec<_> = distribution
        .iter()
        .map(|(kind, (count, total))| json!({ "kind": kind, "count": count, "total": total.to_string() }))
        .collect();
    let history_json: Vec<_> = history
        .iter()
        .map(|change| {
            json!({ "previous": change.previous, "new": change.new, "reason": change.reason, "date": change.date })
        })
        .collect();
    let recommendations_json: Vec<_> = recommendations
        .iter()
        .map(|rec| json!({ "kind": rec.kind, "message": rec.message, "icon": rec.icon }))
        .collect();
    let consolidations_json: Vec<_> = consolidations
        .iter()
        .map(|(id, date, count, balance, capital, rate, cuotas)| {
            json!({
                "id": id,
                "date": date,
                "loans": count,
                "balance": format!("{balance:.2}"),
                "capital": format!("{capital:.2}"),
                "rate": (rate * 100.0),
                "installments": cuotas,
            })
        })
        .collect();

    render(
        &state.templates,
        "clients/analysis.html",
        json!({
            "current": "/clientes",
            "is_admin": user.is_admin,
            "name": client.name,
            "score": client.credit_score,
            "level": client.confidence_level(),
            "risk": client.risk_category.as_db(),
            "active_loans": client.active_loans,
            "finished_loans": client.finished_loans,
            "average_days": client.average_payment_days,
            "stats": {
                "loans": loans.len(),
                "principal": principal.to_string(),
                "pending": pending.to_string(),
                "paid": paid.to_string(),
            },
            "loans": loans_json,
            "distribution": distribution_json,
            "recommendations": recommendations_json,
            "consolidations": consolidations_json,
            "history": history_json,
            "credit_limit": credit_limit_json,
            "score_breakdown": breakdown_json,
        }),
    )
}

/// GET /clientes/{name}/estado_cuenta
///
/// Estado de cuenta por préstamo: saldo pendiente desglosado y abonos.
pub async fn statement(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let name_for_db = name.clone();
    let data = with_db(&state, move |db| {
        let conn = db.connection();
        let client = ClientService::get_by_name(conn, &name_for_db)?.ok_or(WebError::NotFound)?;
        let loans = LoanService::list_with_balances(
            conn,
            &LoanFilter {
                client: Some(name_for_db.clone()),
                limit: 500,
                order: LoanOrder::RecentFirst,
                ..Default::default()
            },
            today,
        )?;
        let repo = PaymentRepository::new(conn);
        let mut items = Vec::new();
        for item in loans {
            let payments = repo.list_by_loan(item.loan.id)?;
            items.push((item, payments));
        }
        Ok((client, items))
    })
    .await?;
    let (client, items) = data;

    let mut capital = Money::ZERO;
    let mut interest = Money::ZERO;
    let mut late = Money::ZERO;
    let mut paid = Money::ZERO;
    for (item, payments) in &items {
        capital += item.balance.capital_pending;
        interest += item.balance.current_interest;
        late += item.balance.late_interest;
        paid += payments.iter().fold(Money::ZERO, |acc, p| acc + p.amount);
    }
    let items_json: Vec<_> = items
        .iter()
        .map(|(item, payments)| {
            let payments_json: Vec<_> = payments
                .iter()
                .map(|payment| {
                    json!({
                        "id": payment.id,
                        "date": payment.date.to_string(),
                        "amount": payment.amount.to_string(),
                        "capital": payment.capital.to_string(),
                        "interest": payment.interest.to_string(),
                        "late": payment.late_interest.to_string(),
                        "kind": payment.kind.as_db(),
                        "notes": payment.notes,
                    })
                })
                .collect();
            json!({
                "id": item.loan.id,
                "date": item.loan.start_date.to_string(),
                "status": item.loan.status.as_db(),
                "principal": item.loan.principal.to_string(),
                "rate": (item.loan.monthly_rate.value() * rust_decimal::Decimal::ONE_HUNDRED).to_string(),
                "capital": item.balance.capital_pending.to_string(),
                "interest": item.balance.current_interest.to_string(),
                "late": item.balance.late_interest.to_string(),
                "total": item.balance.total().to_string(),
                "payments": payments_json,
            })
        })
        .collect();

    render(
        &state.templates,
        "clients/statement.html",
        json!({
            "current": "/clientes",
            "is_admin": user.is_admin,
            "name": client.name,
            "totals": {
                "capital": capital.to_string(),
                "interest": interest.to_string(),
                "late": late.to_string(),
                "pending": (capital + interest + late).to_string(),
                "paid": paid.to_string(),
            },
            "loans": items_json,
        }),
    )
}

/// POST /clientes/actualizar → crea clientes que falten y recalcula agregados.
pub async fn sync_all(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    let today = state.today();
    let result = with_db(&state, move |db| {
        Ok(ClientService::sync_from_loans(db.connection(), today)?)
    })
    .await;
    let message = match result {
        Ok(count) => format!("Clientes actualizados: {count}"),
        Err(error) => error.user_message(),
    };
    Ok(Redirect::to(&format!(
        "/clientes?{}={}",
        if message.starts_with("Clientes actualizados") {
            "ok"
        } else {
            "error"
        },
        crate::routes::loan_pages::encode_query_public(&message)
    ))
    .into_response())
}

/// POST /clientes/{name}/puntaje
pub async fn update_score(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
    Form(form): Form<ScoreForm>,
) -> Result<Response, WebError> {
    let today = state.today();
    let score: i32 = match form.puntaje.trim().parse() {
        Ok(value) => value,
        Err(_) => return Ok(back(&name, false, "El puntaje no es un número válido")),
    };
    let reason = form
        .motivo
        .filter(|value| !value.trim().is_empty())
        .unwrap_or_else(|| "Ajuste manual".to_string());
    let name_for_db = name.clone();
    match with_db(&state, move |db| {
        let Some(client) = ClientService::get_by_name(db.connection(), &name_for_db)? else {
            return Err(WebError::NotFound);
        };
        ClientService::update_score(db.connection(), client.id, score, &reason, today)?;
        Ok(())
    })
    .await
    {
        Ok(()) => Ok(back(&name, true, "Puntaje actualizado")),
        Err(error) => Ok(back(&name, false, &error.user_message())),
    }
}

/// POST /clientes/{name}/recalcular
///
/// Recalcula el puntaje con el motor de riesgo (equivalente a
/// `/clientes/<nombre>/actualizar_puntaje` del sistema original).
pub async fn recalculate_score(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Response, WebError> {
    let today = state.today();
    let name_for_db = name.clone();
    match with_db(&state, move |db| {
        Ok(RiskService::recalculate_score(db.connection(), &name_for_db, today)?.is_some())
    })
    .await
    {
        Ok(true) => Ok(back(&name, true, "Puntaje recalculado")),
        Ok(false) => Err(WebError::NotFound),
        Err(error) => Ok(back(&name, false, &error.user_message())),
    }
}

/// POST /clientes/{name}/tope (solo admin)
pub async fn update_cap(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
    Form(form): Form<ClientCapForm>,
) -> Result<Response, WebError> {
    let today = state.today();
    let raw = form.tope.trim();
    let cap: Option<f64> = if raw.is_empty() {
        None
    } else {
        match raw.replace(',', ".").parse::<f64>() {
            Ok(v) if v.is_finite() && v > 0.0 => Some(v),
            _ => {
                return Ok(back(
                    &name,
                    false,
                    "El tope personalizado debe ser un número positivo (o vacío para usar el global)",
                ));
            }
        }
    };
    let name_for_db = name.clone();
    match with_db(&state, move |db| {
        let Some(client) = ClientService::get_by_name(db.connection(), &name_for_db)? else {
            return Err(WebError::NotFound);
        };
        RiskService::set_client_cap(db.connection(), client.id, &client.name, cap, today)?;
        Ok(())
    })
    .await
    {
        Ok(()) => Ok(back(
            &name,
            true,
            if cap.is_some() {
                "Tope personalizado guardado"
            } else {
                "Tope personalizado restablecido al global"
            },
        )),
        Err(error) => Ok(back(&name, false, &error.user_message())),
    }
}

fn back(name: &str, success: bool, message: &str) -> Response {
    let key = if success { "ok" } else { "error" };
    Redirect::to(&format!(
        "/clientes/{}?{key}={}",
        crate::routes::loan_pages::encode_query_public(name),
        crate::routes::loan_pages::encode_query_public(message)
    ))
    .into_response()
}

/// Query de la API de clientes.
#[derive(Debug, Default, Deserialize)]
pub struct ClientListQuery {
    #[serde(default)]
    pub page: Option<String>,
    #[serde(default)]
    pub per_page: Option<String>,
    #[serde(default)]
    pub search: Option<String>,
    #[serde(default)]
    pub category: Option<String>,
    #[serde(default)]
    pub sort: Option<String>,
}

/// GET /clientes/api/lista — clientes paginados con filtros (JSON).
pub async fn api_list(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Query(query): Query<ClientListQuery>,
) -> Result<axum::Json<serde_json::Value>, WebError> {
    let page = query
        .page
        .as_deref()
        .and_then(|value| value.trim().parse::<i64>().ok())
        .unwrap_or(1)
        .max(1);
    let per_page = query
        .per_page
        .as_deref()
        .and_then(|value| value.trim().parse::<i64>().ok())
        .unwrap_or(15)
        .clamp(1, 50);
    let search = query.search.unwrap_or_default();
    let category = query.category.unwrap_or_else(|| "all".into());
    let sort = query.sort.unwrap_or_else(|| "score_desc".into());
    let offset = (page - 1) * per_page;
    let (clients, total) = with_db(&state, move |db| {
        Ok(ClientRepository::new(db.connection())
            .list_paginated(per_page, offset, &search, &category, &sort)?)
    })
    .await?;
    let items: Vec<_> = clients
        .iter()
        .map(|client| {
            json!({
                "id": client.id,
                "nombre": client.name,
                "puntaje": client.credit_score,
                "categoria": client.risk_category.as_db(),
                "nivel": client.confidence_level(),
                "prestamos_activos": client.active_loans,
                "finalizados": client.finished_loans,
                "total_abonado": client.historical_paid.to_string(),
                "promedio_dias": client.average_payment_days,
            })
        })
        .collect::<Vec<_>>();
    let pages = if total == 0 {
        1
    } else {
        (total + per_page - 1) / per_page
    };
    Ok(axum::Json(json!({
        "clientes": items,
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": per_page,
    })))
}

/// GET /clientes/api/recomendaciones/{nombre} (primeras 2, como el original).
pub async fn api_recommendations(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<axum::Json<serde_json::Value>, WebError> {
    let today = state.today();
    let items = with_db(&state, move |db| {
        Ok(RiskService::recommendations(db.connection(), &name, today)?)
    })
    .await?;
    Ok(axum::Json(json!({
        "recomendaciones": items.iter().take(2).map(|item| json!({
            "tipo": item.kind,
            "mensaje": item.message,
            "icono": item.icon,
            "prioridad": item.priority,
        })).collect::<Vec<_>>(),
    })))
}

/// POST /clientes/api/actualizar_puntajes (JSON).
pub async fn api_update_scores(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<axum::Json<serde_json::Value>, WebError> {
    let today = state.today();
    let count = with_db(&state, move |db| {
        Ok(ClientService::recalc_all(db.connection(), today)?)
    })
    .await?;
    Ok(axum::Json(json!({
        "success": true,
        "message": format!("Se actualizaron los puntajes de {count} clientes."),
        "cantidad": count,
    })))
}
