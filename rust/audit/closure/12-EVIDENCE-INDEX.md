# 12 · Índice de evidencias

**Baseline:** rama `migration/full-rust`, commit `b06973b28e28c3670a549658cd75d0e19533cbff` (2026-12-11), árbol de trabajo limpio salvo `.kiro/` no rastreado. `main` = `66705d3` = punto de creación de la rama (sin divergencia). Entorno: Kali Linux 7.2.15 x86_64, 8 vCPU, 15 GiB RAM, disco 83 % usado, rustc/cargo 1.100.1, Python 3.14.10 (`.venv`), Node 24.22.2, SQLite 3.x, rust-anything 5.2.0, cargo-llvm-cov, cargo-audit 0.23.0, cargo-deny 0.22.3, gh autenticado.

## Comandos ejecutados y resultado

| # | Comando | Resultado |
|---|---|---|
| 1 | `git status/rev-parse/log` | Rama y commit registrados; `main` sin cambios |
| 2 | `git diff --stat main..migration/full-rust` | 239 archivos, 81.547 inserciones; `app/`, `templates/`, `static/`, `tests/`, `requirements.txt` **sin cambios** |
| 3 | `cargo fmt --all -- --check` | OK |
| 4 | `cargo check --locked --workspace --all-targets` | OK |
| 5 | `cargo clippy --locked --workspace --all-targets -- -D warnings` | OK |
| 6 | `cargo test --locked --workspace` | **450 pasan, 0 fallan, 0 ignoradas** |
| 7 | `cargo build --locked --workspace --release` | OK |
| 8 | `cargo doc --locked --workspace --no-deps` | OK con 1 warning (`config.rs:54`) |
| 9 | `cargo llvm-cov --locked --workspace` + `llvm-cov report --lcov` | Líneas **95,92 %** (16.864/17.582), funciones **95,86 %**, regiones **91,76 %**, ramas 0 |
| 10 | `cargo audit` | 0 vulnerabilidades; 6 avisos *unmaintained* transitivos (PDF/chrono) |
| 11 | `cargo deny check` | `advisories ok, bans ok, licenses ok, sources ok` |
| 12 | `.venv/bin/python -m pytest tests/` | **89 pasan** (sistema Python original) |
| 13 | `gh run list/view` | HEAD `b06973b` → run 48898202519 **success** (4 jobs); 5 runs previos fallidos por SIGTERM flaky (log verificado) |
| 14 | `gh api .../branches/migration/full-rust/protection` | **403**: plan gratuito sin protección de rama |
| 15 | Migración sobre copia aislada de la BD real | 8 migraciones ya aplicadas; `db migrate` → "0 aplicadas" (idempotente); conteos de las 29 tablas **idénticos**; `integrity_check` ok; 3 FK históricas |
| 16 | Migración en BD vacía nueva | 8 aplicadas, segunda ejecución 0, 30 tablas |
| 17 | `loan-cli db check` (copia real) | Aviso de 3 FK, **exit 0**; `--strict` → **exit 1** |
| 18 | `loan-cli db check` sobre ruta inexistente | Error, **exit 1**, no crea la BD (AUD-01 corregido) |
| 19 | `backup create` → `verify` → `restore --target` | Integridad ok; **volcado SQL idéntico** (`diff` vacío) |
| 20 | `bench balances` vs `bench_python.py` | Rust 0,502 ms vs Python 2,652 ms (5,3×), **mismo checksum**; subagente: 0,334 vs 2,290 (6,9×) |
| 21 | Latencia HTTP propia (30 peticiones/endpoint) | Medianas 0,77–1,57 ms, p95 0,88–2,15 ms |
| 22 | RSS y tamaño de binarios | RSS 20,8 MB; `loan-web` 17,1 MB; `loan-cli` 8,1 MB |
| 23 | Recorrido HTTP autenticado Python↔Rust (copias aisladas) | 33 rutas comparadas; 3 páginas 500 solo en Python (AL-04); brechas PAR-01; perfiles de cliente reales 200/200 |
| 24 | Abono con mora en copia aislada (Rust) | Abono insertado con `monto_interes_mora`; **checksum idéntico con y sin él**; saldo Python idéntico → FIN-01 |
| 25 | Idempotencia HTTP | 2 POST con la misma clave → **1 abono** |
| 26 | `rust-anything obligations . --check` (raíz y `rust/`) | **exit 1** en ambos (6 familias; 19 obligaciones TS/JS desde `rust/`) |
| 27 | Disponibilidad externa `https://vps30781.cubepath.net/login` | **200**, frontend Rust v0.3.3 |
| 28 | `ui_check.mjs` (subagente, light+dark) | 282 capturas, 0 problemas del arnés, 0 errores de consola; **axe no ejecutado** (no instalado) |
| 29 | Revisión de código dirigida | `to_entry` descarta mora; `is_valid_backup_name` en descarga; logout GET en `lock.html`; señuelo coste 12; 4 `expect` justificados fuera de tests; sin `unsafe` de producción |

## Evidencias no persistentes

Los informes de dominio completos de los cuatro subagentes y los scripts de auditoría se generaron en `/tmp/opencode/audit/` (no versionado): `domain-financial.md`, `domain-security.md`, `domain-frontend.md`, `domain-testing-ci-docs.md`, `crawl.py`, `route_parity.py`, `test_results.txt`, `lcov.info`, copias de BD aisladas. Este índice y los documentos 01–13 resumen sus resultados verificados; los datos originales no se copian al repositorio (privacidad).

## Fuentes internas consultadas

`plan.md`, `AGENTS.MD`, `rust/{MIGRATION_PLAN,MAP,HANDOFF,FINAL_REPORT,BLOCKERS,BUG_REGISTER,BEHAVIOR_CHANGES,COMPATIBILITY,COVERAGE,TEST_MATRIX,PERFORMANCE,SECURITY,SECURITY_AUDIT,THREAT_MODEL,DESIGN_AUDIT,DESIGN_SYSTEM,ACCESSIBILITY,DEPLOYMENT,DECISIONS,CHANGELOG,GLOSSARY,README,CONTRIBUTING}.md`, `AUDITORIA_MIGRACION_PYTHON_RUST.md`, `DESIGN.md`, `PRODUCT.md`, `app/domain/services/financial.py`, `app/domain/services/consolidation.py`, `app/blueprints/*.py`, `app/core/config.py`, `.github/workflows/{rust,semgrep}.yml`, `rust/deny.toml`, `rust/.cargo/audit.toml`, `rust/obligations-decisions.toml`.

## Correcciones a la evidencia inicial de esta auditoría

- La primera medición de cobertura etiquetó las columnas de `llvm-cov` como "líneas"; el informe `lcov` agregado (LF/LH) demuestra que la columna del 91,76 % es **regiones** y que las líneas son **95,92 %**. Se corrige en todos los documentos.
- Un archivo SQLite vacío llamado `--help` apareció en la raíz durante la sesión (artefacto de un comando concurrente, sin esquema ni datos) y fue eliminado; el árbol queda como al inicio más `.kiro/`.
