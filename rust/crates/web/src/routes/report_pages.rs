//! Descarga de documentos PDF: comprobante de abono, estado de cuenta e
//! informe de cartera.

use axum::Extension;
use axum::extract::{Path, State};
use axum::http::header;
use axum::response::{IntoResponse, Response};
use loan_app::format::format_amount;
use loan_app::report_service::{
    ClientLoanRow, ClientReport, PortfolioReport, PortfolioRow, Receipt, Statement, StatementEntry,
    payment_receipt, portfolio_report,
};
use loan_domain::financial::pending_balance;
use loan_storage::loan_repo::{LoanFilter, LoanRepository};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::Connection;
use rust_decimal::Decimal;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};

pub(crate) fn pdf_response(bytes: Vec<u8>, filename: &str) -> Response {
    (
        [
            (header::CONTENT_TYPE, "application/pdf".to_string()),
            (
                header::CONTENT_DISPOSITION,
                format!("attachment; filename=\"{filename}\""),
            ),
            (header::CACHE_CONTROL, "no-store".to_string()),
        ],
        bytes,
    )
        .into_response()
}

fn generated_at() -> String {
    chrono::Local::now().format("%Y-%m-%d %H:%M").to_string()
}

fn percent(rate: Decimal) -> String {
    format_amount(rate * Decimal::ONE_HUNDRED)
}

/// Importe monetario con símbolo y separadores es-CO: `$1.234,56`.
fn currency(value: Decimal) -> String {
    format!("${}", format_amount(value))
}

/// GET /prestamos/{id}/estado.pdf
pub async fn statement(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
) -> Result<Response, WebError> {
    let today = state.today();
    let statement = with_db(&state, move |db| {
        build_statement(db.connection(), loan_id, today)
    })
    .await?;
    let pdf = loan_app::report_service::loan_statement(&statement, &generated_at())
        .map_err(WebError::from)?;
    Ok(pdf_response(pdf, &format!("estado-cuenta-{loan_id}.pdf")))
}

fn build_statement(
    conn: &Connection,
    loan_id: i64,
    today: chrono::NaiveDate,
) -> Result<Statement, WebError> {
    let loan = LoanRepository::new(conn)
        .get(loan_id)?
        .ok_or(WebError::NotFound)?;
    let payments = PaymentRepository::new(conn).list_by_loan(loan_id)?;
    let entries = PaymentRepository::new(conn).entries_by_loan(loan_id)?;
    let balance = pending_balance(&loan, &entries, today);
    Ok(Statement {
        client: loan.client_name.clone(),
        loan_id: loan.id,
        start_date: loan.start_date.to_string(),
        principal: currency(loan.principal.value()),
        rate_percent: percent(loan.monthly_rate.value()),
        capital_pending: currency(balance.capital_pending.value()),
        interest_pending: currency(balance.current_interest.value()),
        late_interest_pending: if balance.late_interest.is_zero() {
            String::new()
        } else {
            currency(balance.late_interest.value())
        },
        total_pending: currency(balance.total().value()),
        entries: payments
            .iter()
            .map(|payment| StatementEntry {
                date: payment.date.to_string(),
                kind: payment.kind.as_db(),
                amount: currency(payment.amount.value()),
                capital: currency(payment.capital.value()),
                interest: currency(payment.interest.value()),
            })
            .collect(),
    })
}

/// GET /prestamos/{id}/comprobante.pdf
pub async fn receipt(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
) -> Result<Response, WebError> {
    let today = state.today();
    let receipt = with_db(&state, move |db| {
        build_receipt(db.connection(), loan_id, today)
    })
    .await?;
    let pdf = payment_receipt(&receipt, &generated_at()).map_err(WebError::from)?;
    Ok(pdf_response(pdf, &format!("comprobante-{loan_id}.pdf")))
}

fn build_receipt(
    conn: &Connection,
    loan_id: i64,
    today: chrono::NaiveDate,
) -> Result<Receipt, WebError> {
    let loan = LoanRepository::new(conn)
        .get(loan_id)?
        .ok_or(WebError::NotFound)?;
    let payments = PaymentRepository::new(conn).list_by_loan(loan_id)?;
    let payment = payments.first().ok_or(WebError::NotFound)?;
    let entries = PaymentRepository::new(conn).entries_by_loan(loan_id)?;
    let balance = pending_balance(&loan, &entries, today);
    Ok(Receipt {
        client: loan.client_name.clone(),
        loan_id: loan.id,
        payment_id: Some(payment.id),
        date: payment.date.to_string(),
        amount: currency(payment.amount.value()),
        capital: currency(payment.capital.value()),
        interest: currency(payment.interest.value()),
        extra_interest: currency(payment.extra_interest.value()),
        remaining: currency(balance.total().value()),
        notes: payment.notes.clone(),
    })
}

