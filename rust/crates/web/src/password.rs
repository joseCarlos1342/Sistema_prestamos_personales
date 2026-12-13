//! Hash y verificación de contraseñas con bcrypt.
//!
//! Política: coste configurable (12 por defecto), verificación contra un hash
//! señuelo cuando el usuario no existe para no filtrar información por tiempo
//! de respuesta (SEC-12).

use bcrypt::{DEFAULT_COST, hash, verify};
use std::collections::HashMap;
use std::sync::{Mutex, OnceLock};

/// Hash señuelo para igualar el coste cuando el usuario no existe.
const DUMMY_HASH: &str = "$2b$12$C6UzMDM.H6dfI/f/IKcEeO7ZBqFq4J9g1nSAWvrLQhkmMZ7u0Q3dK";

/// Hash señuelo al coste configurado (cacheado por coste).
///
/// Antes era fijo a coste 12: con hashes heredados de coste 14 el tiempo de
/// respuesta delataba si la cuenta existía (SEC-R-01). Se precalienta al
/// arrancar (`AppState::new`) para no hashear dentro del lock de la BD.
pub fn dummy_hash(cost: u32) -> String {
    static CACHE: OnceLock<Mutex<HashMap<u32, String>>> = OnceLock::new();
    let cache = CACHE.get_or_init(|| Mutex::new(HashMap::new()));
    let cost = if cost == 0 { DEFAULT_COST } else { cost };
    let mut guard = cache
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner);
    guard
        .entry(cost)
        .or_insert_with(|| {
            hash("señuelo-de-tiempo-constante", cost).unwrap_or_else(|_| DUMMY_HASH.to_string())
        })
        .clone()
}

/// Genera el hash bcrypt de una contraseña.
pub fn hash_password(plain: &str, cost: u32) -> Result<String, bcrypt::BcryptError> {
    hash(plain, if cost == 0 { DEFAULT_COST } else { cost })
}

/// Verifica una contraseña contra su hash.
pub fn verify_password(plain: &str, password_hash: &str) -> bool {
    verify(plain, password_hash).unwrap_or(false)
}

/// Extrae el coste bcrypt de un hash estándar (`$2a$12$...`, `$2b$14$...`, `$2y$12$...`).
pub fn bcrypt_cost_of(password_hash: &str) -> Option<u32> {
    let mut parts = password_hash.split('$');
    let empty = parts.next()?;
    if !empty.is_empty() {
        return None;
    }
    let version = parts.next()?;
    if !matches!(version, "2a" | "2b" | "2y") {
        return None;
    }
    let cost: u32 = parts.next()?.parse().ok()?;
    (4..=31).contains(&cost).then_some(cost)
}

/// Indica si un hash bcrypt válido debería re-hashearse al coste configurado
/// (PAS-01).
pub fn needs_rehash(password_hash: &str, target_cost: u32) -> bool {
    let target = if target_cost == 0 {
        DEFAULT_COST
    } else {
        target_cost
    };
    matches!(bcrypt_cost_of(password_hash), Some(cost) if cost != target)
}

/// Devuelve el coste efectivo para el hash señuelo: el máximo entre
/// `configured_cost` y el coste más alto presente en `usuarios` (PAS-01).
/// Así el tiempo de verificación de usuario inexistente iguala al de cuentas
/// heredadas con mayor coste (p. ej. `$2b$14$` frente a `BCRYPT_COST=12`).
pub fn effective_dummy_cost(conn: &rusqlite::Connection, configured_cost: u32) -> u32 {
    let base = if configured_cost == 0 {
        DEFAULT_COST
    } else {
        configured_cost
    };
    let Ok(mut stmt) = conn.prepare("SELECT password_hash FROM usuarios") else {
        return base;
    };
    let Ok(rows) = stmt.query_map([], |row| row.get::<_, rusqlite::types::Value>(0)) else {
        return base;
    };
    let mut max_cost = base;
    for value in rows.flatten() {
        if let Ok(Some(hash_str)) = loan_storage::mappers::text_from_value(Some(value))
            && let Some(cost) = bcrypt_cost_of(&hash_str)
        {
            max_cost = max_cost.max(cost);
        }
    }
    max_cost
}

/// Verifica una contraseña contra su hash y, si coincide y el coste difiere del
/// configurado, genera de forma transparente el nuevo hash (fuera del lock de
/// BD).
pub fn verify_and_rehash(
    plain: &str,
    password_hash: &str,
    target_cost: u32,
) -> (bool, Option<String>) {
    if !verify_password(plain, password_hash) {
        return (false, None);
    }
    if needs_rehash(password_hash, target_cost) {
        return (true, hash_password(plain, target_cost).ok());
    }
    (true, None)
}

/// Verificación señuelo: mismo coste aunque el usuario no exista.
pub fn verify_dummy(plain: &str) {
    let _ = verify(plain, DUMMY_HASH);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hashes_roundtrip() {
        let hashed = hash_password("clave12345", 4).unwrap();
        assert!(verify_password("clave12345", &hashed));
        assert!(!verify_password("otra-clave", &hashed));
    }

    #[test]
    fn invalid_hash_is_false() {
        assert!(!verify_password("x", "no-es-un-hash"));
    }

    #[test]
    fn dummy_verification_runs_without_panic() {
        // Iguala el coste cuando el usuario no existe; no devuelve nada.
        verify_dummy("clave12345");
        assert_eq!(dummy_hash(4).len(), 60);
    }

    #[test]
    fn bcrypt_cost_detection_and_transparent_rehash() {
        let hash4 = hash_password("ClaveSegura2026!", 4).unwrap();
        assert_eq!(bcrypt_cost_of(&hash4), Some(4));
        assert_eq!(
            bcrypt_cost_of("$2b$14$xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"),
            Some(14)
        );
        assert_eq!(bcrypt_cost_of("invalido"), None);
        assert_eq!(bcrypt_cost_of("$9z$12$abc"), None);
        assert!(!needs_rehash(&hash4, 4));
        assert!(needs_rehash(&hash4, 5));

        let (ok, rehashed) = verify_and_rehash("ClaveSegura2026!", &hash4, 5);
        assert!(ok);
        let new_hash = rehashed.expect("debe rehashear al coste 5");
        assert_eq!(bcrypt_cost_of(&new_hash), Some(5));
        assert!(verify_password("ClaveSegura2026!", &new_hash));

        let (ok_bad, rehashed_bad) = verify_and_rehash("incorrecta", &hash4, 5);
        assert!(!ok_bad);
        assert!(rehashed_bad.is_none());
    }
}
