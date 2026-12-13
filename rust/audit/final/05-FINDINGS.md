# 05 · Registro consolidado de hallazgos

**Commit base:** `d6707da3ebd2d800caa5c2f29598fec0183c7a23` (`main`, que incluye `fix/closure-findings` `9d7798c` y `feature/rust-professional-pdf-reports`).  
**Escala:** `P0` crítico · `P1` alto · `P2` medio · `P3` bajo · `P4` informativo.  
**Resumen:** **P0: 0 · P1: 3 · P2: 14 · P3: 9 · P4: 5 (total: 31 hallazgos abiertos)**.

---

## P0 — Críticos (0)

Ninguno abierto. El anterior P0 (`FIN-01`, acreditación de mora pagada) fue verificado como **CERRADO** mediante código, pruebas unitarias y ejecución en vivo sobre binario release (`exp4_final_proofs.py`).

---

## P1 — Altos (3)

### `CI-01` · CI en GitHub ROJO en `main` (`d6707da`) y PR #2 (`9d7798c`); `cargo audit` falla con 2 CVSS 7.5 y salta el job `release`
- **Evidencia:** `gh run view 49050165792` (`main`, `d6707da`): job `audit · deny` → paso `Auditoría de dependencias` FAILED (`release` SKIPPED). Ejecución local `cd rust && cargo audit` → `exit 1`: `RUSTSEC-2026-0194` y `RUSTSEC-2026-0195` (CVSS 7.5 High en `quick-xml 0.38.4`). `rust/deny.toml:14` ignora ambos IDs, pero `rust/.cargo/audit.toml:5-15` no fue actualizado y mantiene exclusiones obsoletas de `lopdf`/`adler`.
- **Reproducción:** `cd rust && cargo audit` (sale `1`).
- **Causa raíz:** al migrar a `typst 0.15` (`941fd43`), se actualizó `deny.toml` pero se olvidó `.cargo/audit.toml`.
- **Solución:** confirmar alcance real de `quick-xml` (ninguna plantilla `.typ` usa `xml()` ni SVG de usuario; verificado), actualizar `rust/.cargo/audit.toml` eliminando exclusiones obsoletas (`lopdf`/`adler`) y añadiendo la excepción documentada y temporal para `RUSTSEC-2026-0194`/`0195` hasta que `typst` actualice `quick-xml >= 0.41`, o evaluar parche de dependencia. Verificar CI verde con job `release` ejecutado.
- **Criterio de aceptación:** `cargo audit` = `0`, `cargo deny check` = `0` y workflow `Rust` en GitHub 100 % verde incluyendo `release`.

### `RB-02` · Rollback a Python provoca crash `HTTP 500 TypeError` al iniciar sesión si el usuario fue creado o cambió contraseña en Rust
- **Evidencia:** reproducido en vivo en `exp5` contra Python Flask (`app/infrastructure/security/auth.py:252`): `bcrypt.checkpw(password.encode("utf-8"), password_hash)` lanzó `TypeError: argument 'hashed_password': 'str' object cannot be converted to 'PyBytes'` para el usuario `auditor_tmp` creado con `loan-cli user create`. Al convertir `password_hash` a `BLOB` (`bytes`), el mismo login respondió `302 -> /`.
- **Reproducción:** crear usuario o cambiar contraseña en Rust (`loan-cli user create` o `POST /cuenta/password`), ejecutar `loan-cli db python-compat`, arrancar Python e intentar `POST /auth/login`.
- **Causa raíz:** `UserRepository::create` (`user_repo.rs:119`) y `update_password` (`user_repo.rs:215`) persisten `password_hash` como `TEXT`; Python espera `BLOB` (`bytes`); `cli/src/db.rs:reconcile_for_python` no reconcilia esta columna.
- **Solución:** en `db python-compat`, convertir `usuarios.password_hash` de `TEXT` a `BLOB` (`CAST(password_hash AS BLOB)`), o (si Python aún se mantiene como plan B) hacer que Python acepte `str`/`bytes` antes de congelar el plan B. Añadir prueba de regresión de login Python post-`python-compat`.
- **Criterio de aceptación:** usuario creado y con contraseña cambiada en Rust inicia sesión en Python con `302 -> /` tras `db python-compat`.

