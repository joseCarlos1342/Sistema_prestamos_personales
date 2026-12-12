# 11 · Plan definitivo de cierre

Cada tarea indica tipo: **[PLAN]** obligatoria para cumplir el plan original · **[PROD]** obligatoria para producción · **[REC]** recomendada tras el lanzamiento · **[OPT]** opcional. Complejidad: S/M/L. Estado actual de todos los IDs: ABIERTO.

## Etapa A · Bloqueos críticos (integridad financiera, datos, seguridad)

| ID | Tarea | Sev | Tipo | Motivo | Archivos/módulos | Depende de | Compl. | Riesgo | Criterio de aceptación | Pruebas/evidencia | Humano |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A1 | Acreditar la mora pagada al saldo | P0 | [PLAN][PROD] | FIN-01: doble cobro | `domain/entities.rs`, `domain/financial.rs`, `app/payment_service.rs`, `storage/payment_repo.rs` | — | M | Alto (regla financiera) | Tras un abono con mora el saldo baja exactamente por el importe abonado; el préstamo liquida cuando corresponde | Prueba unitaria del motor + fixture diferencial con mora + checksum antes/después | **Sí** para elegir la representación compatible con Python |
| A2 | Decidir la política de mora (condonación y refinanciamiento) | P0 | [PLAN][PROD] | FIN-02/03 divergen de Python sin decisión | `loan_service`, `consolidation_service` | A1 | S | Medio | Decisión escrita del propietario (condonar o capitalizar) y cambio implementado con prueba | ADR + prueba diferencial | **Sí** |
| A3 | Fixtures diferenciales con mora real | P2 | [PLAN][PROD] | FIN-04: la suite no ve la mora | `rust/scripts/gen_golden_balances.py`, `crates/app/tests/golden_balances.rs` | A1, A2 | M | Bajo | Abonos con mora, condonación y refinanciamiento con mora comparados por préstamo y componente | Fixture regenerado + test | No |
| A4 | Ensayo de rollback completo y RPO/RTO | P1 | [PLAN][PROD] | RB-01 | `DEPLOYMENT.md`, procedimiento operativo | A1, A2 | L | Alto | Los 13 pasos del plan ejecutados en copias aisladas; reconciliación de datos nuevos documentada; RPO/RTO definidos | Registro reproducible del ensayo | **Sí** (copia de datos y ventana) |
| A5 | Ciclo de vida correcto de la cola offline | P1 | [PLAN][PROD] | OFF-01 | `static/js/app.js`, `routes/api.rs`, `middleware.rs` | — | M | Medio | Solo se descarta con confirmación explícita; 401/redirect conserva el item; prueba en navegador | Prueba manual reproducible + revisión de código | No |
| A6 | Privacidad y errores de la cola offline | P2 | [PLAN][PROD] | OFF-02/03 | `app.js`, `routes/api.rs` | A5 | S | Bajo | Caducidad y borrado al cerrar sesión; clave por usuario; 5xx reintenta | Pruebas JS/HTTP | No |

## Etapa B · Paridad funcional

| ID | Tarea | Sev | Tipo | Motivo | Archivos | Depende de | Compl. | Criterio de aceptación | Evidencia | Humano |
|---|---|---|---|---|---|---|---|---|---|---|
| B1 | Equivalencia de las páginas de flujo de caja | P2 | [PLAN] | PAR-01 (404/405) | `routes/cashflow_pages.rs`, `routes/mod.rs`, templates | — | S | GET `/flujo_caja/alertas` y `/flujo_caja/configuracion` operativos o sustitución aceptada | Prueba HTTP | No |
| B2 | Aprobación formal de sustituciones intencionales | P2 | [PLAN] | Recuperación de contraseña/setup por CLI, restauración de backup por CLI, `/api/lazy`, `dashboard_unificado` | `DECISIONS.md` | B1 | S | ADR con aprobación del propietario por cada una | ADR firmado | **Sí** |
| B3 | Completar PDF y validación visual | P2 | [PLAN] | R-21 | `app/report_service.rs`, `report_pages.rs` | — | M | Todos los documentos del inventario generados y revisados visualmente | Pruebas de contenido + capturas | No |
| B4 | Actualizar estado de fases y documentación viva | P3 | [PLAN] | DOC-01 | `MIGRATION_PLAN.md`, `HANDOFF.md`, `COVERAGE.md`, `FINAL_REPORT.md`, `MAP.md`, `README.md` | Varias | S | Ningún documento con cifras obsoletas; fuente única | Diff revisado | No |

