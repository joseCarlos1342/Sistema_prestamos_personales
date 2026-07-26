"""
Middleware de seguridad para agregar headers de protección y otras medidas.
"""

from functools import wraps
from flask import current_app, request
import sqlite3
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta


_DECORATOR_RATE_LIMITS = defaultdict(list)
_DECORATOR_RATE_LIMITS_LOCK = threading.RLock()
_SHARED_RATE_LIMIT_PATHS = set()


class SecurityMiddleware:
    """Middleware para aplicar medidas de seguridad."""

    def __init__(self, app, db_path):
        self.app = app
        self.db_path = db_path
        self.rate_limiter = defaultdict(list)

    def clear_rate_limit(self, ip=None):
        """Limpia el rate limiting para una IP específica o todas."""
        if ip:
            self.rate_limiter[ip] = []
        else:
            self.rate_limiter.clear()
        self.setup_security_headers()
        self.setup_rate_limiting()

    def setup_security_headers(self):
        """Configura headers de seguridad."""

        @self.app.after_request
        def add_security_headers(response):
            # Content Security Policy - Configuración segura
            # Permite: Google Fonts, HTMX, Chart.js, PWA y Dropbox backups
            csp = (
                "default-src 'self'; "
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://*.googleapis.com https://cdn.jsdelivr.net https://npmcdn.com; "  # noqa: E501
                "style-src-elem 'self' 'unsafe-inline' https://fonts.googleapis.com https://*.googleapis.com https://cdn.jsdelivr.net https://npmcdn.com; "  # noqa: E501
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://unpkg.com https://cdn.jsdelivr.net https://npmcdn.com https://cdnjs.cloudflare.com; "  # noqa: E501
                "img-src 'self' data: blob:; "
                "font-src 'self' data: https://fonts.gstatic.com https://*.gstatic.com; "  # noqa: E501
                "connect-src 'self' "
                "https://fonts.googleapis.com https://*.googleapis.com "
                "https://fonts.gstatic.com https://*.gstatic.com "
                "https://unpkg.com https://cdn.jsdelivr.net https://npmcdn.com https://cdnjs.cloudflare.com "  # noqa: E501
                "https://api.dropboxapi.com https://content.dropboxapi.com; "
                "worker-src 'self' blob:; "
                "manifest-src 'self'; "
                "frame-ancestors 'none'; "
                "base-uri 'self'; "
                "form-action 'self';"
            )

            # Solo forzar HTTPS si no estamos en DEBUG y es una conexión externa
            if not self.app.config.get("DEBUG") and request.is_secure:
                csp += " upgrade-insecure-requests"

            response.headers["Content-Security-Policy"] = csp

            # Prevenir clickjacking
            response.headers["X-Frame-Options"] = "DENY"

            # Prevenir MIME sniffing
            response.headers["X-Content-Type-Options"] = "nosniff"

            # XSS Protection
            response.headers["X-XSS-Protection"] = "1; mode=block"

            # Referrer Policy
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

            # Cross-Origin Policies (nuevos headers)
            response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
            response.headers["Cross-Origin-Resource-Policy"] = "same-origin"

            # Permissions Policy (antes Feature Policy)
            response.headers["Permissions-Policy"] = (
                "geolocation=(), "
                "microphone=(), "
                "camera=(), "
                "payment=(), "
                "usb=(), "
                "magnetometer=(), "
                "gyroscope=(), "
                "accelerometer=()"
            )

            # Forzar HTTPS en producción con configuración mejorada
            if not self.app.config.get("DEBUG"):
                response.headers["Strict-Transport-Security"] = (
                    "max-age=31536000; includeSubDomains; preload"
                )

            # Los assets públicos deben poder reutilizarse entre navegaciones.
            # Las respuestas HTML/API siguen siendo privadas porque pueden
            # contener información financiera o dependiente de la sesión.
            is_static_asset = request.endpoint == "static" or request.path.startswith(
                "/static/"
            )
            is_pwa_metadata = request.path in {"/sw.js", "/manifest.json"}

            if is_static_asset:
                if request.args.get("v") or request.path.startswith("/static/dist/"):
                    response.headers["Cache-Control"] = (
                        "public, max-age=31536000, immutable"
                    )
                else:
                    response.headers["Cache-Control"] = "public, max-age=3600"
                response.headers.pop("Pragma", None)
                response.headers.pop("Expires", None)
            elif is_pwa_metadata:
                # El navegador debe revalidar el SW y el manifest para detectar
                # nuevas versiones, pero puede conservar la respuesta en caché.
                response.headers["Cache-Control"] = "no-cache"
                response.headers.pop("Pragma", None)
                response.headers.pop("Expires", None)
            else:
                response.headers["Cache-Control"] = (
                    "no-cache, no-store, must-revalidate"
                )
                response.headers["Pragma"] = "no-cache"
                response.headers["Expires"] = "0"

            return response

    def setup_rate_limiting(self):
        """Configura rate limiting básico con protección estricta para auth."""

        @self.app.before_request
        def rate_limit():
            # Solo aplicar a rutas sensibles
            sensitive_endpoints = ["login", "forgot_password", "auth.login"]

            if request.endpoint in sensitive_endpoints:
                ip = request.environ.get("HTTP_X_REAL_IP", request.remote_addr)
                now = datetime.now()

                # Limpiar requests antiguos (más de 1 hora)
                cutoff = now - timedelta(hours=1)
                self.rate_limiter[ip] = [
                    req_time for req_time in self.rate_limiter[ip] if req_time > cutoff
                ]

                # Rate limiting ESTRICTO para auth: 10 intentos cada 15 minutos
                # Esto previene ataques de fuerza bruta
                recent_cutoff = now - timedelta(minutes=15)
                recent_requests = [
                    req_time
                    for req_time in self.rate_limiter[ip]
                    if req_time > recent_cutoff
                ]

                if len(recent_requests) >= 10:
                    from flask import abort, g

                    # Calcular tiempo restante
                    oldest_req = min(recent_requests)
                    time_remaining = (
                        oldest_req + timedelta(minutes=15) - now
                    ).total_seconds()
                    g.retry_after = max(int(time_remaining), 60)

                    # Log del intento bloqueado
                    self.log_security_event(
                        "RATE_LIMIT_EXCEEDED",
                        f"IP {ip} bloqueada por exceder límite de intentos",
                        success=False,
                    )
                    abort(429)  # Too Many Requests

                # Registrar este request
                self.rate_limiter[ip].append(now)

    def log_security_event(self, event_type, details, success=True):
        """Registra eventos de seguridad."""
        try:
            ip = request.environ.get("HTTP_X_REAL_IP", request.remote_addr)
            user_agent = request.headers.get("User-Agent", "")

            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO security_logs (
                        user_id, action, ip_address, user_agent, success,
                        details
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """,
                    (None, event_type, ip, user_agent, success, details),
                )
                conn.commit()
        except (OSError, sqlite3.Error):
            # No fallar si no se puede registrar el log
            pass


def _consume_shared_rate_limit(identifier, endpoint, max_requests, window_minutes):
    """Consume un intento de rate limit en SQLite para endpoints de auth."""
    database_path = current_app.config.get("DATABASE_PATH", "database.sqlite")
    now = time.time()
    cutoff = now - (window_minutes * 60)

    if database_path not in _SHARED_RATE_LIMIT_PATHS:
        with _DECORATOR_RATE_LIMITS_LOCK:
            if database_path not in _SHARED_RATE_LIMIT_PATHS:
                with sqlite3.connect(database_path, timeout=2) as connection:
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS rate_limit_events (
                            identifier TEXT NOT NULL,
                            endpoint TEXT NOT NULL,
                            created_at REAL NOT NULL
                        )
                        """
                    )
                    connection.execute(
                        """
                        CREATE INDEX IF NOT EXISTS idx_rate_limit_events_lookup
                        ON rate_limit_events (identifier, endpoint, created_at)
                        """
                    )
                _SHARED_RATE_LIMIT_PATHS.add(database_path)

    with sqlite3.connect(database_path, timeout=2) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            """
            DELETE FROM rate_limit_events
            WHERE identifier = ? AND endpoint = ? AND created_at <= ?
            """,
            (identifier, endpoint, cutoff),
        )
        row = connection.execute(
            """
            SELECT COUNT(*), MIN(created_at)
            FROM rate_limit_events
            WHERE identifier = ? AND endpoint = ?
            """,
            (identifier, endpoint),
        ).fetchone()
        if row[0] >= max_requests:
            oldest = row[1] or now
            return max(int(oldest + window_minutes * 60 - now), 10)

        connection.execute(
            """
            INSERT INTO rate_limit_events (identifier, endpoint, created_at)
            VALUES (?, ?, ?)
            """,
            (identifier, endpoint, now),
        )
    return None


