//! Errores del CLI con mensajes claros (sin detalles internos sensibles).

use thiserror::Error;

#[derive(Debug, Error)]
pub enum CliError {
    #[error("error de E/S: {0}")]
    Io(#[from] std::io::Error),
    #[error("error de SQLite: {0}")]
    Sqlite(#[from] rusqlite::Error),
    #[error("error de JSON: {0}")]
    Json(#[from] serde_json::Error),
    #[error("error de almacenamiento: {0}")]
    Storage(#[from] loan_storage::StorageError),
    #[error("error de aplicación: {0}")]
    App(#[from] loan_app::AppError),
    #[error("error de HTTP: {0}")]
    Http(#[from] reqwest::Error),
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
    #[error("operación remota fallida: {0}")]
    Remote(String),
    #[error(transparent)]
    Backup(#[from] loan_backup::BackupError),
}
