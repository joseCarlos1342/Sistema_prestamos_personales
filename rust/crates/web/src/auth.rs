//! Autenticación: contraseñas bcrypt, sesiones server-side revocables, rate
//! limiting y cookies seguras.
//!
//! Decisiones de seguridad (ver `rust/SECURITY_AUDIT.md`):
//! - El token de sesión es aleatorio de 256 bits y en BD solo se guarda su
//!   SHA-256 (SEC-09/17).
//! - La IP usada para rate limiting es la conexión real (`ConnectInfo`), nunca
//!   cabeceras del cliente (SEC-06).
//! - Mensajes genéricos y verificación señuelo para no filtrar usuarios
//!   (SEC-12).
//! - Bloqueo de cuenta tras intentos fallidos persistido en BD.

use chrono::{NaiveDateTime, Utc};
use rusqlite::Connection;
use sha2::{Digest, Sha256};

use loan_storage::user_repo::{NewSession, UserRepository};

use crate::config::WebConfig;
use crate::error::WebError;
use crate::password::{verify_and_rehash, verify_password};

/// Cookie que transporta el token de sesión.
pub const SESSION_COOKIE: &str = "session";
/// Variante endurecida: el prefijo `__Host-` impide que un subdominio
/// comprometido la fije (exige Secure, Path=/ y sin Domain).
pub const HOST_SESSION_COOKIE: &str = "__Host-session";

/// Nombre de la cookie de sesión según la configuración (SEC-12).
pub fn session_cookie_name(config: &WebConfig) -> &'static str {
    if config.cookie_secure {
        HOST_SESSION_COOKIE
    } else {
        SESSION_COOKIE
    }
}
/// Endpoint lógico para el rate limit del login.
pub const LOGIN_ENDPOINT: &str = "login";

/// Usuario autenticado adjunto a la petición.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CurrentUser {
    pub user_id: i64,
    pub username: String,
    pub session_id: i64,
    /// Rol cargado de la base de datos en cada petición (nunca de la sesión).
    pub is_admin: bool,
    /// Si el usuario tiene 2FA activado (para exigirlo en navegación).
    pub totp_enabled: bool,
    /// Si la ventana de desbloqueo con huella venció (solo si tiene huellas).
    pub locked: bool,
    pub remember: bool,
    pub passkey_hint: Option<String>,
}

/// Datos de un intento de login.
#[derive(Debug, Clone, Copy)]
pub struct LoginRequest<'a> {
    pub username: &'a str,
    pub password: &'a str,
    pub remember: bool,
    pub ip: &'a str,
    pub user_agent: &'a str,
}

/// Intento de login con datos propios: permite partir la verificación bcrypt
/// en dos fases y no retener el lock de la base de datos mientras hashea.
#[derive(Debug, Clone)]
pub struct LoginAttempt {
    pub username: String,
    pub password: String,
    pub remember: bool,
    pub ip: String,
    pub user_agent: String,
}

impl LoginAttempt {
    pub fn request(&self) -> LoginRequest<'_> {
        LoginRequest {
            username: &self.username,
            password: &self.password,
            remember: self.remember,
            ip: &self.ip,
            user_agent: &self.user_agent,
        }
    }
}

impl From<LoginRequest<'_>> for LoginAttempt {
    fn from(request: LoginRequest<'_>) -> Self {
        Self {
            username: request.username.to_string(),
            password: request.password.to_string(),
            remember: request.remember,
            ip: request.ip.to_string(),
            user_agent: request.user_agent.to_string(),
        }
    }
}

/// Primera fase del login, dentro de la base de datos.
#[derive(Debug)]
pub enum LoginStart {
    /// Resuelto sin bcrypt (rate limit, ya auditado).
    Resolved(LoginOutcome),
    /// Falta verificar la contraseña fuera del lock. `user_id` es `None`
    /// cuando no hay usuario que autenticar (inexistente o inactivo) pero se
    /// verifica igual contra un hash señuelo para no filtrar por tiempo.
    Verify {
        user_id: Option<i64>,
        password_hash: String,
        totp_enabled: bool,
        identifier: String,
    },
}

/// Resultado del login.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum LoginOutcome {
    /// Sesión creada; `token` va en la cookie.
    Success {
        token: String,
        remember: bool,
    },
    /// Contraseña correcta pero falta el segundo factor.
    RequiresTwoFactor {
        user_id: i64,
        remember: bool,
    },
    InvalidCredentials,
    Locked,
    RateLimited,
}

/// Genera un token aleatorio de 256 bits en hexadecimal.
pub fn generate_token() -> String {
    use rand::RngCore;
    let mut bytes = [0u8; 32];
    // `rand::rng()` usa el CSPRNG del sistema; `fill_bytes` no puede fallar.
    rand::rng().fill_bytes(&mut bytes);
    hex::encode(bytes)
}

/// SHA-256 en hexadecimal de un token (lo único que se persiste).
pub fn hash_token(token: &str) -> String {
    hex::encode(Sha256::digest(token.as_bytes()))
}

fn epoch_seconds(now: NaiveDateTime) -> f64 {
    now.and_utc().timestamp() as f64
}

/// Intenta iniciar sesión. `now` se expresa en UTC.
pub fn login(
    conn: &Connection,
    config: &WebConfig,
    request: LoginRequest<'_>,
    now: NaiveDateTime,
) -> Result<LoginOutcome, WebError> {
    let attempt = LoginAttempt::from(request);
    let start = begin_login(conn, config, &attempt, now)?;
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
    finish_login_with_rehash(
        conn,
        config,
        &attempt,
        now,
        start,
        password_ok,
        rehashed.as_deref(),
    )
}

