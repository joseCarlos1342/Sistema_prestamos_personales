//! Pruebas del servicio de flujo de caja.

use chrono::NaiveDate;
use loan_app::cashflow_service::CashflowService;
use loan_app::loan_service::{CreateLoanInput, LoanService};
use loan_app::payment_service::{PaymentService, RegisterPaymentInput};
use loan_domain::money::Money;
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

fn loan(db: &Database, installments: Option<u32>) -> i64 {
    LoanService::create(
        db.connection(),
        &CreateLoanInput {
            client_name: "Ana".into(),
            principal: Decimal::from(1000),
            monthly_rate: Decimal::new(3, 2),
            start_date: date(2024, 1, 1),
            notes: String::new(),
            installments: installments.map(i64::from),
            frequency: "mensual".into(),
            due_date: Some(date(2024, 2, 1)),
        },
    )
    .unwrap()
}

#[test]
fn current_balance_combines_loans_payments_and_movements() {
    let db = db();
    let id = loan(&db, None);
    assert_eq!(
        CashflowService::current_balance(db.connection())
            .unwrap()
            .to_string(),
        "-1000.00"
    );
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: id,
            amount: Decimal::from(200),
            date: date(2024, 1, 31),
            notes: String::new(),
        },
        date(2024, 2, 1),
    )
    .unwrap();
    CashflowService::register_movement(
        db.connection(),
        date(2024, 2, 1),
        "INGRESO",
        "Aporte",
        Money::parse("50").unwrap(),
        None,
        None,
    )
    .unwrap();
    assert_eq!(
        CashflowService::current_balance(db.connection())
            .unwrap()
            .to_string(),
        "-750.00"
    );
    CashflowService::set_config(db.connection(), "saldo_inicial", "1000").unwrap();
    assert_eq!(
        CashflowService::current_balance(db.connection())
            .unwrap()
            .to_string(),
        "250.00"
    );
}

#[test]
fn projection_respects_installments_and_due_dates() {
    let db = db();
    loan(&db, Some(3));
    let flow = CashflowService::project(db.connection(), date(2024, 1, 25), 120).unwrap();
    assert_eq!(flow.days.len(), 120);
    let income_days: Vec<NaiveDate> = flow
        .days
        .iter()
        .filter(|day| !day.income_detail.is_empty())
        .map(|day| day.date)
        .collect();
    // Primer pago el 1 feb y luego cada mes; solo 3 cuotas.
    assert_eq!(income_days.len(), 3);
    assert_eq!(income_days[0], date(2024, 2, 1));
    assert_eq!(income_days[1], date(2024, 3, 1));
    assert_eq!(income_days[2], date(2024, 4, 1));
    // Probabilidad del 50 % sin pagos previos aplicada al cobro.
    let first = &flow
        .days
        .iter()
        .find(|day| !day.income_detail.is_empty())
        .unwrap();
    assert_eq!(first.income_detail[0].probability, 0.5);
    assert!(first.income.value() > Decimal::ZERO);
}

#[test]
fn alerts_and_summary_detect_deficit() {
    let db = db();
    loan(&db, None);
    let flow = CashflowService::project(db.connection(), date(2024, 1, 25), 30).unwrap();
    let alerts = CashflowService::alerts(&flow);
    assert_eq!(alerts[0].kind, "SALDO_NEGATIVO");
    assert_eq!(alerts[0].priority, "ALTA");
    let summary = CashflowService::summary(db.connection(), &flow).unwrap();
    assert_eq!(summary.health, "DEFICIT");
    assert!(summary.minimum_balance.is_negative());
}

#[test]
fn weekly_flow_groups_seven_days() {
    let db = db();
    let flow = CashflowService::project(db.connection(), date(2024, 1, 1), 15).unwrap();
    let weeks = CashflowService::weekly_flow(&flow);
    assert_eq!(weeks.len(), 3); // 7 + 7 + 1
    assert_eq!(weeks[0].start, date(2024, 1, 1));
    assert_eq!(weeks[1].start, date(2024, 1, 8));
    assert_eq!(weeks[2].start, date(2024, 1, 15));
}

#[test]
fn loan_capacity_is_viable_with_high_balance() {
    let db = db();
    CashflowService::set_config(db.connection(), "saldo_inicial", "5000000").unwrap();
    let capacity = CashflowService::analyze_capacity(
        db.connection(),
        Money::parse("100000").unwrap(),
        date(2024, 2, 1),
        false,
        date(2024, 1, 25),
    )
    .unwrap();
    assert!(capacity.viable);
    assert_eq!(capacity.risk, "BAJO");
    assert!(capacity.alternatives.is_empty());

    let capacity = CashflowService::analyze_capacity(
        db.connection(),
        Money::parse("9000000").unwrap(),
        date(2024, 2, 1),
        false,
        date(2024, 1, 25),
    )
    .unwrap();
    assert!(!capacity.viable);
    assert_eq!(capacity.risk, "CRITICO");
    assert!(!capacity.alternatives.is_empty());
}

