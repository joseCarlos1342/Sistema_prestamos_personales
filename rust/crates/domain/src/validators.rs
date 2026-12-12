//! Validadores de entrada y de entidades, equivalentes a
//! `app/domain/validators.py`.
//!
//! Los textos de error se conservan en español porque alimentan la UI.

use chrono::NaiveDate;
use rust_decimal::Decimal;
use thiserror::Error;

use crate::entities::{Frequency, PaymentKind};
use crate::money::{Money, quantize_cent};

/// Error de validación con mensaje apto para UI.
#[derive(Debug, Error, PartialEq, Eq)]
pub enum ValidationError {
    #[error("El nombre es requerido")]
    NameRequired,
    #[error("Nombre inválido. Solo letras y espacios, 2-100 caracteres")]
    InvalidName,
    #[error("El monto es requerido")]
    AmountRequired,
    #[error("El monto debe ser mayor a 0")]
    AmountPositive,
    #[error("El monto es demasiado grande")]
    AmountTooLarge,
    #[error("Formato de monto inválido")]
    InvalidAmount,
    #[error("La tasa de interés es requerida")]
    RateRequired,
    #[error("La tasa de interés no puede ser negativa")]
    NegativeRate,
    #[error("La tasa de interés no puede superar 100%")]
    RateAboveHundred,
    #[error("La fecha es requerida")]
    DateRequired,
    #[error("Formato de fecha inválido (debe ser YYYY-MM-DD)")]
    InvalidDate,
    #[error("El nombre de usuario es requerido")]
    UsernameRequired,
    #[error("Usuario inválido. Solo letras, números y _, 3-30 caracteres")]
    InvalidUsername,
    #[error("La contraseña es requerida")]
    PasswordRequired,
    #[error("Contraseña debe tener entre 12 y 72 caracteres")]
    InvalidPasswordLength,
    #[error("Contraseña debe contener letras y números")]
    WeakPassword,
    #[error("La frecuencia de pago es requerida")]
    FrequencyRequired,
    #[error("Frecuencia inválida. Opciones: mensual, quincenal")]
    InvalidFrequency,
    #[error("El monto del préstamo debe ser mayor a cero")]
    LoanAmountPositive,
    #[error("El monto del préstamo debe ser al menos $100")]
    LoanAmountTooSmall,
    #[error("El monto del préstamo no puede exceder $10,000,000")]
    LoanAmountTooLarge,
    #[error("El número de cuotas debe ser mayor a cero")]
    InstallmentsPositive,
    #[error("El número de cuotas no puede exceder 360 (30 años)")]
    InstallmentsTooMany,
    #[error("El nombre del cliente es requerido")]
    ClientNameRequired,
    #[error("El nombre del cliente debe tener al menos 2 caracteres")]
    ClientNameTooShort,
    #[error("El nombre del cliente no puede exceder 100 caracteres")]
    ClientNameTooLong,
    #[error("Nombre inválido. Solo letras y espacios, 2-100 caracteres")]
    ClientNameInvalid,
    #[error("El monto del abono debe ser mayor a cero")]
    PaymentAmountPositive,
    #[error("El monto del abono debe ser al menos $0.01")]
    PaymentAmountTooSmall,
    #[error("El monto del abono no puede exceder $100,000,000")]
    PaymentAmountTooLarge,
    #[error("El tipo de abono es requerido")]
    PaymentTypeRequired,
    #[error("Tipo de abono inválido. Debe ser uno de: total, capital_interes, capital, interes")]
    InvalidPaymentType,
}

// =============================================================================
// SANEAMIENTO
// =============================================================================

/// Equivalente a `html.escape(text, quote=True)` de Python seguido de
/// truncado y eliminación de caracteres de control.
pub fn sanitize_string(value: &str, max_length: usize) -> String {
    if value.is_empty() {
        return String::new();
    }
    let trimmed = value.trim();
    let escaped = html_escape(trimmed);
    escaped
        .chars()
        .take(max_length)
        .filter(|c| (*c as u32) >= 32 || matches!(c, '\t' | '\n' | '\r'))
        .collect()
}

