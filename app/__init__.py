# -*- coding: utf-8 -*-
"""
Sistema de Préstamos Personales - Application Factory
====================================================
Implementación del patrón Factory para la creación y configuración de la app Flask.
"""

import os
from flask import Flask, jsonify, render_template, request, session
from flask_wtf.csrf import CSRFProtect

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
    
    # 4. Middleware de Seguridad
    SecurityMiddleware(app, app.config.get('DATABASE_PATH', 'database.sqlite'))
    
    # 5. Registrar Blueprints
    register_blueprints(app)
    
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
    
    @app.context_processor
    def inyectar_alertas():
        """Inyecta el conteo de alertas y versión estática en todas las plantillas."""
        from app.domain.services import get_statistics_service
        try:
            stats_svc = get_statistics_service()
            alertas = stats_svc.obtener_alertas_sistema(solo_proximas=True)
            cantidad = len(alertas)
        except Exception:
            cantidad = 0
            
        return {
            'cantidad_alertas': cantidad,
            'static_version': app.config.get('STATIC_VERSION', '1.0.0')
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
        """Filtro para HTML seguro, solo permite tags básicos."""
        if not text:
            return ""
        import re
        # Permitir solo tags básicos seguros
        allowed_tags = r'<(b|strong|i|em|u|br|p|span)(\s[^>]*)?>'
        # Remover scripts y tags peligrosos
        text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.IGNORECASE | re.DOTALL)
        return text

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
