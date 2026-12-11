# HANDOFF — Checkpoint de la migración

> Leer al inicio de cada sesión junto con `rust/MAP.md` y `plan.md`.
> Formato: estado actual, último commit, resultados, siguiente acción.
> Estado global: **CONTINUE**.

## Checkpoint actual

- **Acceso con huella (2026-12-11):** WebAuthn/passkeys con `webauthn-rs`
  0.6.3: registro en `/cuenta/huella`, bloqueo de sesión por inactividad
  (`PASSKEY_LOCK_MINUTES`, 15) con desbloqueo por huella o contraseña en
  `/bloqueo`, ventana deslizante (no se pide en cada clic) y solo si hay
  huellas. Migración `0008_passkeys`, config `WEBAUTHN_ORIGIN`/RP_ID.
  Verificado con `cargo test --workspace` (450 en verde), clippy, deny, audit
  y la ceremonia real en Chromium (`rust/scripts/webauthn_check.sh`).
- **Fecha:** 2026-12-11 (re-auditoría de la migración)
- **Rama:** `migration/full-rust` (creada desde `main` @ 66705d3)
- **rust-anything:** `obligations . --check` → **exit 0** ("nothing blocks
  `app lift`"). Las 6 familias se atestiguaron (ADR-009) y 1279 obligaciones
  se renunciaron con razón por familia (ADR-010…014) en
  `rust/obligations-decisions.toml`. No se manipuló ningún resultado.
- **Rollback probado** sobre una copia de la BD: el Python original arranca
  (`/api/ping` 200, `/`→login) y el binario Rust arranca sobre el mismo
  archivo (`/api/ping` 200, `/`→login). Detalle en `DEPLOYMENT.md`.
- **Bugs corregidos:** REV-M15 (consolidación con `include_interest=false`
  creaba el préstamo nuevo con capital+interés pero asentaba interés 0) y
  REV-M16 (`/admin/auditoria?accion=…` devolvía 500 por un filtro de plantilla
  no registrado). Ambos con prueba de regresión.
- **Pruebas añadidas en esta sesión:** domain, storage (esquemas corruptos,
  locks, búsqueda), app (consolidación, riesgo, estadísticas, flujo, PDF,
  pagos), backup, CLI (Dropbox local, usuarios, backups) y web (92 HTTP).
- **Mora (ARCH-15):** implementada y probada (capital vencido, tasa del
  préstamo, imputación prioritaria, condonación, cancelación al consolidar).
- **Fase:** 4–9 completadas en lo esencial; queda pulido de la revisión,
  cobertura al 100 % y ejecución real del CI.
- **Gates:** `cargo fmt --check` ✓ · `cargo clippy --workspace --all-targets
  -D warnings` ✓ · `cargo test --workspace` → **434 tests, 0 fallos** ·
  `cargo deny check` ✓ · `cargo audit` sin vulnerabilidades abiertas ·
  `cargo doc` ✓ · `cargo build --release` ✓ · cobertura `cargo llvm-cov` →
  **94,11 % líneas / 98,21 % funciones / 98,67 % regiones** (objetivo 100 %
  no alcanzado; exclusiones documentadas en `COVERAGE.md`).
- **Re-auditoría 2026-12-11:** gates re-ejecutados y cobertura re-medida. Los
  hallazgos externos CR-01, AL-01, AL-03 y ME-02 se verificaron en código y,
  CR-01/AL-03, sobre copia de la BD real. Se añadieron 6 pruebas de propiedades
  (`proptest`) al dominio y una prueba de abonos concurrentes; un `unused_mut`
  en un test de `loan-web` rompía el gate de clippy y se corrigió.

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
  El YAML está validado localmente; el workflow aún no se ha ejecutado en
  GitHub (requiere push de la rama).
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
- Validación visual real en navegador (Puppeteer/Chromium): **210 capturas**
  (19 páginas × 11 anchos 320–1920 × light/dark) con 0 desbordamientos, 0
  controles sin etiqueta, 0 errores de consola y **0 violaciones axe-core**
  (WCAG A/AA, 114 análisis). Arnés reproducible: `rust/scripts/ui_check.sh`
  (necesita `NODE_PATH` con puppeteer y axe-core).
- Benchmark medido y reproducible: cálculo de saldos de la cartera completa
  (112 préstamos) **0,337 ms/iteración en Rust vs 2,388 ms en Python**
  (~7,1× re-verificado 2026-12-11; capital e interés idénticos, la mora de
  Rust explica la diferencia de checksum) en Intel Core Ultra 9 275HX.
  HTTP release: 0,44–1,20 ms de mediana por página, 2.002 req/s con 4 hilos,
  RSS 15,6 MB en reposo y arranque en 7 ms (`PERFORMANCE.md`).
- Despliegue preparado: units systemd endurecidos, temporizador de mantenimiento,
  `loan.env.example`, `Dockerfile` y guía con rollback (`DEPLOYMENT.md`).
- Cobertura medida: **94,11 % líneas / 98,21 % funciones / 98,67 % regiones**
  (`cargo llvm-cov`), objetivo 100 % pendiente (`rust/COVERAGE.md`).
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
1. Cobertura: seguir subiendo el 93,74 % restante donde haya ramas
   alcanzables (principalmente rutas web y servicios con errores de BD); las
   exclusiones inevitables están delimitadas en `COVERAGE.md`.
2. Ejecutar el CI en GitHub (el workflow está definido, no probado allí):
   requiere push de la rama con permiso del usuario.
3. Despliegue real en el VPS de Oracle Cloud (systemd + Caddy). El rollback ya
   está probado localmente en ambos sentidos (`DEPLOYMENT.md`).
4. Revisión manual de accesibilidad con lector de pantalla/dispositivo físico
   (solo un humano puede hacerla).
5. Commit de la migración en `migration/full-rust` cuando el usuario lo
   confirme.
