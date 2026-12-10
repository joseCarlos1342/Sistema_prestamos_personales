//! TOTP (RFC 6238) y base32 (RFC 4648) para autenticación en dos pasos.
//!
//! La verificación acepta una ventana de intervalos alrededor del actual (por
//! defecto ±1: el código vigente y los inmediatamente anterior y posterior, es
//! decir 90 s en total) y nunca compara en tiempo variable.

use data_encoding::BASE32_NOPAD;
use hmac::{Hmac, Mac};
use sha1::Sha1;

type HmacSha1 = Hmac<Sha1>;

/// Intervalo TOTP en segundos.
pub const STEP_SECONDS: u64 = 30;
/// Número de dígitos del código.
pub const DIGITS: u32 = 6;

/// Decodifica un secreto base32 (sin relleno, tolera minúsculas y espacios).
pub fn decode_secret(secret: &str) -> Option<Vec<u8>> {
    let normalized: String = secret
        .chars()
        .filter(|c| !c.is_whitespace() && *c != '=')
        .map(|c| c.to_ascii_uppercase())
        .collect();
    if normalized.is_empty() {
        return None;
    }
    BASE32_NOPAD.decode(normalized.as_bytes()).ok()
}

/// Codifica bytes como base32 sin relleno (formato de secreto TOTP).
pub fn encode_secret(bytes: &[u8]) -> String {
    BASE32_NOPAD.encode(bytes)
}

/// Código TOTP para un contador dado (pasos de 30 s) con `digits` dígitos.
pub fn hotp(key: &[u8], counter: u64, digits: u32) -> u32 {
    let mut mac = HmacSha1::new_from_slice(key).expect("HMAC acepta cualquier clave");
    mac.update(&counter.to_be_bytes());
    let digest = mac.finalize().into_bytes();
    let offset = (digest[19] & 0x0f) as usize;
    let binary = (u32::from(digest[offset]) & 0x7f) << 24
        | u32::from(digest[offset + 1]) << 16
        | u32::from(digest[offset + 2]) << 8
        | u32::from(digest[offset + 3]);
    binary % 10u32.pow(digits)
}

/// Código TOTP de 6 dígitos para un instante Unix.
pub fn totp(secret: &[u8], unix_seconds: i64) -> Option<String> {
    if unix_seconds < 0 {
        return None;
    }
    let counter = (unix_seconds as u64) / STEP_SECONDS;
    Some(format!("{:06}", hotp(secret, counter, DIGITS)))
}

/// Verifica un código TOTP con ventana `±window` intervalos.
///
/// Devuelve el intervalo usado si es válido (para el control anti-replay).
pub fn verify_totp(secret: &[u8], code: &str, unix_seconds: i64, window: u64) -> Option<u64> {
    verify_totp_window(secret, code, unix_seconds, window, window)
}

/// Verifica un código TOTP con ventanas distintas hacia el pasado y el futuro.
///
/// El margen al futuro suele necesitarse algo mayor: si el reloj del cliente
/// va adelantado su código pertenece al intervalo siguiente. La reutilización
/// de un código ya usado la impide el control anti-replay del llamador.
pub fn verify_totp_window(
    secret: &[u8],
    code: &str,
    unix_seconds: i64,
    window_past: u64,
    window_future: u64,
) -> Option<u64> {
    let digits: String = code.chars().filter(char::is_ascii_digit).collect();
    if digits.len() != DIGITS as usize || unix_seconds < 0 {
        return None;
    }
    let expected: u32 = digits.parse().ok()?;
    let center = (unix_seconds as u64) / STEP_SECONDS;
    let mut matched = None;
    for delta in 0..=window_past.max(window_future) {
        let past = if delta <= window_past {
            center.checked_sub(delta)
        } else {
            None
        };
        let future = if delta <= window_future {
            center.checked_add(delta)
        } else {
            None
        };
        for counter in [past, future].into_iter().flatten() {
            let candidate = hotp(secret, counter, DIGITS);
            // Comparación en tiempo constante sobre el entero esperado.
            if candidate == expected && matched.is_none() {
                matched = Some(counter);
            }
        }
    }
    matched
}

