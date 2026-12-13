//! Exportaciones administrativas: informe ejecutivo del dashboard, informe
//! económico integral y calendario de cobranza.
//!
//! Solo orquesta datos: las reglas financieras viven en el dominio y la
//! composición en `loan_app::reports`.

use std::collections::HashSet;

use axum::Extension;
use axum::extract::{Query, State};
use axum::response::Response;
use chrono::NaiveDate;
use loan_app::cashflow_service::CashflowService;
use loan_app::dashboard_service::DashboardService;
use loan_app::loan_service::LoanService;
use loan_app::reports::documents::activity::{
    ActivityDocument, ActivityEntry, ActivityKind, render_activity,
};
use loan_app::reports::documents::business::{
    EconomicDocument, ExecutiveDocument, LiquidityInfo, MonthEarning, RecentPayment, UpcomingDue,
    WeekFlow, render_economic, render_executive,
};
use loan_app::reports::documents::calendar::{self, CalendarDocument, CalendarLoan};
use loan_app::reports::documents::risk::{RiskDocument, RiskLoanItem, render_risk};
use loan_app::risk_service::RiskService;
use loan_app::statistics_service::StatisticsService;
use loan_domain::dates::next_due_date;
use loan_domain::entities::LoanStatus;
use loan_domain::financial::pending_balance;
use loan_domain::money::Money;
use loan_storage::loan_repo::{LoanFilter, LoanRepository};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::Connection;
use serde::Deserialize;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::routes::report_pages::{pdf_response, render_pdf_blocking};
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
    let pdf = render_pdf_blocking(move || render_executive(&document)).await?;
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
    let pdf = render_pdf_blocking(move || render_economic(&document)).await?;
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

/// Parámetro opcional de horizonte para el calendario PDF.
#[derive(Debug, Default, Deserialize)]
pub struct CalendarExportQuery {
    pub dias: Option<i64>,
}

/// GET /calendario.pdf[?dias=N]
pub async fn calendar_report(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Query(query): Query<CalendarExportQuery>,
) -> Result<Response, WebError> {
    let today = state.today();
    let horizon = query.dias.unwrap_or(30).clamp(7, 365);
    let document = with_db(&state, move |db| {
        build_calendar(db.connection(), today, horizon)
    })
    .await?;
    let pdf = render_pdf_blocking(move || calendar::render_calendar(&document)).await?;
    Ok(pdf_response(pdf, "proyeccion-cobranza.pdf"))
}

fn build_calendar(
    conn: &Connection,
    today: NaiveDate,
    horizon_days: i64,
) -> Result<CalendarDocument, WebError> {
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
    Ok(calendar::build(today, horizon_days, loans, generated_at()))
}

// ---------------------------------------------------------------------------
// Informe de actividad económica y movimientos
// ---------------------------------------------------------------------------

/// Filtros opcionales de fecha para el informe de actividad financiera.
#[derive(Debug, Default, Deserialize)]
pub struct ActivityExportQuery {
    pub desde: Option<String>,
    pub hasta: Option<String>,
}

/// GET /exportar/actividad.pdf[?desde=YYYY-MM-DD&hasta=YYYY-MM-DD]
pub async fn activity_report(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Query(query): Query<ActivityExportQuery>,
) -> Result<Response, WebError> {
    let from = parse_opt_date(query.desde.as_deref())?;
    let to = parse_opt_date(query.hasta.as_deref())?;
    if let (Some(f), Some(t)) = (from, to)
        && f > t
    {
        return Err(WebError::App(loan_app::AppError::Business(
            "La fecha inicial no puede ser posterior a la fecha final.".into(),
        )));
    }
    let today = state.today();
    let document = with_db(&state, move |db| {
        build_activity(db.connection(), today, from, to)
    })
    .await?;
    let pdf = render_pdf_blocking(move || render_activity(&document)).await?;
    Ok(pdf_response(pdf, "actividad-financiera.pdf"))
}

fn parse_opt_date(raw: Option<&str>) -> Result<Option<NaiveDate>, WebError> {
    match raw.map(str::trim).filter(|v| !v.is_empty()) {
        Some(text) => NaiveDate::parse_from_str(text, "%Y-%m-%d")
            .map(Some)
            .map_err(|_| {
                WebError::App(loan_app::AppError::Business(format!(
                    "Fecha inválida '{text}'; use el formato AAAA-MM-DD."
                )))
            }),
        None => Ok(None),
    }
}

