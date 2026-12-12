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

/// Verifica la cadena HMAC de auditoría con la clave derivada del secreto.
pub fn audit_verify(
    path: &Path,
    secret: &str,
) -> Result<loan_storage::db::AuditChainStatus, CliError> {
    if !path.exists() {
        return Err(CliError::Config(format!(
            "la base de datos no existe: {}",
            path.display()
        )));
    }
    let db = Database::open(path)?;
    db.set_audit_key_from_secret(secret);
    Ok(db.verify_audit_chain()?)
}

/// Resumen de la preparación para volver a Python.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct PythonCompat {
    /// Abonos cuya mora se movió a `monto_interes`.
    pub payments: usize,
    /// Préstamos cuya condonación de mora se movió a la de interés.
    pub condonations: usize,
}

/// Deja la BD legible con el significado original para el sistema Python
/// antes de un rollback (RB-01): mueve la mora pagada a `monto_interes` y la
/// condonación de mora a la de interés corriente, que Python sí interpreta.
/// No borra nada: el total contable no cambia.
pub fn reconcile_for_python(path: &Path) -> Result<PythonCompat, CliError> {
    if !path.exists() {
        return Err(CliError::Config(format!(
            "la base de datos no existe: {}",
            path.display()
        )));
    }
    let mut db = Database::open(path)?;
    db.migrate()?;
    let tx = db.connection_mut().unchecked_transaction()?;
    let payments = tx.execute(
        "UPDATE abonos
         SET monto_interes = COALESCE(monto_interes, 0) + COALESCE(monto_interes_mora, 0),
             monto_interes_mora = 0
         WHERE COALESCE(monto_interes_mora, 0) != 0
           AND LOWER(tipo) IN ('total', 'mixto', 'capital_interes')",
        [],
    )?;
    let condonations = tx.execute(
        "UPDATE prestamos
         SET interes_corriente_condonado =
                 COALESCE(interes_corriente_condonado, 0) + COALESCE(interes_mora_condonado, 0),
             interes_mora_condonado = 0
         WHERE COALESCE(interes_mora_condonado, 0) != 0",
        [],
    )?;
    tx.commit()?;
    Ok(PythonCompat {
        payments,
        condonations,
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

    #[test]
    fn reconcile_for_python_moves_mora_without_changing_totals() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("db.sqlite");
        migrate(&path).unwrap();
        {
            let db = Database::open(&path).unwrap();
            db.connection()
                .execute(
                    "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha, estado, interes_mora_condonado)
                     VALUES ('Ana', 1000, 0.03, '2024-01-01', 'activo', 25)",
                    [],
                )
                .unwrap();
            db.connection()
                .execute(
                    "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes, monto_interes_mora)
                     VALUES (1, 100, '2024-02-01', 'total', 0, 60, 40)",
                    [],
                )
                .unwrap();
        }
        let summary = reconcile_for_python(&path).unwrap();
        assert_eq!(summary.payments, 1);
        assert_eq!(summary.condonations, 1);
        let db = Database::open(&path).unwrap();
        let (interest, mora, condoned, late_condoned): (f64, f64, f64, f64) = db
            .connection()
            .query_row(
                "SELECT (SELECT monto_interes FROM abonos), (SELECT monto_interes_mora FROM abonos),
                        interes_corriente_condonado, interes_mora_condonado FROM prestamos",
                [],
                |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?, row.get(3)?)),
            )
            .unwrap();
        assert_eq!((interest, mora), (100.0, 0.0));
        assert_eq!((condoned, late_condoned), (25.0, 0.0));
        assert!(reconcile_for_python(&path).unwrap().payments == 0);
    }
}
