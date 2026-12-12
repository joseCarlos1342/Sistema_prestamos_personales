# 01 · Matriz de trazabilidad de requisitos

**Fuente de requisitos:** `plan.md` (directiva de 38 secciones), `rust/MIGRATION_PLAN.md` (fases 0–28) y la lista de cierre de 15 puntos del encargo de auditoría.
**Estados:** `VERIFIED` (implementado y verificado de forma independiente) · `IMPLEMENTED` (sin evidencia suficiente) · `PARTIAL` · `FAILED` · `MISSING` · `BLOCKED` · `HUMAN_REVIEW_REQUIRED` · `NOT_APPLICABLE`.
**Regla:** `VERIFIED` exige evidencia reproducible de esta auditoría, no un informe previo.

## 1. Secciones de `plan.md`

| ID | Fuente | Requisito (resumen) | Implementación localizada | Evidencia obtenida | Estado | Criticidad |
|---|---|---|---|---|---|---|
| R-01 | §1 | Misión de reconstrucción integral | Directiva de proceso | — | NOT_APPLICABLE | — |
| R-02 | §2 | Ejecución autónoma continua | Directiva de proceso | — | NOT_APPLICABLE | — |
| R-03 | §3 | Principios no negociables | `rust/*`, gates | Gates en verde; TDD solo parcial | PARTIAL | Media |
| R-04 | §4 | Protección del sistema original | `main` intacto; rama `migration/full-rust` | `git diff main..rama` sobre `app/`, `templates/`, `static/`, `tests/` vacío; `main` == punto de rama | VERIFIED | Alta |
| R-05 | §5 | Auditoría integral del stack anterior | `rust/SECURITY_AUDIT.md`, `DESIGN_AUDIT.md`, `BUG_REGISTER.md`, `AUDITORIA_MIGRACION_PYTHON_RUST.md` | 30 hallazgos de seguridad, 20 de UI, inventario de bugs | VERIFIED | Alta |
| R-06 | §6 | Metodología rust-anything | `rust/obligations-decisions.toml`, ADR-009…014 | `obligations . --check` sale **1** en HEAD (6 familias atestiguadas ya no cuadran; desde `rust/` 19 obligaciones TS/JS); sin `rust/app`, `app-cases` ni `audit.jsonl` | PARTIAL | Alta |
| R-07 | §7 | Migrar comportamiento válido, no bugs | `BEHAVIOR_CHANGES.md` (FIX-01…15), fixtures dorados | 1.100 casos idénticos; diferencias de mora FIN-02/03 no documentadas como cambio | PARTIAL | Alta |
| R-08 | §8 | Arquitectura moderna Rust | `rust/Cargo.toml`, `crates/*` | 6 crates; `domain` sin dependencias internas; `storage→domain`, `app→storage/domain`, `web→app/backup/storage/domain` | VERIFIED | Alta |
| R-09 | §9 | Estándares avanzados de código | `crates/*/src` | Sin `unsafe` en producción (solo `env::set_var` en tests), sin TODO/FIXME, 4 `expect` justificados fuera de tests, sin `unwrap` en rutas de producción | VERIFIED | Alta |
| R-10 | §10 | Integridad financiera absoluta | `domain/src/financial.rs`, `app/src/payment_service.rs` | Motor base equivalente; **FIN-01**: abono a mora no acredita | FAILED | Crítica |
| R-11 | §11 | Base de datos e integridad histórica | `storage/migrations/*`, `storage/src/db.rs` | 8 migraciones idempotentes; 0 cambios de contenido; `integrity_check` ok; 3 FK históricas toleradas | VERIFIED | Alta |
| R-12 | §12 | Seguridad profesional | `web/src/{auth,middleware,passkey,two_factor}.rs`, `SECURITY.md` | 0 altas/críticas; 4 P3 y 11 P4 (enumeración por tiempo, traversal admin, rate limit 2FA, re-auth…) | PARTIAL | Alta |
| R-13 | §13 | Rediseño completo UI/UX | `crates/web/templates` (47), `static` | Rediseño real, design system propio, 282 capturas en 2 temas sin problemas del arnés | VERIFIED | Media |
| R-14 | §14 | Design system propio | `DESIGN_SYSTEM.md`, tokens CSS | Tokens light/dark y componentes; alguna clase CSS no definida (P3) | PARTIAL | Media |
| R-15 | §15 | Mobile first | CSS mobile-first | Capturas 320–1920; 6 de 31 páginas a los 11 anchos; sin dispositivo físico | PARTIAL | Alta |
| R-16 | §16 | Dashboard administrativo | `routes/dashboard*.rs`, `admin_pages.rs` | Métricas reales, admin con rol de BD | VERIFIED | Media |
| R-17 | §17 | UX y accesibilidad (WCAG 2.2 AA) | Templates, `ACCESSIBILITY.md` | Base semántica sólida; axe no reproducible (no instalado), sin lector de pantalla/teclado manual, errores de formulario no asociados | PARTIAL | Alta |
| R-18 | §18 | Estrategia frontend | ADR-008; MiniJinja + JS mínimo | SSR, JS propio 515 líneas | VERIFIED | Media |
| R-19 | §19 | PWA y offline | `static/sw.js`, `js/app.js`, `routes/{pwa,api}.rs` | SW solo shell (no datos financieros); cola offline con OFF-01/02/03 | PARTIAL | Alta |
| R-20 | §20 | Backups, restauración y automatizaciones | `loan-backup`, `loan-cli`, `deploy/*.timer` | Roundtrip completo idéntico; Dropbox probado contra servidor local, no real | PARTIAL | Alta |
| R-21 | §21 | Reportes y PDF | `app/src/report_service.rs` | 3 tipos con texto extraíble; faltan tipos y revisión visual; PDFs con cadena `genpdf/printpdf` | PARTIAL | Media |
| R-22 | §22 | Cobertura 100 % | `COVERAGE.md` | **95,92 % líneas / 95,86 % funciones / 0 ramas** | FAILED | Alta |
| R-23 | §23 | Estrategia completa de testing | `TEST_MATRIX.md` | 450 pruebas; sin fuzz, sin E2E de navegador en suite, visual/a11y manual, resiliencia parcial | PARTIAL | Alta |
| R-24 | §24 | Validación visual con navegadores | `scripts/ui_check.mjs` | Solo Chromium headless; Firefox/WebKit no probados | PARTIAL | Media |
| R-25 | §25 | Rendimiento | `PERFORMANCE.md`, `cli/src/benchmark.rs`, `scripts/bench_python.py` | Motor reproducido (5–7×, mismo resultado); HTTP p50/p95 reproducidos; sin p99 ni carga sostenida; Lighthouse no ejecutado | PARTIAL | Media |
| R-26 | §26 | Eliminación de deuda técnica | `rust/` | Sin stubs ni TODO; quedan artefactos `*.profraw`, `target/` de 19 GB, docs desactualizadas | PARTIAL | Media |
| R-27 | §27 | Documentación integral | `rust/*.md`, Rustdoc | Todos los documentos existen; cifras contradictorias; Rustdoc con 1 warning; sin OpenAPI | PARTIAL | Media |
| R-28 | §28 | Gestión persistente del contexto | `HANDOFF`, `MAP`, `DECISIONS`… | Todos presentes; varios desactualizados (ver DOC-01) | PARTIAL | Media |
| R-29 | §29 | Fases 0–28 ejecutadas | `MIGRATION_PLAN.md` | 11 fases no cerradas (ver tabla 2) | PARTIAL | Alta |
| R-30 | §30 | Ciclo obligatorio por unidad | Proceso | — | NOT_APPLICABLE | — |
| R-31 | §31 | Subagentes especializados | Proceso | 4 auditorías de dominio en esta auditoría | NOT_APPLICABLE | — |
| R-32 | §32 | Quality gates obligatorios | `.github/workflows/rust.yml` | fmt ✓ check ✓ clippy ✓ test ✓ build ✓ doc ✓ audit ✓ deny ✓; **sin umbral de cobertura**; gate rust-anything rojo | PARTIAL | Alta |
| R-33 | §33 | CI/CD y DevSecOps | `rust.yml`, `semgrep.yml` | CI del HEAD verde; sin gates de E2E/visual/a11y/fuzz/rust-anything, sin escaneo de secretos, sin protección de rama; Semgrep nunca corrió en la rama | PARTIAL | Alta |
| R-34 | §34 | Despliegue y operación | `deploy/`, `DEPLOYMENT.md` | Units endurecidos; servicio desplegado y respondiendo (verificación externa); operación interna no auditable sin acceso al VPS | PARTIAL | Alta |
| R-35 | §35 | Bucle de ejecución continua | Proceso | — | NOT_APPLICABLE | — |
| R-36 | §36 | Definición estricta de finalización | `plan.md` §36 | Múltiples criterios incumplidos (cobertura, rust-anything, E2E, dispositivo real, rollback) | FAILED | Crítica |
| R-37 | §37 | Auditoría final independiente | Este informe | Auditoría ejecutada; requiere repetición tras las correcciones | PARTIAL | Alta |
| R-38 | §38 | Informe final | `rust/FINAL_REPORT.md` | Existe pero desactualizado (434 pruebas, 5 crates, cobertura antigua) | PARTIAL | Media |

