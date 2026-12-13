//! Motor financiero: saldos, devengo de interés, distribución de abonos y
//! condonaciones.
//!
//! Cada función replica exactamente la semántica de
//! `app/domain/services/financial.py` del sistema original, incluyendo el
//! orden de las operaciones decimales (que afecta al redondeo).

use chrono::NaiveDate;
use rust_decimal::Decimal;

use crate::dates;
use crate::entities::{Frequency, Loan, PaymentEntry, PaymentKind, PaymentSplit, PendingBalance};
use crate::error::FinancialError;
use crate::money::{Money, Rate, quantize_cent};

/// Ordena los abonos por `(fecha, id)` igual que las consultas SQL originales.
fn sorted(payments: &[PaymentEntry]) -> Vec<&PaymentEntry> {
    let mut entries: Vec<&PaymentEntry> = payments.iter().collect();
    entries.sort_by_key(|payment| (payment.date, payment.id));
    entries
}

/// Interés corriente pendiente a una fecha.
///
/// Devenga interés por tramos entre abonos sobre el capital vigente:
/// `capital * tasa_periodo * días / días_periodo`, restando lo pagado y las
/// condonaciones. Los abonos de reestructuración o condonación se ignoran.
pub fn calculate_interest(
    principal: Money,
    monthly_rate: Rate,
    frequency: Frequency,
    start: NaiveDate,
    until: NaiveDate,
    payments: &[PaymentEntry],
    interest_condoned: Money,
) -> Money {
    let period_days = frequency.period_days();
    let period_rate = monthly_rate.period_rate(period_days);
    let divisor = Decimal::from(period_days);

    let mut accrual_start = start;
    let mut capital = principal.value();
    let mut generated = Decimal::ZERO;
    let mut paid = Decimal::ZERO;

    for payment in sorted(payments) {
        let date = payment.date;
        if date < start || date > until {
            continue;
        }
        if payment.kind.is_ignored_for_interest() {
            continue;
        }

        if date > accrual_start && capital > Decimal::ZERO {
            let days = Decimal::from((date - accrual_start).num_days());
            generated += capital * period_rate * days / divisor;
        }

        match payment.kind {
            PaymentKind::Capital => capital = (capital - payment.amount.value()).max(Decimal::ZERO),
            PaymentKind::Interest => paid += payment.amount.value(),
            PaymentKind::Total | PaymentKind::Mixed | PaymentKind::CapitalInterest => {
                capital = (capital - payment.capital.value()).max(Decimal::ZERO);
                paid += payment.interest.value();
            }
            _ => {}
        }

        if date > accrual_start {
            accrual_start = date;
        }
    }

    if until > accrual_start && capital > Decimal::ZERO {
        let days = Decimal::from((until - accrual_start).num_days());
        generated += capital * period_rate * days / divisor;
    }

    Money::new((generated - paid - interest_condoned.value()).max(Decimal::ZERO))
}

/// Capital pendiente a una fecha:
/// `monto - abonos a capital - condonaciones de capital`.
pub fn calculate_capital_pending(
    principal: Money,
    payments: &[PaymentEntry],
    until: NaiveDate,
    capital_condoned: Money,
) -> Money {
    let mut paid = Decimal::ZERO;
    for payment in sorted(payments) {
        if payment.date > until {
            continue;
        }
        match payment.kind {
            PaymentKind::Capital => paid += payment.amount.value(),
            PaymentKind::Total | PaymentKind::Mixed | PaymentKind::CapitalInterest => {
                paid += payment.capital.value()
            }
            _ => {}
        }
    }
    let paid = quantize_cent(paid);
    Money::new((principal.value() - paid - capital_condoned.value()).max(Decimal::ZERO))
}

/// Capital de las cuotas ya vencidas que sigue impago.
///
/// Usa la tabla de amortización del plan (capital constante) desde el
/// otorgamiento y resta el capital amortizado con abonos reales hasta la
/// fecha. Es la base de la mora: nunca el interés (sin anatocismo).
pub fn overdue_capital(loan: &Loan, payments: &[PaymentEntry], until: NaiveDate) -> Money {
    let installments = loan.installments.unwrap_or(0);
    if installments == 0 || until <= loan.start_date {
        return Money::ZERO;
    }
    let request = crate::amortization::AmortizationRequest::new(
        loan.principal,
        loan.monthly_rate,
        installments,
        loan.start_date,
    );
    // Primer vencimiento acordado (si existe) desplaza el calendario.
    let request = crate::amortization::AmortizationRequest {
        frequency: loan.frequency,
        first_payment: loan.due_date,
        ..request
    };
    let planned_capital: Decimal = crate::amortization::table(&request)
        .iter()
        .filter(|row| row.date <= until)
        .map(|row| row.capital.value())
        .sum();
    if planned_capital <= Decimal::ZERO {
        return Money::ZERO;
    }
    let capital_pending =
        calculate_capital_pending(loan.principal, payments, until, loan.capital_condoned);
    // Lo amortizado hasta la fecha no puede superar el capital pendiente.
    Money::min(Money::new(planned_capital), capital_pending)
}

