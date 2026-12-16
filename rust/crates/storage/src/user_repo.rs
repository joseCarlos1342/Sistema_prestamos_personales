//! Usuarios, sesiones server-side y rate limiting persistente.

use chrono::NaiveDateTime;
use rusqlite::{Connection, OptionalExtension, params};

use crate::error::StorageError;
use crate::mappers::text_from_value;

/// Usuario del sistema.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct User {
    pub id: i64,
    pub username: String,
    pub password_hash: String,
    pub is_active: bool,
    pub failed_attempts: i64,
    pub locked_until: Option<String>,
    pub totp_enabled: bool,
    pub totp_secret: Option<String>,
    pub totp_backup_codes: Option<String>,
    pub last_login: Option<String>,
    pub is_admin: bool,
}

/// Sesión activa (el token en claro nunca se guarda; solo su SHA-256).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SessionRecord {
    pub id: i64,
    pub user_id: String,
    pub last_seen: String,
    pub expires_at: String,
    pub ip_address: String,
    pub user_agent: String,
    pub remember_me: bool,
    /// Hasta cuándo la sesión está desbloqueada (huella ya verificada).
    pub unlocked_until: Option<String>,
}

/// Credencial de huella registrada (clave pública WebAuthn serializada).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StoredPasskey {
    pub id: i64,
    pub credential_id: String,
    pub passkey_json: String,
    pub name: String,
    pub counter: i64,
    pub created_at: String,
    pub last_used_at: Option<String>,
}

/// Datos para crear una sesión.
#[derive(Debug, Clone)]
pub struct NewSession {
    pub user_id: i64,
    pub token_hash: String,
    pub ip_address: String,
    pub user_agent: String,
    pub now: NaiveDateTime,
    pub expires_at: NaiveDateTime,
    pub remember_me: bool,
}

fn format_dt(value: NaiveDateTime) -> String {
    value.format("%Y-%m-%d %H:%M:%S").to_string()
}

/// Acceso a usuarios, sesiones y rate limiting.
pub struct UserRepository<'a> {
    conn: &'a Connection,
}

impl<'a> UserRepository<'a> {
    pub fn new(conn: &'a Connection) -> Self {
        Self { conn }
    }

    /// Busca un usuario por nombre (case-insensitive como el original).
    pub fn get_by_username(&self, username: &str) -> Result<Option<User>, StorageError> {
        self.conn
            .query_row(
                "SELECT id, username, password_hash, is_active, failed_attempts,
                        locked_until, totp_enabled, totp_secret, totp_backup_codes,
                        last_login, is_admin
                 FROM usuarios WHERE username = ?1 COLLATE NOCASE",
                [username],
                |row| {
                    Ok(User {
                        id: row.get(0)?,
                        username: row.get(1)?,
                        password_hash: text_from_value(row.get(2)?)?.unwrap_or_default(),
                        is_active: row.get::<_, Option<i64>>(3)?.unwrap_or(1) != 0,
                        failed_attempts: row.get::<_, Option<i64>>(4)?.unwrap_or(0),
                        locked_until: row.get(5)?,
                        totp_enabled: row.get::<_, Option<i64>>(6)?.unwrap_or(0) != 0,
                        totp_secret: text_from_value(row.get(7)?)?,
                        totp_backup_codes: text_from_value(row.get(8)?)?,
                        last_login: row.get(9)?,
                        is_admin: row.get::<_, Option<i64>>(10)?.unwrap_or(0) != 0,
                    })
                },
            )
            .optional()
            .map_err(Into::into)
    }

    /// Crea un usuario y devuelve su ID.
    pub fn create(&self, username: &str, password_hash: &str) -> Result<i64, StorageError> {
        self.create_with_role(username, password_hash, false)
    }

