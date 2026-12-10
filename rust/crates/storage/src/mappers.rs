//! Conversión entre filas SQLite y tipos de dominio.
//!
//! Los importes históricos están almacenados como REAL. Para no introducir
//! error binario se replica la semántica de Python `Decimal(str(float))`:
//! se usa la representación decimal más corta que round-trips.

use chrono::NaiveDate;
use loan_domain::money::{Money, Rate};
use rust_decimal::Decimal;
use rust_decimal::prelude::ToPrimitive;

use crate::error::StorageError;

/// Lee un importe REAL/INTEGER/NULL como dinero exacto.
///
/// Un valor no finito (BD corrupta) es un error de datos, nunca 0.
pub fn money_from_real(value: Option<f64>) -> rusqlite::Result<Money> {
    match value {
        None => Ok(Money::ZERO),
        Some(v) => Money::from_f64_repr(v).ok_or_else(|| {
            rusqlite::Error::FromSqlConversionFailure(
                0,
                rusqlite::types::Type::Real,
                format!("importe no finito en la base de datos: {v}").into(),
            )
        }),
    }
}

/// Lee una tasa REAL como fracción exacta (NULL → 0); no finita → error.
pub fn rate_from_real(value: Option<f64>) -> rusqlite::Result<Rate> {
    match value {
        None => Ok(Rate::ZERO),
        Some(v) => Rate::from_f64_repr(v).ok_or_else(|| {
            rusqlite::Error::FromSqlConversionFailure(
                0,
                rusqlite::types::Type::Real,
                format!("tasa no finita en la base de datos: {v}").into(),
            )
        }),
    }
}

/// Escribe un decimal exacto (tasas) como REAL sin cuantizar a centavos.
pub fn decimal_to_real(value: Decimal) -> f64 {
    use rust_decimal::prelude::ToPrimitive;
    value.to_f64().unwrap_or(0.0)
}

/// Escribe dinero como REAL para mantener compatibilidad con la BD histórica.
pub fn money_to_real(money: Money) -> f64 {
    money.value().to_f64().unwrap_or(0.0)
}
/// Lee una columna que debería ser TEXT pero que históricamente puede venir
/// como BLOB (SQLite es dinámico: p. ej. `usuarios.password_hash` en la BD de
/// producción). Acepta Text y Blob UTF-8; rechaza números.
pub fn text_from_value(value: Option<rusqlite::types::Value>) -> rusqlite::Result<Option<String>> {
    use rusqlite::types::{Type, Value};
    match value {
        None | Some(Value::Null) => Ok(None),
        Some(Value::Text(text)) => Ok(Some(text)),
        Some(Value::Blob(bytes)) => String::from_utf8(bytes).map(Some).map_err(|error| {
            rusqlite::Error::FromSqlConversionFailure(0, Type::Blob, Box::new(error))
        }),
        Some(_) => Err(rusqlite::Error::FromSqlConversionFailure(
            0,
            Type::Text,
            "se esperaba texto".into(),
        )),
    }
}

/// Parsea una fecha TEXT ISO (`YYYY-MM-DD`), aceptando también prefijos
/// datetime (`YYYY-MM-DD HH:MM:SS`).
pub fn date_from_text(value: &str) -> Result<NaiveDate, StorageError> {
    let trimmed = value.trim();
    if let Ok(date) = NaiveDate::parse_from_str(trimmed, "%Y-%m-%d") {
        return Ok(date);
    }
    let prefix = trimmed.get(..10).unwrap_or_default();
    NaiveDate::parse_from_str(prefix, "%Y-%m-%d")
        .map_err(|_| StorageError::InvalidData(format!("fecha inválida: {value}")))
}

/// Convierte un valor SQLite heterogéneo (INTEGER/REAL/TEXT vacío) a entero,
/// como hacía la conversión tolerante del sistema original.
pub fn int_from_value(value: Option<rusqlite::types::Value>) -> Option<i64> {
    use rusqlite::types::Value;
    match value? {
        Value::Integer(v) => Some(v),
        Value::Real(v) => Some(v as i64),
        Value::Text(text) => text.trim().parse().ok(),
        _ => None,
    }
}

