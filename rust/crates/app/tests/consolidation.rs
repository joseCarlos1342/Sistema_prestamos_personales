//! Pruebas de consolidación y refinanciamiento: ejecución atómica, asientos
//! financieros y reversión.

use chrono::NaiveDate;
use loan_app::consolidation_service::{
    ConsolidationInput, ConsolidationService, RefinanceInput, RefinancingService,
};
use loan_app::loan_service::{CreateLoanInput, LoanService};
use loan_app::payment_service::{PaymentService, RegisterPaymentInput};
use loan_domain::entities::{LoanStatus, PaymentKind};
use loan_storage::db::Database;
use loan_storage::loan_repo::LoanRepository;
use loan_storage::payment_repo::PaymentRepository;
use rust_decimal::Decimal;

fn db() -> Database {
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    db
}

fn date(y: i32, m: u32, d: u32) -> NaiveDate {
    NaiveDate::from_ymd_opt(y, m, d).unwrap()
}

fn loan(db: &Database, name: &str) -> i64 {
    LoanService::create(
        db.connection(),
        &CreateLoanInput {
            client_name: name.into(),
            principal: Decimal::from(1000),
            monthly_rate: Decimal::new(3, 2),
            start_date: date(2024, 1, 1),
            notes: String::new(),
            installments: Some(10),
            frequency: "mensual".into(),
            due_date: None,
        },
    )
    .unwrap()
}

#[test]
fn consolidation_creates_new_loan_and_closes_originals() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let today = date(2024, 2, 1);

    let simulation = ConsolidationService::simulate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        today,
    )
    .unwrap();
    assert_eq!(simulation.loans_count, 2);
    assert_eq!(simulation.total_pending.to_string(), "2062.00");

    let result = ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        today,
    )
    .unwrap();
    assert_eq!(result.consolidated_amount.to_string(), "2062.00");
    assert_eq!(result.closed_loans.len(), 2);

    let loans = LoanRepository::new(db.connection());
    assert_eq!(
        loans.get(first).unwrap().unwrap().status,
        LoanStatus::Consolidated
    );
    assert_eq!(
        loans.get(second).unwrap().unwrap().status,
        LoanStatus::Consolidated
    );
    let new_loan = loans.get(result.new_loan_id).unwrap().unwrap();
    assert_eq!(new_loan.status, LoanStatus::Active);
    assert_eq!(new_loan.principal.to_string(), "2062.00");

    let payments = PaymentRepository::new(db.connection());
    for id in [first, second] {
        let entries = payments.entries_by_loan(id).unwrap();
        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].kind, PaymentKind::Consolidation);
    }
    let history: i64 = db
        .connection()
        .query_row("SELECT COUNT(*) FROM consolidaciones", [], |row| row.get(0))
        .unwrap();
    assert_eq!(history, 1);
    let links: i64 = db
        .connection()
        .query_row("SELECT COUNT(*) FROM consolidacion_prestamos", [], |row| {
            row.get(0)
        })
        .unwrap();
    assert_eq!(links, 2);
}

#[test]
fn consolidation_rejects_invalid_inputs() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let other = loan(&db, "Beto");
    let today = date(2024, 2, 1);

    assert!(
        ConsolidationService::consolidate(
            db.connection(),
            &ConsolidationInput::new(vec![first], "Ana"),
            today
        )
        .is_err()
    );
    assert!(
        ConsolidationService::consolidate(
            db.connection(),
            &ConsolidationInput::new(vec![first, first], "Ana"),
            today
        )
        .is_err()
    );
    assert!(
        ConsolidationService::consolidate(
            db.connection(),
            &ConsolidationInput::new(vec![first, other], "Ana"),
            today
        )
        .is_err()
    );

    let mut bad_frequency = ConsolidationInput::new(vec![first, second], "Ana");
    bad_frequency.frequency = "semanal".into();
    assert!(ConsolidationService::consolidate(db.connection(), &bad_frequency, today).is_err());

    let mut bad_rate = ConsolidationInput::new(vec![first, second], "Ana");
    bad_rate.new_rate = Some(Decimal::new(150, 2));
    assert!(ConsolidationService::consolidate(db.connection(), &bad_rate, today).is_err());

    let mut bad_installments = ConsolidationInput::new(vec![first, second], "Ana");
    bad_installments.installments = Some(400);
    assert!(ConsolidationService::consolidate(db.connection(), &bad_installments, today).is_err());

    // Un préstamo pagado no puede consolidarse.
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: first,
            amount: Decimal::from(5000),
            date: today,
            notes: String::new(),
        },
        today,
    )
    .unwrap();
    assert!(
        ConsolidationService::consolidate(
            db.connection(),
            &ConsolidationInput::new(vec![first, second], "Ana"),
            today
        )
        .is_err()
    );
}

