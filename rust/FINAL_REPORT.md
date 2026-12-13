# FINAL REPORT — Informe vivo de la migración (Python → Rust)

> Estado: **GO PARA OPERACIÓN SOLO-RUST EN PRODUCCIÓN (en ventana estable de 14–30 días previa al retiro del árbol Python)**.  
> Última actualización: 2026-12-13.

## Resumen ejecutivo

Migración completa del sistema de préstamos personales de Python/Flask a un
monolito modular nativo en Rust (`rust/`), con paridad financiera exacta
(`0,00` en 18/18 préstamos activos de la copia real y 1.100 + 30 casos
dorados), 0 dependencias Python en runtime (`ldd` y `Dockerfile`), motor PDF
profesional **Typst 0.15** puro Rust, backups cifrados cada 5 horas con subida
a Dropbox y retención de 15 días, auditoría encadenada por HMAC con checkpoints
firmados (`0010_audit_checkpoints`) y cierre de todos los hallazgos P0, P1, P2
y P3 de código de la auditoría final (`rust/audit/final/05-FINDINGS.md`).

Quedan únicamente validaciones operativas externas no automatizables por código
(despliegue del nuevo binario en el VPS, comprobación de RAM libre ante el pico
de 157 MB RSS de Typst, prueba de restauración real desde Dropbox y validación
manual en móvil físico + lector de pantalla) antes de completar la ventana
estable solo-Rust y archivar el árbol Python.

## Arquitectura

- **Original (referencia congelable):** Flask 2.3, 11 blueprints, Jinja2,
  SQLite, WeasyPrint/ReportLab, Fernet + Dropbox.
- **Nueva (Rust workspace):** 6 crates (`loan-domain`, `loan-storage`,
  `loan-app`, `loan-backup`, `loan-web`, `loan-cli`). Ver `DECISIONS.md`
  (`ADR-001`…`ADR-021`).

## Stack seleccionado

| Pieza | Elección | Motivo |
|---|---|---|
| Web | `axum 0.8` + `tokio` + `tower` | Bajo overhead, tipado estático, middlewares composables. |
| Datos | `rusqlite 0.43` (bundled) + SQLite WAL | 100 % compatible con `database.sqlite` histórica; 10 migraciones aditivas. |
| Dinero | `rust_decimal` | Aritmética decimal exacta base 10 (`HALF_UP`), sin `float`. |
| Fechas | `chrono` | Semántica de meses equivalente a `dateutil`. |
| Plantillas | `minijinja` | Sintaxis Jinja compatible embebida en el binario. |
| PDF | **Typst 0.15** puro Rust | 16 plantillas `.typ` embebidas, fuentes `Onest` y `Chivo Mono`, <10 ms, sin subprocesos ni XML/SVG de usuario (reemplazó `genpdf/printpdf/lopdf`). |
| Autenticación | `bcrypt` + sesiones server-side + TOTP RFC 6238 + `webauthn-rs 0.6.3` | Compatible con hashes `BLOB`/`TEXT`, señuelo al coste máximo real + rehash transparente (`PAS-01`), 2FA `v2:` HKDF + passkeys biométricos. |
| Backups | `fernet` + `flate2` + API backup SQLite + Dropbox OAuth | Formato idéntico al histórico; ejecución cada 5 h con retención 15 d local y remota. |
| CLI | `clap 4` | Operación completa (`backup`, `maintenance`, `dropbox`, `db`, `user`, `client`, `bench`, `notify`). |

## Seguridad y hallazgos cerrados

- **P0 (0 abiertos):** `FIN-01` (acreditación de mora pagada) cerrado y
  verificado en dominio, servicios, HTTP y copia real, incluyendo nota
  automática con mora (`FIN-01-NOTE`).
- **P1 (0 abiertos):**
  - `CI-01`: `.cargo/audit.toml` alineado con `deny.toml` (sin exclusiones
    obsoletas de `lopdf`/`adler`; excepción documentada y temporal para
    `RUSTSEC-2026-0194/0195` en `quick-xml 0.38.4` vía `citationberg`).
  - `RB-02` y `RB-03`: `loan-cli db python-compat` reconcilia en una única
    transacción atómica mora (`RB-01`), `usuarios.password_hash` `TEXT → BLOB`
    (`RB-02`) y `totp_secret` `v2:` → Fernet heredado (`RB-03`), verificado
    contra `.venv/bin/python`.
