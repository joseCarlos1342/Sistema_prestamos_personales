//! Endpoints JSON de salud y diagnóstico.

use axum::Json;
use axum::extract::{Extension, Path, Query, State};
use axum::http::StatusCode;
use chrono::NaiveDate;
use loan_app::loan_service::LoanService;
use loan_app::payment_service::{PaymentService, RegisterPaymentInput};
use loan_app::statistics_service::StatisticsService;
use loan_domain::entities::LoanStatus;
use loan_storage::loan_repo::{LoanFilter, LoanOrder};
use rust_decimal::Decimal;
use serde::Deserialize;
use serde_json::{Value, json};

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};

/// GET /api/ping — health-check público (verifica también la BD).
pub async fn ping(State(state): State<AppState>) -> Result<Json<Value>, WebError> {
    with_db(&state, |db| {
        db.connection()
            .query_row("SELECT 1", [], |row| row.get::<_, i64>(0))
            .map_err(WebError::from)?;
        Ok(())
    })
    .await?;
    Ok(Json(json!({
        "status": "ok",
        "runtime": "rust",
        "time": chrono::Utc::now().to_rfc3339(),
    })))
}

/// GET /api/dashboard-stats — estadísticas rápidas del dashboard.
pub async fn dashboard_stats(State(state): State<AppState>) -> Result<Json<Value>, WebError> {
    let reference = state.today();
    let data = with_db(&state, move |db| {
        let kpis = StatisticsService::kpis(db.connection(), reference)?;
        let top = StatisticsService::top_clients(db.connection(), 1)?;
        Ok((kpis, top))
    })
    .await?;
    let (kpis, top) = data;
    Ok(Json(json!({
        "prestamos_activos": kpis.active_loans_with_balance,
        "total_inversion": kpis.total_investment.to_string(),
        "cliente_destacado": top.first().map(|client| client.client.clone()).unwrap_or_else(|| "N/A".into()),
    })))
}

/// GET /api/cliente/{nombre}/tendencias — evolución de abonos (6 meses).
pub async fn client_trends(
    State(state): State<AppState>,
    Path(name): Path<String>,
) -> Result<Json<Value>, WebError> {
    let rows = with_db(&state, move |db| {
        let mut statement = db.connection().prepare(
            "SELECT strftime('%Y-%m', a.fecha) AS mes, SUM(a.monto)
             FROM abonos a JOIN prestamos p ON a.prestamo_id = p.id
             WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?1)
             GROUP BY mes ORDER BY mes DESC LIMIT 6",
        )?;
        let rows = statement
            .query_map([&name], |row| {
                Ok((row.get::<_, String>(0)?, row.get::<_, f64>(1)?))
            })?
            .collect::<Result<Vec<_>, _>>()?;
        Ok(rows)
    })
    .await?;
    // Como el original: orden ascendente para el gráfico.
    let months: Vec<String> = rows.iter().rev().map(|row| row.0.clone()).collect();
    let amounts: Vec<f64> = rows.iter().rev().map(|row| row.1).collect();
    let punctuality = vec![100; months.len()];
    Ok(Json(json!({
        "evolucion_abonos": { "meses": months, "montos": amounts },
        "puntualidad": { "meses": months, "porcentajes": punctuality },
    })))
}

/// Paginación de la API offline.
#[derive(Debug, Default, Deserialize)]
pub struct OfflineQuery {
    #[serde(default)]
    pub limit: Option<i64>,
    #[serde(default)]
    pub offset: Option<i64>,
}

