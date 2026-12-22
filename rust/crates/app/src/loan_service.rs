//! Servicio de préstamos: creación, edición, listado con saldos, anulación
//! auditada, borrado protegido y condonaciones.

use chrono::NaiveDate;
use loan_domain::entities::{Loan, LoanStatus, PendingBalance};
use loan_domain::financial::{CondonationKind, normalize_condonation_amount, pending_balance};
use loan_domain::money::{Money, Rate};
use loan_domain::validators::{
    validate_client_name, validate_frequency, validate_installments, validate_loan_amount,
};
use loan_storage::StorageError;
use loan_storage::loan_repo::{
    CondonationKind as StorageCondonationKind, LoanFilter, LoanRepository, NewLoan,
};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::Connection;
use rust_decimal::Decimal;

use crate::error::AppError;
use crate::format::format_amount;
use crate::normalization::normalize_client_name;

/// Datos para crear un préstamo (tasa como fracción mensual, 0.03 = 3 %).
#[derive(Debug, Clone)]
pub struct CreateLoanInput {
    pub client_name: String,
    pub principal: Decimal,
    pub monthly_rate: Decimal,
    pub start_date: NaiveDate,
    pub notes: String,
    pub installments: Option<i64>,
    pub frequency: String,
    pub due_date: Option<NaiveDate>,
}

/// Datos para editar un préstamo (mismos campos que la creación).
#[derive(Debug, Clone)]
pub struct UpdateLoanInput {
    pub id: i64,
    pub client_name: String,
    pub principal: Decimal,
    pub monthly_rate: Decimal,
    pub start_date: NaiveDate,
    pub notes: String,
    pub installments: Option<i64>,
    pub frequency: String,
    pub due_date: Option<NaiveDate>,
}

/// Préstamo junto a su saldo pendiente.
#[derive(Debug, Clone)]
pub struct LoanWithBalance {
    pub loan: Loan,
    pub balance: PendingBalance,
}

/// Servicio de préstamos.
pub struct LoanService;

impl LoanService {
    /// Valida y normaliza la entrada, y persiste el préstamo con auditoría.
    pub fn create(conn: &Connection, input: &CreateLoanInput) -> Result<i64, AppError> {
        let validated = validate_input(
            &input.client_name,
            input.principal,
            input.monthly_rate,
            input.installments,
            &input.frequency,
        )?;
        let tx = conn.unchecked_transaction()?;
        let id = (|| -> Result<i64, AppError> {
            // Todo préstamo pertenece a un cliente visible en el listado (M-4)
            // y guarda su referencia relacional inmutable `cliente_id`.
            let client_id = loan_storage::client_repo::ClientRepository::new(&tx)
                .get_or_create(&validated.client_name, input.start_date)?;
            let id = LoanRepository::new(&tx).create(&NewLoan {
                client_name: validated.client_name.clone(),
                principal: validated.principal,
                monthly_rate: Rate::new(input.monthly_rate),
                start_date: input.start_date,
                notes: input.notes.trim().to_string(),
                installments: validated.installments,
                frequency: validated.frequency,
                due_date: input.due_date,
                status: LoanStatus::Active,
            })?;
            // Enlace relacional (si la columna `cliente_id` ya existe en esquema).
            let _ = tx.execute(
                "UPDATE prestamos SET cliente_id = ?1 WHERE id = ?2",
                rusqlite::params![client_id, id],
            );
            let rate_pct = input.monthly_rate * Decimal::ONE_HUNDRED;
            let detail = format!(
                "Préstamo #{id} para {} por ${} al {rate_pct} % mensual",
                validated.client_name,
                format_amount(validated.principal.value()),
            );
            let audit = serde_json::json!({
                "prestamo_id": id,
                "cliente": validated.client_name,
                "monto": validated.principal.value().to_string(),
                "tasa": input.monthly_rate.to_string(),
                "fecha": input.start_date.to_string(),
                "cuotas": validated.installments,
                "frecuencia": validated.frequency.as_db(),
            })
            .to_string();
            loan_storage::log_repo::LogRepository::new(&tx).append(
                "PRESTAMO_CREADO",
                &detail,
                Some(&audit),
            )?;
            Ok(id)
        })()?;
        tx.commit()?;
        Ok(id)
    }

