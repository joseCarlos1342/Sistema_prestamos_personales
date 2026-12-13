//! Páginas de refinanciamiento: selección, simulación, ejecución, historial y
//! reversión.

use axum::Extension;
use axum::extract::{Form, Path, Query, State};
use axum::response::{Html, IntoResponse, Redirect, Response};
use loan_app::consolidation_service::{RefinanceInput, RefinancingService};
use loan_domain::entities::LoanStatus;
use loan_storage::loan_repo::{LoanFilter, LoanOrder, LoanRepository};
use rust_decimal::Decimal;
use serde::Deserialize;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Query con cliente y mensajes.
#[derive(Debug, Default, Deserialize)]
pub struct RefinanceQuery {
    pub cliente: Option<String>,
    pub ok: Option<String>,
    pub error: Option<String>,
}

/// Formulario de refinanciamiento.
#[derive(Debug, Deserialize)]
pub struct RefinanceForm {
    pub prestamo_id: i64,
    pub cliente: String,
    #[serde(default)]
    pub tasa: Option<String>,
    #[serde(default)]
    pub cuotas: Option<String>,
    #[serde(default)]
    pub frecuencia: Option<String>,
    #[serde(default)]
    pub capital_adicional: Option<String>,
    #[serde(default)]
    pub incluir_intereses: Option<String>,
    #[serde(default)]
    pub observaciones: Option<String>,
}

fn parse_input(form: &RefinanceForm) -> Result<RefinanceInput, String> {
    let parse_decimal = |value: Option<&str>| -> Result<Option<Decimal>, String> {
        match value.map(str::trim).filter(|v| !v.is_empty()) {
            Some(text) => loan_app::format::parse_amount(text)
                .map(Some)
                .ok_or_else(|| "Hay un número inválido en el formulario".to_string()),
            None => Ok(None),
        }
    };
    let rate = parse_decimal(form.tasa.as_deref())?.map(|percent| percent / Decimal::ONE_HUNDRED);
    let additional = parse_decimal(form.capital_adicional.as_deref())?.unwrap_or_default();
    let installments = match form
        .cuotas
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
    {
        Some(value) => Some(
            value
                .parse::<u32>()
                .map_err(|_| "Las cuotas no son válidas".to_string())?,
        ),
        None => None,
    };
    Ok(RefinanceInput {
        loan_id: form.prestamo_id,
        new_rate: rate,
        installments,
        frequency: form.frecuencia.clone().filter(|value| !value.is_empty()),
        additional_capital: additional,
        include_interest: form.incluir_intereses.as_deref() != Some("0"),
        notes: form.observaciones.clone().unwrap_or_default(),
    })
}

