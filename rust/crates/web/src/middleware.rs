//! Middleware HTTP: autenticación de sesión y verificación de origen.
//!
//! Toda petición que cambia estado debe traer `Origin` o `Referer` del propio
//! host; sin ninguno de los dos se rechaza (defensa CSRF complementaria a
//! `SameSite=Lax`).

use axum::extract::{Request, State};
use axum::http::header::{ORIGIN, REFERER};
use axum::http::{HeaderMap, Method, StatusCode};
use axum::middleware::Next;
use axum::response::{IntoResponse, Redirect, Response};

use crate::auth::{CurrentUser, SESSION_COOKIE};
use crate::state::AppState;
use crate::state::with_db;

/// Extrae el valor de una cookie por nombre.
pub fn cookie_value(headers: &HeaderMap, name: &str) -> Option<String> {
    let raw = headers.get(axum::http::header::COOKIE)?.to_str().ok()?;
    let prefix = format!("{name}=");
    for part in raw.split(';') {
        let part = part.trim();
        if let Some(value) = part.strip_prefix(&prefix)
            && !value.is_empty()
        {
            return Some(value.to_string());
        }
    }
    None
}

/// Extrae el token de sesión de la cabecera `Cookie`.
pub fn session_token(headers: &HeaderMap) -> Option<String> {
    cookie_value(headers, SESSION_COOKIE)
}

/// Middleware que exige sesión válida y adjunta [`CurrentUser`].
pub async fn require_auth(
    State(state): State<AppState>,
    mut request: Request,
    next: Next,
) -> Response {
    let Some(token) = session_token(request.headers()) else {
        return Redirect::to("/login").into_response();
    };
    let now = state.now();
    let config = state.config.clone();
    let loaded = with_db(&state, move |db| {
        crate::auth::load_session(db.connection(), &config, &token, now)
    })
    .await;
    match loaded {
        Ok(Some(user)) => {
            // Con REQUIRE_2FA activo no se navega sin segundo factor enrolado
            // (SEC-11); solo se permite el flujo de seguridad y el logout.
            if state.config.require_2fa && !user.totp_enabled {
                let path = request.uri().path();
                let allowed = path.starts_with("/cuenta/2fa") || path == "/logout";
                if !allowed {
                    return Redirect::to("/cuenta/2fa").into_response();
                }
            }
            request.extensions_mut().insert(user);
            next.run(request).await
        }
        _ => Redirect::to("/login").into_response(),
    }
}

/// Middleware que exige rol de administrador (cargado de la BD en
/// [`require_auth`]). Debe aplicarse después de `require_auth`.
pub async fn require_admin(request: Request, next: Next) -> Response {
    use crate::auth::CurrentUser;
    match request.extensions().get::<CurrentUser>() {
        Some(user) if user.is_admin => next.run(request).await,
        Some(_) => (StatusCode::FORBIDDEN, "Acceso solo para administradores").into_response(),
        None => Redirect::to("/login").into_response(),
    }
}