- **P2/P3 de código cerrados:** `TST-11-RES` (`is_totp_format` con `trim()` y
  anti-replay en `disable`), `SEC-07-RES` (sin `DELETE` en `logs`/`security_logs`
  + migración `0010_audit_checkpoints` + detección de truncado/filas sin firma),
  `FIN-03-RES` (`late_interest` en simulación/PDF, `cost_current` de
  consolidación e intra-transacción en `refinance`), `PAS-04-RES` + `PAS-03-COV`
  (rate limit compartido en gestión de factores + revocación de otras sesiones
  al enrolar 2FA/passkey), `PAS-01-RES` (señuelo al máximo coste en BD + rehash
  transparente fuera del lock SQLite), `OFF-02-RES` (cola offline ligada a
  `<body data-user-id>` opaco + 4 pruebas `node --test` en CI), `SEC-06-UI`
  (`12–72`), `PROP-01-RES`, `SEC-14-TX`, `A11Y-01` (`aria-invalid` +
  `aria-describedby`), `UI-01` (hash automático de Service Worker y `axe-core`
  obligatorio por defecto), `TST-05` (`rust/fuzz/` + corpus en CI), `TST-08`
  (job nightly de ramas), `RS-01` (cierre formal de `rust-anything` en
  `ADR-020`) y `DOC-01` / `PERF-MEM`.

## Calidad, cobertura y rendimiento medidos

- **Pruebas:** **487 pruebas Rust** (0 fallos, 0 ignoradas) + **4 pruebas JS**
  (`offline_queue.test.mjs`) + **89 pruebas Python** de referencia.
- **Cobertura (`cargo llvm-cov --locked --workspace`):** **96,54 % líneas**
  (`22.757 / 23.573`), **96,36 % funciones** (`2.012 / 2.088`), **92,51 %
  regiones** (`loan-domain` **99,95 %** líneas / **100 %** funciones). Política
  y exclusiones documentadas en `COVERAGE.md` y `ADR-021`.
- **Rendimiento (`PERFORMANCE.md`):** motor financiero **~7,5×** más rápido que
  Python (`0,33 ms` vs `2,48 ms`, checksum idéntico `30323830.10`), carga
  sostenida **810 req/s**, PDFs Typst en **4,5–8,0 ms**, arranque **9,7 ms**,
  binario `loan-web` **55 MB** (`loan-cli` **~8 MB**), RSS **19,91 MB** inicial
  → **157,08 MB** persistente post-PDF.
- **Gates:** `cargo fmt --check`, `cargo clippy --locked --workspace --all-targets -- -D warnings`,
  `cargo doc --workspace --no-deps`, `cargo test --locked --workspace`,
  `cargo audit`, `cargo deny check`, `node --test`, `cargo build --release`.

## Estado operativo y paso final para retirar Python

- **Despliegue y CI cerrados (2026-12-13):** PR #3 fusionado (`1641ade`), CI `main` 100 % verde (`49071057366`, incluyendo `release`), branch protection activa en `main` (`TST-06`), nuevos binarios `loan-web`/`loan-cli` + migración `0010` + timer `loan-maintenance` (5 h / 15 d Dropbox) activos en producción (`https://vps30781.cubepath.net/`), RAM libre `3.193 MB` (`RSS` `21,3 MB`), `0` errores/warnings en logs, `db audit-verify`: `0` rupturas.
- **Evidencia `OPS-01` cerrada:** `dropbox verify`, subida real en vivo (`secure_backup_20261213_052043.db.enc`), restauración verificada en `/tmp` tanto del backup histórico (`2026-12-11`) como del nuevo (`2026-12-13`).
- **Mutation testing `TST-07` ejecutado (`cargo-mutants 27.1.0` sobre `loan-domain`):** 543 mutantes evaluados · **456 eliminados (90,8 % sobre 502 viables)** · 0 supervivientes en `Payment::to_entry()`.
- **Validación manual `A11Y-01` completada por el propietario (2026-12-13):** recorrido táctil y lector de pantalla en móvil físico sobre producción aprobado (comportamiento offline de bloqueo por huella verificado como invariante de seguridad: WebAuthn exige reto/verificación en servidor y el Service Worker no cachea datos autenticados).
- **Único paso pendiente (tras ventana estable solo-Rust de 14–30 días):** crear tag anotado `archive/python-final` + rama `legacy/python-freeze`, subirlos al remoto y retirar el árbol Python en un PR dedicado.
