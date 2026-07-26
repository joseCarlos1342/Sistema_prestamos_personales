"""
Servicio de Backup a Dropbox con OAuth Refresh Tokens
======================================================
Realiza backups automáticos de la base de datos SQLite a Dropbox.
Soporta refresh tokens para acceso permanente sin expiración.

Uso:
    python scripts/backup_to_dropbox.py          # Ejecutar backup
    python scripts/backup_to_dropbox.py --verify # Solo verificar conexión
    python scripts/backup_to_dropbox.py --setup  # Configurar OAuth inicial
"""

import os
import sys
import json
import gzip
import shutil
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

# Agregar el directorio raíz al path para poder importar módulos del proyecto
# Esto es necesario porque daily_maintenance necesita importar config, secure_backup,
# etc.
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT_DIR))

try:
    from scripts.daily_maintenance import run_daily_maintenance
except ImportError:
    # Si falla la importación directa, intentar como módulo relativo (si se corre desde
    # root)
    try:
        from daily_maintenance import run_daily_maintenance
    except ImportError:
        print(
            "Advertencia: No se pudo importar daily_maintenance. El mantenimiento interno no se ejecutará."  # noqa: E501
        )
        run_daily_maintenance = None

import requests  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

# Cargar variables de entorno desde .env
# Usar ruta absoluta resuelta para evitar errores en cron/tasks
base_dir = Path(__file__).resolve().parent.parent
env_path = base_dir / ".env"
load_dotenv(dotenv_path=env_path)

# Configuración de logging
# Configuración de logging
log_dir = base_dir / "logs"
log_dir.mkdir(exist_ok=True)
log_file = log_dir / "backup.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)

# =====================================================================
# CONFIGURACIÓN
# =====================================================================

# Ruta a la base de datos (por defecto prestamos.db en el root)
DB_PATH = os.environ.get("DATABASE_PATH", str(base_dir / "database.sqlite"))

# Carpeta en Dropbox donde guardar backups
DROPBOX_BACKUP_FOLDER = "/backups"

# Número de backups a retener
MAX_BACKUPS = 30

# URLs de la API de Dropbox
DROPBOX_TOKEN_URL = "https://api.dropboxapi.com/oauth2/token"
DROPBOX_UPLOAD_URL = "https://content.dropboxapi.com/2/files/upload"
DROPBOX_LIST_URL = "https://api.dropboxapi.com/2/files/list_folder"
DROPBOX_DELETE_URL = "https://api.dropboxapi.com/2/files/delete_v2"
DROPBOX_ACCOUNT_URL = "https://api.dropboxapi.com/2/users/get_current_account"

# Cache del access token actual
_cached_access_token = None


# =====================================================================
# GESTIÓN DE TOKENS OAUTH
# =====================================================================


def obtener_access_token() -> Optional[str]:
    """
    Obtiene un access token válido usando el refresh token del .env.
    """
    global _cached_access_token

    # Si ya tenemos uno en esta ejecución, usarlo
    if _cached_access_token:
        return _cached_access_token

    # Leer variables frescas del entorno
    app_key = os.environ.get("DROPBOX_APP_KEY", "")
    app_secret = os.environ.get("DROPBOX_APP_SECRET", "")
    refresh_token = os.environ.get("DROPBOX_REFRESH_TOKEN", "")

    # Verificar que tenemos las credenciales para refresh
    if not all([app_key, app_secret, refresh_token]):
        logger.error("ERROR: Faltan credenciales en el .env.")
        logger.error(
            "Asegúrate de tener DROPBOX_APP_KEY, DROPBOX_APP_SECRET y DROPBOX_REFRESH_TOKEN configurados."  # noqa: E501
        )
        return None

    # Obtener nuevo access token usando refresh token
    try:
        response = requests.post(
            DROPBOX_TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": app_key,
                "client_secret": app_secret,
            },
            timeout=30,
        )

        if response.status_code == 200:
            data = response.json()
            _cached_access_token = data.get("access_token")
            return _cached_access_token
        else:
            logger.error(f"Error al refrescar token: {response.status_code}")
            logger.error(response.text)
            return None

    except Exception as e:
        logger.error(f"Error de conexión al refrescar token: {e}")
        return None


