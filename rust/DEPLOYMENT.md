# DEPLOYMENT — Despliegue y rollback

> Sustituye el despliegue WSGI de PythonAnywhere (no puede ejecutar un
> servidor Rust directamente). Plataforma: VPS Linux con systemd y reverse
> proxy TLS. **No se despliega nada sin autorización expresa.**

## Procedimiento de producción (VPS CubePath · 157.254.174.232)

**Regla de oro: se compila en local y el VPS solo recibe binarios.** El VPS
tiene 2 vCPU y 4 GB; nunca se ejecuta `cargo build` allí.

1. **Compilar en local con la misma base que el VPS** (Debian bookworm, vía
   Docker), desde la raíz del repo:
   ```bash
   docker build -f rust/Dockerfile -t loan-system .
   ```
2. **Extraer los binarios y los estáticos de la imagen:**
   ```bash
   mkdir -p /tmp/opencode/deploy && cd /tmp/opencode/deploy
   docker create --name loan-tmp loan-system
   docker cp loan-tmp:/usr/local/bin/loan-web  ./loan-web
   docker cp loan-tmp:/usr/local/bin/loan-cli  ./loan-cli
   docker cp loan-tmp:/opt/loan/static       ./static
   docker rm loan-tmp
   sha256sum loan-web            # se compara con el del VPS tras instalar
   ```
3. **Subir por SSH** (clave `~/.ssh/id_ed25519_vps_new_20260423`, usuario
   `mesaops`):
   ```bash
   rsync -az -e "ssh -i ~/.ssh/id_ed25519_vps_new_20260423" \
     loan-web loan-cli mesaops@157.254.174.232:/tmp/deploy2/
   rsync -az -e "ssh -i ~/.ssh/id_ed25519_vps_new_20260423" \
     static/ mesaops@157.254.174.232:/tmp/deploy2/static/
   ```
4. **Instalar y reiniciar:**
   ```bash
   ssh -i ~/.ssh/id_ed25519_vps_new_20260423 mesaops@157.254.174.232 '
     sudo install -o root -g root -m 755 /tmp/deploy2/loan-web /opt/loan/bin/loan-web
     sudo install -o root -g root -m 755 /tmp/deploy2/loan-cli /opt/loan/bin/loan-cli
     sudo cp -r /tmp/deploy2/static/. /opt/loan/static/
     sudo rm -rf /tmp/deploy2/loan-web /tmp/deploy2/loan-cli /tmp/deploy2/static
     sudo systemctl restart loan-web'
   ```
5. **Verificar** (hash idéntico, servicio activo y HTTPS):
   ```bash
   ssh ... 'sha256sum /opt/loan/bin/loan-web; systemctl is-active loan-web;
            curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/api/ping'
   curl -s -o /dev/null -w '%{http_code}\n' https://vps30781.cubepath.net/login
   ```

### Bases de datos
- Producción: `/var/lib/loan/database.sqlite` (`loan:loan`, 600).
- Antes de sustituirla: parar `loan-web`, borrar `-wal`/`-shm` viejos, copiar
  la actual a `/var/backups/loan/pre-swap-<fecha>.db`, instalar la nueva y
  ejecutar `loan-cli db migrate` y `db check`.
- Los backups cifrados periódicos (cada 5 horas, retención 15 días local y Dropbox) los hace `loan-maintenance.timer`.

### Servicios persistentes
`loan-web.service`, `loan-maintenance.timer` y `loan-notify.timer` están
`enabled`; Caddy, Docker, fail2ban y chrony también arrancan solos tras un
reinicio.

### Notificaciones push (OneSignal)
- Variables en `/etc/loan/loan.env`: `ONESIGNAL_APP_ID` (público) y
  `ONESIGNAL_REST_API_KEY` (secreta, solo la usa `loan-cli notify`).
- `loan-notify.timer` ejecuta el aviso diario a las **14:00 hora Bogotá**
  (`America/Bogota` explícita en el timer y `TZ` en el servicio).
