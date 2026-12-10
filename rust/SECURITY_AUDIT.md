# SECURITY AUDIT — Auditoría de seguridad del sistema original (Flask)

> Fecha: 2026-12-08 · Alcance: código estático del repo original (main @ 66705d3).
> Referencias: OWASP ASVS 4.0 / OWASP Top 10 (2021).
> Evidencia: revisión de `app/__init__.py`, `app/core/config.py`,
> `app/blueprints/{auth,admin,api}.py`, `app/infrastructure/security/*`,
> `app/infrastructure/backup/secure_backup.py`, `app/infrastructure/logging/*`,
> `app/services/audit*.py`, `.env.example`, `Procfile`, `scripts/initial_setup.py`.
> No se hicieron pruebas dinámicas ni de explotación: los hallazgos son estáticos.

## Resumen ejecutivo

| Severidad | Nº |
|---|---|
| CRITICAL | 1 |
| HIGH | 6 |
| MEDIUM | 14 |
| LOW | 6 |

Prioridad inmediata en la migración a Rust: (1) eliminar cualquier `SECRET_KEY`
embebida y el fallback silencioso a configuración de desarrollo; (2) no exponer
debugger; (3) sanear rutas de backup; (4) autorización real por rol en admin.

## Hallazgos

### SEC-01 · CRITICAL · SECRET_KEY hardcodeada y fallback fail-open a development
- **Evidencia:** `app/core/config.py:58-59, 220-229, 117-120, 139`;
  `app/__init__.py:45-51`.
- **Problema:** sin `FLASK_ENV` válido la app arranca con clave pública y
  `DEBUG=True`; `validate_security` solo corre en `ProductionConfig`.
- **Impacto:** cookie de sesión falsificable → flujo de reset confía en
  `session["reset_verified_user"]` (`auth.py:394-404`) → cambio de contraseña de
  cualquier usuario. La misma clave deriva claves de cifrado de TOTP, backups,
  logs y auditoría.
- **Mitigación:** exigir `SECRET_KEY` siempre y abortar sin ella; entorno por
  defecto `production` o explícito; eliminar `_DEV_SECRET_KEY` y rotarla.

### SEC-02 · HIGH · Debugger de Werkzeug expuesto
- **Evidencia:** `app.py:14-22` (`HOST` por defecto `0.0.0.0`, `debug=debug`),
  `Procfile` (`web: python app.py`), `config.py:117-120`.
- **Impacto:** RCE potencial vía debugger PIN o fallo del debugger; servidor de
  desarrollo inadecuado para producción.
- **Mitigación:** servidor de producción (en Rust: axum/tokio), `debug=False`
  forzado fuera de desarrollo, `HOST=127.0.0.1` por defecto.

### SEC-03 · HIGH · Credenciales admin por defecto hardcodeadas
- **Evidencia:** `app/infrastructure/security/auth.py:132` (bcrypt de
  `55118189`), `auth.py:144-150, 763-767`, `scripts/initial_setup.py:20-23`.
- **Nota:** verificado con bcrypt contra `database.sqlite` local: el admin por
  defecto no está activo en esa copia. Riesgo latente.
- **Mitigación:** eliminar contraseña fija y `is_using_default_credentials`;
  bootstrap vía `/initial-setup` con token.

### SEC-04 · HIGH · Blueprint `/admin` sin verificación de rol
- **Evidencia:** `app/blueprints/admin.py` (todas las rutas solo
  `@login_required`); `permissions.py:78-85` asigna rol admin por defecto.
- **Impacto:** cualquier cuenta autenticada gestiona usuarios, ve tokens de
  sesión ajenos, cierra sesiones, restaura/borra backups.
- **Mitigación:** `require_role("admin")` consultando rol en BD (no en sesión);
  no renderizar `session_token`.

### SEC-05 · HIGH · Path traversal y borrado arbitrario en backups
- **Evidencia:** `secure_backup.py:256, 400` (`os.path.join` con nombre de
  formulario); consumido desde `admin.py:237-254, 279-284`.
- **Impacto:** borrado/lectura de archivos arbitrarios escribibles (BD, claves,
  logs).
- **Mitigación:** `basename`, `realpath` + prefijo obligatorio, regex de nombre,
  rol admin.

### SEC-06 · HIGH · Rate limiting eludible con cabeceras de IP falsas
- **Evidencia:** `middleware.py:143, 288-289, 343-412`;
  `app/blueprints/auth.py:170`. Sin `ProxyFix` ni proxies de confianza.
- **Impacto:** fuerza bruta sin límite efectivo; bloqueo de cuentas ajenas;
  envenenamiento de auditoría.
- **Mitigación:** `ProxyFix` con número exacto de proxies o `remote_addr`;
  límite por cuenta además de por IP.

### SEC-07 · HIGH · Cifrado de secretos TOTP con derivación débil y fallbacks
- **Evidencia:** `two_factor.py:50-59` (32 bytes de `SECRET_KEY` + `\0`, sin
  KDF; default `"default-secret-key"`), `66-69` (guarda en claro si falla),
  `80-93` (fallback a `_DEV_SECRET_KEY` y devuelve el valor tal cual).
