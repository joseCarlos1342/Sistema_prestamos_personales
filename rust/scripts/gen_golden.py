#!/usr/bin/env python3
"""Genera fixtures dorados del motor financiero original (Python/Flask).

Ejecuta la implementación original de `FinancialService` sobre casos
aleatorios reproducibles y casos límite, y escribe los resultados esperados en
JSON para que la suite Rust los replique (pruebas diferenciales).

Uso (desde la raíz del repo):
    .venv/bin/python rust/scripts/gen_golden.py
"""

from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.domain.entities import FrecuenciaPago  # noqa: E402
from app.domain.services.financial import FinancialService  # noqa: E402

FIXTURES = ROOT / "rust" / "crates" / "domain" / "tests" / "fixtures"
RNG = random.Random(20261208)
FS = FinancialService()

TIPOS = [
    "capital",
    "interes",
    "total",
    "mixto",
    "capital_interes",
    "refinanciamiento",
    "consolidacion",
    "condonacion_capital",
    "condonacion_interes",
    "desconocido",
]


def dec(value: float, places: int = 2) -> Decimal:
    quantum = Decimal(1).scaleb(-places)
    return Decimal(str(round(value, places))).quantize(quantum)


def random_date(start_year: int = 2019, span_days: int = 2500) -> date:
    return date(start_year, 1, 1) + timedelta(days=RNG.randrange(span_days))


def random_rate() -> Decimal:
    return RNG.choice(
        [Decimal("0"), Decimal("0.01"), Decimal("0.02"), Decimal("0.03"),
         Decimal("0.05"), Decimal("0.075"), Decimal("0.1"), dec(RNG.uniform(0, 0.2), 4)]
    )


def interest_cases(count: int) -> list[dict]:
    cases = []
    for i in range(count):
        principal = dec(RNG.uniform(100, 1_000_000))
        rate = random_rate()
        frequency = RNG.choice(["mensual", "quincenal"])
        start = random_date()
        until = start + timedelta(days=RNG.randrange(0, 400))
        condoned = dec(RNG.choice([0, 0, RNG.uniform(0, 200)]))
        payments = []
        for pid in range(RNG.randrange(0, 9)):
            if RNG.random() < 0.15:
                pdate = until + timedelta(days=RNG.randrange(1, 30))
            else:
                pdate = start + timedelta(days=RNG.randrange(0, max(1, (until - start).days + 1)))
            kind = RNG.choice(TIPOS)
            amount = dec(RNG.uniform(0, 200_000))
            capital = dec(RNG.uniform(0, float(amount) if amount else 1.0))
            interest = dec(RNG.uniform(0, max(0.01, float(amount - capital))))
            payments.append(
                {
                    "id": pid + 1,
                    "fecha": pdate.isoformat(),
                    "tipo": kind,
                    "monto": str(amount),
                    "monto_capital": str(capital),
                    "monto_interes": str(interest),
                }
            )
        ordered = sorted(payments, key=lambda p: (p["fecha"], p["id"]))
        py_payments = [
            {
                "fecha": date.fromisoformat(p["fecha"]),
                "tipo": p["tipo"],
                "monto": Decimal(p["monto"]),
                "monto_capital": Decimal(p["monto_capital"]),
                "monto_interes": Decimal(p["monto_interes"]),
            }
            for p in ordered
        ]
        expected = FS._calcular_interes_con_abonos(
            monto=principal,
            tasa_interes=rate,
            frecuencia=FrecuenciaPago(frequency),
            fecha_prestamo=start,
            fecha_hasta=until,
            abonos=py_payments,
            interes_condonado=condoned,
        )
        # Los abonos se guardan desordenados a propósito: Rust debe ordenarlos.
        RNG.shuffle(payments)
        cases.append(
            {
                "principal": str(principal),
                "rate": str(rate),
                "frequency": frequency,
                "start": start.isoformat(),
                "until": until.isoformat(),
                "interest_condoned": str(condoned),
                "payments": payments,
                "expected": str(expected),
            }
        )
    return cases


def overdue_cases(count: int) -> list[dict]:
    cases = []
    for _ in range(count):
        start = random_date()
        frequency = RNG.choice(["mensual", "quincenal"])
        first = start + timedelta(days=RNG.randrange(0, 60)) if RNG.random() < 0.5 else None
        last = (
            start + timedelta(days=RNG.randrange(0, 300)) if RNG.random() < 0.5 else None
        )
        reference = start + timedelta(days=RNG.randrange(0, 500))
        expected = FS.calcular_dias_atraso(
            fecha_prestamo=start,
            fecha_primer_pago=first,
            fecha_ultimo_pago=last,
            frecuencia=FrecuenciaPago(frequency),
            fecha_referencia=reference,
        )
        cases.append(
            {
                "start": start.isoformat(),
                "frequency": frequency,
                "first_payment": first.isoformat() if first else None,
                "last_payment": last.isoformat() if last else None,
                "reference": reference.isoformat(),
                "expected": expected,
            }
        )
    return cases


