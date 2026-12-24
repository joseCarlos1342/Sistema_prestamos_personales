//! PWA: manifest, service worker y página offline servidos desde el binario.

use std::sync::OnceLock;

use axum::Router;
use axum::extract::State;
use axum::http::header;
use axum::response::{Html, IntoResponse, Response};
use axum::routing::get;
use sha2::{Digest, Sha256};

use crate::error::WebError;
use crate::state::AppState;
use crate::templates::render;
use serde_json::json;

/// Rutas PWA (públicas).
pub fn routes() -> Router<AppState> {
    Router::new()
        .route("/robots.txt", get(robots))
        .route("/manifest.webmanifest", get(manifest))
        .route("/sw.js", get(service_worker))
        .route(
            "/push/onesignal/OneSignalSDKWorker.js",
            get(onesignal_worker),
        )
        .route("/offline", get(offline))
}

/// GET /robots.txt — impide la indexación del dominio por buscadores.
pub async fn robots() -> Response {
    let mut response = asset("text/plain; charset=utf-8", "User-agent: *\nDisallow: /\n");
    response.headers_mut().insert(
        header::CACHE_CONTROL,
        header::HeaderValue::from_static("public, max-age=3600"),
    );
    response
}

fn asset(content_type: &'static str, body: &'static str) -> Response {
    ([(header::CONTENT_TYPE, content_type)], body).into_response()
}

/// GET /manifest.webmanifest
pub async fn manifest() -> Response {
    let mut response = asset(
        "application/manifest+json",
        include_str!("../../static/manifest.webmanifest"),
    );
    response.headers_mut().insert(
        header::CACHE_CONTROL,
        header::HeaderValue::from_static("no-cache"),
    );
    response
}

/// Versión de caché del Service Worker derivada de la versión del paquete y
/// del contenido embebido de los activos principales (UI-01).
fn service_worker_body() -> &'static str {
    static BODY: OnceLock<String> = OnceLock::new();
    BODY.get_or_init(|| {
        let mut hasher = Sha256::new();
        hasher.update(env!("CARGO_PKG_VERSION").as_bytes());
        hasher.update(include_bytes!("../../static/sw.js"));
        hasher.update(include_bytes!("../../static/js/app.js"));
        hasher.update(include_bytes!("../../static/css/app.css"));
        let digest = hasher.finalize();
        let short = hex::encode(&digest[..6]);
        let version = format!("loan-shell-v{}-{short}", env!("CARGO_PKG_VERSION"));
        include_str!("../../static/sw.js").replace("__SW_CACHE_VERSION__", &version)
    })
}

/// GET /sw.js (servido desde la raíz para tener scope global).
pub async fn service_worker() -> Response {
    let mut response = asset("text/javascript; charset=utf-8", service_worker_body());
    response.headers_mut().insert(
        header::CACHE_CONTROL,
        header::HeaderValue::from_static("no-cache"),
    );
    // Permite controlar todo el origen aunque el archivo viva en /sw.js.
    response.headers_mut().insert(
        header::HeaderName::from_static("service-worker-allowed"),
        header::HeaderValue::from_static("/"),
    );
    response
}

/// GET /offline
pub async fn offline(State(state): State<AppState>) -> Result<Html<String>, WebError> {
    render(&state.templates, "offline.html", json!({ "current": "" }))
}

/// GET /push/onesignal/OneSignalSDKWorker.js
///
/// Worker dedicado de OneSignal en un subdirectorio: el service worker de la
/// PWA ya ocupa el scope raíz y dos workers no pueden convivir en el mismo.
pub async fn onesignal_worker() -> Response {
    let mut response = asset(
        "text/javascript; charset=utf-8",
        "importScripts(\"https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.sw.js\");\n",
    );
    response.headers_mut().insert(
        header::CACHE_CONTROL,
        header::HeaderValue::from_static("no-cache"),
    );
    response
}