## Etapa C · Calidad y verificación

| ID | Tarea | Sev | Tipo | Motivo | Archivos | Depende de | Compl. | Criterio de aceptación | Evidencia | Humano |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 | Elevar cobertura y fijar umbral | P2 | [PLAN] | 95,92 % < 100 %; sin gate | `web/routes/passkey_pages.rs`, `cli/notify.rs`, `storage/user_repo.rs`, `rust.yml` | A5 | L | Umbral en CI y política escrita; si no se alcanza el 100 %, excepción aprobada | Job de cobertura con umbral | **Sí** para la excepción |
| C2 | Cobertura de ramas | P3 | [PLAN] | 0 ramas medidas | `rust.yml` (job nightly) | C1 | S | Decisión escrita o ramas medidas | Informe de ramas | **Sí** |
| C3 | Estabilizar el test de SIGTERM | P2 | [PLAN][PROD] | 5 runs rojos | `web/tests/http.rs:425` | — | S | N ejecuciones verdes seguidas | Runs de CI | No |
| C4 | E2E de navegador en CI | P2 | [PLAN] | TST-04 | `rust/scripts`, workflow | B1 | L | Flujos críticos (login, alta, abono, consolidación, refinanciamiento, PDF, logout) automatizados | Job E2E verde | No |
| C5 | Visuales + accesibilidad en CI | P2 | [PLAN] | axe no reproducible | `ui_check.mjs`, `package.json`, workflow | C4 | M | axe-core fijado, fallo si hay violaciones, capturas comparadas | Job verde | No |
| C6 | Fuzz testing | P2 | [PLAN] | TST-05 | `rust/fuzz` | — | M | Targets de validadores/parsers con corpus y ejecución periódica | Informe de fuzz | No |
| C7 | Mutation testing del dominio | P3 | [REC] | TST-07 | `loan-domain` | C1 | M | Mutantes supervivientes triados | Informe `cargo-mutants` | No |
| C8 | Invariantes property-based fuertes | P3 | [PLAN] | PROP-01 | `crates/domain/tests/properties.rs` | A1 | M | Invariantes de acreditación, idempotencia y estados | Pruebas | No |
| C9 | Pruebas HTTP de seguridad faltantes | P3 | [PLAN] | Huecos de 05 | `web/tests/http.rs` | A5 | M | Referer ajeno, Origin null, mutaciones admin, traversal con patrón válido | Pruebas | No |

## Etapa D · Rendimiento y experiencia

| ID | Tarea | Sev | Tipo | Motivo | Depende de | Compl. | Criterio de aceptación | Humano |
|---|---|---|---|---|---|---|---|---|
| D1 | p99 y carga sostenida | P3 | [PLAN] | PERF-02 | C4 | M | p50/p95/p99 y estabilidad de varios minutos registradas | No |
| D2 | Lighthouse / Core Web Vitals | P3 | [PLAN] | Sin medición frontend | C5 | M | LCP/INP/CLS y Lighthouse ≥ objetivos o desviación justificada | No |
| D3 | Correcciones de accesibilidad | P2 | [PLAN] | A11Y-01/02/03 | — | M | Formularios asociados, logout POST en `/bloqueo`, tablas y targets | No |
| D4 | Validación física y con lector de pantalla | P1 | [PLAN] | Solo emulación | D3 | S | Registro de la validación por una persona | **Sí** |
| D5 | Actualizar cifras de rendimiento | P4 | [REC] | PERF-03 | D1 | S | Binario/RSS reales documentados | No |

## Etapa E · Preparación operativa

| ID | Tarea | Sev | Tipo | Motivo | Depende de | Compl. | Criterio de aceptación | Humano |
|---|---|---|---|---|---|---|---|---|
| E1 | Resolver rust-anything | P2 | [PLAN] | RS-01: `--check` = 1 | B2 | M | Re-atestiguar/renunciar con revisión humana y `--check` = 0, o excepción aprobada | **Sí** |
| E2 | Gates de CI obligatorios | P2 | [PLAN][PROD] | TST-01/06/10 | C1, C4 | M | Umbral de cobertura, `security` como dependencia, escaneo de secretos, Semgrep en la rama | **Sí** (plan GitHub) |
| E3 | Estrategia de bloqueo de merges | P2 | [PROD] | Plan gratuito sin protección | E2 | S | GitHub Pro o gate local pre-push documentado | **Sí** |
| E4 | Fijar toolchain | P3 | [PLAN] | TST-09 | — | S | Versión fija en `rust.yml` | No |
| E5 | Observabilidad y alertas | P3 | [PROD] | Solo logs | D1 | M | Métricas/alertas mínimas y rotación | No |
| E6 | Permisos de BD | P4 | [PROD] | SEC-05 | — | S | `UMask=0077` o `chmod` y prueba | No |
| E7 | Integraciones reales | P2 | [PLAN][PROD] | Dropbox y backup histórico | A4 | M | Dropbox real autorizado y restauración de backup histórico con clave legítima | **Sí** |

