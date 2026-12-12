//! Exportaciones administrativas: informe ejecutivo del dashboard, informe
//! económico integral y calendario de cobranza.
//!
//! Solo orquesta datos: las reglas financieras viven en el dominio y la
//! composición en `loan_app::reports`.

use std::collections::HashSet;

use axum::Extension;
use axum::extract::State;
use axum::response::Response;
use chrono::NaiveDate;
use loan_app::cashflow_service::CashflowService;
use loan_app::dashboard_service::DashboardService;
use loan_app::loan_service::LoanService;
use loan_app::reports::documents::business::{
    EconomicDocument, ExecutiveDocument, LiquidityInfo, MonthEarning, RecentPayment, UpcomingDue,
    WeekFlow, render_economic, render_executive,
};
use loan_app::reports::documents::calendar::{self, CalendarDocument, CalendarLoan};
use loan_app::statistics_service::StatisticsService;
use loan_domain::dates::next_due_date;
use loan_domain::entities::LoanStatus;
use loan_domain::financial::pending_balance;
use loan_domain::money::Money;
use loan_storage::loan_repo::{LoanFilter, LoanRepository};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::Connection;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::routes::report_pages::pdf_response;
use crate::state::{AppState, with_db};

/// Tamaño de lote al recorrer préstamos.
const LOAN_PAGE: i64 = 500;

fn generated_at() -> String {
    chrono::Local::now().format("%Y-%m-%d %H:%M").to_string()
}

/// Totales de cartera activa calculados con el motor del dominio.
struct PendingTotals {
    capital: Money,
    interest: Money,
    late: Money,
    total: Money,
    active_clients: usize,
}

fn pending_totals(conn: &Connection, today: NaiveDate) -> Result<PendingTotals, WebError> {
    let repo = LoanRepository::new(conn);
    let payments = PaymentRepository::new(conn);
    let mut totals = PendingTotals {
        capital: Money::ZERO,
        interest: Money::ZERO,
        late: Money::ZERO,
        total: Money::ZERO,
        active_clients: 0,
    };
    let mut clients = HashSet::new();
    let mut offset = 0;
    loop {
        let batch = repo.list(&LoanFilter {
            status: Some(LoanStatus::Active),
            limit: LOAN_PAGE,
            offset,
            ..Default::default()
        })?;
        if batch.is_empty() {
            break;
        }
        let ids: Vec<i64> = batch.iter().map(|loan| loan.id).collect();
        let mut entries = payments.entries_for_loans(&ids)?;
        for loan in &batch {
            clients.insert(loan.client_name.clone());
            let loan_payments = entries.remove(&loan.id).unwrap_or_default();
            let balance = pending_balance(loan, &loan_payments, today);
            totals.capital += balance.capital_pending;
            totals.interest += balance.current_interest;
            totals.late += balance.late_interest;
            totals.total += balance.total();
        }
        offset += LOAN_PAGE;
    }
    totals.active_clients = clients.len();
    Ok(totals)
}

fn liquidity(conn: &Connection, today: NaiveDate, days: i64) -> Result<LiquidityInfo, WebError> {
    let flow = CashflowService::project(conn, today, days)?;
    let summary = CashflowService::summary(conn, &flow)?;
    Ok(LiquidityInfo {
        initial_balance: summary.initial_balance,
        projected_final: summary.projected_final,
        minimum_balance: summary.minimum_balance,
        total_income: summary.total_income,
        total_expenses: summary.total_expenses,
        health: summary.health.to_string(),
        days: summary.days,
    })
}

// ---------------------------------------------------------------------------
// Informe ejecutivo
// ---------------------------------------------------------------------------

/// GET /exportar/informe-ejecutivo.pdf
pub async fn executive_report(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    let today = state.today();
    let document = with_db(&state, move |db| build_executive(db.connection(), today)).await?;
    let pdf = render_executive(&document).map_err(WebError::from)?;
    Ok(pdf_response(pdf, "informe-ejecutivo.pdf"))
}

fn build_executive(conn: &Connection, today: NaiveDate) -> Result<ExecutiveDocument, WebError> {
    let metrics = DashboardService::metrics(conn, today, 30, 8)?;
    let kpis = StatisticsService::kpis(conn, today)?;
    let totals = pending_totals(conn, today)?;

    let loans = LoanRepository::new(conn);
    let mut recent = Vec::with_capacity(metrics.recent_payments.len());
    for payment in &metrics.recent_payments {
        let client = loans
            .get(payment.loan_id)?
            .map(|loan| loan.client_name)
            .unwrap_or_else(|| "—".into());
        recent.push(RecentPayment {
            payment_id: payment.id,
            loan_id: payment.loan_id,
            client,
            date: payment.date,
            amount: payment.amount,
            interest: payment.interest,
        });
    }

    let monthly_interest = PaymentRepository::new(conn)
        .monthly_earnings(6, today)?
        .into_iter()
        .rev()
        .map(|month| MonthEarning {
            month: month.month,
            interest: month.amount,
            late_interest: Money::ZERO,
            extras: Money::ZERO,
            total: month.amount,
        })
        .collect();

    let recovery_rate_percent =
        rust_decimal::Decimal::from(kpis.recovery_rate_tenths) / rust_decimal::Decimal::TEN;

    Ok(ExecutiveDocument {
        cutoff: today,
        generated_at: generated_at(),
        active_portfolio: totals.capital,
        total_pending: totals.total,
        interest_pending: totals.interest,
        late_pending: totals.late,
        recovered_total: kpis.total_recovered,
        recovered_capital: kpis.recovered_capital,
        interest_collected: kpis.total_earnings,
        total_investment: kpis.total_investment,
        active_loans: metrics.active_loans,
        paid_loans: metrics.paid_loans,
        overdue_loans: metrics.overdue_loans,
        active_clients: totals.active_clients as i64,
        recovery_rate_percent,
        upcoming: metrics
            .upcoming_due
            .iter()
            .map(|item| UpcomingDue {
                loan_id: item.loan_id,
                client: item.client_name.clone(),
                due_date: item.due_date,
                days: item.days_from_reference,
                pending: item.balance.total(),
            })
            .collect(),
        recent,
        monthly_interest,
        liquidity: Some(liquidity(conn, today, 30)?),
    })
}

