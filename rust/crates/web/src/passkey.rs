//! Acceso con huella (WebAuthn/passkeys) y bloqueo de sesión por inactividad.
//!
//! - La huella, Face ID o el PIN los valida el autenticador del dispositivo;
//!   el servidor solo comprueba la firma con la clave pública registrada.
//! - El estado del desafío vive en memoria, de un solo uso y con TTL corto:
//!   un reinicio del servidor solo obliga a reintentar.
//! - La sesión se bloquea cuando pasan `PASSKEY_LOCK_MINUTES` sin peticiones;
//!   cada petición desbloqueada renueva la ventana, así no se pide la huella
//!   en cada clic.

use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use chrono::NaiveDateTime;
use url::Url;
use webauthn_rs::prelude::{PasskeyAuthentication, PasskeyRegistration, Webauthn, WebauthnBuilder};

use crate::config::{Environment, WebConfig};

/// Identificador opaco de cuenta. No autoriza acceso ni sustituye la firma.
pub fn hint_name(config: &WebConfig) -> &'static str {
    if config.cookie_secure {
        "__Host-passkey_hint"
    } else {
        "passkey_hint"
    }
}

pub fn set_hint(response: &mut axum::response::Response, config: &WebConfig, hint: &str) {
    let secure = if config.cookie_secure { "; Secure" } else { "" };
    let cookie = format!(
        "{}={hint}; Path=/; HttpOnly; SameSite=Lax; Max-Age=34560000{secure}",
        hint_name(config)
    );
    if let Ok(value) = cookie.parse() {
        response
            .headers_mut()
            .append(axum::http::header::SET_COOKIE, value);
    }
}

/// Validez de un desafío WebAuthn.
pub const CHALLENGE_MINUTES: i64 = 5;
/// Cookie que transporta el token del desafío pendiente.
pub const CHALLENGE_COOKIE: &str = "webauthn_challenge";
/// Endpoint lógico del rate limit de desbloqueo.
pub const UNLOCK_ENDPOINT: &str = "passkey_unlock";

/// Construye el contexto WebAuthn desde la configuración.
///
/// Devuelve `None` si no hay origen configurado: la función queda
/// deshabilitada de forma segura y la app sigue funcionando con contraseña.
pub fn build_webauthn(config: &WebConfig) -> Option<Webauthn> {
    let origin_text = config.webauthn_origin.as_deref()?;
    let origin = Url::parse(origin_text).ok()?;
    let rp_id = config
        .webauthn_rp_id
        .clone()
        .or_else(|| origin.host_str().map(str::to_string))?;
    if rp_id.is_empty() {
        return None;
    }
    let mut builder = WebauthnBuilder::new(&rp_id, &origin)
        .ok()?
        .rp_name("Sistema de Préstamos");
    if config.environment == Environment::Development {
        // En desarrollo el servidor puede atender en un puerto distinto al
        // del origen configurado.
        builder = builder.allow_any_port(true);
    }
    builder.build().ok()
}

/// Estado pendiente de un desafío (nunca sale del servidor en claro).
pub enum PendingState {
    Registration(PasskeyRegistration),
    Authentication(PasskeyAuthentication),
    Login(PasskeyAuthentication),
}

struct PendingChallenge {
    user_id: i64,
    expires_at: NaiveDateTime,
    state: PendingState,
}

/// Desafíos WebAuthn pendientes: en memoria, un solo uso y con expiración.
#[derive(Clone, Default)]
pub struct ChallengeStore {
    inner: Arc<Mutex<HashMap<String, PendingChallenge>>>,
}

impl ChallengeStore {
    pub fn new() -> Self {
        Self::default()
    }

    /// Guarda el estado y devuelve el token (va en cookie HttpOnly).
    pub fn insert(&self, user_id: i64, state: PendingState, now: NaiveDateTime) -> String {
        let token = crate::auth::generate_token();
        let mut map = self
            .inner
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        // Limpieza perezosa: el mapa es pequeño (desafíos de minutos).
        map.retain(|_, pending| pending.expires_at > now);
        map.insert(
            token.clone(),
            PendingChallenge {
                user_id,
                expires_at: now + chrono::Duration::minutes(CHALLENGE_MINUTES),
                state,
            },
        );
        token
    }

    /// Consume el desafío (un solo uso) si existe, es del usuario y no ha
    /// expirado.
    pub fn take(&self, token: &str, user_id: i64, now: NaiveDateTime) -> Option<PendingState> {
        let mut map = self
            .inner
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        // Un token ajeno o vencido no se consume: solo el dueño y en plazo.
        let pending = map.get(token)?;
        if pending.user_id != user_id || pending.expires_at <= now {
            return None;
        }
        map.remove(token).map(|pending| pending.state)
    }

    /// Descarta un desafío (p. ej. si la verificación falla).
    pub fn discard(&self, token: &str) {
        let mut map = self
            .inner
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        map.remove(token);
    }
}

/// Cabecera `Set-Cookie` del desafío pendiente.
pub fn challenge_cookie(config: &WebConfig, token: &str) -> String {
    let mut header = format!(
        "{CHALLENGE_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={}",
        CHALLENGE_MINUTES * 60
    );
    if config.cookie_secure {
        header.push_str("; Secure");
    }
    header
}

