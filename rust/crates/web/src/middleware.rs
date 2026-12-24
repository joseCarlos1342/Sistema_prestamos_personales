//! Middleware HTTP: autenticación de sesión y verificación de origen.
//!
//! Toda petición que cambia estado debe traer `Origin` o `Referer` del propio
//! host; sin ninguno de los dos se rechaza (defensa CSRF complementaria a
//! `SameSite=Lax`).

use std::net::IpAddr;

use axum::body::Body;
use axum::extract::{Request, State};
use axum::http::header::{CONTENT_LENGTH, CONTENT_TYPE, ORIGIN, REFERER};
use axum::http::{HeaderMap, Method, StatusCode};
use axum::middleware::Next;
use axum::response::{IntoResponse, Redirect, Response};
use sha2::{Digest, Sha256};

use crate::auth::{CurrentUser, SESSION_COOKIE};
use crate::state::AppState;
use crate::state::with_db;

fn sets_cookie(response: &Response, name: &str) -> bool {
    response
        .headers()
        .get_all(axum::http::header::SET_COOKIE)
        .iter()
        .filter_map(|value| value.to_str().ok()?.split_once('='))
        .any(|(key, _)| key == name)
}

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
pub fn session_token(headers: &HeaderMap, secure: bool) -> Option<String> {
    cookie_value(
        headers,
        if secure {
            crate::auth::HOST_SESSION_COOKIE
        } else {
            SESSION_COOKIE
        },
    )
}

/// Middleware que exige sesión válida y adjunta [`CurrentUser`].
pub async fn require_auth(
    State(state): State<AppState>,
    mut request: Request,
    next: Next,
) -> Response {
    let Some(token) = session_token(request.headers(), state.config.cookie_secure) else {
        return Redirect::to("/login").into_response();
    };
    let now = state.now();
    let config = state.config.clone();
    let renewal_token = token.clone();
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
            // Bloqueo por inactividad: la huella (o la contraseña) se pide solo
            // en la pantalla de bloqueo, no en cada clic.
            if user.locked && !is_lock_allowed(request.uri().path()) {
                if wants_json(request.headers(), request.uri().path()) {
                    return (
                        StatusCode::UNAUTHORIZED,
                        [(axum::http::header::CONTENT_TYPE, "application/json")],
                        r#"{"error":"session_locked","redirect":"/bloqueo"}"#,
                    )
                        .into_response();
                }
                let next = request
                    .uri()
                    .path_and_query()
                    .map(|value| value.as_str())
                    .unwrap_or("/");
                let encoded: String =
                    url::form_urlencoded::byte_serialize(next.as_bytes()).collect();
                return Redirect::to(&format!("/bloqueo?next={encoded}")).into_response();
            }
            let user_tag = opaque_user_tag(&state.config.secret_key, user.user_id);
            let renew = user.remember && !user.locked;
            let hint = user.passkey_hint.clone();
            request.extensions_mut().insert(user);
            let mut response = next.run(request).await;
            // Una respuesta puede emitir otras cookies, por ejemplo el reto
            // WebAuthn. Respetar siempre una rotación o borrado explícito.
            if renew && !sets_cookie(&response, crate::auth::session_cookie_name(&state.config)) {
                let cookie =
                    crate::auth::session_cookie_header(&state.config, &renewal_token, true);
                if let Ok(value) = cookie.parse() {
                    response
                        .headers_mut()
                        .append(axum::http::header::SET_COOKIE, value);
                }
            }
            if let Some(hint) = hint
                && !sets_cookie(&response, crate::passkey::hint_name(&state.config))
            {
                crate::passkey::set_hint(&mut response, &state.config, &hint);
            }
            inject_user_id_attr(response, &user_tag).await
        }
        _ => Redirect::to("/login").into_response(),
    }
}

/// Identificador opaco y estable del usuario para vincular la cola offline
/// local (`localStorage`) sin exponer el ID ni el nombre de usuario (OFF-02).
pub fn opaque_user_tag(secret_key: &str, user_id: i64) -> String {
    let digest = Sha256::digest(format!("loan-offline-user-v1|{secret_key}|{user_id}").as_bytes());
    hex::encode(&digest[..8])
}

