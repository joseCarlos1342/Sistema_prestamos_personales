import sqlite3

import pytest

from app.infrastructure.database.connection import init_db_config
from app.infrastructure.database.repositories.loan import LoanRepository


def _create_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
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
            estado TEXT DEFAULT 'activo',
            fecha_vencimiento TEXT,
            interes_mora_condonado REAL DEFAULT 0,
            interes_corriente_condonado REAL DEFAULT 0,
            capital_condonado REAL DEFAULT 0
        );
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
        );
        CREATE TABLE prestamos_riesgo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prestamo_id INTEGER NOT NULL,
            nivel_riesgo TEXT NOT NULL,
            dias_atraso INTEGER,
            probabilidad_impago REAL,
            fecha_clasificacion TEXT NOT NULL,
            razon_clasificacion TEXT
        );
        CREATE TABLE logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            accion TEXT NOT NULL,
            detalle TEXT,
            datos_json TEXT
        );
        """
    )


@pytest.fixture()
def loan_database(tmp_path):
    database_path = tmp_path / "loan-annulment.sqlite"
    connection = sqlite3.connect(database_path)
    _create_schema(connection)
    connection.execute(
        """
        INSERT INTO prestamos
            (nombre_cliente, monto, interes, fecha, estado)
        VALUES ('Cliente Test', 400000, 0.1, '2025-06-25', 'activo')
        """
    )
    connection.execute(
        """
        INSERT INTO abonos
            (prestamo_id, monto, fecha, monto_capital, monto_interes)
        VALUES (1, 200000, '2025-08-20', 125333.33, 74666.67)
        """
    )
    connection.execute(
        """
        INSERT INTO prestamos_riesgo
            (prestamo_id, nivel_riesgo, fecha_clasificacion)
        VALUES (1, 'BAJO', '2025-12-28')
        """
    )
    connection.commit()
    connection.close()

    init_db_config(str(database_path))
    yield database_path


def test_annul_loan_preserves_payment_and_risk_history(loan_database):
    repository = LoanRepository()

    assert repository.annul_loan(1, "Registro creado por error") is True

    with sqlite3.connect(loan_database) as connection:
        state = connection.execute(
            "SELECT estado FROM prestamos WHERE id = 1"
        ).fetchone()[0]
        payment_count = connection.execute(
            "SELECT COUNT(*) FROM abonos WHERE prestamo_id = 1"
        ).fetchone()[0]
        risk_count = connection.execute(
            "SELECT COUNT(*) FROM prestamos_riesgo WHERE prestamo_id = 1"
        ).fetchone()[0]

    assert state == "anulado"
    assert payment_count == 1
    assert risk_count == 1

    with sqlite3.connect(loan_database) as connection:
        audit = connection.execute(
            "SELECT accion, detalle, datos_json FROM logs"
        ).fetchone()

    assert audit[0] == "PRESTAMO_ANULADO"
    assert "Registro creado por error" in audit[1]
    assert '"actor": "sistema"' in audit[2]


def test_annul_loan_rejects_closed_loan(loan_database):
    with sqlite3.connect(loan_database) as connection:
        connection.execute("UPDATE prestamos SET estado = 'pagado' WHERE id = 1")
        connection.commit()

    with pytest.raises(ValueError, match="Solo se pueden anular préstamos activos"):
        LoanRepository().annul_loan(1, "Corrección")


def test_payment_counts_supports_dashboard_action_visibility(loan_database):
    counts = LoanRepository().get_payment_counts([1, 99])

    assert counts == {1: 1}