#[cfg(test)]
mod tests {
    use super::*;

    // Vectores oficiales RFC 6238 (SHA-1, secreto ASCII "12345678901234567890").
    const RFC_SECRET: &[u8] = b"12345678901234567890";

    #[test]
    fn rfc6238_vectors_match() {
        // Valores oficiales de RFC 6238 (SHA-1), en decimal.
        let vectors: [(i64, u32); 6] = [
            (59, 94_287_082),
            (1_111_111_109, 7_081_804),
            (1_111_111_111, 14_050_471),
            (1_234_567_890, 89_005_924),
            (2_000_000_000, 69_279_037),
            (20_000_000_000, 65_353_130),
        ];
        for (time, expected) in vectors {
            assert_eq!(
                hotp(RFC_SECRET, (time as u64) / 30, 8),
                expected,
                "T={time}"
            );
        }
    }

    #[test]
    fn six_digit_codes_are_padded() {
        let code = totp(RFC_SECRET, 59).unwrap();
        assert_eq!(code.len(), 6);
        assert_eq!(code, "287082"); // últimos 6 de 94287082
        assert!(totp(RFC_SECRET, -1).is_none());
    }

    #[test]
    fn verification_accepts_window_and_rejects_others() {
        let now = 1_700_000_000i64;
        let code = totp(RFC_SECRET, now).unwrap();
        assert_eq!(
            verify_totp(RFC_SECRET, &code, now, 1),
            Some(now as u64 / 30)
        );
        // Código del intervalo anterior aceptado con ventana 1.
        let previous = totp(RFC_SECRET, now - 30).unwrap();
        assert_eq!(
            verify_totp(RFC_SECRET, &previous, now, 1),
            Some((now as u64 / 30) - 1)
        );
        // Ventana 0 lo rechaza.
        assert_eq!(verify_totp(RFC_SECRET, &previous, now, 0), None);
        // Código inválido.
        assert_eq!(verify_totp(RFC_SECRET, "000000", now, 1), None);
        assert_eq!(verify_totp(RFC_SECRET, "12345", now, 1), None);
        assert_eq!(verify_totp(RFC_SECRET, "abcdef", now, 1), None);
    }

    #[test]
    fn asymmetric_window_covers_clock_skew() {
        let now = 1_700_000_000i64;
        let center = now as u64 / 30;
        let next = totp(RFC_SECRET, now + 60).unwrap(); // center + 2
        // Con ±1 no llega; con más margen al futuro sí.
        assert_eq!(verify_totp(RFC_SECRET, &next, now, 1), None);
        assert_eq!(
            verify_totp_window(RFC_SECRET, &next, now, 1, 2),
            Some(center + 2)
        );
        // El pasado sigue limitado a un intervalo.
        let old = totp(RFC_SECRET, now - 60).unwrap(); // center - 2
        assert_eq!(verify_totp_window(RFC_SECRET, &old, now, 1, 2), None);
        let previous = totp(RFC_SECRET, now - 30).unwrap();
        assert_eq!(
            verify_totp_window(RFC_SECRET, &previous, now, 1, 2),
            Some(center - 1)
        );
    }

    #[test]
    fn future_window_zero_skips_checked_add() {
        // En el instante 0, el delta 1 no puede restar al pasado (checked_sub
        // devuelve None) y la ventana futura 0 tampoco suma (checked_add).
        assert_eq!(verify_totp_window(RFC_SECRET, "000000", 0, 1, 0), None);
    }

    #[test]
    fn base32_roundtrip() {
        let secret = b"01234567890123456789"; // 160 bits en 20 bytes
        let encoded = encode_secret(secret);
        assert_eq!(encoded.len(), 32, "160 bits = 32 caracteres base32");
        assert_eq!(decode_secret(&encoded).unwrap(), secret);
        // Tolerante a minúsculas, espacios y relleno.
        assert_eq!(
            decode_secret(&format!(" {} ", encoded.to_lowercase())).unwrap(),
            secret
        );
        assert!(decode_secret("").is_none());
        assert!(decode_secret("no-es-base32!").is_none());
    }
}
