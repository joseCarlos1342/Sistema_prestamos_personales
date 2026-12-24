//! Comprobantes de pago subidos desde la PWA del cliente, análisis por IA de
//! visión con cruces antifraude y cola de confirmación en un toque para el admin.
//!
//! Seguridad:
//! - Los archivos se guardan fuera del directorio público (`uploads_dir`) con
//!   nombre UUID aleatorio y extensión derivada exclusivamente de los magic bytes.
//! - Solo usuarios autenticados acceden a `/comprobantes` y `/comprobantes/{id}/imagen`;
//!   una cookie del portal jamás sirve para ver comprobantes o imágenes.
//! - La aprobación en un toque ejecuta `PaymentService::register` (mora, interés,
//!   capital, cierre automático, auditoría HMAC y recálculo de puntaje v2).

use std::path::PathBuf;

use axum::Extension;
use axum::extract::{Form, Multipart, Path, Query, State};
use axum::http::header::{
    CACHE_CONTROL, CONTENT_DISPOSITION, CONTENT_SECURITY_POLICY, CONTENT_TYPE,
    X_CONTENT_TYPE_OPTIONS,
};
use axum::http::{HeaderMap, HeaderValue, StatusCode};
use axum::response::{Html, IntoResponse, Redirect, Response};
use chrono::NaiveDate;
use loan_app::format::{format_amount, parse_amount};
use loan_app::payment_service::{PaymentService, RegisterPaymentInput};
use loan_domain::entities::LoanStatus;
use loan_domain::money::Money;
use loan_storage::loan_repo::LoanRepository;
use loan_storage::log_repo::LogRepository;
use loan_storage::proof_repo::{AiProofAnalysis, NewPaymentProof, PaymentProof, ProofRepository};
use loan_storage::user_repo::UserRepository;
use rust_decimal::Decimal;
use serde::Deserialize;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::routes::loan_pages::encode_query_public;
use crate::routes::portal_pages::{
    load_portal_context, portal_back, portal_back_tab, public_origin,
};
use crate::state::{AppState, with_db};
use crate::templates::render;
use crate::vision::{
    CrossCheckContext, MAX_PROOF_BYTES, analyze_receipt, cross_check_extraction, detect_image_type,
    sha256_hex, spawn_admin_push,
};

const MAX_PENDING_PROOFS_PER_LOAN: i64 = 3;
const PORTAL_UPLOAD_ENDPOINT: &str = "portal_upload_proof";
const PORTAL_UPLOAD_MAX_PER_HOUR: i64 = 6;
const PORTAL_UPLOAD_WINDOW_SECS: f64 = 3600.0;

#[derive(Debug, Default, Deserialize)]
pub struct ProofsQuery {
    #[serde(default)]
    pub estado: Option<String>,
    #[serde(default)]
    pub ok: Option<String>,
    #[serde(default)]
    pub error: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct ApproveProofForm {
    pub monto: String,
    pub fecha: String,
    #[serde(default)]
    pub notas_admin: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct RejectProofForm {
    #[serde(default)]
    pub notas_admin: Option<String>,
}

fn proofs_back(ok: bool, message: &str) -> Response {
    let key = if ok { "ok" } else { "error" };
    Redirect::to(&format!(
        "/comprobantes?{key}={}",
        encode_query_public(message)
    ))
    .into_response()
}

fn safe_proof_path(uploads_dir: &std::path::Path, filename: &str) -> Option<PathBuf> {
    if filename.is_empty()
        || filename.contains('/')
        || filename.contains('\\')
        || filename.contains("..")
    {
        return None;
    }
    Some(uploads_dir.join(filename))
}

fn write_proof_file(
    uploads_dir: &std::path::Path,
    filename: &str,
    bytes: &[u8],
) -> Result<(), WebError> {
    std::fs::create_dir_all(uploads_dir).map_err(|err| {
        WebError::Internal(format!(
            "no se pudo crear el directorio de comprobantes: {err}"
        ))
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(uploads_dir, std::fs::Permissions::from_mode(0o700));
    }
    let path = safe_proof_path(uploads_dir, filename)
        .ok_or_else(|| WebError::Internal("nombre de archivo inválido".into()))?;
    std::fs::write(&path, bytes)
        .map_err(|err| WebError::Internal(format!("no se pudo guardar el comprobante: {err}")))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o600));
    }
    Ok(())
}