    /// Crea un usuario indicando si es administrador.
    pub fn create_with_role(
        &self,
        username: &str,
        password_hash: &str,
        is_admin: bool,
    ) -> Result<i64, StorageError> {
        self.conn.execute(
            "INSERT INTO usuarios (username, password_hash, is_active, is_admin)
             VALUES (?1, ?2, 1, ?3)",
            params![username, password_hash, i64::from(is_admin)],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    /// Lista resumida de usuarios para administración (sin hashes ni secretos).
    pub fn admin_list(&self) -> Result<Vec<AdminUser>, StorageError> {
        let mut statement = self.conn.prepare(
            "SELECT id, username, is_active, totp_enabled, is_admin, last_login
             FROM usuarios ORDER BY id",
        )?;
        let rows = statement.query_map([], |row| {
            Ok(AdminUser {
                id: row.get(0)?,
                username: row.get(1)?,
                is_active: row.get::<_, Option<i64>>(2)?.unwrap_or(1) != 0,
                totp_enabled: row.get::<_, Option<i64>>(3)?.unwrap_or(0) != 0,
                is_admin: row.get::<_, Option<i64>>(4)?.unwrap_or(0) != 0,
                last_login: row.get(5)?,
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Número de usuarios registrados.
    pub fn count(&self) -> Result<i64, StorageError> {
        self.conn
            .query_row("SELECT COUNT(*) FROM usuarios", [], |row| row.get(0))
            .map_err(Into::into)
    }

    /// Activa o desactiva una cuenta.
    pub fn set_active(&self, id: i64, active: bool) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE usuarios SET is_active = ?1 WHERE id = ?2",
            params![i64::from(active), id],
        )?;
        Ok(changed > 0)
    }

    /// Concede o retira el rol de administrador.
    pub fn set_admin(&self, id: i64, admin: bool) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE usuarios SET is_admin = ?1 WHERE id = ?2",
            params![i64::from(admin), id],
        )?;
        Ok(changed > 0)
    }

    /// Administradores activos (para no dejar el sistema sin acceso).
    pub fn count_active_admins(&self) -> Result<i64, StorageError> {
        self.conn
            .query_row(
                "SELECT COUNT(*) FROM usuarios WHERE is_admin = 1 AND is_active = 1",
                [],
                |row| row.get(0),
            )
            .map_err(Into::into)
    }

    /// Elimina un usuario y sus datos dependientes en una transacción.
    /// No permite eliminar la última cuenta de administrador ni usuarios con
    /// historial de auditoría (`security_logs` es inmutable para preservar la
    /// cadena HMAC, SEC-07).
    pub fn delete_user(&self, id: i64) -> Result<bool, StorageError> {
        if self.count_active_admins()? <= 1 && self.is_admin_active(id)? {
            return Err(StorageError::Conflict(
                "no se puede eliminar el último administrador".into(),
            ));
        }
        let has_audit: bool = self.conn.query_row(
            "SELECT EXISTS(SELECT 1 FROM security_logs WHERE user_id = ?1)",
            [id],
            |row| row.get(0),
        )?;
        if has_audit {
            return Err(StorageError::Conflict(
                "no se puede eliminar un usuario con historial de auditoría; desactívalo en su lugar"
                    .into(),
            ));
        }
        let tx = self.conn.unchecked_transaction()?;
        let user_id = id.to_string();
        tx.execute("DELETE FROM pending_2fa WHERE user_id = ?1", [id])?;
        tx.execute("DELETE FROM active_sessions WHERE user_id = ?1", [&user_id])?;
        tx.execute("DELETE FROM security_sessions WHERE user_id = ?1", [id])?;
        tx.execute("DELETE FROM security_questions WHERE user_id = ?1", [id])?;
        let deleted = tx.execute("DELETE FROM usuarios WHERE id = ?1", [id])? > 0;
        tx.commit()?;
        Ok(deleted)
    }

    fn is_admin_active(&self, id: i64) -> Result<bool, StorageError> {
        self.conn
            .query_row(
                "SELECT EXISTS(SELECT 1 FROM usuarios
                  WHERE id = ?1 AND is_admin = 1 AND is_active = 1)",
                [id],
                |row| row.get(0),
            )
            .map_err(Into::into)
    }

    /// Actualiza el hash de contraseña y limpia bloqueos.
    pub fn update_password(&self, user_id: i64, password_hash: &str) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE usuarios SET password_hash = ?1, failed_attempts = 0,
                locked_until = NULL WHERE id = ?2",
            params![password_hash, user_id],
        )?;
        Ok(changed > 0)
    }

