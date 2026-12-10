//! Servicio de clientes: sincronización desde préstamos, estadísticas y
//! actualización de puntaje con historial.

use chrono::NaiveDate;
use loan_domain::entities::Client;
use loan_storage::client_repo::ClientRepository;
use loan_storage::loan_repo::LoanRepository;
use rusqlite::Connection;

use crate::error::AppError;

/// Servicio de clientes.
pub struct ClientService;

impl ClientService {
    /// Lista clientes ordenados por puntaje.
    pub fn list(conn: &Connection, limit: i64, offset: i64) -> Result<Vec<Client>, AppError> {
        Ok(ClientRepository::new(conn).list(limit, offset)?)
    }

    /// Obtiene un cliente por nombre.
    pub fn get_by_name(conn: &Connection, name: &str) -> Result<Option<Client>, AppError> {
        Ok(ClientRepository::new(conn).get_by_name(name)?)
    }

    /// Obtiene o crea un cliente.
    pub fn get_or_create(conn: &Connection, name: &str, today: NaiveDate) -> Result<i64, AppError> {
        Ok(ClientRepository::new(conn).get_or_create(name, today)?)
    }

    /// Crea los clientes que faltan a partir de los préstamos existentes y
    /// refresca sus agregados. Devuelve cuántos clientes se procesaron.
    pub fn sync_from_loans(conn: &Connection, today: NaiveDate) -> Result<usize, AppError> {
        let repo = ClientRepository::new(conn);
        for name in repo.missing_from_loans()? {
            repo.get_or_create(&name, today)?;
        }
        Self::recalc_all(conn, today)
    }

    /// Recalcula los agregados almacenados de todos los clientes.
    pub fn recalc_all(conn: &Connection, today: NaiveDate) -> Result<usize, AppError> {
        let repo = ClientRepository::new(conn);
        let mut processed = 0;
        let mut offset = 0;
        loop {
            let page = repo.list(500, offset)?;
            if page.is_empty() {
                break;
            }
            for client in &page {
                repo.refresh_stats(client.id, today)?;
                processed += 1;
            }
            offset += 500;
        }
        Ok(processed)
    }

    /// Actualiza el puntaje validando el rango [0, 1000] y registra historial.
    pub fn update_score(
        conn: &Connection,
        client_id: i64,
        score: i32,
        reason: &str,
        today: NaiveDate,
    ) -> Result<bool, AppError> {
        if !(0..=1000).contains(&score) {
            return Err(AppError::Business(
                "El puntaje debe estar entre 0 y 1000".into(),
            ));
        }
        Ok(ClientRepository::new(conn).update_score(client_id, score, reason, today)?)
    }

    /// Número total de préstamos registrados (métrica de contexto).
    pub fn loans_count(conn: &Connection) -> Result<i64, AppError> {
        Ok(LoanRepository::new(conn).count(&Default::default())?)
    }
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

    fn today() -> NaiveDate {
        NaiveDate::from_ymd_opt(2026, 12, 8).unwrap()
    }

    #[test]
    fn sync_creates_clients_from_loans_and_refreshes() {
        let db = db();
        LoanService::create(
            db.connection(),
            &CreateLoanInput {
                client_name: "Ana Pérez".into(),
                principal: Decimal::from(1000),
                monthly_rate: Decimal::new(3, 2),
                start_date: NaiveDate::from_ymd_opt(2024, 1, 1).unwrap(),
                notes: String::new(),
                installments: None,
                frequency: "mensual".into(),
                due_date: None,
            },
        )
        .unwrap();
        let processed = ClientService::sync_from_loans(db.connection(), today()).unwrap();
        assert_eq!(processed, 1);
        let client = ClientService::get_by_name(db.connection(), "Ana Perez")
            .unwrap()
            .expect("cliente creado");
        assert_eq!(client.historical_loans, 1);
        assert_eq!(client.active_loans, 1);
    }

    #[test]
    fn loans_count_reports_created_loans() {
        let db = db();
        assert_eq!(ClientService::loans_count(db.connection()).unwrap(), 0);
        LoanService::create(
            db.connection(),
            &CreateLoanInput {
                client_name: "Ana".into(),
                principal: Decimal::from(1000),
                monthly_rate: Decimal::new(3, 2),
                start_date: NaiveDate::from_ymd_opt(2024, 1, 1).unwrap(),
                notes: String::new(),
                installments: None,
                frequency: "mensual".into(),
                due_date: None,
            },
        )
        .unwrap();
        assert_eq!(ClientService::loans_count(db.connection()).unwrap(), 1);
    }

    #[test]
    fn score_is_validated_and_recorded() {
        let db = db();
        let id = ClientService::get_or_create(db.connection(), "Ana", today()).unwrap();
        assert!(matches!(
            ClientService::update_score(db.connection(), id, 1001, "x", today()),
            Err(AppError::Business(_))
        ));
        assert!(ClientService::update_score(db.connection(), id, 750, "manual", today()).unwrap());
        let client = ClientService::get_by_name(db.connection(), "Ana")
            .unwrap()
            .unwrap();
        assert_eq!(client.credit_score, 750);
    }
}
