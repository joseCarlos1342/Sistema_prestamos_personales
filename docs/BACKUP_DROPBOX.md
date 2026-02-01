# Configuración de Backups Automáticos a Dropbox

## Requisitos

- Cuenta de Dropbox con App configurada
- Token de acceso con permiso `files.content.write`

## Pasos para configurar en PythonAnywhere

### 1. Configurar Variables de Entorno

En PythonAnywhere, ve a **Web** > **WSGI configuration file** y añade al principio:

```python
import os
os.environ['DROPBOX_ACCESS_TOKEN'] = 'tu_token_aquí'
os.environ['DATABASE_PATH'] = '/home/josecarlos7042/Sistema_prestamos_personales/prestamos.db'
```

### 2. Crear Tarea Programada

1. Ve a **Tasks** en PythonAnywhere
2. Añade una nueva tarea diaria a las 03:00 AM:

```bash
cd /home/josecarlos7042/Sistema_prestamos_personales && \
    source venv/bin/activate && \
    DROPBOX_ACCESS_TOKEN='tu_token' \
    DATABASE_PATH='prestamos.db' \
    python scripts/backup_to_dropbox.py
```

### 3. Verificar Funcionamiento

Ejecutar manualmente primero:

```bash
cd ~/Sistema_prestamos_personales
source venv/bin/activate
export DROPBOX_ACCESS_TOKEN='tu_token'
export DATABASE_PATH='prestamos.db'
python scripts/backup_to_dropbox.py --verify  # Solo verifica conexión
python scripts/backup_to_dropbox.py           # Ejecuta backup
```

## Características

- **Compresión gzip**: Reduce tamaño ~80%
- **Rotación automática**: Mantiene 30 backups más recientes
- **Timestamps**: Nombre incluye fecha y hora exacta
- **Logs detallados**: Muestra progreso y errores

## Recuperar Backup

1. Descargar archivo `.db.gz` de Dropbox
2. Descomprimir: `gunzip prestamos_backup_2026-02-01.db.gz`
3. Reemplazar `prestamos.db` con el backup