// =========================================================================
// Portal del cliente: subida de comprobante de pago
// =========================================================================

/// POST /p/{token}/comprobante
pub async fn portal_upload_proof(
    State(state): State<AppState>,
    Path(token): Path<String>,
    headers: HeaderMap,
    mut multipart: Multipart,
) -> Result<Response, WebError> {
    let now = state.now();
    let today = state.today();
    let (identity, _pin_hash, verified) =
        load_portal_context(&state, &token, &headers, now).await?;
    if !verified {
        return Ok(portal_back(
            &token,
            false,
            "Verifica tu código de 4 dígitos antes de subir un comprobante.",
        ));
    }

    let mut loan_id_raw = String::new();
    let mut amount_raw = String::new();
    let mut date_raw = String::new();
    let mut channel = String::new();
    let mut reference = String::new();
    let mut file_bytes: Option<Vec<u8>> = None;

    loop {
        let field = match multipart.next_field().await {
            Ok(Some(field)) => field,
            Ok(None) => break,
            Err(_) => {
                return Ok(portal_back(
                    &token,
                    false,
                    "No se pudo leer el formulario del comprobante (máx. 5 MB).",
                ));
            }
        };
        let name = field.name().unwrap_or_default().to_string();
        match name.as_str() {
            "prestamo_id" => {
                loan_id_raw = field.text().await.unwrap_or_default().trim().to_string();
            }
            "monto" => {
                amount_raw = field.text().await.unwrap_or_default().trim().to_string();
            }
            "fecha" => {
                date_raw = field.text().await.unwrap_or_default().trim().to_string();
            }
            "canal" => {
                channel = field
                    .text()
                    .await
                    .unwrap_or_default()
                    .trim()
                    .chars()
                    .take(40)
                    .collect();
            }
            "referencia" => {
                reference = field
                    .text()
                    .await
                    .unwrap_or_default()
                    .trim()
                    .chars()
                    .take(60)
                    .collect();
            }
            "comprobante" => {
                let Ok(bytes) = field.bytes().await else {
                    return Ok(portal_back(
                        &token,
                        false,
                        "La imagen excede el tamaño máximo permitido (5 MB).",
                    ));
                };
                if bytes.len() > MAX_PROOF_BYTES {
                    return Ok(portal_back(
                        &token,
                        false,
                        "La imagen supera el límite de 5 MB. Envía una captura normal.",
                    ));
                }
                file_bytes = Some(bytes.to_vec());
            }
            _ => {}
        }
    }

    let Ok(loan_id) = loan_id_raw.parse::<i64>() else {
        return Ok(portal_back(&token, false, "Selecciona un crédito válido."));
    };
    let Some(amount_dec) = parse_amount(&amount_raw).filter(|d| *d > Decimal::ZERO) else {
        return Ok(portal_back(
            &token,
            false,
            "Ingresa un monto válido mayor a cero.",
        ));
    };
    let declared_amount = Money::new(amount_dec);
    let declared_date = if date_raw.is_empty() {
        today
    } else {
        match NaiveDate::parse_from_str(&date_raw, "%Y-%m-%d") {
            Ok(date) if date <= today => date,
            Ok(_) => {
                return Ok(portal_back(
                    &token,
                    false,
                    "La fecha del pago no puede ser futura.",
                ));
            }
            Err(_) => {
                return Ok(portal_back(
                    &token,
                    false,
                    "La fecha del comprobante no es válida.",
                ));
            }
        }
    };

    let Some(bytes) = file_bytes else {
        return Ok(portal_back(
            &token,
            false,
            "Adjunta la captura de pantalla del pago.",
        ));
    };
    let Some((mime, ext)) = detect_image_type(&bytes) else {
        return Ok(portal_back(
            &token,
            false,
            "Formato no permitido. Sube una imagen JPG, PNG o WebP válida.",
        ));
    };

    let sha256 = sha256_hex(&bytes);
    let filename = format!("proof_{}.{ext}", uuid::Uuid::new_v4().simple());
    if channel.is_empty() {
        channel = "Transferencia".to_string();
    }

    // Validar propiedad del préstamo, anti-spam y guardar en BD.
    let client_id = identity.client_id;
    let client_name = identity.client_name.clone();
    let client_phone = identity.phone.clone();
    let uploads_dir = state.config.uploads_dir.clone();

    let created = with_db(&state, {
        let client_name = client_name.clone();
        let channel = channel.clone();
        let reference = reference.clone();
        let filename = filename.clone();
        let sha256 = sha256.clone();
        move |db| {
            let conn = db.connection();
            let Some(loan) = LoanRepository::new(conn).get(loan_id)? else {
                return Err(WebError::App(loan_app::AppError::Business(
                    "El crédito indicado no existe.".into(),
                )));
            };
            let same_owner = loan_domain::normalization::normalize_string(&loan.client_name)
                == loan_domain::normalization::normalize_string(&client_name);
            if !same_owner || loan.status != LoanStatus::Active {
                return Err(WebError::App(loan_app::AppError::Business(
                    "Solo puedes subir comprobantes para tus créditos activos.".into(),
                )));
            }
            let repo = ProofRepository::new(conn);
            if repo.count_pending_for_loan(loan_id)? >= MAX_PENDING_PROOFS_PER_LOAN {
                return Err(WebError::App(loan_app::AppError::Business(
                    "Ya tienes varios comprobantes en revisión para este crédito. Espera confirmación."
                        .into(),
                )));
            }
            let upload_key = format!("portal_upload:{client_id}");
            let now_epoch = now.and_utc().timestamp() as f64;
            let upload_attempts = UserRepository::new(conn).record_rate_event(
                &upload_key,
                PORTAL_UPLOAD_ENDPOINT,
                now_epoch,
                now_epoch - PORTAL_UPLOAD_WINDOW_SECS,
            )?;
            if upload_attempts > PORTAL_UPLOAD_MAX_PER_HOUR {
                return Err(WebError::App(loan_app::AppError::Business(
                    "Has enviado demasiados comprobantes en la última hora. Espera un momento."
                        .into(),
                )));
            }

            // Persistimos la imagen en disco antes de registrar la fila.
            write_proof_file(&uploads_dir, &filename, &bytes)?;

            let proof_id = repo.insert(
                &NewPaymentProof {
                    loan_id,
                    client_id,
                    declared_amount,
                    declared_date,
                    channel: channel.clone(),
                    declared_reference: reference.clone(),
                    image_filename: filename,
                    image_sha256: sha256.clone(),
                    image_mime: mime.to_string(),
                },
                now,
            )?;

            // Validaciones deterministas inmediatas (funcionan incluso sin Gemini).
            let dup_hash = repo.find_duplicate_hash(&sha256, proof_id)?;
            let dup_ref = if reference.is_empty() {
                None
            } else {
                repo.find_duplicate_reference(&reference, proof_id)?
            };
            let mut immediate_alerts = Vec::new();
            if let Some(id) = dup_hash {
                immediate_alerts.push(format!(
                    "ALERTA: Esta misma imagen ya fue subida en el comprobante #{id}."
                ));
            }
            if let Some(id) = dup_ref {
                immediate_alerts.push(format!(
                    "ALERTA: La referencia declarada ya aparece en el comprobante #{id}."
                ));
            }
            if !immediate_alerts.is_empty() {
                let status = if dup_hash.is_some() {
                    "rechazado_ia"
                } else {
                    "dudoso"
                };
                repo.update_ai_analysis(
                    proof_id,
                    &AiProofAnalysis {
                        status: status.to_string(),
                        confidence: None,
                        amount: None,
                        date: None,
                        bank: channel.clone(),
                        reference: reference.clone(),
                        sender: String::new(),
                        recipient: String::new(),
                        summary: "Posible duplicado detectado automáticamente al subir.".into(),
                        alerts: immediate_alerts,
                    },
                )?;
            }

            let _ = LogRepository::new(conn).append(
                "COMPROBANTE_SUBIDO",
                &format!(
                    "Comprobante #{proof_id} de {client_name} para préstamo #{loan_id} por ${} ({channel})",
                    format_amount(declared_amount.value())
                ),
                None,
            );

            Ok((proof_id, dup_hash, dup_ref))
        }
    })
    .await;

    let (proof_id, dup_hash, _dup_ref) = match created {
        Ok(val) => val,
        Err(WebError::NotFound) => return Err(WebError::NotFound),
        Err(error) => return Ok(portal_back(&token, false, &error.user_message())),
    };

    // Análisis IA en segundo plano + push OneSignal al administrador.
    let origin = public_origin(&state.config, &headers);
    let target_url = if origin.is_empty() {
        "/comprobantes".to_string()
    } else {
        format!("{origin}/comprobantes")
    };
    let amount_fmt = format_amount(declared_amount.value());

    // Si ya es duplicado exacto (SHA-256), no gastamos créditos de IA y
    // alertamos de inmediato al administrador.
    if dup_hash.is_none()
        && let Some(api_key) = state.config.vision_api_key.clone()
    {
        let state_bg = state.clone();
        let api_base = state.config.vision_api_base.clone();
        let model = state.config.vision_model.clone();
        let expected_recipient = state.config.expected_recipient.clone();
        let app_id = state.config.onesignal_app_id.clone();
        let os_key = state.config.onesignal_rest_api_key.clone();
        let uploads_dir = state.config.uploads_dir.clone();
        let filename_bg = filename.clone();
        let channel_bg = channel.clone();
        let client_name_bg = client_name.clone();
        tokio::spawn(async move {
            let analysis = run_vision_pipeline(
                &state_bg,
                &api_key,
                api_base.as_deref(),
                &model,
                expected_recipient.as_deref(),
                &uploads_dir,
                proof_id,
                &filename_bg,
                mime,
                &sha256,
                declared_amount,
                declared_date,
                today,
                &channel_bg,
                client_phone.as_deref(),
            )
            .await;

            let (heading, body) = match analysis {
                Ok(result) => {
                    let tag = match result.status.as_str() {
                        "verificado" => {
                            format!("Verificado IA ({}%)", result.confidence.unwrap_or(0))
                        }
                        "rechazado_ia" => "ALERTA antifraude".to_string(),
                        _ => "Revisar detalles".to_string(),
                    };
                    (
                        format!("Comprobante #{proof_id} · {tag}"),
                        format!(
                            "{client_name_bg} reportó ${amount_fmt} (crédito #{loan_id}). Toca para confirmar."
                        ),
                    )
                }
                Err(_) => (
                    format!("Nuevo comprobante #{proof_id}"),
                    format!(
                        "{client_name_bg} subió comprobante por ${amount_fmt} (crédito #{loan_id})."
                    ),
                ),
            };
            spawn_admin_push(app_id, os_key, heading, body, target_url);
        });
    } else {
        let heading = if dup_hash.is_some() {
            format!("ALERTA duplicado · Comprobante #{proof_id}")
        } else {
            format!("Nuevo comprobante #{proof_id}")
        };
        let message = format!(
            "{client_name} reportó pago de ${amount_fmt} en crédito #{loan_id} ({channel}). Toca para confirmar."
        );
        spawn_admin_push(
            state.config.onesignal_app_id.clone(),
            state.config.onesignal_rest_api_key.clone(),
            heading,
            message,
            target_url,
        );
    }

    Ok(portal_back_tab(
        &token,
        Some("creditos"),
        true,
        "Comprobante recibido. Te avisaremos en cuanto confirmemos tu abono.",
    ))
}

