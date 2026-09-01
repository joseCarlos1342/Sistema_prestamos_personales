import sqlite3
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.domain.entities import EstadoPrestamo, SaldoPendiente
from app.domain.services.financial import FinancialService
from app.domain.validators import PaymentValidator
from app.infrastructure.database import connection as database_connection


def test_payment_amount_preserves_decimal_and_accepts_one_cent():
    result = PaymentValidator.validate_payment_amount("0.01")

    assert result.is_valid is True
    assert result.value == Decimal("0.01")
    assert isinstance(result.value, Decimal)


def test_preview_applies_interest_then_capital_then_overpayment(monkeypatch):
    prestamo = SimpleNamespace(
        estado=EstadoPrestamo.ACTIVO,
        fecha=date(2026, 1, 1),
    )
    monkeypatch.setattr(
        "app.infrastructure.database.repositories.loan.get_loan_repository",
        lambda: SimpleNamespace(get_by_id=lambda _loan_id: prestamo),
    )
    monkeypatch.setattr(
        "app.infrastructure.database.repositories.payment.get_payment_repository",
        lambda: SimpleNamespace(get_last_payment_date=lambda _loan_id: None),
    )
    service = FinancialService()
    monkeypatch.setattr(
        service,
        "calcular_saldo_pendiente",
        lambda *_args, **_kwargs: SaldoPendiente(
            capital_pendiente=Decimal("1000.00"),
            interes_corriente=Decimal("100.00"),
        ),
    )

    preview = service.previsualizar_abono(
        prestamo_id=1,
        monto=Decimal("1250.00"),
        fecha=date(2026, 8, 27),
    )

    assert preview["interes"] == Decimal("100.00")
    assert preview["capital"] == Decimal("1000.00")
    assert preview["interes_extra"] == Decimal("150.00")
    assert preview["saldo_final"] == Decimal("0.00")


def test_registration_persists_automatic_breakdown_in_one_transaction(monkeypatch):
    service = FinancialService()
    statements = []
    values = {}

    class ConnectionProbe:
        def execute(self, query, params):
            statements.append(query)
            if "INSERT INTO abonos" in query:
                values.update(
                    {
                        "tipo": params[3],
                        "capital": params[5],
                        "interes": params[6],
                        "extra": params[7],
                    }
                )
            return SimpleNamespace(lastrowid=77)

    @contextmanager
    def transaction_probe():
        yield ConnectionProbe()

    monkeypatch.setattr(
        "app.domain.services.financial.get_transaction", transaction_probe
    )
    monkeypatch.setattr(
        service,
        "previsualizar_abono",
        lambda **_kwargs: {
            "monto": Decimal("1250.00"),
            "capital": Decimal("1000.00"),
            "interes": Decimal("100.00"),
            "interes_extra": Decimal("150.00"),
            "saldo_final": Decimal("0.00"),
        },
    )

    assert service.registrar_abono(1, Decimal("1250.00"), date.today()) == 77
    assert values == {
        "tipo": "total",
        "capital": 1000.0,
        "interes": 100.0,
        "extra": 150.0,
    }
    assert any("UPDATE prestamos" in statement for statement in statements)


def test_real_sqlite_registration_keeps_overpayment_and_closes_loan(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "payments.sqlite"
    monkeypatch.setattr(database_connection, "get_db_path", lambda: str(database_path))
    connection = sqlite3.connect(database_path)
    connection.executescript(
        """
        CREATE TABLE prestamos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_cliente TEXT NOT NULL,
            monto REAL NOT NULL,
            interes REAL NOT NULL,
            fecha TEXT NOT NULL,
            observaciones TEXT,
            cuotas INTEGER DEFAULT 1,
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
        INSERT INTO prestamos
        (nombre_cliente, monto, interes, fecha, cuotas, frecuencia_pago, estado)
        VALUES ('Cliente', 1000, 0, '2026-01-01', 1, 'mensual', 'activo');
        """
    )
    connection.commit()
    connection.close()

    abono_id = FinancialService().registrar_abono(
        1, Decimal("1250.00"), date(2026, 8, 31)
    )

    with sqlite3.connect(database_path) as connection:
        abono = connection.execute(
            "SELECT tipo, monto_capital, monto_interes, monto_interes_extra "
            "FROM abonos WHERE id = ?",
            (abono_id,),
        ).fetchone()
        estado = connection.execute(
            "SELECT estado FROM prestamos WHERE id = 1"
        ).fetchone()[0]

    assert abono == ("total", 1000.0, 0.0, 250.0)
    assert estado == "pagado"
