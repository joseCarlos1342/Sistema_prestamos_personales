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

import hashlib
import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request, url_for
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
    app = Flask(__name__, template_folder="../templates", static_folder="../static")

    # 1. Cargar configuración
    config_obj = get_config(config_name)
    app.config.from_object(config_obj)
    if config_obj.__name__ == "ProductionConfig":
        security_issues = config_obj.validate_security()
        if security_issues:
            raise RuntimeError(
                "Configuración de producción insegura: "
                + "; ".join(security_issues)
            )
    app.config["STATIC_VERSION"] = _resolve_static_version(
        app.static_folder, app.config.get("STATIC_VERSION", "1.0.0")
    )

    # 1.1 Configurar persistencia de sesiones (Flask Standard)
    from datetime import timedelta

    duration_seconds = app.config.get("SESSION_DURATION_REMEMBER", 2592000)
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(seconds=duration_seconds)
    app.config["SESSION_REFRESH_EACH_REQUEST"] = True

    # 1.2 Habilitar compresión gzip (reduce transferencia ~70%)
    Compress(app)
    _register_performance_headers(app)

    # 2. Inicializar extensiones
    csrf = CSRFProtect(app)
    init_auth(app)

    # Inicializar sistemas de seguridad y backup
    try:
        from app.services.audit_service import init_audit_system

        init_audit_system(app)
        from app.infrastructure.backup.secure_backup import (
            init_secure_backup_manager,
        )

        init_secure_backup_manager(
            app.config.get("DATABASE_PATH", "database.sqlite"),
            app.config.get("BACKUP_DIR", "secure_backups"),
        )
    except Exception as e:
        app.logger.error(f"Error inicializando sistemas de seguridad: {e}")

    # 3. Inicializar optimizaciones (opcional)
    if app.config.get("ENABLE_RUNTIME_OPTIMIZATIONS", False):
        try:
            from app.services.optimization_service import init_optimizations

            init_optimizations(app)
        except Exception as e:
            app.logger.warning(f"Optimizaciones de runtime no disponibles: {e}")

    # 3.5. Inicializar Pool de Conexiones a BD
    if app.config.get("ENABLE_DB_POOL", False):
        try:
            from app.infrastructure.database.pool import initialize_db_pool

            db_path = app.config.get("DATABASE_PATH", "database.sqlite")
            initialize_db_pool(db_path, max_connections=10)
            app.logger.info("Pool de conexiones de BD inicializado")
        except Exception as e:
            app.logger.warning(f"Pool de conexiones no disponible: {e}")

    # 4. Middleware de Seguridad
    security = SecurityMiddleware(
        app, app.config.get("DATABASE_PATH", "database.sqlite")
    )  # noqa: E501
    security.setup_security_headers()
    security.setup_rate_limiting()
    app.logger.info("Middleware de seguridad inicializado correctamente")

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
    if app.config.get("AUTO_INIT_DATABASE", True):
        try:
            from app.infrastructure.database.schema import init_database

            init_database()
        except Exception as e:
            if config_obj.__name__ == "ProductionConfig":
                raise RuntimeError(
                    "No se pudo validar o migrar el esquema de producción"
                ) from e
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


def _resolve_static_version(static_folder, fallback):
    """Obtiene una versión estable a partir de bundles generados."""
    configured = os.environ.get("STATIC_VERSION")
    if configured:
        return configured

    dist_path = Path(static_folder) / "dist"
    bundle_files = sorted(dist_path.rglob("*.bundle.*"))
    if not bundle_files:
        return fallback

    digest = hashlib.sha256()
    for bundle_file in bundle_files:
        digest.update(bundle_file.name.encode("utf-8"))
        digest.update(bundle_file.read_bytes())
    return digest.hexdigest()[:12]


def _register_performance_headers(app):
    """Registra medición de duración HTTP cuando se habilita explícitamente."""
    if not app.config.get("ENABLE_PERFORMANCE_HEADERS", False):
        return

    import time
    from flask import g

    @app.before_request
    def start_request_timer():
        g.request_started_at = time.perf_counter()

    @app.after_request
    def add_server_timing(response):
        started_at = getattr(g, "request_started_at", None)
        if started_at is not None:
            elapsed_ms = (time.perf_counter() - started_at) * 1000
            sql_count = getattr(g, "sql_query_count", 0)
            sql_time_ms = getattr(g, "sql_query_time_ms", 0.0)
            timing = f"app;dur={elapsed_ms:.1f}"
            if sql_count:
                timing += f', sql;dur={sql_time_ms:.1f};desc="{sql_count} queries"'
            response.headers["Server-Timing"] = timing
        return response


