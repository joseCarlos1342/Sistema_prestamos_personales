# CHANGELOG

El formato sigue [Keep a Changelog](https://keepachangelog.com/es/1.1.0/) y
[SemVer](https://semver.org/lang/es/).

## [Sin publicar]

### Añadido

- **Acceso con huella (WebAuthn/passkeys)** en la web Rust: se registran
  huellas en `/cuenta/huella` y, tras `PASSKEY_LOCK_MINUTES` (15 por defecto)
  de inactividad, la sesión se bloquea y se desbloquea con huella/Face ID/PIN
  o con la contraseña. No se pide en cada clic: cada petición desbloqueada
  renueva la ventana. Sin huellas registradas no cambia nada.
- Variables nuevas: `WEBAUTHN_ORIGIN` (origen HTTPS público; sin ella la
  función queda deshabilitada), `WEBAUTHN_RP_ID` y `PASSKEY_LOCK_MINUTES`.
- Migración `0008_passkeys.sql` (tabla `passkeys`, `usuarios.webauthn_user_id`
  y `active_sessions.unlocked_until`), aditiva y compatible con el binario
  anterior para permitir rollback.
- Verificación real de la ceremonia en Chromium con autenticador virtual:
  `rust/scripts/webauthn_check.sh`.

## [0.3.3] · 2026-12-11

### Corregido

- Los estáticos del service worker pasan a network-first con respaldo en
  caché: antes se servía siempre la copia cacheada y un despliegue (CSS, JS)
  podía tardar varias recargas en aplicarse.

## [0.3.2] · 2026-12-11

### Corregido

- El atributo `hidden` vuelve a ocultar de verdad: el `display` de los
  componentes (`.button`, etc.) lo anulaba, así que el botón de notificaciones
  seguía visible aunque el dispositivo ya estuviera suscrito.

## [0.3.1] · 2026-12-11

### Corregido

- El botón "Activar notificaciones" ya funciona: la CSP bloquea los scripts
  inline, así que la inicialización de OneSignal y la lógica del botón se
  movieron a `/static/js/onesignal.js` (con App ID en un meta de páginas
  autenticadas). Antes el script nunca se ejecutaba y el estado se quedaba en
  "Comprobando estado…".
- El menú plegable muestra una sola flecha: se anuló el marcador nativo del
  `summary` y el estilo genérico de `details` ya no se aplica a las secciones
  del menú.
- El apagado ordenado registra `SIGTERM` antes de abrir el puerto: un reinicio
  inmediato ya no mata el proceso a la fuerza (prueba de integración
  estabilizada).

## [0.3.0] · 2026-12-11

### Añadido

- Menú de navegación en secciones plegables (acordeón nativo): la sección de
  la página actual se abre sola y el resto queda cerrado, en vez de una lista
  larga de enlaces siempre visible.

### Corregido

- El botón "Activar notificaciones" responde desde el primer toque: espera al
  SDK con límite de tiempo, pide permiso y suscribe el dispositivo, mostrando
  el estado real (sin quedarse en "Comprobando estado…").
- La hoja del menú móvil ya no se solapa con la barra de navegación inferior.

## [0.2.2] · 2026-12-11

### Corregido

- La CSP permite ahora el SDK de OneSignal (`cdn.onesignal.com` para scripts;
  `api.onesignal.com` y `onesignal.com` para conexiones e imágenes). Antes lo
  bloqueaba y la suscripción a las notificaciones push no podía completarse.

## [0.2.1] · 2026-12-11

### Añadido

- Botón "Activar notificaciones" en el panel de administración, con estado en
  vivo de la suscripción push del dispositivo.
- Versión de la aplicación visible en el pie de página y en Administración, y
  política de versionado documentada en `CONTRIBUTING.md`.

### Cambiado

- Iconos de la PWA y favicons al nuevo diseño de la marca (72–512 px,
  maskable, apple-touch e `favicon.ico`), con URLs del manifest versionadas
  para invalidar la caché del navegador.

## [0.2.0] · 2026-12-11 · migración a Rust

### Añadido

- Workspace Rust modular: `loan-domain`, `loan-storage`, `loan-app`,
  `loan-web`, `loan-cli`.
- Motor financiero exacto en decimal: saldos, interés por tramos,
  distribución de abonos, condonaciones, amortización lineal y francesa,
  pago lineal y coste total de plan.
- Pruebas diferenciales contra la implementación Python original (1.100 casos
  dorados, semilla fija).
- Persistencia SQLite compatible con la base de datos histórica y migraciones
  versionadas con checksum.
- Servicios de aplicación: préstamos, abonos con idempotencia, clientes,
  dashboard, consolidación y refinanciamiento con reversión, riesgo,
  estadísticas, flujo de caja y búsqueda.
- Servidor axum: login bcrypt, sesiones revocables con expiración, rate limit,
  bloqueo, 2FA TOTP, autorización por rol en BD, cabeceras de seguridad, PWA y
  documentos PDF (comprobante, estado de cuenta, informes).
- CLI de operación: backups cifrados compatibles, verificación/restauración
  atómica, mantenimiento, Dropbox, usuarios, clientes y benchmarks.
- Notificaciones push web con OneSignal: aviso diario (14:00 Bogotá) al
  administrador, uno por cliente con pago pendiente, con registro
  anti-duplicados (`notificaciones_enviadas`) y worker en subdirectorio para
  no chocar con el service worker de la PWA.
- Design system mobile-first con tokens light/dark y validación real en
  navegador (210 capturas en 11 anchos).
- Despliegue: units systemd endurecidos, temporizador de mantenimiento,
  Dockerfile y guía con rollback.
- CI de Rust: formato, clippy, tests, documentación, cobertura, audit, deny y
  build release.

### Cambiado

- Dinero exacto (decimal) en lugar de mezcla de `float`/`Decimal`.
- Configuración fail-closed: sin `SECRET_KEY` el servidor no arranca; sin
  credenciales por defecto.
- Correcciones de comportamiento documentadas en `BEHAVIOR_CHANGES.md`.

### Seguridad

- Corregidos por diseño más de 20 hallazgos de la auditoría del sistema
  original (`SECURITY_AUDIT.md`), entre ellos clave hardcodeada, admin por
  defecto, ausencia de rol en admin, path traversal en backups, rate limit
  eludible, cifrado TOTP débil y sesiones no revocables.