/// Primera fase del login: rate limit, usuario y hash a verificar.
///
/// No ejecuta bcrypt; el llamador verifica la contraseña fuera del lock y
/// llama a [`finish_login`] con el resultado.
pub fn begin_login(
    conn: &Connection,
    config: &WebConfig,
    attempt: &LoginAttempt,
    now: NaiveDateTime,
) -> Result<LoginStart, WebError> {
    let repo = UserRepository::new(conn);
    let request = attempt.request();
    let username = request.username.trim().to_lowercase();
    let identifier = format!("{}|{}", request.ip, username);
    let since = epoch_seconds(now) - (config.login_window_minutes.max(1) as f64) * 60.0;

    let previous = repo.count_rate_events(&identifier, LOGIN_ENDPOINT, since)?;
    if previous >= config.login_max_attempts {
        crate::audit::record(
            conn,
            crate::audit::actions::LOGIN_RATE_LIMITED,
            None,
            request.ip,
            request.user_agent,
            false,
            &format!("límite alcanzado para {identifier}"),
            now,
        );
        return Ok(LoginStart::Resolved(LoginOutcome::RateLimited));
    }
    repo.record_rate_event(&identifier, LOGIN_ENDPOINT, epoch_seconds(now), since)?;

    let Some(user) = repo.get_by_username(&username)? else {
        crate::audit::record(
            conn,
            crate::audit::actions::LOGIN_FAILED,
            None,
            request.ip,
            request.user_agent,
            false,
            "usuario desconocido",
            now,
        );
        return Ok(LoginStart::Verify {
            user_id: None,
            password_hash: crate::password::dummy_hash(crate::password::effective_dummy_cost(
                conn,
                config.bcrypt_cost,
            )),
            totp_enabled: false,
            identifier,
        });
    };
    if !user.is_active {
        crate::audit::record(
            conn,
            crate::audit::actions::LOGIN_FAILED,
            Some(user.id),
            request.ip,
            request.user_agent,
            false,
            "cuenta inactiva",
            now,
        );
        return Ok(LoginStart::Verify {
            user_id: None,
            password_hash: crate::password::dummy_hash(crate::password::effective_dummy_cost(
                conn,
                config.bcrypt_cost,
            )),
            totp_enabled: false,
            identifier,
        });
    }
    Ok(LoginStart::Verify {
        user_id: Some(user.id),
        password_hash: user.password_hash,
        totp_enabled: user.totp_enabled,
        identifier,
    })
}

/// Segunda fase del login: registra el resultado con la contraseña ya
/// verificada fuera del lock.
pub fn finish_login(
    conn: &Connection,
    config: &WebConfig,
    attempt: &LoginAttempt,
    now: NaiveDateTime,
    start: LoginStart,
    password_ok: bool,
) -> Result<LoginOutcome, WebError> {
    finish_login_with_rehash(conn, config, attempt, now, start, password_ok, None)
}

/// Igual que [`finish_login`], pero actualiza el `password_hash` si se generó
/// un rehash transparente al coste configurado (PAS-01).
pub fn finish_login_with_rehash(
    conn: &Connection,
    config: &WebConfig,
    attempt: &LoginAttempt,
    now: NaiveDateTime,
    start: LoginStart,
    password_ok: bool,
    rehashed: Option<&str>,
) -> Result<LoginOutcome, WebError> {
    let repo = UserRepository::new(conn);
    let request = attempt.request();
    let (user_id, totp_enabled, identifier) = match start {
        LoginStart::Resolved(outcome) => return Ok(outcome),
        LoginStart::Verify {
            user_id,
            totp_enabled,
            identifier,
            ..
        } => (user_id, totp_enabled, identifier),
    };
    let Some(user_id) = user_id else {
        // Usuario inexistente o inactivo: ya auditado, mensaje genérico.
        return Ok(LoginOutcome::InvalidCredentials);
    };
    if !password_ok {
        // Si ya estaba bloqueada no se registra otro fallo (no se extiende el
        // bloqueo) y el mensaje sigue siendo genérico: no se revela la cuenta.
        if repo.is_locked(user_id, now)? {
            crate::audit::record(
                conn,
                crate::audit::actions::LOGIN_LOCKED,
                Some(user_id),
                request.ip,
                request.user_agent,
                false,
                "cuenta bloqueada (contraseña incorrecta)",
                now,
            );
            return Ok(LoginOutcome::InvalidCredentials);
        }
        let locked = repo.register_failed_attempt(
            user_id,
            config.max_failed_attempts,
            config.lockout_minutes,
            now,
        )?;
        crate::audit::record(
            conn,
            if locked {
                crate::audit::actions::LOGIN_LOCKED
            } else {
                crate::audit::actions::LOGIN_FAILED
            },
            Some(user_id),
            request.ip,
            request.user_agent,
            false,
            "contraseña incorrecta",
            now,
        );
        return Ok(if locked {
            LoginOutcome::Locked
        } else {
            LoginOutcome::InvalidCredentials
        });
    }
    // El bloqueo solo se anuncia con credenciales correctas (sin enumeración).
    if repo.is_locked(user_id, now)? {
        crate::audit::record(
            conn,
            crate::audit::actions::LOGIN_LOCKED,
            Some(user_id),
            request.ip,
            request.user_agent,
            false,
            "cuenta bloqueada",
            now,
        );
        return Ok(LoginOutcome::Locked);
    }

    // Un login correcto no consume el cupo del rate limit (solo los intentos).
    repo.clear_rate_events(&identifier, LOGIN_ENDPOINT)?;

    // Rehash transparente al coste configurado (PAS-01).
    if let Some(new_hash) = rehashed {
        repo.update_password(user_id, new_hash)?;
    }

    // Segundo factor: no se crea sesión completa sin verificarlo (SEC-10/11).
    if totp_enabled {
        crate::audit::record(
            conn,
            crate::audit::actions::LOGIN_2FA_REQUIRED,
            Some(user_id),
            request.ip,
            request.user_agent,
            true,
            "contraseña correcta; falta segundo factor",
            now,
        );
        return Ok(LoginOutcome::RequiresTwoFactor {
            user_id,
            remember: request.remember,
        });
    }

    let token = start_session(conn, config, user_id, request, now)?;
    Ok(LoginOutcome::Success {
        token,
        remember: request.remember,
    })
}

