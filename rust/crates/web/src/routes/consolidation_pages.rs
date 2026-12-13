//! Páginas de consolidación: selección por cliente, simulación, ejecución,
//! historial, detalle y reversión.

use axum::Extension;
use axum::extract::{Path, Query, RawForm, State};
use axum::response::{Html, IntoResponse, Redirect, Response};
use loan_app::consolidation_service::{ConsolidationInput, ConsolidationService};
use loan_domain::entities::LoanStatus;
use loan_storage::loan_repo::{LoanFilter, LoanOrder};
use rust_decimal::Decimal;
use serde::Deserialize;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Query con cliente y mensajes.
#[derive(Debug, Default, Deserialize)]
pub struct ConsolidationQuery {
    pub cliente: Option<String>,
    pub ok: Option<String>,
    pub error: Option<String>,
}

/// Formulario de consolidación.
#[derive(Debug, Deserialize)]
pub struct ConsolidationForm {
    pub cliente: String,
    /// IDs separados por comas.
    pub ids: String,
    #[serde(default)]
    pub tasa: Option<String>,
    #[serde(default)]
    pub cuotas: Option<String>,
    #[serde(default)]
    pub frecuencia: Option<String>,
    #[serde(default)]
    pub incluir_intereses: Option<String>,
    #[serde(default)]
    pub observaciones: Option<String>,
}

fn parse_ids(text: &str) -> Result<Vec<i64>, String> {
    let ids: Vec<i64> = text
        .split(',')
        .filter(|part| !part.trim().is_empty())
        .map(|part| {
            part.trim()
                .parse()
                .map_err(|_| "Los préstamos seleccionados no son válidos".to_string())
        })
        .collect::<Result<_, _>>()?;
    if ids.is_empty() {
        return Err("Selecciona al menos un préstamo".into());
    }
    Ok(ids)
}

/// Parsea el formulario crudo para admitir `ids` repetidos (checkboxes) sin
/// depender de JavaScript.
fn parse_raw_form(raw: &[u8]) -> Result<ConsolidationForm, String> {
    let mut form = ConsolidationForm {
        cliente: String::new(),
        ids: String::new(),
        tasa: None,
        cuotas: None,
        frecuencia: None,
        incluir_intereses: None,
        observaciones: None,
    };
    let mut ids = Vec::new();
    for (key, value) in url::form_urlencoded::parse(raw) {
        let value = value.into_owned();
        match key.as_ref() {
            "ids" | "seleccion" => {
                for part in value.split(',').filter(|p| !p.trim().is_empty()) {
                    let id: i64 = part
                        .trim()
                        .parse()
                        .map_err(|_| "Los préstamos seleccionados no son válidos".to_string())?;
                    ids.push(id);
                }
            }
            "cliente" => form.cliente = value,
            "tasa" => form.tasa = Some(value),
            "cuotas" => form.cuotas = Some(value),
            "frecuencia" => form.frecuencia = Some(value),
            "incluir_intereses" => form.incluir_intereses = Some(value),
            "observaciones" => form.observaciones = Some(value),
            _ => {}
        }
    }
    ids.sort_unstable();
    ids.dedup();
    form.ids = ids.iter().map(i64::to_string).collect::<Vec<_>>().join(",");
    Ok(form)
}

fn parse_input(form: &ConsolidationForm) -> Result<ConsolidationInput, String> {
    let ids = parse_ids(&form.ids)?;
    let rate = match form
        .tasa
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
    {
        Some(value) => Some(
            loan_app::format::parse_amount(value)
                .ok_or_else(|| "La tasa no es válida".to_string())?
                / Decimal::ONE_HUNDRED,
        ),
        None => None,
    };
    let installments = match form
        .cuotas
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
    {
        Some(value) => Some(
            value
                .parse::<u32>()
                .map_err(|_| "Las cuotas no son válidas")?,
        ),
        None => None,
    };
    Ok(ConsolidationInput {
        loan_ids: ids,
        client_name: form.cliente.clone(),
        new_rate: rate,
        installments,
        frequency: form.frecuencia.clone().unwrap_or_else(|| "mensual".into()),
        include_interest: form.incluir_intereses.as_deref() != Some("0"),
        notes: form.observaciones.clone().unwrap_or_default(),
    })
}

