//! Pruebas del servicio de riesgo con persistencia real.

use chrono::NaiveDate;
use loan_app::client_service::ClientService;
use loan_app::loan_service::{CreateLoanInput, LoanService};
use loan_app::payment_service::{PaymentService, RegisterPaymentInput};
use loan_app::risk_service::RiskService;
use loan_domain::entities::RiskLevel;
use loan_storage::db::Database;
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
            installments: None,
            frequency: "mensual".into(),
            due_date: Some(date(2024, 2, 1)),
        },
    )
    .unwrap()
}

#[test]
fn evaluates_active_settled_and_missing_loans() {
    let db = db();
    let id = loan(&db, "Ana");
    // A la fecha de vencimiento no hay mora: 500*0.4 + 850*0.6 = 710 → BAJO.
    let active = RiskService::evaluate(db.connection(), id, date(2024, 2, 1)).unwrap();
    assert_eq!(active.level, RiskLevel::Low);
    assert_eq!(active.default_probability, 15);
    assert_eq!(active.score, 710);

    // 9 días de mora: 500*0.4 + 500*0.6 = 500 → MEDIO.
    let late = RiskService::evaluate(db.connection(), id, date(2024, 2, 10)).unwrap();
    assert_eq!(late.level, RiskLevel::Medium);
    assert_eq!(late.default_probability, 45);

    let missing = RiskService::evaluate(db.connection(), 9999, date(2024, 2, 1)).unwrap();
    assert_eq!(missing.level, RiskLevel::High);
    assert_eq!(missing.score, 300);

    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: id,
            amount: Decimal::from(5000),
            date: date(2024, 2, 1),
            notes: String::new(),
        },
        date(2024, 2, 1),
    )
    .unwrap();
    let settled = RiskService::evaluate(db.connection(), id, date(2024, 2, 1)).unwrap();
    assert_eq!(settled.level, RiskLevel::Low);
    assert_eq!(settled.score, 850);
}

#[test]
fn overdue_days_degrade_the_score() {
    let db = db();
    let id = loan(&db, "Ana");
    let on_time = RiskService::evaluate(db.connection(), id, date(2024, 2, 1)).unwrap();
    let late = RiskService::evaluate(db.connection(), id, date(2024, 6, 1)).unwrap();
    assert!(late.score < on_time.score);
    assert!(late.reason.contains("Mora"));
}

#[test]
fn score_recalculation_updates_client_and_history() {
    let db = db();
    let id = loan(&db, "Ana");
    ClientService::get_or_create(db.connection(), "Ana", date(2026, 12, 8)).unwrap();
    let result = RiskService::recalculate_score(db.connection(), "Ana", date(2026, 12, 8))
        .unwrap()
        .expect("cliente existe");
    assert_eq!(result.previous, 500);
    assert!((0..=1000).contains(&result.current));
    let client = ClientService::get_by_name(db.connection(), "Ana")
        .unwrap()
        .unwrap();
    assert_eq!(client.credit_score, result.current);
    let history: i64 = db
        .connection()
        .query_row("SELECT COUNT(*) FROM historial_puntajes", [], |row| {
            row.get(0)
        })
        .unwrap();
    assert_eq!(history, 1);
    // Un cliente inexistente no se inventa.
    assert!(
        RiskService::recalculate_score(db.connection(), "Nadie", date(2026, 12, 8))
            .unwrap()
            .is_none()
    );
    let _ = id;
}

#[test]
fn credit_limit_respects_score_and_debt() {
    let database = db();
    loan(&database, "Ana");
    ClientService::get_or_create(database.connection(), "Ana", date(2026, 12, 8)).unwrap();
    // Préstamo de 2024-01-01 con vencimiento 2024-02-01 evaluado en 2026-12-08:
    // mora activa → bloqueo duro a $0 (motor v2).
    let overdue_limit = RiskService::credit_limit(database.connection(), "Ana", date(2026, 12, 8))
        .unwrap()
        .unwrap();
    assert_eq!(overdue_limit.suggested, 0.0);
    assert!(!overdue_limit.eligible);
    assert!(
        overdue_limit
            .block_reason
            .as_deref()
            .unwrap()
            .contains("mora activa")
    );

    // Al liquidar el préstamo en fecha, desbloquea cupo limpio.
    let db2 = db();
    let paid_id = LoanService::create(
        db2.connection(),
        &CreateLoanInput {
            client_name: "Luis".into(),
            principal: Decimal::from(500_000),
            monthly_rate: Decimal::new(5, 2),
            start_date: date(2026, 1, 1),
            notes: String::new(),
            installments: Some(1),
            frequency: "mensual".into(),
            due_date: Some(date(2026, 2, 1)),
        },
    )
    .unwrap();
    PaymentService::register(
        db2.connection(),
        &RegisterPaymentInput {
            loan_id: paid_id,
            amount: Decimal::from(526_000),
            date: date(2026, 2, 1),
            notes: String::new(),
        },
        date(2026, 2, 1),
    )
    .unwrap();
    let limit = RiskService::credit_limit(db2.connection(), "Luis", date(2026, 2, 2))
        .unwrap()
        .unwrap();
    assert!(limit.eligible);
    assert!(limit.suggested >= 500_000.0);
    assert_eq!(limit.suggested % 50_000.0, 0.0);

    assert!(
        RiskService::credit_limit(database.connection(), "Nadie", date(2026, 12, 8))
            .unwrap()
            .is_none()
    );
    assert_eq!(category_label(500), "MEDIO-ALTO");
    assert_eq!(category_label(700), "MEDIO-BAJO");
    assert_eq!(category_label(800), "BAJO");
    assert_eq!(category_label(100), "ALTO");
}

fn category_label(score: i32) -> &'static str {
    loan_app::risk_service::category_for_score(score)
}

#[test]
fn broken_schema_is_an_error_not_a_panic() {
    use loan_storage::db::Database;
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    db.connection()
        .execute(
            "INSERT INTO prestamos (id, nombre_cliente, monto, interes, fecha)
             VALUES (1, 'Ana', 1000, 0.03, '2026-01-01')",
            [],
        )
        .unwrap();
    db.connection().execute("DROP TABLE abonos", []).unwrap();
    assert!(RiskService::evaluate(db.connection(), 1, date(2026, 2, 1)).is_err());
    assert!(RiskService::evaluate_batch(db.connection(), None, date(2026, 2, 1)).is_err());
    assert!(RiskService::risk_counts(db.connection(), date(2026, 2, 1)).is_err());

    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    db.connection()
        .execute_batch(
            "INSERT INTO clientes (nombre, fecha_registro) VALUES ('Ana', '2026-01-01');
             INSERT INTO prestamos (id, nombre_cliente, monto, interes, fecha)
             VALUES (1, 'Ana', 1000, 0.03, '2026-01-01');",
        )
        .unwrap();
    db.connection()
        .execute("DROP TABLE consolidaciones", [])
        .unwrap();
    assert!(RiskService::recalculate_score(db.connection(), "Ana", date(2026, 2, 1)).is_err());
    db.connection().execute("DROP TABLE prestamos", []).unwrap();
    assert!(RiskService::credit_limit(db.connection(), "Ana", date(2026, 2, 1)).is_err());
    assert!(RiskService::recommendations(db.connection(), "Ana", date(2026, 2, 1)).is_err());
    assert!(
        RiskService::client_stats(
            db.connection(),
            &loan_storage::client_repo::ClientRepository::new(db.connection())
                .get_by_name("Ana")
                .unwrap()
                .unwrap(),
            date(2026, 2, 1),
        )
        .is_err()
    );
}
