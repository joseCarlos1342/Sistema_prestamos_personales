# 05 · Auditoría de seguridad y privacidad

**Alcance:** backend Rust (`loan-web`, `loan-storage`, `loan-cli`, `loan-backup`). Referencias OWASP ASVS 4.0 / Top 10 2021. Pruebas dinámicas contra los servidores locales sobre copias aisladas de la BD en `/tmp`; nunca producción.
**Nota:** `rust/SECURITY_AUDIT.md` es una auditoría del **sistema Python original** (30 hallazgos). Este documento evalúa el sistema Rust.

## 1. Veredicto

**No se han encontrado vulnerabilidades abiertas de severidad alta o crítica en el backend Rust.** Autenticación, sesiones, CSRF, autorización administrativa, anti-replay TOTP y WebAuthn están implementados correctamente con pruebas.

| Severidad | Nº |
|---|---:|
| P0 Crítico | 0 |
| P1 Alto | 0 |
| P2 Medio | 0 |
| P3 Bajo | 4 |
| P4 Informativo | 12 |

## 2. Controles verificados

- **Contraseñas:** bcrypt compatible con hashes históricos; verificación señuelo para usuarios inexistentes.
- **Sesiones:** token de 256 bits, solo SHA-256 en BD, expiración idle y absoluta, revocación en logout, cambio de contraseña, desactivación de usuario, cambio de 2FA y por administrador. Cookie `HttpOnly; SameSite=Lax; Secure` en producción.
- **CSRF:** `SameSite=Lax` + `Origin`/`Referer` obligatorio en todo método no seguro, sin exenciones; `logout` solo POST; ninguna operación destructiva por GET; sin Origin/Origin ajeno/`null`/Referer ajeno → 403 (probado).
- **Autorización:** rol releído de la BD en cada petición; `/admin/*` con `require_admin` (un usuario no admin recibe 403 en GET y POST, probado). Modelo mono-tenant plano: no hay frontera de propiedad por usuario (coherente con el original, donde todo el personal gestiona la cartera). ADR-007 lo describe de forma más fuerte de lo que el código hace (SEC-09).
- **2FA/TOTP:** RFC 6238, ventana pasada 1/futura 2, anti-replay atómico, códigos de respaldo de 50 bits hasheados y de un solo uso, secreto `v2:` con HKDF-SHA256 y sal por registro, fallback heredado documentado.
- **Passkeys/WebAuthn:** `webauthn-rs = 0.6.3` fijado; desafío de un solo uso con TTL de 5 min; UV obligatoria; contador anti-clonación; RP ID/origen validados por la librería; la huella la valida el autenticador del dispositivo y el servidor solo verifica la firma con la clave pública; la contraseña sigue siendo alternativa (no hay bloqueo por pérdida del autenticador).
- **Rate limiting:** persistente en SQLite, IP real de la conexión (`ConnectInfo`, nunca `X-Forwarded-For`), login por `ip|usuario`, bloqueo de cuenta.
- **Inyección/XSS:** SQL totalmente parametrizado; MiniJinja con autoescape; único `|safe` sobre el SVG del QR generado localmente; XSS almacenado probado y escapado en sesiones, auditoría y export CSV (neutralización de fórmulas).
- **Configuración fail-closed:** sin `SECRET_KEY` ≥ 32 caracteres no arranca; `APP_ENV` ausente ⇒ producción; sin credenciales por defecto; errores al cliente genéricos.
- **Dependencias:** `cargo audit` sin vulnerabilidades (6 avisos *unmaintained*, transitivos); `cargo deny check` OK. La única vulnerabilidad ignorada (`RUSTSEC-2026-0187`, lopdf 0.26 vía `genpdf/printpdf`) afecta solo al **parseo** de PDFs y la aplicación solo los **escribe**; el lopdf directo (0.42, parcheado) se usa únicamente en pruebas. Justificación válida mientras no se parseen PDFs externos.

## 3. Hallazgos

