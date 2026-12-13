# 07 · Índice de evidencias reproducibles

Todas las ejecuciones se realizaron el 2026-12-12 sobre el repositorio `/home/jose/Documents/Paginas_web/Sistema_prestamos_personales` en modo solo lectura sobre el código fuente y usando copias aisladas de la BD en `/tmp/opencode/audit/`. Ningún nombre de cliente ni importe personal de la BD real fue impreso ni copiado en los informes.

---

## 1. Línea base y entorno

| Verificación | Comando | Resultado observado |
|---|---|---|
| Commit `HEAD` / `main` | `git rev-parse HEAD` | `d6707da3ebd2d800caa5c2f29598fec0183c7a23` |
| Rama `fix/closure-findings` | `git rev-parse fix/closure-findings` | `9d7798c301ffc4dca29ed54856a318b11f99cf79` (fusionada en `main` en `9eda2c5`, PR #2 `MERGED` `2026-12-13T01:16:07Z`) |
| `merge-base` | `git merge-base main fix/closure-findings` | `9d7798c301ffc4dca29ed54856a318b11f99cf79` |
| Estado del árbol | `git status -sb` | `## main...origin/main` (solo `.kiro/` sin seguimiento; sin cambios en archivos rastreados) |
| Toolchains | `rustc --version; cargo --version; cargo llvm-cov --version; cargo-audit --version; cargo-deny --version; rust-anything --version; .venv/bin/python --version; node --version; pnpm --version; sqlite3 --version; gh --version` | `rustc 1.100.1`, `cargo 1.100.1`, `cargo-llvm-cov 0.9.4`, `cargo-audit 0.23.0`, `cargo-deny 0.22.3`, `rust-anything 5.2.0`, `Python 3.14.10`, `node v24.22.2`, `pnpm 11.25.0`, `sqlite3 3.54.1`, `gh 2.98.0`, `cargo-mutants: NOT FOUND` |
| Hardware / disco | `nproc; free -h; df -h . /tmp; du -sh rust/target/` | 8 vCPUs · 15 GiB RAM (11 GiB disponibles) · 24 GB libres en `/` (88 % uso) · `rust/target/` = **35 GB** |

---

## 2. Quality gates y CI en GitHub

| Gate | Comando | Código salida | Resultado clave |
|---|---|---:|---|
| Formato | `cd rust && cargo fmt --all -- --check` | `0` | Limpio |
| Compilación | `cd rust && CARGO_INCREMENTAL=0 cargo check --locked --workspace --all-targets` | `0` | 6 crates OK |
| Clippy | `cd rust && CARGO_INCREMENTAL=0 cargo clippy --locked --workspace --all-targets -- -D warnings` | `0` | 0 warnings |
| Rustdoc | `cd rust && RUSTDOCFLAGS="-D warnings" cargo doc --locked --workspace --no-deps` | `0` | 0 warnings |
| Pruebas Rust | `cd rust && CARGO_INCREMENTAL=0 cargo test --locked --workspace` | `0` | **471 passed, 0 failed, 0 ignored** (log: `/tmp/opencode/audit/cargo-test.log`) |
| Build release | `cd rust && CARGO_INCREMENTAL=0 cargo build --locked --workspace --release` | `0` | `loan-web` **55 MB**, `loan-cli` **8,0 MB** (log: `/tmp/opencode/audit/cargo-release.log`) |
| Cobertura | `cd rust && CARGO_INCREMENTAL=0 cargo llvm-cov --locked --workspace --lcov --output-path /tmp/opencode/audit/lcov.info --summary-only` + `cargo llvm-cov report --lcov --output-path /tmp/opencode/audit/lcov-full.info` | `0` | **95,05 %** líneas (`21.403/22.517`, `1.114` miss) · **95,00 %** funcs · **91,18 %** regiones · **0/0** ramas |
| `cargo audit` | `cd rust && cargo audit` | **`1`** | **2 vulnerabilidades CVSS 7.5** (`quick-xml 0.38.4`: `RUSTSEC-2026-0194`, `RUSTSEC-2026-0195`) + 6 warnings `unmaintained` |
| `cargo deny` | `cd rust && cargo deny check` | `0` | `advisories ok, bans ok, licenses ok, sources ok` |
| Pruebas Python | `.venv/bin/python -m pytest tests/ -q` | `0` | **89 passed in 1.09s** |
| `rust-anything` | `rust-anything obligations . --check` | **`1`** | 6 familias con atestación obsoleta (`ADR-009`), 1.279 renunciadas (`ADR-010`) |
| CI GitHub `main` | `gh run view 49050165792 --log-failed` | — | `d6707da`: `fmt·clippy·test` ✓, `cobertura` ✓, `audit·deny` **✗** (`cargo audit`), `release` **SKIPPED** |
| CI GitHub PR #2 | `gh run view 49040654325 --log-failed` | — | `9d7798c`: `fmt·clippy·test` ✓, `cobertura` ✓, `audit·deny` **✗** (`cargo deny` en `rusttype 0.8.3`), `release` **SKIPPED** |

---

## 3. Experimentos reproducibles en `/tmp/opencode/audit/`

| Artefacto / script | Qué verifica | Resultado medido |
|---|---|---|
| `/tmp/opencode/audit/phase1-closure-fixes.diff` | Diff `28b296c..e36bcd9 -- rust/crates/` (2.499 líneas) | Inspección completa de los 14 hallazgos Fase 1 |
| `/tmp/opencode/audit/phase1-pdf-reports.diff` | Diff `9eda2c5..d6707da -- rust/crates/` (14.682 líneas) | Inspección de migración Typst 0.15 y rutas PDF |
| `/tmp/opencode/audit/real_copy.sqlite` | Copia aislada de `database.sqlite` (600) | `integrity_check: ok`; 112 préstamos (18 activos), 259 abonos, 29 clientes, 1 usuario (`password_hash` `blob` `$2b$14$`, `totp_secret` Fernet heredado); 3 FK históricas preexistentes (`prestamos_riesgo` filas 13, 19, 26) |
| `ldd rust/target/release/loan-{web,cli}` | Dependencias dinámicas runtime | Solo `libssl`, `libcrypto`, `libgcc_s`, `libm`, `libc`, `libz`, `libzstd` (0 Python) |
| `bench balances` vs `bench_python.py` (100 iter) | Motor de saldos sobre `/tmp/opencode/audit/bench_db.sqlite` | Rust `0,342 ms/iter` vs Python `2,582 ms/iter` (**7,54×**); checksum idéntico `30323830.10` |
| `/tmp/opencode/audit/exp1_real_db.py` | Paridad préstamo a préstamo (18/18), recorrido 42 GET, perf HTTP release, carga 500 reqs, cabeceras y CSRF | Paridad 18/18 (`max_diff_total = 0.00`); arranque `9,7 ms`; RSS `19,91 → 157,08 MB`; `/` p50 `1,43 ms` p99 `3,50 ms`; PDF cartera `8,04 ms`; 500 reqs en `0,62 s` (`810,4 req/s`); CSRF `403`, traversal `404`, GET `/logout` `405` |
| `/tmp/opencode/audit/exp2_phase1_and_financial.py` | Backup/restore bit-exacto, `SEC-14`, `SEC-13`, `CR-02`, `PAS-04`, `TST-11` | Backup dump idéntico (`347.815` chars); `reencrypt2fa` rechaza clave mala y migra con buena; `demote-all-admins` OK; BLOB login/2FA OK; 12× `/cuenta/2fa/iniciar` → `{401}` sin `429`; 2ª sesión sigue `200` tras activar 2FA; `/cuenta/2fa/desactivar` rechaza `'234567ABCD'` con **`400`** |
| `/tmp/opencode/audit/exp3_fin_rb_sec.py` | `FIN-02`, `FIN-03` Rust vs Python, `SEC-12`, evasión `SEC-07` | Consolidación principal `31360.0 = 31360.0`; refinanciamiento `21833.33 = 21833.33`; simulación refinanciamiento muestra `10.000,00` + `500,00` vs `21.833,33`; `__Host-session` + `Secure` y revocación por cambio de rol OK; `DELETE(head+tail) + INSERT(unsigned)` → `audit-verify` `exit 0` (`Rupturas: 0`) |
| `/tmp/opencode/audit/exp4_final_proofs.py` | `FIN-01` mora en vivo, sobrepago, `RB-01` antes/después de `db python-compat` | Abono `$1.000` mora baja saldo `21.833,33 → 20.833,33` (idempotente, nota omite mora); sobrepago `17.300` liquida préstamo y separa excedente `500`; antes de `python-compat` Rust `80060.20` vs Python `81060.20`, tras `python-compat` ambos `80060.20` |
| Exp5 (inline Python + `/tmp/opencode/audit/exp5b_chain.sqlite`) | `SEC-07` rotura en `undo` legítimo, crash login Python con `TEXT` (`RB-02`), HTTP Python autenticado 200 OK | Tras `POST /refinanciamiento/deshacer/1`, `audit-verify` falla (`exit 1`, `Rupturas: 1 · logs fila 3 (enlace)`); Python `/auth/login` lanza `TypeError` con `password_hash` `TEXT` y pasa `302` al convertirlo a `BLOB`; Python `/` p50 `12,99 ms`, `/clientes/` `1,74 ms`, `/flujo_caja/` `6,52 ms`, `/panel_riesgo` **HTTP 500** (`AttributeError`) |

---

## 4. Referencias de código citadas

- `rust/.cargo/audit.toml:5-15` y `rust/deny.toml:14` (`CI-01`)
- `app/infrastructure/security/auth.py:252` y `rust/crates/storage/src/user_repo.rs:119,215` (`RB-02`)
- `app/infrastructure/security/two_factor.py:72-95` y `rust/crates/app/src/two_factor.rs:48-56` (`RB-03`)
- `rust/crates/web/src/routes/account_pages.rs:40-50,309-343,449,526` (`TST-11-RES`, `PAS-04-RES`, `PAS-03-COV`)
- `rust/crates/web/src/auth.rs:644` (`TST-11-RES`)
- `rust/crates/web/src/routes/passkey_pages.rs:137-157,262-285` (`PAS-04-RES`)
- `rust/crates/app/src/consolidation_service.rs:304,491,781,811,1032` (`FIN-03-RES`, `SEC-07-RES`)
- `rust/crates/storage/src/user_repo.rs:195` y `rust/crates/storage/src/db.rs:1143-1188` (`SEC-07-RES`)
- `rust/crates/app/src/payment_service.rs:113-120` (`FIN-01-NOTE`)
- `rust/crates/domain/tests/properties.rs:119-126` (`PROP-01-RES`)
- `rust/crates/web/static/js/app.js:286,426-453` (`OFF-02-RES`)
- `rust/crates/web/templates/account/password.html:50-51` y `rust/crates/web/templates/admin/users.html:50-51` (`SEC-06-UI`)
- `rust/deploy/loan.env.example:29` (`PAS-01-RES`)
- `rust/crates/app/src/reports/engine.rs:1-241` (aislamiento Typst 0.15)