#[test]
fn movements_and_alerts_are_managed() {
    let db = db();
    let id = CashflowService::register_movement(
        db.connection(),
        date(2024, 1, 10),
        "EGRESO",
        "Gasto",
        Money::parse("10").unwrap(),
        None,
        None,
    )
    .unwrap();
    assert!(CashflowService::delete_movement(db.connection(), id).unwrap());
    assert!(!CashflowService::delete_movement(db.connection(), id).unwrap());

    db.connection()
        .execute(
            "INSERT INTO alertas_flujo_caja (tipo, mensaje, fecha, leida)
             VALUES ('SALDO_BAJO', 'Aviso', '2024-01-10', 0)",
            [],
        )
        .unwrap();
    let alerts = CashflowService::active_alerts(db.connection()).unwrap();
    assert_eq!(alerts.len(), 1);
    assert!(CashflowService::mark_alert_read(db.connection(), alerts[0].id).unwrap());
    assert!(
        CashflowService::active_alerts(db.connection())
            .unwrap()
            .is_empty()
    );
}

#[test]
fn invalid_movements_are_rejected() {
    let db = db();
    assert!(
        CashflowService::register_movement(
            db.connection(),
            date(2024, 1, 10),
            "OTRO",
            "x",
            Money::parse("10").unwrap(),
            None,
            None
        )
        .is_err()
    );
    assert!(
        CashflowService::register_movement(
            db.connection(),
            date(2024, 1, 10),
            "INGRESO",
            "  ",
            Money::parse("10").unwrap(),
            None,
            None
        )
        .is_err()
    );
    assert!(
        CashflowService::register_movement(
            db.connection(),
            date(2024, 1, 10),
            "INGRESO",
            "x",
            Money::ZERO,
            None,
            None
        )
        .is_err()
    );
}

#[test]
fn projection_includes_manual_movements_and_weekly_flow() {
    let db = db();
    let id = loan(&db, Some(10));
    let today = date(2024, 1, 15);
    CashflowService::register_movement(
        db.connection(),
        today,
        "INGRESO",
        "Aporte",
        Money::from(500),
        Some("Ana"),
        None,
    )
    .unwrap();
    CashflowService::register_movement(
        db.connection(),
        today,
        "EGRESO",
        "Gasto",
        Money::from(120),
        None,
        Some("nota"),
    )
    .unwrap();
    let flow = CashflowService::project(db.connection(), today, 10).unwrap();
    assert_eq!(flow.days.len(), 10);
    assert!(flow.total_income.is_positive());
    assert_eq!(flow.total_expenses.to_string(), "120.00");
    let first = &flow.days[0];
    assert!(
        first
            .movement_detail
            .iter()
            .any(|item| item.concept == "Gasto")
    );
    let weekly = CashflowService::weekly_flow(&flow);
    assert!(!weekly.is_empty());
    let summary = CashflowService::summary(db.connection(), &flow).unwrap();
    assert!(summary.days > 0);
    let _ = id;
}

#[test]
fn capacity_analysis_reports_viable_and_not() {
    let db = db();
    loan(&db, Some(10));
    let today = date(2024, 1, 15);
    // Liquidez inicial para poder evaluar la capacidad.
    CashflowService::register_movement(
        db.connection(),
        today,
        "INGRESO",
        "Aporte",
        Money::from(5000),
        None,
        None,
    )
    .unwrap();
    let small = CashflowService::analyze_capacity(
        db.connection(),
        Money::from(100),
        date(2024, 2, 1),
        false,
        today,
    )
    .unwrap();
    assert!(small.viable, "{small:?}");
    let huge = CashflowService::analyze_capacity(
        db.connection(),
        Money::from(999_999_999),
        date(2024, 2, 1),
        false,
        today,
    )
    .unwrap();
    assert!(!huge.viable);
    assert_eq!(huge.risk, "CRITICO");
    assert!(!huge.alternatives.is_empty());
    // Solo intereses cambia la base disponible.
    let interest_only = CashflowService::analyze_capacity(
        db.connection(),
        Money::from(1),
        date(2024, 2, 1),
        true,
        today,
    )
    .unwrap();
    assert!(interest_only.message.contains("intereses"));
}

#[test]
fn projection_with_real_payments_uses_next_payment_date() {
    let db = db();
    let id = loan(&db, Some(10));
    // Un abono real desplaza la fecha del próximo pago proyectado.
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: id,
            amount: Decimal::from(103),
            date: date(2024, 1, 20),
            notes: String::new(),
        },
        date(2024, 1, 20),
    )
    .unwrap();
    let flow = CashflowService::project(db.connection(), date(2024, 1, 25), 60).unwrap();
    assert!(flow.days.iter().any(|day| !day.income_detail.is_empty()));
    let summary = CashflowService::summary(db.connection(), &flow).unwrap();
    assert!(summary.interest_30d >= Money::ZERO);
}

