#!/usr/bin/env python3
"""Genera fixtures dorados de SALDOS y PREVISUALIZACIÓN de abonos.

Crea una base de datos SQLite sintética con préstamos y abonos variados,
ejecuta el motor Python original sobre ella (`calcular_saldo_pendiente` y
`previsualizar_abono`) y guarda:
- `balances.sqlite`: la BD (compatible con el motor Rust).
- `balances_golden.json`: casos con el resultado esperado.

Uso (desde la raíz del repo):
    .venv/bin/python rust/scripts/gen_golden_balances.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "rust" / "crates" / "app" / "tests" / "fixtures"
REFERENCE = date(2026, 12, 9)

workdir = Path(tempfile.mkdtemp(prefix="golden-balances-"))
db_path = workdir / "balances.sqlite"
os.environ["DATABASE_PATH"] = str(db_path)
sys.path.insert(0, str(ROOT))

from app.infrastructure.database.schema import init_database  # noqa: E402
from app.domain.services.financial import get_financial_service  # noqa: E402
from app.infrastructure.database.connection import get_transaction  # noqa: E402

init_database()
FS = get_financial_service()

LOANS = [
    # (id, cliente, monto, interes, fecha, cuotas, frecuencia, vencimiento, estado,
    #  capital_condonado, interes_condonado)
    (1, "Ana Perez", "1000.00", "0.03", "2024-01-01", 10, "mensual", "2024-02-01", "activo", "0", "0"),
    (2, "Beto Ruiz", "2500.00", "0.025", "2024-03-15", 6, "quincenal", "2024-04-01", "activo", "50.00", "10.00"),
    (3, "Carla Gomez", "800.00", "0.04", "2024-05-01", 4, "mensual", None, "activo", "0", "0"),
    (4, "David Mora", "1500.00", "0.03", "2024-02-01", None, "mensual", None, "activo", "0", "0"),
    (5, "Elena Rios", "500.00", "0.02", "2024-01-10", 3, "mensual", "2024-02-10", "pagado", "0", "0"),
    (6, "Ana Perez", "1200.00", "0.035", "2024-06-01", 8, "mensual", "2024-07-01", "activo", "0", "0"),
]

# (id, prestamo_id, monto, fecha, tipo, monto_capital, monto_interes, extra)
PAYMENTS = [
    (1, 1, "200.00", "2024-01-31", "capital", "200.00", "0", "0"),
    (2, 1, "100.00", "2024-02-15", "interes", "0", "100.00", "0"),
    (3, 1, "300.00", "2024-03-01", "total", "250.00", "50.00", "0"),
    (4, 2, "400.00", "2024-04-01", "total", "300.00", "100.00", "0"),
    (5, 2, "150.00", "2024-04-16", "mixto", "100.00", "50.00", "0"),
    (6, 3, "120.00", "2024-05-20", "capital_interes", "80.00", "40.00", "0"),
    (7, 4, "500.00", "2024-03-01", "capital", "500.00", "0", "0"),
    (8, 5, "700.00", "2024-02-10", "total", "500.00", "200.00", "0"),
    (9, 6, "100.00", "2024-07-01", "capital", "100.00", "0", "0"),
    # Asiento de reestructuración: debe ignorarse en el interés.
    (10, 1, "50.00", "2024-04-01", "refinanciamiento", "50.00", "0", "0"),
    # Condonación como abono: también se ignora.
    (11, 4, "25.00", "2024-04-01", "condonacion_interes", "0", "25.00", "0"),
]


def seed() -> None:
    with get_transaction() as conn:
        for loan in LOANS:
            conn.execute(
                """INSERT INTO prestamos
                   (id, nombre_cliente, monto, interes, fecha, cuotas, frecuencia_pago,
                    fecha_vencimiento, estado, capital_condonado, interes_corriente_condonado)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                loan,
            )
        for payment in PAYMENTS:
            conn.execute(
                """INSERT INTO abonos
                   (id, prestamo_id, monto, fecha, tipo, monto_capital, monto_interes,
                    monto_interes_extra)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                payment,
            )


def main() -> None:
    seed()
    balances = []
    for loan_id in (1, 2, 3, 4, 5, 6):
        for until in (date(2024, 6, 1), date(2025, 1, 1), REFERENCE):
            saldo = FS.calcular_saldo_pendiente(loan_id, fecha_hasta=until)
            balances.append(
                {
                    "loan_id": loan_id,
                    "until": until.isoformat(),
                    "expected": {
                        "capital": str(saldo.capital_pendiente),
                        "interest": str(saldo.interes_corriente),
                        "days_overdue": saldo.dias_atraso,
                    },
                }
            )

    previews = []
    cases = [
        (1, "100.00", date(2024, 5, 1)),
        (1, "500.00", date(2024, 5, 1)),
        (1, "5000.00", date(2024, 5, 1)),
        (2, "10.00", date(2024, 5, 1)),
        (2, "1000.00", date(2024, 6, 1)),
        (3, "0.01", date(2024, 6, 1)),
        (4, "750.00", date(2024, 6, 1)),
        (6, "1.00", date(2024, 8, 1)),
        # Errores esperados: préstamo pagado, fecha anterior al último pago,
        # monto inválido, préstamo inexistente.
        (5, "10.00", date(2024, 8, 1)),
        (1, "10.00", date(2024, 1, 1)),
        (1, "0", date(2024, 5, 1)),
        (99, "10.00", date(2024, 5, 1)),
    ]
    for loan_id, amount, when in cases:
        entry = {
            "loan_id": loan_id,
            "amount": amount,
            "date": when.isoformat(),
            "today": REFERENCE.isoformat(),
        }
        try:
            preview = FS.previsualizar_abono(loan_id, Decimal(amount), when)
            entry["expected"] = {
                "capital": str(preview["capital"]),
                "interest": str(preview["interes"]),
                "extra": str(preview["interes_extra"]),
                "final_balance": str(preview["saldo_final"]),
            }
        except (ValueError, RuntimeError) as error:
            entry["expected_error"] = str(error)
        previews.append(entry)

    FIXTURES.mkdir(parents=True, exist_ok=True)
    shutil.copy(db_path, FIXTURES / "balances.sqlite")
    payload = {
        "reference": REFERENCE.isoformat(),
        "balances": balances,
        "previews": previews,
    }
    output = FIXTURES / "balances_golden.json"
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Escrito {output} ({output.stat().st_size} bytes) y balances.sqlite")
    shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()