def setup_oauth() -> bool:
    """Proceso interactivo para obtener el refresh token inicial."""
    app_key = os.environ.get("DROPBOX_APP_KEY", "")
    app_secret = os.environ.get("DROPBOX_APP_SECRET", "")

    if not app_key or not app_secret:
        print(
            "\n❌ Error: No se encontraron DROPBOX_APP_KEY o DROPBOX_APP_SECRET en el .env"  # noqa: E501
        )
        return False

    auth_url = (
        f"https://www.dropbox.com/oauth2/authorize"
        f"?client_id={app_key}"
        f"&response_type=code"
        f"&token_access_type=offline"
    )

    print("\n1. Abre esta URL:\n" + auth_url)
    auth_code = input("\n2. Pega el código aquí: ").strip()

    try:
        response = requests.post(
            DROPBOX_TOKEN_URL,
            data={
                "code": auth_code,
                "grant_type": "authorization_code",
                "client_id": app_key,
                "client_secret": app_secret,
            },
            timeout=30,
        )

        if response.status_code == 200:
            data = response.json()
            refresh_token = data.get("refresh_token")
            print(f"\n✅ REFRESH TOKEN obtenido:\n{refresh_token}")
            print("\nGuarda este valor en tu archivo .env como DROPBOX_REFRESH_TOKEN")
            return True
        else:
            print(f"❌ Error: {response.text}")
            return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


# =====================================================================
# FUNCIONES DE BACKUP
# =====================================================================


def comprimir_archivo(ruta_origen: str, ruta_destino: str) -> bool:
    try:
        with open(ruta_origen, "rb") as f_in:
            with gzip.open(ruta_destino, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)
        return True
    except Exception as e:
        logger.error(f"Error al comprimir: {e}")
        return False


def subir_a_dropbox(archivo_local: str, ruta_dropbox: str) -> bool:
    access_token = obtener_access_token()
    if not access_token:
        return False

    try:
        with open(archivo_local, "rb") as f:
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Dropbox-API-Arg": json.dumps(
                    {"path": ruta_dropbox, "mode": "overwrite"}
                ),
                "Content-Type": "application/octet-stream",
            }
            response = requests.post(
                DROPBOX_UPLOAD_URL, headers=headers, data=f.read(), timeout=300
            )
            return response.status_code == 200
    except Exception as e:
        logger.error(f"Error al subir: {e}")
        return False


def realizar_backup() -> bool:
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_backup = f"backup_prestamos_{timestamp}.sqlite.gz"
        archivo_gz = base_dir / nombre_backup

        # 0. Ejecutar mantenimiento interno (Backup seguro local, Optimización,
        # Limpieza)
        if run_daily_maintenance:
            logger.info("🔧 Ejecutando tareas de mantenimiento interno...")
            try:
                run_daily_maintenance()
            except Exception as e:
                logger.error(f"⚠️ Error en mantenimiento interno: {e}")
                logger.info(
                    "Continuando con el backup a Dropbox pese al error interno..."
                )

        # 1. Realizar backup comprimido para Dropbox
        if not comprimir_archivo(DB_PATH, str(archivo_gz)):
            return False
        if not subir_a_dropbox(
            str(archivo_gz), f"{DROPBOX_BACKUP_FOLDER}/{nombre_backup}"
        ):
            return False
        logger.info("✅ Backup completado exitosamente.")
        return True
    finally:
        if archivo_gz.exists():
            archivo_gz.unlink()


def verificar_conexion() -> bool:
    access_token = obtener_access_token()
    if not access_token:
        return False
    response = requests.post(
        DROPBOX_ACCOUNT_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=10,
    )
    if response.status_code == 200:
        logger.info(f"✅ Conexión exitosa a Dropbox ({response.json().get('email')})")
        return True
    return False


if __name__ == "__main__":
    if "--verify" in sys.argv:
        verificar_conexion()
    elif "--setup" in sys.argv:
        setup_oauth()
    else:
        realizar_backup()