- En el dashboard de OneSignal: plataforma Web activa y *Site URL* igual al
  origen público (`https://vps30781.cubepath.net/`). El worker vive en
  `/push/onesignal/OneSignalSDKWorker.js` para no chocar con el `sw.js` de la PWA.
- Prueba manual: `loan-cli notify --test` (o `--dry-run` para ver los avisos).

### Persistencia de sesión

- Sin marcar «Mantener sesión», la cookie y la sesión duran siete días por
  defecto. Los mínimos efectivos son `SESSION_ABSOLUTE_HOURS=168` y
  `SESSION_IDLE_MINUTES=10080`, incluso con valores heredados de 12 horas.
- Con la casilla marcada, cada acceso autenticado sin bloqueo renueva el
  vencimiento en SQLite y en el navegador. `SESSION_REMEMBER_DAYS` admite
  de 30 a 400 días (400 por defecto). Si el entorno conserva 30, la ventana
  seguirá siendo de 30 días renovables. El cierre manual revoca el token.
- Actualizar el binario y los archivos estáticos juntos. Las sesiones estándar
  anteriores conservan su vencimiento original. No hace falta migrar la BD.

### Despliegue de sesiones y WebAuthn del 15 de diciembre de 2026 (UTC)

- A las 03:32 UTC se instaló la compilación Docker de `loan-web` junto con
  `static/js/passkeys.js`. Se verificó el SHA-256 del proceso en ejecución
  (`03e3e5629b05c27945a78712ab4ae844fb90ba32fed9485b01f56b73bbcf4b95`)
  y del JS público (`ffe6a09a14c00da00bb86eb9c5f8ab1f1d7f85cb43ebc5108a2a89fba9a7214c`).
- El proceso confirmó 10080 minutos, 168 horas, 400 días renovables,
  cookie segura y 2FA obligatorio. HTTPS devolvió 200 en login y ping,
  303 al pedir la portada sin sesión y 401 al iniciar WebAuthn sin identificador.
- En el mismo VPS, una instancia aislada del binario con SQLite temporal,
  túnel SSH y HTTPS de prueba validó con Chromium la cookie de siete días,
  la renovación de 400 días, el registro de una passkey virtual, el segundo
  factor y el reingreso tras logout y caducidad simulada. Se retiró la instancia.
- Se conservaron las cuatro sesiones vigentes y las tres advertencias de
  referencias huérfanas preexistentes de `prestamos_riesgo`.
- Reversión inmediata de esta versión con
  `sudo bash /var/backups/loan-deploy/auth-20261215-0331/restore.sh`.
  Repone el ejecutable, el JS y la configuración anterior y reinicia el servicio.
  Antes de usarlo en otra fecha, revisar cambios posteriores del entorno.

### Acceso con huella (WebAuthn)

- En `/etc/loan/loan.env` define `WEBAUTHN_ORIGIN` con el **origen público
  exacto** (esquema + host, sin barra final):
  `WEBAUTHN_ORIGIN=https://vps30781.cubepath.net`. `WEBAUTHN_RP_ID` se deriva
  del host si se deja vacío y `PASSKEY_LOCK_MINUTES` (15) decide la inactividad
  antes de volver a pedir la huella.
- Los navegadores solo permiten WebAuthn en contextos seguros: **HTTPS con el
  dominio** (o `localhost` en desarrollo). Abrir la app por la IP no habilita la
  huella, aunque la contraseña sigue funcionando.
- Las huellas se registran en **Cuenta → Acceso con huella**. Al registrar una
  huella o navegar con una cuenta que ya tiene passkeys, el servidor guarda
  una cookie HttpOnly independiente con el UUID WebAuthn de la cuenta.
  Si la sesión anterior ya venció antes de actualizar o el usuario borró
  todas las cookies, puede necesitar entrar una vez con contraseña para
  restablecer ese identificador. No necesita volver a registrar la huella.
- El bloqueo de pantalla conserva la sesión. Tras vencer o cerrar la sesión,
  «Entrar con huella o passkey» inicia una autenticación nueva. Se mantiene
  el paso TOTP cuando está configurado.