### `RB-03` · Rollback a Python bloquea permanentemente el 2FA para usuarios con secretos `v2:`
- **Evidencia:** `rust/crates/app/src/two_factor.rs:48-56` cifra nuevos secretos y `loan-cli user reencrypt2fa` convierte heredados a `v2:<sal_hex>:<token>`. Inspección directa de `app/infrastructure/security/two_factor.py:72-95`: `_decrypt_secret` solo intenta Fernet con `SECRET_KEY[:32]` padded con ceros o `_DEV_SECRET_KEY`, y si falla devuelve la cadena cruda `"v2:..."` como si fuese base32, haciendo fallar `pyotp.TOTP`. `db python-compat` no reconvierte `totp_secret`.
- **Reproducción:** activar 2FA en Rust o ejecutar `loan-cli --secret-key ... user reencrypt2fa`, luego intentar verificar TOTP en Python `TwoFactorService`.
- **Causa raíz:** evolución criptográfica unilateral (HKDF `v2:`) sin paso inverso en `db python-compat` (ni advertencia en `DEPLOYMENT.md` de que `user reencrypt2fa` es un punto de no retorno respecto a Python).
- **Solución:** o bien añadir a `db python-compat --secret-key ...` la reconversión `v2:` → Fernet heredado para rollback, o bien documentar y bloquear formalmente la ejecución de `user reencrypt2fa` hasta que se renuncie al rollback a Python.
- **Criterio de aceptación:** ensayo de rollback completo con usuario 2FA activo pasa verificación TOTP en Python, o se formaliza estrategia de rollback sin Python.

---

## P2 — Medios (14)

### `TST-11-RES` · Desactivar 2FA (`POST /cuenta/2fa/desactivar`) rechaza códigos de respaldo válidos con 6 dígitos; `auth.rs` no aplica `trim()` y `disable` omite anti-replay
- **Evidencia:** `rust/crates/web/src/routes/account_pages.rs:526` conserva `if code.chars().filter(char::is_ascii_digit).count() == 6`. Reproducido en vivo (`exp2`): `POST /cuenta/2fa/desactivar` con código de respaldo válido de 10 caracteres `'234567ABCD'` devolvió `HTTP 400`, mientras `'ABCDEFGH23'` devolvió `303`. Además `auth.rs:644` comprueba `code.len() == 6` sin `code.trim()` previo, y `account_pages.rs:526-533` no llama a `repo.claim_totp_counter`.
- **Causa raíz:** el parche de `0e96c46` corrigió solo `auth.rs:check_two_factor_code` y omitió el código duplicado en `account_pages.rs:disable`.
- **Solución:** extraer un helper único `is_totp_format(code: &str)` (con `trim()`, longitud exacta 6 y solo dígitos ASCII), usarlo en `auth.rs` y `account_pages.rs`, reclamar `claim_totp_counter` en `disable` y añadir regresión HTTP con código de respaldo `'234567ABCD'`.
- **Criterio de aceptación:** `POST /cuenta/2fa/desactivar` acepta `'234567ABCD'`, rechaza replay TOTP y `/login/2fa` acepta `" 123456 "`.