def rate_limit(max_requests=30, window_minutes=15, per_user=False, shared=False):
    """
    Decorador para rate limiting en rutas específicas.

    El estado es local al worker para evitar I/O en cada request. El despliegue
    objetivo usa un único worker; en múltiples workers debe colocarse un límite
    compartido delante de la aplicación (proxy/WAF o almacenamiento central).

    Args:
        max_requests: Máximo número de requests
        window_minutes: Ventana de tiempo en minutos
        per_user: Si True, aplica el límite por usuario autenticado
    """

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Determinar clave para rate limiting
            if per_user:
                from flask import session

                user_id = session.get("username", "anonymous")
                identifier = f"user_{user_id}"
            else:
                ip = _obtener_ip_segura(request)
                identifier = f"ip_{ip.replace('.', '_').replace(':', '_')}"

            now = datetime.now()
            cutoff = now - timedelta(minutes=window_minutes)
            rate_limit_key = (identifier, f.__name__)

            if shared:
                from flask import abort, g

                retry_after = _consume_shared_rate_limit(
                    identifier, f.__name__, max_requests, window_minutes
                )
                if retry_after is not None:
                    g.retry_after = retry_after
                    abort(429)
            else:
                with _DECORATOR_RATE_LIMITS_LOCK:
                    requests = [
                        request_time
                        for request_time in _DECORATOR_RATE_LIMITS[rate_limit_key]
                        if request_time > cutoff
                    ]

                    if len(requests) >= max_requests:
                        from flask import abort, g

                        oldest_request = min(requests)
                        time_remaining = (
                            oldest_request + timedelta(minutes=window_minutes) - now
                        ).total_seconds()
                        g.retry_after = max(int(time_remaining), 10)
                        abort(429)

                    requests.append(now)
                    _DECORATOR_RATE_LIMITS[rate_limit_key] = requests

                    # Evitar que IPs/usuarios efímeros acumulen claves indefinidamente.
                    if len(_DECORATOR_RATE_LIMITS) > 1024:
                        stale_before = now - timedelta(hours=1)
                        stale_keys = [
                            key
                            for key, timestamps in _DECORATOR_RATE_LIMITS.items()
                            if not timestamps or max(timestamps) <= stale_before
                        ]
                        for stale_key in stale_keys:
                            del _DECORATOR_RATE_LIMITS[stale_key]

            return f(*args, **kwargs)

        return decorated_function

    return decorator


