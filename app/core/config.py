# config.py

"""
Módulo de configuración para la aplicación.

Centraliza todas las configuraciones en un solo lugar, facilitando cambios
y adaptaciones según el entorno de ejecución.

Incluye:
- Configuración básica de Flask
- Configuración de base de datos
- Configuración de negocio (alertas, frecuencias)
- Múltiples entornos (desarrollo, producción, testing)

Versión optimizada: Mantiene flexibilidad para diferentes entornos.
"""

import os
from pathlib import Path
from typing import Dict, Any, Type
from dotenv import load_dotenv

# Cargar variables de entorno desde .env
load_dotenv()


def _get_env_int(key: str, default: int) -> int:
    """Obtiene un valor entero de las variables de entorno, manejando comentarios."""
    value = os.environ.get(key)
    if value is None:
        return default
    if isinstance(value, str):
        value = value.split("#")[0].strip()

    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def _get_env_bool(key: str, default: bool) -> bool:
    """Obtiene un booleano de entorno aceptando valores comunes."""
    value = os.environ.get(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Configuración base para la aplicación."""

    # Configuración básica
    DEBUG = (
        os.environ.get("DEBUG", "False").lower() == "true"
    )  # Default False para producción
    # IMPORTANTE: Cambiar en producción usando variable de entorno
    # Clave de desarrollo - EN PRODUCCIÓN SE REQUIERE SECRET_KEY EN .env
    _DEV_SECRET_KEY = "b93d637ac3a4e532391573db339687e3d01b03ca627f80cfb7d43e060337a61254e19d8cf3d0909c31e3caef5addd4d66a881221eb2c0aef12bdcd404f4e0cb2"  # noqa: E501
    SECRET_KEY = os.environ.get("SECRET_KEY", _DEV_SECRET_KEY)

    # Versión de recursos estáticos para cache busting
    STATIC_VERSION = "3.2.10"
    ENABLE_PERFORMANCE_HEADERS = _get_env_bool("ENABLE_PERFORMANCE_HEADERS", False)
    REQUIRE_2FA = False
    ALLOW_DEFAULT_ADMIN = _get_env_bool("ALLOW_DEFAULT_ADMIN", False)
    INITIAL_SETUP_TOKEN = os.environ.get("INITIAL_SETUP_TOKEN")
    USE_BUNDLES = _get_env_bool("USE_BUNDLES", False)
    MAX_ALERTS_DISPLAY = _get_env_int("MAX_ALERTS_DISPLAY", 200)
    AUDIT_DIRECTORY = os.environ.get("AUDIT_DIRECTORY", "audit_data")
    BACKUP_DIR = os.environ.get("BACKUP_DIR", "secure_backups")

    # Configuración de base de datos
    PROJECT_ROOT = Path(__file__).resolve().parents[2]
    DATABASE_PATH = os.path.abspath(
        os.environ.get("DATABASE_PATH", str(PROJECT_ROOT / "database.sqlite"))
    )
    AUTO_INIT_DATABASE = True
    ENABLE_DB_POOL = False
    ENABLE_RUNTIME_OPTIMIZATIONS = False

    # Configuración de negocio
    DIAS_ALERTA = _get_env_int("DIAS_ALERTA", 7)  # Días para alertas de pagos próximos

    # Configuración de sesiones
    SESSION_DURATION_NORMAL = _get_env_int(
        "SESSION_DURATION_NORMAL", 43200
    )  # 12 horas en segundos
    SESSION_DURATION_REMEMBER = _get_env_int(
        "SESSION_DURATION_REMEMBER", 2592000
    )  # 30 días en segundos

    # Formatos de fecha
    FORMATO_FECHA = "%Y-%m-%d"
    FORMATO_FECHA_HORA = "%Y-%m-%d %H:%M:%S"

    # Configuración de frecuencias de pago
    FRECUENCIAS_PAGO: Dict[str, Dict[str, Any]] = {
        "mensual": {"nombre": "Mensual", "dias": 30, "ajuste_tasa": 1.0},
        "quincenal": {"nombre": "Quincenal", "dias": 15, "ajuste_tasa": 0.5},
    }

    @staticmethod
    def get_frecuencia(tipo: str) -> Dict[str, Any]:
        """
        Obtiene configuración de una frecuencia específica

        Args:
            tipo: Identificador de la frecuencia de pago

        Returns:
            Diccionario con la configuración de la frecuencia
        """
        tipo = (tipo or "mensual").lower().replace(" ", "")
        return Config.FRECUENCIAS_PAGO.get(tipo, Config.FRECUENCIAS_PAGO["mensual"])


class DevelopmentConfig(Config):
    """Configuración para entorno de desarrollo."""

    DEBUG = True


class ProductionConfig(Config):
    """Configuración para entorno de producción."""

    DEBUG = False
    # Las migraciones son aditivas y deben completarse antes de servir tráfico.
    AUTO_INIT_DATABASE = _get_env_bool("AUTO_INIT_DATABASE", True)
    ENABLE_DB_POOL = False
    ENABLE_RUNTIME_OPTIMIZATIONS = False
    REQUIRE_2FA = True
    ALLOW_DEFAULT_ADMIN = False
    INITIAL_SETUP_TOKEN = os.environ.get("INITIAL_SETUP_TOKEN")

    # Usar bundles minificados
    USE_BUNDLES = _get_env_bool("USE_BUNDLES", True)

    # En producción la clave debe venir siempre del entorno.
    SECRET_KEY = os.environ.get("SECRET_KEY")

    # Configuraciones de seguridad adicionales para producción
    # Se usa 'Lax' en lugar de 'Strict' para mejor compatibilidad con PWA y
    # redirecciones
    # Configuraciones de seguridad adicionales para producción
    # IMPORTANTE: SESSION_COOKIE_SECURE debe ser False si se accede por HTTP (LAN)
    SESSION_COOKIE_SECURE = (
        os.environ.get("SESSION_COOKIE_SECURE", "False").lower() == "true"
    )  # noqa: E501
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # Configuraciones adicionales de cookies seguras
    WTF_CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
    WTF_CSRF_COOKIE_HTTPONLY = True
    WTF_CSRF_COOKIE_SAMESITE = "Lax"

    # Validaciones de seguridad para producción
    @classmethod
    def validate_security(cls):
        """Valida que la configuración de producción sea segura."""
        issues = []

        # Verificar SECRET_KEY con validaciones robustas
        secret_key = os.environ.get("SECRET_KEY", cls.SECRET_KEY)
        if not _validar_secret_key_segura(secret_key):
            issues.append("SECRET_KEY insegura - usar clave criptográficamente segura")

        # Verificar DEBUG
        if cls.DEBUG:
            issues.append("DEBUG debe estar en False para producción")

        return issues


class TestingConfig(Config):
    """Configuración para entorno de pruebas."""

    TESTING = True
    DATABASE_PATH = "database_test.sqlite"
    REQUIRE_2FA = False


class PerformanceConfig(TestingConfig):
    """Entorno aislado para benchmarks y auditorías E2E."""

    DEBUG = False
    TESTING = False
    AUTO_INIT_DATABASE = False
    ENABLE_DB_POOL = False
    ENABLE_RUNTIME_OPTIMIZATIONS = False
    ENABLE_PERFORMANCE_HEADERS = True
    REQUIRE_2FA = False
    USE_BUNDLES = True
    DATABASE_PATH = os.path.abspath(
        os.environ.get(
            "DATABASE_PATH",
            str(Config.PROJECT_ROOT / "performance.sqlite"),
        )
    )
    AUDIT_DIRECTORY = os.path.join(
        os.environ.get("PERF_RUNTIME_DIR", "/tmp/opencode/performance"),
        "audit_data",
    )
    BACKUP_DIR = os.path.join(
        os.environ.get("PERF_RUNTIME_DIR", "/tmp/opencode/performance"),
        "secure_backups",
    )


def get_config(config_name: str = None) -> Type[Config]:
    """
    Selecciona la configuración según el entorno.

    Args:
        config_name: Nombre opcional de la configuración ('production', 'testing', etc.)

    Returns:
        Clase de configuración apropiada según el entorno.
    """
    env = config_name or os.environ.get("FLASK_ENV", "development")

    configs = {
        "production": ProductionConfig,
        "testing": TestingConfig,
        "performance": PerformanceConfig,
        "development": DevelopmentConfig,
    }

    return configs.get(env, DevelopmentConfig)


def _validar_secret_key_segura(secret_key: str) -> bool:
    """
    Valida que el SECRET_KEY sea criptográficamente seguro.

    Args:
        secret_key: La clave secreta a validar

    Returns:
        True si la clave es segura, False en caso contrario
    """
    import re
    import string

    if not secret_key or not isinstance(secret_key, str):
        return False

    # Longitud mínima de 64 caracteres para máxima seguridad
    if len(secret_key) < 64:
        return False

    # No debe contener palabras obvias o patrones predecibles
    palabras_prohibidas = [
        "secret",
        "key",
        "password",
        "admin",
        "test",
        "demo",
        "example",
        "predeterminada",
        "cambiar",
        "default",
        "prestamos",
        "sistema",
        "123",
        "abc",
        "qwerty",
        "password123",
    ]

    secret_lower = secret_key.lower()
    for palabra in palabras_prohibidas:
        if palabra in secret_lower:
            return False

    # Debe tener suficiente entropía: mezcla de caracteres
    tiene_mayusculas = any(c.isupper() for c in secret_key)
    tiene_minusculas = any(c.islower() for c in secret_key)
    tiene_numeros = any(c.isdigit() for c in secret_key)
    tiene_especiales = any(c in string.punctuation for c in secret_key)

    # Requiere al menos 3 de los 4 tipos de caracteres
    tipos_caracteres = sum(
        [tiene_mayusculas, tiene_minusculas, tiene_numeros, tiene_especiales]
    )
    if tipos_caracteres < 3:
        return False

    # No debe tener patrones repetitivos
    # Buscar secuencias de 4+ caracteres repetidos
    if re.search(r"(.)\1{3,}", secret_key):
        return False

    # No debe ser una secuencia obvia (abcd, 1234, etc.)
    secuencias_obvias = ["abcd", "1234", "qwerty", "asdf"]
    for secuencia in secuencias_obvias:
        if secuencia in secret_lower:
            return False

    # Verificar distribución de caracteres (no debe estar muy sesgada)
    char_counts = {}
    for char in secret_key:
        char_counts[char] = char_counts.get(char, 0) + 1

    # No debe haber caracteres que representen más del 20% de la clave
    max_char_percentage = max(char_counts.values()) / len(secret_key)
    if max_char_percentage > 0.2:
        return False

    return True
