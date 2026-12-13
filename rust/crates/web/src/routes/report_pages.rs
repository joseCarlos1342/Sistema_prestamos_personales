//! Descarga de documentos PDF de clientes y cartera.
//!
//! Esta capa obtiene los datos (SQLite), los convierte en modelos de informe
//! tipados y delega la composición visual en `loan_app::reports`. No contiene
//! reglas financieras: los saldos se calculan con el motor del dominio.
//!
//! El informe de cliente tiene dos audiencias: el externo (compartible) y el
//! interno (administración), que solo se registra en el router de admin.

use axum::Extension;
use axum::extract::{Path, Query, State};
use axum::http::header;
use axum::response::{IntoResponse, Response};
use chrono::NaiveDate;
use loan_app::reports::documents::client::{
    ClientDocument, ClientInternal, ClientLoan, ClientPayment, CreditLimitInfo, ScorePoint,
    render_client_external, render_client_internal,
};
use loan_app::reports::documents::portfolio::{PortfolioDocument, PortfolioLoan, render_portfolio};
use loan_app::reports::documents::receipt::{ReceiptDocument, render_receipt};
use loan_app::reports::documents::statement::{
    StatementDocument, StatementEntry, render_statement,
};
use loan_domain::dates::next_due_date;
use loan_domain::entities::PaymentEntry;
use loan_domain::financial::pending_balance;
use loan_domain::money::Money;
use loan_storage::loan_repo::{LoanFilter, LoanRepository};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::Connection;
use serde::Deserialize;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};

/// Tamaño de página al recorrer préstamos (evita el tope silencioso).
const LOAN_PAGE: i64 = 500;

/// Máximo de obligaciones en el informe de cartera: por encima se devuelve un
/// error explícito en lugar de truncar el documento.
const PORTFOLIO_MAX: i64 = 50_000;

/// Respuesta de descarga PDF privada con cabeceras de seguridad.
pub(crate) fn pdf_response(bytes: Vec<u8>, filename: &str) -> Response {
    let safe_name: String = filename
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || matches!(c, '.' | '-' | '_') {
                c
            } else {
                '-'
            }
        })
        .collect();
    let safe_name = if safe_name.is_empty() {
        "documento.pdf".to_string()
    } else {
        safe_name
    };
    (
        [
            (header::CONTENT_TYPE, "application/pdf".to_string()),
            (
                header::CONTENT_DISPOSITION,
                format!("attachment; filename=\"{safe_name}\""),
            ),
            (header::CACHE_CONTROL, "no-store, private".to_string()),
            (header::X_CONTENT_TYPE_OPTIONS, "nosniff".to_string()),
        ],
        bytes,
    )
        .into_response()
}

/// Ejecuta la composición PDF en un hilo bloqueante de Tokio (sin bloquear el
/// runtime asíncrono y con el candado de SQLite ya liberado).
pub(crate) async fn render_pdf_blocking<F>(render: F) -> Result<Vec<u8>, WebError>
where
    F: FnOnce() -> Result<Vec<u8>, loan_app::AppError> + Send + 'static,
{
    tokio::task::spawn_blocking(render)
        .await
        .map_err(|err| WebError::Internal(format!("Fallo al generar PDF: {err}")))?
        .map_err(WebError::from)
}

fn generated_at() -> String {
    chrono::Local::now().format("%Y-%m-%d %H:%M").to_string()
}

/// Todos los préstamos de un cliente, recorriendo páginas hasta agotarlos.
fn client_loans(
    conn: &Connection,
    name: &str,
) -> Result<Vec<loan_domain::entities::Loan>, WebError> {
    let repo = LoanRepository::new(conn);
    let mut all = Vec::new();
    let mut offset = 0;
    loop {
        let page = repo.list(&LoanFilter {
            client: Some(name.to_string()),
            limit: LOAN_PAGE,
            offset,
            ..Default::default()
        })?;
        let len = page.len() as i64;
        all.extend(page);
        if len < LOAN_PAGE {
            break;
        }
        offset += LOAN_PAGE;
    }
    Ok(all)
}

