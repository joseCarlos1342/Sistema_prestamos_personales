//! Página principal autenticada con métricas reales del negocio.

use axum::Extension;
use axum::extract::State;
use axum::response::Html;
use rusqlite::OptionalExtension;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;
use loan_app::dashboard_service::DashboardService;

/// GET / (requiere sesión)
pub async fn index(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let (metrics, earnings, recent_clients, pending_requests, pending_proofs) =
        with_db(&state, move |db| {
            let metrics = DashboardService::metrics(db.connection(), today, 7, 5)?;
            let earnings = loan_storage::payment_repo::PaymentRepository::new(db.connection())
                .monthly_earnings(6, today)?;
            // Cliente de cada abono reciente para enlazar al perfil.
            let recent_clients: Vec<Option<String>> = metrics
                .recent_payments
                .iter()
                .map(|payment| {
                    db.connection()
                        .query_row(
                            "SELECT nombre_cliente FROM prestamos WHERE id = ?1",
                            [payment.loan_id],
                            |row| row.get(0),
                        )
                        .optional()
                        .unwrap_or(None)
                })
                .collect();
            let pending_requests =
                loan_storage::portal_repo::PortalRepository::new(db.connection())
                    .count_pending_requests()
                    .unwrap_or(0);
            let pending_proofs = loan_storage::proof_repo::ProofRepository::new(db.connection())
                .count_pending()
                .unwrap_or(0);
            Ok((
                metrics,
                earnings,
                recent_clients,
                pending_requests,
                pending_proofs,
            ))
        })
        .await?;

    let max_earning = earnings
        .iter()
        .map(|entry| entry.amount.value())
        .max()
        .filter(|value| *value > rust_decimal::Decimal::ZERO);
    let earnings_json: Vec<_> = earnings
        .iter()
        .map(|entry| {
            let percent = match max_earning {
                Some(max) => {
                    (entry.amount.value() / max * rust_decimal::Decimal::ONE_HUNDRED).round()
                }
                None => rust_decimal::Decimal::ZERO,
            };
            json!({
                "month": entry.month,
                "amount": entry.amount.to_string(),
                "percent": percent.to_string(),
            })
        })
        .collect();

    let upcoming: Vec<_> = metrics
        .upcoming_due
        .iter()
        .map(|item| {
            json!({
                "loan_id": item.loan_id,
                "client_name": item.client_name,
                "due_date": item.due_date.to_string(),
                "days": item.days_from_reference,
                "days_abs": item.days_from_reference.abs(),
                "pending": item.balance.total().to_string(),
            })
        })
        .collect();
    let recent: Vec<_> = metrics
        .recent_payments
        .iter()
        .zip(recent_clients)
        .map(|(payment, client)| {
            json!({
                "date": payment.date.to_string(),
                "loan_id": payment.loan_id,
                "amount": payment.amount.to_string(),
                "kind": payment.kind.as_db(),
                "client": client,
            })
        })
        .collect();

    render(
        &state.templates,
        "dashboard.html",
        json!({
            "current": "/",
            "is_admin": user.is_admin,
            "username": user.username,
            "active_loans": metrics.active_loans,
            "paid_loans": metrics.paid_loans,
            "overdue_loans": metrics.overdue_loans,
            "total_lent": metrics.total_lent.to_string(),
            "active_portfolio": metrics.active_portfolio.to_string(),
            "total_pending": metrics.total_pending.to_string(),
            "recovered_capital": metrics.recovered_capital.to_string(),
            "interest_collected": metrics.interest_collected.to_string(),
            "upcoming": upcoming,
            "recent_payments": recent,
            "earnings": earnings_json,
            "pending_requests": pending_requests,
            "pending_proofs": pending_proofs,
        }),
    )
}