def add_months_cases(count: int) -> list[dict]:
    cases = []
    fixed = [
        (date(2024, 1, 31), 1),
        (date(2023, 1, 31), 1),
        (date(2024, 2, 29), 12),
        (date(2024, 1, 31), 13),
        (date(2024, 3, 31), 1),
        (date(2024, 12, 31), 1),
        (date(2024, 5, 15), 0),
    ]
    bases = fixed + [
        (random_date(), RNG.randrange(0, 40)) for _ in range(count - len(fixed))
    ]
    for base, months in bases:
        expected = FS._sumar_meses(base, months)
        cases.append(
            {
                "base": base.isoformat(),
                "months": months,
                "expected": expected.isoformat(),
            }
        )
    return cases


def fixed_installment_cases(count: int) -> list[dict]:
    cases = []
    for _ in range(count):
        amount = dec(RNG.uniform(100, 1_000_000))
        rate = random_rate()
        installments = RNG.randrange(1, 37)
        frequency = RNG.choice(["mensual", "quincenal"])
        expected = FS.calcular_cuota_fija(
            amount, rate, installments, FrecuenciaPago(frequency)
        )
        cases.append(
            {
                "amount": str(amount),
                "rate": str(rate),
                "installments": installments,
                "frequency": frequency,
                "expected": str(expected),
            }
        )
    return cases


def amortization_cases(count: int) -> list[dict]:
    cases = []
    for _ in range(count):
        amount = dec(RNG.uniform(100, 1_000_000))
        rate = random_rate()
        installments = RNG.randrange(1, 25)
        start = random_date()
        frequency = RNG.choice(["mensual", "quincenal"])
        kind = RNG.choice(["linear", "francesa"])
        first_payment = (
            start + timedelta(days=RNG.randrange(1, 45)) if RNG.random() < 0.6 else None
        )
        rows = FS.generar_tabla_amortizacion(
            monto=amount,
            tasa_interes=rate,
            num_cuotas=installments,
            fecha_inicio=start,
            frecuencia=FrecuenciaPago(frequency),
            tipo=kind,
            fecha_primer_pago=first_payment,
        )
        cases.append(
            {
                "amount": str(amount),
                "rate": str(rate),
                "installments": installments,
                "start": start.isoformat(),
                "frequency": frequency,
                "kind": kind,
                "first_payment": first_payment.isoformat() if first_payment else None,
                "expected": [
                    {
                        "number": row["numero"],
                        "date": row["fecha"],
                        "installment": f"{row['cuota']:.2f}",
                        "capital": f"{row['capital']:.2f}",
                        "interest": f"{row['interes']:.2f}",
                        "balance": f"{row['saldo']:.2f}",
                    }
                    for row in rows
                ],
            }
        )
    return cases


def linear_payment_cases(count: int) -> list[dict]:
    cases = []
    for _ in range(count):
        amount = dec(RNG.uniform(100, 500_000))
        rate = random_rate()
        balance = dec(RNG.choice([0, RNG.uniform(0, float(amount))]))
        installments = RNG.choice([None, RNG.randrange(1, 37)])
        frequency = RNG.choice(["mensual", "quincenal"])
        result = FS.calcular_pago_lineal(
            amount,
            rate,
            balance,
            installments,
            FrecuenciaPago(frequency),
        )
        cases.append(
            {
                "amount": str(amount),
                "rate": str(rate),
                "balance": str(balance),
                "installments": installments,
                "frequency": frequency,
                "expected": {
                    "capital": str(result["capital"]),
                    "interest": str(result["interes"]),
                    "total": str(result["total"]),
                },
            }
        )
    return cases


def total_plan_cases(count: int) -> list[dict]:
    from app.domain.services.consolidation import ConsolidationService

    service = ConsolidationService()
    cases = []
    for _ in range(count):
        amount = dec(RNG.uniform(100, 500_000))
        rate = random_rate()
        balance = dec(RNG.choice([0, RNG.uniform(0, float(amount))]))
        installments = RNG.choice([None, RNG.randrange(1, 37)])
        frequency = RNG.choice(["mensual", "quincenal"])
        expected = service._calcular_total_plan_lineal(
            monto=amount,
            tasa=rate,
            saldo=balance,
            cuotas=installments,
            frecuencia=frequency,
        )
        cases.append(
            {
                "amount": str(amount),
                "rate": str(rate),
                "balance": str(balance),
                "installments": installments,
                "frequency": frequency,
                "expected": str(expected),
            }
        )
    return cases


def periods_cases(count: int) -> list[dict]:
    cases = []
    for _ in range(count):
        start = random_date()
        end = start + timedelta(days=RNG.randrange(-30, 800))
        frequency = RNG.choice(["mensual", "quincenal"])
        expected = FS.calcular_periodos_transcurridos(
            start, end, FrecuenciaPago(frequency)
        )
        cases.append(
            {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "frequency": frequency,
                "expected": expected,
            }
        )
    return cases


def main() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    payload = {
        "seed": 20261208,
        "interest": interest_cases(300),
        "overdue": overdue_cases(200),
        "add_months": add_months_cases(100),
        "fixed_installment": fixed_installment_cases(100),
        "amortization": amortization_cases(100),
        "linear_payment": linear_payment_cases(100),
        "total_plan": total_plan_cases(100),
        "periods": periods_cases(100),
    }
    output = FIXTURES / "financial_golden.json"
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Escrito {output} ({output.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
