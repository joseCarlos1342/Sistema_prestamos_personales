# HANDOFF — Checkpoint de la migración (Python → Rust)

> Leer al inicio de cada sesión junto con `rust/MAP.md`, `rust/FINAL_REPORT.md`
> y `rust/audit/final/06-VERDICT.md`.  
> Estado global: **READY FOR VPS CUTOVER (Bloques 0–3 completados; pendiente Bloque 4 operativo)**.

## Checkpoint actual (2026-12-12)

- **Auditoría final independiente:** `rust/audit/final/00-EXECUTIVE-SUMMARY.md`
  a `07-EVIDENCE-INDEX.md` (sobre `main` `d6707da`, que había emitido `NO-GO`
  con 3 P1 y 14 P2).
- **Cierre técnico completado (Bloques 0–3):**
  - **Bloque 0 (Backups Dropbox 5h/15d):** `loan-maintenance.timer` cada 5 h
    (`OnUnitActiveSec=5h`), subida a Dropbox (`/backups/rust`), purga remota
    `loan-cli dropbox prune --days 15` y retención 15 días local y remota.
  - **Bloque 1 (todos los P1 cerrados):**
    - `CI-01`: `.cargo/audit.toml` alineado con `deny.toml` (sin `lopdf`/`adler`;
      excepción temporal documentada `RUSTSEC-2026-0194/0195` en `quick-xml 0.38.4`).
    - `RB-02` y `RB-03`: `loan-cli db python-compat` reconcilia atómicamente
      mora (`RB-01`), `password_hash` `TEXT → BLOB` (`RB-02`) y `totp_secret`
      `v2:` → Fernet heredado (`RB-03`), verificado contra `.venv/bin/python`.
  - **Bloque 2 (todos los P2 de seguridad/finanzas/funcionalidad cerrados):**
    - `TST-11-RES`: `is_totp_format` con `trim()` en `auth.rs` y
      `account_pages.rs`, anti-replay en `disable` y test HTTP con `'234567ABCD'`.
    - `SEC-07-RES`: eliminados `DELETE` sobre `logs`/`security_logs` en
      `RefinancingService::undo` y `UserRepository::delete_user`; migración
      `0010_audit_checkpoints` con ancla firmada y detección de truncado y filas
      sin firma post-0009.
    - `FIN-03-RES`: `late_interest` en `RefinanceSimulation` (UI + PDF),
      `cost_current` de consolidación con mora y cálculo dentro de la
      transacción `IMMEDIATE` en `refinance`.
    - `PAS-04-RES` y `PAS-03-COV`: `consume_manage_rate` aplicado a
      `start_setup`, `register_start`, `change_password` y `passkey::delete`;
      revocación de otras sesiones al activar 2FA o registrar passkey; test
      HTTP de `429` auditado (`account_pages.rs` 98,38 %).
    - `PAS-01-RES`: señuelo al coste máximo real en `usuarios` (`$2b$14$`) +
      rehash transparente fuera del lock SQLite en login.
    - `OFF-02-RES`: `<body data-user-id="<tag_opaco>">` inyectado en todas las
      páginas HTML autenticadas; cola offline en `app.js` estrictamente aislada
      por usuario + suite `node --test rust/scripts/offline_queue.test.mjs` en CI.
  - **Bloque 3 (P3, cobertura, fuzz/CI, RS-01 y DOC-01):**
    - `SEC-06-UI` (`12–72`), `FIN-01-NOTE` (mora en nota automática),
      `PROP-01-RES` (`Payment::to_entry()`), `SEC-14-TX` (transacción atómica en
      `reencrypt2fa`), `A11Y-01` (`aria-invalid` + `aria-describedby`), `UI-01`
      (hash de versión automático en `/sw.js` y `axe-core` obligatorio por
      defecto en `ui_check.mjs`), más fix de consulta `refinanciamientos` en
      `export_pages.rs` (`/exportar/actividad.pdf`).
    - `COV-01` / `TST-04/05/08`: cobertura real subida de 95,05 % a **96,54 %
      líneas** / **96,36 % funciones** (`loan-domain` 99,95 % / 100 %); 3
      targets `cargo-fuzz` en `rust/fuzz/` + corpus en `domain/tests/fuzz_corpus.rs`;
      CI con `node --test` y job semanal `branch-coverage` (`nightly --branch`).
    - `RS-01`: `rust-anything` cerrado formalmente por **ADR-020**; política de
      cobertura y checkpoints HMAC registrados en **ADR-021** (`rust/DECISIONS.md`).
    - `DOC-01` / `PERF-MEM`: `HANDOFF`, `COVERAGE`, `FINAL_REPORT`,
      `PERFORMANCE`, `TEST_MATRIX` y `COMPATIBILITY` regenerados desde una única
      pasada medida (Typst 0.15, 10 migraciones, 55 MB `loan-web`, 157 MB RSS
      post-PDF).

## Gates verificados (2026-12-12)

- `cargo fmt --all -- --check`: **PASS**
- `cargo clippy --locked --workspace --all-targets -- -D warnings`: **PASS**
- `cargo doc --workspace --no-deps`: **PASS** (0 warnings)
- `cargo test --locked --workspace`: **PASS — 487 pruebas Rust** (0 fallos, 0 ignoradas)
- `node --check rust/crates/web/static/js/app.js && node --test rust/scripts/offline_queue.test.mjs`: **PASS — 4 pruebas JS**
- `cargo llvm-cov --locked --workspace --summary-only --fail-under-lines 95`: **PASS — 96,54 % líneas / 96,36 % funciones / 92,51 % regiones**
- `cargo audit`: **PASS (exit 0)** (0 vulnerabilidades; solo 6 warnings `unmaintained` permitidos)
- `cargo build --locked --workspace --release`: **PASS** (`loan-web` ~55 MB, `loan-cli` ~8 MB)
- `pytest tests/` (referencia Python): **89 pruebas en verde**

## Próxima acción concreta (Bloque 4 · Despliegue controlado y retiro de Python)

1. Commitear / fusionar en `main` (con branch protection activada, `TST-06`) y
   confirmar el workflow `Rust` 100 % verde en GitHub Actions incluyendo `release`.
2. Desplegar los nuevos binarios `loan-web` y `loan-cli` + `loan-maintenance.service`/`.timer`
   en el VPS (`https://vps30781.cubepath.net`), aplicar migraciones (`0010`), y
   comprobar RAM libre ante el RSS post-PDF de Typst (~157 MB).
3. Verificar en el VPS: `loan-cli dropbox verify`, ejecución manual de
   `loan-maintenance.service`, descarga y `backup verify`/`restore` en `/tmp` de
   una copia real de Dropbox y de un backup histórico (`OPS-01`).
4. Completar validación manual en móvil físico + lector de pantalla (`A11Y-01`).
5. Tras ventana estable solo-Rust (14–30 días sin incidencias), crear tag
   anotado `archive/python-final` + rama `legacy/python-freeze` antes de retirar
   el árbol Python del repositorio.
