# FINAL REPORT — Informe vivo de la migración

> Estado: **CONTINUE**. Este informe es honesto sobre lo hecho y lo pendiente.
> No declara la migración completada. Última actualización: 2026-12-11.

## Resumen ejecutivo

Migración del sistema de préstamos Flask a un backend nativo en Rust,
protegida en la rama `migration/full-rust` (el sistema Python original sigue
intacto en `main`). Hay auditoría técnica/financiera/de seguridad/frontend y un
workspace Rust con el motor financiero portado y verificado **caso por caso**
contra la implementación original (1.100 casos diferenciales idénticos, más
casos de saldos y previsualización de abonos sobre la misma BD), persistencia
compatible con la base de datos histórica, servicios de aplicación, la capa
web completa (SSR mobile-first, PWA, PDF, administración) y un CLI de
operación.

**La migración no está terminada**: la cobertura no es del 100 %, no se ha
probado en dispositivos físicos y el CI aún no se ha ejecutado en GitHub.

## Arquitectura anterior

- Flask 2.3 (application factory), 11 blueprints, 98 rutas, 61–72 plantillas
  Jinja2, 71 CSS y 15 JS propios, PWA con service worker, SQLite con 28 tablas,
  backups Fernet + Dropbox, PDF con WeasyPrint/ReportLab, 2FA TOTP, sesiones
  Flask cookies+`active_sessions`.

## Arquitectura nueva

- Cargo workspace, monolito modular: `loan-domain` (puro), `loan-storage`
  (SQLite), `loan-app` (casos de uso), `loan-web` (axum/Tokio/MiniJinja),
  `loan-cli` (operación). Ver `DECISIONS.md` (ADR-001…015).

## Stack seleccionado y justificación

| Pieza | Elección | Motivo |
|---|---|---|
| Web | axum 0.8 + Tokio + Tower | Mantenido, del plan, composable y de bajo overhead. |
| Datos | rusqlite 0.43 (bundled) + SQLite WAL | Compatibilidad total con la BD histórica y despliegue simple. |
| Dinero | rust_decimal | Decimal exacto base 10, sin float. |
| Fechas | chrono | Semántica de meses equivalente a dateutil. |
| Plantillas | MiniJinja | Sintaxis Jinja compatible y embebible en el binario. |
| Contraseñas | bcrypt | Compatible con hashes existentes. |
| TOTP | HMAC-SHA1 propio sobre RustCrypto | RFC 6238 verificado con vectores oficiales. |
| Backups | fernet + flate2 + API de backup SQLite | Lee y produce el formato histórico. |
| CLI | clap | Estándar de facto. |

## Funcionalidades migradas (con evidencia)

- Motor financiero: saldos, interés por tramos, distribución de abonos,
  condonaciones, amortización lineal y francesa, pago lineal, plan total.
  **Evidencia:** `cargo test -p loan-domain` (1.100 casos dorados).
- Persistencia: esquema histórico, migraciones con checksum, repositorios de
  préstamos, abonos, clientes, usuarios/sesiones, logs y configuración.
  **Evidencia:** `cargo test -p loan-storage` (incluye compatibilidad con la BD
  real copiada a temporal).
- Servicios: préstamos (alta, edición, borrado protegido, anulación auditada,
  condonaciones), abonos (previsualización, registro transaccional,
  idempotencia, reversión), consolidación y refinanciamiento con reversión,
  riesgo y scoring, estadísticas, flujo de caja, dashboard, clientes.
  **Evidencia:** `cargo test -p loan-app`.
- Web: login/logout, sesiones revocables, rate limit, bloqueo, 2FA completo,
  cartera, alta/detalle de préstamo, registro de abono con confirmación,
  clientes, administración con rol en BD, riesgo, flujo de caja,
  consolidación y refinanciamiento completos con reversión, calendario,
  alertas, PWA segura y health-check. **Evidencia:** `cargo test -p loan-web`.
- CLI: backups cifrados compatibles, verificación, restauración atómica,
  retención, mantenimiento, Dropbox, comandos de BD. **Evidencia:**
  `cargo test -p loan-cli`.
- **Total: 453 pruebas Rust en verde**, clippy `-D warnings` limpio.

## Bugs y vulnerabilidades corregidos

- 30 hallazgos de seguridad registrados (`SECURITY_AUDIT.md`); en Rust se
  resolvieron por diseño SEC-01 (sin clave por defecto), SEC-02 (sin debugger),
  SEC-03 (sin admin por defecto), SEC-05, SEC-06, SEC-07, SEC-09, SEC-10,
  SEC-11 (login), SEC-12, SEC-20, SEC-21, SEC-25.
- Correcciones funcionales documentadas en `BEHAVIOR_CHANGES.md` (FIX-01…15).

## Deuda técnica eliminada

- Sin singletons globales mutables en el dominio; sin estado global de BD en
  pruebas.
