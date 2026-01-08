"""
Sistema de Caché en Memoria
============================

Implementa un sistema de caché simple usando cachelib para reducir
queries repetidas a la base de datos.

Uso:
    from app.infrastructure.cache import cache, cached
    
    @cached(timeout=300)  # 5 minutos
    def get_expensive_data():
        # ...consulta pesada...
        return data
    
    # Invalidar caché manualmente
    cache.delete('get_expensive_data')
    cache.clear()  # Limpiar todo
"""

from functools import wraps
from cachelib import SimpleCache

# Instancia global del caché
# SimpleCache guarda en memoria del proceso (ideal para PythonAnywhere Free)
cache = SimpleCache(threshold=500, default_timeout=300)


def cached(timeout=300, key_prefix=None):
    """
    Decorador para cachear resultados de funciones.
    
    Args:
        timeout: Segundos que el valor permanece en caché (default: 5 min)
        key_prefix: Prefijo opcional para la clave de caché
    
    Ejemplo:
        @cached(timeout=60)
        def get_stats():
            return expensive_query()
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Generar clave única para esta llamada
            if key_prefix:
                cache_key = f"{key_prefix}:{func.__name__}"
            else:
                cache_key = func.__name__
            
            # Incluir args en la clave si existen
            if args:
                cache_key += f":{hash(args)}"
            if kwargs:
                cache_key += f":{hash(frozenset(kwargs.items()))}"
            
            # Intentar obtener del caché
            result = cache.get(cache_key)
            if result is not None:
                return result
            
            # Ejecutar función y guardar resultado
            result = func(*args, **kwargs)
            cache.set(cache_key, result, timeout=timeout)
            return result
        
        # Añadir método para invalidar este caché específico
        wrapper.invalidate = lambda: cache.delete(func.__name__)
        wrapper.cache_key = func.__name__
        
        return wrapper
    return decorator


def cached_property(timeout=300):
    """
    Decorador para cachear propiedades de clases.
    Similar a @property pero con caché.
    """
    def decorator(func):
        @wraps(func)
        def wrapper(self):
            cache_key = f"{self.__class__.__name__}:{func.__name__}:{id(self)}"
            result = cache.get(cache_key)
            if result is not None:
                return result
            result = func(self)
            cache.set(cache_key, result, timeout=timeout)
            return result
        return property(wrapper)
    return decorator


def invalidate_cache_pattern(pattern):
    """
    Invalida todas las claves que contengan el patrón dado.
    Nota: SimpleCache no soporta búsqueda por patrón directamente,
    así que limpiamos todo el caché si se necesita invalidar por patrón.
    """
    cache.clear()


# Funciones de utilidad
def clear_all_cache():
    """Limpia todo el caché."""
    cache.clear()


def get_cache_info():
    """Retorna información del estado del caché."""
    return {
        'type': 'SimpleCache',
        'threshold': 500,
        'default_timeout': 300,
        'note': 'En memoria del proceso (no persistente)'
    }
