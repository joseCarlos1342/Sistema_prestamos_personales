//! Huellas (WebAuthn/passkeys): registro en la cuenta y desbloqueo de la
//! sesión por inactividad.
//!
//! - Registro: solo con sesión iniciada; exige verificación de usuario del
//!   autenticador (huella/Face ID/PIN) vía `webauthn-rs`.
//! - Desbloqueo: la pantalla `/bloqueo` se muestra cuando la ventana de
//!   inactividad vence; la contraseña sigue siendo la alternativa.
//! - Eliminar una huella exige la contraseña actual.

use std::net::SocketAddr;

use axum::Extension;
use axum::Json;
use axum::extract::{ConnectInfo, Form, Path, Query, State};
use axum::http::header::SET_COOKIE;
use axum::http::{HeaderMap, HeaderValue, StatusCode};
use axum::response::{Html, IntoResponse, Redirect, Response};
use chrono::NaiveDateTime;
use loan_storage::user_repo::UserRepository;
use serde::Deserialize;
use serde_json::json;
use webauthn_rs::prelude::{Passkey, PublicKeyCredential, RegisterPublicKeyCredential};

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::middleware::cookie_value;
use crate::passkey;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Intentos máximos de desbloqueo por ventana (por IP).
const MAX_UNLOCK_ATTEMPTS: i64 = 10;

/// Añade una cabecera `Set-Cookie` a la respuesta.
fn append_cookie(response: &mut Response, cookie: &str) {
    if let Ok(value) = HeaderValue::from_str(cookie) {
        response.headers_mut().append(SET_COOKIE, value);
    }
}

/// Respuesta JSON de error legible por el JavaScript de la página.
fn json_error(status: StatusCode, message: &str) -> Response {
    (status, Json(json!({ "error": message }))).into_response()
}

fn json_with_cookie(value: serde_json::Value, cookie: Option<String>) -> Response {
    let mut response = Json(value).into_response();
    if let Some(cookie) = cookie {
        append_cookie(&mut response, &cookie);
    }
    response
}

/// Error interno de WebAuthn sin filtrar detalles al cliente.
fn webauthn_error(context: &str, error: impl std::fmt::Display) -> Response {
    tracing::warn!(%error, context, "ceremonia WebAuthn fallida");
    json_error(
        StatusCode::BAD_REQUEST,
        "No se pudo verificar la huella. Inténtalo de nuevo.",
    )
}

/// Consume un intento de rate limit compartido (SQLite). `true` si permite.
fn consume_rate(
    conn: &rusqlite::Connection,
    identifier: &str,
    endpoint: &str,
    now: NaiveDateTime,
    window_minutes: i64,
) -> Result<bool, WebError> {
    let repo = UserRepository::new(conn);
    let epoch = now.and_utc().timestamp() as f64;
    let since = epoch - (window_minutes.max(1) as f64) * 60.0;
    let count = repo.record_rate_event(identifier, endpoint, epoch, since)?;
    Ok(count <= MAX_UNLOCK_ATTEMPTS)
}

// =========================================================================
// Gestión de huellas (cuenta)
// =========================================================================

/// GET /cuenta/huella
pub async fn manage(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    let user_id = user.user_id;
    let keys = with_db(&state, move |db| {
        Ok(UserRepository::new(db.connection())
            .list_passkeys(user_id)?
            .into_iter()
            .map(|key| {
                json!({
                    "id": key.id,
                    "name": key.name,
                    "created_at": key.created_at,
                    "last_used_at": key.last_used_at,
                })
            })
            .collect::<Vec<_>>())
    })
    .await?;
    render(
        &state.templates,
        "account/passkeys.html",
        json!({
            "current": "/cuenta/huella",
            "is_admin": user.is_admin,
            "username": user.username,
            "keys": keys,
            "webauthn_enabled": state.webauthn.is_some(),
            "lock_minutes": state.config.passkey_lock_minutes,
        }),
    )
}

/// Datos para iniciar el registro.
#[derive(Debug, Deserialize)]
pub struct RegisterStart {
    #[serde(default)]
    pub name: String,
    /// Re-autenticación: inscribir una huella exige la contraseña (PAS-04).
    #[serde(default)]
    pub password: String,
}

