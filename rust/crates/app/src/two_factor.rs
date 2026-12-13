//! Segundo factor (TOTP) y códigos de respaldo.
//!
//! Compatibilidad: los secretos existentes del sistema original están cifrados
//! con Fernet y una clave derivada directamente de `SECRET_KEY`
//! (`secret_key[:32]` rellenada con ceros). Se descifran igual, y los nuevos
//! secretos se guardan en formato `v2:<sal_hex>:<token>` con la clave derivada
//! por HKDF-SHA256 con sal aleatoria por registro (SEC-07).

use base64::Engine;
use fernet::Fernet;
use hkdf::Hkdf;
use rand::RngCore;
use sha2::Sha256;

/// Emisor mostrado en las apps TOTP.
pub const ISSUER: &str = "Sistema Préstamos";
/// Número de códigos de respaldo.
pub const BACKUP_CODES: usize = 8;
/// Intervalos aceptados hacia el pasado y el futuro. El margen futuro es
/// mayor para tolerar relojes de cliente adelantados; el anti-replay impide
/// reutilizar un código ya consumido.
pub const WINDOW_PAST: u64 = 1;
pub const WINDOW_FUTURE: u64 = 2;

fn urlsafe(bytes: &[u8]) -> String {
    base64::engine::general_purpose::URL_SAFE.encode(bytes)
}

/// Clave Fernet heredada: `secret_key[:32]` rellenada a 32 bytes con ceros.
fn legacy_key(secret_key: &str) -> String {
    let mut key = [0u8; 32];
    let bytes = secret_key.as_bytes();
    let len = bytes.len().min(32);
    key[..len].copy_from_slice(&bytes[..len]);
    urlsafe(&key)
}

/// Clave Fernet v2 derivada con HKDF-SHA256 y sal por registro.
fn derive_key(secret_key: &str, salt: &[u8]) -> String {
    let hkdf = Hkdf::<Sha256>::new(Some(salt), secret_key.as_bytes());
    let mut out = [0u8; 32];
    hkdf.expand(b"loan-totp-secret-v2", &mut out)
        .expect("32 bytes es una longitud válida");
    urlsafe(&out)
}

/// Cifra un secreto TOTP con el esquema v2.
pub fn encrypt_secret(secret: &str, secret_key: &str) -> String {
    let mut salt = [0u8; 16];
    rand::rng().fill_bytes(&mut salt);
    let key = derive_key(secret_key, &salt);
    let token = Fernet::new(&key)
        .expect("clave Fernet válida")
        .encrypt(secret.as_bytes());
    format!("v2:{}:{}", hex::encode(salt), token)
}

/// Cifra un secreto TOTP con el esquema Fernet heredado del sistema Python
/// (`secret_key[:32]` rellenada con ceros). Usado únicamente para reconciliar
/// secretos `v2:` durante un rollback controlado (`db python-compat`, RB-03).
pub fn encrypt_legacy_secret(secret: &str, secret_key: &str) -> String {
    Fernet::new(&legacy_key(secret_key))
        .expect("clave Fernet heredada válida")
        .encrypt(secret.as_bytes())
}

/// Descifra un secreto TOTP aceptando v2, el formato heredado y valores en
/// claro (migración histórica). Devuelve `None` si no puede.
pub fn decrypt_secret(stored: &str, secret_key: &str) -> Option<String> {
    let stored = stored.trim();
    if stored.is_empty() {
        return None;
    }
    if let Some(rest) = stored.strip_prefix("v2:") {
        let (salt_hex, token) = rest.split_once(':')?;
        let salt = hex::decode(salt_hex).ok()?;
        let key = derive_key(secret_key, &salt);
        let fernet = Fernet::new(&key)?;
        let plain = fernet.decrypt(token).ok()?;
        return String::from_utf8(plain).ok();
    }
    // Formato heredado (Fernet con clave derivada de SECRET_KEY).
    if let Some(fernet) = Fernet::new(&legacy_key(secret_key))
        && let Ok(plain) = fernet.decrypt(stored)
    {
        return String::from_utf8(plain).ok();
    }
    // Valor en claro legado (solo si es base32 válido).
    if loan_domain::totp::decode_secret(stored).is_some() {
        return Some(stored.to_string());
    }
    None
}

/// Genera un secreto TOTP de 160 bits codificado en base32.
pub fn generate_secret() -> String {
    let mut bytes = [0u8; 20];
    rand::rng().fill_bytes(&mut bytes);
    loan_domain::totp::encode_secret(&bytes)
}

/// URI `otpauth://` para apps autenticadoras.
pub fn provisioning_uri(account: &str, secret: &str) -> String {
    let issuer = urlencode(ISSUER);
    let account = urlencode(account);
    format!("otpauth://totp/{issuer}:{account}?secret={secret}&issuer={issuer}&digits=6&period=30")
}

fn urlencode(value: &str) -> String {
    value
        .bytes()
        .map(|byte| match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                (byte as char).to_string()
            }
            other => format!("%{other:02X}"),
        })
        .collect()
}