| ID | Sev | Hallazgo | Evidencia | Criterio de aceptación |
|---|---|---|---|---|
| PAS-01 | P3 | Enumeración de usuarios por tiempo de login: el hash señuelo tiene coste fijo 12 y hay hashes heredados de coste 14 (medido ~0,71 s vs ~0,18 s). | `password.rs:10`, `auth.rs:148-205` | Señuelo con el coste configurado o tiempo normalizado + regresión |
| PAS-02 | P3 | Path traversal/symlink en la descarga de backups: se valida con `is_valid_backup_name` (solo prefijo/sufijo) y se sigue el symlink; `safe_name` existe y no se usa aquí. Reproducido: lectura de un archivo fuera del directorio y de `/etc/hostname` vía symlink (requiere sesión admin y precondición de FS). | `admin_pages.rs:617-642`, `backup/src/lib.rs:276-285,496-498` | `safe_name` + canonicalización + rechazo de symlinks; prueba HTTP con `..` válido por patrón |
| PAS-03 | P3 | Gestión de 2FA sin rate limit: regenerar códigos y desactivar procesan intentos ilimitados (15 y 12 probados). | `account_pages.rs:154-227,409-516` | Rate limit persistente + evento de auditoría |
| PAS-04 | P3 | Alta de 2FA/passkey sin re-autenticación (borrar y desactivar sí la exigen). | `account_pages.rs:263-407`, `passkey_pages.rs:125-272` | Exigir contraseña (y código si ya hay 2FA) antes de inscribir un factor; revocar otras sesiones |
| SEC-05 | P4 | La BD y sus `-wal`/`-shm` no fuerzan permisos (observado 664); backups y `.backup_key` sí son 0600. | `db.rs:75-80` | `UMask=0077` en systemd o `chmod` al abrir |
| SEC-06 | P4 | Bcrypt trunca a 72 bytes; mínimo de contraseña 8. | `password.rs:18-20`, `validators.rs:189-203` | Prehash SHA-256 versionado o límite explícito; mínimo 12 |
| SEC-07 | P4 | Auditoría no a prueba de manipulación (sin cadena HMAC), residuo de SEC-23. | `0001_baseline.sql`, `admin_pages.rs:483-500` | Cadena HMAC o export firmado append-only |
| SEC-08 | P4 | El desafío WebAuthn se liga al usuario, no a la sesión, al contrario de lo que afirma ADR-015. | `passkey.rs:58-108` | Guardar `session_id` y compararlo, o corregir ADR |
| SEC-09 | P4 | Documentación desalineada: `SECURITY.md`/`THREAT_MODEL.md` dicen ventana ±1 (real 1/2); ADR-007 promete autorización por recurso/rol que no existe más allá de `is_admin`. | `two_factor.rs:22-23`, `auth.rs:424-431` | Corregir documentación o implementar lo declarado |
| SEC-10 | P4 | `revert_payment` ignora el `loan_id` de la ruta: se puede revertir un abono de otro préstamo desde la URL de uno distinto. | `loan_pages.rs:990-1009` | Validar pertenencia (404) o quitar `loan_id` de la ruta |
| SEC-11 | P4 | Clave de idempotencia offline sin `user_id`: dos usuarios con el mismo `offline_id` colisionan. | `api.rs:247-258,306-330` | Incluir usuario/hash de operación en la clave |
| SEC-12 | P4 | Sin prefijo `__Host-` en la cookie ni rotación al cambiar de rol. | `auth.rs:472-494` | `__Host-session` en producción y rotación |
| SEC-13 | P4 | La migración 0005 convierte en admin a todos los usuarios existentes (compatibilidad deliberada). | `0005_user_roles.sql` | Documentarlo como ADR y ofrecer retirada masiva por CLI |
| SEC-14 | P4 | Fallbacks criptográficos heredados de TOTP (Fernet con clave débil y base32 en claro). | `two_factor.rs:58-84` | Re-cifrado masivo a v2 y retirada documentada |
| SEC-15 | P4 | Semántica HTTP mejorable: rate limit devuelve 401 en vez de 429; APIs sin sesión redirigen a login en vez de 401 JSON. | `auth_routes.rs:130-137`, `middleware.rs:43-86` | 401/401 JSON/429 correctos |
| SEC-16 | P4 | Detalles menores: neutralización CSV no cubre tab/CR inicial; CSP permite OneSignal; clave de backup puede vivir junto a los backups. | `admin_pages.rs:680-688`, `middleware.rs:136-144` | Endurecimiento por fases |

## 4. Huecos de pruebas de seguridad

CSRF con `Referer` ajeno sin `Origin` y `Origin: null`; mutaciones admin con usuario no-admin; traversal de descarga con nombre válido por patrón; ceremonia real de passkey (necesita autenticador); expiración idle/absoluta solo probada a nivel unitario; revocación de sesiones al desactivar a un admin.

## 5. Dictamen

Postura de seguridad **sólida** para un despliegue mono-tenant: no hay hallazgos altos o críticos abiertos y las excepciones de dependencias están justificadas para el uso actual. Quedan 4 P3 de explotación limitada y observaciones P4 de endurecimiento. La privacidad de datos en el cliente (cola offline) se trata en 07.
