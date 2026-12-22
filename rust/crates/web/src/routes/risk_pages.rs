//! Panel de riesgo: evaluación por lote, política de cupo y recálculo masivo.

use axum::Extension;
use axum::extract::{Form, Query, State};
use axum::response::{Html, IntoResponse, Redirect, Response};
use loan_app::risk_service::RiskService;
use loan_domain::scoring::CreditPolicy;
use serde::Deserialize;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Máximo de préstamos mostrados en el panel.
const MAX_ROWS: usize = 300;

/// Mensajes de retorno del panel de riesgo.
#[derive(Debug, Default, Deserialize)]
pub struct RiskQuery {
    pub ok: Option<String>,
    pub error: Option<String>,
}

/// Formulario de política de puntaje y cupo sugerido (`config_riesgo`).
#[derive(Debug, Deserialize)]
pub struct RiskPolicyForm {
    pub dias_mora_bloqueo: String,
    pub max_prestamos_activos: String,
    pub pct_amortizacion_primer_credito: String,
    pub dias_pausa_refinanciamiento: String,
    pub multiplicador_maximo: String,
    pub tope_maximo_cliente: String,
    pub multiplo_redondeo: String,
}

fn risk_redirect(ok: bool, message: &str) -> Response {
    let key = if ok { "ok" } else { "error" };
    Redirect::to(&format!(
        "/riesgo?{key}={}",
        crate::routes::loan_pages::encode_query_public(message)
    ))
    .into_response()
}

/// GET /riesgo
pub async fn panel(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<RiskQuery>,
) -> Result<Html<String>, WebError> {
    let reference = state.today();
    let (items, counts, policy) = with_db(&state, move |db| {
        let results = RiskService::evaluate_batch(db.connection(), None, reference)?;
        let counts = RiskService::risk_counts(db.connection(), reference)?;
        let policy = RiskService::load_policy(db.connection());
        Ok((results, counts, policy))
    })
    .await?;

    let rows: Vec<_> = items
        .iter()
        .take(MAX_ROWS)
        .map(|item| {
            json!({
                "id": item.loan.id,
                "client": item.loan.client_name,
                "status": item.loan.status.as_db(),
                "level": item.result.level.as_db(),
                "probability": item.result.default_probability,
                "score": item.result.score,
                "reason": item.result.reason,
                "days_overdue": item.balance.days_overdue,
                "pending": item.balance.total().to_string(),
                "capital": item.balance.capital_pending.to_string(),
                "interest": item.balance.current_interest.to_string(),
            })
        })
        .collect();
    render(
        &state.templates,
        "risk/panel.html",
        json!({
            "current": "/riesgo",
            "is_admin": user.is_admin,
            "rows": rows,
            "low": counts.low,
            "medium": counts.medium,
            "high": counts.high,
            "total": counts.total,
            "truncated": counts.total > MAX_ROWS as i64,
            "policy": {
                "max_overdue_days_block": policy.max_overdue_days_block,
                "max_active_loans": policy.max_active_loans,
                "first_loan_min_amortization_pct": policy.first_loan_min_amortization_pct,
                "refinance_freeze_days": policy.refinance_freeze_days,
                "max_multiplier": format!("{:.2}", policy.max_multiplier),
                "global_client_cap": policy.global_client_cap.round() as i64,
                "rounding_step": policy.rounding_step.round() as i64,
            },
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// POST /riesgo/politica (solo admin)
pub async fn save_policy(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Form(form): Form<RiskPolicyForm>,
) -> Result<Response, WebError> {
    let parse_u32 = |raw: &str, label: &str| -> Result<u32, String> {
        raw.trim()
            .parse::<u32>()
            .map_err(|_| format!("{label} debe ser un entero válido"))
    };
    let parse_f64 = |raw: &str, label: &str| -> Result<f64, String> {
        let cleaned = raw.trim().replace(',', ".");
        cleaned
            .parse::<f64>()
            .ok()
            .filter(|v| v.is_finite() && *v >= 0.0)
            .ok_or_else(|| format!("{label} debe ser un número válido"))
    };

    let policy = (|| -> Result<CreditPolicy, String> {
        let max_overdue_days_block = parse_u32(&form.dias_mora_bloqueo, "Días de mora")?.max(1);
        let max_active_loans =
            parse_u32(&form.max_prestamos_activos, "Máx. préstamos activos")?.max(1);
        let first_loan_min_amortization_pct =
            parse_u32(&form.pct_amortizacion_primer_credito, "% primer crédito")?.clamp(1, 100);
        let refinance_freeze_days = i64::from(parse_u32(
            &form.dias_pausa_refinanciamiento,
            "Días pausa refinanciamiento",
        )?);
        let max_multiplier = parse_f64(&form.multiplicador_maximo, "Multiplicador máximo")?;
        if !(1.0..=3.0).contains(&max_multiplier) {
            return Err("El multiplicador máximo debe estar entre 1.0 y 3.0".into());
        }
        let global_client_cap = parse_f64(&form.tope_maximo_cliente, "Tope máximo")?;
        let rounding_step = parse_f64(&form.multiplo_redondeo, "Múltiplo de redondeo")?;
        if rounding_step < 1_000.0 {
            return Err("El múltiplo de redondeo debe ser al menos $1.000".into());
        }
        Ok(CreditPolicy {
            max_overdue_days_block,
            max_active_loans,
            first_loan_min_amortization_pct,
            refinance_freeze_days,
            max_multiplier,
            global_client_cap,
            min_suggested_amount: rounding_step,
            rounding_step,
        })
    })();

    let policy = match policy {
        Ok(value) => value,
        Err(message) => return Ok(risk_redirect(false, &message)),
    };
    let today = state.today();
    with_db(&state, move |db| {
        RiskService::save_policy(db.connection(), &policy, today)?;
        Ok(())
    })
    .await?;
    Ok(risk_redirect(
        true,
        "Política de riesgo y cupos actualizada",
    ))
}

/// POST /riesgo/recalcular (solo admin)
pub async fn recalculate_all(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    let today = state.today();
    let updated = with_db(&state, move |db| {
        Ok(RiskService::recalculate_all(db.connection(), today)?)
    })
    .await?;
    Ok(risk_redirect(
        true,
        &format!("Puntajes recalculados con motor v2: {updated} cliente(s) actualizado(s)"),
    ))
}