/// Primer vencimiento impago a partir del último abono real.
fn overdue_since(loan: &Loan, payments: &[PaymentEntry], until: NaiveDate) -> NaiveDate {
    dates::next_due_date(
        loan.start_date,
        loan.due_date,
        payments
            .iter()
            .filter(|payment| payment.kind.is_real_payment() && payment.date <= until)
            .map(|payment| payment.date)
            .max(),
        loan.frequency,
    )
}

/// Interés devengado en la ventana de atraso (sin condonaciones).
///
/// Es la diferencia entre el interés acumulado a la fecha y el acumulado al
/// primer vencimiento impago: una **clasificación** del interés corriente, no
/// un cargo adicional. Así el saldo total coincide con el sistema original
/// (que cobra el interés de los días de atraso sin duplicarlo) y no hay
/// anatocismo: la mora nunca genera más mora.
pub fn late_interest_accrued(loan: &Loan, payments: &[PaymentEntry], until: NaiveDate) -> Money {
    if loan.status.is_closed() {
        return Money::ZERO;
    }
    let since = overdue_since(loan, payments, until);
    if until <= since {
        return Money::ZERO;
    }
    let accrued_at = |date: NaiveDate| {
        calculate_interest(
            loan.principal,
            loan.monthly_rate,
            loan.frequency,
            loan.start_date,
            date,
            payments,
            Money::ZERO,
        )
        .value()
    };
    Money::new((accrued_at(until) - accrued_at(since)).max(Decimal::ZERO))
}

/// Mora clasificada (cota: el interés pendiente) y la parte ya condonada.
///
/// La mora nunca puede superar el interés realmente pendiente (tras abonos y
/// condonaciones de interés): sigue siendo una clasificación de ese mismo
/// interés.
fn classified_late(
    loan: &Loan,
    payments: &[PaymentEntry],
    until: NaiveDate,
    interest_total: Money,
) -> (Money, Money) {
    let accrued = Money::min(late_interest_accrued(loan, payments, until), interest_total);
    let condoned = loan.late_interest_condoned.value().min(accrued.value());
    (
        accrued,
        Money::new((accrued.value() - condoned).max(Decimal::ZERO)),
    )
}

/// Interés de mora pendiente, descontando las condonaciones de mora.
pub fn calculate_late_interest(loan: &Loan, payments: &[PaymentEntry], until: NaiveDate) -> Money {
    let interest_total = calculate_interest(
        loan.principal,
        loan.monthly_rate,
        loan.frequency,
        loan.start_date,
        until,
        payments,
        loan.interest_condoned,
    );
    classified_late(loan, payments, until, interest_total).1
}

/// Saldo pendiente completo de un préstamo a una fecha.
///
/// Si el préstamo está cerrado (pagado, refinanciado, consolidado o anulado)
/// el saldo es cero, igual que el original.
pub fn pending_balance(loan: &Loan, payments: &[PaymentEntry], until: NaiveDate) -> PendingBalance {
    if loan.status.is_closed() {
        return PendingBalance::default();
    }

    let capital_pending =
        calculate_capital_pending(loan.principal, payments, until, loan.capital_condoned);
    let interest_total = calculate_interest(
        loan.principal,
        loan.monthly_rate,
        loan.frequency,
        loan.start_date,
        until,
        payments,
        loan.interest_condoned,
    );

    let last_payment = payments
        .iter()
        .filter(|payment| payment.kind.is_real_payment() && payment.date <= until)
        .map(|payment| payment.date)
        .max();

    let days_overdue = dates::days_overdue(
        loan.start_date,
        loan.due_date,
        last_payment,
        loan.frequency,
        until,
    );

    // La mora es una parte del interés ya devengado, no un cargo extra: los
    // campos quedan disjuntos (interés corriente + mora = interés total) y la
    // condonación de mora reduce el total, igual que en el sistema original.
    let (late_accrued, late_interest) = classified_late(loan, payments, until, interest_total);
    let current_interest =
        Money::new((interest_total.value() - late_accrued.value()).max(Decimal::ZERO));

    PendingBalance {
        capital_pending,
        current_interest,
        late_interest,
        days_overdue,
    }
}