    /// Edita un préstamo activo sin abonos ni operaciones derivadas.
    pub fn update(conn: &Connection, input: &UpdateLoanInput) -> Result<bool, AppError> {
        let tx = conn.unchecked_transaction()?;
        let changed = (|| -> Result<bool, AppError> {
            let repo = LoanRepository::new(&tx);
            let loan = repo.get(input.id)?.ok_or(AppError::NotFound("préstamo"))?;
            if loan.status != LoanStatus::Active {
                return Err(AppError::Business(
                    "Los préstamos cerrados solo pueden cambiarse mediante reversión".into(),
                ));
            }
            if PaymentRepository::new(&tx).has_payments(input.id)? {
                return Err(AppError::Business(
                    "No se pueden modificar las condiciones de un préstamo con abonos".into(),
                ));
            }
            if repo.is_derived(input.id)? {
                return Err(AppError::Business(
                    "Los préstamos derivados solo se modifican mediante reversión".into(),
                ));
            }
            let validated = validate_input(
                &input.client_name,
                input.principal,
                input.monthly_rate,
                input.installments,
                &input.frequency,
            )?;
            let mut updated = loan;
            updated.client_name = validated.client_name;
            updated.principal = validated.principal;
            updated.monthly_rate = Rate::new(input.monthly_rate);
            updated.start_date = input.start_date;
            updated.notes = input.notes.trim().to_string();
            updated.installments = validated.installments;
            updated.frequency = validated.frequency;
            updated.due_date = input.due_date;
            let ok = repo.update(&updated)?;
            if ok {
                let rate_pct = updated.monthly_rate.value() * Decimal::ONE_HUNDRED;
                let detail = format!(
                    "Préstamo #{} de {} actualizado (${}, {rate_pct} % mensual)",
                    updated.id,
                    updated.client_name,
                    format_amount(updated.principal.value()),
                );
                let audit = serde_json::json!({
                    "prestamo_id": updated.id,
                    "cliente": updated.client_name,
                    "monto": updated.principal.value().to_string(),
                    "tasa": updated.monthly_rate.value().to_string(),
                    "fecha": updated.start_date.to_string(),
                    "cuotas": updated.installments,
                    "frecuencia": updated.frequency.as_db(),
                })
                .to_string();
                loan_storage::log_repo::LogRepository::new(&tx).append(
                    "PRESTAMO_EDITADO",
                    &detail,
                    Some(&audit),
                )?;
            }
            Ok(ok)
        })()?;
        if changed {
            tx.commit()?;
        }
        Ok(changed)
    }

    /// Borra un préstamo activo sin historial de abonos ni derivados,
    /// limpiando registros relacionados en orden seguro para las FKs.
    pub fn delete(conn: &Connection, loan_id: i64) -> Result<bool, AppError> {
        let tx = conn.unchecked_transaction()?;
        let deleted = {
            let repo = LoanRepository::new(&tx);
            let Some(loan) = repo.get(loan_id)? else {
                return Ok(false);
            };
            if loan.status != LoanStatus::Active {
                return Err(AppError::Business(
                    "Solo se pueden eliminar préstamos activos; use una reversión".into(),
                ));
            }
            if PaymentRepository::new(&tx).has_payments(loan_id)? {
                return Err(AppError::Business(
                    "No se pueden eliminar préstamos con historial de abonos".into(),
                ));
            }
            if repo.is_derived(loan_id)? {
                return Err(AppError::Business(
                    "Los préstamos derivados solo se eliminan mediante reversión".into(),
                ));
            }
            // Orden que respeta las foreign keys (el original ignoraba errores).
            tx.execute(
                "DELETE FROM consolidacion_prestamos WHERE prestamo_original_id = ?1
                 OR consolidacion_id IN
                    (SELECT id FROM consolidaciones WHERE prestamo_consolidado_id = ?1)",
                [loan_id],
            )?;
            tx.execute(
                "DELETE FROM consolidaciones WHERE prestamo_consolidado_id = ?1",
                [loan_id],
            )?;
            tx.execute("DELETE FROM refinanciamientos WHERE prestamo_original_id = ?1 OR prestamo_refinanciado_id = ?1", [loan_id])?;
            tx.execute(
                "DELETE FROM movimientos_proyectados WHERE prestamo_id = ?1",
                [loan_id],
            )?;
            tx.execute(
                "DELETE FROM prestamos_riesgo WHERE prestamo_id = ?1",
                [loan_id],
            )?;
            tx.execute("DELETE FROM abonos WHERE prestamo_id = ?1", [loan_id])?;
            let removed = repo.delete(loan_id)?;
            if removed {
                let detail = format!(
                    "Préstamo #{loan_id} de {} por ${} eliminado",
                    loan.client_name,
                    format_amount(loan.principal.value()),
                );
                let audit = serde_json::json!({
                    "prestamo_id": loan_id,
                    "cliente": loan.client_name,
                    "monto": loan.principal.value().to_string(),
                })
                .to_string();
                loan_storage::log_repo::LogRepository::new(&tx).append(
                    "PRESTAMO_ELIMINADO",
                    &detail,
                    Some(&audit),
                )?;
            }
            removed
        };
        tx.commit()?;
        Ok(deleted)
    }