#[test]
fn consolidation_undo_restores_originals() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    let result = ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        today,
    )
    .unwrap();

    let reactivated = ConsolidationService::undo(db.connection(), 1).unwrap();
    assert_eq!(reactivated.len(), 2);

    let loans = LoanRepository::new(db.connection());
    assert_eq!(
        loans.get(first).unwrap().unwrap().status,
        LoanStatus::Active
    );
    assert_eq!(
        loans.get(second).unwrap().unwrap().status,
        LoanStatus::Active
    );
    assert!(loans.get(result.new_loan_id).unwrap().is_none());
    let remaining: i64 = db
        .connection()
        .query_row("SELECT COUNT(*) FROM consolidaciones", [], |row| row.get(0))
        .unwrap();
    assert_eq!(remaining, 0);

    // Doble reversión falla.
    assert!(ConsolidationService::undo(db.connection(), 1).is_err());
}

#[test]
fn undo_is_blocked_when_new_loan_has_payments() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    let result = ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        today,
    )
    .unwrap();
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: result.new_loan_id,
            amount: Decimal::from(50),
            date: date(2024, 2, 15),
            notes: String::new(),
        },
        date(2024, 2, 15),
    )
    .unwrap();
    assert!(ConsolidationService::undo(db.connection(), 1).is_err());

    // Refinanciamiento: mismo bloqueo.
    let original = loan(&db, "Beto");
    let refined =
        RefinancingService::refinance(db.connection(), &RefinanceInput::new(original), today)
            .unwrap();
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: refined.new_loan_id,
            amount: Decimal::from(10),
            date: date(2024, 2, 15),
            notes: String::new(),
        },
        date(2024, 2, 15),
    )
    .unwrap();
    assert!(RefinancingService::undo(db.connection(), 1).is_err());
}

#[test]
fn loan_creation_registers_its_client() {
    let db = db();
    loan(&db, "Nuevo Cliente");
    let client = loan_storage::client_repo::ClientRepository::new(db.connection())
        .get_by_name("Nuevo Cliente")
        .unwrap()
        .expect("cliente creado junto al préstamo");
    assert_eq!(client.historical_loans, 0, "sin recalcular hasta sync");
}

#[test]
fn refinancing_creates_new_loan_and_liquidates_original() {
    let db = db();
    let original = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    let mut input = RefinanceInput::new(original);
    input.additional_capital = Decimal::from(200);
    input.installments = Some(6);

    let simulation = RefinancingService::simulate(db.connection(), &input, today).unwrap();
    assert_eq!(simulation.total_pending.to_string(), "1031.00");
    assert_eq!(simulation.new_total.to_string(), "1231.00");

    let result = RefinancingService::refinance(db.connection(), &input, today).unwrap();
    assert_eq!(result.previous_amount.to_string(), "1031.00");
    assert_eq!(result.new_amount.to_string(), "1231.00");

    let loans = LoanRepository::new(db.connection());
    let original_loan = loans.get(original).unwrap().unwrap();
    assert_eq!(original_loan.status, LoanStatus::Refinanced);
    assert!(original_loan.notes.contains("[REFINANCIADO"));
    let new_loan = loans.get(result.new_loan_id).unwrap().unwrap();
    assert_eq!(new_loan.status, LoanStatus::Active);
    assert_eq!(new_loan.principal.to_string(), "1231.00");

    let entries = PaymentRepository::new(db.connection())
        .entries_by_loan(original)
        .unwrap();
    assert_eq!(entries.len(), 1);
    assert_eq!(entries[0].kind, PaymentKind::Refinancing);
    let history: i64 = db
        .connection()
        .query_row("SELECT COUNT(*) FROM refinanciamientos", [], |row| {
            row.get(0)
        })
        .unwrap();
    assert_eq!(history, 1);
}

