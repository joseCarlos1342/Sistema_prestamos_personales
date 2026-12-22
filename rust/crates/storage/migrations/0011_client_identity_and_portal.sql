-- Identidad única por celular (WhatsApp), alias privado, enlace relacional
-- `cliente_id` en `prestamos`, portal PWA revocable y solicitudes de crédito.

-- 1. Identidad y acceso portal en `clientes`.
ALTER TABLE clientes ADD COLUMN telefono TEXT NULL;
ALTER TABLE clientes ADD COLUMN alias TEXT NOT NULL DEFAULT '';
ALTER TABLE clientes ADD COLUMN portal_token TEXT NULL;
ALTER TABLE clientes ADD COLUMN portal_enabled INTEGER NOT NULL DEFAULT 0;
ALTER TABLE clientes ADD COLUMN portal_pin_hash TEXT NULL;
ALTER TABLE clientes ADD COLUMN portal_last_access TEXT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_clientes_telefono_unique
    ON clientes(telefono)
    WHERE telefono IS NOT NULL AND telefono != '';

CREATE UNIQUE INDEX IF NOT EXISTS idx_clientes_portal_token_unique
    ON clientes(portal_token)
    WHERE portal_token IS NOT NULL AND portal_token != '';

-- 2. Vínculo relacional inmutable `cliente_id` en `prestamos` + backfill.
ALTER TABLE prestamos ADD COLUMN cliente_id INTEGER NULL REFERENCES clientes(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_prestamos_cliente_id ON prestamos(cliente_id);

UPDATE prestamos
SET cliente_id = (
    SELECT c.id FROM clientes c
    WHERE NORMALIZE(c.nombre) = NORMALIZE(prestamos.nombre_cliente)
    ORDER BY c.id LIMIT 1
)
WHERE cliente_id IS NULL;

-- 3. Sesiones verificadas del portal del cliente (aisladas de `active_sessions`).
CREATE TABLE IF NOT EXISTS portal_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    ip_address TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_portal_sessions_cliente ON portal_sessions(cliente_id);

-- 4. Solicitudes de crédito enviadas desde la PWA del cliente.
CREATE TABLE IF NOT EXISTS solicitudes_credito (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id INTEGER NOT NULL,
    monto_solicitado REAL NOT NULL,
    cuotas_solicitadas INTEGER NOT NULL,
    frecuencia TEXT NOT NULL DEFAULT 'mensual',
    motivo TEXT NOT NULL DEFAULT '',
    puntaje_al_solicitar INTEGER NOT NULL,
    cupo_al_solicitar REAL NOT NULL,
    estado TEXT NOT NULL DEFAULT 'pendiente',
    notas_admin TEXT NOT NULL DEFAULT '',
    prestamo_creado_id INTEGER NULL,
    created_at TEXT NOT NULL,
    resolved_at TEXT NULL,
    FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE,
    FOREIGN KEY (prestamo_creado_id) REFERENCES prestamos(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_solicitudes_estado ON solicitudes_credito(estado, id DESC);
CREATE INDEX IF NOT EXISTS idx_solicitudes_cliente ON solicitudes_credito(cliente_id, id DESC);