    /// Registra un login correcto.
    pub fn record_login(&self, user_id: i64, now: NaiveDateTime) -> Result<(), StorageError> {
        self.conn.execute(
            "UPDATE usuarios SET last_login = ?1, failed_attempts = 0,
                locked_until = NULL WHERE id = ?2",
            params![format_dt(now), user_id],
        )?;
        Ok(())
    }

    /// Suma un intento fallido y bloquea la cuenta al alcanzar el máximo.
    /// Devuelve `true` si la cuenta quedó bloqueada.
    pub fn register_failed_attempt(
        &self,
        user_id: i64,
        max_attempts: i64,
        lock_minutes: i64,
        now: NaiveDateTime,
    ) -> Result<bool, StorageError> {
        let locked_until = now + chrono::Duration::minutes(lock_minutes);
        self.conn.execute(
            "UPDATE usuarios SET
                failed_attempts = COALESCE(failed_attempts, 0) + 1,
                locked_until = CASE WHEN COALESCE(failed_attempts, 0) + 1 >= ?1
                    THEN ?2 ELSE locked_until END
             WHERE id = ?3",
            params![max_attempts, format_dt(locked_until), user_id],
        )?;
        let attempts: i64 = self.conn.query_row(
            "SELECT COALESCE(failed_attempts, 0) FROM usuarios WHERE id = ?1",
            [user_id],
            |row| row.get(0),
        )?;
        Ok(attempts >= max_attempts)
    }

    /// Indica si la cuenta está bloqueada a una fecha.
    pub fn is_locked(&self, user_id: i64, now: NaiveDateTime) -> Result<bool, StorageError> {
        let locked: Option<Option<String>> = self
            .conn
            .query_row(
                "SELECT locked_until FROM usuarios WHERE id = ?1",
                [user_id],
                |row| row.get(0),
            )
            .optional()?;
        Ok(matches!(locked.flatten(), Some(value) if value > format_dt(now)))
    }

    // ---------------------------------------------------------------------
    // Huellas (WebAuthn/passkeys)
    // ---------------------------------------------------------------------

    /// Identificador WebAuthn estable del usuario (UUID opaco). Lo crea la
    /// primera vez que se registra una huella.
    pub fn webauthn_user_id(&self, user_id: i64) -> Result<Option<String>, StorageError> {
        self.conn
            .query_row(
                "SELECT webauthn_user_id FROM usuarios WHERE id = ?1",
                [user_id],
                |row| row.get(0),
            )
            .optional()
            .map(|value| value.flatten())
            .map_err(Into::into)
    }

    /// Guarda el identificador WebAuthn del usuario si aún no existe.
    pub fn set_webauthn_user_id(&self, user_id: i64, value: &str) -> Result<(), StorageError> {
        self.conn.execute(
            "UPDATE usuarios SET webauthn_user_id = ?1
             WHERE id = ?2 AND webauthn_user_id IS NULL",
            params![value, user_id],
        )?;
        Ok(())
    }

