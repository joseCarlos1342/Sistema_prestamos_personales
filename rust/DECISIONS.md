# DECISIONS — Registro de decisiones (ADR ligero)

> Formato: decisión, contexto, alternativas, consecuencia. Fechas ISO.
> Las decisiones marcadas **[revisable]** pueden cambiar con nueva evidencia.

## ADR-001 · Monolito modular en Cargo workspace (2026-12-08)

- **Contexto:** sistema financiero de un solo despliegue, equipo pequeño.
- **Decisión:** workspace con 6 crates: `loan-domain` (puro), `loan-storage`
  (SQLite), `loan-app` (casos de uso), `loan-web` (axum), `loan-backup`
  (respaldos cifrados), `loan-cli` (mantenimiento). Sin microservicios, sin
  Redis, sin brokers.
- **Consecuencia:** compilación y despliegue simples; el dominio se testea sin
  I/O; las capas dependen solo hacia dentro (`web → app → storage/domain`).

## ADR-002 · Dinero exacto con `rust_decimal` + `Money` redondeado a centavos

- **Contexto:** el original usa `Decimal` de Python con `ROUND_HALF_UP` a 0.01.
- **Decisión:** newtype `Money(Decimal)` que siempre cuantiza a 2 decimales con
  `MidpointAwayFromZero`; los intermedios de interés usan `Decimal` sin
  cuantizar y se redondean solo al final, igual que el original.
- **Consecuencia:** se evita el punto flotante binario; la equivalencia se
  verifica con 900 casos dorados contra el Python original.

## ADR-003 · Compatibilidad de datos: se conserva SQLite y el esquema histórico

- **Contexto:** BD existente con datos reales y columnas `REAL` para importes.
- **Decisión:** SQLite (rusqlite, WAL, busy_timeout 30 s, foreign keys ON) y
  migraciones aditivas idempotentes registradas en `_rust_migrations` con
  checksum FNV-1a. Los importes `REAL` se leen replicando `Decimal(str(float))`
  de Python y se escriben como `REAL` para seguir siendo compatibles.
- **Alternativas descartadas:** cambiar a TEXT/entero de centavos (rompería la
  compatibilidad con la app histórica durante la transición).
- **Consecuencia:** cero pérdida de datos; una migración futura a centavos
  enteros puede hacerse versionada y con pruebas de ida y vuelta.

## ADR-004 · Verificación diferencial contra la implementación original

- **Contexto:** el plan exige migrar comportamiento válido, no bugs.
- **Decisión:** `rust/scripts/gen_golden.py` ejecuta el `FinancialService`
  original con semilla fija y genera fixtures JSON; la suite Rust los replica y
  exige igualdad exacta. Los bugs encontrados se registran y corrigen con test
  de regresión propio.
- **Consecuencia:** cada regla financiera migrada tiene evidencia reproducible.

## ADR-005 · Contratos de dominio explícitos y sin I/O

- **Decisión:** el motor financiero recibe entidades y listas de abonos ya
  cargadas; nunca consulta la BD. La persistencia vive en repositorios con
  `&Connection` y transacciones explícitas (`unchecked_transaction`).
- **Consecuencia:** pruebas puras rápidas; la capa web decide qué transacción
  agrupa cada operación.

## ADR-006 · Seguridad fail-closed en el nuevo runtime

- **Contexto:** auditoría SEC-01 a SEC-30 (ver `SECURITY_AUDIT.md`).
- **Decisión:** el nuevo servidor exigirá `SECRET_KEY` por entorno, no tendrá
  credenciales por defecto, usará bcrypt para contraseñas, sesiones
  server-side revocables con token aleatorio hasheado en BD y cookies
  `HttpOnly`/`SameSite=Lax`/`Secure` en producción.
- **Consecuencia:** se corrigen los hallazgos críticos por diseño, no portando
  los defaults inseguros.

## ADR-007 · Autorización por recurso y rol verificado en servidor

- **Decisión:** el rol y los permisos se consultan en la BD en cada request
  (nunca se confían de la sesión), y toda operación sobre un préstamo/cliente
  valida propiedad/rol. Se elimina el supuesto de "todo usuario es admin".