- La migración `0008_passkeys` es aditiva: el binario anterior puede seguir
  usando la misma BD si se hace rollback.

### Registro de despliegue del acceso con huella (2026-12-11)

- Binario `loan-web` desplegado con sha256
  `ef853cc7e8b43c59e62f9b20a5d130e2fb4d0aa5619e967a4cd351c99325d9c2`
  (backup previo en `/opt/loan/bin/*.bak-20261211215035`).
- Migración `0008_passkeys` aplicada sobre `/var/lib/loan/database.sqlite`
  (aditiva; rollback compatible con el binario anterior).
- `WEBAUTHN_ORIGIN=https://vps30781.cubepath.net` añadido a `/etc/loan/loan.env`.
- Verificado: servicio `active`, `/api/ping` 200, `/login` 200 por HTTPS,
  `/cuenta/huella` y `/bloqueo` redirigen a login sin sesión y
  `/static/js/passkeys.js` 200.
- Pendiente manual: cada usuario registra su huella desde su dispositivo en
  **Cuenta → Acceso con huella** (requiere un autenticador real).

### Registro de despliegue de cierre de auditoría y backups Dropbox 5h/15d (2026-12-13 UTC)

- **Commit desplegado:** `1641ade` (`main`, PR #3 fusionado; CI `main` 100 % verde en
  run `49071057366` incluyendo `fmt · clippy · test`, `cobertura`, `audit · deny`
  y `release`; branch protection activada sobre `main`).
- **Artefactos compilados (Docker Debian bookworm):**
  - `loan-web` (55 MB) sha256
    `6be70ccc8032ff85c766babb48fdd9ea06fa397370ef2e6d8495c47f39abb357`
  - `loan-cli` (7,9 MB) sha256
    `cf00b768cb3e8eb541ef64ccb6573acf09bba275bc8f05f1d663573106412317`
  - Respaldo previo conservado en `/opt/loan/bin/*.bak-20261213052020` y
    `/var/backups/loan/secure_backup_20261213_052020.db.enc`.
- **Migración y servicios:**
  - Migración `0010_audit_checkpoints` aplicada sobre
    `/var/lib/loan/database.sqlite` (32 tablas, `db check`: `Integridad: ok`).
  - Units `loan-maintenance.service` y `loan-maintenance.timer` (cada 5 h,
    retención 15 días local + Dropbox `/backups/rust`) instalados y activos.
  - Verificado: `loan-web`, `loan-maintenance.timer` y `loan-notify.timer`
    `active`; `/api/ping` `200 {"runtime":"rust","status":"ok"}`;
    `https://vps30781.cubepath.net/login` `200`; `/sw.js` sirviendo
    `loan-shell-v0.3.3-5ef8aa4fcd68`.
- **Presupuesto de memoria (`PERF-MEM`):** 3.191 MB de RAM disponible sobre
  3.896 MB totales (0 MB swap usado; >20× de margen ante el RSS post-PDF de
  ~157 MB de Typst).
- **Evidencia operativa `OPS-01` (en copia aislada `/tmp` eliminada tras la prueba):**
  - `loan-cli dropbox verify`: conexión verificada contra Dropbox real.
  - `systemctl start loan-maintenance.service`: creado
    `secure_backup_20261213_052043.db.enc` (146.316 bytes) y subido a Dropbox
    con purga remota 15 d ejecutada.
  - Restauración probada tanto del backup histórico `secure_backup_20261211_162154.db.enc`
    (29 tablas, 1.553 registros, `integridad ok`) como del recién subido
    `secure_backup_20261213_052043.db.enc` (32 tablas, 1.354 registros,
    `integridad ok`, `db audit-verify`: 0 rupturas).
  - `db audit-verify` sobre producción: `Registros verificados: 3 · Rupturas: 0`.
- **Limpieza:** detenido el proceso huérfano de smoke test `PID 15292` (puerto
  `127.0.0.1:18099`, sesión abandonada del 2026-12-12) y eliminado `/tmp/deploy4/`.
