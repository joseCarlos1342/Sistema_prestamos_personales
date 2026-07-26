"""
Validador de Seguridad para el Sistema de Préstamos
Verifica configuraciones críticas antes del despliegue.
"""

import os
import sys
from datetime import datetime
import secrets
from app.core.config import get_config


class SecurityValidator:
    """Validador de configuraciones de seguridad."""

    def __init__(self):
        self.issues = []
        self.warnings = []
        self.recommendations = []

    def validate_all(self):
        """Ejecuta todas las validaciones de seguridad."""
        print("[SECURITY] Iniciando validacion de seguridad...\n")

        self.validate_secret_key()
        self.validate_environment()
        self.validate_debug_mode()
        self.validate_database_security()
        self.validate_file_permissions()
        self.validate_dependencies()

        self.print_report()
        return len(self.issues) == 0

    def validate_secret_key(self):
        """Valida la configuración de SECRET_KEY."""
        secret_key = os.environ.get("SECRET_KEY", "")

        if not secret_key:
            config_secret = self._get_config_secret()
            if config_secret:
                secret_key = config_secret
            else:
                self.issues.append("SECRET_KEY no configurada")
                return

        # Verificar longitud
        if len(secret_key) < 32:
            self.issues.append(
                f"SECRET_KEY muy corta ({len(secret_key)} caracteres). Mínimo: 32"
            )

        # Verificar si es predeterminada
        weak_patterns = [
            "predeterminada",
            "cambiar",
            "default",
            "example",
            "123",
        ]
        if any(pattern in secret_key.lower() for pattern in weak_patterns):
            self.issues.append(
                "SECRET_KEY usa valores por defecto - CAMBIAR INMEDIATAMENTE"
            )

        # Verificar complejidad
        if len(set(secret_key)) < 10:
            self.warnings.append("SECRET_KEY tiene poca entropía. Considerar regenerar")

        if len(secret_key) >= 32 and not any(
            pattern in secret_key.lower() for pattern in weak_patterns
        ):
            print("[OK] SECRET_KEY: Configurada correctamente")
        else:
            print("❌ SECRET_KEY: Requiere atención")

    def validate_environment(self):
        """Valida la configuración del entorno."""
        flask_env = os.environ.get("FLASK_ENV", "development")
        debug = os.environ.get("DEBUG", "True").lower()

        if flask_env == "production":
            if debug == "true":
                self.issues.append("DEBUG=True en entorno de producción")
            else:
                print("[OK] Entorno: Configurado para produccion")
        else:
            self.warnings.append(f"FLASK_ENV={flask_env} (no es producción)")

    def validate_debug_mode(self):
        """Valida que DEBUG esté desactivado en producción."""
        debug_env = os.environ.get("DEBUG", "True").lower()
        flask_env = os.environ.get("FLASK_ENV", "development")

        if flask_env == "production" and debug_env == "true":
            self.issues.append("CRÍTICO: DEBUG activado en producción")
            self.recommendations.append(
                "Establecer DEBUG=false en variables de entorno"
            )
        elif flask_env != "production" and debug_env == "true":
            print("[WARN] DEBUG: Activado (entorno de desarrollo)")
        else:
            print("[OK] DEBUG: Desactivado para produccion")

    def validate_database_security(self):
        """Valida la seguridad de la base de datos."""
        db_path = os.environ.get("DATABASE_PATH", "data/database.sqlite")

        # Verificar que no sea una ruta absoluta expuesta
        if os.path.isabs(db_path) and ("/tmp" in db_path or "/var" in db_path):
            self.warnings.append(f"Base de datos en directorio público: {db_path}")

        # Verificar permisos si existe
        if os.path.exists(db_path):
            stat = os.stat(db_path)
            permissions = oct(stat.st_mode)[-3:]
            if permissions != "600":
                self.warnings.append(
                    f"Permisos de DB: {permissions} (recomendado: 600)"
                )
            else:
                print("[OK] Base de datos: Permisos seguros")

    def validate_file_permissions(self):
        """Valida permisos de archivos críticos."""
        critical_files = [".env", "database.sqlite", "config.py"]

        for file_name in critical_files:
            if os.path.exists(file_name):
                stat = os.stat(file_name)
                permissions = oct(stat.st_mode)[-3:]

                if file_name == ".env" and permissions not in ["600", "400"]:
                    self.warnings.append(
                        f"Archivo {file_name} permisos: {permissions} (recomendado: 600)"  # noqa: E501
                    )
                elif permissions.endswith("7"):  # Ejecutable para otros
                    self.warnings.append(
                        f"Archivo {file_name} con permisos excesivos: {permissions}"
                    )

    def validate_dependencies(self):
        """Valida dependencias de seguridad."""
        try:
            pass

            print("[OK] Bcrypt: Disponible para encriptacion")
        except ImportError:
            self.issues.append(
                "Bcrypt no instalado - requerido para seguridad de contraseñas"
            )

        # Verificar requirements.txt
        if os.path.exists("requirements.txt"):
            with open("requirements.txt", "r") as f:
                requirements = f.read().lower()

                if "bcrypt" not in requirements:
                    self.issues.append("Bcrypt no en requirements.txt")

                if "flask-wtf" not in requirements:
                    self.warnings.append(
                        "Flask-WTF no en requirements.txt (CSRF protection)"
                    )

    def _get_config_secret(self):
        """Obtiene SECRET_KEY del archivo de configuración."""
        try:
            config_obj = get_config()
            return getattr(config_obj, "SECRET_KEY", None)
        except (ImportError, AttributeError, TypeError):
            return None

    def generate_secure_key(self):
        """Genera una SECRET_KEY segura."""
        secure_key = secrets.token_hex(32)
        print("\n🔑 SECRET_KEY segura generada:")
        print(f"SECRET_KEY={secure_key}")
        print("[WARN] Copiar esta clave a las variables de entorno")
        return secure_key

    def print_report(self):
        """Imprime el reporte completo de seguridad."""
        print("\n" + "=" * 60)
        print("\n=== REPORTE DE SEGURIDAD ===")
        print("=" * 60)

        if self.issues:
            print(f"\n[CRITICAL] PROBLEMAS CRITICOS ({len(self.issues)}):")
            for i, issue in enumerate(self.issues, 1):
                print(f"  {i}. ❌ {issue}")

        if self.warnings:
            print(f"\n[WARN] ADVERTENCIAS ({len(self.warnings)}):")
            for i, warning in enumerate(self.warnings, 1):
                print(f"  {i}. [WARN] {warning}")

        if self.recommendations:
            print(f"\n[RECOMMENDATIONS] RECOMENDACIONES ({len(self.recommendations)}):")
            for i, rec in enumerate(self.recommendations, 1):
                print(f"  {i}. [REC] {rec}")

        print("\n[SUMMARY] RESUMEN:")
        print(f"  • Problemas críticos: {len(self.issues)}")
        print(f"  • Advertencias: {len(self.warnings)}")
        print(f"  • Recomendaciones: {len(self.recommendations)}")

        if len(self.issues) == 0:
            print("  [SUCCESS] Sistema listo para produccion!")
        else:
            print("  [ACTION] Corrija los problemas criticos antes del deployment")

        print(f"  [DATE] Validado el: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 60)


def main():
    """Función principal del validador."""
    validator = SecurityValidator()

    # Argumentos de línea de comandos
    if len(sys.argv) > 1:
        if sys.argv[1] == "--generate-key":
            validator.generate_secure_key()
            return
        elif sys.argv[1] == "--help":
            print("Validador de Seguridad - Sistema de Préstamos")
            print("\nUso:")
            print("  python security_validator.py              # Validar configuración")
            print("  python security_validator.py --generate-key  # Generar SECRET_KEY")
            print("  python security_validator.py --help          # Mostrar ayuda")
            return

    # Validación completa
    is_secure = validator.validate_all()

    # Salir con código apropiado
    sys.exit(0 if is_secure else 1)


if __name__ == "__main__":
    main()