## ADR-008 · Frontend: SSR con MiniJinja + progressive enhancement

- **Contexto:** el original es Flask + Jinja2 + JS propio + GSAP; el plan pide
  rediseño profesional Mobile First.
- **Decisión:** mantener SSR (MiniJinja) con CSS propio basado en tokens y JS
  moderno sin framework pesado; se evaluará TypeScript estricto solo para
  módulos interactivos. Sin React/Vue por defecto.
- **Consecuencia:** menor complejidad y bundle; la accesibilidad y el
  responsive se trabajan en CSS/HTML semántico.

## ADR-009: Attest 6 families: export, command, flag, route, env, error-path
Status: accepted (2026-12-09)
Context: the ledger cannot prove these families complete (`export`: partial, 986 listed, 3 not listed; `command`: unknown, 0 listed, 18 not listed; `flag`: partial, 15 listed, 18 not listed; `route`: partial, 116 listed, 36 not listed; `env`: partial, 21 listed, 19 not listed; `error-path`: partial, 141 listed, 3 not listed)
Decision: attested by a person, because Inventory gaps come from the Python detector on the reference app (unknown Flask extensions, JS files it does not read, direct sys.argv). The original stays as reference in main and is not part of the Rust runtime; the Rust port in rust/ is validated by the Rust suite (453 tests at 2026-12-11) plus 1,100 golden differential cases.
Consequences: `app lift` accepts the families as they are listed today; the attestation stops holding as soon as the ledger of any of them changes, and a new one is then needed

## ADR-010: Waive 986 obligations
Status: accepted (2026-12-09)
Context: no recorded case exercises 986 obligations: `export:app.py#app`, `export:app/__init__.py#create_app`, `export:app/__init__.py#get_config`, `export:app/__init__.py#init_auth`, `export:app/__init__.py#logger`, `export:app/__init__.py#register_blueprints`, `export:app/__init__.py#register_context_processors`, `export:app/__init__.py#register_error_handlers`, `export:app/__init__.py#register_template_filters`, `export:app/blueprints/__init__.py#register_blueprints` and 976 more, listed in rust/obligations-decisions.toml
Decision: waived, because The original is a Flask server, not a library: these module-level names are internal plumbing with no external consumer. The Rust workspace reimplements the product surface across loan-domain, loan-storage, loan-app, loan-web and loan-cli, and equivalence is verified by 1,100 golden differential cases against the Python engine plus per-crate integration tests (rust/TEST_MATRIX.md). Recording per-export cases would pin Python internals, not an external contract.
Consequences: `app lift` no longer stops on them, and nothing proves the lifted program reproduces them; delete the entry from the decisions file to make them block again

## ADR-011: Waive 15 obligations
Status: accepted (2026-12-09)
Context: no recorded case exercises 15 obligations: `flag:scripts/audit_loan_data.py#--strict`, `flag:scripts/audit_loan_data.py#[database]`, `flag:scripts/benchmark_performance.py#--sizes`, `flag:scripts/benchmark_routes.py#--json`, `flag:scripts/benchmark_routes.py#--runs`, `flag:scripts/reset_2fa.py#--db`, `flag:scripts/reset_2fa.py#--username`, `flag:scripts/seed_performance.py#--admin-username`, `flag:scripts/seed_performance.py#--database`, `flag:scripts/seed_performance.py#--profile` and 5 more, listed in rust/obligations-decisions.toml
Decision: waived, because These flags belong to the legacy developer and maintenance scripts (start_dev, seed_performance, benchmark_routes, reset_2fa). Their operational replacements live in loan-cli (clap) with unit tests, and the supported deployment surface is documented in rust/DEPLOYMENT.md; the Python scripts stay only as reference.
Consequences: `app lift` no longer stops on them, and nothing proves the lifted program reproduces them; delete the entry from the decisions file to make them block again

