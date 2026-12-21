//! Rutas de autenticación: formulario y envío de login, logout.

use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Form, State};
use axum::http::header::{SET_COOKIE, USER_AGENT};
use axum::http::{HeaderMap, HeaderValue, StatusCode};
use axum::response::{Html, IntoResponse, Redirect, Response};
use serde::Deserialize;
use serde_json::json;

use crate::auth::{
    LoginAttempt, LoginOutcome, LoginRequest, LoginStart, PENDING_COOKIE, clear_cookie_header,
    session_cookie_header,
};
use crate::error::WebError;
use crate::password::{verify_and_rehash, verify_password};
use crate::state::{AppState, with_db};
use crate::templates::render;

#[derive(Debug, Deserialize)]
pub struct LoginForm {
    pub username: String,
    pub password: String,
    #[serde(default)]
    pub remember: Option<String>,
}

/// GET /login
pub async fn login_form(
    State(state): State<AppState>,
    headers: HeaderMap,
) -> Result<Html<String>, WebError> {
    render_login(&state, &headers, None).await
}

async fn render_login(
    state: &AppState,
    headers: &HeaderMap,
    error: Option<&str>,
) -> Result<Html<String>, WebError> {
    let has_passkey = state.webauthn.is_some()
        && super::passkey_pages::hint_owner(state, headers)
            .await?
            .is_some();
    render(
        &state.templates,
        "login.html",
        json!({ "error": error, "current": "/login", "has_passkey": has_passkey }),
    )
}

/// POST /login
pub async fn login_submit(
    State(state): State<AppState>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<LoginForm>,
) -> Result<Response, WebError> {
    if form.username.trim().is_empty() || form.password.is_empty() {
        return render_login_error(&state, &headers, "Usuario y contraseña son obligatorios.")
            .await;
    }

    let now = state.now();
    let config = state.config.clone();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let user_agent: String = headers
        .get(USER_AGENT)
        .and_then(|value| value.to_str().ok())
        .unwrap_or_default()
        .chars()
        .take(300)
        .collect();
    let remember = form.remember.is_some();

    // Dos fases: bcrypt (lento a propósito) se ejecuta ENTRE ambas, fuera del
    // lock de la conexión SQLite (REV-M14).
    let attempt = LoginAttempt {
        username: form.username,
        password: form.password,
        remember,
        ip,
        user_agent,
    };
    let start = with_db(&state, {
        let attempt = attempt.clone();
        let config = config.clone();
        move |db| crate::auth::begin_login(db.connection(), &config, &attempt, now)
    })
    .await?;
    let (password_ok, rehashed) = match &start {
        LoginStart::Verify {
            user_id: Some(_),
            password_hash,
            ..
        } => verify_and_rehash(&attempt.password, password_hash, config.bcrypt_cost),
        LoginStart::Verify {
            user_id: None,
            password_hash,
            ..
        } => (verify_password(&attempt.password, password_hash), None),
        LoginStart::Resolved(_) => (false, None),
    };
    let outcome = with_db(&state, move |db| {
        crate::auth::finish_login_with_rehash(
            db.connection(),
            &config,
            &attempt,
            now,
            start,
            password_ok,
            rehashed.as_deref(),
        )
    })
    .await?;

    match outcome {
        LoginOutcome::Success { token, remember } => {
            let mut response = Redirect::to("/").into_response();
            let header = session_cookie_header(&state.config, &token, remember);
            if let Ok(value) = HeaderValue::from_str(&header) {
                response.headers_mut().append(SET_COOKIE, value);
            }
            Ok(response)
        }
        LoginOutcome::InvalidCredentials => {
            render_login_error(&state, &headers, "Usuario o contraseña incorrectos.").await
        }
        LoginOutcome::Locked => {
            render_login_error(
                &state,
                &headers,
                "La cuenta está bloqueada temporalmente por demasiados intentos.",
            )
            .await
        }
        LoginOutcome::RateLimited => {
            render_login_error(
                &state,
                &headers,
                "Demasiados intentos. Espere unos minutos antes de reintentar.",
            )
            .await
        }
        LoginOutcome::RequiresTwoFactor { user_id, remember } => {
            let now = state.now();
            let token = with_db(&state, move |db| {
                crate::auth::begin_two_factor(db.connection(), user_id, remember, now)
            })
            .await?;
            let mut response = Redirect::to("/login/2fa").into_response();
            let header = pending_header(&state, &token);
            if let Ok(value) = HeaderValue::from_str(&header) {
                response.headers_mut().append(SET_COOKIE, value);
            }
            Ok(response)
        }
    }
}

async fn render_login_error(
    state: &AppState,
    headers: &HeaderMap,
    message: &str,
) -> Result<Response, WebError> {
    let html = render_login(state, headers, Some(message)).await?;
    Ok((StatusCode::UNAUTHORIZED, html).into_response())
}

