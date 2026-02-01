"""
Servicio de Backup a Dropbox
============================
Realiza backups automáticos de la base de datos SQLite a Dropbox.

Uso:
    python -m scripts.backup_to_dropbox

Configuración:
    Variable de entorno DROPBOX_ACCESS_TOKEN debe estar configurada.
"""

import os
import gzip
import shutil
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import requests

# Configuración de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# =====================================================================
# CONFIGURACIÓN
# =====================================================================

# Ruta a la base de datos (ajustar según entorno)
DB_PATH = os.environ.get(
    "DATABASE_PATH",
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "prestamos.db")
)

# Token de acceso de Dropbox
DROPBOX_ACCESS_TOKEN = os.environ.get("DROPBOX_ACCESS_TOKEN", "")

# Carpeta en Dropbox donde guardar backups
DROPBOX_BACKUP_FOLDER = "/backups"

# Número de backups a retener
MAX_BACKUPS = 30

# URL de la API de Dropbox
DROPBOX_UPLOAD_URL = "https://content.dropboxapi.com/2/files/upload"
DROPBOX_LIST_URL = "https://api.dropboxapi.com/2/files/list_folder"
DROPBOX_DELETE_URL = "https://api.dropboxapi.com/2/files/delete_v2"


# =====================================================================
# FUNCIONES DE BACKUP
# =====================================================================