def _obtener_ip_segura(request) -> str:
    """
    Obtiene la IP real del cliente de forma segura, resistente a bypass.

    Args:
        request: Objeto request de Flask

    Returns:
        IP address del cliente validada
    """
    import ipaddress
    import re

    # Lista de headers que podrían contener la IP real
    # Ordenados por confiabilidad
    headers_ip = [
        "HTTP_CF_CONNECTING_IP",  # Cloudflare
        "HTTP_X_REAL_IP",  # Nginx
        "HTTP_X_FORWARDED_FOR",  # Proxies estándar
        "HTTP_X_CLIENT_IP",  # Algunos proxies
        "HTTP_X_CLUSTER_CLIENT_IP",  # Clusters
    ]

    # Función auxiliar para validar IP
    def _es_ip_valida(ip_str: str) -> bool:
        try:
            # Limpiar la IP
            ip_str = ip_str.strip()

            # Validar formato básico
            if not re.match(r"^[0-9a-fA-F.:]+$", ip_str):
                return False

            # Intentar parsear como IP
            ip_obj = ipaddress.ip_address(ip_str)

            # Rechazar IPs privadas en headers (posible spoofing)
            # Excepto si viene de remote_addr directamente
            if ip_obj.is_private and ip_str != request.remote_addr:
                return False

            # Rechazar loopback, multicast, etc.
            if ip_obj.is_loopback or ip_obj.is_multicast or ip_obj.is_reserved:
                return False

            return True

        except (ValueError, TypeError):
            return False

    # Buscar IP válida en headers
    for header in headers_ip:
        header_value = request.environ.get(header)
        if not header_value:
            continue

        # X-Forwarded-For puede tener múltiples IPs
        if header == "HTTP_X_FORWARDED_FOR":
            # Tomar la primera IP (cliente original)
            ips = [ip.strip() for ip in header_value.split(",")]
            for ip in ips:
                if _es_ip_valida(ip):
                    return ip
        else:
            # Headers de IP única
            if _es_ip_valida(header_value):
                return header_value

    # Fallback a remote_addr (siempre presente)
    return request.remote_addr or "127.0.0.1"


# =============================================================================
# DECORADORES ESPECÍFICOS DE RATE LIMITING
# =============================================================================


def rate_limit_auth(max_requests=5, window_minutes=5):
    """Rate limiting estricto para endpoints de autenticación."""
    return rate_limit(
        max_requests, window_minutes, per_user=False, shared=True
    )


def rate_limit_api(max_requests=100, window_minutes=15):
    """Rate limiting para endpoints de API."""
    return rate_limit(max_requests, window_minutes, per_user=True)


def rate_limit_forms(max_requests=30, window_minutes=10):
    """Rate limiting para formularios críticos."""
    return rate_limit(max_requests, window_minutes, per_user=True)


def rate_limit_admin(max_requests=50, window_minutes=15):
    """Rate limiting para funciones administrativas."""
    return rate_limit(max_requests, window_minutes, per_user=True)


def validate_csrf_token(f):
    """
    Decorador para validar explícitamente el token CSRF en endpoints críticos.
    Proporciona una capa adicional de seguridad sobre CSRFProtect global.
    """
    from flask import flash, redirect, url_for
    from flask_wtf.csrf import validate_csrf

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if request.method in ["POST", "PUT", "DELETE", "PATCH"]:
            try:
                # Intentar obtener token de diferentes fuentes
                token = (
                    request.form.get("csrf_token")
                    or request.headers.get("X-CSRFToken")
                    or request.headers.get("X-CSRF-Token")
                )

                if not token:
                    flash(
                        "Token de seguridad faltante. Por favor, recargue la página.",
                        "danger",
                    )
                    return redirect(url_for("dashboard.index"))

                # Validar token usando Flask-WTF
                validate_csrf(token)

            except Exception:
                flash(
                    "Sesión de seguridad inválida. Por favor, intente de nuevo.",
                    "danger",
                )
                return redirect(url_for("dashboard.index"))

        return f(*args, **kwargs)

    return decorated_function
