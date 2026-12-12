# MAP — Mapa del repositorio y del sistema

> Fuente de verdad de estructura. Actualizar cuando cambie la organización.
> Estado: migración avanzada en `migration/full-rust` (ver `rust/HANDOFF.md`).

## Sistema original (Python/Flask) — referencia funcional

- `app.py` + `app/__init__.py` — Application Factory.
- `app/blueprints/` — 11 blueprints, **98 rutas HTTP**:
  - `admin.py` (`/admin`, 15), `api.py` (`/api`, 13), `auth.py` (`/auth`, 9),
    `cashflow.py` (`/flujo_caja`, 10), `clients.py` (`/clientes`, 10),
    `consolidation.py` (`/consolidacion`, 7), `dashboard.py` (sin prefijo, 7),
    `loans.py` (`/prestamos`, 12), `payments.py` (sin prefijo, 4),
    `pwa.py` (3), `refinancing.py` (`/refinanciamiento`, 8).
- `app/domain/` — entidades, validadores y servicios de dominio:
  - `services/financial.py` (1218 líneas) motor financiero: saldos, interés por
    períodos, distribución de abonos, amortización, mora, condonaciones.
  - `services/consolidation.py` (1397), `services/risk.py` (1250),
    `services/statistics.py` (884), `services/cashflow.py` (858).
- `app/infrastructure/`:
  - `database/` conexión SQLite (`connection.py`), esquema (`schema.py`),
    pool opcional, optimizador y repositorios (`loan.py` 1007, `client.py` 1058,
    `payment.py` 522, `log.py` 253, `base.py` 358).
  - `security/` auth, middleware, monitor, permisos, 2FA TOTP, validador.
  - `backup/secure_backup.py` backups cifrados AES-256 + Dropbox.
  - `logging/` logger y secure_logger.
- `app/services/` audit_manager, audit_service, cache_service,
  optimization_service, report_service (PDF).
- `app/utils/` calculators, helpers, normalization, safe_math.
- `templates/` 61 plantillas Jinja2 (ver inventario en HANDOFF).
- `static/` 71 CSS + 15 JS + PWA (`sw.js` 570 líneas, `manifest.json`).
- `scripts/` mantenimiento, backups, benchmarks, minify, setup.
- `tests/` 89 tests existentes (baseline: todos pasan).

## Base de datos SQLite (`database.sqlite`)

28 tablas declaradas en el esquema de referencia (`rust/schema_reference.sql`); la BD local tiene 31 tras aplicar las 8 migraciones aditivas de Rust, incluidas las internas de SQLite: `abonos`, `active_sessions`, `alertas_flujo`, `alertas_flujo_caja`,
`clientes`, `config_riesgo`, `configuracion`, `configuracion_flujo`,
`consolidacion_prestamos`, `consolidaciones`, `historial_puntajes`, `logs`,
`movimientos_flujo_caja`, `movimientos_proyectados`, `prestamos`,
`prestamos_riesgo`, `rate_limit_events`, `refinanciamientos`, `schema_meta`,
`security_logs`, `security_questions`, `security_sessions`, `snapshots_mora`,
`usuarios` (+ `sqlite_sequence`, `sqlite_stat1`).

Datos reales presentes (no usar en pruebas ni enviar a servicios externos):
112 préstamos, 259 abonos, 29 clientes, 1 usuario, 251 logs.

## Sistema nuevo (Rust)

Workspace Cargo en `rust/` (monolito modular, ver `MIGRATION_PLAN.md` y `DECISIONS.md`):

- `crates/domain` (`loan-domain`) — dinero exacto, entidades, motor financiero,
  amortización, validadores y riesgo puro.
- `crates/storage` (`loan-storage`) — SQLite/rusqlite, migraciones versionadas
  con checksum y repositorios.
- `crates/app` (`loan-app`) — servicios de préstamos, abonos, clientes,
  consolidación/refinanciamiento, riesgo, estadísticas, flujo de caja y PDF.
- `crates/web` (`loan-web`) — axum + MiniJinja, estáticos/PWA y pruebas HTTP.
- `crates/backup` (`loan-backup`) y `crates/cli` (`loan-cli`) — backups
  cifrados, mantenimiento y operación.
- `deploy/` (systemd, entorno), `scripts/` (golden, benchmark, UI) y
  documentación viva en `rust/*.md`.
