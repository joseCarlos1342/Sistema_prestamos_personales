# COMPATIBILITY — Compatibilidad de datos y formatos

> Verificado contra una **copia temporal aislada** de `database.sqlite` (nunca
> el original). Los datos reales no se envían a servicios externos.

## Base de datos

| Aspecto | Original (Python) | Rust | Verificación |
|---|---|---|---|
| Motor | SQLite 3 (WAL), foreign keys ON, busy_timeout 30 s | SQLite 3 (bundled), WAL, foreign keys ON, busy_timeout 30 s | `legacy_database_is_compatible` |
| Esquema | Tablas históricas + índices | Migración base idempotente + **10 migraciones aditivas** (`0001_baseline`…`0010_audit_checkpoints`) | `legacy_database_is_compatible` |
| Importes | `REAL` | `REAL` (leído con `Decimal(str(float))` exacto y escrito `REAL`) | `money_roundtrip_is_exact_for_cents` |
| Fechas | `TEXT` ISO, a veces con hora o vacías | Parser tolerante (vacío → `None`) | `parses_dates_with_and_without_time` |
| Tipos de `abonos.tipo` | texto libre | `PaymentKind` con `Other` para valores desconocidos | ídem |
| `prestamos.cuotas` | `INTEGER`/`TEXT` heterogéneo | Conversión tolerante | ídem |
| Migraciones | `schema_meta` + `ALTER` aditivos | `_rust_migrations` con checksum FNV-1a + columnas/tablas nuevas (`passkeys`, `idempotency_keys`, `pending_2fa`, `notificaciones_enviadas`, `audit_chain_state`) | `migrations_apply_once_and_are_idempotent` |
| Datos históricos | 112 préstamos, 259 abonos, 29 clientes | 100 % legibles; paridad exacta `0,00` en los 18/18 préstamos activos (`30323830.10 = 30323830.10`) | `legacy_database_is_compatible` |

## Backups

- Formato histórico: `secure_backup_YYYYmmdd_HHMMSS.db.enc` =
  `Fernet(gzip(SQLite backup))` + `.meta` JSON.
- El CLI Rust produce y restaura el **mismo formato** (compatibilidad en ambos
  sentidos), con ciclo `create → verify → restore` verificado bit a bit en
  volcado SQLite.
- Programación de producción: cada **5 horas** (`loan-maintenance.timer`), con
  subida a Dropbox (`DROPBOX_BACKUP_FOLDER`, por defecto `/backups/rust`,
  separada de `/backups` heredada) y retención de **15 días** local y remota.
- Clave: `BACKUP_KEY` (prioritaria) → `.backup_key` existente → derivación
  PBKDF2-HMAC-SHA256 desde `SECRET_KEY` con la sal histórica.

## Sesiones, contraseñas y 2FA

- **Hashes bcrypt:** verificables tanto en `TEXT` (Rust) como en `BLOB`
  histórico (Python, `CR-02`). El señuelo se ajusta automáticamente al máximo
  entre `BCRYPT_COST` y el coste más alto en `usuarios` (p. ej. `$2b$14$` de la
  BD real) y cada login exitoso rehashea transparentemente al coste configurado
  fuera del lock de SQLite (`PAS-01`).
- **Política de contraseñas:** 12–72 caracteres al crear o cambiar (`ADR-019`,
  `SEC-06`); las contraseñas históricas más cortas siguen funcionando en login.
- **Secretos TOTP:** descifra Fernet heredado, texto plano base32 histórico y
  `v2:` (HKDF-SHA256 + sal por registro). `loan-cli --secret-key ... user reencrypt2fa`
  migra todos los heredados en una única transacción atómica (`SEC-14`).
- **Códigos de respaldo:** hashes bcrypt en JSON, compatibles en lectura y
  distinguidos correctamente de códigos TOTP de 6 dígitos (`TST-11`).
- **Sesiones de Flask:** **no** son compatibles; los usuarios inician sesión de
  nuevo tras el despliegue.
- **Rollback controlado a Python (`RB-01`, `RB-02`, `RB-03`):** ejecutar
  `SECRET_KEY=... loan-cli --database <bd> db python-compat` reconcilia en una
  transacción atómica:
  1. Mora pagada y condonada → columnas de interés que Python interpreta.
  2. `usuarios.password_hash` `TEXT → BLOB` para `bcrypt.checkpw` en Python.
  3. Secretos 2FA `v2:` → Fernet heredado con `SECRET_KEY` (aborta atómicamente
     si hay secretos `v2:` y falta `SECRET_KEY` o es incorrecta).
  Verificado de extremo a extremo contra `.venv/bin/python` (`bcrypt.checkpw` y
  `TwoFactorService`). Ver `DEPLOYMENT.md`.
