# TEST MATRIX — Inventario de pruebas

> **487 pruebas Rust** en verde + **4 pruebas JS** (`node --test`) + **89 pruebas Python**
> de línea base (medición 2026-12-12).  
> Comandos: `cd rust && cargo test --locked --workspace`,
> `node --test rust/scripts/offline_queue.test.mjs`, `pytest tests/`.  
> Además: `rust/scripts/ui_check.sh` (Chromium + `axe-core` obligatorio por
> defecto) y `rust/scripts/webauthn_check.sh` (ceremonia WebAuthn real con
> autenticador virtual de Chromium).

## Dominio (`crates/domain`)

| Suite | Qué verifica |
|---|---|
| Unitarias (`money`, `dates`, `financial`, `amortization`, `validators`, `entities`, `risk`, `totp`) | Redondeo monetario HALF_UP, aritmética de fechas con recorte de fin de mes, devengo de interés por tramos, `overdue_capital`, distribución de abonos (incluida mora), condonaciones, tablas lineal/francesa, validadores (contraseñas 12–72), scoring de riesgo, TOTP contra vectores RFC 6238 y base32. |
| `tests/golden_financial.rs` | **1.100 casos diferenciales** contra el Python original (semilla fija) + **30 casos de saldos**: igualdad numérica exacta (`0,00`). |
| `tests/properties.rs` | 7 propiedades `proptest` (128 casos c/u), incluyendo `late_interest_payment_reduces_the_balance` a través de `Payment::to_entry()` (`PROP-01`). |
| `tests/fuzz_corpus.rs` + `rust/fuzz/` | Regresión del corpus adverso en CI estable (sin panics ni OOM) + 3 targets `cargo-fuzz` (`money_parse`, `date_from_text`, `validators`, `TST-05`). |
| Mutation testing (`cargo-mutants 27.1.0`, `TST-07`) | **543 mutantes** evaluados en `loan-domain` (2026-12-13): **456 eliminados (90,8 % de los 502 viables)**, 41 inviables, 46 equivalentes/límites; 0 mutantes supervivientes en `Payment::to_entry()`. |

## Persistencia (`crates/storage`)

| Suite | Qué verifica |
|---|---|
| Unitarias (`db`, `mappers`, `migrations`) | Conversión `REAL → Money` exacta en ida y vuelta, fechas `TEXT` con/sin hora, 10 migraciones idempotentes con checksum FNV-1a, esquema base. |
| `tests/integration.rs` | CRUD de préstamos, filtros/orden, condonaciones optimistas, abonos y totales, carga por lote, clientes/puntajes/historial, configuración y logs, CRUD completo de passkeys y sesiones (`revoke_other_sessions`, `set_session_unlocked`), **cadena HMAC + checkpoints firmados (`0010`)** (detección de alteración, filas sin firma post-0009, truncado en cabeza/cola, preservación en purga por retención, bloqueo de borrado de usuario con historial de auditoría) y **compatibilidad con copia temporal de la BD histórica real**. |

## Aplicación (`crates/app`)

| Suite | Qué verifica |
|---|---|
| Unitarias (`loan_service`, `payment_service`, `client_service`, `dashboard_service`, `two_factor`, `format`, `normalization`, `reports/*`) | Validación y normalización, edición bloqueada con abonos, anulación auditada atómica, borrado protegido, previsualización/registro/reversión de abonos (acreditación de mora `FIN-01` + nota con mora `FIN-01-NOTE`), idempotencia y concurrencia `IMMEDIATE`, cifrado 2FA `v2:` y reconversión `encrypt_legacy_secret` (`RB-03`), motor PDF **Typst 0.15** (16 plantillas embebidas, errores de compilación/plantilla desconocida, formatos de fecha/filtros). |
| `tests/consolidation.rs` | Consolidación y refinanciamiento completos con mora (`FIN-03-RES`: `RefinanceSimulation.late_interest`, `cost_current` con mora, cálculo intra-transacción en `refinance`), historial y reversión preservando la cadena HMAC de `logs` (`SEC-07-RES`). |
| `tests/risk.rs` | Evaluación activa/liquidada/inexistente, degradación por mora, recálculo persistente con historial, límite de crédito. |
| `tests/statistics.rs` | KPIs, ganancias detalladas y extras, alertas próximas/vencidas, rotación, tops, comparativa, deudores y proyección. |
| `tests/cashflow.rs` | Saldo de caja, proyección con cuotas/vencimientos, probabilidades, alertas, resumen, agrupación semanal, capacidad de préstamo, movimientos y alertas persistidas. |