- **Impacto:** BD filtrada → 2FA anulado.
- **Mitigación:** clave dedicada con HKDF y sal; nunca guardar en claro;
  eliminar fallback.

### SEC-08 · MEDIUM · Cookies sin `Secure` por defecto y sin forzado HTTPS
- **Evidencia:** `config.py:145-155`; `middleware.py:62-64, 96-100` (HSTS
  incluso sobre HTTP).
- **Mitigación:** `Secure=True` en producción, redirección HTTPS, HSTS solo en
  respuestas HTTPS.

### SEC-09 · MEDIUM · Sesiones sin expiración absoluta ni revocación efectiva
- **Evidencia:** `app/__init__.py:56-61` (usa siempre la duración "remember",
  refresh en cada request); `active_sessions` sin `expires_at`;
  `security/auth.py:690-745`; `auth.py:439-464` (cambio de contraseña no
  invalida sesiones).
- **Mitigación:** `expires_at` en servidor, validación en `login_required`,
  revocación al cambiar contraseña/desactivar usuario.

### SEC-10 · MEDIUM · Anti-replay TOTP no se aplica en login
- **Evidencia:** `auth.py:602` llama `verify_totp(secret, code)` sin username;
  `two_factor.py:184-208` (bloque anti-replay solo con username);
  `valid_window=2`.
- **Mitigación:** pasar siempre username, update atómico, ventana ±1,
  contador de fallos.

### SEC-11 · MEDIUM · `REQUIRE_2FA` no impide usar la app sin 2FA
- **Evidencia:** `auth.py:205-259` crea sesión completa y redirige a setup; no
  hay `before_request` que bloquee el resto.
- **Mitigación:** bloquear navegación hasta enrolar o no crear sesión.

### SEC-12 · MEDIUM · Enumeración de usuarios (mensajes y timing)
- **Evidencia:** `security/auth.py:201-210, 245-249, 301-311`;
  `auth.py:270, 323-328`.
- **Mitigación:** mensaje genérico, bcrypt dummy para usuario inexistente, no
  revelar intentos/bloqueo.

### SEC-13 · MEDIUM · `GET /auth/login` con efectos secundarios
- **Evidencia:** `auth.py:141-155` → `InitialSetup.should_force_setup()` →
  `scripts/initial_setup.py:22` autentica admin/55118189 → incrementa fallos y
  bloquea (`security/auth.py:274-290`). `AUTO_INIT_DATABASE` True también en
  producción (`config.py:128`).
- **Mitigación:** comprobación sin efectos/cacheada; sin bcrypt en GET.

### SEC-14 · MEDIUM · Gestión 2FA sin rate limit ni re-autenticación
- **Evidencia:** `auth.py:506-574, 648-668, 671-691` (solo `login_required`,
  sin contador de fallos).
- **Mitigación:** rate limit compartido + bloqueo, exigir contraseña,
  invalidar sesión tras cambios.

### SEC-15 · MEDIUM · XSS almacenado en panel de sesiones (User-Agent)
- **Evidencia:** `templates/admin/active_sessions.html:158` interpola
  `session_token` y `user_agent` en `onclick` con `replace("'", "\\'")` (no
  escapa barras invertidas).
- **Mitigación:** `data-*` + `addEventListener`, `textContent`; CSP con nonce.

### SEC-16 · MEDIUM · CSP permisiva y `X-XSS-Protection` obsoleta
- **Evidencia:** `middleware.py:47` (`unsafe-inline`, `unsafe-eval`, CDNs),
  `middleware.py:75`.
- **Mitigación:** nonces, quitar `unsafe-eval`, SRI, eliminar cabecera obsoleta.

### SEC-17 · MEDIUM · Permisos débiles en archivos sensibles y temporal en claro
- **Evidencia (verificado en disco):** `database.sqlite` 664,
  `audit_data/audit.db` 664, `logs/security_logs.json` 664, directorios 775;
  `secure_backup.py:110-134` (`.tmp` en claro con umask).
- **Mitigación:** `umask 077`, `chmod 600`/`700`, borrar el temporal cuanto antes.

### SEC-18 · MEDIUM · Claves de cifrado junto al dato, sales fijas, defaults
- **Evidencia:** `secure_backup.py:40-75`; `secure_logger.py:37-78`;
  `audit_service.py:95-108`.
- **Mitigación:** clave fuera del directorio de datos, KDF con sal aleatoria por
  despliegue, sin defaults, rotación documentada.

### SEC-19 · MEDIUM · Política de contraseñas débil y truncamiento de bcrypt
- **Evidencia:** `scripts/initial_setup.py:34-38`, `security/auth.py:152-157`,
  `auth.py:421` (mínimo 8). Bcrypt usa 72 bytes.
