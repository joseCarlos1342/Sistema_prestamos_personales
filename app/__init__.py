# -*- coding: utf-8 -*-
"""
Sistema de Préstamos Personales - Application Factory
====================================================

Este módulo implementa el patrón Application Factory para inicializar
y configurar la aplicación Flask. Centraliza la carga de:
- Configuración (Environment variables)
- Extensiones (CSRF, Auth)
- Servicios del dominio (Audit, Backup)
- Middlewares de seguridad
- Blueprints (Rutas)
- Manejo de errores global

Best Practice:
    El uso de factory permite crear múltiples instancias de la app
    con diferentes configuraciones, ideal para testing y diferentes entornos.
"""

import os
from flask import Flask, jsonify, render_template, request, session
from flask_wtf.csrf import CSRFProtect
from flask_compress import Compress

# Importar componentes de la aplicación
from app.core.config import get_config
from app.blueprints import register_blueprints
from app.infrastructure.security.auth import init_auth
from app.infrastructure.security.middleware import SecurityMiddleware
from app.infrastructure.logging.logger import logger

def create_app(config_name=None):
    """
    Crea e inicializa una instancia de la aplicación Flask.
    """
    app = Flask(__name__, 
                template_folder='../templates',
                static_folder='../static')
    
    # 1. Cargar configuración
    config_obj = get_config()
    app.config.from_object(config_obj)
    
    # 1.1 Configurar persistencia de sesiones (Flask Standard)
    from datetime import timedelta
    # Usar el valor configurado en segundos para la duración de la sesión persistente
    duration_seconds = app.config.get('SESSION_DURATION_REMEMBER', 2592000)
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(seconds=duration_seconds)
    app.config['SESSION_REFRESH_EACH_REQUEST'] = True
    
    # 1.2 Habilitar compresión gzip (reduce transferencia ~70%)
    app.config['COMPRESS_MIMETYPES'] = [
        'text/html', 'text/css', 'text/javascript',
        'application/json', 'application/javascript',
        'text/plain', 'text/xml', 'application/xml'
    ]
    app.config['COMPRESS_LEVEL'] = 6  # Balance velocidad/compresión (1-9)
    app.config['COMPRESS_MIN_SIZE'] = 500  # Mínimo 500 bytes para comprimir
    Compress(app)
    
    # 2. Inicializar extensiones
    csrf = CSRFProtect(app)
    init_auth(app)
    
    # Inicializar sistemas de seguridad y backup
    try:
        from app.services.audit_service import init_audit_system
        init_audit_system(app)
        from app.infrastructure.backup.secure_backup import init_secure_backup_manager
        init_secure_backup_manager(app.config.get('DATABASE_PATH', 'database.sqlite'))
    except Exception as e:
        app.logger.error(f"Error inicializando sistemas de seguridad: {e}")
    
    # 3. Inicializar optimizaciones (opcional)
    try:
        from app.services.optimization_service import init_optimizations
        init_optimizations(app)
    except (ImportError, Exception):
        pass
    
    # 3.5. Inicializar Pool de Conexiones a BD
    try:
        from app.infrastructure.database.pool import initialize_db_pool
        db_path = app.config.get('DATABASE_PATH', 'database.sqlite')
        initialize_db_pool(db_path, max_connections=10)
        app.logger.info("Pool de conexiones de BD inicializado")
    except Exception as e:
        app.logger.warning(f"Pool de conexiones no disponible: {e}")
    
    # 4. Middleware de Seguridad
    SecurityMiddleware(app, app.config.get('DATABASE_PATH', 'database.sqlite'))
    
    # 5. Registrar Blueprints
    register_blueprints(app)
    
    # Exentar vistas de la API marcadas como exentas de CSRF
    try:
        from app.blueprints.api import get_csrf_exempt_views
        for view in get_csrf_exempt_views():
            csrf.exempt(view)
    except Exception as e:
        app.logger.warning(f"Error registrando exenciones CSRF: {e}")
    
    # 6. Inicializar Base de Datos (Esquema y Migraciones)
    try:
        from app.infrastructure.database.schema import init_database
        init_database()
    except Exception as e:
        app.logger.error(f"Error inicializando base de datos: {e}")
    
    # 7. Registrar manejadores de errores
    register_error_handlers(app)
    
    # 7. Registrar procesadores de contexto
    register_context_processors(app)
    
    # 8. Registrar filtros de plantilla personalizados
    register_template_filters(app)
    
    # 9. Setup Inicial
    _check_initial_setup(app)
    
    return app