fn in_range(date: NaiveDate, from: Option<NaiveDate>, to: Option<NaiveDate>) -> bool {
    if let Some(f) = from
        && date < f
    {
        return false;
    }
    if let Some(t) = to
        && date > t
    {
        return false;
    }
    true
}

fn build_activity(
    conn: &Connection,
    today: NaiveDate,
    from: Option<NaiveDate>,
    to: Option<NaiveDate>,
) -> Result<ActivityDocument, WebError> {
    let mut entries = Vec::new();

    // Identificadores de préstamos originados por refinanciamiento o
    // consolidación: sus montos provienen de saldos existentes, no de una
    // nueva salida de caja completa.
    let mut restructured_new_loans: HashSet<i64> = HashSet::new();

    // Refinanciamientos
    if let Ok(mut stmt) = conn.prepare(
        "SELECT r.id, r.fecha_refinanciamiento, r.prestamo_original_id, r.prestamo_refinanciado_id,
                p.nombre_cliente, r.capital_adicional, r.nuevo_capital_total
         FROM refinanciamientos r
         JOIN prestamos p ON p.id = r.prestamo_refinanciado_id
         ORDER BY r.fecha_refinanciamiento ASC, r.id ASC",
    ) {
        let rows = stmt.query_map([], |row| {
            Ok((
                row.get::<_, i64>(0)?,
                row.get::<_, String>(1)?,
                row.get::<_, i64>(2)?,
                row.get::<_, i64>(3)?,
                row.get::<_, Option<String>>(4)?.unwrap_or_default(),
                row.get::<_, Option<f64>>(5)?.unwrap_or(0.0),
                row.get::<_, Option<f64>>(6)?.unwrap_or(0.0),
            ))
        })?;
        for row in rows.flatten() {
            let (id, date_str, orig_id, new_id, client, additional, new_total) = row;
            restructured_new_loans.insert(new_id);
            if let Ok(date) = NaiveDate::parse_from_str(
                date_str.split_whitespace().next().unwrap_or(&date_str),
                "%Y-%m-%d",
            ) && in_range(date, from, to)
            {
                let add_money = Money::from_f64_repr(additional).unwrap_or(Money::ZERO);
                let tot_money = Money::from_f64_repr(new_total).unwrap_or(Money::ZERO);
                entries.push(ActivityEntry {
                    date,
                    kind: ActivityKind::Refinancing,
                    reference: format!("REF-#{id}"),
                    client,
                    inflow: Money::ZERO,
                    outflow: add_money.max(Money::ZERO),
                    interest_collected: Money::ZERO,
                    detail: format!(
                        "#{orig_id} → #{new_id} (Total {})",
                        loan_app::reports::format::money(tot_money)
                    ),
                });
            }
        }
    }

    // Consolidaciones
    if let Ok(mut stmt) = conn.prepare(
        "SELECT c.id, c.fecha_consolidacion, c.prestamo_consolidado_id,
                p.nombre_cliente, c.total_prestamos_originales, c.nuevo_capital
         FROM consolidaciones c
         JOIN prestamos p ON p.id = c.prestamo_consolidado_id
         ORDER BY c.fecha_consolidacion ASC, c.id ASC",
    ) {
        let rows = stmt.query_map([], |row| {
            Ok((
                row.get::<_, i64>(0)?,
                row.get::<_, String>(1)?,
                row.get::<_, i64>(2)?,
                row.get::<_, String>(3)?,
                row.get::<_, i64>(4)?,
                row.get::<_, Option<f64>>(5)?.unwrap_or(0.0),
            ))
        })?;
        for row in rows.flatten() {
            let (id, date_str, new_id, client, count, new_cap) = row;
            restructured_new_loans.insert(new_id);
            if let Ok(date) = NaiveDate::parse_from_str(
                date_str.split_whitespace().next().unwrap_or(&date_str),
                "%Y-%m-%d",
            ) && in_range(date, from, to)
            {
                let cap_money = Money::from_f64_repr(new_cap).unwrap_or(Money::ZERO);
                entries.push(ActivityEntry {
                    date,
                    kind: ActivityKind::Consolidation,
                    reference: format!("CONS-#{id}"),
                    client,
                    inflow: Money::ZERO,
                    outflow: Money::ZERO,
                    interest_collected: Money::ZERO,
                    detail: format!(
                        "{count} obl. → #{new_id} ({})",
                        loan_app::reports::format::money(cap_money)
                    ),
                });
            }
        }
    }

    // Desembolsos de préstamos (excluyendo anulados y los creados por reestructuración)
    let loan_repo = LoanRepository::new(conn);
    let pay_repo = PaymentRepository::new(conn);
    let mut offset = 0;
    loop {
        let batch = loan_repo.list(&LoanFilter {
            limit: LOAN_PAGE,
            offset,
            ..Default::default()
        })?;
        if batch.is_empty() {
            break;
        }
        for loan in &batch {
            if loan.status != LoanStatus::Annulled
                && !restructured_new_loans.contains(&loan.id)
                && in_range(loan.start_date, from, to)
            {
                entries.push(ActivityEntry {
                    date: loan.start_date,
                    kind: ActivityKind::Disbursement,
                    reference: format!("P-#{}", loan.id),
                    client: loan.client_name.clone(),
                    inflow: Money::ZERO,
                    outflow: loan.principal,
                    interest_collected: Money::ZERO,
                    detail: format!(
                        "{} · {}",
                        loan_app::reports::format::rate_percent(loan.monthly_rate),
                        loan_app::reports::format::frequency_label(loan.frequency)
                    ),
                });
            }
            let payments = pay_repo.list_by_loan(loan.id)?;
            for payment in payments {
                if !in_range(payment.date, from, to) {
                    continue;
                }
                let interest_total =
                    payment.interest + payment.late_interest + payment.extra_interest;
                entries.push(ActivityEntry {
                    date: payment.date,
                    kind: ActivityKind::Payment,
                    reference: format!("AB-#{}", payment.id),
                    client: loan.client_name.clone(),
                    inflow: payment.amount,
                    outflow: Money::ZERO,
                    interest_collected: interest_total,
                    detail: format!(
                        "P-#{} · Cap {} · Int {}",
                        loan.id,
                        loan_app::reports::format::compact_money(
                            loan_app::reports::format::money_f64(payment.capital)
                        ),
                        loan_app::reports::format::compact_money(
                            loan_app::reports::format::money_f64(interest_total)
                        ),
                    ),
                });
            }
        }
        if (batch.len() as i64) < LOAN_PAGE {
            break;
        }
        offset += LOAN_PAGE;
    }

    entries.sort_by(|a, b| {
        a.date
            .cmp(&b.date)
            .then_with(|| a.reference.cmp(&b.reference))
    });

    Ok(ActivityDocument {
        cutoff: today,
        generated_at: generated_at(),
        from,
        to,
        entries,
    })
}

