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
    /// Abonos cuya mora se movió a `monto_interes` (RB-01).
    pub payments: usize,
    /// Préstamos cuya condonación de mora se movió a la de interés (RB-01).
    pub condonations: usize,
    /// Hashes de contraseña convertidos de `TEXT` a `BLOB` (RB-02).
    pub password_hashes: usize,
    /// Secretos 2FA reconvertidos de `v2:` a Fernet heredado (RB-03).
    pub totp_secrets: usize,
}

/// Deja la BD legible con el significado original para el sistema Python
/// antes de un rollback (RB-01, RB-02 y RB-03):
/// - mueve la mora pagada a `monto_interes` y la condonación de mora a la de
///   interés corriente (sin borrar datos ni alterar el total contable);
/// - convierte `usuarios.password_hash` almacenados como `TEXT` a `BLOB`
///   (`bytes`, requerido por `bcrypt.checkpw` en Python);
/// - reconvierte secretos 2FA `v2:` al formato Fernet heredado cuando existen
///   (requiere `SECRET_KEY`; falla de forma atómica si falta o es incorrecta).
pub fn reconcile_for_python(
    path: &Path,
    secret_key: Option<&str>,
) -> Result<PythonCompat, CliError> {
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
    let password_hashes = tx.execute(
        "UPDATE usuarios
         SET password_hash = CAST(password_hash AS BLOB)
         WHERE typeof(password_hash) = 'text'",
        [],
    )?;
    let v2_secrets: Vec<(i64, String)> = {
        let mut statement =
            tx.prepare("SELECT id, totp_secret FROM usuarios WHERE totp_secret LIKE 'v2:%'")?;
        let rows = statement.query_map([], |row| Ok((row.get(0)?, row.get(1)?)))?;
        rows.collect::<Result<Vec<_>, _>>()?
    };
    let mut totp_secrets = 0;
    if !v2_secrets.is_empty() {
        let secret = secret_key
            .map(str::trim)
            .filter(|value| !value.is_empty())
            .ok_or_else(|| {
                CliError::Config(
                    "hay secretos 2FA en formato v2:; proporciona --secret-key / SECRET_KEY \
                     para reconvertirlos antes de volver a Python"
                        .into(),
                )
            })?;
        for (id, stored) in v2_secrets {
            let Some(plain) = loan_app::two_factor::decrypt_secret(&stored, secret) else {
                return Err(CliError::Config(format!(
                    "no se pudo descifrar el secreto 2FA v2 del usuario {id}: ¿SECRET_KEY incorrecta?"
                )));
            };
            let legacy = loan_app::two_factor::encrypt_legacy_secret(&plain, secret);
            tx.execute(
                "UPDATE usuarios SET totp_secret = ?1 WHERE id = ?2",
                rusqlite::params![legacy, id],
            )?;
            totp_secrets += 1;
        }
    }
    tx.commit()?;
    Ok(PythonCompat {
        payments,
        condonations,
        password_hashes,
        totp_secrets,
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
    fn reconcile_for_python_moves_mora_and_auth_without_losing_data() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("db.sqlite");
        migrate(&path).unwrap();
        let secret_key = "clave-secreta-de-pruebas-para-rollback-python";
        let plain_totp = loan_app::two_factor::generate_secret();
        let v2_totp = loan_app::two_factor::encrypt_secret(&plain_totp, secret_key);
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
            db.connection()
                .execute(
                    "INSERT INTO usuarios (username, password_hash, is_active, is_admin, totp_enabled, totp_secret)
                     VALUES ('ana', '$2b$04$hashdetexto', 1, 1, 1, ?1)",
                    rusqlite::params![v2_totp],
                )
                .unwrap();
        }
        // Sin SECRET_KEY o con clave errónea falla de forma atómica sin alterar la BD.
        assert!(reconcile_for_python(&path, None).is_err());
        assert!(reconcile_for_python(&path, Some("clave-incorrecta")).is_err());
        {
            let db = Database::open(&path).unwrap();
            let hash_type: String = db
                .connection()
                .query_row(
                    "SELECT typeof(password_hash) FROM usuarios WHERE username = 'ana'",
                    [],
                    |row| row.get(0),
                )
                .unwrap();
            assert_eq!(hash_type, "text", "el fallo debe hacer rollback completo");
        }

        // Con la clave correcta reconcilia mora, hashes y secretos 2FA.
        let summary = reconcile_for_python(&path, Some(secret_key)).unwrap();
        assert_eq!(summary.payments, 1);
        assert_eq!(summary.condonations, 1);
        assert_eq!(summary.password_hashes, 1);
        assert_eq!(summary.totp_secrets, 1);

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

        let (hash_type, hash_bytes, stored_totp): (String, Vec<u8>, String) = db
            .connection()
            .query_row(
                "SELECT typeof(password_hash), password_hash, totp_secret
                 FROM usuarios WHERE username = 'ana'",
                [],
                |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?)),
            )
            .unwrap();
        assert_eq!(hash_type, "blob");
        assert_eq!(hash_bytes, b"$2b$04$hashdetexto");
        assert!(!stored_totp.starts_with("v2:"));
        assert_eq!(
            loan_app::two_factor::decrypt_secret(&stored_totp, secret_key).as_deref(),
            Some(plain_totp.as_str())
        );

        // Idempotente en segunda ejecución (ya sin secretos v2:, funciona incluso sin clave).
        let second = reconcile_for_python(&path, None).unwrap();
        assert_eq!(second, PythonCompat::default());
    }

    #[test]
    fn audit_verify_and_reconcile_reject_missing_database() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("no-existe.sqlite");
        assert!(audit_verify(&path, "clave-larga").is_err());
        assert!(reconcile_for_python(&path, None).is_err());
        assert!(!path.exists());
    }
}