/// GET /offline/loans — préstamos activos con saldo para uso offline.
pub async fn offline_loans(
    State(state): State<AppState>,
    Query(query): Query<OfflineQuery>,
) -> Result<Json<Value>, WebError> {
    let today = state.today();
    let limit = query.limit.unwrap_or(500).clamp(1, 1000);
    let offset = query.offset.unwrap_or(0).max(0);
    let (loans, total) = with_db(&state, move |db| {
        let filter = LoanFilter {
            status: Some(LoanStatus::Active),
            limit,
            offset,
            order: LoanOrder::RecentFirst,
            ..Default::default()
        };
        let items = LoanService::list_with_balances(db.connection(), &filter, today)?;
        let total: i64 = db.connection().query_row(
            "SELECT COUNT(*) FROM prestamos WHERE estado = 'activo'",
            [],
            |row| row.get(0),
        )?;
        Ok((items, total))
    })
    .await?;
    let data: Vec<Value> = loans
        .iter()
        .map(|item| {
            json!({
                "id": item.loan.id,
                "nombre_cliente": item.loan.client_name,
                "monto": item.loan.principal.to_string(),
                "interes": item.loan.monthly_rate.value().to_string(),
                "fecha": item.loan.start_date.to_string(),
                "fecha_vencimiento": item.loan.due_date.map(|date| date.to_string()),
                "frecuencia_pago": item.loan.frequency.as_db(),
                "cuotas": item.loan.installments.unwrap_or(0),
                "saldo_pendiente": item.balance.total().to_string(),
                "estado": "activo",
                "observaciones": item.loan.notes,
            })
        })
        .collect();
    let count = data.len() as i64;
    Ok(Json(json!({
        "success": true,
        "version": chrono::Utc::now().to_rfc3339(),
        "loans": data,
        "count": count,
        "total": total,
        "offset": offset,
        "limit": limit,
        "has_more": offset + count < total,
    })))
}

/// GET /offline/clients — clientes con préstamos activos (paginado).
pub async fn offline_clients(
    State(state): State<AppState>,
    Query(query): Query<OfflineQuery>,
) -> Result<Json<Value>, WebError> {
    let limit = query.limit.unwrap_or(500).clamp(1, 1000);
    let offset = query.offset.unwrap_or(0).max(0);
    let (clients, total) = with_db(&state, move |db| {
        let total: i64 = db.connection().query_row(
            "SELECT COUNT(DISTINCT c.id) FROM clientes c
             WHERE c.nombre IN (SELECT nombre_cliente FROM prestamos WHERE estado = 'activo')",
            [],
            |row| row.get(0),
        )?;
        let mut statement = db.connection().prepare(
            "SELECT DISTINCT c.id, c.nombre, c.puntaje_crediticio, c.categoria_riesgo
             FROM clientes c
             WHERE c.nombre IN (SELECT nombre_cliente FROM prestamos WHERE estado = 'activo')
             ORDER BY c.nombre LIMIT ?1 OFFSET ?2",
        )?;
        let rows = statement
            .query_map([limit, offset], |row| {
                Ok(json!({
                    "id": row.get::<_, i64>(0)?,
                    "nombre": row.get::<_, String>(1)?,
                    "puntaje": row.get::<_, Option<i64>>(2)?.unwrap_or(500),
                    "categoria": row.get::<_, Option<String>>(3)?.unwrap_or_else(|| "MEDIO".into()),
                }))
            })?
            .collect::<Result<Vec<_>, _>>()?;
        Ok((rows, total))
    })
    .await?;
    let count = clients.len() as i64;
    Ok(Json(json!({
        "success": true,
        "version": chrono::Utc::now().to_rfc3339(),
        "clients": clients,
        "count": count,
        "total": total,
        "offset": offset,
        "limit": limit,
        "has_more": offset + count < total,
    })))
}

/// GET /offline/sync-status — versión y conteos de datos.
pub async fn offline_sync_status(State(state): State<AppState>) -> Result<Json<Value>, WebError> {
    let (loans, clients) = with_db(&state, |db| {
        let loans: i64 = db.connection().query_row(
            "SELECT COUNT(*) FROM prestamos WHERE estado = 'activo'",
            [],
            |row| row.get(0),
        )?;
        let clients: i64 =
            db.connection()
                .query_row("SELECT COUNT(*) FROM clientes", [], |row| row.get(0))?;
        Ok((loans, clients))
    })
    .await?;
    Ok(Json(json!({
        "success": true,
        "server_time": chrono::Utc::now().to_rfc3339(),
        "data_counts": { "loans": loans, "clients": clients },
    })))
}

