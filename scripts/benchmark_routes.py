#!/usr/bin/env python3
"""Mide rutas Flask autenticadas sobre una base performance ya sembrada.

Uso:
    PERF_ADMIN_PASSWORD='...' FLASK_ENV=performance \
    DATABASE_PATH=/tmp/opencode/perf-test.sqlite \
    python scripts/benchmark_routes.py --runs 3
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

ROUTES = (
    ("dashboard", "/"),
    ("dashboard_unificado", "/dashboard_unificado"),
    ("alertas", "/alertas"),
    ("riesgo", "/panel_riesgo"),
    ("calendario", "/calendario"),
    ("clientes", "/clientes/"),
    ("flujo_caja", "/flujo_caja/"),
    ("dashboard_api", "/api/dashboard-stats"),
    ("offline_loans", "/api/offline/loans"),
    ("offline_clients", "/api/offline/clients"),
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--json", dest="json_path", type=Path)
    return parser.parse_args()


def _timing_header(value: str | None, key: str) -> float | None:
    if not value:
        return None
    for item in value.split(","):
        name, _, rest = item.strip().partition(";")
        if name != key:
            continue
        for part in rest.split(";"):
            if part.startswith("dur="):
                try:
                    return float(part[4:])
                except ValueError:
                    return None
    return None


def benchmark(runs: int) -> list[dict]:
    if runs <= 0:
        raise SystemExit("--runs debe ser positivo")
    username = os.environ.get("PERF_ADMIN_USERNAME", "perf_admin")
    password = os.environ.get("PERF_ADMIN_PASSWORD")
    if not password:
        raise SystemExit("Defina PERF_ADMIN_PASSWORD para el usuario E2E")

    from app import create_app

    app = create_app("performance")
    app.config["WTF_CSRF_ENABLED"] = False
    results = []
    with app.test_client() as client:
        login = client.post(
            "/auth/login",
            data={"username": username, "password": password},
            follow_redirects=False,
        )
        if login.status_code not in {302, 303}:
            raise SystemExit(f"Login E2E falló con HTTP {login.status_code}")

        for route_name, route in ROUTES:
            for _ in range(1):
                client.get(route)
            samples = []
            for _ in range(runs):
                started_at = time.perf_counter()
                response = client.get(route)
                elapsed_ms = (time.perf_counter() - started_at) * 1000
                server_timing = response.headers.get("Server-Timing")
                samples.append(
                    {
                        "status": response.status_code,
                        "elapsed_ms": round(elapsed_ms, 2),
                        "sql_ms": _timing_header(server_timing, "sql"),
                        "bytes": len(response.get_data()),
                    }
                )
            results.append(
                {
                    "name": route_name,
                    "route": route,
                    "status": max(sample["status"] for sample in samples),
                    "p50_ms": round(
                        statistics.median(sample["elapsed_ms"] for sample in samples),
                        2,
                    ),
                    "p95_ms": round(
                        max(sample["elapsed_ms"] for sample in samples),
                        2,
                    ),
                    "sql_ms_p50": round(
                        statistics.median(
                            sample["sql_ms"] or 0 for sample in samples
                        ),
                        2,
                    ),
                    "bytes": max(sample["bytes"] for sample in samples),
                }
            )
    return results


def main() -> int:
    args = _parse_args()
    results = benchmark(args.runs)
    print("Authenticated Flask route benchmark")
    for result in results:
        print(
            f"{result['name']:<18} status={result['status']} "
            f"p50={result['p50_ms']:>8.2f}ms "
            f"p95={result['p95_ms']:>8.2f}ms "
            f"sql={result['sql_ms_p50']:>8.2f}ms "
            f"bytes={result['bytes']}"
        )
    if args.json_path:
        args.json_path.parent.mkdir(parents=True, exist_ok=True)
        args.json_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
