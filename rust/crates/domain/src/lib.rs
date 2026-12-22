//! Dominio financiero del sistema de préstamos personales.
//!
//! Este crate es puro: no realiza I/O ni conoce la base de datos. Contiene los
//! tipos de dominio (dinero, tasas, préstamos, abonos) y las reglas de cálculo
//! financiero que la migración debe preservar con exactitud.
//!
//! Reglas monetarias:
//! - [`Money`] siempre se almacena con 2 decimales (centavos) redondeando
//!   `ROUND_HALF_UP` (mitad fuera de cero), equivalente al comportamiento del
//!   sistema Python original basado en `decimal.Decimal`.
//! - Los cálculos intermedios de interés usan [`rust_decimal::Decimal`] sin
//!   cuantizar y solo se redondean al final, igual que el original.

pub mod amortization;
pub mod dates;
pub mod entities;
pub mod error;
pub mod financial;
pub mod money;
pub mod normalization;
pub mod risk;
pub mod scoring;
pub mod totp;
pub mod validators;

pub use entities::{
    Client, Frequency, Loan, LoanStatus, Payment, PaymentEntry, PaymentKind, PaymentSplit,
    PendingBalance, RiskLevel,
};
pub use error::FinancialError;
pub use money::{Money, Rate};