/// Middleware de cabeceras de seguridad (equivale a las del sistema original
/// pero sin `unsafe-inline`/`unsafe-eval`: no hay scripts inline).
pub async fn security_headers(
    State(state): State<AppState>,
    request: Request,
    next: Next,
) -> Response {
    let secure = state.config.cookie_secure;
    let mut response = next.run(request).await;
    let headers = response.headers_mut();
    let set =
        |headers: &mut axum::http::HeaderMap, name: axum::http::HeaderName, value: &'static str| {
            headers.insert(name, axum::http::HeaderValue::from_static(value));
        };
    set(
        headers,
        axum::http::header::CONTENT_SECURITY_POLICY,
        "default-src 'self'; \
         script-src 'self' https://cdn.onesignal.com; style-src 'self'; \
         img-src 'self' data: https://onesignal.com https://cdn.onesignal.com; \
         font-src 'self'; \
         connect-src 'self' https://api.onesignal.com https://onesignal.com; \
         frame-ancestors 'none'; base-uri 'self'; form-action 'self'; \
         object-src 'none'",
    );
    set(
        headers,
        axum::http::header::X_CONTENT_TYPE_OPTIONS,
        "nosniff",
    );
    set(headers, axum::http::header::X_FRAME_OPTIONS, "DENY");
    set(
        headers,
        axum::http::header::REFERRER_POLICY,
        "strict-origin-when-cross-origin",
    );
    set(
        headers,
        axum::http::HeaderName::from_static("permissions-policy"),
        "camera=(), microphone=(), geolocation=(), payment=()",
    );
    set(
        headers,
        axum::http::HeaderName::from_static("cross-origin-opener-policy"),
        "same-origin",
    );
    set(
        headers,
        axum::http::HeaderName::from_static("cross-origin-resource-policy"),
        "same-origin",
    );
    if secure {
        set(
            headers,
            axum::http::header::STRICT_TRANSPORT_SECURITY,
            "max-age=63072000; includeSubDomains",
        );
    }
    // HTML y JSON pueden contener datos financieros: nunca cachear.
    let content_type = headers
        .get(axum::http::header::CONTENT_TYPE)
        .and_then(|value| value.to_str().ok())
        .unwrap_or_default();
    if content_type.starts_with("text/html") || content_type.starts_with("application/json") {
        set(
            headers,
            axum::http::header::CACHE_CONTROL,
            "private, no-store",
        );
    }
    response
}

/// Rechaza peticiones no seguras cuyo `Origin`/`Referer` no sea el propio host
/// (defensa CSRF complementaria a `SameSite=Lax`).
pub async fn check_origin(request: Request, next: Next) -> Response {
    if matches!(
        *request.method(),
        Method::GET | Method::HEAD | Method::OPTIONS
    ) {
        return next.run(request).await;
    }
    let headers = request.headers();
    let host = headers
        .get(axum::http::header::HOST)
        .and_then(|value| value.to_str().ok())
        .unwrap_or_default();
    let origin = headers
        .get(ORIGIN)
        .or_else(|| headers.get(REFERER))
        .and_then(|value| value.to_str().ok());
    let allowed = match origin {
        Some(origin) => origin_host(origin) == host,
        // Sin Origin ni Referer no se puede verificar el origen: se rechaza
        // (los navegadores siempre los envían en peticiones no seguras).
        None => false,
    };
    if !allowed {
        return (StatusCode::FORBIDDEN, "Origen no permitido").into_response();
    }
    next.run(request).await
}

/// Extrae el host (`host[:puerto]`) de una URL absoluta.
fn origin_host(url: &str) -> &str {
    let rest = url.split_once("://").map(|(_, rest)| rest).unwrap_or(url);
    rest.split('/').next().unwrap_or_default()
}

/// Helper de extracción del usuario autenticado.
pub type AuthUser = axum::Extension<CurrentUser>;

#[cfg(test)]
mod tests {
    use super::*;
    use axum::http::HeaderValue;

    #[test]
    fn parses_session_cookie() {
        let mut headers = HeaderMap::new();
        headers.insert(
            axum::http::header::COOKIE,
            HeaderValue::from_static("theme=dark; session=abc123; other=1"),
        );
        assert_eq!(session_token(&headers), Some("abc123".into()));
        assert_eq!(session_token(&HeaderMap::new()), None);
    }

    #[test]
    fn missing_or_empty_cookie_is_none() {
        let mut headers = HeaderMap::new();
        headers.insert(
            axum::http::header::COOKIE,
            HeaderValue::from_static("theme=dark"),
        );
        assert_eq!(session_token(&headers), None);
        headers.insert(
            axum::http::header::COOKIE,
            HeaderValue::from_static("session=; theme=dark"),
        );
        assert_eq!(session_token(&headers), None);
    }

    #[test]
    fn origin_host_parsing() {
        assert_eq!(origin_host("http://127.0.0.1:8080"), "127.0.0.1:8080");
        assert_eq!(origin_host("https://example.com/path?q=1"), "example.com");
    }
}
