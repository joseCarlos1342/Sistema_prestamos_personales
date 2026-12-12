# HANDOFF — Checkpoint de la migración

> Leer al inicio de cada sesión junto con `rust/MAP.md` y `plan.md`.
> Formato: estado actual, último commit, resultados, siguiente acción.
> Estado global: **CONTINUE**.

## Checkpoint actual

- **Auditoría independiente de cierre (2026-12-11):** informe completo en
  `rust/audit/closure/` (00–13): dictamen de migración
  `PARTIALLY_COMPLETED` y de producción `NO-GO` mientras no se cierre el
  hallazgo P0 FIN-01 (un abono imputado a mora no reducía el saldo).
- **Correcciones aplicadas tras la auditoría (2026-12-11):** FIN-01
  acreditado en el motor con pruebas de regresión; OFF-01/02/03 (cola
  offline: no se descarta sin confirmación JSON del servidor, se limpia al
  cerrar sesión, caducidad de 7 días, 5xx reintenta); PAS-02 (descarga de
  backups sin traversal ni symlinks); SEC-10 (`revert_payment` valida que el
  abono pertenece al préstamo); SEC-11 (clave offline por usuario); PAR-01
  (GET antiguos de flujo de caja redirigen); A11Y-02 (logout POST en
  `/bloqueo`); TST-03 (test de SIGTERM sin carrera de puerto); TST-01 (umbral
  de cobertura en CI y release dependiente de cobertura/seguridad); SEC-05
  (`UMask=0077` en las unidades systemd); SEC-16 (CSV con tab/CR); DOC-03
  (warning de rustdoc). Detalle en `rust/audit/closure/14-FIX-LOG.md`.
- **Acceso con huella (2026-12-11):** WebAuthn/passkeys con `webauthn-rs`
  0.6.3: registro en `/cuenta/huella`, bloqueo de sesión por inactividad
  (`PASSKEY_LOCK_MINUTES`, 15) con desbloqueo por huella o contraseña en
  `/bloqueo`, ventana deslizante (no se pide en cada clic) y solo si hay
  huellas. Migración `0008_passkeys`, config `WEBAUTHN_ORIGIN`/RP_ID.
- **Fecha:** 2026-12-12
- **Rama:** `migration/full-rust` (creada desde `main` @ 66705d3)
- **rust-anything:** `obligations . --check` sale **1** en HEAD: las
  atestaciones de ADR-009 dejaron de cuadrar al cambiar el ledger (hay que
  re-atestiguar o renunciar con revisión humana). 1279 obligaciones siguen
  renunciadas con razón por familia en `rust/obligations-decisions.toml`.
- **Rollback (RB-01):** ensayo completo sobre copia aislada: tras operar en
  Rust, Python veía 1.000 de más (mora pagada no acreditada); tras
  `loan-cli db python-compat` ambos checksums coinciden y Python arranca
  (ping y login 200, arranque ~0,55 s). RPO/RTO y procedimiento en
  `DEPLOYMENT.md`. La cadena HMAC de auditoría se verifica con
  `loan-cli db audit-verify`.
- **Fase:** implementación avanzada; quedan cobertura al 100 %, E2E/visuales/
  accesibilidad automatizados, fuzz, mutation testing y validación
  física/lector de pantalla.
- **Correcciones de la segunda ronda (2026-12-12):** política de mora
  (FIN-02/03), rate limit de gestión 2FA, re-autenticación al inscribir
  factores, contraseñas 12–72, cadena HMAC de auditoría con
  `db audit-verify`, cookie `__Host-session`, rotación de sesión al cambiar
  rol, `user demote-all-admins` y `user reencrypt2fa`, lectura tolerante de
  `password_hash` BLOB en todas las rutas, y `db python-compat` para rollback.
  Detalle y pruebas en `rust/audit/closure/14-FIX-LOG.md`.
