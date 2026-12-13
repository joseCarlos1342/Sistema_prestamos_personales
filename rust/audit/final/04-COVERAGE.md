# 04 · Cobertura de pruebas y capas de verificación

Medición independiente ejecutada el 2026-12-12 sobre `main` (`d6707da3ebd2d800caa5c2f29598fec0183c7a23`) con `rustc 1.100.1` y `cargo-llvm-cov 0.9.4`.

---

## 1. Medición real vs documentación

Comandos ejecutados:
```bash
cd rust && CARGO_INCREMENTAL=0 cargo llvm-cov --locked --workspace --lcov --output-path /tmp/opencode/audit/lcov.info --summary-only
cd rust && cargo llvm-cov report --lcov --output-path /tmp/opencode/audit/lcov-full.info
cd rust && CARGO_INCREMENTAL=0 cargo test --locked --workspace
```

| Métrica | `rust/COVERAGE.md` (documentado 2026-12-12) | `rust/FINAL_REPORT.md` (desactualizado) | **Medición real (`d6707da`)** | Discrepancia |
|---|---:|---:|---:|---|
| **Líneas** | 95,25 % (21.383 / 22.450; 1.067 sin cubrir) | 95,92 % | **95,05 %** (21.403 / 22.517; **1.114 sin cubrir**) | **-0,20 pp** (+47 líneas sin cubrir; a solo +0,05 pp del trinquete CI 95 %) |
| **Funciones** | 95,51 % | 95,86 % | **95,00 %** (1.919 / 2.020; 101 sin cubrir) | **-0,51 pp** |
| **Regiones** | 91,74 % | 91,76 % | **91,18 %** (22.787 / 24.992; 2.205 sin cubrir) | **-0,56 pp** |
| **Ramas** | 0 (no soportado en stable) | 0 | **0 / 0 (`BRF:0`)** | Sin cambio; objetivo 100 % ramas no medido |
| **Pruebas Rust** | 470 | 453 | **471** (24 suites, 0 fallos, 0 ignoradas) | +1 prueba (`DOC-01`) |
| **Pruebas Python** | 89 (en `TEST_MATRIX.md`) | 89 | **89** (0 fallos en 1,09 s) | Coincide |

**Causa de la caída (-0,20 pp):** la integración de `feature/rust-professional-pdf-reports` (`d6707da`) introdujo código nuevo en `web/src/routes/export_pages.rs` (84,06 %, 80 líneas sin cubrir) y `app/src/reports/engine.rs` (60,29 %, 54 líneas sin cubrir) sin regenerar `rust/COVERAGE.md`.

---

## 2. Desglose real por crate

| Crate | Líneas (%) | Cubiertas / medidas | Sin cubrir | Funciones (%) | Regiones | Ramas |
|---|---:|---:|---:|---:|---:|---:|
| `loan-domain` | **99,85 %** | 2.022 / 2.025 | 3 | 100,00 % (198/198) | — | 0/0 |
| `loan-backup` | **97,69 %** | 508 / 520 | 12 | 91,84 % (45/49) | — | 0/0 |
| `loan-app` | **96,31 %** | 7.566 / 7.856 | 290 | 94,80 % (510/538) | — | 0/0 |
| `loan-storage` | **95,72 %** | 1.900 / 1.985 | 85 | 96,58 % (226/234) | — | 0/0 |
| `loan-web` | **93,49 %** | 8.442 / 9.030 | 588 | 94,11 % (863/917) | — | 0/0 |
| `loan-cli` | **87,65 %** | 965 / 1.101 | 136 | 91,67 % (77/84) | — | 0/0 |
| **TOTAL** | **95,05 %** | **21.403 / 22.517** | **1.114** | **95,00 %** (1.919/2.020) | **91,18 %** | **0/0** |

---

## 3. Peores archivos y clasificación de líneas sin cubrir

Top archivos por líneas sin cubrir (medidos desde `/tmp/opencode/audit/lcov-full.info` y `llvm-cov-summary.log`):

