//! Tablas de amortización: sistema lineal (capital constante) y francés
//! (cuota fija), equivalentes a `FinancialService.generar_tabla_amortizacion`.

use chrono::NaiveDate;
use rust_decimal::Decimal;
use rust_decimal::MathematicalOps;

use crate::dates::add_months;
use crate::entities::Frequency;
use crate::money::{Money, Rate};

/// Sistema de amortización.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AmortizationKind {
    /// Capital constante por período.
    Linear,
    /// Cuota fija (sistema francés).
    French,
}

/// Parámetros de una tabla de amortización.
#[derive(Debug, Clone)]
pub struct AmortizationRequest {
    pub amount: Money,
    pub monthly_rate: Rate,
    pub installments: u32,
    pub start: NaiveDate,
    pub frequency: Frequency,
    pub kind: AmortizationKind,
    pub first_payment: Option<NaiveDate>,
    pub initial_balance: Option<Money>,
    pub capital_per_period: Option<Money>,
}

impl AmortizationRequest {
    pub fn new(amount: Money, monthly_rate: Rate, installments: u32, start: NaiveDate) -> Self {
        Self {
            amount,
            monthly_rate,
            installments,
            start,
            frequency: Frequency::Monthly,
            kind: AmortizationKind::Linear,
            first_payment: None,
            initial_balance: None,
            capital_per_period: None,
        }
    }
}

/// Fila de la tabla de amortización.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct AmortizationRow {
    pub number: u32,
    pub date: NaiveDate,
    pub installment: Money,
    pub capital: Money,
    pub interest: Money,
    pub balance: Money,
}

/// Cuota fija del sistema francés:
/// `C = P * r(1+r)^n / ((1+r)^n - 1)`.
pub fn fixed_installment(
    amount: Money,
    monthly_rate: Rate,
    installments: u32,
    frequency: Frequency,
) -> Money {
    if installments == 0 {
        return Money::ZERO;
    }
    let period_rate = monthly_rate.period_rate(frequency.period_days());
    if period_rate.is_zero() {
        return Money::new(amount.value() / Decimal::from(installments));
    }
    let factor = (Decimal::ONE + period_rate).powi(i64::from(installments));
    let installment = amount.value() * (period_rate * factor) / (factor - Decimal::ONE);
    Money::new(installment)
}

/// Genera la tabla de amortización.
pub fn table(request: &AmortizationRequest) -> Vec<AmortizationRow> {
    if request.installments == 0 {
        return Vec::new();
    }

    let period_days = request.frequency.period_days();
    let period_rate = request.monthly_rate.period_rate(period_days);
    let mut balance = request.initial_balance.unwrap_or(request.amount).value();

    let fixed = match request.kind {
        AmortizationKind::French => Some(fixed_installment(
            request.amount,
            request.monthly_rate,
            request.installments,
            request.frequency,
        )),
        AmortizationKind::Linear => None,
    };
    let capital_per_period = match fixed {
        Some(_) => Money::ZERO,
        None => request.capital_per_period.unwrap_or(Money::new(
            request.amount.value() / Decimal::from(request.installments),
        )),
    };

    let mut rows = Vec::with_capacity(request.installments as usize);
    for i in 1..=request.installments {
        let date = payment_date(request, i);
        let interest = Money::new(balance * period_rate);

        let (capital, installment) = match fixed {
            Some(fixed) => {
                if i == request.installments {
                    (Money::new(balance), Money::new(balance) + interest)
                } else {
                    (fixed - interest, fixed)
                }
            }
            None => {
                let capital = if i == request.installments {
                    Money::new(balance)
                } else {
                    capital_per_period
                };
                (capital, capital + interest)
            }
        };

        balance -= capital.value();
        rows.push(AmortizationRow {
            number: i,
            date,
            installment,
            capital,
            interest,
            balance: Money::new(balance.max(Decimal::ZERO)),
        });
    }
    rows
}