/// Valida y calcula la distribución automática de un abono (interés primero,
/// luego capital, y el excedente como interés extra).
pub fn preview_payment(
    loan: &Loan,
    payments: &[PaymentEntry],
    amount: Decimal,
    date: NaiveDate,
    today: NaiveDate,
) -> Result<PaymentSplit, FinancialError> {
    if date > today {
        return Err(FinancialError::FuturePaymentDate);
    }

    let amount = Money::new(amount);
    if !amount.is_positive() {
        return Err(FinancialError::AmountMustBePositive);
    }
    if amount.value() > Decimal::from(100_000_000) {
        return Err(FinancialError::AmountTooLarge);
    }
    if loan.status != crate::entities::LoanStatus::Active {
        return Err(FinancialError::LoanNotActive);
    }
    if date < loan.start_date {
        return Err(FinancialError::BeforeLoanDate);
    }
    let last_payment_date = payments
        .iter()
        .filter(|payment| payment.kind.is_real_payment())
        .map(|payment| payment.date)
        .max();
    if let Some(last) = last_payment_date
        && date < last
    {
        return Err(FinancialError::BeforeLastPayment);
    }

    let balance = pending_balance(loan, payments, date);
    let mut remaining = amount;
    // Orden de imputación: mora → interés → capital → excedente.
    let late_interest = Money::min(remaining, balance.late_interest);
    remaining -= late_interest;
    let interest = Money::min(remaining, balance.current_interest);
    remaining -= interest;
    let capital = Money::min(remaining, balance.capital_pending);
    remaining -= capital;

    Ok(PaymentSplit {
        amount,
        capital_pending: balance.capital_pending,
        interest_pending: balance.current_interest,
        late_interest_pending: balance.late_interest,
        initial_balance: balance.total(),
        capital,
        interest,
        late_interest,
        extra_interest: remaining,
        final_balance: Money::new((balance.total().value() - amount.value()).max(Decimal::ZERO)),
    })
}

/// Indica si el préstamo está completamente saldado (con tolerancia cero,
/// igual que el original).
pub fn is_settled(loan: &Loan, payments: &[PaymentEntry], until: NaiveDate) -> bool {
    pending_balance(loan, payments, until).total() <= Money::ZERO
}

/// Normaliza y limita el monto de una condonación a su saldo disponible.
pub fn normalize_condonation_amount(
    amount: Option<Decimal>,
    limit: Money,
) -> Result<Money, FinancialError> {
    let Some(value) = amount else {
        return Ok(limit);
    };
    if value < Decimal::ZERO {
        return Err(FinancialError::NegativeCondonation);
    }
    Ok(Money::min(Money::new(value), limit))
}

/// Tipo de condonación admitido.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CondonationKind {
    Interest,
    Capital,
    All,
}

/// Pago de un período en un plan de capital constante.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct LinearPayment {
    pub capital: Money,
    pub interest: Money,
    pub total: Money,
}

/// Calcula un pago de capital constante sobre el saldo actual
/// (`calcular_pago_lineal` del original).
pub fn linear_payment(
    amount: Money,
    monthly_rate: Rate,
    capital_balance: Money,
    installments: Option<u32>,
    frequency: Frequency,
) -> LinearPayment {
    if capital_balance.value() <= Decimal::ZERO {
        return LinearPayment {
            capital: Money::ZERO,
            interest: Money::ZERO,
            total: Money::ZERO,
        };
    }
    let period_rate = monthly_rate.period_rate(frequency.period_days());
    let interest = Money::new(capital_balance.value() * period_rate);
    let capital = match installments {
        Some(count) if count > 0 => Money::min(
            Money::new(amount.value() / Decimal::from(count)),
            capital_balance,
        ),
        _ => Money::ZERO,
    };
    LinearPayment {
        capital,
        interest,
        total: capital + interest,
    }
}