// ---------------------------------------------------------------------------
// Estado de cuenta
// ---------------------------------------------------------------------------

/// GET /prestamos/{id}/estado.pdf
pub async fn statement(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
) -> Result<Response, WebError> {
    let today = state.today();
    let document = with_db(&state, move |db| {
        build_statement(db.connection(), loan_id, today)
    })
    .await?;
    let pdf = render_pdf_blocking(move || render_statement(&document)).await?;
    Ok(pdf_response(pdf, &format!("estado-cuenta-{loan_id}.pdf")))
}

fn build_statement(
    conn: &Connection,
    loan_id: i64,
    today: NaiveDate,
) -> Result<StatementDocument, WebError> {
    let loan = LoanRepository::new(conn)
        .get(loan_id)?
        .ok_or(WebError::NotFound)?;
    let payments = PaymentRepository::new(conn).list_by_loan(loan_id)?;
    let entries = PaymentRepository::new(conn).entries_by_loan(loan_id)?;
    let balance = pending_balance(&loan, &entries, today);

    let last_payment = entries
        .iter()
        .filter(|entry| entry.kind.is_real_payment() && entry.date <= today)
        .map(|entry| entry.date)
        .max();
    let next_due = next_due_date(loan.start_date, loan.due_date, last_payment, loan.frequency);

    let total_paid = payments.iter().fold(Money::ZERO, |sum, p| sum + p.amount);
    let interest_paid = payments
        .iter()
        .fold(Money::ZERO, |sum, p| sum + p.interest + p.late_interest);
    let capital_paid = payments.iter().fold(Money::ZERO, |sum, p| sum + p.capital);
    let condoned = loan.capital_condoned + loan.interest_condoned + loan.late_interest_condoned;

    // Movimientos en orden cronológico con saldo reconstruido tras cada uno.
    let mut chronological: Vec<&loan_domain::entities::Payment> = payments.iter().collect();
    chronological.sort_by_key(|payment| (payment.date, payment.id));
    let mut engine: Vec<PaymentEntry> = Vec::new();
    let mut cursor = entries.into_iter().peekable();
    let mut statement_entries = Vec::with_capacity(chronological.len());
    for payment in chronological {
        while let Some(entry) = cursor.peek() {
            if entry.id == payment.id {
                engine.push(cursor.next().expect("entrada presente"));
                break;
            }
            if (entry.date, entry.id) < (payment.date, payment.id) {
                engine.push(cursor.next().expect("entrada presente"));
            } else {
                break;
            }
        }
        let balance_after = if loan.status.is_closed() {
            None
        } else {
            Some(pending_balance(&loan, &engine, payment.date).total())
        };
        statement_entries.push(StatementEntry {
            id: payment.id,
            date: payment.date,
            kind: payment.kind.as_db().to_string(),
            amount: payment.amount,
            capital: payment.capital,
            interest: payment.interest,
            late_interest: payment.late_interest,
            extra_interest: payment.extra_interest,
            notes: payment.notes.clone(),
            balance_after,
        });
    }

    Ok(StatementDocument {
        client: loan.client_name.clone(),
        loan_id: loan.id,
        start_date: loan.start_date,
        due_date: loan.due_date,
        principal: loan.principal,
        monthly_rate: loan.monthly_rate,
        frequency: loan.frequency,
        installments: loan.installments,
        status: loan.status,
        cutoff: today,
        generated_at: generated_at(),
        capital_pending: balance.capital_pending,
        interest_pending: balance.current_interest,
        late_interest_pending: balance.late_interest,
        total_pending: balance.total(),
        total_paid,
        interest_paid,
        capital_paid,
        condoned,
        next_due: Some(next_due),
        days_overdue: balance.days_overdue,
        entries: statement_entries,
    })
}

