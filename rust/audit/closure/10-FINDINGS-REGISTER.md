# 10 · Registro consolidado de hallazgos

**Escala:** P0 crítico (pérdida/corrupción de datos, error financiero grave, acceso no autorizado, imposibilidad de operar, bloqueo de migración) · P1 alto (función crítica faltante, regresión, vulnerabilidad significativa, impide recomendar producción) · P2 medio · P3 bajo · P4 informativo.
Los hallazgos de los informes de dominio se han verificado contra código/ejecución antes de registrarlos. `SEC-01…` del `BUG_REGISTER` original pertenecen al sistema Python y no se mezclan aquí.

> **Actualización (2026-12-11, tras la sesión de corrección):** varios IDs de
> este registro ya están corregidos (FIN-01, OFF-01/02/03, SEC-10, SEC-11,
> PAS-02, PAR-01, A11Y-02, SEC-16, SEC-05, TST-03, TST-01, DOC-03) y otros
> siguen abiertos por requerir decisión humana o trabajo planificado. El
> detalle de cada corrección y su prueba está en `14-FIX-LOG.md`.

> **Actualización (2026-12-12, decisiones del propietario):** también
> corregidos FIN-02, FIN-03, RB-01 (ensayo + `db python-compat`), PAS-01,
> PAS-03, PAS-04, SEC-06, SEC-07 (cadena HMAC + `db audit-verify`), SEC-12,
> SEC-13 y SEC-14; y un nuevo CR-02 (lectura de `password_hash` BLOB en
> cambio de contraseña, 2FA, passkeys y desbloqueo). Siguen abiertos, entre
> otros, la cobertura al 100 %, E2E/visual/a11y/fuzz/mutation, la validación
> física/lector, `rust-anything` y Dropbox real.

**Resumen:** P0 **1** · P1 **2** · P2 **17** · P3 **18** · P4 **16** (total 54).

## P0

| ID | Título | Evidencia | Impacto | Criterio de aceptación | Estado |
|---|---|---|---|---|---|
| FIN-01 | Un abono imputado a mora no reduce el saldo | `entities.rs:182-192`, `financial.rs:60-67`, `payment_service.rs:126-134`; abono con `monto_interes_mora` y checksum sin cambios con/sin él | Doble cobro de la mora al cliente | El saldo baja exactamente por el importe abonado; prueba diferencial | ABIERTO |

## P1

| ID | Título | Evidencia | Impacto | Criterio de aceptación | Estado |
|---|---|---|---|---|---|
| OFF-01 | La cola offline descarta operaciones si la sesión expiró/se cerró/bloqueó | `static/js/app.js:135-166`; redirección a login con 200 | Pérdida silenciosa de una operación financiera en cola | Solo descartar con confirmación explícita; 401/redirect conserva y pide login | ABIERTO |
| RB-01 | Rollback sin preservación de datos demostrada; RPO/RTO sin definir | `DEPLOYMENT.md`; datos solo-Rust: mora pagada/condonada, passkeys, idempotencia, notificaciones | Tras volver a Python, saldos sobreestimados / condonaciones perdidas | Ensayo de 13 pasos con datos nuevos y verificación de saldos; RPO/RTO y reconciliación escritos | ABIERTO |

## P2

