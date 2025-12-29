"""
Pool de Conexiones de Base de Datos para Optimización de Rendimiento
Reduce overhead de crear/cerrar conexiones constantemente
"""

import sqlite3
import threading
import time
from queue import Queue, Empty
from contextlib import contextmanager
from typing import Optional
import logging

class DatabasePool:
    """Pool de conexiones SQLite optimizado para alta concurrencia"""
    
    def __init__(self, database_path: str, max_connections: int = 10, 
                 connection_timeout: int = 30):
        self.database_path = database_path
        # SEGURIDAD: Límite absoluto para prevenir overflow
        self.max_connections = min(max_connections, 50)  # Nunca más de 50
        self.connection_timeout = connection_timeout
        
        # Queue para conexiones disponibles
        self.pool = Queue(maxsize=max_connections)
        self.active_connections = 0
        self.total_created = 0
        
        # Lock para thread safety
        self.lock = threading.RLock()
        
        # Estadísticas
        self.stats = {
            'total_requests': 0,
            'pool_hits': 0,
            'new_connections': 0,
            'timeouts': 0,
            'errors': 0
        }
        
        # Pre-llenar el pool con algunas conexiones
        self._initialize_pool()
        
        # Configurar logging
        self.logger = logging.getLogger(__name__)
    
    def _initialize_pool(self):
        """Crear conexiones iniciales para el pool"""
        initial_connections = min(3, self.max_connections)
        
        for _ in range(initial_connections):
            try:
                conn = self._create_connection()
                self.pool.put(conn, block=False)
            except Exception as e:
                self.logger.error(f"Error inicializando pool: {e}")
    
    def _create_connection(self) -> sqlite3.Connection:
        """Crear nueva conexión optimizada"""
        conn = sqlite3.connect(
            self.database_path,
            timeout=20.0,
            check_same_thread=False,
            isolation_level=None  # Autocommit mode
        )
        
        # Optimizaciones SQLite
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL") 
        conn.execute("PRAGMA cache_size=-64000")  # 64MB cache
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("PRAGMA mmap_size=268435456")  # 256MB mmap
        
        # Row factory para diccionarios
        conn.row_factory = sqlite3.Row
        
        with self.lock:
            self.total_created += 1
            self.active_connections += 1
        
        return conn
    
    def get_connection(self) -> sqlite3.Connection:
        """Obtener conexión del pool"""
        with self.lock:
            self.stats['total_requests'] += 1
        
        try:
            # Intentar obtener conexión del pool
            conn = self.pool.get(timeout=0.1)
            
            # Verificar que la conexión siga siendo válida
            try:
                conn.execute("SELECT 1").fetchone()
                with self.lock:
                    self.stats['pool_hits'] += 1
                return conn
            except Exception:
                # Conexión inválida, crear nueva
                conn.close()
                with self.lock:
                    self.active_connections -= 1
                
        except Empty:
            pass
        
        # Crear nueva conexión si el pool está vacío y no se ha excedido el límite
        if self.active_connections < self.max_connections:
            try:
                conn = self._create_connection()
                with self.lock:
                    self.stats['new_connections'] += 1
                return conn
            except Exception as e:
                with self.lock:
                    self.stats['errors'] += 1
                raise e
        
        # Pool lleno, esperar por una conexión con timeout controlado
        try:
            # SEGURIDAD: Timeout más corto para evitar DoS
            timeout_seguro = min(self.connection_timeout, 10)  # Máximo 10 segundos
            conn = self.pool.get(timeout=timeout_seguro)
            with self.lock:
                self.stats['pool_hits'] += 1
            return conn
        except Empty:
            with self.lock:
                self.stats['timeouts'] += 1
            # SEGURIDAD: Mensaje genérico para evitar información leak
            raise Exception("Sistema temporalmente ocupado, intente nuevamente")
    
    def return_connection(self, conn: sqlite3.Connection):
        """Devolver conexión al pool"""
        if conn is None:
            return
        
        try:
            # Verificar que la conexión siga siendo válida
            conn.execute("SELECT 1").fetchone()
            
            # Devolver al pool si hay espacio
            try:
                self.pool.put(conn, block=False)
            except:
                # Pool lleno, cerrar conexión
                conn.close()
                with self.lock:
                    self.active_connections -= 1
                    
        except Exception:
            # Conexión inválida, cerrarla
            try:
                conn.close()
            except:
                pass
            with self.lock:
                self.active_connections -= 1
    
    @contextmanager
    def get_db_connection(self):
        """Context manager para uso seguro de conexiones"""
        conn = None
        try:
            conn = self.get_connection()
            yield conn
        except Exception as e:
            if conn:
                try:
                    conn.rollback()
                except:
                    pass
            raise e
        finally:
            if conn:
                self.return_connection(conn)
    
    def get_stats(self) -> dict:
        """Obtener estadísticas del pool"""
        with self.lock:
            pool_size = self.pool.qsize()
            hit_rate = (self.stats['pool_hits'] / self.stats['total_requests'] * 100) \
                      if self.stats['total_requests'] > 0 else 0
            
            return {
                **self.stats,
                'active_connections': self.active_connections,
                'pool_size': pool_size,
                'max_connections': self.max_connections,
                'total_created': self.total_created,
                'hit_rate': f"{hit_rate:.1f}%"
            }
    
    def close_all(self):
        """Cerrar todas las conexiones del pool"""
        with self.lock:
            while not self.pool.empty():
                try:
                    conn = self.pool.get(block=False)
                    conn.close()
                except Empty:
                    break
                except Exception as e:
                    self.logger.error(f"Error cerrando conexión: {e}")
            
            self.active_connections = 0
    
    def monitor_health(self) -> dict:
        """
        Monitorea la salud del pool y detecta posibles problemas.
        
        Returns:
            Diccionario con métricas de salud
        """
        with self.lock:
            stats = self.get_stats()
            
            # Calcular métricas de salud
            health_metrics = {
                'status': 'healthy',
                'warnings': [],
                'overflow_risk': False,
                'connection_pressure': 0.0
            }
            
            # Verificar presión de conexiones
            if self.active_connections > 0:
                pressure = self.active_connections / self.max_connections
                health_metrics['connection_pressure'] = pressure
                
                if pressure > 0.8:
                    health_metrics['status'] = 'warning'
                    health_metrics['warnings'].append('Alta presión de conexiones')
                    
                if pressure > 0.95:
                    health_metrics['status'] = 'critical'
                    health_metrics['overflow_risk'] = True
                    health_metrics['warnings'].append('Riesgo de overflow inminente')
            
            # Verificar tasa de timeouts
            if stats['total_requests'] > 0:
                timeout_rate = stats['timeouts'] / stats['total_requests']
                if timeout_rate > 0.1:  # Más del 10% de timeouts
                    health_metrics['status'] = 'warning'
                    health_metrics['warnings'].append('Alta tasa de timeouts')
            
            return {**stats, **health_metrics}

# Instancia global del pool
_db_pool: Optional[DatabasePool] = None

def initialize_db_pool(database_path: str, max_connections: int = 10):
    """Inicializar el pool global de base de datos"""
    global _db_pool
    if _db_pool is None:
        _db_pool = DatabasePool(database_path, max_connections)
    return _db_pool

def get_db_pool() -> DatabasePool:
    """Obtener instancia del pool de base de datos"""
    global _db_pool
    if _db_pool is None:
        raise Exception("Pool de base de datos no inicializado")
    return _db_pool

# Función de conveniencia para compatibilidad
def get_pooled_connection():
    """Obtener conexión del pool (función de conveniencia)"""
    return get_db_pool().get_db_connection()

# Health check del pool
def health_check() -> dict:
    """Verificar salud del pool de conexiones"""
    try:
        pool = get_db_pool()
        stats = pool.get_stats()
        
        # Probar conexión
        with pool.get_db_connection() as conn:
            result = conn.execute("SELECT 1").fetchone()
            
        return {
            'status': 'healthy',
            'stats': stats,
            'test_query': 'success'
        }
    except Exception as e:
        return {
            'status': 'unhealthy',
            'error': str(e)
        }