/// GET /clientes/{name}/estado.pdf
pub async fn client_report(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Response, WebError> {
    let today = state.today();
    let report = with_db(&state, move |db| {
        let client = loan_storage::client_repo::ClientRepository::new(db.connection())
            .get_by_name(&name)?
            .ok_or(WebError::NotFound)?;
        let loans = LoanRepository::new(db.connection()).list(&LoanFilter {
            client: Some(client.name.clone()),
            limit: 500,
            ..Default::default()
        })?;
        let ids: Vec<i64> = loans.iter().map(|loan| loan.id).collect();
        let mut entries = PaymentRepository::new(db.connection()).entries_for_loans(&ids)?;
        let mut pending = loan_domain::money::Money::ZERO;
        let mut rows = Vec::with_capacity(loans.len());
        for loan in &loans {
            let payments = entries.remove(&loan.id).unwrap_or_default();
            let balance = pending_balance(loan, &payments, today);
            pending += balance.total();
            rows.push(ClientLoanRow {
                loan_id: loan.id,
                date: loan.start_date.to_string(),
                status: loan.status.as_db().to_string(),
                principal: currency(loan.principal.value()),
                pending: currency(balance.total().value()),
            });
        }
        Ok(ClientReport {
            client: client.name.clone(),
            score: client.credit_score,
            level: client.confidence_level().to_string(),
            risk: client.risk_category.as_db().to_string(),
            active_loans: client.active_loans.into(),
            finished_loans: client.finished_loans.into(),
            total_paid: currency(client.historical_paid.value()),
            total_pending: currency(pending.value()),
            loans: rows,
        })
    })
    .await?;
    let pdf = loan_app::report_service::client_report(&report, &generated_at())
        .map_err(WebError::from)?;
    Ok(pdf_response(
        pdf,
        &format!("informe-cliente-{}.pdf", slug(&report.client)),
    ))
}

fn slug(name: &str) -> String {
    let normalized = loan_domain::normalization::normalize_string(name);
    let slug: String = normalized
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c } else { '-' })
        .collect();
    slug.trim_matches('-').to_string()
}

/// GET /exportar/cartera.pdf
pub async fn portfolio(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    let today = state.today();
    let report = with_db(&state, move |db| build_portfolio(db.connection(), today)).await?;
    let pdf = portfolio_report(&report, &generated_at()).map_err(WebError::from)?;
    Ok(pdf_response(pdf, "informe-cartera.pdf"))
}

fn build_portfolio(
    conn: &Connection,
    today: chrono::NaiveDate,
) -> Result<PortfolioReport, WebError> {
    let loans = LoanRepository::new(conn).list(&LoanFilter {
        limit: 1_000_000,
        ..Default::default()
    })?;
    let ids: Vec<i64> = loans.iter().map(|loan| loan.id).collect();
    let mut entries = PaymentRepository::new(conn).entries_for_loans(&ids)?;
    let mut rows = Vec::with_capacity(loans.len());
    let mut total_pending = loan_domain::money::Money::ZERO;
    let (mut active, mut paid, mut overdue) = (0i64, 0i64, 0i64);
    for loan in &loans {
        let payments = entries.remove(&loan.id).unwrap_or_default();
        let balance = pending_balance(loan, &payments, today);
        total_pending += balance.total();
        match loan.status {
            loan_domain::entities::LoanStatus::Active => {
                active += 1;
                if balance.days_overdue > 0 {
                    overdue += 1;
                }
            }
            loan_domain::entities::LoanStatus::Paid => paid += 1,
            _ => {}
        }
        rows.push(PortfolioRow {
            loan_id: loan.id,
            client: loan.client_name.clone(),
            status: loan.status.as_db().to_string(),
            principal: currency(loan.principal.value()),
            pending: currency(balance.total().value()),
        });
    }
    let total_lent = LoanRepository::new(conn).total_lent()?;
    Ok(PortfolioReport {
        rows,
        total_lent: currency(total_lent.value()),
        total_pending: currency(total_pending.value()),
        active,
        paid,
        overdue,
    })
}
