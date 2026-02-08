"""
Middleware de seguridad para agregar headers de protección y otras medidas.
"""

from functools import wraps
from flask import request
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta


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
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://*.googleapis.com https://cdn.jsdelivr.net https://npmcdn.com; "
                "style-src-elem 'self' 'unsafe-inline' https://fonts.googleapis.com https://*.googleapis.com https://cdn.jsdelivr.net https://npmcdn.com; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://unpkg.com https://cdn.jsdelivr.net https://npmcdn.com https://cdnjs.cloudflare.com; "
                "img-src 'self' data: blob:; "
                "font-src 'self' data: https://fonts.gstatic.com https://*.gstatic.com; "
                "connect-src 'self' "
                    "https://fonts.googleapis.com https://*.googleapis.com "
                    "https://fonts.gstatic.com https://*.gstatic.com "
                    "https://unpkg.com https://cdn.jsdelivr.net https://npmcdn.com https://cdnjs.cloudflare.com "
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

            # Prevenir caching de páginas sensibles
            if request.endpoint and "login" not in request.endpoint:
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
                    req_time for req_time in self.rate_limiter[ip] 
                    if req_time > cutoff
                ]

                # Rate limiting ESTRICTO para auth: 10 intentos cada 15 minutos
                # Esto previene ataques de fuerza bruta
                recent_cutoff = now - timedelta(minutes=15)
                recent_requests = [
                    req_time for req_time in self.rate_limiter[ip] 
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
                        success=False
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
                    INSERT INTO security_logs (user_id, action, ip_address, user_agent, success, details)
                    VALUES (?, ?, ?, ?, ?, ?)
                """,
                    (None, event_type, ip, user_agent, success, details),
                )
                conn.commit()
        except Exception as e:
            # No fallar si no se puede registrar el log
            pass


def rate_limit(max_requests=30, window_minutes=15, per_user=False):
    """
    Decorador para rate limiting en rutas específicas.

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

            # Sistema de rate limiting mejorado
            import os
            import json
            from datetime import datetime, timedelta

            rate_limit_file = f"rate_limit_{identifier}_{f.__name__}.json"
            rate_limit_path = os.path.join(
                os.path.dirname(__file__), "temp", rate_limit_file
            )

            # Crear directorio temp si no existe
            os.makedirs(os.path.dirname(rate_limit_path), exist_ok=True)

            now = datetime.now()
            cutoff = now - timedelta(minutes=window_minutes)

            # Leer requests existentes
            requests = []
            if os.path.exists(rate_limit_path):
                try:
                    with open(rate_limit_path, "r") as file:
                        data = json.load(file)
                        requests = [
                            datetime.fromisoformat(req_time)
                            for req_time in data
                            if datetime.fromisoformat(req_time) > cutoff
                        ]
                except:
                    pass

            # Verificar límite
            if len(requests) >= max_requests:
                from flask import abort, g

                # Calcular tiempo hasta que expire el primer request (el más viejo en la ventana)
                if requests:
                    oldest_request = min(requests)
                    time_remaining = (
                        oldest_request + timedelta(minutes=window_minutes) - now
                    ).total_seconds()
                    g.retry_after = max(
                        int(time_remaining), 10
                    )  # Al menos 10 segundos para evitar loops instantáneos
                else:
                    g.retry_after = 60
                abort(429)

            # Registrar este request
            requests.append(now)

            # Guardar requests actualizados
            try:
                with open(rate_limit_path, "w") as file:
                    json.dump([req.isoformat() for req in requests], file)
            except:
                pass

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
    return rate_limit(max_requests, window_minutes, per_user=False)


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

            except Exception as e:
                flash(
                    "Sesión de seguridad inválida. Por favor, intente de nuevo.",
                    "danger",
                )
                return redirect(url_for("dashboard.index"))

        return f(*args, **kwargs)

    return decorated_function
