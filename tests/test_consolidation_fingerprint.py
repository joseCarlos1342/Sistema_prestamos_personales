# -*- coding: utf-8 -*-
"""
Pruebas de regresión para la huella de abonos usada en el control de
concurrencia de consolidaciones y refinanciamientos.

Contexto del bug corregido
---------------------------
El servicio de consolidación captura una "huella" de los abonos de un préstamo
ANTES de abrir la transacción (``_capturar_versiones_abonos``) y la recalcula
DENTRO de la transacción (``_obtener_huella_abonos``). Si ambas huellas no
coinciden, la operación se aborta con:

    "El préstamo cambió mientras se preparaba el refinanciamiento/consolidación"

El defecto original hacía que ``_capturar_versiones_abonos`` devolviera el
``COUNT`` como ``str`` mientras que ``_obtener_huella_abonos`` lo devolvía como
``int``. Para cualquier préstamo con al menos un abono, las huellas nunca
coincidían (``"3" != 3``) y TODAS las consolidaciones/refinanciamientos fallaban.

Estas pruebas garantizan que ambas funciones produzcan huellas idénticas para
el mismo estado de la base de datos.
"""

import os
import sqlite3
import tempfile

import pytest

from app.infrastructure.database.connection import get_transaction
from app.domain.services.consolidation import ConsolidationService


def _crear_esquema(conn: sqlite3.Connection) -> None:
    """Crea las tablas mínimas necesarias para las pruebas."""
    conn.execute(
        """
        CREATE TABLE prestamos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_cliente TEXT NOT NULL,
            monto REAL NOT NULL,
            interes REAL NOT NULL,
            fecha TEXT NOT NULL,
            observaciones TEXT,
            cuotas INTEGER,
            frecuencia_pago TEXT DEFAULT 'mensual',
            estado TEXT DEFAULT 'activo'
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE abonos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prestamo_id INTEGER NOT NULL,
            monto REAL NOT NULL,
            fecha TEXT NOT NULL,
            observaciones TEXT,
            tipo TEXT DEFAULT 'total',
            monto_capital REAL DEFAULT 0,
            monto_interes REAL DEFAULT 0,
            monto_interes_mora REAL DEFAULT 0,
            monto_interes_extra REAL DEFAULT 0
        )
        """
    )


def _insertar_prestamo(conn: sqlite3.Connection, nombre: str = "Cliente Test") -> int:
    cursor = conn.execute(
        """
        INSERT INTO prestamos
            (nombre_cliente, monto, interes, fecha, cuotas, frecuencia_pago, estado)
        VALUES (?, ?, ?, ?, ?, ?, 'activo')
        """,
        (nombre, 1000.0, 0.05, "2026-01-01", 12, "mensual"),
    )
    return cursor.lastrowid


def _insertar_abono(
    conn: sqlite3.Connection,
    prestamo_id: int,
    monto: float,
    capital: float,
    interes: float,
    interes_extra: float = 0.0,
) -> None:
    conn.execute(
        """
        INSERT INTO abonos
            (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes,
             monto_interes_extra)
        VALUES (?, ?, ?, 'parcial', ?, ?, ?)
        """,
        (prestamo_id, monto, "2026-02-01", capital, interes, interes_extra),
    )


@pytest.fixture()
def temp_db(monkeypatch):
    """Crea una base de datos SQLite temporal y la expone vía DATABASE_PATH."""
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    monkeypatch.setenv("DATABASE_PATH", path)

    conn = sqlite3.connect(path)
    try:
        _crear_esquema(conn)
        conn.commit()
    finally:
        conn.close()

    yield path

    try:
        os.remove(path)
    except OSError:
        pass


def _huella_en_transaccion(prestamo_id: int) -> tuple:
    """Obtiene la huella tal como se calcula dentro de una transacción."""
    with get_transaction() as conn:
        cursor = conn.cursor()
        return ConsolidationService._obtener_huella_abonos(cursor, prestamo_id)


