# SECURITY

## Reportar una vulnerabilidad

No abras un issue público con detalles de seguridad. Escribe al propietario
del repositorio con: versión/commit, impacto, pasos de reproducción y (si es
posible) una prueba de concepto. Se acusará recibo y se coordinará la
divulgación.

## Modelo de seguridad

- Referencias: OWASP ASVS / Top 10. Análisis previo del sistema original:
  `rust/SECURITY_AUDIT.md`; modelo de amenazas: `rust/THREAT_MODEL.md`.
- Sin credenciales ni claves por defecto: el servidor exige `SECRET_KEY` del
  entorno y no crea administradores automáticamente.
- Contraseñas con bcrypt (compatibles con los hashes históricos); política de
  12 a 72 caracteres (límite real de bcrypt); verificación en tiempo comparable
  contra un hash señuelo del mismo coste cuando el usuario no existe.
- Sesiones server-side revocables: token aleatorio de 256 bits, solo su
  SHA-256 en la base de datos, duración estándar de siete días y ventana
  renovable de 30 a 400 días cuando se solicita persistencia. Cookie
  `HttpOnly`, `SameSite=Lax` y `Secure` en producción (nombre `__Host-session`
  con HTTPS); rotación al cambiar privilegios.
- Rate limiting persistente por IP real de la conexión y bloqueo de cuenta,
  también en la gestión de 2FA.
- 2FA TOTP (RFC 6238) con ventana de 1 intervalo hacia atrás y 2 hacia adelante, anti-replay atómico y códigos de
  respaldo de un solo uso; inscribir un factor nuevo exige la contraseña.
- Acceso con huella (WebAuthn/passkeys): la huella la valida el autenticador
  del dispositivo y el servidor verifica la firma con la clave pública; se
  exige verificación de usuario, se comprueba el contador (anti-clonación) y
  los desafíos son de un solo uso, ligados al usuario y con TTL corto. La
  cookie de identificación de cuenta sobrevive al cierre de sesión.
  El inicio de sesión y el desbloqueo usan desafíos separados. El servidor
  exige una firma válida de una passkey vigente y conserva el segundo
  factor TOTP para los nuevos inicios de sesión. La contraseña sigue
  disponible como alternativa.
- Autorización por rol verificada en la base de datos en cada petición.
- CSRF: `SameSite=Lax` + validación de `Origin`/`Referer` en métodos no seguros.
- Cabeceras: CSP sin inline, `nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy`, `Permissions-Policy`, HSTS con TLS, `Cache-Control:
  no-store` en HTML.
- Consultas SQL siempre parametrizadas; nombres de archivo de backup validados.
- Backups cifrados (Fernet) con verificación de integridad obligatoria antes de
  restaurar.
- Auditoría encadenada por HMAC (`logs` y `security_logs`), verificable con
  `loan-cli db audit-verify`; una edición o borrado se detecta.
- Dependencias auditadas con `cargo audit` y `cargo deny`.

## Datos sensibles

- Nunca enviar bases de datos, credenciales o datos personales a servicios
  externos. Las pruebas usan bases sintéticas o copias temporales locales.
- `.env`, `database.sqlite` y backups están en `.gitignore`.

## Respuesta

Los errores internos no se muestran al usuario (solo un mensaje genérico y el
detalle en el log del servidor). Los avisos de dependencias no aplicables se
documentan con su justificación en `rust/deny.toml` y
`rust/.cargo/audit.toml`.
