# 03 · Auditoría de integridad financiera

**Alcance:** motor de saldos, interés, mora, distribución de abonos, amortización, condonaciones, consolidación/refinanciamiento, precisión monetaria y persistencia de importes.
**Fuentes:** `rust/crates/domain/src/{financial,money,amortization}.rs`, `app/domain/services/financial.py`, fixtures dorados, copia aislada de la base real en `/tmp` (nunca la original), y ejecución de los binarios release y del intérprete `.venv`.

## 1. Lo verificado

| Comprobación | Resultado | Evidencia |
|---|---|---|
| Interés por tramos, capital pendiente, redondeo HALF_UP | Coincide con Python | Fixtures `financial_golden.json` |
| Casos dorados reales | **1.100** (300 interés + 200 mora/días de atraso + 600 de amortización, cuota fija, pago lineal, plan total, suma de meses y períodos) | `crates/domain/tests/golden_financial.rs` |
| Saldos y previsualización de abonos | **18 saldos + 12 previews** contra BD generada por el motor Python | `crates/app/tests/golden_balances.rs` |
| Checksum de cartera sobre copia de la BD real | **Idéntico** en ambos motores (ejecución propia, 2026-12-11) | `bench balances` vs `bench_python.py` |
| Mora clasificada | 4.616.485,92 clasificados en 18 préstamos activos; interés total = el de Python; los campos son disjuntos | Medición de dominio |
| Precisión `f64` de SQLite | 100 M con 2 decimales son exactos en `f64` (1e10 centavos ≪ 2^53); `Money::from_f64_repr` replica `Decimal(str(float))` | `mappers.rs`, `money.rs` |
| Property-based | 6 pruebas `proptest` en dominio | `crates/domain/tests/properties.rs` |
| Benchmark del motor | Rust **0,50 ms/iter** vs Python **2,65 ms/iter** en esta máquina (5,3×); el subagente financiero midió 0,334 vs 2,290 (6,9×). Mismo checksum en ambas ejecuciones |

## 2. La inconsistencia de la mora (investigada)

**Afirmación documental:** la mora es una *reclasificación* del interés, no un cargo extra; el total pendiente coincide con Python (`BEHAVIOR_CHANGES.md` ARCH-15).
**Afirmación de rendimiento:** `PERFORMANCE.md` (medición 1b) publica checksums distintos entre Rust y Python y atribuye la diferencia exactamente a la mora (Rust mayor).

**Resultado de la auditoría:**
- La afirmación de *clasificación* es correcta para el saldo: `total = capital + interés_corriente + mora`, y `interés_corriente + mora = interés_total` (el mismo que Python). El checksum global es idéntico en el HEAD actual; la medición 1b **no es reproducible** con el binario actual y no debe presentarse como vigente (PERF-01). La diferencia publicada era compatible con un doble conteo de la mora en una versión anterior, no con una mera reclasificación.
- La afirmación se rompe en la **acreditación de abonos** y en la **condonación**, no en el saldo calculado (FIN-01, FIN-02).

## 3. Hallazgos

### FIN-01 · P0 · Un abono imputado a mora no reduce el saldo