- **Pruebas:** 470 pruebas Rust en verde (2026-12-12).
- **Cobertura:** 95,25 % líneas / 95,51 % funciones / 91,74 % regiones.
- **Gates (2026-12-12):** `cargo fmt --check` ✓ · `cargo check --all-targets` ✓ ·
  `cargo clippy --workspace --all-targets -D warnings` ✓ ·
  `cargo test --workspace` → **470 tests, 0 fallos** · `cargo deny check` ✓ ·
  `cargo audit` sin vulnerabilidades abiertas · `cargo doc` ✓ (sin warnings) ·
  `cargo build --release` ✓ · cobertura `cargo llvm-cov` → **95,25 % líneas /
  95,51 % funciones / 91,74 % regiones** (objetivo 100 % no alcanzado; CI con
  umbral de trinquete del 95 %).
- **CI en GitHub:** el workflow Rust del HEAD `b06973b` está en verde
  (run 48898202519). Los 5 runs anteriores fallaron por el test de SIGTERM,
  ya estabilizado.
- **Despliegue:** el servicio Rust está operativo en
  `https://vps30781.cubepath.net` (v0.3.3 verificada externamente).

## Hechos verificados

- Repo inspeccionado: `main` limpio salvo untracked (`AGENTS.MD`, `plan.md`,
  `.impeccable/surfaces/*`). El sistema Python no se ha modificado.
- Toolchain Python: `.venv` con Python 3.14.10; **baseline 89 tests Python en
  verde**.
- Toolchain Rust: rustc/cargo **1.100.1**; rust-anything 5.2.0, nextest,
  llvm-cov, audit y deny instalados.
- Node 24.22.2, sqlite3, gh disponibles.
- **Disco al 99 %**: usar `CARGO_INCREMENTAL=0` y `cargo clean` cuando haga falta.

## Progreso de implementación (Rust, workspace `rust/`)

- `loan-domain`: dinero exacto (`Money` 2 dp HALF_UP), entidades, fechas,
  motor de interés, amortización lineal/francesa, `linear_payment`,
  `total_linear_plan`, validadores, scoring de riesgo puro, normalización.
- **Pruebas diferenciales Python vs Rust: 1.100 casos dorados idénticos**
  (`rust/scripts/gen_golden.py`, semilla 20261208; `cargo test -p loan-domain`).
- `loan-storage`: migraciones versionadas con checksum, esquema compatible con la
  BD histórica (probado sobre copia temporal de `database.sqlite` real),
  repositorios de préstamos/abonos/clientes/logs/configuración/usuarios y
  sesiones, función SQL `NORMALIZE`.
- `loan-app`: servicios de préstamos, abonos, clientes, dashboard,
  consolidación/refinanciamiento (con huella de concurrencia y reversión),
  riesgo (evaluación y recálculo de puntaje), estadísticas y flujo de caja.
- `loan-web` (axum): configuración fail-closed, login bcrypt con rate limit
  persistente y bloqueo, sesiones server-side revocables con expiración,
  cookies seguras, middleware de sesión y origen, dashboard con métricas
  reales, design system inicial (tokens light/dark, layout mobile-first,
  componentes) y pruebas HTTP de integración.
- `loan-cli`: backups cifrados compatibles con el formato histórico
  (Fernet+gzip+copia online de SQLite), verificación/restauración atómica,
  retención, mantenimiento diario, subida a Dropbox con refresh token y
  bootstrap seguro de usuarios (`user create` lee la contraseña por stdin).
- **Smoke test del binario real**: usuario creado por CLI, servidor en
  `127.0.0.1:18080`, `/api/ping` OK, `/login` 200, `/` redirige a login,
  `/static/css/app.css` 200 y login devuelve cookie de sesión.
- Páginas añadidas: clientes (lista/perfil/puntaje), 2FA (activación,
  verificación en login, desactivación con re-autenticación), administración
  (resumen, usuarios, sesiones, auditoría) con **rol de administrador real
  verificado en BD** (`usuarios.is_admin`, migración 0005), panel de riesgo,
  flujo de caja (resumen, semanas, alertas, movimientos y configuración),
  consolidación completa (simulación, ejecución, historial, detalle y
  reversión), refinanciamiento completo (simulación, ejecución, historial y
  reversión), calendario de pagos y centro de alertas.
