# config.py

"""
Módulo de configuración para la aplicación.

Centraliza todas las configuraciones en un solo lugar, facilitando cambios 
y adaptaciones según el entorno de ejecución.

Incluye:
- Configuración básica de Flask
- Configuración de base de datos
- Configuración de respaldos automáticos
- Configuración de negocio (alertas, frecuencias)
- Múltiples entornos (desarrollo, producción, testing)

Versión optimizada: Mantiene flexibilidad para diferentes entornos.
"""

import os
from typing import Dict, Any, Type
from dotenv import load_dotenv

# Cargar variables de entorno desde .env
load_dotenv()


class Config:
    """Configuración base para la aplicación."""
    # Configuración básica
    DEBUG = os.environ.get('DEBUG', 'True').lower() == 'true'
    # IMPORTANTE: Cambiar en producción usando variable de entorno
    SECRET_KEY = os.environ.get('SECRET_KEY', 'tu_clave_secreta_super_segura_cambiar_en_produccion_2024!')
    
    # Configuración de base de datos
    DATABASE_PATH = os.environ.get('DATABASE_PATH', 'database.sqlite')
    
    # Configuración de respaldos
    BACKUP_DIR = os.environ.get('BACKUP_DIR', 'backups')
    BACKUP_RETENTION_DAYS = int(os.environ.get('BACKUP_RETENTION_DAYS', 90))
    
    # Configuración de negocio
    DIAS_ALERTA = int(os.environ.get('DIAS_ALERTA', 3))  # Días para alertas de pagos próximos
    
    # Formatos de fecha
    FORMATO_FECHA = '%Y-%m-%d'
    FORMATO_FECHA_HORA = '%Y-%m-%d %H:%M:%S'
    
    # Configuración de frecuencias de pago
    FRECUENCIAS_PAGO: Dict[str, Dict[str, Any]] = {
        'mensual': {
            'nombre': 'Mensual',
            'dias': 30,
            'ajuste_tasa': 1.0
        },
        'quincenal': {
            'nombre': 'Quincenal',
            'dias': 15,
            'ajuste_tasa': 0.5
        },
        '20dias': {
            'nombre': 'Cada 20 días',
            'dias': 20,
            'ajuste_tasa': 20/30
        }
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
        return Config.FRECUENCIAS_PAGO.get(tipo, Config.FRECUENCIAS_PAGO['mensual'])


class DevelopmentConfig(Config):
    """Configuración para entorno de desarrollo."""
    DEBUG = True
    

class ProductionConfig(Config):
    """Configuración para entorno de producción."""
    DEBUG = False
    
    # Configuraciones de seguridad adicionales para producción
    SESSION_COOKIE_SECURE = True  # Solo HTTPS
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    PERMANENT_SESSION_LIFETIME = 28800  # 8 horas en segundos
    
    # Validaciones de seguridad para producción
    @classmethod
    def validate_security(cls):
        """Valida que la configuración de producción sea segura."""
        issues = []
        
        # Verificar SECRET_KEY
        secret_key = os.environ.get('SECRET_KEY', cls.SECRET_KEY)
        if ('predeterminada' in secret_key.lower() or 
            'cambiar' in secret_key.lower() or 
            len(secret_key) < 32):
            issues.append("SECRET_KEY insegura - usar clave aleatoria de 32+ caracteres")
        
        # Verificar DEBUG
        if cls.DEBUG:
            issues.append("DEBUG debe estar en False para producción")
        
        return issues
    

class TestingConfig(Config):
    """Configuración para entorno de pruebas."""
    TESTING = True
    DATABASE_PATH = 'database_test.sqlite'
    

def get_config() -> Type[Config]:
    """
    Selecciona la configuración según el entorno.
    
    Returns:
        Clase de configuración apropiada según el entorno.
    """
    env = os.environ.get('FLASK_ENV', 'development')
    
    if env == 'production':
        return ProductionConfig
    elif env == 'testing':
        return TestingConfig
    else:
        return DevelopmentConfig