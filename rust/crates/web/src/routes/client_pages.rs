//! Páginas de clientes: lista, perfil con historial de puntaje y
//! actualización manual del puntaje.

use axum::Extension;
use axum::extract::{Form, Path, Query, State};
use axum::response::{Html, IntoResponse, Redirect, Response};
use loan_app::client_service::ClientService;
use loan_app::risk_service::RiskService;
use loan_storage::client_repo::ClientRepository;
use loan_storage::loan_repo::{LoanFilter, LoanOrder};
use rusqlite::OptionalExtension;
use serde::Deserialize;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Query de la lista.
#[derive(Debug, Default, Deserialize)]
pub struct ClientQuery {
    pub ok: Option<String>,
    pub error: Option<String>,
}

/// Formulario de puntaje.
#[derive(Debug, Deserialize)]
pub struct ScoreForm {
    pub puntaje: String,
    #[serde(default)]
    pub motivo: Option<String>,
}

/// GET /clientes
pub async fn list(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<ClientQuery>,
) -> Result<Html<String>, WebError> {
    let clients = with_db(&state, |db| {
        Ok(ClientService::list(db.connection(), 500, 0)?)
    })
    .await?;
    let items: Vec<_> = clients
        .iter()
        .map(|client| {
            json!({
                "id": client.id,
                "name": client.name,
                "score": client.credit_score,
                "level": client.confidence_level(),
                "risk": client.risk_category.as_db(),
                "active_loans": client.active_loans,
                "finished_loans": client.finished_loans,
                "historical_paid": client.historical_paid.to_string(),
            })
        })
        .collect();
    render(
        &state.templates,
        "clients/list.html",
        json!({ "current": "/clientes",
            "is_admin": user.is_admin, "clients": items, "ok": query.ok, "error": query.error }),
    )
}

