//! Error de la capa de aplicación.

use thiserror::Error;

#[derive(Debug, Error)]
pub enum AppError {
    #[error(transparent)]
    Storage(#[from] loan_storage::StorageError),
    #[error(transparent)]
    Domain(#[from] loan_domain::FinancialError),
    #[error(transparent)]
    Validation(#[from] loan_domain::validators::ValidationError),
    #[error("no encontrado: {0}")]
    NotFound(&'static str),
    #[error("{0}")]
    Business(String),
}

impl From<rusqlite::Error> for AppError {
    fn from(value: rusqlite::Error) -> Self {
        Self::Storage(loan_storage::StorageError::Sqlite(value))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rusqlite_errors_become_storage_errors() {
        let error: AppError = rusqlite::Error::InvalidQuery.into();
        assert!(matches!(
            error,
            AppError::Storage(loan_storage::StorageError::Sqlite(_))
        ));
        assert!(error.to_string().contains("SQLite"));
    }

    #[test]
    fn display_messages_are_stable() {
        assert_eq!(
            AppError::NotFound("préstamo").to_string(),
            "no encontrado: préstamo"
        );
        assert_eq!(AppError::Business("motivo".into()).to_string(), "motivo");
        let validation: AppError =
            loan_domain::validators::ValidationError::ClientNameRequired.into();
        assert!(matches!(validation, AppError::Validation(_)));
    }
}
