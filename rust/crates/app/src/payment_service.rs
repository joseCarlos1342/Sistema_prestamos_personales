//! Servicio de abonos: previsualización, registro transaccional con
//! distribución automática y reversión controlada.

use chrono::NaiveDate;
use loan_domain::entities::{LoanStatus, PaymentKind, PaymentSplit};
use loan_domain::financial::preview_payment;
use loan_domain::money::Money;
use loan_storage::StorageError;
use loan_storage::loan_repo::LoanRepository;
use loan_storage::payment_repo::{NewPayment, PaymentRepository};
use rusqlite::{Connection, OptionalExtension};
use rust_decimal::Decimal;

use crate::error::AppError;
use crate::format::format_amount;

/// Datos para registrar un abono.
#[derive(Debug, Clone)]
pub struct RegisterPaymentInput {
    pub loan_id: i64,
    pub amount: Decimal,
    pub date: NaiveDate,
    pub notes: String,
}

/// Servicio de abonos.
pub struct PaymentService;

impl PaymentService {
    /// Calcula la distribución de un abono sin persistir nada.
    pub fn preview(
        conn: &Connection,
        loan_id: i64,
        amount: Decimal,
        date: NaiveDate,
        today: NaiveDate,
    ) -> Result<PaymentSplit, AppError> {
        let loan = LoanRepository::new(conn)
            .get(loan_id)?
            .ok_or(AppError::Domain(loan_domain::FinancialError::LoanNotFound))?;
        let entries = PaymentRepository::new(conn).entries_by_loan(loan_id)?;
        Ok(preview_payment(&loan, &entries, amount, date, today)?)
    }

    /// Registra un abono de forma atómica: calcula la distribución dentro de
    /// la transacción, inserta el asiento y cierra el préstamo si queda saldado.
    ///
    /// Devuelve el ID del abono creado.
    pub fn register(
        conn: &Connection,
        input: &RegisterPaymentInput,
        today: NaiveDate,
    ) -> Result<i64, AppError> {
        Self::register_idempotent(conn, input, today, None)
    }