def test_huellas_coinciden_con_abonos(temp_db):
    """El caso real: un préstamo con abonos debe producir huellas idénticas."""
    conn = sqlite3.connect(temp_db)
    try:
        pid = _insertar_prestamo(conn)
        _insertar_abono(conn, pid, monto=300.0, capital=250.0, interes=50.0)
        _insertar_abono(conn, pid, monto=200.0, capital=180.0, interes=20.0)
        _insertar_abono(
            conn, pid, monto=100.0, capital=90.0, interes=5.0, interes_extra=5.0
        )
        conn.commit()
    finally:
        conn.close()

    capturada = ConsolidationService._capturar_versiones_abonos([pid])[pid]
    dentro_tx = _huella_en_transaccion(pid)

    assert capturada == dentro_tx, (
        "Las huellas deben coincidir para el mismo estado; "
        f"capturada={capturada!r} dentro_tx={dentro_tx!r}"
    )


def test_huellas_coinciden_sin_abonos(temp_db):
    """Un préstamo sin abonos también debe producir huellas idénticas."""
    conn = sqlite3.connect(temp_db)
    try:
        pid = _insertar_prestamo(conn)
        conn.commit()
    finally:
        conn.close()

    capturada = ConsolidationService._capturar_versiones_abonos([pid])[pid]
    dentro_tx = _huella_en_transaccion(pid)

    assert capturada == dentro_tx


def test_tipos_de_huella_son_consistentes(temp_db):
    """Regresión directa del bug: todos los elementos deben ser del mismo tipo.

    El defecto original dejaba el COUNT como int en una función y como str en
    la otra. Verificamos explícitamente que ambas devuelvan solo strings.
    """
    conn = sqlite3.connect(temp_db)
    try:
        pid = _insertar_prestamo(conn)
        _insertar_abono(conn, pid, monto=300.0, capital=250.0, interes=50.0)
        conn.commit()
    finally:
        conn.close()

    capturada = ConsolidationService._capturar_versiones_abonos([pid])[pid]
    dentro_tx = _huella_en_transaccion(pid)

    assert all(isinstance(v, str) for v in capturada), capturada
    assert all(isinstance(v, str) for v in dentro_tx), dentro_tx
    # El primer elemento es el COUNT; antes fallaba por ("1" != 1).
    assert capturada[0] == dentro_tx[0] == "1"


def test_huellas_coinciden_multiples_prestamos(temp_db):
    """La captura por lotes debe coincidir préstamo por préstamo."""
    conn = sqlite3.connect(temp_db)
    try:
        pid1 = _insertar_prestamo(conn, "Cliente Uno")
        pid2 = _insertar_prestamo(conn, "Cliente Dos")
        # pid1 con abonos, pid2 sin abonos (caso mixto)
        _insertar_abono(conn, pid1, monto=500.0, capital=400.0, interes=100.0)
        _insertar_abono(conn, pid1, monto=250.0, capital=200.0, interes=50.0)
        conn.commit()
    finally:
        conn.close()

    capturadas = ConsolidationService._capturar_versiones_abonos([pid1, pid2])

    assert capturadas[pid1] == _huella_en_transaccion(pid1)
    assert capturadas[pid2] == _huella_en_transaccion(pid2)


def test_huella_detecta_cambio_real(temp_db):
    """Si se agrega un abono, la huella debe cambiar (la protección sigue viva)."""
    conn = sqlite3.connect(temp_db)
    try:
        pid = _insertar_prestamo(conn)
        _insertar_abono(conn, pid, monto=300.0, capital=250.0, interes=50.0)
        conn.commit()
    finally:
        conn.close()

    huella_inicial = ConsolidationService._capturar_versiones_abonos([pid])[pid]

    conn = sqlite3.connect(temp_db)
    try:
        _insertar_abono(conn, pid, monto=100.0, capital=90.0, interes=10.0)
        conn.commit()
    finally:
        conn.close()

    huella_posterior = _huella_en_transaccion(pid)

    assert huella_inicial != huella_posterior
