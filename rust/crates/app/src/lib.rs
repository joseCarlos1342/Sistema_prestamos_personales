//! Servicios de aplicación: orquestan dominio y persistencia.

pub mod cashflow_service;
pub mod client_service;
pub mod consolidation_service;
pub mod dashboard_service;
pub mod error;
pub mod format;
pub mod loan_service;
pub mod normalization;
pub mod payment_service;
pub mod reports;
pub mod risk_service;
pub mod search_service;
pub mod statistics_service;
pub mod two_factor;

pub use error::AppError;
