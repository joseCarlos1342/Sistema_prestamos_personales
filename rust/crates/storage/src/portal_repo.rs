//! Persistencia de identidad de clientes (celular WhatsApp + alias privado),
//! enlaces y sesiones aisladas del portal PWA y solicitudes de crédito.

use chrono::NaiveDateTime;
use rusqlite::{Connection, OptionalExtension, params};

use crate::error::StorageError;

/// Resumen liviano de identidad para el directorio de clientes.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct IdentitySummary {
    pub phone: Option<String>,
    pub alias: String,
    pub portal_enabled: bool,
}

/// Datos mínimos de contacto para recordatorios por WhatsApp o push de cliente.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReminderContact {
    pub client_id: i64,
    pub phone: Option<String>,
    pub portal_token: Option<String>,
    pub portal_enabled: bool,
}

/// Convierte un teléfono normalizado en dígitos listos para `https://wa.me/<digits>`.
pub fn whatsapp_digits(phone: &str) -> String {
    let digits: String = phone.chars().filter(|c| c.is_ascii_digit()).collect();
    if digits.len() == 10 && digits.starts_with('3') {
        format!("57{digits}")
    } else {
        digits
    }
}

/// Datos de identidad y acceso al portal PWA de un cliente.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ClientIdentity {
    pub client_id: i64,
    pub client_name: String,
    pub phone: Option<String>,
    pub alias: String,
    pub portal_token: Option<String>,
    pub portal_enabled: bool,
    pub has_custom_pin: bool,
    pub portal_last_access: Option<String>,
}

impl ClientIdentity {
    /// Últimos 4 dígitos del teléfono si está registrado (verificación por
    /// defecto cuando el cliente aún no ha configurado PIN propio).
    pub fn phone_last4(&self) -> Option<&str> {
        let phone = self.phone.as_deref()?;
        if phone.len() >= 4 {
            Some(&phone[phone.len() - 4..])
        } else {
            None
        }
    }

    /// Número en formato internacional para enlace `wa.me/` (Colombia `+57` si
    /// son 10 dígitos móviles iniciando en `3`).
    pub fn whatsapp_digits(&self) -> Option<String> {
        let phone = self.phone.as_deref()?;
        if phone.len() == 10 && phone.starts_with('3') {
            Some(format!("57{phone}"))
        } else {
            Some(phone.to_string())
        }
    }
}

/// Solicitud de préstamo enviada por un cliente desde su PWA.
#[derive(Debug, Clone, PartialEq)]
pub struct LoanRequest {
    pub id: i64,
    pub client_id: i64,
    pub client_name: String,
    pub client_phone: Option<String>,
    pub amount: f64,
    pub installments: i64,
    pub frequency: String,
    pub reason: String,
    pub score_at_request: i32,
    pub limit_at_request: f64,
    pub status: String,
    pub admin_notes: String,
    pub created_loan_id: Option<i64>,
    pub created_at: String,
    pub resolved_at: Option<String>,
}

/// Entrada para crear una nueva solicitud de crédito.
#[derive(Debug, Clone)]
pub struct NewLoanRequest {
    pub client_id: i64,
    pub amount: f64,
    pub installments: i64,
    pub frequency: String,
    pub reason: String,
    pub score_at_request: i32,
    pub limit_at_request: f64,
    pub created_at: NaiveDateTime,
}

/// Normaliza un número de celular (WhatsApp): extrae dígitos y estandariza
/// celulares colombianos `+57 3XX...` a 10 dígitos (`3XXXXXXXXX`).
pub fn normalize_phone(raw: &str) -> Result<Option<String>, StorageError> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Ok(None);
    }
    let digits: String = trimmed.chars().filter(|c| c.is_ascii_digit()).collect();
    let normalized = if digits.len() == 12 && digits.starts_with("573") {
        digits[2..].to_string()
    } else {
        digits
    };
    if !(7..=15).contains(&normalized.len()) {
        return Err(StorageError::Conflict(
            "El celular debe tener entre 7 y 15 dígitos (ej. 3001234567).".into(),
        ));
    }
    Ok(Some(normalized))
}

