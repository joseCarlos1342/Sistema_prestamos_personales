-- Registro de avisos push enviados por OneSignal. La clave de deduplicación
-- evita repetir la misma notificación (cliente + día + tipo) si el envío
-- diario se ejecuta dos veces.
CREATE TABLE IF NOT EXISTS notificaciones_enviadas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dedupe_key TEXT NOT NULL UNIQUE,
    client TEXT NOT NULL,
    kind TEXT NOT NULL,
    amount TEXT NOT NULL,
    sent_on TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_notificaciones_sent_on
    ON notificaciones_enviadas(sent_on);
