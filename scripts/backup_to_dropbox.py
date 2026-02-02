"""
Servicio de Backup a Dropbox con OAuth Refresh Tokens
======================================================
Realiza backups automáticos de la base de datos SQLite a Dropbox.
Soporta refresh tokens para acceso permanente sin expiración.

Uso:
    python -m scripts.backup_to_dropbox          # Ejecutar backup
    python -m scripts.backup_to_dropbox --verify # Solo verificar conexión
    python -m scripts.backup_to_dropbox --setup  # Configurar OAuth inicial

Configuración (variables de entorno):
    DROPBOX_APP_KEY       - App Key de la aplicación
    DROPBOX_APP_SECRET    - App Secret de la aplicación  
    DROPBOX_REFRESH_TOKEN - Refresh token (obtenido con --setup)
    DATABASE_PATH         - Ruta a la base de datos SQLite
"""

import os
import sys
import json
import gzip
import shutil
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import requests
from dotenv import load_dotenv

# Cargar variables de entorno desde .env si existe
load_dotenv()

# Configuración de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# =====================================================================
# CONFIGURACIÓN
# =====================================================================

# Ruta a la base de datos
DB_PATH = os.environ.get(
    "DATABASE_PATH",
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "prestamos.db")
)

# Credenciales de Dropbox OAuth
DROPBOX_APP_KEY = os.environ.get("DROPBOX_APP_KEY", "")
DROPBOX_APP_SECRET = os.environ.get("DROPBOX_APP_SECRET", "")
DROPBOX_REFRESH_TOKEN = os.environ.get("DROPBOX_REFRESH_TOKEN", "")

