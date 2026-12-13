//! Regresión del corpus de fuzzing ejecutable en CI estable (TST-05).
//!
//! Valida que ningún caso del corpus ni entradas adversas (nulos, Unicode,
//! cadenas largas, desbordamientos) provoquen pánico ni consumo anómalo en
//! parsers monetarios, validadores, normalización y decodificación TOTP.

use loan_domain::money::Money;
use loan_domain::normalization::normalize_string;
use loan_domain::totp::decode_secret;
use loan_domain::validators::{validate_client_name, validate_password, validate_username};

const MONEY_CORPUS: &[&str] = &[
    "",
    " ",
    "0",
    "-0.00",
    "123456789012345678901234567890.99",
    "1,234.56",
    "1.234,56",
    "NaN",
    "inf",
    "-inf",
    "1e308",
    "$1.000,50",
    "\0\r\n",
    "999999999999999999999999999999999999999",
    "🎉💰",
];

const TEXT_CORPUS: &[&str] = &[
    "",
    "a",
    "admin",
    "ÁÉÍÓÚ ñÑ üÜ",
    "ClaveSegura12345",
    "JBSWY3DPEHPK3PXP",
    "======",
    "\0\x01\x7f\u{202e}rtl",
    "../../../etc/passwd",
    "<script>alert(1)</script>",
    "'; DROP TABLE prestamos; --",
];

#[test]
fn parsers_and_validators_never_panic_on_adversarial_corpus() {
    let huge = "9".repeat(16_384);
    let huge_alpha = "A1".repeat(8_192);
    for sample in MONEY_CORPUS.iter().copied().chain([huge.as_str()]) {
        let _ = Money::parse(sample);
    }
    for sample in TEXT_CORPUS
        .iter()
        .copied()
        .chain([huge.as_str(), huge_alpha.as_str()])
    {
        let _ = validate_username(sample);
        let _ = validate_password(sample);
        let _ = validate_client_name(sample);
        let _ = normalize_string(sample);
        let _ = decode_secret(sample);
    }
}
