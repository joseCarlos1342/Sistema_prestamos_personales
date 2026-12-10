-- Idempotencia de abonos ligada a la operación (H-5): la clave debe
-- coincidir con préstamo y monto, y se elimina al revertir el abono.
-- Se reconstruye la tabla (pre-release, sin datos de producción).
CREATE TABLE idempotency_keys_v2 (
    key TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    loan_id INTEGER,
    amount TEXT,
    result_id INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO idempotency_keys_v2 (key, scope, loan_id, amount, result_id, created_at)
    SELECT key, scope, NULL, NULL, result_id, created_at FROM idempotency_keys;
DROP TABLE idempotency_keys;
ALTER TABLE idempotency_keys_v2 RENAME TO idempotency_keys;
CREATE INDEX IF NOT EXISTS idx_idempotency_created ON idempotency_keys(created_at);
CREATE INDEX IF NOT EXISTS idx_idempotency_result ON idempotency_keys(result_id);
