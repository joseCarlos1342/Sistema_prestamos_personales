//! Página de flujo de caja: resumen, flujo semanal, alertas y movimientos.

use axum::Extension;
use axum::Json;
use axum::extract::{Form, Path, Query, State};
use axum::response::{Html, IntoResponse, Redirect, Response};
use chrono::NaiveDate;
use loan_app::cashflow_service::CashflowService;
use loan_domain::money::Money;
use rust_decimal::Decimal;
use serde::Deserialize;
use serde_json::{Value, json};

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Formulario de movimiento manual.
#[derive(Debug, Deserialize)]
pub struct MovementForm {
    pub fecha: String,
    pub tipo: String,
    pub concepto: String,
    pub monto: String,
    #[serde(default)]
    pub cliente: Option<String>,
    #[serde(default)]
    pub observaciones: Option<String>,
}

/// Formulario de configuración.
#[derive(Debug, Deserialize)]
pub struct ConfigForm {
    pub dias_proyeccion: Option<String>,
    pub saldo_inicial: Option<String>,
}

/// Consulta con mensajes de resultado.
#[derive(Debug, Default, Deserialize)]
pub struct FlowQuery {
    pub ok: Option<String>,
    pub error: Option<String>,
}

/// GET /flujo_caja
pub async fn index(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    axum::extract::Query(query): axum::extract::Query<FlowQuery>,
) -> Result<Html<String>, WebError> {
    let reference = state.today();
    let data = with_db(&state, move |db| {
        let days = CashflowService::projection_days(db.connection())?;
        let flow = CashflowService::project(db.connection(), reference, days)?;
        let summary = CashflowService::summary(db.connection(), &flow)?;
        let weekly = CashflowService::weekly_flow(&flow);
        let alerts = CashflowService::alerts(&flow);
        let stored = CashflowService::active_alerts(db.connection())?;
        Ok((summary, weekly, alerts, stored, days))
    })
    .await?;
    let (summary, weekly, alerts, stored, days) = data;

    let weekly_json: Vec<_> = weekly
        .iter()
        .map(|week| {
            json!({
                "start": week.start.to_string(),
                "income": week.income.to_string(),
                "expenses": week.expenses.to_string(),
                "balance": week.balance.to_string(),
            })
        })
        .collect();
    let alerts_json: Vec<_> = alerts
        .iter()
        .map(|alert| {
            json!({
                "kind": alert.kind,
                "priority": alert.priority,
                "date": alert.date.to_string(),
                "message": alert.message,
            })
        })
        .collect();
    let stored_json: Vec<_> = stored
        .iter()
        .map(|alert| {
            json!({ "id": alert.id, "kind": alert.kind, "message": alert.message, "date": alert.date })
        })
        .collect();

    render(
        &state.templates,
        "cashflow/index.html",
        json!({
            "current": "/flujo_caja",
            "is_admin": user.is_admin,
            "today": reference.to_string(),
            "days": days,
            "initial_balance": summary.initial_balance.to_string(),
            "projected_final": summary.projected_final.to_string(),
            "minimum_balance": summary.minimum_balance.to_string(),
            "total_income": summary.total_income.to_string(),
            "total_expenses": summary.total_expenses.to_string(),
            "interest_30d": summary.interest_30d.to_string(),
            "health": summary.health,
            "weekly": weekly_json,
            "alerts": alerts_json,
            "stored_alerts": stored_json,
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// POST /flujo_caja/movimiento
pub async fn create_movement(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Form(form): Form<MovementForm>,
) -> Result<Response, WebError> {
    let date = match NaiveDate::parse_from_str(form.fecha.trim(), "%Y-%m-%d") {
        Ok(value) => value,
        Err(_) => return Ok(back(false, "La fecha no es válida")),
    };
    let amount = match loan_app::format::parse_amount(&form.monto) {
        Some(value) => Money::new(value),
        None => return Ok(back(false, "El monto no es un número válido")),
    };
    let client = form.cliente.filter(|value| !value.trim().is_empty());
    let notes = form.observaciones.filter(|value| !value.trim().is_empty());
    let kind = form.tipo;
    let concept = form.concepto;
    match with_db(&state, move |db| {
        CashflowService::register_movement(
            db.connection(),
            date,
            &kind,
            &concept,
            amount,
            client.as_deref(),
            notes.as_deref(),
        )?;
        Ok(())
    })
    .await
    {
        Ok(()) => Ok(back(true, "Movimiento registrado")),
        Err(error) => Ok(back(false, &error.user_message())),
    }
}

/// POST /flujo_caja/movimiento/{id}/eliminar
pub async fn delete_movement(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(id): Path<i64>,
) -> Result<Response, WebError> {
    let deleted = with_db(&state, move |db| {
        Ok(CashflowService::delete_movement(db.connection(), id)?)
    })
    .await?;
    Ok(if deleted {
        back(true, "Movimiento eliminado")
    } else {
        back(false, "El movimiento no existe o es automático")
    })
}

/// GET /flujo_caja/alertas y GET /flujo_caja/configuracion: el sistema
/// original tenía páginas separadas; en el rediseño ambos contenidos viven en
/// `/flujo_caja`. Se redirige para no romper enlaces antiguos (PAR-01).
pub async fn redirect_to_index() -> Redirect {
    Redirect::to("/flujo_caja")
}

/// POST /flujo_caja/alertas/{id}/leer
pub async fn mark_alert(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(id): Path<i64>,
) -> Result<Response, WebError> {
    with_db(&state, move |db| {
        CashflowService::mark_alert_read(db.connection(), id)?;
        Ok(())
    })
    .await?;
    Ok(Redirect::to("/flujo_caja").into_response())
}

/// POST /flujo_caja/configuracion
pub async fn update_config(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Form(form): Form<ConfigForm>,
) -> Result<Response, WebError> {
    let mut changes: Vec<(String, String)> = Vec::new();
    if let Some(days) = form
        .dias_proyeccion
        .filter(|value| !value.trim().is_empty())
    {
        match days.trim().parse::<i64>() {
            Ok(value) if (1..=730).contains(&value) => {
                changes.push(("dias_proyeccion".into(), value.to_string()));
            }
            _ => return Ok(back(false, "Los días deben estar entre 1 y 730")),
        }
    }
    if let Some(balance) = form.saldo_inicial.filter(|value| !value.trim().is_empty()) {
        match loan_app::format::parse_amount(&balance) {
            Some(value) => changes.push(("saldo_inicial".into(), value.to_string())),
            None => return Ok(back(false, "El saldo inicial no es válido")),
        }
    }
    with_db(&state, move |db| {
        for (key, value) in changes {
            CashflowService::set_config(db.connection(), &key, &value)?;
        }
        Ok(())
    })
    .await?;
    Ok(back(true, "Configuración guardada"))
}

fn back(success: bool, message: &str) -> Response {
    let key = if success { "ok" } else { "error" };
    Redirect::to(&format!(
        "/flujo_caja?{key}={}",
        crate::routes::loan_pages::encode_query_public(message)
    ))
    .into_response()
}

/// Consulta de días para los datos de gráficos.
#[derive(Debug, Deserialize)]
pub struct FlowApiQuery {
    #[serde(default)]
    pub dias: Option<String>,
}

/// GET /flujo_caja/api/datos — serie diaria para gráficos.
pub async fn api_data(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Query(query): Query<FlowApiQuery>,
) -> Result<Json<Value>, WebError> {
    let reference = state.today();
    let days = query
        .dias
        .as_deref()
        .and_then(|value| value.trim().parse::<i64>().ok())
        .unwrap_or(30)
        .clamp(1, 730);
    let flow = with_db(&state, move |db| {
        Ok(CashflowService::project(db.connection(), reference, days)?)
    })
    .await?;
    let labels: Vec<String> = flow.days.iter().map(|day| day.date.to_string()).collect();
    let income: Vec<String> = flow.days.iter().map(|day| day.income.to_string()).collect();
    let expenses: Vec<String> = flow
        .days
        .iter()
        .map(|day| day.expenses.to_string())
        .collect();
    let balance: Vec<String> = flow
        .days
        .iter()
        .map(|day| day.final_balance.to_string())
        .collect();
    Ok(Json(json!({
        "labels": labels,
        "ingresos": income,
        "egresos": expenses,
        "saldo": balance,
        "saldo_inicial": flow.initial_balance.to_string(),
        "saldo_final": flow.final_balance.to_string(),
    })))
}

/// Consulta del objetivo de liquidez.
#[derive(Debug, Deserialize)]
pub struct TargetQuery {
    #[serde(default)]
    pub monto: Option<String>,
    #[serde(default)]
    pub tipo: Option<String>,
}

/// GET /flujo_caja/api/objetivo — primera fecha con saldo ≥ objetivo.
pub async fn api_target(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Query(query): Query<TargetQuery>,
) -> Result<(axum::http::StatusCode, Json<Value>), WebError> {
    let amount = query
        .monto
        .as_deref()
        .and_then(|value| Decimal::from_str_exact(value.trim()).ok())
        .unwrap_or(Decimal::ZERO);
    if amount <= Decimal::ZERO {
        return Ok((
            axum::http::StatusCode::BAD_REQUEST,
            Json(json!({ "ok": false, "error": "El monto debe ser > 0" })),
        ));
    }
    let reference = state.today();
    // Como el original: se proyecta un año y se busca el primer día que
    // alcanza el objetivo (`tipo` se informa, sin efecto en el cálculo).
    let target = Money::new(amount);
    let date = with_db(&state, move |db| {
        let flow = CashflowService::project(db.connection(), reference, 365)?;
        Ok(flow
            .days
            .iter()
            .find(|day| day.final_balance >= target)
            .map(|day| day.date.to_string()))
    })
    .await?;
    Ok((
        axum::http::StatusCode::OK,
        Json(json!({
            "ok": true,
            "fecha": date,
            "tipo": query.tipo.unwrap_or_else(|| "interes".into()),
        })),
    ))
}

/// Consulta de la vista detallada.
#[derive(Debug, Default, Deserialize)]
pub struct DetailedQuery {
    #[serde(default)]
    pub dias: Option<String>,
    #[serde(default)]
    pub page: Option<String>,
}

/// GET /flujo_caja/detallado — día a día, solo con actividad, paginado.
pub async fn detailed(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<DetailedQuery>,
) -> Result<Html<String>, WebError> {
    let reference = state.today();
    let days = query
        .dias
        .as_deref()
        .and_then(|value| value.trim().parse::<i64>().ok())
        .unwrap_or(60)
        .clamp(1, 730);
    let page = query
        .page
        .as_deref()
        .and_then(|value| value.trim().parse::<usize>().ok())
        .unwrap_or(1)
        .max(1);
    let flow = with_db(&state, move |db| {
        Ok(CashflowService::project(db.connection(), reference, days)?)
    })
    .await?;
    // Solo días con actividad, como el original (evita páginas vacías).
    let active: Vec<_> = flow
        .days
        .iter()
        .filter(|day| day.income.is_positive() || day.expenses.is_positive())
        .collect();
    let per_page = 15;
    let total_pages = if active.is_empty() {
        1
    } else {
        active.len().div_ceil(per_page)
    };
    let page = page.min(total_pages);
    let start = (page - 1) * per_page;
    let rows: Vec<_> = active
        .iter()
        .skip(start)
        .take(per_page)
        .map(|day| {
            json!({
                "date": day.date.to_string(),
                "initial": day.initial_balance.to_string(),
                "income": day.income.to_string(),
                "expenses": day.expenses.to_string(),
                "final": day.final_balance.to_string(),
                "income_detail": day.income_detail.iter().map(|item| json!({
                    "concept": item.concept,
                    "client": item.client,
                    "amount": item.amount.to_string(),
                })).collect::<Vec<_>>(),
                "movement_detail": day.movement_detail.iter().map(|item| json!({
                    "concept": item.concept,
                    "amount": item.amount.to_string(),
                })).collect::<Vec<_>>(),
            })
        })
        .collect();
    render(
        &state.templates,
        "cashflow/detailed.html",
        json!({
            "current": "/flujo_caja",
            "is_admin": user.is_admin,
            "days": days,
            "rows": rows,
            "page": page,
            "total_pages": total_pages,
            "has_prev": page > 1,
            "has_next": page < total_pages,
            "total_items": active.len(),
            "showing_start": if active.is_empty() { 0 } else { start + 1 },
            "showing_end": (start + per_page).min(active.len()),
        }),
    )
}

/// Formulario del análisis de capacidad.
#[derive(Debug, Deserialize)]
pub struct CapacityForm {
    pub monto: String,
    pub fecha: String,
    #[serde(default)]
    pub interes_only: Option<String>,
    #[serde(default)]
    pub calcular_fecha: Option<String>,
}

/// GET /flujo_caja/analizar_prestamo
pub async fn analyze_form(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    render(
        &state.templates,
        "cashflow/analyze.html",
        json!({
            "current": "/flujo_caja",
            "is_admin": user.is_admin,
            "today": state.today().to_string(),
            "error": null,
            "analysis": null,
            "target_date": null,
            "values": {},
        }),
    )
}

/// POST /flujo_caja/analizar_prestamo
pub async fn analyze(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Form(form): Form<CapacityForm>,
) -> Result<Html<String>, WebError> {
    let reference = state.today();
    let amount = match loan_app::format::parse_amount(&form.monto) {
        Some(amount) if amount > Decimal::ZERO => Money::new(amount),
        _ => {
            return render_analysis(
                &state,
                &user,
                &form,
                Some("El monto debe ser un número mayor a 0"),
                None,
                None,
            );
        }
    };
    let delivery = match NaiveDate::parse_from_str(form.fecha.trim(), "%Y-%m-%d") {
        Ok(date) => date,
        Err(_) => {
            return render_analysis(
                &state,
                &user,
                &form,
                Some("La fecha no es válida"),
                None,
                None,
            );
        }
    };
    let interest_only = form.interes_only.is_some();
    let calculate_date = form.calcular_fecha.is_some();
    let data = with_db(&state, move |db| {
        if calculate_date {
            let flow = CashflowService::project(db.connection(), reference, 365)?;
            let date = flow
                .days
                .iter()
                .find(|day| day.final_balance >= amount)
                .map(|day| day.date.to_string());
            Ok((None, date))
        } else {
            let capacity = CashflowService::analyze_capacity(
                db.connection(),
                amount,
                delivery,
                interest_only,
                reference,
            )?;
            Ok((Some(capacity), None))
        }
    })
    .await?;
    let (capacity, target) = data;
    let analysis = capacity.map(|capacity| {
        json!({
            "viable": capacity.viable,
            "risk": capacity.risk,
            "requested": capacity.requested.to_string(),
            "liquidity": capacity.liquidity_at_date.to_string(),
            "interest": capacity.interest_until_date.to_string(),
            "expenses": capacity.expenses_until_date.to_string(),
            "liquidity_after": capacity.liquidity_after.to_string(),
            "message": capacity.message,
            "recommendations": capacity.recommendations,
            "alternatives": capacity.alternatives,
        })
    });
    render_analysis(&state, &user, &form, None, analysis, target)
}

fn render_analysis(
    state: &AppState,
    user: &CurrentUser,
    form: &CapacityForm,
    error: Option<&str>,
    analysis: Option<serde_json::Value>,
    target_date: Option<String>,
) -> Result<Html<String>, WebError> {
    render(
        &state.templates,
        "cashflow/analyze.html",
        json!({
            "current": "/flujo_caja",
            "is_admin": user.is_admin,
            "today": state.today().to_string(),
            "error": error,
            "analysis": analysis,
            "target_date": target_date,
            "values": {
                "monto": form.monto,
                "fecha": form.fecha,
                "interes_only": form.interes_only.is_some(),
                "calcular_fecha": form.calcular_fecha.is_some(),
            },
        }),
    )
}