| Archivo | % líneas | Sin cubrir | Cubiertas / totales | Clasificación predominante de líneas sin cubrir |
|---|---:|---:|---:|---|
| `web/src/routes/passkey_pages.rs` | 48,13 % | 291 | 270 / 561 | Ceremonias WebAuthn (requieren autenticador o emulador CDP) + helpers de respuesta (`append_cookie`, `json_with_cookie` alcanzables con prueba unitaria). |
| `cli/src/notify.rs` | 50,91 % | 81 | 84 / 165 | Cliente HTTP OneSignal (`send_push`, alcanzable con servidor mock local como ya hace `dropbox.rs`). |
| `web/src/routes/export_pages.rs` | 84,06 % | 80 | 422 / 502 | **Alcanzable con prueba:** validación de fechas inválidas, filtros `from`/`to` y ramas de exportación PDF nuevas de Typst. |
| `storage/src/user_repo.rs` | 89,00 % | 68 | 550 / 618 | **Alcanzable con prueba:** CRUD de passkeys (`webauthn_user_id`, `set_webauthn_user_id`, `add_passkey`, etc.) en SQLite puro sin necesitar navegador. |
| `app/src/reports/engine.rs` | 60,29 % | 54 | 82 / 136 | **Alcanzable + defensivo:** `DocumentWorld::today`, plantilla desconocida y formato de errores de compilación Typst. |
| `web/src/routes/account_pages.rs` | 94,82 % | 34 | 623 / 657 | **Código crítico sin cubrir:** líneas 40–50 (`consume_manage_rate` → `429 RateLimited` + evento de auditoría `2fa_manage_rate_limited`, `PAS-03-COV`) + ramas defensivas (`NotFound`). |
| `cli/src/main.rs` | 83,78 % | 30 | 155 / 185 | Despacho de subcomandos/errores de configuración CLI (alcanzables con pruebas de binario). |
| `web/src/auth.rs` | 97,39 % | 27 | 1.006 / 1.033 | Ramas defensivas y errores de BD/corrupción. |
| `web/src/passkey.rs` | 78,05 % | 27 | 96 / 123 | Gestión de desafíos WebAuthn y configuración RP (parcialmente alcanzable con tests unitarios). |
| `web/src/routes/report_pages.rs` | 94,53 % | 26 | 449 / 475 | Ramas de error/filtros en generación de informes PDF (alcanzable). |
| `app/src/reports/documents/activity.rs` | 86,03 % | 25 | 154 / 179 | Ramas de filtros y formato en documento Typst nuevo (alcanzable). |
| `domain/src/financial.rs` | 99,85 % | 2 | — | `overdue_capital`: retornos tempranos `installments == 0` / `planned_capital <= 0` (alcanzables con 2 tests unitarios simples). |
| `cli/src/db.rs` | 93,75 % | 9 | 135 / 144 | Guardas `archivo no existe` en `audit_verify` y `reconcile_for_python` (alcanzables con 2 tests). |

### Evaluación de exclusiones y de cobertura de ramas

- **Exclusiones:** no se encontraron atributos `#[coverage(off)]` ni exclusiones arbitrarias de módulos en `Cargo.toml` o `rust.yml` para maquillar la cifra. Sin embargo, el residual real de **1.114 líneas** NO es solo "inalcanzable": al menos **~300–400 líneas** (en `export_pages.rs`, `user_repo.rs`, `notify.rs`, `engine.rs`, `account_pages.rs:40-50`, `cli/src/db.rs`, `activity.rs`, `domain/src/financial.rs`) son **directamente alcanzables** con pruebas unitarias/HTTP normales sin hardware externo.
- **Cobertura de ramas (`BRF:0`):** la limitación de `rustc` stable (no soporta `-C instrument-coverage` branch coverage) es real, pero **evitable** añadiendo un job no-bloqueante (o programado) en CI con `toolchain: nightly` ejecutando `cargo +nightly llvm-cov --branch --locked --workspace --summary-only`. Mientras no exista esa medición o una excepción formal firmada por el propietario, el requisito "100 % de líneas, funciones y ramas medibles" del plan sigue **IN_PROGRESS / FAILED**.

---

## 4. Calidad de aserciones y mutation testing