/// GET /refinanciamiento
pub async fn index(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<RefinanceQuery>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let client = query.cliente.clone();
    let loans = with_db(&state, move |db| {
        Ok(loan_app::loan_service::LoanService::list_with_balances(
            db.connection(),
            &LoanFilter {
                client,
                status: Some(LoanStatus::Active),
                limit: 500,
                order: LoanOrder::OldestFirst,
                ..Default::default()
            },
            today,
        )?)
    })
    .await?;
    let rows: Vec<_> = loans
        .iter()
        .map(|item| {
            json!({
                "id": item.loan.id,
                "client": item.loan.client_name,
                "date": item.loan.start_date.to_string(),
                "rate_percent": (item.loan.monthly_rate.value() * Decimal::ONE_HUNDRED).to_string(),
                "capital": item.balance.capital_pending.to_string(),
                "interest": item.balance.current_interest.to_string(),
                "total": item.balance.total().to_string(),
            })
        })
        .collect();
    render(
        &state.templates,
        "refinancing/index.html",
        json!({
            "current": "/refinanciamiento",
            "is_admin": user.is_admin,
            "cliente": query.cliente.unwrap_or_default(),
            "loans": rows,
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// POST /refinanciamiento/simular
pub async fn simulate(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Form(form): Form<RefinanceForm>,
) -> Result<Response, WebError> {
    let input = match parse_input(&form) {
        Ok(input) => input,
        Err(message) => return Ok(back(&form.cliente, false, &message)),
    };
    let today = state.today();
    match with_db(&state, move |db| {
        Ok(RefinancingService::simulate(
            db.connection(),
            &input,
            today,
        )?)
    })
    .await
    {
        Ok(simulation) => {
            let html = render(
                &state.templates,
                "refinancing/simulation.html",
                json!({
                    "current": "/refinanciamiento",
                    "cliente": form.cliente,
                    "prestamo_id": form.prestamo_id,
                    "tasa": form.tasa.unwrap_or_default(),
                    "cuotas": form.cuotas.unwrap_or_default(),
                    "frecuencia": form.frecuencia.clone().unwrap_or_else(|| "mensual".into()),
                    "capital_adicional": form.capital_adicional.unwrap_or_default(),
                    "incluir": form.incluir_intereses.as_deref() != Some("0"),
                    "observaciones": form.observaciones.unwrap_or_default(),
                    "client_name": simulation.client_name,
                    "capital": simulation.capital.to_string(),
                    "interest": simulation.interest.to_string(),
                    "late_interest": simulation.late_interest.to_string(),
                    "has_late_interest": simulation.late_interest.is_positive(),
                    "total_pending": simulation.total_pending.to_string(),
                    "additional": simulation.additional.to_string(),
                    "new_total": simulation.new_total.to_string(),
                    "current_rate": (simulation.current_rate * Decimal::ONE_HUNDRED).to_string(),
                    "new_rate": (simulation.new_rate * Decimal::ONE_HUNDRED).to_string(),
                    "new_installment": simulation.new_installment.map(|value| value.to_string()),
                    "rate_difference": (simulation.rate_difference * Decimal::ONE_HUNDRED).to_string(),
                    "estimated_saving": simulation.estimated_saving.to_string(),
                }),
            )?;
            Ok(html.into_response())
        }
        Err(error) => Ok(back(&form.cliente, false, &error.user_message())),
    }
}

/// POST /refinanciamiento/ejecutar
pub async fn execute(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Form(form): Form<RefinanceForm>,
) -> Result<Response, WebError> {
    let input = match parse_input(&form) {
        Ok(input) => input,
        Err(message) => return Ok(back(&form.cliente, false, &message)),
    };
    let today = state.today();
    match with_db(&state, move |db| {
        Ok(RefinancingService::refinance(
            db.connection(),
            &input,
            today,
        )?)
    })
    .await
    {
        Ok(result) => Ok(Redirect::to(&format!(
            "/prestamos/{}?ok={}",
            result.new_loan_id,
            crate::routes::loan_pages::encode_query_public("Refinanciamiento completado")
        ))
        .into_response()),
        Err(error) => Ok(back(&form.cliente, false, &error.user_message())),
    }
}

/// GET /refinanciamiento/historial
pub async fn history(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<RefinanceQuery>,
) -> Result<Html<String>, WebError> {
    let client = query
        .cliente
        .clone()
        .filter(|value| !value.trim().is_empty());
    let rows = with_db(&state, move |db| {
        let mut statement = db.connection().prepare(
            "SELECT r.id, r.fecha_refinanciamiento, p.nombre_cliente,
                    r.prestamo_original_id, r.prestamo_refinanciado_id,
                    r.saldo_pendiente_original, r.capital_adicional,
                    r.nuevo_capital_total, r.nueva_tasa_interes, r.nuevas_cuotas,
                    r.ahorro_interes_estimado
             FROM refinanciamientos r
             JOIN prestamos p ON r.prestamo_original_id = p.id
             WHERE ?1 IS NULL OR NORMALIZE(p.nombre_cliente) = NORMALIZE(?1)
             ORDER BY r.fecha_refinanciamiento DESC, r.id DESC",
        )?;
        let items = statement
            .query_map([client.as_deref()], |row| {
                Ok(json!({
                    "id": row.get::<_, i64>(0)?,
                    "date": row.get::<_, String>(1)?,
                    "client": row.get::<_, String>(2)?,
                    "original_id": row.get::<_, i64>(3)?,
                    "new_id": row.get::<_, i64>(4)?,
                    "previous_balance": row.get::<_, Option<f64>>(5)?.unwrap_or(0.0),
                    "additional": row.get::<_, Option<f64>>(6)?.unwrap_or(0.0),
                    "new_total": row.get::<_, Option<f64>>(7)?.unwrap_or(0.0),
                    "new_rate": row.get::<_, Option<f64>>(8)?.unwrap_or(0.0),
                    "installments": loan_storage::mappers::int_from_value(row.get(9)?),
                    "saving": row.get::<_, Option<f64>>(10)?.unwrap_or(0.0),
                }))
            })?
            .collect::<Result<Vec<_>, _>>()?;
        Ok(items)
    })
    .await?;
    render(
        &state.templates,
        "refinancing/history.html",
        json!({ "current": "/refinanciamiento", "is_admin": user.is_admin, "items": rows,
                "cliente": query.cliente.unwrap_or_default(),
                "ok": query.ok, "error": query.error }),
    )
}

/// POST /refinanciamiento/deshacer/{id}
pub async fn undo(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(id): Path<i64>,
) -> Result<Response, WebError> {
    match with_db(&state, move |db| {
        RefinancingService::undo(db.connection(), id)?;
        Ok(())
    })
    .await
    {
        Ok(()) => Ok(Redirect::to(&format!(
            "/refinanciamiento/historial?ok={}",
            crate::routes::loan_pages::encode_query_public("Refinanciamiento deshecho")
        ))
        .into_response()),
        Err(error) => Ok(back(
            "",
            false,
            &format!("No se pudo deshacer: {}", error.user_message()),
        )),
    }
}

fn back(client: &str, success: bool, message: &str) -> Response {
    let key = if success { "ok" } else { "error" };
    Redirect::to(&format!(
        "/refinanciamiento?cliente={}&{key}={}",
        crate::routes::loan_pages::encode_query_public(client),
        crate::routes::loan_pages::encode_query_public(message)
    ))
    .into_response()
}

/// Fila completa de un refinanciamiento.
fn load_refinancing(
    conn: &rusqlite::Connection,
    id: i64,
) -> Result<Option<serde_json::Value>, WebError> {
    use rusqlite::OptionalExtension;
    let row = conn
        .query_row(
            "SELECT r.id, r.fecha_refinanciamiento, r.usuario, r.observaciones,
                    r.prestamo_original_id, r.prestamo_refinanciado_id,
                    r.saldo_pendiente_original, r.interes_original,
                    r.capital_adicional, r.nuevo_capital_total,
                    r.nueva_tasa_interes, r.nuevas_cuotas, r.nueva_frecuencia,
                    r.ahorro_interes_estimado, r.diferencia_tasa,
                    p.nombre_cliente
             FROM refinanciamientos r
             JOIN prestamos p ON r.prestamo_original_id = p.id
             WHERE r.id = ?1",
            [id],
            |row| {
                Ok(json!({
                    "id": row.get::<_, i64>(0)?,
                    "date": row.get::<_, String>(1)?,
                    "user": row.get::<_, Option<String>>(2)?.unwrap_or_else(|| "Sistema".into()),
                    "notes": row.get::<_, Option<String>>(3)?.unwrap_or_default(),
                    "original_id": row.get::<_, i64>(4)?,
                    "new_id": row.get::<_, i64>(5)?,
                    "previous_balance": row.get::<_, Option<f64>>(6)?.unwrap_or(0.0),
                    "original_interest": row.get::<_, Option<f64>>(7)?.unwrap_or(0.0),
                    "additional": row.get::<_, Option<f64>>(8)?.unwrap_or(0.0),
                    "new_total": row.get::<_, Option<f64>>(9)?.unwrap_or(0.0),
                    "new_rate": row.get::<_, Option<f64>>(10)?.unwrap_or(0.0),
                    "installments": loan_storage::mappers::int_from_value(row.get(11)?),
                    "frequency": row.get::<_, Option<String>>(12)?.unwrap_or_else(|| "mensual".into()),
                    "saving": row.get::<_, Option<f64>>(13)?.unwrap_or(0.0),
                    "rate_difference": row.get::<_, Option<f64>>(14)?.unwrap_or(0.0),
                    "client": row.get::<_, String>(15)?,
                }))
            },
        )
        .optional()?;
    Ok(row)
}

/// GET /refinanciamiento/detalle/{id}
pub async fn detail(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(id): Path<i64>,
) -> Result<Html<String>, WebError> {
    let item = with_db(&state, move |db| load_refinancing(db.connection(), id))
        .await?
        .ok_or(WebError::NotFound)?;
    render(
        &state.templates,
        "refinancing/detail.html",
        json!({ "current": "/refinanciamiento", "is_admin": user.is_admin, "item": item }),
    )
}

/// GET /refinanciamiento/detalle/{id}/exportar (PDF)
pub async fn export_detail(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(id): Path<i64>,
) -> Result<Response, WebError> {
    let today = state.today();
    let (item, original_rate, new_loan_rate) = with_db(&state, move |db| {
        let item = load_refinancing(db.connection(), id)?.ok_or(WebError::NotFound)?;
        let original = item["original_id"].as_i64().and_then(|loan_id| {
            LoanRepository::new(db.connection())
                .get(loan_id)
                .ok()
                .flatten()
        });
        let new_loan = item["new_id"].as_i64().and_then(|loan_id| {
            LoanRepository::new(db.connection())
                .get(loan_id)
                .ok()
                .flatten()
        });
        let _ = today;
        Ok((
            item,
            original.map(|loan| loan.monthly_rate),
            new_loan.map(|loan| loan.monthly_rate),
        ))
    })
    .await?;
    let money = |key: &str| {
        item[key]
            .as_f64()
            .and_then(loan_domain::money::Money::from_f64_repr)
            .unwrap_or_default()
    };
    let rate = |key: &str| {
        loan_domain::money::Rate::new(
            item[key]
                .as_f64()
                .and_then(Decimal::from_f64_retain)
                .unwrap_or_default(),
        )
    };
    let document = loan_app::reports::documents::refinancing::RefinancingReceipt {
        id,
        date: item["date"].as_str().unwrap_or_default().to_string(),
        user: item["user"].as_str().unwrap_or("Sistema").to_string(),
        client: item["client"].as_str().unwrap_or_default().to_string(),
        original_id: item["original_id"].as_i64().unwrap_or_default(),
        new_id: item["new_id"].as_i64().unwrap_or_default(),
        previous_balance: money("previous_balance"),
        original_interest: money("original_interest"),
        additional: money("additional"),
        new_total: money("new_total"),
        original_rate,
        new_rate: new_loan_rate.unwrap_or_else(|| rate("new_rate")),
        installments: item["installments"].as_i64().map(|value| value as u32),
        frequency: loan_domain::entities::Frequency::from_db(
            item["frequency"].as_str().unwrap_or("mensual"),
        ),
        saving: money("saving"),
        rate_difference: rate("rate_difference"),
        notes: item["notes"].as_str().unwrap_or_default().to_string(),
        generated_at: chrono::Local::now().format("%Y-%m-%d %H:%M").to_string(),
    };
    let pdf = crate::routes::report_pages::render_pdf_blocking(move || {
        loan_app::reports::documents::refinancing::render_receipt(&document)
    })
    .await?;
    Ok(crate::routes::report_pages::pdf_response(
        pdf,
        &format!("comprobante-refinanciamiento-{id}.pdf"),
    ))
}

/// POST /refinanciamiento/propuesta.pdf
///
/// Genera la propuesta de la simulación actual. No ejecuta la operación: solo
/// reproduce el cálculo validado por el servidor.
pub async fn proposal_pdf(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Form(form): Form<RefinanceForm>,
) -> Result<Response, WebError> {
    let input = match parse_input(&form) {
        Ok(input) => input,
        Err(message) => return Ok(back(&form.cliente, false, &message)),
    };
    let installments = input.installments;
    let include_interest = input.include_interest;
    let notes = input.notes.clone();
    let frequency =
        loan_domain::entities::Frequency::from_db(form.frecuencia.as_deref().unwrap_or("mensual"));
    let today = state.today();
    match with_db(&state, move |db| {
        Ok(RefinancingService::simulate(
            db.connection(),
            &input,
            today,
        )?)
    })
    .await
    {
        Ok(simulation) => {
            let document = loan_app::reports::documents::refinancing::RefinancingProposal {
                loan_id: simulation.loan_id,
                client: simulation.client_name,
                cutoff: today,
                generated_at: chrono::Local::now().format("%Y-%m-%d %H:%M").to_string(),
                capital: simulation.capital,
                interest: simulation.interest,
                late_interest: simulation.late_interest,
                total_pending: simulation.total_pending,
                additional: simulation.additional,
                new_total: simulation.new_total,
                current_rate: loan_domain::money::Rate::new(simulation.current_rate),
                new_rate: loan_domain::money::Rate::new(simulation.new_rate),
                new_installment: simulation.new_installment,
                rate_difference: loan_domain::money::Rate::new(simulation.rate_difference),
                estimated_saving: simulation.estimated_saving,
                installments,
                frequency,
                include_interest,
                notes,
            };
            let loan_id = simulation.loan_id;
            let pdf = crate::routes::report_pages::render_pdf_blocking(move || {
                loan_app::reports::documents::refinancing::render_proposal(&document)
            })
            .await?;
            Ok(crate::routes::report_pages::pdf_response(
                pdf,
                &format!("propuesta-refinanciamiento-{loan_id}.pdf"),
            ))
        }
        Err(error) => Ok(back(&form.cliente, false, &error.user_message())),
    }
}