/// Repositorio de identidad, portal PWA y solicitudes de crédito.
pub struct PortalRepository<'a> {
    conn: &'a Connection,
}

impl<'a> PortalRepository<'a> {
    pub fn new(conn: &'a Connection) -> Self {
        Self { conn }
    }

    fn map_identity(row: &rusqlite::Row<'_>) -> rusqlite::Result<(ClientIdentity, Option<String>)> {
        let pin_hash: Option<String> = row.get(6)?;
        let identity = ClientIdentity {
            client_id: row.get(0)?,
            client_name: row.get(1)?,
            phone: row
                .get::<_, Option<String>>(2)?
                .filter(|v| !v.trim().is_empty()),
            alias: row.get::<_, Option<String>>(3)?.unwrap_or_default(),
            portal_token: row
                .get::<_, Option<String>>(4)?
                .filter(|v| !v.trim().is_empty()),
            portal_enabled: row.get::<_, Option<i64>>(5)?.unwrap_or(0) != 0,
            has_custom_pin: pin_hash.as_deref().is_some_and(|v| !v.is_empty()),
            portal_last_access: row.get(7)?,
        };
        Ok((identity, pin_hash))
    }

    /// Carga identidad y estado del portal para un cliente por ID.
    pub fn identity(&self, client_id: i64) -> Result<Option<ClientIdentity>, StorageError> {
        let row = self
            .conn
            .query_row(
                "SELECT id, nombre, telefono, alias, portal_token, portal_enabled,
                        portal_pin_hash, portal_last_access
                 FROM clientes WHERE id = ?1",
                [client_id],
                Self::map_identity,
            )
            .optional()?;
        Ok(row.map(|(identity, _)| identity))
    }

    /// Busca un cliente con portal habilitado a partir de su token privado.
    /// Devuelve `(identidad, portal_pin_hash)`.
    pub fn active_by_token(
        &self,
        token: &str,
    ) -> Result<Option<(ClientIdentity, Option<String>)>, StorageError> {
        if token.trim().is_empty() {
            return Ok(None);
        }
        self.conn
            .query_row(
                "SELECT id, nombre, telefono, alias, portal_token, portal_enabled,
                        portal_pin_hash, portal_last_access
                 FROM clientes
                 WHERE portal_token = ?1 AND portal_enabled = 1",
                [token],
                Self::map_identity,
            )
            .optional()
            .map_err(Into::into)
    }

    /// Actualiza celular WhatsApp (único) y alias privado de un cliente.
    pub fn update_identity(
        &self,
        client_id: i64,
        phone: Option<&str>,
        alias: &str,
    ) -> Result<(), StorageError> {
        let normalized_phone = match phone {
            Some(raw) => normalize_phone(raw)?,
            None => None,
        };
        if let Some(ref number) = normalized_phone {
            let owner: Option<String> = self
                .conn
                .query_row(
                    "SELECT nombre FROM clientes WHERE telefono = ?1 AND id <> ?2 LIMIT 1",
                    params![number, client_id],
                    |row| row.get(0),
                )
                .optional()?;
            if let Some(other) = owner {
                return Err(StorageError::Conflict(format!(
                    "Ese número de celular ya está registrado para el cliente '{other}'."
                )));
            }
        }
        let clean_alias: String = alias.trim().chars().take(120).collect();
        self.conn.execute(
            "UPDATE clientes SET telefono = ?1, alias = ?2 WHERE id = ?3",
            params![normalized_phone, clean_alias, client_id],
        )?;
        Ok(())
    }

    /// Habilita el portal del cliente. Si ya tenía token lo conserva (para no
    /// romper PWAs instaladas); si no, guarda `candidate_token`.
    pub fn enable_portal(
        &self,
        client_id: i64,
        candidate_token: &str,
    ) -> Result<String, StorageError> {
        let existing: Option<String> = self
            .conn
            .query_row(
                "SELECT portal_token FROM clientes WHERE id = ?1",
                [client_id],
                |row| row.get::<_, Option<String>>(0),
            )
            .optional()?
            .flatten()
            .filter(|v| !v.is_empty());
        let token = existing.unwrap_or_else(|| candidate_token.to_string());
        self.conn.execute(
            "UPDATE clientes SET portal_token = ?1, portal_enabled = 1 WHERE id = ?2",
            params![&token, client_id],
        )?;
        Ok(token)
    }

