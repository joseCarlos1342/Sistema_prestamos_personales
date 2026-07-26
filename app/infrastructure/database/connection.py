# -*- coding: utf-8 -*-
"""
Módulo de Conexión a Base de Datos
==================================

Gestión centralizada de conexiones y transacciones SQLite.
Implementa context managers para manejo seguro de recursos.

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

import os
import sqlite3
import logging
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Iterator, Optional, Sequence, TypeVar
from functools import wraps
from app.utils.normalization import normalize_string

# Configuración de logging
logger = logging.getLogger(__name__)
T = TypeVar("T")


def chunked(values: Sequence[T], size: int = 900) -> Iterator[Sequence[T]]:
    """Divide parámetros para respetar el límite de variables de SQLite."""
    if size <= 0:
        raise ValueError("El tamaño del bloque debe ser positivo")
    for start in range(0, len(values), size):
        yield values[start : start + size]


def _record_sql_metrics(started_at: float) -> None:
    """Acumula métricas SQL solo cuando existe un request Flask activo."""
    try:
        from flask import g, has_request_context

        if not has_request_context():
            return
        g.sql_query_count = getattr(g, "sql_query_count", 0) + 1
        g.sql_query_time_ms = getattr(g, "sql_query_time_ms", 0.0) + (
            time.perf_counter() - started_at
        ) * 1000
    except (ImportError, RuntimeError):
        return


# Ruta de la base de datos (dinámica para testing)
_CUSTOM_DB_PATH: Optional[str] = None


def get_db_path() -> str:
    """Retorna la ruta actual de la base de datos."""
    # 1. Prioridad absoluta: Variable de entorno (útil para tests y despliegue)
    env_path = os.environ.get("DATABASE_PATH")
    if env_path:
        return env_path

    # 2. Variable global (legacy/testing support)
    if _CUSTOM_DB_PATH:
        return _CUSTOM_DB_PATH

    # 3. Contexto de Flask
    try:
        from flask import current_app

        if current_app and "DATABASE_PATH" in current_app.config:
            return current_app.config["DATABASE_PATH"]
    except (ImportError, RuntimeError):
        pass

    return str(Path(__file__).parent.parent.parent.parent / "database.sqlite")


def init_db_config(db_path: str):
    """Configura una ruta personalizada para la base de datos (uso en tests)."""
    global _CUSTOM_DB_PATH
    _CUSTOM_DB_PATH = db_path


class DatabaseConfig:
    """Configuración global de la base de datos."""

    # Timeout para operaciones de bloqueo (segundos)
    TIMEOUT = 30.0

    # Habilitar foreign keys
    FOREIGN_KEYS = True

    # Modo de aislamiento
    ISOLATION_LEVEL = None  # Autocommit desactivado

    # Log de queries lentas (ms)
    SLOW_QUERY_THRESHOLD = 500


def _configure_connection(conn: sqlite3.Connection) -> sqlite3.Connection:
    """
    Configura una conexión SQLite con las opciones de seguridad y rendimiento.

    Args:
        conn: Conexión SQLite a configurar

    Returns:
        Conexión configurada
    """
    # Habilitar foreign keys
    if DatabaseConfig.FOREIGN_KEYS:
        conn.execute("PRAGMA foreign_keys = ON")

    # Usar Row factory para acceso por nombre de columna
    conn.row_factory = sqlite3.Row

    # Optimizaciones de rendimiento
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA cache_size = -64000")  # 64MB cache

    # Registrar función de normalización para comparaciones de nombres
    conn.create_function("NORMALIZE", 1, normalize_string)

    return conn


@contextmanager
def get_connection(
    readonly: bool = False,
) -> Generator[sqlite3.Connection, None, None]:
    """
    Context manager para obtener una conexión a la base de datos.

    Uso:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM prestamos")

    Args:
        readonly: Si True, abre la conexión en modo solo lectura

    Yields:
        Conexión SQLite configurada
    """
    conn = None
    db_name = get_db_path()
    try:
        uri = f"file:{db_name}{'?mode=ro' if readonly else ''}"
        conn = sqlite3.connect(
            uri if readonly else db_name,
            timeout=DatabaseConfig.TIMEOUT,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
            uri=readonly,
            check_same_thread=False,
        )
        _configure_connection(conn)
        yield conn
    except sqlite3.Error as e:
        logger.error(f"Error de conexión a BD: {e}")
        raise
    finally:
        if conn:
            conn.close()


@contextmanager
def get_transaction() -> Generator[sqlite3.Connection, None, None]:
    """
    Context manager para transacciones con commit/rollback automático.

    Uso:
        with get_transaction() as conn:
            conn.execute("INSERT INTO prestamos ...")
            conn.execute("INSERT INTO logs ...")
        # Commit automático si no hay excepciones

    Yields:
        Conexión SQLite en contexto transaccional

    Raises:
        Exception: Rollback automático en caso de error
    """
    conn = None
    try:
        conn = sqlite3.connect(
            get_db_path(),
            timeout=DatabaseConfig.TIMEOUT,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
            check_same_thread=False,
        )
        _configure_connection(conn)

        # Iniciar transacción explícita
        conn.execute("BEGIN IMMEDIATE")

        yield conn

        # Commit automático si todo OK
        conn.commit()

    except Exception as e:
        if conn:
            conn.rollback()
            logger.warning(f"Transacción revertida: {e}")
        raise
    finally:
        if conn:
            conn.close()


def execute_query(
    query: str,
    params: tuple = (),
    one: bool = False,
    dict_format: bool = False,
):
    """
    Ejecuta una consulta SELECT de forma segura.

    OPTIMIZACIÓN: Usa Connection Pool cuando está disponible para
    reutilizar conexiones y reducir overhead de I/O.

    Args:
        query: Consulta SQL con placeholders (?)
        params: Parámetros para la consulta
        one: Si True, retorna solo el primer resultado
        dict_format: Si True, convierte los resultados a diccionarios

    Returns:
        Lista de resultados o resultado único (si one=True)
    """
    started_at = time.perf_counter()
    try:
        return _execute_query_with_metrics(
            query, params, one=one, dict_format=dict_format
        )
    finally:
        _record_sql_metrics(started_at)


def _execute_query_with_metrics(
    query: str, params: tuple, *, one: bool, dict_format: bool
):
    """Ejecuta SELECT sin mezclar la medición con la lógica de acceso."""
    # El pool es opcional. Solo se usa la conexión directa cuando el pool no
    # está inicializado; los errores de SQL no deben ocultarse repitiendo la
    # misma consulta por otra ruta de acceso.
    try:
        from app.infrastructure.database.pool import get_db_pool
    except Exception:
        get_db_pool = None

    if get_db_pool is not None:
        try:
            pool = get_db_pool()
        except Exception:
            pool = None

        if pool is not None:
            with pool.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(query, params)
                return _read_query_result(cursor, one=one, dict_format=dict_format)

    # Conexión directa cuando el pool no está habilitado.
    with get_connection(readonly=True) as conn:
        cursor = conn.cursor()
        cursor.execute(query, params)
        return _read_query_result(cursor, one=one, dict_format=dict_format)


def _read_query_result(cursor, *, one: bool, dict_format: bool):
    """Lee solo las filas necesarias y aplica el formato solicitado."""
    if one:
        result = cursor.fetchone()
        if dict_format:
            return dict(result) if result else None
        return result

    results = cursor.fetchall()
    if dict_format:
        return [dict(row) for row in results]
    return results


def execute_write(query: str, params: tuple = ()) -> int:
    """
    Ejecuta una consulta de escritura (INSERT/UPDATE/DELETE).

    Args:
        query: Consulta SQL con placeholders (?)
        params: Parámetros para la consulta

    Returns:
        ID del último registro insertado o número de filas afectadas
    """
    started_at = time.perf_counter()
    try:
        with get_transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor.lastrowid if cursor.lastrowid else cursor.rowcount
    finally:
        _record_sql_metrics(started_at)


def execute_many(query: str, params_list: list) -> int:
    """
    Ejecuta múltiples escrituras en una sola transacción.

    Args:
        query: Consulta SQL con placeholders (?)
        params_list: Lista de tuplas de parámetros

    Returns:
        Número total de filas afectadas
    """
    started_at = time.perf_counter()
    try:
        with get_transaction() as conn:
            cursor = conn.cursor()
            cursor.executemany(query, params_list)
            return cursor.rowcount
    finally:
        _record_sql_metrics(started_at)


# =============================================================================
# COMPATIBILIDAD CON db.py ORIGINAL
# =============================================================================


@contextmanager
def get_db_connection():
    """
    Alias para compatibilidad con código existente.
    DEPRECATED: Usar get_connection() en su lugar.
    """
    with get_connection() as conn:
        yield conn


@contextmanager
def get_db_transaction():
    """
    Alias para compatibilidad con código existente.
    DEPRECATED: Usar get_transaction() en su lugar.
    """
    with get_transaction() as conn:
        yield conn


# =============================================================================
# UTILIDADES DE DEBUGGING
# =============================================================================


def log_slow_query(func):
    """Decorador para registrar queries lentas."""

    @wraps(func)
    def wrapper(*args, **kwargs):
        import time

        start = time.time()
        result = func(*args, **kwargs)
        elapsed_ms = (time.time() - start) * 1000

        if elapsed_ms > DatabaseConfig.SLOW_QUERY_THRESHOLD:
            logger.warning(f"Query lenta ({elapsed_ms:.0f}ms): {func.__name__}")
        return result

    return wrapper


def get_database_stats() -> dict:
    """
    Obtiene estadísticas de la base de datos.

    Returns:
        Dict con estadísticas (tamaño, tablas, etc.)
    """
    db_name = get_db_path()
    stats = {"path": db_name, "size_mb": 0, "tables": [], "total_rows": 0}

    try:
        if Path(db_name).exists():
            size_bytes = Path(db_name).stat().st_size
            stats["size_mb"] = round(size_bytes / (1024 * 1024), 2)

        with get_connection(readonly=True) as conn:
            cursor = conn.cursor()

            # Obtener tablas
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' " "ORDER BY name"
            )
            stats["tables"] = [row[0] for row in cursor.fetchall()]

            # Contar filas por tabla
            for table in stats["tables"]:
                if not table.startswith("sqlite_"):
                    # nosemgrep: python.lang.security.audit.hardcoded-sql-expression
                    # nosemgrep: python.lang.security.audit.hardcoded-sql-expression
                    # noqa: E501  # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
                    cursor.execute(f"SELECT COUNT(*) FROM `{table}`")
                    stats["total_rows"] += cursor.fetchone()[0]

    except Exception as e:
        logger.error(f"Error obteniendo estadísticas: {e}")

    return stats
