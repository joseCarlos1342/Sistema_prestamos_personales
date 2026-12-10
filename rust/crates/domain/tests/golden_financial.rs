//! Pruebas diferenciales contra la implementación original en Python.
//!
//! Los fixtures se generan con `rust/scripts/gen_golden.py` ejecutando el
//! `FinancialService` original sobre casos aleatorios reproducibles (semilla
//! fija) y casos límite. Aquí se replica cada caso y se exige igualdad exacta.

use chrono::NaiveDate;
use loan_domain::amortization::{AmortizationKind, AmortizationRequest, fixed_installment, table};
use loan_domain::dates::{add_months, days_overdue, periods_elapsed};
use loan_domain::entities::{Frequency, PaymentEntry, PaymentKind};
use loan_domain::financial::calculate_interest;
use loan_domain::money::{Money, Rate};
use rust_decimal::Decimal;
use serde_json::Value;
use std::str::FromStr;

fn fixtures() -> Value {
    serde_json::from_str(include_str!("fixtures/financial_golden.json"))
        .expect("fixtures JSON válido")
}

fn dec(value: &Value) -> Decimal {
    Decimal::from_str(value.as_str().expect("decimal como string")).expect("decimal válido")
}

fn money(value: &Value) -> Money {
    Money::new(dec(value))
}

fn date(value: &Value) -> NaiveDate {
    NaiveDate::parse_from_str(value.as_str().expect("fecha como string"), "%Y-%m-%d")
        .expect("fecha válida")
}

fn opt_date(value: &Value) -> Option<NaiveDate> {
    if value.is_null() {
        None
    } else {
        Some(date(value))
    }
}

/// Compara por valor numérico (ignora ceros finales de la representación).
fn assert_dec_eq(got: Decimal, want: &Value, context: &str) {
    let expected =
        Decimal::from_str(want.as_str().expect("decimal como string")).expect("decimal válido");
    assert_eq!(got, expected, "{context}: {want}");
}

fn frequency(value: &Value) -> Frequency {
    Frequency::from_db(value.as_str().expect("frecuencia"))
}

fn payments(case: &Value) -> Vec<PaymentEntry> {
    case["payments"]
        .as_array()
        .expect("lista de abonos")
        .iter()
        .map(|p| {
            PaymentEntry::new(
                p["id"].as_i64().expect("id"),
                date(&p["fecha"]),
                PaymentKind::from_db(p["tipo"].as_str().expect("tipo")),
                money(&p["monto"]),
                money(&p["monto_capital"]),
                money(&p["monto_interes"]),
            )
        })
        .collect()
}

#[test]
fn interest_matches_python_exactly() {
    let data = fixtures();
    let cases = data["interest"].as_array().expect("casos de interés");
    assert_eq!(cases.len(), 300);
    for (index, case) in cases.iter().enumerate() {
        let got = calculate_interest(
            money(&case["principal"]),
            Rate::new(dec(&case["rate"])),
            frequency(&case["frequency"]),
            date(&case["start"]),
            date(&case["until"]),
            &payments(case),
            money(&case["interest_condoned"]),
        );
        assert_eq!(
            got.value(),
            Decimal::from_str(case["expected"].as_str().expect("esperado")).unwrap(),
            "diferencia en el caso de interés #{index}: {case}"
        );
    }
}

#[test]
fn overdue_days_match_python_exactly() {
    let data = fixtures();
    for (index, case) in data["overdue"]
        .as_array()
        .expect("casos")
        .iter()
        .enumerate()
    {
        let got = days_overdue(
            date(&case["start"]),
            opt_date(&case["first_payment"]),
            opt_date(&case["last_payment"]),
            frequency(&case["frequency"]),
            date(&case["reference"]),
        );
        assert_eq!(
            i64::from(got),
            case["expected"].as_i64().expect("esperado"),
            "diferencia en el caso de mora #{index}: {case}"
        );
    }
}

#[test]
fn add_months_matches_python_exactly() {
    let data = fixtures();
    for (index, case) in data["add_months"]
        .as_array()
        .expect("casos")
        .iter()
        .enumerate()
    {
        let got = add_months(date(&case["base"]), case["months"].as_i64().unwrap() as i32);
        assert_eq!(
            got.to_string(),
            case["expected"].as_str().expect("esperado"),
            "diferencia en el caso de meses #{index}: {case}"
        );
    }
}