| ID | Título | Evidencia | Impacto | Criterio de aceptación | Estado |
|---|---|---|---|---|---|
| FIN-02 | Condonación de mora no representable en Python | `interes_mora_condonado`; test neutraliza la columna | Divergencia de saldo en rollback | Decisión y representación compatible documentada | ABIERTO |
| FIN-03 | Mora perdida en consolidación/refinanciamiento | `consolidation_service.rs:240-248,849-885` | Condonación de facto no decidida | Decisión del propietario + prueba diferencial | ABIERTO |
| FIN-04 | Sin cobertura diferencial de mora persistida | Fixtures sin `monto_interes_mora` | FIN-01/02/03 indetectables | Fixtures con mora real, abonos, condonación y refinanciamiento | ABIERTO |
| OFF-02 | Cola offline sin caducidad, usuario ni borrado al cerrar sesión | `app.js:82-98` | Privacidad y sincronización bajo otra cuenta | Caducidad + borrado + vínculo a usuario | ABIERTO |
| OFF-03 | Errores internos de sync devueltos como 400 | `routes/api.rs`, `app.js:151-155` | Descarte de una operación por un fallo del servidor | 5xx y reintento | ABIERTO |
| A11Y-01 | Errores de formulario no asociados al campo | 0 `aria-invalid`, 1 `aria-describedby` | Usuarios de lector de pantalla no reciben el error | `aria-invalid` + `aria-describedby` | ABIERTO |
| A11Y-02 | `/bloqueo`: enlace de logout por GET con ruta POST-only | `lock.html:42`, `routes/mod.rs:268` | 405: no se puede cerrar sesión desde esa pantalla | Formulario POST | ABIERTO |
| TST-01 | Sin umbral de cobertura en CI | `rust.yml:46-65` | La cobertura no es un gate | `--fail-under-lines` o equivalente | ABIERTO |
| TST-02 | Cifras de cobertura/pruebas desactualizadas y contradictorias | 4 documentos vivos | Pérdida de confianza en la evidencia | Fuente única regenerada | ABIERTO |
| TST-03 | Test de SIGTERM flaky (5 runs rojos) | `http.rs:425` | CI inestable | Test determinista o cuarentena | ABIERTO |
| TST-04 | Sin E2E/visuales/a11y en CI | `rust.yml` | Regresiones de UI no detectadas | Job en el pipeline o excepción documentada | ABIERTO |
| TST-05 | Sin fuzz testing | No hay `rust/fuzz` | Parsers/validadores sin exploración | Targets con corpus y ejecución periódica | ABIERTO |
| TST-06 | El CI no bloquea merges | Sin branch protection (403 en plan gratuito) | Gates informativos, no obligatorios | Rama protegida o gate local equivalente | ABIERTO |
| RS-01 | Gate de rust-anything en rojo y atestaciones obsoletas | `obligations . --check` = 1 (root y rust/); sin `app-cases`/`audit.jsonl` | La metodología del plan no certifica nada | Re-atestiguar/renunciar con revisión humana y `--check` = 0 | ABIERTO (HUMAN_REVIEW) |
| DOC-01 | Contradicciones documentales (5/6 crates, 434/450 tests, 94,11/95,92 cobertura, 90/104 rutas, 6/8 migraciones, Oracle/CubePath, CI "sin ejecutar"/verde, 7,6×/7,1×) | Ver 12 | Decisiones sobre datos falsos | Documentos regenerados desde la medición | ABIERTO |
| PERF-01 | Checksum de `PERFORMANCE.md` 1b no reproducible | Hoy Rust = Python | Documento puede describir un doble conteo ya corregido | Regenerar la medición fechada | ABIERTO |
| PAR-01 | Brechas de paridad: GET `/flujo_caja/alertas` (404), GET `/flujo_caja/configuracion` (405), `dashboard_unificado` | Recorrido HTTP | Funciones de consulta ausentes | Rutas equivalentes o sustitución aceptada | ABIERTO |

## P3

