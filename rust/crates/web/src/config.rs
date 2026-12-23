//! Configuración del servidor web, cargada del entorno con criterios
//! fail-closed (sin secretos por defecto).

use std::env;
use std::net::IpAddr;
use std::path::PathBuf;

use thiserror::Error;

#[derive(Debug, Error)]
pub enum ConfigError {
    #[error("SECRET_KEY es obligatoria y no puede tener menos de 32 caracteres")]
    MissingSecretKey,
    #[error("DATABASE_PATH no es válido")]
    InvalidDatabasePath,
    #[error("valor de configuración inválido: {0}")]
    InvalidValue(String),
}

/// Entorno de ejecución.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Environment {
    Development,
    Production,
}

/// Configuración del servidor.
#[derive(Debug, Clone)]
pub struct WebConfig {
    pub environment: Environment,
    pub bind_address: String,
    pub database_path: PathBuf,
    pub secret_key: String,
    pub cookie_secure: bool,
    /// Minutos de inactividad permitidos.
    pub session_idle_minutes: i64,
    /// Horas de vida absoluta de una sesión normal.
    pub session_absolute_hours: i64,
    /// Días de vida para sesiones "recordarme".
    pub remember_days: i64,
    pub login_max_attempts: i64,
    pub login_window_minutes: i64,
    pub max_failed_attempts: i64,
    pub lockout_minutes: i64,
    pub bcrypt_cost: u32,
    pub static_dir: PathBuf,
    /// Exige 2FA enrolado para navegar (SEC-11).
    pub require_2fa: bool,
    /// Directorio de backups cifrados (los mismos que el CLI).
    pub backup_dir: PathBuf,
    /// Clave Fernet de backup explícita (si falta se deriva como el CLI).
    pub backup_key: Option<String>,
    /// Directorio privado fuera del árbol público para comprobantes subidos.
    pub uploads_dir: PathBuf,
    /// API key de visión IA (`SUBQ_API_KEY`, `VISION_API_KEY` o `GEMINI_API_KEY`).
    pub vision_api_key: Option<String>,
    /// URL base OpenAI-compatible (ej. `https://api.subq.ai/v1`). `None` usa Gemini nativo.
    pub vision_api_base: Option<String>,
    /// Modelo de visión (`subq-savant-1.5` para SubQ/OpenAI o `gemini-2.5-flash` para Gemini).
    pub vision_model: String,
    /// Cuenta/nombre destinatario esperado para cruce de comprobantes (opcional).
    pub expected_recipient: Option<String>,
    /// App ID de OneSignal; si falta, el SDK web no se carga.
    pub onesignal_app_id: Option<String>,
    /// REST API key de OneSignal para avisar al admin ante solicitudes del portal.
    pub onesignal_rest_api_key: Option<String>,
    /// Origen público HTTPS para WebAuthn (p. ej. `https://prestamos.example.com`).
    /// Si falta, el acceso con huella queda deshabilitado (la app funciona igual).
    pub webauthn_origin: Option<String>,
    /// RP ID de WebAuthn; por defecto, el host del origen.
    pub webauthn_rp_id: Option<String>,
    /// Minutos de inactividad antes de volver a pedir la huella.
    pub passkey_lock_minutes: i64,
    /// IPs de proxies inversos de confianza (p. ej. `127.0.0.1,::1`).
    /// Vacío por defecto (fail-closed): solo se leen cabeceras `X-Forwarded-For`
    /// o `X-Real-IP` si la conexión TCP proviene de una IP de esta lista.
    pub trusted_proxies: Vec<IpAddr>,
}

fn env_int(key: &str, default: i64) -> Result<i64, ConfigError> {
    match env::var(key) {
        Ok(value) => value
            .split('#')
            .next()
            .unwrap_or_default()
            .trim()
            .parse()
            .map_err(|_| ConfigError::InvalidValue(format!("{key}={value}"))),
        Err(_) => Ok(default),
    }
}

fn env_bool(key: &str, default: bool) -> bool {
    match env::var(key) {
        Ok(value) => matches!(
            value.trim().to_lowercase().as_str(),
            "1" | "true" | "yes" | "on"
        ),
        Err(_) => default,
    }
}