#[test]
fn fixed_installment_matches_python_exactly() {
    let data = fixtures();
    for (index, case) in data["fixed_installment"]
        .as_array()
        .expect("casos")
        .iter()
        .enumerate()
    {
        let got = fixed_installment(
            money(&case["amount"]),
            Rate::new(dec(&case["rate"])),
            case["installments"].as_u64().expect("cuotas") as u32,
            frequency(&case["frequency"]),
        );
        assert_dec_eq(
            got.value(),
            &case["expected"],
            &format!("diferencia en cuota fija #{index}: {case}"),
        );
    }
}

#[test]
fn amortization_tables_match_python_exactly() {
    let data = fixtures();
    for (index, case) in data["amortization"]
        .as_array()
        .expect("casos")
        .iter()
        .enumerate()
    {
        let mut request = AmortizationRequest::new(
            money(&case["amount"]),
            Rate::new(dec(&case["rate"])),
            case["installments"].as_u64().expect("cuotas") as u32,
            date(&case["start"]),
        );
        request.frequency = frequency(&case["frequency"]);
        request.kind = match case["kind"].as_str().expect("tipo") {
            "francesa" => AmortizationKind::French,
            _ => AmortizationKind::Linear,
        };
        request.first_payment = opt_date(&case["first_payment"]);

        let rows = table(&request);
        let expected = case["expected"].as_array().expect("filas esperadas");
        assert_eq!(
            rows.len(),
            expected.len(),
            "número de filas distinto en tabla #{index}: {case}"
        );
        for (row, want) in rows.iter().zip(expected) {
            assert_eq!(u64::from(row.number), want["number"].as_u64().unwrap());
            assert_eq!(row.date.to_string(), want["date"].as_str().unwrap());
            let ctx = format!("tabla #{index}");
            assert_dec_eq(
                row.installment.value(),
                &want["installment"],
                &format!("cuota {ctx}"),
            );
            assert_dec_eq(
                row.capital.value(),
                &want["capital"],
                &format!("capital {ctx}"),
            );
            assert_dec_eq(
                row.interest.value(),
                &want["interest"],
                &format!("interés {ctx}"),
            );
            assert_dec_eq(
                row.balance.value(),
                &want["balance"],
                &format!("saldo {ctx}"),
            );
        }
    }
}

#[test]
fn linear_payment_matches_python_exactly() {
    let data = fixtures();
    for (index, case) in data["linear_payment"]
        .as_array()
        .expect("casos")
        .iter()
        .enumerate()
    {
        let installments = case["installments"].as_u64().map(|value| value as u32);
        let got = loan_domain::financial::linear_payment(
            money(&case["amount"]),
            Rate::new(dec(&case["rate"])),
            money(&case["balance"]),
            installments,
            frequency(&case["frequency"]),
        );
        assert_dec_eq(
            got.capital.value(),
            &case["expected"]["capital"],
            &format!("capital #{index}"),
        );
        assert_dec_eq(
            got.interest.value(),
            &case["expected"]["interest"],
            &format!("interés #{index}"),
        );
        assert_dec_eq(
            got.total.value(),
            &case["expected"]["total"],
            &format!("total #{index}"),
        );
    }
}

#[test]
fn total_linear_plan_matches_python_exactly() {
    let data = fixtures();
    for (index, case) in data["total_plan"]
        .as_array()
        .expect("casos")
        .iter()
        .enumerate()
    {
        let got = loan_domain::financial::total_linear_plan(
            money(&case["amount"]),
            Rate::new(dec(&case["rate"])),
            money(&case["balance"]),
            case["installments"].as_u64().map(|value| value as u32),
            frequency(&case["frequency"]),
        );
        assert_dec_eq(
            got.value(),
            &case["expected"],
            &format!("plan total #{index}: {case}"),
        );
    }
}

#[test]
fn periods_elapsed_match_python_exactly() {
    let data = fixtures();
    for case in data["periods"].as_array().expect("casos") {
        let got = periods_elapsed(
            date(&case["start"]),
            date(&case["end"]),
            frequency(&case["frequency"]),
        );
        assert_eq!(got, case["expected"].as_i64().expect("esperado"), "{case}");
    }
}