    /// Anula un préstamo activo con historial, registrando la auditoría en la
    /// misma transacción. No borra el historial financiero.
    pub fn annul(
        conn: &Connection,
        loan_id: i64,
        reason: &str,
        actor: &str,
    ) -> Result<bool, AppError> {
        let reason = reason.trim();
        if reason.is_empty() {
            return Err(AppError::Business(
                "El motivo de anulación es obligatorio".into(),
            ));
        }
        if reason.chars().count() > 200 {
            return Err(AppError::Business(
                "El motivo de anulación no puede superar 200 caracteres".into(),
            ));
        }
        let actor = if actor.trim().is_empty() {
            "sistema"
        } else {
            actor.trim()
        };

        let tx = conn.unchecked_transaction()?;
        let result = (|| -> Result<bool, AppError> {
            let repo = LoanRepository::new(&tx);
            let Some(loan) = repo.get(loan_id)? else {
                return Ok(false);
            };
            if loan.status != LoanStatus::Active {
                return Err(AppError::Business(
                    "Solo se pueden anular préstamos activos".into(),
                ));
            }
            if !PaymentRepository::new(&tx).has_payments(loan_id)? {
                return Err(AppError::Business(
                    "Los préstamos sin historial pueden eliminarse directamente".into(),
                ));
            }
            if !repo.transition_status(loan_id, LoanStatus::Active, LoanStatus::Annulled)? {
                return Ok(false);
            }
            let detail = format!(
                "Préstamo #{loan_id} de {} anulado. Motivo: {reason}",
                loan.client_name
            );
            let audit = serde_json::json!({
                "prestamo_id": loan_id,
                "cliente": loan.client_name,
                "actor": actor,
                "motivo": reason,
                "estado_anterior": "activo",
                "estado_nuevo": "anulado",
            })
            .to_string();
            loan_storage::log_repo::LogRepository::new(&tx).append(
                "PRESTAMO_ANULADO",
                &detail,
                Some(&audit),
            )?;
            Ok(true)
        })()?;
        if result {
            tx.commit()?;
        }
        Ok(result)
    }

    /// Obtiene un préstamo.
    pub fn get(conn: &Connection, loan_id: i64) -> Result<Option<Loan>, AppError> {
        Ok(LoanRepository::new(conn).get(loan_id)?)
    }

    /// Obtiene un préstamo con su saldo a una fecha de referencia.
    pub fn get_with_balance(
        conn: &Connection,
        loan_id: i64,
        reference: NaiveDate,
    ) -> Result<Option<LoanWithBalance>, AppError> {
        let Some(loan) = LoanRepository::new(conn).get(loan_id)? else {
            return Ok(None);
        };
        let entries = PaymentRepository::new(conn).entries_by_loan(loan_id)?;
        let balance = pending_balance(&loan, &entries, reference);
        Ok(Some(LoanWithBalance { loan, balance }))
    }

    /// Lista préstamos con saldos calculados en lote (sin N+1).
    pub fn list_with_balances(
        conn: &Connection,
        filter: &LoanFilter,
        reference: NaiveDate,
    ) -> Result<Vec<LoanWithBalance>, AppError> {
        let loans = LoanRepository::new(conn).list(filter)?;
        let ids: Vec<i64> = loans.iter().map(|loan| loan.id).collect();
        let mut entries = PaymentRepository::new(conn).entries_for_loans(&ids)?;
        Ok(loans
            .into_iter()
            .map(|loan| {
                let payments = entries.remove(&loan.id).unwrap_or_default();
                let balance = pending_balance(&loan, &payments, reference);
                LoanWithBalance { loan, balance }
            })
            .collect())
    }

