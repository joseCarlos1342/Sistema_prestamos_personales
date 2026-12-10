# Sistema de préstamos personales · runtime Rust

Migración del sistema Flask original a un backend nativo en Rust manteniendo
los datos existentes. El código Python se conserva como referencia funcional
hasta completar la sustitución (ver `rust/FINAL_REPORT.md`).

## Estructura

```
rust/
├── Cargo.toml               # workspace (edition 2024)
├── crates/
│   ├── domain/              # motor financiero puro (sin I/O)
│   ├── storage/             # SQLite, migraciones y repositorios
│   ├── app/                 # servicios de aplicación
│   ├── web/                 # servidor HTTP (axum) + plantillas + estáticos
│   └── cli/                 # backups, mantenimiento, Dropbox, comandos de BD
├── scripts/gen_golden.py    # genera fixtures diferenciales desde el Python original
└── docs (MAP, HANDOFF, DECISIONS, TEST_MATRIX, COVERAGE, ...)
```

## Compilar y probar

```bash
cd rust
cargo build --workspace
cargo test --workspace          # o cargo nextest run
cargo clippy --workspace --all-targets -- -D warnings
cargo fmt --all -- --check
cargo llvm-cov --workspace --summary-only   # cobertura
```

## Ejecutar el servidor

```bash
export SECRET_KEY="$(openssl rand -hex 32)"
export DATABASE_PATH=/ruta/a/database.sqlite   # copia, nunca producción en pruebas
cargo run -p loan-web
# escucha en 127.0.0.1:8080 (configurable con BIND_ADDRESS)
```

Variables principales: `APP_ENV` (`production` exige cookies Secure),
`SESSION_COOKIE_SECURE`, `SESSION_IDLE_MINUTES`, `SESSION_ABSOLUTE_HOURS`,
`SESSION_REMEMBER_DAYS`, `LOGIN_MAX_ATTEMPTS`, `MAX_FAILED_ATTEMPTS`,
`LOCKOUT_MINUTES`, `BCRYPT_COST`, `STATIC_DIR`.

## Operación (CLI)

```bash
cargo run -p loan-cli -- db check
cargo run -p loan-cli -- backup create
cargo run -p loan-cli -- backup verify secure_backup_YYYYmmdd_HHMMSS.db.enc
cargo run -p loan-cli -- backup restore <archivo> --force
cargo run -p loan-cli -- maintenance --optimize
cargo run -p loan-cli -- dropbox verify
```

## Bootstrap del primer usuario

El servidor no crea administradores por defecto (a diferencia del sistema
original). Para una base de datos nueva:

```bash
cargo run -p loan-cli -- db migrate
# crea el usuario inicial desde una herramienta de administración (pendiente
# de comando dedicado: ver rust/BLOCKERS.md)
```

## Documentación

- `HANDOFF.md` — estado actual y próxima tarea.
- `MAP.md` — estructura del sistema.
- `DECISIONS.md` — ADRs.
- `MIGRATION_PLAN.md` — fases y estados.
- `SECURITY_AUDIT.md`, `THREAT_MODEL.md` — seguridad.
- `DESIGN_AUDIT.md`, `ACCESSIBILITY.md` — frontend.
- `COMPATIBILITY.md`, `BEHAVIOR_CHANGES.md` — equivalencia y cambios.
- `TEST_MATRIX.md`, `COVERAGE.md` — pruebas.
- `FINAL_REPORT.md` — informe vivo (estado real).