### `SEC-07-RES` · Cadena HMAC de auditoría se rompe en operación legítima (`RefinancingService::undo` / `UserRepository::delete`) y no detecta borrado en extremos ni filas sin firma
- **Evidencia:**
  1. Reproducido en vivo (`exp5b_chain.sqlite`): consolidación (fila 1) → refinanciamiento (fila 2) → consolidación (fila 3) → `db audit-verify` = `exit 0` (`Rupturas: 0`). Luego `POST /refinanciamiento/deshacer/1` ejecuta `DELETE FROM logs WHERE detalle LIKE ?1` (`consolidation_service.rs:1032`) → `db audit-verify` = **`exit 1` (`Rupturas: 1 · logs fila 3 (enlace)`)**. Igual patrón en `UserRepository::delete` (`user_repo.rs:195`: `DELETE FROM security_logs WHERE user_id = ?1`).
  2. Reproducido en vivo (`exp3_sec7.sqlite`): borrar primera y última fila de `security_logs` e insertar una fila falsa con `hmac IS NULL` → `db audit-verify` = **`exit 0` (`Rupturas: 0`)**.
- **Causa raíz:** las tablas de auditoría encadenadas siguen teniendo `DELETE` destructivos en lógica de negocio; además `verify_audit_chain` filtra `WHERE hmac IS NOT NULL` y acepta la primera fila restante como ancla sin comprobar ancla/checkpoint ni filas sin firmar posteriores a la migración 0009.
- **Solución:** (1) prohibir `DELETE` intermedios en `logs`/`security_logs` (`RefinancingService::undo` solo añade `REFINANCIAMIENTO_DESHECHO`; `UserRepository::delete` desvincula `SET user_id = NULL` o impide borrado físico de logs); (2) al purgar por retención, registrar un checkpoint firmado o ancla externa; (3) reportar cualquier fila `hmac IS NULL` posterior al primer registro firmado como ruptura/advertencia fallida.
- **Criterio de aceptación:** `undo` y borrado de usuario mantienen `audit-verify` en `0`; filas sin firma post-0009 y borrados de cola/cabeza sin checkpoint son detectados.

### `FIN-03-RES` · `RefinanceSimulation` omite la mora en el campo `interest`, `ConsolidationService` omite la mora en `cost_current` y `refinance` reutiliza simulación pre-transacción
- **Evidencia:** `consolidation_service.rs:780-784` devuelve `capital: balance.capital_pending`, `interest: balance.current_interest`, `total_pending: balance.total()`. Reproducido en vivo (`exp3`): la pantalla de simulación de refinanciamiento mostró `Capital $10.000,00`, `Interés $500,00` y `Total pendiente $21.833,33` (faltan `$11.333,33` de mora). Además `ConsolidationService::simulate` (`304`) y `consolidate` (`491`) suman solo `detail.interest` en `cost_current`, y `RefinancingService::refinance` (`811`) usa `simulation` calculado fuera de la transacción `IMMEDIATE`.
- **Solución:** en `RefinanceSimulation`, exponer `late_interest` explícitamente o incluir `current_interest + late_interest` en `interest` (y reflejarlo en plantilla y PDF); sumar `+ detail.late_interest.value()` en `cost_current` de consolidación; calcular `estimated_saving` y `rate_difference` dentro de `tx` en `refinance`.
- **Criterio de aceptación:** en toda simulación con mora, `capital + interest (+ late_interest) == total_pending` y `ahorro_interes_estimado` es coherente y calculado dentro de la transacción.

### `PAS-04-RES` · Inscripción de 2FA y passkey no revoca otras sesiones y carece de rate limit en verificación de contraseña
- **Evidencia:** reproducido en vivo (`exp2`): (1) 12 peticiones `POST /cuenta/2fa/iniciar` con contraseña errónea devolvieron `{401}` sin ningún `429` (tampoco `passkey_pages.rs:register_start`, `account_pages.rs:change_password` ni `passkey_pages.rs:delete` limitan intentos); (2) tras `POST /cuenta/2fa/confirmar` (`303`), una segunda sesión abierta previamente siguió devolviendo `200 OK` (ni `confirm_setup` ni `register_complete` llaman a `revoke_user_sessions`).
- **Solución:** aplicar `consume_manage_rate` a `start_setup`, `register_start`, `change_password` y `passkey::delete`; revocar el resto de sesiones (`revoke_user_sessions(user_id, Some(&current_session_hash))`) al completar `confirm_setup` y `register_complete`.
- **Criterio de aceptación:** superar el cupo devuelve `429` auditado; otras sesiones del usuario quedan revocadas al activar 2FA o registrar passkey.