/// Verifica un código TOTP y devuelve el intervalo usado (anti-replay).
pub fn verify_code(secret: &str, code: &str, unix_seconds: i64) -> Option<u64> {
    let secret = loan_domain::totp::decode_secret(secret)?;
    loan_domain::totp::verify_totp_window(&secret, code, unix_seconds, WINDOW_PAST, WINDOW_FUTURE)
}

/// Genera códigos de respaldo: (texto plano para mostrar, hashes bcrypt).
/// Entropía de 50 bits (base32 de 10 caracteres), superior a los 32 bits
/// históricos (SEC-25).
pub fn generate_backup_codes(cost: u32) -> (Vec<String>, Vec<String>) {
    let mut plain = Vec::with_capacity(BACKUP_CODES);
    let mut hashed = Vec::with_capacity(BACKUP_CODES);
    for _ in 0..BACKUP_CODES {
        let mut bytes = [0u8; 7];
        rand::rng().fill_bytes(&mut bytes);
        let code = loan_domain::totp::encode_secret(&bytes)
            .chars()
            .take(10)
            .collect::<String>();
        let hash = bcrypt::hash(&code, cost).unwrap_or_default();
        plain.push(code);
        hashed.push(hash);
    }
    (plain, hashed)
}

/// Busca el índice de un código de respaldo válido (comparación bcrypt).
pub fn verify_backup_code(hashes: &[String], code: &str) -> Option<usize> {
    let code = code.trim().to_uppercase();
    if code.is_empty() {
        return None;
    }
    hashes
        .iter()
        .position(|hash| bcrypt::verify(&code, hash).unwrap_or(false))
}

/// Serializa los hashes como JSON (mismo formato que el original).
pub fn hashes_to_json(hashes: &[String]) -> String {
    serde_json::to_string(hashes).unwrap_or_else(|_| "[]".to_string())
}

/// Parsea la lista JSON de hashes.
pub fn hashes_from_json(text: &str) -> Vec<String> {
    serde_json::from_str(text).unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;

    const KEY: &str = "clave-de-pruebas-suficientemente-larga-para-el-sistema";

    #[test]
    fn v2_secrets_roundtrip_and_are_salted() {
        let secret = generate_secret();
        let first = encrypt_secret(&secret, KEY);
        let second = encrypt_secret(&secret, KEY);
        assert!(first.starts_with("v2:"));
        assert_ne!(first, second, "sal aleatoria por registro");
        assert_eq!(decrypt_secret(&first, KEY).unwrap(), secret);
        assert_eq!(decrypt_secret(&second, KEY).unwrap(), secret);
        assert!(decrypt_secret(&first, "otra-clave").is_none());
    }

    #[test]
    fn legacy_fernet_secrets_are_decrypted() {
        // Simula un secreto cifrado por el sistema Python original.
        let secret = generate_secret();
        let legacy = encrypt_legacy_secret(&secret, KEY);
        assert!(!legacy.starts_with("v2:"));
        assert_eq!(decrypt_secret(&legacy, KEY).unwrap(), secret);
        assert!(decrypt_secret(&legacy, "otra-clave").is_none());
    }

    #[test]
    fn plaintext_legacy_values_are_accepted_only_if_base32() {
        let secret = generate_secret();
        assert_eq!(decrypt_secret(&secret, KEY).unwrap(), secret);
        assert!(decrypt_secret("esto no es base32!", KEY).is_none());
        assert!(decrypt_secret("", KEY).is_none());
    }

    #[test]
    fn provisioning_uri_contains_issuer_and_secret() {
        let uri = provisioning_uri("ana perez", "ABCDEF");
        assert!(uri.starts_with("otpauth://totp/"));
        assert!(uri.contains("secret=ABCDEF"));
        assert!(uri.contains("issuer=Sistema%20Pr%C3%A9stamos"));
        assert!(uri.contains("ana%20perez"));
    }

    #[test]
    fn backup_codes_are_hashed_and_single_use_by_index() {
        let (plain, hashed) = generate_backup_codes(4);
        assert_eq!(plain.len(), BACKUP_CODES);
        assert_eq!(hashed.len(), BACKUP_CODES);
        assert_eq!(plain[0].len(), 10);
        let index = verify_backup_code(&hashed, &plain[3].to_lowercase()).unwrap();
        assert_eq!(index, 3);
        assert!(verify_backup_code(&hashed, "CODIGOINVALIDO").is_none());
        assert!(verify_backup_code(&hashed, "").is_none());

        let json = hashes_to_json(&hashed);
        assert_eq!(hashes_from_json(&json).len(), BACKUP_CODES);
        assert!(hashes_from_json("no-json").is_empty());
    }

    #[test]
    fn verify_code_uses_totp() {
        let secret = generate_secret();
        let bytes = loan_domain::totp::decode_secret(&secret).unwrap();
        let now = 1_700_000_000i64;
        let code = loan_domain::totp::totp(&bytes, now).unwrap();
        assert!(verify_code(&secret, &code, now).is_some());
        assert!(verify_code(&secret, "000000", now).is_none());
        assert!(verify_code("no-base32", &code, now).is_none());
    }
}