fn parse_trusted_proxies(raw: &str) -> Result<Vec<IpAddr>, ConfigError> {
    let mut ips = Vec::new();
    let without_comment = raw.split('#').next().unwrap_or_default();
    for entry in without_comment.split(',') {
        let trimmed = entry.trim();
        if trimmed.is_empty() {
            continue;
        }
        let ip = trimmed
            .parse::<IpAddr>()
            .map_err(|_| ConfigError::InvalidValue(format!("TRUSTED_PROXIES={trimmed}")))?
            .to_canonical();
        if !ips.contains(&ip) {
            ips.push(ip);
        }
    }
    Ok(ips)
}

impl WebConfig {
    /// Carga la configuración del entorno.
    pub fn from_env() -> Result<Self, ConfigError> {
        // Fail-closed: sin APP_ENV se asume producción (exige SECRET_KEY y
        // cookies Secure). Para desarrollo, APP_ENV=development explícito.
        let environment = match env::var("APP_ENV")
            .or_else(|_| env::var("FLASK_ENV"))
            .unwrap_or_else(|_| "production".to_string())
            .to_lowercase()
            .as_str()
        {
            "development" | "dev" | "testing" | "test" => Environment::Development,
            _ => Environment::Production,
        };

        let secret_key = env::var("SECRET_KEY").map_err(|_| ConfigError::MissingSecretKey)?;
        if secret_key.trim().len() < 32 {
            return Err(ConfigError::MissingSecretKey);
        }

        let database_path = env::var("DATABASE_PATH")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from("database.sqlite"));
        if database_path.as_os_str().is_empty() {
            return Err(ConfigError::InvalidDatabasePath);
        }

        let cookie_secure = match env::var("SESSION_COOKIE_SECURE") {
            Ok(value) => matches!(
                value.trim().to_lowercase().as_str(),
                "1" | "true" | "yes" | "on"
            ),
            Err(_) => environment == Environment::Production,
        };
        if environment == Environment::Production
            && !cookie_secure
            && !env_bool("ALLOW_INSECURE_COOKIES", false)
        {
            return Err(ConfigError::InvalidValue(
                "en producción SESSION_COOKIE_SECURE debe ser true \
                 (o ALLOW_INSECURE_COOKIES=true explícito para LAN)"
                    .into(),
            ));
        }

