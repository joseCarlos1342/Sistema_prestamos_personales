"""
Sistema de Logs Seguros con Cifrado
Proporciona logging cifrado para información sensible.
"""

import os
import json
import gzip
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64


class SecureLogger:
    """Logger que cifra automáticamente logs sensibles."""

    def __init__(
        self, log_directory: str = "logs", encryption_key: Optional[str] = None
    ):
        """
        Inicializa el logger seguro.

        Args:
            log_directory: Directorio donde almacenar logs
            encryption_key: Clave de cifrado (si no se proporciona, se genera)
        """
        self.log_directory = log_directory
        self.encryption_key = encryption_key or self._get_or_create_key()
        self.fernet = self._setup_encryption()

        # Crear directorio de logs si no existe
        os.makedirs(log_directory, exist_ok=True)

    def _get_or_create_key(self) -> str:
        """Obtiene o crea una clave de cifrado."""
        key_file = os.path.join(self.log_directory, ".log_key")

        if os.path.exists(key_file):
            try:
                with open(key_file, "rb") as f:
                    return f.read().decode()
            except Exception:
                pass

        # Generar nueva clave basada en SECRET_KEY del app
        try:
            from flask import current_app

            app_secret = current_app.config.get(
                "SECRET_KEY", "default-key-change-in-production"
            )
        except Exception:
            app_secret = os.environ.get(
                "SECRET_KEY", "default-key-change-in-production"
            )

        # Derivar clave de cifrado usando PBKDF2
        salt = b"prestamos_security_log_salt_2024"
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(app_secret.encode()))

        # Guardar clave para uso futuro
        try:
            with open(key_file, "wb") as f:
                f.write(key)
            os.chmod(key_file, 0o600)  # Solo lectura/escritura para el propietario
        except Exception:
            pass  # No fallar si no se puede guardar

        return key.decode()

    def _setup_encryption(self) -> Fernet:
        """Configura el sistema de cifrado."""
        return Fernet(self.encryption_key.encode())

    def log_security_event(
        self,
        event_type: str,
        user_id: str = None,
        ip_address: str = None,
        user_agent: str = None,
        success: bool = True,
        details: str = None,
        sensitive_data: Dict[str, Any] = None,
    ) -> bool:
        """
        Registra un evento de seguridad de forma cifrada.

        Args:
            event_type: Tipo de evento (login, password_change, etc.)
            user_id: ID del usuario involucrado
            ip_address: Dirección IP del cliente
            user_agent: User agent del navegador
            success: Si el evento fue exitoso
            details: Detalles adicionales del evento
            sensitive_data: Datos sensibles que requieren cifrado

        Returns:
            True si el log se guardó exitosamente
        """
        try:
            timestamp = datetime.now(timezone.utc).isoformat()

            # Datos básicos (no cifrados)
            log_entry = {
                "timestamp": timestamp,
                "event_type": event_type,
                "user_id": user_id,
                "ip_address": ip_address,
                "success": success,
                "details": details,
            }

            # Datos sensibles (cifrados)
            if sensitive_data:
                encrypted_data = self._encrypt_data(sensitive_data)
                log_entry["encrypted_payload"] = encrypted_data

            # Datos del navegador (potencialmente identificables)
            if user_agent:
                encrypted_ua = self._encrypt_data({"user_agent": user_agent})
                log_entry["encrypted_user_agent"] = encrypted_ua

            # Guardar en archivo mensual comprimido
            log_file = self._get_log_file(timestamp)
            self._append_to_log_file(log_file, log_entry)

            return True

        except Exception as e:
            # Fallback a log no cifrado para debug
            self._emergency_log(f"Error en SecureLogger: {e}, Event: {event_type}")
            return False

    def _encrypt_data(self, data: Dict[str, Any]) -> str:
        """Cifra datos sensibles."""
        json_data = json.dumps(data, separators=(",", ":")).encode()
        encrypted = self.fernet.encrypt(json_data)
        return base64.urlsafe_b64encode(encrypted).decode()

    def _decrypt_data(self, encrypted_data: str) -> Dict[str, Any]:
        """Descifra datos sensibles."""
        encrypted_bytes = base64.urlsafe_b64decode(encrypted_data.encode())
        decrypted = self.fernet.decrypt(encrypted_bytes)
        return json.loads(decrypted.decode())

    def _get_log_file(self, timestamp: str) -> str:
        """Determina el archivo de log basado en la fecha."""
        date_part = timestamp[:7]  # YYYY-MM
        return os.path.join(self.log_directory, f"security_{date_part}.log.gz")

    def _append_to_log_file(self, log_file: str, log_entry: Dict[str, Any]) -> None:
        """Agrega entrada al archivo de log comprimido."""
        log_line = json.dumps(log_entry, separators=(",", ":")) + "\n"

        # Leer contenido existente si el archivo existe
        existing_content = b""
        if os.path.exists(log_file):
            with gzip.open(log_file, "rb") as f:
                existing_content = f.read()

        # Escribir contenido actualizado
        with gzip.open(log_file, "wb") as f:
            f.write(existing_content)
            f.write(log_line.encode("utf-8"))

    def _emergency_log(self, message: str) -> None:
        """Log de emergencia sin cifrado para errores críticos."""
        try:
            emergency_file = os.path.join(self.log_directory, "emergency.log")
            with open(emergency_file, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now().isoformat()}: {message}\n")
        except Exception:
            pass  # Fallar silenciosamente si no se puede escribir

    def read_security_logs(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        event_type: Optional[str] = None,
        decrypt_sensitive: bool = False,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Lee logs de seguridad con filtros opcionales.

        Args:
            start_date: Fecha de inicio (YYYY-MM-DD)
            end_date: Fecha de fin (YYYY-MM-DD)
            event_type: Filtrar por tipo de evento
            decrypt_sensitive: Si descifrar datos sensibles
            limit: Máximo número de logs a retornar

        Returns:
            Lista de logs ordenados por fecha (más recientes primero)
        """
        logs = []

        try:
            # Obtener archivos de log en el rango de fechas
            log_files = self._get_log_files_in_range(start_date, end_date)

            for log_file in log_files:
                if not os.path.exists(log_file):
                    continue

                try:
                    with gzip.open(log_file, "rt", encoding="utf-8") as f:
                        for line in f:
                            if not line.strip():
                                continue

                            log_entry = json.loads(line.strip())

                            # Filtrar por tipo de evento si se especifica
                            if event_type and log_entry.get("event_type") != event_type:
                                continue

                            # Descifrar datos sensibles si se solicita
                            if decrypt_sensitive:
                                log_entry = self._decrypt_log_entry(log_entry)

                            logs.append(log_entry)

                            if len(logs) >= limit:
                                break

                except Exception as e:
                    self._emergency_log(f"Error reading log file {log_file}: {e}")

                if len(logs) >= limit:
                    break

            # Ordenar por timestamp (más recientes primero)
            logs.sort(key=lambda x: x.get("timestamp", ""), reverse=True)

            return logs[:limit]

        except Exception as e:
            self._emergency_log(f"Error in read_security_logs: {e}")
            return []

    def _get_log_files_in_range(
        self, start_date: Optional[str], end_date: Optional[str]
    ) -> List[str]:
        """Obtiene archivos de log en un rango de fechas."""
        import glob

        log_pattern = os.path.join(self.log_directory, "security_*.log.gz")
        all_files = glob.glob(log_pattern)

        if not start_date and not end_date:
            return sorted(all_files, reverse=True)

        # Implementar filtrado por fechas si es necesario
        # Por simplicidad, retornar todos los archivos ordenados
        return sorted(all_files, reverse=True)

    def _decrypt_log_entry(self, log_entry: Dict[str, Any]) -> Dict[str, Any]:
        """Descifra campos sensibles de una entrada de log."""
        try:
            if "encrypted_payload" in log_entry:
                decrypted_payload = self._decrypt_data(log_entry["encrypted_payload"])
                log_entry.update(decrypted_payload)
                del log_entry["encrypted_payload"]

            if "encrypted_user_agent" in log_entry:
                decrypted_ua = self._decrypt_data(log_entry["encrypted_user_agent"])
                log_entry.update(decrypted_ua)
                del log_entry["encrypted_user_agent"]

        except Exception as e:
            log_entry["decryption_error"] = f"Error decrypting: {e}"

        return log_entry

    def get_log_statistics(self) -> Dict[str, Any]:
        """Obtiene estadísticas de logs de seguridad."""
        try:
            import glob

            log_files = glob.glob(os.path.join(self.log_directory, "security_*.log.gz"))

            stats = {
                "total_log_files": len(log_files),
                "total_size_bytes": 0,
                "oldest_log": None,
                "newest_log": None,
                "events_by_type": {},
                "recent_events": [],
            }

            # Obtener eventos recientes para estadísticas
            recent_logs = self.read_security_logs(limit=1000, decrypt_sensitive=False)

            for log in recent_logs:
                event_type = log.get("event_type", "unknown")
                stats["events_by_type"][event_type] = (
                    stats["events_by_type"].get(event_type, 0) + 1
                )

            # Calcular tamaño total
            for log_file in log_files:
                try:
                    stats["total_size_bytes"] += os.path.getsize(log_file)
                except Exception:
                    pass

            stats["total_size_mb"] = round(stats["total_size_bytes"] / (1024 * 1024), 2)

            return stats

        except Exception as e:
            self._emergency_log(f"Error in get_log_statistics: {e}")
            return {"error": str(e)}


# Instancia global del logger seguro
secure_logger = None


def init_secure_logger(app):
    """Inicializa el logger seguro."""
    global secure_logger
    try:
        log_dir = os.path.join(os.path.dirname(__file__), "logs")
        secure_logger = SecureLogger(log_directory=log_dir)
        print(f"[INFO] Logger seguro inicializado en: {log_dir}")
        return secure_logger
    except Exception as e:
        print(f"[ERROR] Error inicializando logger seguro: {e}")
        return None


def get_secure_logger():
    """Obtiene la instancia del logger seguro."""
    return secure_logger