/// GET /consolidacion
pub async fn index(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<ConsolidationQuery>,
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

    let mut rows = Vec::new();
    for item in &loans {
        rows.push(json!({
            "id": item.loan.id,
            "client": item.loan.client_name,
            "date": item.loan.start_date.to_string(),
            "rate_percent": (item.loan.monthly_rate.value() * Decimal::ONE_HUNDRED).to_string(),
            "capital": item.balance.capital_pending.to_string(),
            "interest": item.balance.current_interest.to_string(),
            "total": item.balance.total().to_string(),
            "installments": item.loan.installments,
        }));
    }
    render(
        &state.templates,
        "consolidation/index.html",
        json!({
            "current": "/consolidacion",
            "is_admin": user.is_admin,
            "cliente": query.cliente.unwrap_or_default(),
            "loans": rows,
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// POST /consolidacion/simular
pub async fn simulate(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    RawForm(raw): RawForm,
) -> Result<Response, WebError> {
    let form = match parse_raw_form(&raw) {
        Ok(form) => form,
        Err(message) => return Ok(back("", false, &message)),
    };
    let input = match parse_input(&form) {
        Ok(input) => input,
        Err(message) => return Ok(back(&form.cliente, false, &message)),
    };
    let today = state.today();
    match with_db(&state, move |db| {
        Ok(ConsolidationService::simulate(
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
                "consolidation/simulation.html",
                json!({
                    "current": "/consolidacion",
                    "cliente": form.cliente,
                    "ids": form.ids,
                    "tasa": form.tasa.unwrap_or_default(),
                    "cuotas": form.cuotas.unwrap_or_default(),
                    "frecuencia": form.frecuencia.clone().unwrap_or_else(|| "mensual".into()),
                    "incluir": form.incluir_intereses.as_deref() != Some("0"),
                    "observaciones": form.observaciones.unwrap_or_default(),
                    "loans_count": simulation.loans_count,
                    "capital_pending": simulation.capital_pending.to_string(),
                    "total_pending": simulation.total_pending.to_string(),
                    "current_average_rate": (simulation.current_average_rate * Decimal::ONE_HUNDRED).to_string(),
                    "new_rate": (simulation.new_rate * Decimal::ONE_HUNDRED).to_string(),
                    "new_installment": simulation.new_installment.map(|value| value.to_string()),
                    "current_estimate": simulation.current_estimate.to_string(),
                    "new_cost": simulation.new_cost.to_string(),
                    "estimated_saving": simulation.estimated_saving.to_string(),
                    "is_beneficial": simulation.is_beneficial,
                }),
            )?;
            Ok(html.into_response())
        }
        Err(error) => Ok(back(&form.cliente, false, &error.user_message())),
    }
}

/// POST /consolidacion/ejecutar
pub async fn execute(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    RawForm(raw): RawForm,
) -> Result<Response, WebError> {
    let form = match parse_raw_form(&raw) {
        Ok(form) => form,
        Err(message) => return Ok(back("", false, &message)),
    };
    let input = match parse_input(&form) {
        Ok(input) => input,
        Err(message) => return Ok(back(&form.cliente, false, &message)),
    };
    let today = state.today();
    match with_db(&state, move |db| {
        Ok(ConsolidationService::consolidate(
            db.connection(),
            &input,
            today,
        )?)
    })
    .await
    {
        Ok(result) => Ok(Redirect::to(&format!(
            "/consolidacion/detalle/{}?ok={}",
            result.new_loan_id,
            crate::routes::loan_pages::encode_query_public("Consolidación completada")
        ))
        .into_response()),
        Err(error) => Ok(back(&form.cliente, false, &error.user_message())),
    }
}

/// GET /consolidacion/historial
pub async fn history(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<ConsolidationQuery>,
) -> Result<Html<String>, WebError> {
    let rows = with_db(&state, |db| {
        let mut statement = db.connection().prepare(
            "SELECT c.id, c.fecha_consolidacion, p.nombre_cliente,
                    c.total_prestamos_originales, c.total_saldo_original,
                    c.nuevo_capital, c.nueva_tasa_interes, c.nuevas_cuotas,
                    c.prestamo_consolidado_id, c.ahorro_interes_estimado
             FROM consolidaciones c
             JOIN prestamos p ON c.prestamo_consolidado_id = p.id
             ORDER BY c.fecha_consolidacion DESC, c.id DESC",
        )?;
        let items = statement
            .query_map([], |row| {
                Ok(json!({
                    "id": row.get::<_, i64>(0)?,
                    "date": row.get::<_, String>(1)?,
                    "client": row.get::<_, String>(2)?,
                    "originals": row.get::<_, i64>(3)?,
                    "original_balance": row.get::<_, Option<f64>>(4)?.unwrap_or(0.0),
                    "new_capital": row.get::<_, Option<f64>>(5)?.unwrap_or(0.0),
                    "new_rate": row.get::<_, Option<f64>>(6)?.unwrap_or(0.0),
                    "installments": loan_storage::mappers::int_from_value(row.get(7)?),
                    "new_loan_id": row.get::<_, i64>(8)?,
                    "saving": row.get::<_, Option<f64>>(9)?.unwrap_or(0.0),
                }))
            })?
            .collect::<Result<Vec<_>, _>>()?;
        Ok(items)
    })
    .await?;
    render(
        &state.templates,
        "consolidation/history.html",
        json!({ "current": "/consolidacion", "is_admin": user.is_admin, "items": rows, "ok": query.ok, "error": query.error }),
    )
}

/// GET /consolidacion/detalle/{id} — detalle de la consolidación por su
/// préstamo consolidado.
pub async fn detail(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
    Query(query): Query<ConsolidationQuery>,
) -> Result<Html<String>, WebError> {
    let data = with_db(&state, move |db| {
        use rusqlite::OptionalExtension;
        let row = db
            .connection()
            .query_row(
                "SELECT c.id, p.nombre_cliente, c.fecha_consolidacion,
                        c.total_prestamos_originales, c.total_saldo_original,
                        c.nuevo_capital, c.nueva_tasa_interes, c.nuevas_cuotas
                 FROM consolidaciones c
                 JOIN prestamos p ON c.prestamo_consolidado_id = p.id
                 WHERE c.prestamo_consolidado_id = ?1
                 ORDER BY c.id DESC LIMIT 1",
                [loan_id],
                |row| {
                    Ok((
                        row.get::<_, i64>(0)?,
                        row.get::<_, String>(1)?,
                        row.get::<_, String>(2)?,
                        row.get::<_, i64>(3)?,
                        row.get::<_, Option<f64>>(4)?.unwrap_or(0.0),
                        row.get::<_, Option<f64>>(5)?.unwrap_or(0.0),
                        row.get::<_, Option<f64>>(6)?.unwrap_or(0.0),
                        loan_storage::mappers::int_from_value(row.get(7)?),
                    ))
                },
            )
            .optional()?;
        let Some((
            id,
            client,
            date,
            originals,
            original_balance,
            new_capital,
            new_rate,
            installments,
        )) = row
        else {
            return Err(WebError::NotFound);
        };
        let mut statement = db.connection().prepare(
            "SELECT cp.prestamo_original_id, cp.saldo_al_consolidar,
                    cp.interes_original, cp.fecha_original, p.nombre_cliente
             FROM consolidacion_prestamos cp
             JOIN prestamos p ON p.id = cp.prestamo_original_id
             WHERE cp.consolidacion_id = ?1
             ORDER BY cp.prestamo_original_id",
        )?;
        let items = statement
            .query_map([id], |row| {
                Ok(json!({
                    "loan_id": row.get::<_, i64>(0)?,
                    "balance": row.get::<_, Option<f64>>(1)?.unwrap_or(0.0),
                    "rate": row.get::<_, Option<f64>>(2)?.unwrap_or(0.0),
                    "date": row.get::<_, Option<String>>(3)?,
                    "client": row.get::<_, String>(4)?,
                }))
            })?
            .collect::<Result<Vec<_>, _>>()?;
        Ok(json!({
            "id": id,
            "client": client,
            "date": date,
            "originals": originals,
            "original_balance": original_balance,
            "new_capital": new_capital,
            "new_rate": new_rate,
            "installments": installments,
            "new_loan_id": loan_id,
            "details": items,
        }))
    })
    .await?;
    render(
        &state.templates,
        "consolidation/detail.html",
        json!({ "current": "/consolidacion", "is_admin": user.is_admin, "c": data, "ok": query.ok, "error": query.error }),
    )
}

/// POST /consolidacion/propuesta.pdf
///
/// Genera el PDF informativo de la propuesta de consolidación sin modificar la
/// base de datos ni cerrar obligaciones.
pub async fn proposal_pdf(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    RawForm(raw): RawForm,
) -> Result<Response, WebError> {
    let form = match parse_raw_form(&raw) {
        Ok(form) => form,
        Err(message) => return Ok(back("", false, &message)),
    };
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
    let ids = input.loan_ids.clone();
    match with_db(&state, move |db| {
        let sim = ConsolidationService::simulate(db.connection(), &input, today)?;
        let loan_repo = loan_storage::loan_repo::LoanRepository::new(db.connection());
        let pay_repo = loan_storage::payment_repo::PaymentRepository::new(db.connection());
        let mut entries = pay_repo.entries_for_loans(&ids)?;
        let mut source_loans = Vec::with_capacity(ids.len());
        for loan_id in &ids {
            if let Some(loan) = loan_repo.get(*loan_id)? {
                let pays = entries.remove(loan_id).unwrap_or_default();
                let bal = loan_domain::financial::pending_balance(&loan, &pays, today);
                source_loans.push(
                    loan_app::reports::documents::consolidation::ConsolidationSourceLoan {
                        loan_id: loan.id,
                        start_date: loan.start_date,
                        rate: loan.monthly_rate,
                        capital_pending: bal.capital_pending,
                        interest_pending: bal.current_interest,
                        total_pending: bal.capital_pending + bal.current_interest,
                    },
                );
            }
        }
        Ok((sim, source_loans))
    })
    .await
    {
        Ok((sim, source_loans)) => {
            let document = loan_app::reports::documents::consolidation::ConsolidationProposal {
                client: form.cliente.clone(),
                cutoff: today,
                generated_at: chrono::Local::now().format("%Y-%m-%d %H:%M").to_string(),
                loans: source_loans,
                capital_pending: sim.capital_pending,
                total_pending: sim.total_pending,
                current_average_rate: loan_domain::money::Rate::new(sim.current_average_rate),
                new_rate: loan_domain::money::Rate::new(sim.new_rate),
                current_estimate: sim.current_estimate,
                new_cost: sim.new_cost,
                new_installment: sim.new_installment,
                estimated_saving: sim.estimated_saving,
                is_beneficial: sim.is_beneficial,
                installments,
                frequency,
                include_interest,
                notes,
            };
            let pdf = crate::routes::report_pages::render_pdf_blocking(move || {
                loan_app::reports::documents::consolidation::render_proposal(&document)
            })
            .await?;
            Ok(crate::routes::report_pages::pdf_response(
                pdf,
                "propuesta-consolidacion.pdf",
            ))
        }
        Err(error) => Ok(back(&form.cliente, false, &error.user_message())),
    }
}

/// GET /consolidacion/detalle/{id}/exportar (PDF)
pub async fn export_detail(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(loan_id): Path<i64>,
) -> Result<Response, WebError> {
    let document = with_db(&state, move |db| {
        use rusqlite::OptionalExtension;
        let row = db
            .connection()
            .query_row(
                "SELECT c.id, p.nombre_cliente, c.fecha_consolidacion,
                        c.total_prestamos_originales, c.total_saldo_original,
                        c.nuevo_capital, c.nueva_tasa_interes, c.nuevas_cuotas,
                        p.frecuencia_pago
                 FROM consolidaciones c
                 JOIN prestamos p ON c.prestamo_consolidado_id = p.id
                 WHERE c.prestamo_consolidado_id = ?1
                 ORDER BY c.id DESC LIMIT 1",
                [loan_id],
                |row| {
                    Ok((
                        row.get::<_, i64>(0)?,
                        row.get::<_, String>(1)?,
                        row.get::<_, String>(2)?,
                        row.get::<_, i64>(3)?,
                        row.get::<_, Option<f64>>(4)?.unwrap_or(0.0),
                        row.get::<_, Option<f64>>(5)?.unwrap_or(0.0),
                        row.get::<_, Option<f64>>(6)?.unwrap_or(0.0),
                        loan_storage::mappers::int_from_value(row.get(7)?),
                        row.get::<_, Option<String>>(8)?
                            .unwrap_or_else(|| "mensual".into()),
                    ))
                },
            )
            .optional()?;
        let Some((
            id,
            client,
            date,
            original_count,
            original_balance,
            new_capital,
            new_rate,
            installments,
            freq,
        )) = row
        else {
            return Err(WebError::NotFound);
        };
        let mut statement = db.connection().prepare(
            "SELECT cp.prestamo_original_id, cp.saldo_al_consolidar,
                    cp.interes_original, cp.fecha_original, p.nombre_cliente
             FROM consolidacion_prestamos cp
             JOIN prestamos p ON p.id = cp.prestamo_original_id
             WHERE cp.consolidacion_id = ?1
             ORDER BY cp.prestamo_original_id",
        )?;
        let originals = statement
            .query_map([id], |row| {
                let bal = row.get::<_, Option<f64>>(1)?.unwrap_or(0.0);
                let rate = row.get::<_, Option<f64>>(2)?.unwrap_or(0.0);
                Ok(
                    loan_app::reports::documents::consolidation::ConsolidatedOriginalLoan {
                        loan_id: row.get::<_, i64>(0)?,
                        client: row.get::<_, String>(4)?,
                        original_date: row.get::<_, Option<String>>(3)?.unwrap_or_default(),
                        original_rate: loan_domain::money::Rate::new(
                            Decimal::from_f64_retain(rate).unwrap_or_default(),
                        ),
                        balance_at_consolidation: loan_domain::money::Money::from_f64_repr(bal)
                            .unwrap_or_default(),
                    },
                )
            })?
            .collect::<Result<Vec<_>, _>>()?;
        Ok(
            loan_app::reports::documents::consolidation::ConsolidationReceipt {
                id,
                date,
                client,
                new_loan_id: loan_id,
                original_count,
                original_balance: loan_domain::money::Money::from_f64_repr(original_balance)
                    .unwrap_or_default(),
                new_capital: loan_domain::money::Money::from_f64_repr(new_capital)
                    .unwrap_or_default(),
                new_rate: loan_domain::money::Rate::new(
                    Decimal::from_f64_retain(new_rate).unwrap_or_default(),
                ),
                installments: installments.map(|v| v as u32),
                frequency: loan_domain::entities::Frequency::from_db(&freq),
                originals,
                generated_at: chrono::Local::now().format("%Y-%m-%d %H:%M").to_string(),
            },
        )
    })
    .await?;
    let cons_id = document.id;
    let pdf = crate::routes::report_pages::render_pdf_blocking(move || {
        loan_app::reports::documents::consolidation::render_receipt(&document)
    })
    .await?;
    Ok(crate::routes::report_pages::pdf_response(
        pdf,
        &format!("comprobante-consolidacion-{cons_id}.pdf"),
    ))
}

/// POST /consolidacion/deshacer/{id}
pub async fn undo(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(id): Path<i64>,
) -> Result<Response, WebError> {
    match with_db(&state, move |db| {
        Ok(ConsolidationService::undo(db.connection(), id)?)
    })
    .await
    {
        Ok(_) => Ok(Redirect::to(&format!(
            "/consolidacion/historial?ok={}",
            crate::routes::loan_pages::encode_query_public("Consolidación deshecha")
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
        "/consolidacion?cliente={}&{key}={}",
        crate::routes::loan_pages::encode_query_public(client),
        crate::routes::loan_pages::encode_query_public(message)
    ))
    .into_response()
}
