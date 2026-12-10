#!/usr/bin/env python3
"""Línea base de rendimiento del motor original (Python).

Mide el cálculo de saldos de toda la cartera con `calcular_saldo_lote`
(mismas 2 consultas por lote que el arnés Rust).

Uso (desde la raíz del repo, sobre una COPIA de la BD):
    DATABASE_PATH=/tmp/opencode/bench/database.sqlite \
        .venv/bin/python rust/scripts/bench_python.py 50
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.domain.services.financial import get_financial_service  # noqa: E402
from app.infrastructure.database.connection import execute_query  # noqa: E402


def main() -> int:
    iterations = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    ids = [row[0] for row in execute_query("SELECT id FROM prestamos ORDER BY id")]
    service = get_financial_service()

    # Calentamiento.
    warmup = service.calcular_saldo_lote(ids)
    checksum = sum((saldo.total for saldo in warmup.values()), start=0)
    loans = len(warmup)

    samples = []
    for _ in range(iterations):
        start = time.perf_counter()
        service.calcular_saldo_lote(ids)
        samples.append(time.perf_counter() - start)

    total = sum(samples)
    print(
        f"python iterations={iterations} loans={loans} "
        f"elapsed={total:.6f}s per_iteration={total / iterations:.6f}s "
        f"median={statistics.median(samples):.6f}s checksum={checksum:.2f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