// ---------------------------------------------------------------------------
// Informe económico
// ---------------------------------------------------------------------------

/// GET /exportar/informe-economico.pdf
pub async fn economic_report(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    let today = state.today();
    let document = with_db(&state, move |db| build_economic(db.connection(), today)).await?;
    let pdf = render_economic(&document).map_err(WebError::from)?;
    Ok(pdf_response(pdf, "informe-economico.pdf"))
}

fn build_economic(conn: &Connection, today: NaiveDate) -> Result<EconomicDocument, WebError> {
    let kpis = StatisticsService::kpis(conn, today)?;
    let totals = pending_totals(conn, today)?;
    let condonations = StatisticsService::total_condonations(conn)?;
    let monthly = StatisticsService::detailed_earnings(conn, 12, today)?
        .into_iter()
        .map(|earning| MonthEarning {
            month: earning.month,
            interest: earning.interest,
            late_interest: earning.late_interest,
            extras: earning.extras,
            total: earning.total,
        })
        .collect();
    let days = CashflowService::projection_days(conn)?;
    let flow = CashflowService::project(conn, today, days)?;
    let summary = CashflowService::summary(conn, &flow)?;
    let weekly = CashflowService::weekly_flow(&flow)
        .into_iter()
        .map(|week| WeekFlow {
            start: week.start,
            income: week.income,
            expenses: week.expenses,
            balance: week.balance,
        })
        .collect();
    let top_clients = StatisticsService::top_clients(conn, 8)?
        .into_iter()
        .map(|client| (client.client, client.total_paid))
        .collect();
    let recovery_rate_percent =
        rust_decimal::Decimal::from(kpis.recovery_rate_tenths) / rust_decimal::Decimal::TEN;
    Ok(EconomicDocument {
        cutoff: today,
        generated_at: generated_at(),
        total_investment: kpis.total_investment,
        recovered_total: kpis.total_recovered,
        recovered_capital: kpis.recovered_capital,
        interest_collected: kpis.total_earnings,
        active_portfolio: totals.capital,
        interest_pending: totals.interest,
        late_pending: totals.late,
        total_pending: totals.total,
        condoned_capital: condonations.capital,
        condoned_interest: condonations.interest,
        recovery_rate_percent,
        payments_count: kpis.payments_count,
        monthly,
        liquidity: Some(LiquidityInfo {
            initial_balance: summary.initial_balance,
            projected_final: summary.projected_final,
            minimum_balance: summary.minimum_balance,
            total_income: summary.total_income,
            total_expenses: summary.total_expenses,
            health: summary.health.to_string(),
            days: summary.days,
        }),
        weekly,
        top_clients,
    })
}

// ---------------------------------------------------------------------------
// Calendario de cobranza
// ---------------------------------------------------------------------------

/// GET /calendario.pdf
pub async fn calendar_report(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    let today = state.today();
    let document = with_db(&state, move |db| build_calendar(db.connection(), today)).await?;
    let pdf = calendar::render_calendar(&document).map_err(WebError::from)?;
    Ok(pdf_response(pdf, "proyeccion-cobranza.pdf"))
}

fn build_calendar(conn: &Connection, today: NaiveDate) -> Result<CalendarDocument, WebError> {
    let payments = PaymentRepository::new(conn);
    let mut loans = Vec::new();
    let mut offset = 0;
    loop {
        let batch = LoanService::list_with_balances(
            conn,
            &LoanFilter {
                status: Some(LoanStatus::Active),
                limit: LOAN_PAGE,
                offset,
                ..Default::default()
            },
            today,
        )?;
        if batch.is_empty() {
            break;
        }
        let ids: Vec<i64> = batch.iter().map(|item| item.loan.id).collect();
        let mut entries = payments.entries_for_loans(&ids)?;
        for item in batch {
            let loan_payments = entries.remove(&item.loan.id).unwrap_or_default();
            let last_payment = loan_payments
                .iter()
                .filter(|entry| entry.kind.is_real_payment() && entry.date <= today)
                .map(|entry| entry.date)
                .max();
            loans.push(CalendarLoan {
                loan_id: item.loan.id,
                client: item.loan.client_name,
                principal: item.loan.principal,
                monthly_rate: item.loan.monthly_rate,
                start_date: item.loan.start_date,
                due_date: item.loan.due_date,
                frequency: item.loan.frequency,
                installments: item.loan.installments,
                next_due: next_due_date(
                    item.loan.start_date,
                    item.loan.due_date,
                    last_payment,
                    item.loan.frequency,
                ),
                capital_pending: item.balance.capital_pending,
                interest_pending: item.balance.current_interest,
                late_interest: item.balance.late_interest,
                pending: item.balance.total(),
                days_overdue: item.balance.days_overdue,
                unpaid_installments: 0,
                expected_overdue: Money::ZERO,
            });
        }
        offset += LOAN_PAGE;
    }
    Ok(calendar::build(today, 30, loans, generated_at()))
}