    /// Huellas registradas de un usuario (nunca se exponen fuera del servidor).
    pub fn list_passkeys(&self, user_id: i64) -> Result<Vec<StoredPasskey>, StorageError> {
        let mut statement = self.conn.prepare(
            "SELECT id, credential_id, passkey_json, name, counter,
                    created_at, last_used_at
             FROM passkeys WHERE user_id = ?1 ORDER BY id",
        )?;
        let rows = statement.query_map([user_id], |row| {
            Ok(StoredPasskey {
                id: row.get(0)?,
                credential_id: row.get(1)?,
                passkey_json: row.get(2)?,
                name: row.get(3)?,
                counter: row.get(4)?,
                created_at: row.get(5)?,
                last_used_at: row.get(6)?,
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Número de huellas del usuario (decide si la sesión se bloquea).
    pub fn count_passkeys(&self, user_id: i64) -> Result<i64, StorageError> {
        self.conn
            .query_row(
                "SELECT COUNT(*) FROM passkeys WHERE user_id = ?1",
                [user_id],
                |row| row.get(0),
            )
            .map_err(Into::into)
    }

    /// Registra una huella nueva. El `credential_id` es único global.
    pub fn add_passkey(
        &self,
        user_id: i64,
        credential_id: &str,
        passkey_json: &str,
        name: &str,
        counter: i64,
        now: NaiveDateTime,
    ) -> Result<i64, StorageError> {
        self.conn.execute(
            "INSERT INTO passkeys
             (user_id, credential_id, passkey_json, name, counter, created_at)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
            params![
                user_id,
                credential_id,
                passkey_json,
                truncate(name, 60),
                counter,
                format_dt(now)
            ],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    /// Elimina una huella del propio usuario.
    pub fn delete_passkey(&self, user_id: i64, id: i64) -> Result<bool, StorageError> {
        let deleted = self.conn.execute(
            "DELETE FROM passkeys WHERE id = ?1 AND user_id = ?2",
            params![id, user_id],
        )?;
        Ok(deleted > 0)
    }

    /// Actualiza la credencial tras una autenticación correcta (contador
    /// anti-clonación y fecha de último uso).
    pub fn update_passkey_use(
        &self,
        id: i64,
        passkey_json: &str,
        counter: i64,
        now: NaiveDateTime,
    ) -> Result<(), StorageError> {
        self.conn.execute(
            "UPDATE passkeys SET passkey_json = ?1, counter = ?2, last_used_at = ?3
             WHERE id = ?4",
            params![passkey_json, counter, format_dt(now), id],
        )?;
        Ok(())
    }

    // ---------------------------------------------------------------------
    // Sesiones
    // ---------------------------------------------------------------------

    /// Crea una sesión y devuelve su ID.
    pub fn create_session(&self, session: &NewSession) -> Result<i64, StorageError> {
        self.conn.execute(
            "INSERT INTO active_sessions
             (user_id, session_token, ip_address, user_agent, created_at,
              last_seen, is_active, remember_me, expires_at)
             VALUES (?1, ?2, ?3, ?4, ?5, ?5, 1, ?6, ?7)",
            params![
                session.user_id.to_string(),
                session.token_hash,
                session.ip_address,
                session.user_agent,
                format_dt(session.now),
                i64::from(session.remember_me),
                format_dt(session.expires_at),
            ],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    /// Busca una sesión válida por hash de token (activa, no expirada y con
    /// actividad posterior al corte de inactividad).
    pub fn find_valid_session(
        &self,
        token_hash: &str,
        now: NaiveDateTime,
        idle_cutoff: NaiveDateTime,
    ) -> Result<Option<SessionRecord>, StorageError> {
        self.conn
            .query_row(
                "SELECT id, user_id, last_seen, expires_at, ip_address, user_agent,
                        remember_me, unlocked_until
                 FROM active_sessions
                 WHERE session_token = ?1 AND is_active = 1
                   AND expires_at IS NOT NULL AND expires_at > ?2
                   AND (remember_me = 1 OR last_seen > ?3)",
                params![token_hash, format_dt(now), format_dt(idle_cutoff)],
                |row| {
                    Ok(SessionRecord {
                        id: row.get(0)?,
                        user_id: row.get(1)?,
                        last_seen: row.get(2)?,
                        expires_at: row.get(3)?,
                        ip_address: row.get::<_, Option<String>>(4)?.unwrap_or_default(),
                        user_agent: row.get::<_, Option<String>>(5)?.unwrap_or_default(),
                        remember_me: row.get::<_, Option<i64>>(6)?.unwrap_or(0) != 0,
                        unlocked_until: row.get(7)?,
                    })
                },
            )
            .optional()
            .map_err(Into::into)
    }

    /// Actualiza la última actividad de la sesión y, si hay huellas, hasta
    /// cuándo queda desbloqueada (ventana deslizante de inactividad).
    pub fn touch_session(
        &self,
        session_id: i64,
        now: NaiveDateTime,
        unlocked_until: Option<NaiveDateTime>,
        renewed_expiry: Option<NaiveDateTime>,
    ) -> Result<(), StorageError> {
        self.conn.execute(
            "UPDATE active_sessions
             SET last_seen = ?1, unlocked_until = COALESCE(?2, unlocked_until),
                 expires_at = COALESCE(?4, expires_at)
             WHERE id = ?3 AND is_active = 1",
            params![
                format_dt(now),
                unlocked_until.map(format_dt),
                session_id,
                renewed_expiry.map(format_dt)
            ],
        )?;
        Ok(())
    }

    /// Marca la sesión como desbloqueada hasta una fecha (tras la huella o la
    /// contraseña).
    pub fn set_session_unlocked(
        &self,
        session_id: i64,
        unlocked_until: NaiveDateTime,
    ) -> Result<(), StorageError> {
        self.conn.execute(
            "UPDATE active_sessions SET unlocked_until = ?1 WHERE id = ?2",
            params![format_dt(unlocked_until), session_id],
        )?;
        Ok(())
    }

    /// Revoca una sesión por ID.
    pub fn revoke_session(&self, session_id: i64) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE active_sessions SET is_active = 0 WHERE id = ?1 AND is_active = 1",
            [session_id],
        )?;
        Ok(changed > 0)
    }

    /// Revoca la sesión identificada por hash de token.
    pub fn revoke_by_token(&self, token_hash: &str) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE active_sessions SET is_active = 0
             WHERE session_token = ?1 AND is_active = 1",
            [token_hash],
        )?;
        Ok(changed > 0)
    }

    /// Revoca todas las sesiones de un usuario salvo el token indicado.
    pub fn revoke_user_sessions(
        &self,
        user_id: i64,
        keep_token_hash: Option<&str>,
    ) -> Result<usize, StorageError> {
        let changed = match keep_token_hash {
            Some(token) => self.conn.execute(
                "UPDATE active_sessions SET is_active = 0
                 WHERE user_id = ?1 AND is_active = 1 AND session_token != ?2",
                params![user_id.to_string(), token],
            )?,
            None => self.conn.execute(
                "UPDATE active_sessions SET is_active = 0
                 WHERE user_id = ?1 AND is_active = 1",
                [user_id.to_string()],
            )?,
        };
        Ok(changed)
    }

    /// Revoca todas las sesiones activas del usuario excepto la sesión actual
    /// identificada por `keep_session_id` (PAS-04).
    pub fn revoke_other_sessions(
        &self,
        user_id: i64,
        keep_session_id: i64,
    ) -> Result<usize, StorageError> {
        let changed = self.conn.execute(
            "UPDATE active_sessions SET is_active = 0
             WHERE user_id = ?1 AND is_active = 1 AND id != ?2",
            params![user_id.to_string(), keep_session_id],
        )?;
        Ok(changed)
    }

    /// Revoca todas las sesiones activas excepto la indicada (la actual).
    /// Con `user_id` solo las de ese usuario; sin él, de todo el sistema.
    pub fn revoke_sessions_except(
        &self,
        user_id: Option<i64>,
        keep_session_id: i64,
    ) -> Result<usize, StorageError> {
        let changed = match user_id {
            Some(user_id) => self.conn.execute(
                "UPDATE active_sessions SET is_active = 0
                 WHERE is_active = 1 AND id != ?2 AND user_id = ?1",
                params![user_id.to_string(), keep_session_id],
            )?,
            None => self.conn.execute(
                "UPDATE active_sessions SET is_active = 0
                 WHERE is_active = 1 AND id != ?1",
                [keep_session_id],
            )?,
        };
        Ok(changed)
    }

    /// Borra sesiones inactivas o expiradas (retención controlada).
    pub fn cleanup_sessions(&self, now: NaiveDateTime) -> Result<usize, StorageError> {
        let deleted = self.conn.execute(
            "DELETE FROM active_sessions
             WHERE is_active = 0 OR (expires_at IS NOT NULL AND expires_at <= ?1)",
            [format_dt(now)],
        )?;
        Ok(deleted)
    }

    /// Sesiones activas para el panel de administración.
    pub fn list_active_sessions(
        &self,
        now: NaiveDateTime,
    ) -> Result<Vec<SessionRecord>, StorageError> {
        let mut stmt = self.conn.prepare(
            "SELECT id, user_id, last_seen, expires_at, ip_address, user_agent,
                    remember_me, unlocked_until
             FROM active_sessions
             WHERE is_active = 1 AND expires_at IS NOT NULL AND expires_at > ?1
             ORDER BY last_seen DESC",
        )?;
        let rows = stmt.query_map([format_dt(now)], |row| {
            Ok(SessionRecord {
                id: row.get(0)?,
                user_id: row.get(1)?,
                last_seen: row.get(2)?,
                expires_at: row.get(3)?,
                ip_address: row.get::<_, Option<String>>(4)?.unwrap_or_default(),
                user_agent: row.get::<_, Option<String>>(5)?.unwrap_or_default(),
                remember_me: row.get::<_, Option<i64>>(6)?.unwrap_or(0) != 0,
                unlocked_until: row.get(7)?,
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    // ---------------------------------------------------------------------
    // Auditoría de seguridad
    // ---------------------------------------------------------------------

    /// Registra un evento de seguridad (login, 2FA, administración...).
    /// Los textos se truncan para no crecer sin límite y el evento se
    /// encadena por HMAC con el anterior (SEC-07).
    pub fn log_security_event(&self, event: &SecurityLogEntry) -> Result<(), StorageError> {
        let action = truncate(&event.action, 80);
        let ip = truncate(&event.ip_address, 64);
        let agent = truncate(&event.user_agent, 300);
        let details = truncate(&event.details, 500);
        let timestamp = format_dt(event.timestamp);
        self.conn.execute(
            "INSERT INTO security_logs
             (user_id, action, ip_address, user_agent, success, details, timestamp,
              prev_hmac, hmac)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7,
                     (SELECT hmac FROM security_logs ORDER BY id DESC LIMIT 1),
                     AUDIT_HMAC(
                       COALESCE((SELECT hmac FROM security_logs ORDER BY id DESC LIMIT 1), '')
                       || '|' || COALESCE(CAST(?1 AS TEXT),'') || '|' || ?2 || '|'
                       || COALESCE(?3,'') || '|' || COALESCE(?4,'') || '|'
                       || CAST(?5 AS TEXT) || '|' || COALESCE(?6,'') || '|'
                       || COALESCE(CAST(?7 AS TEXT),'')))",
            params![
                event.user_id,
                action,
                ip,
                agent,
                i64::from(event.success),
                details,
                timestamp,
            ],
        )?;
        crate::db::update_audit_checkpoint(self.conn, "security_logs")?;
        Ok(())
    }

    /// Elimina eventos de seguridad anteriores a `days` días y actualiza el
    /// checkpoint firmado de la cadena HMAC (SEC-07).
    pub fn cleanup_security_logs(
        &self,
        days: i64,
        today: chrono::NaiveDate,
    ) -> Result<usize, StorageError> {
        let cutoff = today - chrono::Duration::days(days.max(0));
        let deleted = self.conn.execute(
            "DELETE FROM security_logs WHERE date(timestamp) < date(?1)",
            [cutoff.to_string()],
        )?;
        if deleted > 0 {
            crate::db::update_audit_checkpoint(self.conn, "security_logs")?;
        }
        Ok(deleted)
    }

    /// Eventos de seguridad recientes (para administración).
    pub fn recent_security_events(&self, limit: i64) -> Result<Vec<SecurityEvent>, StorageError> {
        let mut statement = self.conn.prepare(
            "SELECT id, user_id, action, COALESCE(ip_address, ''),
                    success, COALESCE(details, ''), COALESCE(timestamp, '')
             FROM security_logs ORDER BY id DESC LIMIT ?1",
        )?;
        let rows = statement.query_map([limit.clamp(1, 1000)], |row| {
            Ok(SecurityEvent {
                id: row.get(0)?,
                user_id: row.get(1)?,
                action: row.get(2)?,
                ip_address: row.get(3)?,
                success: row.get::<_, Option<i64>>(4)?.unwrap_or(0) != 0,
                details: row.get(5)?,
                timestamp: row.get(6)?,
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    // ---------------------------------------------------------------------
    // Rate limiting persistente
    // ---------------------------------------------------------------------

    /// Registra un evento de rate limit y devuelve cuántos hay desde `since`.
    pub fn record_rate_event(
        &self,
        identifier: &str,
        endpoint: &str,
        now_epoch: f64,
        since_epoch: f64,
    ) -> Result<i64, StorageError> {
        self.conn.execute(
            "INSERT INTO rate_limit_events (identifier, endpoint, created_at)
             VALUES (?1, ?2, ?3)",
            params![identifier, endpoint, now_epoch],
        )?;
        self.count_rate_events(identifier, endpoint, since_epoch)
    }

    /// Cuenta eventos de rate limit en la ventana.
    pub fn count_rate_events(
        &self,
        identifier: &str,
        endpoint: &str,
        since_epoch: f64,
    ) -> Result<i64, StorageError> {
        self.conn
            .query_row(
                "SELECT COUNT(*) FROM rate_limit_events
                 WHERE identifier = ?1 AND endpoint = ?2 AND created_at >= ?3",
                params![identifier, endpoint, since_epoch],
                |row| row.get(0),
            )
            .map_err(Into::into)
    }

    /// Elimina los eventos de rate limit de un identificador (por ejemplo,
    /// tras un login correcto, para no penalizar al usuario legítimo).
    pub fn clear_rate_events(
        &self,
        identifier: &str,
        endpoint: &str,
    ) -> Result<usize, StorageError> {
        let deleted = self.conn.execute(
            "DELETE FROM rate_limit_events WHERE identifier = ?1 AND endpoint = ?2",
            params![identifier, endpoint],
        )?;
        Ok(deleted)
    }

    /// Limpia eventos antiguos de rate limiting.
    pub fn cleanup_rate_events(&self, before_epoch: f64) -> Result<usize, StorageError> {
        let deleted = self.conn.execute(
            "DELETE FROM rate_limit_events WHERE created_at < ?1",
            [before_epoch],
        )?;
        Ok(deleted)
    }

    // ---------------------------------------------------------------------
    // Desafíos pendientes de segundo factor
    // ---------------------------------------------------------------------

    /// Guarda un desafío pendiente (entre contraseña válida y TOTP).
    pub fn create_pending_2fa(
        &self,
        token_hash: &str,
        user_id: i64,
        remember: bool,
        now: NaiveDateTime,
        expires_at: NaiveDateTime,
    ) -> Result<(), StorageError> {
        self.conn.execute(
            "INSERT INTO pending_2fa (token_hash, user_id, remember, created_at, expires_at)
             VALUES (?1, ?2, ?3, ?4, ?5)",
            params![
                token_hash,
                user_id,
                i64::from(remember),
                format_dt(now),
                format_dt(expires_at)
            ],
        )?;
        Ok(())
    }

    /// Recupera un desafío pendiente válido.
    pub fn get_pending_2fa(
        &self,
        token_hash: &str,
        now: NaiveDateTime,
    ) -> Result<Option<PendingTwoFactor>, StorageError> {
        self.conn
            .query_row(
                "SELECT id, user_id, remember, attempts FROM pending_2fa
                 WHERE token_hash = ?1 AND expires_at > ?2",
                params![token_hash, format_dt(now)],
                |row| {
                    Ok(PendingTwoFactor {
                        id: row.get(0)?,
                        user_id: row.get(1)?,
                        remember: row.get::<_, i64>(2)? != 0,
                        attempts: row.get(3)?,
                    })
                },
            )
            .optional()
            .map_err(Into::into)
    }

    /// Suma un intento fallido al desafío y devuelve el total.
    pub fn fail_pending_2fa(&self, id: i64) -> Result<i64, StorageError> {
        self.conn.execute(
            "UPDATE pending_2fa SET attempts = attempts + 1 WHERE id = ?1",
            [id],
        )?;
        self.conn
            .query_row(
                "SELECT attempts FROM pending_2fa WHERE id = ?1",
                [id],
                |row| row.get(0),
            )
            .map_err(Into::into)
    }

    /// Elimina un desafío (éxito o bloqueo).
    pub fn delete_pending_2fa(&self, id: i64) -> Result<(), StorageError> {
        self.conn
            .execute("DELETE FROM pending_2fa WHERE id = ?1", [id])?;
        Ok(())
    }

    /// Limpia desafíos expirados.
    pub fn cleanup_pending_2fa(&self, now: NaiveDateTime) -> Result<usize, StorageError> {
        let deleted = self.conn.execute(
            "DELETE FROM pending_2fa WHERE expires_at <= ?1",
            [format_dt(now)],
        )?;
        Ok(deleted)
    }

    // ---------------------------------------------------------------------
    // Segundo factor
    // ---------------------------------------------------------------------

    /// Guarda un secreto TOTP cifrado (pendiente de verificación) y los hashes
    /// de los códigos de respaldo.
    pub fn store_totp_setup(
        &self,
        user_id: i64,
        encrypted_secret: &str,
        backup_hashes_json: &str,
    ) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE usuarios SET totp_secret = ?1, totp_backup_codes = ?2,
                totp_enabled = 0, totp_verified_at = NULL
             WHERE id = ?3",
            params![encrypted_secret, backup_hashes_json, user_id],
        )?;
        Ok(changed > 0)
    }

    /// Activa 2FA tras verificar el primer código.
    pub fn enable_totp(&self, user_id: i64, now: NaiveDateTime) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE usuarios SET totp_enabled = 1, totp_verified_at = ?1
             WHERE id = ?2 AND totp_secret IS NOT NULL",
            params![format_dt(now), user_id],
        )?;
        Ok(changed > 0)
    }

    /// Desactiva 2FA y borra secretos y códigos.
    pub fn disable_totp(&self, user_id: i64) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE usuarios SET totp_secret = NULL, totp_enabled = 0,
                totp_backup_codes = NULL, totp_verified_at = NULL,
                totp_last_used_at = NULL
             WHERE id = ?1",
            [user_id],
        )?;
        Ok(changed > 0)
    }

    /// Reemplaza los hashes de códigos de respaldo.
    pub fn set_backup_codes(&self, user_id: i64, hashes_json: &str) -> Result<(), StorageError> {
        self.conn.execute(
            "UPDATE usuarios SET totp_backup_codes = ?1 WHERE id = ?2",
            params![hashes_json, user_id],
        )?;
        Ok(())
    }

    /// Marca el intervalo TOTP como usado de forma atómica (anti-replay).
    /// Devuelve `false` si ese intervalo ya se había usado.
    pub fn claim_totp_counter(&self, user_id: i64, counter: u64) -> Result<bool, StorageError> {
        let counter = counter as i64;
        let changed = self.conn.execute(
            "UPDATE usuarios SET totp_last_used_at = ?1
             WHERE id = ?2 AND (totp_last_used_at IS NULL OR totp_last_used_at < ?1)",
            params![counter, user_id],
        )?;
        Ok(changed > 0)
    }
}

/// Desafío de segundo factor pendiente.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PendingTwoFactor {
    pub id: i64,
    pub user_id: i64,
    pub remember: bool,
    pub attempts: i64,
}

/// Evento de seguridad a registrar.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SecurityLogEntry {
    pub action: String,
    pub user_id: Option<i64>,
    pub ip_address: String,
    pub user_agent: String,
    pub success: bool,
    pub details: String,
    pub timestamp: NaiveDateTime,
}

impl SecurityLogEntry {
    pub fn new(action: impl Into<String>, timestamp: NaiveDateTime) -> Self {
        Self {
            action: action.into(),
            user_id: None,
            ip_address: String::new(),
            user_agent: String::new(),
            success: true,
            details: String::new(),
            timestamp,
        }
    }
}

fn truncate(text: &str, max: usize) -> String {
    text.chars().take(max).collect()
}

/// Evento de seguridad registrado.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SecurityEvent {
    pub id: i64,
    pub user_id: Option<i64>,
    pub action: String,
    pub ip_address: String,
    pub success: bool,
    pub details: String,
    pub timestamp: String,
}

/// Usuario resumido para el panel de administración.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AdminUser {
    pub id: i64,
    pub username: String,
    pub is_active: bool,
    pub totp_enabled: bool,
    pub is_admin: bool,
    pub last_login: Option<String>,
}
