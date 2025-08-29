"""
Gestor Maestro de Optimizaciones
Coordina todas las optimizaciones del sistema para máximo rendimiento
"""

import os
import time
import threading
from typing import Dict, List, Any, Optional
from functools import wraps

# Importar todos los módulos de optimización
from cache_manager import smart_cache, cache_database_query, cache_calculation, cache_dashboard_data
from db_pool import initialize_db_pool, get_db_pool, health_check
from db_optimizer import db_optimizer, optimize_database

class OptimizationManager:
    """Gestor central de todas las optimizaciones del sistema"""
    
    def __init__(self, app=None):
        self.app = app
        self.optimizations_enabled = True
        self.optimization_stats = {
            'cache_hits': 0,
            'db_pool_hits': 0,
            'optimizations_applied': 0,
            'performance_improvements': []
        }
        self.last_optimization = None
        
    def init_app(self, app):
        """Inicializar optimizaciones con la app Flask"""
        self.app = app
        
        # Configurar todas las optimizaciones
        self.setup_database_optimizations()
        self.setup_cache_system()
        self.setup_performance_monitoring()
        self.setup_automatic_optimizations()
        
        # Registrar rutas de optimización
        self.register_optimization_routes()
        
        print("OK: Sistema de optimizaciones inicializado correctamente")
    
    def setup_database_optimizations(self):
        """Configurar optimizaciones de base de datos"""
        try:
            # Inicializar pool de conexiones
            db_path = self.app.config.get('DATABASE_PATH', 'database.sqlite')
            max_connections = self.app.config.get('DB_POOL_SIZE', 10)
            
            initialize_db_pool(db_path, max_connections)
            
            # Optimizar base de datos automáticamente
            optimization_result = optimize_database()
            self.optimization_stats['optimizations_applied'] += optimization_result.get('indexes_created', 0)
            
            print(f"DB: Base de datos optimizada: {optimization_result['indexes_created']} indices verificados")
            
        except Exception as e:
            print(f"WARNING: Error configurando optimizaciones de BD: {e}")
    
    def setup_cache_system(self):
        """Configurar sistema de cache inteligente"""
        try:
            # Cache ya inicializado globalmente, solo configuramos parámetros
            cache_config = self.app.config.get('CACHE_CONFIG', {})
            default_ttl = cache_config.get('default_ttl', 300)
            
            # Configurar TTL por tipo de cache
            smart_cache.default_ttl = default_ttl
            
            print(f"CACHE: Sistema de cache configurado (TTL: {default_ttl}s)")
            
        except Exception as e:
            print(f"WARNING: Error configurando cache: {e}")
    
    def setup_performance_monitoring(self):
        """Configurar monitoreo de rendimiento"""
        try:
            # Iniciar hilo de monitoreo en background
            monitoring_thread = threading.Thread(
                target=self.performance_monitoring_loop,
                daemon=True
            )
            monitoring_thread.start()
            
            print("MONITOR: Monitoreo de rendimiento iniciado")
            
        except Exception as e:
            print(f"WARNING: Error configurando monitoreo: {e}")
    
    def setup_automatic_optimizations(self):
        """Configurar optimizaciones automáticas"""
        try:
            # Optimización automática cada 30 minutos
            auto_optimization_thread = threading.Thread(
                target=self.auto_optimization_loop,
                daemon=True
            )
            auto_optimization_thread.start()
            
            print("AUTO: Optimizaciones automaticas configuradas")
            
        except Exception as e:
            print(f"WARNING: Error configurando optimizaciones automaticas: {e}")
    
    def performance_monitoring_loop(self):
        """Loop de monitoreo de rendimiento en background"""
        while self.optimizations_enabled:
            try:
                # Obtener estadísticas del cache
                cache_stats = smart_cache.get_stats()
                self.optimization_stats['cache_hits'] = cache_stats.get('hits', 0)
                
                # Obtener estadísticas del pool de BD
                try:
                    db_pool = get_db_pool()
                    db_stats = db_pool.get_stats()
                    self.optimization_stats['db_pool_hits'] = db_stats.get('pool_hits', 0)
                except:
                    pass
                
                # Limpiar cache expirado
                expired_count = smart_cache.clear_expired()
                if expired_count > 0:
                    print(f"🧹 Limpiadas {expired_count} entradas de cache expiradas")
                
                # Verificar salud del pool de BD
                health = health_check()
                if health.get('status') != 'healthy':
                    print(f"WARNING: Problema en pool de BD: {health.get('error', 'Desconocido')}")
                
            except Exception as e:
                print(f"Error en monitoreo: {e}")
            
            # Esperar 5 minutos antes del siguiente check
            time.sleep(300)
    
    def auto_optimization_loop(self):
        """Loop de optimizaciones automáticas"""
        while self.optimizations_enabled:
            try:
                # Esperar 30 minutos
                time.sleep(1800)
                
                print("AUTO: Ejecutando optimizaciones automáticas...")
                
                # Re-optimizar base de datos
                result = optimize_database()
                if result.get('success'):
                    print(f"OK: BD re-optimizada en {result['optimization_time']}s")
                
                # Limpiar cache si está muy lleno
                cache_stats = smart_cache.get_stats()
                if cache_stats.get('cache_size', 0) > 1000:
                    smart_cache.clear_all()
                    print("🧹 Cache limpiado por tamaño excesivo")
                
                self.last_optimization = time.time()
                
            except Exception as e:
                print(f"Error en optimización automática: {e}")
    
    def register_optimization_routes(self):
        """Registrar rutas de optimización en Flask"""
        if not self.app:
            return
        
        @self.app.route('/api/optimization/stats')
        def optimization_stats():
            """API para obtener estadísticas de optimización"""
            return {
                'success': True,
                'stats': self.get_comprehensive_stats(),
                'last_optimization': self.last_optimization,
                'optimizations_enabled': self.optimizations_enabled
            }
        
        @self.app.route('/api/optimization/trigger', methods=['POST'])
        def trigger_optimization():
            """API para disparar optimización manual"""
            try:
                result = self.run_full_optimization()
                return {'success': True, 'result': result}
            except Exception as e:
                return {'success': False, 'error': str(e)}, 500
        
        @self.app.route('/api/optimization/cache/clear', methods=['POST'])
        def clear_cache():
            """API para limpiar cache"""
            try:
                smart_cache.clear_all()
                return {'success': True, 'message': 'Cache limpiado'}
            except Exception as e:
                return {'success': False, 'error': str(e)}, 500
    
    def run_full_optimization(self) -> Dict[str, Any]:
        """Ejecutar optimización completa del sistema"""
        start_time = time.time()
        results = []
        
        try:
            # Optimizar base de datos
            db_result = optimize_database()
            results.append({
                'component': 'database',
                'success': db_result.get('success', False),
                'details': f"{db_result.get('indexes_created', 0)} índices verificados",
                'time': db_result.get('optimization_time', 0)
            })
            
            # Limpiar y optimizar cache
            expired_count = smart_cache.clear_expired()
            cache_stats = smart_cache.get_stats()
            results.append({
                'component': 'cache',
                'success': True,
                'details': f"{expired_count} entradas expiradas limpiadas, {cache_stats.get('cache_size', 0)} activas",
                'time': 0.1
            })
            
            # Verificar salud del pool de BD
            health = health_check()
            results.append({
                'component': 'database_pool',
                'success': health.get('status') == 'healthy',
                'details': f"Pool: {health.get('stats', {}).get('active_connections', 0)} conexiones activas",
                'time': 0.05
            })
            
        except Exception as e:
            results.append({
                'component': 'error',
                'success': False,
                'details': str(e),
                'time': 0
            })
        
        total_time = round(time.time() - start_time, 2)
        self.last_optimization = time.time()
        
        return {
            'total_time': total_time,
            'components_optimized': len([r for r in results if r['success']]),
            'results': results,
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
        }
    
    def get_comprehensive_stats(self) -> Dict[str, Any]:
        """Obtener estadísticas completas del sistema"""
        stats = {
            'optimization_stats': self.optimization_stats.copy(),
            'cache_stats': smart_cache.get_stats(),
            'system_info': {
                'optimizations_enabled': self.optimizations_enabled,
                'last_optimization': self.last_optimization,
                'uptime': time.time() - getattr(self, 'start_time', time.time())
            }
        }
        
        # Agregar estadísticas del pool de BD si está disponible
        try:
            db_pool = get_db_pool()
            stats['db_pool_stats'] = db_pool.get_stats()
            stats['db_health'] = health_check()
        except Exception:
            stats['db_pool_stats'] = {'error': 'Pool no disponible'}
            stats['db_health'] = {'status': 'unknown'}
        
        return stats
    
    def enable_optimizations(self):
        """Habilitar optimizaciones"""
        self.optimizations_enabled = True
        print("OK: Optimizaciones habilitadas")
    
    def disable_optimizations(self):
        """Deshabilitar optimizaciones"""
        self.optimizations_enabled = False
        print("⏸️ Optimizaciones deshabilitadas")
    
    def get_optimization_recommendations(self) -> List[str]:
        """Obtener recomendaciones de optimización"""
        recommendations = []
        
        # Analizar estadísticas del cache
        cache_stats = smart_cache.get_stats()
        hit_rate = float(cache_stats.get('hit_rate', '0%').replace('%', ''))
        
        if hit_rate < 50:
            recommendations.append("Tasa de cache baja, considerar aumentar TTL")
        
        if cache_stats.get('cache_size', 0) > 500:
            recommendations.append("Cache grande, considerar limpieza más frecuente")
        
        # Analizar pool de BD
        try:
            db_pool = get_db_pool()
            db_stats = db_pool.get_stats()
            pool_hit_rate = float(db_stats.get('hit_rate', '0%').replace('%', ''))
            
            if pool_hit_rate < 70:
                recommendations.append("Baja reutilización de conexiones BD, considerar aumentar pool")
            
            if db_stats.get('timeouts', 0) > 0:
                recommendations.append("Timeouts en BD detectados, verificar configuración")
        except:
            recommendations.append("Pool de BD no disponible, verificar configuración")
        
        return recommendations