#[test]
fn refinancing_undo_restores_original() {
    let db = db();
    let original = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    let result =
        RefinancingService::refinance(db.connection(), &RefinanceInput::new(original), today)
            .unwrap();

    RefinancingService::undo(db.connection(), 1).unwrap();
    let loans = LoanRepository::new(db.connection());
    assert_eq!(
        loans.get(original).unwrap().unwrap().status,
        LoanStatus::Active
    );
    assert!(loans.get(result.new_loan_id).unwrap().is_none());
    assert!(
        PaymentRepository::new(db.connection())
            .entries_by_loan(original)
            .unwrap()
            .is_empty()
    );

    assert!(RefinancingService::undo(db.connection(), 1).is_err());
}

#[test]
fn refinancing_rejects_invalid_inputs() {
    let db = db();
    let original = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    let mut negative = RefinanceInput::new(original);
    negative.additional_capital = Decimal::from(-1);
    assert!(RefinancingService::refinance(db.connection(), &negative, today).is_err());
    let mut bad_frequency = RefinanceInput::new(original);
    bad_frequency.frequency = Some("diaria".into());
    assert!(RefinancingService::refinance(db.connection(), &bad_frequency, today).is_err());
    assert!(
        RefinancingService::refinance(db.connection(), &RefinanceInput::new(9999), today).is_err()
    );
}

#[test]
fn simulation_optional_branches() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    // Sin interés, el total es solo capital.
    let mut no_interest = ConsolidationInput::new(vec![first, second], "Ana");
    no_interest.include_interest = false;
    let simulation = ConsolidationService::simulate(db.connection(), &no_interest, today).unwrap();
    assert_eq!(simulation.total_pending, simulation.capital_pending);
    // Sin préstamos: tasa media por defecto 0.03 y nada pendiente.
    let empty = ConsolidationInput::new(vec![], "Ana");
    let simulation = ConsolidationService::simulate(db.connection(), &empty, today).unwrap();
    assert_eq!(simulation.loans_count, 0);
    assert_eq!(simulation.current_average_rate, Decimal::new(3, 2));
    assert_eq!(simulation.total_pending.to_string(), "0.00");
    // Refinanciamiento: capital adicional negativo y sin interés.
    let mut bad = RefinanceInput::new(first);
    bad.additional_capital = Decimal::from(-1);
    assert!(RefinancingService::simulate(db.connection(), &bad, today).is_err());
    let mut no_interest = RefinanceInput::new(first);
    no_interest.include_interest = false;
    let simulation = RefinancingService::simulate(db.connection(), &no_interest, today).unwrap();
    // El saldo informativo sigue siendo el total; el nuevo préstamo solo
    // incorpora capital cuando no se incluyen intereses.
    assert_eq!(simulation.total_pending.to_string(), "1031.00");
    assert_eq!(simulation.new_total.to_string(), "1000.00");
}

#[test]
fn consolidation_rejects_loan_without_balance() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    // Abono inyectado que liquida `first` sin cambiar su estado.
    db.connection()
        .execute(
            "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes)
             VALUES (?1, 6000, ?2, 'total', 2000, 100)",
            rusqlite::params![first, today.to_string()],
        )
        .unwrap();
    let err = ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        today,
    )
    .unwrap_err();
    assert!(err.to_string().contains("no tiene saldo"), "{err}");
}

