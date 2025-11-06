"""
Sistema de Cache Inteligente para Optimización de Rendimiento
Reduce consultas a base de datos y mejora velocidad de respuesta
"""

import time
import hashlib
import threading
from functools import wraps
from typing import Any, Dict, Optional, Callable
from datetime import datetime, timedelta

class SmartCache:
    """Cache inteligente con TTL y limpieza automática"""
    
    def __init__(self, default_ttl: int = 300):  # 5 minutos por defecto
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.default_ttl = default_ttl
        # THREAD SAFETY: Lock para operaciones concurrentes
        self._lock = threading.RLock()
        self.stats = {
            'hits': 0,
            'misses': 0,
            'sets': 0,
            'clears': 0
        }
    
    def _generate_key(self, func_name: str, args: tuple, kwargs: dict) -> str:
        """Generar clave única para función y parámetros"""
        key_data = f"{func_name}:{str(args)}:{str(sorted(kwargs.items()))}"
        return hashlib.md5(key_data.encode()).hexdigest()
    
    def _is_expired(self, entry: Dict[str, Any]) -> bool:
        """Verificar si una entrada ha expirado"""
        return time.time() > entry['expires_at']
    
    def get(self, key: str) -> Optional[Any]:
        """Obtener valor del cache con thread safety"""
        with self._lock:
            if key not in self.cache:
                self.stats['misses'] += 1
                return None
            
            entry = self.cache[key]
            if self._is_expired(entry):
                del self.cache[key]
                self.stats['misses'] += 1
                return None
            
            self.stats['hits'] += 1
            return entry['value']
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """Guardar valor en cache con thread safety"""
        with self._lock:
            expires_at = time.time() + (ttl or self.default_ttl)
            self.cache[key] = {
                'value': value,
                'expires_at': expires_at,
                'created_at': time.time()
            }
            self.stats['sets'] += 1
    
    def clear_expired(self) -> int:
        """Limpiar entradas expiradas con thread safety"""
        with self._lock:
            expired_keys = [
                key for key, entry in self.cache.items() 
                if self._is_expired(entry)
            ]
            
            for key in expired_keys:
                del self.cache[key]
            
            return len(expired_keys)
    
    def clear_all(self) -> None:
        """Limpiar todo el cache con thread safety"""
        with self._lock:
            self.cache.clear()
            self.stats['clears'] += 1
    
    def get_stats(self) -> Dict[str, Any]:
        """Obtener estadísticas del cache con thread safety"""
        with self._lock:
            total_requests = self.stats['hits'] + self.stats['misses']
            hit_rate = (self.stats['hits'] / total_requests * 100) if total_requests > 0 else 0
            
            return {
                **self.stats,
                'cache_size': len(self.cache),
                'hit_rate': f"{hit_rate:.1f}%"
            }

# Instancia global del cache
smart_cache = SmartCache()

def cache_result(ttl: int = 300, key_prefix: str = ""):
    """
    Decorador para cachear resultados de funciones
    
    Args:
        ttl: Tiempo de vida en segundos
        key_prefix: Prefijo para la clave del cache
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Generar clave del cache
            cache_key = smart_cache._generate_key(
                f"{key_prefix}{func.__name__}", args, kwargs
            )
            
            # Intentar obtener del cache
            cached_result = smart_cache.get(cache_key)
            if cached_result is not None:
                return cached_result
            
            # Ejecutar función y cachear resultado
            result = func(*args, **kwargs)
            smart_cache.set(cache_key, result, ttl)
            
            return result
        return wrapper
    return decorator

def cache_database_query(ttl: int = 180):
    """Cache específico para consultas de base de datos (3 minutos)"""
    return cache_result(ttl=ttl, key_prefix="db_")

def cache_calculation(ttl: int = 600):
    """Cache para cálculos complejos (10 minutos)"""
    return cache_result(ttl=ttl, key_prefix="calc_")

def cache_dashboard_data(ttl: int = 60):
    """Cache para datos del dashboard (1 minuto)"""
    return cache_result(ttl=ttl, key_prefix="dash_")

def invalidate_cache_for_client(client_id: int):
    """Invalidar cache relacionado con un cliente específico con thread safety"""
    with smart_cache._lock:
        keys_to_remove = []
        for key in smart_cache.cache.keys():
            if f"client_{client_id}" in key or f"cliente_{client_id}" in key:
                keys_to_remove.append(key)
        
        for key in keys_to_remove:
            smart_cache.cache.pop(key, None)

def invalidate_dashboard_cache():
    """Invalidar cache del dashboard cuando hay cambios importantes con thread safety"""
    with smart_cache._lock:
        keys_to_remove = []
        for key in smart_cache.cache.keys():
            if key.startswith("dash_") or "dashboard" in key:
                keys_to_remove.append(key)

        for key in keys_to_remove:
            smart_cache.cache.pop(key, None)

def invalidate_loan_cache(loan_id: int):
    """Invalidar cache relacionado con un préstamo específico con thread safety"""
    with smart_cache._lock:
        keys_to_remove = []
        for key in smart_cache.cache.keys():
            if f"loan_{loan_id}" in key or f"prestamo_{loan_id}" in key:
                keys_to_remove.append(key)

        for key in keys_to_remove:
            smart_cache.cache.pop(key, None)

# Limpieza automática cada 5 minutos
import threading
import time

def auto_cleanup():
    """Limpieza automática del cache en background"""
    while True:
        try:
            time.sleep(300)  # 5 minutos
            expired_count = smart_cache.clear_expired()
            if expired_count > 0:
                print(f"[CACHE] Limpiadas {expired_count} entradas expiradas")
        except Exception as e:
            print(f"[CACHE ERROR] Error en limpieza automática: {e}")
            time.sleep(60)  # Esperar 1 minuto antes de reintentar

# Iniciar hilo de limpieza automática
cleanup_thread = threading.Thread(target=auto_cleanup, daemon=True)
cleanup_thread.start()