#[allow(clippy::too_many_arguments)]
async fn run_vision_pipeline(
    state: &AppState,
    api_key: &str,
    api_base: Option<&str>,
    model: &str,
    expected_recipient: Option<&str>,
    uploads_dir: &std::path::Path,
    proof_id: i64,
    filename: &str,
    mime: &str,
    sha256: &str,
    declared_amount: Money,
    declared_date: NaiveDate,
    today: NaiveDate,
    channel: &str,
    client_phone: Option<&str>,
) -> Result<AiProofAnalysis, String> {
    let path = safe_proof_path(uploads_dir, filename)
        .ok_or_else(|| "ruta de imagen inválida".to_string())?;
    let bytes = tokio::fs::read(&path)
        .await
        .map_err(|e| format!("no se pudo leer la imagen: {e}"))?;

    let extraction = match analyze_receipt(
        api_key,
        api_base,
        model,
        mime,
        &bytes,
        declared_amount,
        declared_date,
        today,
        channel,
    )
    .await
    {
        Ok(ext) => ext,
        Err(err) => {
            tracing::warn!(proof_id, %err, "falló el análisis de visión IA");
            let fallback = AiProofAnalysis {
                status: "error".into(),
                summary: "No se pudo analizar automáticamente; revisa la captura manualmente."
                    .into(),
                alerts: vec![format!("Error de análisis IA: {err}")],
                ..Default::default()
            };
            let _ = with_db(state, {
                let fallback = fallback.clone();
                move |db| {
                    ProofRepository::new(db.connection())
                        .update_ai_analysis(proof_id, &fallback)?;
                    Ok(())
                }
            })
            .await;
            return Err(err);
        }
    };

    let sha_owned = sha256.to_string();
    let ref_owned = extraction.referencia.clone();
    let (dup_hash, dup_ref) = with_db(state, move |db| {
        let repo = ProofRepository::new(db.connection());
        let h = repo.find_duplicate_hash(&sha_owned, proof_id)?;
        let r = if ref_owned.trim().is_empty() {
            None
        } else {
            repo.find_duplicate_reference(&ref_owned, proof_id)?
        };
        Ok((h, r))
    })
    .await
    .map_err(|e| e.to_string())?;

    let analysis = cross_check_extraction(
        &extraction,
        &CrossCheckContext {
            declared_amount,
            declared_date,
            client_phone,
            expected_recipient,
            duplicate_hash_proof_id: dup_hash,
            duplicate_ref_proof_id: dup_ref,
        },
    );

    with_db(state, {
        let analysis = analysis.clone();
        move |db| {
            ProofRepository::new(db.connection()).update_ai_analysis(proof_id, &analysis)?;
            Ok(())
        }
    })
    .await
    .map_err(|e| e.to_string())?;

    Ok(analysis)
}

