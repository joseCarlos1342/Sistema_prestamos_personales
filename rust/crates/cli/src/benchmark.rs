//! Arnés de benchmarks reproducible (FASE 22).
//!
//! Mide el cálculo de saldos de toda la cartera con las mismas consultas por
//! lote que usa la aplicación. El resultado incluye un checksum para
//! verificar que ambos runtimes calculan lo mismo.

use std::path::Path;
use std::time::{Duration, Instant};

use chrono::Local;
use loan_app::loan_service::LoanService;
use loan_domain::money::Money;
use loan_storage::db::Database;
use loan_storage::loan_repo::LoanFilter;

use crate::error::CliError;

/// Resultado de un benchmark.
#[derive(Debug, Clone, PartialEq)]
pub struct BenchmarkResult {
    pub iterations: u32,
    pub loans: usize,
    pub elapsed: Duration,
    pub per_iteration: Duration,
    pub checksum: String,
}

/// Mide `iterations` cálculos completos de saldos.
pub fn balances(path: &Path, iterations: u32) -> Result<BenchmarkResult, CliError> {
    let mut db = Database::open(path)?;
    db.migrate()?;
    let today = Local::now().date_naive();
    let filter = LoanFilter {
        limit: 1_000_000,
        ..Default::default()
    };

    // Calentamiento (cachés del sistema operativo y de SQLite).
    let warmup = LoanService::list_with_balances(db.connection(), &filter, today)?;
    let loans = warmup.len();
    let checksum = warmup
        .iter()
        .fold(Money::ZERO, |acc, item| acc + item.balance.total());

    let start = Instant::now();
    for _ in 0..iterations {
        let _ = LoanService::list_with_balances(db.connection(), &filter, today)?;
    }
    let elapsed = start.elapsed();

    Ok(BenchmarkResult {
        iterations,
        loans,
        elapsed,
        per_iteration: elapsed / iterations.max(1),
        checksum: checksum.to_string(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn benchmark_runs_and_reports_loans() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("db.sqlite");
        let mut db = Database::open(&path).unwrap();
        db.migrate().unwrap();
        db.connection()
            .execute(
                "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha, estado)
                 VALUES ('Ana', 1000, 0.03, '2024-01-01', 'activo')",
                [],
            )
            .unwrap();
        drop(db);
        let result = balances(&path, 2).unwrap();
        assert_eq!(result.iterations, 2);
        assert_eq!(result.loans, 1);
        assert!(result.elapsed > Duration::ZERO);
        assert!(!result.checksum.is_empty());
    }
}
