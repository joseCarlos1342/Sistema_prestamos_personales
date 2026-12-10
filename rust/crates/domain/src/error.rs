//! Errores de dominio financiero.

use thiserror::Error;

/// Errores recuperables de las operaciones de dominio.
#[derive(Debug, Error, PartialEq, Eq)]
pub enum FinancialError {
    #[error("El monto no es válido")]
    InvalidAmount,
    #[error("El monto debe ser mayor a cero")]
    AmountMustBePositive,
    #[error("El monto del abono debe ser al menos un centavo")]
    AmountBelowCent,
    #[error("El monto del abono no puede exceder $100,000,000")]
    AmountTooLarge,
    #[error("La tasa de interés no es válida")]
    InvalidRate,
    #[error("La fecha no es válida")]
    InvalidDate,
    #[error("No se pueden registrar abonos futuros")]
    FuturePaymentDate,
    #[error("El préstamo no existe")]
    LoanNotFound,
    #[error("Solo se pueden abonar préstamos activos")]
    LoanNotActive,
    #[error("La fecha del abono no puede ser anterior al préstamo")]
    BeforeLoanDate,
    #[error("La fecha del abono no puede ser anterior al último pago registrado")]
    BeforeLastPayment,
    #[error("El tipo de condonación no es válido")]
    InvalidCondonationKind,
    #[error("El monto de condonación no es válido")]
    InvalidCondonationAmount,
    #[error("El monto de condonación no puede ser negativo")]
    NegativeCondonation,
    #[error("Las observaciones no pueden exceder 500 caracteres")]
    NotesTooLong,
}
