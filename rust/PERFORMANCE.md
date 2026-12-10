# PERFORMANCE — Rendimiento y benchmarks

> Estado: **IN_PROGRESS**. Solo se publican cifras medidas. No se han
> inventado resultados.

## Medición 1 · Motor de saldos (2026-12-08)

**Qué se mide:** cálculo de saldo pendiente de la cartera completa (112
préstamos, 259 abonos en una copia de la BD real), usando las mismas dos
consultas por lote en ambos runtimes y el mismo checksum como control de
equivalencia.

**Comandos:**

```bash
cp database.sqlite /tmp/opencode/bench/database.sqlite
DATABASE_PATH=/tmp/opencode/bench/database.sqlite \
  rust/target/release/loan-cli --database /tmp/opencode/bench/database.sqlite \
  bench balances --iterations 100
DATABASE_PATH=/tmp/opencode/bench/database.sqlite \
  .venv/bin/python rust/scripts/bench_python.py 100
```

**Resultados (2 ejecuciones de 100 iteraciones):**

| Runtime | ms/iteración | Checksum |
|---|---|---|
| Rust (release, `lto=thin`) | **0,334** · 0,338 | 30121848.18 |
| Python 3.14 (original) | **2,53** · 2,52 | 30121848.18 |

**Mejora medida: ~7,6×** con resultado numérico idéntico.

**Entorno:** Intel Core Ultra 9 275HX (8 vCPU), 15 GiB RAM, Linux x86_64, Rust 1.100.1, Python 3.14.10, SQLite embebido
(bundled) en Rust y del sistema en Python. La comparación es del cálculo por
lote (consultas + aritmética decimal), no de páginas HTTP.

**Límites honestos:** una sola máquina y una cartera pequeña; el ratio puede
variar con el tamaño de los datos. Las cifras son reproducibles con los
comandos anteriores.

## Medición 2 · HTTP

Pendiente. Requiere arrancar ambos servidores y un cliente de carga; se hará
con `oha`/`wrk` o un cliente Node equivalente, documentando versión de cada
servidor (el dev server de Flask no es comparable 1:1 con axum).

## Plan de medición restante

Se comparará el sistema Python original y el nuevo binario Rust (build
`--release`) bajo condiciones equivalentes sobre una base de datos sintética
del mismo tamaño:

| Métrica | Método |
|---|---|
| Tiempo de arranque | `hyperfine` (o `time` con N repeticiones) |
| Latencia HTTP p50/p95/p99 | Carga con `oha`/`wrk` contra endpoints idénticos |
| Throughput | peticiones/segundo con concurrencia fija |
| Memoria (RSS en reposo y bajo carga) | `/usr/bin/time -v` |
| Cálculos financieros | micro-benchmarks (`cargo bench` o `divan`) sobre saldos y amortización |
| Backups/restauración | tiempo de crear/verificar/restaurar con la BD de prueba |
| Tamaño del binario | `ls -lh target/release/loan-web` |
| Frontend | Lighthouse en páginas clave (objetivos LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1) |

## Criterios de aceptación

- Sin regresiones de latencia frente al original.
- Objetivos Lighthouse documentados (Performance ≥ 95, Accessibility 100
  automatizado) cuando el frontend esté completo.

## Presupuesto frontend

- CSS propio con tokens (sin frameworks ni CDN de fuentes).
- Sin GSAP salvo valor demostrable.
- JS mínimo (tema y mejoras progresivas).

Cuando existan mediciones se añadirán aquí con fecha, comando y contexto de
hardware, sin manipular los indicadores.
