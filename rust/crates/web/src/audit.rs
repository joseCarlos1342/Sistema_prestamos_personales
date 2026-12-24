//! Registro de eventos de seguridad en `security_logs` (H-4).
//!
//! Un fallo al auditar nunca interrumpe la operación del usuario, pero se
//! registra en el log del servidor para no perder la alerta.

use chrono::NaiveDateTime;
use loan_storage::user_repo::{SecurityLogEntry, UserRepository};
use rusqlite::Connection;

/// Acciones auditadas (constantes para evitar erratas y facilitar filtros).
pub mod actions {
    pub const LOGIN_SUCCESS: &str = "login_success";
    pub const LOGIN_FAILED: &str = "login_failed";
    pub const LOGIN_LOCKED: &str = "login_locked";
    pub const LOGIN_RATE_LIMITED: &str = "login_rate_limited";
    pub const LOGIN_2FA_REQUIRED: &str = "login_2fa_required";
    pub const LOGOUT: &str = "logout";
    pub const TWO_FACTOR_ENABLED: &str = "2fa_enabled";
    pub const TWO_FACTOR_DISABLED: &str = "2fa_disabled";
    pub const TWO_FACTOR_DISABLE_FAILED: &str = "2fa_disable_failed";
    pub const ADMIN_USER_CREATED: &str = "admin_user_created";
    pub const ADMIN_USER_ACTIVATED: &str = "admin_user_activated";
    pub const ADMIN_USER_DEACTIVATED: &str = "admin_user_deactivated";
    pub const ADMIN_ROLE_GRANTED: &str = "admin_role_granted";
    pub const ADMIN_ROLE_REVOKED: &str = "admin_role_revoked";
    pub const ADMIN_SESSION_REVOKED: &str = "admin_session_revoked";
    pub const PASSKEY_ADDED: &str = "passkey_added";
    pub const PASSKEY_REMOVED: &str = "passkey_removed";
    pub const PASSKEY_UNLOCK_SUCCESS: &str = "passkey_unlock_success";
    pub const PASSKEY_UNLOCK_FAILED: &str = "passkey_unlock_failed";
    pub const PORTAL_VERIFY_SUCCESS: &str = "portal_verify_success";
    pub const PORTAL_VERIFY_FAILED: &str = "portal_verify_failed";
}

/// Registra un evento de seguridad (mejor esfuerzo, nunca propaga el error).
#[allow(clippy::too_many_arguments)]
pub fn record(
    conn: &Connection,
    action: &str,
    user_id: Option<i64>,
    ip_address: &str,
    user_agent: &str,
    success: bool,
    details: &str,
    now: NaiveDateTime,
) {
    let mut event = SecurityLogEntry::new(action, now);
    event.user_id = user_id;
    event.ip_address = ip_address.to_string();
    event.user_agent = user_agent.to_string();
    event.success = success;
    event.details = details.to_string();
    if let Err(error) = UserRepository::new(conn).log_security_event(&event) {
        tracing::error!(%error, action, "no se pudo registrar el evento de seguridad");
    }
}