**Cómputo estricto:** 33 secciones aplicables (5 N/A) → VERIFIED 8 · PARTIAL 22 · FAILED 3 → **8/33 = 24,2 %**. Progreso ponderado (VERIFIED=1, PARTIAL=0,5): **57,6 % ≈ 58 %**.

## 2. Fases de `MIGRATION_PLAN.md` (0–28)

| Fase | Descripción | Doc | Evidencia de esta auditoría | Estado auditor |
|---|---|---|---|---|
| 0 | Protección, Git y línea base | VERIFIED | Rama y commit registrados; `main` intacto; baseline 89 tests Python verdes | **VERIFIED** |
| 1 | Auditoría funcional, técnica, financiera y de seguridad | VERIFIED | Informes existentes + esta auditoría | **VERIFIED** |
| 2 | Inventario de bugs y deuda | VERIFIED | `BUG_REGISTER.md` | **VERIFIED** |
| 3 | rust-anything | IN_PROGRESS | `--check` = 1; atestaciones obsoletas | **PARTIAL** |
| 4 | Arquitectura y workspace | VERIFIED | 6 crates correctos (el doc dice 5) | **VERIFIED** |
| 5 | Base de datos y persistencia | IN_PROGRESS | Migraciones sin pérdida; sin prueba desde una copia pre-migración | **PARTIAL** |
| 6 | Motor financiero | IN_PROGRESS | Equivalencia base; FIN-01/02/03 en mora | **FAILED** (integridad) |
| 7 | Autenticación y autorización | IN_PROGRESS | Sólida; P3/P4 pendientes | **PARTIAL** |
| 8 | Servicios de aplicación | IN_PROGRESS | Servicios completos; defecto de mora | **PARTIAL** |
| 9 | API y rutas HTTP | IN_PROGRESS | 104 declaraciones de ruta; brechas PAR-01 | **PARTIAL** |
| 10 | Design System | VERIFIED | Tokens y componentes | **VERIFIED** |
| 11 | Reconstrucción frontend | VERIFIED | 47 plantillas (no 31) | **VERIFIED** |
| 12 | Dashboard administrativo | VERIFIED | Páginas reales | **VERIFIED** |
| 13 | Mobile First | VERIFIED | Capturas; solo emulación | **PARTIAL** |
| 14 | PWA | VERIFIED | SW correcto; cola con defectos | **PARTIAL** |
| 15 | PDF y reportes | IN_PROGRESS | 3 tipos | **PARTIAL** |
| 16 | Backups, Dropbox y automatizaciones | VERIFIED | Roundtrip idéntico; Dropbox simulado | **PARTIAL** |
| 17 | Bugs restantes y refactorización | IN_PROGRESS | Muchos cerrados; FIN-01 nuevo | **PARTIAL** |
| 18 | Pruebas exhaustivas | IN_PROGRESS | 450 pruebas; capas faltantes | **PARTIAL** |
| 19 | Cobertura 100 % | PENDING | 95,92 % líneas | **FAILED** |
| 20 | Auditoría de seguridad | VERIFIED | La de `SECURITY_AUDIT.md` es del Python original; la del Rust da 0 P0/P1 | **PARTIAL** |
| 21 | Auditoría visual y accesibilidad | IN_PROGRESS | axe no reproducible; sin lector de pantalla | **PARTIAL** |
| 22 | Rendimiento | IN_PROGRESS | Motor/HTTP reproducidos; falta p99 y carga | **PARTIAL** |
| 23 | Eliminación del fallback a Python | PENDING | Sin dependencia de Python en el runtime (ldd, Docker sin Python, sin subprocesos); no ejecutado en un entorno sin Python | **PARTIAL** |
| 24 | Eliminación de dependencias antiguas | PENDING | El runtime Rust no las usa; el sistema de referencia sigue en el repo (por diseño) | **PARTIAL** |
| 25 | CI/CD y empaquetado | IN_PROGRESS | CI verde en HEAD; gates incompletos | **PARTIAL** |
| 26 | Documentación integral | VERIFIED | Existe; desactualizada | **PARTIAL** |
| 27 | Auditoría final independiente | IN_PROGRESS | Este informe | **PARTIAL** |
| 28 | Despliegue y rollback | IN_PROGRESS | Despliegue real externo; rollback probado solo en arranque | **PARTIAL** |