// =========================================================================
// Panel de administración: cola de comprobantes y confirmación en 1 toque
// =========================================================================

fn proof_to_json(proof: &PaymentProof) -> serde_json::Value {
    let prefill_amount = proof.ai_amount.unwrap_or(proof.declared_amount);
    json!({
        "id": proof.id,
        "loan_id": proof.loan_id,
        "client_id": proof.client_id,
        "client_name": proof.client_name,
        "client_phone": proof.client_phone,
        "declared_amount": proof.declared_amount.to_string(),
        "declared_date": proof.declared_date.to_string(),
        "prefill_amount": prefill_amount.value().round_dp(0).to_string(),
        "channel": proof.channel,
        "declared_reference": proof.declared_reference,
        "status": proof.status,
        "ai_status": proof.ai_status,
        "ai_confidence": proof.ai_confidence,
        "ai_amount": proof.ai_amount.map(|m| m.to_string()),
        "ai_date": proof.ai_date,
        "ai_bank": proof.ai_bank,
        "ai_reference": proof.ai_reference,
        "ai_sender": proof.ai_sender,
        "ai_recipient": proof.ai_recipient,
        "ai_summary": proof.ai_summary,
        "ai_alerts": proof.ai_alerts,
        "created_payment_id": proof.created_payment_id,
        "admin_notes": proof.admin_notes,
        "created_at": proof.created_at,
        "resolved_at": proof.resolved_at,
    })
}