/// POST /cuenta/huella/iniciar
pub async fn register_start(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Json(form): Json<RegisterStart>,
) -> Result<Response, WebError> {
    let Some(webauthn) = state.webauthn.clone() else {
        return Ok(json_error(
            StatusCode::CONFLICT,
            "El acceso con huella no está habilitado en este servidor.",
        ));
    };
    let user_id = user.user_id;
    let now = state.now();
    let config = state.config.clone();
    let rate_ip =
        crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let stored: Option<String> = with_db(&state, move |db| {
        crate::routes::account_pages::consume_manage_rate(db.connection(), &config, &rate_ip, now)?;
        let value = db
            .connection()
            .query_row(
                "SELECT password_hash FROM usuarios WHERE id = ?1",
                [user_id],
                |row| row.get(0),
            )
            .ok();
        Ok(loan_storage::mappers::text_from_value(value).ok().flatten())
    })
    .await?;
    if !crate::password::verify_password(&form.password, stored.as_deref().unwrap_or_default()) {
        return Ok(json_error(
            StatusCode::UNAUTHORIZED,
            "La contraseña no es correcta.",
        ));
    }
    let user_id = user.user_id;
    let username = user.username.clone();
    let now = state.now();
    let (user_uuid, exclude) = with_db(&state, move |db| {
        let repo = UserRepository::new(db.connection());
        let stored = repo.webauthn_user_id(user_id)?;
        let uuid = match stored {
            Some(value) => value,
            None => {
                let value = uuid::Uuid::new_v4().to_string();
                repo.set_webauthn_user_id(user_id, &value)?;
                value
            }
        };
        let exclude = repo
            .list_passkeys(user_id)?
            .iter()
            .filter_map(|key| serde_json::from_str::<Passkey>(&key.passkey_json).ok())
            .map(|key| key.cred_id().clone())
            .collect::<Vec<_>>();
        Ok((uuid, exclude))
    })
    .await?;
    let Ok(user_uuid) = uuid::Uuid::parse_str(&user_uuid) else {
        return Ok(json_error(
            StatusCode::INTERNAL_SERVER_ERROR,
            "Error interno.",
        ));
    };
    let (challenge, registration) =
        match webauthn.start_passkey_registration(user_uuid, &username, &username, Some(exclude)) {
            Ok(value) => value,
            Err(error) => return Ok(webauthn_error("inicio registro", error)),
        };
    let token = state.challenges.insert(
        user_id,
        passkey::PendingState::Registration(registration),
        now,
    );
    Ok(json_with_cookie(
        serde_json::to_value(challenge).unwrap_or_default(),
        Some(passkey::challenge_cookie(&state.config, &token)),
    ))
}

/// Respuesta del navegador al reto de registro.
#[derive(Debug, Deserialize)]
pub struct RegisterComplete {
    pub credential: RegisterPublicKeyCredential,
    #[serde(default)]
    pub name: String,
}

/// POST /cuenta/huella/completar
pub async fn register_complete(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Json(form): Json<RegisterComplete>,
) -> Result<Response, WebError> {
    let Some(webauthn) = state.webauthn.clone() else {
        return Ok(json_error(
            StatusCode::CONFLICT,
            "El acceso con huella no está habilitado en este servidor.",
        ));
    };
    let Some(token) = cookie_value(&headers, passkey::CHALLENGE_COOKIE) else {
        return Ok(json_error(
            StatusCode::BAD_REQUEST,
            "El desafío expiró. Inténtalo de nuevo.",
        ));
    };
    let now = state.now();
    let user_id = user.user_id;
    let Some(passkey::PendingState::Registration(registration)) =
        state.challenges.take(&token, user_id, now)
    else {
        return Ok(json_error(
            StatusCode::BAD_REQUEST,
            "El desafío expiró. Inténtalo de nuevo.",
        ));
    };
    let passkey = match webauthn.finish_passkey_registration(&form.credential, &registration) {
        Ok(value) => value,
        Err(error) => return Ok(webauthn_error("fin registro", error)),
    };
    let credential_id = hex::encode(passkey.cred_id());
    let passkey_json = serde_json::to_string(&passkey)
        .map_err(|error| WebError::Internal(format!("passkey: {error}")))?;
    let name = if form.name.trim().is_empty() {
        "Huella".to_string()
    } else {
        form.name.trim().to_string()
    };
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let session_id = user.session_id;
    let user_agent = headers
        .get(axum::http::header::USER_AGENT)
        .and_then(|value| value.to_str().ok())
        .unwrap_or_default()
        .to_string();
    let stored = with_db(&state, move |db| {
        let conn = db.connection();
        let repo = UserRepository::new(conn);
        if let Err(error) = repo.add_passkey(user_id, &credential_id, &passkey_json, &name, 0, now)
        {
            return match error {
                loan_storage::StorageError::Sqlite(rusqlite::Error::SqliteFailure(
                    _,
                    Some(message),
                )) if message.contains("UNIQUE") => Err(WebError::App(
                    loan_app::AppError::Business("Esta huella ya está registrada.".into()),
                )),
                other => Err(other.into()),
            };
        }
        // Revoca el resto de sesiones activas al registrar una huella (PAS-04).
        repo.revoke_other_sessions(user_id, session_id)?;
        crate::audit::record(
            conn,
            crate::audit::actions::PASSKEY_ADDED,
            Some(user_id),
            &ip,
            &user_agent,
            true,
            &format!("huella registrada: {name}"),
            now,
        );
        Ok(repo.webauthn_user_id(user_id)?)
    })
    .await;
    match stored {
        Ok(hint) => {
            let mut response = json_with_cookie(
                json!({ "ok": true }),
                Some(passkey::clear_challenge_cookie(&state.config)),
            );
            if let Some(hint) = hint {
                passkey::set_hint(&mut response, &state.config, &hint);
            }
            Ok(response)
        }
        Err(error) => Ok(json_error(StatusCode::CONFLICT, &error.user_message())),
    }
}

