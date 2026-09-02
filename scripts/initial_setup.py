from app.infrastructure.security.auth import AuthManager


class InitialSetup:
    """
    Gestiona la configuración inicial de seguridad y credenciales.
    """

    def __init__(self, db_path):
        self.db_path = db_path
        # CRÍTICO: No permitir que AuthManager recree el usuario admin por defecto
        self.auth_manager = AuthManager(db_path, create_default_admin=False)

    def should_force_setup(self):
        """
        Determina si se debe forzar el setup inicial.
        Retorna True si el usuario admin existe y tiene la contraseña por defecto.
        """
        try:
            # Verificar si las credenciales por defecto siguen activas
            # admin / 55118189
            success, _ = self.auth_manager.authenticate("admin", "55118189")
            return success
        except Exception as e:
            print(f"[WARNING] Error verificando estado de setup: {e}")
            return False

    def validate_username(self, username):
        """Valida el nombre de usuario."""
        if not username or len(username) < 4:
            return False, "El usuario debe tener al menos 4 caracteres"
        return True, ""

    def validate_password(self, password):
        """Valida la contraseña."""
        if not password or len(password) < 8:
            return False, "La contraseña debe tener al menos 8 caracteres"
        return True, ""

    def setup_admin_user(self, username, password):
        """
        Configura el usuario administrador.
        ELIMINA TODOS LOS USUARIOS EXISTENTES y crea uno nuevo con las credenciales
        proporcionadas.
        Esto asegura que:
        1. No queden credenciales por defecto activas
        2. No queden usuarios antiguos que puedan ser una vulnerabilidad
        3. Solo existe UN usuario administrador con credenciales seguras
        4. No quedan preguntas de seguridad huérfanas en la base de datos
        """
        import sqlite3

        try:
            # PASO 1: Eliminar TODOS los usuarios existentes y sus datos relacionados
            # Esto previene que queden credenciales por defecto o usuarios antiguos
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()

                # Obtener lista de usuarios a eliminar (para logging)
                cursor.execute("SELECT username FROM usuarios")
                old_users = [row[0] for row in cursor.fetchall()]

                # Contar registros opcionales de instalaciones antiguas.
                cursor.execute(
                    """
                    SELECT 1 FROM sqlite_master
                    WHERE type = 'table' AND name = 'security_questions'
                    """
                )
                has_security_questions = cursor.fetchone() is not None
                questions_count = 0
                if has_security_questions:
                    cursor.execute("SELECT COUNT(*) FROM security_questions")
                    questions_count = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM security_logs")
                logs_count = cursor.fetchone()[0]

                # IMPORTANTE: Eliminar datos relacionados ANTES de eliminar usuarios
                # para evitar violación de foreign key y registros huérfanos
                if has_security_questions:
                    cursor.execute("DELETE FROM security_questions")
                cursor.execute("DELETE FROM security_logs")

                # Eliminar TODOS los usuarios
                cursor.execute("DELETE FROM usuarios")
                conn.commit()
                conn.close()

                if old_users:
                    print(
                        f"[SECURITY] Usuarios antiguos eliminados: {', '.join(old_users)}"  # noqa: E501
                    )
                    print(
                        f"[SECURITY] Preguntas de seguridad eliminadas: {questions_count}"  # noqa: E501
                    )
                    print(f"[SECURITY] Logs de seguridad eliminados: {logs_count}")
                    print("[SECURITY] Base de datos limpia - estado inicial restaurado")
            except Exception as e:
                print(f"[ERROR] No se pudieron eliminar usuarios antiguos: {e}")
                return False

            # PASO 2: Crear el nuevo usuario administrador
            # auth_manager.create_user() automáticamente hashea la contraseña con bcrypt
            self.auth_manager.create_user(username, password)
            print(
                f"[SECURITY] Nuevo administrador creado: '{username}' (contraseña hasheada con bcrypt)"  # noqa: E501
            )

            return True

        except Exception as e:
            print(f"[ERROR] Error configurando usuario admin: {e}")
            return False

    def mark_setup_complete(self):
        """
        Marca el setup como completado.
        En esta implementación, es implícito: al cambiar la contraseña del admin,
        should_force_setup() retornará False automáticamente.
        """