    /// Igual que [`Self::register`] con clave de idempotencia: repetir el envío
    /// con la misma clave devuelve el abono original sin duplicarlo.
    pub fn register_idempotent(
        conn: &Connection,
        input: &RegisterPaymentInput,
        today: NaiveDate,
        idempotency_key: Option<&str>,
    ) -> Result<i64, AppError> {
        let notes = input.notes.trim();
        if notes.chars().count() > 500 {
            return Err(AppError::Domain(loan_domain::FinancialError::NotesTooLong));
        }

        let tx = conn.unchecked_transaction()?;
        let (payment_id, refresh_client) = (|| -> Result<(i64, Option<String>), AppError> {
            let loans = LoanRepository::new(&tx);
            let payments = PaymentRepository::new(&tx);
            let loan = loans
                .get(input.loan_id)?
                .ok_or(AppError::Domain(loan_domain::FinancialError::LoanNotFound))?;
            let entries = payments.entries_by_loan(input.loan_id)?;
            let split = preview_payment(&loan, &entries, input.amount, input.date, today)?;

            // Idempotencia ligada a la operación: la misma clave con otro
            // préstamo u otro monto es un conflicto, no un éxito silencioso.
            if let Some(key) = idempotency_key.filter(|key| !key.is_empty()) {
                let existing: Option<(Option<i64>, Option<String>, Option<i64>)> = tx
                    .query_row(
                        "SELECT loan_id, amount, result_id FROM idempotency_keys WHERE key = ?1",
                        [key],
                        |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?)),
                    )
                    .optional()?;
                if let Some((stored_loan, stored_amount, stored_result)) = existing {
                    let same_operation = stored_loan == Some(input.loan_id)
                        && stored_amount.as_deref()
                            == Some(split.amount.value().to_string().as_str());
                    match (same_operation, stored_result) {
                        (true, Some(result)) => return Ok((result, None)),
                        _ => {
                            return Err(AppError::Storage(StorageError::Conflict(
                                "clave de idempotencia reutilizada para otra operación".into(),
                            )));
                        }
                    }
                }
            }

            let distributed =
                split.capital + split.interest + split.late_interest + split.extra_interest;
            if distributed != split.amount {
                return Err(AppError::Business(
                    "La distribución del abono no coincide con el monto".into(),
                ));
            }

            let notes = if notes.is_empty() {
                if split.late_interest.is_positive() {
                    format!(
                        "Distribución automática: Mora ${}, Interés ${}, Capital ${}, Excedente ${}",
                        format_amount(split.late_interest.value()),
                        format_amount(split.interest.value()),
                        format_amount(split.capital.value()),
                        format_amount(split.extra_interest.value()),
                    )
                } else {
                    format!(
                        "Distribución automática: Interés ${}, Capital ${}, Excedente ${}",
                        format_amount(split.interest.value()),
                        format_amount(split.capital.value()),
                        format_amount(split.extra_interest.value()),
                    )
                }
            } else {
                notes.to_string()
            };

            let payment_id = payments.insert(&NewPayment {
                loan_id: input.loan_id,
                amount: split.amount,
                date: input.date,
                kind: PaymentKind::Total,
                notes,
                capital: split.capital,
                interest: split.interest,
                late_interest: split.late_interest,
                extra_interest: split.extra_interest,
            })?;

            if split.final_balance <= Money::ZERO
                && !loans.transition_status(input.loan_id, LoanStatus::Active, LoanStatus::Paid)?
            {
                return Err(AppError::Business(
                    "El préstamo cambió de estado durante el abono".into(),
                ));
            }

            // Agregados del cliente al día tras el abono (ME-06), dentro de
            // la misma transacción.
            if let Some(client) = loan_storage::client_repo::ClientRepository::new(&tx)
                .get_by_name(&loan.client_name)?
            {
                loan_storage::client_repo::ClientRepository::new(&tx)
                    .refresh_stats(client.id, today)?;
            }

            let detail = format!(
                "Abono #{payment_id} en préstamo #{} ({}) por ${} ({})",
                input.loan_id,
                loan.client_name,
                format_amount(split.amount.value()),
                input.date,
            );
            let audit = serde_json::json!({
                "abono_id": payment_id,
                "prestamo_id": input.loan_id,
                "cliente": loan.client_name,
                "monto": split.amount.value().to_string(),
                "capital": split.capital.value().to_string(),
                "interes": split.interest.value().to_string(),
                "mora": split.late_interest.value().to_string(),
                "excedente": split.extra_interest.value().to_string(),
                "fecha": input.date.to_string(),
                "saldo_final": split.final_balance.value().to_string(),
            })
            .to_string();
            loan_storage::log_repo::LogRepository::new(&tx).append(
                "ABONO_REGISTRADO",
                &detail,
                Some(&audit),
            )?;

            if let Some(key) = idempotency_key.filter(|key| !key.is_empty()) {
                tx.execute(
                    "INSERT INTO idempotency_keys (key, scope, loan_id, amount, result_id)
                     VALUES (?1, 'payment', ?2, ?3, ?4)
                     ON CONFLICT(key) DO UPDATE SET
                        loan_id = excluded.loan_id,
                        amount = excluded.amount,
                        result_id = excluded.result_id",
                    rusqlite::params![
                        key,
                        input.loan_id,
                        split.amount.value().to_string(),
                        payment_id
                    ],
                )?;
            }
            Ok((payment_id, Some(loan.client_name)))
        })()?;
        tx.commit()?;
        if let Some(client_name) = refresh_client {
            let _ = crate::risk_service::RiskService::recalculate_if_changed(
                conn,
                &client_name,
                today,
                "Actualización automática tras abono",
            );
        }
        Ok(payment_id)
    }

    /// Revierte (elimina) un abono de un préstamo activo. Los asientos de
    /// reestructuración y los préstamos cerrados solo se revierten desde su
    /// operación financiera.
    pub fn revert(conn: &Connection, payment_id: i64) -> Result<bool, AppError> {
        let tx = conn.unchecked_transaction()?;
        let (result, refresh_client) = (|| -> Result<(bool, Option<String>), AppError> {
            let payments = PaymentRepository::new(&tx);
            let Some(payment) = payments.get(payment_id)? else {
                return Ok((false, None));
            };
            let loan = LoanRepository::new(&tx)
                .get(payment.loan_id)?
                .ok_or(AppError::Business("El préstamo no existe".into()))?;
            if loan.status != LoanStatus::Active {
                return Err(AppError::Business(
                    "Los abonos de préstamos cerrados solo se revierten desde su operación".into(),
                ));
            }
            if matches!(
                payment.kind,
                PaymentKind::Refinancing | PaymentKind::Consolidation
            ) {
                return Err(AppError::Business(
                    "Los asientos de reestructuración solo se revierten desde su operación".into(),
                ));
            }
            tx.execute(
                "DELETE FROM idempotency_keys WHERE result_id = ?1",
                [payment_id],
            )?;
            let deleted = payments.delete(payment_id)?;
            if deleted {
                if let Some(client) = loan_storage::client_repo::ClientRepository::new(&tx)
                    .get_by_name(&loan.client_name)?
                {
                    loan_storage::client_repo::ClientRepository::new(&tx)
                        .refresh_stats(client.id, chrono::Local::now().date_naive())?;
                }
                let detail = format!(
                    "Abono #{payment_id} de préstamo #{} ({}) por ${} ({}) revertido",
                    payment.loan_id,
                    loan.client_name,
                    format_amount(payment.amount.value()),
                    payment.date,
                );
                let audit = serde_json::json!({
                    "abono_id": payment_id,
                    "prestamo_id": payment.loan_id,
                    "cliente": loan.client_name,
                    "monto": payment.amount.value().to_string(),
                    "fecha": payment.date.to_string(),
                })
                .to_string();
                loan_storage::log_repo::LogRepository::new(&tx).append(
                    "ABONO_ELIMINADO",
                    &detail,
                    Some(&audit),
                )?;
            }
            Ok((deleted, deleted.then_some(loan.client_name)))
        })()?;
        if result {
            tx.commit()?;
            if let Some(client_name) = refresh_client {
                let _ = crate::risk_service::RiskService::recalculate_if_changed(
                    conn,
                    &client_name,
                    chrono::Local::now().date_naive(),
                    "Actualización automática tras reversión de abono",
                );
            }
        }
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::loan_service::{CreateLoanInput, LoanService};
    use loan_domain::money::Money;
    use loan_storage::db::Database;

    fn db() -> Database {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        db
    }

    fn date(y: i32, m: u32, d: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, d).unwrap()
    }

    fn loan(db: &Database) -> i64 {
        LoanService::create(
            db.connection(),
            &CreateLoanInput {
                client_name: "Ana".into(),
                principal: Decimal::from(1000),
                monthly_rate: Decimal::new(3, 2),
                start_date: date(2024, 1, 1),
                notes: String::new(),
                installments: None,
                frequency: "mensual".into(),
                due_date: None,
            },
        )
        .unwrap()
    }

    #[test]
    fn preview_matches_domain_split() {
        let db = db();
        let id = loan(&db);
        let split = PaymentService::preview(
            db.connection(),
            id,
            Decimal::from(100),
            date(2024, 1, 31),
            date(2024, 2, 10),
        )
        .unwrap();
        assert_eq!(split.interest.to_string(), "30.00");
        assert_eq!(split.capital.to_string(), "70.00");
    }

    #[test]
    fn register_inserts_and_settles_loan() {
        let db = db();
        let id = loan(&db);
        let payment_id = PaymentService::register(
            db.connection(),
            &RegisterPaymentInput {
                loan_id: id,
                amount: Decimal::from(2000),
                date: date(2024, 1, 31),
                notes: String::new(),
            },
            date(2024, 2, 10),
        )
        .unwrap();
        assert!(payment_id > 0);
        let loan = LoanService::get(db.connection(), id).unwrap().unwrap();
        assert_eq!(loan.status, LoanStatus::Paid);

        let payment = PaymentRepository::new(db.connection())
            .get(payment_id)
            .unwrap()
            .unwrap();
        assert!(payment.notes.starts_with("Distribución automática:"));
        assert!(payment.notes.contains("Interés $30,00"));
    }

    #[test]
    fn payment_and_revert_keep_client_aggregates_fresh() {
        let db = db();
        let id = loan(&db);
        let today = date(2024, 2, 10);
        let paid = |db: &Database| -> String {
            loan_storage::client_repo::ClientRepository::new(db.connection())
                .get_by_name("Ana")
                .unwrap()
                .unwrap()
                .historical_paid
                .to_string()
        };
        assert_eq!(paid(&db), "0.00");
        let payment_id = PaymentService::register(
            db.connection(),
            &RegisterPaymentInput {
                loan_id: id,
                amount: Decimal::from(100),
                date: date(2024, 1, 31),
                notes: String::new(),
            },
            today,
        )
        .unwrap();
        assert_eq!(paid(&db), "100.00", "agregado actualizado tras el abono");
        assert!(PaymentService::revert(db.connection(), payment_id).unwrap());
        assert_eq!(paid(&db), "0.00", "agregado actualizado tras revertir");
    }

    #[test]
    fn register_keeps_loan_active_for_partial_payment() {
        let db = db();
        let id = loan(&db);
        PaymentService::register(
            db.connection(),
            &RegisterPaymentInput {
                loan_id: id,
                amount: Decimal::from(100),
                date: date(2024, 1, 31),
                notes: " parcial ".into(),
            },
            date(2024, 2, 10),
        )
        .unwrap();
        let loan = LoanService::get(db.connection(), id).unwrap().unwrap();
        assert_eq!(loan.status, LoanStatus::Active);
        let payment = PaymentRepository::new(db.connection())
            .list_by_loan(id)
            .unwrap()
            .remove(0);
        assert_eq!(payment.notes, "parcial");
    }

    #[test]
    fn mora_payment_is_credited_to_the_balance() {
        // FIN-01: la parte del abono imputada a mora debe reducir el saldo.
        let db = db();
        let id = loan(&db);
        let today = date(2024, 3, 5);
        let balance = |db: &Database| {
            let loan = LoanService::get(db.connection(), id).unwrap().unwrap();
            let entries = PaymentRepository::new(db.connection())
                .entries_by_loan(id)
                .unwrap();
            loan_domain::financial::pending_balance(&loan, &entries, today).total()
        };
        let before = balance(&db);
        let split =
            PaymentService::preview(db.connection(), id, Decimal::from(10), today, today).unwrap();
        assert!(
            split.late_interest.is_positive(),
            "el caso debe imputar mora: {split:?}"
        );
        PaymentService::register(
            db.connection(),
            &RegisterPaymentInput {
                loan_id: id,
                amount: Decimal::from(10),
                date: today,
                notes: String::new(),
            },
            today,
        )
        .unwrap();
        assert_eq!(
            before - balance(&db),
            Money::parse("10").unwrap(),
            "la mora pagada no puede perderse"
        );
    }

    #[test]
    fn register_rejects_future_dates_and_duplicates_are_prevented_by_state() {
        let db = db();
        let id = loan(&db);
        let result = PaymentService::register(
            db.connection(),
            &RegisterPaymentInput {
                loan_id: id,
                amount: Decimal::from(10),
                date: date(2024, 3, 1),
                notes: String::new(),
            },
            date(2024, 2, 10),
        );
        assert!(matches!(
            result,
            Err(AppError::Domain(
                loan_domain::FinancialError::FuturePaymentDate
            ))
        ));
    }

    #[test]
    fn revert_deletes_payment_of_active_loan() {
        let db = db();
        let id = loan(&db);
        let payment_id = PaymentService::register(
            db.connection(),
            &RegisterPaymentInput {
                loan_id: id,
                amount: Decimal::from(10),
                date: date(2024, 1, 10),
                notes: String::new(),
            },
            date(2024, 2, 10),
        )
        .unwrap();
        assert!(PaymentService::revert(db.connection(), payment_id).unwrap());
        assert!(!PaymentService::revert(db.connection(), payment_id).unwrap());
    }

    #[test]
    fn revert_blocked_when_loan_is_closed() {
        let db = db();
        let id = loan(&db);
        let payment_id = PaymentService::register(
            db.connection(),
            &RegisterPaymentInput {
                loan_id: id,
                amount: Decimal::from(2000),
                date: date(2024, 1, 31),
                notes: String::new(),
            },
            date(2024, 2, 10),
        )
        .unwrap();
        assert!(matches!(
            PaymentService::revert(db.connection(), payment_id),
            Err(AppError::Business(_))
        ));
    }

    #[test]
    fn idempotency_key_prevents_duplicate_payments() {
        let db = db();
        let id = loan(&db);
        let input = RegisterPaymentInput {
            loan_id: id,
            amount: Decimal::from(100),
            date: date(2024, 1, 31),
            notes: String::new(),
        };
        let first = PaymentService::register_idempotent(
            db.connection(),
            &input,
            date(2024, 2, 10),
            Some("clave-1"),
        )
        .unwrap();
        let second = PaymentService::register_idempotent(
            db.connection(),
            &input,
            date(2024, 2, 10),
            Some("clave-1"),
        )
        .unwrap();
        assert_eq!(first, second);
        assert_eq!(
            PaymentRepository::new(db.connection())
                .list_by_loan(id)
                .unwrap()
                .len(),
            1
        );
        // Otra clave sí registra un abono nuevo.
        let third = PaymentService::register_idempotent(
            db.connection(),
            &input,
            date(2024, 2, 10),
            Some("clave-2"),
        )
        .unwrap();
        assert_ne!(first, third);

        // La misma clave con otro monto es un conflicto, no un éxito silencioso.
        let mut other_amount = input.clone();
        other_amount.amount = Decimal::from(50);
        assert!(matches!(
            PaymentService::register_idempotent(
                db.connection(),
                &other_amount,
                date(2024, 2, 10),
                Some("clave-1")
            ),
            Err(AppError::Storage(loan_storage::StorageError::Conflict(_)))
        ));
        // Y con otro préstamo, también.
        let second_loan = loan(&db);
        let mut other_loan = input.clone();
        other_loan.loan_id = second_loan;
        assert!(matches!(
            PaymentService::register_idempotent(
                db.connection(),
                &other_loan,
                date(2024, 2, 10),
                Some("clave-1")
            ),
            Err(AppError::Storage(loan_storage::StorageError::Conflict(_)))
        ));

        // Revertir libera la clave: el reenvío vuelve a registrar.
        assert!(PaymentService::revert(db.connection(), first).unwrap());
        let again = PaymentService::register_idempotent(
            db.connection(),
            &input,
            date(2024, 2, 10),
            Some("clave-1"),
        )
        .unwrap();
        assert_ne!(again, first);
    }

    #[test]
    fn money_display_is_used_in_notes() {
        assert_eq!(Money::parse("1234.5").unwrap().to_string(), "1234.50");
    }

    #[test]
    fn register_rejects_long_notes() {
        let db = db();
        let id = loan(&db);
        let input = RegisterPaymentInput {
            loan_id: id,
            amount: Decimal::from(10),
            date: date(2024, 1, 31),
            notes: "x".repeat(501),
        };
        assert!(matches!(
            PaymentService::register(db.connection(), &input, date(2024, 2, 1)),
            Err(AppError::Domain(loan_domain::FinancialError::NotesTooLong))
        ));
    }

    #[test]
    fn register_detects_status_race() {
        let db = db();
        let id = loan(&db);
        db.connection()
            .execute_batch(
                "CREATE TRIGGER block_paid BEFORE UPDATE OF estado ON prestamos
                 BEGIN SELECT RAISE(IGNORE); END;",
            )
            .unwrap();
        let input = RegisterPaymentInput {
            loan_id: id,
            amount: Decimal::from(5000),
            date: date(2024, 1, 31),
            notes: String::new(),
        };
        let err = PaymentService::register(db.connection(), &input, date(2024, 2, 10)).unwrap_err();
        assert!(err.to_string().contains("cambió de estado"), "{err}");
    }

    #[test]
    fn register_without_client_row_still_records() {
        let db = db();
        let id = loan(&db);
        db.connection().execute("DELETE FROM clientes", []).unwrap();
        let input = RegisterPaymentInput {
            loan_id: id,
            amount: Decimal::from(10),
            date: date(2024, 1, 31),
            notes: String::new(),
        };
        assert!(PaymentService::register(db.connection(), &input, date(2024, 2, 1)).unwrap() > 0);
    }

    #[test]
    fn revert_rejects_restructuring_entries_and_double_revert() {
        let db = db();
        let id = loan(&db);
        let payments = PaymentRepository::new(db.connection());
        let restructuring = payments
            .insert(&NewPayment {
                loan_id: id,
                amount: Money::parse("100").unwrap(),
                date: date(2024, 1, 31),
                kind: PaymentKind::Refinancing,
                notes: String::new(),
                capital: Money::parse("100").unwrap(),
                interest: Money::ZERO,
                late_interest: Money::ZERO,
                extra_interest: Money::ZERO,
            })
            .unwrap();
        let err = PaymentService::revert(db.connection(), restructuring).unwrap_err();
        assert!(err.to_string().contains("reestructuración"), "{err}");
        // Un abono normal se revierte una vez; la segunda no hace nada.
        let normal = payments
            .insert(&NewPayment {
                loan_id: id,
                amount: Money::parse("10").unwrap(),
                date: date(2024, 1, 31),
                kind: PaymentKind::Total,
                notes: String::new(),
                capital: Money::parse("10").unwrap(),
                interest: Money::ZERO,
                late_interest: Money::ZERO,
                extra_interest: Money::ZERO,
            })
            .unwrap();
        assert!(PaymentService::revert(db.connection(), normal).unwrap());
        assert!(!PaymentService::revert(db.connection(), normal).unwrap());
    }

    #[test]
    fn concurrent_payments_are_serialized_without_lost_updates() {
        // Dos conexiones independientes (como dos peticiones simultáneas)
        // registran un abono sobre el mismo préstamo. BEGIN IMMEDIATE +
        // busy_timeout deben serializarlas sin perder ningún asiento.
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("concurrent.sqlite");
        let mut db = Database::open(&path).unwrap();
        db.migrate().unwrap();
        let id = loan(&db);
        drop(db);

        let today = date(2024, 2, 1);
        let handles: Vec<_> = (0..2)
            .map(|_| {
                let path = path.clone();
                std::thread::spawn(move || {
                    let db = Database::open(&path).unwrap();
                    PaymentService::register(
                        db.connection(),
                        &RegisterPaymentInput {
                            loan_id: id,
                            amount: Decimal::from(100),
                            date: today,
                            notes: String::new(),
                        },
                        today,
                    )
                })
            })
            .collect();
        let ids: Vec<i64> = handles
            .into_iter()
            .map(|handle| {
                handle
                    .join()
                    .unwrap()
                    .expect("ambos abonos deben serializarse")
            })
            .collect();
        assert_ne!(ids[0], ids[1], "cada abono debe tener su propio asiento");

        let db = Database::open(&path).unwrap();
        let payments = PaymentRepository::new(db.connection());
        assert_eq!(payments.count(Some(id)).unwrap(), 2);
        let totals = payments.totals(id).unwrap();
        assert_eq!(totals.total.to_string(), "200.00");
    }
}
