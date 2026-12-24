//! Páginas de préstamos: cartera, alta, detalle e historial de abonos, y
//! registro de abonos con previsualización y confirmación idempotente.

use axum::Extension;
use axum::extract::{Form, Path, Query, State};
use axum::response::{Html, IntoResponse, Redirect, Response};
use chrono::NaiveDate;
use loan_app::loan_service::{CreateLoanInput, LoanService};
use loan_app::payment_service::{PaymentService, RegisterPaymentInput};
use loan_domain::amortization::{AmortizationKind, AmortizationRequest};
use loan_domain::entities::{Frequency, LoanStatus};
use loan_domain::money::{Money, Rate};
use loan_storage::loan_repo::{LoanFilter, LoanOrder};
use loan_storage::payment_repo::PaymentRepository;
use rust_decimal::Decimal;
use serde::Deserialize;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;
use loan_storage::loan_repo::CondonationKind;

/// Filtros de la cartera (query string).
#[derive(Debug, Default, Deserialize)]
pub struct PortfolioQuery {
    pub cliente: Option<String>,
    pub estado: Option<String>,
    pub ok: Option<String>,
    pub error: Option<String>,
}

/// Formulario de alta/edición de préstamo.
#[derive(Debug, Deserialize)]
pub struct LoanForm {
    pub nombre_cliente: String,
    pub monto: String,
    pub interes: String,
    pub fecha: String,
    #[serde(default)]
    pub cuotas: Option<String>,
    #[serde(default)]
    pub frecuencia: Option<String>,
    #[serde(default)]
    pub fecha_vencimiento: Option<String>,
    #[serde(default)]
    pub observaciones: Option<String>,
}

/// Formulario de abono (previsualización).
#[derive(Debug, Deserialize)]
pub struct PaymentForm {
    pub monto: String,
    pub fecha: String,
    #[serde(default)]
    pub observaciones: Option<String>,
}

/// Confirmación de abono.
#[derive(Debug, Deserialize)]
pub struct PaymentConfirmation {
    pub monto: String,
    pub fecha: String,
    #[serde(default)]
    pub observaciones: Option<String>,
    pub idempotency_key: String,
}

/// Formulario de anulación (el motivo queda auditado).
#[derive(Debug, Deserialize)]
pub struct AnnulForm {
    pub motivo: String,
}

/// Formulario de condonación (`tipo`: interes | capital).
#[derive(Debug, Deserialize)]
pub struct CondonationForm {
    pub tipo: String,
    #[serde(default)]
    pub monto: Option<String>,
}

/// Formulario para eliminar condonaciones (`tipo` vacío = todas).
#[derive(Debug, Deserialize)]
pub struct ResetCondonationForm {
    #[serde(default)]
    pub tipo: Option<String>,
}

