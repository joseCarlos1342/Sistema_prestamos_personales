//! Cuenta del usuario: cambio de contraseña y activación/desactivación de 2FA
//! (TOTP).

use std::net::SocketAddr;

use axum::Extension;
use axum::extract::{ConnectInfo, Form, State};
use axum::http::HeaderMap;
use axum::response::{Html, IntoResponse, Redirect, Response};
use loan_storage::user_repo::UserRepository;
use serde::Deserialize;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::config::WebConfig;
use crate::error::WebError;
use crate::password::{hash_password, verify_password};
use crate::state::{AppState, with_db};
use crate::templates::render;
use crate::two_factor;

/// Intentos permitidos por ventana en la gestión de 2FA (PAS-03).
const MANAGE_ATTEMPTS: i64 = 10;

/// Rate limit persistente compartido por las operaciones sensibles de cuenta
/// (gestión de 2FA, passkeys y cambio de contraseña; PAS-03 / PAS-04).
///
/// Sin él, un código TOTP o la contraseña actual podían probarse sin límite
/// con una sesión robada.
pub(crate) fn consume_manage_rate(
    conn: &rusqlite::Connection,
    config: &WebConfig,
    ip: &str,
    now: chrono::NaiveDateTime,
) -> Result<(), WebError> {
    let repo = UserRepository::new(conn);
    let identifier = format!("{ip}|2fa-manage");
    let epoch = now.and_utc().timestamp() as f64;
    let since = epoch - (config.login_window_minutes.max(1) as f64) * 60.0;
    let count = repo.record_rate_event(&identifier, "2fa_manage", epoch, since)?;
    if count > MANAGE_ATTEMPTS {
        crate::audit::record(
            conn,
            "2fa_manage_rate_limited",
            None,
            ip,
            "",
            false,
            "límite de intentos de gestión 2FA alcanzado",
            now,
        );
        return Err(WebError::RateLimited);
    }
    Ok(())
}

/// Formulario de re-autenticación antes de inscribir un factor nuevo.
#[derive(Debug, Deserialize)]
pub struct ReauthForm {
    pub password: String,
}

/// Formulario de confirmación.
#[derive(Debug, Deserialize)]
pub struct ConfirmForm {
    pub code: String,
}

/// Formulario de desactivación (re-autenticación obligatoria).
#[derive(Debug, Deserialize)]
pub struct DisableForm {
    pub password: String,
    pub code: String,
}

/// Formulario de cambio de contraseña.
#[derive(Debug, Deserialize)]
pub struct PasswordForm {
    pub current: String,
    pub password: String,
    pub repeat: String,
}

/// GET /cuenta/password
pub async fn password_form(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    render_password(&state, &user, None, false)
}

fn render_password(
    state: &AppState,
    user: &CurrentUser,
    error: Option<&str>,
    ok: bool,
) -> Result<Html<String>, WebError> {
    render(
        &state.templates,
        "account/password.html",
        json!({
            "current": "/cuenta/2fa",
            "is_admin": user.is_admin,
            "username": user.username,
            "error": error,
            "ok": ok,
        }),
    )
}