// ---------------------------------------------------------------------------
// Informe de riesgo crediticio
// ---------------------------------------------------------------------------

/// GET /exportar/riesgo.pdf
pub async fn risk_report(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    let today = state.today();
    let document = with_db(&state, move |db| build_risk(db.connection(), today)).await?;
    let pdf = render_pdf_blocking(move || render_risk(&document)).await?;
    Ok(pdf_response(pdf, "informe-riesgo.pdf"))
}

fn build_risk(conn: &Connection, today: NaiveDate) -> Result<RiskDocument, WebError> {
    let results = RiskService::evaluate_batch(conn, None, today)?;
    let counts = RiskService::risk_counts(conn, today)?;
    let items = results
        .into_iter()
        .map(|item| RiskLoanItem {
            loan_id: item.loan.id,
            client: item.loan.client_name,
            level: item.result.level.as_db().to_string(),
            score: item.result.score,
            default_probability: f64::from(item.result.default_probability),
            days_overdue: item.balance.days_overdue,
            pending: item.balance.total(),
            reason: item.result.reason,
        })
        .collect();
    Ok(RiskDocument {
        cutoff: today,
        generated_at: generated_at(),
        low_count: counts.low,
        medium_count: counts.medium,
        high_count: counts.high,
        items,
    })
}
