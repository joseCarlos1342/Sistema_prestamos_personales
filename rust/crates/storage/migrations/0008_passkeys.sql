-- Acceso con huella (WebAuthn/passkeys) y bloqueo por inactividad.
--
-- - passkeys: credenciales registradas por usuario (la huella/Face ID/PIN la
--   valida el autenticador del dispositivo; aquí solo vive la clave pública).
-- - usuarios.webauthn_user_id: identificador estable y opaco para WebAuthn.
-- - active_sessions.unlocked_until: hasta cuándo la sesión está desbloqueada;
--   al vencer se pide la huella (o la contraseña) otra vez.
CREATE TABLE IF NOT EXISTS passkeys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    credential_id TEXT NOT NULL UNIQUE,
    passkey_json TEXT NOT NULL,
    name TEXT NOT NULL,
    counter INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_used_at TEXT NULL,
    FOREIGN KEY (user_id) REFERENCES usuarios(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_passkeys_user ON passkeys(user_id);

ALTER TABLE usuarios ADD COLUMN webauthn_user_id TEXT NULL;
ALTER TABLE active_sessions ADD COLUMN unlocked_until TEXT NULL;