def comprimir_archivo(ruta_origen: str, ruta_destino: str) -> bool:
    """Comprime un archivo usando gzip."""
    try:
        with open(ruta_origen, 'rb') as f_in:
            with gzip.open(ruta_destino, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
        logger.info(f"Archivo comprimido: {ruta_destino}")
        return True
    except Exception as e:
        logger.error(f"Error al comprimir: {e}")
        return False


def subir_a_dropbox(archivo_local: str, ruta_dropbox: str) -> bool:
    """
    Sube un archivo a Dropbox usando la API HTTP directa.
    
    Args:
        archivo_local: Ruta al archivo local a subir
        ruta_dropbox: Ruta de destino en Dropbox (ej: /backups/backup_2026-02-01.db.gz)
    
    Returns:
        True si se subió correctamente, False en caso contrario
    """
    if not DROPBOX_ACCESS_TOKEN:
        logger.error("DROPBOX_ACCESS_TOKEN no está configurado")
        return False
    
    try:
        with open(archivo_local, 'rb') as f:
            contenido = f.read()
        
        headers = {
            "Authorization": f"Bearer {DROPBOX_ACCESS_TOKEN}",
            "Dropbox-API-Arg": f'{{"path": "{ruta_dropbox}", "mode": "overwrite", "autorename": false, "mute": false}}',
            "Content-Type": "application/octet-stream"
        }
        
        response = requests.post(
            DROPBOX_UPLOAD_URL,
            headers=headers,
            data=contenido,
            timeout=300  # 5 minutos timeout
        )
        
        if response.status_code == 200:
            result = response.json()
            logger.info(f"Backup subido a Dropbox: {result.get('path_display', ruta_dropbox)}")
            logger.info(f"Tamaño: {result.get('size', 0)} bytes")
            return True
        else:
            logger.error(f"Error al subir a Dropbox: {response.status_code}")
            logger.error(response.text)
            return False
            
    except requests.exceptions.RequestException as e:
        logger.error(f"Error de conexión con Dropbox: {e}")
        return False
    except Exception as e:
        logger.error(f"Error inesperado al subir: {e}")
        return False


def listar_backups_dropbox() -> list:
    """Lista los backups existentes en Dropbox."""
    if not DROPBOX_ACCESS_TOKEN:
        return []
    
    try:
        headers = {
            "Authorization": f"Bearer {DROPBOX_ACCESS_TOKEN}",
            "Content-Type": "application/json"
        }
        
        data = {
            "path": DROPBOX_BACKUP_FOLDER,
            "recursive": False,
            "include_deleted": False,
            "include_has_explicit_shared_members": False,
            "include_mounted_folders": True
        }
        
        response = requests.post(
            DROPBOX_LIST_URL,
            headers=headers,
            json=data,
            timeout=30
        )
        
        if response.status_code == 200:
            result = response.json()
            entries = result.get("entries", [])
            # Filtrar solo archivos .db.gz y ordenar por fecha
            backups = [
                e for e in entries 
                if e.get(".tag") == "file" and e.get("name", "").endswith(".db.gz")
            ]
            backups.sort(key=lambda x: x.get("server_modified", ""))
            return backups
        elif response.status_code == 409:
            # Carpeta no existe, la crearemos al subir
            logger.info("Carpeta de backups no existe aún en Dropbox")
            return []
        else:
            logger.error(f"Error al listar backups: {response.status_code}")
            return []
            
    except Exception as e:
        logger.error(f"Error al listar backups: {e}")
        return []


def eliminar_backup_dropbox(ruta: str) -> bool:
    """Elimina un backup antiguo de Dropbox."""
    if not DROPBOX_ACCESS_TOKEN:
        return False
    
    try:
        headers = {
            "Authorization": f"Bearer {DROPBOX_ACCESS_TOKEN}",
            "Content-Type": "application/json"
        }
        
        data = {"path": ruta}
        
        response = requests.post(
            DROPBOX_DELETE_URL,
            headers=headers,
            json=data,
            timeout=30
        )
        
        if response.status_code == 200:
            logger.info(f"Backup antiguo eliminado: {ruta}")
            return True
        else:
            logger.warning(f"No se pudo eliminar {ruta}: {response.status_code}")
            return False
            
    except Exception as e:
        logger.error(f"Error al eliminar backup: {e}")
        return False


def rotar_backups() -> int:
    """
    Elimina backups antiguos para mantener solo MAX_BACKUPS.
    
    Returns:
        Número de backups eliminados
    """
    backups = listar_backups_dropbox()
    eliminados = 0
    
    if len(backups) > MAX_BACKUPS:
        # Eliminar los más antiguos
        backups_a_eliminar = backups[:len(backups) - MAX_BACKUPS]
        for backup in backups_a_eliminar:
            ruta = backup.get("path_display", backup.get("path_lower", ""))
            if ruta and eliminar_backup_dropbox(ruta):
                eliminados += 1
    
    if eliminados > 0:
        logger.info(f"Rotación completada: {eliminados} backups antiguos eliminados")
    
    return eliminados


def realizar_backup() -> bool:
    """
    Realiza el proceso completo de backup:
    1. Copia la base de datos
    2. Comprime con gzip
    3. Sube a Dropbox
    4. Rota backups antiguos
    5. Limpia archivos temporales
    
    Returns:
        True si el backup fue exitoso, False en caso contrario
    """
    logger.info("=" * 60)
    logger.info("Iniciando proceso de backup")
    logger.info("=" * 60)
    
    # Verificar que existe la base de datos
    if not os.path.exists(DB_PATH):
        logger.error(f"Base de datos no encontrada: {DB_PATH}")
        return False
    
    # Verificar token
    if not DROPBOX_ACCESS_TOKEN:
        logger.error("DROPBOX_ACCESS_TOKEN no configurado")
        return False
    
    # Crear nombre de archivo con timestamp
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    nombre_backup = f"prestamos_backup_{timestamp}.db.gz"
    
    # Rutas temporales
    temp_dir = Path("/tmp")
    archivo_gz = temp_dir / nombre_backup
    
    try:
        # 1. Comprimir base de datos
        logger.info(f"Comprimiendo base de datos: {DB_PATH}")
        if not comprimir_archivo(DB_PATH, str(archivo_gz)):
            return False
        
        # Mostrar tamaño
        tamaño_original = os.path.getsize(DB_PATH)
        tamaño_comprimido = os.path.getsize(archivo_gz)
        if tamaño_original > 0:
            ratio = (1 - tamaño_comprimido / tamaño_original) * 100
            logger.info(f"Compresión: {tamaño_original:,} → {tamaño_comprimido:,} bytes ({ratio:.1f}% reducción)")
        else:
            logger.warning("Base de datos vacía (0 bytes)")
        
        # 2. Subir a Dropbox
        ruta_dropbox = f"{DROPBOX_BACKUP_FOLDER}/{nombre_backup}"
        logger.info(f"Subiendo a Dropbox: {ruta_dropbox}")
        if not subir_a_dropbox(str(archivo_gz), ruta_dropbox):
            return False
        
        # 3. Rotar backups antiguos
        rotar_backups()
        
        logger.info("=" * 60)
        logger.info("✅ Backup completado exitosamente")
        logger.info("=" * 60)
        return True
        
    except Exception as e:
        logger.error(f"Error durante el backup: {e}")
        return False
        
    finally:
        # 4. Limpiar archivo temporal
        if archivo_gz.exists():
            archivo_gz.unlink()
            logger.info("Archivo temporal eliminado")


def verificar_conexion() -> bool:
    """Verifica que el token de Dropbox es válido."""
    if not DROPBOX_ACCESS_TOKEN:
        logger.error("DROPBOX_ACCESS_TOKEN no configurado")
        return False
    
    try:
        headers = {
            "Authorization": f"Bearer {DROPBOX_ACCESS_TOKEN}",
        }
        
        response = requests.post(
            "https://api.dropboxapi.com/2/users/get_current_account",
            headers=headers,
            timeout=10
        )
        
        if response.status_code == 200:
            data = response.json()
            email = data.get("email", "desconocido")
            logger.info(f"✅ Conexión exitosa. Cuenta: {email}")
            return True
        else:
            logger.error(f"Token inválido: {response.status_code} - {response.text}")
            return False
            
    except Exception as e:
        logger.error(f"Error de conexión: {e}")
        return False


# =====================================================================
# PUNTO DE ENTRADA
# =====================================================================

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--verify":
        # Solo verificar conexión
        success = verificar_conexion()
        sys.exit(0 if success else 1)
    else:
        # Realizar backup completo
        success = realizar_backup()
        sys.exit(0 if success else 1)