## 3. Lista de cierre del encargo (15 puntos)

| # | Criterio | Estado | Evidencia |
|---|---|---|---|
| 1 | Paridad funcional completa y verificada | **NO** (alta, con brechas) | 02 |
| 2 | Integridad financiera demostrada | **NO** | FIN-01, 03 |
| 3 | Política de mora confirmada | **NO** (implementada, con defectos; requiere decisión) | 03 |
| 4 | Compatibilidad de datos históricos | **PARCIAL** (lectura/migración sí; rollback con matices) | RB-01, 09 |
| 5 | Sin vulnerabilidades altas o críticas abiertas | **SÍ** (0 P0/P1; excepción lopdf justificada) | 05 |
| 6 | Cobertura original satisfecha o excepciones autorizadas | **NO** | 06 |
| 7 | Pruebas E2E de recorridos críticos aprobadas | **NO** (no están en la suite) | 06 |
| 8 | CI/CD ejecutado satisfactoriamente | **SÍ** en HEAD (sin gates obligatorios) | 06, 09 |
| 9 | Runtime independiente de Python | **SÍ por evidencia estática** (no ejecutado sin Python instalado) | 09 |
| 10 | Backups y restauración verificados | **SÍ** (roundtrip idéntico) | 09 |
| 11 | Rollback con preservación de datos probado | **NO** (solo arranque bidireccional) | RB-01 |
| 12 | Rendimiento satisfactorio bajo carga | **PARCIAL** (sin carga sostenida ni p99) | 08 |
| 13 | Experiencia móvil y accesibilidad validadas | **PARCIAL** (emulación sí; dispositivo/lector no) | 07 |
| 14 | Infraestructura de producción preparada | **SÍ** (desplegada y operativa, verificada externamente) | 09 |
| 15 | Auditoría independiente con dictamen GO | **NO** | 13 |