/// Inyecta `data-user-id` en el `<body>` de las respuestas HTML autenticadas.
async fn inject_user_id_attr(response: Response, user_tag: &str) -> Response {
    let is_html = response
        .headers()
        .get(CONTENT_TYPE)
        .and_then(|value| value.to_str().ok())
        .is_some_and(|ct| ct.starts_with("text/html"));
    if !is_html {
        return response;
    }
    let (mut parts, body) = response.into_parts();
    let Ok(bytes) = axum::body::to_bytes(body, 4 * 1024 * 1024).await else {
        return Response::from_parts(parts, Body::empty());
    };
    let Ok(html) = std::str::from_utf8(&bytes) else {
        return Response::from_parts(parts, Body::from(bytes));
    };
    if let Some(pos) = html.find("<body>") {
        let mut updated = String::with_capacity(html.len() + 32);
        updated.push_str(&html[..pos]);
        updated.push_str(&format!("<body data-user-id=\"{user_tag}\">"));
        updated.push_str(&html[pos + "<body>".len()..]);
        parts.headers.remove(CONTENT_LENGTH);
        return Response::from_parts(parts, Body::from(updated));
    }
    Response::from_parts(parts, Body::from(bytes))
}

/// Rutas accesibles con la sesión bloqueada (desbloqueo y salida).
fn is_lock_allowed(path: &str) -> bool {
    path == "/bloqueo"
        || path.starts_with("/bloqueo/")
        || path == "/logout"
        || path.starts_with("/static/")
}