/// POST /cuenta/password
pub async fn change_password(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<PasswordForm>,
) -> Result<Response, WebError> {
    let user_id = user.user_id;
    let cost = state.config.bcrypt_cost;
    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    if form.password != form.repeat {
        return password_error(
            &state,
            &user,
            "La nueva contraseña y su repetición no coinciden.",
        );
    }

    // bcrypt (lento a propósito) se ejecuta FUERA del lock de la conexión
    // SQLite: solo se toma para leer el hash y para escribir el resultado.
    let config = state.config.clone();
    let rate_ip = ip.clone();
    let stored: Option<String> = with_db(&state, move |db| {
        consume_manage_rate(db.connection(), &config, &rate_ip, now)?;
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

    if !verify_password(&form.current, &stored) {
        return password_error(&state, &user, "La contraseña actual no es correcta.");
    }
    if form.current == form.password {
        return password_error(
            &state,
            &user,
            "La nueva contraseña debe ser distinta de la actual.",
        );
    }
    let validated = match loan_domain::validators::validate_password(&form.password) {
        Ok(password) => password,
        Err(error) => return password_error(&state, &user, &error.to_string()),
    };
    let new_hash = hash_password(&validated, cost)
        .map_err(|error| WebError::Internal(format!("bcrypt: {error}")))?;

    with_db(&state, move |db| {
        let repo = UserRepository::new(db.connection());
        repo.update_password(user_id, &new_hash)?;
        // Se cierran todas las sesiones tras cambiar credenciales (SEC-09);
        // la redirección a /login fuerza re-autenticarse.
        repo.revoke_user_sessions(user_id, None)?;
        crate::audit::record(
            db.connection(),
            "password_changed",
            Some(user_id),
            &ip,
            "",
            true,
            "contraseña cambiada por el usuario",
            now,
        );
        Ok(())
    })
    .await?;
    Ok(Redirect::to("/login?ok=Contrase%C3%B1a+cambiada").into_response())
}

/// Respuesta 400 con el formulario y el error indicado.
fn password_error(
    state: &AppState,
    user: &CurrentUser,
    message: &str,
) -> Result<Response, WebError> {
    let html = render_password(state, user, Some(message), false)?;
    Ok((axum::http::StatusCode::BAD_REQUEST, html).into_response())
}

/// POST /cuenta/2fa/codigos/regenerar (exige un código TOTP válido).
pub async fn regenerate_backup_codes(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<ConfirmForm>,
) -> Result<Response, WebError> {
    let user_id = user.user_id;
    let secret_key = state.config.secret_key.clone();
    let cost = state.config.bcrypt_cost;
    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let code = form.code.trim().to_string();
    let config = state.config.clone();
    let rate_ip = ip.clone();

    let stored: Option<String> = with_db(&state, move |db| {
        consume_manage_rate(db.connection(), &config, &rate_ip, now)?;
        Ok(db
            .connection()
            .query_row(
                "SELECT totp_secret FROM usuarios WHERE id = ?1",
                [user_id],
                |row| row.get(0),
            )
            .ok()
            .flatten())
    })
    .await?;
    let secret = stored
        .as_deref()
        .and_then(|stored| two_factor::decrypt_secret(stored, &secret_key));
    let Some(secret) = secret else {
        return Ok(Redirect::to("/cuenta/2fa").into_response());
    };
    // TOTP es barato (HMAC), pero bcrypt de los 8 códigos nuevos es lento y se
    // genera fuera del lock.
    let unix = now.and_utc().timestamp();
    let Some(counter) = two_factor::verify_code(&secret, &code, unix) else {
        return Ok(
            Redirect::to("/cuenta/2fa?error=El+c%C3%B3digo+no+es+v%C3%A1lido").into_response(),
        );
    };
    let (plain, hashed) = two_factor::generate_backup_codes(cost);
    let hashed_json = two_factor::hashes_to_json(&hashed);
    let done = with_db(&state, move |db| {
        let repo = UserRepository::new(db.connection());
        if !repo.claim_totp_counter(user_id, counter)? {
            return Ok(false);
        }
        repo.set_backup_codes(user_id, &hashed_json)?;
        crate::audit::record(
            db.connection(),
            "2fa_backup_codes_regenerated",
            Some(user_id),
            &ip,
            "",
            true,
            "códigos de respaldo regenerados",
            now,
        );
        Ok(true)
    })
    .await?;
    if !done {
        return Ok(Redirect::to("/cuenta/2fa?error=C%C3%B3digo+ya+usado").into_response());
    }
    render(
        &state.templates,
        "account/backup_codes.html",
        json!({
            "current": "/cuenta/2fa",
            "is_admin": user.is_admin,
            "backup_codes": plain,
        }),
    )
    .map(IntoResponse::into_response)
}

/// GET /cuenta/2fa
pub async fn status(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    let user_id = user.user_id;
    let (enabled, backup_count) = with_db(&state, move |db| {
        let (enabled, codes): (Option<i64>, Option<String>) = db.connection().query_row(
            "SELECT totp_enabled, totp_backup_codes FROM usuarios WHERE id = ?1",
            [user_id],
            |row| Ok((row.get(0)?, row.get(1)?)),
        )?;
        Ok((
            enabled.unwrap_or(0) != 0,
            codes
                .map(|text| two_factor::hashes_from_json(&text).len())
                .unwrap_or(0),
        ))
    })
    .await?;
    render(
        &state.templates,
        "account/two_factor.html",
        json!({
            "current": "/cuenta/2fa",
            "is_admin": user.is_admin,
            "username": user.username,
            "enabled": enabled,
            "backup_count": backup_count,
            "error": null,
        }),
    )
}

/// POST /cuenta/2fa/iniciar
pub async fn start_setup(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<ReauthForm>,
) -> Result<Response, WebError> {
    let user_id = user.user_id;
    let now = state.now();
    let config = state.config.clone();
    let rate_ip =
        crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    // PAS-04: inscribir un factor nuevo exige re-autenticarse con rate limit;
    // si no, una sesión robada podría probar contraseñas o añadir su propio
    // autenticador y conservar acceso.
    let stored: Option<String> = with_db(&state, move |db| {
        consume_manage_rate(db.connection(), &config, &rate_ip, now)?;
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
    if !verify_password(&form.password, stored.as_deref().unwrap_or_default()) {
        let html = render(
            &state.templates,
            "account/two_factor.html",
            json!({
                "current": "/cuenta/2fa",
                "is_admin": user.is_admin,
                "username": user.username,
                "enabled": false,
                "backup_count": 0,
                "error": "La contraseña no es correcta.",
            }),
        )?;
        return Ok((axum::http::StatusCode::UNAUTHORIZED, html).into_response());
    }
    // Si el 2FA ya está activo no se puede reiniciar sin re-autenticarse:
    // hacerlo permitiría degradar el factor desde una sesión robada (H-1).
    let enabled = with_db(&state, move |db| {
        let enabled: Option<i64> = db.connection().query_row(
            "SELECT totp_enabled FROM usuarios WHERE id = ?1",
            [user_id],
            |row| row.get(0),
        )?;
        Ok(enabled.unwrap_or(0) != 0)
    })
    .await?;
    if enabled {
        let html = render(
            &state.templates,
            "account/two_factor.html",
            json!({
                "current": "/cuenta/2fa",
                "is_admin": user.is_admin,
                "username": user.username,
                "enabled": true,
                "backup_count": 0,
                "error": "El 2FA ya está activo: desactívalo (con contraseña y código) antes de volver a configurarlo.",
            }),
        )?;
        return Ok((axum::http::StatusCode::CONFLICT, html).into_response());
    }
    let secret_key = state.config.secret_key.clone();
    let cost = state.config.bcrypt_cost;
    // Secreto y códigos (8 bcrypt, lentos a propósito) se generan FUERA del
    // lock; solo se toma para guardarlos.
    let secret = two_factor::generate_secret();
    let (plain_codes, hashed) = two_factor::generate_backup_codes(cost);
    let hashed_json = two_factor::hashes_to_json(&hashed);
    let encrypted = two_factor::encrypt_secret(&secret, &secret_key);
    with_db(&state, move |db| {
        if !UserRepository::new(db.connection()).store_totp_setup(
            user_id,
            &encrypted,
            &hashed_json,
        )? {
            return Err(WebError::NotFound);
        }
        Ok(())
    })
    .await?;

    let uri = two_factor::provisioning_uri(&user.username, &secret);
    let qr = qrcode::QrCode::new(uri.as_bytes())
        .map_err(|error| WebError::Internal(format!("QR: {error}")))?;
    let qr_svg = qr
        .render::<qrcode::render::svg::Color>()
        .min_dimensions(220, 220)
        .quiet_zone(true)
        .build();
    let html = render(
        &state.templates,
        "account/two_factor_setup.html",
        json!({
            "current": "/cuenta/2fa",
            "is_admin": user.is_admin,
            "secret": secret,
            "uri": uri,
            "qr_svg": qr_svg,
            "backup_codes": plain_codes,
            "error": null,
        }),
    )?;
    Ok(html.into_response())
}

/// POST /cuenta/2fa/confirmar
pub async fn confirm_setup(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<ConfirmForm>,
) -> Result<Response, WebError> {
    let user_id = user.user_id;
    let secret_key = state.config.secret_key.clone();
    let code = form.code;
    let now = state.now();
    let config = state.config.clone();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let rate_ip = ip.clone();
    let ok = with_db(&state, move |db| {
        consume_manage_rate(db.connection(), &config, &rate_ip, now)?;
        let repo = UserRepository::new(db.connection());
        let stored: Option<String> = db.connection().query_row(
            "SELECT totp_secret FROM usuarios WHERE id = ?1",
            [user_id],
            |row| row.get(0),
        )?;
        let Some(secret) = stored
            .as_deref()
            .and_then(|stored| two_factor::decrypt_secret(stored, &secret_key))
        else {
            return Ok(false);
        };
        let unix = now.and_utc().timestamp();
        let Some(counter) = two_factor::verify_code(&secret, &code, unix) else {
            return Ok(false);
        };
        // El primer código usado para activar tampoco puede reutilizarse.
        if !repo.claim_totp_counter(user_id, counter)? {
            return Ok(false);
        }
        Ok(repo.enable_totp(user_id, now)?)
    })
    .await?;

    if ok {
        let session_id = user.session_id;
        with_db(&state, move |db| {
            // Revoca el resto de sesiones activas al activar 2FA (PAS-04).
            UserRepository::new(db.connection()).revoke_other_sessions(user_id, session_id)?;
            crate::audit::record(
                db.connection(),
                crate::audit::actions::TWO_FACTOR_ENABLED,
                Some(user_id),
                &ip,
                "",
                true,
                "2FA activado",
                now,
            );
            Ok(())
        })
        .await?;
        Ok(Redirect::to("/cuenta/2fa?ok=2FA+activado").into_response())
    } else {
        let html = render(
            &state.templates,
            "account/two_factor.html",
            json!({
                "current": "/cuenta/2fa",
                "is_admin": user.is_admin,
                "username": user.username,
                "enabled": false,
                "backup_count": 0,
                "error": "El código no es válido. Vuelve a intentarlo.",
            }),
        )?;
        Ok((axum::http::StatusCode::BAD_REQUEST, html).into_response())
    }
}

/// POST /cuenta/2fa/desactivar (exige contraseña y código válido).
pub async fn disable(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<DisableForm>,
) -> Result<Response, WebError> {
    let user_id = user.user_id;
    let secret_key = state.config.secret_key.clone();
    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);

    // Lectura primero; bcrypt de contraseña y de código de respaldo se
    // verifica FUERA del lock; la escritura final vuelve a tomarlo.
    let config = state.config.clone();
    let rate_ip = ip.clone();
    let (password_hash, stored_secret, backup_codes): (String, Option<String>, Option<String>) =
        with_db(&state, move |db| {
            consume_manage_rate(db.connection(), &config, &rate_ip, now)?;
            let row = db.connection().query_row(
                "SELECT password_hash, totp_secret, totp_backup_codes
                 FROM usuarios WHERE id = ?1",
                [user_id],
                |row| {
                    Ok((
                        loan_storage::mappers::text_from_value(row.get(0)?)?.unwrap_or_default(),
                        row.get(1)?,
                        row.get(2)?,
                    ))
                },
            )?;
            Ok(row)
        })
        .await?;

    enum DisableFactor {
        Totp(u64),
        Backup,
    }

    let code = form.code.trim().to_uppercase();
    let verification = if !verify_password(&form.password, &password_hash) {
        Err((false, "Contraseña incorrecta."))
    } else if crate::auth::is_totp_format(&code) {
        match stored_secret
            .as_deref()
            .and_then(|stored| two_factor::decrypt_secret(stored, &secret_key))
            .and_then(|secret| two_factor::verify_code(&secret, &code, now.and_utc().timestamp()))
        {
            Some(counter) => Ok(DisableFactor::Totp(counter)),
            None => Err((true, "El código de verificación no es válido.")),
        }
    } else {
        let valid = backup_codes
            .as_deref()
            .map(two_factor::hashes_from_json)
            .and_then(|hashes| two_factor::verify_backup_code(&hashes, &code))
            .is_some();
        if valid {
            Ok(DisableFactor::Backup)
        } else {
            Err((true, "El código de verificación no es válido."))
        }
    };

    let outcome = with_db(&state, move |db| {
        let repo = UserRepository::new(db.connection());
        match verification {
            Ok(factor) => {
                if let DisableFactor::Totp(counter) = factor
                    && !repo.claim_totp_counter(user_id, counter)?
                {
                    crate::audit::record(
                        db.connection(),
                        crate::audit::actions::TWO_FACTOR_DISABLE_FAILED,
                        Some(user_id),
                        &ip,
                        "",
                        false,
                        "código TOTP ya utilizado al desactivar 2FA",
                        now,
                    );
                    return Ok("El código de verificación ya fue utilizado.".to_string());
                }
                repo.disable_totp(user_id)?;
                // Revocar otras sesiones tras un cambio de factor.
                repo.revoke_user_sessions(user_id, None)?;
                crate::audit::record(
                    db.connection(),
                    crate::audit::actions::TWO_FACTOR_DISABLED,
                    Some(user_id),
                    &ip,
                    "",
                    true,
                    "2FA desactivado con contraseña y código",
                    now,
                );
                Ok(String::new())
            }
            Err((audit, message)) => {
                if audit {
                    crate::audit::record(
                        db.connection(),
                        crate::audit::actions::TWO_FACTOR_DISABLE_FAILED,
                        Some(user_id),
                        &ip,
                        "",
                        false,
                        "código inválido al desactivar 2FA",
                        now,
                    );
                }
                Ok(message.to_string())
            }
        }
    })
    .await?;

    if outcome.is_empty() {
        Ok(Redirect::to("/login?ok=2FA+desactivado").into_response())
    } else {
        let html = render(
            &state.templates,
            "account/two_factor.html",
            json!({
                "current": "/cuenta/2fa",
                "is_admin": user.is_admin,
                "username": user.username,
                "enabled": true,
                "backup_count": 0,
                "error": outcome,
            }),
        )?;
        Ok((axum::http::StatusCode::BAD_REQUEST, html).into_response())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::{Environment, WebConfig};
    use loan_storage::db::Database;
    use loan_storage::user_repo::NewSession;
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

    fn state_with_user() -> (AppState, i64) {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        let hash = hash_password("clave12345", 4).unwrap();
        let user_id = UserRepository::new(db.connection())
            .create("ana", &hash)
            .unwrap();
        (AppState::new(db, config()), user_id)
    }

    fn user(user_id: i64) -> CurrentUser {
        CurrentUser {
            user_id,
            username: "ana".into(),
            session_id: 1,
            is_admin: false,
            totp_enabled: false,
            locked: false,
            remember: false,
            passkey_hint: None,
        }
    }

    fn form(current: &str, password: &str, repeat: &str) -> PasswordForm {
        PasswordForm {
            current: current.into(),
            password: password.into(),
            repeat: repeat.into(),
        }
    }

    fn address() -> ConnectInfo<SocketAddr> {
        ConnectInfo(SocketAddr::from(([127, 0, 0, 1], 12345)))
    }

    fn stored_hash(state: &AppState) -> String {
        state
            .db
            .lock()
            .unwrap()
            .connection()
            .query_row("SELECT password_hash FROM usuarios", [], |row| row.get(0))
            .unwrap()
    }

    fn session_active(state: &AppState, id: i64) -> bool {
        let active: i64 = state
            .db
            .lock()
            .unwrap()
            .connection()
            .query_row(
                "SELECT is_active FROM active_sessions WHERE id = ?1",
                [id],
                |row| row.get(0),
            )
            .unwrap();
        active != 0
    }

    fn create_session(state: &AppState, user_id: i64, token: &str) -> i64 {
        let now = chrono::NaiveDate::from_ymd_opt(2026, 12, 9)
            .unwrap()
            .and_hms_opt(12, 0, 0)
            .unwrap();
        UserRepository::new(state.db.lock().unwrap().connection())
            .create_session(&NewSession {
                user_id,
                token_hash: crate::auth::hash_token(token),
                ip_address: "127.0.0.1".into(),
                user_agent: "test".into(),
                now,
                expires_at: now + chrono::Duration::hours(1),
                remember_me: false,
            })
            .unwrap()
    }

    #[tokio::test]
    async fn password_change_rejects_wrong_current_password() {
        let (state, user_id) = state_with_user();
        let before = stored_hash(&state);
        let response = change_password(
            State(state.clone()),
            Extension(user(user_id)),
            address(),
            HeaderMap::new(),
            Form(form("incorrecta", "nuevaClave99", "nuevaClave99")),
        )
        .await
        .unwrap();
        assert_eq!(response.status(), axum::http::StatusCode::BAD_REQUEST);
        assert_eq!(stored_hash(&state), before);
    }

    #[tokio::test]
    async fn password_change_rejects_mismatched_repeat_and_same_password() {
        let (state, user_id) = state_with_user();
        for payload in [
            form("clave12345", "nuevaClave99", "otraClave99"),
            form("clave12345", "clave12345", "clave12345"),
            form("clave12345", "corta", "corta"),
        ] {
            let response = change_password(
                State(state.clone()),
                Extension(user(user_id)),
                address(),
                HeaderMap::new(),
                Form(payload),
            )
            .await
            .unwrap();
            assert_eq!(response.status(), axum::http::StatusCode::BAD_REQUEST);
        }
        assert!(bcrypt::verify("clave12345", &stored_hash(&state)).unwrap());
    }

    #[tokio::test]
    async fn password_change_updates_hash_revokes_sessions_and_audits() {
        let (state, user_id) = state_with_user();
        let first = create_session(&state, user_id, "token-uno");
        let second = create_session(&state, user_id, "token-dos");
        let response = change_password(
            State(state.clone()),
            Extension(user(user_id)),
            address(),
            HeaderMap::new(),
            Form(form("clave12345", "nuevaClave99", "nuevaClave99")),
        )
        .await
        .unwrap();
        assert_eq!(response.status(), axum::http::StatusCode::SEE_OTHER);
        let hash = stored_hash(&state);
        assert!(bcrypt::verify("nuevaClave99", &hash).unwrap());
        assert!(!bcrypt::verify("clave12345", &hash).unwrap());
        assert!(!session_active(&state, first));
        assert!(!session_active(&state, second));
        let events: i64 = state
            .db
            .lock()
            .unwrap()
            .connection()
            .query_row(
                "SELECT COUNT(*) FROM security_logs WHERE action = 'password_changed'",
                [],
                |row| row.get(0),
            )
            .unwrap();
        assert_eq!(events, 1);
    }
}
