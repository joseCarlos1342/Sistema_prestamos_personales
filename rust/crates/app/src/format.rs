//! Formato de importes para textos y recibos.

use rust_decimal::{Decimal, RoundingStrategy};

/// Formatea un importe con separador de miles y 2 decimales en convención
/// es-CO: `1234.5` → `"1.234,50"`.
pub fn format_amount(value: Decimal) -> String {
    let rounded = value.round_dp_with_strategy(2, RoundingStrategy::MidpointAwayFromZero);
    let negative = rounded.is_sign_negative() && !rounded.is_zero();
    let abs = rounded.abs();
    let text = abs.to_string();
    let (integer, fraction) = match text.split_once('.') {
        Some((integer, fraction)) => (integer.to_string(), fraction.to_string()),
        None => (text, String::new()),
    };
    let mut grouped = String::new();
    for (index, ch) in integer.chars().enumerate() {
        if index > 0 && (integer.len() - index) % 3 == 0 {
            grouped.push('.');
        }
        grouped.push(ch);
    }
    let mut fraction = fraction;
    while fraction.len() < 2 {
        fraction.push('0');
    }
    let sign = if negative { "-" } else { "" };
    format!("{sign}{grouped},{fraction}")
}

/// Interpreta un importe escrito por una persona: admite `$`, espacios y
/// ambos separadores (`1.234,56` y `1,234.56`), usando el último como decimal.
pub fn parse_amount(input: &str) -> Option<Decimal> {
    let cleaned: String = input
        .chars()
        .filter(|ch| !ch.is_whitespace() && *ch != '$')
        .collect();
    if cleaned.is_empty() {
        return None;
    }
    let normalized = match (cleaned.rfind('.'), cleaned.rfind(',')) {
        (Some(dot), Some(comma)) if dot > comma => cleaned.replace(',', ""),
        (Some(_), Some(_)) => cleaned.replace('.', "").replace(',', "."),
        (None, Some(_)) => cleaned.replace(',', "."),
        _ => cleaned,
    };
    Decimal::from_str_exact(&normalized).ok()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::str::FromStr;

    #[test]
    fn formats_like_python() {
        assert_eq!(format_amount(Decimal::from(0)), "0,00");
        assert_eq!(format_amount(Decimal::from(5)), "5,00");
        assert_eq!(
            format_amount(Decimal::from_str("1234.5").unwrap()),
            "1.234,50"
        );
        assert_eq!(
            format_amount(Decimal::from_str("1234567.891").unwrap()),
            "1.234.567,89"
        );
        assert_eq!(
            format_amount(Decimal::from_str("-1234.565").unwrap()),
            "-1.234,57"
        );
    }

    #[test]
    fn parses_both_separator_conventions() {
        let dec = |text: &str| parse_amount(text).unwrap();
        assert_eq!(dec("1234.56"), Decimal::from_str("1234.56").unwrap());
        assert_eq!(dec("1.234,56"), Decimal::from_str("1234.56").unwrap());
        assert_eq!(dec("1,234.56"), Decimal::from_str("1234.56").unwrap());
        assert_eq!(dec("$ 2.500"), Decimal::from_str("2.500").unwrap());
        assert_eq!(dec("99,5"), Decimal::from_str("99.5").unwrap());
        assert_eq!(dec("-10.000,25"), Decimal::from_str("-10000.25").unwrap());
        assert_eq!(parse_amount(""), None);
        assert_eq!(parse_amount("abc"), None);
    }
}