/// ¿La petición espera JSON? (APIs y fetches de la PWA reciben 401, no HTML).
fn wants_json(headers: &HeaderMap, path: &str) -> bool {
    if path.starts_with("/api/") || path.starts_with("/offline/") || path.starts_with("/htmx/") {
        return true;
    }
    headers
        .get(axum::http::header::ACCEPT)
        .and_then(|value| value.to_str().ok())
        .is_some_and(|value| value.contains("application/json"))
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
    let is_portal = request.uri().path().starts_with("/p/");
    let mut response = next.run(request).await;
    let headers = response.headers_mut();
    let set =
        |headers: &mut axum::http::HeaderMap, name: axum::http::HeaderName, value: &'static str| {
            headers.insert(name, axum::http::HeaderValue::from_static(value));
        };
    if !headers.contains_key(axum::http::header::CONTENT_SECURITY_POLICY) {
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
    }
    set(
        headers,
        axum::http::header::X_CONTENT_TYPE_OPTIONS,
        "nosniff",
    );
    set(headers, axum::http::header::X_FRAME_OPTIONS, "DENY");
    set(
        headers,
        axum::http::header::REFERRER_POLICY,
        if is_portal {
            "same-origin"
        } else {
            "strict-origin-when-cross-origin"
        },
    );
    set(
        headers,
        axum::http::HeaderName::from_static("x-robots-tag"),
        "noindex, nofollow, noarchive",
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

/// Extrae la IP real del cliente respetando `TRUSTED_PROXIES` (SEC-06).
///
/// Solo inspecciona cabeceras de proxy si la IP TCP directa (`peer`) figura en
/// `trusted_proxies`. En ese caso:
/// 1. Recorre `X-Forwarded-For` de derecha a izquierda (incluyendo múltiples
///    cabeceras en orden inverso) saltando proxies de confianza y toma la
///    primera IP válida ajena a ellos (inmune a cabeceras falsificadas al
///    inicio).
/// 2. Si no hubo `X-Forwarded-For`, acepta `X-Real-IP` si es una IP válida.
///
/// Si no hay proxy de confianza o las cabeceras son inválidas, devuelve `peer`.
pub fn client_ip(peer: IpAddr, headers: &HeaderMap, trusted_proxies: &[IpAddr]) -> String {
    let peer = peer.to_canonical();
    if !trusted_proxies.contains(&peer) {
        return peer.to_string();
    }
    let mut saw_xff = false;
    for value in headers.get_all("x-forwarded-for").iter().rev() {
        saw_xff = true;
        let Ok(text) = value.to_str() else {
            return peer.to_string();
        };
        for raw in text.rsplit(',') {
            let trimmed = raw.trim();
            if trimmed.is_empty() {
                continue;
            }
            match trimmed.parse::<IpAddr>() {
                Ok(ip) => {
                    let ip = ip.to_canonical();
                    if trusted_proxies.contains(&ip) {
                        continue;
                    }
                    return ip.to_string();
                }
                Err(_) => return peer.to_string(),
            }
        }
    }
    if !saw_xff
        && let Some(real_ip) = headers
            .get_all("x-real-ip")
            .iter()
            .next_back()
            .and_then(|value| value.to_str().ok())
            .and_then(|value| value.trim().parse::<IpAddr>().ok())
    {
        return real_ip.to_canonical().to_string();
    }
    peer.to_string()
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
        assert_eq!(session_token(&headers, false), Some("abc123".into()));
        assert_eq!(session_token(&HeaderMap::new(), false), None);
    }

    #[test]
    fn missing_or_empty_cookie_is_none() {
        let mut headers = HeaderMap::new();
        headers.insert(
            axum::http::header::COOKIE,
            HeaderValue::from_static("theme=dark"),
        );
        assert_eq!(session_token(&headers, false), None);
        headers.insert(
            axum::http::header::COOKIE,
            HeaderValue::from_static("session=; theme=dark"),
        );
        assert_eq!(session_token(&headers, false), None);
    }

    #[test]
    fn origin_host_parsing() {
        assert_eq!(origin_host("http://127.0.0.1:8080"), "127.0.0.1:8080");
        assert_eq!(origin_host("https://example.com/path?q=1"), "example.com");
    }

    #[test]
    fn client_ip_ignores_headers_without_trusted_proxy() {
        let mut headers = HeaderMap::new();
        headers.insert("x-forwarded-for", HeaderValue::from_static("198.51.100.42"));
        headers.insert("x-real-ip", HeaderValue::from_static("198.51.100.99"));
        let peer: IpAddr = "127.0.0.1".parse().unwrap();
        assert_eq!(client_ip(peer, &headers, &[]), "127.0.0.1");

        let untrusted_peer: IpAddr = "203.0.113.5".parse().unwrap();
        let trusted = vec!["127.0.0.1".parse().unwrap()];
        assert_eq!(client_ip(untrusted_peer, &headers, &trusted), "203.0.113.5");
    }

    #[test]
    fn client_ip_reads_rightmost_untrusted_xff_from_trusted_proxy() {
        let trusted: Vec<IpAddr> = vec!["127.0.0.1".parse().unwrap(), "::1".parse().unwrap()];
        let peer: IpAddr = "127.0.0.1".parse().unwrap();

        // Cabecera falsificada a la izquierda + IP real añadida por el proxy.
        let mut headers = HeaderMap::new();
        headers.insert(
            "x-forwarded-for",
            HeaderValue::from_static("1.2.3.4, 198.51.100.7, 127.0.0.1"),
        );
        assert_eq!(client_ip(peer, &headers, &trusted), "198.51.100.7");

        // Múltiples líneas X-Forwarded-For: la última fue añadida por el proxy.
        let mut multi = HeaderMap::new();
        multi.append("x-forwarded-for", HeaderValue::from_static("1.2.3.4"));
        multi.append("x-forwarded-for", HeaderValue::from_static("203.0.113.88"));
        assert_eq!(client_ip(peer, &multi, &trusted), "203.0.113.88");

        // Valor inválido en el extremo derecho: fail-closed al peer.
        let mut bad = HeaderMap::new();
        bad.insert("x-forwarded-for", HeaderValue::from_static("not-an-ip"));
        assert_eq!(client_ip(peer, &bad, &trusted), "127.0.0.1");

        // Sin XFF, usa X-Real-IP si es válida.
        let mut real = HeaderMap::new();
        real.insert("x-real-ip", HeaderValue::from_static("198.51.100.55"));
        assert_eq!(client_ip(peer, &real, &trusted), "198.51.100.55");

        // IPv4 mapeada en IPv6 se canonicaliza antes de comparar.
        let mapped: IpAddr = "::ffff:127.0.0.1".parse().unwrap();
        assert_eq!(client_ip(mapped, &real, &trusted), "198.51.100.55");
    }
}