/// Préstamo creado offline.
#[derive(Debug, Deserialize)]
pub struct OfflineLoanForm {
    pub nombre_cliente: String,
    pub monto: String,
    pub interes: String,
    pub fecha: String,
    #[serde(default)]
    pub cuotas: Option<i64>,
    #[serde(default)]
    pub frecuencia_pago: Option<String>,
    #[serde(default)]
    pub fecha_vencimiento: Option<String>,
    #[serde(default)]
    pub observaciones: Option<String>,
    /// Identificador generado por el cliente offline (idempotencia).
    #[serde(default)]
    pub offline_id: Option<String>,
}

/// Abono registrado offline.
#[derive(Debug, Deserialize)]
pub struct OfflinePaymentForm {
    pub prestamo_id: i64,
    pub monto: String,
    #[serde(default)]
    pub fecha: Option<String>,
    #[serde(default)]
    pub observaciones: Option<String>,
    #[serde(default)]
    pub offline_id: Option<String>,
}

/// Clave de idempotencia del cliente o, si no la envía, derivada del
/// contenido para que un reintento de la misma operación no la duplique.
/// Incluye el usuario: dos operadores con el mismo `offline_id` no colisionan.
fn offline_key(offline_id: Option<&str>, scope: &str, user_id: i64, content: &str) -> String {
    match offline_id.map(str::trim).filter(|value| !value.is_empty()) {
        Some(id) => format!("offline:{scope}:{user_id}:{id}"),
        None => {
            use sha2::{Digest, Sha256};
            let digest = Sha256::digest(format!("{scope}:{user_id}:{content}").as_bytes());
            format!("offline:{scope}:{}", hex::encode(&digest[..16]))
        }
    }
}

fn offline_error(status: StatusCode, message: &str) -> (StatusCode, Json<Value>) {
    (status, Json(json!({ "success": false, "error": message })))
}

/// Código HTTP de un fallo al sincronizar offline: los errores de negocio se
/// descartan en el cliente (4xx) y los internos se reintentan (5xx, OFF-03).
fn offline_status(error: &WebError) -> StatusCode {
    match error {
        WebError::App(loan_app::AppError::Domain(_)) => StatusCode::BAD_REQUEST,
        _ => error.status(),
    }
}

fn parse_offline_amount(text: &str, field: &str) -> Result<Decimal, String> {
    loan_app::format::parse_amount(text).ok_or_else(|| format!("{field} no es un número válido"))
}