- **Pendiente humano previo al retiro de Python:** validación manual en móvil
  físico + lector de pantalla (`A11Y-01`) y completar ventana estable solo-Rust
  de 14–30 días antes de crear `archive/python-final` + `legacy/python-freeze`.

## Artefactos

- `deploy/loan-web.service` · servidor HTTP endurecido.
- `deploy/loan-maintenance.service` + `.timer` · backup cada 5 h (local + Dropbox) y limpieza (15 días).
- `deploy/loan-notify.service` + `.timer` · avisos push diarios (14:00 Bogotá).
- `deploy/loan.env.example` · variables (copiar a `/etc/loan/loan.env`, 600).
- `Dockerfile` · alternativa en contenedor.

## Instalación manual (systemd)

```bash
# 1. Usuario y directorios
sudo useradd --system --home /var/lib/loan --shell /usr/sbin/nologin loan
sudo mkdir -p /opt/loan/bin /opt/loan/static /var/lib/loan /var/backups/loan /etc/loan
sudo chown -R loan:loan /var/lib/loan /var/backups/loan

# 2. Binarios y estáticos (desde rust/)
cargo build --release --locked -p loan-web -p loan-cli
sudo install -m 0755 target/release/loan-web target/release/loan-cli /opt/loan/bin/
sudo cp -r crates/web/static /opt/loan/

# 3. Secretos (nunca en git)
sudo install -m 0600 deploy/loan.env.example /etc/loan/loan.env
sudoedit /etc/loan/loan.env   # SECRET_KEY=$(openssl rand -hex 32), rutas...

# 4. Base de datos existente (COPIAR, no mover la de producción)
sudo cp /ruta/database.sqlite /var/lib/loan/database.sqlite
sudo chown loan:loan /var/lib/loan/database.sqlite

# 5. Migraciones y primer administrador (la contraseña se lee por stdin)
sudo -u loan /opt/loan/bin/loan-cli --database /var/lib/loan/database.sqlite db check
# La BD histórica tiene 3 violaciones de FK preexistentes (prestamos_riesgo):
# `db check` las lista como aviso y sale 0 (la app las tolera, igual que Python).
# Tras limpiarlas con backup previo, usar `db check --strict` para exigir cero.
printf 'CONTRASEÑA_SEGURA\n' | sudo -u loan /opt/loan/bin/loan-cli \
  --database /var/lib/loan/database.sqlite user create --username admin

# 6. Servicio
sudo cp deploy/loan-web.service deploy/loan-maintenance.* deploy/loan-notify.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now loan-web loan-maintenance.timer loan-notify.timer
curl -fsS http://127.0.0.1:8080/api/ping
```

Reverse proxy (Caddy de ejemplo):

```
prestamos.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

Con TLS, mantener `SESSION_COOKIE_SECURE=true`. Para uso en LAN por HTTP hay
que aceptar el riesgo explícitamente con `ALLOW_INSECURE_COOKIES=true`.

## Docker

```bash
docker build -f rust/Dockerfile -t loan-system .
docker run --rm -p 8080:8080 \
  -e SECRET_KEY="$(openssl rand -hex 32)" \
  -e APP_ENV=production -e SESSION_COOKIE_SECURE=false \
  -v loan-data:/var/lib/loan loan-system