/// Igual que [`date_from_text`] para valores opcionales; los textos vacíos o
/// en blanco se tratan como ausencia de fecha (comportamiento del original).
pub fn opt_date_from_text(value: Option<String>) -> Result<Option<NaiveDate>, StorageError> {
    match value {
        Some(text) if !text.trim().is_empty() => Ok(Some(date_from_text(&text)?)),
        _ => Ok(None),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn money_roundtrip_is_exact_for_cents() {
        for text in ["0.01", "1234.56", "99999999.99", "0.10", "0.29"] {
            let money = Money::parse(text).unwrap();
            let real = money_to_real(money);
            assert_eq!(money_from_real(Some(real)).unwrap(), money, "valor {text}");
        }
    }

    #[test]
    fn text_accepts_blob_and_rejects_numbers() {
        use rusqlite::types::Value;
        assert_eq!(
            text_from_value(Some(Value::Text("hola".into()))).unwrap(),
            Some("hola".into())
        );
        // Un hash bcrypt guardado como BLOB (caso real de producción).
        assert_eq!(
            text_from_value(Some(Value::Blob(b"$2b$12$abc".to_vec()))).unwrap(),
            Some("$2b$12$abc".into())
        );
        assert_eq!(text_from_value(None).unwrap(), None);
        assert_eq!(text_from_value(Some(Value::Null)).unwrap(), None);
        assert!(text_from_value(Some(Value::Blob(vec![0xff]))).is_err());
        assert!(text_from_value(Some(Value::Integer(7))).is_err());
    }

    #[test]
    fn non_finite_amounts_are_errors() {
        for value in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
            assert!(money_from_real(Some(value)).is_err(), "valor {value}");
        }
        assert_eq!(money_from_real(None).unwrap(), Money::ZERO);
    }

    #[test]
    fn parses_dates_with_and_without_time() {
        let expected = NaiveDate::from_ymd_opt(2024, 2, 29).unwrap();
        // Formatos que puede contener una BD histórica: fecha ISO, datetime
        // de SQLite (espacio o T) y datetime con zona.
        for text in [
            "2024-02-29",
            "2024-02-29 10:30:00",
            "2024-02-29T10:30:00",
            "2024-02-29 10:30:00.123456",
            "2024-02-29 10:30:00+00:00",
            "  2024-02-29  ",
        ] {
            assert_eq!(date_from_text(text).unwrap(), expected, "valor {text:?}");
        }
        // Basura o fecha imposible: error explícito (como el strptime de
        // Python, que también fallaba), nunca una fecha inventada.
        assert!(date_from_text("no-es-fecha").is_err());
        assert!(date_from_text("2024-13-01").is_err());
        assert!(date_from_text("").is_err());
        // En columnas opcionales, el texto vacío significa "sin fecha".
        assert_eq!(opt_date_from_text(Some("  ".into())).unwrap(), None);
        assert!(opt_date_from_text(Some("basura".into())).is_err());
    }

    #[test]
    fn rate_conversions_reject_non_finite() {
        assert_eq!(rate_from_real(None).unwrap(), Rate::ZERO);
        assert_eq!(
            rate_from_real(Some(0.03)).unwrap().value().to_string(),
            "0.03"
        );
        assert!(rate_from_real(Some(f64::NAN)).is_err());
        assert!(rate_from_real(Some(f64::INFINITY)).is_err());
        assert!(money_from_real(Some(f64::NAN)).is_err());
    }

    #[test]
    fn int_from_value_accepts_mixed_sqlite_types() {
        use rusqlite::types::Value;
        assert_eq!(int_from_value(Some(Value::Integer(7))), Some(7));
        assert_eq!(int_from_value(Some(Value::Real(2.9))), Some(2));
        assert_eq!(int_from_value(Some(Value::Text(" 12 ".into()))), Some(12));
        assert_eq!(int_from_value(Some(Value::Text("x".into()))), None);
        assert_eq!(int_from_value(Some(Value::Null)), None);
        assert_eq!(int_from_value(Some(Value::Blob(vec![1]))), None);
        assert_eq!(int_from_value(None), None);
    }

    #[test]
    fn text_from_value_handles_blobs_and_rejects_numbers() {
        use rusqlite::types::Value;
        assert_eq!(
            text_from_value(Some(Value::Text("ok".into()))).unwrap(),
            Some("ok".into())
        );
        assert_eq!(
            text_from_value(Some(Value::Blob(b"ok".to_vec()))).unwrap(),
            Some("ok".into())
        );
        assert_eq!(text_from_value(None).unwrap(), None);
        assert!(text_from_value(Some(Value::Blob(vec![0xff]))).is_err());
        assert!(text_from_value(Some(Value::Integer(1))).is_err());
    }
}