### `PAS-01-RES` · Desfase entre `BCRYPT_COST=12` por defecto y hashes heredados `$2b$14$` de la BD real
- **Evidencia:** en la copia aislada de `database.sqlite`, `password_hash` tiene prefijo `$2b$14$` (coste 14). `rust/deploy/loan.env.example:29` y `WebConfig::default()` fijan `BCRYPT_COST=12`, manteniendo una diferencia ~4× en tiempo de verificación entre usuario inexistente (señuelo coste 12) y existente (coste 14).
- **Solución:** fijar `BCRYPT_COST=14` en producción o implementar rehash transparente al coste configurado tras login exitoso (o inicializar el señuelo al máximo entre `config.bcrypt_cost` y el coste detectado en `usuarios`).
- **Criterio de aceptación:** tiempo de respuesta de login para usuario inexistente y existente con contraseña errónea es estadísticamente indistinguible en la BD real.

### `OFF-02-RES` · Cola offline en `localStorage` no está vinculada al usuario autenticado
- **Evidencia:** `rust/crates/web/static/js/app.js:286,426-453` almacena ítems en `localStorage["offline_queue"]` sin `user_id`/`username`. Si una sesión expira sin clicar `/logout` y otro usuario inicia sesión en el mismo navegador, `processQueue()` ejecutará la cola del usuario anterior bajo la nueva sesión.
- **Solución:** exponer un identificador opaco de usuario (p. ej. hash corto o `user_id` en `<body data-user-id>`) y filtrar/descartar o bloquear la sincronización cuando no coincida con el autor del ítem.
- **Criterio de aceptación:** ítems encolados por usuario A nunca se sincronizan bajo sesión de usuario B.

### `COV-01` · Cobertura real 95,05 % líneas / 95,00 % funciones / 0 ramas (objetivo 100 % no alcanzado; margen +0,05 pp sobre trinquete CI)
- **Evidencia:** `cargo llvm-cov --locked --workspace --summary-only`: **95,05 %** líneas (`1.114` sin cubrir), **95,00 %** funciones, **91,18 %** regiones, `BRF:0`. Cayó desde 95,25 % tras el merge de Typst (`export_pages.rs` 84,06 %, `engine.rs` 60,29 %).
- **Solución:** cubrir los bloques alcanzables (~300–400 líneas en `export_pages.rs`, `user_repo.rs`, `engine.rs`, `notify.rs`, `account_pages.rs:40-50`, `cli/src/db.rs`), evaluar job nightly para ramas o formalizar excepción aprobada por escrito.
- **Criterio de aceptación:** cobertura alineada con objetivo o excepción firmada en `DECISIONS.md` y margen seguro sobre el trinquete CI.

### `RS-01` · Gate `rust-anything obligations . --check` en ROJO (`exit 1`)
- **Evidencia:** `rust-anything obligations . --check` falla con `exit 1`: 6 familias atestiguadas bajo `ADR-009` (`2026-12-09`) en `rust/obligations-decisions.toml` ya no coinciden en fingerprint; 1.279 obligaciones renunciadas en bloque (`ADR-010`); sin `app-cases` ni `audit.jsonl`.
- **Solución:** re-atestación humana explícita tras revisión o decisión formal de cerrar la herramienta si se retira Python.
- **Criterio de aceptación:** `rust-anything obligations . --check` sale `0` o ADR formal aprobado.