def register_context_processors(app):
    """Registra procesadores de contexto para inyectar variables en plantillas."""

    # Cache simple para alertas (evita consulta a BD en cada request)
    _alertas_cache = {"cantidad": 0, "expires": 0}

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
        if now > _alertas_cache["expires"]:
            from app.domain.services import get_statistics_service

            try:
                stats_svc = get_statistics_service()
                alertas = stats_svc.obtener_alertas_sistema(solo_proximas=True)
                _alertas_cache["cantidad"] = len(alertas)
                _alertas_cache["expires"] = now + 300  # 5 minutos
            except Exception:
                _alertas_cache["cantidad"] = 0
                _alertas_cache["expires"] = now + 60  # Retry en 1 minuto si hay error

        return {
            "cantidad_alertas": _alertas_cache["cantidad"],
            # La versión solo cambia cuando cambia el despliegue. Un salt horario
            # invalida el caché de todos los assets aunque su contenido no cambie.
            "static_version": app.config.get("STATIC_VERSION", "1.0.0"),
            "debug_mode": app.debug,
        }

    @app.template_global("static_asset")
    def static_asset(filename):
        """Devuelve bundle de página en producción o fuente en desarrollo."""
        if app.config.get("USE_BUNDLES", False) and filename.startswith(
            "css/pages/"
        ):
            page_name = Path(filename).stem
            bundle = f"dist/pages/{page_name}.bundle.css"
            if (Path(app.static_folder) / bundle).exists():
                return url_for("static", filename=bundle)
        return url_for("static", filename=filename)


def register_template_filters(app):
    """Registra filtros de Jinja2 personalizados."""

    @app.template_filter("currency")
    def currency_filter(value):
        """Formatea un valor como moneda."""
        try:
            return f"${float(value):,.2f}"
        except (ValueError, TypeError):
            return "$0.00"

    @app.template_filter("safe_number")
    def safe_number_filter(value):
        """Filtro para números seguros."""
        try:
            if isinstance(value, (int, float)):
                return value
            return float(value) if value else 0.0
        except (ValueError, TypeError):
            return 0.0

    @app.template_filter("safe_html")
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
        allowed_tags = ["b", "strong", "i", "em", "u", "br", "p", "span"]
        # Atributos permitidos por tag (ninguno por defecto para máxima seguridad)
        allowed_attrs = {}
        return bleach.clean(
            text, tags=allowed_tags, attributes=allowed_attrs, strip=True
        )


def register_error_handlers(app):
    """Registra los manejadores de errores globales."""

    @app.errorhandler(400)
    def bad_request_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Bad Request", "status": 400}), 400
        return render_template("errors/400.html", error=error), 400

    @app.errorhandler(403)
    def forbidden_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Forbidden", "status": 403}), 403
        return render_template("errors/403.html", error=error), 403

    @app.errorhandler(404)
    def not_found_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not Found", "status": 404}), 404
        return render_template("errors/404.html", error=error), 404

    @app.errorhandler(429)
    def rate_limit_error(error):
        from flask import g, make_response

        retry_after = getattr(g, "retry_after", 300)
        if request.path.startswith("/api/"):
            return (
                jsonify({"error": "Too Many Requests", "retry_after": retry_after}),
                429,
            )
        response = make_response(
            render_template("errors/429.html", error=error, retry_after=retry_after),
            429,
        )
        response.headers["Retry-After"] = str(retry_after)
        return response

    @app.errorhandler(500)
    def internal_error(error):
        logger.critical("500 Internal Server Error", exc_info=True)
        if request.path.startswith("/api/"):
            return (
                jsonify({"error": "Internal Server Error", "status": 500}),
                500,
            )
        return render_template("errors/500.html", error=error), 500


def _check_initial_setup(app):
    """Verifica si el sistema requiere configuración inicial."""
    try:
        from scripts.initial_setup import InitialSetup

        setup = InitialSetup(app.config.get("DATABASE_PATH", "database.sqlite"))
        if setup.should_force_setup():
            print("[WARNING] SETUP INICIAL REQUERIDO. Ejecute: python initial_setup.py")
    except Exception:
        pass
