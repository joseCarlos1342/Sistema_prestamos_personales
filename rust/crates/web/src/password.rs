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
}