fn payment_date(request: &AmortizationRequest, i: u32) -> NaiveDate {
    let days = request.frequency.period_days();
    match request.first_payment {
        Some(first) => {
            if request.frequency == Frequency::Monthly {
                add_months(first, (i - 1) as i32)
            } else {
                first + chrono::Duration::days(days * i64::from(i - 1))
            }
        }
        None => {
            if request.frequency == Frequency::Monthly {
                add_months(request.start, i as i32)
            } else {
                request.start + chrono::Duration::days(days * i64::from(i))
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use rust_decimal::Decimal;
    use std::str::FromStr;

    fn d(y: i32, m: u32, day: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, day).unwrap()
    }

    fn rate(s: &str) -> Rate {
        Rate::new(Decimal::from_str(s).unwrap())
    }

    #[test]
    fn linear_table_pays_constant_capital() {
        let mut request = AmortizationRequest::new(
            Money::parse("1000").unwrap(),
            rate("0.03"),
            4,
            d(2024, 1, 1),
        );
        request.first_payment = Some(d(2024, 2, 1));
        let rows = table(&request);
        assert_eq!(rows.len(), 4);
        assert_eq!(rows[0].capital.to_string(), "250.00");
        assert_eq!(rows[0].interest.to_string(), "30.00");
        assert_eq!(rows[0].installment.to_string(), "280.00");
        // La última fila liquida el saldo exacto.
        assert_eq!(rows[3].capital.to_string(), "250.00");
        assert_eq!(rows[3].balance.to_string(), "0.00");
        assert_eq!(rows[0].date, d(2024, 2, 1));
        assert_eq!(rows[3].date, d(2024, 5, 1));
    }

    #[test]
    fn french_table_pays_constant_installment() {
        let mut request = AmortizationRequest::new(
            Money::parse("1000").unwrap(),
            rate("0.03"),
            4,
            d(2024, 1, 1),
        );
        request.kind = AmortizationKind::French;
        request.first_payment = Some(d(2024, 2, 1));
        let rows = table(&request);
        assert_eq!(rows.len(), 4);
        // Cuota francesa ~ 269.03 para 1000 al 3% en 4 períodos.
        for row in &rows[..3] {
            assert_eq!(row.installment.to_string(), rows[0].installment.to_string());
        }
        // La última fila liquida el saldo.
        assert_eq!(rows[3].balance.to_string(), "0.00");
        // Interés decreciente, capital creciente.
        assert!(rows[0].interest > rows[3].interest);
        assert!(rows[0].capital < rows[3].capital);
    }

    #[test]
    fn zero_installments_returns_empty() {
        let request = AmortizationRequest::new(
            Money::parse("1000").unwrap(),
            rate("0.03"),
            0,
            d(2024, 1, 1),
        );
        assert!(table(&request).is_empty());
    }

    #[test]
    fn zero_rate_fixed_installment_divides_amount() {
        let installment = fixed_installment(
            Money::parse("1000").unwrap(),
            Rate::ZERO,
            4,
            Frequency::Monthly,
        );
        assert_eq!(installment.to_string(), "250.00");
    }

    #[test]
    fn zero_installments_fixed_installment_is_zero() {
        let installment = fixed_installment(
            Money::parse("1000").unwrap(),
            rate("0.03"),
            0,
            Frequency::Monthly,
        );
        assert_eq!(installment, Money::ZERO);
    }

    #[test]
    fn biweekly_dates_advance_fifteen_days() {
        let mut request = AmortizationRequest::new(
            Money::parse("1000").unwrap(),
            rate("0.03"),
            3,
            d(2024, 1, 1),
        );
        request.frequency = Frequency::Biweekly;
        request.first_payment = Some(d(2024, 1, 15));
        let rows = table(&request);
        assert_eq!(rows[0].date, d(2024, 1, 15));
        assert_eq!(rows[1].date, d(2024, 1, 30));
        assert_eq!(rows[2].date, d(2024, 2, 14));
    }
}
