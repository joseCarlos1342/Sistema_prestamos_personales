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

## Segunda ronda (2026-12-12, decisiones del propietario)

| ID | Decisión | Corrección | Prueba |
|---|---|---|---|
| FIN-02 | Condonar solo el interés total | Se elimina la condonación separada de mora; el interés completo se guarda en `interes_corriente_condonado` | `condonation_guards_and_late_interest` |
| FIN-03 | Capitalizar la mora como Python | Consolidación y refinanciamiento incluyen `balance.total()` en el principal nuevo | `consolidation_creates_new_loan_and_closes_originals`, `refinancing_creates_new_loan_and_liquidates_original` |
| FIN-04 | Cubrir con pruebas | Casos de saldo ya existentes (18, con mora clasificada) + regresión de abono a mora + propiedad + consolidación con mora. Un fixture diferencial de abonos con mora no es posible hasta que Python los entienda (RB-01) | Ver arriba |
| RB-01 | Ensayo completo | `db python-compat` + procedimiento con RPO/RTO en `DEPLOYMENT.md`; ensayo ejecutado: Python veía +1.000, tras reconciliar coinciden exactamente y arranca | Ensayo reproducido en 09 |
| PAS-01 | (a) señuelo al coste configurado | `password::dummy_hash(cost)` cacheado y precalentado al arrancar | `login_unknown_user...` |
| PAS-03 | Rate limit en gestión 2FA | `consume_manage_rate` en regenerar, confirmar y desactivar | Suite HTTP de 2FA |
| PAS-04 | Re-autenticación al inscribir | Contraseña obligatoria en `/cuenta/2fa/iniciar` y `/cuenta/huella/iniciar` (esta última probada con 401) | `passkey_registration_requires_the_password`, suite 2FA |
| SEC-06 | Mínimo 12 y máximo 72 | `validate_password` y mensaje; tests y CLI actualizados | `passwords_require_alpha_and_digit` |
| SEC-07 | Encadenar auditoría | Migración 0009, `AUDIT_HMAC`, cadena en `logs`/`security_logs`, comando `db audit-verify` | `audit_chain_detects_tampering`, test del binario |
| SEC-12 | Configurar | Cookie `__Host-session` con HTTPS + revocación de sesiones al cambiar rol | `admin_user_management_respects_last_admin` |
| SEC-13 | Sí | ADR-018 y `user demote-all-admins --keep` | `demotes_all_admins_except_the_kept_one` |
| SEC-14 | Proceder | `user reencrypt2fa` y módulo TOTP movido a `loan-app` | `reencrypts_legacy_two_factor_secrets` |
| CR-02 | Nuevo (encontrado al implementar PAS-04) | Lectura tolerante de `password_hash` BLOB en cambio de contraseña, desactivación de 2FA, borrado de passkey y desbloqueo | Suite HTTP |

## Tercera ronda: correcciones detectadas al validar

- **TST-11:** `check_two_factor_code` decidía "es TOTP" contando dígitos en cualquier posición; un código de respaldo con 6 dígitos se rechazaba y hacía flaky la suite. Ahora exige exactamente 6 caracteres numéricos.
- **Despliegue:** el primer binario desplegado se compiló antes de integrar la rama de rediseño (`8dc0619`) y con estáticos incompletos; se recompiló desde el HEAD (`0e96c46`) y se reinstalaron binario y estáticos con backup previo.

## Verificación tras las correcciones

- `cargo fmt --check` ✓ · `cargo check --all-targets` ✓ · `cargo clippy --all-targets -D warnings` ✓
- `cargo test --workspace` → **470 pruebas, 0 fallos** (450 en el commit auditado).
- `cargo doc --workspace --no-deps` ✓ sin warnings.
- `node --check` del JS modificado ✓.
- `cargo audit` / `cargo deny check`: sin cambios en dependencias.
- Cobertura: **95,25 % líneas / 95,51 % funciones / 91,74 % regiones**.
