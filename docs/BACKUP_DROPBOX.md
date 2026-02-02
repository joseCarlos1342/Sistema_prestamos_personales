# Configuración de Backups Automáticos a Dropbox

## Configuración Inicial (Una sola vez)

### 1. En tu máquina local:

```bash
cd ~/Sistema_prestamos_personales

# Configura las variables de entorno
export DROPBOX_APP_KEY='tu_app_key'
export DROPBOX_APP_SECRET='tu_app_secret'

# Ejecuta el asistente de configuración
python scripts/backup_to_dropbox.py --setup
```

El asistente te guiará para:

1. Autorizar la app en tu navegador
2. Obtener el **refresh token** permanente

### 2. En PythonAnywhere:

En **Tasks**, añade esta tarea diaria (ej: 03:00 AM):

```bash
cd ~/Sistema_prestamos_personales && source venv/bin/activate && \
DROPBOX_APP_KEY='tu_app_key' \
DROPBOX_APP_SECRET='tu_app_secret' \
DROPBOX_REFRESH_TOKEN='tu_refresh_token' \
DATABASE_PATH='prestamos.db' \
python scripts/backup_to_dropbox.py
```

## Comandos Disponibles

```bash
# Ejecutar backup
python scripts/backup_to_dropbox.py

# Verificar conexión
python scripts/backup_to_dropbox.py --verify

# Configurar OAuth (obtener refresh token)
python scripts/backup_to_dropbox.py --setup
```

## Características

- **Refresh tokens**: Acceso permanente sin expiración
- **Compresión gzip**: Reduce tamaño ~80%
- **Rotación automática**: Mantiene 30 backups más recientes
- **Timestamps**: Nombre incluye fecha y hora exacta

## Recuperar Backup

1. Descargar archivo `.db.gz` de Dropbox (carpeta `/Apps/tu_app/backups/`)
2. Descomprimir: `gunzip prestamos_backup_2026-02-01.db.gz`
3. Reemplazar `prestamos.db` con el backup