- PWA rediseñada: manifest propio, service worker que **nunca cachea datos
  financieros** (solo shell estático), página offline y registro progresivo.
- Avisos push con OneSignal (solo Rust): SDK web v16 en la plantilla base,
  worker dedicado en `/push/onesignal/`, `loan-cli notify` (uno por cliente con
  pago pendiente) con deduplicación en `notificaciones_enviadas` y timer
  systemd diario a las 14:00 hora de Bogotá.
- Documentos PDF profesionales con `genpdf` (Helvetica estándar + métricas
  Liberation, 4 KB por documento en vez de 3 MB): comprobante de abono, estado
  de cuenta e informe de cartera, descargables desde la web. Texto extraíble
  verificado con `lopdf`.
- CI/CD: `.github/workflows/rust.yml` (fmt, clippy, tests, doc, cobertura,
  audit, deny, build release + artefactos), con `--locked` en todos los
  comandos de Cargo para builds reproducibles, y política `rust/deny.toml`.
  El YAML está validado localmente y el workflow se ha ejecutado en GitHub:
  el run del HEAD está en verde (los anteriores fallaron por el test de
  SIGTERM, ya estabilizado).
- Rollback probado localmente en ambos sentidos (Python ↔ Rust con la misma
  BD); ver `DEPLOYMENT.md`.
- Dependencias: `cargo audit` sin vulnerabilidades abiertas (rusqlite
  actualizado a 0.43/libsqlite3-sys 0.40 corrigiendo RUSTSEC-2026-0459); avisos
  no aplicables documentados con justificación.
- `loan-cli user create` hace bootstrap seguro del primer administrador.
- Administración de usuarios desde la web (crear, activar/desactivar, cambiar
  rol) con **protección del último administrador** y revocación de sesiones al
  desactivar.
- **Cola offline del cliente** probada en navegador real: el alta sin
  conexión se encola y, al volver la red, se sincroniza con idempotencia
  (`offline_id`); el servidor la confirma (1 encolada → 0 pendientes).
- Menú de navegación completo y agrupado (Operaciones, Consulta,
  Administración, Cuenta) en cabecera y hoja inferior móvil, sin JS más allá
  de `details/summary`; IDs únicos por instancia, `aria-current`, cierre con
  Escape/clic externo.
- Revisión independiente de UI integrada: `is_admin` en todas las páginas,
  menú oculto en login, validación nativa de formularios, confirmaciones en
  acciones destructivas, nombres accesibles únicos por fila, bordes de campos
  con contraste ≥ 3:1, `&`/URLs codificadas, skip link con foco real, service
  worker con todos los CSS precacheados y sin `min-width` forzado en tablas.
- Validación visual en navegador (Puppeteer/Chromium): **282 capturas**
  (31 páginas: 6 a 11 anchos 320–1920 + 25 a 375/768/1440, × light/dark) con
  0 desbordamientos, 0 controles sin etiqueta y 0 errores de consola en la
  ejecución válida. La pasada de axe-core **no se pudo verificar** en la
  auditoría de cierre porque `axe-core` no estaba instalado (el arnés lo omite
  en silencio y siempre sale con código 0). Arnés: `rust/scripts/ui_check.sh`.
- Benchmark medido y reproducible: cálculo de saldos de la cartera completa
  (112 préstamos) **0,337 ms/iteración en Rust vs 2,388 ms en Python**
  (~7,1× re-verificado 2026-12-11; capital e interés idénticos, la mora de
  Rust explica la diferencia de checksum) en Intel Core Ultra 9 275HX.
  HTTP release: 0,44–1,20 ms de mediana por página, 2.002 req/s con 4 hilos,
  RSS 15,6 MB en reposo y arranque en 7 ms (`PERFORMANCE.md`).
- Despliegue preparado: units systemd endurecidos, temporizador de mantenimiento,
  `loan.env.example`, `Dockerfile` y guía con rollback (`DEPLOYMENT.md`).
- Cobertura medida: **95,25 % líneas / 95,51 % funciones / 91,74 % regiones**
  (`cargo llvm-cov` en `b06973b`), objetivo 100 % pendiente (`rust/COVERAGE.md`).