/// GET /clientes/{name}
pub async fn detail(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(name): Path<String>,
    Query(query): Query<ClientQuery>,
) -> Result<Html<String>, WebError> {
    let today = state.today();
    let name_for_db = name.clone();
    let data = with_db(&state, move |db| {
        let client = match ClientService::get_by_name(db.connection(), &name_for_db)? {
            Some(client) => client,
            None => {
                // Datos históricos: préstamos cuyo cliente no tiene fila
                // propia. El sistema original crea la ficha al navegar
                // (auditoría ME-01); se replica con el nombre del préstamo.
                let loan_client: Option<String> = db
                    .connection()
                    .query_row(
                        "SELECT nombre_cliente FROM prestamos
                         WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?1)
                         ORDER BY id LIMIT 1",
                        [&name_for_db],
                        |row| row.get(0),
                    )
                    .optional()?;
                let Some(loan_client) = loan_client else {
                    return Err(WebError::NotFound);
                };
                ClientService::get_or_create(db.connection(), &loan_client, today)?;
                ClientService::get_by_name(db.connection(), &loan_client)?
                    .ok_or(WebError::NotFound)?
            }
        };
        let loans =
            loan_storage::loan_repo::LoanRepository::new(db.connection()).list(&LoanFilter {
                client: Some(name_for_db.clone()),
                limit: 500,
                order: LoanOrder::RecentFirst,
                ..Default::default()
            })?;
        let history = ClientRepository::new(db.connection()).score_history(client.id)?;
        let limit = RiskService::credit_limit(db.connection(), &name_for_db, today)?;
        Ok((client, loans, history, limit))
    })
    .await?;
    let (client, loans, history, limit) = data;

    let loans_json: Vec<_> = loans
        .iter()
        .map(|loan| {
            json!({
                "id": loan.id,
                "date": loan.start_date.to_string(),
                "status": loan.status.as_db(),
                "principal": loan.principal.to_string(),
                "rate": (loan.monthly_rate.value() * rust_decimal::Decimal::ONE_HUNDRED).to_string(),
            })
        })
        .collect();
    let history_json: Vec<_> = history
        .iter()
        .map(|change| {
            json!({
                "previous": change.previous,
                "new": change.new,
                "reason": change.reason,
                "date": change.date,
            })
        })
        .collect();

    render(
        &state.templates,
        "clients/detail.html",
        json!({
            "current": "/clientes",
            "is_admin": user.is_admin,
            "name": client.name,
            "score": client.credit_score,
            "level": client.confidence_level(),
            "risk": client.risk_category.as_db(),
            "active_loans": client.active_loans,
            "finished_loans": client.finished_loans,
            "historical_paid": client.historical_paid.to_string(),
            "average_days": client.average_payment_days,
            "loans": loans_json,
            "history": history_json,
            "credit_limit": limit.map(|value| json!({
                "suggested": value.suggested,
                "confidence": value.confidence,
                "justification": value.justification,
            })),
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// POST /clientes/actualizar → crea clientes que falten y recalcula agregados.
pub async fn sync_all(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    let today = state.today();
    let result = with_db(&state, move |db| {
        Ok(ClientService::sync_from_loans(db.connection(), today)?)
    })
    .await;
    let message = match result {
        Ok(count) => format!("Clientes actualizados: {count}"),
        Err(error) => error.user_message(),
    };
    Ok(Redirect::to(&format!(
        "/clientes?{}={}",
        if message.starts_with("Clientes actualizados") {
            "ok"
        } else {
            "error"
        },
        crate::routes::loan_pages::encode_query_public(&message)
    ))
    .into_response())
}

/// POST /clientes/{name}/puntaje
pub async fn update_score(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
    Form(form): Form<ScoreForm>,
) -> Result<Response, WebError> {
    let today = state.today();
    let score: i32 = match form.puntaje.trim().parse() {
        Ok(value) => value,
        Err(_) => return Ok(back(&name, false, "El puntaje no es un número válido")),
    };
    let reason = form
        .motivo
        .filter(|value| !value.trim().is_empty())
        .unwrap_or_else(|| "Ajuste manual".to_string());
    let name_for_db = name.clone();
    match with_db(&state, move |db| {
        let Some(client) = ClientService::get_by_name(db.connection(), &name_for_db)? else {
            return Err(WebError::NotFound);
        };
        ClientService::update_score(db.connection(), client.id, score, &reason, today)?;
        Ok(())
    })
    .await
    {
        Ok(()) => Ok(back(&name, true, "Puntaje actualizado")),
        Err(error) => Ok(back(&name, false, &error.user_message())),
    }
}

fn back(name: &str, success: bool, message: &str) -> Response {
    let key = if success { "ok" } else { "error" };
    Redirect::to(&format!(
        "/clientes/{}?{key}={}",
        crate::routes::loan_pages::encode_query_public(name),
        crate::routes::loan_pages::encode_query_public(message)
    ))
    .into_response()
}

/// Query de la API de clientes.
#[derive(Debug, Default, Deserialize)]
pub struct ClientListQuery {
    #[serde(default)]
    pub page: Option<String>,
    #[serde(default)]
    pub per_page: Option<String>,
    #[serde(default)]
    pub search: Option<String>,
    #[serde(default)]
    pub category: Option<String>,
    #[serde(default)]
    pub sort: Option<String>,
}

/// GET /clientes/api/lista — clientes paginados con filtros (JSON).
pub async fn api_list(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Query(query): Query<ClientListQuery>,
) -> Result<axum::Json<serde_json::Value>, WebError> {
    let page = query
        .page
        .as_deref()
        .and_then(|value| value.trim().parse::<i64>().ok())
        .unwrap_or(1)
        .max(1);
    let per_page = query
        .per_page
        .as_deref()
        .and_then(|value| value.trim().parse::<i64>().ok())
        .unwrap_or(15)
        .clamp(1, 50);
    let search = query.search.unwrap_or_default();
    let category = query.category.unwrap_or_else(|| "all".into());
    let sort = query.sort.unwrap_or_else(|| "score_desc".into());
    let offset = (page - 1) * per_page;
    let (clients, total) = with_db(&state, move |db| {
        Ok(ClientRepository::new(db.connection())
            .list_paginated(per_page, offset, &search, &category, &sort)?)
    })
    .await?;
    let items: Vec<_> = clients
        .iter()
        .map(|client| {
            json!({
                "id": client.id,
                "nombre": client.name,
                "puntaje": client.credit_score,
                "categoria": client.risk_category.as_db(),
                "nivel": client.confidence_level(),
                "prestamos_activos": client.active_loans,
                "finalizados": client.finished_loans,
                "total_abonado": client.historical_paid.to_string(),
                "promedio_dias": client.average_payment_days,
            })
        })
        .collect::<Vec<_>>();
    let pages = if total == 0 {
        1
    } else {
        (total + per_page - 1) / per_page
    };
    Ok(axum::Json(json!({
        "clientes": items,
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": per_page,
    })))
}

/// GET /clientes/api/recomendaciones/{nombre} (primeras 2, como el original).
pub async fn api_recommendations(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(name): Path<String>,
) -> Result<axum::Json<serde_json::Value>, WebError> {
    let today = state.today();
    let items = with_db(&state, move |db| {
        Ok(RiskService::recommendations(db.connection(), &name, today)?)
    })
    .await?;
    Ok(axum::Json(json!({
        "recomendaciones": items.iter().take(2).map(|item| json!({
            "tipo": item.kind,
            "mensaje": item.message,
            "icono": item.icon,
            "prioridad": item.priority,
        })).collect::<Vec<_>>(),
    })))
}

/// POST /clientes/api/actualizar_puntajes (JSON).
pub async fn api_update_scores(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
) -> Result<axum::Json<serde_json::Value>, WebError> {
    let today = state.today();
    let count = with_db(&state, move |db| {
        Ok(ClientService::recalc_all(db.connection(), today)?)
    })
    .await?;
    Ok(axum::Json(json!({
        "success": true,
        "message": format!("Se actualizaron los puntajes de {count} clientes."),
        "cantidad": count,
    })))
}