#[test]
fn consolidation_race_is_detected() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    // Un trigger que cambia el estado justo al crear el nuevo préstamo simula
    // un escritor concurrente: la transición debe detectarlo y revertir.
    db.connection()
        .execute_batch(
            "CREATE TRIGGER race AFTER INSERT ON prestamos
             BEGIN UPDATE prestamos SET estado = 'pagado' WHERE id = 1; END;",
        )
        .unwrap();
    let err = ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        today,
    )
    .unwrap_err();
    assert!(err.to_string().contains("dejó de estar activo"), "{err}");
    db.connection().execute_batch("DROP TRIGGER race").unwrap();
    // La transacción revirtió por completo: los originales siguen activos y
    // no quedó ningún préstamo nuevo.
    let loans = LoanRepository::new(db.connection());
    assert_eq!(
        loans.get(first).unwrap().unwrap().status,
        LoanStatus::Active
    );
    assert_eq!(
        loans.get(second).unwrap().unwrap().status,
        LoanStatus::Active
    );
    assert_eq!(loans.all_ids().unwrap().len(), 2);
    // Reintento limpio tras retirar el trigger.
    ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        today,
    )
    .unwrap();
}

#[test]
fn consolidation_without_interest_executes() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    let mut input = ConsolidationInput::new(vec![first, second], "Ana");
    input.include_interest = false;
    let result = ConsolidationService::consolidate(db.connection(), &input, today).unwrap();
    assert_eq!(result.consolidated_amount.to_string(), "2000.00");
    // El asiento no incluye interés.
    let entries = PaymentRepository::new(db.connection())
        .entries_by_loan(first)
        .unwrap();
    assert_eq!(entries[0].interest.to_string(), "0.00");
    assert_eq!(entries[0].capital.to_string(), "1000.00");
}

#[test]
fn consolidation_undo_guards() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        today,
    )
    .unwrap();
    // Reactivar un original a mano rompe la reversión.
    db.connection()
        .execute("UPDATE prestamos SET estado = 'activo' WHERE id = 1", [])
        .unwrap();
    let err = ConsolidationService::undo(db.connection(), 1).unwrap_err();
    assert!(err.to_string().contains("ya no está consolidado"), "{err}");
    // El rollback no deshace el cambio manual: se repone el estado.
    db.connection()
        .execute(
            "UPDATE prestamos SET estado = 'consolidado' WHERE id = 1",
            [],
        )
        .unwrap();
    // Duplicar el asiento de consolidación también la bloquea.
    db.connection()
        .execute(
            "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, observaciones)
             SELECT prestamo_id, monto, fecha, tipo, observaciones FROM abonos
             WHERE prestamo_id = 1 AND tipo = 'consolidacion'",
            [],
        )
        .unwrap();
    let err = ConsolidationService::undo(db.connection(), 1).unwrap_err();
    assert!(err.to_string().contains("varios asientos"), "{err}");
    // Si el asiento no se puede borrar, la reversión falla en vez de mentir.
    db.connection()
        .execute(
            "DELETE FROM abonos WHERE id =
                (SELECT MAX(id) FROM abonos WHERE prestamo_id = 1)",
            [],
        )
        .unwrap();
    db.connection()
        .execute_batch(
            "CREATE TRIGGER block_delete BEFORE DELETE ON abonos
             WHEN OLD.tipo = 'consolidacion' BEGIN SELECT RAISE(IGNORE); END;",
        )
        .unwrap();
    let err = ConsolidationService::undo(db.connection(), 1).unwrap_err();
    assert!(err.to_string().contains("No se pudo eliminar"), "{err}");
    db.connection()
        .execute_batch("DROP TRIGGER block_delete")
        .unwrap();
    // Y por fin la reversión limpia.
    assert_eq!(
        ConsolidationService::undo(db.connection(), 1)
            .unwrap()
            .len(),
        2
    );
}