/// Coste futuro total de un plan de capital constante (equivalente a
/// `ConsolidationService._calcular_total_plan_lineal`).
pub fn total_linear_plan(
    amount: Money,
    monthly_rate: Rate,
    balance: Money,
    installments: Option<u32>,
    frequency: Frequency,
) -> Money {
    if balance.value() <= Decimal::ZERO {
        return Money::ZERO;
    }
    let Some(count) = installments.filter(|count| *count > 0) else {
        let payment = linear_payment(amount, monthly_rate, balance, None, frequency);
        return Money::new(balance.value() + payment.interest.value());
    };
    let mut total = Decimal::ZERO;
    let mut remaining = balance.value();
    for _ in 0..count {
        let payment = linear_payment(
            amount,
            monthly_rate,
            Money::new(remaining),
            Some(count),
            frequency,
        );
        total += payment.total.value();
        remaining -= payment.capital.value();
        if remaining <= Decimal::ZERO {
            break;
        }
    }
    Money::new(total)
}

impl CondonationKind {
    pub fn parse(value: &str) -> Result<Self, FinancialError> {
        match value {
            "interes" => Ok(Self::Interest),
            "capital" => Ok(Self::Capital),
            "todas" => Ok(Self::All),
            _ => Err(FinancialError::InvalidCondonationKind),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::entities::LoanStatus;
    use rust_decimal::Decimal;
    use std::str::FromStr;

    fn d(y: i32, m: u32, day: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, day).unwrap()
    }

    fn dec(s: &str) -> Decimal {
        Decimal::from_str(s).unwrap()
    }

    fn loan(principal: &str, rate: &str) -> Loan {
        Loan {
            id: 1,
            client_name: "Cliente".into(),
            principal: Money::parse(principal).unwrap(),
            monthly_rate: Rate::new(dec(rate)),
            start_date: d(2024, 1, 1),
            notes: String::new(),
            installments: None,
            frequency: Frequency::Monthly,
            due_date: None,
            status: LoanStatus::Active,
            capital_condoned: Money::ZERO,
            interest_condoned: Money::ZERO,
            late_interest_condoned: Money::ZERO,
            late_rate: None,
        }
    }

    fn payment(
        id: i64,
        date: NaiveDate,
        kind: PaymentKind,
        amount: &str,
        capital: &str,
        interest: &str,
    ) -> PaymentEntry {
        PaymentEntry::new(
            id,
            date,
            kind,
            Money::parse(amount).unwrap(),
            Money::parse(capital).unwrap(),
            Money::parse(interest).unwrap(),
        )
    }

    #[test]
    fn capital_pending_skips_future_and_ignored_payments() {
        let payments = vec![
            payment(1, d(2024, 1, 10), PaymentKind::Capital, "100", "100", "0"),
            payment(2, d(2024, 2, 10), PaymentKind::Capital, "100", "100", "0"),
            payment(3, d(2024, 1, 11), PaymentKind::Refinancing, "50", "50", "0"),
        ];
        // Solo el pago 1 es real, de capital y anterior a la fecha.
        assert_eq!(
            calculate_capital_pending(
                Money::parse("1000").unwrap(),
                &payments,
                d(2024, 1, 31),
                Money::ZERO
            )
            .to_string(),
            "900.00"
        );
    }

    #[test]
    fn late_interest_filters_payments_and_zero_days() {
        let mut l = loan("1000", "0.03");
        l.installments = Some(10);
        // Un pago no real y otro real fijan la fecha del último abono: el
        // refinanciamiento se ignora y el capital del 5 feb cuenta.
        let payments = vec![
            payment(1, d(2024, 1, 5), PaymentKind::Refinancing, "10", "10", "0"),
            payment(2, d(2024, 2, 5), PaymentKind::Capital, "10", "10", "0"),
        ];
        // Justo en el siguiente vencimiento (5 mar): cero días de mora.
        assert_eq!(
            calculate_late_interest(&l, &payments, d(2024, 3, 5)),
            Money::ZERO
        );
        assert!(calculate_late_interest(&l, &payments, d(2024, 3, 15)).is_positive());
    }

    #[test]
    fn preview_rejects_date_before_last_payment() {
        let l = loan("1000", "0.03");
        let payments = vec![payment(
            1,
            d(2024, 2, 1),
            PaymentKind::Capital,
            "100",
            "100",
            "0",
        )];
        assert_eq!(
            preview_payment(&l, &payments, dec("50"), d(2024, 1, 20), d(2024, 2, 20)),
            Err(FinancialError::BeforeLastPayment)
        );
    }

    #[test]
    fn settled_detection_and_condonation_kinds() {
        let l = loan("1000", "0.03");
        assert!(!is_settled(&l, &[], d(2024, 1, 31)));
        // Abono total que cubre capital e interés devengado.
        let p = payment(1, d(2024, 1, 15), PaymentKind::Total, "5000", "1000", "30");
        assert!(is_settled(&l, &[p], d(2024, 1, 16)));

        assert_eq!(
            CondonationKind::parse("interes").unwrap(),
            CondonationKind::Interest
        );
        assert_eq!(
            CondonationKind::parse("capital").unwrap(),
            CondonationKind::Capital
        );
        assert_eq!(
            CondonationKind::parse("todas").unwrap(),
            CondonationKind::All
        );
        assert_eq!(
            CondonationKind::parse("otra"),
            Err(FinancialError::InvalidCondonationKind)
        );
    }

    #[test]
    fn interest_without_payments_uses_simple_daily_accrual() {
        // 1000 al 3% mensual durante 30 días = 30 de interés.
        let interest = calculate_interest(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Frequency::Monthly,
            d(2024, 1, 1),
            d(2024, 1, 31),
            &[],
            Money::ZERO,
        );
        assert_eq!(interest.to_string(), "30.00");
    }

    #[test]
    fn interest_discounts_capital_after_payment() {
        // Tras abonar 500 de capital el día 15, el tramo restante devenga
        // sobre 500.
        let payments = vec![payment(
            1,
            d(2024, 1, 16),
            PaymentKind::Capital,
            "500",
            "0",
            "0",
        )];
        let interest = calculate_interest(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Frequency::Monthly,
            d(2024, 1, 1),
            d(2024, 1, 31),
            &payments,
            Money::ZERO,
        );
        // 15 días sobre 1000: 15; 15 días sobre 500: 7.5 → 22.50
        assert_eq!(interest.to_string(), "22.50");
    }

    #[test]
    fn interest_subtracts_paid_and_condoned() {
        let payments = vec![payment(
            1,
            d(2024, 1, 10),
            PaymentKind::Interest,
            "5",
            "0",
            "5",
        )];
        let interest = calculate_interest(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Frequency::Monthly,
            d(2024, 1, 1),
            d(2024, 1, 31),
            &payments,
            Money::parse("0.50").unwrap(),
        );
        // 30 generados - 5 pagados - 0.5 condonados = 24.50
        assert_eq!(interest.to_string(), "24.50");
    }

    #[test]
    fn interest_never_negative() {
        let payments = vec![payment(
            1,
            d(2024, 1, 10),
            PaymentKind::Interest,
            "500",
            "0",
            "500",
        )];
        let interest = calculate_interest(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Frequency::Monthly,
            d(2024, 1, 1),
            d(2024, 1, 31),
            &payments,
            Money::ZERO,
        );
        assert_eq!(interest, Money::ZERO);
    }

    #[test]
    fn ignored_kinds_do_not_break_accrual() {
        let payments = vec![payment(
            1,
            d(2024, 1, 10),
            PaymentKind::Refinancing,
            "1000",
            "1000",
            "0",
        )];
        let interest = calculate_interest(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Frequency::Monthly,
            d(2024, 1, 1),
            d(2024, 1, 31),
            &payments,
            Money::ZERO,
        );
        assert_eq!(interest.to_string(), "30.00");
    }

    #[test]
    fn closed_loan_has_zero_balance() {
        let mut loan = loan("1000", "0.03");
        loan.status = LoanStatus::Paid;
        let balance = pending_balance(&loan, &[], d(2024, 2, 1));
        assert_eq!(balance, PendingBalance::default());
    }

    #[test]
    fn late_interest_accrues_only_on_overdue_capital() {
        let mut loan = loan("1000", "0.03");
        loan.installments = Some(10); // capital 100 por cuota
        // Al 1 abr (3 meses) hay 300 de capital vencido impago.
        assert_eq!(
            overdue_capital(&loan, &[], d(2024, 4, 1)).to_string(),
            "300.00"
        );
        // Mora = interés devengado desde el primer vencimiento impago
        // (31 ene → 1 abr = 61 días): 1000 × 3 % × 61/30 = 61.00. Es una
        // clasificación del interés, no un cargo adicional.
        assert_eq!(
            calculate_late_interest(&loan, &[], d(2024, 4, 1)).to_string(),
            "61.00"
        );

        // Pagar el capital vencido reduce la base de mora a cero.
        let payments = vec![payment(
            1,
            d(2024, 4, 1),
            PaymentKind::Capital,
            "1000",
            "1000",
            "0",
        )];
        assert_eq!(
            overdue_capital(&loan, &payments, d(2024, 4, 1)).to_string(),
            "0.00"
        );
        assert_eq!(
            calculate_late_interest(&loan, &payments, d(2024, 4, 1)),
            Money::ZERO
        );

        // Sin vencimiento no hay mora.
        assert_eq!(
            calculate_late_interest(&loan, &[], d(2024, 1, 15)),
            Money::ZERO
        );
        // Un préstamo cerrado no devenga mora.
        loan.status = LoanStatus::Paid;
        assert_eq!(
            calculate_late_interest(&loan, &[], d(2024, 4, 1)),
            Money::ZERO
        );
    }

    #[test]
    fn late_interest_is_classified_interest_and_respects_condonations() {
        let mut loan = loan("1000", "0.03");
        loan.installments = Some(10);
        let balance = pending_balance(&loan, &[], d(2024, 4, 1));
        // Campos disjuntos: interés corriente 30.00 + mora 61.00 = 91.00.
        assert_eq!(balance.late_interest.to_string(), "61.00");
        assert_eq!(balance.current_interest.to_string(), "30.00");
        // Total = capital 1000 + interés total 91 (sin cargo extra de mora).
        assert_eq!(balance.total().to_string(), "1091.00");

        // La condonación de mora reduce el total, nunca lo hace negativo.
        loan.late_interest_condoned = Money::parse("100000").unwrap();
        let condoned = pending_balance(&loan, &[], d(2024, 4, 1));
        assert_eq!(condoned.late_interest, Money::ZERO);
        assert_eq!(condoned.total().to_string(), "1030.00");
    }

    #[test]
    fn late_interest_classifies_without_double_charging() {
        // Caso real (BD de producción): 200.000 al 10 % mensual, 1 cuota,
        // vencido el 27 nov; al 11 dic han pasado 44 días, 14 de atraso.
        let mut loan = loan("200000", "0.10");
        loan.start_date = d(2026, 10, 28);
        loan.installments = Some(1);
        let balance = pending_balance(&loan, &[], d(2026, 12, 11));
        // Interés total 44 días = 29.333,33; de él, 14 días son mora.
        assert_eq!(balance.current_interest.to_string(), "20000.00");
        assert_eq!(balance.late_interest.to_string(), "9333.33");
        assert_eq!(balance.total().to_string(), "229333.33");
        // El original (Python) muestra un único interés de 29.333,33: mismo total.
        assert_eq!(
            (balance.current_interest + balance.late_interest).to_string(),
            "29333.33"
        );
    }

    #[test]
    fn preview_allocates_late_interest_first() {
        let mut loan = loan("1000", "0.03");
        loan.installments = Some(10);
        let split = preview_payment(&loan, &[], dec("50"), d(2024, 4, 1), d(2024, 4, 1)).unwrap();
        // La mora (parte vencida del interés) se cubre primero: 50 de 61.
        assert_eq!(split.late_interest_pending.to_string(), "61.00");
        assert_eq!(split.late_interest.to_string(), "50.00");
        assert_eq!(split.interest.to_string(), "0.00");
        assert_eq!(split.capital.to_string(), "0.00");
    }

    #[test]
    fn preview_allocates_interest_then_capital_then_extra() {
        let loan = loan("1000", "0.03");
        // Saldo al 31 ene: capital 1000 + interés 30.
        let split =
            preview_payment(&loan, &[], dec("100"), d(2024, 1, 31), d(2024, 2, 15)).unwrap();
        assert_eq!(split.interest.to_string(), "30.00");
        assert_eq!(split.capital.to_string(), "70.00");
        assert_eq!(split.extra_interest.to_string(), "0.00");
        assert_eq!(split.final_balance.to_string(), "930.00");

        let split =
            preview_payment(&loan, &[], dec("2000"), d(2024, 1, 31), d(2024, 2, 15)).unwrap();
        assert_eq!(split.interest.to_string(), "30.00");
        assert_eq!(split.capital.to_string(), "1000.00");
        assert_eq!(split.extra_interest.to_string(), "970.00");
        assert_eq!(split.final_balance.to_string(), "0.00");
    }

    #[test]
    fn preview_rejects_invalid_inputs() {
        let loan = loan("1000", "0.03");
        assert_eq!(
            preview_payment(&loan, &[], dec("100"), d(2024, 3, 1), d(2024, 2, 15)),
            Err(FinancialError::FuturePaymentDate)
        );
        assert_eq!(
            preview_payment(&loan, &[], dec("0"), d(2024, 1, 15), d(2024, 2, 15)),
            Err(FinancialError::AmountMustBePositive)
        );
        assert_eq!(
            preview_payment(&loan, &[], dec("100000001"), d(2024, 1, 15), d(2024, 2, 15)),
            Err(FinancialError::AmountTooLarge)
        );
        assert_eq!(
            preview_payment(&loan, &[], dec("100"), d(2023, 12, 1), d(2024, 2, 15)),
            Err(FinancialError::BeforeLoanDate)
        );
        let mut paid = loan.clone();
        paid.status = LoanStatus::Paid;
        assert_eq!(
            preview_payment(&paid, &[], dec("100"), d(2024, 1, 15), d(2024, 2, 15)),
            Err(FinancialError::LoanNotActive)
        );
    }

    #[test]
    fn linear_payment_matches_plan_semantics() {
        // 1000 al 3% con saldo 1000 y 10 cuotas → interés 30, capital 100.
        let payment = linear_payment(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Money::parse("1000").unwrap(),
            Some(10),
            Frequency::Monthly,
        );
        assert_eq!(payment.interest.to_string(), "30.00");
        assert_eq!(payment.capital.to_string(), "100.00");
        assert_eq!(payment.total.to_string(), "130.00");

        // Sin cuotas el capital es cero.
        let payment = linear_payment(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Money::parse("1000").unwrap(),
            None,
            Frequency::Monthly,
        );
        assert_eq!(payment.capital, Money::ZERO);

        // Saldo cero → todo cero.
        let payment = linear_payment(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Money::ZERO,
            Some(10),
            Frequency::Monthly,
        );
        assert_eq!(
            payment,
            LinearPayment {
                capital: Money::ZERO,
                interest: Money::ZERO,
                total: Money::ZERO
            }
        );
    }

    #[test]
    fn total_plan_sums_installments_until_balance_zero() {
        let total = total_linear_plan(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Money::parse("1000").unwrap(),
            Some(10),
            Frequency::Monthly,
        );
        // 100 de capital por cuota: las 10 cuotas cubren el saldo y el interés
        // decrece de 30 a 3 → 165 total de interés.
        assert_eq!(total.to_string(), "1165.00");

        let without = total_linear_plan(
            Money::parse("1000").unwrap(),
            Rate::new(dec("0.03")),
            Money::parse("1000").unwrap(),
            None,
            Frequency::Monthly,
        );
        assert_eq!(without.to_string(), "1030.00");

        assert_eq!(
            total_linear_plan(
                Money::parse("1000").unwrap(),
                Rate::new(dec("0.03")),
                Money::ZERO,
                Some(10),
                Frequency::Monthly
            ),
            Money::ZERO
        );
    }

    #[test]
    fn condonation_is_clamped_to_limit() {
        assert_eq!(
            normalize_condonation_amount(None, Money::parse("10").unwrap()).unwrap(),
            Money::parse("10").unwrap()
        );
        assert_eq!(
            normalize_condonation_amount(Some(dec("99")), Money::parse("10").unwrap()).unwrap(),
            Money::parse("10").unwrap()
        );
        assert_eq!(
            normalize_condonation_amount(Some(dec("-1")), Money::parse("10").unwrap()),
            Err(FinancialError::NegativeCondonation)
        );
        assert_eq!(
            CondonationKind::parse("otro"),
            Err(FinancialError::InvalidCondonationKind)
        );
    }

    #[test]
    fn overdue_capital_handles_no_installments_and_before_first_due() {
        // Sin cuotas configuradas o fecha <= inicio -> 0.
        let mut l = loan("1000", "0.03");
        assert_eq!(overdue_capital(&l, &[], d(2024, 6, 1)), Money::ZERO);
        l.installments = Some(10);
        assert_eq!(overdue_capital(&l, &[], d(2024, 1, 1)), Money::ZERO);
        // Fecha posterior al inicio pero anterior a la primera cuota -> planned_capital == 0.
        assert_eq!(overdue_capital(&l, &[], d(2024, 1, 15)), Money::ZERO);
    }
}
