"""
Sistema de Backup Seguro con Cifrado
Proporciona backup y restauración cifrados de la base de datos.
"""

import os
import json
import gzip
import shutil
import sqlite3
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64


class SecureBackupManager:
    """Gestor de backups seguros con cifrado."""

    def __init__(self, database_path: str, backup_directory: str = "secure_backups"):
        """
        Inicializa el gestor de backups seguros.

        Args:
            database_path: Ruta a la base de datos SQLite
            backup_directory: Directorio donde almacenar backups cifrados
        """
        self.database_path = database_path
        self.backup_directory = backup_directory
        self.encryption_key = self._get_or_create_backup_key()
        self.fernet = self._setup_encryption()

        # Crear directorio de backups si no existe
        os.makedirs(backup_directory, exist_ok=True)

    def _get_or_create_backup_key(self) -> str:
        """Obtiene o crea una clave de cifrado para backups."""
        key_file = os.path.join(self.backup_directory, ".backup_key")

        if os.path.exists(key_file):
            try:
                with open(key_file, "rb") as f:
                    return f.read().decode()
            except Exception:
                pass

        # Generar nueva clave basada en SECRET_KEY y contexto de backup
        try:
            from flask import current_app

            app_secret = current_app.config.get("SECRET_KEY", "default-backup-key")
        except Exception:
            app_secret = os.environ.get("SECRET_KEY", "default-backup-key")

        # Derivar clave específica para backups
        salt = b"prestamos_backup_salt_2024_secure"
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
            pass

        return key.decode()

    def _setup_encryption(self) -> Fernet:
        """Configura el sistema de cifrado."""
        return Fernet(self.encryption_key.encode())

    def create_secure_backup(
        self, include_metadata: bool = True, compression_level: int = 6
    ) -> Dict[str, Any]:
        """
        Crea un backup seguro y cifrado de la base de datos.

        Args:
            include_metadata: Si incluir metadatos del backup
            compression_level: Nivel de compresión (1-9, default 6)

        Returns:
            Diccionario con información del backup creado
        """
        try:
            timestamp = datetime.now(timezone.utc)
            backup_filename = (
                f"secure_backup_{timestamp.strftime('%Y%m%d_%H%M%S')}.db.enc"
            )
            backup_path = os.path.join(self.backup_directory, backup_filename)

            # Verificar que la base de datos existe
            if not os.path.exists(self.database_path):
                raise FileNotFoundError(
                    f"Base de datos no encontrada: {self.database_path}"
                )

            # Obtener información de la base de datos
            db_info = self._get_database_info()

            # Crear backup temporal sin cifrar
            temp_backup = f"{backup_path}.tmp"
            self._create_raw_backup(temp_backup)

            # Comprimir el backup
            compressed_backup = f"{temp_backup}.gz"
            with open(temp_backup, "rb") as f_in:
                with gzip.open(
                    compressed_backup, "wb", compresslevel=compression_level
                ) as f_out:
                    shutil.copyfileobj(f_in, f_out)

            # Cifrar el backup comprimido
            with open(compressed_backup, "rb") as f:
                compressed_data = f.read()

            encrypted_data = self.fernet.encrypt(compressed_data)

            # Guardar backup cifrado
            with open(backup_path, "wb") as f:
                f.write(encrypted_data)

            # Limpiar archivos temporales
            os.remove(temp_backup)
            os.remove(compressed_backup)

            # Crear metadata si se solicita
            metadata = {}
            if include_metadata:
                metadata = {
                    "created_at": timestamp.isoformat(),
                    "database_path": self.database_path,
                    "database_size": os.path.getsize(self.database_path),
                    "backup_size": os.path.getsize(backup_path),
                    "compression_level": compression_level,
                    "table_count": db_info.get("table_count", 0),
                    "record_count": db_info.get("record_count", 0),
                    "schema_version": db_info.get("schema_version", "unknown"),
                    "encryption_enabled": True,
                }

                metadata_file = backup_path + ".meta"
                with open(metadata_file, "w") as f:
                    json.dump(metadata, f, indent=2)

            return {
                "success": True,
                "backup_path": backup_path,
                "backup_filename": backup_filename,
                "size_bytes": os.path.getsize(backup_path),
                "metadata": metadata,
                "created_at": timestamp.isoformat(),
            }

        except Exception as e:
            # Limpiar archivos temporales en caso de error
            for temp_file in [f"{backup_path}.tmp", f"{backup_path}.tmp.gz"]:
                try:
                    if os.path.exists(temp_file):
                        os.remove(temp_file)
                except Exception:
                    pass

            return {
                "success": False,
                "error": str(e),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }

    def _create_raw_backup(self, backup_path: str) -> None:
        """Crea un backup sin cifrar de la base de datos."""
        source_conn = sqlite3.connect(self.database_path)
        backup_conn = sqlite3.connect(backup_path)

        try:
            # Usar la API de backup de SQLite para crear una copia consistente
            source_conn.backup(backup_conn)
        finally:
            source_conn.close()
            backup_conn.close()

    def _get_database_info(self) -> Dict[str, Any]:
        """Obtiene información sobre la base de datos."""
        try:
            conn = sqlite3.connect(self.database_path, timeout=10.0)
            cursor = conn.cursor()

            # Contar tablas
            cursor.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
            table_count = cursor.fetchone()[0]

            # Obtener conteos de registros por tabla
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = cursor.fetchall()

            total_records = 0
            for (table_name,) in tables:
                try:
                    # nosemgrep: python.lang.security.audit.hardcoded-sql-expression
                    # noqa: E501  # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
                    cursor.execute(f"SELECT COUNT(*) FROM `{table_name}`")
                    count = cursor.fetchone()[0]
                    total_records += count
                except Exception:
                    pass  # Ignorar errores en tablas específicas

            # Intentar obtener versión del schema (si existe)
            schema_version = "unknown"
            try:
                cursor.execute("PRAGMA user_version")
                version = cursor.fetchone()[0]
                if version > 0:
                    schema_version = str(version)
            except Exception:
                pass

            conn.close()

            return {
                "table_count": table_count,
                "record_count": total_records,
                "schema_version": schema_version,
            }

        except Exception as e:
            print(f"[WARNING] Error obteniendo info de BD: {e}")
            return {}

    def restore_secure_backup(
        self,
        backup_filename: str,
        target_path: Optional[str] = None,
        verify_integrity: bool = True,
    ) -> Dict[str, Any]:
        """
        Restaura una base de datos desde un backup cifrado.

        Args:
            backup_filename: Nombre del archivo de backup
            target_path: Ruta donde restaurar (opcional, usa original por defecto)
            verify_integrity: Si verificar la integridad tras restaurar

        Returns:
            Diccionario con información de la restauración
        """
        try:
            backup_path = os.path.join(self.backup_directory, backup_filename)

            if not os.path.exists(backup_path):
                raise FileNotFoundError(f"Backup no encontrado: {backup_path}")

            # Leer y descifrar backup
            with open(backup_path, "rb") as f:
                encrypted_data = f.read()

            try:
                compressed_data = self.fernet.decrypt(encrypted_data)
            except Exception as e:
                raise ValueError(f"Error descifrando backup (clave incorrecta?): {e}")

            # Descomprimir
            decompressed_data = gzip.decompress(compressed_data)

            # Determinar ruta de destino
            restore_path = target_path or self.database_path
            temp_restore_path = f"{restore_path}.restore_temp"

            # Escribir datos descomprimidos a archivo temporal
            with open(temp_restore_path, "wb") as f:
                f.write(decompressed_data)

            # Verificar integridad de la base de datos restaurada
            if verify_integrity:
                integrity_check = self._verify_database_integrity(temp_restore_path)
                if not integrity_check["valid"]:
                    os.remove(temp_restore_path)
                    raise ValueError(f"Backup corrupto: {integrity_check['error']}")

            # Reemplazar base de datos original con la restaurada
            if os.path.exists(restore_path):
                backup_original = f"{restore_path}.pre_restore_backup"
                shutil.move(restore_path, backup_original)

            shutil.move(temp_restore_path, restore_path)

            # Obtener información de la base de datos restaurada
            restored_info = self._get_database_info()

            return {
                "success": True,
                "restored_path": restore_path,
                "backup_filename": backup_filename,
                "restored_info": restored_info,
                "restored_at": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as e:
            # Limpiar archivo temporal si existe
            temp_restore_path = f"{target_path or self.database_path}.restore_temp"
            try:
                if os.path.exists(temp_restore_path):
                    os.remove(temp_restore_path)
            except Exception:
                pass

            return {
                "success": False,
                "error": str(e),
                "restored_at": datetime.now(timezone.utc).isoformat(),
            }

    def _verify_database_integrity(self, db_path: str) -> Dict[str, Any]:
        """Verifica la integridad de una base de datos."""
        try:
            conn = sqlite3.connect(db_path, timeout=10.0)
            cursor = conn.cursor()

            # Ejecutar PRAGMA integrity_check
            cursor.execute("PRAGMA integrity_check")
            result = cursor.fetchone()

            conn.close()

            is_valid = result and result[0] == "ok"

            return {
                "valid": is_valid,
                "result": result[0] if result else "No result",
                "error": (
                    None
                    if is_valid
                    else f"Integrity check failed: {result[0] if result else 'Unknown error'}"  # noqa: E501
                ),
            }

        except Exception as e:
            return {
                "valid": False,
                "result": None,
                "error": f"Error checking integrity: {str(e)}",
            }

    def list_secure_backups(self) -> List[Dict[str, Any]]:
        """Lista todos los backups seguros disponibles."""
        backups = []

        try:
            if not os.path.exists(self.backup_directory):
                return backups

            for filename in os.listdir(self.backup_directory):
                if filename.endswith(".db.enc"):
                    backup_path = os.path.join(self.backup_directory, filename)

                    # Información básica del archivo
                    stat = os.stat(backup_path)
                    backup_info = {
                        "filename": filename,
                        "size_bytes": stat.st_size,
                        "created_at": datetime.fromtimestamp(
                            stat.st_ctime, timezone.utc
                        ).isoformat(),
                        "modified_at": datetime.fromtimestamp(
                            stat.st_mtime, timezone.utc
                        ).isoformat(),
                    }

                    # Cargar metadata si existe
                    metadata_file = backup_path + ".meta"
                    if os.path.exists(metadata_file):
                        try:
                            with open(metadata_file, "r") as f:
                                metadata = json.load(f)
                            backup_info["metadata"] = metadata
                        except Exception:
                            backup_info["metadata"] = None

                    backups.append(backup_info)

            # Ordenar por fecha de creación (más recientes primero)
            backups.sort(key=lambda x: x["created_at"], reverse=True)

        except Exception as e:
            print(f"[WARNING] Error listando backups seguros: {e}")

        return backups

    def delete_secure_backup(self, backup_filename: str) -> Dict[str, Any]:
        """Elimina un backup seguro."""
        try:
            backup_path = os.path.join(self.backup_directory, backup_filename)
            metadata_path = backup_path + ".meta"

            if not os.path.exists(backup_path):
                raise FileNotFoundError(f"Backup no encontrado: {backup_filename}")

            # Eliminar archivo de backup
            os.remove(backup_path)

            # Eliminar metadata si existe
            if os.path.exists(metadata_path):
                os.remove(metadata_path)

            return {
                "success": True,
                "deleted_filename": backup_filename,
                "deleted_at": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "deleted_at": datetime.now(timezone.utc).isoformat(),
            }

    def get_backup_statistics(self) -> Dict[str, Any]:
        """Obtiene estadísticas de los backups."""
        try:
            backups = self.list_secure_backups()

            if not backups:
                return {
                    "total_backups": 0,
                    "total_size_bytes": 0,
                    "total_size_mb": 0,
                    "average_size_mb": 0,
                    "oldest_backup": None,
                    "newest_backup": None,
                }

            total_size = sum(backup["size_bytes"] for backup in backups)

            return {
                "total_backups": len(backups),
                "total_size_bytes": total_size,
                "total_size_mb": round(total_size / (1024 * 1024), 2),
                "oldest_backup": (backups[-1]["created_at"] if backups else None),
                "newest_backup": backups[0]["created_at"] if backups else None,
                "average_size_mb": (
                    round(total_size / len(backups) / (1024 * 1024), 2)
                    if backups
                    else 0
                ),
            }

        except Exception as e:
            return {"error": str(e)}


# Instancia global del gestor de backup seguro
secure_backup_manager = None


def init_secure_backup_manager(database_path: str, backup_dir: str = "secure_backups"):
    """Inicializa el gestor de backup seguro."""
    global secure_backup_manager
    try:
        backup_directory = os.path.join(os.path.dirname(__file__), backup_dir)
        secure_backup_manager = SecureBackupManager(database_path, backup_directory)
        print(f"[INFO] Gestor de backup seguro inicializado: {backup_directory}")
        return secure_backup_manager
    except Exception as e:
        print(f"[ERROR] Error inicializando backup seguro: {e}")
        return None


def get_secure_backup_manager():
    """Obtiene la instancia del gestor de backup seguro."""
    return secure_backup_manager