/// Escapa `& < > " '` igual que `html.escape(quote=True)`.
pub fn html_escape(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for c in text.chars() {
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&#x27;"),
            other => out.push(other),
        }
    }
    out
}

// =============================================================================
// VALIDADORES DE ENTRADA
// =============================================================================

fn is_name_char(c: char) -> bool {
    c.is_ascii_alphabetic()
        || matches!(
            c,
            'á' | 'é' | 'í' | 'ó' | 'ú' | 'ü' | 'ñ' | 'Á' | 'É' | 'Í' | 'Ó' | 'Ú' | 'Ü' | 'Ñ'
        )
        || c.is_whitespace()
        || matches!(c, '.' | ',' | '-')
}

/// Valida un nombre de persona (tras sanear).
pub fn validate_person_name(name: &str) -> Result<String, ValidationError> {
    if name.trim().is_empty() {
        return Err(ValidationError::NameRequired);
    }
    let clean = sanitize_string(name, 100);
    let len = clean.chars().count();
    if !(2..=100).contains(&len) || !clean.chars().all(is_name_char) {
        return Err(ValidationError::InvalidName);
    }
    Ok(clean)
}

/// Valida un monto monetario genérico: > 0 y <= 999,999,999.99.
pub fn validate_amount(amount: Decimal) -> Result<Money, ValidationError> {
    if amount <= Decimal::ZERO {
        return Err(ValidationError::AmountPositive);
    }
    if amount > Decimal::new(99_999_999_999, 2) {
        return Err(ValidationError::AmountTooLarge);
    }
    Ok(Money::new(amount))
}

/// Valida una tasa expresada en porcentaje (0–100).
pub fn validate_interest_percent(rate: Decimal) -> Result<Decimal, ValidationError> {
    if rate < Decimal::ZERO {
        return Err(ValidationError::NegativeRate);
    }
    if rate > Decimal::ONE_HUNDRED {
        return Err(ValidationError::RateAboveHundred);
    }
    Ok(rate)
}

/// Valida y parsea una fecha ISO `YYYY-MM-DD`.
pub fn validate_date(value: &str) -> Result<NaiveDate, ValidationError> {
    if value.trim().is_empty() {
        return Err(ValidationError::DateRequired);
    }
    NaiveDate::parse_from_str(value.trim(), "%Y-%m-%d").map_err(|_| ValidationError::InvalidDate)
}

/// Valida un username (tras sanear y pasar a minúsculas).
pub fn validate_username(username: &str) -> Result<String, ValidationError> {
    if username.trim().is_empty() {
        return Err(ValidationError::UsernameRequired);
    }
    let clean = sanitize_string(username, 30).to_lowercase();
    let len = clean.chars().count();
    let valid = clean.chars().all(|c| c.is_ascii_alphanumeric() || c == '_');
    if !(3..=30).contains(&len) || !valid {
        return Err(ValidationError::InvalidUsername);
    }
    Ok(clean)
}

/// Valida una contraseña: 8–128 caracteres, con letras y números.
pub fn validate_password(password: &str) -> Result<String, ValidationError> {
    if password.is_empty() {
        return Err(ValidationError::PasswordRequired);
    }
    let len = password.chars().count();
    // 72 bytes es el límite real de bcrypt: más allá se truncaría en silencio
    // y dos contraseñas distintas serían equivalentes (SEC-06).
    if !(12..=72).contains(&len) || password.len() > 72 {
        return Err(ValidationError::InvalidPasswordLength);
    }
    let has_alpha = password.chars().any(|c| c.is_alphabetic());
    let has_digit = password.chars().any(|c| c.is_ascii_digit());
    if !(has_alpha && has_digit) {
        return Err(ValidationError::WeakPassword);
    }
    Ok(password.to_string())
}