pub(super) fn pending_header(state: &AppState, token: &str) -> String {
    format!(
        "{PENDING_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=600{}",
        if state.config.cookie_secure {
            "; Secure"
        } else {
            ""
        }
    )
}

/// Formulario del segundo factor.
#[derive(Debug, Deserialize)]
pub struct TwoFactorForm {
    pub code: String,
}

/// GET /login/2fa
pub async fn two_factor_form(State(state): State<AppState>) -> Result<Html<String>, WebError> {
    render(
        &state.templates,
        "login_2fa.html",
        json!({ "error": null, "current": "/login" }),
    )
}

/// POST /login/2fa
pub async fn two_factor_submit(
    State(state): State<AppState>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<TwoFactorForm>,
) -> Result<Response, WebError> {
    let Some(pending) = crate::middleware::cookie_value(&headers, PENDING_COOKIE) else {
        return Ok(Redirect::to("/login").into_response());
    };
    let now = state.now();
    let config = state.config.clone();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let user_agent: String = headers
        .get(USER_AGENT)
        .and_then(|value| value.to_str().ok())
        .unwrap_or_default()
        .chars()
        .take(300)
        .collect();
    let code = form.code;
    // Dos fases: el código de respaldo (bcrypt) se verifica fuera del lock.
    let start = with_db(&state, {
        let config = config.clone();
        let pending = pending.clone();
        let ip = ip.clone();
        let user_agent = user_agent.clone();
        move |db| {
            crate::auth::start_two_factor_verification(
                db.connection(),
                &config,
                &pending,
                LoginRequest {
                    username: "",
                    password: "",
                    remember: false,
                    ip: &ip,
                    user_agent: &user_agent,
                },
                now,
            )
        }
    })
    .await?;
    let factor = crate::auth::check_two_factor_code(&start, &code, &config, now);
    let outcome = with_db(&state, move |db| {
        crate::auth::finish_two_factor_verification(
            db.connection(),
            &config,
            LoginRequest {
                username: "",
                password: "",
                remember: false,
                ip: &ip,
                user_agent: &user_agent,
            },
            now,
            start,
            factor,
        )
    })
    .await?;

    match outcome {
        crate::auth::TwoFactorOutcome::Success { token, remember } => {
            let mut response = Redirect::to("/").into_response();
            if let Ok(value) =
                HeaderValue::from_str(&session_cookie_header(&state.config, &token, remember))
            {
                response.headers_mut().append(SET_COOKIE, value);
            }
            if let Ok(value) = HeaderValue::from_str(&clear_pending_cookie(&state.config)) {
                response.headers_mut().append(SET_COOKIE, value);
            }
            Ok(response)
        }
        crate::auth::TwoFactorOutcome::Invalid => {
            let html = render(
                &state.templates,
                "login_2fa.html",
                json!({ "error": "El código no es válido.", "current": "/login" }),
            )?;
            Ok((StatusCode::UNAUTHORIZED, html).into_response())
        }
        crate::auth::TwoFactorOutcome::Locked => {
            let mut response = Redirect::to("/login").into_response();
            if let Ok(value) = HeaderValue::from_str(&clear_pending_cookie(&state.config)) {
                response.headers_mut().append(SET_COOKIE, value);
            }
            Ok(response)
        }
        crate::auth::TwoFactorOutcome::Expired => Ok(Redirect::to("/login").into_response()),
        crate::auth::TwoFactorOutcome::RateLimited => {
            let html = render(
                &state.templates,
                "login_2fa.html",
                json!({
                    "error": "Demasiados intentos. Espere unos minutos.",
                    "current": "/login"
                }),
            )?;
            Ok((StatusCode::TOO_MANY_REQUESTS, html).into_response())
        }
    }
}

fn clear_pending_cookie(config: &crate::config::WebConfig) -> String {
    let mut header = format!("{PENDING_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0");
    if config.cookie_secure {
        header.push_str("; Secure");
    }
    header
}

/// POST /logout (nunca GET: SEC-24)
pub async fn logout(
    State(state): State<AppState>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
) -> Result<Response, WebError> {
    if let Some(token) = crate::middleware::session_token(&headers, state.config.cookie_secure) {
        let ip =
            crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
        let user_agent: String = headers
            .get(USER_AGENT)
            .and_then(|value| value.to_str().ok())
            .unwrap_or_default()
            .chars()
            .take(300)
            .collect();
        let now = state.now();
        with_db(&state, move |db| {
            crate::auth::logout(db.connection(), &token)?;
            crate::audit::record(
                db.connection(),
                crate::audit::actions::LOGOUT,
                None,
                &ip,
                &user_agent,
                true,
                "sesión cerrada por el usuario",
                now,
            );
            Ok(())
        })
        .await?;
    }
    let mut response = Redirect::to("/login").into_response();
    if let Ok(value) = HeaderValue::from_str(&clear_cookie_header(&state.config)) {
        response.headers_mut().append(SET_COOKIE, value);
    }
    Ok(response)
}
