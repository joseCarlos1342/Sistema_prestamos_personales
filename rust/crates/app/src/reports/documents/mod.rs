//! Documentos PDF concretos.
//!
//! Cada submódulo define un modelo de informe tipado y su composición visual.
//! Los modelos conservan los importes como [`loan_domain::money::Money`] y las
//! fechas como [`chrono::NaiveDate`] hasta el momento de dibujar.

pub mod business;
pub mod calendar;
pub mod client;
pub mod portfolio;
pub mod receipt;
pub mod refinancing;
pub mod simulation;
pub mod statement;
