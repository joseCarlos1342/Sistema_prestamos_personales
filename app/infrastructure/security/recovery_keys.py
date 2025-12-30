# -*- coding: utf-8 -*-
"""
Sistema de Claves de Recuperación
=================================

Genera claves de recuperación seguras para permitir a los usuarios
resetear sus preguntas de seguridad sin servicios externos.

Formato de clave: XXXX-XXXX-XXXX-XXXX-XXXX (25 caracteres + guiones)
Se almacena el HASH de la clave, nunca el valor original.

Autor: Sistema de Gestión de Préstamos
Versión: 1.0.0
"""

import secrets
import string
import bcrypt
import logging
from datetime import datetime
from typing import Optional, Tuple

from app.infrastructure.database.connection import execute_query, execute_write

logger = logging.getLogger(__name__)


def generate_recovery_key() -> str:
    """
    Genera una clave de recuperación segura.
    
    Formato: XXXX-XXXX-XXXX-XXXX-XXXX
    Usa caracteres alfanuméricos en mayúsculas (sin caracteres confusos como 0/O, 1/I/L)
    
    Returns:
        Clave de recuperación en texto plano (para mostrar al usuario una sola vez)
    """
    # Caracteres seguros (sin 0, O, 1, I, L que pueden confundirse)
    safe_chars = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
    
    # Generar 5 grupos de 4 caracteres
    groups = []
    for _ in range(5):
        group = ''.join(secrets.choice(safe_chars) for _ in range(4))
        groups.append(group)
    
    return '-'.join(groups)


def hash_recovery_key(key: str) -> bytes:
    """
    Genera el hash de una clave de recuperación.
    
    Args:
        key: Clave de recuperación en texto plano
        
    Returns:
        Hash bcrypt de la clave
    """
    # Normalizar: eliminar guiones y convertir a mayúsculas
    normalized = key.replace('-', '').upper()
    return bcrypt.hashpw(normalized.encode('utf-8'), bcrypt.gensalt(12))


def verify_recovery_key(key: str, key_hash: bytes) -> bool:
    """
    Verifica si una clave de recuperación coincide con su hash.
    
    Args:
        key: Clave de recuperación proporcionada por el usuario
        key_hash: Hash almacenado en la base de datos
        
    Returns:
        True si la clave es correcta
    """
    try:
        normalized = key.replace('-', '').upper()
        return bcrypt.checkpw(normalized.encode('utf-8'), key_hash)
    except Exception:
        return False


def generate_and_save_recovery_key(user_id: int) -> Optional[str]:
    """
    Genera una nueva clave de recuperación y la guarda para un usuario.
    
    Args:
        user_id: ID del usuario
        
    Returns:
        Clave de recuperación en texto plano (mostrar al usuario una sola vez)
        None si hay error
    """
    try:
        # Generar clave
        recovery_key = generate_recovery_key()
        key_hash = hash_recovery_key(recovery_key)
        
        # Guardar hash en BD
        query = """
            UPDATE usuarios 
            SET recovery_key_hash = ?, recovery_key_created_at = ?
            WHERE id = ?
        """
        execute_write(query, (key_hash, datetime.now().isoformat(), user_id))
        
        logger.info(f"Clave de recuperación generada para usuario ID={user_id}")
        
        return recovery_key
    except Exception as e:
        logger.error(f"Error generando clave de recuperación: {e}")
        return None


def get_user_recovery_info(username: str) -> Optional[dict]:
    """
    Obtiene información de recuperación de un usuario.
    
    Returns:
        Diccionario con {user_id, has_recovery_key, recovery_key_created_at}
    """
    query = """
        SELECT id, recovery_key_hash, recovery_key_created_at 
        FROM usuarios 
        WHERE username = ?
    """
    row = execute_query(query, (username,), one=True)
    
    if not row:
        return None
    
    return {
        'user_id': row[0],
        'has_recovery_key': row[1] is not None,
        'recovery_key_created_at': row[2]
    }


def verify_and_use_recovery_key(username: str, key: str) -> Tuple[bool, str]:
    """
    Verifica una clave de recuperación y la invalida después de usarla.
    
    Args:
        username: Nombre de usuario
        key: Clave de recuperación proporcionada
        
    Returns:
        Tupla (success, message)
    """
    # Obtener info del usuario
    query = "SELECT id, recovery_key_hash FROM usuarios WHERE username = ?"
    row = execute_query(query, (username,), one=True)
    
    if not row:
        return False, "Usuario no encontrado"
    
    user_id, key_hash = row[0], row[1]
    
    if not key_hash:
        return False, "Este usuario no tiene clave de recuperación configurada"
    
    # Verificar clave
    if not verify_recovery_key(key, key_hash):
        logger.warning(f"Intento fallido de uso de clave de recuperación para usuario: {username}")
        return False, "Clave de recuperación incorrecta"
    
    # Invalidar clave usada (se regenerará una nueva después del reset)
    invalidate_query = """
        UPDATE usuarios 
        SET recovery_key_hash = NULL, recovery_key_created_at = NULL
        WHERE id = ?
    """
    execute_write(invalidate_query, (user_id,))
    
    logger.info(f"Clave de recuperación usada exitosamente para usuario: {username}")
    
    return True, "Clave verificada correctamente"


def clear_security_questions(user_id: int) -> bool:
    """
    Elimina las preguntas de seguridad de un usuario.
    
    Args:
        user_id: ID del usuario
        
    Returns:
        True si se eliminaron correctamente
    """
    try:
        query = "DELETE FROM security_questions WHERE user_id = ?"
        execute_write(query, (user_id,))
        logger.info(f"Preguntas de seguridad eliminadas para usuario ID={user_id}")
        return True
    except Exception as e:
        logger.error(f"Error eliminando preguntas de seguridad: {e}")
        return False
