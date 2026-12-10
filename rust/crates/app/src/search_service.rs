//! Búsqueda global de clientes y préstamos.

use loan_domain::entities::{Client, Loan};
use loan_storage::client_repo::ClientRepository;
use loan_storage::loan_repo::LoanRepository;
use rusqlite::Connection;

use crate::error::AppError;

/// Resultados de búsqueda.
#[derive(Debug, Clone, Default)]
pub struct SearchResults {
    pub clients: Vec<Client>,
    pub loans: Vec<Loan>,
}

/// Busca clientes por nombre y préstamos por cliente o ID.
///
/// La comparación usa la función SQL `NORMALIZE` (sin acentos, minúsculas),
/// igual que el sistema original, y `limit` acota cada grupo.
pub fn search(conn: &Connection, query: &str, limit: i64) -> Result<SearchResults, AppError> {
    let query = query.trim();
    if query.is_empty() {
        return Ok(SearchResults::default());
    }
    let limit = limit.clamp(1, 500);

    let mut clients_statement = conn.prepare(
        "SELECT id, nombre, fecha_registro, puntaje_crediticio, categoria_riesgo,
                total_prestamos_historicos, total_abonado_historico, promedio_dias_pago,
                prestamos_finalizados, prestamos_activos, ultimo_prestamo,
                observaciones_cliente, fecha_ultima_actualizacion
         FROM clientes
         WHERE NORMALIZE(nombre) LIKE '%' || NORMALIZE(?1) || '%'
         ORDER BY puntaje_crediticio DESC, nombre LIMIT ?2",
    )?;
    let clients = clients_statement
        .query_map(
            rusqlite::params![query, limit],
            ClientRepository::map_row_public,
        )?
        .collect::<Result<Vec<_>, _>>()?;

    let numeric_id: Option<i64> = query.parse().ok();
    let mut loans_statement = conn.prepare(
        "SELECT id, nombre_cliente, monto, interes, fecha, observaciones, cuotas,
                frecuencia_pago, fecha_vencimiento, estado, capital_condonado,
                interes_corriente_condonado, interes_mora_condonado
         FROM prestamos
         WHERE NORMALIZE(nombre_cliente) LIKE '%' || NORMALIZE(?1) || '%'
            OR id = ?2
         ORDER BY fecha DESC, id DESC LIMIT ?3",
    )?;
    let loans = loans_statement
        .query_map(
            rusqlite::params![query, numeric_id, limit],
            LoanRepository::map_row_public,
        )?
        .collect::<Result<Vec<_>, _>>()?;

    Ok(SearchResults { clients, loans })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::loan_service::{CreateLoanInput, LoanService};
    use loan_storage::db::Database;
    use rust_decimal::Decimal;

    fn db() -> Database {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        db
    }

    #[test]
    fn finds_clients_without_accents_and_loans_by_id_or_name() {
        let db = db();
        let id = LoanService::create(
            db.connection(),
            &CreateLoanInput {
                client_name: "Ana Pérez".into(),
                principal: Decimal::from(1000),
                monthly_rate: Decimal::new(3, 2),
                start_date: chrono::NaiveDate::from_ymd_opt(2024, 1, 1).unwrap(),
                notes: String::new(),
                installments: None,
                frequency: "mensual".into(),
                due_date: None,
            },
        )
        .unwrap();
        crate::client_service::ClientService::get_or_create(
            db.connection(),
            "Ana Perez",
            chrono::NaiveDate::from_ymd_opt(2026, 12, 8).unwrap(),
        )
        .unwrap();

        let results = search(db.connection(), "ana perez", 10).unwrap();
        assert_eq!(results.clients.len(), 1);
        assert_eq!(results.loans.len(), 1);
        assert_eq!(results.loans[0].id, id);

        let by_id = search(db.connection(), &id.to_string(), 10).unwrap();
        assert_eq!(by_id.loans.len(), 1);

        let none = search(db.connection(), "no-existe", 10).unwrap();
        assert!(none.clients.is_empty());
        assert!(none.loans.is_empty());

        let empty = search(db.connection(), "   ", 10).unwrap();
        assert!(empty.clients.is_empty());
    }

    #[test]
    fn corrupt_client_row_in_search_is_an_error() {
        let db = db();
        db.connection()
            .execute(
                "INSERT INTO clientes (nombre, fecha_registro, ultimo_prestamo)
                 VALUES ('Ana', '2024-01-01', 'no-es-fecha')",
                [],
            )
            .unwrap();
        assert!(search(db.connection(), "ana", 10).is_err());
    }

    #[test]
    fn corrupt_loan_row_in_search_is_an_error() {
        let db = db();
        db.connection()
            .execute(
                "INSERT INTO prestamos (nombre_cliente, monto, fecha)
                 VALUES ('Ana', 1000, 'basura')",
                [],
            )
            .unwrap();
        assert!(search(db.connection(), "ana", 10).is_err());
    }
}
