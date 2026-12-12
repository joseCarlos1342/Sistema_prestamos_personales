# THREAT MODEL — Modelo de amenazas (resumen)

> Activos, límites de confianza, amenazas y controles. Referencia: OWASP ASVS.

## Activos

1. Registros financieros (préstamos, abonos, condonaciones).
2. Credenciales y factores de autenticación (bcrypt, TOTP, códigos de respaldo).
3. Backups cifrados y sus claves.
4. Base de datos y logs de auditoría.
5. Disponibilidad del servicio.

## Límites de confianza

- Navegador (no confiable) ↔ servidor Rust (confiable) vía HTTP/TLS.
- Servidor ↔ disco local (semi-confiable).
- Servidor ↔ Dropbox (externo, con OAuth).
- Proceso ↔ operador/administrador.

## Amenazas y controles

| Amenaza | Vector | Control implementado / previsto |
|---|---|---|
| Suplantación de sesión | Cookie robada/forjada | Token de 256 bits aleatorio, solo SHA-256 en BD, HttpOnly, SameSite=Lax, Secure en producción, expiración idle+absoluta, revocación. |
| Fuerza bruta | Login repetido | Rate limit persistente por IP real y usuario, bloqueo de cuenta, mensajes genéricos, bcrypt coste configurable. |
| Replay TOTP | Código interceptado | Ventana 1 atrás / 2 adelante y `totp_last_used_at` atómico; códigos de respaldo de un solo uso. |
| Elevación de privilegios | Rutas de administración | Sesión obligatoria en todas las rutas; rol por consultar en BD (pendiente de completar). |
| CSRF | POST desde otro origen | `SameSite=Lax` + verificación de `Origin`/`Referer` en métodos no seguros. |
| Inyección SQL | Formularios y query params | Consultas parametrizadas en todos los repositorios; nombres de tabla validados internamente. |
| Path traversal | Backups | Nombre validado (basename + sufijo) antes de tocar disco. |
| Fuga de secretos | Logs/errores | Errores públicos genéricos; detalles solo en logs del servidor. |
| Corrupción financiera | Doble envío, concurrencia | Transacciones `BEGIN IMMEDIATE`, idempotencia, transición de estado condicional, huella de abonos en consolidación/refinanciamiento. |
| Cifrado débil | TOTP/backups | Fernet (AES + HMAC), HKDF con sal por registro para TOTP, claves por entorno para backups. |
| XSS | Datos de usuario en HTML | Autoescape de MiniJinja; sin `|safe` en datos; CSP mínima sin inline scripts. |
| Restauración maliciosa | Backup manipulado | Verificación de integridad obligatoria y copia previa a restaurar. |
| Acceso físico | Disco robado | Permisos 0600 en archivos privados; backups cifrados. |

## Riesgos residuales conocidos

- La clave de backup puede residir junto a los datos si no se configura
  `BACKUP_KEY` (documentado en SECURITY_AUDIT SEC-18).
- Sin proxy de confianza configurado, la IP de `ConnectInfo` es la del proxy.
- Sesiones Flask no migrables: re-login obligatorio.