#[test]
fn refinancing_guards() {
    let db = db();
    let today = date(2024, 2, 1);
    let without_balance = loan(&db, "Ana");
    db.connection()
        .execute(
            "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes)
             VALUES (?1, 6000, ?2, 'total', 2000, 100)",
            rusqlite::params![without_balance, today.to_string()],
        )
        .unwrap();
    let err = RefinancingService::refinance(
        db.connection(),
        &RefinanceInput::new(without_balance),
        today,
    )
    .unwrap_err();
    assert!(err.to_string().contains("no tiene saldo"), "{err}");

    // Un préstamo ya refinanciado no se puede volver a refinanciar.
    let original = loan(&db, "Beto");
    RefinancingService::refinance(db.connection(), &RefinanceInput::new(original), today).unwrap();
    let err = RefinancingService::refinance(db.connection(), &RefinanceInput::new(original), today)
        .unwrap_err();
    assert!(err.to_string().contains("no está activo"), "{err}");

    // Refinanciamiento sin incluir interés: se liquida solo el capital.
    let plain = loan(&db, "Carla");
    let mut input = RefinanceInput::new(plain);
    input.include_interest = false;
    let result = RefinancingService::refinance(db.connection(), &input, today).unwrap();
    assert_eq!(result.previous_amount.to_string(), "1000.00");
    assert!(result.new_amount.is_positive());
}

#[test]
fn refinancing_undo_requires_unique_entry() {
    let db = db();
    let original = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    RefinancingService::refinance(db.connection(), &RefinanceInput::new(original), today).unwrap();
    db.connection()
        .execute(
            "DELETE FROM abonos WHERE prestamo_id = ?1 AND tipo = 'refinanciamiento'",
            [original],
        )
        .unwrap();
    let err = RefinancingService::undo(db.connection(), 1).unwrap_err();
    assert!(err.to_string().contains("no es único"), "{err}");
}

#[test]
fn refinancing_undo_detects_reactivated_original() {
    let db = db();
    let original = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    RefinancingService::refinance(db.connection(), &RefinanceInput::new(original), today).unwrap();
    db.connection()
        .execute(
            "UPDATE prestamos SET estado = 'activo' WHERE id = ?1",
            [original],
        )
        .unwrap();
    let err = RefinancingService::undo(db.connection(), 1).unwrap_err();
    assert!(err.to_string().contains("ya no está refinanciado"), "{err}");
}

#[test]
fn refinancing_undo_detects_blocked_delete() {
    let db = db();
    let original = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    RefinancingService::refinance(db.connection(), &RefinanceInput::new(original), today).unwrap();
    db.connection()
        .execute_batch(
            "CREATE TRIGGER block_refund BEFORE DELETE ON abonos
             WHEN OLD.tipo = 'refinanciamiento' BEGIN SELECT RAISE(IGNORE); END;",
        )
        .unwrap();
    let err = RefinancingService::undo(db.connection(), 1).unwrap_err();
    assert!(err.to_string().contains("No se pudo eliminar"), "{err}");
}

#[test]
fn refinancing_undo_annuls_new_loan_with_injected_payment() {
    let db = db();
    let original = loan(&db, "Ana");
    let today = date(2024, 2, 1);
    let refined =
        RefinancingService::refinance(db.connection(), &RefinanceInput::new(original), today)
            .unwrap();
    // Un abono que aparece durante la reversión impide borrar el préstamo
    // nuevo: se anula en su lugar.
    db.connection()
        .execute_batch(
            "CREATE TRIGGER inject AFTER DELETE ON refinanciamientos
             BEGIN INSERT INTO abonos (prestamo_id, monto, fecha, tipo)
             VALUES (OLD.prestamo_refinanciado_id, 1, '2024-02-01', 'total'); END;",
        )
        .unwrap();
    RefinancingService::undo(db.connection(), 1).unwrap();
    assert_eq!(
        LoanRepository::new(db.connection())
            .get(refined.new_loan_id)
            .unwrap()
            .unwrap()
            .status,
        LoanStatus::Annulled
    );
}