# Decoradores de optimización para usar en las rutas de Flask
def optimized_route(cache_ttl: int = 300, db_cache: bool = True):
    """Decorador para optimizar rutas automáticamente"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Aplicar cache si está habilitado
            if cache_ttl > 0:
                cache_key = f"{func.__name__}:{str(args)}:{str(kwargs)}"
                cached_result = smart_cache.get(cache_key)
                if cached_result is not None:
                    return cached_result
            
            # Ejecutar función original
            result = func(*args, **kwargs)
            
            # Guardar en cache
            if cache_ttl > 0:
                smart_cache.set(cache_key, result, cache_ttl)
            
            return result
        
        return wrapper
    return decorator

# Instancia global del gestor de optimizaciones
optimization_manager = OptimizationManager()

def init_optimizations(app):
    """Función de conveniencia para inicializar optimizaciones"""
    optimization_manager.init_app(app)
    return optimization_manager

# Funciones de conveniencia
def get_optimization_stats():
    """Obtener estadísticas de optimización"""
    return optimization_manager.get_comprehensive_stats()

def trigger_manual_optimization():
    """Disparar optimización manual"""
    return optimization_manager.run_full_optimization()

def get_optimization_recommendations():
    """Obtener recomendaciones de optimización"""
    return optimization_manager.get_optimization_recommendations()

# Configuración por defecto
DEFAULT_OPTIMIZATION_CONFIG = {
    'DB_POOL_SIZE': 10,
    'CACHE_CONFIG': {
        'default_ttl': 300,
        'max_size': 1000
    },
    'AUTO_OPTIMIZATION': {
        'enabled': True,
        'interval_minutes': 30
    },
    'PERFORMANCE_MONITORING': {
        'enabled': True,
        'interval_minutes': 5
    }
}

if __name__ == "__main__":
    # Test de optimizaciones
    print("TEST: Ejecutando test de optimizaciones...")
    manager = OptimizationManager()
    result = manager.run_full_optimization()
    print(f"OK: Test completado: {result}")
    stats = manager.get_comprehensive_stats()
    print(f"STATS: Estadísticas: {stats}")
    recommendations = manager.get_optimization_recommendations()
    print(f"TIPS: Recomendaciones: {recommendations}")