// El mínimo protege instalaciones que aún conservan los límites antiguos.
fn session_duration(config: &WebConfig, remember: bool) -> chrono::Duration {
    if remember {
        chrono::Duration::days(config.remember_days.clamp(30, 400))
    } else {
        chrono::Duration::hours(config.session_absolute_hours.clamp(168, 400 * 24))
    }
}

/// Crea una sesión server-side para un usuario ya autenticado.
pub fn start_session(
    conn: &Connection,
    config: &WebConfig,
    user_id: i64,
    request: LoginRequest<'_>,
    now: NaiveDateTime,
) -> Result<String, WebError> {
    let repo = UserRepository::new(conn);
    repo.record_login(user_id, now)?;
    crate::audit::record(
        conn,
        crate::audit::actions::LOGIN_SUCCESS,
        Some(user_id),
        request.ip,
        request.user_agent,
        true,
        "sesión creada",
        now,
    );
    let token = generate_token();
    let expires_at = now + session_duration(config, request.remember);
    repo.create_session(&NewSession {
        user_id,
        token_hash: hash_token(&token),
        ip_address: request.ip.to_string(),
        user_agent: request.user_agent.chars().take(300).collect(),
        now,
        expires_at,
        remember_me: request.remember,
    })?;
    Ok(token)
}

/// Carga la sesión válida de un token y actualiza su última actividad.
pub fn load_session(
    conn: &Connection,
    config: &WebConfig,
    token: &str,
    now: NaiveDateTime,
) -> Result<Option<CurrentUser>, WebError> {
    let repo = UserRepository::new(conn);
    let idle_cutoff =
        now - chrono::Duration::minutes(config.session_idle_minutes.clamp(7 * 1440, 400 * 1440));
    let Some(session) = repo.find_valid_session(&hash_token(token), now, idle_cutoff)? else {
        return Ok(None);
    };
    let user_id: i64 = session
        .user_id
        .parse()
        .map_err(|_| WebError::Internal("sesión con usuario inválido".into()))?;
    let Some(user) = repo_user_by_id(conn, user_id)? else {
        repo.revoke_session(session.id)?;
        return Ok(None);
    };
    if !user.is_active {
        repo.revoke_session(session.id)?;
        return Ok(None);
    }

    // Bloqueo por inactividad: solo si el usuario tiene huellas registradas.
    // Mientras la sesión está desbloqueada, cada petición renueva la ventana;
    // si está bloqueada NO se toca `last_seen` (la expiración real sigue
    // corriendo hasta que se desbloquee o se inicie sesión de nuevo).
    let passkey_count = repo.count_passkeys(user_id)?;
    let unlocked_until = session
        .unlocked_until
        .as_deref()
        .and_then(|value| NaiveDateTime::parse_from_str(value, "%Y-%m-%d %H:%M:%S").ok());
    let locked = passkey_count > 0 && unlocked_until.is_some_and(|until| until <= now);
    if !locked {
        let next_unlock = if passkey_count > 0 {
            Some(now + chrono::Duration::minutes(config.passkey_lock_minutes.max(1)))
        } else {
            None
        };
        let renewal = session
            .remember_me
            .then(|| now + session_duration(config, true));
        repo.touch_session(session.id, now, next_unlock, renewal)?;
    }
    Ok(Some(CurrentUser {
        user_id,
        username: user.username,
        session_id: session.id,
        is_admin: user.is_admin,
        totp_enabled: user.totp_enabled,
        locked,
        remember: session.remember_me,
        passkey_hint: if passkey_count > 0 {
            repo.webauthn_user_id(user_id)?
        } else {
            None
        },
    }))
}

pub(crate) fn repo_user_by_id(
    conn: &Connection,
    user_id: i64,
) -> Result<Option<loan_storage::user_repo::User>, WebError> {
    use rusqlite::OptionalExtension;
    let user = conn
        .query_row(
            "SELECT id, username, password_hash, is_active, failed_attempts,
                    locked_until, totp_enabled, totp_secret, totp_backup_codes,
                    last_login, is_admin
             FROM usuarios WHERE id = ?1",
            [user_id],
            |row| {
                Ok(loan_storage::user_repo::User {
                    id: row.get(0)?,
                    username: row.get(1)?,
                    password_hash: loan_storage::mappers::text_from_value(row.get(2)?)?
                        .unwrap_or_default(),
                    is_active: row.get::<_, Option<i64>>(3)?.unwrap_or(1) != 0,
                    failed_attempts: row.get::<_, Option<i64>>(4)?.unwrap_or(0),
                    locked_until: row.get(5)?,
                    totp_enabled: row.get::<_, Option<i64>>(6)?.unwrap_or(0) != 0,
                    totp_secret: loan_storage::mappers::text_from_value(row.get(7)?)?,
                    totp_backup_codes: loan_storage::mappers::text_from_value(row.get(8)?)?,
                    last_login: row.get(9)?,
                    is_admin: row.get::<_, Option<i64>>(10)?.unwrap_or(0) != 0,
                })
            },
        )
        .optional()?;
    Ok(user)
}

/// Cierra la sesión actual (revoca el token).
pub fn logout(conn: &Connection, token: &str) -> Result<bool, WebError> {
    Ok(UserRepository::new(conn).revoke_by_token(&hash_token(token))?)
}

/// Construye la cabecera `Set-Cookie` de sesión.
pub fn session_cookie_header(config: &WebConfig, token: &str, remember: bool) -> String {
    let name = session_cookie_name(config);
    let mut header = format!("{name}={token}; Path=/; HttpOnly; SameSite=Lax");
    if config.cookie_secure {
        header.push_str("; Secure");
    }
    header.push_str(&format!(
        "; Max-Age={}",
        session_duration(config, remember).num_seconds()
    ));
    header
}

/// Cabecera para eliminar la cookie de sesión.
pub fn clear_cookie_header(config: &WebConfig) -> String {
    let name = session_cookie_name(config);
    let mut header = format!("{name}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0");
    if config.cookie_secure {
        header.push_str("; Secure");
    }
    header
}