- **Calidad de aserciones:** en general las pruebas tienen aserciones concretas sobre saldos, estados HTTP, columnas SQL y headers. Se detectaron dos puntos débiles relevantes:
  1. `domain/tests/properties.rs:119-126` (`late_interest_payment_reduces_the_balance`): construye `PaymentEntry` directamente poniendo `interest = mora`, sin invocar `Payment::to_entry()`. Un mutante que eliminase `+ self.late_interest.value()` en `entities.rs:193` **sobreviviría** a este property test (aunque lo atraparía el test unitario de `entities.rs`).
  2. `account_pages.rs:40-50` (`PAS-03`): la lógica de bloqueo por rate limit en gestión 2FA no tiene prueba que la dispare.
- **Mutation testing (`cargo-mutants`):**
  - Verificación de entorno: `cargo-mutants` **no está instalado** (`NOT FOUND` en línea base) y las reglas de auditoría prohíben instalar dependencias/CLIs sin permiso explícito. Por tanto, **no es viable ejecutarlo en esta sesión**.
  - Recomendación concreta y viable para la siguiente sesión: instalar `cargo-mutants` en entorno de desarrollo o CI semanal y ejecutarlo acotado al núcleo financiero (`cd rust && cargo mutants -p loan-domain --timeout 60`), que solo tiene ~2.025 líneas y tardará pocos minutos, garantizando que las pruebas financieras realmente maten mutantes en signos, límites (`<=` vs `<`), redondeos y `to_entry()`.

---

## 5. Matriz de pruebas por capa

| Capa de pruebas | Presente | Volumen verificado | Brecha respecto al plan |
|---|---:|---|---|
| Unitarias (`src/lib.rs`) | Sí | 250 (`domain` 71, `app` 78, `web` 55, `cli` 21, `storage` 13, `backup` 12) | `account_pages.rs:40-50` y CRUD passkeys en `user_repo.rs` sin cubrir |
| Integración de servicios y storage | Sí | 80 (`storage` 26, `consolidation` 24, `cashflow` 19, `statistics` 11, `risk` 5 — total 85 con risk) | Sin test de `RefinancingService::undo` + `verify_audit_chain` |
| Integración CLI (binario real) | Sí | 17 (`cli/tests/cli.rs`) | Falta test de `audit_verify` con borrado de filas y `db python-compat` sobre auth |
| HTTP end-to-end en memoria (`axum`) | Sí | 102 (`web/tests/http.rs`) | Faltan tests de filtros `export_pages.rs` y backup code con 6 dígitos en `/cuenta/2fa/desactivar` |
| Diferenciales Python ↔ Rust | Sí | 10 tests (`1.100` casos `financial_golden.json` + `30` `balances_golden.json`) | Sin fixtures diferenciales de abonos persistidos con mora (post-`python-compat`) ni consolidación/refinanciamiento |
| Property-based (`proptest`) | Parcial | 7 propiedades (`domain/tests/properties.rs`, 128 casos c/u) | `late_interest_payment_reduces_the_balance` debe pasar por `Payment::to_entry()` |
| Concurrencia / idempotencia | Parcial | Cubierta en `payment_service` y `consolidation` (transacción `IMMEDIATE`) | `RefinancingService::refinance` lee `simulation` antes de `tx` (`FIN-03-RES`) |
| E2E navegador real en CI | **No** | Existen scripts externos (`ui_check.mjs`, `webauthn_check.mjs`), no en CI | Ausente de `.github/workflows/rust.yml` (`TST-04`) |
| Visuales / cross-browser | **No en CI** | Solo capturas puntuales en Chromium headless | Sin Firefox/WebKit ni ejecución en CI |
| Accesibilidad automatizada (`axe`) y manual | **No** | `axe` opcional en `ui_check.mjs`, no en CI | Sin `axe` obligatorio ni lector de pantalla / dispositivo real (`A11Y-01`, `UI-01`) |
| Fuzz testing | **No** | 0 targets (`rust/fuzz` inexistente) | Pendiente (`TST-05`) |
| Mutation testing | **No** | `cargo-mutants` ausente | Pendiente (`TST-07`) |
| JS cliente (cola offline `app.js`) | **No** | Solo `node --check` sintáctico | Sin pruebas automatizadas de `processQueue()` ni vínculo de usuario |
| Resiliencia / SIGTERM | Sí | Test de binario `serve` + SIGTERM en `http.rs` (estable en esta ejecución) | — |