| ID | Título | Evidencia | Criterio de aceptación |
|---|---|---|---|
| PAS-01 | Enumeración de usuarios por tiempo (señuelo coste 12 vs real 14) | `password.rs:10`, `auth.rs:148-205` | Señuelo con el coste configurado + regresión |
| PAS-02 | Traversal/symlink en descarga de backups (admin) | `admin_pages.rs:617-642` | `safe_name` + canonicalización + no symlinks + prueba |
| PAS-03 | Gestión de 2FA sin rate limit | `account_pages.rs:154-227,409-516` | Rate limit persistente + auditoría |
| PAS-04 | Alta de 2FA/passkey sin re-autenticación | `account_pages.rs:263-407`, `passkey_pages.rs:125-272` | Contraseña (y código) antes de inscribir; revocar sesiones |
| A11Y-03 | Tablas sin caption/scope, targets < 44 px, `vh` en hoja inferior, flash de tema, `aria-pressed`, SW versionado a mano | Templates/CSS | Correcciones del design system |
| UI-01 | Arnés de UI sin código de salida, axe opcional, falsos positivos | `ui_check.mjs` | Arnés que falle y axe obligatorio |
| TST-07 | Sin mutation testing | `cargo-mutants` ausente | Informe en `loan-domain` |
| TST-08 | Sin cobertura de ramas | `BRF:0`; stable sin `--branch` | Decisión escrita o job nightly |
| TST-09 | Toolchain de CI no fijada; `cargo test` en vez de nextest | `rust.yml:30-33` | Versión fija y comando reproducible |
| TST-10 | Sin escaneo de secretos; Semgrep nunca corrió en la rama | `semgrep.yml` | Gitleaks/secret scanning y Semgrep |
| ARCH-01 | Conversión monetaria con `unwrap_or(0.0)` | `mappers.rs:45-53` | Error propagado, nunca 0 |
| DOC-02 | `AUDITORIA_MIGRACION_PYTHON_RUST.md` con dictamen "NO APTO" sin aviso de superación parcial | Documento histórico | Aviso o re-auditoría que lo sustituya |
| PERF-02 | Sin p99, carga sostenida ni Lighthouse | `PERFORMANCE.md` | Medir y registrar |
| MORA-01 | `late_rate` sin uso | `entities.rs` | Eliminar o usar |
| MORA-02 | Informes suman mora cobrada pero el saldo no la resta | `statistics_service.rs` | Corregir tras FIN-01 |
| PROP-01 | Property tests débiles (aserción tautológica) | `properties.rs:87` | Invariantes significativas |
| DEP-01 | Cadena PDF con RUSTSEC justificado solo para escritura | `genpdf/printpdf/lopdf` | Sustituir backend o mantener justificación |
| DEP-02 | `chrono` unmaintained | `audit.toml` | Migrar a `time` |

## P4

| ID | Título | Evidencia |
|---|---|---|
| SEC-05 | BD/WAL sin permisos forzados (664 observado) | `db.rs:75-80` |
| SEC-06 | bcrypt 72 bytes y mínimo de 8 | `password.rs:18-20` |
| SEC-07 | Auditoría no a prueba de manipulación | `0001_baseline.sql` |
| SEC-08 | Desafío WebAuthn ligado al usuario, no a la sesión | `passkey.rs:58-108` |
| SEC-09 | Docs desalineadas (ventana TOTP, ADR-007) | `two_factor.rs:22-23` |
| SEC-10 | `revert_payment` ignora `loan_id` | `loan_pages.rs:990-1009` |
| SEC-11 | Clave de idempotencia offline sin usuario | `api.rs:247-330` |
| SEC-12 | Sin `__Host-` ni rotación de token al cambiar de rol | `auth.rs:472-494` |
| SEC-13 | Migración 0005 eleva a admin a todos los existentes | `0005_user_roles.sql` |
| SEC-14 | Fallbacks TOTP heredados | `two_factor.rs:58-84` |
| SEC-15 | 401/429/JSON sin sesión mejorables | `auth_routes.rs:130-137` |
| SEC-16 | CSV tab/CR; CSP OneSignal; clave de backup junto a backups | `admin_pages.rs:680-688` |
| HYG-01 | 60 `*.profraw` y `target/` de 19 GB | `rust/` |
| HYG-02 | `database.sqlite` 664 y `secure_backups` 775 en el checkout | `stat` |
| DOC-03 | Warning de rustdoc | `config.rs:54` |
| PERF-03 | Binario 17,1 MB y RSS 20,8 MB (docs: 14 MB / 15,6 MB) | Medición |

## Hallazgos cerrados (muestra)

CR-01 (hash BLOB), AL-01 (`nuevas_cuotas` TEXT), AL-03 (`db check` con FK históricas), ME-02 (POST sin Origin), REV-M14 (bcrypt dentro del lock), REV-M15/M16, AUD-01 (`db check` sobre archivo inexistente): todos verificados como corregidos en código y, cuando aplica, sobre copia de la BD real.