/// Formulario para eliminar una huella.
#[derive(Debug, Deserialize)]
pub struct DeletePasskeyForm {
    pub password: String,
}

/// POST /cuenta/huella/{id}/eliminar
pub async fn delete(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(id): Path<i64>,
    Form(form): Form<DeletePasskeyForm>,
) -> Result<Response, WebError> {
    let user_id = user.user_id;
    let now = state.now();
    let config = state.config.clone();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let rate_ip = ip.clone();
    let stored: Option<String> = with_db(&state, move |db| {
        crate::routes::account_pages::consume_manage_rate(db.connection(), &config, &rate_ip, now)?;
        let value = db
            .connection()
            .query_row(
                "SELECT password_hash FROM usuarios WHERE id = ?1",
                [user_id],
                |row| row.get(0),
            )
            .ok();
        Ok(loan_storage::mappers::text_from_value(value).ok().flatten())
    })
    .await?;
    let Some(stored) = stored else {
        return Err(WebError::NotFound);
    };
    if !crate::password::verify_password(&form.password, &stored) {
        return Ok(json_error(
            StatusCode::UNAUTHORIZED,
            "La contraseña no es correcta.",
        ));
    }
    let user_agent = headers
        .get(axum::http::header::USER_AGENT)
        .and_then(|value| value.to_str().ok())
        .unwrap_or_default()
        .to_string();
    let deleted = with_db(&state, move |db| {
        let conn = db.connection();
        let deleted = UserRepository::new(conn).delete_passkey(user_id, id)?;
        if deleted {
            crate::audit::record(
                conn,
                crate::audit::actions::PASSKEY_REMOVED,
                Some(user_id),
                &ip,
                &user_agent,
                true,
                "huella eliminada",
                now,
            );
        }
        Ok(deleted)
    })
    .await?;
    if deleted {
        Ok(Redirect::to("/cuenta/huella").into_response())
    } else {
        Ok(json_error(StatusCode::NOT_FOUND, "La huella no existe."))
    }
}

// =========================================================================
// Pantalla de bloqueo y desbloqueo
// =========================================================================

/// Parámetros de la pantalla de bloqueo.
#[derive(Debug, Deserialize)]
pub struct NextParam {
    #[serde(default)]
    pub next: Option<String>,
}

/// GET /bloqueo
pub async fn lock_page(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(params): Query<NextParam>,
) -> Result<Html<String>, WebError> {
    render_lock(&state, &user, params.next.as_deref(), None)
}

fn render_lock(
    state: &AppState,
    user: &CurrentUser,
    next: Option<&str>,
    error: Option<&str>,
) -> Result<Html<String>, WebError> {
    render(
        &state.templates,
        "lock.html",
        json!({
            "current": "/bloqueo",
            "username": user.username,
            "next": passkey::safe_next(next),
            "error": error,
            "webauthn_enabled": state.webauthn.is_some(),
        }),
    )
}