    /// Condona interés pendiente (optimista, dentro de una transacción).
    /// Incluye la mora clasificada: es el mismo interés y se guarda en la
    /// columna que Python también entiende (decisión FIN-02).
    pub fn condone_interest(
        conn: &Connection,
        loan_id: i64,
        amount: Option<Decimal>,
        reference: NaiveDate,
    ) -> Result<bool, AppError> {
        Self::condone(conn, loan_id, CondonationKind::Interest, amount, reference)
    }

    /// Condona capital pendiente.
    pub fn condone_capital(
        conn: &Connection,
        loan_id: i64,
        amount: Option<Decimal>,
        reference: NaiveDate,
    ) -> Result<bool, AppError> {
        Self::condone(conn, loan_id, CondonationKind::Capital, amount, reference)
    }

    fn condone(
        conn: &Connection,
        loan_id: i64,
        kind: CondonationKind,
        amount: Option<Decimal>,
        reference: NaiveDate,
    ) -> Result<bool, AppError> {
        let storage = match kind {
            CondonationKind::Interest => StorageCondonationKind::Interest,
            CondonationKind::Capital => StorageCondonationKind::Capital,
            CondonationKind::All => StorageCondonationKind::Capital,
        };
        Self::condone_storage(conn, loan_id, storage, amount, reference)
    }

    fn condone_storage(
        conn: &Connection,
        loan_id: i64,
        kind: StorageCondonationKind,
        amount: Option<Decimal>,
        reference: NaiveDate,
    ) -> Result<bool, AppError> {
        let tx = conn.unchecked_transaction()?;
        let result = (|| -> Result<Option<String>, AppError> {
            let repo = LoanRepository::new(&tx);
            let Some(loan) = repo.get(loan_id)? else {
                return Ok(None);
            };
            if loan.status != LoanStatus::Active {
                return Ok(None);
            }
            let entries = PaymentRepository::new(&tx).entries_by_loan(loan_id)?;
            let balance = pending_balance(&loan, &entries, reference);
            let limit = match kind {
                // El interés completo incluye la mora clasificada: se condona
                // como un único interés representable en ambos runtimes.
                StorageCondonationKind::Interest => {
                    Money::new(balance.current_interest.value() + balance.late_interest.value())
                }
                StorageCondonationKind::LateInterest => balance.late_interest,
                _ => balance.capital_pending,
            };
            if limit.value() <= Decimal::ZERO {
                return Ok(None);
            }
            let amount = normalize_condonation_amount(amount, limit)?;
            if amount.value() <= Decimal::ZERO {
                return Ok(None);
            }
            let current = repo.condonations(loan_id)?;
            let previous = match kind {
                StorageCondonationKind::Interest => current.interest,
                StorageCondonationKind::LateInterest => current.late_interest,
                _ => current.capital,
            };
            if !repo.add_condonation(loan_id, kind, amount, previous)? {
                return Err(AppError::Storage(StorageError::Conflict(
                    "La condonación cambió durante la operación".into(),
                )));
            }
            let concept = match kind {
                StorageCondonationKind::Interest => "interés",
                StorageCondonationKind::LateInterest => "mora",
                _ => "capital",
            };
            let detail = format!(
                "Condonación de {concept} por ${} en préstamo #{loan_id} ({})",
                format_amount(amount.value()),
                loan.client_name,
            );
            let audit = serde_json::json!({
                "prestamo_id": loan_id,
                "cliente": loan.client_name,
                "concepto": concept,
                "monto": amount.value().to_string(),
            })
            .to_string();
            let client_name = loan.client_name.clone();
            loan_storage::log_repo::LogRepository::new(&tx).append(
                "CONDONACION",
                &detail,
                Some(&audit),
            )?;
            Ok(Some(client_name))
        })()?;
        if let Some(client_name) = result {
            tx.commit()?;
            let _ = crate::risk_service::RiskService::recalculate_if_changed(
                conn,
                &client_name,
                reference,
                "Actualización automática tras condonación",
            );
            return Ok(true);
        }
        Ok(false)
    }

