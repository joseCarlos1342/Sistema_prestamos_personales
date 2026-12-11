//! Registro de avisos push enviados (`notificaciones_enviadas`).

use rusqlite::{Connection, OptionalExtension, params};

use crate::error::StorageError;

/// Acceso a la tabla `notificaciones_enviadas`.
pub struct NotificationRepository<'a> {
    conn: &'a Connection,
}

impl<'a> NotificationRepository<'a> {
    pub fn new(conn: &'a Connection) -> Self {
        Self { conn }
    }

    /// Indica si la clave de deduplicación ya se registró.
    pub fn was_sent(&self, dedupe_key: &str) -> Result<bool, StorageError> {
        self.conn
            .query_row(
                "SELECT 1 FROM notificaciones_enviadas WHERE dedupe_key = ?1",
                [dedupe_key],
                |_| Ok(()),
            )
            .optional()
            .map(|row| row.is_some())
            .map_err(Into::into)
    }

    /// Registra un aviso enviado. Devuelve `false` si la clave ya existía
    /// (envío duplicado), sin fallar.
    pub fn mark_sent(
        &self,
        dedupe_key: &str,
        client: &str,
        kind: &str,
        amount: &str,
        sent_on: &str,
    ) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "INSERT OR IGNORE INTO notificaciones_enviadas
                 (dedupe_key, client, kind, amount, sent_on)
             VALUES (?1, ?2, ?3, ?4, ?5)",
            params![dedupe_key, client, kind, amount, sent_on],
        )?;
        Ok(changed > 0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::db::Database;

    #[test]
    fn detects_and_ignores_duplicate_keys() {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        let repo = NotificationRepository::new(db.connection());

        assert!(!repo.was_sent("Ana|2026-12-11|today").unwrap());
        assert!(
            repo.mark_sent(
                "Ana|2026-12-11|today",
                "Ana",
                "today",
                "150.00",
                "2026-12-11"
            )
            .unwrap()
        );
        assert!(repo.was_sent("Ana|2026-12-11|today").unwrap());
        // Reintento del mismo día: se ignora sin error.
        assert!(
            !repo
                .mark_sent(
                    "Ana|2026-12-11|today",
                    "Ana",
                    "today",
                    "150.00",
                    "2026-12-11"
                )
                .unwrap()
        );
        // Otro día vuelve a poder avisarse.
        assert!(
            repo.mark_sent(
                "Ana|2026-12-12|today",
                "Ana",
                "today",
                "150.00",
                "2026-12-12"
            )
            .unwrap()
        );
    }
}
