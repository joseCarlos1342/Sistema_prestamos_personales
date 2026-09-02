#!/usr/bin/env python3
"""Benchmark reproducible de cálculos batch sobre SQLite.

Uso:
    python scripts/benchmark_performance.py
    python scripts/benchmark_performance.py --sizes 1000 10000 100000

El benchmark usa una base temporal y no modifica la base de datos del proyecto.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))


def _create_database(path: str, loan_count: int) -> None:
    """Crea el dataset mínimo requerido por FinancialService."""
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE prestamos (
                id INTEGER PRIMARY KEY,
                nombre_cliente TEXT NOT NULL,
                monto NUMERIC NOT NULL,
                interes NUMERIC NOT NULL,
                fecha TEXT NOT NULL,
                observaciones TEXT,
                cuotas INTEGER,
                frecuencia_pago TEXT,
                fecha_vencimiento TEXT,
                estado TEXT,
                capital_condonado NUMERIC DEFAULT 0,
                interes_corriente_condonado NUMERIC DEFAULT 0
            );
            CREATE TABLE abonos (
                id INTEGER PRIMARY KEY,
                prestamo_id INTEGER NOT NULL,
                tipo TEXT NOT NULL,
                fecha TEXT NOT NULL,
                monto NUMERIC NOT NULL,
                monto_capital NUMERIC NOT NULL,
                monto_interes NUMERIC NOT NULL
            );
            """
        )
        connection.executemany(
            """
            INSERT INTO prestamos (
                id, nombre_cliente, monto, interes, fecha, observaciones,
                cuotas, frecuencia_pago, fecha_vencimiento, estado,
                capital_condonado, interes_corriente_condonado
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                (
                    loan_id,
                    f"Cliente {loan_id}",
                    1000,
                    0.03,
                    "2026-01-01",
                    "",
                    10,
                    "mensual",
                    None,
                    "activo",
                    0,
                    0,
                )
                for loan_id in range(1, loan_count + 1)
            ),
        )
        connection.commit()


def benchmark_size(loan_count: int) -> dict[str, int | float]:
    """Mide tiempo y memoria lógica del cálculo batch para un tamaño."""
    from app.domain.services.financial import FinancialService

    with tempfile.NamedTemporaryFile(suffix=".sqlite") as database_file:
        _create_database(database_file.name, loan_count)
        previous_database_path = os.environ.get("DATABASE_PATH")
        os.environ["DATABASE_PATH"] = database_file.name
        try:
            loan_ids = list(range(1, loan_count + 1))
            started_at = time.perf_counter()
            result = FinancialService().calcular_saldo_lote(loan_ids)
            elapsed_ms = (time.perf_counter() - started_at) * 1000
        finally:
            if previous_database_path is None:
                os.environ.pop("DATABASE_PATH", None)
            else:
                os.environ["DATABASE_PATH"] = previous_database_path

    return {
        "loans": loan_count,
        "results": len(result),
        "elapsed_ms": round(elapsed_ms, 2),
        "loans_per_second": round(loan_count / (elapsed_ms / 1000), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sizes",
        nargs="+",
        type=int,
        default=[1000, 10000],
        help="Tamaños de cartera a medir (por defecto: 1000 10000).",
    )
    args = parser.parse_args()

    if any(size <= 0 for size in args.sizes):
        parser.error("todos los tamaños deben ser positivos")

    print("SQLite batch benchmark (base temporal)")
    for size in args.sizes:
        result = benchmark_size(size)
        print(
            f"{result['loans']:>8} loans | "
            f"{result['elapsed_ms']:>10.2f} ms | "
            f"{result['loans_per_second']:>12.2f} loans/s | "
            f"results={result['results']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