/// GET /prestamos
pub async fn list(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<PortfolioQuery>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let status = query.estado.as_deref().and_then(|value| match value {
        "activo" => Some(LoanStatus::Active),
        "pagado" => Some(LoanStatus::Paid),
        "refinanciado" => Some(LoanStatus::Refinanced),
        "consolidado" => Some(LoanStatus::Consolidated),
        "anulado" => Some(LoanStatus::Annulled),
        _ => None,
    });
    let filter = LoanFilter {
        client: query
            .cliente
            .clone()
            .filter(|value| !value.trim().is_empty()),
        status,
        limit: 200,
        offset: 0,
        order: LoanOrder::RecentFirst,
    };
    let items = with_db(&state, move |db| {
        Ok(LoanService::list_with_balances(
            db.connection(),
            &filter,
            today,
        )?)
    })
    .await?;
    let loans: Vec<_> = items
        .iter()
        .map(|item| {
            json!({
                "id": item.loan.id,
                "client": item.loan.client_name,
                "date": item.loan.start_date.to_string(),
                "status": item.loan.status.as_db(),
                "principal": item.loan.principal.to_string(),
                "capital_pending": item.balance.capital_pending.to_string(),
                "interest_pending": item.balance.current_interest.to_string(),
                "total_pending": item.balance.total().to_string(),
                "days_overdue": item.balance.days_overdue,
                "rate_percent": (item.loan.monthly_rate.value() * Decimal::ONE_HUNDRED).to_string(),
            })
        })
        .collect();

    render(
        &state.templates,
        "loans/list.html",
        json!({
            "current": "/prestamos",
            "is_admin": user.is_admin,
            "loans": loans,
            "cliente": query.cliente.unwrap_or_default(),
            "estado": query.estado.unwrap_or_default(),
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// GET /prestamos/nuevo
pub async fn new_form(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    let existing_clients = with_db(&state, |db| {
        let clients = loan_app::client_service::ClientService::list(db.connection(), 500, 0)?;
        let identities = loan_storage::portal_repo::PortalRepository::new(db.connection())
            .identity_map()
            .unwrap_or_default();
        let rows: Vec<_> = clients
            .into_iter()
            .map(|c| {
                let summary = identities.get(&c.id);
                let mut label_parts = Vec::new();
                if let Some(phone) = summary.and_then(|s| s.phone.as_deref()) {
                    label_parts.push(phone.to_string());
                }
                if let Some(alias) = summary.map(|s| s.alias.as_str()).filter(|a| !a.is_empty()) {
                    label_parts.push(alias.to_string());
                }
                json!({
                    "name": c.name,
                    "hint": label_parts.join(" · "),
                })
            })
            .collect();
        Ok(rows)
    })
    .await
    .unwrap_or_default();

    render(
        &state.templates,
        "loans/new.html",
        json!({
            "current": "/prestamos",
            "is_admin": user.is_admin,
            "today": state.today().to_string(),
            "error": null,
            "values": {},
            "existing_clients": existing_clients,
        }),
    )
}

/// POST /prestamos/nuevo
pub async fn create(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Form(form): Form<LoanForm>,
) -> Result<Response, WebError> {
    let parsed = parse_loan_form(&form);
    let input = match parsed {
        Ok(input) => input,
        Err(message) => {
            return render_form_error(&state, &form, &message, user.is_admin);
        }
    };
    match with_db(&state, move |db| {
        Ok(LoanService::create(db.connection(), &input)?)
    })
    .await
    {
        Ok(id) => Ok(Redirect::to(&format!(
            "/prestamos/{id}?ok={}",
            encode_query("Préstamo creado")
        ))
        .into_response()),
        Err(error) => Ok(render_form_error(
            &state,
            &form,
            &error.to_string(),
            user.is_admin,
        )?),
    }
}

/// Codifica un texto para usarlo como valor de query string (UTF-8 sin panic
/// en cabeceras HTTP).
pub fn encode_query_public(message: &str) -> String {
    encode_query(message)
}

/// Codifica un segmento de ruta URL según RFC 3986 (`%20` para espacios en
/// lugar de `+`, que en rutas HTTP es literal).
pub fn encode_path_segment(value: &str) -> String {
    value
        .bytes()
        .map(|byte| match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                (byte as char).to_string()
            }
            other => format!("%{other:02X}"),
        })
        .collect()
}

fn encode_query(message: &str) -> String {
    message
        .bytes()
        .map(|byte| match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                (byte as char).to_string()
            }
            b' ' => "+".to_string(),
            other => format!("%{other:02X}"),
        })
        .collect()
}

fn render_form_error(
    state: &AppState,
    form: &LoanForm,
    message: &str,
    is_admin: bool,
) -> Result<Response, WebError> {
    let html = render(
        &state.templates,
        "loans/new.html",
        json!({
            "current": "/prestamos",
            "is_admin": is_admin,
            "today": state.today().to_string(),
            "error": message,
            "values": {
                "nombre_cliente": form.nombre_cliente,
                "monto": form.monto,
                "interes": form.interes,
                "fecha": form.fecha,
                "cuotas": form.cuotas,
                "frecuencia": form.frecuencia.clone().unwrap_or_else(|| "mensual".into()),
                "fecha_vencimiento": form.fecha_vencimiento,
                "observaciones": form.observaciones,
            },
        }),
    )?;
    Ok((axum::http::StatusCode::BAD_REQUEST, html).into_response())
}