#[test]
fn consolidation_and_refinancing_edge_cases() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let today = date(2024, 2, 1);

    // Consolidación quincenal con notas y tasa indicada.
    let mut input = ConsolidationInput::new(vec![first, second], "Ana");
    input.frequency = "quincenal".into();
    input.new_rate = Some(Decimal::new(2, 2));
    input.installments = Some(4);
    input.notes = "Nota del operador".into();
    let simulation = ConsolidationService::simulate(db.connection(), &input, today).unwrap();
    assert_eq!(simulation.loans_count, 2);
    let result = ConsolidationService::consolidate(db.connection(), &input, today).unwrap();
    let notes = LoanRepository::new(db.connection())
        .get(result.new_loan_id)
        .unwrap()
        .unwrap()
        .notes;
    assert!(notes.contains("Nota del operador"));
    // Deshacer dos veces: la segunda ya no encuentra la consolidación.
    ConsolidationService::undo(db.connection(), 1).unwrap();
    assert!(ConsolidationService::undo(db.connection(), 1).is_err());
    assert!(ConsolidationService::undo(db.connection(), 999).is_err());

    // Refinanciamiento quincenal y reversión inexistente.
    let original = loan(&db, "Beto");
    let mut input = RefinanceInput::new(original);
    input.frequency = Some("quincenal".into());
    input.installments = Some(3);
    let simulation = RefinancingService::simulate(db.connection(), &input, today).unwrap();
    assert!(simulation.new_total.is_positive());
    let result = RefinancingService::refinance(db.connection(), &input, today).unwrap();
    assert!(result.new_amount.is_positive());
    RefinancingService::undo(db.connection(), 1).unwrap();
    assert!(RefinancingService::undo(db.connection(), 1).is_err());
}

#[test]
fn undo_without_originals_fails() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        date(2024, 2, 1),
    )
    .unwrap();
    db.connection()
        .execute("DELETE FROM consolidacion_prestamos", [])
        .unwrap();
    let err = ConsolidationService::undo(db.connection(), 1).unwrap_err();
    assert!(err.to_string().contains("originales vinculados"), "{err}");
}

#[test]
fn undo_annuls_new_loan_when_a_payment_appears() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    let result = ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        date(2024, 2, 1),
    )
    .unwrap();
    // Un abono aparece justo durante la reversión (después de la comprobación
    // previa): el préstamo nuevo se anula en vez de borrarse.
    db.connection()
        .execute_batch(
            "CREATE TRIGGER inject AFTER DELETE ON consolidaciones
             BEGIN INSERT INTO abonos (prestamo_id, monto, fecha, tipo)
             VALUES (OLD.prestamo_consolidado_id, 1, '2024-02-01', 'total'); END;",
        )
        .unwrap();
    ConsolidationService::undo(db.connection(), 1).unwrap();
    assert_eq!(
        LoanRepository::new(db.connection())
            .get(result.new_loan_id)
            .unwrap()
            .unwrap()
            .status,
        LoanStatus::Annulled
    );
}

#[test]
fn consolidation_undo_without_links_table_is_an_error() {
    let db = db();
    let first = loan(&db, "Ana");
    let second = loan(&db, "Ana");
    ConsolidationService::consolidate(
        db.connection(),
        &ConsolidationInput::new(vec![first, second], "Ana"),
        date(2024, 2, 1),
    )
    .unwrap();
    db.connection()
        .execute("DROP TABLE consolidacion_prestamos", [])
        .unwrap();
    assert!(ConsolidationService::undo(db.connection(), 1).is_err());
}

#[test]
fn refinancing_undo_without_history_table_is_an_error() {
    let db = db();
    let original = loan(&db, "Ana");
    RefinancingService::refinance(
        db.connection(),
        &RefinanceInput::new(original),
        date(2024, 2, 1),
    )
    .unwrap();
    db.connection()
        .execute("DROP TABLE refinanciamientos", [])
        .unwrap();
    assert!(RefinancingService::undo(db.connection(), 1).is_err());
}

