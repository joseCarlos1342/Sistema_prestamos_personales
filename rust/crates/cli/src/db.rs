//! Comandos de base de datos: migrar y verificar.

use std::path::Path;

use loan_storage::db::Database;

use crate::error::CliError;

/// Resultado de la verificación.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DatabaseCheck {
    pub integrity: String,
    pub foreign_key_violations: usize,
    /// (tabla, rowid, tabla padre, índice de la FK)
    pub violations: Vec<(String, i64, String, i64)>,
    pub tables: i64,
    pub schema_version: i64,
}

/// Aplica las migraciones pendientes.
pub fn migrate(path: &Path) -> Result<usize, CliError> {
    let mut db = Database::open(path)?;
    Ok(db.migrate()?.len())
}

/// Verifica integridad y claves foráneas.
pub fn check(path: &Path) -> Result<DatabaseCheck, CliError> {
    // `Database::open` crea el archivo si falta; en una verificación eso
    // convertiría una errata de ruta en un falso "Integridad: ok".
    if !path.exists() {
        return Err(CliError::Config(format!(
            "la base de datos no existe: {}",
            path.display()
        )));
    }
    let db = Database::open(path)?;
    let integrity = db.integrity_check()?;
    let violations = db.foreign_key_violations()?;
    let tables: i64 = db.connection().query_row(
        "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'",
        [],
        |row| row.get(0),
    )?;
    let schema_version: i64 = db
        .connection()
        .query_row("PRAGMA user_version", [], |row| row.get(0))?;
    Ok(DatabaseCheck {
        integrity,
        foreign_key_violations: violations.len(),
        violations,
        tables,
        schema_version,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn check_reports_legacy_foreign_key_violations() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("db.sqlite");
        migrate(&path).unwrap();
        // Simula una fila huérfana histórica (la BD real tiene 3).
        {
            let db = Database::open(&path).unwrap();
            db.connection()
                .execute_batch(
                    "PRAGMA foreign_keys = OFF;
                     INSERT INTO prestamos_riesgo (prestamo_id, nivel_riesgo, fecha_clasificacion)
                     VALUES (9999, 'alto', '2024-01-01');",
                )
                .unwrap();
        }
        let check = check(&path).unwrap();
        assert_eq!(check.integrity, "ok");
        assert_eq!(check.foreign_key_violations, 1);
        assert_eq!(check.violations[0].0, "prestamos_riesgo");
        assert_eq!(check.violations[0].2, "prestamos");
    }

    #[test]
    fn check_rejects_missing_database_without_creating_it() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("no-existe.sqlite");
        assert!(check(&path).is_err());
        assert!(!path.exists(), "la verificación no debe crear la BD");
    }

    #[test]
    fn migrate_and_check_fresh_database() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("db.sqlite");
        assert!(migrate(&path).unwrap() >= 1);
        assert_eq!(migrate(&path).unwrap(), 0);
        let check = check(&path).unwrap();
        assert_eq!(check.integrity, "ok");
        assert_eq!(check.foreign_key_violations, 0);
        assert!(check.tables >= 20);
    }
}
