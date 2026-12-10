//! Error de persistencia.

use thiserror::Error;

#[derive(Debug, Error)]
pub enum StorageError {
    #[error("error de SQLite: {0}")]
    Sqlite(#[from] rusqlite::Error),
    #[error("error de dominio: {0}")]
    Domain(#[from] loan_domain::FinancialError),
    #[error("dato inválido en la base de datos: {0}")]
    InvalidData(String),
    #[error("registro no encontrado")]
    NotFound,
    #[error("conflicto de concurrencia: {0}")]
    Conflict(String),
}
