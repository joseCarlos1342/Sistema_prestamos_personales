//! Apertura, configuración y migraciones de la base de datos SQLite.

use std::path::Path;
use std::time::Duration;

use rusqlite::Connection;

use crate::error::StorageError;

/// Migración versionada del esquema.
pub struct Migration {
    pub version: i64,
    pub name: &'static str,
    pub sql: &'static str,
}

/// Migraciones en orden. Añadir siempre al final, nunca editar una aplicada.
pub const MIGRATIONS: &[Migration] = &[
    Migration {
        version: 1,
        name: "baseline",
        sql: include_str!("../migrations/0001_baseline.sql"),
    },
    Migration {
        version: 2,
        name: "session_expiry",
        sql: include_str!("../migrations/0002_session_expiry.sql"),
    },
    Migration {
        version: 3,
        name: "idempotency",
        sql: include_str!("../migrations/0003_idempotency.sql"),
    },
    Migration {
        version: 4,
        name: "pending_2fa",
        sql: include_str!("../migrations/0004_pending_2fa.sql"),
    },
    Migration {
        version: 5,
        name: "user_roles",
        sql: include_str!("../migrations/0005_user_roles.sql"),
    },
    Migration {
        version: 6,
        name: "idempotency_scope",
        sql: include_str!("../migrations/0006_idempotency_scope.sql"),
    },
    Migration {
        version: 7,
        name: "notifications",
        sql: include_str!("../migrations/0007_notifications.sql"),
    },
    Migration {
        version: 8,
        name: "passkeys",
        sql: include_str!("../migrations/0008_passkeys.sql"),
    },
    Migration {
        version: 9,
        name: "audit_chain",
        sql: include_str!("../migrations/0009_audit_chain.sql"),
    },
];

/// Resultado de aplicar migraciones.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AppliedMigration {
    pub version: i64,
    pub name: &'static str,
}

/// Ruptura de la cadena de auditoría.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AuditBreak {
    pub table: String,
    pub id: i64,
    pub reason: String,
}

/// Resultado de verificar la cadena HMAC de auditoría.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct AuditChainStatus {
    /// Si hay clave configurada (sin ella no se puede verificar).
    pub key_configured: bool,
    /// Registros encadenados comprobados.
    pub checked: usize,
    /// Registros alterados o fuera de cadena.
    pub broken: Vec<AuditBreak>,
    /// Registros que no se pudieron comprobar por falta de clave.
    pub unverifiable: usize,
}

/// Base de datos abierta y configurada.
pub struct Database {
    conn: Connection,
    /// Clave de la cadena HMAC de auditoría (opcional: sin ella, `hmac` queda
    /// NULL y no se puede verificar).
    audit_key: std::sync::Arc<std::sync::Mutex<Option<Vec<u8>>>>,
}

/// Deriva la clave de la cadena de auditoría a partir del secreto de la app.
pub fn derive_audit_key(secret: &str) -> [u8; 32] {
    use sha2::{Digest, Sha256};
    let digest = Sha256::digest(format!("loan-audit-hmac-v1|{secret}").as_bytes());
    let mut key = [0u8; 32];
    key.copy_from_slice(&digest);
    key
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|byte| format!("{byte:02x}")).collect()
}

impl Database {
    /// Abre (o crea) la base de datos en disco.
    pub fn open(path: impl AsRef<Path>) -> Result<Self, StorageError> {
        let mut conn = Connection::open(path)?;
        Self::configure(&mut conn, true)?;
        let audit_key = std::sync::Arc::new(std::sync::Mutex::new(None));
        Self::register_audit_hmac(&conn, audit_key.clone())?;
        Ok(Self { conn, audit_key })
    }

    /// Abre una base de datos efímera en memoria (para pruebas).
    pub fn open_in_memory() -> Result<Self, StorageError> {
        let mut conn = Connection::open_in_memory()?;
        Self::configure(&mut conn, false)?;
        let audit_key = std::sync::Arc::new(std::sync::Mutex::new(None));
        Self::register_audit_hmac(&conn, audit_key.clone())?;
        Ok(Self { conn, audit_key })
    }

    /// Activa la cadena HMAC de auditoría con la clave derivada del secreto.
    pub fn set_audit_key_from_secret(&self, secret: &str) {
        let mut guard = self
            .audit_key
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        *guard = Some(derive_audit_key(secret).to_vec());
    }

    /// Función SQL `AUDIT_HMAC(texto)` usada por las inserciones y la
    /// verificación de la cadena (una sola implementación del HMAC).
    fn register_audit_hmac(
        conn: &Connection,
        key: std::sync::Arc<std::sync::Mutex<Option<Vec<u8>>>>,
    ) -> Result<(), StorageError> {
        conn.create_scalar_function(
            "AUDIT_HMAC",
            1,
            rusqlite::functions::FunctionFlags::SQLITE_UTF8
                | rusqlite::functions::FunctionFlags::SQLITE_DETERMINISTIC,
            move |context| {
                use hmac::{Hmac, Mac};
                use sha2::Sha256;
                let text: Option<String> = context.get(0)?;
                let guard = key
                    .lock()
                    .unwrap_or_else(std::sync::PoisonError::into_inner);
                let (Some(text), Some(secret)) = (text, guard.as_ref()) else {
                    return Ok(None::<String>);
                };
                let mut mac = Hmac::<Sha256>::new_from_slice(secret)
                    .map_err(|error| rusqlite::Error::UserFunctionError(Box::new(error)))?;
                mac.update(text.as_bytes());
                Ok(Some(hex(&mac.finalize().into_bytes())))
            },
        )?;
        Ok(())
    }

    /// Estado de la cadena HMAC de auditoría.
    pub fn verify_audit_chain(&self) -> Result<AuditChainStatus, StorageError> {
        let mut status = AuditChainStatus {
            key_configured: self
                .audit_key
                .lock()
                .unwrap_or_else(std::sync::PoisonError::into_inner)
                .is_some(),
            ..AuditChainStatus::default()
        };
        for (table, canonical) in [
            (
                "security_logs",
                "COALESCE(prev_hmac,'') || '|' || COALESCE(CAST(user_id AS TEXT),'') \
                 || '|' || action || '|' || COALESCE(ip_address,'') || '|' \
                 || COALESCE(user_agent,'') || '|' || CAST(success AS TEXT) || '|' \
                 || COALESCE(details,'') || '|' || COALESCE(timestamp,'')",
            ),
            (
                "logs",
                "COALESCE(prev_hmac,'') || '|' || CAST(fecha AS TEXT) || '|' \
                 || accion || '|' || COALESCE(detalle,'') || '|' \
                 || COALESCE(datos_json,'')",
            ),
        ] {
            let sql = format!(
                "SELECT id, COALESCE(hmac,''), COALESCE(prev_hmac,''), {canonical} FROM {table}
                 WHERE hmac IS NOT NULL ORDER BY id"
            );
            let mut stmt = self.conn.prepare(&sql)?;
            let mut rows = stmt.query([])?;
            let mut previous: Option<String> = None;
            while let Some(row) = rows.next()? {
                let id: i64 = row.get(0)?;
                let stored: String = row.get(1)?;
                let prev: String = row.get(2)?;
                let canonical: String = row.get(3)?;
                status.checked += 1;
                // El primer registro que queda (los antiguos pueden haberse
                // purgado por retención) es el ancla de la cadena.
                if let Some(previous) = &previous
                    && &prev != previous
                {
                    status.broken.push(AuditBreak {
                        table: table.to_string(),
                        id,
                        reason: "enlace".into(),
                    });
                }
                let expected: Option<String> =
                    self.conn
                        .query_row("SELECT AUDIT_HMAC(?1)", [&canonical], |row| row.get(0))?;
                match expected {
                    Some(expected) => {
                        if expected != stored {
                            status.broken.push(AuditBreak {
                                table: table.to_string(),
                                id,
                                reason: "firma".into(),
                            });
                        }
                        // Se encadena con la firma esperada, no con la
                        // almacenada: una fila alterada invalida la siguiente.
                        previous = Some(expected);
                    }
                    // Sin clave configurada no se puede verificar.
                    None => {
                        status.unverifiable += 1;
                        previous = Some(stored);
                    }
                }
            }
        }
        Ok(status)
    }

    fn configure(conn: &mut Connection, on_disk: bool) -> Result<(), StorageError> {
        conn.pragma_update(None, "foreign_keys", "ON")?;
        conn.busy_timeout(Duration::from_secs(30))?;
        // Con WAL, NORMAL es la configuración recomendada: nunca corrompe la
        // BD; ante un corte de energía se pueden perder las últimas
        // transacciones confirmadas (los backups diarios lo cubren).
        conn.pragma_update(None, "synchronous", "NORMAL")?;
        conn.pragma_update(None, "cache_size", -64_000)?;
        // Transacciones de escritura en modo IMMEDIATE: toman el lock al
        // empezar en lugar de al promover de lectura a escritura (evita
        // SQLITE_BUSY_SNAPSHOT sin respetar busy_timeout).
        conn.set_transaction_behavior(rusqlite::TransactionBehavior::Immediate);
        // Misma función SQL que registraba el sistema original.
        conn.create_scalar_function(
            "NORMALIZE",
            1,
            rusqlite::functions::FunctionFlags::SQLITE_UTF8
                | rusqlite::functions::FunctionFlags::SQLITE_DETERMINISTIC,
            |context| {
                let text: Option<String> = context.get(0)?;
                Ok(text.map(|text| loan_domain::normalization::normalize_string(&text)))
            },
        )?;
        if on_disk {
            // WAL permite lectores concurrentes con un escritor; si la BD no
            // puede activarlo (p. ej. en memoria) se ignora el resultado.
            let _: String = conn.query_row("PRAGMA journal_mode = WAL", [], |row| row.get(0))?;
        }
        Ok(())
    }

