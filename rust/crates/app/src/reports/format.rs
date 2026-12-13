//! Formato de valores para los documentos: moneda es-CO, porcentajes y fechas.

use chrono::NaiveDate;
use loan_domain::money::{Money, Rate};
use rust_decimal::Decimal;
use rust_decimal::prelude::ToPrimitive;

use crate::format::format_amount;

/// Importe monetario con símbolo: `$1.234,56` o `-$1.234,56`.
pub fn money(value: Money) -> String {
    amount(value.value())
}

/// Importe monetario desde un decimal: `$1.234,56` o `-$1.234,56`.
pub fn amount(value: Decimal) -> String {
    if value.is_sign_negative() && !value.is_zero() {
        format!("-${}", format_amount(value.abs()))
    } else {
        format!("${}", format_amount(value))
    }
}

/// Importe con signo explícito para positivos: `+$1.234,56` / `-$1.234,56`.
pub fn signed(value: Money) -> String {
    if value.value().is_sign_negative() && !value.value().is_zero() {
        format!("-${}", format_amount(value.value().abs()))
    } else {
        format!("+${}", format_amount(value.value()))
    }
}

/// Importe compacto para ejes de gráficos (`$1,5M`, `$450k`, `$0`).
pub fn compact_money(value: f64) -> String {
    let neg = value < 0.0;
    let abs = value.abs();
    let prefix = if neg { "-$" } else { "$" };
    if abs >= 1_000_000_000.0 {
        format!("{prefix}{:.1}B", abs / 1_000_000_000.0).replace('.', ",")
    } else if abs >= 1_000_000.0 {
        format!("{prefix}{:.1}M", abs / 1_000_000.0).replace('.', ",")
    } else if abs >= 1_000.0 {
        format!("{prefix}{:.0}k", abs / 1_000.0)
    } else {
        format!("{prefix}{:.0}", abs)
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

/// Porcentaje con un decimal (`48,6 %`).
pub fn percent_1dp(points: f64) -> String {
    format!("{:.1} %", points).replace('.', ",")
}

/// Calcula porcentajes redondeados a 1 decimal que suman exactamente `100.0`
/// mediante el método del residuo mayor (evita sumas de 99,9 % o 100,1 %).
pub fn normalized_percentages(values: &[f64]) -> Vec<f64> {
    let positives: Vec<f64> = values
        .iter()
        .map(|v| if v.is_finite() && *v > 0.0 { *v } else { 0.0 })
        .collect();
    let total: f64 = positives.iter().sum();
    if total <= 0.0 {
        return vec![0.0; values.len()];
    }
    let exact: Vec<f64> = positives.iter().map(|v| (v / total) * 1000.0).collect();
    let mut tenths: Vec<i64> = exact.iter().map(|v| v.floor() as i64).collect();
    let mut rem = 1000 - tenths.iter().sum::<i64>();
    let mut remainders: Vec<(usize, f64)> = exact
        .iter()
        .enumerate()
        .map(|(i, v)| (i, v - v.floor()))
        .collect();
    remainders.sort_by(|a, b| b.1.total_cmp(&a.1));
    for (idx, _) in remainders {
        if rem <= 0 {
            break;
        }
        if positives[idx] > 0.0 {
            tenths[idx] += 1;
            rem -= 1;
        }
    }
    tenths.into_iter().map(|t| t as f64 / 10.0).collect()
}

/// Convierte un `Money` a `f64` seguro para longitudes de gráficos vectoriales.
pub fn money_f64(value: Money) -> f64 {
    value.value().to_f64().unwrap_or(0.0)
}

/// Fecha corta para tablas: `31/01/2024`.
pub fn date_short(date: NaiveDate) -> String {
    date.format("%d/%m/%Y").to_string()
}

/// Fecha con hora: `31/01/2024 14:05`.
pub fn datetime(value: &str) -> String {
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

/// Mes abreviado en español (`ene 2024`, `feb 2024`, …) para etiquetas.
pub fn month_short(year: i32, month: u32) -> String {
    const SHORT: [&str; 12] = [
        "ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic",
    ];
    let name = SHORT[(month.clamp(1, 12) - 1) as usize];
    format!("{name} {year}")
}

/// Formatea una clave `"YYYY-MM"` a `"ene 2024"`.
pub fn year_month_label(ym: &str) -> String {
    if let Some((y, m)) = ym.split_once('-')
        && let (Ok(year), Ok(month)) = (y.parse::<i32>(), m.parse::<u32>())
    {
        return month_short(year, month);
    }
    ym.to_string()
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

/// Etiqueta legible del tipo de movimiento / abono.
pub fn payment_kind_label(kind: &str) -> &str {
    match kind {
        "total" => "Abono total",
        "capital" => "Abono a capital",
        "interes" | "interest" => "Abono a interés",
        "mixto" | "mixed" => "Abono mixto",
        "capital_interes" => "Capital + interés",
        "condonacion" => "Condonación",
        other => other,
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
        assert_eq!(
            amount(Decimal::from_str("-3350000").unwrap()),
            "-$3.350.000,00"
        );
        assert_eq!(
            signed(Money::new(Decimal::from_str("-500").unwrap())),
            "-$500,00"
        );
        assert_eq!(percent(Decimal::from_str("3.5").unwrap()), "3,50 %");
        let date = NaiveDate::from_ymd_opt(2024, 1, 31).unwrap();
        assert_eq!(date_short(date), "31/01/2024");
        assert_eq!(date_long(date), "31 de enero de 2024");
        assert_eq!(month_short(2024, 1), "ene 2024");
    }

    #[test]
    fn normalized_percentages_always_sum_to_100() {
        let pcts = normalized_percentages(&[3_186_448.75, 100_291.74, 3_264_500.60]);
        let sum: f64 = pcts.iter().sum();
        assert!((sum - 100.0).abs() < 1e-6, "sum was {sum}");
        assert_eq!(normalized_percentages(&[0.0, 0.0]), vec![0.0, 0.0]);
    }
}
