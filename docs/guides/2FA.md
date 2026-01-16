# Autenticación de Dos Factores (2FA)

## Descripción General

El sistema implementa autenticación de dos factores (2FA) basada en TOTP (Time-based One-Time Password) para proporcionar una capa adicional de seguridad en el acceso a la aplicación.

## Características de Seguridad

### Encriptación de Secretos TOTP

- Los secretos TOTP se encriptan usando **AES-128 (Fernet)** antes de almacenarse en la base de datos
- La clave de encriptación se deriva de `SECRET_KEY` de la aplicación

### Códigos de Respaldo

- Se generan **8 códigos de respaldo** únicos de 8 caracteres
- Los códigos se almacenan **hasheados con bcrypt** (no en texto plano)
- El usuario solo ve los códigos una vez durante la configuración

### Prevención de Replay Attacks

- Se registra el timestamp del último código TOTP usado (`totp_last_used_at`)
- Los códigos usados dentro del mismo intervalo de 30 segundos son rechazados

### Comparación Timing-Safe

- Las verificaciones de códigos usan comparaciones timing-safe para evitar ataques de tiempo

## Flujo de Usuario

### Primera Vez (Configuración Obligatoria)

1. Usuario inicia sesión con credenciales
2. Si 2FA no está habilitado → Redirige automáticamente a `/auth/setup_2fa`
3. Usuario escanea código QR con app autenticadora
4. Usuario guarda códigos de respaldo
5. Usuario ingresa código de 6 dígitos para verificar
6. 2FA queda activado

### Login con 2FA Activo

1. Usuario ingresa credenciales
2. Sistema verifica credenciales → Éxito
3. Redirige a `/auth/verify_2fa`
4. Usuario ingresa código de 6 dígitos de su app
5. Código verificado → Sesión iniciada

### Uso de Código de Respaldo

1. En pantalla de verificación 2FA, click en "Usa un código de respaldo"
2. Ingresar uno de los 8 códigos guardados
3. El código usado se invalida permanentemente

## Rutas de la API

| Ruta                            | Método   | Descripción                        |
| ------------------------------- | -------- | ---------------------------------- |
| `/auth/setup_2fa`               | GET/POST | Configuración inicial de 2FA       |
| `/auth/verify_2fa`              | GET/POST | Verificación durante login         |
| `/auth/disable_2fa`             | POST     | Desactivar 2FA (requiere código)   |
| `/auth/regenerate_backup_codes` | POST     | Generar nuevos códigos de respaldo |

## Esquema de Base de Datos

Columnas agregadas a la tabla `usuarios`:

```sql
totp_secret TEXT,           -- Secreto encriptado (Fernet)
totp_enabled INTEGER DEFAULT 0,
totp_backup_codes TEXT,     -- JSON array de hashes bcrypt
totp_verified_at INTEGER,   -- Timestamp de última verificación
totp_last_used_at INTEGER   -- Timestamp del último código usado
```

## Aplicaciones Compatibles

El código QR generado es compatible con:

- Google Authenticator
- Microsoft Authenticator
- Authy
- 1Password
- Bitwarden

## Dependencias

```
pyotp>=2.9.0          # Generación y verificación TOTP
qrcode[pil]>=7.4.2    # Generación de códigos QR
cryptography>=41.0.0  # Encriptación Fernet
bcrypt>=4.0.0         # Hashing de códigos de respaldo
```

## Archivos Principales

```
app/infrastructure/security/two_factor.py  # Servicio 2FA
app/blueprints/auth.py                     # Rutas de autenticación
templates/auth/setup_2fa.html              # Configuración
templates/auth/verify_2fa.html             # Verificación
templates/auth/backup_codes.html           # Códigos regenerados
static/css/pages/two_factor.css            # Estilos
```

## Configuración

El sistema usa `SECRET_KEY` de Flask para derivar la clave de encriptación. Asegúrate de que esta clave:

1. Sea fuerte (mínimo 32 caracteres aleatorios)
2. Sea consistente entre reinicios del servidor
3. Esté protegida y no se comparta

```python
# .env
SECRET_KEY=tu-clave-secreta-muy-larga-y-aleatoria-aqui
```

## Testing

Para probar el flujo 2FA:

1. Inicia sesión con un usuario sin 2FA
2. Serás redirigido automáticamente a la configuración
3. Escanea el QR con tu app autenticadora
4. Guarda los códigos de respaldo (¡no los pierdas!)
5. Ingresa el código de 6 dígitos
6. Cierra sesión y vuelve a iniciar para probar la verificación