- **Mitigación:** mínimo 12–14, lista de comprometidas, límite máximo explícito o
  prehash SHA-256.

### SEC-20 · MEDIUM · Restauración de backup sobre BD viva sin verificación
- **Evidencia:** `admin.py:238, 252-254` (integridad solo si checkbox);
  `secure_backup.py:274-293` (`shutil.move`, ignora WAL/SHM y conexiones).
- **Mitigación:** integridad obligatoria, restaurar a temporal validando
  esquema/versión, parar escrituras, tratar WAL/SHM.

### SEC-21 · MEDIUM · Detalles de excepciones mostrados al usuario
- **Evidencia:** `auth.py:129-132, 245-248`; `admin.py` múltiples flashes con
  `str(e)`.
- **Mitigación:** mensaje genérico + id de correlación; detalle solo en logs.

### SEC-22 · MEDIUM · `/initial-setup` sin rate limit y con borrado de usuarios
- **Evidencia:** `auth.py:58-127` (sin rate limit); `scripts/initial_setup.py:54-88`
  (`DELETE FROM usuarios`...); token solo si `REQUIRE_2FA` (`auth.py:62-71`).
- **Mitigación:** token obligatorio, rate limit, reemplazo transaccional.

### SEC-23 · MEDIUM · Auditoría no a prueba de manipulación
- **Evidencia:** `audit_service.py:293-296` (fingerprint de campos, no cadena),
  `110-137` (tabla normal sin HMAC), `admin.py:384-407` (borrado de eventos).
- **Mitigación:** cadena HMAC por evento, append-only, exportación firmada.

### SEC-24 · LOW · Logout por GET sin CSRF
- **Evidencia:** `auth.py:275-303`. **Mitigación:** solo POST.

### SEC-25 · LOW · Códigos de respaldo 2FA con 32 bits de entropía
- **Evidencia:** `two_factor.py:141-147` (`secrets.token_hex(4)`).
- **Mitigación:** ≥ 64 bits (base32 10–12 chars).

### SEC-26 · LOW · Validador de seguridad con checks muertos/falsos negativos
- **Evidencia:** `validator.py:142-151, 166-172`; `admin.py:148-157`;
  `config.py:248-288` (rechaza `secrets.token_hex(64)`).
- **Mitigación:** validar la clave real, comprobar import real, aceptar hex de
  alta entropía.

### SEC-27 · LOW · Endpoints API exentos de CSRF (hoy deshabilitados)
- **Evidencia:** `api.py:54` (`/api/ping`), `api.py:723, 840` (retornan 410).
- **Mitigación:** mantener exención solo mientras estén deshabilitados.

### SEC-28 · LOW · Deficiencias de logs
- **Evidencia:** `logger.py:41-43` (inyección de líneas), `secure_logger.py:160-173`
  (reescribe el `.gz` sin lock), `security/auth.py:495-551` (IP/UA en claro).
- **Mitigación:** sanear `\r\n`, escritura serializada, cifrar/anonimizar.

### SEC-29 · LOW · Monitor de seguridad no bloquea y filtra alertas
- **Evidencia:** `monitor.py:49-50, 409-428, 449-466`; `auth.py:189-196`.
- **Mitigación:** conectar `is_ip_blocked` al `before_request`, persistir estado,
  no mostrar alertas al usuario.

### SEC-30 · LOW · Compresión sobre HTML con tokens CSRF
- **Evidencia:** `app/__init__.py:64` (`Compress(app)`).
- **Mitigación:** desactivar gzip en HTML autenticado o mitigar BREACH.

## Lo que está bien resuelto

- CSRF global (`app/__init__.py:68`) + validación explícita en rutas críticas
  (`middleware.py:442-480`); exenciones acotadas.
- Consultas SQL parametrizadas en todo el código revisado: **sin SQLi explotable**.
- Contraseñas con bcrypt coste 14; códigos de respaldo con bcrypt.
- `is_safe_url` contra open redirect (`auth.py:262-268`, `helpers.py:23-44`).
- Cabeceras: `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `nosniff`,
  `Referrer-Policy`, `Permissions-Policy`, COOP/CORP, `Cache-Control: no-store`.
- Errores de API genéricos (`app/__init__.py:302-345`) y `errors/500.html` sin
  imprimir la excepción.
- `.env` ignorado; `database.sqlite` no versionado; solo `.env.example`.
- Backups con la API de backup de SQLite (snapshot consistente) y Fernet
  (AES-128-CBC + HMAC-SHA256, IV aleatorio, autenticado).
- 2FA: secreto de 160 bits, códigos de respaldo hasheados y de un solo uso,
  `hmac.compare_digest` para el token de setup.
- Sin superficie SSRF detectada (no hay llamadas HTTP salientes en el código
  revisado).

## Limitaciones

- Solo análisis estático; sin explotación ni pruebas dinámicas.
- Los permisos de archivos se comprobaron en el checkout local.
- La verificación de la contraseña admin por defecto se hizo contra la copia
  local de la BD.