## ADR-012: Waive 116 obligations
Status: accepted (2026-12-09)
Context: no recorded case exercises 116 obligations: `route:app/blueprints/admin.py#GET /`, `route:app/blueprints/admin.py#GET /info_sistema`, `route:app/blueprints/admin.py#GET /security/audit`, `route:app/blueprints/admin.py#GET /security/audit/export`, `route:app/blueprints/admin.py#GET /security/audit/search`, `route:app/blueprints/admin.py#GET /security/backup`, `route:app/blueprints/admin.py#GET /security/logs`, `route:app/blueprints/admin.py#GET /security/sessions`, `route:app/blueprints/admin.py#GET /usuarios`, `route:app/blueprints/admin.py#POST /logout_all_sessions` and 106 more, listed in rust/obligations-decisions.toml
Decision: waived, because The 116 Flask routes belong to the Python app kept as reference in main. The Rust server (loan-web) reimplements the operational surface and is covered by HTTP integration tests over the real router. This repository has no generated front door, so Flask responses cannot be replayed against the Rust port automatically; intentional differences are tracked in rust/BUG_REGISTER.md (AL-02) and rust/BEHAVIOR_CHANGES.md.
Consequences: `app lift` no longer stops on them, and nothing proves the lifted program reproduces them; delete the entry from the decisions file to make them block again

## ADR-013: Waive 21 obligations
Status: accepted (2026-12-09)
Context: no recorded case exercises 21 obligations: `env:AUDIT_DIRECTORY`, `env:BACKUP_DIR`, `env:DATABASE_PATH`, `env:DEBUG`, `env:DROPBOX_APP_KEY`, `env:DROPBOX_APP_SECRET`, `env:DROPBOX_REFRESH_TOKEN`, `env:FLASK_ENV`, `env:HOST`, `env:INITIAL_SETUP_TOKEN` and 11 more, listed in rust/obligations-decisions.toml
Decision: waived, because Environment variables of the legacy Flask runtime and scripts. The Rust runtime has its own documented, fail-closed configuration (LOAN_* variables, see loan.env.example and web/src/config.rs) covered by config tests; legacy variables (FLASK_*, SECRET_KEY, DROPBOX_*) belong to the Python deployment kept as reference.
Consequences: `app lift` no longer stops on them, and nothing proves the lifted program reproduces them; delete the entry from the decisions file to make them block again

## ADR-014: Waive 141 obligations
Status: accepted (2026-12-09)
Context: no recorded case exercises 141 obligations: `error:app/__init__.py#create_app:raise RuntimeError( "Configuración de producción insegura: "`, `error:app/__init__.py#create_app:raise RuntimeError( "No se pudo validar o migrar el esquema `, `error:app/blueprints/loans.py#_calcular_simulacion:raise ValueError("El monto y las cuotas deben ser mayores a `, `error:app/blueprints/loans.py#_calcular_simulacion:raise ValueError("El número de cuotas debe estar entre 1 y 3`, `error:app/blueprints/loans.py#_calcular_simulacion:raise ValueError("El número de cuotas debe ser entero")`, `error:app/blueprints/loans.py#_calcular_simulacion:raise ValueError("El número de cuotas debe ser entero") from`, `error:app/blueprints/loans.py#_calcular_simulacion:raise ValueError("La frecuencia debe ser mensual o quincenal`, `error:app/blueprints/loans.py#_calcular_simulacion:raise ValueError("La tasa de interés debe estar entre 0% y 1`, `error:app/blueprints/loans.py#_normalizar_numero_simulacion:raise ValueError("El valor debe ser finito")`, `error:app/blueprints/loans.py#_normalizar_numero_simulacion:raise ValueError("El valor debe ser numérico") from exc` and 131 more, listed in rust/obligations-decisions.toml
Decision: waived, because Deliberate Python raises. Rust models them as typed errors (thiserror domain, app and web errors) with explicit handlers; corrected bugs carry regression tests (rust/BUG_REGISTER.md) and intentional behaviour changes are documented in rust/BEHAVIOR_CHANGES.md.
Consequences: `app lift` no longer stops on them, and nothing proves the lifted program reproduces them; delete the entry from the decisions file to make them block again

## ADR-016 · Política de mora: un solo interés, sin columnas exclusivas de Rust (2026-12-12)

