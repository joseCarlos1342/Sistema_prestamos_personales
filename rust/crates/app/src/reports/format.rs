//! Formato de valores para los documentos: moneda es-CO, porcentajes y fechas.

use chrono::NaiveDate;
use loan_domain::money::{Money, Rate};
use rust_decimal::Decimal;

use crate::format::format_amount;

/// Importe monetario con símbolo: `$1.234,56`.
pub fn money(value: Money) -> String {
    format!("${}", format_amount(value.value()))
}

/// Importe monetario desde un decimal.
pub fn amount(value: Decimal) -> String {
    format!("${}", format_amount(value))
}

/// Importe con signo explícito para positivos: `+$1.234,56`.
pub fn signed(value: Money) -> String {
    if value.value().is_sign_negative() {
        format!("-${}", format_amount(value.value().abs()))
    } else {
        format!("+${}", format_amount(value.value()))
    }
}

/// Tasa como porcentaje con dos decimales: `3,00 %`.
pub fn rate_percent(rate: Rate) -> String {
    percent(rate.value() * Decimal::ONE_HUNDRED)
}

/// Porcentaje ya expresado en puntos (3.5 → `3,50 %`).
pub fn percent(points: Decimal) -> String {
    format!("{} %", format_amount(points))
}

/// Fecha corta para tablas: `31/01/2024`.
pub fn date_short(date: NaiveDate) -> String {
    date.format("%d/%m/%Y").to_string()
}

/// Fecha con hora: `31/01/2024 14:05`.
pub fn datetime(value: &str) -> String {
    // La entrada llega como `YYYY-MM-DD HH:MM`.
    chrono::NaiveDateTime::parse_from_str(value, "%Y-%m-%d %H:%M")
        .map(|parsed| parsed.format("%d/%m/%Y %H:%M").to_string())
        .unwrap_or_else(|_| value.to_string())
}

/// Texto de fecha almacenado en ISO (`YYYY-MM-DD`) presentado como
/// `dd/mm/yyyy`; si no es ISO se conserva tal cual (dato trazable).
pub fn date_text(value: &str) -> String {
    NaiveDate::parse_from_str(value.trim(), "%Y-%m-%d")
        .map(date_short)
        .unwrap_or_else(|_| value.to_string())
}

const MONTHS: [&str; 12] = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
];

/// Fecha larga en español: `31 de enero de 2024`.
pub fn date_long(date: NaiveDate) -> String {
    use chrono::Datelike;
    format!(
        "{} de {} de {}",
        date.day(),
        MONTHS[date.month0() as usize],
        date.year()
    )
}

/// Mes abreviado en español (`ene`, `feb`, …) para etiquetas de gráficos.
pub fn month_short(year: i32, month: u32) -> String {
    const SHORT: [&str; 12] = [
        "ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic",
    ];
    let name = SHORT[(month.clamp(1, 12) - 1) as usize];
    format!("{name} {year}")
}

/// Etiqueta legible de una frecuencia de pago.
pub fn frequency_label(frequency: loan_domain::entities::Frequency) -> &'static str {
    match frequency {
        loan_domain::entities::Frequency::Monthly => "Mensual",
        loan_domain::entities::Frequency::Biweekly => "Quincenal",
        loan_domain::entities::Frequency::Weekly => "Semanal",
        loan_domain::entities::Frequency::Daily => "Diaria",
    }
}

/// Etiqueta legible del estado de un préstamo.
pub fn loan_status_label(status: loan_domain::entities::LoanStatus) -> &'static str {
    use loan_domain::entities::LoanStatus::*;
    match status {
        Active => "Activo",
        Paid => "Pagado",
        Refinanced => "Refinanciado",
        Consolidated => "Consolidado",
        Annulled => "Anulado",
        Unknown => "Desconocido",
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use rust_decimal::Decimal;
    use std::str::FromStr;

    #[test]
    fn formats_money_and_dates() {
        assert_eq!(money(Money::parse("1234.5").unwrap()), "$1.234,50");
        assert_eq!(percent(Decimal::from_str("3.5").unwrap()), "3,50 %");
        let date = NaiveDate::from_ymd_opt(2024, 1, 31).unwrap();
        assert_eq!(date_short(date), "31/01/2024");
        assert_eq!(date_long(date), "31 de enero de 2024");
        assert_eq!(month_short(2024, 1), "ene 2024");
    }
}