fn parse_loan_form(form: &LoanForm) -> Result<CreateLoanInput, String> {
    let amount = parse_decimal(&form.monto, "El monto")?;
    let percent = parse_decimal(&form.interes, "La tasa de interés")?;
    let rate = percent / Decimal::ONE_HUNDRED;
    let start = NaiveDate::parse_from_str(form.fecha.trim(), "%Y-%m-%d")
        .map_err(|_| "La fecha no es válida".to_string())?;
    let installments = match form
        .cuotas
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
    {
        Some(value) => Some(
            value
                .parse::<i64>()
                .map_err(|_| "El número de cuotas no es válido".to_string())?,
        ),
        None => None,
    };
    let due_date = match form
        .fecha_vencimiento
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
    {
        Some(value) => Some(
            NaiveDate::parse_from_str(value, "%Y-%m-%d")
                .map_err(|_| "La fecha de vencimiento no es válida".to_string())?,
        ),
        None => None,
    };
    Ok(CreateLoanInput {
        client_name: form.nombre_cliente.clone(),
        principal: amount,
        monthly_rate: rate,
        start_date: start,
        notes: form.observaciones.clone().unwrap_or_default(),
        installments,
        frequency: form.frecuencia.clone().unwrap_or_else(|| "mensual".into()),
        due_date,
    })
}

fn parse_decimal(value: &str, field: &str) -> Result<Decimal, String> {
    loan_app::format::parse_amount(value).ok_or_else(|| format!("{field} no es un número válido"))
}

