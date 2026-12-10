//! Pruebas del servicio de estadísticas con datos reales en SQLite.

use chrono::NaiveDate;
use loan_app::loan_service::{CreateLoanInput, LoanService};
use loan_app::payment_service::{PaymentService, RegisterPaymentInput};
use loan_app::statistics_service::StatisticsService;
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

fn loan(db: &Database, name: &str, amount: i64, start: NaiveDate) -> i64 {
    LoanService::create(
        db.connection(),
        &CreateLoanInput {
            client_name: name.into(),
            principal: Decimal::from(amount),
            monthly_rate: Decimal::new(3, 2),
            start_date: start,
            notes: String::new(),
            installments: None,
            frequency: "mensual".into(),
            due_date: Some(start + chrono::Duration::days(30)),
        },
    )
    .unwrap()
}

#[test]
fn kpis_reflect_real_operations() {
    let db = db();
    let first = loan(&db, "Ana", 1000, date(2024, 1, 1));
    loan(&db, "Beto", 500, date(2024, 1, 1));
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: first,
            amount: Decimal::from(1100),
            date: date(2024, 1, 31),
            notes: String::new(),
        },
        date(2024, 2, 1),
    )
    .unwrap();

    let kpis = StatisticsService::kpis(db.connection(), date(2024, 2, 1)).unwrap();
    assert_eq!(kpis.paid_loans, 1);
    assert_eq!(kpis.active_loans_with_balance, 1);
    assert_eq!(kpis.unique_clients, 2);
    assert_eq!(
        kpis.loans_this_month, 0,
        "en febrero no se crearon préstamos"
    );
    assert_eq!(kpis.total_investment.to_string(), "1500.00");
    assert_eq!(kpis.total_recovered.to_string(), "1100.00");
    assert_eq!(kpis.recovered_capital.to_string(), "1000.00");
    assert_eq!(
        kpis.total_earnings.to_string(),
        "30.00",
        "el excedente es interés extra"
    );
    assert_eq!(
        kpis.recovered_this_month.to_string(),
        "0.00",
        "el abono fue en enero"
    );
    // 1000/1500 = 66.7 %
    assert_eq!(kpis.recovery_rate_tenths, 667);
}

#[test]
fn detailed_earnings_and_extras() {
    let db = db();
    let id = loan(&db, "Ana", 1000, date(2024, 1, 1));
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
    let earnings =
        StatisticsService::detailed_earnings(db.connection(), 12, date(2024, 2, 1)).unwrap();
    assert_eq!(earnings.len(), 1);
    assert_eq!(earnings[0].month, "2024-01");
    assert_eq!(earnings[0].total.to_string(), "30.00");
    assert_eq!(
        StatisticsService::extra_earnings(db.connection(), date(2024, 2, 1))
            .unwrap()
            .to_string(),
        "0.00"
    );
}

#[test]
fn due_alerts_split_upcoming_and_overdue() {
    let db = db();
    loan(&db, "Ana", 1000, date(2024, 1, 1));
    let (upcoming, overdue) =
        StatisticsService::due_alerts(db.connection(), date(2024, 1, 25), 7).unwrap();
    assert_eq!(upcoming.len(), 1);
    assert!(overdue.is_empty());

    let (upcoming, overdue) =
        StatisticsService::due_alerts(db.connection(), date(2024, 3, 1), 7).unwrap();
    assert!(upcoming.is_empty());
    assert_eq!(overdue.len(), 1);
    assert_eq!(overdue[0].client, "Ana");
}

#[test]
fn rotation_tops_and_debtors() {
    let db = db();
    let first = loan(&db, "Ana", 1000, date(2024, 1, 1));
    loan(&db, "Beto", 500, date(2024, 1, 1));
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: first,
            amount: Decimal::from(1100),
            date: date(2024, 1, 31),
            notes: String::new(),
        },
        date(2024, 2, 1),
    )
    .unwrap();

    let rotation = StatisticsService::portfolio_rotation(db.connection(), 12).unwrap();
    assert_eq!(rotation.len(), 1);
    assert_eq!(rotation[0].count, 1);

    let top = StatisticsService::top_clients(db.connection(), 10).unwrap();
    assert_eq!(top[0].client, "Ana");
    assert_eq!(top[0].total_paid.to_string(), "1100.00");

    let comparison = StatisticsService::client_comparison(db.connection()).unwrap();
    assert_eq!(comparison.len(), 2);

    let debtors = StatisticsService::top_debtors(db.connection(), 5, date(2024, 2, 1)).unwrap();
    assert_eq!(debtors.len(), 1);
    assert_eq!(debtors[0].client, "Beto");
    assert_eq!(
        debtors[0].level, "alto",
        "único deudor = 100 % de la cartera"
    );
}

#[test]
fn empty_database_reports_zero_rates_and_no_projection() {
    let db = db();
    let kpis = StatisticsService::kpis(db.connection(), date(2024, 2, 1)).unwrap();
    assert_eq!(kpis.recovery_rate_tenths, 0);
    let alert = StatisticsService::alert_kpis(db.connection(), date(2024, 2, 1)).unwrap();
    assert_eq!(alert.recovery_rate_tenths, 0);
    assert!(
        StatisticsService::project_reinvested(db.connection(), 3, date(2024, 2, 1))
            .unwrap()
            .is_empty()
    );
    assert_eq!(
        StatisticsService::total_condonations(db.connection())
            .unwrap()
            .total
            .to_string(),
        "0.00"
    );
}

