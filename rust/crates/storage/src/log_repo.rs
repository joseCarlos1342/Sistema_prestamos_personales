//! Repositorio de logs de auditoría simples (`logs`).

use chrono::NaiveDate;
use rusqlite::{Connection, OptionalExtension, params};

use crate::error::StorageError;
use crate::mappers::date_from_text;

/// Entrada del log.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LogEntry {
    pub id: i64,
    pub date: String,
    pub action: String,
    pub detail: String,
    pub data_json: Option<String>,
}

/// Acceso a la tabla `logs`.
pub struct LogRepository<'a> {
    conn: &'a Connection,
}

impl<'a> LogRepository<'a> {
    pub fn new(conn: &'a Connection) -> Self {
        Self { conn }
    }

    /// Registra una entrada y devuelve su ID.
    pub fn append(
        &self,
        action: &str,
        detail: &str,
        data_json: Option<&str>,
    ) -> Result<i64, StorageError> {
        let now = chrono::Local::now().format("%Y-%m-%d %H:%M:%S").to_string();
        let previous: Option<String> = self
            .conn
            .query_row(
                "SELECT hmac FROM logs ORDER BY id DESC LIMIT 1",
                [],
                |row| row.get(0),
            )
            .optional()?
            .flatten();
        self.conn.execute(
            "INSERT INTO logs (fecha, accion, detalle, datos_json, prev_hmac, hmac)
             VALUES (?1, ?2, ?3, ?4, ?5,
                     AUDIT_HMAC(COALESCE(?5,'') || '|' || COALESCE(CAST(?1 AS TEXT),'')
                                || '|' || ?2 || '|' || COALESCE(?3,'')
                                || '|' || COALESCE(?4,'')))",
            params![now, action, detail, data_json, previous],
        )?;
        let id = self.conn.last_insert_rowid();
        crate::db::update_audit_checkpoint(self.conn, "logs")?;
        Ok(id)
    }

    /// Entradas recientes, opcionalmente filtradas por acción.
    pub fn recent(&self, limit: i64, action: Option<&str>) -> Result<Vec<LogEntry>, StorageError> {
        let map = |row: &rusqlite::Row<'_>| -> rusqlite::Result<LogEntry> {
            Ok(LogEntry {
                id: row.get(0)?,
                date: row.get(1)?,
                action: row.get(2)?,
                detail: row.get::<_, Option<String>>(3)?.unwrap_or_default(),
                data_json: row.get(4)?,
            })
        };
        let mut entries = Vec::new();
        match action {
            Some(action) => {
                let mut stmt = self.conn.prepare(
                    "SELECT id, fecha, accion, detalle, datos_json FROM logs
                     WHERE accion = ?1 ORDER BY id DESC LIMIT ?2",
                )?;
                for row in stmt.query_map(params![action, limit.max(1)], map)? {
                    entries.push(row?);
                }
            }
            None => {
                let mut stmt = self.conn.prepare(
                    "SELECT id, fecha, accion, detalle, datos_json FROM logs
                     ORDER BY id DESC LIMIT ?1",
                )?;
                for row in stmt.query_map([limit.max(1)], map)? {
                    entries.push(row?);
                }
            }
        }
        Ok(entries)
    }

    /// Elimina entradas anteriores a `days` días y devuelve cuántas borró.
    pub fn cleanup_old(&self, days: i64, today: NaiveDate) -> Result<usize, StorageError> {
        let cutoff = today - chrono::Duration::days(days.max(0));
        let deleted = self.conn.execute(
            "DELETE FROM logs WHERE date(fecha) < date(?1)",
            [cutoff.to_string()],
        )?;
        if deleted > 0 {
            crate::db::update_audit_checkpoint(self.conn, "logs")?;
        }
        Ok(deleted)
    }

    /// Fecha mínima registrada (para métricas de retención).
    pub fn oldest_date(&self) -> Result<Option<NaiveDate>, StorageError> {
        let oldest: Option<String> =
            self.conn
                .query_row("SELECT MIN(fecha) FROM logs", [], |row| row.get(0))?;
        match oldest {
            Some(text) => Ok(Some(date_from_text(&text)?)),
            None => Ok(None),
        }
    }
}
