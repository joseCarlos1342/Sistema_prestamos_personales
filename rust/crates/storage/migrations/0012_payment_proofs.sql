-- Comprobantes de pago subidos desde la PWA del cliente con análisis IA
-- y cola de confirmación en un toque para el administrador.

CREATE TABLE IF NOT EXISTS comprobantes_pago (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prestamo_id INTEGER NOT NULL,
    cliente_id INTEGER NOT NULL,
    monto_declarado REAL NOT NULL,
    fecha_declarada TEXT NOT NULL,
    canal TEXT NOT NULL DEFAULT '',
    referencia_declarada TEXT NOT NULL DEFAULT '',
    imagen_path TEXT NOT NULL,
    imagen_sha256 TEXT NOT NULL,
    imagen_mime TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'pendiente',
    ai_estado TEXT NOT NULL DEFAULT 'sin_analizar',
    ai_confianza INTEGER NULL,
    ai_monto REAL NULL,
    ai_fecha TEXT NULL,
    ai_banco TEXT NOT NULL DEFAULT '',
    ai_referencia TEXT NOT NULL DEFAULT '',
    ai_remitente TEXT NOT NULL DEFAULT '',
    ai_destinatario TEXT NOT NULL DEFAULT '',
    ai_resumen TEXT NOT NULL DEFAULT '',
    ai_alertas TEXT NOT NULL DEFAULT '',
    abono_creado_id INTEGER NULL,
    notas_admin TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    resolved_at TEXT NULL,
    FOREIGN KEY (prestamo_id) REFERENCES prestamos(id) ON DELETE CASCADE,
    FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE,
    FOREIGN KEY (abono_creado_id) REFERENCES abonos(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_comprobantes_estado
    ON comprobantes_pago(estado, id DESC);
CREATE INDEX IF NOT EXISTS idx_comprobantes_cliente
    ON comprobantes_pago(cliente_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_comprobantes_sha256
    ON comprobantes_pago(imagen_sha256);
CREATE INDEX IF NOT EXISTS idx_comprobantes_ai_ref
    ON comprobantes_pago(ai_referencia)
    WHERE ai_referencia != '';