// ---------------------------------------------------------------------------
// Comprobante de abono
// ---------------------------------------------------------------------------

/// Filtro del comprobante: abono concreto (opcional).
#[derive(Debug, Default, Deserialize)]
pub struct ReceiptQuery {
    /// Identificador del abono; sin él se usa el más reciente.
    pub abono: Option<i64>,
}

/// GET /prestamos/{id}/comprobante.pdf[?abono=N]
pub async fn receipt(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
    Query(query): Query<ReceiptQuery>,
) -> Result<Response, WebError> {
    let today = state.today();
    let payment_id = query.abono;
    let document = with_db(&state, move |db| {
        build_receipt(db.connection(), loan_id, payment_id, today)
    })
    .await?;
    let receipt_id = document.payment_id;
    let pdf = render_pdf_blocking(move || render_receipt(&document)).await?;
    Ok(pdf_response(
        pdf,
        &format!("comprobante-{loan_id}-{receipt_id}.pdf"),
    ))
}

fn build_receipt(
    conn: &Connection,
    loan_id: i64,
    payment_id: Option<i64>,
    _today: NaiveDate,
) -> Result<ReceiptDocument, WebError> {
    let loan = LoanRepository::new(conn)
        .get(loan_id)?
        .ok_or(WebError::NotFound)?;
    let payments = PaymentRepository::new(conn).list_by_loan(loan_id)?;
    // El abono debe pertenecer al préstamo indicado: nunca se sirve un
    // movimiento de otro préstamo por manipular el identificador.
    let payment = match payment_id {
        Some(id) => payments
            .iter()
            .find(|payment| payment.id == id)
            .cloned()
            .ok_or(WebError::NotFound)?,
        None => payments.first().cloned().ok_or(WebError::NotFound)?,
    };
    let entries = PaymentRepository::new(conn).entries_by_loan(loan_id)?;
    let upto: Vec<PaymentEntry> = entries
        .into_iter()
        .filter(|entry| (entry.date, entry.id) <= (payment.date, payment.id))
        .collect();
    let balance = pending_balance(&loan, &upto, payment.date);
    let (capital_after, interest_after, late_after, total_after) = if loan.status.is_closed() {
        (None, None, None, None)
    } else {
        (
            Some(balance.capital_pending),
            Some(balance.current_interest),
            Some(balance.late_interest),
            Some(balance.total()),
        )
    };
    Ok(ReceiptDocument {
        client: loan.client_name,
        loan_id: loan.id,
        payment_id: payment.id,
        payment_date: payment.date,
        kind: payment.kind.as_db().to_string(),
        generated_at: generated_at(),
        amount: payment.amount,
        capital: payment.capital,
        interest: payment.interest,
        late_interest: payment.late_interest,
        extra_interest: payment.extra_interest,
        capital_after,
        interest_after,
        late_after,
        total_after,
        notes: payment.notes,
    })
}

// ---------------------------------------------------------------------------
// Informe de cliente
// ---------------------------------------------------------------------------

