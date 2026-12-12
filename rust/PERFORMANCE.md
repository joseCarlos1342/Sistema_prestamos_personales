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

> **Nota (2026-12-11):** el checksum idéntico correspondía al motor previo a
> la mora. Con la mora implementada (ARCH-15), Rust suma además el interés de
> mora; capital e interés siguen coincidiendo exactamente con Python. Ver la
> re-verificación siguiente.

> **Corrección de la auditoría de cierre (2026-12-11, HEAD `b06973b`):** la
> medición 1b NO se reproduce en el HEAD actual: Rust da el mismo checksum que
> Python (verificado dos veces: auditoría principal y auditor financiero). La
> diferencia publicada abajo correspondía a una versión previa del motor; no
> debe citarse como estado vigente (PERF-01). La mejora actual medida es de
> ~5–7× (5,3× y 6,9× en dos ejecuciones), no fija.

## Medición 1b · Re-verificación (2026-12-11)

Misma copia de la BD real (112 préstamos, 259 abonos), 100 iteraciones:

| Runtime | ms/iteración | Checksum |
|---|---|---|
| Rust (release) | **0,337** | 32378819.00 |
| Python 3.14 (original) | **2,388** (mediana 2,242) | 30273334.60 |

Desglose Rust: capital 23.320.451,94 + interés 6.952.882,66 + mora
2.105.484,40. Python calcula las dos primeras cifras idénticas y mora 0, así
que la diferencia del checksum es exactamente la mora (cambio de
comportamiento documentado en `BEHAVIOR_CHANGES.md`, ARCH-15), no una
divergencia del motor base. Mejora medida: **~7,1×** (2,388 / 0,337).

**Entorno:** Intel Core Ultra 9 275HX (8 vCPU), 15 GiB RAM, Linux x86_64, Rust 1.100.1, Python 3.14.10, SQLite embebido
(bundled) en Rust y del sistema en Python. La comparación es del cálculo por
lote (consultas + aritmética decimal), no de páginas HTTP.

**Límites honestos:** una sola máquina y una cartera pequeña; el ratio puede
variar con el tamaño de los datos. Las cifras son reproducibles con los
comandos anteriores.

## Medición 2 · HTTP, memoria y arranque (2026-12-11)

**Qué se mide:** servidor `loan-web` release sobre una copia de la BD real
(112 préstamos), sesión autenticada real, 5 peticiones de calentamiento y 30
por endpoint con conexión nueva cada vez (cliente `http.client` de Python).

**Resultados (mediana / p95):**

| Endpoint | Mediana | p95 |
|---|---:|---:|
| `/` (dashboard) | 1,12 ms | 1,34 ms |
| `/prestamos` | 1,20 ms | 1,71 ms |
| `/clientes` | 0,50 ms | 0,73 ms |
| `/flujo_caja` | 0,63 ms | 0,74 ms |
| `/calendario` | 0,44 ms | 0,68 ms |

- **Throughput:** 100 peticiones a `/prestamos` con 4 hilos → **2.002 req/s**.
- **Memoria (RSS):** 15,6 MB en reposo → 21,1 MB tras la carga.
- **Arranque:** 7 ms desde el lanzamiento hasta `/api/ping` 200.
- **Binario `loan-web` release:** 17,1 MB (8,1 MB `loan-cli`). Medición propia
  de la auditoría de cierre; el tamaño varía con la toolchain.

> **Nota (2026-12-11):** RSS medido en la auditoría de cierre: 20,8 MB con el
> servidor ya atendiendo peticiones (el valor en reposo puede ser menor).

**Límites honestos:** una sola máquina; sin carga sostenida ni p99 con más
muestras. No se compara 1:1 con Flask porque su login exige token CSRF y el
servidor de desarrollo no es equivalente a axum; la comparación justa del
motor financiero está en la Medición 1.

## Plan de medición restante

Se comparará el sistema Python original y el nuevo binario Rust (build
`--release`) bajo condiciones equivalentes sobre una base de datos sintética
del mismo tamaño:

Ya medidos (Medición 2): arranque, latencia HTTP p50/p95, throughput, RSS y
tamaño del binario. Quedan:

| Métrica | Método |
|---|---|
| Latencia p99 y carga sostenida | `oha`/`wrk` durante varios minutos contra endpoints idénticos |
| Comparación con Python | cliente con CSRF (Playwright o sesión Flask real), mismo hardware |
| Backups/restauración | tiempo de crear/verificar/restaurar con la BD de prueba |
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