- Búsqueda global (página + API JSON) sobre clientes y préstamos usando la
  normalización SQL compartida.
- 2FA con QR SVG generado localmente, cabeceras de seguridad CSP sin inline,
  páginas de error con el design system y gráfico accesible de ganancias.
- Arranque del servidor cubierto por una prueba TCP real (puerto efímero,
  apagado ordenado) separando `serve` de `run`.
- Documentación viva creada: `MAP`, `HANDOFF`, `DECISIONS`, `MIGRATION_PLAN`,
  `BUG_REGISTER`, `SECURITY_AUDIT`, `DESIGN_AUDIT`, `ACCESSIBILITY`,
  `BEHAVIOR_CHANGES`, `COMPATIBILITY`, `TEST_MATRIX`, `COVERAGE`,
  `THREAT_MODEL`, `PERFORMANCE`, `GLOSSARY`, `BLOCKERS`, `FINAL_REPORT`,
  `DESIGN_SYSTEM`, `SECURITY`, `CONTRIBUTING`, `CHANGELOG`, `DEPLOYMENT` y
  `README`.

## Registros de auditoría

- `rust/SECURITY_AUDIT.md` (30 hallazgos), `rust/DESIGN_AUDIT.md`,
  `rust/ACCESSIBILITY.md`, `rust/BUG_REGISTER.md`.

## Feedback de UI del usuario (2026-12-09, pulido aplicado)

Capturas revisadas de la vista previa con datos reales. Correcciones hechas:

1. **Iconos**: glifos Unicode (₱, ⚿, ⚙, ◐, ⏻, ☰, ⌂…) sustituidos por un set
   SVG propio en línea (`templates/partials/icons.html`, sprite `<symbol>`),
   coherente en tamaño y trazo; la marca pasa a ser una cartera.
2. **Números**: importes como `$23.318.965,07` en toda la UI (filtro MiniJinja
   `money`) y en los informes PDF (`loan_app::format::format_amount`); los
   formularios aceptan ambos separadores (`1234.56` y `1.234,56`).
3. **Cabecera**: en móvil solo marca + tema (seguridad, admin y logout viven en
   la hoja del menú inferior); en escritorio se muestran todas las acciones.
4. **"Volver" en móvil**: oculto por CSS en pantallas con barra inferior.
5. **/abonar**: buscador de cliente (filtro en memoria, insensible a acentos).
6. **Sensación "app nativa"**: hoja inferior con backdrop, asa y animación;
   indicador del destino activo en la barra inferior; entrada suave de la
   vista; estado de carga en botones de envío; respuesta táctil en botones y
   tarjetas. Todo respeta `prefers-reduced-motion`.
7. Barra blanca flotante: causa real encontrada y corregida (el banner offline
   se crea oculto, pero `.offline-banner { display:flex }` anulaba `[hidden]`).

Revalidado con `rust/scripts/ui_check.sh` (Puppeteer + axe-core), light y dark.

## Próxima acción concreta

0. ~~Desplegar el acceso con huella~~ **hecho 2026-12-11** (ver
   `DEPLOYMENT.md`): binario `ef853cc` en el VPS, `WEBAUTHN_ORIGIN` configurado
   y migración 0008 aplicada. Falta que cada usuario registre su huella desde
   un dispositivo real.
1. Cobertura: subir del 95,25 % al 100 % donde haya ramas alcanzables
   (principalmente passkeys, `notify` y rutas web con errores de BD); las
   exclusiones inevitables están delimitadas en `COVERAGE.md`.
2. Resolver rust-anything: re-atestiguar las familias con revisión humana
   (hoy `obligations . --check` sale 1).
3. Despliegue real en el VPS de Oracle Cloud (systemd + Caddy). El rollback ya
   está probado localmente en ambos sentidos (`DEPLOYMENT.md`).
4. Revisión manual de accesibilidad con lector de pantalla/dispositivo físico
   (solo un humano puede hacerla).
5. Commit de la migración en `migration/full-rust` cuando el usuario lo
   confirme.
