# PERFORMANCE — Rendimiento, memoria y presupuestos

> Estado: **VERIFICADO (2026-12-12)**. Solo se publican cifras medidas y
> reproducibles sobre el binario `--release` con motor PDF Typst 0.15.

## Medición 1 · Motor de saldos (Rust vs Python, 2026-12-12)

**Qué se mide:** cálculo de saldo pendiente de la cartera completa sobre una
copia aislada de `database.sqlite` real (112 préstamos, 18 activos, 259 abonos),
con paridad exacta `0,00` tras cerrar `FIN-01/02/03`.

**Comandos reproducibles:**

```bash
cp database.sqlite /tmp/bench/database.sqlite
rust/target/release/loan-cli --database /tmp/bench/database.sqlite bench balances --iterations 100
DATABASE_PATH=/tmp/bench/database.sqlite .venv/bin/python rust/scripts/bench_python.py 100
```

| Runtime | ms/iteración | Checksum (18 activos) | Ratio |
|---|---:|---:|---:|
| **Rust (`release`, `lto=thin`)** | **0,33 ms** | `30323830.10` | **~7,5× más rápido** |
| Python 3.14 (original) | **2,48 ms** | `30323830.10` | 1× (referencia) |

## Medición 2 · HTTP, PDFs Typst 0.15, carga sostenida y memoria (`PERF-MEM`)

Medido en la auditoría final independiente (`rust/audit/final/02-FULL-REAUDIT.md`,
`exp1_real_db.py`) sobre `loan-web` release con la copia aislada de la BD real:

| Operación / métrica | Python (original) | Rust (`release`) | Resultado |
|---|---:|---:|---|
| `GET /` (dashboard) | ~10 ms | p50 **1,1 ms** · p95 **1,4 ms** | 2,3×–9,1× más rápido |
| `GET /riesgo` vs `/panel_riesgo` | **HTTP 500** (`AttributeError`) | p50 **2,10 ms** · p95 **2,75 ms** · p99 **3,70 ms** | Rust estable |
| `GET /exportar/cartera.pdf` (Typst 0.15, 374 KB) | — | p50 **8,04 ms** · p95 **9,12 ms** | <10 ms |
| `GET /exportar/informe-ejecutivo.pdf` (Typst 0.15, 103 KB) | — | p50 **4,51 ms** · p95 **5,35 ms** | <6 ms |
| Carga sostenida (500 reqs secuenciales mixtas) | — | **500/500 OK en 0,62 s (`810,4 req/s`)** | Sin degradación |
| Arranque `loan-web` release hasta `/api/ping` 200 | ~550 ms | **9,7 ms** | Instantáneo |
| Backup `create / verify / restore` (SQLite real) | — | **42 ms / 9 ms / 6 ms** | Idéntico bit a bit |

## Presupuesto de binario y memoria (`PERF-MEM`)

Al migrar el motor PDF de `genpdf`/`printpdf`/`lopdf` a **Typst 0.15** embebido
(16 plantillas `.typ` + librería estándar + fuentes variables `Onest` y
`Chivo Mono` compiladas en el binario):

| Recurso | Antes (`genpdf`) | Actual (**Typst 0.15**) | Notas operativas |
|---|---:|---:|---|
| Binario `loan-web` (`release`) | 17,1 MB | **55 MB** | +38 MB por compilador/fuentes Typst embebidos |
| Binario `loan-cli` (`release`) | 8,1 MB | **~7,8–8,0 MB** | Sin Typst en CLI |
| RSS `loan-web` en arranque/reposo | ~15,6–19,9 MB | **19,91 MB** | Idéntico antes del primer PDF |
| RSS `loan-web` tras compilar PDFs Typst | ~21 MB | **157,08 MB** | Persistente (`OnceLock` del runtime y fuentes Typst en memoria) |

**Requisito operativo en VPS:** reservar al menos **256–300 MB de RAM libre**
para `loan-web` (o configurar `MemoryHigh=384M` / `MemoryMax=512M` según la RAM
total del servidor) y verificar `free -m` en el VPS antes de promover la nueva
versión (ver Bloque 4 en `DEPLOYMENT.md`).

## Presupuesto frontend

- Sin dependencias CDN externas salvo el SDK opcional de OneSignal cuando
  `ONESIGNAL_APP_ID` está configurado.
- Activos estáticos propios (CSS tokens/base/layout/components + JS mínimo +
  fuentes WOFF2 locales + sprite SVG en línea), precacheados por el Service
  Worker con versión derivada por hash de contenido (`UI-01`).
- Objetivos Core Web Vitals: LCP ≤ 2,5 s, INP ≤ 200 ms, CLS ≤ 0,1.
