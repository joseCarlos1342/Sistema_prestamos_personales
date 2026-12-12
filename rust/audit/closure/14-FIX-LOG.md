# 14 · Registro de correcciones aplicadas

Sesión de corrección del 2026-12-11 sobre `migration/full-rust` (HEAD de partida `b06973b`). Cada entrada indica el hallazgo, el cambio, los archivos y la prueba. Los gates se re-ejecutaron al final (ver §Verificación).

## Corregidos en código

| ID | Sev | Corrección | Archivos | Prueba |
|---|---|---|---|---|
| FIN-01 | P0 | `Payment::to_entry` acredita la mora como interés del mismo préstamo (la mora es una parte del interés, ARCH-15). Sin esto el abono se guardaba pero el saldo no bajaba y la mora podía cobrarse dos veces. | `crates/domain/src/entities.rs`, `crates/app/src/payment_service.rs` | `late_interest_is_credited_as_interest_in_the_engine_entry`, `mora_payment_is_credited_to_the_balance`, propiedad `late_interest_payment_reduces_the_balance` |
| OFF-01 | P1 | La cola offline solo descarta una operación con confirmación JSON del servidor o un conflicto de negocio 4xx. Un redirect al login (200 HTML), 401/403 o un 5xx conserva el item y avisa. | `crates/web/static/js/app.js` | `node --check` + revisión de flujo (sin arnés JS automatizado; pendiente E2E) |
| OFF-02 | P2 | La cola se borra al cerrar sesión (confirmación si hay pendientes) y las operaciones caducan a los 7 días. | `crates/web/static/js/app.js` | Ídem |
| OFF-03 | P2 | Los errores internos de `/offline/sync/*` devuelven el código real (5xx) en vez de 400; los conflictos de clave se modelan como error de negocio 400 para que el cliente no reintente en bucle. | `crates/web/src/routes/api.rs` | `api_trends_and_offline_error_branches`, `offline_endpoints_match_original_safety` |
| SEC-11 | P4 | La clave de idempotencia offline incluye el `user_id`: dos usuarios con el mismo `offline_id` ya no colisionan. | `crates/web/src/routes/api.rs` | Pruebas HTTP offline existentes (mismo usuario) |
| SEC-10 | P4 | Revertir un abono valida que el abono pertenece al préstamo de la ruta; si no, se comporta como inexistente. | `crates/web/src/routes/loan_pages.rs` | `admin_and_loan_actions...` (suite HTTP) |
| PAS-02 | P3 | La descarga de backups exige nombre simple, canonicaliza el directorio y rechaza archivos que no sean regulares (symlinks). | `crates/web/src/routes/admin_pages.rs` | Casos nuevos en la prueba de backups: `..` válido por patrón y symlink → 404 |
| PAR-01 | P2 | Los GET `/flujo_caja/alertas` y `/flujo_caja/configuracion` redirigen a `/flujo_caja` (contenido ya consolidado) en vez de 404/405. | `crates/web/src/routes/{cashflow_pages,mod}.rs` | `cashflow_movement_alert_and_config_actions` |
| A11Y-02 | P2 | Cerrar sesión en `/bloqueo` es un POST real con botón (antes enlace GET → 405). | `crates/web/templates/lock.html`, `static/css/components.css` | Revisión de plantilla |
| SEC-16 | P4 | La neutralización de fórmulas CSV cubre tabulador y CR iniciales. | `crates/web/src/routes/admin_pages.rs` | Export CSV probado en la suite |
| SEC-05 | P4 | `UMask=0077` en las tres unidades systemd: BD, WAL y SHM nacen con 600. | `crates/deploy/*.service` | Revisión de units |
| TST-03 | P2 | El test de SIGTERM usa `BIND_ADDRESS=127.0.0.1:0` y lee el puerto del log de arranque; elimina la carrera que mataba el proceso antes de instalar el manejador. | `crates/web/tests/http.rs` | `binary_serves_and_shuts_down_gracefully_on_sigterm` |
| TST-01 | P2 | CI: umbral de trinquete `--fail-under-lines 95` (el objetivo del plan sigue siendo 100 %), toolchain fijada a 1.100.1 y `release` depende de `quality`, `coverage` y `security`. | `.github/workflows/rust.yml` | YAML validado; pendiente de ejecución en un run nuevo |
| DOC-03 | P4 | URL de rustdoc escapada en `config.rs`. | `crates/web/src/config.rs` | `cargo doc` sin warnings |

## Documentación corregida

`COVERAGE.md`, `HANDOFF.md`, `FINAL_REPORT.md`, `MIGRATION_PLAN.md`, `DECISIONS.md`, `BLOCKERS.md`, `PERFORMANCE.md`, `SECURITY.md`, `THREAT_MODEL.md`, `TEST_MATRIX.md`, `MAP.md`, `COMPATIBILITY.md`, `CHANGELOG.md` y el aviso histórico de `AUDITORIA_MIGRACION_PYTHON_RUST.md`, con las cifras medidas en esta auditoría.

## No corregidos (requieren decisión humana, datos o herramientas externas)

| ID | Motivo |
|---|---|
| FIN-02, FIN-03 | Política de mora (condonación y refinanciamiento): decisión del propietario sobre regla financiera y representación compatible con Python. |
| FIN-04 | Depende de FIN-02/03: los fixtures deben reflejar la política decidida. |
| RB-01 | Ensayo de rollback completo: requiere copia de datos y ventana autorizada; RPO/RTO son decisión operativa. |
| PAS-01 | Enumeración por tiempo: exige normalizar costes bcrypt (rehash en login) o igualar el señuelo; cambio de autenticación con impacto en datos históricos. |
| PAS-03, PAS-04 | Rate limit de gestión 2FA y re-autenticación de alta de factores: cambios de flujo/UX que requieren revisión. |
| SEC-06, SEC-07, SEC-12, SEC-13, SEC-14 | Endurecimiento criptográfico/de sesión con impacto en compatibilidad o despliegue; requieren decisión. |
| TST-04, TST-05, TST-07, TST-08 | E2E/visual/a11y en CI, fuzz, mutation testing y ramas: trabajo de la etapa C del plan de cierre; axe-core no está instalado y el fuzz exige nightly. |
| TST-06, TST-10 | Protección de rama (repo privado, plan gratuito) y escaneo de secretos/Semgrep: dependen de la cuenta de GitHub. |
| RS-01 | rust-anything: la re-atestación la firma una persona. |
| A11Y-01, A11Y-03, UI-01 | Asociación de errores a campos, detalles del design system y arnés de UI: pendientes de la etapa D. |
| ARCH-01 | `Money → f64` con `unwrap_or(0.0)`: inalcanzable para un `Decimal` válido; se deja documentado. |
| DEP-01, DEP-02 | Migración de la cadena PDF y de `chrono`: evaluación de dependencias futura. |
| MORA-01, MORA-02, PROP-01 | Limpieza/indicadores menores; PROP-01 mejorado en parte con la nueva propiedad de acreditación. |

## Verificación tras las correcciones

- `cargo fmt --check` ✓ · `cargo check --all-targets` ✓ · `cargo clippy --all-targets -D warnings` ✓
- `cargo test --workspace` → **453 pruebas, 0 fallos** (antes 450; +3 de regresión).
- `cargo doc --workspace --no-deps` ✓ sin warnings.
- `node --check` del JS modificado ✓.
- `cargo audit` / `cargo deny check`: sin cambios en dependencias.
- Cobertura: 95,93 % líneas / 95,88 % funciones / 91,80 % regiones tras las correcciones (95,92/95,86/91,76 en el commit auditado).
