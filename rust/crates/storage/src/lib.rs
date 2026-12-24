//! Persistencia SQLite del sistema de préstamos.
//!
//! Mantiene compatibilidad total con la base de datos histórica del sistema
//! Flask: mismas tablas y columnas, migraciones aditivas e idempotentes.
//! La lógica financiera vive en `loan-domain`; este crate solo persiste.

pub mod client_repo;
pub mod config_repo;
pub mod db;
pub mod error;
pub mod loan_repo;
pub mod log_repo;
pub mod mappers;
pub mod notification_repo;
pub mod payment_repo;
pub mod portal_repo;
pub mod proof_repo;
pub mod user_repo;

pub use db::{AppliedMigration, Database};
pub use error::StorageError;
