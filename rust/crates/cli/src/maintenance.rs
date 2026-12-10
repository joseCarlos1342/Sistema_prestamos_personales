//! Mantenimiento diario: backup cifrado, retención, optimización opcional y
//! limpieza de datos temporales (equivalente a `daily_maintenance.py`).

use std::path::PathBuf;

use chrono::{Local, Utc};
use loan_storage::db::Database;

use crate::backup::{BackupManager, CreatedBackup};
use crate::error::CliError;

/// Opciones del mantenimiento.
#[derive(Debug, Clone)]
pub struct MaintenanceOptions {
    pub database_path: PathBuf,
    pub backup_dir: PathBuf,
    pub secret_key: Option<String>,
    pub backup_key: Option<String>,
    /// Días de retención de backups.
    pub backup_retention_days: i64,
    /// Ejecutar `PRAGMA optimize`/`ANALYZE` (puede bloquear con tráfico).
    pub optimize: bool,
    /// Días de retención de logs.
    pub logs_retention_days: i64,
}

/// Informe del mantenimiento.
#[derive(Debug, Clone, Default)]
pub struct MaintenanceReport {
    pub backup: Option<CreatedBackup>,
    pub pruned_backups: Vec<String>,
    pub optimized: bool,
    pub deleted_logs: usize,
    pub deleted_sessions: usize,
    pub deleted_rate_events: usize,
}

/// Ejecuta el mantenimiento completo.
pub fn run(options: &MaintenanceOptions) -> Result<MaintenanceReport, CliError> {
    let mut report = MaintenanceReport::default();

    // 1. Backup cifrado + retención.
    let manager = BackupManager::new(
        &options.database_path,
        &options.backup_dir,
        options.secret_key.as_deref(),
        options.backup_key.as_deref(),
    )?;
    report.backup = Some(manager.create(true, 6)?);
    report.pruned_backups = manager.prune(options.backup_retention_days)?;

    // 2. Optimización opcional (ventana sin tráfico) y limpiezas.
    let db = Database::open(&options.database_path)?;
    if options.optimize {
        db.connection().execute_batch("PRAGMA optimize; ANALYZE;")?;
        report.optimized = true;
    }

    let today = Local::now().date_naive();
    let logs_deleted = db.connection().execute(
        "DELETE FROM logs WHERE date(fecha) < date(?1)",
        [today - chrono::Duration::days(options.logs_retention_days.max(0))],
    )?;
    report.deleted_logs = logs_deleted;

    let now_text = Utc::now().format("%Y-%m-%d %H:%M:%S").to_string();
    // Incluye las sesiones históricas sin `expires_at`: el runtime Rust no
    // las acepta (siempre exige expiración) y solo ocupan espacio.
    let sessions_deleted = db.connection().execute(
        "DELETE FROM active_sessions
         WHERE is_active = 0 OR expires_at IS NULL OR expires_at <= ?1",
        [&now_text],
    )?;
    report.deleted_sessions = sessions_deleted;

    // Desafíos 2FA caducados (la tabla puede no existir en una BD sin migrar).
    let has_pending_2fa: i64 = db.connection().query_row(
        "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'pending_2fa'",
        [],
        |row| row.get(0),
    )?;
    if has_pending_2fa > 0 {
        db.connection().execute(
            "DELETE FROM pending_2fa WHERE expires_at <= ?1",
            [&now_text],
        )?;
    }

    let cutoff = Utc::now().timestamp() as f64 - 24.0 * 60.0 * 60.0;
    let rate_deleted = db.connection().execute(
        "DELETE FROM rate_limit_events WHERE created_at < ?1",
        [cutoff],
    )?;
    report.deleted_rate_events = rate_deleted;

    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;
    use rusqlite::Connection;

    #[test]
    fn maintenance_creates_backup_and_cleans_data() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = dir.path().join("database.sqlite");
        let conn = Connection::open(&db_path).unwrap();
        conn.execute_batch(
            "CREATE TABLE logs (id INTEGER PRIMARY KEY, fecha TEXT NOT NULL);
             INSERT INTO logs (fecha) VALUES ('2000-01-01 10:00:00'), ('2999-01-01 10:00:00');
             CREATE TABLE active_sessions (
                id INTEGER PRIMARY KEY, user_id TEXT, session_token TEXT, ip_address TEXT,
                user_agent TEXT, created_at TEXT, last_seen TEXT, is_active INTEGER,
                remember_me INTEGER, expires_at TEXT);
             INSERT INTO active_sessions (user_id, session_token, created_at, last_seen, is_active, expires_at)
             VALUES ('1','vieja','2020-01-01','2020-01-01',1,'2020-01-02'),
                    ('1','nueva','2999-01-01','2999-01-01',1,'2999-01-02'),
                    ('1','historica','2020-01-01','2020-01-01',1,NULL);
             CREATE TABLE rate_limit_events (identifier TEXT, endpoint TEXT, created_at REAL);
             INSERT INTO rate_limit_events VALUES ('x','login', 0.0), ('x','login', 99999999999.0);",
        )
        .unwrap();
        drop(conn);

        let options = MaintenanceOptions {
            database_path: db_path.clone(),
            backup_dir: dir.path().join("backups"),
            secret_key: Some("clave-de-pruebas-suficiente".into()),
            backup_key: None,
            backup_retention_days: 30,
            optimize: true,
            logs_retention_days: 90,
        };
        let report = run(&options).unwrap();
        assert!(report.backup.is_some());
        assert!(report.optimized);
        assert_eq!(report.deleted_logs, 1);
        assert_eq!(report.deleted_sessions, 2);
        assert_eq!(report.deleted_rate_events, 1);

        let conn = Connection::open(&db_path).unwrap();
        let remaining: i64 = conn
            .query_row("SELECT COUNT(*) FROM logs", [], |row| row.get(0))
            .unwrap();
        assert_eq!(remaining, 1);
    }
}