# También soportar access token directo (para compatibilidad)
DROPBOX_ACCESS_TOKEN = os.environ.get("DROPBOX_ACCESS_TOKEN", "")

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
    Obtiene un access token válido usando el refresh token.
    Si hay un access token configurado directamente, lo usa.
    
    Returns:
        Access token válido o None si falla
    """
    global _cached_access_token
    
    # Si hay access token directo, usarlo
    if DROPBOX_ACCESS_TOKEN:
        return DROPBOX_ACCESS_TOKEN
    
    # Verificar que tenemos las credenciales para refresh
    if not all([DROPBOX_APP_KEY, DROPBOX_APP_SECRET, DROPBOX_REFRESH_TOKEN]):
        logger.error("Faltan credenciales OAuth. Configura DROPBOX_APP_KEY, DROPBOX_APP_SECRET y DROPBOX_REFRESH_TOKEN")
        return None
    
    # Obtener nuevo access token usando refresh token
    try:
        response = requests.post(
            DROPBOX_TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": DROPBOX_REFRESH_TOKEN,
                "client_id": DROPBOX_APP_KEY,
                "client_secret": DROPBOX_APP_SECRET,
            },
            timeout=30
        )
        
        if response.status_code == 200:
            data = response.json()
            _cached_access_token = data.get("access_token")
            expires_in = data.get("expires_in", 0)
            logger.info(f"Access token obtenido (expira en {expires_in // 3600}h)")
            return _cached_access_token
        else:
            logger.error(f"Error al refrescar token: {response.status_code}")
            logger.error(response.text)
            return None
            
    except Exception as e:
        logger.error(f"Error de conexión al refrescar token: {e}")
        return None


def setup_oauth() -> bool:
    """
    Proceso interactivo para obtener el refresh token inicial.
    Guía al usuario a través del flujo OAuth.
    """
    if not DROPBOX_APP_KEY or not DROPBOX_APP_SECRET:
        print("\n" + "=" * 60)
        print("CONFIGURACIÓN OAUTH DE DROPBOX")
        print("=" * 60)
        print("\nNecesitas el App Key y App Secret de tu app de Dropbox.")
        print("Los encuentras en: https://www.dropbox.com/developers/apps")
        print("\nConfigura estas variables de entorno primero:")
        print("  export DROPBOX_APP_KEY='tu_app_key'")
        print("  export DROPBOX_APP_SECRET='tu_app_secret'")
        return False
    
    print("\n" + "=" * 60)
    print("PASO 1: Autorizar la aplicación")
    print("=" * 60)
    
    # Construir URL de autorización
    auth_url = (
        f"https://www.dropbox.com/oauth2/authorize"
        f"?client_id={DROPBOX_APP_KEY}"
        f"&response_type=code"
        f"&token_access_type=offline"
    )
    
    print(f"\n1. Abre esta URL en tu navegador:\n")
    print(f"   {auth_url}")
    print("\n2. Autoriza la aplicación")
    print("3. Copia el código de autorización que te dará Dropbox")
    
    auth_code = input("\nPega el código de autorización aquí: ").strip()
    
    if not auth_code:
        print("❌ Código vacío. Abortando.")
        return False
    
    print("\n" + "=" * 60)
    print("PASO 2: Obteniendo tokens...")
    print("=" * 60)
    
    try:
        response = requests.post(
            DROPBOX_TOKEN_URL,
            data={
                "code": auth_code,
                "grant_type": "authorization_code",
                "client_id": DROPBOX_APP_KEY,
                "client_secret": DROPBOX_APP_SECRET,
            },
            timeout=30
        )
        
        if response.status_code == 200:
            data = response.json()
            refresh_token = data.get("refresh_token")
            access_token = data.get("access_token")
            
            print("\n✅ ¡Tokens obtenidos exitosamente!")
            print("\n" + "=" * 60)
            print("CONFIGURACIÓN PARA PYTHONANYWHERE")
            print("=" * 60)
            print("\nAñade estas líneas a tu Scheduled Task:\n")
            print(f"export DROPBOX_APP_KEY='{DROPBOX_APP_KEY}'")
            print(f"export DROPBOX_APP_SECRET='{DROPBOX_APP_SECRET}'")
            print(f"export DROPBOX_REFRESH_TOKEN='{refresh_token}'")
            print("\n⚠️  GUARDA ESTOS VALORES EN UN LUGAR SEGURO")
            print("    El refresh token NO expira y permite acceso a tu Dropbox.")
            
            # Guardar en archivo local para referencia
            config_path = Path(__file__).parent.parent / ".dropbox_config"
            with open(config_path, "w") as f:
                f.write(f"DROPBOX_APP_KEY={DROPBOX_APP_KEY}\n")
                f.write(f"DROPBOX_APP_SECRET={DROPBOX_APP_SECRET}\n")
                f.write(f"DROPBOX_REFRESH_TOKEN={refresh_token}\n")
            print(f"\n📝 Configuración guardada en: {config_path}")
            print("   (Añade este archivo a .gitignore)")
            
            return True
        else:
            print(f"\n❌ Error al obtener tokens: {response.status_code}")
            print(response.text)
            return False
            
    except Exception as e:
        print(f"\n❌ Error de conexión: {e}")
        return False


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
    Sube un archivo a Dropbox usando la API HTTP.
    Obtiene automáticamente un access token válido.
    """
    access_token = obtener_access_token()
    if not access_token:
        return False
    
    try:
        with open(archivo_local, 'rb') as f:
            contenido = f.read()
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Dropbox-API-Arg": f'{{"path": "{ruta_dropbox}", "mode": "overwrite", "autorename": false, "mute": false}}',
            "Content-Type": "application/octet-stream"
        }
        
        response = requests.post(
            DROPBOX_UPLOAD_URL,
            headers=headers,
            data=contenido,
            timeout=300
        )
        
        if response.status_code == 200:
            result = response.json()
            logger.info(f"Backup subido a Dropbox: {result.get('path_display', ruta_dropbox)}")
            logger.info(f"Tamaño: {result.get('size', 0):,} bytes")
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
    access_token = obtener_access_token()
    if not access_token:
        return []
    
    try:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        data = {
            "path": DROPBOX_BACKUP_FOLDER,
            "recursive": False,
            "include_deleted": False,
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
            backups = [
                e for e in entries 
                if e.get(".tag") == "file" and e.get("name", "").endswith(".db.gz")
            ]
            backups.sort(key=lambda x: x.get("server_modified", ""))
            return backups
        elif response.status_code == 409:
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
    access_token = obtener_access_token()
    if not access_token:
        return False
    
    try:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        response = requests.post(
            DROPBOX_DELETE_URL,
            headers=headers,
            json={"path": ruta},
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
    """Elimina backups antiguos para mantener solo MAX_BACKUPS."""
    backups = listar_backups_dropbox()
    eliminados = 0
    
    if len(backups) > MAX_BACKUPS:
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
    1. Comprime la base de datos
    2. Sube a Dropbox
    3. Rota backups antiguos
    4. Limpia archivos temporales
    """
    logger.info("=" * 60)
    logger.info("Iniciando proceso de backup")
    logger.info("=" * 60)
    
    # Verificar base de datos
    if not os.path.exists(DB_PATH):
        logger.error(f"Base de datos no encontrada: {DB_PATH}")
        return False
    
    # Verificar credenciales
    if not (DROPBOX_ACCESS_TOKEN or (DROPBOX_APP_KEY and DROPBOX_APP_SECRET and DROPBOX_REFRESH_TOKEN)):
        logger.error("Credenciales de Dropbox no configuradas")
        logger.error("Ejecuta: python scripts/backup_to_dropbox.py --setup")
        return False
    
    # Crear nombre de archivo con timestamp
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    nombre_backup = f"prestamos_backup_{timestamp}.db.gz"
    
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
    """Verifica que las credenciales de Dropbox funcionan."""
    access_token = obtener_access_token()
    if not access_token:
        return False
    
    try:
        response = requests.post(
            DROPBOX_ACCOUNT_URL,
            headers={"Authorization": f"Bearer {access_token}"},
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
    if len(sys.argv) > 1:
        if sys.argv[1] == "--verify":
            success = verificar_conexion()
            sys.exit(0 if success else 1)
        elif sys.argv[1] == "--setup":
            success = setup_oauth()
            sys.exit(0 if success else 1)
        else:
            print(f"Uso: python {sys.argv[0]} [--verify|--setup]")
            sys.exit(1)
    else:
        success = realizar_backup()
        sys.exit(0 if success else 1)
