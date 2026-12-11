//! Pruebas diferenciales de SALDOS y PREVISUALIZACIÓN de abonos contra el
//! motor Python original.
//!
//! La BD `balances.sqlite` y los valores esperados se generan con
//! `rust/scripts/gen_golden_balances.py` ejecutando el código Python real.

use std::path::PathBuf;
use std::str::FromStr;

use chrono::NaiveDate;
use loan_app::AppError;
use loan_app::payment_service::PaymentService;
use loan_domain::financial::pending_balance;
use loan_storage::db::Database;
use loan_storage::loan_repo::LoanRepository;
use loan_storage::payment_repo::PaymentRepository;
use rust_decimal::Decimal;
use serde_json::Value;

fn fixture(name: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("tests")
        .join("fixtures")
        .join(name)
}

fn golden() -> Value {
    serde_json::from_str(include_str!("fixtures/balances_golden.json"))
        .expect("fixtures JSON válido")
}

fn dec(value: &Value) -> Decimal {
    Decimal::from_str(value.as_str().expect("decimal como string")).expect("decimal válido")
}

fn date(value: &Value) -> NaiveDate {
    NaiveDate::parse_from_str(value.as_str().expect("fecha"), "%Y-%m-%d").expect("fecha válida")
}

/// Copia la BD dorada a un temporal (no se toca el fixture del repo).
fn database() -> (tempfile::TempDir, Database) {
    let dir = tempfile::tempdir().unwrap();
    let copy = dir.path().join("balances.sqlite");
    std::fs::copy(fixture("balances.sqlite"), &copy).unwrap();
    let db = Database::open(&copy).unwrap();
    (dir, db)
}

#[test]
fn pending_balances_match_python_exactly() {
    let (_dir, db) = database();
    // La condonación de mora tiene semántica propia en Rust (reduce el
    // interés clasificado); aquí se neutraliza para comparar el motor puro.
    db.connection()
        .execute("UPDATE prestamos SET interes_mora_condonado = 0", [])
        .unwrap();
    let data = golden();
    let cases = data["balances"].as_array().expect("casos de saldo");
    assert!(!cases.is_empty());
    for case in cases {
        let loan_id = case["loan_id"].as_i64().unwrap();
        let until = date(&case["until"]);
        let loan = LoanRepository::new(db.connection())
            .get(loan_id)
            .unwrap()
            .expect("préstamo del fixture");
        let entries = PaymentRepository::new(db.connection())
            .entries_by_loan(loan_id)
            .unwrap();
        let balance = pending_balance(&loan, &entries, until);
        let expected = &case["expected"];
        assert_eq!(
            balance.capital_pending.value(),
            dec(&expected["capital"]),
            "capital del préstamo {loan_id} hasta {until}"
        );
        // Python no distingue mora: muestra un único interés. Rust la
        // clasifica dentro del mismo interés (sin cargo extra), así que se
        // compara la suma.
        assert_eq!(
            (balance.current_interest + balance.late_interest).value(),
            dec(&expected["interest"]),
            "interés total del préstamo {loan_id} hasta {until}"
        );
        assert!(
            balance.late_interest <= balance.current_interest + balance.late_interest,
            "la mora es una parte del interés"
        );
        assert_eq!(
            i64::from(balance.days_overdue),
            expected["days_overdue"].as_i64().unwrap(),
            "mora del préstamo {loan_id} hasta {until}"
        );
    }
}

#[test]
fn payment_previews_match_python_exactly() {
    let (_dir, db) = database();
    // Python no distingue la mora: la suma de interés corriente + mora es su
    // único interés. La mora tiene además sus propias pruebas en el dominio.
    let data = golden();
    let cases = data["previews"]
        .as_array()
        .expect("casos de previsualización");
    assert!(!cases.is_empty());
    for case in cases {
        let loan_id = case["loan_id"].as_i64().unwrap();
        let amount = dec(&case["amount"]);
        let when = date(&case["date"]);
        let today = date(&case["today"]);
        let result = PaymentService::preview(db.connection(), loan_id, amount, when, today);
        match case.get("expected") {
            Some(expected) => {
                let split = result.unwrap_or_else(|error| {
                    panic!("préstamo {loan_id} monto {amount} {when}: {error}")
                });
                assert_eq!(split.capital.value(), dec(&expected["capital"]));
                assert_eq!(
                    (split.interest + split.late_interest).value(),
                    dec(&expected["interest"])
                );
                assert_eq!(split.extra_interest.value(), dec(&expected["extra"]));
                assert_eq!(split.final_balance.value(), dec(&expected["final_balance"]));
            }
            None => {
                let error = result.expect_err(&format!(
                    "préstamo {loan_id} monto {amount} {when} debía fallar como en Python"
                ));
                // Los mensajes difieren entre runtimes; se comprueba la
                // categoría: nunca un error interno de datos.
                assert!(
                    !matches!(error, AppError::Storage(_)),
                    "error inesperado de persistencia: {error}"
                );
            }
        }
    }
}
