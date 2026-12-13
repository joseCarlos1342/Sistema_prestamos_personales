//! Estado compartido de la aplicación web.

use std::sync::{Arc, Mutex};

use chrono::{Local, NaiveDate, NaiveDateTime, Utc};
use loan_storage::db::Database;
use minijinja::Environment;

use crate::config::WebConfig;
use crate::error::WebError;
use crate::passkey::ChallengeStore;

/// Estado clonable que comparten todos los handlers.
#[derive(Clone)]
pub struct AppState {
    pub db: Arc<Mutex<Database>>,
    pub templates: Arc<Environment<'static>>,
    pub config: Arc<WebConfig>,
    /// Contexto WebAuthn; `None` si no hay WEBAUTHN_ORIGIN configurado.
    pub webauthn: Option<std::sync::Arc<webauthn_rs::prelude::Webauthn>>,
    /// Desafíos WebAuthn pendientes (en memoria, un solo uso).
    pub challenges: ChallengeStore,
    /// Instante de arranque (para la información del sistema).
    pub started_at: NaiveDateTime,
}

impl AppState {
    pub fn new(db: Database, config: WebConfig) -> Self {
        // Cadena HMAC de auditoría con la clave derivada del secreto (SEC-07).
        db.set_audit_key_from_secret(&config.secret_key);
        let mut templates = crate::templates::environment();
        // El SDK de OneSignal solo se incrusta si hay App ID configurado.
        templates.add_global(
            "app_version",
            minijinja::Value::from(env!("CARGO_PKG_VERSION")),
        );
        templates.add_global(
            "onesignal_app_id",
            match &config.onesignal_app_id {
                Some(app_id) => minijinja::Value::from(app_id.clone()),
                None => minijinja::Value::UNDEFINED,
            },
        );
        let webauthn = crate::passkey::build_webauthn(&config).map(std::sync::Arc::new);
        // Precalienta el hash señuelo al coste efectivo (máximo entre el
        // configurado y el detectado en `usuarios`): el login no debe hashear
        // dentro del lock de la BD ni filtrar por diferencia de coste (PAS-01).
        let dummy_cost = crate::password::effective_dummy_cost(db.connection(), config.bcrypt_cost);
        let _ = crate::password::dummy_hash(dummy_cost);
        if webauthn.is_none() {
            tracing::warn!(
                "WEBAUTHN_ORIGIN no configurado o inválido: acceso con huella deshabilitado"
            );
        }
        Self {
            db: Arc::new(Mutex::new(db)),
            templates: Arc::new(templates),
            config: Arc::new(config),
            webauthn,
            challenges: ChallengeStore::new(),
            started_at: Utc::now().naive_utc(),
        }
    }

    /// Instante actual en UTC (para sesiones y auditoría).
    pub fn now(&self) -> NaiveDateTime {
        Utc::now().naive_utc()
    }

    /// Fecha local actual (para reglas de negocio por día).
    pub fn today(&self) -> NaiveDate {
        Local::now().date_naive()
    }
}

/// Ejecuta una operación bloqueante de base de datos fuera del runtime async.
pub async fn with_db<T, F>(state: &AppState, operation: F) -> Result<T, WebError>
where
    T: Send + 'static,
    F: FnOnce(&Database) -> Result<T, WebError> + Send + 'static,
{
    let db = state.db.clone();
    tokio::task::spawn_blocking(move || {
        // Un pánico en otra petición no debe tumbar el servicio: se recupera
        // el guard envenenado (la conexión SQLite sigue siendo utilizable).
        let guard = db.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        operation(&guard)
    })
    .await
    .map_err(|_| WebError::Internal("la tarea de base de datos falló".into()))?
}
