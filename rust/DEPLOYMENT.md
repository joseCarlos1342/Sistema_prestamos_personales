# DEPLOYMENT — Despliegue y rollback

> Sustituye el despliegue WSGI de PythonAnywhere (no puede ejecutar un
> servidor Rust directamente). Plataforma propuesta: VPS Linux con systemd y
> reverse proxy TLS. **No se despliega nada sin autorización expresa.**

## Artefactos

- `deploy/loan-web.service` · servidor HTTP endurecido.
- `deploy/loan-maintenance.service` + `.timer` · backup diario y limpieza.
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
sudo cp deploy/loan-web.service deploy/loan-maintenance.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now loan-web loan-maintenance.timer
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

- Diarios: `loan-maintenance.timer` (03:00) crea backup cifrado, aplica
  retención de 30 días y limpia logs > 90 días.
- Manual: `loan-cli backup create` y verificación con `backup verify`.
- Un backup no es válido hasta verificarlo (`backup verify` pasa
  `integrity_check`).

## Rollback

El sistema Flask original permanece intacto en `main` y la BD es el mismo
archivo SQLite (formato compatible en ambos sentidos):

1. `sudo systemctl stop loan-web`
2. Desplegar/arrancar de nuevo el servicio Python original (WSGI) apuntando a
   la misma BD.
3. Si hiciera falta, restaurar el último backup verificado:
   `loan-cli backup restore <archivo> --force` (guarda la BD actual como
   `*.pre_restore_backup`).
4. Las sesiones no se migran: los usuarios vuelven a iniciar sesión.

## Prueba de rollback local (2026-12-09)

Ida y vuelta sobre la MISMA copia de la BD (nunca la real), en `/tmp`:

1. `cp database.sqlite /tmp/opencode/rollback/database.sqlite`.
2. Runtime Python original:
   `APP_ENV=development DATABASE_PATH=/tmp/opencode/rollback/database.sqlite PORT=18081 .venv/bin/python app.py`
   → arranca, verifica el esquema, `GET /api/ping` **200** y `/` **302** a `/auth/login`.
3. Runtime Rust sobre el mismo archivo:
   `DATABASE_PATH=/tmp/opencode/rollback/database.sqlite BIND_ADDRESS=127.0.0.1:18082 target/release/loan-web`
   → aplica las 6 migraciones, `GET /api/ping` **200** y `/` **303** a `/login`.

Resultado: la BD es legible y operable por ambos runtimes, así que el rollback
(detener Rust → arrancar Python con la misma BD) está probado localmente. La
prueba real en el VPS queda pendiente de aprobación del despliegue.

## Comprobaciones antes de producción

- [ ] `cargo test --workspace` en verde.
- [ ] `loan-cli db check` sobre una copia de la BD real.
- [ ] Backup verificado y restauración probada.
- [ ] `SECRET_KEY` única y fuera de git.
- [ ] TLS y cookies Secure (o decisión LAN documentada).
- [ ] 2FA del administrador activada.
