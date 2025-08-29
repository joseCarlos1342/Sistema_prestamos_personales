"""
Middleware de seguridad para agregar headers de protección y otras medidas.
"""

from functools import wraps
from flask import request, g
import time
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
            # Content Security Policy
            response.headers['Content-Security-Policy'] = (
                "default-src 'self'; "
                "style-src 'self' 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; "
                "font-src 'self'; "
                "connect-src 'self'"
            )
            
            # Prevenir clickjacking
            response.headers['X-Frame-Options'] = 'DENY'
            
            # Prevenir MIME sniffing
            response.headers['X-Content-Type-Options'] = 'nosniff'
            
            # XSS Protection
            response.headers['X-XSS-Protection'] = '1; mode=block'
            
            # Referrer Policy
            response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
            
            # Forzar HTTPS en producción
            if not self.app.config.get('DEBUG'):
                response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
            
            # Prevenir caching de páginas sensibles
            if request.endpoint and 'login' not in request.endpoint:
                response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
                response.headers['Pragma'] = 'no-cache'
                response.headers['Expires'] = '0'
            
            return response
    
    def setup_rate_limiting(self):
        """Configura rate limiting básico."""
        @self.app.before_request
        def rate_limit():
            # Solo aplicar a rutas sensibles
            if request.endpoint in ['login', 'forgot_password']:
                ip = request.environ.get('HTTP_X_REAL_IP', request.remote_addr)
                now = datetime.now()
                
                # Limpiar requests antiguos (más de 1 hora)
                cutoff = now - timedelta(hours=1)
                self.rate_limiter[ip] = [
                    req_time for req_time in self.rate_limiter[ip] 
                    if req_time > cutoff
                ]
                
                # Rate limiting moderado: 20 intentos por hora (más razonable)
                if len(self.rate_limiter[ip]) >= 20:
                    from flask import abort
                    abort(429)  # Too Many Requests
                
                # Registrar este request
                self.rate_limiter[ip].append(now)
    
    def log_security_event(self, event_type, details, success=True):
        """Registra eventos de seguridad."""
        try:
            ip = request.environ.get('HTTP_X_REAL_IP', request.remote_addr)
            user_agent = request.headers.get('User-Agent', '')
            
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO security_logs (user_id, action, ip_address, user_agent, success, details)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (None, event_type, ip, user_agent, success, details))
                conn.commit()
        except Exception as e:
            # No fallar si no se puede registrar el log
            pass


def rate_limit(max_requests=30, window_minutes=15):
    """
    Decorador para rate limiting en rutas específicas.
    
    Args:
        max_requests: Máximo número de requests
        window_minutes: Ventana de tiempo en minutos
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            ip = request.environ.get('HTTP_X_REAL_IP', request.remote_addr)
            
            # Usar un sistema simple basado en archivos/memoria
            # En producción se podría usar Redis
            import os
            import json
            from datetime import datetime, timedelta
            
            rate_limit_file = f'rate_limit_{ip.replace(".", "_")}.json'
            rate_limit_path = os.path.join(os.path.dirname(__file__), 'temp', rate_limit_file)
            
            # Crear directorio temp si no existe
            os.makedirs(os.path.dirname(rate_limit_path), exist_ok=True)
            
            now = datetime.now()
            cutoff = now - timedelta(minutes=window_minutes)
            
            # Leer requests existentes
            requests = []
            if os.path.exists(rate_limit_path):
                try:
                    with open(rate_limit_path, 'r') as file:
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
                from flask import abort
                abort(429)
            
            # Registrar este request
            requests.append(now)
            
            # Guardar requests actualizados
            try:
                with open(rate_limit_path, 'w') as file:
                    json.dump([req.isoformat() for req in requests], file)
            except:
                pass
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator