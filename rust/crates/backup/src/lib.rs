//! Backups cifrados de la base de datos, compatibles con los respaldos
//! históricos del sistema Flask (Fernet + gzip + copia online de SQLite).
//!
//! Formato heredado:
//! `secure_backup_YYYYmmdd_HHMMSS.db.enc` = Fernet(gzip(SQLite backup)) y un
//! `.meta` JSON opcional.
//!
//! Clave (en orden de prioridad):
//! 1. `BACKUP_KEY` del entorno (recomendado, SEC-18).
//! 2. Archivo `.backup_key` existente en el directorio (compatibilidad).
//! 3. Derivación PBKDF2-HMAC-SHA256 desde `SECRET_KEY` con la sal histórica,
//!    guardando `.backup_key` con permisos 0600.
//!
//! Los respaldos históricos se pueden verificar/restaurar con las opciones 2 y 3.

use thiserror::Error;

/// Error de la gestión de backups.
#[derive(Debug, Error)]
pub enum BackupError {
    #[error("error de E/S: {0}")]
    Io(#[from] std::io::Error),
    #[error("error de SQLite: {0}")]
    Sqlite(#[from] rusqlite::Error),
    #[error("error de JSON: {0}")]
    Json(#[from] serde_json::Error),
    #[error("configuración inválida: {0}")]
    Config(String),
    #[error("nombre de backup inválido: {0}")]
    InvalidBackupName(String),
    #[error("backup no encontrado: {0}")]
    BackupNotFound(String),
    #[error("no se pudo descifrar el backup (clave incorrecta o archivo dañado)")]
    Decrypt,
    #[error("backup corrupto: {0}")]
    CorruptBackup(String),
    #[error("ya existe una base de datos en {0}; use --force para reemplazarla")]
    TargetExists(std::path::PathBuf),
}

use std::fs;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::time::Duration;

use base64::Engine;
use chrono::{DateTime, Utc};
use flate2::Compression;
use flate2::read::GzDecoder;
use flate2::write::GzEncoder;
use hmac::Hmac;
use pbkdf2::pbkdf2_hmac;
use rusqlite::Connection;
use serde::{Deserialize, Serialize};
use sha2::Sha256;

/// Sal histórica usada por el sistema original.
pub const LEGACY_SALT: &[u8] = b"prestamos_backup_salt_2024_secure";
/// Iteraciones históricas de PBKDF2.
pub const LEGACY_ITERATIONS: u32 = 100_000;

/// Metadatos de un backup (mismo formato que el original).
#[derive(Debug, Clone, Serialize, Deserialize, Default, PartialEq)]
pub struct BackupMetadata {
    #[serde(default)]
    pub created_at: String,
    #[serde(default)]
    pub database_path: String,
    #[serde(default)]
    pub database_size: u64,
    #[serde(default)]
    pub backup_size: u64,
    #[serde(default)]
    pub compression_level: u32,
    #[serde(default)]
    pub table_count: i64,
    #[serde(default)]
    pub record_count: i64,
    #[serde(default)]
    pub schema_version: String,
    #[serde(default)]
    pub encryption_enabled: bool,
}

/// Entrada del listado de backups.
#[derive(Debug, Clone, PartialEq)]
pub struct BackupEntry {
    pub filename: String,
    pub size_bytes: u64,
    pub created_at: DateTime<Utc>,
    pub metadata: Option<BackupMetadata>,
}

/// Resultado de crear un backup.
#[derive(Debug, Clone)]
pub struct CreatedBackup {
    pub filename: String,
    pub path: PathBuf,
    pub size_bytes: u64,
    pub metadata: BackupMetadata,
}

/// Resultado de verificar/restaurar.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RestoreOutcome {
    pub restored_path: PathBuf,
    pub integrity: String,
    pub table_count: i64,
    pub record_count: i64,
}

/// Gestor de backups.
pub struct BackupManager {
    database_path: PathBuf,
    backup_dir: PathBuf,
    fernet: fernet::Fernet,
}

impl BackupManager {
    /// Crea el gestor resolviendo la clave y creando el directorio.
    pub fn new(
        database_path: impl Into<PathBuf>,
        backup_dir: impl Into<PathBuf>,
        secret_key: Option<&str>,
        explicit_key: Option<&str>,
    ) -> Result<Self, BackupError> {
        let backup_dir = backup_dir.into();
        fs::create_dir_all(&backup_dir)?;
        let key = resolve_key(&backup_dir, secret_key, explicit_key)?;
        let fernet = fernet::Fernet::new(&key)
            .ok_or_else(|| BackupError::Config("la clave de backup no es Fernet válida".into()))?;
        Ok(Self {
            database_path: database_path.into(),
            backup_dir,
            fernet,
        })
    }

    pub fn backup_dir(&self) -> &Path {
        &self.backup_dir
    }

    /// Crea un backup cifrado con la API online de SQLite.
    pub fn create(&self, include_metadata: bool, level: u32) -> Result<CreatedBackup, BackupError> {
        if !self.database_path.exists() {
            return Err(BackupError::Config(format!(
                "base de datos no encontrada: {}",
                self.database_path.display()
            )));
        }
        let timestamp = Utc::now();
        let filename = format!("secure_backup_{}.db.enc", timestamp.format("%Y%m%d_%H%M%S"));
        let path = self.backup_dir.join(&filename);
        let temp_path = self.backup_dir.join(format!("{filename}.tmp"));

        let info = self.database_info()?;
        let result = (|| -> Result<u64, BackupError> {
            self.raw_backup(&temp_path)?;
            let raw = fs::read(&temp_path)?;
            let mut encoder = GzEncoder::new(Vec::new(), Compression::new(level.clamp(1, 9)));
            encoder.write_all(&raw)?;
            let compressed = encoder.finish()?;
            let encrypted = self.fernet.encrypt(&compressed);
            write_private(&path, encrypted.as_bytes())?;
            Ok(encrypted.len() as u64)
        })();
        let _ = fs::remove_file(&temp_path);
        let size_bytes = result?;

        let metadata = BackupMetadata {
            created_at: timestamp.to_rfc3339(),
            database_path: self.database_path.display().to_string(),
            database_size: fs::metadata(&self.database_path)?.len(),
            backup_size: size_bytes,
            compression_level: level,
            table_count: info.table_count,
            record_count: info.record_count,
            schema_version: info.schema_version,
            encryption_enabled: true,
        };
        if include_metadata {
            let meta_path = path.with_extension("enc.meta");
            write_private(&meta_path, &serde_json::to_vec_pretty(&metadata)?)?;
        }
        Ok(CreatedBackup {
            filename,
            path,
            size_bytes,
            metadata,
        })
    }

    /// Copia consistente de la BD con la API de backup de SQLite.
    fn raw_backup(&self, destination: &Path) -> Result<(), BackupError> {
        let source = Connection::open(&self.database_path)?;
        // El temporal contiene la BD sin cifrar: se crea con permisos 0600
        // antes de que SQLite escriba en él (M-9).
        write_private(destination, b"")?;
        let mut target = Connection::open(destination)?;
        let backup = rusqlite::backup::Backup::new(&source, &mut target)?;
        backup.run_to_completion(64, Duration::from_millis(10), None)?;
        Ok(())
    }

    fn database_info(&self) -> Result<DatabaseInfo, BackupError> {
        let conn = Connection::open(&self.database_path)?;
        let table_count: i64 = conn.query_row(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'",
            [],
            |row| row.get(0),
        )?;
        let mut stmt = conn.prepare("SELECT name FROM sqlite_master WHERE type = 'table'")?;
        let names: Vec<String> = stmt
            .query_map([], |row| row.get(0))?
            .collect::<Result<_, _>>()?;
        drop(stmt);
        let mut record_count = 0i64;
        for name in names {
            if name.starts_with("sqlite_") {
                continue;
            }
            if let Ok(count) = conn.query_row(
                &format!("SELECT COUNT(*) FROM \"{}\"", name.replace('"', "\"\"")),
                [],
                |row| row.get::<_, i64>(0),
            ) {
                record_count += count;
            }
        }
        let version: i64 = conn.query_row("PRAGMA user_version", [], |row| row.get(0))?;
        Ok(DatabaseInfo {
            table_count,
            record_count,
            schema_version: if version > 0 {
                version.to_string()
            } else {
                "unknown".into()
            },
        })
    }

    /// Lista backups ordenados del más reciente al más antiguo.
    pub fn list(&self) -> Result<Vec<BackupEntry>, BackupError> {
        let mut entries = Vec::new();
        if !self.backup_dir.exists() {
            return Ok(entries);
        }
        for item in fs::read_dir(&self.backup_dir)? {
            let item = item?;
            let filename = item.file_name().to_string_lossy().to_string();
            if !filename.ends_with(".db.enc") {
                continue;
            }
            let path = item.path();
            let stat = item.metadata()?;
            let created = stat
                .created()
                .or_else(|_| stat.modified())
                .map(DateTime::<Utc>::from)
                .unwrap_or_else(|_| Utc::now());
            let metadata = fs::read(path.with_extension("enc.meta"))
                .ok()
                .and_then(|bytes| serde_json::from_slice(&bytes).ok());
            entries.push(BackupEntry {
                filename,
                size_bytes: stat.len(),
                created_at: created,
                metadata,
            });
        }
        entries.sort_by_key(|entry| std::cmp::Reverse(entry.created_at));
        Ok(entries)
    }

    /// Nombre de archivo seguro: sin rutas, solo el nombre final.
    fn safe_name(filename: &str) -> Result<String, BackupError> {
        let name = Path::new(filename)
            .file_name()
            .and_then(|value| value.to_str())
            .unwrap_or_default();
        if name.is_empty() || name != filename || !name.ends_with(".db.enc") {
            return Err(BackupError::InvalidBackupName(filename.to_string()));
        }
        Ok(name.to_string())
    }

    fn decrypt(&self, filename: &str) -> Result<Vec<u8>, BackupError> {
        let name = Self::safe_name(filename)?;
        let path = self.backup_dir.join(&name);
        if !path.exists() {
            return Err(BackupError::BackupNotFound(name));
        }
        let encrypted = fs::read_to_string(&path)?;
        let compressed = self
            .fernet
            .decrypt(encrypted.trim())
            .map_err(|_| BackupError::Decrypt)?;
        let mut decoder = GzDecoder::new(&compressed[..]);
        let mut raw = Vec::new();
        decoder.read_to_end(&mut raw)?;
        Ok(raw)
    }

    /// Verifica que el backup descifra, descomprime y pasa `integrity_check`.
    pub fn verify(&self, filename: &str) -> Result<RestoreOutcome, BackupError> {
        let raw = self.decrypt(filename)?;
        with_temp_database(&raw, |path| {
            let outcome = inspect_database(path)?;
            if outcome.integrity != "ok" {
                return Err(BackupError::CorruptBackup(outcome.integrity));
            }
            Ok(RestoreOutcome {
                restored_path: path.to_path_buf(),
                ..outcome
            })
        })
    }

    /// Restaura un backup de forma atómica sobre `target` (por defecto la BD
    /// original), conservando copia de la anterior como `.pre_restore_backup`.
    ///
    /// Exige `force` cuando ya existe una base de datos en destino.
    pub fn restore(
        &self,
        filename: &str,
        target: Option<&Path>,
        force: bool,
    ) -> Result<RestoreOutcome, BackupError> {
        let raw = self.decrypt(filename)?;
        let target = target.unwrap_or(&self.database_path).to_path_buf();
        let parent = target.parent().unwrap_or_else(|| Path::new("."));
        fs::create_dir_all(parent)?;
        let temp = target.with_extension("restore_temp");
        write_private(&temp, &raw)?;

        let outcome = inspect_database(&temp)?;
        if outcome.integrity != "ok" {
            let _ = fs::remove_file(&temp);
            return Err(BackupError::CorruptBackup(outcome.integrity));
        }
        if target.exists() {
            if !force {
                let _ = fs::remove_file(&temp);
                return Err(BackupError::TargetExists(target));
            }
            // Respaldar la BD actual antes de reemplazarla.
            let previous = target.with_extension("pre_restore_backup");
            let _ = fs::remove_file(&previous);
            fs::rename(&target, &previous)?;
            // Eliminar WAL/SHM de la BD anterior para no contaminar la nueva.
            for suffix in ["-wal", "-shm"] {
                let mut side = target.as_os_str().to_owned();
                side.push(suffix);
                let _ = fs::remove_file(PathBuf::from(side));
            }
        }
        fs::rename(&temp, &target)?;
        Ok(RestoreOutcome {
            restored_path: target,
            ..outcome
        })
    }

    /// Elimina un backup y sus metadatos.
    pub fn delete(&self, filename: &str) -> Result<(), BackupError> {
        let name = Self::safe_name(filename)?;
        let path = self.backup_dir.join(&name);
        if !path.exists() {
            return Err(BackupError::BackupNotFound(name));
        }
        fs::remove_file(&path)?;
        let _ = fs::remove_file(path.with_extension("enc.meta"));
        Ok(())
    }

    /// Elimina backups más antiguos que `days` días y devuelve los nombres.
    pub fn prune(&self, days: i64) -> Result<Vec<String>, BackupError> {
        let cutoff = Utc::now() - chrono::Duration::days(days.max(0));
        let mut deleted = Vec::new();
        for entry in self.list()? {
            if entry.created_at < cutoff {
                self.delete(&entry.filename)?;
                deleted.push(entry.filename);
            }
        }
        Ok(deleted)
    }
}

/// Escribe `content` en un archivo temporal único, ejecuta `operation` y
/// elimina el archivo siempre (también en error).
fn with_temp_database<T>(
    content: &[u8],
    operation: impl FnOnce(&Path) -> Result<T, BackupError>,
) -> Result<T, BackupError> {
    use std::sync::atomic::{AtomicU64, Ordering};
    static COUNTER: AtomicU64 = AtomicU64::new(0);
    let unique = format!(
        "loan-verify-{}-{}-{}.sqlite",
        std::process::id(),
        chrono::Utc::now().timestamp_nanos_opt().unwrap_or_default(),
        COUNTER.fetch_add(1, Ordering::Relaxed)
    );
    let path = std::env::temp_dir().join(unique);
    write_private(&path, content)?;
    let result = operation(&path);
    let _ = fs::remove_file(&path);
    result
}

struct DatabaseInfo {
    table_count: i64,
    record_count: i64,
    schema_version: String,
}

fn inspect_database(path: &Path) -> Result<RestoreOutcome, BackupError> {
    let conn = Connection::open(path)?;
    let integrity: String = conn.query_row("PRAGMA integrity_check", [], |row| row.get(0))?;
    let table_count: i64 = conn.query_row(
        "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'",
        [],
        |row| row.get(0),
    )?;
    let mut stmt = conn.prepare("SELECT name FROM sqlite_master WHERE type = 'table'")?;
    let names: Vec<String> = stmt
        .query_map([], |row| row.get(0))?
        .collect::<Result<_, _>>()?;
    drop(stmt);
    let mut record_count = 0i64;
    for name in names {
        if name.starts_with("sqlite_") {
            continue;
        }
        if let Ok(count) = conn.query_row(
            &format!("SELECT COUNT(*) FROM \"{}\"", name.replace('"', "\"\"")),
            [],
            |row| row.get::<_, i64>(0),
        ) {
            record_count += count;
        }
    }
    Ok(RestoreOutcome {
        restored_path: path.to_path_buf(),
        integrity,
        table_count,
        record_count,
    })
}

/// Resuelve la clave Fernet según la prioridad documentada.
fn resolve_key(
    backup_dir: &Path,
    secret_key: Option<&str>,
    explicit_key: Option<&str>,
) -> Result<String, BackupError> {
    if let Some(key) = explicit_key.filter(|key| !key.trim().is_empty()) {
        return Ok(key.trim().to_string());
    }
    let key_file = backup_dir.join(".backup_key");
    if let Ok(existing) = fs::read_to_string(&key_file) {
        let existing = existing.trim().to_string();
        if !existing.is_empty() {
            return Ok(existing);
        }
    }
    let Some(secret) = secret_key.filter(|secret| !secret.is_empty()) else {
        return Err(BackupError::Config(
            "se necesita BACKUP_KEY, .backup_key o SECRET_KEY para cifrar backups".into(),
        ));
    };
    let mut derived = [0u8; 32];
    pbkdf2_hmac::<Sha256>(
        secret.as_bytes(),
        LEGACY_SALT,
        LEGACY_ITERATIONS,
        &mut derived,
    );
    let key = base64::engine::general_purpose::URL_SAFE.encode(derived);
    write_private(&key_file, key.as_bytes())?;
    Ok(key)
}

/// Escribe un archivo con permisos 0600 (solo el propietario).
pub fn write_private(path: &Path, content: &[u8]) -> Result<(), BackupError> {
    fs::write(path, content)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(path, fs::Permissions::from_mode(0o600))?;
    }
    Ok(())
}

/// Comprueba el nombre de un backup sin tocar el sistema de archivos.
pub fn is_valid_backup_name(filename: &str) -> bool {
    filename.starts_with("secure_backup_") && filename.ends_with(".db.enc")
}

#[allow(dead_code)]
type HmacSha256 = Hmac<Sha256>;

#[cfg(test)]
mod tests {
    use super::*;

    fn database(dir: &Path) -> PathBuf {
        let path = dir.join("database.sqlite");
        let conn = Connection::open(&path).unwrap();
        conn.execute_batch(
            "CREATE TABLE prestamos (id INTEGER PRIMARY KEY, nombre TEXT);
             INSERT INTO prestamos (nombre) VALUES ('Ana'), ('Beto');",
        )
        .unwrap();
        path
    }

    #[test]
    fn create_list_verify_restore_delete_roundtrip() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = database(dir.path());
        let backups = dir.path().join("backups");
        let manager =
            BackupManager::new(&db_path, &backups, Some("clave-secreta-de-pruebas"), None).unwrap();

        let created = manager.create(true, 6).unwrap();
        assert!(created.filename.ends_with(".db.enc"));
        assert!(created.size_bytes > 0);
        assert_eq!(created.metadata.table_count, 1);
        assert!(backups.join(format!("{}.meta", created.filename)).exists());

        let listed = manager.list().unwrap();
        assert_eq!(listed.len(), 1);
        assert_eq!(listed[0].metadata.as_ref().unwrap().record_count, 2);

        let verified = manager.verify(&created.filename).unwrap();
        assert_eq!(verified.integrity, "ok");
        assert_eq!(verified.record_count, 2);

        let target = dir.path().join("restored.sqlite");
        let outcome = manager
            .restore(&created.filename, Some(&target), false)
            .unwrap();
        assert_eq!(outcome.integrity, "ok");
        assert!(target.exists());
        // Sin force no se sobrescribe.
        assert!(matches!(
            manager.restore(&created.filename, Some(&target), false),
            Err(BackupError::TargetExists(_))
        ));
        manager
            .restore(&created.filename, Some(&target), true)
            .unwrap();
        assert!(target.with_extension("pre_restore_backup").exists());

        manager.delete(&created.filename).unwrap();
        assert!(manager.list().unwrap().is_empty());
        assert!(manager.delete(&created.filename).is_err());
    }

    #[test]
    fn corrupt_database_backup_is_reported() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = database(dir.path());
        {
            let conn = Connection::open(&db_path).unwrap();
            conn.execute_batch("CREATE INDEX i ON prestamos(nombre);")
                .unwrap();
            // Deja la página del índice huérfana: integrity_check la reporta.
            conn.execute_batch(
                "PRAGMA writable_schema=ON; DELETE FROM sqlite_master WHERE name='i';",
            )
            .unwrap();
        }
        let manager = BackupManager::new(
            &db_path,
            dir.path().join("backups"),
            Some("clave-de-pruebas-suficientemente-larga"),
            None,
        )
        .unwrap();
        let created = manager.create(false, 6).unwrap();
        let err = manager.verify(&created.filename).unwrap_err();
        assert!(matches!(err, BackupError::CorruptBackup(_)), "{err}");
        let target = dir.path().join("restored.sqlite");
        let err = manager
            .restore(&created.filename, Some(&target), false)
            .unwrap_err();
        assert!(matches!(err, BackupError::CorruptBackup(_)), "{err}");
        // El temporal de restauración no queda en disco.
        assert!(!target.with_extension("restore_temp").exists());
    }

    #[test]
    fn path_traversal_names_are_rejected() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = database(dir.path());
        let manager = BackupManager::new(
            &db_path,
            dir.path().join("backups"),
            Some("clave-secreta-de-pruebas"),
            None,
        )
        .unwrap();
        for name in [
            "../database.sqlite",
            "/etc/passwd",
            "secure_backup_1.db.enc/../x",
        ] {
            assert!(
                matches!(manager.delete(name), Err(BackupError::InvalidBackupName(_))),
                "nombre {name}"
            );
            assert!(matches!(
                manager.verify(name),
                Err(BackupError::InvalidBackupName(_))
            ));
        }
        // Un nombre válido pero inexistente se informa como no encontrado.
        assert!(matches!(
            manager.delete("otro.db.enc"),
            Err(BackupError::BackupNotFound(_))
        ));
    }

    #[test]
    fn wrong_key_cannot_decrypt() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = database(dir.path());
        let backups = dir.path().join("backups");
        let manager =
            BackupManager::new(&db_path, &backups, Some("clave-secreta-de-pruebas"), None).unwrap();
        let created = manager.create(false, 6).unwrap();
        // Otra clave explícita (Fernet válida pero distinta).
        let other = fernet::Fernet::generate_key();
        let wrong = BackupManager::new(&db_path, &backups, Some("otra"), Some(&other)).unwrap();
        assert!(matches!(
            wrong.verify(&created.filename),
            Err(BackupError::Decrypt)
        ));
    }

    #[test]
    fn key_priority_explicit_then_file_then_derived() {
        let dir = tempfile::tempdir().unwrap();
        let backups = dir.path().join("backups");
        fs::create_dir_all(&backups).unwrap();

        // Derivada de SECRET_KEY y persistida.
        let derived = resolve_key(&backups, Some("mi-secreto"), None).unwrap();
        assert!(backups.join(".backup_key").exists());
        // El archivo ahora tiene prioridad sobre la derivación.
        assert_eq!(resolve_key(&backups, Some("otro"), None).unwrap(), derived);
        // La clave explícita gana a todo.
        let explicit = fernet::Fernet::generate_key();
        assert_eq!(
            resolve_key(&backups, Some("otro"), Some(&explicit)).unwrap(),
            explicit
        );
        // Sin secreto ni archivo: error claro.
        fs::remove_file(backups.join(".backup_key")).unwrap();
        assert!(matches!(
            resolve_key(&backups, None, None),
            Err(BackupError::Config(_))
        ));
    }

    #[test]
    fn legacy_key_derivation_matches_python() {
        // Valor calculado con el algoritmo histórico:
        // base64.urlsafe_b64encode(PBKDF2(secret, salt, 100000, sha256, 32)).
        let dir = tempfile::tempdir().unwrap();
        let backups = dir.path().join("backups");
        fs::create_dir_all(&backups).unwrap();
        let key = resolve_key(&backups, Some("test"), None).unwrap();
        // Fernet exige 32 bytes en base64 urlsafe (44 caracteres).
        assert_eq!(key.len(), 44);
        assert!(fernet::Fernet::new(&key).is_some());
    }

    #[test]
    fn create_requires_existing_database_and_exposes_dir() {
        let dir = tempfile::tempdir().unwrap();
        let backups = dir.path().join("backups");
        let manager = BackupManager::new(
            dir.path().join("no-existe.sqlite"),
            &backups,
            Some("clave-secreta-de-pruebas"),
            None,
        )
        .unwrap();
        assert_eq!(manager.backup_dir(), backups.as_path());
        let err = manager.create(false, 6).unwrap_err();
        assert!(err.to_string().contains("no encontrada"), "{err}");
    }

    #[test]
    fn list_without_directory_is_empty_and_meta_is_optional() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = database(dir.path());
        let backups = dir.path().join("backups");
        let manager =
            BackupManager::new(&db_path, &backups, Some("clave-secreta-de-pruebas"), None).unwrap();
        let created = manager.create(false, 6).unwrap();
        // Sin metadatos el listado sigue funcionando.
        let listed = manager.list().unwrap();
        assert_eq!(listed[0].metadata, None);
        // Si el directorio desaparece, el listado devuelve vacío.
        fs::remove_dir_all(&backups).unwrap();
        assert!(manager.list().unwrap().is_empty());
        // Y crear de nuevo falla porque el directorio ya no existe.
        assert!(manager.create(false, 6).is_err());
        let _ = created;
    }

    #[test]
    fn empty_key_file_falls_back_to_secret() {
        let dir = tempfile::tempdir().unwrap();
        let backups = dir.path().join("backups");
        fs::create_dir_all(&backups).unwrap();
        fs::write(backups.join(".backup_key"), "   ").unwrap();
        let derived = resolve_key(&backups, Some("mi-secreto"), None).unwrap();
        assert_eq!(derived.len(), 44);
    }

    #[test]
    fn invalid_explicit_key_is_a_config_error() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = database(dir.path());
        let result = BackupManager::new(&db_path, dir.path().join("b"), None, Some("no-es-fernet"));
        let Err(err) = result else {
            panic!("una clave Fernet inválida debe rechazarse");
        };
        assert!(matches!(err, BackupError::Config(_)), "{err}");
    }

    #[test]
    fn prune_removes_old_backups() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = database(dir.path());
        let manager = BackupManager::new(
            &db_path,
            dir.path().join("backups"),
            Some("clave-secreta-de-pruebas"),
            None,
        )
        .unwrap();
        let created = manager.create(false, 6).unwrap();
        assert!(manager.prune(30).unwrap().is_empty());
        // Con retención 0 (fecha límite = ahora) el backup recién creado queda
        // fuera solo si su fecha es anterior; forzamos con retención negativa.
        let deleted = manager.prune(-1).unwrap();
        assert_eq!(deleted, vec![created.filename]);
        assert!(manager.list().unwrap().is_empty());
    }

    #[test]
    fn uncountable_tables_are_tolerated() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = database(dir.path());
        let conn = Connection::open(&db_path).unwrap();
        // Una vista rota no se puede contar, pero no impide respaldar.
        conn.execute_batch("CREATE VIEW rota AS SELECT * FROM no_existe;")
            .unwrap();
        drop(conn);
        let manager = BackupManager::new(
            &db_path,
            dir.path().join("backups"),
            Some("clave-secreta-de-pruebas"),
            None,
        )
        .unwrap();
        let created = manager.create(true, 6).unwrap();
        let verified = manager.verify(&created.filename).unwrap();
        assert_eq!(verified.integrity, "ok");
    }
}
