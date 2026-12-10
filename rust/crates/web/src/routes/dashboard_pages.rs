//! Calendario de pagos, centro de alertas, búsqueda y fragmentos HTMX.

use axum::Extension;
use axum::Json;
use axum::extract::{Query, State};
use axum::response::Html;
use chrono::{Datelike, NaiveDate};
use loan_app::statistics_service::StatisticsService;
use serde::Deserialize;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Query del calendario.
#[derive(Debug, Default, Deserialize)]
pub struct CalendarQuery {
    /// Mes en formato `YYYY-MM` (por defecto el actual).
    pub mes: Option<String>,
}

/// GET /calendario
pub async fn calendar(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<CalendarQuery>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let month = query
        .mes
        .as_deref()
        .and_then(|value| NaiveDate::parse_from_str(&format!("{value}-01"), "%Y-%m-%d").ok())
        .unwrap_or_else(|| {
            NaiveDate::from_ymd_opt(today.year(), today.month(), 1).unwrap_or(today)
        });
    let next_month = loan_domain::dates::add_months(month, 1);
    let previous_month = loan_domain::dates::add_months(month, -1);

    let (upcoming, overdue) = with_db(&state, move |db| {
        Ok(StatisticsService::due_alerts(db.connection(), today, 3650)?)
    })
    .await?;

    let month_end = next_month - chrono::Duration::days(1);
    let in_range = |date: NaiveDate| date >= month && date < next_month;
    let to_json = |alert: &loan_app::statistics_service::DueAlert, overdue: bool| {
        json!({
            "loan_id": alert.loan_id,
            "client": alert.client,
            "due_date": alert.due_date.to_string(),
            "days": alert.days,
            "days_abs": alert.days.abs(),
            "pending": alert.pending.to_string(),
            "overdue": overdue,
        })
    };
    let month_items: Vec<_> = upcoming
        .iter()
        .chain(overdue.iter())
        .filter(|alert| in_range(alert.due_date))
        .map(|alert| to_json(alert, alert.days < 0))
        .collect();

    render(
        &state.templates,
        "calendar/index.html",
        json!({
            "current": "/calendario",
            "is_admin": user.is_admin,
            "month_label": month.format("%Y-%m").to_string(),
            "month_start": month.to_string(),
            "month_end": month_end.to_string(),
            "previous_month": previous_month.format("%Y-%m").to_string(),
            "next_month": next_month.format("%Y-%m").to_string(),
            "items": month_items,
            "overdue_total": overdue.len(),
            "upcoming_total": upcoming.len(),
        }),
    )
}

/// GET /alertas
pub async fn alerts(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let data = with_db(&state, move |db| {
        let (upcoming, overdue) = StatisticsService::due_alerts(db.connection(), today, 7)?;
        let kpis = StatisticsService::alert_kpis(db.connection(), today)?;
        Ok((upcoming, overdue, kpis))
    })
    .await?;
    let (upcoming, overdue, kpis) = data;
    let rows = |alerts: &[loan_app::statistics_service::DueAlert], overdue: bool| {
        alerts
            .iter()
            .map(|alert| {
                json!({
                        "loan_id": alert.loan_id,
                        "client": alert.client,
                        "due_date": alert.due_date.to_string(),
                        "days": alert.days,
                "days_abs": alert.days.abs(),
                        "pending": alert.pending.to_string(),
                        "overdue": overdue,
                    })
            })
            .collect::<Vec<_>>()
    };
    render(
        &state.templates,
        "alerts/index.html",
        json!({
            "current": "/alertas",
            "is_admin": user.is_admin,
            "overdue": rows(&overdue, true),
            "upcoming": rows(&upcoming, false),
            "overdue_loans": kpis.overdue_loans,
            "overdue_portfolio": kpis.overdue_portfolio.to_string(),
            "upcoming_expirations": kpis.upcoming_expirations,
            "recovery_rate": format!("{}.{}", kpis.recovery_rate_tenths / 10, kpis.recovery_rate_tenths % 10),
        }),
    )
}

/// Query de búsqueda.
#[derive(Debug, Default, Deserialize)]
pub struct SearchQuery {
    pub q: Option<String>,
}