    /// Rota el token privado del cliente y revoca todas sus sesiones activas
    /// del portal (el enlace anterior deja de funcionar al instante).
    pub fn rotate_token(&self, client_id: i64, new_token: &str) -> Result<(), StorageError> {
        let tx = self.conn.unchecked_transaction()?;
        tx.execute(
            "UPDATE clientes SET portal_token = ?1, portal_enabled = 1 WHERE id = ?2",
            params![new_token, client_id],
        )?;
        tx.execute(
            "UPDATE portal_sessions SET is_active = 0 WHERE cliente_id = ?1",
            [client_id],
        )?;
        tx.commit()?;
        Ok(())
    }

    /// Desactiva el portal del cliente y cierra todas sus sesiones activas.
    pub fn disable_portal(&self, client_id: i64) -> Result<(), StorageError> {
        let tx = self.conn.unchecked_transaction()?;
        tx.execute(
            "UPDATE clientes SET portal_enabled = 0 WHERE id = ?1",
            [client_id],
        )?;
        tx.execute(
            "UPDATE portal_sessions SET is_active = 0 WHERE cliente_id = ?1",
            [client_id],
        )?;
        tx.commit()?;
        Ok(())
    }

    /// Guarda o borra (`None`) el hash del PIN personalizado del portal.
    pub fn set_pin_hash(&self, client_id: i64, pin_hash: Option<&str>) -> Result<(), StorageError> {
        self.conn.execute(
            "UPDATE clientes SET portal_pin_hash = ?1 WHERE id = ?2",
            params![pin_hash, client_id],
        )?;
        Ok(())
    }

    /// Registra la última fecha de acceso al portal.
    pub fn touch_access(&self, client_id: i64, now: NaiveDateTime) -> Result<(), StorageError> {
        self.conn.execute(
            "UPDATE clientes SET portal_last_access = ?1 WHERE id = ?2",
            params![now.format("%Y-%m-%d %H:%M:%S").to_string(), client_id],
        )?;
        Ok(())
    }