def register_context_processors(app):
    """Registra procesadores de contexto para inyectar variables en plantillas."""
    
    # Cache simple para alertas (evita consulta a BD en cada request)
    _alertas_cache = {'cantidad': 0, 'expires': 0}
    
    @app.context_processor
    def inyectar_alertas():
        """
        Inyecta el conteo de alertas y versión estática en todas las plantillas.
        
        OPTIMIZACIÓN: Cache con TTL de 5 minutos para evitar consulta a BD
        en cada request.
        """
        import time
        now = time.time()
        
        # Verificar si el cache expiró (5 minutos = 300 segundos)
        if now > _alertas_cache['expires']:
            from app.domain.services import get_statistics_service
            try:
                stats_svc = get_statistics_service()
                alertas = stats_svc.obtener_alertas_sistema(solo_proximas=True)
                _alertas_cache['cantidad'] = len(alertas)
                _alertas_cache['expires'] = now + 300  # 5 minutos
            except Exception:
                _alertas_cache['cantidad'] = 0
                _alertas_cache['expires'] = now + 60  # Retry en 1 minuto si hay error
            
        return {
            'cantidad_alertas': _alertas_cache['cantidad'],
            'static_version': f"{app.config.get('STATIC_VERSION', '1.0.0')}_{int(time.time() // 3600)}", # Refresh daily/hourly salt
            'debug_mode': app.debug
        }

def register_template_filters(app):
    """Registra filtros de Jinja2 personalizados."""
    
    @app.template_filter('currency')
    def currency_filter(value):
        """Formatea un valor como moneda."""
        try:
            return f"${float(value):,.2f}"
        except (ValueError, TypeError):
            return "$0.00"

    @app.template_filter('safe_number')
    def safe_number_filter(value):
        """Filtro para números seguros."""
        try:
            if isinstance(value, (int, float)):
                return value
            return float(value) if value else 0.0
        except (ValueError, TypeError):
            return 0.0

    @app.template_filter('safe_html')
    def safe_html_filter(text):
        """
        Filtro para HTML seguro usando bleach.
        
        Sanitiza HTML permitiendo solo un subconjunto seguro de tags
        para prevenir ataques XSS (Cross-Site Scripting).
        
        Args:
            text: Texto HTML potencialmente peligroso
            
        Returns:
            HTML sanitizado con solo tags permitidos
        """
        if not text:
            return ""
        import bleach
        # Tags seguros permitidos (formato, estructura básica)
        allowed_tags = ['b', 'strong', 'i', 'em', 'u', 'br', 'p', 'span']
        # Atributos permitidos por tag (ninguno por defecto para máxima seguridad)
        allowed_attrs = {}
        return bleach.clean(text, tags=allowed_tags, attributes=allowed_attrs, strip=True)

def register_error_handlers(app):
    """Registra los manejadores de errores globales."""
    
    @app.errorhandler(400)
    def bad_request_error(error):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Bad Request', 'status': 400}), 400
        return render_template('errors/400.html', error=error), 400

    @app.errorhandler(403)
    def forbidden_error(error):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Forbidden', 'status': 403}), 403
        return render_template('errors/403.html', error=error), 403

    @app.errorhandler(404)
    def not_found_error(error):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Not Found', 'status': 404}), 404
        return render_template('errors/404.html', error=error), 404

    @app.errorhandler(429)
    def rate_limit_error(error):
        from flask import g, make_response
        retry_after = getattr(g, 'retry_after', 300)
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Too Many Requests', 'retry_after': retry_after}), 429
        response = make_response(render_template('errors/429.html', error=error, retry_after=retry_after), 429)
        response.headers['Retry-After'] = str(retry_after)
        return response

    @app.errorhandler(500)
    def internal_error(error):
        logger.critical("500 Internal Server Error", exc_info=True)
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Internal Server Error', 'status': 500}), 500
        return render_template('errors/500.html', error=error), 500

def _check_initial_setup(app):
    """Verifica si el sistema requiere configuración inicial."""
    try:
        from initial_setup import InitialSetup
        setup = InitialSetup(app.config.get('DATABASE_PATH', 'database.sqlite'))
        if setup.should_force_setup():
            print("[WARNING] SETUP INICIAL REQUERIDO. Ejecute: python initial_setup.py")
    except Exception:
        pass

# Exponer instancia global para WSGI containers (PythonAnywhere)
# que esperan 'from app import app'
app = create_app()