// El navegador conserva solo el UUID WebAuthn. Se vuelve a comprobar la
// cuenta en ambas fases y la clave concreta al verificar la firma.
pub(super) async fn hint_owner(
    state: &AppState,
    headers: &HeaderMap,
) -> Result<Option<i64>, WebError> {
    use rusqlite::OptionalExtension;
    let Some(hint) = cookie_value(headers, passkey::hint_name(&state.config)) else {
        return Ok(None);
    };
    with_db(state, move |db| {
        Ok(db
            .connection()
            .query_row(
                "SELECT id FROM usuarios WHERE webauthn_user_id = ?1 AND is_active = 1
             AND EXISTS (SELECT 1 FROM passkeys WHERE user_id = usuarios.id)",
                [hint],
                |row| row.get(0),
            )
            .optional()?)
    })
    .await
}

pub async fn login_start(
    State(state): State<AppState>,
    headers: HeaderMap,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
) -> Result<Response, WebError> {
    let user_id = hint_owner(&state, &headers)
        .await?
        .ok_or(WebError::Unauthorized)?;
    start_authentication(state, user_id, address, &headers, true).await
}

/// POST /bloqueo/huella/iniciar
pub async fn unlock_start(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
) -> Result<Response, WebError> {
    start_authentication(state, user.user_id, address, &headers, false).await
}

async fn start_authentication(
    state: AppState,
    user_id: i64,
    address: SocketAddr,
    headers: &HeaderMap,
    login: bool,
) -> Result<Response, WebError> {
    let Some(webauthn) = state.webauthn.clone() else {
        return Ok(json_error(
            StatusCode::CONFLICT,
            "El acceso con huella no está habilitado en este servidor.",
        ));
    };

    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), headers, &state.config.trusted_proxies);
    let identifier = format!("{ip}|unlock");
    let passkeys = with_db(&state, {
        let identifier = identifier.clone();
        let config = state.config.clone();
        move |db| {
            let conn = db.connection();
            if !consume_rate(
                conn,
                &identifier,
                passkey::UNLOCK_ENDPOINT,
                now,
                config.login_window_minutes,
            )? {
                return Err(WebError::RateLimited);
            }
            let keys = UserRepository::new(conn).list_passkeys(user_id)?;
            Ok(keys
                .iter()
                .filter_map(|key| serde_json::from_str::<Passkey>(&key.passkey_json).ok())
                .collect::<Vec<_>>())
        }
    })
    .await?;
    if passkeys.is_empty() {
        return Ok(json_error(
            StatusCode::CONFLICT,
            "No hay huellas registradas en esta cuenta.",
        ));
    }
    let (challenge, authentication) = match webauthn.start_passkey_authentication(&passkeys) {
        Ok(value) => value,
        Err(error) => return Ok(webauthn_error("inicio desbloqueo", error)),
    };
    let token = state.challenges.insert(
        user_id,
        if login {
            passkey::PendingState::Login(authentication)
        } else {
            passkey::PendingState::Authentication(authentication)
        },
        now,
    );
    Ok(json_with_cookie(
        serde_json::to_value(challenge).unwrap_or_default(),
        Some(passkey::challenge_cookie(&state.config, &token)),
    ))
}

/// Respuesta del navegador al reto de desbloqueo.
#[derive(Debug, Deserialize)]
pub struct UnlockComplete {
    pub credential: PublicKeyCredential,
    #[serde(default)]
    pub remember: bool,
    #[serde(default)]
    pub next: Option<String>,
}

/// POST /bloqueo/huella/completar
pub async fn unlock_complete(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Json(form): Json<UnlockComplete>,
) -> Result<Response, WebError> {
    complete_authentication(
        state,
        user.user_id,
        Some(user.session_id),
        address,
        headers,
        form,
    )
    .await
}

pub async fn login_complete(
    State(state): State<AppState>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Json(form): Json<UnlockComplete>,
) -> Result<Response, WebError> {
    let user_id = hint_owner(&state, &headers)
        .await?
        .ok_or(WebError::Unauthorized)?;
    complete_authentication(state, user_id, None, address, headers, form).await
}

enum VerifiedAccess {
    Unlocked,
    PendingTotp(String),
    SignedIn(String),
}

