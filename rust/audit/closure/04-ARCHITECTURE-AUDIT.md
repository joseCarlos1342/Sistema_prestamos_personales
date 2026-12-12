# 04 · Auditoría de arquitectura, calidad del código y deuda técnica

## 1. Workspace

`rust/Cargo.toml`: 6 miembros (`loan-domain`, `loan-storage`, `loan-app`, `loan-backup`, `loan-web`, `loan-cli`), edition 2024, `rust-version = "1.90"`, versión 0.3.3. Los documentos `MAP.md`, `DECISIONS.md` (ADR-001), `FINAL_REPORT.md` y `README.md` siguen diciendo **5 crates** (DOC-01).

| Crate | Dependencias internas (normales) | Rol |
|---|---|---|
| `loan-domain` | ninguna | Dinero, entidades, motor financiero, amortización, validadores, TOTP, riesgo puro |
| `loan-storage` | `loan-domain` | SQLite/rusqlite, migraciones, repositorios, mappers |
| `loan-app` | `loan-domain`, `loan-storage` | Servicios de casos de uso, PDF |
| `loan-backup` | ninguna interna | Backups cifrados compatibles |
| `loan-web` | `loan-domain`, `loan-storage`, `loan-app`, `loan-backup` | axum, sesión, plantillas, rutas |
| `loan-cli` | `loan-domain`, `loan-storage`, `loan-app`, `loan-backup` | Operación y mantenimiento |

**Veredicto:** la dirección de dependencias es correcta (hacia dentro), el dominio es puro y testeable sin I/O, y no hay ciclos. `loan-web` conoce `loan-storage` directamente además de `loan-app`; es una desviación menor aceptable (la capa web abre transacciones y usa repositorios), documentada en ADR-005.

## 2. Concurrencia y persistencia

- Una única conexión SQLite protegida por `Arc<Mutex<Database>>` (`web/src/state.rs:15-25`), con todas las operaciones ejecutadas en `spawn_blocking` (`state.rs:69-84`). Para una cartera de ~100 préstamos y pocos usuarios concurrentes es una decisión razonable: evita `SQLITE_BUSY` y mantiene transacciones `IMMEDIATE` simples. No se recomienda cambiarla sin una necesidad medida (no hay evidencia de saturación con la carga actual).
- El mutex se recupera de envenenamiento (`PoisonError::into_inner`), y hay prueba de recuperación tras pánico.
- **bcrypt fuera del lock:** verificado en login (`auth.rs:140-155`, dos fases), cambio de contraseña (`account_pages.rs:87-119`) y alta de usuario (`admin_pages.rs:146-161`). REV-M14 está realmente corregido.
- Transacciones `IMMEDIATE` (`db.rs:96-99`) y `busy_timeout` 30 s; WAL y `synchronous=NORMAL` documentado.
- SQLite se enlaza con `libsqlite3-sys` del sistema (no bundled): los binarios dependen de `libssl`, `libz`, `libzstd` y libc del host; el Dockerfile de build en Debian bookworm mitiga la compatibilidad con el VPS.

## 3. Calidad del código

| Comprobación | Resultado |
|---|---|
| `unsafe` en producción | **0**. Solo `std::env::set_var/remove_var` en pruebas de configuración (Rust 2024 lo exige `unsafe`), con justificación. |
| `unwrap`/`expect`/`panic!` fuera de `#[cfg(test)]` | **4**: `domain/src/totp.rs:38` (HMAC acepta cualquier clave), `web/src/two_factor.rs:43,53` (32 bytes y clave Fernet válida), `web/src/templates.rs:41` (plantillas compiladas al arrancar). Todos justificados. |
| `TODO`/`FIXME`/`unimplemented!`/`todo!` en `src` | **0** |
| Errores | `thiserror` por capa; mensajes de usuario genéricos (`error.rs`); sin `anyhow` en dominio |
| Tipos de dominio | `Money`, `Rate`, `LoanStatus`, `PaymentKind`, `Frequency`, errores tipados |
| Clonaciones / asignaciones | Sin patrones abusivos detectados; el motor trabaja con `&[PaymentEntry]` y `Copy` en tipos monetarios |
| Código muerto | `late_rate` y `is_valid_backup_name` en el camino de descarga (defecto) son los restos señalados |
| Complejidad | Sin funciones señaladas por clippy; `auth.rs` (1.421 líneas) y `http.rs` (5.047) son los archivos mayores, con tests inline extensos |

`cargo clippy --locked --workspace --all-targets -- -D warnings` → limpio. `cargo fmt --check` → limpio. `cargo doc` → 1 warning (URL sin enlace, `config.rs:54`).

## 4. Deuda técnica

| ID | Sev | Deuda |
|---|---|---|
| ARCH-01 | P3 | `money_to_real`/`decimal_to_real` con `unwrap_or(0.0)` (pérdida silenciosa ante conversión imposible). |
| ARCH-02 | P3 | Una conexión bajo mutex: serializa operaciones; aceptable a esta escala y documentado. |
| HYG-01 | P4 | 60 archivos `*.profraw` en `rust/` y `target/` de 19 GB en disco local (ignorados por git, no versionados). |
| HYG-02 | P4 | `database.sqlite` y `rust/secure_backups` con permisos 664/775 en el checkout (SEC-05 P4). |
| DOC-03 | P4 | Warning de rustdoc. |
| DEP-01 | P3 | Cadena PDF `genpdf 0.2 → printpdf 0.3 → lopdf 0.26` con avisos RUSTSEC justificados solo para escritura; plan de sustitución pendiente. |
| DEP-02 | P3 | `chrono` marcado unmaintained; plan de migración a `time` registrado. |

## 5. Dictamen

Arquitectura **sólida y apropiada** para el tamaño del proyecto: monolito modular, dominio puro, dependencias hacia dentro, sin microservicios innecesarios, sin `unsafe` ni pánicos en producción. La calidad idiomática es alta. La deuda restante es menor y está inventariada; no hay deuda arquitectónica grave, pero las decisiones pendientes de mora (03) sí son deuda funcional.