#[test]
fn projection_rolls_over_year_end() {
    let db = db();
    loan(&db, "Ana", 1000, date(2024, 1, 1));
    let projection =
        StatisticsService::project_reinvested(db.connection(), 14, date(2024, 12, 1)).unwrap();
    assert_eq!(projection[0].month, "2024-12");
    assert_eq!(projection[1].month, "2025-01");
    assert_eq!(projection[13].month, "2026-01");
}

#[test]
fn debtor_levels_and_settled_skips() {
    let db = db();
    // Saldos relativos ~72 % / ~24 % / ~7 % → alto / medio / bajo.
    loan(&db, "Ana", 1000, date(2024, 1, 1));
    loan(&db, "Beto", 200, date(2024, 1, 1));
    loan(&db, "Carla", 100, date(2024, 1, 1));
    let debtors = StatisticsService::top_debtors(db.connection(), 5, date(2024, 2, 1)).unwrap();
    let levels: Vec<&str> = debtors.iter().map(|debtor| debtor.level).collect();
    assert!(levels.contains(&"alto"), "{levels:?}");
    assert!(levels.contains(&"medio"), "{levels:?}");
    assert!(levels.contains(&"bajo"), "{levels:?}");

    // Un préstamo liquidado no genera alerta de vencimiento.
    let settled = loan(&db, "Dora", 1000, date(2024, 1, 1));
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: settled,
            amount: Decimal::from(1100),
            date: date(2024, 1, 31),
            notes: String::new(),
        },
        date(2024, 2, 1),
    )
    .unwrap();
    let (upcoming, overdue) =
        StatisticsService::due_alerts(db.connection(), date(2024, 3, 1), 7).unwrap();
    assert!(
        upcoming
            .iter()
            .chain(overdue.iter())
            .all(|alert| alert.loan_id != settled)
    );
}

#[test]
fn alert_kpis_and_projection() {
    let db = db();
    loan(&db, "Ana", 1000, date(2024, 1, 1));
    let kpis = StatisticsService::alert_kpis(db.connection(), date(2024, 3, 1)).unwrap();
    assert_eq!(kpis.overdue_loans, 1);
    assert!(kpis.overdue_portfolio.value() > Decimal::ZERO);

    let projection =
        StatisticsService::project_reinvested(db.connection(), 3, date(2024, 2, 1)).unwrap();
    assert_eq!(projection.len(), 3);
    assert_eq!(projection[0].month, "2024-02");
    assert_eq!(projection[1].month, "2024-03");
    assert_eq!(projection[2].month, "2024-04");
    assert_eq!(projection[1].projected.to_string(), "1020.00");
}

#[test]
fn kpis_skip_closed_loans_and_far_due_alerts() {
    let db = db();
    let id = loan(&db, "Ana", 1000, date(2024, 1, 1));
    // Liquida el préstamo: queda cerrado y no suma a la cartera activa.
    PaymentService::register(
        db.connection(),
        &RegisterPaymentInput {
            loan_id: id,
            amount: Decimal::from(5000),
            date: date(2024, 1, 15),
            notes: String::new(),
        },
        date(2024, 1, 15),
    )
    .unwrap();
    let kpis = StatisticsService::kpis(db.connection(), date(2024, 2, 1)).unwrap();
    assert_eq!(kpis.paid_loans, 1);
    assert_eq!(kpis.active_loans_with_balance, 0);
    // Vencimiento lejano: fuera de la ventana de 7 días (ni próximo ni vencido).
    loan(&db, "Beto", 500, date(2024, 6, 1));
    let (upcoming, overdue) =
        StatisticsService::due_alerts(db.connection(), date(2024, 6, 2), 7).unwrap();
    assert!(upcoming.is_empty(), "{upcoming:?}");
    assert!(overdue.is_empty(), "{overdue:?}");
}

fn broken(table: &str) -> Database {
    let db = db();
    db.connection()
        .execute(&format!("DROP TABLE {table}"), [])
        .unwrap();
    db
}

#[test]
fn broken_schema_is_an_error_in_every_query() {
    let reference = date(2024, 2, 1);
    let db = broken("prestamos");
    assert!(StatisticsService::kpis(db.connection(), reference).is_err());
    let db = broken("abonos");
    assert!(StatisticsService::kpis(db.connection(), reference).is_err());
    let db = broken("abonos");
    assert!(StatisticsService::detailed_earnings(db.connection(), 12, reference).is_err());
    let db = broken("prestamos");
    assert!(StatisticsService::total_condonations(db.connection()).is_err());
    let db = broken("abonos");
    assert!(StatisticsService::extra_earnings(db.connection(), reference).is_err());
    let db = broken("prestamos");
    assert!(StatisticsService::due_alerts(db.connection(), reference, 7).is_err());
    let db = broken("prestamos");
    assert!(StatisticsService::portfolio_rotation(db.connection(), 12).is_err());
    let db = broken("abonos");
    assert!(StatisticsService::top_clients(db.connection(), 5).is_err());
    let db = broken("clientes");
    assert!(StatisticsService::client_comparison(db.connection()).is_err());
    let db = broken("prestamos");
    assert!(StatisticsService::top_debtors(db.connection(), 5, reference).is_err());
    let db = broken("prestamos");
    assert!(StatisticsService::alert_kpis(db.connection(), reference).is_err());
    let db = broken("prestamos");
    assert!(StatisticsService::project_reinvested(db.connection(), 3, reference).is_err());
}

#[test]
fn alert_kpis_with_broken_payments_is_an_error() {
    let db = broken("abonos");
    assert!(StatisticsService::alert_kpis(db.connection(), date(2024, 2, 1)).is_err());
}