async fn complete_authentication(
    state: AppState,
    user_id: i64,
    session_id: Option<i64>,
    address: SocketAddr,
    headers: HeaderMap,
    form: UnlockComplete,
) -> Result<Response, WebError> {
    let Some(webauthn) = state.webauthn.clone() else {
        return Ok(json_error(
            StatusCode::CONFLICT,
            "El acceso con huella no está habilitado en este servidor.",
        ));
    };
    let Some(token) = cookie_value(&headers, passkey::CHALLENGE_COOKIE) else {
        return Ok(json_error(
            StatusCode::BAD_REQUEST,
            "El desafío expiró. Inténtalo de nuevo.",
        ));
    };
    let now = state.now();
    let config = state.config.clone();
    let agent = headers
        .get(axum::http::header::USER_AGENT)
        .and_then(|v| v.to_str().ok())
        .unwrap_or_default()
        .to_owned();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let authentication = match (session_id, state.challenges.take(&token, user_id, now)) {
        (Some(_), Some(passkey::PendingState::Authentication(auth)))
        | (None, Some(passkey::PendingState::Login(auth))) => auth,
        _ => {
            return Ok(json_error(
                StatusCode::BAD_REQUEST,
                "El desafío expiró. Inténtalo de nuevo.",
            ));
        }
    };
    let result = match webauthn.finish_passkey_authentication(&form.credential, &authentication) {
        Ok(value) => value,
        Err(error) => {
            audit_unlock(&state, user_id, &ip, false, "firma de huella inválida", now).await;
            return Ok(webauthn_error("fin desbloqueo", error));
        }
    };
    // La huella debe haber verificado al usuario (biometría o PIN), no solo
    // su presencia.
    if !result.user_verified() {
        audit_unlock(
            &state,
            user_id,
            &ip,
            false,
            "sin verificación de usuario",
            now,
        )
        .await;
        return Ok(json_error(
            StatusCode::UNAUTHORIZED,
            "El dispositivo no verificó tu identidad (huella, rostro o PIN).",
        ));
    }
    let credential_id = hex::encode(result.cred_id());
    let counter = i64::from(result.counter());
    let lock_minutes = state.config.passkey_lock_minutes.max(1);
    let outcome = with_db(&state, {
        let credential_id = credential_id.clone();
        let ip_for_clear = ip.clone();
        move |db| {
            let conn = db.connection();
            let repo = UserRepository::new(conn);
            let Some(stored) = repo
                .list_passkeys(user_id)?
                .into_iter()
                .find(|key| key.credential_id == credential_id)
            else {
                return Ok(None);
            };
            // Anti-clonación: si el autenticador lleva contador, debe crecer.
            if (counter > 0 || stored.counter > 0) && counter <= stored.counter {
                return Ok(None);
            }
            let mut key: Passkey = match serde_json::from_str(&stored.passkey_json) {
                Ok(key) => key,
                Err(_) => return Ok(None),
            };
            key.update_credential(&result);
            let updated = serde_json::to_string(&key)
                .map_err(|error| WebError::Internal(format!("passkey: {error}")))?;
            repo.update_passkey_use(stored.id, &updated, counter, now)?;
            repo.clear_rate_events(&format!("{ip_for_clear}|unlock"), passkey::UNLOCK_ENDPOINT)?;
            if let Some(id) = session_id {
                repo.set_session_unlocked(id, now + chrono::Duration::minutes(lock_minutes))?;
                return Ok(Some(VerifiedAccess::Unlocked));
            }
            let Some(owner) = crate::auth::repo_user_by_id(conn, user_id)? else {
                return Ok(None);
            };
            if !owner.is_active || repo.is_locked(user_id, now)? {
                return Ok(None);
            }
            if owner.totp_enabled {
                let pending = crate::auth::begin_two_factor(conn, user_id, form.remember, now)?;
                return Ok(Some(VerifiedAccess::PendingTotp(pending)));
            }
            let token = crate::auth::start_session(
                conn,
                &config,
                user_id,
                crate::auth::LoginRequest {
                    username: &owner.username,
                    password: "",
                    remember: form.remember,
                    ip: &ip_for_clear,
                    user_agent: &agent,
                },
                now,
            )?;
            Ok(Some(VerifiedAccess::SignedIn(token)))
        }
    })
    .await?;
    let Some(access) = outcome else {
        audit_unlock(
            &state,
            user_id,
            &ip,
            false,
            "credencial desconocida o clonada",
            now,
        )
        .await;
        return Ok(json_error(
            StatusCode::UNAUTHORIZED,
            "La huella no es válida. Usa tu contraseña.",
        ));
    };
    let (redirect, cookie) = match access {
        VerifiedAccess::PendingTotp(token) => (
            "/login/2fa".to_owned(),
            Some(super::auth_routes::pending_header(&state, &token)),
        ),
        VerifiedAccess::SignedIn(token) => (
            "/".to_owned(),
            Some(crate::auth::session_cookie_header(
                &state.config,
                &token,
                form.remember,
            )),
        ),
        VerifiedAccess::Unlocked => {
            audit_unlock(
                &state,
                user_id,
                &ip,
                true,
                "sesión desbloqueada con huella",
                now,
            )
            .await;
            (passkey::safe_next(form.next.as_deref()), None)
        }
    };
    let mut response = json_with_cookie(
        json!({ "redirect": redirect }),
        Some(passkey::clear_challenge_cookie(&state.config)),
    );
    if let Some(cookie) = cookie {
        append_cookie(&mut response, &cookie);
    }
    Ok(response)
}