/// Valida una frecuencia de pago admitida.
pub fn validate_frequency(frequency: &str) -> Result<Frequency, ValidationError> {
    if frequency.trim().is_empty() {
        return Err(ValidationError::FrequencyRequired);
    }
    match frequency.trim().to_lowercase().as_str() {
        "mensual" => Ok(Frequency::Monthly),
        "quincenal" => Ok(Frequency::Biweekly),
        _ => Err(ValidationError::InvalidFrequency),
    }
}

// =============================================================================
// VALIDADORES DE NEGOCIO
// =============================================================================

/// Monto de préstamo: [$100, $10,000,000].
pub fn validate_loan_amount(amount: Decimal) -> Result<Money, ValidationError> {
    if amount <= Decimal::ZERO {
        return Err(ValidationError::LoanAmountPositive);
    }
    if amount < Decimal::ONE_HUNDRED {
        return Err(ValidationError::LoanAmountTooSmall);
    }
    if amount > Decimal::from(10_000_000) {
        return Err(ValidationError::LoanAmountTooLarge);
    }
    Ok(Money::new(amount))
}

/// Tasa de interés en porcentaje: [0, 100].
pub fn validate_loan_interest(rate: Decimal) -> Result<Decimal, ValidationError> {
    if rate < Decimal::ZERO {
        return Err(ValidationError::NegativeRate);
    }
    if rate > Decimal::ONE_HUNDRED {
        return Err(ValidationError::RateAboveHundred);
    }
    Ok(rate)
}

/// Número de cuotas opcional: 1–360 (None si no se especifica).
pub fn validate_installments(value: Option<i64>) -> Result<Option<u32>, ValidationError> {
    let Some(value) = value else {
        return Ok(None);
    };
    if value <= 0 {
        return Err(ValidationError::InstallmentsPositive);
    }
    if value > 360 {
        return Err(ValidationError::InstallmentsTooMany);
    }
    Ok(Some(value as u32))
}

/// Nombre de cliente: 2–200 caracteres tras recortar.
pub fn validate_client_name(name: &str) -> Result<String, ValidationError> {
    let trimmed = name.trim();
    if trimmed.is_empty() {
        return Err(ValidationError::ClientNameRequired);
    }
    let len = trimmed.chars().count();
    if len < 2 {
        return Err(ValidationError::ClientNameTooShort);
    }
    if len > 100 {
        return Err(ValidationError::ClientNameTooLong);
    }
    // Misma regla que el sistema original (`validate_nombre`): letras,
    // espacios y `.`, `,`, `-`. Rechaza dígitos y símbolos raros.
    let valid = trimmed
        .chars()
        .all(|c| c.is_alphabetic() || c.is_whitespace() || matches!(c, '.' | ',' | '-'));
    if !valid {
        return Err(ValidationError::ClientNameInvalid);
    }
    Ok(trimmed.to_string())
}

/// Monto de abono: >= $0.01 y <= $100,000,000.
pub fn validate_payment_amount(amount: Decimal) -> Result<Money, ValidationError> {
    if amount <= Decimal::ZERO {
        return Err(ValidationError::PaymentAmountPositive);
    }
    let amount = Money::new(amount);
    if amount.value() < Decimal::new(1, 2) {
        return Err(ValidationError::PaymentAmountTooSmall);
    }
    if amount.value() > Decimal::from(100_000_000) {
        return Err(ValidationError::PaymentAmountTooLarge);
    }
    Ok(amount)
}

/// Tipo de abono admitido manualmente.
pub fn validate_payment_type(value: &str) -> Result<PaymentKind, ValidationError> {
    if value.trim().is_empty() {
        return Err(ValidationError::PaymentTypeRequired);
    }
    match value.trim().to_lowercase().as_str() {
        "total" => Ok(PaymentKind::Total),
        "capital_interes" => Ok(PaymentKind::CapitalInterest),
        "capital" => Ok(PaymentKind::Capital),
        "interes" => Ok(PaymentKind::Interest),
        _ => Err(ValidationError::InvalidPaymentType),
    }
}