/// GET /clientes/{name}/estado.pdf (externo)
pub async fn client_report(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Response, WebError> {
    let today = state.today();
    let document = with_db(&state, move |db| {
        build_client_document(db.connection(), &name, today)
    })
    .await?;
    let file_slug = slug(&document.name);
    let pdf = render_pdf_blocking(move || render_client_external(&document)).await?;
    Ok(pdf_response(
        pdf,
        &format!("resumen-cliente-{file_slug}.pdf"),
    ))
}

/// GET /admin/clientes/{name}/informe.pdf (interno)
pub async fn client_report_internal(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<Response, WebError> {
    let today = state.today();
    let (document, internal) = with_db(&state, move |db| {
        let document = build_client_document(db.connection(), &name, today)?;
        let internal = build_client_internal(db.connection(), &name, today)?;
        Ok((document, internal))
    })
    .await?;
    let file_slug = slug(&document.name);
    let pdf = render_pdf_blocking(move || render_client_internal(&document, &internal)).await?;
    Ok(pdf_response(
        pdf,
        &format!("informe-interno-cliente-{file_slug}.pdf"),
    ))
}

fn build_client_document(
    conn: &Connection,
    name: &str,
    today: NaiveDate,
) -> Result<ClientDocument, WebError> {
    let client = loan_storage::client_repo::ClientRepository::new(conn)
        .get_by_name(name)?
        .ok_or(WebError::NotFound)?;
    let loans = client_loans(conn, &client.name)?;
    let ids: Vec<i64> = loans.iter().map(|loan| loan.id).collect();
    let mut entries = PaymentRepository::new(conn).entries_for_loans(&ids)?;
    let mut capital = Money::ZERO;
    let mut interest = Money::ZERO;
    let mut late = Money::ZERO;
    let mut total = Money::ZERO;
    let mut rows = Vec::with_capacity(loans.len());
    for loan in &loans {
        let payments = entries.remove(&loan.id).unwrap_or_default();
        let balance = pending_balance(loan, &payments, today);
        capital += balance.capital_pending;
        interest += balance.current_interest;
        late += balance.late_interest;
        total += balance.total();
        let last_payment = payments
            .iter()
            .filter(|entry| entry.kind.is_real_payment() && entry.date <= today)
            .map(|entry| entry.date)
            .max();
        rows.push(ClientLoan {
            id: loan.id,
            date: loan.start_date,
            status: loan.status,
            principal: loan.principal,
            capital_pending: balance.capital_pending,
            interest_pending: balance.current_interest,
            late_interest: balance.late_interest,
            pending: balance.total(),
            rate: loan.monthly_rate,
            frequency: loan.frequency,
            installments: loan.installments,
            days_overdue: balance.days_overdue,
            next_due: Some(next_due_date(
                loan.start_date,
                loan.due_date,
                last_payment,
                loan.frequency,
            )),
        });
    }
    let recent_payments = PaymentRepository::new(conn)
        .recent_for_loans(&ids, 10)?
        .into_iter()
        .map(|payment| ClientPayment {
            id: payment.id,
            loan_id: payment.loan_id,
            date: payment.date,
            amount: payment.amount,
            capital: payment.capital,
            interest: payment.interest,
        })
        .collect();
    Ok(ClientDocument {
        name: client.name,
        registered_at: client.registered_at,
        cutoff: today,
        generated_at: generated_at(),
        active_loans: client.active_loans,
        finished_loans: client.finished_loans,
        historical_paid: client.historical_paid,
        total_pending: total,
        capital_pending: capital,
        interest_pending: interest,
        late_interest_pending: late,
        loans: rows,
        recent_payments,
    })
}

fn build_client_internal(
    conn: &Connection,
    name: &str,
    today: NaiveDate,
) -> Result<ClientInternal, WebError> {
    let repo = loan_storage::client_repo::ClientRepository::new(conn);
    let client = repo.get_by_name(name)?.ok_or(WebError::NotFound)?;
    let score_history = repo
        .score_history(client.id)?
        .into_iter()
        .map(|change| ScorePoint {
            previous: change.previous as i32,
            current: change.new as i32,
            reason: change.reason,
            date: change.date,
        })
        .collect();
    let recommendations = loan_app::risk_service::RiskService::recommendations(conn, name, today)?
        .into_iter()
        .map(|recommendation| recommendation.message)
        .collect();
    let credit_limit =
        loan_app::risk_service::RiskService::credit_limit(conn, name, today)?.map(|limit| {
            CreditLimitInfo {
                suggested: Money::from_f64_repr(limit.suggested).unwrap_or_default(),
                confidence: limit.confidence,
                justification: limit.justification,
            }
        });
    Ok(ClientInternal {
        credit_score: client.credit_score,
        confidence_level: client.confidence_level().to_string(),
        risk_category: client.risk_category.as_db().to_string(),
        historical_loans: client.historical_loans,
        average_payment_days: (client.average_payment_days > 0.0)
            .then_some(client.average_payment_days),
        score_history,
        recommendations,
        credit_limit,
        notes: client.notes,
    })
}

fn slug(name: &str) -> String {
    let normalized = loan_domain::normalization::normalize_string(name);
    let slug: String = normalized
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c } else { '-' })
        .collect();
    slug.trim_matches('-').to_string()
}