#[test]
fn summary_health_and_capacity_risk_levels() {
    let db = db();
    CashflowService::set_config(db.connection(), "saldo_inicial", "5000000").unwrap();
    let flow = CashflowService::project(db.connection(), date(2024, 1, 25), 30).unwrap();
    let summary = CashflowService::summary(db.connection(), &flow).unwrap();
    assert_eq!(summary.health, "SALUDABLE");

    let medium = CashflowService::analyze_capacity(
        db.connection(),
        Money::from(3_000_000),
        date(2024, 2, 1),
        false,
        date(2024, 1, 25),
    )
    .unwrap();
    assert_eq!(medium.risk, "MEDIO");
    let high = CashflowService::analyze_capacity(
        db.connection(),
        Money::from(4_000_000),
        date(2024, 2, 1),
        false,
        date(2024, 1, 25),
    )
    .unwrap();
    assert_eq!(high.risk, "ALTO");
}

#[test]
fn broken_loans_schema_is_an_error() {
    let db = db();
    db.connection()
        .execute("DROP INDEX idx_prestamos_cliente_monto", [])
        .unwrap();
    db.connection()
        .execute("ALTER TABLE prestamos DROP COLUMN monto", [])
        .unwrap();
    assert!(CashflowService::current_balance(db.connection()).is_err());
}

#[test]
fn broken_payments_schema_is_an_error() {
    let db = db();
    db.connection()
        .execute("ALTER TABLE abonos DROP COLUMN monto", [])
        .unwrap();
    assert!(CashflowService::current_balance(db.connection()).is_err());
}

#[test]
fn broken_movements_schema_is_an_error() {
    let db = db();
    db.connection()
        .execute("ALTER TABLE movimientos_flujo_caja DROP COLUMN monto", [])
        .unwrap();
    assert!(CashflowService::current_balance(db.connection()).is_err());
}

#[test]
fn summary_without_alerts_table_is_an_error() {
    let db = db();
    let flow = CashflowService::project(db.connection(), date(2024, 1, 25), 5).unwrap();
    db.connection()
        .execute("DROP TABLE alertas_flujo_caja", [])
        .unwrap();
    assert!(CashflowService::summary(db.connection(), &flow).is_err());
}

#[test]
fn invalid_movement_data_is_rejected() {
    let db = db();
    assert!(
        CashflowService::register_movement(
            db.connection(),
            date(2024, 1, 1),
            "INGRESO",
            "  ",
            Money::from(10),
            None,
            None,
        )
        .is_err()
    );
    assert!(
        CashflowService::register_movement(
            db.connection(),
            date(2024, 1, 1),
            "INGRESO",
            "X",
            Money::ZERO,
            None,
            None,
        )
        .is_err()
    );
}

#[test]
fn projection_skips_settled_loans_and_reports_precaucion() {
    let db = db();
    let id = loan(&db, Some(10));
    // Liquida el préstamo: no debe proyectar cobros futuros.
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: id,
            amount: Decimal::from(5000),
            date: date(2024, 1, 20),
            notes: String::new(),
        },
        date(2024, 1, 20),
    )
    .unwrap();
    let flow = CashflowService::project(db.connection(), date(2024, 1, 25), 30).unwrap();
    assert!(flow.days.iter().all(|day| day.income_detail.is_empty()));
    // Saldo intermedio (entre 1 y 3 millones): salud PRECAUCION.
    CashflowService::set_config(db.connection(), "saldo_inicial", "2000000").unwrap();
    let flow = CashflowService::project(db.connection(), date(2024, 1, 25), 30).unwrap();
    let summary = CashflowService::summary(db.connection(), &flow).unwrap();
    assert_eq!(summary.health, "PRECAUCION");
}

#[test]
fn corrupt_movement_date_is_an_error() {
    let db = db();
    // SQLite normaliza '2024-02-30' a marzo y la fila entra en el rango,
    // pero chrono rechaza la fecha inexistente: error de datos tipado.
    db.connection()
        .execute(
            "INSERT INTO movimientos_flujo_caja
             (fecha_movimiento, tipo_movimiento, concepto, monto, esta_obsoleto)
             VALUES ('2024-02-30', 'INGRESO', 'x', 10, 0)",
            [],
        )
        .unwrap();
    assert!(CashflowService::project(db.connection(), date(2024, 2, 1), 60).is_err());
}

#[test]
fn fully_amortized_but_active_loan_is_skipped() {
    let db = db();
    let id = loan(&db, Some(10));
    // Abono inyectado que cubre todo el capital sin cambiar el estado.
    db.connection()
        .execute(
            "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes)
             VALUES (?1, 1500, '2024-1-15', 'total', 1000, 0)",
            [id],
        )
        .unwrap();
    let flow = CashflowService::project(db.connection(), date(2024, 1, 25), 30).unwrap();
    assert!(flow.days.iter().all(|day| day.income_detail.is_empty()));
}