    /// Acceso de lectura al conexión subyacente.
    pub fn connection(&self) -> &Connection {
        &self.conn
    }

    /// Acceso mutable (transacciones).
    pub fn connection_mut(&mut self) -> &mut Connection {
        &mut self.conn
    }

    /// Aplica las migraciones pendientes en una transacción por migración.
    pub fn migrate(&mut self) -> Result<Vec<AppliedMigration>, StorageError> {
        self.conn.execute_batch(
            "CREATE TABLE IF NOT EXISTS _rust_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                checksum TEXT NOT NULL,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )",
        )?;

        let mut applied = Vec::new();
        for migration in MIGRATIONS {
            let checksum = fnv1a64(migration.sql.as_bytes()).to_string();
            let existing: Option<String> = self
                .conn
                .query_row(
                    "SELECT checksum FROM _rust_migrations WHERE version = ?1",
                    [migration.version],
                    |row| row.get(0),
                )
                .ok();
            if let Some(stored) = existing {
                if stored != checksum {
                    return Err(StorageError::Conflict(format!(
                        "la migración {} '{}' cambió después de aplicarse",
                        migration.version, migration.name
                    )));
                }
                continue;
            }

            let tx = self
                .conn
                .transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
            apply_migration(&tx, migration.sql)?;
            tx.execute(
                "INSERT INTO _rust_migrations (version, name, checksum) VALUES (?1, ?2, ?3)",
                rusqlite::params![migration.version, migration.name, checksum],
            )?;
            tx.pragma_update(None, "user_version", migration.version)?;
            tx.commit()?;
            applied.push(AppliedMigration {
                version: migration.version,
                name: migration.name,
            });
        }
        Ok(applied)
    }

    /// Integridad referencial y estructural de la base de datos.
    pub fn integrity_check(&self) -> Result<String, StorageError> {
        let result: String = self
            .conn
            .query_row("PRAGMA integrity_check", [], |row| row.get(0))?;
        Ok(result)
    }

