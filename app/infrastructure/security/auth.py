"""
Sistema de Autenticación y Autorización
Maneja login, logout, sesiones seguras y preguntas de seguridad.
"""

import bcrypt
import sqlite3
from datetime import datetime, timedelta
from functools import wraps
from typing import Tuple
from flask import session, redirect, url_for, flash


class AuthManager:
    """Gestor de autenticación y autorización."""

    def __init__(self, db_path: str, create_default_admin: bool = True):
        self.db_path = db_path
        # Centralizar rutas de archivos de seguridad
        import os

        base_dir = os.path.dirname(os.path.abspath(db_path))
        self.logs_file = os.path.join(base_dir, "logs", "security_logs.json")
        self.counter_file = os.path.join(
            base_dir, "security_data", "login_counter.json"
        )
        self._init_auth_tables(create_default_admin=create_default_admin)

    def _get_connection(self):
        """Obtiene una conexión SQLite con configuración optimizada para concurrencia."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA journal_mode = WAL")  # Mejor concurrencia
        conn.execute(
            "PRAGMA synchronous = NORMAL"
        )  # Balance entre seguridad y performance
        conn.execute("PRAGMA cache_size = 10000")  # Cache más grande
        return conn

    def _init_auth_tables(self, create_default_admin: bool = True):
        """Inicializa las tablas de autenticación."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()

            # Tabla de usuarios
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash BLOB NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_login TIMESTAMP NULL,
                    is_active BOOLEAN DEFAULT 1,
                    failed_attempts INTEGER DEFAULT 0,
                    locked_until TIMESTAMP NULL
                )
            """
            )

            # Tabla de preguntas de seguridad
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS security_questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    question TEXT NOT NULL,
                    answer_hash BLOB NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES usuarios (id)
                )
            """
            )

            # Tabla de sesiones de seguridad
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS security_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    action TEXT NOT NULL,
                    token TEXT UNIQUE NOT NULL,
                    expires_at TIMESTAMP NOT NULL,
                    used BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES usuarios (id)
                )
            """
            )

            # Tabla de logs de seguridad
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS security_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NULL,
                    action TEXT NOT NULL,
                    ip_address TEXT,
                    user_agent TEXT,
                    success BOOLEAN NOT NULL,
                    details TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES usuarios (id)
                )
            """
            )

            conn.commit()

            # Crear usuario admin por defecto SOLO si se solicita
            if create_default_admin:
                self._create_default_admin()
        finally:
            conn.close()

    def _create_default_admin(self):
        """Crea el usuario administrador por defecto SOLO si no hay usuarios."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()

            # Verificar si existen usuarios en la base de datos
            cursor.execute("SELECT COUNT(*) FROM usuarios")
            count = cursor.fetchone()[0]

            if count > 0:
                # Ya existen usuarios, no crear admin por defecto
                return

            # Solo crear admin por defecto si la tabla está vacía
            self.create_user("admin", "55118189")
            pass  # Usuario admin creado silenciosamente
        except ValueError:
            pass  # Usuario ya existe
        finally:
            conn.close()

    def is_using_default_credentials(self) -> bool:
        """Verifica si las credenciales por defecto (admin/55118189) están activas."""
        try:
            success, _ = self.authenticate("admin", "55118189")
            return success
        except Exception:
            return False

    def create_user(self, username: str, password: str) -> bool:
        """Crea un nuevo usuario."""
        if len(password) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres")

        password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(14))

        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    """
                    INSERT INTO usuarios (username, password_hash)
                    VALUES (?, ?)
                """,
                    (username, password_hash),
                )
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                raise ValueError(f"El usuario '{username}' ya existe")
        finally:
            conn.close()

    def authenticate(
        self,
        username: str,
        password: str,
        ip_address: str = None,
        user_agent: str = None,
    ) -> Tuple[bool, str]:
        """Autentica un usuario."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()

            # Verificar si el usuario existe y está activo
            cursor.execute(
                """
                SELECT id, password_hash, failed_attempts, locked_until, is_active
                FROM usuarios 
                WHERE username = ?
            """,
                (username,),
            )

            user = cursor.fetchone()

            if not user:
                self._log_security_event(
                    None,
                    "login_attempt",
                    ip_address,
                    user_agent,
                    False,
                    f"Usuario inexistente: {username}",
                )
                return False, "Credenciales inválidas"

            user_id, password_hash, failed_attempts, locked_until, is_active = user

            # Verificar si el usuario está activo
            if not is_active:
                self._log_security_event(
                    user_id,
                    "login_attempt",
                    ip_address,
                    user_agent,
                    False,
                    "Usuario desactivado",
                )
                return False, "Cuenta desactivada"

            # Verificar si el usuario está bloqueado
            if locked_until:
                lock_time = datetime.fromisoformat(locked_until)
                if datetime.now() < lock_time:
                    remaining = lock_time - datetime.now()
                    self._log_security_event(
                        user_id,
                        "login_attempt",
                        ip_address,
                        user_agent,
                        False,
                        "Usuario bloqueado",
                    )
                    return (
                        False,
                        f"Cuenta bloqueada. Intente en {remaining.seconds // 60} minutos",
                    )

            # Verificar contraseña
            if bcrypt.checkpw(password.encode("utf-8"), password_hash):
                # Login exitoso - resetear intentos fallidos
                cursor.execute(
                    """
                    UPDATE usuarios 
                    SET failed_attempts = 0, locked_until = NULL, last_login = CURRENT_TIMESTAMP
                    WHERE id = ?
                """,
                    (user_id,),
                )

                self._log_security_event(
                    user_id,
                    "login_success",
                    ip_address,
                    user_agent,
                    True,
                    "Login exitoso",
                )
                return True, "Login exitoso"
            else:
                # Login fallido - incrementar intentos
                new_attempts = failed_attempts + 1
                locked_until = None

                if new_attempts >= 5:  # Bloquear después de 5 intentos
                    locked_until = datetime.now() + timedelta(minutes=30)

                cursor.execute(
                    """
                    UPDATE usuarios 
                    SET failed_attempts = ?, locked_until = ?
                    WHERE id = ?
                """,
                    (new_attempts, locked_until, user_id),
                )

                self._log_security_event(
                    user_id,
                    "login_failed",
                    ip_address,
                    user_agent,
                    False,
                    f"Contraseña incorrecta (intento {new_attempts})",
                )

                if locked_until:
                    return (
                        False,
                        "Demasiados intentos fallidos. Cuenta bloqueada por 30 minutos",
                    )
                else:
                    return (
                        False,
                        f"Credenciales inválidas (intentos restantes: {5 - new_attempts})",
                    )
        finally:
            conn.close()

    def change_password(
        self, username: str, old_password: str, new_password: str
    ) -> bool:
        """Cambia la contraseña de un usuario."""
        if len(new_password) < 8:
            raise ValueError("La nueva contraseña debe tener al menos 8 caracteres")

        # Verificar contraseña actual
        success, _ = self.authenticate(username, old_password)
        if not success:
            return False

        new_password_hash = bcrypt.hashpw(
            new_password.encode("utf-8"), bcrypt.gensalt(14)
        )

        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE usuarios 
                SET password_hash = ? 
                WHERE username = ?
            """,
                (new_password_hash, username),
            )
            conn.commit()

            # Log del cambio de contraseña
            cursor.execute("SELECT id FROM usuarios WHERE username = ?", (username,))
            user_id = cursor.fetchone()[0]
            self._log_security_event(
                user_id, "password_change", None, None, True, "Contraseña cambiada"
            )

            return True
        finally:
            conn.close()

    def verify_password(self, username: str, password: str) -> bool:
        """
        Verifica la contraseña de un usuario sin efectos secundarios.

        A diferencia de authenticate(), este método:
        - No registra intentos fallidos
        - No bloquea la cuenta
        - No registra logs de seguridad

        Uso: Para verificar identidad antes de operaciones sensibles.

        Args:
            username: Nombre de usuario
            password: Contraseña a verificar

        Returns:
            True si la contraseña es correcta
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT password_hash, is_active
                FROM usuarios 
                WHERE username = ?
            """,
                (username,),
            )

            user = cursor.fetchone()

            if not user:
                return False

            password_hash, is_active = user

            if not is_active:
                return False

            return bcrypt.checkpw(password.encode("utf-8"), password_hash)
        finally:
            conn.close()

    def listar_usuarios(self) -> list:
        """
        Lista todos los usuarios del sistema.

        Returns:
            Lista de diccionarios con info básica de usuarios
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, username, created_at, last_login, is_active, failed_attempts
                FROM usuarios
                ORDER BY id
            """
            )

            return [
                {
                    "id": row[0],
                    "username": row[1],
                    "created_at": row[2],
                    "last_login": row[3],
                    "is_active": row[4],
                    "failed_attempts": row[5],
                }
                for row in cursor.fetchall()
            ]
        finally:
            conn.close()

    def set_security_questions(self, username: str, questions_answers: list) -> bool:
        """Establece preguntas de seguridad para un usuario."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()

            # Obtener user_id
            cursor.execute("SELECT id FROM usuarios WHERE username = ?", (username,))
            user = cursor.fetchone()
            if not user:
                return False

            user_id = user[0]

            # Eliminar preguntas existentes
            cursor.execute(
                "DELETE FROM security_questions WHERE user_id = ?", (user_id,)
            )

            # Agregar nuevas preguntas
            for question, answer in questions_answers:
                answer_hash = bcrypt.hashpw(
                    answer.lower().strip().encode("utf-8"), bcrypt.gensalt(14)
                )
                cursor.execute(
                    """
                    INSERT INTO security_questions (user_id, question, answer_hash)
                    VALUES (?, ?, ?)
                """,
                    (user_id, question, answer_hash),
                )

            conn.commit()
            self._log_security_event(
                user_id,
                "security_questions_set",
                None,
                None,
                True,
                "Preguntas de seguridad configuradas",
            )
            return True
        finally:
            conn.close()

    def verify_security_answers(self, username: str, answers: list) -> bool:
        """Verifica las respuestas a las preguntas de seguridad."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()

            # Obtener preguntas de seguridad del usuario
            cursor.execute(
                """
                SELECT sq.answer_hash, u.id
                FROM security_questions sq
                JOIN usuarios u ON sq.user_id = u.id
                WHERE u.username = ?
                ORDER BY sq.id
            """,
                (username,),
            )

            stored_hashes = cursor.fetchall()

            if len(stored_hashes) != len(answers):
                return False

            # Verificar cada respuesta
            for i, (stored_hash, user_id) in enumerate(stored_hashes):
                if not bcrypt.checkpw(
                    answers[i].lower().strip().encode("utf-8"), stored_hash
                ):
                    self._log_security_event(
                        user_id,
                        "security_questions_failed",
                        None,
                        None,
                        False,
                        "Respuestas incorrectas",
                    )
                    return False

            self._log_security_event(
                user_id,
                "security_questions_success",
                None,
                None,
                True,
                "Preguntas de seguridad verificadas",
            )
            return True
        finally:
            conn.close()

    def get_security_questions(self, username: str) -> list:
        """Obtiene las preguntas de seguridad de un usuario."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT sq.question
                FROM security_questions sq
                JOIN usuarios u ON sq.user_id = u.id
                WHERE u.username = ?
                ORDER BY sq.id
            """,
                (username,),
            )

            return [row[0] for row in cursor.fetchall()]
        finally:
            conn.close()

    def _log_security_event(
        self,
        user_id: int,
        action: str,
        ip_address: str,
        user_agent: str,
        success: bool,
        details: str,
    ):
        """Registra eventos de seguridad usando sistema cifrado y archivo simple."""
        try:
            # Solo registrar intentos de login para el contador
            if action in ["login_attempt", "login_failed", "login_success"]:
                self._increment_login_counter()

            # Intentar usar logger seguro primero
            try:
                from app.infrastructure.logging.secure_logger import get_secure_logger

                secure_logger = get_secure_logger()
                if secure_logger:
                    username = self._get_username_by_id(user_id) if user_id else None
                    sensitive_data = None

                    # Cifrar datos sensibles según el tipo de evento
                    if action in ["password_change", "security_questions_set"]:
                        sensitive_data = {
                            "action_details": details,
                            "timestamp_detailed": datetime.now().isoformat(),
                        }

                    secure_logger.log_security_event(
                        event_type=action,
                        user_id=username,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        success=success,
                        details=details,
                        sensitive_data=sensitive_data,
                    )
            except Exception as e:
                print(f"[WARNING] Error con logger seguro: {e}")

            # Mantener sistema de archivo como fallback
            self._save_security_log_to_file(
                user_id, action, ip_address, user_agent, success, details
            )

        except Exception as e:
            print(f"[WARNING] Error registrando log de seguridad: {e}")
            # Log critico - intentar registro alternativo
            try:
                with open("error_logs.txt", "a", encoding="utf-8") as f:
                    f.write(f"{datetime.now()}: Error en security log: {e}\n")
            except Exception:
                pass  # Si falla todo, evitar crash de la aplicacion

    def _save_security_log_to_file(
        self,
        user_id: int,
        action: str,
        ip_address: str,
        user_agent: str,
        success: bool,
        details: str,
    ):
        """Guarda el log de seguridad completo en archivo JSON."""
        try:
            import os
            import json
            from datetime import datetime

            logs_file = self.logs_file
            timestamp = datetime.now().isoformat()

            # Crear el log entry
            log_entry = {
                "timestamp": timestamp,
                "user_id": user_id,
                "username": self._get_username_by_id(user_id) if user_id else None,
                "action": action,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "success": success,
                "details": details,
            }

            # Leer logs existentes
            logs = []
            if os.path.exists(logs_file):
                try:
                    with open(logs_file, "r") as f:
                        logs = json.load(f)
                except Exception:
                    logs = []

            # Agregar nuevo log al inicio
            logs.insert(0, log_entry)

            # Mantener solo los últimos 1000 logs para evitar archivos muy grandes
            logs = logs[:1000]

            # Guardar logs actualizados
            with open(logs_file, "w") as f:
                json.dump(logs, f, indent=2)

        except Exception as e:
            print(f"[WARNING] Error guardando log de seguridad a archivo: {e}")
            # Intentar escribir a log alternativo
            try:
                with open("security_logs_backup.txt", "a", encoding="utf-8") as f:
                    f.write(f"{datetime.now()}: Error guardando security log: {e}\n")
            except Exception:
                pass  # Evitar crash si todo falla

    def _get_username_by_id(self, user_id: int):
        """Obtiene el nombre de usuario por ID."""
        if not user_id:
            return None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT username FROM usuarios WHERE id = ?", (user_id,))
            result = cursor.fetchone()
            conn.close()
            return result[0] if result else None
        except Exception:
            return None

    def _increment_login_counter(self):
        """Incrementa el contador de intentos de login del día usando archivo simple."""
        try:
            import os
            import json
            from datetime import datetime, date

            counter_file = self.counter_file
            today = date.today().isoformat()

            # Leer contador existente
            counter_data = {}
            if os.path.exists(counter_file):
                try:
                    with open(counter_file, "r") as f:
                        counter_data = json.load(f)
                except Exception:
                    counter_data = {}

            # Incrementar contador del día actual
            if today not in counter_data:
                counter_data[today] = 0
            counter_data[today] += 1

            # Limpiar datos antiguos (solo mantener últimos 7 días)
            today_obj = date.today()
            old_keys = []
            for key in counter_data.keys():
                try:
                    key_date = date.fromisoformat(key)
                    if (today_obj - key_date).days > 7:
                        old_keys.append(key)
                except:
                    old_keys.append(key)

            for key in old_keys:
                del counter_data[key]

            # Guardar contador actualizado
            with open(counter_file, "w") as f:
                json.dump(counter_data, f)

        except Exception as e:
            print(f"[WARNING] Error actualizando contador de login: {e}")
            # El contador de login es importante para seguridad
            try:
                with open("login_counter_backup.txt", "a", encoding="utf-8") as f:
                    f.write(f"{datetime.now()}: Error actualizando contador: {e}\n")
            except Exception:
                pass  # Ultimo recurso

    def get_login_attempts_today(self):
        """Obtiene el número de intentos de login del día actual desde archivo."""
        try:
            import os
            import json
            from datetime import date

            counter_file = self.counter_file
            today = date.today().isoformat()

            if not os.path.exists(counter_file):
                return 0

            with open(counter_file, "r") as f:
                counter_data = json.load(f)

            return counter_data.get(today, 0)
        except Exception as e:
            print(f"[WARNING] Error leyendo contador de login: {e}")
            return 0

    def get_security_logs(self, limit: int = 100) -> list:
        """Obtiene los logs de seguridad recientes desde archivo JSON."""
        try:
            import os
            import json

            logs_file = self.logs_file

            if not os.path.exists(logs_file):
                return []

            with open(logs_file, "r") as f:
                logs = json.load(f)

            # Convertir al formato esperado por el template
            # Formato esperado: (timestamp, username, action, ip_address, user_agent, success, details)
            formatted_logs = []
            for log in logs[:limit]:
                formatted_log = (
                    log.get("timestamp", ""),
                    log.get("username", "Unknown"),
                    log.get("action", ""),
                    log.get("ip_address", ""),
                    log.get("user_agent", ""),
                    log.get("success", False),
                    log.get("details", ""),
                )
                formatted_logs.append(formatted_log)

            return formatted_logs

        except Exception as e:
            print(f"[WARNING] Error leyendo logs de seguridad desde archivo: {e}")
            return []


# Decorador para requerir autenticación
def login_required(f):
    """Decorador que requiere autenticación para acceder a una ruta."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session or "username" not in session:
            # Solo mostrar el mensaje si no estamos ya en la página de login
            from flask import request

            if request.endpoint != "auth.login":
                flash("Debe iniciar sesión para acceder a esta página", "warning")
            return redirect(url_for("auth.login"))

        # Verificar si la sesión sigue activa en la base de datos
        session_token = session.get("session_token")
        if session_token:
            try:
                # Usar infraestructura core para verificar sesión
                from app.infrastructure.database.connection import (
                    execute_query,
                    execute_write,
                )

                # Verificar si la sesión está activa
                result = execute_query(
                    """
                    SELECT is_active FROM active_sessions 
                    WHERE session_token = ? AND is_active = 1
                """,
                    (session_token,),
                    one=True,
                )

                if not result:
                    # Sesión desactivada remotamente
                    flash(
                        f"DEBUG: Token buscado en BD no existe o está inactivo: {session_token[:15]}...",
                        "warning",
                    )
                    session.clear()
                    flash(
                        "Su sesión ha sido cerrada remotamente por motivos de seguridad",
                        "warning",
                    )
                    return redirect(url_for("auth.login"))

                # Actualizar última actividad
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                execute_write(
                    """
                    UPDATE active_sessions 
                    SET last_seen = ? 
                    WHERE session_token = ? AND is_active = 1
                """,
                    (now, session_token),
                )
            except Exception as e:
                print(f"[WARNING] Error verificando sesión activa: {e}")

        return f(*args, **kwargs)

    return decorated_function


# Instancia global del gestor de autenticación
auth_manager = None
_app_instance = None


def init_auth(app):
    """Inicializa el sistema de autenticación."""
    global auth_manager, _app_instance
    try:
        _app_instance = app
        database_path = app.config.get("DATABASE_PATH", "database.sqlite")
        auth_manager = AuthManager(database_path)
        print(
            f"[INFO] Sistema de autenticación inicializado correctamente con BD: {database_path}"
        )
        return auth_manager
    except Exception as e:
        print(f"[ERROR] Error al inicializar sistema de autenticación: {e}")
        raise


def get_auth_manager():
    """Obtiene la instancia del auth_manager, inicializándola si es necesario."""
    global auth_manager, _app_instance
    if auth_manager is None and _app_instance is not None:
        database_path = _app_instance.config.get("DATABASE_PATH", "database.sqlite")
        auth_manager = AuthManager(database_path)
        print(f"[INFO] Auth manager reinicializado después de reload")
    return auth_manager