// ---------------------------------------------------------------------------
// Informe de cartera
// ---------------------------------------------------------------------------

/// Filtros opcionales para el informe de cartera (alineados con `/prestamos`).
#[derive(Debug, Default, Deserialize)]
pub struct PortfolioExportQuery {
    pub estado: Option<String>,
    pub cliente: Option<String>,
}

/// GET /exportar/cartera.pdf[?estado=...&cliente=...]
pub async fn portfolio(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Query(query): Query<PortfolioExportQuery>,
) -> Result<Response, WebError> {
    let today = state.today();
    let document = with_db(&state, move |db| {
        build_portfolio(db.connection(), today, &query)
    })
    .await?;
    let pdf = render_pdf_blocking(move || render_portfolio(&document)).await?;
    Ok(pdf_response(pdf, "informe-cartera.pdf"))
}

fn build_portfolio(
    conn: &Connection,
    today: NaiveDate,
    query: &PortfolioExportQuery,
) -> Result<PortfolioDocument, WebError> {
    use loan_domain::entities::LoanStatus;
    let status = query
        .estado
        .as_deref()
        .map(str::trim)
        .and_then(|value| match value {
            "activo" => Some(LoanStatus::Active),
            "pagado" => Some(LoanStatus::Paid),
            "refinanciado" => Some(LoanStatus::Refinanced),
            "consolidado" => Some(LoanStatus::Consolidated),
            "anulado" => Some(LoanStatus::Annulled),
            _ => None,
        });
    let client_filter = query
        .cliente
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
        .map(ToString::to_string);
    let base_filter = LoanFilter {
        status,
        client: client_filter.clone(),
        ..Default::default()
    };
    let repo = LoanRepository::new(conn);
    let count = repo.count(&base_filter)?;
    if count > PORTFOLIO_MAX {
        return Err(WebError::App(loan_app::AppError::Business(format!(
            "El informe de cartera tiene {count} préstamos y el máximo soportado es {PORTFOLIO_MAX}. No se generó un documento truncado."
        ))));
    }
    let mut loans = Vec::with_capacity(count as usize);
    let mut offset = 0;
    while offset < count {
        // Por lotes: se cargan los abonos del lote, se calculan los saldos y se
        // liberan antes del siguiente lote (memoria acotada).
        let batch = repo.list(&LoanFilter {
            status,
            client: client_filter.clone(),
            limit: LOAN_PAGE,
            offset,
            ..Default::default()
        })?;
        if batch.is_empty() {
            break;
        }
        let ids: Vec<i64> = batch.iter().map(|loan| loan.id).collect();
        let mut entries = PaymentRepository::new(conn).entries_for_loans(&ids)?;
        for loan in batch {
            let payments = entries.remove(&loan.id).unwrap_or_default();
            let balance = pending_balance(&loan, &payments, today);
            loans.push(PortfolioLoan {
                loan_id: loan.id,
                client: loan.client_name,
                status: loan.status,
                start_date: loan.start_date,
                due_date: loan.due_date,
                principal: loan.principal,
                capital_pending: balance.capital_pending,
                interest_pending: balance.current_interest,
                late_interest: balance.late_interest,
                pending: balance.total(),
                days_overdue: balance.days_overdue,
            });
        }
        offset += LOAN_PAGE;
    }
    Ok(PortfolioDocument {
        cutoff: today,
        generated_at: generated_at(),
        filter_status: status.map(|s| s.as_db().to_string()),
        filter_client: client_filter,
        loans,
    })
}