/// Cuantiza a centavos (expuesto para formularios web).
pub fn to_cent(value: Decimal) -> Decimal {
    quantize_cent(value)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::str::FromStr;

    fn dec(s: &str) -> Decimal {
        Decimal::from_str(s).unwrap()
    }

    #[test]
    fn escapes_like_python_html_escape() {
        assert_eq!(
            html_escape("<b>\"x\" & 'y'</b>"),
            "&lt;b&gt;&quot;x&quot; &amp; &#x27;y&#x27;&lt;/b&gt;"
        );
    }

    #[test]
    fn sanitize_trims_and_limits() {
        assert_eq!(sanitize_string("  hola  ", 100), "hola");
        assert_eq!(sanitize_string("abcdef", 3), "abc");
        assert_eq!(sanitize_string("a\u{0}b", 10), "ab");
    }

    #[test]
    fn person_names_accept_accents() {
        assert_eq!(validate_person_name("José Ángel").unwrap(), "José Ángel");
        assert_eq!(validate_person_name("a"), Err(ValidationError::InvalidName));
        assert_eq!(
            validate_person_name("Ana <script>"),
            Err(ValidationError::InvalidName)
        );
        assert_eq!(
            validate_person_name("   "),
            Err(ValidationError::NameRequired)
        );
    }

    #[test]
    fn amount_limits() {
        assert_eq!(
            validate_amount(dec("0")),
            Err(ValidationError::AmountPositive)
        );
        assert_eq!(
            validate_amount(dec("1000000000")),
            Err(ValidationError::AmountTooLarge)
        );
        assert_eq!(validate_amount(dec("10.5")).unwrap().to_string(), "10.50");
    }

    #[test]
    fn interest_percent_limits() {
        assert_eq!(
            validate_interest_percent(dec("101")),
            Err(ValidationError::RateAboveHundred)
        );
        assert_eq!(
            validate_interest_percent(dec("-1")),
            Err(ValidationError::NegativeRate)
        );
        assert_eq!(validate_interest_percent(dec("3")).unwrap(), dec("3"));
    }

    #[test]
    fn dates_are_iso_and_real() {
        assert_eq!(
            validate_date("2024-02-29").unwrap(),
            NaiveDate::from_ymd_opt(2024, 2, 29).unwrap()
        );
        assert_eq!(
            validate_date("2023-02-29"),
            Err(ValidationError::InvalidDate)
        );
        assert_eq!(validate_date(""), Err(ValidationError::DateRequired));
    }

    #[test]
    fn usernames_are_normalized() {
        assert_eq!(validate_username("  Admin_1 ").unwrap(), "admin_1");
        assert_eq!(
            validate_username("ab"),
            Err(ValidationError::InvalidUsername)
        );
        assert_eq!(
            validate_username("a b"),
            Err(ValidationError::InvalidUsername)
        );
    }

    #[test]
    fn passwords_require_alpha_and_digit() {
        assert!(validate_password("abc123456789").is_ok());
        assert_eq!(
            validate_password("abcdefghijkl"),
            Err(ValidationError::WeakPassword)
        );
        assert_eq!(
            validate_password("a1"),
            Err(ValidationError::InvalidPasswordLength)
        );
        // SEC-06: mínimo 12 y máximo 72 bytes (límite de bcrypt).
        assert_eq!(
            validate_password("a1corta"),
            Err(ValidationError::InvalidPasswordLength)
        );
        let too_long = format!("a1{}", "x".repeat(71));
        assert_eq!(
            validate_password(&too_long),
            Err(ValidationError::InvalidPasswordLength)
        );
    }

    #[test]
    fn frequencies_only_accept_known_values() {
        assert_eq!(validate_frequency("Mensual").unwrap(), Frequency::Monthly);
        assert_eq!(
            validate_frequency("quincenal").unwrap(),
            Frequency::Biweekly
        );
        assert_eq!(
            validate_frequency("semanal"),
            Err(ValidationError::InvalidFrequency)
        );
    }

    #[test]
    fn loan_amount_bounds() {
        assert_eq!(
            validate_loan_amount(dec("99")),
            Err(ValidationError::LoanAmountTooSmall)
        );
        assert_eq!(
            validate_loan_amount(dec("10000001")),
            Err(ValidationError::LoanAmountTooLarge)
        );
        assert!(validate_loan_amount(dec("100")).is_ok());
    }

    #[test]
    fn installments_bounds() {
        assert_eq!(validate_installments(None).unwrap(), None);
        assert_eq!(
            validate_installments(Some(0)),
            Err(ValidationError::InstallmentsPositive)
        );
        assert_eq!(
            validate_installments(Some(361)),
            Err(ValidationError::InstallmentsTooMany)
        );
        assert_eq!(validate_installments(Some(12)).unwrap(), Some(12));
    }

    #[test]
    fn client_name_matches_original_rules() {
        // Igual que el `validate_nombre` de Python.
        for name in [
            "Ana Perez",
            "José María Núñez",
            "Alcibiades Bahamon",
            "Ana P.",
            "Padre-Hijo, S.",
        ] {
            assert!(validate_client_name(name).is_ok(), "{name}");
        }
        for name in [
            "AUDITORIA E2E",
            "Cliente 123",
            "a",
            "",
            "  ",
            "@#$",
            &"x".repeat(101),
        ] {
            assert!(validate_client_name(name).is_err(), "{name}");
        }
    }

    #[test]
    fn payment_amount_and_type() {
        assert_eq!(
            validate_payment_amount(dec("0.001")),
            Err(ValidationError::PaymentAmountTooSmall)
        );
        assert_eq!(
            validate_payment_amount(dec("100000001")),
            Err(ValidationError::PaymentAmountTooLarge)
        );
        assert!(validate_payment_amount(dec("0.01")).is_ok());
        assert_eq!(validate_payment_type("total").unwrap(), PaymentKind::Total);
        assert_eq!(
            validate_payment_type("otro"),
            Err(ValidationError::InvalidPaymentType)
        );
    }

    #[test]
    fn validators_cover_empty_and_boundary_inputs() {
        assert_eq!(sanitize_string("", 10), "");
        assert_eq!(
            validate_username("  "),
            Err(ValidationError::UsernameRequired)
        );
        assert_eq!(
            validate_password(""),
            Err(ValidationError::PasswordRequired)
        );
        assert_eq!(
            validate_frequency("   "),
            Err(ValidationError::FrequencyRequired)
        );
        assert_eq!(
            validate_loan_amount(dec("0")),
            Err(ValidationError::LoanAmountPositive)
        );
        assert_eq!(
            validate_loan_interest(dec("-0.5")),
            Err(ValidationError::NegativeRate)
        );
        assert_eq!(
            validate_loan_interest(dec("100.5")),
            Err(ValidationError::RateAboveHundred)
        );
        assert_eq!(validate_loan_interest(dec("2.5")).unwrap(), dec("2.5"));
        assert_eq!(
            validate_payment_amount(dec("0")),
            Err(ValidationError::PaymentAmountPositive)
        );
        assert_eq!(
            validate_payment_type(" "),
            Err(ValidationError::PaymentTypeRequired)
        );
        assert_eq!(
            validate_payment_type("CAPITAL").unwrap(),
            PaymentKind::Capital
        );
        assert_eq!(
            validate_payment_type("interes").unwrap(),
            PaymentKind::Interest
        );
        assert_eq!(
            validate_payment_type("capital_interes").unwrap(),
            PaymentKind::CapitalInterest
        );
        // HALF_UP: 1.005 → 1.01.
        assert_eq!(to_cent(dec("1.005")), dec("1.01"));
    }
}
