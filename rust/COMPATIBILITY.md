# COMPATIBILITY — Compatibilidad de datos y formatos

> Verificado contra una **copia temporal** de `database.sqlite` (nunca el
> original). Los datos reales no se envían a servicios externos.

## Base de datos

| Aspecto | Original | Rust | Verificación |
|---|---|---|---|
| Motor | SQLite 3 (WAL), foreign keys ON, busy_timeout 30 s | SQLite 3 (bundled), WAL, foreign keys ON, busy_timeout 30 s | `legacy_database_is_compatible` |
| Esquema | Tablas históricas + índices | Migración base idempotente con el mismo esquema (8 migraciones aditivas) | `legacy_database_is_compatible` |
| Importes | `REAL` | `REAL` (se lee con `Decimal(str(float))` exacto y se escribe REAL) | `money_roundtrip_is_exact_for_cents` |
| Fechas | `TEXT` ISO, a veces con hora o vacías | Parser tolerante (vacío → None) | `parses_dates_with_and_without_time` |
| Tipos de `abonos.tipo` | texto libre | `PaymentKind` con `Other` para valores desconocidos | ídem |
| `prestamos.cuotas` | INTEGER/TEXT heterogéneo | Conversión tolerante | ídem |
| Migraciones | `schema_meta` + ALTER aditivos | `_rust_migrations` con checksum FNV-1a + las mismas columnas | `migrations_apply_once_and_are_idempotent` |
| Datos históricos | 112 préstamos, 259 abonos, 29 clientes | Todos legibles | `legacy_database_is_compatible` |

## Backups

- Formato histórico: `secure_backup_YYYYmmdd_HHMMSS.db.enc` =
  `Fernet(gzip(SQLite backup))` + `.meta` JSON.
- El CLI Rust produce y restaura el **mismo formato** (compatibilidad en
  ambos sentidos).
- Clave: `BACKUP_KEY` (prioritaria) → `.backup_key` existente → derivación
  PBKDF2-HMAC-SHA256 desde `SECRET_KEY` con la sal histórica.
- Los respaldos históricos se pueden verificar con `loan-cli backup verify` y
  restaurar con `loan-cli backup restore --force` (con respaldo previo).

## Sesiones y contraseñas

- Hashes bcrypt existentes: verificables (`verify_password`), tanto TEXT como BLOB histórico; todas las rutas que leen `password_hash` usan la conversión tolerante.
- Política nueva de contraseñas: 12–72 caracteres al crear o cambiar; las contraseñas existentes más cortas siguen sirviendo para iniciar sesión.
- Secrets TOTP históricos: descifrables (Fernet heredado) y re-cifrables a v2 con `loan-cli --secret-key <clave> user reencrypt2fa`.
- Códigos de respaldo históricos: hashes bcrypt en JSON, verificables.
- Sesiones de Flask: **no** son compatibles (formato propio); los usuarios
  deberán iniciar sesión de nuevo tras el despliegue. Documentado.
- Rollback: ejecutar `loan-cli db python-compat` antes de volver a Python
  (mora pagada y condonada pasan a columnas que Python entiende). Las tablas
  nuevas (passkeys, idempotencia, notificaciones, `_rust_migrations`) las
  ignora Python. Ver `DEPLOYMENT.md`.
