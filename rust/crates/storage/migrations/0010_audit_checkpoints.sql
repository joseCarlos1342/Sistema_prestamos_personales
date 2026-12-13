-- Ancla firmada por tabla de auditoría (SEC-07): detecta borrado en
-- cabeza o cola de la cadena sin impedir las purgas legítimas por retención.
CREATE TABLE IF NOT EXISTS audit_chain_state (
    table_name TEXT PRIMARY KEY,
    head_id INTEGER,
    head_hmac TEXT,
    tail_id INTEGER,
    tail_hmac TEXT,
    signed_count INTEGER NOT NULL DEFAULT 0,
    state_hmac TEXT
);
