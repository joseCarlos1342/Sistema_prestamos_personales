-- Sesiones server-side revocables con expiración absoluta (SEC-09).
-- El token en claro nunca se almacena: `session_token` guarda su SHA-256.
ALTER TABLE active_sessions ADD COLUMN expires_at TEXT;
CREATE INDEX IF NOT EXISTS idx_active_sessions_user
    ON active_sessions(user_id, is_active);
CREATE INDEX IF NOT EXISTS idx_active_sessions_expiry
    ON active_sessions(expires_at);