/// GET /prestamos/{id}
pub async fn detail(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
    Query(query): Query<PortfolioQuery>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let data = with_db(&state, move |db| {
        let Some(item) = LoanService::get_with_balance(db.connection(), loan_id, today)? else {
            return Err(WebError::NotFound);
        };
        let payments = PaymentRepository::new(db.connection()).list_by_loan(loan_id)?;
        Ok((item, payments))
    })
    .await?;
    let (item, payments) = data;
    let schedule = installment_schedule(&item.loan, item.balance.total(), &payments);
    let history: Vec<_> = payments
        .iter()
        .map(|payment| {
            json!({
                "id": payment.id,
                "date": payment.date.to_string(),
                "kind": payment.kind.as_db(),
                "amount": payment.amount.to_string(),
                "capital": payment.capital.to_string(),
                "interest": payment.interest.to_string(),
                "extra": payment.extra_interest.to_string(),
                "notes": payment.notes,
            })
        })
        .collect();
    render(
        &state.templates,
        "loans/detail.html",
        json!({
            "current": "/prestamos",
            "is_admin": user.is_admin,
            "id": item.loan.id,
            "client": item.loan.client_name,
            "status": item.loan.status.as_db(),
            "principal": item.loan.principal.to_string(),
            "rate_percent": (item.loan.monthly_rate.value() * Decimal::ONE_HUNDRED).to_string(),
            "start_date": item.loan.start_date.to_string(),
            "frequency": item.loan.frequency.as_db(),
            "installments": item.loan.installments,
            "due_date": item.loan.due_date.map(|date| date.to_string()),
            "notes": item.loan.notes,
            "capital_pending": item.balance.capital_pending.to_string(),
            "interest_pending": item.balance.current_interest.to_string(),
            "total_pending": item.balance.total().to_string(),
            "days_overdue": item.balance.days_overdue,
            "late_interest": item.balance.late_interest.to_string(),
            "late_interest_positive": !item.balance.late_interest.is_zero(),
            "payments": history,
            "schedule": schedule,
            "today": today.to_string(),
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// Cronograma de cuotas pactadas con su estado (Pagada / Parcial / Pendiente).
///
/// Equivale a `_procesar_prestamos_cliente` de la versión Python: la tabla se
/// genera con capital constante y el total abonado se aplica cuota a cuota en
/// orden, con una tolerancia del 1 % por redondeos. Un préstamo pagado (o con
/// saldo ≤ 0,01) marca todas las cuotas como pagadas.
pub(crate) fn installment_schedule(
    loan: &loan_domain::entities::Loan,
    total_pending: Money,
    payments: &[loan_domain::entities::Payment],
) -> serde_json::Value {
    let Some(installments) = loan.installments.filter(|n| *n > 0) else {
        return serde_json::Value::Null;
    };
    let request = AmortizationRequest {
        amount: loan.principal,
        monthly_rate: loan.monthly_rate,
        installments,
        start: loan.start_date,
        frequency: loan.frequency,
        kind: AmortizationKind::Linear,
        first_payment: loan.due_date,
        initial_balance: None,
        capital_per_period: None,
    };
    let rows = loan_domain::amortization::table(&request);
    let fully_paid = loan.status == LoanStatus::Paid || total_pending.value() <= Decimal::new(1, 2);
    let mut remaining: Decimal = payments.iter().map(|p| p.amount.value()).sum();
    let tolerance_factor = Decimal::new(1, 2);

    let (mut paid_count, mut partial_count) = (0u32, 0u32);
    let (mut sum_capital, mut sum_interest, mut sum_total) =
        (Decimal::ZERO, Decimal::ZERO, Decimal::ZERO);
    let items: Vec<_> = rows
        .iter()
        .map(|row| {
            let due = row.installment.value();
            let tolerance = due * tolerance_factor;
            let (state, covered) = if fully_paid {
                ("pagada", due)
            } else if remaining >= due - tolerance {
                remaining -= due;
                ("pagada", due)
            } else if remaining > tolerance {
                let covered = remaining;
                remaining = Decimal::ZERO;
                ("parcial", covered)
            } else {
                remaining = Decimal::ZERO;
                ("pendiente", Decimal::ZERO)
            };
            match state {
                "pagada" => paid_count += 1,
                "parcial" => partial_count += 1,
                _ => {}
            }
            sum_capital += row.capital.value();
            sum_interest += row.interest.value();
            sum_total += due;
            json!({
                "number": row.number,
                "date": row.date.to_string(),
                "capital": row.capital.to_string(),
                "interest": row.interest.to_string(),
                "total": row.installment.to_string(),
                "balance": row.balance.to_string(),
                "covered": Money::new(covered).to_string(),
                "state": state,
            })
        })
        .collect();
    json!({
        "rows": items,
        "count": installments,
        "paid": paid_count,
        "partial": partial_count,
        "pending": installments - paid_count - partial_count,
        "total_capital": Money::new(sum_capital).to_string(),
        "total_interest": Money::new(sum_interest).to_string(),
        "total": Money::new(sum_total).to_string(),
    })
}

/// POST /prestamos/{id}/abonos → previsualización.
pub async fn preview_payment(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
    Form(form): Form<PaymentForm>,
) -> Result<Response, WebError> {
    let today = state.today();
    let amount = match parse_decimal(&form.monto, "El monto") {
        Ok(value) => value,
        Err(message) => return Ok(back_to_detail(loan_id, &message)),
    };
    let date = match NaiveDate::parse_from_str(form.fecha.trim(), "%Y-%m-%d") {
        Ok(value) => value,
        Err(_) => return Ok(back_to_detail(loan_id, "La fecha no es válida")),
    };
    let split = match with_db(&state, move |db| {
        Ok(PaymentService::preview(
            db.connection(),
            loan_id,
            amount,
            date,
            today,
        )?)
    })
    .await
    {
        Ok(split) => split,
        Err(error) => return Ok(back_to_detail(loan_id, &error.user_message())),
    };
    let key = crate::auth::generate_token();
    let html = render(
        &state.templates,
        "loans/confirm_payment.html",
        json!({
            "current": "/prestamos",
            "is_admin": user.is_admin,
            "loan_id": loan_id,
            "monto": split.amount.to_string(),
            "fecha": date.to_string(),
            "observaciones": form.observaciones.unwrap_or_default(),
            "capital": split.capital.to_string(),
            "mora": split.late_interest.to_string(),
            "interes": split.interest.to_string(),
            "extra": split.extra_interest.to_string(),
            "saldo_final": split.final_balance.to_string(),
            "idempotency_key": key,
        }),
    )?;
    Ok(html.into_response())
}

fn back_to_detail(loan_id: i64, message: &str) -> Response {
    Redirect::to(&format!(
        "/prestamos/{loan_id}?error={}",
        encode_query(message)
    ))
    .into_response()
}

/// POST /prestamos/{id}/abonos/confirmar → registro idempotente.
pub async fn confirm_payment(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
    Form(form): Form<PaymentConfirmation>,
) -> Result<Response, WebError> {
    let today = state.today();
    let amount = match parse_decimal(&form.monto, "El monto") {
        Ok(value) => value,
        Err(message) => return Ok(back_to_detail(loan_id, &message)),
    };
    let date = match NaiveDate::parse_from_str(form.fecha.trim(), "%Y-%m-%d") {
        Ok(value) => value,
        Err(_) => return Ok(back_to_detail(loan_id, "La fecha no es válida")),
    };
    let notes = form.observaciones.unwrap_or_default();
    let key = form.idempotency_key;
    let result = with_db(&state, move |db| {
        Ok(PaymentService::register_idempotent(
            db.connection(),
            &RegisterPaymentInput {
                loan_id,
                amount,
                date,
                notes,
            },
            today,
            Some(&key),
        )?)
    })
    .await;
    match result {
        Ok(_) => Ok(Redirect::to(&format!(
            "/prestamos/{loan_id}?ok={}",
            encode_query("Abono registrado")
        ))
        .into_response()),
        Err(error) => Ok(back_to_detail(loan_id, &error.user_message())),
    }
}

/// Filtro de la página de abonos (query string).
#[derive(Debug, Default, Deserialize)]
pub struct PaymentLandingQuery {
    #[serde(default)]
    pub cliente: Option<String>,
}

/// GET /abonar → selector de préstamo para abonar.
pub async fn payment_landing(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<PaymentLandingQuery>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let items = with_db(&state, move |db| {
        Ok(LoanService::list_with_balances(
            db.connection(),
            &LoanFilter {
                status: Some(LoanStatus::Active),
                limit: 200,
                ..Default::default()
            },
            today,
        )?)
    })
    .await?;
    let cliente = query.cliente.unwrap_or_default();
    let needle = loan_domain::normalization::normalize_string(&cliente);
    let loans: Vec<_> = items
        .iter()
        .filter(|item| {
            needle.is_empty()
                || loan_domain::normalization::normalize_string(&item.loan.client_name)
                    .contains(&needle)
        })
        .map(|item| {
            json!({
                "id": item.loan.id,
                "client": item.loan.client_name,
                "date": item.loan.start_date.to_string(),
                "rate_percent": (item.loan.monthly_rate.value() * Decimal::ONE_HUNDRED).to_string(),
                "capital_pending": item.balance.capital_pending.to_string(),
                "interest_pending": item.balance.current_interest.to_string(),
                "late_interest": item.balance.late_interest.to_string(),
                "days_overdue": item.balance.days_overdue,
                "total_pending": item.balance.total().to_string(),
            })
        })
        .collect();
    render(
        &state.templates,
        "loans/payment_landing.html",
        json!({
            "loans": loans,
            "cliente": cliente,
            "today": today.to_string(),
            "current": "/abonar",
            "is_admin": user.is_admin,
        }),
    )
}

/// Moneda lista para mostrar.
pub fn display_money(value: Money) -> String {
    value.to_string()
}

/// Formulario del simulador de préstamos.
#[derive(Debug, Deserialize)]
pub struct SimulationForm {
    pub monto: String,
    pub interes: String,
    pub cuotas: String,
    #[serde(default)]
    pub frecuencia: Option<String>,
    /// Sistema de amortización: `lineal` (capital constante) o `frances` (cuota fija).
    #[serde(default)]
    pub sistema: Option<String>,
    /// Cliente destinatario (opcional, solo para la propuesta PDF).
    #[serde(default)]
    pub cliente: Option<String>,
}

/// GET /prestamos/simulador
pub async fn simulator_form(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    render(
        &state.templates,
        "loans/simulator.html",
        json!({
            "current": "/prestamos",
            "is_admin": user.is_admin,
            "today": state.today().to_string(),
            "error": null,
            "values": {},
            "result": null,
            "rows": [],
        }),
    )
}

/// POST /prestamos/simulador (misma matemática lineal que el original).
pub async fn simulate(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Form(form): Form<SimulationForm>,
) -> Result<Response, WebError> {
    let simulation = match compute_simulation(&form, state.today()) {
        Ok(value) => value,
        Err(message) => return Ok(simulator_error(&state, &form, &message, user.is_admin)),
    };
    let table = &simulation.table;
    let total = simulation.total;
    let total_interest = simulation.total_interest;
    let rows: Vec<_> = table
        .iter()
        .map(|row| {
            json!({
                "number": row.number,
                "date": row.date.to_string(),
                "installment": row.installment.to_string(),
                "capital": row.capital.to_string(),
                "interest": row.interest.to_string(),
                "balance": row.balance.to_string(),
            })
        })
        .collect();
    let html = render(
        &state.templates,
        "loans/simulator.html",
        json!({
            "current": "/prestamos",
            "is_admin": user.is_admin,
            "today": state.today().to_string(),
            "error": null,
            "values": {
                "monto": form.monto,
                "interes": form.interes,
                "cuotas": form.cuotas,
                "frecuencia": form.frecuencia.clone().unwrap_or_else(|| "mensual".into()),
                "sistema": form.sistema.clone().unwrap_or_else(|| "lineal".into()),
                "cliente": form.cliente.clone().unwrap_or_default(),
            },
            "result": {
                "total": total.to_string(),
                "interest": total_interest.to_string(),
                "first": table.first().map(|row| row.installment.to_string()),
                "last": table.last().map(|row| row.installment.to_string()),
            },
            "rows": rows,
        }),
    )?;
    Ok(html.into_response())
}

/// Resultado validado de una simulación de préstamo.
struct Simulation {
    table: Vec<loan_domain::amortization::AmortizationRow>,
    total: Money,
    total_interest: Money,
    amount: Decimal,
    percent: Decimal,
    installments: u32,
    frequency: Frequency,
    kind: AmortizationKind,
}

/// Valida el formulario del simulador y calcula el plan de amortización.
fn compute_simulation(form: &SimulationForm, today: NaiveDate) -> Result<Simulation, String> {
    let amount = parse_decimal(&form.monto, "El monto")?;
    let percent = parse_decimal(&form.interes, "La tasa de interés")?;
    let installments = form
        .cuotas
        .trim()
        .parse::<u32>()
        .map_err(|_| "El número de cuotas debe ser entero".to_string())?;
    let frequency = Frequency::from_db(form.frecuencia.as_deref().unwrap_or("mensual"));
    let kind = match form
        .sistema
        .as_deref()
        .map(str::trim)
        .unwrap_or("lineal")
        .to_lowercase()
        .as_str()
    {
        "frances" | "francés" | "cuota_fija" => AmortizationKind::French,
        _ => AmortizationKind::Linear,
    };
    if amount <= Decimal::ZERO || installments == 0 {
        return Err("El monto y las cuotas deben ser mayores a 0".into());
    }
    if !(Decimal::ZERO..=Decimal::ONE_HUNDRED).contains(&percent) {
        return Err("La tasa de interés debe estar entre 0% y 100%".into());
    }
    if installments > 360 {
        return Err("El número de cuotas debe estar entre 1 y 360".into());
    }
    let request = AmortizationRequest {
        amount: Money::new(amount),
        monthly_rate: Rate::new(percent / Decimal::ONE_HUNDRED),
        installments,
        start: today,
        frequency,
        kind,
        first_payment: None,
        initial_balance: None,
        capital_per_period: None,
    };
    let table = loan_domain::amortization::table(&request);
    let total_interest = table
        .iter()
        .fold(Money::ZERO, |sum, row| sum + row.interest);
    let total = table
        .iter()
        .fold(Money::ZERO, |sum, row| sum + row.installment);
    Ok(Simulation {
        table,
        total,
        total_interest,
        amount,
        percent,
        installments,
        frequency,
        kind,
    })
}

/// POST /prestamos/simulador/exportar-pdf
pub async fn simulate_pdf(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Form(form): Form<SimulationForm>,
) -> Result<Response, WebError> {
    let simulation = match compute_simulation(&form, state.today()) {
        Ok(value) => value,
        Err(message) => return Ok(simulator_error(&state, &form, &message, user.is_admin)),
    };
    let document = loan_app::reports::documents::simulation::SimulationDocument {
        client: form
            .cliente
            .clone()
            .map(|value| value.trim().to_string())
            .filter(|value| !value.is_empty()),
        generated_at: chrono::Local::now().format("%Y-%m-%d %H:%M").to_string(),
        amount: Money::new(simulation.amount),
        monthly_rate: Rate::new(simulation.percent / Decimal::ONE_HUNDRED),
        installments: simulation.installments,
        frequency: simulation.frequency,
        kind: simulation.kind,
        start: state.today(),
        rows: simulation.table,
    };
    let pdf = crate::routes::report_pages::render_pdf_blocking(move || {
        loan_app::reports::documents::simulation::render_simulation(&document)
    })
    .await?;
    Ok(crate::routes::report_pages::pdf_response(
        pdf,
        "simulacion-prestamo.pdf",
    ))
}

fn simulator_error(
    state: &AppState,
    form: &SimulationForm,
    message: &str,
    is_admin: bool,
) -> Response {
    match render(
        &state.templates,
        "loans/simulator.html",
        json!({
            "current": "/prestamos",
            "is_admin": is_admin,
            "today": state.today().to_string(),
            "error": message,
            "values": {
                "monto": form.monto,
                "interes": form.interes,
                "cuotas": form.cuotas,
                "frecuencia": form.frecuencia.clone().unwrap_or_else(|| "mensual".into()),
                "sistema": form.sistema.clone().unwrap_or_else(|| "lineal".into()),
                "cliente": form.cliente.clone().unwrap_or_default(),
            },
            "result": null,
            "rows": [],
        }),
    ) {
        Ok(html) => (axum::http::StatusCode::BAD_REQUEST, html).into_response(),
        Err(error) => error.into_response(),
    }
}

/// GET /prestamos/{id}/editar
pub async fn edit_form(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
) -> Result<Html<String>, WebError> {
    let loan = with_db(&state, move |db| {
        Ok(LoanService::get(db.connection(), loan_id)?)
    })
    .await?
    .ok_or(WebError::NotFound)?;
    render(
        &state.templates,
        "loans/edit.html",
        json!({
            "current": "/prestamos",
            "is_admin": user.is_admin,
            "today": state.today().to_string(),
            "id": loan.id,
            "error": null,
            "values": {
                "nombre_cliente": loan.client_name,
                "monto": loan.principal.to_string(),
                "interes": (loan.monthly_rate.value() * Decimal::ONE_HUNDRED).to_string(),
                "fecha": loan.start_date.to_string(),
                "cuotas": loan.installments,
                "frecuencia": loan.frequency.as_db(),
                "fecha_vencimiento": loan.due_date.map(|date| date.to_string()),
                "observaciones": loan.notes,
            },
        }),
    )
}

/// POST /prestamos/{id}/editar
pub async fn update(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
    Form(form): Form<LoanForm>,
) -> Result<Response, WebError> {
    let parsed = parse_loan_form(&form);
    let input = match parsed {
        Ok(input) => loan_app::loan_service::UpdateLoanInput {
            id: loan_id,
            client_name: input.client_name,
            principal: input.principal,
            monthly_rate: input.monthly_rate,
            start_date: input.start_date,
            notes: input.notes,
            installments: input.installments,
            frequency: input.frequency,
            due_date: input.due_date,
        },
        Err(message) => return Ok(edit_error(&state, loan_id, &form, &message, user.is_admin)),
    };
    match with_db(&state, move |db| {
        Ok(LoanService::update(db.connection(), &input)?)
    })
    .await
    {
        Ok(true) => Ok(Redirect::to(&format!(
            "/prestamos/{loan_id}?ok={}",
            encode_query("Préstamo actualizado")
        ))
        .into_response()),
        Ok(false) => Ok(back_to_detail(loan_id, "El préstamo no existe")),
        Err(error) => Ok(edit_error(
            &state,
            loan_id,
            &form,
            &error.user_message(),
            user.is_admin,
        )),
    }
}

fn edit_error(
    state: &AppState,
    loan_id: i64,
    form: &LoanForm,
    message: &str,
    is_admin: bool,
) -> Response {
    match render(
        &state.templates,
        "loans/edit.html",
        json!({
            "current": "/prestamos",
            "is_admin": is_admin,
            "today": state.today().to_string(),
            "id": loan_id,
            "error": message,
            "values": {
                "nombre_cliente": form.nombre_cliente,
                "monto": form.monto,
                "interes": form.interes,
                "fecha": form.fecha,
                "cuotas": form.cuotas,
                "frecuencia": form.frecuencia.clone().unwrap_or_else(|| "mensual".into()),
                "fecha_vencimiento": form.fecha_vencimiento,
                "observaciones": form.observaciones,
            },
        }),
    ) {
        Ok(html) => (axum::http::StatusCode::BAD_REQUEST, html).into_response(),
        Err(error) => error.into_response(),
    }
}

/// POST /prestamos/{id}/eliminar (solo activos sin historial).
pub async fn delete(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
) -> Result<Response, WebError> {
    let result = with_db(&state, move |db| {
        Ok(LoanService::delete(db.connection(), loan_id)?)
    })
    .await;
    Ok(match result {
        Ok(true) => Redirect::to(&format!(
            "/prestamos?ok={}",
            encode_query("Préstamo eliminado")
        ))
        .into_response(),
        Ok(false) => back_to_detail(loan_id, "El préstamo no existe"),
        Err(error) => back_to_detail(loan_id, &error.user_message()),
    })
}

/// POST /prestamos/{id}/anular (conserva el historial y audita el motivo).
pub async fn annul(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
    Form(form): Form<AnnulForm>,
) -> Result<Response, WebError> {
    let actor = user.username;
    let reason = form.motivo;
    let result = with_db(&state, move |db| {
        Ok(LoanService::annul(
            db.connection(),
            loan_id,
            &reason,
            &actor,
        )?)
    })
    .await;
    Ok(match result {
        Ok(true) => Redirect::to(&format!(
            "/prestamos/{loan_id}?ok={}",
            encode_query("Préstamo anulado; historial conservado")
        ))
        .into_response(),
        Ok(false) => back_to_detail(loan_id, "El préstamo no existe"),
        Err(error) => back_to_detail(loan_id, &error.user_message()),
    })
}

/// POST /prestamos/{id}/condonar
pub async fn condone(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
    Form(form): Form<CondonationForm>,
) -> Result<Response, WebError> {
    let today = state.today();
    let amount = match form
        .monto
        .as_deref()
        .map(str::trim)
        .filter(|value| !value.is_empty())
    {
        Some(value) => match parse_decimal(value, "El monto") {
            Ok(amount) => Some(amount),
            Err(message) => return Ok(back_to_detail(loan_id, &message)),
        },
        None => None,
    };
    let kind = form.tipo.trim().to_lowercase();
    if kind != "interes" && kind != "capital" {
        return Ok(back_to_detail(
            loan_id,
            "El tipo de condonación no es válido",
        ));
    }
    let result = with_db(&state, move |db| {
        let done = match kind.as_str() {
            "interes" => LoanService::condone_interest(db.connection(), loan_id, amount, today)?,
            _ => LoanService::condone_capital(db.connection(), loan_id, amount, today)?,
        };
        Ok(done)
    })
    .await;
    Ok(match result {
        Ok(true) => Redirect::to(&format!(
            "/prestamos/{loan_id}?ok={}",
            encode_query("Condonación aplicada")
        ))
        .into_response(),
        Ok(false) => back_to_detail(
            loan_id,
            "No se pudo condonar (préstamo no activo o sin saldo)",
        ),
        Err(error) => back_to_detail(loan_id, &error.user_message()),
    })
}

/// POST /prestamos/{id}/condonaciones/eliminar
pub async fn reset_condonations(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
    Form(form): Form<ResetCondonationForm>,
) -> Result<Response, WebError> {
    let kind = match form.tipo.as_deref().map(str::trim) {
        Some("interes") => Some(CondonationKind::Interest),
        Some("capital") => Some(CondonationKind::Capital),
        Some("mora") => Some(CondonationKind::LateInterest),
        _ => None,
    };
    let result = with_db(&state, move |db| {
        Ok(LoanService::reset_condonations(
            db.connection(),
            loan_id,
            kind,
        )?)
    })
    .await;
    Ok(match result {
        Ok(true) => Redirect::to(&format!(
            "/prestamos/{loan_id}?ok={}",
            encode_query("Condonaciones eliminadas")
        ))
        .into_response(),
        Ok(false) => back_to_detail(loan_id, "No hay condonaciones que eliminar"),
        Err(error) => back_to_detail(loan_id, &error.user_message()),
    })
}

/// POST /prestamos/{id}/abonos/{payment_id}/eliminar (revierte el abono).
pub async fn revert_payment(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path((loan_id, payment_id)): Path<(i64, i64)>,
) -> Result<Response, WebError> {
    let result = with_db(&state, move |db| {
        // El abono debe pertenecer al préstamo de la ruta (SEC-10): si no, se
        // comporta como inexistente en lugar de revertir el de otro préstamo.
        let belongs = PaymentRepository::new(db.connection())
            .get(payment_id)?
            .is_some_and(|payment| payment.loan_id == loan_id);
        if !belongs {
            return Ok(None);
        }
        Ok(Some(PaymentService::revert(db.connection(), payment_id)?))
    })
    .await;
    Ok(match result {
        Ok(Some(true)) => Redirect::to(&format!(
            "/prestamos/{loan_id}?ok={}",
            encode_query("Abono revertido")
        ))
        .into_response(),
        Ok(_) => back_to_detail(loan_id, "El abono no existe en este préstamo"),
        Err(error) => back_to_detail(loan_id, &error.user_message()),
    })
}