/// Cabecera que elimina el desafío pendiente.
pub fn clear_challenge_cookie(config: &WebConfig) -> String {
    let mut header = format!("{CHALLENGE_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0");
    if config.cookie_secure {
        header.push_str("; Secure");
    }
    header
}

/// Ruta local segura para redirigir tras el desbloqueo (evita Open Redirect).
pub fn safe_next(next: Option<&str>) -> String {
    match next {
        Some(value)
            if value.starts_with('/')
                && !value.starts_with("//")
                && !value.starts_with("/\\")
                && !value.contains("://") =>
        {
            value.to_string()
        }
        _ => "/".to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn now() -> NaiveDateTime {
        chrono::NaiveDate::from_ymd_opt(2026, 12, 11)
            .unwrap()
            .and_hms_opt(12, 0, 0)
            .unwrap()
    }

    #[test]
    fn challenge_is_single_use_and_user_bound() {
        let store = ChallengeStore::new();
        let state = PendingState::Registration(webauthn_registration_state());
        let token = store.insert(7, state, now());
        // Otro usuario no puede consumirlo.
        assert!(store.take(&token, 8, now()).is_none());
        // El dueño sí, una sola vez.
        assert!(store.take(&token, 7, now()).is_some());
        assert!(store.take(&token, 7, now()).is_none());
    }

    #[test]
    fn challenge_expires() {
        let store = ChallengeStore::new();
        let state = PendingState::Registration(webauthn_registration_state());
        let token = store.insert(7, state, now());
        let later = now() + chrono::Duration::minutes(CHALLENGE_MINUTES + 1);
        assert!(store.take(&token, 7, later).is_none());
    }

    fn webauthn_registration_state() -> PasskeyRegistration {
        let origin = Url::parse("https://prestamos.example.com").unwrap();
        let webauthn = WebauthnBuilder::new("prestamos.example.com", &origin)
            .unwrap()
            .build()
            .unwrap();
        let (_, state) = webauthn
            .start_passkey_registration(uuid::Uuid::new_v4(), "usuario", "Usuario", None)
            .unwrap();
        state
    }

    #[test]
    fn safe_next_only_accepts_local_paths() {
        assert_eq!(safe_next(Some("/prestamos?x=1")), "/prestamos?x=1");
        assert_eq!(safe_next(Some("https://evil.example")), "/");
        assert_eq!(safe_next(Some("//evil.example")), "/");
        assert_eq!(safe_next(Some("/\\evil")), "/");
        assert_eq!(safe_next(None), "/");
    }

    #[test]
    fn webauthn_builder_cookies_and_discard() {
        let mut cfg = WebConfig {
            environment: Environment::Development,
            bind_address: "127.0.0.1:0".into(),
            database_path: std::path::PathBuf::from(":memory:"),
            secret_key: "clave-de-pruebas-suficientemente-larga".into(),
            cookie_secure: false,
            session_idle_minutes: 60,
            session_absolute_hours: 12,
            remember_days: 30,
            login_max_attempts: 3,
            login_window_minutes: 15,
            max_failed_attempts: 2,
            lockout_minutes: 30,
            bcrypt_cost: 4,
            static_dir: std::path::PathBuf::from("static"),
            require_2fa: false,
            backup_dir: std::path::PathBuf::from("secure_backups"),
            backup_key: None,
            uploads_dir: std::path::PathBuf::from("comprobantes"),
            vision_api_key: None,
            vision_api_base: None,
            vision_model: "subq-savant-1.5".into(),
            expected_recipient: None,
            onesignal_app_id: None,
            onesignal_rest_api_key: None,
            webauthn_origin: None,
            webauthn_rp_id: None,
            passkey_lock_minutes: 15,
            trusted_proxies: Vec::new(),
        };
        assert!(build_webauthn(&cfg).is_none());

        cfg.webauthn_origin = Some("not a url".into());
        assert!(build_webauthn(&cfg).is_none());

        cfg.webauthn_origin = Some("https://prestamos.example.com".into());
        cfg.webauthn_rp_id = Some(String::new());
        assert!(build_webauthn(&cfg).is_none());

        cfg.webauthn_rp_id = None;
        cfg.environment = Environment::Development;
        assert!(build_webauthn(&cfg).is_some());

        cfg.environment = Environment::Production;
        cfg.cookie_secure = true;
        assert!(build_webauthn(&cfg).is_some());

        let c_sec = challenge_cookie(&cfg, "tok123");
        assert!(c_sec.contains("tok123") && c_sec.contains("; Secure"));
        let clr_sec = clear_challenge_cookie(&cfg);
        assert!(clr_sec.contains("Max-Age=0") && clr_sec.contains("; Secure"));

        cfg.cookie_secure = false;
        assert!(!challenge_cookie(&cfg, "tok123").contains("; Secure"));
        assert!(!clear_challenge_cookie(&cfg).contains("; Secure"));

        let store = ChallengeStore::new();
        let token = store.insert(
            1,
            PendingState::Registration(webauthn_registration_state()),
            now(),
        );
        store.discard(&token);
        assert!(store.take(&token, 1, now()).is_none());
    }
}