- **Ubicación:** `rust/crates/domain/src/entities.rs:182-192` (`Payment::to_entry` no copia `late_interest`), `rust/crates/domain/src/financial.rs:60-67` (`calculate_interest` solo resta `payment.interest`), `rust/crates/app/src/payment_service.rs:126-134` (se inserta la mora en su columna).
- **Reproducción (copia aislada de la BD real):** abono por 1.000 con distribución `capital=0, interés=0, mora=1.000` sobre un préstamo activo. El checksum de cartera del motor Rust es **idéntico con y sin ese abono**; el motor Python tampoco lo ve (ignora la columna de mora). En una cartera con mora, cualquier abono se imputa primero a mora y esa parte no acredita nada.
- **Esperado:** el saldo baja en el importe abonado.
- **Observado:** el saldo no cambia; la mora se vuelve a mostrar y el cliente puede acabar pagándola dos veces.
- **Causa raíz:** la mora se almacena en una columna que el motor no consume. La clasificación (`classified_late`) se recalcula siempre desde cero y no descuenta lo ya pagado como mora.
- **Impacto:** error monetario real; afecta a cualquier abono que incluya mora (muy probable en préstamos vencidos) y a la condonación/refinanciamiento.
- **Solución recomendada (sujeta a decisión del propietario):** sumar la mora pagada al interés acreditado al construir la entrada (`interest = monto_interes + monto_interes_mora`) o modelar explícitamente el pago de mora y restarlo en `classified_late`; decidir también cómo representarlo para compatibilidad con Python.
- **Criterio de aceptación:** tras un abono con mora, el checksum del préstamo baja exactamente por el importe abonado y una prueba diferencial lo demuestra; el préstamo se liquida cuando el total abonado cubre el saldo.
- **Estado:** ABIERTO. El subagente financiero lo clasificó P1; esta auditoría lo eleva a **P0** por producir un cargo duplicado al cliente.

### FIN-02 · P2 · La condonación de mora no es representable en Python

- **Ubicación:** `loan_service::condone_late_interest`; `prestamos.interes_mora_condonado`.
- **Efecto:** condonar 100 de mora reduce el total en Rust pero no en Python (que no conoce la columna). El test diferencial neutraliza la columna (`golden_balances.rs:52-56`), de modo que la afirmación "el saldo total coincide con Python" no se ha probado en ese estado. Impacto en rollback (RB-01) y deuda documental.
- **Criterio:** decidir si la mora puede condonarse; si sí, definir la representación compatible o documentar el cambio como irreversible.

### FIN-03 · P2 · La mora se pierde al consolidar/refinanciar, a diferencia de Python

- **Ubicación:** `crates/app/src/consolidation_service.rs:240-248, 849-885`.
- **Efecto:** el asiento de cierre registra la mora en su columna, pero el préstamo nuevo se crea con capital + interés corriente (sin mora), mientras que Python capitaliza capital + interés completo (que incluye lo que Rust llama mora) cuando `include_interest` es verdadero. La mora queda condonada de facto, sin decisión documentada.
- **Criterio:** decisión explícita del propietario (condonar o capitalizar) y prueba diferencial que la respalde.

### FIN-04 · P2 · Sin cobertura diferencial de mora persistida

- Ningún fixture contiene abonos con `monto_interes_mora` ni condonaciones de mora; por eso FIN-01/02/03 no se detectan en la suite. **Criterio:** ampliar `gen_golden_balances.py` con mora real, abonos con mora, condonación de mora y refinanciamiento de un préstamo con mora, y exigir igualdad por préstamo y por componente.

## 4. Otros riesgos registrados

| ID | Sev | Hallazgo |
|---|---|---|
| ARCH-01 | P3 | Escritura de importes `Money → f64` con `unwrap_or(0.0)`: un fallo de conversión se convertiría en 0 silenciosamente (`mappers.rs:45-53`). |
| PROP-01 | P3 | Property tests débiles (una aserción tautológica: `mora <= mora + corriente`) y sin invariantes de idempotencia de pagos ni de estados de préstamo. |
| MORA-01 | P3 | `late_rate` del préstamo no se usa (campo muerto). |
| MORA-02 | P3 | Informes suman la mora cobrada pero el saldo no la resta (consecuencia de FIN-01). |

## 5. Dictamen

El **motor base es equivalente a Python** sobre 1.100 casos y sobre la cartera real: capital, interés y redondeo coinciden, y la clasificación de mora no altera el total del saldo. La **integridad financiera no está demostrada al 100 %** porque la mora pagada no se acredita (FIN-01) y sus interacciones con condonación y refinanciamiento divergen de Python sin decisión registrada (FIN-02/03). Mientras FIN-01 siga abierto no puede declararse la sección §10 del plan como cumplida ni recomendarse producción.