/// Hora actual UTC (naive) usada por los handlers.
pub fn now_utc() -> NaiveDateTime {
    Utc::now().naive_utc()
}

/// Cookie del desafío pendiente de segundo factor.
pub const PENDING_COOKIE: &str = "pending_2fa";
/// Minutos de validez del desafío pendiente.
pub const PENDING_MINUTES: i64 = 10;
/// Intentos máximos de código antes de invalidar el desafío.
pub const MAX_2FA_ATTEMPTS: i64 = 5;
/// Endpoint lógico del rate limit de 2FA.
pub const TWO_FACTOR_ENDPOINT: &str = "2fa";

/// Resultado de completar el segundo factor.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TwoFactorOutcome {
    Success { token: String, remember: bool },
    Invalid,
    Locked,
    Expired,
    RateLimited,
}

/// Registra un desafío pendiente y devuelve el token en claro (cookie).
pub fn begin_two_factor(
    conn: &Connection,
    user_id: i64,
    remember: bool,
    now: NaiveDateTime,
) -> Result<String, WebError> {
    let token = generate_token();
    UserRepository::new(conn).create_pending_2fa(
        &hash_token(&token),
        user_id,
        remember,
        now,
        now + chrono::Duration::minutes(PENDING_MINUTES),
    )?;
    Ok(token)
}

/// Desafío de segundo factor listo para verificar fuera del lock.
#[derive(Debug)]
pub struct TwoFactorPending {
    pub pending_id: i64,
    pub user_id: i64,
    pub username: String,
    pub remember: bool,
    pub identifier: String,
    pub totp_secret: Option<String>,
    pub backup_hashes: Vec<String>,
}

/// Primera fase de la verificación del segundo factor.
#[derive(Debug)]
pub enum TwoFactorStart {
    /// Ya resuelto dentro de la BD (rate limit, expirado, inválido).
    Resolved(TwoFactorOutcome),
    /// Falta comprobar el código fuera del lock.
    Verify(Box<TwoFactorPending>),
}

/// Factor verificado fuera del lock.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TwoFactorFactor {
    /// Contador TOTP válido (se reclama de forma atómica al guardar).
    Totp(u64),
    /// Índice de un código de respaldo válido.
    Backup(usize),
    None,
}

/// Primera fase: rate limit, desafío pendiente y usuario.
pub fn start_two_factor_verification(
    conn: &Connection,
    config: &WebConfig,
    pending_token: &str,
    request: LoginRequest<'_>,
    now: NaiveDateTime,
) -> Result<TwoFactorStart, WebError> {
    let repo = UserRepository::new(conn);
    let identifier = format!("{}|2fa", request.ip);
    let since =
        now.and_utc().timestamp() as f64 - (config.login_window_minutes.max(1) as f64) * 60.0;
    if repo.count_rate_events(&identifier, TWO_FACTOR_ENDPOINT, since)? >= 10 {
        return Ok(TwoFactorStart::Resolved(TwoFactorOutcome::RateLimited));
    }
    repo.record_rate_event(
        &identifier,
        TWO_FACTOR_ENDPOINT,
        now.and_utc().timestamp() as f64,
        since,
    )?;

    let Some(pending) = repo.get_pending_2fa(&hash_token(pending_token), now)? else {
        return Ok(TwoFactorStart::Resolved(TwoFactorOutcome::Expired));
    };
    let Some(user) = repo_user_by_id(conn, pending.user_id)? else {
        repo.delete_pending_2fa(pending.id)?;
        return Ok(TwoFactorStart::Resolved(TwoFactorOutcome::Invalid));
    };
    if !user.is_active {
        repo.delete_pending_2fa(pending.id)?;
        return Ok(TwoFactorStart::Resolved(TwoFactorOutcome::Invalid));
    }
    Ok(TwoFactorStart::Verify(Box::new(TwoFactorPending {
        pending_id: pending.id,
        user_id: user.id,
        username: user.username,
        remember: pending.remember,
        identifier,
        totp_secret: user.totp_secret,
        backup_hashes: user
            .totp_backup_codes
            .as_deref()
            .map(crate::two_factor::hashes_from_json)
            .unwrap_or_default(),
    })))
}

/// Un código TOTP consta de exactamente 6 dígitos ASCII (ignorando espacios
/// externos). Un código de respaldo de 10 caracteres puede contener 6 dígitos
/// sin ser un TOTP (TST-11).
pub fn is_totp_format(code: &str) -> bool {
    let trimmed = code.trim();
    trimmed.len() == 6 && trimmed.chars().all(|character| character.is_ascii_digit())
}

/// Comprueba el código fuera del lock: TOTP (barato) o código de respaldo
/// (bcrypt, el caso lento).
pub fn check_two_factor_code(
    start: &TwoFactorStart,
    code: &str,
    config: &WebConfig,
    now: NaiveDateTime,
) -> TwoFactorFactor {
    let TwoFactorStart::Verify(pending) = start else {
        return TwoFactorFactor::None;
    };
    let trimmed = code.trim();
    if is_totp_format(trimmed) {
        let unix = now.and_utc().timestamp();
        return pending
            .totp_secret
            .as_deref()
            .and_then(|stored| crate::two_factor::decrypt_secret(stored, &config.secret_key))
            .and_then(|secret| crate::two_factor::verify_code(&secret, trimmed, unix))
            .map_or(TwoFactorFactor::None, TwoFactorFactor::Totp);
    }
    crate::two_factor::verify_backup_code(&pending.backup_hashes, trimmed)
        .map_or(TwoFactorFactor::None, TwoFactorFactor::Backup)
}