# Crear el admin dentro del contenedor:
docker exec -i <contenedor> sh -c 'printf "CONTRASEÑA\n" | loan-cli user create --username admin --admin'
```

## Health checks

- `GET /api/ping` → 200 JSON y verificación real de la BD.
- CLI: `loan-cli db check` (integridad + claves foráneas; `--strict` para exigir cero violaciones).
- systemd reinicia con `Restart=on-failure`.

## Backups

- Periódicos (cada 5 horas): `loan-maintenance.timer` (`OnBootSec=15min`,
  `OnUnitActiveSec=5h`, `Persistent=true`) crea backup cifrado local, lo sube a
  Dropbox (`DROPBOX_BACKUP_FOLDER`, por defecto `/backups/rust`), purga copias
  con más de **15 días** tanto en disco local como en Dropbox y limpia logs > 90
  días.
- Manual: `loan-cli backup create`, verificación con `backup verify`, purga
  remota con `loan-cli dropbox prune --days 15` y comprobación de credenciales
  con `loan-cli dropbox verify`.
- Un backup no es válido hasta verificarlo (`backup verify` pasa
  `integrity_check`).

## Rollback

El sistema Flask original permanece intacto en `main` y la BD es el mismo
archivo SQLite (formato compatible en ambos sentidos). **RPO y RTO:**

- **RPO:** 0 para datos confirmados si se crea un backup justo antes del
  rollback (`loan-cli backup create` + `backup verify`). Sin ese backup, el
  RPO es el del último backup programado (cada 5 horas: hasta 5 h).
- **RTO medido en el ensayo:** ~1–2 minutos (parar el servicio, reconciliar,
  arrancar Python y verificar). El arranque de Python medido fue 0,55 s y
  crear/verificar/restaurar un backup, 42/9/6 ms.

Procedimiento:

1. Drenar la cola offline de los clientes (o avisar de que se descartará) y
   hacer un backup verificado: `loan-cli backup create && loan-cli backup verify <archivo>`.
2. `sudo systemctl stop loan-web`.
3. **Reconciliar antes de volver a Python** (RB-01, RB-02 y RB-03):
   `SECRET_KEY=... loan-cli --database /var/lib/loan/database.sqlite db python-compat`
   (o cargando `/etc/loan/loan.env`).
   - Mueve la mora pagada a `monto_interes` y la condonación de mora a la de
     interés (sin alterar el total contable).
   - Convierte los `password_hash` creados/actualizados en Rust (`TEXT`) a
     `BLOB` para `bcrypt.checkpw` en Python.
   - Reconvierte los secretos 2FA `v2:` al formato Fernet heredado de Python
     usando `SECRET_KEY` (si hay secretos `v2:` y falta `SECRET_KEY`, aborta de
     forma atómica sin modificar la BD).
4. Arrancar el servicio Python original (WSGI) apuntando a la misma BD.
5. Los usuarios vuelven a iniciar sesión (las sesiones no son compatibles).
6. Verificar saldos de una muestra contra los esperados y, si algo no cuadra,
   restaurar el backup: `loan-cli backup restore <archivo> --force` (guarda la
   BD actual como `*.pre_restore_backup`).

Qué se conserva tras el rollback: clientes, préstamos, abonos, condonaciones,
usuarios y roles (Python ignora las tablas nuevas: passkeys, claves de
idempotencia, notificaciones, `_rust_migrations`). Qué no: sesiones y la
huella (passkeys) registrada; los usuarios siguen entrando con contraseña.

## Prueba de rollback local (2026-12-12)

Ensayo sobre una copia aislada de la BD real (nunca la de producción):

1. Operar en Rust (abono de 1.000 imputado a mora).
2. Motor Python sobre la misma copia: checksum **1.000 más alto** (no ve el
   abono a mora) → el riesgo de RB-01 es real.
3. `loan-cli db python-compat` → reubica 1 abono.
4. Python y Rust coinciden exactamente; el checksum de Rust no cambia (0 pérdida).
5. Servidor Python sobre la BD reconciliada: `/api/ping` 200 y `/auth/login`
   200 (opera correctamente).
6. Backup cifrado creado, verificado y restaurado con volcado idéntico.
7. Cadena de auditoría: `db audit-verify` → 0 rupturas; una fila manipulada →
   1 ruptura y salida 1.

## Comprobaciones antes de producción

- [ ] `cargo test --workspace` en verde.
- [ ] `loan-cli db check` sobre una copia de la BD real.
- [ ] Backup verificado y restauración probada.
- [ ] `SECRET_KEY` única y fuera de git.
- [ ] TLS y cookies Secure (o decisión LAN documentada).
- [ ] 2FA del administrador activada.
- [ ] `WEBAUTHN_ORIGIN` igual al origen HTTPS público (probar el registro de
      huella en un dispositivo real).