- Dinero siempre exacto; sin `float` para cálculos financieros nuevos.
- Errores estructurados (`thiserror`), sin `unwrap` en rutas de producción
  (los `expect` restantes están justificados en generación de claves HMAC/Fernet).
- Sin dependencias CDN en el frontend nuevo.

## Dependencias eliminadas del nuevo runtime

Flask, Werkzeug, Jinja2, WTForms, Flask-WTF, Flask-Session, WeasyPrint,
ReportLab, pyotp, qrcode, cryptography (Python), requests, dotenv, GSAP y
Chart.js (CDN). El sistema Python original se conserva intacto como referencia.

## Resultados de cobertura

`COVERAGE.md`: 95,92 % líneas, 95,86 % funciones, 91,76 % regiones (453
pruebas). Objetivo 100 % **pendiente**; las exclusiones técnicamente
inevitables están delimitadas en `COVERAGE.md`.

## Rendimiento

`PERFORMANCE.md`: 0,337 ms/iteración en Rust frente a 2,388 ms en Python
(~7,1×, re-verificado 2026-12-11) sobre el mismo motor financiero y la misma
BD. Capital e interés coinciden exactamente; el checksum difiere solo por la
mora que Rust implementa (ARCH-15). Entorno: Intel Core Ultra 9 275HX.

## Comparación Python vs Rust

Benchmark reproducible con la misma BD y hardware (ver `PERFORMANCE.md` y
`rust/scripts/bench_python.py`/`loan-cli bench balances`): ~5–7× más rápido en el cálculo
financiero (varía con la carga de la máquina; la auditoría de cierre midió 5,3× y el
auditor financiero 6,9×, con el mismo resultado numérico). Arranque (~7 ms) y RSS
(~15–21 MB) medidos en `PERFORMANCE.md`.

## Capturas del nuevo frontend / validación móvil / accesibilidad

`rust/scripts/ui_check.sh` captura 19 páginas × 11 anchos (320–1920) × tema
claro/oscuro = 282 capturas con 0 problemas detectados por el arnés y 0 errores de consola; axe-core no verificable
0 violaciones axe-core (WCAG A/AA, 114 análisis). `ACCESSIBILITY.md` recoge la
auditoría; queda la revisión manual con lector de pantalla.

## Compatibilidad de datos

Ver `COMPATIBILITY.md`: BD histórica legible, backups intercambiables,
contraseñas y secretos 2FA históricos utilizables. Las sesiones Flask no se
migran.

## Backups

Implementados con verificación y restauración atómica probada. La subida a
Dropbox usa OAuth refresh token (probada contra servidor HTTP local).

## Documentos PDF

`loan-app::report_service` genera comprobantes de abono, estados de cuenta e
informes de cartera con fuentes estándar de PDF (Helvetica con métricas de
Liberation Sans): documentos de ~4 KB, texto extraíble (verificado con
`lopdf`) y paginación automática. Riesgo documentado: `genpdf 0.2` arrastra
`printpdf 0.3`/`lopdf 0.26`; los avisos RUSTSEC no aplican al uso (solo
escritura) y están justificados en `deny.toml`/`.cargo/audit.toml` con plan de
sustitución.

## Despliegue y rollback

- **Propuesto (pendiente de aprobación):** binario `loan-web` con `systemd`,
  `SECRET_KEY` en un archivo de entorno con permisos 600, SQLite en disco
  local con WAL, reverse proxy TLS (Caddy/nginx), backups diarios por cron con
  `loan-cli maintenance`.
- **Rollback:** el sistema Flask original sigue intacto en `main`; si el nuevo
  runtime falla, se detiene el servicio Rust y se restaura el servicio Python
  con la misma BD (formato idéntico). Los backups cifrados son compatibles en
  ambos sentidos.

## Limitaciones reales

- Validado con navegador headless a 11 anchos, no con dispositivos físicos
  ni lectores de pantalla reales.
- La cobertura no alcanza el 100 %.
- `REQUIRE_2FA` bloquea la navegación si el usuario no ha enrolado 2FA (con
  aviso), pero no se ha probado con usuarios reales.
- El CI (fmt/clippy/tests/audit/deny) está definido en GitHub Actions; no se
  ha ejecutado todavía en GitHub.
- La conexión SQLite única bajo mutex serializa las operaciones: bcrypt en el
  login aún se ejecuta dentro del lock (REV-M14, ver `BUG_REGISTER.md`).

## Decisiones pendientes

`BLOCKERS.md`: frecuencia semanal/diaria, umbrales de categoría de riesgo,
plataforma de despliegue y política de mora.

## Evidencia

- `cargo test --workspace` → 453 pruebas en verde.
- `cargo clippy --workspace --all-targets -- -D warnings` → limpio.
- `pytest tests/` (original) → 89 pruebas en verde.
- `cargo llvm-cov --workspace --summary-only` → 95,92 % líneas.
