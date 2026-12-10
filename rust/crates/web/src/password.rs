//! Hash y verificación de contraseñas con bcrypt.
//!
//! Política: coste configurable (12 por defecto), verificación contra un hash
//! señuelo cuando el usuario no existe para no filtrar información por tiempo
//! de respuesta (SEC-12).

use bcrypt::{DEFAULT_COST, hash, verify};

/// Hash señuelo para igualar el coste cuando el usuario no existe.
const DUMMY_HASH: &str = "$2b$12$C6UzMDM.H6dfI/f/IKcEeO7ZBqFq4J9g1nSAWvrLQhkmMZ7u0Q3dK";

/// Hash señuelo público (para verificar fuera del lock como si existiera).
pub fn dummy_hash() -> &'static str {
    DUMMY_HASH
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
        assert_eq!(dummy_hash().len(), 60);
    }
}
