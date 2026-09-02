"""Auditoría de datos financieros en modo exclusivamente lectura.

El script no actualiza estados, abonos ni ningún otro registro. Está pensado
para ejecutarse primero contra una copia de producción antes de una migración.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict


def _open_read_only(database_path: Path) -> sqlite3.Connection:
    """Abre SQLite con modo ``ro`` para impedir escrituras accidentales."""
    uri = f"file:{database_path.resolve()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def audit_database(connection: sqlite3.Connection) -> Dict[str, Any]:
    """Devuelve hallazgos agregados sin incluir nombres de clientes."""
    state_counts = {
        row["estado"]: row["cantidad"]
        for row in connection.execute(
            "SELECT estado, COUNT(*) AS cantidad FROM prestamos GROUP BY estado"
        )
    }

    closed_residuals = [
        dict(row)
        for row in connection.execute(
            """
            SELECT p.id, p.estado, ROUND(p.monto, 2) AS principal,
                   ROUND(
                       p.monto - COALESCE(SUM(
                           CASE
                               WHEN LOWER(a.tipo) = 'capital' THEN a.monto
                               WHEN LOWER(a.tipo) IN (
                                   'total', 'mixto', 'capital_interes'
                               ) THEN COALESCE(a.monto_capital, 0)
                               ELSE 0
                           END
                       ), 0) - COALESCE(p.capital_condonado, 0), 2
                   ) AS capital_residual
            FROM prestamos p
            LEFT JOIN abonos a ON a.prestamo_id = p.id
            WHERE p.estado IN ('pagado', 'refinanciado', 'consolidado', 'anulado')
            GROUP BY p.id
            HAVING capital_residual > 0.01
            ORDER BY p.id
            """
        )
    ]

    component_mismatches = [
        dict(row)
        for row in connection.execute(
            """
            SELECT id, prestamo_id, tipo, ROUND(monto, 2) AS monto,
                   ROUND(
                       monto - COALESCE(monto_capital, 0)
                             - COALESCE(monto_interes, 0)
                             - COALESCE(monto_interes_mora, 0)
                             - COALESCE(monto_interes_extra, 0), 2
                   ) AS diferencia
            FROM abonos
            WHERE tipo IN ('total', 'mixto', 'capital_interes')
              AND ABS(
                  monto - COALESCE(monto_capital, 0)
                        - COALESCE(monto_interes, 0)
                        - COALESCE(monto_interes_mora, 0)
                        - COALESCE(monto_interes_extra, 0)
              ) > 0.01
            ORDER BY id
            """
        )
    ]

    restructured_without_relation = [
        dict(row)
        for row in connection.execute(
            """
            SELECT p.id, p.estado, ROUND(p.monto, 2) AS principal
            FROM prestamos p
            WHERE p.estado = 'refinanciado'
              AND NOT EXISTS (
                  SELECT 1 FROM refinanciamientos r
                  WHERE r.prestamo_original_id = p.id
              )
            UNION ALL
            SELECT p.id, p.estado, ROUND(p.monto, 2) AS principal
            FROM prestamos p
            WHERE p.estado = 'consolidado'
              AND NOT EXISTS (
                  SELECT 1 FROM consolidacion_prestamos cp
                  WHERE cp.prestamo_original_id = p.id
              )
            ORDER BY id
            """
        )
    ]

    possible_duplicate_payments = [
        dict(row)
        for row in connection.execute(
            """
            SELECT prestamo_id, fecha, ROUND(monto, 2) AS monto,
                   COUNT(*) AS ocurrencias
            FROM abonos
            WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
            GROUP BY prestamo_id, fecha, ROUND(monto, 2)
            HAVING COUNT(*) > 1
            ORDER BY prestamo_id, fecha
            """
        )
    ]

    pagados_con_residual = [
        row for row in closed_residuals if row["estado"] == "pagado"
    ]
    reestructurados_con_residual = [
        row for row in closed_residuals if row["estado"] != "pagado"
    ]

    return {
        "read_only": True,
        "integrity_check": connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0],
        "counts": {
            "prestamos": connection.execute(
                "SELECT COUNT(*) FROM prestamos"
            ).fetchone()[0],
            "abonos": connection.execute("SELECT COUNT(*) FROM abonos").fetchone()[0],
            "estados": state_counts,
        },
        "anomalies": {
            "paid_loans_with_capital_residual": pagados_con_residual,
            "payment_component_mismatches": component_mismatches,
            "restructured_loans_without_relation": restructured_without_relation,
            "possible_duplicate_payments": possible_duplicate_payments,
            "non_positive_payments": connection.execute(
                "SELECT COUNT(*) FROM abonos WHERE monto <= 0"
            ).fetchone()[0],
            "future_payments": connection.execute(
                "SELECT COUNT(*) FROM abonos WHERE date(fecha) > date('now')"
            ).fetchone()[0],
            "unknown_payment_types": [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT tipo, COUNT(*) AS cantidad, ROUND(SUM(monto), 2) AS monto
                    FROM abonos
                    WHERE tipo NOT IN (
                        'capital', 'interes', 'total', 'mixto',
                        'capital_interes', 'condonacion_capital',
                        'condonacion_interes', 'refinanciamiento', 'consolidacion'
                    )
                    GROUP BY tipo
                    ORDER BY tipo
                    """
                )
            ],
        },
        "protected_closed_records": {
            "restructured_loans_with_residual": reestructurados_con_residual,
            "automatic_state_changes_allowed": False,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "database",
        nargs="?",
        default="database.sqlite",
        help="Ruta a la copia SQLite que se auditará",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Devuelve código 1 si encuentra anomalías",
    )
    args = parser.parse_args()

    with _open_read_only(Path(args.database)) as connection:
        result = audit_database(connection)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        anomalies = result["anomalies"]
        has_anomalies = any(
            bool(value) if isinstance(value, (list, dict)) else value > 0
            for value in anomalies.values()
        )
        if args.strict and has_anomalies:
            sys.exit(1)


if __name__ == "__main__":
    main()
