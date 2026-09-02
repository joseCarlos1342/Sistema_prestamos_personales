#!/usr/bin/env python3
"""Genera una cartera E2E determinista en una SQLite aislada.

Ejemplo:
    PERF_ADMIN_PASSWORD='...' python scripts/seed_performance.py \
        --database /tmp/opencode/perf/prestamos.sqlite --profile medium --reset

La semilla nunca permite apuntar a ``database.sqlite`` por accidente.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

PROFILES = {
    "small": {"clients": 100, "loans_per_client": 3, "payments_per_loan": 3},
    "medium": {"clients": 10_000, "loans_per_client": 3, "payments_per_loan": 3},
    "large": {"clients": 25_000, "loans_per_client": 3, "payments_per_loan": 3},
}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, help="Ruta de SQLite temporal")
    parser.add_argument("--profile", choices=PROFILES, default="medium")
    parser.add_argument("--reset", action="store_true", help="Borra la base indicada")
    parser.add_argument(
        "--admin-username",
        default=os.environ.get("PERF_ADMIN_USERNAME", "perf_admin"),
    )
    return parser.parse_args()


def _validate_target(path: Path, reset: bool) -> None:
    resolved = path.resolve()
    forbidden = {
        Path("database.sqlite").resolve(),
        Path("database_test.sqlite").resolve(),
    }
    if resolved in forbidden:
        raise SystemExit("Refusando sembrar una base de datos del proyecto")
    if resolved.exists() and not reset:
        raise SystemExit("La base ya existe; use --reset para reemplazarla")
    path.parent.mkdir(parents=True, exist_ok=True)
    if reset and resolved.exists():
        resolved.unlink()


def _configure_schema(database: Path) -> None:
    os.environ["DATABASE_PATH"] = str(database)
    from app.infrastructure.database.schema import init_database

    init_database()


def _client_rows(client_count: int):
    today = date.today()
    for client_id in range(1, client_count + 1):
        registered = today - timedelta(days=(client_id * 7) % 900)
        score = 450 + (client_id * 37) % 401
        category = "BAJO" if score >= 700 else "ALTO" if score < 550 else "MEDIO"
        yield (
            f"Cliente E2E {client_id:05d}",
            registered.isoformat(),
            score,
            category,
            3,
            3600,
            2.0 + (client_id % 8),
            1,
            2,
            (registered + timedelta(days=30)).isoformat(),
            "Dataset sintético de rendimiento",
            today.isoformat(),
        )


def _loan_rows(client_count: int, loans_per_client: int):
    today = date.today()
    loan_id = 1
    for client_id in range(1, client_count + 1):
        client_name = f"Cliente E2E {client_id:05d}"
        for sequence in range(loans_per_client):
            issued = today - timedelta(days=(loan_id * 11) % 720)
            status_bucket = loan_id % 20
            status = (
                "pagado"
                if status_bucket < 4
                else "refinanciado"
                if status_bucket == 4
                else "consolidado"
                if status_bucket == 5
                else "activo"
            )
            due_date = issued + timedelta(days=30 + (sequence * 15))
            yield (
                client_name,
                1000 + (loan_id % 20) * 250,
                0.02 + (sequence * 0.005),
                issued.isoformat(),
                "Dataset sintético de rendimiento",
                12 if sequence != 2 else 0,
                "quincenal" if sequence == 1 else "mensual",
                status,
                due_date.isoformat(),
                0,
                0,
                0,
            )
            loan_id += 1


def _payment_rows(loan_count: int, payments_per_loan: int):
    payment_id = 1
    for loan_id in range(1, loan_count + 1):
        for sequence in range(payments_per_loan):
            paid_date = date.today() - timedelta(days=((loan_id + sequence) * 13) % 540)
            capital = 100 + (loan_id % 5) * 10
            interest = 20 + sequence * 5
            yield (
                loan_id,
                capital + interest,
                paid_date.isoformat(),
                "Abono sintético",
                "mixto" if sequence % 2 else "total",
                capital,
                interest,
                0,
                0,
            )
            payment_id += 1


def _cashflow_rows(count: int):
    today = date.today()
    for movement_id in range(1, count + 1):
        yield (
            (today - timedelta(days=movement_id % 730)).isoformat(),
            "INGRESO" if movement_id % 3 else "EGRESO",
            f"Movimiento E2E {movement_id:05d}",
            100 + (movement_id % 50) * 25,
            None,
            "Dataset sintético de rendimiento",
            1,
            0,
        )


def seed(database: Path, profile_name: str, admin_username: str) -> dict[str, int]:
    password = os.environ.get("PERF_ADMIN_PASSWORD")
    if not password or len(password) < 12:
        raise SystemExit("Defina PERF_ADMIN_PASSWORD con al menos 12 caracteres")

    profile = PROFILES[profile_name]
    client_count = profile["clients"]
    loan_count = client_count * profile["loans_per_client"]
    payment_count = loan_count * profile["payments_per_loan"]
    _configure_schema(database)

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        connection.executemany(
            """
            INSERT INTO clientes (
                nombre, fecha_registro, puntaje_crediticio, categoria_riesgo,
                total_prestamos_historicos, total_abonado_historico,
                promedio_dias_pago, prestamos_finalizados, prestamos_activos,
                ultimo_prestamo, observaciones_cliente, fecha_ultima_actualizacion
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _client_rows(client_count),
        )
        connection.executemany(
            """
            INSERT INTO prestamos (
                nombre_cliente, monto, interes, fecha, observaciones, cuotas,
                frecuencia_pago, estado, fecha_vencimiento,
                interes_mora_condonado, interes_corriente_condonado, capital_condonado
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _loan_rows(client_count, profile["loans_per_client"]),
        )
        connection.executemany(
            """
            INSERT INTO abonos (
                prestamo_id, monto, fecha, observaciones, tipo,
                monto_capital, monto_interes, monto_interes_mora, monto_interes_extra
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _payment_rows(loan_count, profile["payments_per_loan"]),
        )
        connection.executemany(
            """
            INSERT INTO movimientos_flujo_caja (
                fecha_movimiento, tipo_movimiento, concepto, monto,
                cliente_nombre, observaciones, es_automatico, esta_obsoleto
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _cashflow_rows(client_count * 3),
        )
        connection.commit()

    from app.infrastructure.security.auth import AuthManager

    AuthManager(str(database), create_default_admin=False).create_user(
        admin_username, password
    )
    return {
        "clientes": client_count,
        "prestamos": loan_count,
        "abonos": payment_count,
        "movimientos": client_count * 3,
    }


def main() -> int:
    args = _parse_args()
    database = Path(args.database)
    _validate_target(database, args.reset)
    counts = seed(database, args.profile, args.admin_username)
    print("Seed E2E completada:")
    for table, count in counts.items():
        print(f"  {table}: {count:,}")
    print(f"  admin: {args.admin_username}")
    print(f"  database: {database.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
