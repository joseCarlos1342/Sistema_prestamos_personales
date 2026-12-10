//! Semántica de fechas financieras, equivalente al sistema original.
//!
//! El original usa `dateutil.relativedelta(months=1)` (o el helper
//! `_sumar_meses`) para frecuencias mensuales: conserva el día del mes y lo
//! recorta al último día válido si el mes destino es más corto (31 ene →
//! 28/29 feb). `chrono::NaiveDate::checked_add_months` se comporta igual.

use chrono::{Datelike, Months, NaiveDate};

use crate::entities::Frequency;

/// Suma (o resta) meses recortando al último día válido del mes destino.
pub fn add_months(base: NaiveDate, months: i32) -> NaiveDate {
    if months == 0 {
        return base;
    }
    let result = if months > 0 {
        base.checked_add_months(Months::new(months as u32))
    } else {
        base.checked_sub_months(Months::new(months.unsigned_abs()))
    };
    result.unwrap_or(base)
}

/// Próxima fecha de pago esperada a partir de la última.
pub fn next_payment_date(last: NaiveDate, frequency: Frequency) -> NaiveDate {
    match frequency {
        Frequency::Monthly => add_months(last, 1),
        other => last + chrono::Duration::days(other.period_days()),
    }
}

/// Siguiente vencimiento contractual de un préstamo:
/// - si hay último pago → un período después;
/// - si no, el primer vencimiento acordado si existe;
/// - si no, un período desde el otorgamiento.
pub fn next_due_date(
    loan_start: NaiveDate,
    first_payment: Option<NaiveDate>,
    last_payment: Option<NaiveDate>,
    frequency: Frequency,
) -> NaiveDate {
    if let Some(last) = last_payment {
        return next_payment_date(last, frequency);
    }
    if let Some(first) = first_payment {
        return first;
    }
    loan_start + chrono::Duration::days(frequency.period_days())
}

/// Días de atraso desde el siguiente vencimiento contractual (nunca negativo).
pub fn days_overdue(
    loan_start: NaiveDate,
    first_payment: Option<NaiveDate>,
    last_payment: Option<NaiveDate>,
    frequency: Frequency,
    reference: NaiveDate,
) -> u32 {
    let due = next_due_date(loan_start, first_payment, last_payment, frequency);
    (reference - due).num_days().max(0) as u32
}

/// Períodos completos transcurridos entre dos fechas.
pub fn periods_elapsed(start: NaiveDate, end: NaiveDate, frequency: Frequency) -> i64 {
    let days = (end - start).num_days();
    (days / frequency.period_days()).max(0)
}

/// Último día del mes de una fecha dada.
pub fn last_day_of_month(date: NaiveDate) -> NaiveDate {
    let (year, month) = (date.year(), date.month());
    let first_next = if month == 12 {
        NaiveDate::from_ymd_opt(year + 1, 1, 1)
    } else {
        NaiveDate::from_ymd_opt(year, month + 1, 1)
    }
    .unwrap_or(date);
    first_next - chrono::Duration::days(1)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(y: i32, m: u32, day: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, day).unwrap()
    }

    #[test]
    fn add_months_clamps_to_month_end() {
        assert_eq!(add_months(d(2024, 1, 31), 1), d(2024, 2, 29)); // bisiesto
        assert_eq!(add_months(d(2023, 1, 31), 1), d(2023, 2, 28));
        assert_eq!(add_months(d(2024, 3, 15), 1), d(2024, 4, 15));
        assert_eq!(add_months(d(2024, 1, 15), -1), d(2023, 12, 15));
    }

    #[test]
    fn next_due_date_precedence() {
        let start = d(2024, 1, 10);
        let first = d(2024, 2, 10);
        let last = d(2024, 3, 12);
        assert_eq!(
            next_due_date(start, Some(first), Some(last), Frequency::Monthly),
            d(2024, 4, 12)
        );
        assert_eq!(
            next_due_date(start, Some(first), None, Frequency::Monthly),
            first
        );
        assert_eq!(
            next_due_date(start, None, None, Frequency::Monthly),
            d(2024, 2, 9)
        );
    }

    #[test]
    fn overdue_is_never_negative() {
        let start = d(2024, 1, 1);
        assert_eq!(
            days_overdue(start, None, None, Frequency::Monthly, d(2024, 1, 15)),
            0
        );
        assert_eq!(
            days_overdue(start, None, None, Frequency::Monthly, d(2024, 3, 1)),
            30 // vence el 31 ene; 2024 es bisiesto: 29 días a feb 29 + 1 = 30
        );
    }

    #[test]
    fn periods_elapsed_floor_division() {
        assert_eq!(
            periods_elapsed(d(2024, 1, 1), d(2024, 3, 1), Frequency::Monthly),
            2
        );
        assert_eq!(
            periods_elapsed(d(2024, 3, 1), d(2024, 1, 1), Frequency::Monthly),
            0
        );
        assert_eq!(
            periods_elapsed(d(2024, 1, 1), d(2024, 1, 20), Frequency::Biweekly),
            1
        );
    }

    #[test]
    fn last_day_of_month_works() {
        assert_eq!(last_day_of_month(d(2024, 2, 5)), d(2024, 2, 29));
        assert_eq!(last_day_of_month(d(2023, 12, 31)), d(2023, 12, 31));
    }
}