    /// Elimina condonaciones registradas (tipo `None` = todas).
    pub fn reset_condonations(
        conn: &Connection,
        loan_id: i64,
        kind: Option<StorageCondonationKind>,
    ) -> Result<bool, AppError> {
        let tx = conn.unchecked_transaction()?;
        let result = (|| -> Result<Option<String>, AppError> {
            let repo = LoanRepository::new(&tx);
            let Some(loan) = repo.get(loan_id)? else {
                return Ok(None);
            };
            if loan.status != LoanStatus::Active {
                return Ok(None);
            }
            let changed = repo.reset_condonations(loan_id, kind)?;
            if changed {
                let scope = match kind {
                    Some(StorageCondonationKind::Interest) => "interés",
                    Some(StorageCondonationKind::LateInterest) => "mora",
                    Some(StorageCondonationKind::Capital) => "capital",
                    None => "todas",
                };
                let detail = format!(
                    "Condonaciones ({scope}) eliminadas en préstamo #{loan_id} ({})",
                    loan.client_name,
                );
                let audit = serde_json::json!({
                    "prestamo_id": loan_id,
                    "cliente": loan.client_name,
                    "alcance": scope,
                })
                .to_string();
                loan_storage::log_repo::LogRepository::new(&tx).append(
                    "CONDONACION_ELIMINADA",
                    &detail,
                    Some(&audit),
                )?;
                return Ok(Some(loan.client_name));
            }
            Ok(None)
        })()?;
        if let Some(client_name) = result {
            tx.commit()?;
            let _ = crate::risk_service::RiskService::recalculate_if_changed(
                conn,
                &client_name,
                chrono::Local::now().date_naive(),
                "Actualización automática tras eliminar condonaciones",
            );
            return Ok(true);
        }
        Ok(false)
    }

    /// Condonaciones actuales del préstamo.
    pub fn condonations(
        conn: &Connection,
        loan_id: i64,
    ) -> Result<loan_storage::loan_repo::Condonations, AppError> {
        Ok(LoanRepository::new(conn).condonations(loan_id)?)
    }
}

struct ValidatedInput {
    client_name: String,
    principal: Money,
    installments: Option<u32>,
    frequency: loan_domain::entities::Frequency,
}

