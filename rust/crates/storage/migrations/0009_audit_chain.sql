-- Cadena HMAC de la auditoría (SEC-07): cada evento firma el anterior para
-- que una alteración o borrado deje de verificar.
ALTER TABLE logs ADD COLUMN prev_hmac TEXT;
ALTER TABLE logs ADD COLUMN hmac TEXT;
ALTER TABLE security_logs ADD COLUMN prev_hmac TEXT;
ALTER TABLE security_logs ADD COLUMN hmac TEXT;
