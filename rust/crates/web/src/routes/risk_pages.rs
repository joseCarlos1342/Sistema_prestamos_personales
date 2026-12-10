//! Panel de riesgo: evaluación por lote y clasificación.

use axum::Extension;
use axum::extract::State;
use axum::response::Html;
use loan_app::risk_service::RiskService;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Máximo de préstamos mostrados en el panel.
const MAX_ROWS: usize = 300;

/// GET /riesgo
pub async fn panel(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    let reference = state.today();
    let (items, counts) = with_db(&state, move |db| {
        let results = RiskService::evaluate_batch(db.connection(), None, reference)?;
        let counts = RiskService::risk_counts(db.connection(), reference)?;
        Ok((results, counts))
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
        }),
    )
}