- **Contexto:** la auditoría de cierre detectó que un abono a mora no acreditaba
  saldo (FIN-01), que la condonación de mora no era representable en Python
  (FIN-02) y que consolidar/refinanciar condonaba la mora de facto (FIN-03).
- **Decisión:** la mora es una clasificación del mismo interés.
  1. La mora pagada se acredita como interés (el motor suma
     `monto_interes + monto_interes_mora` al leer el abono).
  2. No se condona mora por separado: se condona el interés completo en
     `interes_corriente_condonado`, que Python también entiende. La columna
     `interes_mora_condonado` solo se conserva para datos históricos y reset.
  3. Al consolidar/refinanciar con intereses, la mora se capitaliza junto al
     interés, igual que el `interes_corriente` de Python.
- **Consecuencia:** el saldo total coincide con Python en los tres flujos; para
  un rollback, `loan-cli db python-compat` reubica la mora en las columnas que
  Python interpreta. El límite de 72 bytes y mínimo 12 de contraseña se decide
  aparte (SEC-06).

## ADR-017 · Cadena HMAC de la auditoría (2026-12-12)

- **Contexto:** SEC-07/SEC-23: las tablas `logs` y `security_logs` podían
  alterarse sin dejar rastro.
- **Decisión:** migración 0009 añade `prev_hmac` y `hmac`. Cada inserción firma
  (HMAC-SHA256) el contenido canónico con la clave derivada de `SECRET_KEY`
  mediante la función SQL `AUDIT_HMAC`, encadenando el HMAC anterior. La
  verificación (`loan-cli db audit-verify`) recalcula la cadena y señala la
  primera fila rota.
- **Alternativas descartadas:** guardar la clave en la BD (anularía la
  garantía) o un hash sin clave (no protege ante un atacante con acceso a la BD).
- **Consecuencia:** una edición o borrado del contenido se detecta mientras el
  atacante no tenga también `SECRET_KEY`. Un truncado por retención se tolera:
  la verificación ancla en el primer registro que queda. Los registros previos
  a la migración (sin HMAC) no se verifican, no se declaran válidos.

## ADR-018 · Retirada masiva del rol de administrador tras migrar (2026-12-12)

- **Contexto:** la migración 0005 marca `is_admin = 1` a todas las cuentas
  existentes para conservar la capacidad del sistema original (donde cualquier
  sesión administraba). Eso deja como admin cuentas históricas inactivas.
- **Decisión:** se documenta como decisión deliberada y se añade
  `loan-cli user demote-all-admins --keep <usuario>` para aplicar mínimo
  privilegio tras validar quién debe conservarlo; revoca las sesiones de los
  retirados.
- **Consecuencia:** el propietario decide cuándo ejecutarlo; por defecto nada
  cambia y no se puede eliminar el último administrador.

## ADR-019 · Política de contraseñas y cookies endurecidas (2026-12-12)

- **Decisión:** contraseñas de 12 a 72 caracteres (límite real de bcrypt, sin
  truncamiento silencioso); cookie de sesión `__Host-session` cuando hay
  HTTPS (imposible de fijar desde un subdominio); la rotación de sesión al
  cambiar el rol se implementa revocando las sesiones del afectado.
- **Consecuencia:** los usuarios con contraseñas más cortas siguen pudiendo
  entrar (solo se valida al crear o cambiar); el próximo cambio exige 12.
  Los despliegues por HTTP en LAN conservan la cookie `session`.

## ADR-015 · Acceso con huella vía WebAuthn y bloqueo de sesión por inactividad (2026-12-11)

- **Contexto:** el usuario quiere que la app pida la huella al entrar, sin pedirla
  en cada clic; la PWA se sirve por HTTPS con Caddy en el VPS.