#[test]
fn refinancing_undo_without_payments_table_is_an_error() {
    let db = db();
    let original = loan(&db, "Ana");
    RefinancingService::refinance(
        db.connection(),
        &RefinanceInput::new(original),
        date(2024, 2, 1),
    )
    .unwrap();
    db.connection().execute("DROP TABLE abonos", []).unwrap();
    assert!(RefinancingService::undo(db.connection(), 1).is_err());
}

#[test]
fn refinancing_undo_preserves_hmac_audit_chain_and_simulation_exposes_late_interest() {
    use loan_domain::money::{Money, Rate};
    let db = db();
    db.set_audit_key_from_secret("clave-auditoria-refinanciamiento-2026");

    // Préstamo vencido con mora (inicio 2024-01-01, 2 cuotas mensuales, evaluado 2025-01-01).
    let overdue_loan = loan_storage::loan_repo::LoanRepository::new(db.connection())
        .create(&loan_storage::loan_repo::NewLoan {
            client_name: "Ana Mora".into(),
            principal: Money::parse("10000").unwrap(),
            monthly_rate: Rate::new(Decimal::new(5, 2)),
            start_date: date(2024, 1, 1),
            notes: String::new(),
            installments: Some(2),
            frequency: loan_domain::entities::Frequency::Monthly,
            due_date: None,
            status: LoanStatus::Active,
        })
        .unwrap();
    let second_overdue = loan_storage::loan_repo::LoanRepository::new(db.connection())
        .create(&loan_storage::loan_repo::NewLoan {
            client_name: "Ana Mora".into(),
            principal: Money::parse("5000").unwrap(),
            monthly_rate: Rate::new(Decimal::new(5, 2)),
            start_date: date(2024, 1, 1),
            notes: String::new(),
            installments: Some(2),
            frequency: loan_domain::entities::Frequency::Monthly,
            due_date: None,
            status: LoanStatus::Active,
        })
        .unwrap();

    // FIN-03-RES: RefinanceSimulation incluye late_interest y suma exactamente total_pending.
    let mut input = RefinanceInput::new(overdue_loan);
    input.new_rate = Some(Decimal::new(2, 2));
    input.installments = Some(6);
    let sim = RefinancingService::simulate(db.connection(), &input, date(2025, 1, 1)).unwrap();
    assert!(sim.late_interest.is_positive(), "debe haber mora vencida");
    assert_eq!(
        sim.capital + sim.interest + sim.late_interest,
        sim.total_pending
    );

    // FIN-03-RES: ConsolidationService incluye late_interest en cost_current.
    let mut cons_in = ConsolidationInput::new(vec![overdue_loan, second_overdue], "Ana Mora");
    cons_in.new_rate = Some(Decimal::new(1, 2));
    cons_in.installments = Some(1);
    let cons_sim =
        ConsolidationService::simulate(db.connection(), &cons_in, date(2025, 1, 1)).unwrap();
    assert!(cons_sim.estimated_saving.is_positive());

    // SEC-07-RES: Refinanciar y luego deshacer no rompe la cadena HMAC de `logs`.
    let ref_res = RefinancingService::refinance(db.connection(), &input, date(2025, 1, 1)).unwrap();
    let _ = ref_res;
    // Añadir un evento posterior para comprobar enlace tras undo.
    loan_storage::log_repo::LogRepository::new(db.connection())
        .append("POST_REF", "control", None)
        .unwrap();
    let ref_id: i64 = db
        .connection()
        .query_row(
            "SELECT id FROM refinanciamientos ORDER BY id DESC LIMIT 1",
            [],
            |r| r.get(0),
        )
        .unwrap();
    RefinancingService::undo(db.connection(), ref_id).unwrap();
    let status = db.verify_audit_chain().unwrap();
    assert!(
        status.broken.is_empty(),
        "undo no debe romper la cadena HMAC: {:?}",
        status.broken
    );
}