    /// Violaciones de claves foráneas existentes.
    pub fn foreign_key_violations(&self) -> Result<Vec<(String, i64, String, i64)>, StorageError> {
        let mut stmt = self.conn.prepare("PRAGMA foreign_key_check")?;
        let rows = stmt.query_map([], |row| {
            Ok((
                row.get::<_, String>(0)?,
                row.get::<_, i64>(1)?,
                row.get::<_, String>(2)?,
                row.get::<_, i64>(3)?,
            ))
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }
}

/// Aplica un script de migración sentencia a sentencia.
///
/// Sobre una BD histórica migrada a mano puede que una columna añadida con
/// `ALTER TABLE ... ADD COLUMN` ya exista: ese error concreto se tolera para
/// no impedir el arranque; el resto de errores se propagan.
fn apply_migration(conn: &Connection, sql: &str) -> Result<(), StorageError> {
    for statement in split_statements(sql) {
        let statement = statement.trim();
        if statement.is_empty() {
            continue;
        }
        match conn.execute_batch(statement) {
            Ok(()) => {}
            Err(rusqlite::Error::SqliteFailure(_, Some(message)))
                if is_add_column(statement) && message.contains("duplicate column name") => {}
            Err(error) => return Err(error.into()),
        }
    }
    Ok(())
}

/// ¿Es una sentencia `ALTER TABLE ... ADD COLUMN`? (ignora comentarios)
fn is_add_column(statement: &str) -> bool {
    let code: String = statement
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty() && !line.starts_with("--"))
        .collect::<Vec<_>>()
        .join(" ");
    let upper = code.to_ascii_uppercase();
    upper.starts_with("ALTER TABLE") && upper.contains("ADD COLUMN")
}

/// Divide un script SQL en sentencias respetando literales y comentarios.
///
/// Suficiente para migraciones sin triggers; si se añadiera uno con cuerpo
/// `BEGIN ... END` habría que extenderlo.
fn split_statements(sql: &str) -> Vec<&str> {
    let bytes = sql.as_bytes();
    let mut statements = Vec::new();
    let mut start = 0;
    let mut index = 0;
    let mut quote: Option<u8> = None;
    while index < bytes.len() {
        let byte = bytes[index];
        match quote {
            Some(active) => {
                if byte == active {
                    quote = None;
                }
            }
            None => match byte {
                b'\'' | b'"' => quote = Some(byte),
                b'-' if bytes.get(index + 1) == Some(&b'-') => {
                    // Comentario de línea: saltar hasta el salto de línea.
                    while index < bytes.len() && bytes[index] != b'\n' {
                        index += 1;
                    }
                    continue;
                }
                b';' => {
                    statements.push(&sql[start..index]);
                    start = index + 1;
                }
                _ => {}
            },
        }
        index += 1;
    }
    if start < sql.len() {
        statements.push(&sql[start..]);
    }
    statements
}

/// Hash FNV-1a de 64 bits para detectar cambios en migraciones aplicadas.
fn fnv1a64(bytes: &[u8]) -> u64 {
    let mut hash = 0xcbf2_9ce4_8422_2325_u64;
    for byte in bytes {
        hash ^= u64::from(*byte);
        hash = hash.wrapping_mul(0x0000_0100_0000_01b3);
    }
    hash
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn transactions_are_immediate() {
        // Una transacción abierta toma el lock de escritura desde el inicio:
        // otra conexión no puede escribir aunque la primera solo haya leído.
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("concurrency.sqlite");
        let mut db = Database::open(&path).unwrap();
        db.migrate().unwrap();

        let tx = db.connection().unchecked_transaction().unwrap();
        let count: i64 = tx
            .query_row("SELECT COUNT(*) FROM prestamos", [], |row| row.get(0))
            .unwrap();
        assert_eq!(count, 0);

        let other = rusqlite::Connection::open(&path).unwrap();
        other.busy_timeout(Duration::from_millis(50)).unwrap();
        let result = other.execute(
            "INSERT INTO prestamos (nombre_cliente, monto, fecha)
             VALUES ('A', 1, '2024-01-01')",
            [],
        );
        assert!(matches!(
            result,
            Err(rusqlite::Error::SqliteFailure(error, _))
                if error.code == rusqlite::ErrorCode::DatabaseBusy
                    || error.code == rusqlite::ErrorCode::DatabaseLocked
        ));
        drop(tx);
        // Cerrada la transacción, la otra conexión escribe sin problema.
        assert!(
            other
                .execute(
                    "INSERT INTO prestamos (nombre_cliente, monto, fecha)
                     VALUES ('A', 1, '2024-01-01')",
                    [],
                )
                .is_ok()
        );
    }

    #[test]
    fn migrations_apply_once_and_are_idempotent() {
        let mut db = Database::open_in_memory().unwrap();
        let applied = db.migrate().unwrap();
        assert_eq!(applied.len(), MIGRATIONS.len());
        let second = db.migrate().unwrap();
        assert!(second.is_empty());
        assert_eq!(db.integrity_check().unwrap(), "ok");
    }

    #[test]
    fn migrations_tolerate_columns_already_present() {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        // Simula una BD histórica migrada a mano: las migraciones aplicadas
        // se olvidan pero sus columnas siguen ahí.
        db.connection()
            .execute("DELETE FROM _rust_migrations WHERE version IN (2, 5)", [])
            .unwrap();
        let applied = db.migrate().unwrap();
        assert_eq!(
            applied.iter().map(|m| m.version).collect::<Vec<_>>(),
            vec![2, 5]
        );
        assert_eq!(db.integrity_check().unwrap(), "ok");
    }

    #[test]
    fn statement_splitter_respects_quotes_and_comments() {
        let sql = "CREATE TABLE a (x TEXT DEFAULT 'a;b'); -- comentario; con ;\n\
                   INSERT INTO a VALUES ('-- no es comentario;');";
        let statements = split_statements(sql);
        assert_eq!(statements.len(), 2, "{statements:?}");
        assert!(statements[0].contains("'a;b'"));
        assert!(statements[1].contains("'-- no es comentario;'"));
    }

    #[test]
    fn baseline_creates_core_tables() {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        let count: i64 = db
            .connection()
            .query_row(
                "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name IN ('prestamos','abonos','clientes','usuarios','logs','configuracion')",
                [],
                |row| row.get(0),
            )
            .unwrap();
        assert_eq!(count, 6);
    }
}