async fn audit_unlock(
    state: &AppState,
    user_id: i64,
    ip: &str,
    success: bool,
    details: &str,
    now: NaiveDateTime,
) {
    let ip = ip.to_string();
    let details = details.to_string();
    let _ = with_db(state, move |db| {
        let action = if success {
            crate::audit::actions::PASSKEY_UNLOCK_SUCCESS
        } else {
            crate::audit::actions::PASSKEY_UNLOCK_FAILED
        };
        crate::audit::record(
            db.connection(),
            action,
            Some(user_id),
            &ip,
            "",
            success,
            &details,
            now,
        );
        Ok(())
    })
    .await;
}

/// Formulario de desbloqueo con contraseña.
#[derive(Debug, Deserialize)]
pub struct UnlockPasswordForm {
    pub password: String,
    #[serde(default)]
    pub next: Option<String>,
}

/// POST /bloqueo/password
pub async fn unlock_password(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<UnlockPasswordForm>,
) -> Result<Response, WebError> {
    let user_id = user.user_id;
    let session_id = user.session_id;
    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let identifier = format!("{ip}|unlock-password");
    let window = state.config.login_window_minutes;
    let allowed = with_db(&state, {
        let identifier = identifier.clone();
        move |db| consume_rate(db.connection(), &identifier, "unlock_password", now, window)
    })
    .await?;
    if !allowed {
        return render_lock(
            &state,
            &user,
            form.next.as_deref(),
            Some("Demasiados intentos. Espera unos minutos."),
        )
        .map(IntoResponse::into_response);
    }
    let stored: Option<String> = with_db(&state, move |db| {
        let value = db
            .connection()
            .query_row(
                "SELECT password_hash FROM usuarios WHERE id = ?1",
                [user_id],
                |row| row.get(0),
            )
            .ok();
        Ok(loan_storage::mappers::text_from_value(value).ok().flatten())
    })
    .await?;
    let Some(stored) = stored else {
        return Err(WebError::NotFound);
    };
    if !crate::password::verify_password(&form.password, &stored) {
        audit_unlock(
            &state,
            user_id,
            &ip,
            false,
            "contraseña incorrecta al desbloquear",
            now,
        )
        .await;
        return render_lock(
            &state,
            &user,
            form.next.as_deref(),
            Some("La contraseña no es correcta."),
        )
        .map(IntoResponse::into_response);
    }
    let lock_minutes = state.config.passkey_lock_minutes.max(1);
    with_db(&state, {
        let identifier = identifier.clone();
        move |db| {
            let repo = UserRepository::new(db.connection());
            repo.set_session_unlocked(session_id, now + chrono::Duration::minutes(lock_minutes))?;
            repo.clear_rate_events(&identifier, "unlock_password")?;
            Ok(())
        }
    })
    .await?;
    audit_unlock(
        &state,
        user_id,
        &ip,
        true,
        "sesión desbloqueada con contraseña",
        now,
    )
    .await;
    Ok(Redirect::to(&passkey::safe_next(form.next.as_deref())).into_response())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rate_limit_blocks_after_max_attempts() {
        let mut db = loan_storage::db::Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        let now = chrono::NaiveDate::from_ymd_opt(2026, 12, 11)
            .unwrap()
            .and_hms_opt(12, 0, 0)
            .unwrap();
        for _ in 0..MAX_UNLOCK_ATTEMPTS {
            assert!(consume_rate(db.connection(), "ip|unlock", "passkey_unlock", now, 15).unwrap());
        }
        assert!(!consume_rate(db.connection(), "ip|unlock", "passkey_unlock", now, 15).unwrap());
        // Otra IP no queda penalizada.
        assert!(consume_rate(db.connection(), "otra|unlock", "passkey_unlock", now, 15).unwrap());
    }
}