### `TST-04` · Sin pruebas E2E de navegador, visuales ni accesibilidad automatizadas en CI (ni tests automatizados de `app.js`)
- **Evidencia:** `.github/workflows/rust.yml` solo ejecuta `fmt/clippy/test/doc`, `llvm-cov`, `audit/deny` y `release`. `ui_check.mjs` y `webauthn_check.mjs` no corren en CI; la cola offline (`app.js`) carece de arnés JS automatizado.
- **Solución:** añadir job Playwright/Node en CI (o aprobación explícita de excepción) y tests unitarios JS para `processQueue()`.
- **Criterio de aceptación:** recorridos críticos E2E y pruebas de cola offline se ejecutan de forma reproducible en CI.

### `TST-05` · Sin fuzz testing
- **Evidencia:** no existe directorio `rust/fuzz` ni targets `cargo-fuzz` para validadores, parsers monetarios/fechas o formularios.
- **Solución:** crear al menos 2–3 targets de fuzz (`Money::parse`, `date_from_text`, validadores/formularios) con corpus semilla y ejecución periódica.
- **Criterio de aceptación:** corpus y targets ejecutados sin panics ni OOM.

### `TST-06` · Sin branch protection en `main`: se fusionaron PR #2 y `feature/rust-professional-pdf-reports` con CI rojo
- **Evidencia:** `gh pr view 2` (`MERGED` con `audit · deny: FAILURE` y `release: SKIPPED`) y `gh run list --branch main` (`49050165792` FAILED).
- **Solución:** activar reglas de protección de rama en GitHub (o ruleset) exigiendo checks obligatorios en verde antes de fusionar a `main`.
- **Criterio de aceptación:** imposible fusionar en `main` con cualquier job obligatorio en rojo.

### `A11Y-01` · Errores de formulario no asociados programáticamente y sin validación en dispositivo físico / lector de pantalla
- **Evidencia:** `grep -rc "aria-invalid\|aria-describedby" rust/crates/web/templates/` → **0** `aria-invalid`, solo **1** `aria-describedby` (`login_2fa.html`). Sin acta de prueba en móvil físico ni lector de pantalla (NVDA/VoiceOver/TalkBack).
- **Solución:** añadir `aria-invalid="true"` y `aria-describedby` a todos los campos con error, y ejecutar protocolo manual en dispositivo físico y lector de pantalla.
- **Criterio de aceptación:** asociación programática en formularios críticos + checklist manual firmado.

### `DOC-01` · Contradicciones documentales generalizadas tras el merge de Typst PDF
- **Evidencia:** `HANDOFF.md` y `COVERAGE.md` reportan 470 pruebas y 95,25 % cobertura; `FINAL_REPORT.md` reporta 453 pruebas, 95,92 % y `genpdf/printpdf/lopdf`; `PERFORMANCE.md` reporta binario `17,1 MB` (real `55 MB`) y RSS `~20 MB` (real post-PDF `157,1 MB`); `COMPATIBILITY.md` dice 8 migraciones (real 9).
- **Solución:** regenerar todos los documentos vivos desde una única pasada medida sobre el commit final.
- **Criterio de aceptación:** cero discrepancias numéricas ni arquitectónicas entre documentos vivos y la realidad medida.

### `OPS-01` · Validaciones operativas externas pendientes (backup histórico real, Dropbox real y rollback en VPS)
- **Evidencia:** `rust/secure_backups/` solo contiene `.backup_key` (sin backup histórico de producción en el repo); Dropbox solo fue probado contra servidor HTTP mock; el ensayo de rollback en VPS con ventana aprobada sigue pendiente.
- **Solución:** ejecutar los tres ensayos en ventana autorizada con copia aislada y registrar evidencias fechadas (sin secretos ni PII).
- **Criterio de aceptación:** actas reproducibles de restauración histórica, sincronización Dropbox real y ensayo operativo en VPS.

---

## P3 — Bajos (9)