/// POST /offline/sync/loan — crea un préstamo encolado sin conexión.
pub async fn offline_sync_loan(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Json(form): Json<OfflineLoanForm>,
) -> (StatusCode, Json<Value>) {
    let amount = match parse_offline_amount(&form.monto, "El monto") {
        Ok(value) => value,
        Err(message) => return offline_error(StatusCode::BAD_REQUEST, &message),
    };
    // Igual que el original: >1 se interpreta como porcentaje, <=1 fracción.
    let rate = match parse_offline_amount(&form.interes, "La tasa") {
        Ok(value) => {
            if value > Decimal::ONE {
                value / Decimal::ONE_HUNDRED
            } else {
                value
            }
        }
        Err(message) => return offline_error(StatusCode::BAD_REQUEST, &message),
    };
    let start = match NaiveDate::parse_from_str(form.fecha.trim(), "%Y-%m-%d") {
        Ok(date) => date,
        Err(_) => return offline_error(StatusCode::BAD_REQUEST, "La fecha no es válida"),
    };
    let due_date = match form
        .fecha_vencimiento
        .as_deref()
        .map(str::trim)
        .filter(|value| !value.is_empty())
    {
        Some(value) => match NaiveDate::parse_from_str(value, "%Y-%m-%d") {
            Ok(date) => Some(date),
            Err(_) => {
                return offline_error(StatusCode::BAD_REQUEST, "El vencimiento no es válido");
            }
        },
        None => None,
    };
    let key = offline_key(
        form.offline_id.as_deref(),
        "loan",
        user.user_id,
        &format!(
            "{}|{}|{}|{}|{:?}|{}",
            form.nombre_cliente.trim(),
            amount,
            rate,
            start,
            form.cuotas,
            form.observaciones.as_deref().unwrap_or("")
        ),
    );
    let input = loan_app::loan_service::CreateLoanInput {
        client_name: form.nombre_cliente,
        principal: amount,
        monthly_rate: rate,
        start_date: start,
        notes: form.observaciones.unwrap_or_default(),
        installments: form.cuotas.filter(|value| *value > 0),
        frequency: form.frecuencia_pago.unwrap_or_else(|| "mensual".into()),
        due_date,
    };
    let key_for_db = key.clone();
    let offline_id = form_id(&key).to_string();
    let result = with_db(&state, move |db| {
        let key = key_for_db;
        let conn = db.connection();
        use rusqlite::OptionalExtension;
        if let Some((scope, result_id)) = conn
            .query_row(
                "SELECT scope, result_id FROM idempotency_keys WHERE key = ?1",
                [&key],
                |row| Ok((row.get::<_, String>(0)?, row.get::<_, Option<i64>>(1)?)),
            )
            .optional()?
        {
            if scope != "loan" {
                return Err(loan_app::AppError::Business(
                    "clave offline reutilizada para otra operación".into(),
                )
                .into());
            }
            if let Some(loan_id) = result_id {
                return Ok(loan_id);
            }
        }
        let loan_id = LoanService::create(conn, &input)?;
        conn.execute(
            "INSERT INTO idempotency_keys (key, scope, result_id)
             VALUES (?1, 'loan', ?2)
             ON CONFLICT(key) DO UPDATE SET result_id = excluded.result_id",
            rusqlite::params![key, loan_id],
        )
        .map_err(WebError::from)?;
        Ok(loan_id)
    })
    .await;
    match result {
        Ok(loan_id) => (
            StatusCode::OK,
            Json(json!({ "success": true, "loan_id": loan_id, "offline_id": offline_id })),
        ),
        Err(error) => offline_error(offline_status(&error), &error.user_message()),
    }
}

fn form_id(key: &str) -> &str {
    key.rsplit(':').next().unwrap_or(key)
}

/// POST /offline/sync/payment — registra un abono encolado sin conexión.
pub async fn offline_sync_payment(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Json(form): Json<OfflinePaymentForm>,
) -> (StatusCode, Json<Value>) {
    let amount = match parse_offline_amount(&form.monto, "El monto") {
        Ok(value) => value,
        Err(message) => return offline_error(StatusCode::BAD_REQUEST, &message),
    };
    let today = state.today();
    let date = match form
        .fecha
        .as_deref()
        .map(str::trim)
        .filter(|value| !value.is_empty())
    {
        Some(value) => match NaiveDate::parse_from_str(value, "%Y-%m-%d") {
            Ok(date) => date,
            Err(_) => return offline_error(StatusCode::BAD_REQUEST, "La fecha no es válida"),
        },
        None => today,
    };
    let key = offline_key(
        form.offline_id.as_deref(),
        "payment",
        user.user_id,
        &format!(
            "{}|{}|{}|{}",
            form.prestamo_id,
            amount,
            date,
            form.observaciones.as_deref().unwrap_or("")
        ),
    );
    let offline_id = form_id(&key).to_string();
    let input = RegisterPaymentInput {
        loan_id: form.prestamo_id,
        amount,
        date,
        notes: form
            .observaciones
            .unwrap_or_else(|| "Sincronizado desde modo offline".into()),
    };
    let result = with_db(&state, move |db| {
        Ok(PaymentService::register_idempotent(
            db.connection(),
            &input,
            today,
            Some(&key),
        )?)
    })
    .await;
    match result {
        Ok(payment_id) => (
            StatusCode::OK,
            Json(json!({ "success": true, "payment_id": payment_id, "offline_id": offline_id })),
        ),
        Err(error) => offline_error(offline_status(&error), &error.user_message()),
    }
}