- **Decisión:**
  - WebAuthn/passkeys con `webauthn-rs` (huella/Face ID/PIN los valida el
    autenticador del dispositivo; el servidor verifica la firma con la clave
    pública). Es la única forma estándar de "huella" en una app web.
  - La huella **no sustituye al login**: protege el reingreso. `active_sessions.
    unlocked_until` guarda hasta cuándo la sesión está desbloqueada; cada
    petición desbloqueada renueva la ventana (`PASSKEY_LOCK_MINUTES`, 15 por
    defecto). Al vencer, `/bloqueo` pide huella **o contraseña**.
  - Solo se bloquea si el usuario tiene huellas registradas: sin ellas nada
    cambia.
  - Los desafíos WebAuthn viven en memoria (TTL 5 min, un solo uso, ligados al
    usuario; el vínculo a la sesión está pendiente, SEC-08): un reinicio solo
    obliga a reintentar, sin estado
    sensible en disco.
  - Verificación de usuario (UV) obligatoria; contador del autenticador
    comprobado para detectar credenciales clonadas.
- **Alternativas descartadas:** app nativa (fuera del alcance del proyecto
  Flask/PWA); "huella" simulada en JS (insegura y falsa); pedirla en cada
  navegación (mala experiencia y no aporta más seguridad que la ventana).
- **Consecuencia:** requiere `WEBAUTHN_ORIGIN` con el origen HTTPS público; sin
  ella la función queda deshabilitada. La contraseña sigue funcionando siempre,
  así que un autenticador perdido nunca deja fuera al usuario.

## ADR-020 · Cierre formal de `rust-anything` ante operación solo-Rust (2026-12-12)

- **Contexto:** `RS-01`: el gate `rust-anything obligations . --check` quedó en
  rojo porque sus fingerprints de `ADR-009` (`2026-12-09`) indexaban los
  símbolos internos de Flask/Python (`app/**`) y las 1.279 obligaciones
  renunciadas en bloque (`ADR-010`). El árbol Python se va a congelar y retirar
  tras la ventana de estabilización solo-Rust.
- **Decisión:** declarar formalmente **cerrado y retirado** `rust-anything` como
  herramienta auxiliar de inventario de migración. La equivalencia y calidad del
  producto en Rust se verifican de forma reproducible mediante la suite del
  workspace (`cargo test --locked --workspace`, 1.100 + 30 casos dorados
  diferenciales, pruebas HTTP/CLI/JS, `cargo llvm-cov`, `cargo audit`,
  `cargo deny` y la auditoría independiente).
- **Consecuencia:** `rust/obligations-decisions.toml` se conserva como registro
  histórico de la migración hasta el archivo del árbol Python y deja de ser un
  bloqueador operativo.

## ADR-021 · Política de cobertura, ramas nightly y checkpoints HMAC (2026-12-12)

- **Contexto:** `COV-01`, `TST-08` y `SEC-07-RES`: (1) el plan inicial fijaba
  100 % de líneas/funciones/ramas, pero `rustc` stable no soporta cobertura de
  ramas (`BRF:0`) y ~3 % de líneas corresponden a ceremonias WebAuthn que exigen
  autenticador físico/CDP o ramas defensivas de I/O SQLite; (2) la cadena HMAC
  necesitaba detectar truncados en cabeza/cola y filas sin firma post-0009 sin
  romperse en operaciones legítimas (`undo`, purga por retención).
- **Decisión:**
  1. **Cobertura pragmática:** mantener el trinquete bloqueante en CI
     (`--fail-under-lines 95`) y sostener la cobertura medida por encima del
     **96 %** cubriendo todas las ramas alcanzables (`loan-domain` ~100 %,
     `export_pages`, `user_repo`, `notify`, `reports/engine`), más un job
     semanal/manual informativo en CI (`branch-coverage`) con `rustc nightly`
     (`cargo +nightly llvm-cov --branch`). Se aprueba formalmente la excepción
     respecto al 100 % literal para los bloques dependientes de hardware WebAuthn
     y errores irrecuperables de I/O.
  2. **Auditoría HMAC endurecida:** migración `0010_audit_checkpoints` añade
     `audit_chain_state` con ancla firmada (`state_hmac`) actualizada en cada
     inserción y purga legítima por retención; se eliminan los `DELETE`
     destructivos en `RefinancingService::undo` y `UserRepository::delete_user`.
- **Consecuencia:** la cobertura queda con margen holgado sobre el trinquete CI
  y los ataques de truncado o inyección de filas sin firma son detectados por
  `loan-cli db audit-verify`.