/// GET /comprobantes
pub async fn admin_list(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<ProofsQuery>,
) -> Result<Html<String>, WebError> {
    let filter = query
        .estado
        .as_deref()
        .map(str::trim)
        .filter(|v| matches!(*v, "pendiente" | "aprobado" | "rechazado"))
        .map(String::from);

    let (proofs, pending_count) = with_db(&state, {
        let filter = filter.clone();
        move |db| {
            let repo = ProofRepository::new(db.connection());
            let items = repo.list_by_status(filter.as_deref(), 100)?;
            let pending = repo.count_pending()?;
            Ok((items, pending))
        }
    })
    .await?;

    let rows: Vec<_> = proofs.iter().map(proof_to_json).collect();
    render(
        &state.templates,
        "proofs/list.html",
        json!({
            "current": "/comprobantes",
            "is_admin": user.is_admin,
            "username": user.username,
            "proofs": rows,
            "pending_count": pending_count,
            "estado": filter.unwrap_or_default(),
            "ai_configured": state.config.vision_api_key.is_some(),
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// GET /comprobantes/{id}/imagen (requiere sesión autenticada)
pub async fn serve_image(
    State(state): State<AppState>,
    Path(id): Path<i64>,
) -> Result<Response, WebError> {
    let proof = with_db(&state, move |db| {
        Ok(ProofRepository::new(db.connection()).get_by_id(id)?)
    })
    .await?
    .ok_or(WebError::NotFound)?;

    let path = safe_proof_path(&state.config.uploads_dir, &proof.image_filename)
        .ok_or(WebError::NotFound)?;
    let bytes = tokio::fs::read(&path)
        .await
        .map_err(|_| WebError::NotFound)?;

    let mut response = (StatusCode::OK, bytes).into_response();
    let headers = response.headers_mut();
    let safe_mime: &'static str = match proof.image_mime.as_str() {
        "image/jpeg" => "image/jpeg",
        "image/png" => "image/png",
        "image/webp" => "image/webp",
        _ => "application/octet-stream",
    };
    headers.insert(CONTENT_TYPE, HeaderValue::from_static(safe_mime));
    headers.insert(CONTENT_DISPOSITION, HeaderValue::from_static("inline"));
    headers.insert(
        CONTENT_SECURITY_POLICY,
        HeaderValue::from_static("default-src 'none'; sandbox"),
    );
    headers.insert(CACHE_CONTROL, HeaderValue::from_static("private, no-store"));
    headers.insert(X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"));
    Ok(response)
}

/// POST /comprobantes/{id}/aprobar (confirmación en 1 toque → registra abono real)
pub async fn approve(
    State(state): State<AppState>,
    Path(id): Path<i64>,
    Form(form): Form<ApproveProofForm>,
) -> Result<Response, WebError> {
    let Some(amount) = parse_amount(&form.monto).filter(|d| *d > Decimal::ZERO) else {
        return Ok(proofs_back(
            false,
            "El monto para confirmar debe ser mayor a cero.",
        ));
    };
    let Ok(date) = NaiveDate::parse_from_str(form.fecha.trim(), "%Y-%m-%d") else {
        return Ok(proofs_back(false, "La fecha del abono no es válida."));
    };
    let now = state.now();
    let today = state.today();
    let admin_notes = form.notas_admin.unwrap_or_default().trim().to_string();

    let result = with_db(&state, move |db| {
        let conn = db.connection();
        let repo = ProofRepository::new(conn);
        let Some(proof) = repo.get_by_id(id)? else {
            return Err(WebError::NotFound);
        };
        if proof.status != "pendiente" {
            return Err(WebError::App(loan_app::AppError::Business(
                "Este comprobante ya fue resuelto anteriormente.".into(),
            )));
        }

        let mut payment_notes = format!("Comprobante #{id} ({})", proof.channel);
        if !proof.ai_reference.is_empty() {
            payment_notes.push_str(&format!(" · Ref {}", proof.ai_reference));
        } else if !proof.declared_reference.is_empty() {
            payment_notes.push_str(&format!(" · Ref {}", proof.declared_reference));
        }
        if !admin_notes.is_empty() {
            payment_notes.push_str(&format!(" · {admin_notes}"));
        }

        let payment_id = PaymentService::register(
            conn,
            &RegisterPaymentInput {
                loan_id: proof.loan_id,
                amount,
                date,
                notes: payment_notes.chars().take(480).collect(),
            },
            today,
        )?;

        let resolved = repo.resolve(id, "aprobado", &admin_notes, Some(payment_id), now)?;
        if !resolved {
            return Err(WebError::App(loan_app::AppError::Business(
                "El comprobante ya fue procesado por otra petición.".into(),
            )));
        }
        let _ = LogRepository::new(conn).append(
            "COMPROBANTE_APROBADO",
            &format!(
                "Comprobante #{id} aprobado → Abono #{payment_id} en préstamo #{} (${})",
                proof.loan_id,
                format_amount(amount)
            ),
            None,
        );
        Ok((payment_id, proof.loan_id))
    })
    .await;

    match result {
        Ok((payment_id, loan_id)) => Ok(proofs_back(
            true,
            &format!(
                "Comprobante #{id} aprobado · Abono #{payment_id} registrado en crédito #{loan_id}."
            ),
        )),
        Err(WebError::NotFound) => Err(WebError::NotFound),
        Err(error) => Ok(proofs_back(false, &error.user_message())),
    }
}

/// POST /comprobantes/{id}/rechazar
pub async fn reject(
    State(state): State<AppState>,
    Path(id): Path<i64>,
    Form(form): Form<RejectProofForm>,
) -> Result<Response, WebError> {
    let now = state.now();
    let notes = form
        .notas_admin
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
        .unwrap_or("No pudimos verificar el comprobante. Por favor envíalo nuevamente.")
        .to_string();

    let resolved = with_db(&state, move |db| {
        let conn = db.connection();
        let ok = ProofRepository::new(conn).resolve(id, "rechazado", &notes, None, now)?;
        if ok {
            let _ = LogRepository::new(conn).append(
                "COMPROBANTE_RECHAZADO",
                &format!("Comprobante #{id} rechazado: {notes}"),
                None,
            );
        }
        Ok(ok)
    })
    .await?;

    if resolved {
        Ok(proofs_back(true, &format!("Comprobante #{id} rechazado.")))
    } else {
        Ok(proofs_back(
            false,
            "El comprobante no existe o ya fue resuelto.",
        ))
    }
}

/// POST /comprobantes/{id}/analizar (re-análisis IA bajo demanda)
pub async fn reanalyze(
    State(state): State<AppState>,
    Path(id): Path<i64>,
) -> Result<Response, WebError> {
    let Some(api_key) = state.config.vision_api_key.clone() else {
        return Ok(proofs_back(
            false,
            "Configura SUBQ_API_KEY (o GEMINI_API_KEY) en el servidor para habilitar el análisis IA.",
        ));
    };
    let proof = with_db(&state, move |db| {
        Ok(ProofRepository::new(db.connection()).get_by_id(id)?)
    })
    .await?
    .ok_or(WebError::NotFound)?;

    match run_vision_pipeline(
        &state,
        &api_key,
        state.config.vision_api_base.as_deref(),
        &state.config.vision_model,
        state.config.expected_recipient.as_deref(),
        &state.config.uploads_dir,
        proof.id,
        &proof.image_filename,
        &proof.image_mime,
        &proof.image_sha256,
        proof.declared_amount,
        proof.declared_date,
        state.today(),
        &proof.channel,
        proof.client_phone.as_deref(),
    )
    .await
    {
        Ok(_) => Ok(proofs_back(
            true,
            &format!("Análisis IA actualizado para el comprobante #{id}."),
        )),
        Err(err) => Ok(proofs_back(
            false,
            &format!("No se pudo analizar con IA: {err}"),
        )),
    }
}
