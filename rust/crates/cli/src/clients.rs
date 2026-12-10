//! Mantenimiento de clientes: sincronización de agregados desde préstamos.

use std::path::Path;

use chrono::Local;
use loan_app::client_service::ClientService;
use loan_storage::db::Database;

use crate::error::CliError;

/// Crea los clientes que faltan a partir de los préstamos y refresca sus
/// agregados. Devuelve cuántos clientes se procesaron.
pub fn sync(path: &Path) -> Result<usize, CliError> {
    let mut db = Database::open(path)?;
    db.migrate()?;
    let today = Local::now().date_naive();
    Ok(ClientService::sync_from_loans(db.connection(), today)?)
}

#[cfg(test)]
mod tests {
    use super::*;
    use loan_storage::client_repo::ClientRepository;
    use rusqlite::Connection;

    #[test]
    fn sync_creates_clients_from_loans() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("db.sqlite");
        // BD mínima migrada por la propia herramienta.
        let mut db = Database::open(&path).unwrap();
        db.migrate().unwrap();
        db.connection()
            .execute(
                "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha, estado)
                 VALUES ('Ana Pérez', 100, 0.03, '2024-01-01', 'activo'),
                        ('Ana Pérez', 200, 0.03, '2024-02-01', 'pagado'),
                        ('Beto', 50, 0.02, '2024-03-01', 'activo')",
                [],
            )
            .unwrap();
        drop(db);

        let processed = sync(&path).unwrap();
        assert_eq!(processed, 2);

        let conn = Connection::open(&path).unwrap();
        let repo = ClientRepository::new(&conn);
        let ana = repo.get_by_name("Ana Pérez").unwrap().unwrap();
        assert_eq!(ana.historical_loans, 2);
        assert_eq!(ana.active_loans, 1);
        assert_eq!(ana.finished_loans, 1);
    }
}
