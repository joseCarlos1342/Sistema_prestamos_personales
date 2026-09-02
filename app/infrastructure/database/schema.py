# -*- coding: utf-8 -*-
"""
Esquema de Base de Datos
========================

Definición centralizada de tablas, índices y migraciones automáticas.
Este módulo asegura que la base de datos esté siempre en la última versión.

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

import sqlite3
import logging
from app.infrastructure.database.connection import get_transaction

logger = logging.getLogger(__name__)

# =============================================================================
# DEFINICIÓN DE TABLAS (DDL)
# =============================================================================

TABLES = {
    "schema_meta": """
        CREATE TABLE IF NOT EXISTS schema_meta (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            version INTEGER NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """,
    "prestamos": """
        CREATE TABLE IF NOT EXISTS prestamos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_cliente TEXT NOT NULL,
            monto REAL NOT NULL,
            interes REAL,
            fecha TEXT NOT NULL,
            observaciones TEXT,
            cuotas INTEGER DEFAULT 1,
            frecuencia_pago TEXT DEFAULT 'mensual',
            estado TEXT DEFAULT 'activo',
            fecha_vencimiento TEXT DEFAULT NULL,
            interes_mora_condonado REAL DEFAULT 0,
            interes_corriente_condonado REAL DEFAULT 0,
            capital_condonado REAL DEFAULT 0
        )
    """,
    "abonos": """
        CREATE TABLE IF NOT EXISTS abonos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prestamo_id INTEGER NOT NULL,
            monto REAL NOT NULL,
            fecha TEXT NOT NULL,
            observaciones TEXT,
            tipo TEXT DEFAULT 'total',
            monto_capital REAL DEFAULT 0,
            monto_interes REAL DEFAULT 0,
            monto_interes_mora REAL DEFAULT 0,
            monto_interes_extra REAL DEFAULT 0,
            FOREIGN KEY (prestamo_id) REFERENCES prestamos(id) ON DELETE CASCADE
        )
    """,
    "logs": """
        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            accion TEXT NOT NULL,
            detalle TEXT,
            datos_json TEXT
        )
    """,
    "usuarios": """
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash BLOB NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP NULL,
            is_active BOOLEAN DEFAULT 1,
            failed_attempts INTEGER DEFAULT 0,
            locked_until TIMESTAMP NULL
        )
    """,
    "security_sessions": """
        CREATE TABLE IF NOT EXISTS security_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            used BOOLEAN DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES usuarios (id) ON DELETE CASCADE
        )
    """,
    "security_logs": """
        CREATE TABLE IF NOT EXISTS security_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NULL,
            action TEXT NOT NULL,
            ip_address TEXT,
            user_agent TEXT,
            success BOOLEAN NOT NULL,
            details TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES usuarios (id) ON DELETE SET NULL
        )
    """,
    "active_sessions": """
        CREATE TABLE IF NOT EXISTS active_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            session_token TEXT NOT NULL UNIQUE,
            ip_address TEXT,
            user_agent TEXT,
            created_at TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            remember_me INTEGER DEFAULT 0
        )
    """,
    "prestamos_riesgo": """
        CREATE TABLE IF NOT EXISTS prestamos_riesgo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prestamo_id INTEGER NOT NULL,
            nivel_riesgo TEXT NOT NULL,
            dias_atraso INTEGER,
            probabilidad_impago REAL,
            fecha_clasificacion TEXT NOT NULL,
            razon_clasificacion TEXT,
            FOREIGN KEY (prestamo_id) REFERENCES prestamos(id) ON DELETE CASCADE
        )
    """,
    "clientes": """
        CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL UNIQUE,
            fecha_registro TEXT NOT NULL,
            puntaje_crediticio INTEGER DEFAULT 500,
            categoria_riesgo TEXT DEFAULT 'MEDIO',
            total_prestamos_historicos INTEGER DEFAULT 0,
            total_abonado_historico REAL DEFAULT 0,
            promedio_dias_pago REAL DEFAULT 0,
            prestamos_finalizados INTEGER DEFAULT 0,
            prestamos_activos INTEGER DEFAULT 0,
            ultimo_prestamo TEXT,
            observaciones_cliente TEXT,
            fecha_ultima_actualizacion TEXT
        )
    """,
    "historial_puntajes": """
        CREATE TABLE IF NOT EXISTS historial_puntajes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            puntaje_anterior INTEGER NOT NULL,
            puntaje_nuevo INTEGER NOT NULL,
            motivo TEXT,
            fecha_cambio TEXT NOT NULL,
            FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE
        )
    """,
    "movimientos_flujo_caja": """
        CREATE TABLE IF NOT EXISTS movimientos_flujo_caja (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha_movimiento TEXT NOT NULL,
            tipo_movimiento TEXT NOT NULL, -- INGRESO, EGRESO
            concepto TEXT NOT NULL,
            monto REAL NOT NULL,
            cliente_nombre TEXT,
            observaciones TEXT,
            es_automatico INTEGER DEFAULT 0,
            esta_obsoleto INTEGER DEFAULT 0
        )
    """,
    "alertas_flujo_caja": """
        CREATE TABLE IF NOT EXISTS alertas_flujo_caja (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT NOT NULL,
            mensaje TEXT NOT NULL,
            fecha TEXT NOT NULL,
            leida INTEGER DEFAULT 0
        )
    """,
    "configuracion": """
        CREATE TABLE IF NOT EXISTS configuracion (
            clave TEXT PRIMARY KEY,
            valor TEXT NOT NULL
        )
    """,
    "consolidaciones": """
        CREATE TABLE IF NOT EXISTS consolidaciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prestamo_consolidado_id INTEGER NOT NULL,
            fecha_consolidacion TEXT NOT NULL,
            observaciones TEXT,
            total_prestamos_originales INTEGER NOT NULL,
            total_capital_original REAL NOT NULL,
            total_saldo_original REAL NOT NULL,
            promedio_interes_original REAL,
            nuevo_capital REAL NOT NULL,
            nueva_tasa_interes REAL NOT NULL,
            nuevas_cuotas INTEGER,
            nueva_frecuencia TEXT,
            ahorro_interes_estimado REAL DEFAULT 0,
            reduccion_cuota_mensual REAL DEFAULT 0,
            FOREIGN KEY (prestamo_consolidado_id) REFERENCES prestamos(id)
        )
    """,
    "consolidacion_prestamos": """
        CREATE TABLE IF NOT EXISTS consolidacion_prestamos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            consolidacion_id INTEGER NOT NULL,
            prestamo_original_id INTEGER NOT NULL,
            saldo_al_consolidar REAL NOT NULL,
            interes_original REAL,
            fecha_original TEXT,
            FOREIGN KEY (consolidacion_id) REFERENCES consolidaciones(id),
            FOREIGN KEY (prestamo_original_id) REFERENCES prestamos(id)
        )
    """,
    "refinanciamientos": """
        CREATE TABLE IF NOT EXISTS refinanciamientos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prestamo_original_id INTEGER NOT NULL,
            prestamo_refinanciado_id INTEGER NOT NULL,
            fecha_refinanciamiento TEXT NOT NULL,
            usuario TEXT,
            observaciones TEXT,
            saldo_pendiente_original REAL,
            interes_original REAL,
            cuotas_restantes_original INTEGER,
            capital_adicional REAL DEFAULT 0,
            nuevo_capital_total REAL,
            nueva_tasa_interes REAL,
            nuevas_cuotas INTEGER,
            nueva_frecuencia TEXT,
            ahorro_interes_estimado REAL,
            diferencia_tasa REAL,
            reduccion_cuota_estimada REAL,
            FOREIGN KEY (prestamo_original_id) REFERENCES prestamos(id),
            FOREIGN KEY (prestamo_refinanciado_id) REFERENCES prestamos(id)
        )
    """,
    "snapshots_mora": """
        CREATE TABLE IF NOT EXISTS snapshots_mora (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mes TEXT NOT NULL UNIQUE,
            count_30 INTEGER DEFAULT 0,
            count_60 INTEGER DEFAULT 0,
            count_90 INTEGER DEFAULT 0,
            fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """,
}

# =============================================================================
# ÍNDICES PARA OPTIMIZACIÓN
# =============================================================================

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_prestamos_estado ON prestamos(estado)",
    "CREATE INDEX IF NOT EXISTS idx_prestamos_cliente ON prestamos(nombre_cliente)",  # Optimiza búsquedas por cliente  # noqa: E501
    "CREATE INDEX IF NOT EXISTS idx_abonos_prestamo_id ON abonos(prestamo_id)",
    (
        "CREATE INDEX IF NOT EXISTS idx_abonos_prestamo_fecha_id "
        "ON abonos(prestamo_id, fecha, id)"
    ),
    "CREATE INDEX IF NOT EXISTS idx_logs_fecha ON logs(fecha)",
    "CREATE INDEX IF NOT EXISTS idx_active_sessions_token ON active_sessions(session_token)",  # noqa: E501
    "CREATE INDEX IF NOT EXISTS idx_clientes_nombre ON clientes(nombre)",
    (
        "CREATE INDEX IF NOT EXISTS idx_refinanciamientos_nuevo "
        "ON refinanciamientos(prestamo_refinanciado_id)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS idx_consolidaciones_nuevo "
        "ON consolidaciones(prestamo_consolidado_id)"
    ),
]
SCHEMA_VERSION = 1

# =============================================================================
# LÓGICA DE INICIALIZACIÓN Y MIGRACIÓN
# =============================================================================


def init_database():
    """
    Inicializa la base de datos, creando tablas e índices si no existen.
    También maneja migraciones automáticas de columnas.
    """
    logger.info("Iniciando verificación de esquema de base de datos...")

    with get_transaction() as conn:
        cursor = conn.cursor()

        # 1. Crear Tablas
        for table_name, ddl in TABLES.items():
            cursor.execute(ddl)

        # 2. Crear Índices
        for idx_sql in INDEXES:
            cursor.execute(idx_sql)

        # 3. Verificar y agregar columnas faltantes (Migraciones Automáticas)
        _run_auto_migrations(cursor)
        cursor.execute(
            """
            INSERT INTO schema_meta (id, version)
            VALUES (1, ?)
            ON CONFLICT(id) DO UPDATE SET
                version = excluded.version,
                updated_at = CURRENT_TIMESTAMP
            """,
            (SCHEMA_VERSION,),
        )

    logger.info("Base de datos inicializada y esquema verificado exitosamente.")


def _run_auto_migrations(cursor):
    """Verifica si faltan columnas en tablas existentes y las agrega."""

    # Mapeo de columnas críticas que podrían faltar en bases de datos antiguas
    critical_columns = {
        "prestamos": [
            ("frecuencia_pago", "TEXT DEFAULT 'mensual'"),
            ("estado", "TEXT DEFAULT 'activo'"),
            ("fecha_vencimiento", "TEXT DEFAULT NULL"),
            ("interes_mora_condonado", "REAL DEFAULT 0"),
            ("interes_corriente_condonado", "REAL DEFAULT 0"),
            ("capital_condonado", "REAL DEFAULT 0"),
        ],
        "abonos": [
            ("tipo", "TEXT DEFAULT 'total'"),
            ("monto_capital", "REAL DEFAULT 0"),
            ("monto_interes", "REAL DEFAULT 0"),
            ("monto_interes_mora", "REAL DEFAULT 0"),
            ("monto_interes_extra", "REAL DEFAULT 0"),
        ],
        "logs": [("datos_json", "TEXT")],
        "active_sessions": [("remember_me", "INTEGER DEFAULT 0")],
        "historial_puntajes": [
            ("puntaje_anterior", "INTEGER DEFAULT 0"),
            ("puntaje_nuevo", "INTEGER DEFAULT 0"),
            ("motivo", "TEXT"),
            ("fecha_cambio", "TEXT"),
        ],
        "usuarios": [
            # Sistema 2FA (Two-Factor Authentication)
            ("totp_secret", "TEXT DEFAULT NULL"),
            ("totp_enabled", "INTEGER DEFAULT 0"),
            ("totp_backup_codes", "TEXT DEFAULT NULL"),
            ("totp_verified_at", "TIMESTAMP DEFAULT NULL"),
            (
                "totp_last_used_at",
                "INTEGER DEFAULT NULL",
            ),  # Anti-replay: timestamp del último código
        ],
    }

    for table, columns in critical_columns.items():
        # Obtener columnas actuales
        # nosemgrep: python.lang.security.audit.hardcoded-sql-expression
        cursor.execute(f"PRAGMA table_info({table})")
        existing_cols = [row[1] for row in cursor.fetchall()]

        if not existing_cols:
            continue  # Tabla nueva, ya tiene todo según el CREATE TABLE

        for col_name, col_def in columns:
            if col_name not in existing_cols:
                logger.warning(
                    f"Migración: Agregando columna '{col_name}' a tabla '{table}'"
                )
                try:
                    # nosemgrep: python.lang.security.audit.hardcoded-sql-expression,
                    # python.lang.security.audit.formatted-sql-query.formatted-sql-
                    # query, python.sqlalchemy.security.sqlalchemy-execute-raw-
                    # query.sqlalchemy-execute-raw-query
                    cursor.execute(
                        f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"
                    )
                except sqlite3.OperationalError as e:
                    logger.error(f"Error agregando columna {col_name} a {table}: {e}")
                    raise RuntimeError(
                        f"Migración incompleta en {table}.{col_name}"
                    ) from e


if __name__ == "__main__":
    # Permite ejecutar directamente para inicializar la BD
    import sys
    import os

    # Añadir el directorio raíz al path para poder importar app
    sys.path.append(
        os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../"))
    )

    logging.basicConfig(level=logging.INFO)
    init_database()