fn validate_input(
    client_name: &str,
    principal: Decimal,
    monthly_rate: Decimal,
    installments: Option<i64>,
    frequency: &str,
) -> Result<ValidatedInput, AppError> {
    let name = validate_client_name(client_name)?;
    let principal = validate_loan_amount(principal)?;
    if monthly_rate < Decimal::ZERO || monthly_rate > Decimal::ONE {
        return Err(AppError::Domain(loan_domain::FinancialError::InvalidRate));
    }
    let installments = validate_installments(installments)?;
    let frequency = validate_frequency(frequency)?;
    Ok(ValidatedInput {
        client_name: normalize_client_name(&name),
        principal,
        installments,
        frequency,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use loan_storage::db::Database;

    fn db() -> Database {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        db
    }

    fn date(y: i32, m: u32, d: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, d).unwrap()
    }

    fn create_input() -> CreateLoanInput {
        CreateLoanInput {
            client_name: "  ramón cardona ".into(),
            principal: Decimal::from(1000),
            monthly_rate: Decimal::new(3, 2),
            start_date: date(2024, 1, 1),
            notes: "nota".into(),
            installments: Some(10),
            frequency: "mensual".into(),
            due_date: Some(date(2024, 2, 1)),
        }
    }

    #[test]
    fn fractional_rates_roundtrip_without_quantization() {
        // Regresión: la tasa no debe pasar por Money (2 decimales).
        let db = db();
        for (index, rate) in ["0.025", "0.004", "0.0125"].into_iter().enumerate() {
            let mut input = create_input();
            // El nombre no admite dígitos (regla del sistema original).
            input.client_name = format!("Cliente {}", ["Uno", "Dos", "Tres"][index]);
            input.monthly_rate = Decimal::from_str_exact(rate).unwrap();
            let id = LoanService::create(db.connection(), &input).unwrap();
            let loan = LoanService::get(db.connection(), id).unwrap().unwrap();
            assert_eq!(loan.monthly_rate.value().to_string(), rate, "alta");

            let update = UpdateLoanInput {
                id,
                client_name: loan.client_name.clone(),
                principal: Decimal::from(2000),
                monthly_rate: Decimal::from_str_exact(rate).unwrap(),
                start_date: loan.start_date,
                notes: String::new(),
                installments: None,
                frequency: "mensual".into(),
                due_date: None,
            };
            assert!(LoanService::update(db.connection(), &update).unwrap());
            let loan = LoanService::get(db.connection(), id).unwrap().unwrap();
            assert_eq!(loan.monthly_rate.value().to_string(), rate, "edición");
        }
    }

    #[test]
    fn create_validates_and_normalizes() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        let loan = LoanService::get(db.connection(), id).unwrap().unwrap();
        assert_eq!(loan.client_name, "Ramon Cardona");
        assert_eq!(loan.principal, Money::parse("1000").unwrap());
        assert_eq!(loan.start_date, date(2024, 1, 1));
    }

    #[test]
    fn create_rejects_invalid_values() {
        let db = db();
        let mut input = create_input();
        input.principal = Decimal::from(99);
        assert!(matches!(
            LoanService::create(db.connection(), &input),
            Err(AppError::Validation(_))
        ));
        let mut input = create_input();
        input.monthly_rate = Decimal::new(150, 2);
        assert!(matches!(
            LoanService::create(db.connection(), &input),
            Err(AppError::Domain(loan_domain::FinancialError::InvalidRate))
        ));
    }

    #[test]
    fn update_blocked_after_payment() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        let mut update = UpdateLoanInput {
            id,
            client_name: "Otro Nombre".into(),
            principal: Decimal::from(2000),
            monthly_rate: Decimal::new(2, 2),
            start_date: date(2024, 1, 5),
            notes: String::new(),
            installments: None,
            frequency: "quincenal".into(),
            due_date: None,
        };
        assert!(LoanService::update(db.connection(), &update).unwrap());
        let loan = LoanService::get(db.connection(), id).unwrap().unwrap();
        assert_eq!(loan.client_name, "Otro Nombre");
        assert_eq!(loan.frequency, loan_domain::entities::Frequency::Biweekly);

        loan_storage::payment_repo::PaymentRepository::new(db.connection())
            .insert(&loan_storage::payment_repo::NewPayment {
                loan_id: id,
                amount: Money::parse("10").unwrap(),
                date: date(2024, 1, 10),
                kind: loan_domain::entities::PaymentKind::Capital,
                notes: String::new(),
                capital: Money::parse("10").unwrap(),
                interest: Money::ZERO,
                late_interest: Money::ZERO,
                extra_interest: Money::ZERO,
            })
            .unwrap();
        update.principal = Decimal::from(3000);
        assert!(matches!(
            LoanService::update(db.connection(), &update),
            Err(AppError::Business(_))
        ));
    }

    #[test]
    fn annul_requires_history_and_reason_and_writes_audit() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        assert!(matches!(
            LoanService::annul(db.connection(), id, "motivo", "tester"),
            Err(AppError::Business(_))
        ));
        loan_storage::payment_repo::PaymentRepository::new(db.connection())
            .insert(&loan_storage::payment_repo::NewPayment {
                loan_id: id,
                amount: Money::parse("10").unwrap(),
                date: date(2024, 1, 10),
                kind: loan_domain::entities::PaymentKind::Capital,
                notes: String::new(),
                capital: Money::parse("10").unwrap(),
                interest: Money::ZERO,
                late_interest: Money::ZERO,
                extra_interest: Money::ZERO,
            })
            .unwrap();
        assert!(matches!(
            LoanService::annul(db.connection(), id, "  ", "tester"),
            Err(AppError::Business(_))
        ));
        assert!(LoanService::annul(db.connection(), id, "error de captura", "tester").unwrap());
        let loan = LoanService::get(db.connection(), id).unwrap().unwrap();
        assert_eq!(loan.status, LoanStatus::Annulled);
        assert!(matches!(
            LoanService::annul(db.connection(), id, "otra vez", "tester"),
            Err(AppError::Business(_))
        ));
        let audit: String = db
            .connection()
            .query_row(
                "SELECT datos_json FROM logs WHERE accion = 'PRESTAMO_ANULADO'",
                [],
                |row| row.get(0),
            )
            .unwrap();
        assert!(audit.contains("\"prestamo_id\""));
        assert!(audit.contains("error de captura"));
    }

    #[test]
    fn derived_and_closed_loans_are_guarded() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        let other = LoanService::create(db.connection(), &create_input()).unwrap();
        let update = UpdateLoanInput {
            id,
            client_name: "Ana".into(),
            principal: Decimal::from(2000),
            monthly_rate: Decimal::new(2, 2),
            start_date: date(2024, 1, 5),
            notes: String::new(),
            installments: None,
            frequency: "mensual".into(),
            due_date: None,
        };

        // Derivado: un refinanciamiento lo referencia.
        db.connection()
            .execute(
                "INSERT INTO refinanciamientos
                 (prestamo_original_id, prestamo_refinanciado_id, fecha_refinanciamiento,
                  saldo_pendiente_original, interes_original, nuevo_capital_total,
                  nueva_tasa_interes)
                 VALUES (?1, ?2, '2024-02-01', 100, 10, 110, 0.02)",
                [other, id],
            )
            .unwrap();
        assert!(matches!(
            LoanService::update(db.connection(), &update),
            Err(AppError::Business(_))
        ));
        assert!(matches!(
            LoanService::delete(db.connection(), id),
            Err(AppError::Business(_))
        ));

        // Cerrado: se bloquea igual.
        db.connection()
            .execute(
                "UPDATE prestamos SET estado = 'pagado' WHERE id = ?1",
                [other],
            )
            .unwrap();
        let mut closed = update.clone();
        closed.id = other;
        assert!(matches!(
            LoanService::update(db.connection(), &closed),
            Err(AppError::Business(_))
        ));
        assert!(matches!(
            LoanService::delete(db.connection(), other),
            Err(AppError::Business(_))
        ));
    }

    #[test]
    fn condonations_are_managed_per_kind() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        assert!(
            LoanService::condone_interest(
                db.connection(),
                id,
                Some(Decimal::from(5)),
                date(2024, 2, 1)
            )
            .unwrap()
        );
        assert!(
            LoanService::condone_capital(
                db.connection(),
                id,
                Some(Decimal::from(7)),
                date(2024, 2, 1)
            )
            .unwrap()
        );
        let current = LoanService::condonations(db.connection(), id).unwrap();
        assert!(current.interest.is_positive());
        assert!(current.capital.is_positive());
        assert!(LoanService::reset_condonations(db.connection(), id, None).unwrap());
        let current = LoanService::condonations(db.connection(), id).unwrap();
        assert!(!current.interest.is_positive());
        // Préstamo inexistente: sin efecto, sin error.
        assert!(
            !LoanService::condone_interest(db.connection(), 999, None, date(2024, 2, 1)).unwrap()
        );
        assert!(!LoanService::reset_condonations(db.connection(), 999, None).unwrap());
        // Condena mayor que el saldo se recorta al límite.
        assert!(
            LoanService::condone_interest(
                db.connection(),
                id,
                Some(Decimal::from(1_000_000)),
                date(2024, 2, 1)
            )
            .unwrap()
        );
    }

    #[test]
    fn balances_and_lists_with_filters() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        let today = date(2024, 2, 10);
        let item = LoanService::get_with_balance(db.connection(), id, today)
            .unwrap()
            .unwrap();
        assert!(item.balance.capital_pending.is_positive());
        assert!(
            LoanService::get_with_balance(db.connection(), 999, today)
                .unwrap()
                .is_none()
        );
        let filter = loan_storage::loan_repo::LoanFilter {
            client: Some("Ramon Cardona".into()),
            status: Some(LoanStatus::Active),
            limit: 10,
            offset: 0,
            order: loan_storage::loan_repo::LoanOrder::RecentFirst,
        };
        let items = LoanService::list_with_balances(db.connection(), &filter, today).unwrap();
        assert_eq!(items.len(), 1);
        let empty = loan_storage::loan_repo::LoanFilter {
            client: Some("Nadie".into()),
            ..filter
        };
        assert!(
            LoanService::list_with_balances(db.connection(), &empty, today)
                .unwrap()
                .is_empty()
        );
    }

    fn add_payment(conn: &Connection, loan_id: i64) {
        loan_storage::payment_repo::PaymentRepository::new(conn)
            .insert(&loan_storage::payment_repo::NewPayment {
                loan_id,
                amount: Money::parse("10").unwrap(),
                date: date(2024, 1, 10),
                kind: loan_domain::entities::PaymentKind::Capital,
                notes: String::new(),
                capital: Money::parse("10").unwrap(),
                interest: Money::ZERO,
                late_interest: Money::ZERO,
                extra_interest: Money::ZERO,
            })
            .unwrap();
    }

    #[test]
    fn annul_validation_actor_and_missing() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        // Motivo demasiado largo.
        assert!(matches!(
            LoanService::annul(db.connection(), id, &"x".repeat(201), "tester"),
            Err(AppError::Business(_))
        ));
        // Préstamo inexistente: sin efecto, sin error.
        assert!(!LoanService::annul(db.connection(), 999, "motivo", "tester").unwrap());
        // Actor vacío: se atribuye al sistema.
        add_payment(db.connection(), id);
        assert!(LoanService::annul(db.connection(), id, "motivo", "   ").unwrap());
        let audit: String = db
            .connection()
            .query_row(
                "SELECT datos_json FROM logs WHERE accion = 'PRESTAMO_ANULADO'",
                [],
                |row| row.get(0),
            )
            .unwrap();
        assert!(audit.contains("\"actor\":\"sistema\""), "{audit}");
    }

    #[test]
    fn annul_transition_race_is_a_noop() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        add_payment(db.connection(), id);
        // La transición no cambia nada: se informa false y no se escribe log.
        db.connection()
            .execute_batch(
                "CREATE TRIGGER block_status BEFORE UPDATE OF estado ON prestamos
                 BEGIN SELECT RAISE(IGNORE); END;",
            )
            .unwrap();
        assert!(!LoanService::annul(db.connection(), id, "motivo", "tester").unwrap());
        let audit: i64 = db
            .connection()
            .query_row(
                "SELECT COUNT(*) FROM logs WHERE accion = 'PRESTAMO_ANULADO'",
                [],
                |row| row.get(0),
            )
            .unwrap();
        assert_eq!(audit, 0);
    }

    #[test]
    fn condonation_guards_and_late_interest() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        // En la fecha de inicio no hay interés devengado.
        assert!(
            !LoanService::condone_interest(db.connection(), id, None, date(2024, 1, 1)).unwrap()
        );
        // Monto cero: no hace nada.
        assert!(
            !LoanService::condone_interest(
                db.connection(),
                id,
                Some(Decimal::ZERO),
                date(2024, 2, 1)
            )
            .unwrap()
        );
        // Mora pendiente con cuotas y fecha tardía: se condona como parte del
        // interés único (FIN-02), nunca en su columna propia.
        assert!(
            LoanService::condone_interest(
                db.connection(),
                id,
                Some(Decimal::from(1)),
                date(2024, 6, 1)
            )
            .unwrap()
        );
        let mora_condonada: f64 = db
            .connection()
            .query_row(
                "SELECT COALESCE(interes_mora_condonado, 0) FROM prestamos WHERE id = ?1",
                [id],
                |row| row.get(0),
            )
            .unwrap();
        assert_eq!(mora_condonada, 0.0, "la mora no se condona por separado");
        // El mapeo `All` apunta a capital.
        assert!(
            LoanService::condone(
                db.connection(),
                id,
                CondonationKind::All,
                Some(Decimal::from(2)),
                date(2024, 2, 1)
            )
            .unwrap()
        );
        // Préstamo cerrado: condonar y reiniciar no tienen efecto.
        db.connection()
            .execute("UPDATE prestamos SET estado = 'pagado' WHERE id = ?1", [id])
            .unwrap();
        assert!(
            !LoanService::condone_interest(db.connection(), id, None, date(2024, 2, 1)).unwrap()
        );
        assert!(!LoanService::reset_condonations(db.connection(), id, None).unwrap());
    }

    #[test]
    fn condonation_conflict_is_reported() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        db.connection()
            .execute_batch(
                "CREATE TRIGGER block_condonation BEFORE UPDATE OF interes_corriente_condonado
                 ON prestamos BEGIN SELECT RAISE(IGNORE); END;",
            )
            .unwrap();
        let err = LoanService::condone_interest(
            db.connection(),
            id,
            Some(Decimal::from(1)),
            date(2024, 2, 1),
        )
        .unwrap_err();
        assert!(matches!(err, AppError::Storage(StorageError::Conflict(_))));
    }

    #[test]
    fn delete_blocked_with_history() {
        let db = db();
        let id = LoanService::create(db.connection(), &create_input()).unwrap();
        loan_storage::payment_repo::PaymentRepository::new(db.connection())
            .insert(&loan_storage::payment_repo::NewPayment {
                loan_id: id,
                amount: Money::parse("10").unwrap(),
                date: date(2024, 1, 10),
                kind: loan_domain::entities::PaymentKind::Capital,
                notes: String::new(),
                capital: Money::parse("10").unwrap(),
                interest: Money::ZERO,
                late_interest: Money::ZERO,
                extra_interest: Money::ZERO,
            })
            .unwrap();
        assert!(matches!(
            LoanService::delete(db.connection(), id),
            Err(AppError::Business(_))
        ));
    }
}
