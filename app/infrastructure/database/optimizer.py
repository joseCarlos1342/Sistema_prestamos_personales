"""
Optimizador de Base de Datos
Crea índices y optimiza consultas para mejor rendimiento
"""

import sqlite3
from typing import List, Dict, Any
import time
from app.infrastructure.database.pool import get_pooled_connection


class DatabaseOptimizer:
    """Optimizador de rendimiento para SQLite"""

    def __init__(self):
        self.indexes_created = []
        self.optimization_history = []

    def optimize_database(self) -> Dict[str, Any]:
        """Optimizar completamente la base de datos"""
        start_time = time.time()

        with get_pooled_connection() as conn:
            # Crear índices optimizados
            self.create_performance_indexes(conn)

            # Optimizar configuración SQLite
            self.optimize_sqlite_settings(conn)

            # Analizar estadísticas
            self.analyze_database(conn)

            # Limpiar datos innecesarios
            self.cleanup_old_data(conn)

        end_time = time.time()
        optimization_time = end_time - start_time

        result = {
            "success": True,
            "optimization_time": round(optimization_time, 2),
            "indexes_created": len(self.indexes_created),
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        }

        self.optimization_history.append(result)
        return result

    def create_performance_indexes(self, conn: sqlite3.Connection):
        """Crear índices para consultas críticas"""

        indexes = [
            # Índices para préstamos (consultas más frecuentes)
            {
                "name": "idx_prestamos_cliente",
                "table": "prestamos",
                "columns": ["nombre_cliente"],
                "purpose": "Filtrar préstamos por cliente",
            },
            {
                "name": "idx_prestamos_fecha_vencimiento",
                "table": "prestamos",
                "columns": ["fecha_vencimiento"],
                "purpose": "Ordenar por fecha de vencimiento",
            },
            {
                "name": "idx_prestamos_fecha",
                "table": "prestamos",
                "columns": ["fecha"],
                "purpose": "Reportes por fecha de creación",
            },
            {
                "name": "idx_prestamos_cliente_fecha",
                "table": "prestamos",
                "columns": ["nombre_cliente", "fecha_vencimiento"],
                "purpose": "Consultas por cliente y vencimiento",
            },
            # Índices para abonos (consultas de historial)
            {
                "name": "idx_abonos_prestamo_fecha",
                "table": "abonos",
                "columns": ["prestamo_id", "fecha"],
                "purpose": "Historial de pagos por préstamo",
            },
            {
                "name": "idx_abonos_fecha_tipo",
                "table": "abonos",
                "columns": ["fecha", "tipo"],
                "purpose": "Reportes de abonos por fecha y tipo",
            },
            # Índices para clientes
            {
                "name": "idx_clientes_nombre",
                "table": "clientes",
                "columns": ["nombre"],
                "purpose": "Búsqueda por nombre",
            },
            {
                "name": "idx_clientes_categoria",
                "table": "clientes",
                "columns": ["categoria_riesgo"],
                "purpose": "Filtrar por categoría de riesgo",
            },
            {
                "name": "idx_clientes_puntaje",
                "table": "clientes",
                "columns": ["puntaje_crediticio"],
                "purpose": "Ordenar por puntaje crediticio",
            },
            # Índice compuesto para mejores consultas
            {
                "name": "idx_prestamos_cliente_monto",
                "table": "prestamos",
                "columns": ["nombre_cliente", "monto"],
                "purpose": "Consultas de préstamos por cliente y monto",
            },
        ]

        for index in indexes:
            try:
                self._create_index_if_not_exists(conn, index)
            except Exception as e:
                print(f"Error creando índice {index['name']}: {e}")

    def _create_index_if_not_exists(self, conn: sqlite3.Connection, index_config: Dict):
        """Crear índice si no existe"""
        # Verificar si el índice ya existe
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT name FROM sqlite_master 
            WHERE type='index' AND name=?
        """,
            (index_config["name"],),
        )

        if cursor.fetchone():
            return  # Índice ya existe

        # Verificar si la tabla existe
        cursor.execute(
            """
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name=?
        """,
            (index_config["table"],),
        )

        if not cursor.fetchone():
            return  # Tabla no existe

        # Crear el índice
        columns_str = ", ".join(index_config["columns"])
        sql = f"""
            CREATE INDEX IF NOT EXISTS {index_config['name']} 
            ON {index_config['table']} ({columns_str})
        """
        # Safe: index_config comes from internal trusted configuration, not user input
        # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        cursor.execute(sql)
        conn.commit()

        self.indexes_created.append(
            {
                "name": index_config["name"],
                "table": index_config["table"],
                "columns": index_config["columns"],
                "purpose": index_config["purpose"],
            }
        )

        # Índice creado silenciosamente

    def optimize_sqlite_settings(self, conn: sqlite3.Connection):
        """Optimizar configuración de SQLite"""
        optimizations = [
            "PRAGMA journal_mode=WAL",  # Write-Ahead Logging
            "PRAGMA synchronous=NORMAL",  # Balance entre velocidad y seguridad
            "PRAGMA cache_size=-64000",  # 64MB de cache
            "PRAGMA temp_store=MEMORY",  # Usar memoria para temp
            "PRAGMA mmap_size=268435456",  # 256MB memory-mapped I/O
            "PRAGMA optimize",  # Optimizar automáticamente
            "PRAGMA analysis_limit=1000",  # Límite para ANALYZE
            "PRAGMA threads=4",  # Usar múltiples threads
        ]

        cursor = conn.cursor()
        for pragma in optimizations:
            try:
                cursor.execute(pragma)
                # Pragma aplicado silenciosamente
            except Exception as e:
                # Error aplicando pragma silenciosamente
                pass

    def analyze_database(self, conn: sqlite3.Connection):
        """Analizar estadísticas de la base de datos"""
        cursor = conn.cursor()

        # Actualizar estadísticas para el optimizador de consultas
        cursor.execute("ANALYZE")

        # Obtener información de tablas
        cursor.execute(
            """
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name NOT LIKE 'sqlite_%'
        """
        )

        tables = [row[0] for row in cursor.fetchall()]

        table_stats = {}
        for table in tables:
            try:
                cursor.execute("SELECT COUNT(*) FROM `{}` ".format(table))  # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query
                count = cursor.fetchone()[0]
                table_stats[table] = count
                print(f"📊 Tabla {table}: {count} registros")
            except Exception as e:
                print(f"⚠ Error analizando tabla {table}: {e}")

        return table_stats

    def cleanup_old_data(self, conn: sqlite3.Connection):
        """Limpiar datos innecesarios"""
        cursor = conn.cursor()

        cleanup_operations = []

        # Limpiar logs antiguos (> 6 meses)
        try:
            cursor.execute(
                """
                DELETE FROM logs 
                WHERE fecha < date('now', '-6 months')
            """
            )
            deleted_logs = cursor.rowcount
            if deleted_logs > 0:
                cleanup_operations.append(f"Eliminados {deleted_logs} logs antiguos")
        except Exception as e:
            pass  # Tabla logs puede no existir

        # Limpiar alertas resueltas muy antiguas (> 1 año)
        try:
            cursor.execute(
                """
                DELETE FROM alertas 
                WHERE estado = 'resuelta' 
                AND fecha_creacion < date('now', '-1 year')
            """
            )
            deleted_alerts = cursor.rowcount
            if deleted_alerts > 0:
                cleanup_operations.append(
                    f"Eliminadas {deleted_alerts} alertas antiguas"
                )
        except Exception as e:
            pass

        # VACUUM para recuperar espacio
        cursor.execute("VACUUM")
        cleanup_operations.append("Base de datos compactada (VACUUM)")

        conn.commit()

        for operation in cleanup_operations:
            print(f"🧹 {operation}")

        return cleanup_operations

    def get_query_plan(self, conn: sqlite3.Connection, query: str) -> List[Dict]:
        """Obtener plan de ejecución de una consulta"""
        cursor = conn.cursor()
        cursor.execute("EXPLAIN QUERY PLAN " + query)

        plan = []
        for row in cursor.fetchall():
            plan.append(
                {
                    "id": row[0],
                    "parent": row[1],
                    "detail": row[3] if len(row) > 3 else row[2],
                }
            )

        return plan

    def suggest_optimizations(self, conn: sqlite3.Connection) -> List[str]:
        """Sugerir optimizaciones adicionales"""
        suggestions = []
        cursor = conn.cursor()

        # Verificar tablas sin índices
        cursor.execute(
            """
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name NOT LIKE 'sqlite_%'
        """
        )

        tables = [row[0] for row in cursor.fetchall()]

        for table in tables:
            cursor.execute(
                "SELECT name FROM sqlite_master " + "WHERE type='index' AND tbl_name=?",
                (table,),
            )
            indexes = cursor.fetchall()

            if not indexes:
                suggestions.append(f"Tabla '{table}' no tiene índices")

        # Verificar tablas muy grandes sin particionado
        for table in tables:
            try:
                cursor.execute("SELECT COUNT(*) FROM `{}` ".format(table))  # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query
                count = cursor.fetchone()[0]

                if count > 100000:  # Más de 100k registros
                    suggestions.append(
                        f"Tabla '{table}' tiene {count} registros, considerar archivado"
                    )
            except:
                pass

        return suggestions

    def benchmark_queries(self, conn: sqlite3.Connection) -> Dict[str, float]:
        """Hacer benchmark de consultas importantes"""
        benchmark_queries = [
            (
                "Préstamos activos",
                "SELECT COUNT(*) FROM prestamos WHERE estado = 'activo'",
            ),
            (
                "Abonos del mes",
                "SELECT COUNT(*) FROM abonos WHERE fecha >= date('now', 'start of month')",
            ),
            (
                "Clientes con préstamos",
                """
                SELECT COUNT(DISTINCT p.nombre_cliente) 
                FROM prestamos p 
                WHERE p.estado = 'activo'
            """,
            ),
            (
                "Alertas pendientes",
                "SELECT COUNT(*) FROM alertas WHERE estado = 'pendiente'",
            ),
        ]

        results = {}
        cursor = conn.cursor()

        for name, query in benchmark_queries:
            try:
                start_time = time.time()
                cursor.execute(query)
                cursor.fetchall()
                end_time = time.time()

                execution_time = round((end_time - start_time) * 1000, 2)  # en ms
                results[name] = execution_time
                print(f"⏱️ {name}: {execution_time}ms")
            except Exception as e:
                results[name] = f"Error: {e}"

        return results

    def get_optimization_report(self) -> Dict[str, Any]:
        """Generar reporte de optimización"""
        with get_pooled_connection() as conn:
            suggestions = self.suggest_optimizations(conn)
            benchmarks = self.benchmark_queries(conn)

            return {
                "indexes_created": self.indexes_created,
                "suggestions": suggestions,
                "benchmarks": benchmarks,
                "optimization_history": self.optimization_history,
            }


# Instancia global del optimizador
db_optimizer = DatabaseOptimizer()


def optimize_database():
    """Función de conveniencia para optimizar la base de datos"""
    return db_optimizer.optimize_database()


def get_optimization_report():
    """Función de conveniencia para obtener reporte"""
    return db_optimizer.get_optimization_report()


# Auto-optimización al importar (solo en producción)
def auto_optimize():
    """Optimización automática al iniciar la aplicación"""
    try:
        print("🚀 Iniciando optimización automática de base de datos...")
        result = optimize_database()
        print(f"✅ Optimización completada en {result['optimization_time']}s")
        print(f"📈 {result['indexes_created']} índices verificados/creados")
    except Exception as e:
        print(f"⚠️ Error en optimización automática: {e}")


if __name__ == "__main__":
    auto_optimize()