1. **`SEC-06-UI` (P3):** `templates/account/password.html:50-51`, `templates/admin/users.html:50-51` y `cli/src/users.rs:22` siguen indicando `minlength="8" maxlength="128"` y "Mínimo 8 caracteres" en vez de `12–72`. **Solución:** actualizar atributos HTML y textos de ayuda.
2. **`FIN-01-NOTE` (P3):** `payment_service.rs:115` genera nota automática `'Distribución automática: Interés $0,00, Capital $0,00, Excedente $0,00'` cuando todo el abono pagó mora (`exp4`: pago `$1.000` con `monto_interes_mora = 1000.0`). **Solución:** incluir `Mora ${}` (o sumar mora al interés mostrado) en la nota automática.
3. **`PROP-01-RES` (P3):** `domain/tests/properties.rs:119-126` prueba `late_interest_payment_reduces_the_balance` construyendo `PaymentEntry` directamente en lugar de pasar por `Payment::to_entry()`. **Solución:** construir `Payment { interest: Money::ZERO, late_interest: mora, .. }.to_entry()`.
4. **`PAS-03-COV` (P3):** `account_pages.rs:40-50` (disparo `429 RateLimited` + auditoría de `consume_manage_rate`) tiene 0 hits en `lcov-full.info`. **Solución:** añadir prueba HTTP que supere los 10 intentos y compruebe `429` y fila en `security_logs`.
5. **`TST-07` (P3):** sin mutation testing (`cargo-mutants` no instalado). **Solución:** ejecutar `cargo mutants -p loan-domain` y archivar resultado.
6. **`TST-08` (P3):** cobertura de ramas `BRF:0` en stable. **Solución:** job nightly informativo en CI o excepción formal.
7. **`PERF-MEM` (P3):** binario `loan-web` creció a **55 MB** (+38 MB) y RSS salta de **19,91 MB → 157,08 MB** persistentes tras compilar PDFs Typst (`exp1_real_db.py`). **Solución:** validar RAM libre del VPS y documentar el nuevo presupuesto en `PERFORMANCE.md`.
8. **`A11Y-03` / `UI-01` (P3):** detalles menores de accesibilidad/design system, service worker versionado manualmente (`loan-shell-v10`) y `axe` opcional en `ui_check.mjs`. **Solución:** hacer `axe` obligatorio y derivar versión de SW en build/hash.
9. **`SEC-14-TX` (P3):** `cli/src/users.rs:625-653` (`reencrypt_two_factor_secrets`) ejecuta `UPDATE` por usuario sin envolver en una transacción SQLite única. **Solución:** envolver el bucle en `unchecked_transaction()` + `commit()`.

---

## P4 — Informativos / Higiene (5)

1. **`HYG-01` (P4):** `rust/target/` ocupa **35 GB** en disco (24 GB libres en `/`, 88 % uso). Nota: `*.profraw` ya está en `0` y los permisos locales `database.sqlite` (`600`) y `rust/secure_backups` (`700`) están corregidos.
2. **`DEP-02` (P4):** 6 advertencias `unmaintained` en `cargo audit` (`bincode 1.3.3`, `paste 1.0.15`, `rustybuzz 0.20.1`, `ttf-parser 0.25.1`, `unsafe-libyaml 0.2.11`, `yaml-rust 0.4.5`) además de `chrono` ignorado.
3. **`MORA-01` (P4):** campo `Loan.late_rate` sigue sin uso en el motor de cálculo.
4. **`ARCH-01` (P4):** `mappers.rs` mantiene `unwrap_or(0.0)` en `Money → f64`; y `RefinancingService` persiste `monto_interes_mora` en asientos `tipo='refinanciamiento'` mientras `ConsolidationService` lo consolida en `monto_interes`.
5. **`PY-REF-BUG` (P4):** el sistema Python de referencia en `main` produce `HTTP 500 AttributeError: 'str' object has no attribute 'month'` en `/panel_riesgo` sobre la copia de la BD real (`risk.py:620`), evidenciando que la base Python heredada ya presenta fragilidad frente a Rust.