        let uploads_dir = env::var("UPLOADS_DIR")
            .ok()
            .filter(|dir| !dir.trim().is_empty())
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                database_path
                    .parent()
                    .filter(|parent| !parent.as_os_str().is_empty())
                    .map(|parent| parent.join("comprobantes"))
                    .unwrap_or_else(|| PathBuf::from("comprobantes"))
            });
        let non_empty = |key: &str| {
            env::var(key)
                .ok()
                .map(|v| v.trim().to_string())
                .filter(|v| !v.is_empty())
        };
        let (vision_api_key, vision_api_base, default_vision_model) =
            if let Some(key) = non_empty("VISION_API_KEY").or_else(|| non_empty("SUBQ_API_KEY")) {
                let base = non_empty("VISION_API_BASE")
                    .unwrap_or_else(|| "https://api.subq.ai/v1".to_string());
                (Some(key), Some(base), "subq-savant-1.5")
            } else if let Some(key) = non_empty("GEMINI_API_KEY") {
                (Some(key), None, "gemini-2.5-flash")
            } else {
                (None, None, "subq-savant-1.5")
            };
        let vision_model =
            non_empty("VISION_MODEL").unwrap_or_else(|| default_vision_model.to_string());

        Ok(Self {
            environment,
            bind_address: env::var("BIND_ADDRESS").unwrap_or_else(|_| "127.0.0.1:8080".to_string()),
            database_path,
            secret_key,
            cookie_secure,
            session_idle_minutes: env_int("SESSION_IDLE_MINUTES", 10080)?,
            session_absolute_hours: env_int("SESSION_ABSOLUTE_HOURS", 168)?,
            remember_days: env_int("SESSION_REMEMBER_DAYS", 400)?,
            login_max_attempts: env_int("LOGIN_MAX_ATTEMPTS", 8)?,
            login_window_minutes: env_int("LOGIN_WINDOW_MINUTES", 15)?,
            max_failed_attempts: env_int("MAX_FAILED_ATTEMPTS", 5)?,
            lockout_minutes: env_int("LOCKOUT_MINUTES", 30)?,
            bcrypt_cost: env_int("BCRYPT_COST", 12)? as u32,
            require_2fa: env_bool(
                "REQUIRE_2FA",
                matches!(environment, Environment::Production),
            ),
            static_dir: env::var("STATIC_DIR")
                .map(PathBuf::from)
                .unwrap_or_else(|_| PathBuf::from("static")),
            backup_dir: env::var("BACKUP_DIR")
                .map(PathBuf::from)
                .unwrap_or_else(|_| PathBuf::from("secure_backups")),
            backup_key: env::var("BACKUP_KEY")
                .ok()
                .filter(|key| !key.trim().is_empty()),
            uploads_dir,
            vision_api_key,
            vision_api_base,
            vision_model,
            expected_recipient: env::var("EXPECTED_RECIPIENT")
                .ok()
                .filter(|val| !val.trim().is_empty()),
            onesignal_app_id: env::var("ONESIGNAL_APP_ID")
                .ok()
                .filter(|app_id| !app_id.trim().is_empty()),
            onesignal_rest_api_key: env::var("ONESIGNAL_REST_API_KEY")
                .ok()
                .filter(|key| !key.trim().is_empty()),
            webauthn_origin: env::var("WEBAUTHN_ORIGIN")
                .ok()
                .filter(|origin| !origin.trim().is_empty()),
            webauthn_rp_id: env::var("WEBAUTHN_RP_ID")
                .ok()
                .filter(|rp_id| !rp_id.trim().is_empty()),
            passkey_lock_minutes: env_int("PASSKEY_LOCK_MINUTES", 15)?,
            trusted_proxies: match env::var("TRUSTED_PROXIES") {
                Ok(raw) => parse_trusted_proxies(&raw)?,
                Err(_) => Vec::new(),
            },
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Mutex;

    /// Las variables de entorno son globales: las pruebas se serializan.
    static ENV_LOCK: Mutex<()> = Mutex::new(());

    const VARS: &[&str] = &[
        "APP_ENV",
        "FLASK_ENV",
        "SECRET_KEY",
        "DATABASE_PATH",
        "BIND_ADDRESS",
        "STATIC_DIR",
        "SESSION_COOKIE_SECURE",
        "ALLOW_INSECURE_COOKIES",
        "SESSION_IDLE_MINUTES",
        "SESSION_ABSOLUTE_HOURS",
        "SESSION_REMEMBER_DAYS",
        "LOGIN_MAX_ATTEMPTS",
        "LOGIN_WINDOW_MINUTES",
        "MAX_FAILED_ATTEMPTS",
        "LOCKOUT_MINUTES",
        "BCRYPT_COST",
        "BACKUP_DIR",
        "BACKUP_KEY",
        "UPLOADS_DIR",
        "SUBQ_API_KEY",
        "VISION_API_KEY",
        "VISION_API_BASE",
        "GEMINI_API_KEY",
        "VISION_MODEL",
        "EXPECTED_RECIPIENT",
        "ONESIGNAL_APP_ID",
        "ONESIGNAL_REST_API_KEY",
        "TRUSTED_PROXIES",
    ];

    fn with_env<T>(vars: &[(&str, Option<&str>)], operation: impl FnOnce() -> T) -> T {
        let _guard = ENV_LOCK.lock().unwrap();
        with_env_unlocked(vars, operation)
    }

    /// Igual que [`with_env`] pero sin tomar el lock: para anidar dentro de
    /// una prueba que ya lo retiene (el `Mutex` no es reentrante).
    fn with_env_unlocked<T>(vars: &[(&str, Option<&str>)], operation: impl FnOnce() -> T) -> T {
        let saved: Vec<(String, Option<String>)> = VARS
            .iter()
            .map(|key| ((*key).to_string(), env::var(key).ok()))
            .collect();
        for key in VARS {
            // SAFETY: acceso serializado por ENV_LOCK; ninguna otra prueba
            // muta el entorno a la vez.
            unsafe { env::remove_var(key) };
        }
        for (key, value) in vars {
            if let Some(value) = value {
                // SAFETY: ídem.
                unsafe { env::set_var(key, value) };
            }
        }
        let result = operation();
        for (key, value) in saved {
            // SAFETY: ídem.
            unsafe {
                match value {
                    Some(value) => env::set_var(key, value),
                    None => env::remove_var(key),
                }
            }
        }
        result
    }

    #[test]
    fn integer_parsing_is_lenient_with_comments() {
        // Se prueba la función pura sin depender del entorno global.
        let parse = |value: &str| -> i64 {
            value
                .split('#')
                .next()
                .unwrap_or_default()
                .trim()
                .parse()
                .unwrap()
        };
        assert_eq!(parse("30 # comentario"), 30);
        assert_eq!(parse(" 12 "), 12);
    }

    #[test]
    fn empty_database_path_and_blank_backup_key() {
        assert!(matches!(
            with_env(
                &[
                    ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
                    ("APP_ENV", Some("development")),
                    ("DATABASE_PATH", Some("")),
                ],
                WebConfig::from_env
            ),
            Err(ConfigError::InvalidDatabasePath)
        ));
        // BACKUP_KEY en blanco se trata como ausente.
        let config = with_env(
            &[
                ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
                ("APP_ENV", Some("development")),
                ("BACKUP_KEY", Some("   ")),
            ],
            WebConfig::from_env,
        )
        .unwrap();
        assert!(config.backup_key.is_none());
    }

    #[test]
    fn nested_env_capture_restores_previous_values() {
        // El helper guarda y restaura variables que ya existían (rama Some).
        // La llamada interna no vuelve a tomar el lock (no es reentrante).
        with_env(&[("APP_ENV", Some("development"))], || {
            // La llamada interna guarda APP_ENV como valor previo (`Some`) y
            // lo restaura al terminar.
            let config = with_env_unlocked(
                &[
                    ("APP_ENV", Some("development")),
                    ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
                ],
                WebConfig::from_env,
            )
            .unwrap();
            assert_eq!(config.environment, Environment::Development);
            assert_eq!(env::var("APP_ENV").as_deref(), Ok("development"));
        });
    }

    #[test]
    fn secret_key_is_mandatory_and_long_enough() {
        assert!(matches!(
            with_env(&[], WebConfig::from_env),
            Err(ConfigError::MissingSecretKey)
        ));
        assert!(matches!(
            with_env(&[("SECRET_KEY", Some("corta"))], WebConfig::from_env),
            Err(ConfigError::MissingSecretKey)
        ));
    }

    #[test]
    fn development_defaults_are_safe() {
        let config = with_env(
            &[
                ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
                ("APP_ENV", Some("development")),
            ],
            WebConfig::from_env,
        )
        .unwrap();
        assert_eq!(config.environment, Environment::Development);
        assert_eq!(config.bind_address, "127.0.0.1:8080");
        assert!(!config.cookie_secure);
        assert_eq!(config.session_idle_minutes, 10080);
        assert_eq!(config.session_absolute_hours, 168);
        assert_eq!(config.remember_days, 400);
        assert_eq!(config.login_max_attempts, 8);
        assert_eq!(config.max_failed_attempts, 5);
        assert_eq!(config.bcrypt_cost, 12);
    }

    #[test]
    fn missing_app_env_defaults_to_production() {
        // Fail-closed: sin APP_ENV se asume producción.
        let config = with_env(
            &[("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga"))],
            WebConfig::from_env,
        )
        .unwrap();
        assert_eq!(config.environment, Environment::Production);
        assert!(config.cookie_secure);
        assert!(config.require_2fa);
    }

    #[test]
    fn production_requires_secure_cookies_unless_explicitly_allowed() {
        // En producción, por defecto, las cookies son Secure.
        let base = [
            ("APP_ENV", Some("production")),
            ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
        ];
        assert!(with_env(&base, WebConfig::from_env).unwrap().cookie_secure);

        // Desactivarlas exige una decisión explícita.
        let mut insecure = base.to_vec();
        insecure.push(("SESSION_COOKIE_SECURE", Some("false")));
        assert!(matches!(
            with_env(&insecure, WebConfig::from_env),
            Err(ConfigError::InvalidValue(_))
        ));
        let mut allowed = insecure.clone();
        allowed.push(("ALLOW_INSECURE_COOKIES", Some("true")));
        assert!(
            !with_env(&allowed, WebConfig::from_env)
                .unwrap()
                .cookie_secure
        );
        let config = with_env(&base, WebConfig::from_env).unwrap();
        assert_eq!(config.environment, Environment::Production);
    }

    #[test]
    fn onesignal_app_id_is_optional_and_blank_means_disabled() {
        let base = [
            ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
            ("APP_ENV", Some("development")),
        ];
        let config = with_env(&base, WebConfig::from_env).unwrap();
        assert!(config.onesignal_app_id.is_none());

        let mut vars = base.to_vec();
        vars.push((
            "ONESIGNAL_APP_ID",
            Some("c605c47a-632e-4ebb-b280-c2cf2358eb8a"),
        ));
        let config = with_env(&vars, WebConfig::from_env).unwrap();
        assert_eq!(
            config.onesignal_app_id.as_deref(),
            Some("c605c47a-632e-4ebb-b280-c2cf2358eb8a")
        );

        let mut blank = base.to_vec();
        blank.push(("ONESIGNAL_APP_ID", Some("   ")));
        let config = with_env(&blank, WebConfig::from_env).unwrap();
        assert!(config.onesignal_app_id.is_none());
    }

    #[test]
    fn trusted_proxies_parsing_and_validation() {
        let base = [
            ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
            ("APP_ENV", Some("development")),
        ];
        // Sin configurar, queda vacío (fail-closed).
        assert!(
            with_env(&base, WebConfig::from_env)
                .unwrap()
                .trusted_proxies
                .is_empty()
        );

        let mut valid = base.to_vec();
        valid.push(("TRUSTED_PROXIES", Some("127.0.0.1, ::1, 127.0.0.1 # caddy")));
        let cfg = with_env(&valid, WebConfig::from_env).unwrap();
        assert_eq!(
            cfg.trusted_proxies,
            vec![
                "127.0.0.1".parse::<IpAddr>().unwrap(),
                "::1".parse::<IpAddr>().unwrap(),
            ]
        );

        let mut invalid = base.to_vec();
        invalid.push(("TRUSTED_PROXIES", Some("127.0.0.1, no-es-ip")));
        assert!(matches!(
            with_env(&invalid, WebConfig::from_env),
            Err(ConfigError::InvalidValue(_))
        ));
    }

    #[test]
    fn custom_values_and_invalid_ints() {
        let config = with_env(
            &[
                ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
                ("APP_ENV", Some("prod")),
                ("BIND_ADDRESS", Some("0.0.0.0:9000")),
                ("DATABASE_PATH", Some("/tmp/x.sqlite")),
                ("SESSION_COOKIE_SECURE", Some("yes")),
                ("SESSION_IDLE_MINUTES", Some("60 # una hora")),
                ("BCRYPT_COST", Some("4")),
            ],
            WebConfig::from_env,
        )
        .unwrap();
        assert_eq!(config.environment, Environment::Production);
        assert_eq!(config.bind_address, "0.0.0.0:9000");
        assert_eq!(config.database_path, PathBuf::from("/tmp/x.sqlite"));
        assert_eq!(config.session_idle_minutes, 60);
        assert_eq!(config.bcrypt_cost, 4);

        assert!(matches!(
            with_env(
                &[
                    ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
                    ("SESSION_IDLE_MINUTES", Some("no-numero")),
                ],
                WebConfig::from_env,
            ),
            Err(ConfigError::InvalidValue(_))
        ));
    }

    #[test]
    fn vision_provider_supports_subq_and_gemini_defaults() {
        let base = [
            ("SECRET_KEY", Some("clave-de-pruebas-suficientemente-larga")),
            ("APP_ENV", Some("development")),
        ];
        // SubQ por defecto apunta a api.subq.ai/v1 y subq-savant-1.5.
        let mut subq = base.to_vec();
        subq.push(("SUBQ_API_KEY", Some("sk-proj-test")));
        let cfg = with_env(&subq, WebConfig::from_env).unwrap();
        assert_eq!(cfg.vision_api_key.as_deref(), Some("sk-proj-test"));
        assert_eq!(
            cfg.vision_api_base.as_deref(),
            Some("https://api.subq.ai/v1")
        );
        assert_eq!(cfg.vision_model, "subq-savant-1.5");

        // Gemini como alternativa nativa (sin api_base OpenAI).
        let mut gem = base.to_vec();
        gem.push(("GEMINI_API_KEY", Some("AIza-test")));
        let cfg = with_env(&gem, WebConfig::from_env).unwrap();
        assert_eq!(cfg.vision_api_key.as_deref(), Some("AIza-test"));
        assert!(cfg.vision_api_base.is_none());
        assert_eq!(cfg.vision_model, "gemini-2.5-flash");
    }
}