## Etapa F · Cierre definitivo

| ID | Tarea | Sev | Tipo | Criterio de aceptación | Humano |
|---|---|---|---|---|---|
| F1 | Re-auditoría independiente tras A–E | P1 | [PLAN] | Dictamen GO/CONDITIONAL GO/NO-GO con evidencia reproducible | **Sí** |
| F2 | Limpieza de higiene | P4 | [REC] | Sin `*.profraw`, `target` podado, permisos 600 | No |
| F3 | Decisión de puesta en producción | P0 | [PROD] | Aprobación formal del propietario con el informe final | **Sí** |

## Orden recomendado

1. **A1** (corregir FIN-01) → 2. **A2** (decisión política de mora) → 3. **A3/A4** → 4. **A5/A6** → 5. **C3** y **C1** → 6. **B1–B4** → 7. **C4–C9** → 8. **D3/D4** → 9. **E1–E7** → 10. **F1–F3**.

A1 es la única tarea que puede dejar de bloqueo financiero inmediato; A2 y A4 requieren al propietario y pueden paralelizarse con A5/C3.

## Estado tras las correcciones (2026-12-12)

| Tarea | Estado | Evidencia |
|---|---|---|
| A1 FIN-01 | **HECHO** | `14-FIX-LOG.md`; checksum baja por el importe abonado |
| A2 FIN-02/03 | **HECHO** | ADR-016; pruebas de condonación y consolidación |
| A3 FIN-04 | **PARCIAL** | Casos existentes con mora clasificada + regresión; un fixture de abonos con mora requiere que Python los entienda (RB-01) |
| A4 RB-01 | **HECHO** (ensayo local) | `DEPLOYMENT.md`; queda el ensayo real en VPS con ventana |
| A5 OFF-01 | **HECHO** (sin E2E automatizado) | `app.js`; falta prueba de navegador |
| A6 OFF-02/03 | **HECHO** | `app.js`, `api.rs` |
| B1 PAR-01 | **HECHO** | Redirecciones con prueba HTTP |
| B2 sustituciones | **PENDIENTE** | Requiere aprobación formal del propietario |
| B3 PDF | **PARCIAL** | Hay más documentos; validación visual manual pendiente |
| B4 docs | **HECHO en lo esencial** | Cifras actualizadas; puede quedar algún residuo |
| C1 cobertura | **PARCIAL** | 95,25 % y umbral del 95 % en CI; objetivo 100 % |
| C2 ramas | **PENDIENTE** | Requiere nightly |
| C3 SIGTERM | **HECHO** | Puerto leído del log |
| C4–C7 E2E/visual/a11y/fuzz/mutation | **PENDIENTE** | Trabajo de la siguiente sesión |
| C8 propiedades | **PARCIAL** | Añadida la propiedad de acreditación de mora |
| C9 pruebas de seguridad | **PARCIAL** | Añadidas las de 2FA/passkey/descarga |
| D3 accesibilidad | **PENDIENTE** | A11Y-01/03 |
| D4 validación física/lector | **PENDIENTE (humano)** | Sin acceso a dispositivos |
| E1 rust-anything | **PENDIENTE (humano)** | `--check` = 1 |
| E2/E3 gates y protección | **PARCIAL** | Protección de rama configurada en `main` y `migration/full-rust`; faltan gates E2E/a11y/fuzz/secretos |
| E4 toolchain | **HECHO** | 1.100.1 fijada en CI |
| E5 observabilidad | **PENDIENTE** | Solo logs |
| E6 permisos BD | **HECHO** | `UMask=0077` |
| E7 integraciones reales | **PENDIENTE** | Dropbox y backup histórico |
| F1 re-auditoría | **PENDIENTE** | Tras C/D/E |
| F2 higiene | **PARCIAL** | Sin `*.profraw`; permisos locales ajustados |
| F3 decisión de producción | **PENDIENTE (propietario)** | Dictamen condicional en 13 |