/// GET /buscar
pub async fn search(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<SearchQuery>,
) -> Result<Html<String>, WebError> {
    let term = query.q.unwrap_or_default();
    let results = if term.trim().is_empty() {
        loan_app::search_service::SearchResults::default()
    } else {
        let term_for_db = term.clone();
        with_db(&state, move |db| {
            Ok(loan_app::search_service::search(
                db.connection(),
                &term_for_db,
                50,
            )?)
        })
        .await?
    };
    let clients: Vec<_> = results
        .clients
        .iter()
        .map(|client| {
            json!({
                "name": client.name,
                "score": client.credit_score,
                "risk": client.risk_category.as_db(),
            })
        })
        .collect();
    let loans: Vec<_> = results
        .loans
        .iter()
        .map(|loan| {
            json!({
                "id": loan.id,
                "client": loan.client_name,
                "date": loan.start_date.to_string(),
                "status": loan.status.as_db(),
                "principal": loan.principal.to_string(),
            })
        })
        .collect();
    render(
        &state.templates,
        "search/index.html",
        json!({
            "current": "/buscar",
            "is_admin": user.is_admin,
            "q": term,
            "clients": clients,
            "loans": loans,
        }),
    )
}

/// GET /api/search?q=… (JSON para futuras sugerencias en vivo)
pub async fn search_api(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Query(query): Query<SearchQuery>,
) -> Result<Json<serde_json::Value>, WebError> {
    let term = query.q.unwrap_or_default();
    let results = if term.trim().is_empty() {
        loan_app::search_service::SearchResults::default()
    } else {
        let term_for_db = term.clone();
        with_db(&state, move |db| {
            Ok(loan_app::search_service::search(
                db.connection(),
                &term_for_db,
                20,
            )?)
        })
        .await?
    };
    Ok(Json(json!({
        "query": term,
        "clients": results.clients.iter().map(|c| json!({
            "name": c.name, "score": c.credit_score
        })).collect::<Vec<_>>(),
        "loans": results.loans.iter().map(|l| json!({
            "id": l.id, "client": l.client_name, "status": l.status.as_db(),
            "principal": l.principal.to_string()
        })).collect::<Vec<_>>(),
    })))
}

/// Query de los fragmentos HTMX.
#[derive(Debug, Default, Deserialize)]
pub struct HtmxSearchQuery {
    #[serde(default)]
    pub q: Option<String>,
    #[serde(default, rename = "type")]
    pub kind: Option<String>,
}

/// GET /htmx/search — fragmento HTML con resultados de búsqueda.
pub async fn htmx_search(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Query(query): Query<HtmxSearchQuery>,
) -> Result<Html<String>, WebError> {
    let term = query.q.unwrap_or_default();
    let kind = query.kind.unwrap_or_else(|| "all".into());
    if term.trim().chars().count() < 2 {
        return render(
            &state.templates,
            "components/search_results.html",
            json!({ "query": term.trim(), "clients": [], "loans": [], "empty": "Escribe al menos 2 caracteres..." }),
        );
    }
    let results = with_db(&state, {
        let term = term.clone();
        move |db| Ok(loan_app::search_service::search(db.connection(), &term, 5)?)
    })
    .await?;
    let clients: Vec<_> = if kind == "all" || kind == "clients" {
        results
            .clients
            .iter()
            .map(|client| {
                json!({
                    "name": client.name,
                    "score": client.credit_score,
                    "risk": client.risk_category.as_db(),
                })
            })
            .collect()
    } else {
        Vec::new()
    };
    let loans: Vec<_> = if kind == "all" || kind == "loans" {
        results
            .loans
            .iter()
            .map(|loan| {
                json!({
                    "id": loan.id,
                    "client": loan.client_name,
                    "status": loan.status.as_db(),
                    "principal": loan.principal.to_string(),
                })
            })
            .collect()
    } else {
        Vec::new()
    };
    render(
        &state.templates,
        "components/search_results.html",
        json!({
            "query": term.trim(),
            "clients": clients,
            "loans": loans,
            "empty": if clients.is_empty() && loans.is_empty() {
                "Sin resultados."
            } else {
                ""
            },
        }),
    )
}

/// GET /htmx/kpis — fragmento HTML con los KPIs del dashboard.
pub async fn htmx_kpis(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let kpis = with_db(&state, move |db| {
        Ok(StatisticsService::kpis(db.connection(), today)?)
    })
    .await?;
    render(
        &state.templates,
        "components/dashboard_kpis.html",
        json!({
            "active_loans": kpis.active_loans_with_balance,
            "portfolio": kpis.active_portfolio.to_string(),
            "interest": kpis.pending_interest.to_string(),
            "investment": kpis.total_investment.to_string(),
            "recovered": kpis.total_recovered.to_string(),
            "earnings": kpis.total_earnings.to_string(),
            "clients": kpis.unique_clients,
        }),
    )
}
