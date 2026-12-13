//! Pruebas de propiedades (proptest) sobre invariantes financieras.

use chrono::NaiveDate;
use loan_domain::amortization::{AmortizationRequest, table};
use loan_domain::entities::{Frequency, Loan, LoanStatus, PaymentEntry, PaymentKind};
use loan_domain::financial::{pending_balance, preview_payment};
use loan_domain::money::{Money, Rate};
use proptest::prelude::*;
use rust_decimal::Decimal;

fn date(y: i32, m: u32, d: u32) -> NaiveDate {
    NaiveDate::from_ymd_opt(y, m, d).unwrap()
}

fn loan(principal: i64, rate_bp: u32, installments: u32) -> Loan {
    Loan {
        id: 1,
        client_name: "Cliente".into(),
        principal: Money::from(principal),
        monthly_rate: Rate::new(Decimal::new(i64::from(rate_bp), 4)),
        start_date: date(2024, 1, 1),
        notes: String::new(),
        installments: Some(installments.max(1)),
        frequency: Frequency::Monthly,
        due_date: None,
        status: LoanStatus::Active,
        capital_condoned: Money::ZERO,
        interest_condoned: Money::ZERO,
        late_interest_condoned: Money::ZERO,
        late_rate: None,
    }
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(128))]

    #[test]
    fn money_quantization_is_idempotent(
        cents in -1_000_000_000i64..1_000_000_000i64,
        scale in 0u32..6,
    ) {
        let raw = Decimal::new(cents, scale);
        let once = Money::new(raw);
        let twice = Money::new(once.value());
        prop_assert_eq!(once, twice);
        prop_assert!(once.value().scale() <= 2);
    }

    #[test]
    fn money_addition_is_commutative(
        a in -1_000_000i64..1_000_000i64,
        b in -1_000_000i64..1_000_000i64,
    ) {
        prop_assert_eq!(
            Money::from(a) + Money::from(b),
            Money::from(b) + Money::from(a)
        );
    }

    #[test]
    fn money_string_roundtrips(cents in -1_000_000i64..1_000_000i64) {
        let money = Money::from(cents);
        prop_assert_eq!(Money::parse(&money.to_string()).unwrap(), money);
    }

    #[test]
    fn pending_balance_is_never_negative(
        principal in 100i64..100_000i64,
        rate_bp in 0u32..1000u32,
        installments in 1u32..24u32,
        payment_cents in 0i64..200_000i64,
        days in 0i64..120i64,
    ) {
        let l = loan(principal, rate_bp, installments);
        let reference = l.start_date + chrono::Duration::days(days);
        let payments = vec![PaymentEntry::new(
            1,
            reference,
            PaymentKind::Total,
            Money::from(payment_cents),
            Money::from(payment_cents),
            Money::ZERO,
        )];
        let balance = pending_balance(&l, &payments, reference);
        prop_assert!(balance.capital_pending.value() >= Decimal::ZERO);
        prop_assert!(balance.current_interest.value() >= Decimal::ZERO);
        prop_assert!(balance.late_interest.value() >= Decimal::ZERO);
    }

    #[test]
    fn payment_split_sums_to_amount(
        principal in 100i64..100_000i64,
        rate_bp in 0u32..500u32,
        amount_cents in 1i64..100_000i64,
    ) {
        let l = loan(principal, rate_bp, 12);
        let today = l.start_date + chrono::Duration::days(30);
        let split =
            preview_payment(&l, &[], Decimal::new(amount_cents, 2), today, today).unwrap();
        let sum = split.capital + split.interest + split.late_interest + split.extra_interest;
        prop_assert_eq!(sum, split.amount);
        prop_assert!(split.capital.value() >= Decimal::ZERO);
        prop_assert!(split.interest.value() >= Decimal::ZERO);
    }

    #[test]
    fn late_interest_payment_reduces_the_balance(
        principal in 100i64..100_000i64,
        rate_bp in 0u32..500u32,
        installments in 1u32..24u32,
        days in 31i64..400i64,
    ) {
        // FIN-01: pagar la mora debe bajar el saldo exactamente en esa mora.
        let l = loan(principal, rate_bp, installments);
        let reference = l.start_date + chrono::Duration::days(days);
        let before = pending_balance(&l, &[], reference);
        let mora = before.late_interest;
        prop_assume!(mora.is_positive());
        // PROP-01: pasar por `Payment::to_entry()` para garantizar que el mapeo
        // de `late_interest` -> interés acreditado se ejerce en la propiedad.
        let payment = loan_domain::entities::Payment {
            id: 1,
            loan_id: l.id,
            amount: mora,
            date: reference,
            kind: PaymentKind::Total,
            notes: String::new(),
            capital: Money::ZERO,
            interest: Money::ZERO,
            late_interest: mora,
            extra_interest: Money::ZERO,
        };
        let entry = payment.to_entry();
        let after = pending_balance(&l, &[entry], reference);
        prop_assert_eq!(before.total() - after.total(), mora);
    }

    #[test]
    fn amortization_table_liquidates_principal(
        principal in 100i64..100_000i64,
        rate_bp in 0u32..500u32,
        installments in 1u32..60u32,
        french in any::<bool>(),
    ) {
        let mut request = AmortizationRequest::new(
            Money::from(principal),
            Rate::new(Decimal::new(i64::from(rate_bp), 4)),
            installments,
            date(2024, 1, 1),
        );
        if french {
            request.kind = loan_domain::amortization::AmortizationKind::French;
        }
        let rows = table(&request);
        prop_assert_eq!(rows.len() as u32, installments);
        let capital: Decimal = rows.iter().map(|row| row.capital.value()).sum();
        prop_assert_eq!(capital, Money::from(principal).value());
        prop_assert_eq!(rows.last().unwrap().balance, Money::ZERO);
    }
}
