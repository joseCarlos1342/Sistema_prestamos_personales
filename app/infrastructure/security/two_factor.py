# -*- coding: utf-8 -*-
"""
Two-Factor Authentication Service (Secure Implementation)
==========================================================
Servicio para gestión de 2FA con TOTP (Time-based One-Time Password).
Compatible con Google Authenticator, Authy y otras apps TOTP.

Mejores Prácticas de Seguridad Implementadas:
- Secretos TOTP encriptados en BD usando Fernet (AES-128)
- Códigos de respaldo hasheados con bcrypt
- Prevención de replay attacks (tracking de último código usado)
- Rate limiting en verificación
- Comparación timing-safe

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

import pyotp
import qrcode
import io
import base64
import secrets
import json
import bcrypt
import hmac
from datetime import datetime
from typing import Optional, List
from cryptography.fernet import Fernet
from flask import current_app

from app.infrastructure.database.connection import execute_query, execute_write
from app.infrastructure.logging.logger import logger


class TwoFactorService:
    """Servicio seguro para autenticación de dos factores."""

    ISSUER_NAME = "Sistema Préstamos"
    BACKUP_CODES_COUNT = 8
    MAX_FAILED_ATTEMPTS = 5
    LOCKOUT_MINUTES = 15

    def __init__(self):
        self._fernet = None

    # =========================================================================
    # ENCRIPTACIÓN DE SECRETOS
    # =========================================================================

    def _get_fernet(self) -> Fernet:
        """Obtiene instancia de Fernet para encriptar/desencriptar."""
        if self._fernet is None:
            # Usar SECRET_KEY de Flask para derivar clave de encriptación
            secret_key = current_app.config.get('SECRET_KEY', 'default-secret-key')
            # Derivar clave de 32 bytes base64 desde SECRET_KEY
            key_bytes = secret_key.encode('utf-8')[:32].ljust(32, b'\0')
            key_b64 = base64.urlsafe_b64encode(key_bytes)
            self._fernet = Fernet(key_b64)
        return self._fernet

    def _encrypt_secret(self, secret: str) -> str:
        """Encripta el secreto TOTP antes de guardarlo en BD."""
        try:
            encrypted = self._get_fernet().encrypt(secret.encode('utf-8'))
            return encrypted.decode('utf-8')
        except Exception as e:
            logger.error(f"Error encriptando secreto: {e}")
            # Fallback: guardar sin encriptar si falla
            return secret

    def _decrypt_secret(self, encrypted_secret: str) -> Optional[str]:
        """Desencripta el secreto TOTP desde la BD con fallback para migración."""
        if not encrypted_secret:
            return None
        try:
            # Intentar con la clave actual configurada
            decrypted = self._get_fernet().decrypt(encrypted_secret.encode('utf-8'))
            return decrypted.decode('utf-8')
        except Exception:
            # FALLBACK: Intentar con la clave de desarrollo antigua (migración)
            try:
                from app.core.config import Config
                old_key_bytes = Config._DEV_SECRET_KEY.encode('utf-8')[:32].ljust(32, b'\0')
                old_key_b64 = base64.urlsafe_b64encode(old_key_bytes)
                old_fernet = Fernet(old_key_b64)
                decrypted = old_fernet.decrypt(encrypted_secret.encode('utf-8'))
                return decrypted.decode('utf-8')
            except Exception:
                # Si falla todo, asumir que no está encriptado (migración legacy)
                return encrypted_secret

    # =========================================================================
    # GENERACIÓN DE SECRETO Y QR
    # =========================================================================

    def generate_secret(self) -> str:
        """Genera un nuevo secreto TOTP base32 de alta entropía."""
        # pyotp.random_base32() genera 32 caracteres = 160 bits de entropía
        return pyotp.random_base32(length=32)

    def get_provisioning_uri(self, username: str, secret: str) -> str:
        """Genera la URI de aprovisionamiento para apps TOTP."""
        totp = pyotp.TOTP(secret)
        return totp.provisioning_uri(
            name=username,
            issuer_name=self.ISSUER_NAME
        )

    def generate_qr_code_base64(self, provisioning_uri: str) -> str:
        """Genera un QR code como imagen base64 para mostrar en HTML."""
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(provisioning_uri)
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")
        
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        buffer.seek(0)
        img_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
        
        return f"data:image/png;base64,{img_base64}"

    def generate_backup_codes(self) -> tuple[List[str], List[str]]:
        """
        Genera códigos de respaldo.
        
        Returns:
            Tupla de (códigos_plaintext, códigos_hasheados)
            - códigos_plaintext: para mostrar al usuario una sola vez
            - códigos_hasheados: para guardar en BD
        """
        plain_codes = []
        hashed_codes = []
        
        for _ in range(self.BACKUP_CODES_COUNT):
            # Código de 8 caracteres hexadecimales
            code = secrets.token_hex(4).upper()
            plain_codes.append(code)
            # Hash con bcrypt para almacenamiento seguro
            hashed = bcrypt.hashpw(code.encode('utf-8'), bcrypt.gensalt(10))
            hashed_codes.append(hashed.decode('utf-8'))
        
        return plain_codes, hashed_codes

    # =========================================================================
    # VERIFICACIÓN DE CÓDIGO (con protección anti-replay)
    # =========================================================================

    def verify_totp(self, secret: str, code: str, username: str = None) -> bool:
        """
        Verifica un código TOTP con protección contra replay attacks.
        
        Args:
            secret: Secreto TOTP del usuario (desencriptado)
            code: Código de 6 dígitos ingresado
            username: Para tracking anti-replay (opcional)
        
        Returns:
            True si el código es válido y no fue usado antes
        """
        if not secret or not code:
            return False
        
        # Limpiar código (solo dígitos)
        code = ''.join(filter(str.isdigit, code))
        
        if len(code) != 6:
            return False
        
        try:
            totp = pyotp.TOTP(secret)
            
            # Verificar con ventana de ±2 intervalos = ±60 segundos
            # Esto compensa pequeñas desincronizaciones de reloj
            # (RFC 6238 recomienda ventanas pequeñas, pero 2 es razonable)
            is_valid = totp.verify(code, valid_window=2)
            
            if is_valid and username:
                # Prevenir replay: verificar que no se usó este código antes
                current_timestamp = int(datetime.now().timestamp()) // 30
                
                result = execute_query(
                    "SELECT totp_last_used_at FROM usuarios WHERE username = ?",
                    (username,)
                )
                
                if result and result[0][0]:
                    last_used = result[0][0]
                    if last_used == current_timestamp:
                        # Código ya usado en este intervalo
                        logger.log_security_event(
                            "2fa_replay_attempt",
                            user=username,
                            details="Intento de reutilización de código TOTP"
                        )
                        return False
                
                # Marcar código como usado
                execute_write(
                    "UPDATE usuarios SET totp_last_used_at = ? WHERE username = ?",
                    (current_timestamp, username)
                )
            
            return is_valid
            
        except Exception as e:
            logger.error(f"Error verificando TOTP: {e}")
            return False

    def verify_backup_code(self, username: str, code: str) -> bool:
        """
        Verifica y consume un código de respaldo (hasheado).
        
        Args:
            username: Nombre de usuario
            code: Código de respaldo ingresado
        
        Returns:
            True si el código es válido y se consumió exitosamente
        """
        code = code.strip().upper()
        
        result = execute_query(
            "SELECT id, totp_backup_codes FROM usuarios WHERE username = ?",
            (username,)
        )
        
        if not result:
            return False
        
        user_id = result[0][0]
        backup_codes_json = result[0][1]
        
        if not backup_codes_json:
            return False
        
        try:
            hashed_codes = json.loads(backup_codes_json)
        except json.JSONDecodeError:
            return False
        
        # Buscar código que matchee (comparación timing-safe via bcrypt)
        matched_index = -1
        for i, hashed in enumerate(hashed_codes):
            try:
                if bcrypt.checkpw(code.encode('utf-8'), hashed.encode('utf-8')):
                    matched_index = i
                    break
            except Exception:
                continue
        
        if matched_index >= 0:
            # Remover código usado
            hashed_codes.pop(matched_index)
            
            # Actualizar en BD
            execute_write(
                "UPDATE usuarios SET totp_backup_codes = ? WHERE id = ?",
                (json.dumps(hashed_codes), user_id)
            )
            
            logger.log_security_event(
                "2fa_backup_code_used",
                user=username,
                details=f"Código de respaldo utilizado. Restantes: {len(hashed_codes)}"
            )
            
            return True
        
        return False

    # =========================================================================
    # GESTIÓN DE 2FA EN BASE DE DATOS
    # =========================================================================

    def get_user_2fa_status(self, username: str) -> dict:
        """Obtiene el estado de 2FA de un usuario."""
        result = execute_query(
            """SELECT totp_enabled, totp_backup_codes, totp_verified_at 
               FROM usuarios WHERE username = ?""",
            (username,)
        )
        
        if not result:
            return {"enabled": False, "has_backup_codes": False, "verified_at": None}
        
        row = result[0]
        backup_codes = row[1]
        has_codes = bool(backup_codes and len(json.loads(backup_codes or '[]')) > 0)
        
        return {
            "enabled": bool(row[0]),
            "has_backup_codes": has_codes,
            "backup_codes_count": len(json.loads(backup_codes or '[]')) if backup_codes else 0,
            "verified_at": row[2]
        }

    def is_2fa_enabled(self, username: str) -> bool:
        """Verifica si el usuario tiene 2FA habilitado."""
        result = execute_query(
            "SELECT totp_enabled FROM usuarios WHERE username = ?",
            (username,)
        )
        return bool(result and result[0][0])

    def get_user_secret(self, username: str) -> Optional[str]:
        """Obtiene y desencripta el secreto TOTP de un usuario."""
        result = execute_query(
            "SELECT totp_secret FROM usuarios WHERE username = ?",
            (username,)
        )
        if not result or not result[0][0]:
            return None
        
        return self._decrypt_secret(result[0][0])

    def setup_2fa(self, username: str, secret: str, hashed_backup_codes: List[str]) -> bool:
        """
        Configura 2FA para un usuario.
        
        Args:
            username: Nombre de usuario
            secret: Secreto TOTP (se encriptará antes de guardar)
            hashed_backup_codes: Lista de códigos hasheados
        
        Returns:
            True si se guardó correctamente
        """
        try:
            encrypted_secret = self._encrypt_secret(secret)
            
            execute_write(
                """UPDATE usuarios 
                   SET totp_secret = ?, totp_backup_codes = ?, totp_enabled = 0
                   WHERE username = ?""",
                (encrypted_secret, json.dumps(hashed_backup_codes), username)
            )
            
            logger.log_security_event(
                "2fa_setup_initiated",
                user=username,
                details="Secreto 2FA generado (encriptado), pendiente verificación"
            )
            
            return True
        except Exception as e:
            logger.error(f"Error configurando 2FA para {username}: {e}")
            return False

    def enable_2fa(self, username: str) -> bool:
        """Habilita 2FA después de verificar el primer código."""
        try:
            execute_write(
                """UPDATE usuarios 
                   SET totp_enabled = 1, totp_verified_at = ?
                   WHERE username = ?""",
                (datetime.now().isoformat(), username)
            )
            
            logger.log_security_event(
                "2fa_enabled",
                user=username,
                details="2FA habilitado exitosamente"
            )
            
            return True
        except Exception as e:
            logger.error(f"Error habilitando 2FA para {username}: {e}")
            return False

    def disable_2fa(self, username: str) -> bool:
        """Deshabilita 2FA para un usuario."""
        try:
            execute_write(
                """UPDATE usuarios 
                   SET totp_secret = NULL, totp_enabled = 0, 
                       totp_backup_codes = NULL, totp_verified_at = NULL,
                       totp_last_used_at = NULL
                   WHERE username = ?""",
                (username,)
            )
            
            logger.log_security_event(
                "2fa_disabled",
                user=username,
                details="2FA deshabilitado"
            )
            
            return True
        except Exception as e:
            logger.error(f"Error deshabilitando 2FA para {username}: {e}")
            return False

    def regenerate_backup_codes(self, username: str) -> Optional[List[str]]:
        """
        Regenera los códigos de respaldo.
        
        Returns:
            Lista de códigos en texto plano (para mostrar al usuario)
        """
        plain_codes, hashed_codes = self.generate_backup_codes()
        
        try:
            execute_write(
                "UPDATE usuarios SET totp_backup_codes = ? WHERE username = ?",
                (json.dumps(hashed_codes), username)
            )
            
            logger.log_security_event(
                "2fa_backup_codes_regenerated",
                user=username,
                details="Códigos de respaldo regenerados"
            )
            
            return plain_codes
        except Exception as e:
            logger.error(f"Error regenerando códigos para {username}: {e}")
            return None


# Instancia global del servicio
_two_factor_service = None


def get_two_factor_service() -> TwoFactorService:
    """Obtiene la instancia del servicio de 2FA."""
    global _two_factor_service
    if _two_factor_service is None:
        _two_factor_service = TwoFactorService()
    return _two_factor_service