    /// Crea una sesión verificada aislada para el portal del cliente.
    pub fn create_session(
        &self,
        client_id: i64,
        token_hash: &str,
        ip: &str,
        user_agent: &str,
        now: NaiveDateTime,
        expires_at: NaiveDateTime,
    ) -> Result<i64, StorageError> {
        self.conn.execute(
            "INSERT INTO portal_sessions
             (cliente_id, token_hash, ip_address, user_agent, created_at, expires_at, is_active)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, 1)",
            params![
                client_id,
                token_hash,
                ip,
                user_agent,
                now.format("%Y-%m-%d %H:%M:%S").to_string(),
                expires_at.format("%Y-%m-%d %H:%M:%S").to_string(),
            ],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    /// Comprueba si la sesión del portal es válida y pertenece a `client_id`.
    pub fn is_session_valid(
        &self,
        client_id: i64,
        token_hash: &str,
        now: NaiveDateTime,
    ) -> Result<bool, StorageError> {
        let now_str = now.format("%Y-%m-%d %H:%M:%S").to_string();
        let valid: i64 = self.conn.query_row(
            "SELECT COUNT(*) FROM portal_sessions
             WHERE cliente_id = ?1 AND token_hash = ?2
               AND is_active = 1 AND expires_at > ?3",
            params![client_id, token_hash, now_str],
            |row| row.get(0),
        )?;
        Ok(valid > 0)
    }

    /// Revoca una sesión puntual del portal.
    pub fn revoke_session(&self, token_hash: &str) -> Result<(), StorageError> {
        self.conn.execute(
            "UPDATE portal_sessions SET is_active = 0 WHERE token_hash = ?1",
            [token_hash],
        )?;
        Ok(())
    }

    /// Revoca todas las demás sesiones activas del cliente salvo la actual
    /// (por ejemplo, al cambiar el PIN de acceso).
    pub fn revoke_other_sessions(
        &self,
        client_id: i64,
        keep_token_hash: &str,
    ) -> Result<usize, StorageError> {
        let count = self.conn.execute(
            "UPDATE portal_sessions
             SET is_active = 0
             WHERE cliente_id = ?1 AND token_hash <> ?2 AND is_active = 1",
            params![client_id, keep_token_hash],
        )?;
        Ok(count)
    }

    /// Registra una solicitud de crédito enviada desde la PWA del cliente.
    pub fn create_request(&self, req: &NewLoanRequest) -> Result<i64, StorageError> {
        self.conn.execute(
            "INSERT INTO solicitudes_credito
             (cliente_id, monto_solicitado, cuotas_solicitadas, frecuencia, motivo,
              puntaje_al_solicitar, cupo_al_solicitar, estado, created_at)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, 'pendiente', ?8)",
            params![
                req.client_id,
                req.amount,
                req.installments,
                req.frequency,
                req.reason,
                req.score_at_request,
                req.limit_at_request,
                req.created_at.format("%Y-%m-%d %H:%M:%S").to_string(),
            ],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    /// Indica si el cliente ya tiene una solicitud pendiente de revisión.
    pub fn has_pending_request(&self, client_id: i64) -> Result<bool, StorageError> {
        let count: i64 = self.conn.query_row(
            "SELECT COUNT(*) FROM solicitudes_credito
             WHERE cliente_id = ?1 AND estado = 'pendiente'",
            [client_id],
            |row| row.get(0),
        )?;
        Ok(count > 0)
    }

    /// Cuenta total de solicitudes pendientes (para el badge en administración).
    pub fn count_pending_requests(&self) -> Result<i64, StorageError> {
        self.conn
            .query_row(
                "SELECT COUNT(*) FROM solicitudes_credito WHERE estado = 'pendiente'",
                [],
                |row| row.get(0),
            )
            .map_err(Into::into)
    }

    fn map_request(row: &rusqlite::Row<'_>) -> rusqlite::Result<LoanRequest> {
        Ok(LoanRequest {
            id: row.get(0)?,
            client_id: row.get(1)?,
            client_name: row.get(2)?,
            client_phone: row.get(3)?,
            amount: row.get(4)?,
            installments: row.get(5)?,
            frequency: row.get(6)?,
            reason: row.get::<_, Option<String>>(7)?.unwrap_or_default(),
            score_at_request: row.get::<_, Option<i64>>(8)?.unwrap_or(500) as i32,
            limit_at_request: row.get::<_, Option<f64>>(9)?.unwrap_or(0.0),
            status: row.get(10)?,
            admin_notes: row.get::<_, Option<String>>(11)?.unwrap_or_default(),
            created_loan_id: row.get(12)?,
            created_at: row.get(13)?,
            resolved_at: row.get(14)?,
        })
    }

    /// Obtiene una solicitud por ID.
    pub fn get_request(&self, id: i64) -> Result<Option<LoanRequest>, StorageError> {
        self.conn
            .query_row(
                "SELECT s.id, s.cliente_id, c.nombre, c.telefono, s.monto_solicitado,
                        s.cuotas_solicitadas, s.frecuencia, s.motivo, s.puntaje_al_solicitar,
                        s.cupo_al_solicitar, s.estado, s.notas_admin, s.prestamo_creado_id,
                        s.created_at, s.resolved_at
                 FROM solicitudes_credito s
                 JOIN clientes c ON c.id = s.cliente_id
                 WHERE s.id = ?1",
                [id],
                Self::map_request,
            )
            .optional()
            .map_err(Into::into)
    }

    /// Lista solicitudes de un cliente (más recientes primero).
    pub fn list_requests_by_client(
        &self,
        client_id: i64,
        limit: i64,
    ) -> Result<Vec<LoanRequest>, StorageError> {
        let mut stmt = self.conn.prepare(
            "SELECT s.id, s.cliente_id, c.nombre, c.telefono, s.monto_solicitado,
                    s.cuotas_solicitadas, s.frecuencia, s.motivo, s.puntaje_al_solicitar,
                    s.cupo_al_solicitar, s.estado, s.notas_admin, s.prestamo_creado_id,
                    s.created_at, s.resolved_at
             FROM solicitudes_credito s
             JOIN clientes c ON c.id = s.cliente_id
             WHERE s.cliente_id = ?1
             ORDER BY s.id DESC LIMIT ?2",
        )?;
        let rows = stmt.query_map(params![client_id, limit.max(1)], Self::map_request)?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Lista solicitudes globales (opcionalmente filtradas por estado).
    pub fn list_requests(
        &self,
        status: Option<&str>,
        limit: i64,
    ) -> Result<Vec<LoanRequest>, StorageError> {
        let mut results = Vec::new();
        match status {
            Some(status) => {
                let mut stmt = self.conn.prepare(
                    "SELECT s.id, s.cliente_id, c.nombre, c.telefono, s.monto_solicitado,
                            s.cuotas_solicitadas, s.frecuencia, s.motivo, s.puntaje_al_solicitar,
                            s.cupo_al_solicitar, s.estado, s.notas_admin, s.prestamo_creado_id,
                            s.created_at, s.resolved_at
                     FROM solicitudes_credito s
                     JOIN clientes c ON c.id = s.cliente_id
                     WHERE s.estado = ?1
                     ORDER BY s.id DESC LIMIT ?2",
                )?;
                for row in stmt.query_map(params![status, limit.max(1)], Self::map_request)? {
                    results.push(row?);
                }
            }
            None => {
                let mut stmt = self.conn.prepare(
                    "SELECT s.id, s.cliente_id, c.nombre, c.telefono, s.monto_solicitado,
                            s.cuotas_solicitadas, s.frecuencia, s.motivo, s.puntaje_al_solicitar,
                            s.cupo_al_solicitar, s.estado, s.notas_admin, s.prestamo_creado_id,
                            s.created_at, s.resolved_at
                     FROM solicitudes_credito s
                     JOIN clientes c ON c.id = s.cliente_id
                     ORDER BY CASE WHEN s.estado = 'pendiente' THEN 0 ELSE 1 END, s.id DESC
                     LIMIT ?1",
                )?;
                for row in stmt.query_map([limit.max(1)], Self::map_request)? {
                    results.push(row?);
                }
            }
        }
        Ok(results)
    }

    /// Resuelve atómicamente una solicitud pendiente (`aprobada` o `rechazada`).
    pub fn resolve_request(
        &self,
        id: i64,
        new_status: &str,
        admin_notes: &str,
        created_loan_id: Option<i64>,
        resolved_at: NaiveDateTime,
    ) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE solicitudes_credito
             SET estado = ?1, notas_admin = ?2, prestamo_creado_id = ?3, resolved_at = ?4
             WHERE id = ?5 AND estado = 'pendiente'",
            params![
                new_status,
                admin_notes.trim(),
                created_loan_id,
                resolved_at.format("%Y-%m-%d %H:%M:%S").to_string(),
                id,
            ],
        )?;
        Ok(changed > 0)
    }

    /// Lista todos los clientes con su celular y alias (para desambiguar homónimos).
    pub fn identity_map(
        &self,
    ) -> Result<std::collections::HashMap<i64, IdentitySummary>, StorageError> {
        let mut stmt = self
            .conn
            .prepare("SELECT id, telefono, alias, portal_enabled FROM clientes")?;
        let mut map = std::collections::HashMap::new();
        let rows = stmt.query_map([], |row| {
            Ok((
                row.get::<_, i64>(0)?,
                IdentitySummary {
                    phone: row
                        .get::<_, Option<String>>(1)?
                        .filter(|v| !v.trim().is_empty()),
                    alias: row.get::<_, Option<String>>(2)?.unwrap_or_default(),
                    portal_enabled: row.get::<_, Option<i64>>(3)?.unwrap_or(0) != 0,
                },
            ))
        })?;
        for row in rows {
            let (id, summary) = row?;
            map.insert(id, summary);
        }
        Ok(map)
    }

    /// Mapa indexado por nombre normalizado del cliente con teléfono y portal
    /// (usado en `/alertas` para WhatsApp en 1 toque y en `loan-cli notify` para
    /// enviar recordatorios push directos a cada cliente).
    pub fn reminder_contacts(
        &self,
    ) -> Result<std::collections::HashMap<String, ReminderContact>, StorageError> {
        let mut stmt = self
            .conn
            .prepare("SELECT id, nombre, telefono, portal_token, portal_enabled FROM clientes")?;
        let mut map = std::collections::HashMap::new();
        let rows = stmt.query_map([], |row| {
            Ok((
                row.get::<_, String>(1)?,
                ReminderContact {
                    client_id: row.get(0)?,
                    phone: row
                        .get::<_, Option<String>>(2)?
                        .filter(|v| !v.trim().is_empty()),
                    portal_token: row
                        .get::<_, Option<String>>(3)?
                        .filter(|v| !v.trim().is_empty()),
                    portal_enabled: row.get::<_, Option<i64>>(4)?.unwrap_or(0) != 0,
                },
            ))
        })?;
        for row in rows {
            let (name, contact) = row?;
            let key = loan_domain::normalization::normalize_string(&name);
            map.entry(key).or_insert(contact);
        }
        Ok(map)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::client_repo::ClientRepository;
    use crate::db::Database;
    use chrono::NaiveDate;

    fn now() -> NaiveDateTime {
        NaiveDate::from_ymd_opt(2026, 12, 22)
            .unwrap()
            .and_hms_opt(12, 0, 0)
            .unwrap()
    }

    #[test]
    fn normalizes_colombian_and_international_phones() {
        assert_eq!(normalize_phone("").unwrap(), None);
        assert_eq!(
            normalize_phone("+57 300-123 4567").unwrap().as_deref(),
            Some("3001234567")
        );
        assert_eq!(
            normalize_phone("3159876543").unwrap().as_deref(),
            Some("3159876543")
        );
        assert!(normalize_phone("123").is_err());
    }

    #[test]
    fn enforces_unique_phone_and_manages_portal_lifecycle() {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        let today = now().date();
        let c1 = ClientRepository::new(db.connection())
            .get_or_create("Carlos A", today)
            .unwrap();
        let c2 = ClientRepository::new(db.connection())
            .get_or_create("Carlos B", today)
            .unwrap();
        let repo = PortalRepository::new(db.connection());

        repo.update_identity(c1, Some("+57 300 111 2233"), "Del taller")
            .unwrap();
        // El mismo celular no se puede asignar a otro cliente.
        assert!(repo.update_identity(c2, Some("3001112233"), "").is_err());

        let token = repo.enable_portal(c1, "tok_abc123").unwrap();
        assert_eq!(token, "tok_abc123");
        // Reactivar conserva el mismo token para no romper PWAs instaladas.
        assert_eq!(repo.enable_portal(c1, "tok_other").unwrap(), "tok_abc123");

        let (id, _) = repo.active_by_token("tok_abc123").unwrap().unwrap();
        assert_eq!(id.phone_last4(), Some("2233"));
        assert_eq!(id.whatsapp_digits().as_deref(), Some("573001112233"));

        repo.create_session(
            c1,
            "hash1",
            "198.51.100.1",
            "ua",
            now(),
            now() + chrono::Duration::days(30),
        )
        .unwrap();
        assert!(repo.is_session_valid(c1, "hash1", now()).unwrap());

        // Rotar token revoca sesiones previas.
        repo.rotate_token(c1, "tok_new999").unwrap();
        assert!(!repo.is_session_valid(c1, "hash1", now()).unwrap());
        assert!(repo.active_by_token("tok_abc123").unwrap().is_none());
        assert!(repo.active_by_token("tok_new999").unwrap().is_some());

        // Solicitudes de crédito.
        let req_id = repo
            .create_request(&NewLoanRequest {
                client_id: c1,
                amount: 500_000.0,
                installments: 4,
                frequency: "mensual".into(),
                reason: "Capital de trabajo".into(),
                score_at_request: 820,
                limit_at_request: 1_000_000.0,
                created_at: now(),
            })
            .unwrap();
        assert!(repo.has_pending_request(c1).unwrap());
        assert_eq!(repo.count_pending_requests().unwrap(), 1);
        assert!(
            repo.resolve_request(req_id, "aprobada", "ok", None, now())
                .unwrap()
        );
        // Resolver dos veces devuelve false (idempotente).
        assert!(
            !repo
                .resolve_request(req_id, "rechazada", "no", None, now())
                .unwrap()
        );
    }
}