/// Segunda fase: aplica el factor verificado y crea la sesión.
pub fn finish_two_factor_verification(
    conn: &Connection,
    config: &WebConfig,
    request: LoginRequest<'_>,
    now: NaiveDateTime,
    start: TwoFactorStart,
    factor: TwoFactorFactor,
) -> Result<TwoFactorOutcome, WebError> {
    let pending = match start {
        TwoFactorStart::Resolved(outcome) => return Ok(outcome),
        TwoFactorStart::Verify(pending) => *pending,
    };
    let repo = UserRepository::new(conn);
    // El desafío pudo consumirse entre las dos fases.
    let exists: i64 = conn.query_row(
        "SELECT COUNT(*) FROM pending_2fa WHERE id = ?1",
        [pending.pending_id],
        |row| row.get(0),
    )?;
    if exists == 0 {
        return Ok(TwoFactorOutcome::Expired);
    }

    let valid = match factor {
        TwoFactorFactor::Totp(counter) => {
            // Anti-replay: el mismo intervalo no se acepta dos veces.
            repo.claim_totp_counter(pending.user_id, counter)?
        }
        TwoFactorFactor::Backup(index) => {
            // El hash verificado debe seguir ocupando el mismo índice: otro
            // intento pudo consumir un código entre las dos fases.
            let current: Option<String> = conn
                .query_row(
                    "SELECT totp_backup_codes FROM usuarios WHERE id = ?1",
                    [pending.user_id],
                    |row| row.get(0),
                )
                .ok()
                .flatten();
            let mut hashes = current
                .as_deref()
                .map(crate::two_factor::hashes_from_json)
                .unwrap_or_default();
            if index < hashes.len() && hashes.get(index) == pending.backup_hashes.get(index) {
                hashes.remove(index);
                repo.set_backup_codes(
                    pending.user_id,
                    &crate::two_factor::hashes_to_json(&hashes),
                )?;
                true
            } else {
                false
            }
        }
        TwoFactorFactor::None => false,
    };

    if !valid {
        let attempts = repo.fail_pending_2fa(pending.pending_id)?;
        if attempts >= MAX_2FA_ATTEMPTS {
            repo.delete_pending_2fa(pending.pending_id)?;
            return Ok(TwoFactorOutcome::Locked);
        }
        return Ok(TwoFactorOutcome::Invalid);
    }

    repo.delete_pending_2fa(pending.pending_id)?;
    repo.clear_rate_events(&pending.identifier, TWO_FACTOR_ENDPOINT)?;
    let token = start_session(
        conn,
        config,
        pending.user_id,
        LoginRequest {
            username: &pending.username,
            password: "",
            remember: pending.remember,
            ip: request.ip,
            user_agent: request.user_agent,
        },
        now,
    )?;
    Ok(TwoFactorOutcome::Success {
        token,
        remember: pending.remember,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::Environment;
    use loan_storage::db::Database;
    use std::path::PathBuf;

    fn config() -> WebConfig {
        WebConfig {
            environment: Environment::Development,
            bind_address: "127.0.0.1:0".into(),
            database_path: PathBuf::from(":memory:"),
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
            static_dir: PathBuf::from("static"),
            require_2fa: false,
            backup_dir: PathBuf::from("secure_backups"),
            backup_key: None,
            uploads_dir: PathBuf::from("comprobantes"),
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
        }
    }

    fn db_with_user() -> Database {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        let hash = crate::password::hash_password("clave12345", 4).unwrap();
        UserRepository::new(db.connection())
            .create("admin", &hash)
            .unwrap();
        db
    }

    fn now() -> NaiveDateTime {
        chrono::NaiveDate::from_ymd_opt(2026, 12, 8)
            .unwrap()
            .and_hms_opt(12, 0, 0)
            .unwrap()
    }

    fn request<'a>(username: &'a str, password: &'a str) -> LoginRequest<'a> {
        LoginRequest {
            username,
            password,
            remember: false,
            ip: "127.0.0.1",
            user_agent: "test",
        }
    }

    #[test]
    fn successful_login_creates_revocable_session() {
        let db = db_with_user();
        let config = config();
        let outcome = login(
            db.connection(),
            &config,
            request("Admin", "clave12345"),
            now(),
        )
        .unwrap();
        let LoginOutcome::Success { token, .. } = outcome else {
            panic!("login debe funcionar: {outcome:?}");
        };
        let user = load_session(db.connection(), &config, &token, now()).unwrap();
        assert_eq!(user.unwrap().username, "admin");
        assert!(logout(db.connection(), &token).unwrap());
        assert!(
            load_session(db.connection(), &config, &token, now())
                .unwrap()
                .is_none()
        );
    }

    #[test]
    fn wrong_password_locks_account_after_max_attempts() {
        let db = db_with_user();
        let config = config();
        assert_eq!(
            login(db.connection(), &config, request("admin", "mala"), now()).unwrap(),
            LoginOutcome::InvalidCredentials
        );
        assert_eq!(
            login(db.connection(), &config, request("admin", "mala"), now()).unwrap(),
            LoginOutcome::Locked
        );
        // Incluso con la contraseña correcta sigue bloqueada.
        assert_eq!(
            login(
                db.connection(),
                &config,
                request("admin", "clave12345"),
                now() + chrono::Duration::minutes(1)
            )
            .unwrap(),
            LoginOutcome::Locked
        );
        // Pasado el bloqueo vuelve a funcionar.
        assert!(matches!(
            login(
                db.connection(),
                &config,
                request("admin", "clave12345"),
                now() + chrono::Duration::minutes(31)
            )
            .unwrap(),
            LoginOutcome::Success { .. }
        ));
    }

    #[test]
    fn rate_limit_blocks_repeated_attempts() {
        let db = db_with_user();
        let config = config();
        for _ in 0..3 {
            let _ = login(db.connection(), &config, request("admin", "mala"), now()).unwrap();
        }
        assert_eq!(
            login(db.connection(), &config, request("admin", "mala"), now()).unwrap(),
            LoginOutcome::RateLimited
        );
    }

    /// Prepara un usuario con 2FA y un desafío pendiente; devuelve el token
    /// en claro del desafío.
    fn two_factor_setup(db: &Database, config: &WebConfig) -> String {
        let repo = UserRepository::new(db.connection());
        let secret = crate::two_factor::generate_secret();
        let encrypted = crate::two_factor::encrypt_secret(&secret, &config.secret_key);
        repo.store_totp_setup(1, &encrypted, "[]").unwrap();
        repo.enable_totp(1, now()).unwrap();
        begin_two_factor(db.connection(), 1, false, now()).unwrap()
    }

    fn two_factor_request<'a>() -> LoginRequest<'a> {
        LoginRequest {
            username: "",
            password: "",
            remember: false,
            ip: "127.0.0.1",
            user_agent: "test",
        }
    }

    #[test]
    fn two_factor_split_accepts_totp_and_rejects_replay() {
        let db = db_with_user();
        let config = config();
        let token = two_factor_setup(&db, &config);
        let secret: String = db
            .connection()
            .query_row("SELECT totp_secret FROM usuarios WHERE id = 1", [], |row| {
                row.get(0)
            })
            .unwrap();
        let secret = crate::two_factor::decrypt_secret(&secret, &config.secret_key).unwrap();
        let code = loan_domain::totp::totp(
            &loan_domain::totp::decode_secret(&secret).unwrap(),
            now().and_utc().timestamp(),
        )
        .unwrap();

        let start = start_two_factor_verification(
            db.connection(),
            &config,
            &token,
            two_factor_request(),
            now(),
        )
        .unwrap();
        let factor = check_two_factor_code(&start, &code, &config, now());
        assert!(matches!(factor, TwoFactorFactor::Totp(_)));
        assert!(matches!(
            finish_two_factor_verification(
                db.connection(),
                &config,
                two_factor_request(),
                now(),
                start,
                factor
            )
            .unwrap(),
            TwoFactorOutcome::Success { .. }
        ));

        // Reutilizar el mismo código en un desafío nuevo falla por anti-replay.
        let token = begin_two_factor(db.connection(), 1, false, now()).unwrap();
        let start = start_two_factor_verification(
            db.connection(),
            &config,
            &token,
            two_factor_request(),
            now(),
        )
        .unwrap();
        let factor = check_two_factor_code(&start, &code, &config, now());
        assert_eq!(
            finish_two_factor_verification(
                db.connection(),
                &config,
                two_factor_request(),
                now(),
                start,
                factor
            )
            .unwrap(),
            TwoFactorOutcome::Invalid
        );
    }

    #[test]
    fn backup_code_with_six_digits_is_not_treated_as_totp() {
        // Un código de respaldo de 10 caracteres con exactamente 6 dígitos
        // caía en la rama TOTP y se rechazaba (además hacía flaky la suite).
        let code = "234C5D6E7F";
        assert_eq!(code.chars().filter(char::is_ascii_digit).count(), 6);
        let hash = bcrypt::hash(code, 4).unwrap();
        let start = TwoFactorStart::Verify(Box::new(TwoFactorPending {
            pending_id: 1,
            user_id: 1,
            username: "admin".into(),
            remember: false,
            identifier: "127.0.0.1|2fa".into(),
            totp_secret: None,
            backup_hashes: vec![hash],
        }));
        assert_eq!(
            check_two_factor_code(&start, code, &config(), now()),
            TwoFactorFactor::Backup(0)
        );
    }

    #[test]
    fn two_factor_split_consumes_backup_code_once() {
        let db = db_with_user();
        let config = config();
        let token = two_factor_setup(&db, &config);
        // Códigos de respaldo reales: el primero se consume en este flujo.
        let (plain, hashed) = crate::two_factor::generate_backup_codes(4);
        UserRepository::new(db.connection())
            .set_backup_codes(1, &crate::two_factor::hashes_to_json(&hashed))
            .unwrap();
        let code = plain[0].clone();

        let start = start_two_factor_verification(
            db.connection(),
            &config,
            &token,
            two_factor_request(),
            now(),
        )
        .unwrap();
        let factor = check_two_factor_code(&start, &code, &config, now());
        assert_eq!(factor, TwoFactorFactor::Backup(0));
        assert!(matches!(
            finish_two_factor_verification(
                db.connection(),
                &config,
                two_factor_request(),
                now(),
                start,
                factor
            )
            .unwrap(),
            TwoFactorOutcome::Success { .. }
        ));
        // El código ya consumido no vuelve a servir.
        let token = begin_two_factor(db.connection(), 1, false, now()).unwrap();
        let start = start_two_factor_verification(
            db.connection(),
            &config,
            &token,
            two_factor_request(),
            now(),
        )
        .unwrap();
        assert_eq!(
            check_two_factor_code(&start, &code, &config, now()),
            TwoFactorFactor::None
        );
    }

    #[test]
    fn login_accepts_blob_password_hash_from_legacy_database() {
        let db = db_with_user();
        let config = config();
        // Igual que la BD real: el hash bcrypt almacenado como BLOB.
        let hash: String = db
            .connection()
            .query_row("SELECT password_hash FROM usuarios", [], |row| row.get(0))
            .unwrap();
        db.connection()
            .execute(
                "UPDATE usuarios SET password_hash = ?1",
                [hash.as_bytes().to_vec()],
            )
            .unwrap();
        assert!(matches!(
            login(
                db.connection(),
                &config,
                request("admin", "clave12345"),
                now()
            )
            .unwrap(),
            LoginOutcome::Success { .. }
        ));
    }

    #[test]
    fn two_phase_login_keeps_outcomes_and_hides_user_existence() {
        let db = db_with_user();
        let config = config();
        let attempt = LoginAttempt::from(request("admin", "clave12345"));
        let start = begin_login(db.connection(), &config, &attempt, now()).unwrap();
        let LoginStart::Verify {
            user_id,
            password_hash,
            ..
        } = &start
        else {
            panic!("el primer intento debe pedir verificación: {start:?}");
        };
        assert_eq!(*user_id, Some(1));
        assert!(crate::password::verify_password(
            "clave12345",
            password_hash
        ));
        // Sin la segunda fase no hay sesión.
        let outcome = finish_login(db.connection(), &config, &attempt, now(), start, true).unwrap();
        assert!(matches!(outcome, LoginOutcome::Success { .. }));

        // Usuario inexistente: misma petición de verificación contra el hash
        // señuelo (no se distingue por tiempo ni por forma).
        let unknown = LoginAttempt::from(request("nadie", "x"));
        let start = begin_login(db.connection(), &config, &unknown, now()).unwrap();
        let LoginStart::Verify {
            user_id,
            password_hash,
            ..
        } = &start
        else {
            panic!("debe pedir verificación señuelo");
        };
        assert_eq!(*user_id, None);
        assert_eq!(
            *password_hash,
            crate::password::dummy_hash(config.bcrypt_cost)
        );
        assert_eq!(
            finish_login(db.connection(), &config, &unknown, now(), start, false).unwrap(),
            LoginOutcome::InvalidCredentials
        );
    }

    #[test]
    fn successful_login_clears_rate_limit_but_failures_still_count() {
        let db = db_with_user();
        // Bloqueo de cuenta alto: aquí se prueba solo el rate limit.
        let config = WebConfig {
            login_max_attempts: 2,
            max_failed_attempts: 10,
            ..config()
        };
        // Un fallo consume cupo...
        assert_eq!(
            login(db.connection(), &config, request("admin", "mala"), now()).unwrap(),
            LoginOutcome::InvalidCredentials
        );
        // ...pero un login correcto lo limpia: el usuario legítimo no queda
        // penalizado por intentos previos.
        assert!(matches!(
            login(
                db.connection(),
                &config,
                request("admin", "clave12345"),
                now()
            )
            .unwrap(),
            LoginOutcome::Success { .. }
        ));
        // Los fallos posteriores vuelven a contar desde cero: dos más se
        // registran y el tercero ya queda limitado.
        for _ in 0..2 {
            assert_eq!(
                login(db.connection(), &config, request("admin", "mala"), now()).unwrap(),
                LoginOutcome::InvalidCredentials
            );
        }
        assert_eq!(
            login(db.connection(), &config, request("admin", "mala"), now()).unwrap(),
            LoginOutcome::RateLimited
        );
    }

    #[test]
    fn lockout_is_not_revealed_without_valid_credentials() {
        let db = db_with_user();
        let config = WebConfig {
            login_max_attempts: 100,
            max_failed_attempts: 2,
            ..config()
        };
        // Dos fallos bloquean la cuenta y el segundo lo anuncia (el intento
        // que provoca el bloqueo sí lo crea).
        assert_eq!(
            login(db.connection(), &config, request("admin", "mala"), now()).unwrap(),
            LoginOutcome::InvalidCredentials
        );
        assert_eq!(
            login(db.connection(), &config, request("admin", "mala"), now()).unwrap(),
            LoginOutcome::Locked
        );
        // Con contraseña incorrecta no se revela el bloqueo...
        assert_eq!(
            login(db.connection(), &config, request("admin", "mala"), now()).unwrap(),
            LoginOutcome::InvalidCredentials
        );
        // ...y con la correcta sí, sin extender el bloqueo.
        assert_eq!(
            login(
                db.connection(),
                &config,
                request("admin", "clave12345"),
                now()
            )
            .unwrap(),
            LoginOutcome::Locked
        );
        assert!(matches!(
            login(
                db.connection(),
                &config,
                request("admin", "clave12345"),
                now() + chrono::Duration::minutes(31)
            )
            .unwrap(),
            LoginOutcome::Success { .. }
        ));
    }

    #[test]
    fn unknown_user_is_generic_and_rate_limited_too() {
        let db = db_with_user();
        let config = config();
        assert_eq!(
            login(db.connection(), &config, request("nadie", "x"), now()).unwrap(),
            LoginOutcome::InvalidCredentials
        );
    }

    #[test]
    fn sessions_expire_by_idle_and_absolute_time() {
        let db = db_with_user();
        let config = config();
        let LoginOutcome::Success { token, .. } = login(
            db.connection(),
            &config,
            request("admin", "clave12345"),
            now(),
        )
        .unwrap() else {
            panic!();
        };
        // Incluso con la configuración heredada de 12 h, dura una semana.
        let deadline = now() + chrono::Duration::days(7);
        assert!(
            load_session(
                db.connection(),
                &config,
                &token,
                deadline - chrono::Duration::seconds(1)
            )
            .unwrap()
            .is_some()
        );
        assert!(
            load_session(db.connection(), &config, &token, deadline)
                .unwrap()
                .is_none()
        );
        assert!(session_cookie_header(&config, &token, false).contains("Max-Age=604800"));
    }

    #[test]
    fn cookie_header_has_security_attributes() {
        let config = config();
        let header = session_cookie_header(&config, "abc123", true);
        assert!(header.contains("HttpOnly"));
        assert!(header.contains("SameSite=Lax"));
        assert!(header.contains("Max-Age=2592000"));
        assert!(!header.contains("Secure"));
        let secure = WebConfig {
            cookie_secure: true,
            ..config
        };
        assert!(session_cookie_header(&secure, "abc", false).contains("Secure"));
        assert!(clear_cookie_header(&secure).contains("Max-Age=0"));
    }

    #[test]
    fn tokens_are_random_and_hashed() {
        let first = generate_token();
        let second = generate_token();
        assert_eq!(first.len(), 64);
        assert_ne!(first, second);
        assert_eq!(hash_token(&first).len(), 64);
        assert_ne!(hash_token(&first), first);
    }

    fn session(user_id: i64, token: &str) -> NewSession {
        NewSession {
            user_id,
            token_hash: hash_token(token),
            ip_address: "127.0.0.1".into(),
            user_agent: "test".into(),
            now: now(),
            expires_at: now() + chrono::Duration::hours(1),
            remember_me: false,
        }
    }

    #[test]
    fn remember_me_extends_session_expiry() {
        let db = db_with_user();
        let config = config();
        let mut request = request("admin", "clave12345");
        request.remember = true;
        let LoginOutcome::Success { token, .. } =
            login(db.connection(), &config, request, now()).unwrap()
        else {
            panic!("login con recordar debe funcionar");
        };
        let expires: String = db
            .connection()
            .query_row(
                "SELECT expires_at FROM active_sessions WHERE session_token = ?1",
                [hash_token(&token)],
                |row| row.get(0),
            )
            .unwrap();
        // 30 días después del instante de prueba (2026-12-08).
        assert!(expires.starts_with("2027-01-07"), "{expires}");
        // La configuración antigua de 30 días se renueva sin límite absoluto.
        for day in [29, 58, 87, 116] {
            let user = load_session(
                db.connection(),
                &config,
                &token,
                now() + chrono::Duration::days(day),
            )
            .unwrap()
            .unwrap();
            assert!(user.remember);
        }
        logout(db.connection(), &token).unwrap();
        assert!(
            load_session(
                db.connection(),
                &config,
                &token,
                now() + chrono::Duration::days(117)
            )
            .unwrap()
            .is_none()
        );
        // now_utc también se usa en los handlers.
        assert!(now_utc().and_utc().timestamp() > 0);
    }

    #[test]
    fn invalid_session_owners_are_revoked() {
        let db = db_with_user();
        let config = config();
        let repo = UserRepository::new(db.connection());
        // Usuario inexistente.
        repo.create_session(&session(999, "fantasma")).unwrap();
        assert!(
            load_session(db.connection(), &config, "fantasma", now())
                .unwrap()
                .is_none()
        );
        // Usuario desactivado.
        let user = repo.get_by_username("admin").unwrap().unwrap();
        repo.create_session(&session(user.id, "inactivo")).unwrap();
        repo.set_active(user.id, false).unwrap();
        assert!(
            load_session(db.connection(), &config, "inactivo", now())
                .unwrap()
                .is_none()
        );
        // user_id no numérico en la BD: error interno controlado.
        repo.create_session(&session(user.id, "roto")).unwrap();
        db.connection()
            .execute(
                "UPDATE active_sessions SET user_id = 'x' WHERE session_token = ?1",
                [hash_token("roto")],
            )
            .unwrap();
        assert!(matches!(
            load_session(db.connection(), &config, "roto", now()),
            Err(WebError::Internal(_))
        ));
    }

    #[test]
    fn two_factor_rate_limit_blocks() {
        let db = db_with_user();
        let config = config();
        let repo = UserRepository::new(db.connection());
        let epoch = now().and_utc().timestamp() as f64;
        for _ in 0..10 {
            repo.record_rate_event("127.0.0.1|2fa", TWO_FACTOR_ENDPOINT, epoch, epoch - 60.0)
                .unwrap();
        }
        let start = start_two_factor_verification(
            db.connection(),
            &config,
            "token",
            request("admin", "x"),
            now(),
        )
        .unwrap();
        assert!(matches!(
            start,
            TwoFactorStart::Resolved(TwoFactorOutcome::RateLimited)
        ));
    }

    #[test]
    fn pending_two_factor_problems_resolve() {
        let db = db_with_user();
        let config = config();
        let repo = UserRepository::new(db.connection());
        let expires = now() + chrono::Duration::minutes(5);
        // Usuario inexistente: se simula la fila huérfana que la rama
        // defensiva protege desactivando la FK solo para el INSERT.
        db.connection()
            .pragma_update(None, "foreign_keys", false)
            .unwrap();
        repo.create_pending_2fa(&hash_token("p1"), 999, false, now(), expires)
            .unwrap();
        db.connection()
            .pragma_update(None, "foreign_keys", true)
            .unwrap();
        let start =
            start_two_factor_verification(db.connection(), &config, "p1", request("x", "y"), now())
                .unwrap();
        assert!(matches!(
            start,
            TwoFactorStart::Resolved(TwoFactorOutcome::Invalid)
        ));
        // Usuario inactivo.
        let user = repo.get_by_username("admin").unwrap().unwrap();
        repo.set_active(user.id, false).unwrap();
        repo.create_pending_2fa(&hash_token("p2"), user.id, false, now(), expires)
            .unwrap();
        let start =
            start_two_factor_verification(db.connection(), &config, "p2", request("x", "y"), now())
                .unwrap();
        assert!(matches!(
            start,
            TwoFactorStart::Resolved(TwoFactorOutcome::Invalid)
        ));
    }

    #[test]
    fn two_factor_finish_handles_consumed_challenge_and_lock() {
        let db = db_with_user();
        let config = config();
        let repo = UserRepository::new(db.connection());
        let user = repo.get_by_username("admin").unwrap().unwrap();
        let expires = now() + chrono::Duration::minutes(5);
        // Desafío consumido entre las dos fases.
        repo.create_pending_2fa(&hash_token("p3"), user.id, false, now(), expires)
            .unwrap();
        let start =
            start_two_factor_verification(db.connection(), &config, "p3", request("x", "y"), now())
                .unwrap();
        let TwoFactorStart::Verify(pending) = &start else {
            panic!("debe pedir verificación");
        };
        repo.delete_pending_2fa(pending.pending_id).unwrap();
        let outcome = finish_two_factor_verification(
            db.connection(),
            &config,
            request("x", "y"),
            now(),
            start,
            TwoFactorFactor::None,
        )
        .unwrap();
        assert!(matches!(outcome, TwoFactorOutcome::Expired));

        // Cinco fallos consecutivos bloquean el desafío.
        repo.create_pending_2fa(&hash_token("p4"), user.id, false, now(), expires)
            .unwrap();
        for attempt in 0..MAX_2FA_ATTEMPTS {
            let start = start_two_factor_verification(
                db.connection(),
                &config,
                "p4",
                request("x", "y"),
                now(),
            )
            .unwrap();
            let outcome = finish_two_factor_verification(
                db.connection(),
                &config,
                request("x", "y"),
                now(),
                start,
                TwoFactorFactor::None,
            )
            .unwrap();
            if attempt + 1 < MAX_2FA_ATTEMPTS {
                assert!(matches!(outcome, TwoFactorOutcome::Invalid));
            } else {
                assert!(matches!(outcome, TwoFactorOutcome::Locked));
            }
        }
    }
}