## Web (`crates/web`)

| Suite | Qué verifica |
|---|---|
| Unitarias (`auth`, `password`, `passkey`, `config`, `error`, `middleware`, `templates`) | Sesiones (alta/expiración idle y absoluta/revocación), bloqueo de cuenta, rate limit, cookie `__Host-session`, `is_totp_format` con `trim()` (`TST-11`), coste bcrypt efectivo + rehash transparente (`PAS-01`), configuración fail-closed, desafíos WebAuthn, `build_webauthn`, cookies y `safe_next`. |
| `tests/http.rs` | **104 pruebas HTTP end-to-end en memoria**: login/logout, páginas protegidas, CSRF por origen, ping con BD, alta/edición/condonación/anulación de préstamos, abonos idempotentes con nota de mora, clientes, 2FA completo (setup, revocación de otras sesiones `PAS-04`, TOTP con espacios, anti-replay en `disable`, código de respaldo `'234567ABCD'` con 6 dígitos `TST-11`, rate limit `429` auditado en gestión `PAS-03-COV`), administración con rol en BD, backups UI, riesgo, flujo de caja, consolidación y refinanciamiento (desglose visible de mora `FIN-03-RES`), todas las exportaciones PDF Typst 0.15 (filtros de fechas válidos/inválidos en `actividad.pdf`, `calendario.pdf`, propuestas y comprobantes), `aria-invalid`/`aria-describedby` en formularios con error (`A11Y-01`), atributos `12–72` (`SEC-06-UI`), `<body data-user-id="...">` opaco por usuario (`OFF-02`), hash de versión en `/sw.js` (`UI-01`), arranque real y apagado ordenado por `SIGTERM`. |

## CLI (`crates/cli`)

| Suite | Qué verifica |
|---|---|
| Unitarias (`backup`, `db`, `dropbox`, `maintenance`, `notify`, `users`, `clients`, `benchmark`) | Backups cifrados compatibles (alta/listado/verificación/restauración atómica/retención/path traversal), mantenimiento con Dropbox y retención 15d + checkpoint HMAC, Dropbox mock (refresh token, subida, verificación, `list_folder` paginado, `409`, `prune_folder`), OneSignal mock (`notify`: dry-run, deduplicación, `--force`, `--test`, errores HTTP/JSON), `db python-compat` atómico (`RB-01/02/03`), `user reencrypt2fa` transaccional (`SEC-14`), `demote-all-admins`. |
| `tests/cli.rs` | **17 pruebas de binario real `loan-cli`**: ciclo de backup, Dropbox upload/verify/prune, `maintenance --dropbox`, `db migrate/check/audit-verify/python-compat`, gestión de usuarios y errores de argumentos. |

## Frontend y JS

| Suite | Qué verifica |
|---|---|
| `scripts/offline_queue.test.mjs` | **4 pruebas automatizadas (`node --test`, ejecutadas en CI):** aislamiento de cola offline por usuario (`OFF-02`: usuario B nunca sincroniza ítems de usuario A), descarte de ítems heredados sin propietario, retención en `401/403`/HTML/`5xx`, descarte en `4xx` y caducidad >7 días, logout acotado al usuario actual. |
| `scripts/ui_check.sh` | Capturas en Chromium real a 11 anchos × light/dark, sin desbordamientos ni controles sin etiqueta y con `axe-core` obligatorio por defecto (`A11Y-03`). |
| `scripts/webauthn_check.sh` | Ceremonia WebAuthn completa con autenticador virtual de Chromium. |
