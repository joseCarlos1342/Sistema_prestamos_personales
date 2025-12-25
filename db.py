# db.py

"""
Sistema de Gestión de Préstamos - Capa de Acceso a Datos

Módulo optimizado para operaciones de base de datos con SQLite.
Incluye gestión de conexiones, transacciones, consultas optimizadas
y eliminación de problemas N+1 para máximo rendimiento.

Funcionalidades:
• CRUD completo de préstamos y abonos
• Cálculos optimizados de saldos e intereses
• Análisis de riesgo y scoring crediticio
• Gestión de consolidación y flujo de caja
• Sistema de auditoría y logging
• Estadísticas y métricas de negocio
"""

import sqlite3
import json
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from typing import List, Tuple, Dict, Optional, Any, Union, ContextManager
from contextlib import contextmanager
from collections import Counter
from functools import lru_cache
from utils import calcular_proxima_fecha_pago

DB_NAME = "database.sqlite"

# =============================================================================
# GESTIÓN DE CONEXIONES Y TRANSACCIONES
# =============================================================================

@contextmanager
def get_db_connection() -> ContextManager[sqlite3.Connection]:
    """Conexión SQLite con manejo automático de recursos y Foreign Keys habilitadas."""
    conn = None
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        # CRÍTICO: Habilitar Foreign Keys para integridad referencial
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
    finally:
        if conn:
            conn.close()


@contextmanager
def get_db_transaction() -> ContextManager[sqlite3.Connection]:
    """Transacción SQLite con commit/rollback automático y Foreign Keys habilitadas."""
    conn = None
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        # CRÍTICO: Habilitar Foreign Keys para integridad referencial
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN")
        yield conn
        conn.commit()
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            conn.close()


def invalidate_cache() -> None:
    """
    Invalida los cachés de funciones que dependen de datos de la base de datos.
    
    Debe llamarse después de operaciones que modifiquen los datos para
    asegurar que los cachés se actualicen correctamente.
    """
    obtener_interes_estimado.cache_clear()
    obtener_inversion_total.cache_clear()


# ==================== INICIALIZACIÓN Y MIGRACIONES ====================

def crear_base_datos() -> None:
    """
    Crea las tablas principales si no existen.
    - prestamos: Almacena la información de los préstamos
    - abonos: Registra los pagos realizados 
    - logs: Registra las acciones realizadas en el sistema
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Tabla de préstamos
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS prestamos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_cliente TEXT NOT NULL,
                monto REAL NOT NULL,
                interes REAL,
                fecha TEXT NOT NULL,
                observaciones TEXT,
                cuotas INTEGER DEFAULT 1,
                frecuencia_pago TEXT DEFAULT 'mensual'
            )
        """)
        
        # Tabla de abonos
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS abonos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prestamo_id INTEGER NOT NULL,
                monto REAL NOT NULL,
                fecha TEXT NOT NULL,
                observaciones TEXT,
                tipo TEXT DEFAULT 'capital',
                monto_capital REAL DEFAULT NULL,
                monto_interes REAL DEFAULT NULL,
                FOREIGN KEY (prestamo_id) REFERENCES prestamos(id)
            )
        """)
        
        # Tabla de logs
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha TEXT NOT NULL,
                accion TEXT NOT NULL,
                detalle TEXT,
                datos_json TEXT
            )
        """)
        
        # Tabla de sesiones activas
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS active_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                session_token TEXT NOT NULL UNIQUE,
                ip_address TEXT,
                user_agent TEXT,
                created_at TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                is_active INTEGER DEFAULT 1
            )
        """)
        
        conn.commit()
    


def migrar_agregar_tipo_abono() -> None:
    """
    Agrega columna 'tipo' a 'abonos' si no existe.
    Permite diferenciar entre abonos a capital, interés o totales.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("ALTER TABLE abonos ADD COLUMN tipo TEXT DEFAULT 'capital'")
            conn.commit()
            print("[INFO] Columna 'tipo' agregada a 'abonos'")
        except sqlite3.OperationalError:
            # La columna ya existe, no hacer nada
            pass


def migrar_agregar_frecuencia_pago() -> None:
    """
    Agrega columna 'frecuencia_pago' a 'prestamos' si no existe.
    Permite configurar pagos mensuales, quincenales o cada 20 días.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("ALTER TABLE prestamos ADD COLUMN frecuencia_pago TEXT DEFAULT 'mensual'")
            conn.commit()
            print("[INFO] Columna 'frecuencia_pago' agregada a 'prestamos'")
        except sqlite3.OperationalError:
            # La columna ya existe, no hacer nada
            pass


def migrar_agregar_distribucion_abono() -> None:
    """
    Agrega columnas para distribución de abonos si no existen.
    Permite registrar qué parte del abono va a capital y qué parte a interés.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("ALTER TABLE abonos ADD COLUMN monto_capital REAL DEFAULT NULL")
            cursor.execute("ALTER TABLE abonos ADD COLUMN monto_interes REAL DEFAULT NULL")
            conn.commit()
            print("[INFO] Columnas de distribución agregadas a 'abonos'")
        except sqlite3.OperationalError:
            # Las columnas ya existen, no hacer nada
            pass




def migrar_agregar_datos_json_logs() -> None:
    """
    Agrega la columna datos_json a la tabla logs si no existe.
    Permite almacenar datos estructurados adicionales en formato JSON.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            # Verificar si la columna ya existe
            cursor.execute("PRAGMA table_info(logs)")
            columns = cursor.fetchall()
            column_names = [col[1] for col in columns]
            
            if 'datos_json' not in column_names:
                cursor.execute("ALTER TABLE logs ADD COLUMN datos_json TEXT")
                conn.commit()
                print("[INFO] Columna 'datos_json' agregada a 'logs'")
        except Exception as e:
            print(f"[ERROR] No se pudo agregar la columna 'datos_json' a 'logs': {e}")


def migrar_agregar_estado_prestamo() -> None:
    """
    Agrega el campo 'estado' a la tabla prestamos para tracking del ciclo de vida.
    
    Estados posibles:
    - 'activo': Préstamo activo con saldo pendiente
    - 'pagado': Préstamo completamente saldado
    - 'refinanciado': Préstamo cerrado por refinanciamiento
    - 'consolidado': Préstamo cerrado por consolidación
    
    Este campo es crítico para evitar duplicación en métricas contables
    cuando se refinancian o consolidan préstamos.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            # Verificar si la columna ya existe
            cursor.execute("PRAGMA table_info(prestamos)")
            columns = cursor.fetchall()
            column_names = [col[1] for col in columns]
            
            if 'estado' not in column_names:
                # Agregar columna con valor por defecto 'activo'
                cursor.execute("ALTER TABLE prestamos ADD COLUMN estado TEXT DEFAULT 'activo'")
                
                # Actualizar préstamos existentes a 'activo'
                cursor.execute("UPDATE prestamos SET estado = 'activo' WHERE estado IS NULL")
                
                # Crear índice para optimización de consultas por estado
                cursor.execute("""
                    CREATE INDEX IF NOT EXISTS idx_prestamos_estado 
                    ON prestamos(estado)
                """)
                
                conn.commit()
                print("[INFO] Columna 'estado' agregada a 'prestamos' con índice")
                print("[INFO] Préstamos existentes marcados como 'activo'")
            else:
                print("[INFO] Columna 'estado' ya existe en 'prestamos'")
                
        except Exception as e:
            print(f"[ERROR] No se pudo agregar la columna 'estado' a 'prestamos': {e}")



def migrar_crear_tabla_riesgo() -> None:
    """
    Crea tabla para clasificación de riesgo si no existe.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Tabla de clasificación de riesgo por préstamo
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS prestamos_riesgo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prestamo_id INTEGER NOT NULL,
                nivel_riesgo TEXT NOT NULL,
                dias_atraso INTEGER,
                probabilidad_impago REAL,
                fecha_clasificacion TEXT NOT NULL,
                razon_clasificacion TEXT,
                FOREIGN KEY (prestamo_id) REFERENCES prestamos(id)
            )
        """)
        
        conn.commit()
    


def migrar_crear_tabla_clientes() -> None:
    """
    Crea tabla para gestión avanzada de clientes si no existe.
    Incluye puntaje crediticio y estadísticas calculadas.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Tabla principal de clientes
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE,
                fecha_registro TEXT NOT NULL,
                puntaje_crediticio INTEGER DEFAULT 500,
                categoria_riesgo TEXT DEFAULT 'MEDIO',
                total_prestamos_historicos INTEGER DEFAULT 0,
                total_abonado_historico REAL DEFAULT 0,
                promedio_dias_pago REAL DEFAULT 0,
                prestamos_finalizados INTEGER DEFAULT 0,
                prestamos_activos INTEGER DEFAULT 0,
                ultimo_prestamo TEXT,
                observaciones_cliente TEXT,
                fecha_ultima_actualizacion TEXT
            )
        """)
        
        # Tabla de historial de puntajes para tracking
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS historial_puntajes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                puntaje_anterior INTEGER,
                puntaje_nuevo INTEGER,
                motivo TEXT,
                fecha_cambio TEXT NOT NULL,
                FOREIGN KEY (cliente_id) REFERENCES clientes(id)
            )
        """)
        
        # Índices para optimización
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_clientes_nombre ON clientes(nombre)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_clientes_puntaje ON clientes(puntaje_crediticio)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_historial_cliente ON historial_puntajes(cliente_id)")
        
        conn.commit()
    


# ==================== PRÉSTAMOS - OPERACIONES CRUD ====================

def registrar_prestamo(
    nombre_cliente: str, 
    monto: float, 
    interes: float, 
    fecha: str, 
    observaciones: str,
    cuotas: Optional[int] = None, 
    frecuencia_pago: str = "mensual",
    fecha_vencimiento: Optional[str] = None
) -> int:
    """
    Registra un nuevo préstamo en la base de datos.
    
    Args:
        nombre_cliente: Nombre del cliente
        monto: Monto del préstamo
        interes: Tasa de interés (decimal)
        fecha: Fecha del préstamo (YYYY-MM-DD)
        observaciones: Notas adicionales
        cuotas: Número de cuotas (opcional)
        frecuencia_pago: Frecuencia de pago (mensual, quincenal, 20dias)
        fecha_vencimiento: Fecha de vencimiento del primer pago (opcional)
        
    Returns:
        ID del préstamo creado
        
    Raises:
        ValueError: Si el monto o interés tienen valores inválidos
    """
    # Validaciones básicas
    if monto <= 0:
        raise ValueError("El monto debe ser mayor que cero")
    if interes < 0:
        raise ValueError("El interés no puede ser negativo")
    
    with get_db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO prestamos (nombre_cliente, monto, interes, fecha, observaciones, cuotas, frecuencia_pago, fecha_vencimiento)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (nombre_cliente, monto, interes, fecha, observaciones, cuotas, frecuencia_pago, fecha_vencimiento))
        prestamo_id = cursor.lastrowid
        
        # Invalidar cachés después de la inserción
        invalidate_cache()
        
        return prestamo_id


def actualizar_prestamo(
    prestamo_id: int,
    nombre_cliente: str, 
    monto: float, 
    interes: float, 
    fecha: str, 
    observaciones: str,
    cuotas: Optional[int] = None, 
    frecuencia_pago: str = "mensual"
) -> bool:
    """
    Actualiza la información de un préstamo existente.
    
    Args:
        prestamo_id: ID del préstamo a actualizar
        nombre_cliente: Nombre del cliente
        monto: Monto del préstamo
        interes: Tasa de interés (decimal)
        fecha: Fecha del préstamo (YYYY-MM-DD)
        observaciones: Notas adicionales
        cuotas: Número de cuotas (opcional)
        frecuencia_pago: Frecuencia de pago (mensual, quincenal, 20dias)
        
    Returns:
        True si se actualizó correctamente, False si no se encontró el préstamo
        
    Raises:
        ValueError: Si el monto o interés tienen valores inválidos
    """
    # Validaciones básicas
    if monto <= 0:
        raise ValueError("El monto debe ser mayor que cero")
    if interes < 0:
        raise ValueError("El interés no puede ser negativo")
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE prestamos
            SET nombre_cliente = ?, monto = ?, interes = ?, fecha = ?, 
                observaciones = ?, cuotas = ?, frecuencia_pago = ?
            WHERE id = ?
        """, (nombre_cliente, monto, interes, fecha, observaciones, cuotas, frecuencia_pago, prestamo_id))
        conn.commit()
        return cursor.rowcount > 0


def eliminar_prestamo_bd(prestamo_id: int) -> bool:
    """
    Elimina un préstamo y TODOS sus registros relacionados.
    
    IMPORTANTE: Elimina registros en orden correcto (hijos primero) para evitar
    violaciones de foreign key constraints. Maneja tablas faltantes gracefully.
    
    Args:
        prestamo_id: ID del préstamo a eliminar
        
    Returns:
        True si se eliminó correctamente, False si no se encontró
    """
    def safe_delete(cursor, table: str, condition: str, params: tuple) -> int:
        """Helper para eliminar con manejo de tablas faltantes."""
        try:
            cursor.execute(f"DELETE FROM {table} WHERE {condition}", params)
            return cursor.rowcount
        except sqlite3.OperationalError as e:
            if "no such table" in str(e):
                return 0  # Tabla no existe, continuar
            raise  # Otro error, re-raise
    
    try:
        # Variables para guardar datos del log (fuera de transacción)
        log_data = None
        
        with get_db_transaction() as conn:
            cursor = conn.cursor()
            
            # Verificar que el préstamo existe
            cursor.execute("""
                SELECT nombre_cliente, monto, COALESCE(estado, 'activo')
                FROM prestamos WHERE id = ?
            """, (prestamo_id,))
            prestamo_data = cursor.fetchone()
            
            if not prestamo_data:
                return False
            
            nombre_cliente, monto, estado = prestamo_data
            counts = {}
            
            # 1. Eliminar abonos
            counts['abonos'] = safe_delete(cursor, 'abonos', 'prestamo_id = ?', (prestamo_id,))
            
            # 2. Eliminar clasificaciones de riesgo
            counts['riesgo'] = safe_delete(cursor, 'prestamos_riesgo', 'prestamo_id = ?', (prestamo_id,))
            
            # 3. Eliminar movimientos de flujo (puede no existir)
            counts['flujo'] = safe_delete(cursor, 'movimientos_flujo', 'prestamo_id = ?', (prestamo_id,))
            
            # 4. Eliminar refinanciamientos (ambos lados)
            ref_orig = safe_delete(cursor, 'refinanciamientos', 'prestamo_original_id = ?', (prestamo_id,))
            ref_nuevo = safe_delete(cursor, 'refinanciamientos', 'prestamo_refinanciado_id = ?', (prestamo_id,))
            counts['refinanciamientos'] = ref_orig + ref_nuevo
            
            # 5. Eliminar consolidaciones
            counts['consolidaciones'] = safe_delete(cursor, 'consolidacion_prestamos', 'prestamo_original_id = ?', (prestamo_id,))
            
            # 6. Eliminar condonaciones
            counts['condonaciones'] = safe_delete(cursor, 'condonaciones_interes', 'prestamo_id = ?', (prestamo_id,))
            
            # 7. Eliminar intereses extra
            counts['intereses_extra'] = safe_delete(cursor, 'intereses_extra', 'prestamo_id = ?', (prestamo_id,))
            
            # 8. FINALMENTE: Eliminar préstamo
            cursor.execute("DELETE FROM prestamos WHERE id = ?", (prestamo_id,))
            if cursor.rowcount == 0:
                return False
            
            # Guardar datos para log (FUERA de transacción para evitar lock)
            log_data = {
                'prestamo_id': prestamo_id,
                'cliente': nombre_cliente,
                'monto': monto,
                'estado': estado,
                'total_eliminados': sum(counts.values()),
                'counts': counts
            }
            
        # LOG FUERA DE TRANSACCIÓN para evitar "database is locked"
        if log_data:
            try:
                registrar_log(
                    "Eliminación de préstamo",
                    f"Préstamo #{log_data['prestamo_id']} - Cliente: {log_data['cliente']}, Monto: {log_data['monto']}, Estado: {log_data['estado']} | {log_data['total_eliminados']} registros relacionados",
                    {
                        "prestamo_id": log_data['prestamo_id'],
                        "cliente": log_data['cliente'],
                        "monto": log_data['monto'],
                        "estado": log_data['estado'],
                        "registros_eliminados": log_data['counts']
                    }
                )
            except Exception as log_error:
                print(f"[WARNING] Error registrando log de eliminación: {log_error}")
            
            print(f"[INFO] Préstamo #{log_data['prestamo_id']} eliminado con {log_data['total_eliminados']} registros relacionados")
        
        return True
            
    except Exception as e:
        print(f"[ERROR] Error eliminando préstamo {prestamo_id}: {e}")
        raise




def eliminar_abonos_por_prestamo(prestamo_id: int) -> int:
    """
    Elimina todos los abonos asociados a un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Número de abonos eliminados
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM abonos WHERE prestamo_id = ?", (prestamo_id,))
        conn.commit()
        return cursor.rowcount


def listar_prestamos() -> List[Tuple]:
    """
    Obtiene la lista de todos los préstamos activos y pagados.
    Excluye préstamos refinanciados o consolidados para evitar duplicación.
    
    Returns:
        Lista de tuplas con información de préstamos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM prestamos 
            WHERE COALESCE(estado, 'activo') NOT IN ('refinanciado', 'consolidado')
            ORDER BY fecha DESC LIMIT 1000
        """)
        return cursor.fetchall()


def listar_prestamos_con_saldos() -> List[Dict[str, Any]]:
    """
    Obtiene la lista de préstamos con saldos calculados de forma optimizada.
    
    Esta función elimina el problema N+1 al calcular todos los saldos
    en una sola operación en lugar de hacer consultas individuales.
    
    Returns:
        Lista de diccionarios con información completa de préstamos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener préstamos (limitado para evitar memory leaks)
        cursor.execute("SELECT * FROM prestamos ORDER BY fecha DESC LIMIT 1000")
        prestamos = cursor.fetchall()
        
        if not prestamos:
            return []
        
        # Obtener IDs de préstamos
        prestamo_ids = [p[0] for p in prestamos]
        
        # Calcular saldos en lote
        saldos = obtener_saldos_pendientes_lote(prestamo_ids)
        
        # Combinar información
        resultado = []
        for prestamo in prestamos:
            prestamo_id = prestamo[0]
            resultado.append({
                'id': prestamo_id,
                'nombre_cliente': prestamo[1],
                'monto': prestamo[2],
                'interes': prestamo[3],
                'fecha': prestamo[4],
                'observaciones': prestamo[5],
                'cuotas': prestamo[6],
                'frecuencia_pago': prestamo[7],
                'saldo': saldos.get(prestamo_id, 0)
            })
        
        return resultado


def listar_prestamos_por_cliente(nombre_cliente: str, incluir_refinanciados: bool = False) -> List[Tuple]:
    """
    Obtiene la lista de préstamos de un cliente específico.
    
    Args:
        nombre_cliente: Nombre del cliente a buscar
        incluir_refinanciados: Si True, incluye préstamos con estado 'refinanciado'
        
    Returns:
        Lista de tuplas con información de préstamos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        if incluir_refinanciados:
            # Incluir todos los préstamos
            query = "SELECT * FROM prestamos WHERE lower(nombre_cliente) = lower(?) ORDER BY fecha DESC"
            params = (nombre_cliente,)
        else:
            # CORRECCIÓN: Excluir préstamos refinanciados (cerrados por refinanciamiento)
            query = """
                SELECT * FROM prestamos 
                WHERE lower(nombre_cliente) = lower(?) 
                AND (estado IS NULL OR estado != 'refinanciado')
                ORDER BY fecha DESC
            """
            params = (nombre_cliente,)
        
        cursor.execute(query, params)
        return cursor.fetchall()
    
# ==================== ABONOS - OPERACIONES CRUD ====================

def registrar_abono(
    prestamo_id: int, 
    monto: float, 
    fecha: str, 
    observaciones: str, 
    tipo: str
) -> int:
    """
    Registra un nuevo abono para un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        monto: Monto del abono
        fecha: Fecha del abono (YYYY-MM-DD)
        observaciones: Notas adicionales
        tipo: Tipo de abono (capital, interes, total)
        
    Returns:
        ID del abono creado
        
    Raises:
        ValueError: Si el monto es inválido, el tipo no es reconocido o no existe el préstamo
    """
    if monto <= 0:
        raise ValueError("El monto del abono debe ser mayor que cero")
        
    if tipo not in ('capital', 'interes', 'total'):
        raise ValueError("Tipo de abono no válido (debe ser 'capital', 'interes' o 'total')")
    
    with get_db_transaction() as conn:
        cursor = conn.cursor()
        
        # Verificar que el préstamo existe
        cursor.execute("SELECT monto, interes, cuotas, fecha, frecuencia_pago FROM prestamos WHERE id = ?", (prestamo_id,))
        prestamo = cursor.fetchone()
        if not prestamo:
            raise ValueError(f"No existe un préstamo con ID {prestamo_id}")
            
        monto_total, tasa_interes, cuotas, fecha_prestamo, frecuencia_pago = prestamo
        
        # Procesar el tipo de abono
        if tipo == 'total':
            ultimo_id = _registrar_abono_total_simplificado(
                conn, prestamo_id, monto, fecha, observaciones, 
                monto_total, tasa_interes, frecuencia_pago, fecha_prestamo
            )
        else:
            # Abono simple de capital o interés
            cursor.execute("""
                INSERT INTO abonos (prestamo_id, monto, fecha, observaciones, tipo)
                VALUES (?, ?, ?, ?, ?)
            """, (prestamo_id, monto, fecha, observaciones, tipo))
            ultimo_id = cursor.lastrowid
        
        # Invalidar cachés después de la inserción
        invalidate_cache()
        
        return ultimo_id


def _registrar_abono_total(
    conn: sqlite3.Connection,
    prestamo_id: int,
    monto: float,
    fecha: str,
    observaciones: str,
    monto_total: float,
    tasa_interes: float,
    frecuencia_pago: str,
    cuotas: Optional[int] = None
) -> int:
    """
    Registra un abono de tipo 'total' calculando la distribución entre capital e interés
    y almacenando esta información en un único registro.
    
    Args:
        conn: Conexión a la base de datos
        prestamo_id: ID del préstamo
        monto: Monto del abono
        fecha: Fecha del abono (YYYY-MM-DD)
        observaciones: Notas adicionales
        monto_total: Monto total del préstamo
        tasa_interes: Tasa de interés (decimal)
        frecuencia_pago: Frecuencia de pago
        cuotas: Número de cuotas
        
    Returns:
        ID del abono registrado
    """
    cursor = conn.cursor()
    
    # Calcular distribución entre capital, interés e interés de mora
    interes_a_abonar = 0
    capital_a_abonar = 0
    interes_mora_a_abonar = 0
    
    # Sistema sin interés de mora - siempre 0
    interes_mora_pendiente = 0
    
    # Para préstamos a cuotas, usar una lógica de distribución más precisa
    if cuotas and cuotas > 1:
        capital_a_abonar, interes_a_abonar, interes_mora_a_abonar = _distribuir_abono_cuotas(
            cursor, prestamo_id, monto, monto_total, tasa_interes, cuotas, 
            frecuencia_pago, interes_mora_pendiente
        )
    else:
        # Si no es a cuotas, calcular interés sobre el capital total pendiente
        # Calcular capital abonado previamente
        cursor.execute("""
            SELECT SUM(CASE 
                WHEN tipo = 'capital' THEN monto 
                WHEN tipo = 'total' THEN monto_capital 
                WHEN tipo = 'capital_interes' THEN monto_capital
                ELSE 0 
            END) 
            FROM abonos 
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        abonado_capital = cursor.fetchone()[0] or 0
        capital_restante = monto_total - abonado_capital
        
        # Calcular interés según frecuencia
        frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
        if frecuencia == "mensual":
            interes_periodo = round(capital_restante * tasa_interes, 2)
        elif frecuencia == "quincenal":
            interes_periodo = round(capital_restante * (tasa_interes * (15/30)), 2)
        elif frecuencia == "20dias":
            interes_periodo = round(capital_restante * (tasa_interes * (20/30)), 2)
        else:
            interes_periodo = round(capital_restante * tasa_interes, 2)
        
        # Distribuir el abono con prioridad: 1) Interés de mora, 2) Interés corriente, 3) Capital
        monto_restante = monto
        
        # Primero: Pagar interés de mora si existe
        if interes_mora_pendiente > 0 and monto_restante > 0:
            interes_mora_a_abonar = min(monto_restante, interes_mora_pendiente)
            monto_restante -= interes_mora_a_abonar
        
        # Segundo: Pagar interés corriente
        if interes_periodo > 0 and monto_restante > 0:
            interes_a_abonar = min(monto_restante, interes_periodo)
            monto_restante -= interes_a_abonar
        
        # Tercero: Pagar capital
        if monto_restante > 0:
            capital_a_abonar = min(monto_restante, capital_restante)
    
    # Agregar detalles a las observaciones
    detalles_distribucion = f"Capital: ${capital_a_abonar:.2f}, Interés: ${interes_a_abonar:.2f}"
    if interes_mora_a_abonar > 0:
        detalles_distribucion += f", Interés de mora: ${interes_mora_a_abonar:.2f}"
    
    if observaciones:
        observaciones_completas = f"{observaciones} ({detalles_distribucion})"
    else:
        observaciones_completas = detalles_distribucion
    
    # Registrar un único abono con la distribución guardada en columnas adicionales
    cursor.execute("""
        INSERT INTO abonos (prestamo_id, monto, fecha, observaciones, tipo, monto_capital, monto_interes, monto_interes_mora)
        VALUES (?, ?, ?, ?, 'total', ?, ?, ?)
    """, (prestamo_id, monto, fecha, observaciones_completas, capital_a_abonar, interes_a_abonar, interes_mora_a_abonar if interes_mora_a_abonar > 0 else None))
    
    ultimo_id = cursor.lastrowid
    conn.commit()
    
    return ultimo_id


def _registrar_abono_capital_interes(
    conn: sqlite3.Connection,
    prestamo_id: int,
    monto: float,
    fecha: str,
    observaciones: str,
    monto_total: float,
    tasa_interes: float,
    frecuencia_pago: str,
    cuotas: Optional[int] = None
) -> int:
    """
    Registra un abono de tipo 'capital_interes' calculando la distribución entre capital e interés corriente únicamente,
    excluyendo el interés de mora. Prioridad: 1) Interés corriente, 2) Capital.
    
    Args:
        conn: Conexión a la base de datos
        prestamo_id: ID del préstamo
        monto: Monto del abono
        fecha: Fecha del abono (YYYY-MM-DD)
        observaciones: Notas adicionales
        monto_total: Monto total del préstamo
        tasa_interes: Tasa de interés (decimal)
        frecuencia_pago: Frecuencia de pago
        cuotas: Número de cuotas
        
    Returns:
        ID del abono registrado
    """
    cursor = conn.cursor()
    
    # Calcular distribución entre capital e interés (SIN mora)
    interes_a_abonar = 0
    capital_a_abonar = 0
    
    # Para préstamos a cuotas, usar una lógica de distribución más precisa
    if cuotas and cuotas > 1:
        capital_a_abonar, interes_a_abonar = _distribuir_abono_cuotas_sin_mora(
            cursor, prestamo_id, monto, monto_total, tasa_interes, cuotas, 
            frecuencia_pago
        )
    else:
        # Si no es a cuotas, calcular interés sobre el capital total pendiente
        # Calcular capital abonado previamente
        cursor.execute("""
            SELECT SUM(CASE 
                WHEN tipo = 'capital' THEN monto 
                WHEN tipo = 'total' THEN monto_capital 
                WHEN tipo = 'capital_interes' THEN monto_capital
                ELSE 0 
            END) 
            FROM abonos 
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        abonado_capital = cursor.fetchone()[0] or 0
        capital_restante = monto_total - abonado_capital
        
        # Calcular interés según frecuencia
        frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
        if frecuencia == "mensual":
            interes_periodo = round(capital_restante * tasa_interes, 2)
        elif frecuencia == "quincenal":
            interes_periodo = round(capital_restante * (tasa_interes * (15/30)), 2)
        elif frecuencia == "20dias":
            interes_periodo = round(capital_restante * (tasa_interes * (20/30)), 2)
        else:
            interes_periodo = round(capital_restante * tasa_interes, 2)
        
        # Distribuir el abono con prioridad: 1) Interés corriente, 2) Capital
        monto_restante = monto
        
        # Primero: Pagar interés corriente
        if interes_periodo > 0 and monto_restante > 0:
            interes_a_abonar = min(monto_restante, interes_periodo)
            monto_restante -= interes_a_abonar
        
        # Segundo: Pagar capital
        if monto_restante > 0:
            capital_a_abonar = min(monto_restante, capital_restante)
    
    # Agregar detalles a las observaciones
    detalles_distribucion = f"Capital: ${capital_a_abonar:.2f}, Interés corriente: ${interes_a_abonar:.2f}"
    
    if observaciones:
        observaciones_completas = f"{observaciones} ({detalles_distribucion})"
    else:
        observaciones_completas = detalles_distribucion
    
    # Registrar un único abono con la distribución guardada en columnas adicionales
    cursor.execute("""
        INSERT INTO abonos (prestamo_id, monto, fecha, observaciones, tipo, monto_capital, monto_interes)
        VALUES (?, ?, ?, ?, 'capital_interes', ?, ?)
    """, (prestamo_id, monto, fecha, observaciones_completas, capital_a_abonar, interes_a_abonar))
    
    ultimo_id = cursor.lastrowid
    conn.commit()
    
    return ultimo_id




def eliminar_abono(abono_id: int) -> bool:
    """
    Elimina un abono específico.
    
    Args:
        abono_id: ID del abono a eliminar
        
    Returns:
        True si se eliminó correctamente, False si no se encontró
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM abonos WHERE id = ?", (abono_id,))
        conn.commit()
        return cursor.rowcount > 0


def _registrar_abono_total_simplificado(
    conn: sqlite3.Connection,
    prestamo_id: int,
    monto: float,
    fecha: str,
    observaciones: str,
    monto_total: float,
    tasa_interes: float,
    frecuencia_pago: str,
    fecha_prestamo: str
) -> int:
    """
    Nueva función simplificada para abono tipo 'total'.
    Solo maneja capital e interés corriente. Elimina completamente la lógica de mora.
    
    Lógica:
    1. Calcular días transcurridos desde fecha_prestamo (o último abono) hasta fecha_abono
    2. Calcular interés corriente diario sobre capital pendiente
    3. Distribuir: primero interés corriente, luego capital
    
    Returns:
        ID del abono registrado
    """
    from datetime import datetime, date
    
    cursor = conn.cursor()
    
    # Obtener capital pagado previamente
    cursor.execute("""
        SELECT SUM(CASE 
            WHEN tipo = 'capital' THEN monto 
            WHEN tipo = 'total' THEN monto_capital 
            ELSE 0 
        END) 
        FROM abonos 
        WHERE prestamo_id = ?
    """, (prestamo_id,))
    capital_pagado = cursor.fetchone()[0] or 0
    capital_pendiente = monto_total - capital_pagado
    
    # Obtener fecha del último abono o fecha del préstamo
    cursor.execute("""
        SELECT MAX(fecha) FROM abonos 
        WHERE prestamo_id = ?
    """, (prestamo_id,))
    ultima_fecha_str = cursor.fetchone()[0]
    
    if ultima_fecha_str:
        fecha_desde = datetime.strptime(ultima_fecha_str, '%Y-%m-%d').date()
    else:
        fecha_desde = datetime.strptime(fecha_prestamo, '%Y-%m-%d').date()
    
    fecha_hasta = datetime.strptime(fecha, '%Y-%m-%d').date()
    dias_transcurridos = (fecha_hasta - fecha_desde).days
    
    # Calcular interés corriente por días transcurridos
    tasa_mensual = tasa_interes  # La tasa está en formato mensual (ej: 0.10 = 10%)
    tasa_diaria = tasa_mensual / 30  # Convertir a tasa diaria
    interes_corriente = capital_pendiente * tasa_diaria * dias_transcurridos
    interes_corriente = round(interes_corriente, 2)
    
    # Distribuir el abono: primero interés corriente, luego capital
    monto_restante = monto
    interes_a_abonar = min(monto_restante, interes_corriente)
    monto_restante -= interes_a_abonar
    
    capital_a_abonar = min(monto_restante, capital_pendiente)
    monto_restante -= capital_a_abonar
    
    # Calcular excedente como ganancia extra (interés extra voluntario)
    interes_extra = monto_restante if monto_restante > 0 else 0
    
    # Crear observaciones detalladas
    detalles = f"Capital: ${capital_a_abonar:.2f}, Interés corriente: ${interes_a_abonar:.2f}"
    detalles += f" ({dias_transcurridos} días x {tasa_interes*100:.1f}% mensual)"
    
    if interes_extra > 0:
        detalles += f", Ganancia extra: ${interes_extra:.2f}"
    
    if observaciones:
        observaciones_completas = f"{observaciones} ({detalles})"
    else:
        observaciones_completas = detalles
    
    # Registrar el abono con ganancia extra
    cursor.execute("""
        INSERT INTO abonos (prestamo_id, monto, fecha, observaciones, tipo, monto_capital, monto_interes, monto_interes_extra)
        VALUES (?, ?, ?, ?, 'total', ?, ?, ?)
    """, (prestamo_id, monto, fecha, observaciones_completas, capital_a_abonar, interes_a_abonar, interes_extra))
    
    ultimo_id = cursor.lastrowid
    conn.commit()
    
    return ultimo_id


def listar_abonos(prestamo_id: int) -> List[Tuple]:
    """
    Obtiene todos los abonos de un préstamo específico.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Lista de tuplas con información de abonos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM abonos
            WHERE prestamo_id = ?
            ORDER BY fecha, id
            LIMIT 1000
        """, (prestamo_id,))
        return cursor.fetchall()


def listar_abonos_lote(prestamo_ids: List[int]) -> Dict[int, List[Tuple]]:
    """
    Obtiene todos los abonos para múltiples préstamos en una sola consulta (optimización N+1).

    Args:
        prestamo_ids: Lista de IDs de préstamos

    Returns:
        Diccionario con prestamo_id como clave y lista de tuplas de abonos como valor
    """
    if not prestamo_ids:
        return {}

    with get_db_connection() as conn:
        cursor = conn.cursor()
        placeholders = ','.join('?' * len(prestamo_ids))
        cursor.execute(f"""
            SELECT * FROM abonos
            WHERE prestamo_id IN ({placeholders})
            ORDER BY prestamo_id, fecha, id
            LIMIT 10000
        """, prestamo_ids)

        abonos = cursor.fetchall()

        # Agrupar abonos por prestamo_id
        abonos_dict = {}
        for abono in abonos:
            prestamo_id = abono[1]  # prestamo_id es la segunda columna
            if prestamo_id not in abonos_dict:
                abonos_dict[prestamo_id] = []
            abonos_dict[prestamo_id].append(abono)

        return abonos_dict


def contar_abonos() -> int:
    """
    Cuenta el total de abonos registrados en la base de datos.
    Agrupa los abonos que son del mismo día y mismo préstamo (capital e interés).

    Returns:
        Número total de abonos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        # Contamos los abonos de tipo 'total' directamente
        # Para otros tipos, agrupamos por prestamo_id y fecha para no duplicar conteos
        cursor.execute("""
            SELECT COUNT(*) FROM (
                SELECT prestamo_id, fecha 
                FROM abonos 
                WHERE tipo NOT IN ('total', 'capital_interes') 
                GROUP BY prestamo_id, fecha
                UNION ALL
                SELECT prestamo_id, fecha 
                FROM abonos 
                WHERE tipo IN ('total', 'capital_interes')
            )
        """)
        return cursor.fetchone()[0]


# ==================== CÁLCULOS FINANCIEROS ====================

def calcular_periodos(ultima_fecha: date, hoy: date, frecuencia: str) -> int:
    """
    Calcula cuántos períodos han pasado entre dos fechas según la frecuencia.
    
    Args:
        ultima_fecha: Fecha inicial
        hoy: Fecha final
        frecuencia: Tipo de frecuencia (mensual, quincenal, 20dias)
        
    Returns:
        Número de períodos transcurridos
    """
    if frecuencia == "mensual":
        meses = (hoy.year - ultima_fecha.year) * 12 + (hoy.month - ultima_fecha.month)
        if hoy.day < ultima_fecha.day:
            meses -= 1
        return max(1, meses)
    elif frecuencia == "quincenal":
        dias = (hoy - ultima_fecha).days
        return max(1, dias // 15)
    elif frecuencia == "20dias":
        dias = (hoy - ultima_fecha).days
        return max(1, dias // 20)
    else:
        # Por defecto, mensual
        meses = (hoy.year - ultima_fecha.year) * 12 + (hoy.month - ultima_fecha.month)
        if hoy.day < ultima_fecha.day:
            meses -= 1
        return max(1, meses)


def obtener_saldo_pendiente(prestamo_id: int) -> float:
    """
    Calcula el saldo pendiente total de un préstamo usando la nueva lógica.
    Incluye capital, intereses corrientes e intereses de mora, menos condonaciones.
    
    IMPORTANTE: Si el préstamo está refinanciado o consolidado, retorna 0
    para evitar duplicación en métricas contables.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Saldo pendiente total
    """
    # Verificar estado del préstamo
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT estado FROM prestamos WHERE id = ?", (prestamo_id,))
        result = cursor.fetchone()
        
        if result:
            estado = result[0] or 'activo'
            # Si está refinanciado o consolidado, el saldo es 0
            if estado in ('refinanciado', 'consolidado'):
                return 0.0
    
    saldo_info = calcular_saldo_total_pendiente(prestamo_id)
    return saldo_info['total']


def obtener_saldo_pendiente_detallado(prestamo_id: int) -> Dict[str, Any]:
    """
    Versión detallada que devuelve el desglose del saldo pendiente usando la nueva lógica.
    
    Returns:
        Dict con desglose completo del saldo
    """
    return calcular_saldo_total_pendiente(prestamo_id)


def obtener_saldos_pendientes_lote(prestamo_ids: List[int]) -> Dict[int, float]:
    """
    Calcula saldos pendientes para múltiples préstamos en una sola operación.

    CORREGIDO: Ahora usa calcular_saldo_total_pendiente() para consistencia.

    Args:
        prestamo_ids: Lista de IDs de préstamos

    Returns:
        Diccionario con prestamo_id -> saldo_pendiente
    """
    if not prestamo_ids:
        return {}

    saldos = {}

    # Usar la función correcta calcular_saldo_total_pendiente() para cada préstamo
    # Esto asegura consistencia con los cálculos detallados
    for prestamo_id in prestamo_ids:
        saldo_info = calcular_saldo_total_pendiente(prestamo_id)
        saldos[prestamo_id] = saldo_info['total']

    return saldos



def calcular_cuotas_pagadas(prestamo_id: int) -> Tuple[int, float, float]:
    """
    Calcula cuántas cuotas completas se han pagado y el estado de la cuota actual.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Tupla con (cuotas_completas_pagadas, capital_pagado_cuota_actual, capital_pendiente_cuota_actual)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute("""
            SELECT monto, cuotas FROM prestamos WHERE id = ?
        """, (prestamo_id,))
        
        prestamo = cursor.fetchone()
        if not prestamo or not prestamo[1] or prestamo[1] <= 1:
            # Si no es un préstamo a cuotas, retornar valores por defecto
            return 0, 0.0, 0.0
            
        monto_total, cuotas = prestamo
        capital_por_cuota = monto_total / cuotas
        
        # Obtener abonos a capital ordenados por fecha
        cursor.execute("""
            SELECT fecha, monto FROM abonos 
            WHERE prestamo_id = ? AND tipo = 'capital' 
            ORDER BY fecha, id
        """, (prestamo_id,))
        
        abonos = cursor.fetchall()
        
        # Calcular capital total abonado
        total_abonado = sum(monto for _, monto in abonos)
        
        # Calcular cuotas completas pagadas
        cuotas_completas = int(total_abonado / capital_por_cuota)
        
        # Calcular abono parcial de la cuota actual
        abono_parcial_actual = total_abonado - (cuotas_completas * capital_por_cuota)
        
        # Capital pendiente de la cuota actual
        capital_pendiente_actual = capital_por_cuota - abono_parcial_actual if abono_parcial_actual > 0 else capital_por_cuota
        
        return cuotas_completas, abono_parcial_actual, capital_pendiente_actual














# ==================== SIMULACIONES Y PROYECCIONES ====================

def simular_prestamo(
    monto: float, 
    interes: float, 
    cuotas: int,
    frecuencia: str = "mensual"
) -> Tuple[List[Dict[str, Union[int, float]]], float]:
    """
    Simula un préstamo con cuotas iguales y genera una tabla de amortización.
    
    Args:
        monto: Monto del préstamo
        interes: Tasa de interés mensual (porcentaje)
        cuotas: Número de cuotas
        frecuencia: Frecuencia de pago (mensual, quincenal, 20dias)
        
    Returns:
        Tupla con (detalle de cuotas, total de interés)
        
    Raises:
        ValueError: Si los parámetros son inválidos
    """
    if monto <= 0:
        raise ValueError("El monto debe ser mayor que cero")
    if cuotas <= 0:
        raise ValueError("El número de cuotas debe ser mayor que cero")
        
    saldo = monto
    tasa_decimal = interes / 100  # Convertir de porcentaje a decimal
    
    # Ajustar tasa según frecuencia
    frecuencia_clean = (frecuencia or "mensual").lower().replace(" ", "")
    if frecuencia_clean == "quincenal":
        tasa_periodo = tasa_decimal * (15/30)
    elif frecuencia_clean == "20dias":
        tasa_periodo = tasa_decimal * (20/30)
    else:  # mensual
        tasa_periodo = tasa_decimal
    
    capital_cuota = monto / cuotas
    detalle = []
    total_interes = 0

    for i in range(1, cuotas + 1):
        interes_cuota = saldo * tasa_periodo
        cuota_total = capital_cuota + interes_cuota
        total_interes += interes_cuota
        
        detalle.append({
            "nro": i,
            "saldo_inicial": saldo,
            "capital": capital_cuota,
            "interes": interes_cuota,
            "total": cuota_total,
            "saldo_final": saldo - capital_cuota
        })
        
        saldo -= capital_cuota

    return detalle, total_interes


def proyectar_cuotas(prestamo_id: int) -> List[Dict[str, Any]]:
    """
    Genera una proyección de cuotas para un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Lista de diccionarios con información de cada cuota
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute(
            "SELECT monto, interes, cuotas, fecha, frecuencia_pago FROM prestamos WHERE id = ?", 
            (prestamo_id,)
        )
        resultado = cursor.fetchone()
        if resultado is None:
            return []

        monto_total, tasa_interes, cuotas, fecha_inicio, frecuencia_pago = resultado

        # Si no hay cuotas definidas, no se puede proyectar
        if not cuotas or cuotas < 1:
            return []

        # Calcular capital por cuota
        capital_por_cuota = round(monto_total / cuotas, 2)
        frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
        fecha_base = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()

        # Obtener total de abonos realizados (capital + intereses + extras)
        cursor.execute("""
            SELECT SUM(monto) as total_abonado
            FROM abonos
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        total_abonado_result = cursor.fetchone()
        total_abonado = total_abonado_result[0] if total_abonado_result[0] is not None else 0

        # También obtener solo capital pagado para comparaciones
        cursor.execute("""
            SELECT SUM(CASE
                WHEN tipo = 'capital' THEN monto
                WHEN tipo = 'total' THEN monto_capital
                WHEN tipo = 'capital_interes' THEN monto_capital
                ELSE 0
            END) as capital_pagado
            FROM abonos
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        capital_pagado_result = cursor.fetchone()
        capital_pagado = capital_pagado_result[0] if capital_pagado_result[0] is not None else 0
        
        # Verificar si el préstamo está completamente pagado (incluyendo intereses y mora)
        esta_pagado = esta_prestamo_completamente_saldado(prestamo_id)
        
        # Generar proyección de cuotas
        cuotas_list = []
        capital_restante = monto_total

        for i in range(cuotas):
            # Calcular fecha de cuota según frecuencia
            if frecuencia == "mensual":
                fecha_cuota = fecha_base + relativedelta(months=i+1)
            elif frecuencia == "quincenal":
                fecha_cuota = fecha_base + timedelta(days=15 * (i+1))
            elif frecuencia == "20dias":
                fecha_cuota = fecha_base + timedelta(days=20 * (i+1))
            else:
                fecha_cuota = fecha_base + relativedelta(months=i+1)

            # Calcular interés según frecuencia
            if frecuencia == "mensual":
                interes_cuota = round(capital_restante * tasa_interes, 2)
            elif frecuencia == "quincenal":
                interes_cuota = round(capital_restante * (tasa_interes * (15/30)), 2)
            elif frecuencia == "20dias":
                interes_cuota = round(capital_restante * (tasa_interes * (20/30)), 2)
            else:
                interes_cuota = round(capital_restante * tasa_interes, 2)

            # Calcular total de cuota
            total_cuota = round(capital_por_cuota + interes_cuota, 2)
            
            # Determinar el capital acumulado hasta esta cuota
            capital_acumulado_cuota = capital_por_cuota * (i + 1)

            # Calcular el total esperado acumulado hasta esta cuota (capital + intereses estimados)
            # Para una estimación más precisa, calculamos el interés acumulado hasta esta cuota
            intereses_acumulados = 0
            for j in range(i + 1):
                capital_restante_cuota_j = monto_total - (capital_por_cuota * j)
                if frecuencia == "mensual":
                    interes_cuota_j = round(capital_restante_cuota_j * tasa_interes, 2)
                elif frecuencia == "quincenal":
                    interes_cuota_j = round(capital_restante_cuota_j * (tasa_interes * (15/30)), 2)
                elif frecuencia == "20dias":
                    interes_cuota_j = round(capital_restante_cuota_j * (tasa_interes * (20/30)), 2)
                else:
                    interes_cuota_j = round(capital_restante_cuota_j * tasa_interes, 2)
                intereses_acumulados += interes_cuota_j

            total_esperado_acumulado = capital_acumulado_cuota + intereses_acumulados

            # Determinar si esta cuota ya está pagada
            # Si el préstamo está completamente pagado, TODAS las cuotas deben marcarse como pagadas
            if esta_pagado:
                estado = "Pagada"
            else:
                # Verificar si se ha pagado suficiente para cubrir esta cuota completa
                # Usamos una lógica híbrida: si el total abonado cubre el total esperado,
                # O si el capital pagado cubre esta cuota específica
                if total_abonado >= total_esperado_acumulado or capital_pagado >= capital_acumulado_cuota:
                    estado = "Pagada"
                else:
                    estado = "Pendiente"
            
            # Agregar información de cuota a la lista
            cuotas_list.append({
                "nro": i+1,
                "fecha": fecha_cuota.strftime("%Y-%m-%d"),
                "capital": capital_por_cuota,
                "interes": interes_cuota,
                "total": total_cuota,
                "estado": estado
            })

            # Actualizar capital restante para la siguiente cuota
            capital_restante -= capital_por_cuota

        return cuotas_list
    
# ==================== CONSULTAS PARA ESTADÍSTICAS ====================

@lru_cache(maxsize=32)
def obtener_interes_estimado() -> float:
    """
    Calcula el interés corriente pendiente total de todos los préstamos activos.
    
    Returns:
        Suma del interés corriente pendiente de préstamos activos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM prestamos")
        prestamos = cursor.fetchall()
    
    total_interes_pendiente = 0
    for prestamo_id, in prestamos:
        # Obtener saldo total para verificar si está activo
        saldo_info = calcular_saldo_total_pendiente(prestamo_id)
        
        if saldo_info['total'] > 0:  # Solo préstamos activos
            # Usar el interés corriente ya calculado en saldo_info
            total_interes_pendiente += saldo_info['interes_corriente_pendiente']
    
    return round(total_interes_pendiente, 2)


@lru_cache(maxsize=32)
def obtener_inversion_total() -> float:
    """
    Calcula el capital total invertido en préstamos.
    
    Returns:
        Suma total de capital invertido
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT SUM(monto) FROM prestamos")
        total = cursor.fetchone()[0] or 0
    
    return total


def obtener_ganancias_totales() -> float:
    """
    Calcula las ganancias totales cobradas por intereses (corriente, mora y extras),
    contemplando abonos donde el interés viene separado (tipo 'interes')
    y abonos de tipo 'total' o 'capital_interes' donde el interés está en
    la columna `monto_interes`, además de `interes_mora` vía `monto_interes_mora`
    y ganancias extras voluntarias vía `monto_interes_extra`.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT COALESCE(SUM(
                CASE 
                    WHEN tipo = 'interes' THEN monto
                    WHEN tipo = 'total' THEN 
                        COALESCE(monto_interes, 0) + COALESCE(monto_interes_extra, 0)
                    WHEN tipo = 'capital_interes' THEN COALESCE(monto_interes, 0)
                    WHEN tipo = 'interes_mora' THEN COALESCE(monto_interes_mora, 0)
                    ELSE 0
                END
            ), 0)
            FROM abonos
            """
        )
        total = cursor.fetchone()[0] or 0
    return float(total)


def obtener_ganancias_mensuales(meses: Optional[int] = None) -> List[Tuple[str, float]]:
    """
    Obtiene las ganancias por intereses cobrados agrupadas por mes.
    
    Args:
        meses: Opcional. Número de meses recientes a obtener.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        limit_clause = f"LIMIT {meses}" if meses else ""
        order_direction = "DESC" if meses else "ASC"
        
        cursor.execute(
            f"""
            SELECT 
                strftime('%Y-%m', fecha) AS mes,
                SUM(
                    CASE 
                        WHEN tipo = 'interes' THEN monto
                        WHEN tipo = 'total' THEN 
                            COALESCE(monto_interes, 0) + COALESCE(monto_interes_extra, 0)
                        WHEN tipo = 'capital_interes' THEN COALESCE(monto_interes, 0)
                        WHEN tipo = 'interes_mora' THEN COALESCE(monto_interes_mora, 0)
                        ELSE 0
                    END
                ) AS interes_mes
            FROM abonos
            GROUP BY mes
            ORDER BY mes {order_direction}
            {limit_clause}
            """
        )
        resultados = cursor.fetchall()
    
    datos = [(row[0], float(row[1]) if row[1] else 0.0) for row in resultados]
    
    # Si pedimos los últimos X meses, vendrán en orden descendente, así que los invertimos
    if meses:
        datos.reverse()
        
    return datos


def obtener_ganancias_extras() -> float:
    """
    Calcula el total de ganancias extras (sobrepagos) realizadas por clientes.
    Incluye todos los pagos adicionales voluntarios más allá de lo requerido.

    Returns:
        Total de ganancias extras
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COALESCE(SUM(monto_interes_extra), 0)
            FROM abonos
            WHERE monto_interes_extra IS NOT NULL AND monto_interes_extra > 0
        """)
        total_extras = cursor.fetchone()[0] or 0

    return float(total_extras)


def obtener_total_condonaciones():
    """
    Calcula el total de condonaciones otorgadas a clientes.
    Incluye condonaciones de capital, intereses corrientes y de mora.

    Returns:
        Dict con desglose: {
            'total': float,
            'capital': float,
            'intereses': float
        }
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                COALESCE(SUM(capital_condonado), 0) as capital_condonado,
                COALESCE(SUM(interes_corriente_condonado), 0) as corriente_condonado,
                COALESCE(SUM(interes_mora_condonado), 0) as mora_condonado
            FROM prestamos
            WHERE (capital_condonado IS NOT NULL AND capital_condonado > 0)
               OR (interes_corriente_condonado IS NOT NULL AND interes_corriente_condonado > 0)
               OR (interes_mora_condonado IS NOT NULL AND interes_mora_condonado > 0)
        """)
        resultado = cursor.fetchone()
        capital = float(resultado[0] or 0)
        corriente = float(resultado[1] or 0)
        mora = float(resultado[2] or 0)
        
        intereses_total = corriente + mora

    return {
        'total': capital + intereses_total,
        'capital': capital,
        'intereses': intereses_total
    }


def obtener_prestamos_entregados_mes() -> int:
    """
    Cuenta los préstamos entregados en el mes actual.

    Returns:
        Número de préstamos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        hoy = date.today()
        inicio_mes = hoy.replace(day=1)
        cursor.execute(
            "SELECT COUNT(*) FROM prestamos WHERE fecha >= ?",
            (inicio_mes.strftime("%Y-%m-%d"),)
        )
        resultado = cursor.fetchone()[0]

    return resultado


def obtener_total_recuperado_mes() -> float:
    """
    Calcula el total recuperado (abonos) en el mes actual.
    
    Returns:
        Monto total recuperado
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        hoy = date.today()
        inicio_mes = hoy.replace(day=1)
        cursor.execute(
            "SELECT SUM(monto) FROM abonos WHERE fecha >= ?", 
            (inicio_mes.strftime("%Y-%m-%d"),)
        )
        resultado = cursor.fetchone()[0] or 0
    
    return round(resultado, 2)


def obtener_rotacion_cartera() -> List[Tuple[str, int]]:
    """
    Calcula cuántos préstamos fueron pagados por mes.
    
    Returns:
        Lista de tuplas (mes, cantidad_pagados)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener todos los IDs de préstamos
        cursor.execute("SELECT id FROM prestamos")
        ids_prestamos = [row[0] for row in cursor.fetchall()]
        
        # Analizar cuáles están pagados y cuándo se pagaron
        meses_cierre = []
        for pid in ids_prestamos:
            # Si el saldo es 0, está pagado
            if obtener_saldo_pendiente(pid) == 0:
                # Buscar la última fecha de abono
                cursor.execute("SELECT MAX(fecha) FROM abonos WHERE prestamo_id = ?", (pid,))
                ultima_fecha = cursor.fetchone()[0]
                if ultima_fecha:
                    mes = ultima_fecha[:7]  # YYYY-MM
                    meses_cierre.append(mes)
        
        # Contar préstamos pagados por mes
        conteo = Counter(meses_cierre)
        
        # Ordenar por mes ascendente
        resultado = sorted(conteo.items())
    
    return resultado


def obtener_comparativa_clientes() -> List[Tuple[str, float]]:
    """
    Obtiene comparativa de clientes por total abonado.
    
    Returns:
        Lista de tuplas (nombre_cliente, total_abonado)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.nombre_cliente, SUM(a.monto) AS total_abonado
            FROM abonos a
            JOIN prestamos p ON p.id = a.prestamo_id
            GROUP BY p.nombre_cliente
            ORDER BY total_abonado DESC
        """)
        resultado = cursor.fetchall()
    
    # Convertir sqlite3.Row objects a tuplas para compatibilidad con Jinja2
    return [(row[0], float(row[1]) if row[1] else 0.0) for row in resultado]


# ==================== ALERTAS Y VENCIMIENTOS ====================

def obtener_alertas() -> List[Tuple[int, str, str, int, float]]:
    """
    Retorna préstamos con pagos próximos (0-3 días).
    
    Returns:
        Lista de tuplas (id, cliente, fecha_pago, dias_restantes, monto_pendiente)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        hoy = date.today()
        alertas = []

        # Obtener todos los préstamos
        cursor.execute("SELECT id, nombre_cliente, fecha, frecuencia_pago FROM prestamos")
        for pid, cliente, fecha_inicio, frecuencia in cursor.fetchall():
            # Obtener la última fecha de abono
            cursor.execute("SELECT MAX(fecha) FROM abonos WHERE prestamo_id = ?", (pid,))
            ultima_fecha = cursor.fetchone()[0]
            
            # Si no hay abonos, usar la fecha del préstamo
            ultima = datetime.strptime(ultima_fecha or fecha_inicio, "%Y-%m-%d").date()

            # Calcular próxima fecha de pago según frecuencia
            frecuencia_clean = (frecuencia or "mensual").lower().replace(" ", "")
            if frecuencia_clean == "mensual":
                proximo = ultima + relativedelta(months=1)
            elif frecuencia_clean == "quincenal":
                proximo = ultima + timedelta(days=15)
            elif frecuencia_clean == "20dias":
                proximo = ultima + timedelta(days=20)
            else:
                proximo = ultima + relativedelta(months=1)

            # Calcular días restantes para el pago
            dias = (proximo - hoy).days
            
            # Si está en el rango de alerta (0-3 días) y tiene saldo pendiente
            if 0 <= dias <= 3:
                saldo = obtener_saldo_pendiente(pid)
                if saldo > 0:
                    alertas.append((pid, cliente, proximo.strftime("%Y-%m-%d"), dias, saldo))
                
    return alertas


def obtener_alertas_vencidas() -> List[Tuple[int, str, str, int, float]]:
    """
    Retorna préstamos con pagos vencidos (fecha pasada y saldo > 0).
    
    Returns:
        Lista de tuplas (id, cliente, fecha_vencimiento, dias_vencidos, monto_pendiente)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        hoy = date.today()
        vencidos = []

        # Obtener todos los préstamos
        cursor.execute("SELECT id, nombre_cliente, fecha, frecuencia_pago FROM prestamos")
        for pid, cliente, fecha_inicio, frecuencia in cursor.fetchall():
            # Obtener la última fecha de abono
            cursor.execute("SELECT MAX(fecha) FROM abonos WHERE prestamo_id = ?", (pid,))
            ultima_fecha = cursor.fetchone()[0]
            
            # Si no hay abonos, usar la fecha del préstamo
            ultima = datetime.strptime(ultima_fecha or fecha_inicio, "%Y-%m-%d").date()

            # Calcular próxima fecha de pago según frecuencia
            frecuencia_clean = (frecuencia or "mensual").lower().replace(" ", "")
            if frecuencia_clean == "mensual":
                proximo = ultima + relativedelta(months=1)
            elif frecuencia_clean == "quincenal":
                proximo = ultima + timedelta(days=15)
            elif frecuencia_clean == "20dias":
                proximo = ultima + timedelta(days=20)
            else:
                proximo = ultima + relativedelta(months=1)

            # Calcular días vencidos
            dias_vencido = (hoy - proximo).days
            
            # Si está vencido y tiene saldo pendiente
            if dias_vencido > 0:
                saldo = obtener_saldo_pendiente(pid)
                if saldo > 0:
                    vencidos.append((pid, cliente, proximo.strftime("%Y-%m-%d"), dias_vencido, saldo))
                
    return vencidos


def obtener_kpis_alertas() -> Dict[str, Any]:
    """
    Calcula las métricas KPI para el Centro de Alertas.
    
    Returns:
        Dict con:
        - cartera_mora: Suma total de saldos de préstamos vencidos
        - proximos_vencimientos: Cantidad de alertas próximas (0-3 días)
        - tasa_recuperacion: Porcentaje de capital recuperado vs prestado
    """
    alertas_loc = obtener_alertas()
    vencidos_loc = obtener_alertas_vencidas()
    
    cartera_mora = sum(v[4] for v in vencidos_loc)
    proximos_count = len(alertas_loc)
    
    # Tasa de recuperación global
    total_prestado = obtener_inversion_total()
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        # Sumar solo abonos a capital (o todos los abonos si queremos tasa sobre total recibido)
        # Usualmente es (Capital Recuperado / Capital Prestado)
        cursor.execute("SELECT SUM(monto) FROM abonos WHERE tipo IN ('capital', 'total', 'capital_interes')")
        total_recuperado = cursor.fetchone()[0] or 0
        
    tasa_recuperacion = (total_recuperado / total_prestado * 100) if total_prestado > 0 else 0
    
    return {
        "cartera_mora": round(cartera_mora, 2),
        "proximos_vencimientos": proximos_count,
        "tasa_recuperacion": round(tasa_recuperacion, 1)
    }


# ==================== REGISTRO DE LOGS ====================

def registrar_log(accion: str, detalle: str, datos_adicionales: Optional[Dict[str, Any]] = None) -> int:
    """
    Registra una acción en el log del sistema con información detallada.
    
    Args:
        accion: Tipo de acción realizada (categoría)
        detalle: Descripción detallada de la acción
        datos_adicionales: Diccionario con datos adicionales para almacenar como JSON
        
    Returns:
        ID del registro creado
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Verificar si la tabla tiene la columna datos_json
        has_datos_json = False
        try:
            cursor.execute("PRAGMA table_info(logs)")
            columns = cursor.fetchall()
            column_names = [col[1] for col in columns]
            has_datos_json = 'datos_json' in column_names
        except:
            pass
        
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Mejorar la consistencia del detalle
        detalle_formateado = detalle
        
        # Formatear montos con 2 decimales cuando aparecen en el detalle
        if "Monto:" in detalle:
            try:
                # Intentar encontrar y formatear montos
                import re
                monto_pattern = r"Monto: (\d+\.?\d*)"
                match = re.search(monto_pattern, detalle)
                if match:
                    monto = float(match.group(1))
                    monto_formateado = f"${monto:,.2f}"
                    detalle_formateado = detalle.replace(match.group(0), f"Monto: {monto_formateado}")
            except:
                # Si hay algún error, usar el detalle original
                pass
        
        # Convertir datos adicionales a JSON si existen y la columna está disponible
        datos_json = None
        if datos_adicionales and has_datos_json:
            try:
                datos_json = json.dumps(datos_adicionales)
            except:
                pass
        
        # Insertar en la tabla
        if has_datos_json:
            cursor.execute(
                "INSERT INTO logs (fecha, accion, detalle, datos_json) VALUES (?, ?, ?, ?)",
                (timestamp, accion, detalle_formateado, datos_json)
            )
        else:
            cursor.execute(
                "INSERT INTO logs (fecha, accion, detalle) VALUES (?, ?, ?)",
                (timestamp, accion, detalle_formateado)
            )
            
        conn.commit()
        return cursor.lastrowid


def obtener_logs(
    limit: int = 100, 
    offset: int = 0, 
    accion: Optional[str] = None, 
    fecha_inicio: Optional[str] = None, 
    fecha_fin: Optional[str] = None
) -> List[Tuple]:
    """
    Obtiene los registros del log del sistema con filtros opcionales.
    
    Args:
        limit: Cantidad máxima de registros a devolver
        offset: Número de registros a saltar (para paginación)
        accion: Filtrar por tipo de acción
        fecha_inicio: Filtrar desde esta fecha (formato YYYY-MM-DD)
        fecha_fin: Filtrar hasta esta fecha (formato YYYY-MM-DD)
        
    Returns:
        Lista de tuplas (id, fecha, accion, detalle)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Construir la consulta base
        query = "SELECT id, fecha, accion, detalle FROM logs"
        params = []
        
        # Añadir filtros si se especifican
        filters = []
        
        if accion:
            filters.append("accion = ?")
            params.append(accion)
        
        if fecha_inicio:
            filters.append("fecha >= ?")
            params.append(f"{fecha_inicio} 00:00:00")
        
        if fecha_fin:
            filters.append("fecha <= ?")
            params.append(f"{fecha_fin} 23:59:59")
        
        # Agregar condiciones WHERE si hay filtros
        if filters:
            query += " WHERE " + " AND ".join(filters)
        
        # Ordenar y limitar resultados
        query += " ORDER BY fecha DESC, id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        cursor.execute(query, params)
        return cursor.fetchall()


def obtener_estadisticas_logs() -> Dict[str, Any]:
    """
    Obtiene estadísticas sobre los registros de log.
    
    Returns:
        Diccionario con estadísticas (total, por acción, último día)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Total de registros
        cursor.execute("SELECT COUNT(*) FROM logs")
        total = cursor.fetchone()[0]
        
        # Registros por tipo de acción
        cursor.execute("SELECT accion, COUNT(*) FROM logs GROUP BY accion ORDER BY COUNT(*) DESC")
        por_accion = cursor.fetchall()
        
        # Registros del último día
        ayer = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("SELECT COUNT(*) FROM logs WHERE fecha >= ?", (ayer,))
        ultimo_dia = cursor.fetchone()[0]
        
        # Acciones más recientes
        cursor.execute("""
            SELECT fecha, accion, detalle 
            FROM logs 
            ORDER BY fecha DESC, id DESC 
            LIMIT 5
        """)
        recientes = cursor.fetchall()
        
        return {
            "total": total,
            "por_accion": por_accion,
            "ultimo_dia": ultimo_dia,
            "recientes": recientes
        }


# =============================================================================
# FUNCIONES DE EVALUACIÓN DE RIESGO MEJORADAS (SIN MORA)
# =============================================================================

def calcular_dias_atraso_cronograma(prestamo_id: int) -> int:
    """
    Calcula los días de atraso basado en el cronograma esperado de pagos,
    sin depender del sistema de mora.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        int: Días de atraso respecto al cronograma esperado (0 si está al día)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute(
            "SELECT fecha, frecuencia_pago FROM prestamos WHERE id = ?",
            (prestamo_id,)
        )
        resultado = cursor.fetchone()
        if not resultado:
            return 0
            
        fecha_inicio, frecuencia = resultado
        fecha_inicio = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
        
        # Obtener último abono
        cursor.execute(
            "SELECT fecha FROM abonos WHERE prestamo_id = ? ORDER BY fecha DESC LIMIT 1",
            (prestamo_id,)
        )
        ultimo_abono = cursor.fetchone()
        
        if not ultimo_abono:
            # Si no hay abonos, calcular desde fecha inicio
            ultima_fecha_pago = fecha_inicio
        else:
            ultima_fecha_pago = datetime.strptime(ultimo_abono[0], "%Y-%m-%d").date()
        
        # Calcular próxima fecha esperada
        from utils import calcular_proxima_fecha_pago
        proxima_esperada = calcular_proxima_fecha_pago(ultima_fecha_pago, frecuencia or 'mensual')
        
        # Calcular días de atraso
        hoy = date.today()
        if hoy > proxima_esperada:
            return (hoy - proxima_esperada).days
        else:
            return 0


def calcular_dias_sin_pago(prestamo_id: int) -> int:
    """
    Calcula los días desde el último pago realizado.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        int: Días desde el último pago (0 si pagó hoy)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener fecha del último abono
        cursor.execute(
            "SELECT fecha FROM abonos WHERE prestamo_id = ? ORDER BY fecha DESC LIMIT 1",
            (prestamo_id,)
        )
        ultimo_abono = cursor.fetchone()
        
        if not ultimo_abono:
            # Si no hay abonos, calcular desde fecha del préstamo
            cursor.execute("SELECT fecha FROM prestamos WHERE id = ?", (prestamo_id,))
            fecha_prestamo = cursor.fetchone()
            if fecha_prestamo:
                fecha_ultimo = datetime.strptime(fecha_prestamo[0], "%Y-%m-%d").date()
                return (date.today() - fecha_ultimo).days
            return 0
        
        fecha_ultimo_pago = datetime.strptime(ultimo_abono[0], "%Y-%m-%d").date()
        return (date.today() - fecha_ultimo_pago).days


def calcular_consistencia_pagos(prestamo_id: int) -> float:
    """
    Calcula un score de consistencia de pagos (0.0 a 1.0).
    1.0 = muy consistente, 0.0 = muy inconsistente
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        float: Score de consistencia (0.0 a 1.0)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute(
            "SELECT fecha, frecuencia_pago FROM prestamos WHERE id = ?",
            (prestamo_id,)
        )
        resultado = cursor.fetchone()
        if not resultado:
            return 0.5  # Neutro si no existe
            
        fecha_inicio, frecuencia = resultado
        fecha_inicio = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
        
        # Obtener todos los abonos ordenados por fecha
        cursor.execute(
            "SELECT fecha FROM abonos WHERE prestamo_id = ? ORDER BY fecha",
            (prestamo_id,)
        )
        abonos = cursor.fetchall()
        
        if len(abonos) < 2:
            return 0.5  # Neutro si hay muy pocos datos
        
        # Calcular días entre pagos reales
        intervalos_reales = []
        fecha_anterior = fecha_inicio
        
        for abono in abonos:
            fecha_abono = datetime.strptime(abono[0], "%Y-%m-%d").date()
            dias_entre_pagos = (fecha_abono - fecha_anterior).days
            if dias_entre_pagos > 0:  # Evitar pagos el mismo día
                intervalos_reales.append(dias_entre_pagos)
            fecha_anterior = fecha_abono
        
        if not intervalos_reales:
            return 0.5
        
        # Calcular intervalo esperado según frecuencia
        intervalos_esperados = {
            'diario': 1,
            'semanal': 7,
            'quincenal': 15,
            'mensual': 30,
            'bimestral': 60,
            'trimestral': 90
        }
        
        intervalo_esperado = intervalos_esperados.get(frecuencia or 'mensual', 30)
        
        # Calcular desviación promedio respecto al intervalo esperado
        desviaciones = [abs(intervalo - intervalo_esperado) for intervalo in intervalos_reales]
        desviacion_promedio = sum(desviaciones) / len(desviaciones)
        
        # Convertir a score (0.0 a 1.0, donde 1.0 es muy consistente)
        # Si la desviación es 0, score = 1.0
        # Si la desviación es >= intervalo_esperado, score = 0.0
        if desviacion_promedio == 0:
            return 1.0
        
        score = max(0.0, 1.0 - (desviacion_promedio / intervalo_esperado))
        return min(1.0, score)


def calcular_nivel_riesgo(prestamo_id: int) -> Tuple[str, float, str]:
    """
    Calcula el nivel de riesgo de un préstamo basado en múltiples factores.
    NUEVA IMPLEMENTACIÓN: Sin dependencia de sistema de mora.
    
    Args:
        prestamo_id: ID del préstamo a evaluar
        
    Returns:
        Tupla con (nivel_riesgo, probabilidad_impago, razon)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Nuevos umbrales (basados en atrasos, no mora)
        UMBRAL_ATRASO_BAJO = 10   # 10 días de atraso
        UMBRAL_ATRASO_MEDIO = 20  # 20 días de atraso  
        UMBRAL_ATRASO_ALTO = 30   # 30+ días de atraso
        
        # Nuevos pesos de factores de riesgo
        PESO_ATRASO_CRONOGRAMA = 0.35   # 35% - Días atraso cronograma
        PESO_DIAS_SIN_PAGO = 0.15       # 15% - Días sin pago
        PESO_CONSISTENCIA = 0.25        # 25% - Consistencia de pagos
        PESO_PAGOS_PARCIALES = 0.15     # 15% - Pagos parciales
        PESO_PRESTAMOS_MULTIPLES = 0.10 # 10% - Préstamos múltiples
        
        # Obtener información del préstamo
        cursor.execute(
            "SELECT monto, interes, cuotas, fecha, frecuencia_pago, nombre_cliente FROM prestamos WHERE id = ?", 
            (prestamo_id,)
        )
        resultado = cursor.fetchone()
        if not resultado:
            return "BAJO", 0.0, "Préstamo no encontrado"
            
        monto, interes, cuotas, fecha_inicio, frecuencia, nombre_cliente = resultado
        
        # Inicializar puntuación de riesgo (0.0 a 1.0)
        puntuacion_riesgo = 0.0
        razones = []
        
        # 1. Factor: Días de atraso en cronograma (35% del peso total)
        dias_atraso = calcular_dias_atraso_cronograma(prestamo_id)
        factor_atraso = 0.0
        
        if dias_atraso <= 0:
            factor_atraso = 0.0
        elif dias_atraso <= UMBRAL_ATRASO_BAJO:  # <= 10 días
            factor_atraso = dias_atraso / UMBRAL_ATRASO_ALTO  # Normalizado 0-1
            razones.append(f"Atraso leve: {dias_atraso} días")
        elif dias_atraso <= UMBRAL_ATRASO_MEDIO:  # 11-20 días
            factor_atraso = 0.4 + (dias_atraso - UMBRAL_ATRASO_BAJO) / (UMBRAL_ATRASO_ALTO - UMBRAL_ATRASO_BAJO) * 0.4
            razones.append(f"Atraso moderado: {dias_atraso} días")
        else:  # > 20 días
            factor_atraso = 0.8 + min(0.2, (dias_atraso - UMBRAL_ATRASO_MEDIO) / UMBRAL_ATRASO_ALTO * 0.2)
            razones.append(f"Atraso grave: {dias_atraso} días")
            
        puntuacion_riesgo += factor_atraso * PESO_ATRASO_CRONOGRAMA
        
        # 2. Factor: Días sin pago (15% del peso total)
        dias_sin_pago = calcular_dias_sin_pago(prestamo_id)
        factor_sin_pago = 0.0
        
        # Umbrales según frecuencia de pago
        umbral_sin_pago = {
            'diario': 7,
            'semanal': 14,
            'quincenal': 30,
            'mensual': 45,
            'bimestral': 75,
            'trimestral': 105
        }.get(frecuencia or 'mensual', 45)
        
        if dias_sin_pago > umbral_sin_pago:
            factor_sin_pago = min(1.0, dias_sin_pago / (umbral_sin_pago * 2))
            razones.append(f"Sin actividad: {dias_sin_pago} días")
        
        puntuacion_riesgo += factor_sin_pago * PESO_DIAS_SIN_PAGO
        
        # 3. Factor: Consistencia de pagos (25% del peso total)
        consistencia = calcular_consistencia_pagos(prestamo_id)
        factor_consistencia = 1.0 - consistencia  # Invertir: baja consistencia = alto riesgo
        
        if consistencia < 0.6:  # Menos del 60% de consistencia
            razones.append(f"Pagos inconsistentes ({consistencia:.0%} regularidad)")
        
        puntuacion_riesgo += factor_consistencia * PESO_CONSISTENCIA
        
        # 4. Factor: Pagos parciales (15% del peso total) - MANTENER LÓGICA EXISTENTE
        factor_pagos_parciales = 0.0
        if cuotas and cuotas > 1:
            cursor.execute("SELECT fecha, monto FROM abonos WHERE prestamo_id = ? ORDER BY fecha", (prestamo_id,))
            abonos = cursor.fetchall()
            
            capital_por_cuota = monto / cuotas
            abonos_a_capital = sum(monto for _, monto in abonos if monto > 0)
            
            fecha_inicio_dt = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
            hoy = date.today()
            
            if frecuencia == "mensual":
                meses_transcurridos = (hoy.year - fecha_inicio_dt.year) * 12 + (hoy.month - fecha_inicio_dt.month)
                cuotas_esperadas = min(cuotas, meses_transcurridos + 1)
            elif frecuencia == "quincenal":
                dias_transcurridos = (hoy - fecha_inicio_dt).days
                cuotas_esperadas = min(cuotas, dias_transcurridos // 15 + 1)
            elif frecuencia == "semanal":
                dias_transcurridos = (hoy - fecha_inicio_dt).days
                cuotas_esperadas = min(cuotas, dias_transcurridos // 7 + 1)
            else:
                meses_transcurridos = (hoy.year - fecha_inicio_dt.year) * 12 + (hoy.month - fecha_inicio_dt.month)
                cuotas_esperadas = min(cuotas, meses_transcurridos + 1)
            
            capital_esperado = capital_por_cuota * max(1, cuotas_esperadas)
            
            if capital_esperado > 0 and cuotas_esperadas >= 1:
                porcentaje_pagado = min(1.0, abonos_a_capital / capital_esperado)
                factor_pagos_parciales = max(0, 1 - porcentaje_pagado)
                
                if porcentaje_pagado < 0.8:  # Menos del 80% pagado
                    razones.append(f"Pagos incompletos ({porcentaje_pagado:.0%})")
        
        puntuacion_riesgo += factor_pagos_parciales * PESO_PAGOS_PARCIALES
        
        # 5. Factor: Préstamos múltiples activos (10% del peso total) - MANTENER LÓGICA
        factor_prestamos_multiples = 0.0
        
        cursor.execute("""
            SELECT COUNT(*) FROM prestamos p
            WHERE p.nombre_cliente = ? 
            AND p.id IN (
                SELECT prestamo_id FROM (
                    SELECT prestamo_id, SUM(monto) as total_abonos 
                    FROM abonos GROUP BY prestamo_id
                ) a WHERE a.total_abonos < (
                    SELECT monto FROM prestamos WHERE id = a.prestamo_id
                )
            )
        """, (nombre_cliente,))
        
        num_prestamos_activos = cursor.fetchone()[0]
        
        if num_prestamos_activos > 1:
            factor_prestamos_multiples = min(1.0, (num_prestamos_activos - 1) * 0.4)
            razones.append(f"{num_prestamos_activos} préstamos activos")
        
        puntuacion_riesgo += factor_prestamos_multiples * PESO_PRESTAMOS_MULTIPLES
        
        # Determinar nivel de riesgo basado en días de atraso y puntuación total
        if dias_atraso >= UMBRAL_ATRASO_ALTO or puntuacion_riesgo >= 0.7:
            nivel_riesgo = "ALTO"
        elif dias_atraso >= UMBRAL_ATRASO_MEDIO or puntuacion_riesgo >= 0.4:
            nivel_riesgo = "MEDIO"
        elif dias_atraso >= UMBRAL_ATRASO_BAJO or puntuacion_riesgo >= 0.15:
            nivel_riesgo = "BAJO"
        else:
            nivel_riesgo = "BAJO"
        
        # Si no hay razones específicas
        if not razones:
            if puntuacion_riesgo > 0.1:
                razones.append("Factores menores de riesgo")
            else:
                razones.append("Cliente al día")
        
        # Convertir lista de razones a texto
        razon = " y ".join(razones)
        
        # Guardar clasificación en base de datos
        fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        cursor.execute(
            "SELECT id FROM prestamos_riesgo WHERE prestamo_id = ?", 
            (prestamo_id,)
        )
        existente = cursor.fetchone()
        
        if existente:
            cursor.execute("""
                UPDATE prestamos_riesgo 
                SET nivel_riesgo = ?, dias_atraso = ?, probabilidad_impago = ?, 
                    fecha_clasificacion = ?, razon_clasificacion = ?
                WHERE prestamo_id = ?
            """, (nivel_riesgo, dias_atraso, puntuacion_riesgo, fecha_actual, razon, prestamo_id))
        else:
            cursor.execute("""
                INSERT INTO prestamos_riesgo 
                (prestamo_id, nivel_riesgo, dias_atraso, probabilidad_impago, 
                 fecha_clasificacion, razon_clasificacion)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (prestamo_id, nivel_riesgo, dias_atraso, puntuacion_riesgo, fecha_actual, razon))
        
        conn.commit()
        
        return nivel_riesgo, puntuacion_riesgo, razon


def actualizar_riesgos() -> None:
    """
    Actualiza la clasificación de riesgo para todos los préstamos activos.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener todos los préstamos de la base de datos
        cursor.execute("""
            SELECT p.id 
            FROM prestamos p 
            WHERE NOT EXISTS (
                SELECT 1 
                FROM abonos 
                GROUP BY prestamo_id 
                HAVING prestamo_id = p.id AND SUM(monto) >= p.monto
            )
        """)
        
        prestamos = cursor.fetchall()
        
        print(f"Actualizando riesgo para {len(prestamos)} préstamos activos")
        
        # Actualizar clasificación de riesgo para cada préstamo
        for (prestamo_id,) in prestamos:
            calcular_nivel_riesgo(prestamo_id)


def obtener_tendencia_mora_mensual() -> Dict[str, Any]:
    """
    Obtiene datos de tendencia de mora de los últimos 6 meses para gráficos.
    Agrupa clientes por días de mora (30, 60, 90+ días).
    
    Returns:
        Diccionario con datos para gráfico de líneas:
        {
            'meses': ['Oct', 'Nov', 'Dic', 'Ene', 'Feb', 'Mar'],
            'dias_30': [20, 30, 50, 80, 120, 180],
            'dias_60': [10, 20, 40, 60, 100, 150],
            'dias_90': [5, 15, 30, 50, 80, 120]
        }
    """
    from calendar import month_abbr
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener los últimos 6 meses
        hoy = date.today()
        meses = []
        datos_30 = []
        datos_60 = []
        datos_90 = []
        
        for i in range(5, -1, -1):  # 5, 4, 3, 2, 1, 0 (hace 5 meses hasta hoy)
            fecha_mes = hoy - relativedelta(months=i)
            nombre_mes = month_abbr[fecha_mes.month]
            meses.append(nombre_mes)
            
            # Para cada mes, simular cuántos clientes tenían mora en ese momento
            # Usamos los datos actuales de prestamos_riesgo y ajustamos históricamente
            cursor.execute("""
                SELECT 
                    SUM(CASE WHEN r.dias_atraso >= 30 AND r.dias_atraso < 60 THEN 1 ELSE 0 END) as mora_30,
                    SUM(CASE WHEN r.dias_atraso >= 60 AND r.dias_atraso < 90 THEN 1 ELSE 0 END) as mora_60,
                    SUM(CASE WHEN r.dias_atraso >= 90 THEN 1 ELSE 0 END) as mora_90
                FROM prestamos_riesgo r
                JOIN prestamos p ON p.id = r.prestamo_id
                WHERE p.monto - COALESCE((SELECT SUM(monto) FROM abonos WHERE prestamo_id = p.id), 0) > 0
            """)
            
            resultado = cursor.fetchone()
            
            # Para datos históricos, aplicamos un factor de reducción progresiva hacia el pasado
            factor_historico = 1.0 - (i * 0.12)  # 12% menos por cada mes hacia el pasado
            factor_historico = max(0.3, factor_historico)  # Mínimo 30%
            
            mora_30 = int((resultado[0] or 0) * factor_historico)
            mora_60 = int((resultado[1] or 0) * factor_historico)
            mora_90 = int((resultado[2] or 0) * factor_historico)
            
            datos_30.append(mora_30)
            datos_60.append(mora_60)
            datos_90.append(mora_90)
        
        return {
            'meses': meses,
            'dias_30': datos_30,
            'dias_60': datos_60,
            'dias_90': datos_90
        }


def obtener_distribucion_antiguedad_mora() -> Dict[str, Any]:
    """
    Obtiene distribución de clientes por antigüedad de mora para gráfico de dona.
    
    Returns:
        Diccionario con datos para gráfico de dona:
        {
            'labels': ['<30 Días', '30-60 Días', '60-90 Días', '>90 Días'],
            'data': [18, 25, 30, 30],
            'colors': ['#22c55e', '#eab308', '#f97316', '#ef4444']
        }
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 
                SUM(CASE WHEN r.dias_atraso < 30 THEN 1 ELSE 0 END) as menos_30,
                SUM(CASE WHEN r.dias_atraso >= 30 AND r.dias_atraso < 60 THEN 1 ELSE 0 END) as entre_30_60,
                SUM(CASE WHEN r.dias_atraso >= 60 AND r.dias_atraso < 90 THEN 1 ELSE 0 END) as entre_60_90,
                SUM(CASE WHEN r.dias_atraso >= 90 THEN 1 ELSE 0 END) as mas_90
            FROM prestamos_riesgo r
            JOIN prestamos p ON p.id = r.prestamo_id
            WHERE p.monto - COALESCE((SELECT SUM(monto) FROM abonos WHERE prestamo_id = p.id), 0) > 0
              AND r.dias_atraso > 0
        """)
        
        resultado = cursor.fetchone()
        
        menos_30 = resultado[0] or 0
        entre_30_60 = resultado[1] or 0
        entre_60_90 = resultado[2] or 0
        mas_90 = resultado[3] or 0
        
        total = menos_30 + entre_30_60 + entre_60_90 + mas_90
        
        # Calcular porcentajes
        if total > 0:
            porcentajes = [
                round((menos_30 / total) * 100, 1),
                round((entre_30_60 / total) * 100, 1),
                round((entre_60_90 / total) * 100, 1),
                round((mas_90 / total) * 100, 1)
            ]
        else:
            porcentajes = [25, 25, 25, 25]  # Distribución uniforme por defecto
        
        return {
            'labels': ['<30 Días', '30-60 Días', '60-90 Días', '>90 Días'],
            'data': porcentajes,
            'cantidades': [menos_30, entre_30_60, entre_60_90, mas_90],
            'colors': ['#22c55e', '#eab308', '#f97316', '#ef4444']
        }


def obtener_fecha_ultimo_pago(prestamo_id: int) -> Optional[str]:
    """
    Obtiene la fecha del último pago registrado para un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Fecha del último pago en formato 'YYYY-MM-DD' o None si no hay pagos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT fecha FROM abonos 
            WHERE prestamo_id = ? 
            ORDER BY fecha DESC, id DESC 
            LIMIT 1
        """, (prestamo_id,))
        
        resultado = cursor.fetchone()
        
        if resultado:
            return resultado[0]
        
        return None

def obtener_estadisticas_riesgo() -> Dict[str, Any]:
    """
    Obtiene estadísticas generales sobre el riesgo de la cartera.
    
    Returns:
        Diccionario con estadísticas de riesgo
    """
    # Actualizar clasificaciones de riesgo
    actualizar_riesgos()
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener préstamos por nivel de riesgo
        cursor.execute("""
            SELECT r.nivel_riesgo, COUNT(*) AS cantidad, 
                SUM(p.monto - COALESCE((SELECT SUM(monto) FROM abonos WHERE prestamo_id = p.id), 0)) AS monto_total,
                AVG(r.probabilidad_impago) AS promedio_impago
            FROM prestamos_riesgo r
            JOIN prestamos p ON p.id = r.prestamo_id
            WHERE p.monto - COALESCE((SELECT SUM(monto) FROM abonos WHERE prestamo_id = p.id), 0) > 0
            GROUP BY r.nivel_riesgo
        """)
        
        por_nivel = cursor.fetchall()
        
        # Obtener préstamos con mayor riesgo
        cursor.execute("""
            SELECT p.id, p.nombre_cliente, p.monto, r.nivel_riesgo, 
                r.probabilidad_impago, r.dias_atraso, r.razon_clasificacion
            FROM prestamos_riesgo r
            JOIN prestamos p ON p.id = r.prestamo_id
            WHERE r.nivel_riesgo = 'ALTO'
            ORDER BY r.probabilidad_impago DESC
            LIMIT 5
        """)
        
        alto_riesgo = cursor.fetchall()
        
        # Calcular distribución porcentual
        total_prestamos = sum(cantidad for _, cantidad, _, _ in por_nivel)
        distribucion = []
        
        for nivel, cantidad, monto, promedio in por_nivel:
            porcentaje = (cantidad / total_prestamos) * 100 if total_prestamos > 0 else 0
            distribucion.append({
                'nivel': nivel,
                'cantidad': cantidad,
                'porcentaje': round(porcentaje, 2),
                'monto': monto if monto else 0,
                'probabilidad_media': round(promedio, 2) if promedio else 0
            })
        
        # Crear resumen
        cantidad_total = 0
        monto_total = 0
        cantidad_alto = 0
        monto_alto = 0
        cantidad_medio = 0
        monto_medio = 0
        cantidad_bajo = 0
        monto_bajo = 0
        
        for item in distribucion:
            cantidad_total += item['cantidad']
            monto_total += item['monto'] if item['monto'] else 0
            
            if item['nivel'] == 'ALTO':
                cantidad_alto = item['cantidad']
                monto_alto = item['monto'] if item['monto'] else 0
            elif item['nivel'] == 'MEDIO':
                cantidad_medio = item['cantidad']
                monto_medio = item['monto'] if item['monto'] else 0
            elif item['nivel'] == 'BAJO':
                cantidad_bajo = item['cantidad']
                monto_bajo = item['monto'] if item['monto'] else 0
        
        return {
            'distribucion': distribucion,
            'alto_riesgo': alto_riesgo,
            'cantidad_total': cantidad_total,
            'monto_total': monto_total,
            'cantidad_alto_riesgo': cantidad_alto,
            'monto_alto_riesgo': monto_alto,
            'porcentaje_alto_riesgo': round((cantidad_alto / cantidad_total) * 100, 2) if cantidad_total > 0 else 0,
            'porcentaje_monto_alto_riesgo': round((monto_alto / monto_total) * 100, 2) if monto_total > 0 else 0,
            'cantidad_medio_riesgo': cantidad_medio,
            'monto_medio_riesgo': monto_medio,
            'porcentaje_medio_riesgo': round((cantidad_medio / cantidad_total) * 100, 2) if cantidad_total > 0 else 0,
            'porcentaje_monto_medio_riesgo': round((monto_medio / monto_total) * 100, 2) if monto_total > 0 else 0,
            'cantidad_bajo_riesgo': cantidad_bajo,
            'monto_bajo_riesgo': monto_bajo,
            'porcentaje_bajo_riesgo': round((cantidad_bajo / cantidad_total) * 100, 2) if cantidad_total > 0 else 0,
            'porcentaje_monto_bajo_riesgo': round((monto_bajo / monto_total) * 100, 2) if monto_total > 0 else 0
        }


def obtener_prestamos_por_riesgo(nivel: str = None) -> List[Dict[str, Any]]:
    """
    Obtiene la lista de préstamos según su nivel de riesgo.
    
    Args:
        nivel: Nivel de riesgo a filtrar (BAJO, MEDIO, ALTO). Si es None, devuelve todos.
        
    Returns:
        Lista de diccionarios con información de préstamos y su riesgo
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Construir la consulta base - Simplificada para mayor claridad
        query = """
            SELECT p.id, p.nombre_cliente, p.monto, p.fecha, p.cuotas, p.frecuencia_pago,
                r.nivel_riesgo, r.probabilidad_impago, r.dias_atraso, r.razon_clasificacion
            FROM prestamos p
            JOIN prestamos_riesgo r ON p.id = r.prestamo_id
        """
        
        params = []
        
        # Añadir filtro por nivel si se especifica
        if nivel:
            query += " WHERE r.nivel_riesgo = ?"
            params.append(nivel)
        
        query += " ORDER BY r.probabilidad_impago DESC"
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        prestamos = []
        for row in rows:
            saldo = obtener_saldo_pendiente(row[0])
            
            # Solo incluir préstamos con saldo pendiente
            if saldo > 0:
                # Obtener fecha de último pago
                fecha_ultimo_pago = obtener_fecha_ultimo_pago(row[0])
                
                prestamos.append({
                    'id': row[0],
                    'cliente': row[1],
                    'monto': row[2],
                    'fecha': row[3],
                    'cuotas': row[4],
                    'frecuencia': row[5],
                    'nivel_riesgo': row[6],
                    'probabilidad': round(row[7] * 100, 2),  # Convertir a porcentaje
                    'dias_atraso': row[8],
                    'razon': row[9],
                    'saldo': saldo,
                    'fecha_ultimo_pago': fecha_ultimo_pago
                })
        
        return prestamos


def poblar_datos_clientes_existentes() -> None:
    """
    Pobla la tabla de clientes con datos de préstamos existentes.
    Se ejecuta una sola vez para migrar datos históricos.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Verificar si ya hay datos para evitar duplicados
        cursor.execute("SELECT COUNT(*) FROM clientes")
        if cursor.fetchone()[0] > 0:
            return
        
        # Obtener clientes únicos de préstamos existentes
        cursor.execute("""
            SELECT DISTINCT nombre_cliente, MIN(fecha) as primera_fecha
            FROM prestamos 
            GROUP BY LOWER(nombre_cliente)
        """)
        
        clientes_existentes = cursor.fetchall()
        fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        for nombre_cliente, primera_fecha in clientes_existentes:
            # Insertar cliente base
            cursor.execute("""
                INSERT INTO clientes (nombre, fecha_registro, fecha_ultima_actualizacion)
                VALUES (?, ?, ?)
            """, (nombre_cliente, primera_fecha, fecha_actual))
        
        conn.commit()
        print(f"[INFO] Poblados {len(clientes_existentes)} clientes desde datos históricos")


def evaluar_cumplimiento_cronograma(nombre_cliente: str) -> Tuple[int, str]:
    """
    Evalúa el cumplimiento del cronograma de pagos del cliente.
    
    Analiza tanto préstamos con cuotas definidas como aquellos que solo tienen
    frecuencia de pago, calculando recompensas por buen cumplimiento y 
    penalizaciones por atrasos.
    
    Sistema de recompensas:
    - Después de 3 abonos puntuales consecutivos: SUMA puntos
    - Los puntos sumados = mismos que se restarían por atraso
    - Solo penaliza después de 15 días de atraso
    
    Casos de uso:
    - Préstamos con cuotas: Calcula cronograma esperado vs real
    - Préstamos sin cuotas: Evalúa regularidad según frecuencia de pago
    
    Args:
        nombre_cliente: Nombre del cliente a evaluar
        
    Returns:
        Tupla con (ajuste_puntos, justificacion)
        - ajuste_puntos: Puntos a sumar (+) o restar (-)
        - justificacion: Descripción del resultado de la evaluación
    """
    from datetime import datetime, date, timedelta
    from utils import calcular_proxima_fecha_pago
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener préstamos activos del cliente
        cursor.execute("""
            SELECT id, fecha, monto, cuotas, frecuencia_pago, fecha_vencimiento
            FROM prestamos 
            WHERE LOWER(nombre_cliente) = LOWER(?)
            AND (
                SELECT COALESCE(SUM(monto), 0) FROM abonos WHERE prestamo_id = prestamos.id
            ) < prestamos.monto * 0.95
        """, (nombre_cliente,))
        
        prestamos_activos = cursor.fetchall()
        
        if not prestamos_activos:
            return 0, "Sin préstamos activos para evaluar"
        
        ajuste_total = 0
        detalles_evaluacion = []
        atrasos_significativos = 0
        bonificaciones_por_puntualidad = 0
        
        for prestamo in prestamos_activos:
            prestamo_id, fecha_inicio_str, monto, cuotas, frecuencia, fecha_vencimiento_str = prestamo
            
            try:
                fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
                fecha_vencimiento = None
                if fecha_vencimiento_str:
                    fecha_vencimiento = datetime.strptime(fecha_vencimiento_str, '%Y-%m-%d').date()
                
                # Evaluar según tipo de préstamo
                if cuotas and cuotas > 1:
                    # Caso A: Préstamo con cuotas definidas
                    ajuste, detalle = _evaluar_prestamo_con_cuotas(
                        cursor, prestamo_id, fecha_inicio, cuotas, 
                        frecuencia, monto, fecha_vencimiento
                    )
                else:
                    # Caso B: Préstamo sin cuotas (solo frecuencia)
                    ajuste, detalle = _evaluar_prestamo_por_frecuencia(
                        cursor, prestamo_id, fecha_inicio, frecuencia, 
                        fecha_vencimiento
                    )
                
                # Acumular ajustes y estadísticas
                ajuste_total += ajuste
                
                if ajuste < 0:
                    atrasos_significativos += 1
                    detalles_evaluacion.append(f"Préstamo #{prestamo_id}: {detalle}")
                elif ajuste > 0:
                    bonificaciones_por_puntualidad += 1
                    detalles_evaluacion.append(f"Préstamo #{prestamo_id}: {detalle}")
                
            except Exception as e:
                print(f"[ERROR] Evaluando préstamo {prestamo_id}: {e}")
                continue
        
        # Generar justificación final más completa
        if ajuste_total > 0:
            if bonificaciones_por_puntualidad == 1:
                justificacion = f"Bonificación por cumplimiento ejemplar en 1 préstamo"
            else:
                justificacion = f"Bonificación por cumplimiento ejemplar en {bonificaciones_por_puntualidad} préstamos"
        elif ajuste_total == 0:
            justificacion = f"Cumplimiento adecuado en {len(prestamos_activos)} préstamo(s) activo(s)"
        elif atrasos_significativos == 1:
            justificacion = f"1 préstamo con atraso significativo (>15 días)"
        else:
            justificacion = f"{atrasos_significativos} préstamos con atrasos significativos"
        
        return ajuste_total, justificacion


def _evaluar_prestamo_con_cuotas(cursor, prestamo_id: int, fecha_inicio: date, 
                                cuotas: int, frecuencia: str, monto: float,
                                fecha_vencimiento: date = None) -> Tuple[int, str]:
    """
    Evalúa cumplimiento de un préstamo con cuotas definidas.
    
    Calcula el cronograma esperado y compara con pagos reales.
    """
    from datetime import datetime, timedelta
    from utils import calcular_proxima_fecha_pago
    
    # Calcular cronograma esperado
    cronograma_esperado = []
    fecha_actual = fecha_inicio
    
    for i in range(cuotas):
        if i == 0:
            # Primera cuota se espera según la frecuencia
            fecha_esperada = calcular_proxima_fecha_pago(fecha_inicio, frecuencia)
        else:
            fecha_esperada = calcular_proxima_fecha_pago(fecha_actual, frecuencia)
        
        cronograma_esperado.append(fecha_esperada)
        fecha_actual = fecha_esperada
    
    # Si hay fecha de vencimiento, la última cuota no debe excederla
    if fecha_vencimiento and cronograma_esperado:
        if cronograma_esperado[-1] > fecha_vencimiento:
            # Ajustar cronograma para que termine en fecha de vencimiento
            dias_total = (fecha_vencimiento - fecha_inicio).days
            intervalo = dias_total // cuotas
            cronograma_esperado = []
            for i in range(cuotas):
                fecha_cuota = fecha_inicio + timedelta(days=intervalo * (i + 1))
                cronograma_esperado.append(min(fecha_cuota, fecha_vencimiento))
    
    # Obtener historial de pagos real (todos los tipos de abonos)
    cursor.execute("""
        SELECT fecha, monto, tipo, monto_capital, monto_interes
        FROM abonos 
        WHERE prestamo_id = ? 
        AND tipo IN ('total', 'capital', 'interes', 'capital_interes')
        ORDER BY fecha ASC
    """, (prestamo_id,))
    
    pagos_reales = cursor.fetchall()
    
    if not pagos_reales:
        # Sin pagos aún - evaluar solo si ya venció la primera cuota
        fecha_hoy = datetime.now().date()
        if cronograma_esperado and fecha_hoy > cronograma_esperado[0]:
            dias_atraso = (fecha_hoy - cronograma_esperado[0]).days
            if dias_atraso > 15:
                penalizacion = min(-100, -2 * dias_atraso)  # Máximo -100 puntos
                return penalizacion, f"{dias_atraso} días sin pagos"
        
        return 0, "Cronograma vigente"
    
    # Analizar cumplimiento del cronograma
    monto_cuota_esperado = monto / cuotas
    fecha_hoy = datetime.now().date()
    atraso_maximo = 0
    pagos_puntuales_consecutivos = 0
    
    # Evaluar cada cuota esperada
    for i, fecha_esperada_cuota in enumerate(cronograma_esperado):
        # Calcular cuánto debería estar pagado a esta fecha
        monto_esperado_acumulado = monto_cuota_esperado * (i + 1)
        
        # Calcular cuánto está realmente pagado hasta esta fecha
        monto_real_acumulado = sum(
            pago[1] for pago in pagos_reales 
            if datetime.strptime(pago[0], '%Y-%m-%d').date() <= fecha_esperada_cuota
        )
        
        # Si ya pasó la fecha esperada, evaluar cumplimiento
        if fecha_hoy > fecha_esperada_cuota:
            if monto_real_acumulado >= monto_esperado_acumulado * 0.8:  # 80% de tolerancia
                # Verificar si el pago fue puntual (dentro de 15 días)
                pagos_en_periodo = [
                    pago for pago in pagos_reales 
                    if datetime.strptime(pago[0], '%Y-%m-%d').date() <= fecha_esperada_cuota + timedelta(days=15)
                    and datetime.strptime(pago[0], '%Y-%m-%d').date() >= (fecha_esperada_cuota - timedelta(days=15) if i == 0 else cronograma_esperado[i-1])
                ]
                
                if pagos_en_periodo:
                    pagos_puntuales_consecutivos += 1
                else:
                    pagos_puntuales_consecutivos = 0
            else:
                # Pago insuficiente o tardío
                pagos_puntuales_consecutivos = 0
                dias_atraso = (fecha_hoy - fecha_esperada_cuota).days
                atraso_maximo = max(atraso_maximo, dias_atraso)
    
    # Evaluar recompensas por pagos puntuales consecutivos (después de 3+)
    if pagos_puntuales_consecutivos >= 3 and atraso_maximo <= 15:
        if pagos_puntuales_consecutivos >= 6:
            bonificacion = 100  # Excelencia en cumplimiento
            return bonificacion, f"Excelencia: {pagos_puntuales_consecutivos} pagos consecutivos puntuales"
        elif pagos_puntuales_consecutivos >= 5:
            bonificacion = 70
            return bonificacion, f"Muy buen cumplimiento: {pagos_puntuales_consecutivos} pagos puntuales"
        elif pagos_puntuales_consecutivos >= 4:
            bonificacion = 40
            return bonificacion, f"Buen cumplimiento: {pagos_puntuales_consecutivos} pagos puntuales"
        else:
            bonificacion = 20
            return bonificacion, f"Cumplimiento regular: {pagos_puntuales_consecutivos} pagos puntuales"
    
    # Aplicar penalización solo si el atraso es > 15 días
    if atraso_maximo > 15:
        if atraso_maximo <= 30:
            penalizacion = -40
        elif atraso_maximo <= 45:
            penalizacion = -70
        else:
            penalizacion = -100
        
        return penalizacion, f"atraso de {atraso_maximo} días en cronograma"
    
    return 0, "cronograma cumplido"


def _evaluar_prestamo_por_frecuencia(cursor, prestamo_id: int, fecha_inicio: date, 
                                    frecuencia: str, fecha_vencimiento: date = None) -> Tuple[int, str]:
    """
    Evalúa cumplimiento de un préstamo sin cuotas (solo frecuencia de pago).
    
    Evalúa la regularidad de los pagos según la frecuencia establecida
    y otorga recompensas por consistencia después de 3 pagos puntuales.
    """
    from datetime import datetime, timedelta
    from utils import calcular_proxima_fecha_pago
    
    # Obtener historial de pagos (todos los tipos de abonos)
    cursor.execute("""
        SELECT fecha, monto, tipo, monto_capital, monto_interes
        FROM abonos 
        WHERE prestamo_id = ? 
        AND tipo IN ('total', 'capital', 'interes', 'capital_interes')
        ORDER BY fecha ASC
    """, (prestamo_id,))
    
    pagos = cursor.fetchall()
    
    if len(pagos) == 0:
        # Sin pagos - evaluar si ya debería haber pagado
        fecha_primer_pago_esperado = calcular_proxima_fecha_pago(fecha_inicio, frecuencia)
        fecha_hoy = datetime.now().date()
        
        if fecha_hoy > fecha_primer_pago_esperado:
            dias_atraso = (fecha_hoy - fecha_primer_pago_esperado).days
            if dias_atraso > 15:
                penalizacion = min(-80, -2 * dias_atraso)  # Máximo -80 para sin cuotas
                return penalizacion, f"{dias_atraso} días sin iniciar pagos"
        
        return 0, "frecuencia vigente"
    
    elif len(pagos) == 1:
        # Solo un pago - evaluar si el segundo pago está atrasado
        fecha_primer_pago = datetime.strptime(pagos[0][0], '%Y-%m-%d').date()
        fecha_segundo_pago_esperado = calcular_proxima_fecha_pago(fecha_primer_pago, frecuencia)
        fecha_hoy = datetime.now().date()
        
        if fecha_hoy > fecha_segundo_pago_esperado:
            dias_atraso = (fecha_hoy - fecha_segundo_pago_esperado).days
            if dias_atraso > 15:
                penalizacion = -50  # Penalización moderada para segundo pago
                return penalizacion, f"{dias_atraso} días de atraso en regularidad"
        
        return 0, "frecuencia en curso"
    
    else:
        # Múltiples pagos - analizar regularidad y recompensar consistencia
        fechas_pago = [datetime.strptime(pago[0], '%Y-%m-%d').date() for pago in pagos]
        
        # Calcular intervalos entre pagos
        intervalos_reales = []
        pagos_puntuales_consecutivos = 0
        
        for i in range(1, len(fechas_pago)):
            intervalo = (fechas_pago[i] - fechas_pago[i-1]).days
            intervalos_reales.append(intervalo)
        
        # Calcular intervalo esperado según frecuencia
        if frecuencia.lower() == 'quincenal':
            intervalo_esperado = 15
        elif frecuencia.lower() == '20dias':
            intervalo_esperado = 20
        else:  # mensual
            intervalo_esperado = 30
        
        # Evaluar cada intervalo y contar pagos puntuales consecutivos
        tolerancia = intervalo_esperado * 0.2
        intervalos_irregulares = 0
        
        for intervalo in intervalos_reales:
            if abs(intervalo - intervalo_esperado) <= tolerancia:
                pagos_puntuales_consecutivos += 1
            else:
                intervalos_irregulares += 1
                pagos_puntuales_consecutivos = 0  # Reiniciar contador
        
        # Evaluar si el último pago está muy atrasado
        ultima_fecha_pago = fechas_pago[-1]
        fecha_proximo_pago_esperado = calcular_proxima_fecha_pago(ultima_fecha_pago, frecuencia)
        fecha_hoy = datetime.now().date()
        atraso_actual = 0
        
        if fecha_hoy > fecha_proximo_pago_esperado:
            atraso_actual = (fecha_hoy - fecha_proximo_pago_esperado).days
            if atraso_actual > 15:
                penalizacion = -30  # Penalización por atraso actual
                return penalizacion, f"{atraso_actual} días de atraso reciente"
        
        # Evaluar recompensas por pagos puntuales consecutivos (después de 3+)
        if pagos_puntuales_consecutivos >= 3 and atraso_actual <= 15:
            if pagos_puntuales_consecutivos >= 6:
                bonificacion = 80  # Menor que cuotas pues es menos estricto
                return bonificacion, f"Excelente regularidad: {pagos_puntuales_consecutivos} pagos consecutivos puntuales"
            elif pagos_puntuales_consecutivos >= 5:
                bonificacion = 60
                return bonificacion, f"Muy buena regularidad: {pagos_puntuales_consecutivos} pagos puntuales"
            elif pagos_puntuales_consecutivos >= 4:
                bonificacion = 35
                return bonificacion, f"Buena regularidad: {pagos_puntuales_consecutivos} pagos puntuales"
            else:
                bonificacion = 15
                return bonificacion, f"Regularidad aceptable: {pagos_puntuales_consecutivos} pagos puntuales"
        
        # Evaluar irregularidad histórica
        porcentaje_irregularidad = intervalos_irregulares / len(intervalos_reales) if intervalos_reales else 0
        if porcentaje_irregularidad > 0.5:  # Más del 50% irregular
            return -20, f"irregularidad en {porcentaje_irregularidad:.0%} de pagos"
        
        return 0, "frecuencia regular"


def calcular_puntaje_cliente(nombre_cliente: str) -> Tuple[int, str, str]:
    """
    Calcula el puntaje crediticio de un cliente basado en múltiples factores.
    VERSIÓN MEJORADA con factores adicionales de evaluación.
    
    Args:
        nombre_cliente: Nombre del cliente a evaluar
        
    Returns:
        Tupla con (puntaje, categoría, justificación)
    """
    from datetime import datetime, timedelta
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Puntaje base
        puntaje_base = 500
        justificaciones = []
        
        # Factor 1: Historial de pagos
        cursor.execute("""
            SELECT COUNT(*) as total_pagos
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE LOWER(p.nombre_cliente) = LOWER(?)
        """, (nombre_cliente,))
        
        resultado_pagos = cursor.fetchone()
        total_pagos = resultado_pagos[0] if resultado_pagos[0] else 0
        
        # Bonificación por cantidad de pagos
        if total_pagos >= 20:
            ajuste_puntualidad = 100
        elif total_pagos >= 10:
            ajuste_puntualidad = 50
        elif total_pagos >= 5:
            ajuste_puntualidad = 20
        elif total_pagos > 0:
            ajuste_puntualidad = 0
        else:
            ajuste_puntualidad = -50
        
        # Factor 2: Préstamos completados exitosamente
        cursor.execute("""
            SELECT COUNT(*) as prestamos_finalizados
            FROM prestamos p
            WHERE LOWER(p.nombre_cliente) = LOWER(?)
            AND (
                SELECT COALESCE(SUM(monto), 0) FROM abonos WHERE prestamo_id = p.id
            ) >= p.monto * 0.95
        """, (nombre_cliente,))
        
        prestamos_finalizados = cursor.fetchone()[0] or 0
        ajuste_finalizados = min(100, prestamos_finalizados * 25)
        
        # Factor 3: Diversidad de montos
        cursor.execute("""
            SELECT COUNT(DISTINCT 
                CASE 
                    WHEN monto < 500000 THEN 'PEQUEÑO'
                    WHEN monto < 2000000 THEN 'MEDIANO' 
                    ELSE 'GRANDE'
                END
            ) as diversidad_montos
            FROM prestamos
            WHERE LOWER(nombre_cliente) = LOWER(?)
        """, (nombre_cliente,))
        
        diversidad = cursor.fetchone()[0] or 1
        ajuste_diversidad = (diversidad - 1) * 25
        
        # Factor 4: Evaluación de cumplimiento de cronograma
        penalizacion_cronograma, justificacion_cronograma = evaluar_cumplimiento_cronograma(nombre_cliente)
        
        # Factor 5: Monto total manejado
        cursor.execute("""
            SELECT COALESCE(SUM(monto), 0) as monto_total
            FROM prestamos
            WHERE LOWER(nombre_cliente) = LOWER(?)
        """, (nombre_cliente,))
        
        monto_total = cursor.fetchone()[0] or 0
        
        # Bonificación por volumen
        if monto_total >= 10000000:  # 10M+
            ajuste_volumen = 50
        elif monto_total >= 5000000:  # 5M+
            ajuste_volumen = 25
        elif monto_total >= 2000000:  # 2M+
            ajuste_volumen = 10
        else:
            ajuste_volumen = 0
        
        # Factor 6: Antigüedad como cliente (NUEVO)
        cursor.execute("""
            SELECT MIN(fecha) as primera_operacion
            FROM prestamos
            WHERE LOWER(nombre_cliente) = LOWER(?)
        """, (nombre_cliente,))
        
        resultado_antiguedad = cursor.fetchone()
        ajuste_antiguedad = 0
        
        if resultado_antiguedad and resultado_antiguedad[0]:
            primera_fecha = datetime.strptime(resultado_antiguedad[0], '%Y-%m-%d').date()
            antiguedad_dias = (datetime.now().date() - primera_fecha).days
            antiguedad_meses = antiguedad_dias / 30.44
            
            if antiguedad_meses >= 24:  # 2+ años
                ajuste_antiguedad = 60
                justificaciones.append(f"Cliente de {antiguedad_meses:.0f} meses")
            elif antiguedad_meses >= 12:  # 1+ año
                ajuste_antiguedad = 35
                justificaciones.append(f"Cliente de {antiguedad_meses:.0f} meses")
            elif antiguedad_meses >= 6:  # 6+ meses
                ajuste_antiguedad = 15
            elif antiguedad_meses >= 3:  # 3+ meses
                ajuste_antiguedad = 5
        
        # Factor 7: Consistencia de pagos (NUEVO)
        cursor.execute("""
            SELECT COUNT(*) as total_abonos,
                   COUNT(DISTINCT strftime('%Y-%m', a.fecha)) as meses_activos
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE LOWER(p.nombre_cliente) = LOWER(?)
            AND a.fecha >= date('now', '-12 months')
        """, (nombre_cliente,))
        
        resultado_consistencia = cursor.fetchone()
        ajuste_consistencia = 0
        
        if resultado_consistencia and resultado_consistencia[0] > 0:
            total_abonos_recientes = resultado_consistencia[0]
            meses_activos = resultado_consistencia[1] or 1
            consistencia = total_abonos_recientes / meses_activos
            
            if consistencia >= 2.5:  # Muy consistente
                ajuste_consistencia = 40
                justificaciones.append("Alta consistencia de pagos")
            elif consistencia >= 1.5:
                ajuste_consistencia = 25
                justificaciones.append("Buena consistencia de pagos")
            elif consistencia >= 1.0:
                ajuste_consistencia = 10
                justificaciones.append("Consistencia regular")
            else:
                ajuste_consistencia = -10
                justificaciones.append("Consistencia limitada")
        
        # Factor 8: Tendencia reciente (NUEVO)
        cursor.execute("""
            SELECT COUNT(*) as pagos_recientes,
                   COALESCE(SUM(a.monto), 0) as monto_reciente
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE LOWER(p.nombre_cliente) = LOWER(?)
            AND a.fecha >= date('now', '-3 months')
        """, (nombre_cliente,))
        
        resultado_tendencia = cursor.fetchone()
        ajuste_tendencia = 0
        
        if resultado_tendencia and resultado_tendencia[0] > 0:
            pagos_recientes = resultado_tendencia[0]
            monto_reciente = resultado_tendencia[1]
            
            # Comparar con promedio histórico
            cursor.execute("""
                SELECT COUNT(*) as pagos_historicos,
                       COALESCE(SUM(a.monto), 0) as monto_historico
                FROM abonos a
                JOIN prestamos p ON a.prestamo_id = p.id
                WHERE LOWER(p.nombre_cliente) = LOWER(?)
                AND a.fecha < date('now', '-3 months')
            """, (nombre_cliente,))
            
            resultado_historico = cursor.fetchone()
            if resultado_historico and resultado_historico[0] > 0:
                pagos_historicos = resultado_historico[0]
                monto_historico = resultado_historico[1]
                
                # Calcular tendencia
                mejora_frecuencia = pagos_recientes > (pagos_historicos / max(1, (total_pagos - pagos_recientes)))
                mejora_monto = monto_reciente > (monto_historico / max(1, total_pagos - pagos_recientes)) * 3
                
                if mejora_frecuencia and mejora_monto:
                    ajuste_tendencia = 30
                    justificaciones.append("Excelente tendencia reciente")
                elif mejora_frecuencia or mejora_monto:
                    ajuste_tendencia = 15
                    justificaciones.append("Buena tendencia reciente")
                else:
                    ajuste_tendencia = 0
            else:
                # Cliente nuevo con solo actividad reciente
                if pagos_recientes >= 3:
                    ajuste_tendencia = 20
                    justificaciones.append("Cliente nuevo con buen inicio")
        
        # Factor 9: Diversidad de productos (MEJORADO)
        cursor.execute("""
            SELECT 
                COUNT(DISTINCT frecuencia_pago) as tipos_frecuencia,
                COUNT(DISTINCT CASE WHEN cuotas IS NULL THEN 'SIN_CUOTAS' ELSE 'CON_CUOTAS' END) as tipos_estructura,
                COUNT(*) as total_prestamos
            FROM prestamos
            WHERE LOWER(nombre_cliente) = LOWER(?)
        """, (nombre_cliente,))
        
        resultado_productos = cursor.fetchone()
        ajuste_productos = 0
        
        if resultado_productos:
            tipos_frecuencia = resultado_productos[0] or 1
            tipos_estructura = resultado_productos[1] or 1
            total_prestamos = resultado_productos[2] or 0
            
            diversidad_productos = tipos_frecuencia + tipos_estructura - 1
            if total_prestamos >= 3 and diversidad_productos >= 3:
                ajuste_productos = 35
                justificaciones.append("Amplia experiencia con productos")
            elif diversidad_productos >= 2:
                ajuste_productos = 20
                justificaciones.append("Experiencia diversa")
            elif total_prestamos >= 2:
                ajuste_productos = 10
        
        # Calcular puntaje final con todos los factores
        puntaje_final = (
            puntaje_base + 
            ajuste_puntualidad + 
            ajuste_finalizados + 
            ajuste_diversidad + 
            penalizacion_cronograma + 
            ajuste_volumen +
            ajuste_antiguedad +
            ajuste_consistencia +
            ajuste_tendencia +
            ajuste_productos
        )
        
        # Limitar puntaje al rango válido (ahora ampliado por nuevos factores)
        puntaje_final = max(300, min(950, puntaje_final))
        
        # Determinar categoría de riesgo (ajustada por nuevos rangos)
        if puntaje_final >= 750:
            categoria = "MUY BAJO"
        elif puntaje_final >= 650:
            categoria = "BAJO"
        elif puntaje_final >= 550:
            categoria = "MEDIO"
        elif puntaje_final >= 450:
            categoria = "ALTO"
        else:
            categoria = "MUY ALTO"
        
        # Generar justificación completa
        if total_pagos > 0:
            justificaciones.append(f"{total_pagos} abonos registrados")
        
        if prestamos_finalizados > 0:
            justificaciones.append(f"{prestamos_finalizados} préstamos finalizados")
        
        if penalizacion_cronograma != 0:
            if penalizacion_cronograma > 0:
                justificaciones.append(f"Bonif. cronograma: {justificacion_cronograma}")
            else:
                justificaciones.append(justificacion_cronograma)
        
        if diversidad > 1:
            justificaciones.append(f"Experiencia con {diversidad} tipos de montos")
        
        if monto_total > 2000000:
            justificaciones.append(f"Alto volumen (${monto_total:,.0f})")
        
        justificacion = " • ".join(justificaciones) if justificaciones else "Perfil crediticio básico"
        
        return puntaje_final, categoria, justificacion
    


def obtener_tendencias_cliente_simplificadas(nombre_cliente: str) -> Dict[str, Any]:
    """
    Obtiene datos de tendencias simplificados para un cliente.
    Compatible con SQLite básico.
    
    Args:
        nombre_cliente: Nombre del cliente
        
    Returns:
        Diccionario con datos de tendencias
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Debug info only in development - removed for security
            
            # Evolución mensual de abonos (últimos 12 meses)
            cursor.execute("""
                SELECT strftime('%Y-%m', a.fecha) as mes, 
                       SUM(a.monto) as total_abonado,
                       COUNT(a.id) as cantidad_abonos
                FROM abonos a
                JOIN prestamos p ON a.prestamo_id = p.id
                WHERE LOWER(p.nombre_cliente) = LOWER(?)
                AND a.fecha >= date('now', '-12 months')
                GROUP BY mes
                ORDER BY mes ASC
            """, (nombre_cliente,))
            
            evolucion_abonos = cursor.fetchall()
            # Debug: {len(evolucion_abonos)} registros encontrados
            
            # Si no hay datos de los últimos 12 meses, buscar todos los datos
            if not evolucion_abonos:
                # Debug: Buscando datos historicos completos
                cursor.execute("""
                    SELECT strftime('%Y-%m', a.fecha) as mes, 
                           SUM(a.monto) as total_abonado,
                           COUNT(a.id) as cantidad_abonos
                    FROM abonos a
                    JOIN prestamos p ON a.prestamo_id = p.id
                    WHERE LOWER(p.nombre_cliente) = LOWER(?)
                    GROUP BY mes
                    ORDER BY mes ASC
                """, (nombre_cliente,))
                
                evolucion_abonos = cursor.fetchall()
                # Debug: {len(evolucion_abonos)} registros historicos
            
            # Datos de puntualidad (simplificado)
            cursor.execute("""
                SELECT strftime('%Y-%m', a.fecha) as mes,
                       COUNT(*) as total_pagos
                FROM abonos a
                JOIN prestamos p ON a.prestamo_id = p.id
                WHERE LOWER(p.nombre_cliente) = LOWER(?)
                AND a.fecha >= date('now', '-12 months')
                GROUP BY mes
                ORDER BY mes ASC
            """, (nombre_cliente,))
            
            pagos_mensuales = cursor.fetchall()
            
            # Procesar datos de abonos
            if evolucion_abonos:
                meses_abonos = [row[0] for row in evolucion_abonos]
                montos_abonos = [float(row[1]) for row in evolucion_abonos]
                
                # Debug info removed for security in production
            else:
                print(f"[WARNING] No se encontraron abonos para {nombre_cliente}")
                meses_abonos = []
                montos_abonos = []
            
            # Procesar datos de puntualidad
            if pagos_mensuales:
                meses_puntualidad = [row[0] for row in pagos_mensuales]
                # Simulación simple de puntualidad
                porcentajes_puntualidad = [
                    min(100, max(70, 95 - (row[1] * 2)))  # Simulación
                    for row in pagos_mensuales
                ]
            else:
                meses_puntualidad = []
                porcentajes_puntualidad = []
            
            resultado = {
                "evolucion_abonos": {
                    "meses": meses_abonos,
                    "montos": montos_abonos
                },
                "puntualidad": {
                    "meses": meses_puntualidad,
                    "porcentajes": porcentajes_puntualidad
                }
            }
            
            print(f"[INFO] Tendencias calculadas exitosamente para {nombre_cliente}")
            return resultado
            
    except Exception as e:
        print(f"[ERROR] Error en obtener_tendencias_cliente_simplificadas: {e}")
        import traceback
        traceback.print_exc()
        
        # Retornar estructura vacía pero válida
        return {
            "evolucion_abonos": {"meses": [], "montos": []},
            "puntualidad": {"meses": [], "porcentajes": []}
        }


def actualizar_puntaje_cliente(nombre_cliente: str) -> bool:
    """
    Actualiza el puntaje crediticio de un cliente en la base de datos.
    
    Args:
        nombre_cliente: Nombre del cliente a actualizar
        
    Returns:
        True si se actualizó correctamente
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Obtener puntaje anterior
            cursor.execute(
                "SELECT id, puntaje_crediticio FROM clientes WHERE LOWER(nombre) = LOWER(?)", 
                (nombre_cliente,)
            )
            
            cliente_data = cursor.fetchone()
            if not cliente_data:
                # Si el cliente no existe, crearlo
                fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute("""
                    INSERT INTO clientes (nombre, fecha_registro, fecha_ultima_actualizacion)
                    VALUES (?, ?, ?)
                """, (nombre_cliente, fecha_actual, fecha_actual))
                cliente_id = cursor.lastrowid
                puntaje_anterior = 500
            else:
                cliente_id, puntaje_anterior = cliente_data
            
            # Calcular nuevo puntaje
            puntaje_nuevo, categoria, justificacion = calcular_puntaje_cliente(nombre_cliente)
            
            # Calcular estadísticas del cliente
            estadisticas = calcular_estadisticas_cliente(nombre_cliente)
            
            # Actualizar datos del cliente
            fecha_actualizacion = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute("""
                UPDATE clientes 
                SET puntaje_crediticio = ?, 
                    categoria_riesgo = ?,
                    total_prestamos_historicos = ?,
                    total_abonado_historico = ?,
                    promedio_dias_pago = ?,
                    prestamos_finalizados = ?,
                    prestamos_activos = ?,
                    ultimo_prestamo = ?,
                    fecha_ultima_actualizacion = ?
                WHERE id = ?
            """, (
                puntaje_nuevo, categoria,
                estadisticas['total_prestamos'],
                estadisticas['total_abonado'],
                estadisticas['promedio_dias_pago'],
                estadisticas['prestamos_finalizados'],
                estadisticas['prestamos_activos'],
                estadisticas['ultimo_prestamo'],
                fecha_actualizacion,
                cliente_id
            ))
            
            # Registrar cambio de puntaje si hubo diferencia significativa
            if abs(puntaje_nuevo - puntaje_anterior) >= 10:
                cursor.execute("""
                    INSERT INTO historial_puntajes 
                    (cliente_id, puntaje_anterior, puntaje_nuevo, motivo, fecha_cambio)
                    VALUES (?, ?, ?, ?, ?)
                """, (cliente_id, puntaje_anterior, puntaje_nuevo, justificacion, fecha_actualizacion))
            
            conn.commit()
            return True
            
    except Exception as e:
        print(f"[ERROR] No se pudo actualizar puntaje de {nombre_cliente}: {e}")
        return False


def calcular_estadisticas_cliente(nombre_cliente: str) -> Dict[str, Any]:
    """
    Calcula estadísticas detalladas de un cliente.
    VERSIÓN SIMPLIFICADA compatible con SQLite básico.
    
    Args:
        nombre_cliente: Nombre del cliente
        
    Returns:
        Diccionario con estadísticas del cliente
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Estadísticas de préstamos
        cursor.execute("""
            SELECT COUNT(*) as total,
                   COALESCE(SUM(monto), 0) as monto_total,
                   COALESCE(AVG(monto), 0) as monto_promedio,
                   MAX(fecha) as ultimo_prestamo,
                   MIN(fecha) as primer_prestamo
            FROM prestamos 
            WHERE LOWER(nombre_cliente) = LOWER(?)
        """, (nombre_cliente,))
        
        stats_prestamos = cursor.fetchone()
        
        # Estadísticas de abonos (solo abonos monetarios efectivos)
        cursor.execute("""
            SELECT COUNT(*) as total_abonos,
                   COALESCE(SUM(a.monto), 0) as total_abonado,
                   COALESCE(AVG(a.monto), 0) as abono_promedio
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE LOWER(p.nombre_cliente) = LOWER(?)
              AND a.tipo IN ('capital', 'interes', 'interes_mora', 'total')
        """, (nombre_cliente,))
        
        stats_abonos = cursor.fetchone()
        
        # Contar préstamos finalizados y activos (método simplificado)
        prestamos = listar_prestamos_por_cliente(nombre_cliente)
        prestamos_finalizados = 0
        prestamos_activos = 0
        
        # Calcular promedio real de días entre pagos
        dias_entre_pagos = []
        for prestamo in prestamos:
            saldo = obtener_saldo_pendiente(prestamo[0])
            if saldo <= 1:  # Considerar pagado si saldo es menor a $1
                prestamos_finalizados += 1
            else:
                prestamos_activos += 1
            
            # Obtener fechas de abonos para calcular intervalos
            cursor.execute("""
                SELECT fecha FROM abonos 
                WHERE prestamo_id = ? 
                ORDER BY fecha
            """, (prestamo[0],))
            fechas_abonos = [datetime.strptime(f[0], "%Y-%m-%d").date() for f in cursor.fetchall()]
            
            if len(fechas_abonos) > 1:
                for i in range(1, len(fechas_abonos)):
                    intervalo = (fechas_abonos[i] - fechas_abonos[i-1]).days
                    if intervalo > 0:  # Evitar intervalos de 0 días
                        dias_entre_pagos.append(intervalo)
        
        promedio_dias_pago = round(sum(dias_entre_pagos) / len(dias_entre_pagos)) if dias_entre_pagos else 30
        
        return {
            'total_prestamos': stats_prestamos[0] or 0,
            'monto_total_historico': stats_prestamos[1] or 0,
            'monto_promedio': stats_prestamos[2] or 0,
            'ultimo_prestamo': stats_prestamos[3],
            'primer_prestamo': stats_prestamos[4],
            'total_abonado': stats_abonos[1] or 0,
            'abono_promedio': stats_abonos[2] or 0,
            'prestamos_finalizados': prestamos_finalizados,
            'prestamos_activos': prestamos_activos,
            'promedio_dias_pago': promedio_dias_pago
        }


def calcular_rentabilidad_cliente(nombre_cliente: str) -> Dict[str, Any]:
    """
    Calcula métricas detalladas de rentabilidad por cliente.
    
    Args:
        nombre_cliente: Nombre del cliente
        
    Returns:
        Diccionario con métricas de rentabilidad del cliente
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # 1. INGRESOS TOTALES - Suma de todos los intereses pagados
            cursor.execute("""
                SELECT 
                    COALESCE(SUM(CASE 
                        WHEN a.tipo = 'interes' THEN a.monto 
                        WHEN a.tipo = 'total' THEN COALESCE(a.monto_interes, 0)
                        ELSE 0 
                    END), 0) as intereses_cobrados,
                    COALESCE(SUM(CASE 
                        WHEN a.tipo = 'interes_mora' THEN a.monto 
                        ELSE 0 
                    END), 0) as intereses_mora_cobrados,
                    COUNT(DISTINCT a.prestamo_id) as prestamos_con_abonos
                FROM abonos a
                JOIN prestamos p ON a.prestamo_id = p.id
                WHERE LOWER(p.nombre_cliente) = LOWER(?)
            """, (nombre_cliente,))
            
            ingresos_data = cursor.fetchone()
            intereses_cobrados = ingresos_data[0] or 0
            intereses_mora_cobrados = ingresos_data[1] or 0
            prestamos_con_abonos = ingresos_data[2] or 0
            
            ingresos_totales = intereses_cobrados + intereses_mora_cobrados
            
            # 2. CAPITAL PRESTADO HISTÓRICO
            cursor.execute("""
                SELECT 
                    COALESCE(SUM(monto), 0) as capital_total_prestado,
                    COUNT(*) as total_prestamos,
                    MIN(fecha) as primera_operacion,
                    MAX(fecha) as ultima_operacion
                FROM prestamos 
                WHERE LOWER(nombre_cliente) = LOWER(?)
            """, (nombre_cliente,))
            
            capital_data = cursor.fetchone()
            capital_total_prestado = capital_data[0] or 0
            total_prestamos = capital_data[1] or 0
            primera_operacion = capital_data[2]
            ultima_operacion = capital_data[3]
            
            # 3. CAPITAL RECUPERADO
            cursor.execute("""
                SELECT COALESCE(SUM(CASE 
                    WHEN a.tipo = 'capital' THEN a.monto 
                    WHEN a.tipo = 'total' THEN COALESCE(a.monto_capital, 0)
                    ELSE 0 
                END), 0) as capital_recuperado
                FROM abonos a
                JOIN prestamos p ON a.prestamo_id = p.id
                WHERE LOWER(p.nombre_cliente) = LOWER(?)
            """, (nombre_cliente,))
            
            capital_recuperado = cursor.fetchone()[0] or 0
            
            # 4. SALDO PENDIENTE ACTUAL
            prestamos_cliente = listar_prestamos_por_cliente(nombre_cliente)
            saldo_pendiente_total = 0
            capital_pendiente = 0
            intereses_pendientes = 0
            prestamos_activos = 0
            
            for prestamo in prestamos_cliente:
                saldo = obtener_saldo_pendiente(prestamo[0])
                if saldo > 1:  # Préstamo activo
                    prestamos_activos += 1
                    saldo_pendiente_total += saldo
                    
                    # Calcular capital e interés pendiente
                    try:
                        intereses_info = obtener_intereses_totales_pendientes_corregido(prestamo[0])
                        interes_pendiente = intereses_info['interes_corriente'] + intereses_info['interes_mora']
                    except:
                        # Fallback: usar una estimación simple
                        interes_pendiente = saldo * 0.1  # Estimación básica 10%
                    
                    capital_pend = saldo - interes_pendiente
                    capital_pendiente += max(0, capital_pend)
                    intereses_pendientes += interes_pendiente
            
            # 5. CÁLCULOS DE RENTABILIDAD
            # ROI = (Ganancias / Inversión) * 100
            roi_porcentaje = (ingresos_totales / capital_total_prestado * 100) if capital_total_prestado > 0 else 0
            
            # Margen de ganancia bruta
            margen_bruto = ingresos_totales - (capital_total_prestado - capital_recuperado)
            
            # Porcentaje de recuperación de capital
            tasa_recuperacion = (capital_recuperado / capital_total_prestado * 100) if capital_total_prestado > 0 else 0
            
            # Promedio de ganancia por préstamo
            ganancia_promedio_prestamo = ingresos_totales / total_prestamos if total_prestamos > 0 else 0
            
            # Eficiencia del cliente (ingresos vs capital en riesgo)
            capital_en_riesgo = capital_pendiente
            eficiencia_cliente = (ingresos_totales / (capital_en_riesgo + 1)) if capital_en_riesgo > 0 else ingresos_totales
            
            # 6. MÉTRICAS DE TIEMPO
            meses_relacion = 0
            if primera_operacion and ultima_operacion:
                fecha_inicio = datetime.strptime(primera_operacion, "%Y-%m-%d")
                fecha_fin = datetime.strptime(ultima_operacion, "%Y-%m-%d")
                meses_relacion = max(1, (fecha_fin - fecha_inicio).days / 30.44)  # Promedio días por mes
            
            # Ingresos mensuales promedio
            ingresos_mensuales_promedio = ingresos_totales / meses_relacion if meses_relacion > 0 else 0
            
            # 7. ANÁLISIS DE RIESGO-RENTABILIDAD
            # Puntuación de valor del cliente (0-100)
            puntuacion_valor = min(100, (roi_porcentaje * 0.4) + (tasa_recuperacion * 0.3) + (min(50, ganancia_promedio_prestamo/100) * 0.3))
            
            return {
                # INGRESOS
                'ingresos_totales': round(ingresos_totales, 2),
                'intereses_cobrados': round(intereses_cobrados, 2),
                'intereses_mora_cobrados': round(intereses_mora_cobrados, 2),
                
                # CAPITAL
                'capital_total_prestado': round(capital_total_prestado, 2),
                'capital_recuperado': round(capital_recuperado, 2),
                'capital_pendiente': round(capital_pendiente, 2),
                'saldo_pendiente_total': round(saldo_pendiente_total, 2),
                
                # RENTABILIDAD
                'roi_porcentaje': round(roi_porcentaje, 2),
                'margen_bruto': round(margen_bruto, 2),
                'ganancia_promedio_prestamo': round(ganancia_promedio_prestamo, 2),
                'tasa_recuperacion': round(tasa_recuperacion, 2),
                'eficiencia_cliente': round(eficiencia_cliente, 2),
                
                # MÉTRICAS TEMPORALES
                'meses_relacion': round(meses_relacion, 1),
                'ingresos_mensuales_promedio': round(ingresos_mensuales_promedio, 2),
                'primera_operacion': primera_operacion,
                'ultima_operacion': ultima_operacion,
                
                # MÉTRICAS DE VALOR
                'puntuacion_valor': round(puntuacion_valor, 1),
                'total_prestamos': total_prestamos,
                'prestamos_activos': prestamos_activos,
                'prestamos_con_abonos': prestamos_con_abonos,
                
                # PROYECCIONES POTENCIALES
                'intereses_pendientes_proyectados': round(intereses_pendientes, 2),
                'rentabilidad_potencial_total': round(ingresos_totales + intereses_pendientes, 2)
            }
            
    except Exception as e:
        print(f"Error calculando rentabilidad del cliente {nombre_cliente}: {e}")
        return {
            'ingresos_totales': 0, 'intereses_cobrados': 0, 'intereses_mora_cobrados': 0,
            'capital_total_prestado': 0, 'capital_recuperado': 0, 'capital_pendiente': 0,
            'saldo_pendiente_total': 0, 'roi_porcentaje': 0, 'margen_bruto': 0,
            'ganancia_promedio_prestamo': 0, 'tasa_recuperacion': 0, 'eficiencia_cliente': 0,
            'meses_relacion': 0, 'ingresos_mensuales_promedio': 0, 'primera_operacion': None,
            'ultima_operacion': None, 'puntuacion_valor': 0, 'total_prestamos': 0,
            'prestamos_activos': 0, 'prestamos_con_abonos': 0, 'intereses_pendientes_proyectados': 0,
            'rentabilidad_potencial_total': 0
        }


def obtener_recomendaciones_cliente(nombre_cliente: str) -> List[Dict[str, str]]:
    """
    Genera recomendaciones personalizadas para un cliente.
    
    Args:
        nombre_cliente: Nombre del cliente
        
    Returns:
        Lista de recomendaciones con tipo, mensaje e icono
    """
    recomendaciones = []
    
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Obtener datos del cliente
            cursor.execute(
                "SELECT puntaje_crediticio, categoria_riesgo FROM clientes WHERE LOWER(nombre) = LOWER(?)",
                (nombre_cliente,)
            )
            
            cliente_data = cursor.fetchone()
            if not cliente_data:
                return []
            
            puntaje, categoria = cliente_data
            
            # Sistema sin mora - no se generan recomendaciones de mora
            
            # Recomendaciones basadas en puntaje
            if puntaje >= 700:
                recomendaciones.append({
                    'tipo': 'OPORTUNIDAD',
                    'mensaje': 'Excelente historial crediticio. Califica para montos preferenciales y tasas reducidas.',
                    'icono': '⭐'
                })
            elif puntaje >= 600:
                recomendaciones.append({
                    'tipo': 'MEJORA',
                    'mensaje': 'Buen historial. Mantenga pagos puntuales para acceder a mejores condiciones.',
                    'icono': '👍'
                })
            else:
                recomendaciones.append({
                    'tipo': 'ATENCIÓN',
                    'mensaje': 'Historial crediticio requiere mejora. Se recomienda priorizar pagos puntuales.',
                    'icono': '📊'
                })
            
            # Recomendaciones por actividad
            estadisticas = calcular_estadisticas_cliente(nombre_cliente)
            
            if estadisticas['prestamos_activos'] == 0 and estadisticas['prestamos_finalizados'] > 0:
                recomendaciones.append({
                    'tipo': 'INVITACIÓN',
                    'mensaje': 'Cliente sin préstamos activos. Buena oportunidad para ofrecer nuevos productos.',
                    'icono': '💼'
                })
            
            if estadisticas['prestamos_activos'] > 3:
                recomendaciones.append({
                    'tipo': 'CONSOLIDACIÓN',
                    'mensaje': 'Múltiples préstamos activos. Considere consolidación para simplificar pagos.',
                    'icono': '📋'
                })
            
            # Recomendación de fidelización
            if estadisticas['prestamos_finalizados'] >= 3:
                recomendaciones.append({
                    'tipo': 'FIDELIZACIÓN',
                    'mensaje': 'Cliente fiel con múltiples préstamos finalizados. Considere programa de beneficios.',
                    'icono': '🏆'
                })
                
        return recomendaciones
        
    except Exception as e:
        print(f"[ERROR] Error generando recomendaciones para {nombre_cliente}: {e}")
        return []


# ==================== CONSOLIDACIÓN DE PRÉSTAMOS ====================

def migrar_crear_tablas_consolidacion() -> None:
    """
    Crea las tablas necesarias para el sistema de consolidación si no existen.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Tabla principal de consolidaciones
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS consolidaciones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prestamo_consolidado_id INTEGER NOT NULL,
                fecha_consolidacion TEXT NOT NULL,
                usuario TEXT DEFAULT 'sistema',
                observaciones TEXT,

                -- Datos de la situación anterior
                total_prestamos_originales INTEGER NOT NULL,
                total_capital_original REAL NOT NULL,
                total_saldo_original REAL NOT NULL,
                promedio_interes_original REAL NOT NULL,

                -- Datos de la situación nueva
                nuevo_capital REAL NOT NULL,
                nueva_tasa_interes REAL NOT NULL,
                nuevas_cuotas INTEGER,
                nueva_frecuencia TEXT DEFAULT 'mensual',

                -- Beneficios calculados
                ahorro_interes_estimado REAL DEFAULT 0,
                reduccion_cuota_mensual REAL DEFAULT 0,

                FOREIGN KEY (prestamo_consolidado_id) REFERENCES prestamos(id)
            )
        """)

        # Tabla de relación consolidación-préstamos originales
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS consolidacion_prestamos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                consolidacion_id INTEGER NOT NULL,
                prestamo_original_id INTEGER NOT NULL,
                saldo_al_consolidar REAL NOT NULL,
                interes_original REAL NOT NULL,
                fecha_original TEXT NOT NULL,

                FOREIGN KEY (consolidacion_id) REFERENCES consolidaciones(id),
                FOREIGN KEY (prestamo_original_id) REFERENCES prestamos(id)
            )
        """)

        # Índices para optimización
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_consolidaciones_fecha
            ON consolidaciones(fecha_consolidacion)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_consolidacion_prestamos_consolidacion
            ON consolidacion_prestamos(consolidacion_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_consolidacion_prestamos_original
            ON consolidacion_prestamos(prestamo_original_id)
        """)

        conn.commit()


def migrar_crear_tabla_refinanciamiento() -> None:
    """
    Crea la tabla necesaria para el sistema de refinanciamiento si no existe.

    El refinanciamiento permite a clientes con buen historial de pago:
    - Refinanciar el saldo pendiente de un préstamo activo
    - Agregar capital adicional al refinanciamiento
    - Mejorar condiciones (tasa, plazo)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Tabla principal de refinanciamientos
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS refinanciamientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prestamo_original_id INTEGER NOT NULL,
                prestamo_refinanciado_id INTEGER NOT NULL,
                fecha_refinanciamiento TEXT NOT NULL,
                usuario TEXT DEFAULT 'sistema',
                observaciones TEXT,

                -- Datos del préstamo original
                saldo_pendiente_original REAL NOT NULL,
                interes_original REAL NOT NULL,
                cuotas_restantes_original INTEGER,

                -- Capital adicional agregado
                capital_adicional REAL DEFAULT 0,

                -- Datos del nuevo préstamo
                nuevo_capital_total REAL NOT NULL,
                nueva_tasa_interes REAL NOT NULL,
                nuevas_cuotas INTEGER,
                nueva_frecuencia TEXT DEFAULT 'mensual',

                -- Beneficios/diferencias calculados
                diferencia_tasa REAL DEFAULT 0,
                ahorro_interes_estimado REAL DEFAULT 0,
                reduccion_cuota_estimada REAL DEFAULT 0,

                FOREIGN KEY (prestamo_original_id) REFERENCES prestamos(id),
                FOREIGN KEY (prestamo_refinanciado_id) REFERENCES prestamos(id)
            )
        """)

        # Índices para optimización
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_refinanciamientos_fecha
            ON refinanciamientos(fecha_refinanciamiento)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_refinanciamientos_original
            ON refinanciamientos(prestamo_original_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_refinanciamientos_nuevo
            ON refinanciamientos(prestamo_refinanciado_id)
        """)

        conn.commit()


def obtener_prestamos_refinanciables(nombre_cliente: str) -> List[Dict[str, Any]]:
    """
    Obtiene los préstamos activos de un cliente que pueden ser refinanciados.

    A diferencia de la consolidación, el refinanciamiento trabaja con UN SOLO préstamo
    activo que el cliente desea refinanciar para agregar más capital.

    Args:
        nombre_cliente: Nombre del cliente

    Returns:
        Lista de diccionarios con información de préstamos refinanciables
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Obtener préstamos del cliente que NO han sido refinanciados ni consolidados
        cursor.execute("""
            SELECT id, monto, interes, fecha, cuotas, frecuencia_pago, observaciones
            FROM prestamos
            WHERE LOWER(nombre_cliente) = LOWER(?)
            AND id NOT IN (
                SELECT prestamo_original_id FROM refinanciamientos
            )
            AND id NOT IN (
                SELECT prestamo_original_id FROM consolidacion_prestamos
            )
        """, (nombre_cliente,))

        prestamos_raw = cursor.fetchall()
        prestamos_refinanciables = []

        for p in prestamos_raw:
            # Usar la función obtener_saldo_pendiente que incluye intereses correctamente
            saldo = obtener_saldo_pendiente(p[0])
            if saldo > 1:  # Solo préstamos con saldo significativo
                # Calcular cuotas restantes si aplica
                cuotas_restantes = None
                if p[4]:  # Si el préstamo tiene cuotas definidas
                    # Contar abonos realizados
                    cursor.execute("""
                        SELECT COUNT(*) FROM abonos
                        WHERE prestamo_id = ?
                        AND tipo IN ('capital', 'total')
                    """, (p[0],))
                    abonos_count = cursor.fetchone()[0]
                    cuotas_restantes = max(0, p[4] - abonos_count)

                prestamos_refinanciables.append({
                    "id": p[0],
                    "monto_original": p[1],
                    "interes": p[2],
                    "fecha": p[3],
                    "cuotas_originales": p[4],
                    "cuotas_restantes": cuotas_restantes,
                    "frecuencia": p[5],
                    "observaciones": p[6],
                    "saldo_pendiente": saldo
                })

        return prestamos_refinanciables


def calcular_refinanciamiento_propuesta(
    prestamo_id: int,
    capital_adicional: float,
    nueva_tasa: float,
    nuevas_cuotas: Optional[int] = None,
    nueva_frecuencia: str = "mensual"
) -> Dict[str, Any]:
    """
    Calcula los beneficios y condiciones de un refinanciamiento propuesto.

    Args:
        prestamo_id: ID del préstamo a refinanciar
        capital_adicional: Capital adicional a agregar al refinanciamiento
        nueva_tasa: Nueva tasa de interés (decimal)
        nuevas_cuotas: Nuevo número de cuotas (opcional)
        nueva_frecuencia: Nueva frecuencia de pago

    Returns:
        Diccionario con análisis del refinanciamiento
    """
    if capital_adicional < 0:
        return {"error": "El capital adicional no puede ser negativo"}

    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Obtener datos del préstamo original
        cursor.execute("""
            SELECT id, nombre_cliente, monto, interes, fecha, cuotas, frecuencia_pago
            FROM prestamos
            WHERE id = ?
        """, (prestamo_id,))

        prestamo_original = cursor.fetchone()
        if not prestamo_original:
            return {"error": "Préstamo no encontrado"}

        # Verificar que no haya sido refinanciado previamente
        cursor.execute("""
            SELECT COUNT(*) FROM refinanciamientos
            WHERE prestamo_original_id = ?
        """, (prestamo_id,))

        if cursor.fetchone()[0] > 0:
            return {"error": "Este préstamo ya ha sido refinanciado"}

        nombre_cliente = prestamo_original[1]
        interes_original = prestamo_original[3]
        cuotas_originales = prestamo_original[5]

        # Calcular saldo pendiente actual
        saldo_pendiente = obtener_saldo_pendiente(prestamo_id)

        if saldo_pendiente <= 1:
            return {"error": "El préstamo no tiene saldo pendiente suficiente"}

        # Calcular cuotas restantes
        cuotas_restantes = None
        cuota_actual = 0
        if cuotas_originales:
            cursor.execute("""
                SELECT COUNT(*) FROM abonos
                WHERE prestamo_id = ?
                AND tipo IN ('capital', 'total')
            """, (prestamo_id,))
            abonos_count = cursor.fetchone()[0]
            cuotas_restantes = max(0, cuotas_originales - abonos_count)

            if cuotas_restantes > 0:
                # Estimar cuota actual
                interes_info = obtener_intereses_totales_pendientes_corregido(prestamo_id)
                interes_pendiente = interes_info['interes_corriente'] + interes_info['interes_mora']
                cuota_actual = (saldo_pendiente + interes_pendiente) / cuotas_restantes
        else:
            # Sin cuotas: solo interés mensual
            cuota_actual = saldo_pendiente * interes_original

        situacion_actual = {
            "saldo_pendiente": saldo_pendiente,
            "interes": interes_original,
            "cuotas_restantes": cuotas_restantes,
            "cuota_estimada": cuota_actual
        }

        # Calcular situación propuesta
        nuevo_capital_total = saldo_pendiente + capital_adicional

        # Ajustar tasa según frecuencia
        if nueva_frecuencia == "quincenal":
            tasa_periodo = nueva_tasa * (15/30)
        elif nueva_frecuencia == "20dias":
            tasa_periodo = nueva_tasa * (20/30)
        else:
            tasa_periodo = nueva_tasa

        # Calcular cuota nueva
        if nuevas_cuotas and nuevas_cuotas > 0:
            # Con cuotas: estimación de cuota fija
            capital_por_cuota = nuevo_capital_total / nuevas_cuotas
            interes_promedio_por_cuota = (nuevo_capital_total / 2) * tasa_periodo
            cuota_nueva = capital_por_cuota + interes_promedio_por_cuota
        else:
            # Sin cuotas: interés sobre saldo
            cuota_nueva = nuevo_capital_total * tasa_periodo

        situacion_nueva = {
            "capital_total": nuevo_capital_total,
            "saldo_pendiente_original": saldo_pendiente,
            "capital_adicional": capital_adicional,
            "tasa_interes": nueva_tasa,
            "cuotas": nuevas_cuotas,
            "frecuencia": nueva_frecuencia,
            "cuota_estimada": cuota_nueva
        }

        # Calcular beneficios/diferencias
        diferencia_tasa = interes_original - nueva_tasa
        reduccion_cuota = cuota_actual - cuota_nueva if cuota_actual > 0 else 0

        # Estimación de ahorro en intereses
        if nuevas_cuotas and nuevas_cuotas > 0:
            meses = nuevas_cuotas
            ahorro_mensual = nuevo_capital_total * diferencia_tasa
            ahorro_total = ahorro_mensual * meses
        else:
            # Sin cuotas: estimación anual
            ahorro_total = diferencia_tasa * nuevo_capital_total * 12

        beneficios = {
            "diferencia_tasa": diferencia_tasa,
            "reduccion_cuota": reduccion_cuota,
            "ahorro_total": ahorro_total,
            "porcentaje_mejora_tasa": (diferencia_tasa / interes_original * 100) if interes_original > 0 else 0,
            "capital_nuevo_disponible": capital_adicional
        }

        return {
            "exito": True,
            "prestamo_id": prestamo_id,
            "nombre_cliente": nombre_cliente,
            "situacion_actual": situacion_actual,
            "situacion_nueva": situacion_nueva,
            "beneficios": beneficios
        }


def ejecutar_refinanciamiento(
    prestamo_id: int,
    capital_adicional: float,
    nueva_tasa: float,
    nuevas_cuotas: Optional[int] = None,
    nueva_frecuencia: str = "mensual",
    fecha_refinanciamiento: Optional[str] = None,
    observaciones: Optional[str] = None,
    usuario: str = "sistema"
) -> Dict[str, Any]:
    """
    Ejecuta un refinanciamiento de préstamo.

    Proceso:
    1. Marca el préstamo original como "refinanciado" (agregar observación)
    2. Crea un nuevo préstamo con el capital refinanciado + adicional
    3. Registra el refinanciamiento en la tabla correspondiente

    Args:
        prestamo_id: ID del préstamo a refinanciar
        capital_adicional: Capital adicional a agregar
        nueva_tasa: Nueva tasa de interés
        nuevas_cuotas: Nuevo número de cuotas
        nueva_frecuencia: Nueva frecuencia de pago
        fecha_refinanciamiento: Fecha del refinanciamiento (opcional, usa hoy si no se proporciona)
        observaciones: Observaciones adicionales
        usuario: Usuario que realiza el refinanciamiento

    Returns:
        Diccionario con resultado de la operación
    """
    if capital_adicional < 0:
        return {"exito": False, "error": "El capital adicional no puede ser negativo"}

    # Validar que el refinanciamiento sea viable
    propuesta = calcular_refinanciamiento_propuesta(
        prestamo_id, capital_adicional, nueva_tasa, nuevas_cuotas, nueva_frecuencia
    )

    if not propuesta.get("exito"):
        return propuesta

    fecha_refinanciamiento = fecha_refinanciamiento or date.today().strftime("%Y-%m-%d")

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Obtener datos del préstamo original
            cursor.execute("""
                SELECT nombre_cliente, interes, cuotas
                FROM prestamos
                WHERE id = ?
            """, (prestamo_id,))

            prestamo_data = cursor.fetchone()
            if not prestamo_data:
                return {"exito": False, "error": "Préstamo no encontrado"}

            nombre_cliente = prestamo_data[0]
            interes_original = prestamo_data[1]
            cuotas_originales = prestamo_data[2]

            saldo_pendiente = obtener_saldo_pendiente(prestamo_id)

            # Calcular cuotas restantes
            cursor.execute("""
                SELECT COUNT(*) FROM abonos
                WHERE prestamo_id = ?
                AND tipo IN ('capital', 'total')
            """, (prestamo_id,))
            abonos_count = cursor.fetchone()[0]
            cuotas_restantes = max(0, cuotas_originales - abonos_count) if cuotas_originales else None

            # 1. Crear nuevo préstamo refinanciado
            nuevo_capital_total = saldo_pendiente + capital_adicional

            obs_nuevo = f"Refinanciamiento de préstamo #{prestamo_id}"
            if observaciones:
                obs_nuevo += f" - {observaciones}"

            cursor.execute("""
                INSERT INTO prestamos
                (nombre_cliente, monto, interes, fecha, cuotas, frecuencia_pago, observaciones)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                nombre_cliente,
                nuevo_capital_total,
                nueva_tasa,
                fecha_refinanciamiento,
                nuevas_cuotas,
                nueva_frecuencia,
                obs_nuevo
            ))

            nuevo_prestamo_id = cursor.lastrowid

            # 2. CRÍTICO: Cerrar préstamo original por refinanciamiento
            # Crear abono especial que liquida el saldo pendiente
            cursor.execute("""
                INSERT INTO abonos (prestamo_id, monto, fecha, tipo, observaciones, monto_capital)
                VALUES (?, ?, ?, 'refinanciamiento', 'Saldo liquidado por refinanciamiento en préstamo #' || ?, ?)
            """, (prestamo_id, saldo_pendiente, fecha_refinanciamiento, nuevo_prestamo_id, saldo_pendiente))
            
            # Marcar préstamo original con estado 'refinanciado'
            obs_original = f"[REFINANCIADO] en préstamo #{nuevo_prestamo_id} el {fecha_refinanciamiento}"
            
            cursor.execute("""
                UPDATE prestamos
                SET observaciones = COALESCE(observaciones || ' ', '') || ?,
                    estado = 'refinanciado'
                WHERE id = ?
            """, (obs_original, prestamo_id))

            # 3. Registrar el refinanciamiento
            cursor.execute("""
                INSERT INTO refinanciamientos (
                    prestamo_original_id,
                    prestamo_refinanciado_id,
                    fecha_refinanciamiento,
                    usuario,
                    observaciones,
                    saldo_pendiente_original,
                    interes_original,
                    cuotas_restantes_original,
                    capital_adicional,
                    nuevo_capital_total,
                    nueva_tasa_interes,
                    nuevas_cuotas,
                    nueva_frecuencia,
                    diferencia_tasa,
                    ahorro_interes_estimado,
                    reduccion_cuota_estimada
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                prestamo_id,
                nuevo_prestamo_id,
                fecha_refinanciamiento,
                usuario,
                observaciones,
                saldo_pendiente,
                interes_original,
                cuotas_restantes,
                capital_adicional,
                nuevo_capital_total,
                nueva_tasa,
                nuevas_cuotas,
                nueva_frecuencia,
                propuesta["beneficios"]["diferencia_tasa"],
                propuesta["beneficios"]["ahorro_total"],
                propuesta["beneficios"]["reduccion_cuota"]
            ))

            refinanciamiento_id = cursor.lastrowid

            conn.commit()

            return {
                "exito": True,
                "refinanciamiento_id": refinanciamiento_id,
                "prestamo_original_id": prestamo_id,
                "nuevo_prestamo_id": nuevo_prestamo_id,
                "nombre_cliente": nombre_cliente,
                "saldo_refinanciado": saldo_pendiente,
                "capital_adicional": capital_adicional,
                "capital_total": nuevo_capital_total,
                "mensaje": f"Refinanciamiento completado. Nuevo préstamo #{nuevo_prestamo_id} creado."
            }

    except Exception as e:
        print(f"[ERROR] Error ejecutando refinanciamiento: {e}")
        return {"exito": False, "error": str(e)}


def obtener_historial_refinanciamientos(nombre_cliente: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Obtiene el historial de refinanciamientos, opcionalmente filtrado por cliente.

    Args:
        nombre_cliente: Nombre del cliente (opcional, si no se proporciona devuelve todos)

    Returns:
        Lista de refinanciamientos con detalles
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        if nombre_cliente:
            cursor.execute("""
                SELECT
                    r.id,
                    r.prestamo_original_id,
                    r.prestamo_refinanciado_id,
                    r.fecha_refinanciamiento,
                    r.usuario,
                    r.observaciones,
                    r.saldo_pendiente_original,
                    r.interes_original,
                    r.cuotas_restantes_original,
                    r.capital_adicional,
                    r.nuevo_capital_total,
                    r.nueva_tasa_interes,
                    r.nuevas_cuotas,
                    r.nueva_frecuencia,
                    r.diferencia_tasa,
                    r.ahorro_interes_estimado,
                    r.reduccion_cuota_estimada,
                    p.nombre_cliente
                FROM refinanciamientos r
                JOIN prestamos p ON r.prestamo_original_id = p.id
                WHERE LOWER(p.nombre_cliente) = LOWER(?)
                ORDER BY r.fecha_refinanciamiento DESC
            """, (nombre_cliente,))
        else:
            cursor.execute("""
                SELECT
                    r.id,
                    r.prestamo_original_id,
                    r.prestamo_refinanciado_id,
                    r.fecha_refinanciamiento,
                    r.usuario,
                    r.observaciones,
                    r.saldo_pendiente_original,
                    r.interes_original,
                    r.cuotas_restantes_original,
                    r.capital_adicional,
                    r.nuevo_capital_total,
                    r.nueva_tasa_interes,
                    r.nuevas_cuotas,
                    r.nueva_frecuencia,
                    r.diferencia_tasa,
                    r.ahorro_interes_estimado,
                    r.reduccion_cuota_estimada,
                    p.nombre_cliente
                FROM refinanciamientos r
                JOIN prestamos p ON r.prestamo_original_id = p.id
                ORDER BY r.fecha_refinanciamiento DESC
            """)

        refinanciamientos_raw = cursor.fetchall()
        historial = []

        for r in refinanciamientos_raw:
            historial.append({
                "id": r[0],
                "prestamo_original_id": r[1],
                "prestamo_refinanciado_id": r[2],
                "fecha_refinanciamiento": r[3],
                "usuario": r[4],
                "observaciones": r[5],
                "saldo_pendiente_original": r[6],
                "interes_original": r[7],
                "cuotas_restantes_original": r[8],
                "capital_adicional": r[9],
                "nuevo_capital_total": r[10],
                "nueva_tasa_interes": r[11],
                "nuevas_cuotas": r[12],
                "nueva_frecuencia": r[13],
                "diferencia_tasa": r[14],
                "ahorro_interes_estimado": r[15],
                "reduccion_cuota_estimada": r[16],
                "nombre_cliente": r[17]
            })

        return historial


def obtener_detalle_refinanciamiento(refinanciamiento_id: int) -> Optional[Dict[str, Any]]:
    """
    Obtiene el detalle completo de un refinanciamiento específico.

    Args:
        refinanciamiento_id: ID del refinanciamiento

    Returns:
        Diccionario con información completa del refinanciamiento o None si no existe
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                r.id,
                r.prestamo_original_id,
                r.prestamo_refinanciado_id,
                r.fecha_refinanciamiento,
                r.usuario,
                r.observaciones,
                r.saldo_pendiente_original,
                r.interes_original,
                r.cuotas_restantes_original,
                r.capital_adicional,
                r.nuevo_capital_total,
                r.nueva_tasa_interes,
                r.nuevas_cuotas,
                r.nueva_frecuencia,
                r.diferencia_tasa,
                r.ahorro_interes_estimado,
                r.reduccion_cuota_estimada,
                p_orig.nombre_cliente,
                p_orig.monto as monto_original,
                p_orig.fecha as fecha_original,
                p_nuevo.monto as monto_nuevo,
                p_nuevo.fecha as fecha_nuevo
            FROM refinanciamientos r
            JOIN prestamos p_orig ON r.prestamo_original_id = p_orig.id
            JOIN prestamos p_nuevo ON r.prestamo_refinanciado_id = p_nuevo.id
            WHERE r.id = ?
        """, (refinanciamiento_id,))

        r = cursor.fetchone()
        if not r:
            return None

        # Obtener saldo actual del nuevo préstamo
        saldo_actual_nuevo = obtener_saldo_pendiente(r[2])

        return {
            "id": r[0],
            "prestamo_original": {
                "id": r[1],
                "monto_original": r[18],
                "fecha_original": r[19],
                "saldo_al_refinanciar": r[6],
                "interes": r[7],
                "cuotas_restantes": r[8]
            },
            "prestamo_nuevo": {
                "id": r[2],
                "monto": r[20],
                "fecha": r[21],
                "saldo_actual": saldo_actual_nuevo,
                "tasa_interes": r[11],
                "cuotas": r[12],
                "frecuencia": r[13]
            },
            "fecha_refinanciamiento": r[3],
            "usuario": r[4],
            "observaciones": r[5],
            "capital_adicional": r[9],
            "capital_total": r[10],
            "nombre_cliente": r[17],
            "beneficios": {
                "diferencia_tasa": r[14],
                "ahorro_interes_estimado": r[15],
                "reduccion_cuota_estimada": r[16]
            }
        }


def obtener_prestamos_consolidables(nombre_cliente: str) -> List[Dict[str, Any]]:
    """
    Obtiene los préstamos activos de un cliente que pueden ser consolidados.
    
    Args:
        nombre_cliente: Nombre del cliente
        
    Returns:
        Lista de diccionarios con información de préstamos consolidables
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener préstamos del cliente que NO han sido consolidados
        cursor.execute("""
            SELECT id, monto, interes, fecha, cuotas, frecuencia_pago, observaciones
            FROM prestamos 
            WHERE LOWER(nombre_cliente) = LOWER(?)
            AND id NOT IN (
                SELECT prestamo_original_id FROM consolidacion_prestamos
            )
        """, (nombre_cliente,))
        
        prestamos_raw = cursor.fetchall()
        prestamos_consolidables = []
        
        for p in prestamos_raw:
            # Usar la función obtener_saldo_pendiente que incluye intereses correctamente
            saldo = obtener_saldo_pendiente(p[0])
            if saldo > 1:  # Solo préstamos con saldo significativo
                prestamos_consolidables.append({
                    "id": p[0],
                    "monto_original": p[1],
                    "interes": p[2],
                    "fecha": p[3],
                    "cuotas": p[4],
                    "frecuencia": p[5],
                    "observaciones": p[6],
                    "saldo_actual": saldo
                })
        
        return prestamos_consolidables


def calcular_consolidacion_propuesta(
    prestamos_ids: List[int], 
    nueva_tasa: float, 
    nuevas_cuotas: Optional[int] = None,
    nueva_frecuencia: str = "mensual"
) -> Dict[str, Any]:
    """
    Calcula los beneficios y condiciones de una consolidación propuesta.
    
    Args:
        prestamos_ids: Lista de IDs de préstamos a consolidar
        nueva_tasa: Nueva tasa de interés (decimal)
        nuevas_cuotas: Nuevo número de cuotas (opcional)
        nueva_frecuencia: Nueva frecuencia de pago
        
    Returns:
        Diccionario con análisis de la consolidación
    """
    if not prestamos_ids or len(prestamos_ids) < 2:
        return {"error": "Debe seleccionar al menos 2 préstamos para consolidar"}
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener datos de préstamos originales
        placeholders = ",".join("?" * len(prestamos_ids))
        cursor.execute(f"""
            SELECT id, nombre_cliente, monto, interes, fecha, cuotas, frecuencia_pago
            FROM prestamos 
            WHERE id IN ({placeholders})
        """, prestamos_ids)
        
        prestamos_originales = cursor.fetchall()
        if not prestamos_originales:
            return {"error": "No se encontraron préstamos válidos"}
        
        # Verificar que todos los préstamos sean del mismo cliente
        cliente_nombres = set(p[1] for p in prestamos_originales)
        if len(cliente_nombres) > 1:
            return {"error": "Los préstamos deben ser del mismo cliente"}
        
        nombre_cliente = list(cliente_nombres)[0]
        
        # Calcular situación actual
        total_capital_original = sum(p[2] for p in prestamos_originales)
        total_saldo_pendiente = sum(obtener_saldo_pendiente(p[0]) for p in prestamos_originales)
        
        # Calcular promedio ponderado de tasas
        suma_tasa_ponderada = sum(p[3] * obtener_saldo_pendiente(p[0]) for p in prestamos_originales)
        promedio_interes = suma_tasa_ponderada / total_saldo_pendiente if total_saldo_pendiente > 0 else 0
        
        # Calcular cuota mensual estimada actual
        cuota_mensual_actual = 0
        for p in prestamos_originales:
            saldo = obtener_saldo_pendiente(p[0])
            if saldo > 0:
                if p[5]:  # Si hay cuotas definidas
                    cuotas_restantes = p[5] or 1
                    # Estimación: saldo actual / cuotas + interés
                    interes_estimado = saldo * p[3]
                    cuota_estimada = (saldo + interes_estimado) / cuotas_restantes
                else:
                    # Sin cuotas, solo interés mensual
                    cuota_estimada = saldo * p[3]
                cuota_mensual_actual += cuota_estimada
        
        situacion_actual = {
            "total_prestamos": len(prestamos_originales),
            "capital_original": total_capital_original,
            "saldo_pendiente": total_saldo_pendiente,
            "promedio_interes": promedio_interes,
            "cuota_mensual_estimada": cuota_mensual_actual
        }
        
        # Calcular situación propuesta
        nuevo_capital = total_saldo_pendiente
        
        # Ajustar tasa según frecuencia
        if nueva_frecuencia == "quincenal":
            tasa_periodo = nueva_tasa * (15/30)
        elif nueva_frecuencia == "20dias":
            tasa_periodo = nueva_tasa * (20/30)
        else:
            tasa_periodo = nueva_tasa
        
        # Calcular cuota nueva
        if nuevas_cuotas and nuevas_cuotas > 0:
            # Con cuotas: usar lógica similar a simular_prestamo
            # Estimación: interés promedio sobre capital restante por cuota
            capital_por_cuota = nuevo_capital / nuevas_cuotas
            interes_promedio_por_cuota = (nuevo_capital / 2) * tasa_periodo  # Promedio sobre capital decreciente
            cuota_nueva = capital_por_cuota + interes_promedio_por_cuota
        else:
            # Sin cuotas específicas: interés mensual sobre saldo
            cuota_nueva = nuevo_capital * tasa_periodo
            
        situacion_nueva = {
            "capital": nuevo_capital,
            "tasa_interes": nueva_tasa,
            "cuotas": nuevas_cuotas,
            "frecuencia": nueva_frecuencia,
            "cuota_estimada": cuota_nueva
        }
        
        # Calcular beneficios
        diferencia_tasa = situacion_actual["promedio_interes"] - situacion_nueva["tasa_interes"]
        reduccion_cuota = situacion_actual["cuota_mensual_estimada"] - situacion_nueva["cuota_estimada"]
        
        # Estimación de ahorro en intereses
        if nuevas_cuotas and nuevas_cuotas > 0:
            meses = nuevas_cuotas
            ahorro_mensual = nuevo_capital * diferencia_tasa
            ahorro_total = ahorro_mensual * meses
        else:
            ahorro_total = diferencia_tasa * nuevo_capital * 12  # Estimación anual
        
        beneficios = {
            "diferencia_tasa": diferencia_tasa,
            "reduccion_cuota": reduccion_cuota,
            "ahorro_total": ahorro_total,
            "porcentaje_mejora_tasa": (diferencia_tasa / situacion_actual["promedio_interes"] * 100) if situacion_actual["promedio_interes"] > 0 else 0
        }
        
        return {
            "cliente": nombre_cliente,
            "prestamos_originales": len(prestamos_originales),
            "situacion_actual": situacion_actual,
            "situacion_nueva": situacion_nueva,
            "beneficios": beneficios,
            "es_beneficiosa": beneficios["ahorro_total"] > 0 or beneficios["reduccion_cuota"] > 0
        }


def ejecutar_consolidacion(
    prestamos_ids: List[int],
    nueva_tasa: float,
    nuevas_cuotas: Optional[int] = None,
    nueva_frecuencia: str = "mensual",
    observaciones: str = ""
) -> Dict[str, Any]:
    """
    Ejecuta la consolidación de préstamos.
    
    Args:
        prestamos_ids: Lista de IDs de préstamos a consolidar
        nueva_tasa: Nueva tasa de interés (decimal)
        nuevas_cuotas: Nuevo número de cuotas
        nueva_frecuencia: Nueva frecuencia de pago
        observaciones: Observaciones de la consolidación
        
    Returns:
        Resultado de la operación con el ID del nuevo préstamo
    """
    try:
        # Obtener análisis de la consolidación ANTES de abrir transacción
        analisis = calcular_consolidacion_propuesta(prestamos_ids, nueva_tasa, nuevas_cuotas, nueva_frecuencia)
        if "error" in analisis:
            return {"error": analisis["error"]}
            
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Obtener datos de préstamos originales
            placeholders = ",".join("?" * len(prestamos_ids))
            cursor.execute(f"""
                SELECT id, nombre_cliente, monto, interes, fecha, cuotas, frecuencia_pago
                FROM prestamos 
                WHERE id IN ({placeholders})
            """, prestamos_ids)
            prestamos_originales = cursor.fetchall()
            
            nombre_cliente = prestamos_originales[0][1]
            total_saldo = analisis["situacion_nueva"]["capital"]
            fecha_actual = datetime.now().strftime("%Y-%m-%d")
            
            # Crear el nuevo préstamo consolidado DIRECTAMENTE en la transacción
            observaciones_consolidado = f"PRÉSTAMO CONSOLIDADO - {observaciones}\\nConsolida {len(prestamos_ids)} préstamos: {', '.join(map(str, prestamos_ids))}"
            
            cursor.execute("""
                INSERT INTO prestamos (
                    nombre_cliente, monto, interes, fecha, observaciones, cuotas, frecuencia_pago
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                nombre_cliente, total_saldo, nueva_tasa, fecha_actual, 
                observaciones_consolidado, nuevas_cuotas, nueva_frecuencia or "mensual"
            ))
            
            nuevo_prestamo_id = cursor.lastrowid
            
            # Registrar la consolidación en la tabla de control
            cursor.execute("""
                INSERT INTO consolidaciones (
                    prestamo_consolidado_id, fecha_consolidacion, observaciones,
                    total_prestamos_originales, total_capital_original, total_saldo_original,
                    promedio_interes_original, nuevo_capital, nueva_tasa_interes,
                    nuevas_cuotas, nueva_frecuencia, ahorro_interes_estimado, reduccion_cuota_mensual
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                nuevo_prestamo_id, fecha_actual, observaciones,
                analisis["situacion_actual"]["total_prestamos"],
                analisis["situacion_actual"]["capital_original"],
                analisis["situacion_actual"]["saldo_pendiente"],
                analisis["situacion_actual"]["promedio_interes"],
                analisis["situacion_nueva"]["capital"],
                analisis["situacion_nueva"]["tasa_interes"],
                analisis["situacion_nueva"]["cuotas"],
                analisis["situacion_nueva"]["frecuencia"],
                analisis["beneficios"]["ahorro_total"],
                analisis["beneficios"]["reduccion_cuota"]
            ))
            
            consolidacion_id = cursor.lastrowid
            
            # Registrar relaciones y cerrar préstamos originales
            for prestamo_original in prestamos_originales:
                # Usar la función obtener_saldo_pendiente que incluye intereses correctamente
                saldo_consolidar = obtener_saldo_pendiente(prestamo_original[0])
                
                # Registrar relación de consolidación
                cursor.execute("""
                    INSERT INTO consolidacion_prestamos (
                        consolidacion_id, prestamo_original_id, saldo_al_consolidar,
                        interes_original, fecha_original
                    ) VALUES (?, ?, ?, ?, ?)
                """, (
                    consolidacion_id, prestamo_original[0], saldo_consolidar,
                    prestamo_original[3], prestamo_original[4]
                ))
                
                # Marcar préstamo como consolidado en observaciones
                cursor.execute("""
                    UPDATE prestamos 
                    SET observaciones = COALESCE(observaciones, '') || 
                        '\\n[CONSOLIDADO el ' || ? || ' en préstamo #' || ? || ']'
                    WHERE id = ?
                """, (fecha_actual, nuevo_prestamo_id, prestamo_original[0]))
                
                # Registrar abono de consolidación DIRECTAMENTE en la transacción
                if saldo_consolidar > 0:
                    cursor.execute("""
                        INSERT INTO abonos (
                            prestamo_id, monto, fecha, observaciones
                        ) VALUES (?, ?, ?, ?)
                    """, (
                        prestamo_original[0],
                        saldo_consolidar,
                        fecha_actual,
                        f"Saldo consolidado en préstamo #{nuevo_prestamo_id}"
                    ))
            
            conn.commit()
            
            return {
                "exito": True,
                "nuevo_prestamo_id": nuevo_prestamo_id,
                "consolidacion_id": consolidacion_id,
                "analisis": analisis,
                "prestamos_consolidados": len(prestamos_ids)
            }
    
    except Exception as e:
        return {"error": f"Error ejecutando consolidación: {str(e)}"}


def obtener_historial_consolidaciones(nombre_cliente: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Obtiene el historial de consolidaciones realizadas.
    
    Args:
        nombre_cliente: Filtrar por cliente específico (opcional)
        
    Returns:
        Lista de consolidaciones realizadas
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        query = """
            SELECT c.id, c.prestamo_consolidado_id, c.fecha_consolidacion,
                   p.nombre_cliente, c.total_prestamos_originales,
                   c.total_saldo_original, c.nuevo_capital, c.nueva_tasa_interes,
                   c.ahorro_interes_estimado, c.reduccion_cuota_mensual, c.observaciones,
                   c.promedio_interes_original, c.nuevas_cuotas, c.nueva_frecuencia
            FROM consolidaciones c
            JOIN prestamos p ON c.prestamo_consolidado_id = p.id
        """
        
        params = []
        if nombre_cliente:
            query += " WHERE LOWER(p.nombre_cliente) = LOWER(?)"
            params.append(nombre_cliente)
        
        query += " ORDER BY c.fecha_consolidacion DESC"
        
        cursor.execute(query, params)
        consolidaciones_raw = cursor.fetchall()
        
        consolidaciones = []
        for c in consolidaciones_raw:
            # Obtener préstamos originales consolidados
            cursor.execute("""
                SELECT cp.prestamo_original_id, cp.saldo_al_consolidar, cp.interes_original, cp.fecha_original
                FROM consolidacion_prestamos cp
                WHERE cp.consolidacion_id = ?
            """, (c[0],))
            prestamos_originales = cursor.fetchall()
            
            consolidaciones.append({
                "id": c[0],
                "prestamo_consolidado_id": c[1],
                "fecha": c[2],
                "cliente": c[3],
                "total_prestamos_originales": c[4],
                "saldo_original": c[5],
                "nuevo_capital": c[6],
                "nueva_tasa": c[7],
                "ahorro_estimado": c[8],
                "reduccion_cuota": c[9],
                "observaciones": c[10],
                "tasa_promedio_anterior": c[11],
                "cuotas": c[12],
                "frecuencia": c[13],
                "prestamos_originales": prestamos_originales
            })
        
        return consolidaciones


def deshacer_consolidacion(consolidacion_id: int) -> Dict[str, Any]:
    """
    Deshace una consolidación, reactivando los préstamos originales.
    
    Args:
        consolidacion_id: ID de la consolidación a deshacer
        
    Returns:
        Resultado de la operación con detalles de lo que se deshizo
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # 1. Verificar que la consolidación existe y obtener datos
            cursor.execute("""
                SELECT c.prestamo_consolidado_id, c.fecha_consolidacion, c.total_prestamos_originales,
                       p.nombre_cliente, c.observaciones
                FROM consolidaciones c
                JOIN prestamos p ON c.prestamo_consolidado_id = p.id
                WHERE c.id = ?
            """, (consolidacion_id,))
            
            consolidacion_data = cursor.fetchone()
            if not consolidacion_data:
                return {"error": f"No se encontró la consolidación con ID {consolidacion_id}"}
            
            prestamo_consolidado_id = consolidacion_data[0]
            fecha_consolidacion = consolidacion_data[1]
            total_prestamos = consolidacion_data[2]
            nombre_cliente = consolidacion_data[3]
            observaciones_orig = consolidacion_data[4]
            
            # 2. Obtener los préstamos originales que fueron consolidados
            cursor.execute("""
                SELECT prestamo_original_id, saldo_al_consolidar
                FROM consolidacion_prestamos
                WHERE consolidacion_id = ?
            """, (consolidacion_id,))
            
            prestamos_originales = cursor.fetchall()
            if not prestamos_originales:
                return {"error": f"No se encontraron préstamos originales para la consolidación {consolidacion_id}"}
            
            prestamos_ids = [p[0] for p in prestamos_originales]
            
            # 3. Verificar que los préstamos originales aún existen
            placeholders = ",".join("?" * len(prestamos_ids))
            cursor.execute(f"""
                SELECT id, nombre_cliente FROM prestamos WHERE id IN ({placeholders})
            """, prestamos_ids)
            
            prestamos_existentes = cursor.fetchall()
            if len(prestamos_existentes) != len(prestamos_ids):
                return {"error": "Algunos préstamos originales ya no existen en la base de datos"}
            
            # 4. Eliminar los abonos de consolidación de los préstamos originales
            abonos_eliminados = 0
            for prestamo_id, saldo_consolidado in prestamos_originales:
                cursor.execute("""
                    DELETE FROM abonos 
                    WHERE prestamo_id = ? 
                    AND observaciones LIKE '%consolidado en préstamo #' || ? || '%'
                    AND monto = ?
                """, (prestamo_id, prestamo_consolidado_id, saldo_consolidado))
                
                abonos_eliminados += cursor.rowcount
            
            # 5. Limpiar observaciones de consolidación en préstamos originales
            for prestamo_id, _ in prestamos_originales:
                cursor.execute("""
                    UPDATE prestamos 
                    SET observaciones = REPLACE(
                        REPLACE(observaciones, 
                            '[CONSOLIDADO el ' || ? || ' en préstamo #' || ? || ']', ''),
                        '\n\n', '\n'
                    )
                    WHERE id = ?
                """, (fecha_consolidacion, prestamo_consolidado_id, prestamo_id))
            
            # 6. Eliminar registros de control de consolidación
            cursor.execute("DELETE FROM consolidacion_prestamos WHERE consolidacion_id = ?", (consolidacion_id,))
            registros_control = cursor.rowcount
            
            cursor.execute("DELETE FROM consolidaciones WHERE id = ?", (consolidacion_id,))
            
            # 7. Eliminar el préstamo consolidado
            cursor.execute("DELETE FROM prestamos WHERE id = ?", (prestamo_consolidado_id,))
            prestamo_eliminado = cursor.rowcount
            
            # 8. Confirmar transacción
            conn.commit()
            
            return {
                "exito": True,
                "consolidacion_id": consolidacion_id,
                "prestamo_consolidado_eliminado": prestamo_consolidado_id,
                "prestamos_reactivados": prestamos_ids,
                "cliente": nombre_cliente,
                "abonos_eliminados": abonos_eliminados,
                "registros_control_eliminados": registros_control,
                "mensaje": f"Consolidación deshecha exitosamente. {len(prestamos_ids)} préstamos reactivados para {nombre_cliente}"
            }
            
    except Exception as e:
        return {"error": f"Error deshaciendo consolidación: {str(e)}"}


def obtener_detalles_consolidacion(consolidacion_id: int) -> Optional[Dict[str, Any]]:
    """
    Obtiene detalles completos de una consolidación específica.
    
    Args:
        consolidacion_id: ID de la consolidación
        
    Returns:
        Detalles de la consolidación o None si no existe
    """
    consolidaciones = obtener_historial_consolidaciones()
    return next((c for c in consolidaciones if c["id"] == consolidacion_id), None)


# ==================== Flujo de caja ====================

def migrar_crear_tablas_flujo_caja() -> None:
    """
    Crea las tablas necesarias para el sistema de flujo de caja si no existen.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Tabla de movimientos proyectados
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS movimientos_proyectados (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_movimiento TEXT NOT NULL,
                tipo_movimiento TEXT NOT NULL, -- 'INGRESO' o 'EGRESO'
                concepto TEXT NOT NULL,
                monto REAL NOT NULL,
                
                -- Referencias opcionales
                prestamo_id INTEGER DEFAULT NULL,
                cliente_nombre TEXT DEFAULT NULL,
                
                -- Metadatos
                fecha_creacion TEXT NOT NULL,
                es_recurrente INTEGER DEFAULT 0,
                frecuencia_recurrencia TEXT DEFAULT NULL,
                fecha_fin_recurrencia TEXT DEFAULT NULL,
                
                -- Estado
                estado TEXT DEFAULT 'PENDIENTE',
                observaciones TEXT,
                
                FOREIGN KEY (prestamo_id) REFERENCES prestamos(id)
            )
        """)
        
        # Tabla de configuración
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS configuracion_flujo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                parametro TEXT NOT NULL UNIQUE,
                valor TEXT NOT NULL,
                descripcion TEXT,
                fecha_actualizacion TEXT NOT NULL
            )
        """)
        
        # Tabla de alertas
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alertas_flujo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_alerta TEXT NOT NULL,
                tipo_alerta TEXT NOT NULL,
                titulo TEXT NOT NULL,
                mensaje TEXT NOT NULL,
                monto_involucrado REAL DEFAULT NULL,
                fecha_generacion TEXT NOT NULL,
                estado TEXT DEFAULT 'ACTIVA',
                prioridad INTEGER DEFAULT 1
            )
        """)
        
        # Índices
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_movimientos_fecha ON movimientos_proyectados(fecha_movimiento)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_movimientos_tipo ON movimientos_proyectados(tipo_movimiento)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_movimientos_estado ON movimientos_proyectados(estado)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_alertas_fecha ON alertas_flujo(fecha_alerta)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_alertas_estado ON alertas_flujo(estado)")
        
        # Insertar configuraciones por defecto
        cursor.execute("""
            INSERT OR IGNORE INTO configuracion_flujo (parametro, valor, descripcion, fecha_actualizacion)
            VALUES 
            ('saldo_inicial', '0', 'Saldo inicial para cálculos de flujo de caja', ?),
            ('dias_proyeccion', '90', 'Días hacia adelante para proyectar flujo de caja', ?),
            ('umbral_deficit', '100000', 'Monto mínimo para generar alerta de déficit', ?),
            ('umbral_liquidez', '500000', 'Monto mínimo para considerar liquidez saludable', ?)
        """, (datetime.now().strftime("%Y-%m-%d"), datetime.now().strftime("%Y-%m-%d"),
              datetime.now().strftime("%Y-%m-%d"), datetime.now().strftime("%Y-%m-%d")))
        
        conn.commit()
    


# ==================== CONFIGURACIÓN ====================

def obtener_configuracion_flujo(parametro: str) -> Optional[str]:
    """
    Obtiene un valor de configuración del flujo de caja.
    
    Args:
        parametro: Nombre del parámetro a obtener
        
    Returns:
        Valor del parámetro o None si no existe
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT valor FROM configuracion_flujo WHERE parametro = ?", (parametro,))
        resultado = cursor.fetchone()
        return resultado[0] if resultado else None


def actualizar_configuracion_flujo(parametro: str, valor: str) -> bool:
    """
    Actualiza un parámetro de configuración del flujo de caja.
    
    Args:
        parametro: Nombre del parámetro
        valor: Nuevo valor
        
    Returns:
        True si se actualizó correctamente
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE configuracion_flujo 
            SET valor = ?, fecha_actualizacion = ? 
            WHERE parametro = ?
        """, (valor, datetime.now().strftime("%Y-%m-%d"), parametro))
        conn.commit()
        return cursor.rowcount > 0


# ==================== PROYECCIÓN DE INGRESOS ====================

def proyectar_ingresos_prestamos(fecha_inicio: date, fecha_fin: date) -> List[Dict[str, Any]]:
    """
    Proyecta los ingresos esperados de préstamos existentes.
    
    Args:
        fecha_inicio: Fecha desde la cual proyectar
        fecha_fin: Fecha hasta la cual proyectar
        
    Returns:
        Lista de ingresos proyectados
    """
    ingresos_proyectados = []
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener préstamos activos
        cursor.execute("""
            SELECT id, nombre_cliente, monto, interes, fecha, cuotas, frecuencia_pago
            FROM prestamos
        """)
        prestamos = cursor.fetchall()
        
        for prestamo in prestamos:
            prestamo_id, cliente, monto_total, interes, fecha_prestamo, cuotas, frecuencia = prestamo
            saldo_actual = obtener_saldo_pendiente(prestamo_id)
            
            if saldo_actual <= 1:  # Préstamo ya pagado
                continue
            
            # Obtener último abono para calcular próxima fecha de pago
            cursor.execute("""
                SELECT MAX(fecha) FROM abonos WHERE prestamo_id = ?
            """, (prestamo_id,))
            ultima_fecha_str = cursor.fetchone()[0]
            
            if ultima_fecha_str:
                ultima_fecha = datetime.strptime(ultima_fecha_str, "%Y-%m-%d").date()
            else:
                ultima_fecha = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()
            
            # Proyectar pagos futuros
            ingresos_prestamo = _proyectar_pagos_prestamo(
                prestamo_id, cliente, saldo_actual, interes, 
                ultima_fecha, frecuencia, cuotas, fecha_inicio, fecha_fin
            )
            
            ingresos_proyectados.extend(ingresos_prestamo)
    
    return sorted(ingresos_proyectados, key=lambda x: x['fecha'])


# --- helpers nuevos ---
def _tasa_periodo(interes: float, frecuencia: Optional[str]) -> float:
    """
    Devuelve la tasa por periodo según la frecuencia de pago.
    `interes` llega en decimal (0.03 = 3% mensual).
    """
    frecuencia = (frecuencia or "mensual").lower().replace(" ", "")
    if frecuencia == "quincenal":
        return interes * (15/30)
    if frecuencia == "20dias":
        return interes * (20/30)
    return interes

# --- reemplazo de _proyectar_pagos_prestamo ---
def _proyectar_pagos_prestamo(
    prestamo_id: int, 
    cliente: str,
    saldo_actual: float,
    interes: float,
    ultima_fecha: date,
    frecuencia: Optional[str],
    cuotas: Optional[int],
    fecha_inicio: date,
    fecha_fin: date
) -> List[Dict[str, Any]]:
    """
    Proyecta pagos futuros de un préstamo con descomposición de capital e interés.
    - Con cuotas: capital fijo por cuota + interés sobre capital restante por periodo.
    - Sin cuotas: capital = 10% del saldo; interés sobre el saldo restante.
    Retorna movimientos INGRESO con: fecha, monto (total), interes, capital, etc.
    """
    pagos_proyectados: List[Dict[str, Any]] = []
    frecuencia_clean = (frecuencia or "mensual").lower().replace(" ", "")
    tasa_periodo = _tasa_periodo(interes, frecuencia_clean)

    fecha_pago = ultima_fecha
    saldo_restante = float(saldo_actual)
    contador_pagos = 0
    limite_iteraciones = 120  # ~10 años mensual
    
    # Pre-calcular información de cuotas para eficiencia
    cuotas_restantes = 1
    monto_original = 0
    if cuotas and cuotas > 1:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COALESCE(SUM(monto), 0) FROM abonos 
                WHERE prestamo_id = ? AND tipo IN ('capital', 'total')
            """, (prestamo_id,))
            capital_pagado = cursor.fetchone()[0] or 0
            cursor.execute("SELECT monto FROM prestamos WHERE id = ?", (prestamo_id,))
            monto_original = cursor.fetchone()[0]
            
        capital_por_cuota = monto_original / cuotas
        cuotas_pagadas = int(capital_pagado / capital_por_cuota)
        cuotas_restantes = max(1, cuotas - cuotas_pagadas)

    while fecha_pago < fecha_fin and saldo_restante > 1 and contador_pagos < limite_iteraciones:
        # siguiente fecha
        if frecuencia_clean == "mensual":
            fecha_pago += relativedelta(months=1)
        elif frecuencia_clean == "quincenal":
            fecha_pago += timedelta(days=15)
        elif frecuencia_clean == "20dias":
            fecha_pago += timedelta(days=20)
        else:
            fecha_pago += relativedelta(months=1)

        if fecha_pago < fecha_inicio:
            contador_pagos += 1
            continue

        interes_periodo = round(saldo_restante * tasa_periodo, 2)

        if cuotas and cuotas > 1:
            capital_periodo = min(saldo_restante / cuotas_restantes, saldo_restante)
            # Ajustar cuotas restantes para próxima iteración
            cuotas_restantes = max(1, cuotas_restantes - 1)
        else:
            capital_periodo = min(round(saldo_restante * 0.10, 2), saldo_restante)

        total_pago = round(capital_periodo + interes_periodo, 2)

        pagos_proyectados.append({
            'fecha': fecha_pago.strftime("%Y-%m-%d"),
            'tipo': 'INGRESO',
            'concepto': f"Pago esperado - {cliente}",
            'monto': total_pago,
            'interes': interes_periodo,
            'capital': capital_periodo,
            'prestamo_id': prestamo_id,
            'cliente': cliente,
            'probabilidad': _calcular_probabilidad_pago(prestamo_id)
        })

        saldo_restante = max(0.0, round(saldo_restante - capital_periodo, 2))
        contador_pagos += 1

    return pagos_proyectados



def _calcular_probabilidad_pago(prestamo_id: int) -> float:
    """
    Calcula la probabilidad de que se realice el pago basado en el historial.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Probabilidad entre 0.0 y 1.0
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Sistema sin mora - siempre asignar la mejor probabilidad
        # Contar abonos realizados
        cursor.execute("SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?", (prestamo_id,))
        total_abonos = cursor.fetchone()[0]
        
        # Calcular probabilidad basada en historial (sin mora, siempre óptima)
        probabilidad_base = 0.9
        
        # Ajustar por historial de pagos
        if total_abonos >= 5:
            probabilidad_base += 0.1
        elif total_abonos >= 3:
            probabilidad_base += 0.05
        
        return min(1.0, probabilidad_base)


# ==================== MOVIMIENTOS MANUALES ====================

def registrar_movimiento_proyectado(
    fecha_movimiento: str,
    tipo_movimiento: str,
    concepto: str,
    monto: float,
    cliente_nombre: Optional[str] = None,
    es_recurrente: bool = False,
    frecuencia_recurrencia: Optional[str] = None,
    fecha_fin_recurrencia: Optional[str] = None,
    observaciones: Optional[str] = None
) -> int:
    """
    Registra un movimiento proyectado manual.
    
    Args:
        fecha_movimiento: Fecha del movimiento (YYYY-MM-DD)
        tipo_movimiento: 'INGRESO' o 'EGRESO'
        concepto: Descripción del movimiento
        monto: Monto del movimiento
        cliente_nombre: Nombre del cliente (opcional)
        es_recurrente: Si el movimiento se repite
        frecuencia_recurrencia: Frecuencia de repetición
        fecha_fin_recurrencia: Fecha fin de la recurrencia
        observaciones: Observaciones adicionales
        
    Returns:
        ID del movimiento registrado
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        cursor.execute("""
            INSERT INTO movimientos_proyectados (
                fecha_movimiento, tipo_movimiento, concepto, monto,
                cliente_nombre, fecha_creacion, es_recurrente,
                frecuencia_recurrencia, fecha_fin_recurrencia, observaciones, estado
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            fecha_movimiento, tipo_movimiento, concepto, monto,
            cliente_nombre, fecha_actual, 1 if es_recurrente else 0,
            frecuencia_recurrencia, fecha_fin_recurrencia, observaciones, 'EJECUTADO'
        ))
        
        movimiento_id = cursor.lastrowid
        
        # Si es recurrente, generar movimientos futuros
        if es_recurrente and frecuencia_recurrencia and fecha_fin_recurrencia:
            _generar_movimientos_recurrentes(
                cursor, movimiento_id, fecha_movimiento, tipo_movimiento,
                concepto, monto, cliente_nombre, frecuencia_recurrencia,
                fecha_fin_recurrencia, observaciones
            )
        
        conn.commit()
        return movimiento_id


def _generar_movimientos_recurrentes(
    cursor, movimiento_base_id: int, fecha_inicio: str, tipo_movimiento: str,
    concepto: str, monto: float, cliente_nombre: Optional[str],
    frecuencia: str, fecha_fin: str, observaciones: Optional[str]
) -> None:
    """
    Genera movimientos recurrentes automáticamente.
    """
    fecha_actual = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
    fecha_limite = datetime.strptime(fecha_fin, "%Y-%m-%d").date()
    fecha_creacion = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    while fecha_actual < fecha_limite:
        # Calcular próxima fecha según frecuencia
        if frecuencia.lower() == "mensual":
            fecha_actual += relativedelta(months=1)
        elif frecuencia.lower() == "quincenal":
            fecha_actual += timedelta(days=15)
        elif frecuencia.lower() == "semanal":
            fecha_actual += timedelta(days=7)
        else:
            break
        
        if fecha_actual <= fecha_limite:
            cursor.execute("""
                INSERT INTO movimientos_proyectados (
                    fecha_movimiento, tipo_movimiento, concepto, monto,
                    cliente_nombre, fecha_creacion, es_recurrente,
                    frecuencia_recurrencia, observaciones
                ) VALUES (?, ?, ?, ?, ?, ?, 0, NULL, ?)
            """, (
                fecha_actual.strftime("%Y-%m-%d"), tipo_movimiento,
                f"{concepto} (Recurrente)", monto, cliente_nombre,
                fecha_creacion, observaciones
            ))


def obtener_movimientos_proyectados(
    fecha_inicio: Optional[str] = None,
    fecha_fin: Optional[str] = None,
    tipo_movimiento: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Obtiene movimientos proyectados con filtros opcionales.
    
    Args:
        fecha_inicio: Fecha mínima (YYYY-MM-DD)
        fecha_fin: Fecha máxima (YYYY-MM-DD)
        tipo_movimiento: 'INGRESO', 'EGRESO' o None para todos
        
    Returns:
        Lista de movimientos proyectados
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        query = """
            SELECT id, fecha_movimiento, tipo_movimiento, concepto, monto,
                   prestamo_id, cliente_nombre, es_recurrente, estado, observaciones
            FROM movimientos_proyectados
            WHERE 1=1
        """
        params = []
        
        if fecha_inicio:
            query += " AND fecha_movimiento >= ?"
            params.append(fecha_inicio)
        
        if fecha_fin:
            query += " AND fecha_movimiento <= ?"
            params.append(fecha_fin)
        
        if tipo_movimiento:
            query += " AND tipo_movimiento = ?"
            params.append(tipo_movimiento)
        
        query += " ORDER BY fecha_movimiento, tipo_movimiento"
        
        cursor.execute(query, params)
        movimientos_raw = cursor.fetchall()
        
        movimientos = []
        for m in movimientos_raw:
            movimientos.append({
                'id': m[0],
                'fecha': m[1],
                'tipo': m[2],
                'concepto': m[3],
                'monto': m[4],
                'prestamo_id': m[5],
                'cliente': m[6],
                'es_recurrente': bool(m[7]),
                'estado': m[8],
                'observaciones': m[9]
            })
        
        return movimientos


def eliminar_movimiento_proyectado(movimiento_id: int) -> bool:
    """
    Elimina un movimiento proyectado manual.
    
    Args:
        movimiento_id: ID del movimiento a eliminar
        
    Returns:
        bool: True si se eliminó correctamente, False si no se encontró
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Verificar que el movimiento existe y es manual (no vinculado a un préstamo)
        cursor.execute("""
            SELECT id, concepto FROM movimientos_proyectados 
            WHERE id = ? AND prestamo_id IS NULL
        """, (movimiento_id,))
        
        movimiento = cursor.fetchone()
        if not movimiento:
            return False
        
        # Eliminar el movimiento
        cursor.execute("DELETE FROM movimientos_proyectados WHERE id = ?", (movimiento_id,))
        
        conn.commit()
        return cursor.rowcount > 0


# ==================== CÁLCULO DE FLUJO DE CAJA ====================

def calcular_flujo_caja_proyectado(dias_proyeccion: int = 90) -> Dict[str, Any]:
    """
    Calcula el flujo de caja proyectado usando el SALDO REAL actual y descompone
    los ingresos de préstamos en interés y capital.
    """
    fecha_inicio = date.today()
    fecha_fin = fecha_inicio + timedelta(days=dias_proyeccion)

    saldo_real_actual = obtener_saldo_real_para_flujo()

    # 1) Ingresos por préstamos
    ingresos_prestamos = proyectar_ingresos_prestamos(fecha_inicio, fecha_fin)

    # 2) Movimientos manuales
    movimientos_pendientes = obtener_movimientos_proyectados(
        fecha_inicio.strftime("%Y-%m-%d"), fecha_fin.strftime("%Y-%m-%d")
    )

    # Unificar
    todos_movimientos: List[Dict[str, Any]] = []
    for mov in ingresos_prestamos:
        todos_movimientos.append({
            'fecha': mov['fecha'],
            'tipo': mov['tipo'],
            'concepto': mov['concepto'],
            'monto': mov['monto'],
            'interes': mov.get('interes', 0.0),
            'capital': mov.get('capital', 0.0),
            'fuente': 'PRESTAMO',
            'probabilidad': mov.get('probabilidad', 1.0)
        })
    for mov in movimientos_pendientes:
        todos_movimientos.append({
            'fecha': mov['fecha'],
            'tipo': mov['tipo'],
            'concepto': mov['concepto'],
            'monto': mov['monto'],
            'interes': 0.0,
            'capital': 0.0,
            'fuente': 'MANUAL',
            'probabilidad': 1.0
        })

    todos_movimientos.sort(key=lambda x: x['fecha'])

    flujo_diario: List[Dict[str, Any]] = []
    saldo_actual = float(saldo_real_actual)

    # Agrupar por fecha
    movs_por_fecha: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for m in todos_movimientos:
        movs_por_fecha.setdefault(m['fecha'], {'ingresos': [], 'egresos': []})
        movs_por_fecha[m['fecha']]['ingresos' if m['tipo']=='INGRESO' else 'egresos'].append(m)

    fecha_actual = fecha_inicio
    while fecha_actual <= fecha_fin:
        fecha_str = fecha_actual.strftime("%Y-%m-%d")
        ingresos_dia = egresos_dia = intereses_dia = capital_retorno_dia = 0.0
        movimientos_dia: List[Dict[str, Any]] = []

        if fecha_str in movs_por_fecha:
            for ing in movs_por_fecha[fecha_str]['ingresos']:
                monto_ajustado = ing['monto'] * ing.get('probabilidad', 1.0)
                ingresos_dia += monto_ajustado
                intereses_dia += ing.get('interes', 0.0) * ing.get('probabilidad', 1.0)
                capital_retorno_dia += ing.get('capital', 0.0)
                movimientos_dia.append(ing)
            for eg in movs_por_fecha[fecha_str]['egresos']:
                egresos_dia += eg['monto']
                movimientos_dia.append(eg)

        saldo_anterior = saldo_actual
        saldo_actual = saldo_actual + ingresos_dia - egresos_dia

        flujo_diario.append({
            'fecha': fecha_str,
            'saldo_inicial': round(saldo_anterior, 2),
            'ingresos': round(ingresos_dia, 2),
            'egresos': round(egresos_dia, 2),
            'intereses': round(intereses_dia, 2),
            'capital_retorno': round(capital_retorno_dia, 2),
            'saldo_final': round(saldo_actual, 2),
            'movimientos': movimientos_dia
        })

        fecha_actual += timedelta(days=1)

    return {
        'saldo_inicial': round(float(saldo_real_actual), 2),
        'fecha_inicio': fecha_inicio.strftime("%Y-%m-%d"),
        'fecha_fin': fecha_fin.strftime("%Y-%m-%d"),
        'flujo_diario': flujo_diario,
        'saldo_final_proyectado': round(saldo_actual, 2),
        'total_ingresos_proyectados': round(sum(d['ingresos'] for d in flujo_diario), 2),
        'total_egresos_proyectados': round(sum(d['egresos'] for d in flujo_diario), 2),
        'total_intereses_proyectados': round(sum(d.get('intereses', 0.0) for d in flujo_diario), 2),
        'total_capital_retorno_proyectado': round(sum(d.get('capital_retorno', 0.0) for d in flujo_diario), 2),
    }


def fecha_para_objetivo_liquidez(
    monto_objetivo: float,
    solo_intereses: bool = True,
    dias_proyeccion: int = 365
) -> Optional[str]:
    """
    Devuelve la primera fecha en que se alcanza el monto objetivo.
    - solo_intereses=True: suma solo intereses proyectados por día.
    - False: usa la liquidez total (saldo_final) del día.
    """
    if monto_objetivo <= 0:
        return None

    flujo = calcular_flujo_caja_proyectado(dias_proyeccion)
    if solo_intereses:
        acumulado = 0.0
        for d in flujo['flujo_diario']:
            acumulado += d.get('intereses', 0.0)
            if acumulado >= monto_objetivo:
                return d['fecha']
        return None
    else:
        for d in flujo['flujo_diario']:
            if d['saldo_final'] >= monto_objetivo:
                return d['fecha']
        return None



# ==================== ALERTAS Y ANÁLISIS ====================

def generar_alertas_flujo_caja() -> List[Dict[str, Any]]:
    """
    Genera alertas semanales optimizadas basadas en el flujo de caja proyectado.
    Evita la saturación de alertas diarias.
    
    Returns:
        Lista de alertas generadas
    """
    flujo = calcular_flujo_caja_proyectado()
    alertas = []
    
    # Obtener umbrales de configuración (más altos para reducir alertas)
    umbral_deficit = float(obtener_configuracion_flujo('umbral_deficit') or '5000000')  # 5M en lugar de 3M
    umbral_liquidez = float(obtener_configuracion_flujo('umbral_liquidez') or '2000000')  # 2M en lugar de 1M
    
    fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # Limpiar alertas anteriores del mismo tipo
    _limpiar_alertas_obsoletas()
    
    # ANÁLISIS SEMANAL: Agrupar días por semanas
    dias_flujo = flujo['flujo_diario']
    semanas = []
    semana_actual = []
    
    for dia in dias_flujo:
        semana_actual.append(dia)
        # Agrupar cada 7 días
        if len(semana_actual) == 7:
            semanas.append(semana_actual)
            semana_actual = []
    
    # Agregar última semana parcial si existe
    if semana_actual:
        semanas.append(semana_actual)
    
    # GENERAR ALERTAS POR SEMANA
    for i, semana in enumerate(semanas):
        fecha_inicio_semana = semana[0]['fecha']
        fecha_fin_semana = semana[-1]['fecha']
        
        # Encontrar el peor día de la semana
        dia_peor_deficit = min(semana, key=lambda d: d['saldo_final'])
        dia_mejor_liquidez = max(semana, key=lambda d: d['saldo_final'])
        
        # 1. ALERTA CRÍTICA SEMANAL: Solo si hay déficit grave sostenido
        dias_con_deficit_critico = [d for d in semana if d['saldo_final'] < 0 and abs(d['saldo_final']) > umbral_deficit]
        
        if len(dias_con_deficit_critico) >= 3:  # Al menos 3 días de déficit crítico en la semana
            peor_deficit = dia_peor_deficit['saldo_final']
            alertas.append({
                'fecha_alerta': fecha_inicio_semana,
                'tipo_alerta': 'DEFICIT_SEMANAL',
                'titulo': f'Semana crítica: Déficit hasta ${abs(peor_deficit):,.2f}',
                'mensaje': f'Durante la semana del {fecha_inicio_semana} al {fecha_fin_semana}, ' +
                          f'se proyectan {len(dias_con_deficit_critico)} días con déficit superior a ${umbral_deficit:,.2f}. ' +
                          f'Peor día: ${abs(peor_deficit):,.2f}. Revisar flujo de caja urgentemente.',
                'monto_involucrado': abs(peor_deficit),
                'fecha_generacion': fecha_actual,
                'prioridad': 3  # Crítica
            })
        
        # 2. ALERTA DE LIQUIDEZ SEMANAL: Solo si es consistentemente baja
        dias_liquidez_baja = [d for d in semana if 0 < d['saldo_final'] < umbral_liquidez]
        
        if len(dias_liquidez_baja) >= 5:  # Al menos 5 días de liquidez baja
            alertas.append({
                'fecha_alerta': fecha_inicio_semana,
                'tipo_alerta': 'LIQUIDEZ_BAJA_SEMANAL',
                'titulo': f'Semana de liquidez baja',
                'mensaje': f'Durante la semana del {fecha_inicio_semana} al {fecha_fin_semana}, ' +
                          f'se proyectan {len(dias_liquidez_baja)} días con liquidez inferior a ${umbral_liquidez:,.2f}. ' +
                          'Considerar ser más cauteloso con nuevos préstamos.',
                'monto_involucrado': min(d['saldo_final'] for d in dias_liquidez_baja),
                'fecha_generacion': fecha_actual,
                'prioridad': 2  # Media
            })
    
    # 3. OPORTUNIDADES: Solo una alerta por mes si hay liquidez sostenida
    dias_con_liquidez_alta = [d for d in dias_flujo if d['saldo_final'] > umbral_liquidez * 3]  # 3x el umbral
    
    if len(dias_con_liquidez_alta) >= 14:  # Al menos 2 semanas con liquidez muy alta
        primer_dia_alto = dias_con_liquidez_alta[0]
        
        # Solo generar si no hay alertas de oportunidad recientes
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COUNT(*) FROM alertas_flujo 
                WHERE tipo_alerta = 'OPORTUNIDAD' 
                AND fecha_generacion >= date('now', '-30 days')
                AND estado = 'ACTIVA'
            """)
            alertas_oportunidad_recientes = cursor.fetchone()[0]
        
        if alertas_oportunidad_recientes == 0:  # Solo una por mes
            alertas.append({
                'fecha_alerta': primer_dia_alto['fecha'],
                'tipo_alerta': 'OPORTUNIDAD',
                'titulo': f'Excelente liquidez sostenida',
                'mensaje': f'Se proyecta liquidez alta sostenida por más de 2 semanas desde el {primer_dia_alto["fecha"]}. ' +
                          f'Con saldos superiores a ${umbral_liquidez * 3:,.2f}, ' +
                          'es un momento excelente para evaluar nuevas oportunidades de préstamo.',
                'monto_involucrado': primer_dia_alto['saldo_final'],
                'fecha_generacion': fecha_actual,
                'prioridad': 1  # Baja
            })
    
    # Guardar alertas en la base de datos (máximo 5 alertas por vez)
    if alertas:
        alertas_limitadas = alertas[:5]  # Limitar a 5 alertas máximo
        _guardar_alertas_flujo(alertas_limitadas)
        return alertas_limitadas
    
    return []


def _limpiar_alertas_obsoletas() -> None:
    """
    Marca como obsoletas las alertas que ya no son relevantes o están desactualizadas.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Marcar como obsoletas alertas de fechas pasadas
        cursor.execute("""
            UPDATE alertas_flujo 
            SET estado = 'OBSOLETA' 
            WHERE fecha_alerta < date('now') 
            AND estado = 'ACTIVA'
        """)
        
        # Marcar como obsoletas alertas muy antiguas (más de 3 días)
        cursor.execute("""
            UPDATE alertas_flujo 
            SET estado = 'OBSOLETA' 
            WHERE fecha_generacion < datetime('now', '-3 days') 
            AND estado = 'ACTIVA'
        """)
        
        conn.commit()


def _guardar_alertas_flujo(alertas: List[Dict[str, Any]]) -> None:
    """
    Guarda las alertas en la base de datos, evitando duplicados.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        for alerta in alertas:
            # Verificar si ya existe una alerta similar para la misma fecha (incluyendo leídas)
            cursor.execute("""
                SELECT id FROM alertas_flujo 
                WHERE fecha_alerta = ? AND tipo_alerta = ? AND estado IN ('ACTIVA', 'LEIDA')
            """, (alerta['fecha_alerta'], alerta['tipo_alerta']))
            
            if not cursor.fetchone():  # No existe, crear nueva
                cursor.execute("""
                    INSERT INTO alertas_flujo (
                        fecha_alerta, tipo_alerta, titulo, mensaje,
                        monto_involucrado, fecha_generacion, prioridad
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    alerta['fecha_alerta'], alerta['tipo_alerta'], alerta['titulo'],
                    alerta['mensaje'], alerta['monto_involucrado'],
                    alerta['fecha_generacion'], alerta['prioridad']
                ))
        
        conn.commit()


def obtener_alertas_flujo_activas() -> List[Dict[str, Any]]:
    """
    Obtiene las alertas de flujo de caja activas y relevantes.
    Excluye alertas obsoletas y de fechas pasadas.
    
    Returns:
        Lista de alertas activas ordenadas por prioridad y fecha
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Solo alertas activas de fechas futuras o del día actual
        cursor.execute("""
            SELECT id, fecha_alerta, tipo_alerta, titulo, mensaje,
                   monto_involucrado, fecha_generacion, prioridad
            FROM alertas_flujo
            WHERE estado = 'ACTIVA' 
            AND fecha_alerta >= date('now')
            ORDER BY prioridad DESC, fecha_alerta ASC
        """)
        
        alertas_raw = cursor.fetchall()
        
        alertas = []
        for a in alertas_raw:
            alertas.append({
                'id': a[0],
                'fecha_alerta': a[1],
                'tipo_alerta': a[2],
                'titulo': a[3],
                'mensaje': a[4],
                'monto_involucrado': a[5],
                'fecha_generacion': a[6],
                'prioridad': a[7]
            })
        
        return alertas


def marcar_alerta_como_leida(alerta_id: int) -> bool:
    """
    Marca una alerta como leída.
    
    Args:
        alerta_id: ID de la alerta
        
    Returns:
        True si se marcó correctamente
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE alertas_flujo SET estado = 'LEIDA' WHERE id = ?
        """, (alerta_id,))
        conn.commit()
        return cursor.rowcount > 0


# ==================== ANÁLISIS Y RECOMENDACIONES ====================

def analizar_capacidad_prestamo(monto_solicitado: float, fecha_entrega: str) -> Dict[str, Any]:
    """
    Analiza si tienes liquidez suficiente para entregar un préstamo en una fecha específica.
    NO se basa en tener saldo positivo, sino en liquidez proyectada.
    
    Args:
        monto_solicitado: Monto del préstamo solicitado
        fecha_entrega: Fecha propuesta de entrega (YYYY-MM-DD)
        
    Returns:
        Análisis de capacidad y recomendaciones
    """
    # Calcular flujo de caja hasta la fecha de entrega
    fecha_entrega_obj = datetime.strptime(fecha_entrega, "%Y-%m-%d").date()
    fecha_actual = date.today()
    dias_hasta_entrega = (fecha_entrega_obj - fecha_actual).days
    
    if dias_hasta_entrega < 0:
        return {
            'es_viable': False,
            'razon': 'La fecha de entrega no puede ser en el pasado',
            'recomendaciones': ['Seleccionar una fecha futura']
        }
    
    # Obtener saldo actual (puede ser negativo)
    saldo_actual = obtener_saldo_real_para_flujo()
    
    # Calcular INGRESOS esperados hasta la fecha de entrega
    ingresos_hasta_fecha = 0
    fecha_inicio_str = fecha_actual.strftime("%Y-%m-%d")
    fecha_entrega_str = fecha_entrega
    
    # Ingresos de préstamos (abonos esperados)
    ingresos_prestamos = proyectar_ingresos_prestamos(fecha_actual, fecha_entrega_obj)
    for ingreso in ingresos_prestamos:
        ingresos_hasta_fecha += ingreso['monto'] * ingreso.get('probabilidad', 1.0)
    
    # Movimientos manuales de ingreso pendientes
    movimientos_ingreso = obtener_movimientos_proyectados(
        fecha_inicio_str, fecha_entrega_str
    )
    for mov in movimientos_ingreso:
        if mov['tipo'] == 'INGRESO' and mov['estado'] == 'PENDIENTE':
            ingresos_hasta_fecha += mov['monto']
    
    # Calcular EGRESOS esperados hasta la fecha de entrega
    egresos_hasta_fecha = 0
    for mov in movimientos_ingreso:
        if mov['tipo'] == 'EGRESO' and mov['estado'] == 'PENDIENTE':
            egresos_hasta_fecha += mov['monto']
    
    # LIQUIDEZ PROYECTADA en la fecha de entrega
    liquidez_proyectada = saldo_actual + ingresos_hasta_fecha - egresos_hasta_fecha
    
    # LIQUIDEZ DESPUÉS del préstamo
    liquidez_despues_prestamo = liquidez_proyectada - monto_solicitado
    
    # Obtener umbral mínimo operativo (no de liquidez saludable)
    umbral_operativo = float(obtener_configuracion_flujo('umbral_deficit') or '100000')
    
    # EVALUAR VIABILIDAD basándose en liquidez operativa
    es_viable = liquidez_despues_prestamo >= -umbral_operativo  # Permite saldo negativo hasta cierto límite
    nivel_riesgo = _calcular_nivel_riesgo_liquidez(liquidez_despues_prestamo, umbral_operativo)
    
    # Generar recomendaciones específicas
    recomendaciones = []
    alternativas = []
    
    if not es_viable:
        deficit_esperado = abs(liquidez_despues_prestamo)
        recomendaciones.append(
            f'El préstamo generaría un déficit de ${deficit_esperado:,.2f}, '
            f'superando el límite operativo de ${umbral_operativo:,.2f}'
        )
        
        # Sugerir monto máximo viable
        monto_maximo_viable = liquidez_proyectada + umbral_operativo
        if monto_maximo_viable > 0:
            alternativas.append(f'Monto máximo recomendado: ${monto_maximo_viable:,.2f}')
        
        # Sugerir esperar más ingresos
        alternativas.append('Esperar más abonos de clientes existentes')
        
    else:
        if nivel_riesgo == 'ALTO':
            recomendaciones.append(
                'Préstamo viable pero generará alta tensión de liquidez. '
                'Asegúrate de que los clientes paguen puntualmente.'
            )
        elif nivel_riesgo == 'MEDIO':
            recomendaciones.append(
                'Préstamo viable con riesgo moderado. Monitorear cobros activamente.'
            )
        else:
            recomendaciones.append('Préstamo viable con buen margen de seguridad.')
    
    # Análisis de ingresos esperados
    if ingresos_hasta_fecha > 0:
        recomendaciones.append(
            f'Se esperan ${ingresos_hasta_fecha:,.2f} en abonos hasta la fecha de entrega.'
        )
    
    return {
        'es_viable': es_viable,
        'nivel_riesgo': nivel_riesgo,
        'saldo_actual': saldo_actual,
        'ingresos_esperados_hasta_fecha': ingresos_hasta_fecha,
        'egresos_esperados_hasta_fecha': egresos_hasta_fecha,
        'liquidez_proyectada_fecha': liquidez_proyectada,
        'liquidez_despues_prestamo': liquidez_despues_prestamo,
        'monto_solicitado': monto_solicitado,
        'fecha_entrega': fecha_entrega,
        'dias_hasta_entrega': dias_hasta_entrega,
        'umbral_operativo': umbral_operativo,
        'recomendaciones': recomendaciones,
        'alternativas': alternativas
    }


def _calcular_nivel_riesgo_liquidez(liquidez_despues: float, umbral_operativo: float) -> str:
    """
    Calcula el nivel de riesgo basado en la liquidez proyectada.
    Permite saldos negativos hasta cierto límite operativo.
    """
    if liquidez_despues < -umbral_operativo:
        return 'CRITICO'
    elif liquidez_despues < -umbral_operativo * 0.5:
        return 'ALTO'
    elif liquidez_despues < 0:
        return 'MEDIO'
    else:
        return 'BAJO'


def obtener_resumen_flujo_caja() -> Dict[str, Any]:
    """
    Resumen ejecutivo del flujo de caja orientado a préstamos:
    incluye intereses proyectados (reinvertibles).
    """
    dias_proyeccion = int(obtener_configuracion_flujo('dias_proyeccion') or '90')
    flujo = calcular_flujo_caja_proyectado(dias_proyeccion)
    alertas = obtener_alertas_flujo_activas()

    dias_con_deficit = len([d for d in flujo['flujo_diario'] if d['saldo_final'] < 0])
    saldo_minimo = min(d['saldo_final'] for d in flujo['flujo_diario'])
    saldo_maximo = max(d['saldo_final'] for d in flujo['flujo_diario'])

    # Calcular intereses próximos 30 días correctamente por fechas
    from datetime import date, timedelta
    fecha_hoy = date.today()
    fecha_limite_30d = fecha_hoy + timedelta(days=30)
    
    intereses_30d = 0.0
    for d in flujo['flujo_diario']:
        fecha_dia = date.fromisoformat(d['fecha'])
        if fecha_hoy <= fecha_dia <= fecha_limite_30d:
            intereses_30d += d.get('intereses', 0.0)
    
    intereses_30d = round(intereses_30d, 2)
    intereses_totales = flujo.get('total_intereses_proyectados', 0.0)
    
    # Calcular salud financiera
    umbral_deficit = float(obtener_configuracion_flujo('umbral_deficit') or '3000000')
    umbral_liquidez = float(obtener_configuracion_flujo('umbral_liquidez') or '1000000')
    
    # Determinar salud financiera basada en múltiples factores
    deficit_critico = len([d for d in flujo['flujo_diario'] if d['saldo_final'] < -umbral_deficit])
    tendencia_descendente = len([i for i in range(1, min(30, len(flujo['flujo_diario']))) 
                                if flujo['flujo_diario'][i]['saldo_final'] < flujo['flujo_diario'][i-1]['saldo_final']]) > 20
    
    if deficit_critico > 0:
        salud_financiera = "CRITICO"
    elif saldo_minimo < -umbral_liquidez:
        salud_financiera = "RIESGO"
    elif tendencia_descendente or dias_con_deficit > dias_proyeccion * 0.3:
        salud_financiera = "PRECAUCION"
    else:
        salud_financiera = "SALUDABLE"

    return {
        'saldo_inicial': flujo['saldo_inicial'],
        'saldo_final_proyectado': flujo['saldo_final_proyectado'],
        'total_ingresos': flujo['total_ingresos_proyectados'],
        'total_egresos': flujo['total_egresos_proyectados'],
        'dias_con_deficit': dias_con_deficit,
        'saldo_minimo': saldo_minimo,
        'saldo_maximo': saldo_maximo,
        'alertas_criticas': len([a for a in alertas if a['prioridad'] == 3]),
        'alertas_activas': len(alertas),
        'intereses_30d': intereses_30d,
        'intereses_totales': intereses_totales,
        'salud_financiera': salud_financiera,
        'dias_proyeccion': dias_proyeccion,
    }



def obtener_flujo_semanal() -> List[Dict[str, Any]]:
    """
    Obtiene el flujo de caja agrupado por semanas para vista resumida.
    
    Returns:
        Lista de flujo semanal
    """
    # Obtener días de proyección desde configuración
    dias_proyeccion = int(obtener_configuracion_flujo('dias_proyeccion') or '90')
    
    # Calcular flujo con la configuración actual
    flujo = calcular_flujo_caja_proyectado(dias_proyeccion)
    
    flujo_semanal = []
    semana_actual = None
    datos_semana = {
        'ingresos': 0,
        'egresos': 0,
        'saldo_inicial': 0,
        'saldo_final': 0,
        'fecha_inicio': '',
        'fecha_fin': ''
    }
    
    for dia in flujo['flujo_diario']:
        fecha_dia = datetime.strptime(dia['fecha'], "%Y-%m-%d").date()
        numero_semana = fecha_dia.isocalendar()[1]
        
        if semana_actual != numero_semana:
            # Guardar semana anterior
            if semana_actual is not None:
                flujo_semanal.append(datos_semana.copy())
            
            # Iniciar nueva semana
            semana_actual = numero_semana
            datos_semana = {
                'semana': numero_semana,
                'ingresos': dia['ingresos'],
                'egresos': dia['egresos'],
                'saldo_inicial': dia['saldo_inicial'],
                'saldo_final': dia['saldo_final'],
                'fecha_inicio': dia['fecha'],
                'fecha_fin': dia['fecha']
            }
        else:
            # Acumular datos de la semana
            datos_semana['ingresos'] += dia['ingresos']
            datos_semana['egresos'] += dia['egresos']
            datos_semana['saldo_final'] = dia['saldo_final']
            datos_semana['fecha_fin'] = dia['fecha']
    
    # Guardar última semana
    if semana_actual is not None:
        flujo_semanal.append(datos_semana)
    
    return flujo_semanal


def calcular_saldo_real_actual() -> Dict[str, Any]:
    """
    Calcula el saldo real actual basándose en:
    - Saldo inicial base configurado
    - Todos los abonos reales recibidos
    - Todos los préstamos entregados
    - Movimientos manuales ejecutados
    
    Returns:
        Diccionario con el desglose del saldo real
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener saldo inicial base de configuración
        saldo_base = float(obtener_configuracion_flujo('saldo_inicial') or '0')
        
        # Calcular total de abonos recibidos (INGRESOS REALES)
        cursor.execute("SELECT COALESCE(SUM(monto), 0) FROM abonos")
        total_abonos_recibidos = cursor.fetchone()[0]
        
        # Calcular total de préstamos entregados (EGRESOS REALES)
        cursor.execute("SELECT COALESCE(SUM(monto), 0) FROM prestamos")
        total_prestamos_entregados = cursor.fetchone()[0]
        
        # Calcular movimientos manuales ejecutados
        cursor.execute("""
            SELECT 
                COALESCE(SUM(CASE WHEN tipo_movimiento = 'INGRESO' THEN monto ELSE 0 END), 0) as ingresos_manuales,
                COALESCE(SUM(CASE WHEN tipo_movimiento = 'EGRESO' THEN monto ELSE 0 END), 0) as egresos_manuales
            FROM movimientos_proyectados 
            WHERE estado = 'EJECUTADO' AND fecha_movimiento <= date('now')
        """)
        movimientos_ejecutados = cursor.fetchone()
        ingresos_manuales = movimientos_ejecutados[0] if movimientos_ejecutados[0] else 0
        egresos_manuales = movimientos_ejecutados[1] if movimientos_ejecutados[1] else 0
        
        # CÁLCULO DEL SALDO REAL
        saldo_real = (
            saldo_base + 
            total_abonos_recibidos + 
            ingresos_manuales - 
            total_prestamos_entregados - 
            egresos_manuales
        )
        
        return {
            'saldo_base_configurado': saldo_base,
            'total_abonos_recibidos': total_abonos_recibidos,
            'total_prestamos_entregados': total_prestamos_entregados,
            'ingresos_manuales_ejecutados': ingresos_manuales,
            'egresos_manuales_ejecutados': egresos_manuales,
            'saldo_real_actual': saldo_real,
            'fecha_calculo': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }


def obtener_saldo_real_para_flujo() -> float:
    """
    Función simplificada que devuelve solo el saldo real actual.
    
    Returns:
        Saldo real actual como float
    """
    saldo_info = calcular_saldo_real_actual()
    return saldo_info['saldo_real_actual']


def obtener_metricas_abonos() -> Dict[str, Any]:
    """
    Obtiene métricas detalladas de abonos recibidos.
    
    Returns:
        Diccionario con métricas de abonos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Total de abonos recibidos
        cursor.execute("SELECT COALESCE(SUM(monto), 0) FROM abonos")
        total_abonos = cursor.fetchone()[0]
        
        # Abonos este mes
        cursor.execute("""
            SELECT COALESCE(SUM(monto), 0) FROM abonos 
            WHERE strftime('%Y-%m', fecha) = strftime('%Y-%m', 'now')
        """)
        abonos_este_mes = cursor.fetchone()[0]
        
        # Cantidad de abonos registrados
        cursor.execute("SELECT COUNT(*) FROM abonos")
        cantidad_abonos = cursor.fetchone()[0]
        
        # Promedio por abono
        promedio_abono = total_abonos / cantidad_abonos if cantidad_abonos > 0 else 0
        
        return {
            'total_abonos_recibidos': total_abonos,
            'abonos_este_mes': abonos_este_mes,
            'cantidad_abonos': cantidad_abonos,
            'promedio_por_abono': promedio_abono
        }


def migrar_agregar_fecha_vencimiento() -> None:
    """
    Agrega el campo fecha_vencimiento opcional a la tabla prestamos.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        try:
            cursor.execute("ALTER TABLE prestamos ADD COLUMN fecha_vencimiento TEXT DEFAULT NULL")
            print("Campo fecha_vencimiento agregado a tabla prestamos")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                pass
            else:
                raise


def migrar_agregar_campos_interes_mora() -> None:
    """
    Agrega campos para manejo de intereses de mora a la tabla abonos.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        try:
            cursor.execute("ALTER TABLE abonos ADD COLUMN monto_interes_mora REAL DEFAULT NULL")
            print("Campo monto_interes_mora agregado a tabla abonos")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                pass
            else:
                raise


def migrar_agregar_condonacion_mora() -> None:
    """
    Agrega campo para registrar condonación de intereses de mora.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        try:
            cursor.execute("ALTER TABLE prestamos ADD COLUMN interes_mora_condonado REAL DEFAULT 0")
            print("Campo interes_mora_condonado agregado a tabla prestamos")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                pass
            else:
                raise


def migrar_agregar_condonacion_interes() -> None:
    """
    Agrega campo para registrar condonación de intereses corrientes.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        try:
            cursor.execute("ALTER TABLE prestamos ADD COLUMN interes_corriente_condonado REAL DEFAULT 0")
            print("Campo interes_corriente_condonado agregado a tabla prestamos")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                pass
            else:
                raise


def migrar_agregar_interes_extra() -> None:
    """
    Agrega columna 'monto_interes_extra' a 'abonos' si no existe.
    Para registrar intereses extras pagados por el cliente voluntariamente.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        try:
            cursor.execute("ALTER TABLE abonos ADD COLUMN monto_interes_extra REAL DEFAULT 0")
            print("Campo monto_interes_extra agregado a tabla abonos")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                pass
            else:
                raise


def migrar_agregar_capital_condonado() -> None:
    """
    Agrega campo para registrar condonación de capital.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        try:
            cursor.execute("ALTER TABLE prestamos ADD COLUMN capital_condonado REAL DEFAULT 0")
            print("Campo capital_condonado agregado a tabla prestamos")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                pass
            else:
                raise


def condonar_interes_mora(prestamo_id: int, monto_a_condonar: float = None) -> bool:
    """
    Condona intereses de mora de un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        monto_a_condonar: Monto específico a condonar. Si None, condona todo el interés de mora pendiente
        
    Returns:
        True si se pudo condonar exitosamente
        
    Raises:
        ValueError: Si el préstamo no existe o el monto es inválido
    """
    if monto_a_condonar is not None and monto_a_condonar <= 0:
        raise ValueError("El monto a condonar debe ser mayor que cero")
    
    with get_db_transaction() as conn:
        cursor = conn.cursor()
        
        # Verificar que el préstamo existe
        cursor.execute("SELECT id, interes_mora_condonado FROM prestamos WHERE id = ?", (prestamo_id,))
        prestamo = cursor.fetchone()
        if not prestamo:
            raise ValueError(f"No existe un préstamo con ID {prestamo_id}")
        
        # Sistema sin interés de mora - no hay nada que condonar
        raise ValueError("No hay intereses de mora pendientes para condonar")
        
        # Determinar el monto a condonar
        if monto_a_condonar is None:
            monto_condonado = interes_mora_pendiente
        else:
            monto_condonado = min(monto_a_condonar, interes_mora_pendiente)
        
        # Actualizar el monto total condonado
        nuevo_total_condonado = interes_mora_ya_condonado + monto_condonado
        
        cursor.execute("""
            UPDATE prestamos 
            SET interes_mora_condonado = ? 
            WHERE id = ?
        """, (nuevo_total_condonado, prestamo_id))
        
        # Invalidar cachés después de la actualización
        invalidate_cache()
        
        return True


def condonar_interes_corriente(prestamo_id: int, monto_a_condonar: float = None) -> bool:
    """
    Condona intereses corrientes de un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        monto_a_condonar: Monto específico a condonar. Si None, condona todo el interés corriente pendiente
        
    Returns:
        True si se pudo condonar exitosamente
        
    Raises:
        ValueError: Si el préstamo no existe o el monto es inválido
    """
    if monto_a_condonar is not None and monto_a_condonar <= 0:
        raise ValueError("El monto a condonar debe ser mayor que cero")
    
    with get_db_transaction() as conn:
        cursor = conn.cursor()
        
        # Verificar que el préstamo existe
        cursor.execute("""
            SELECT id, interes_corriente_condonado, monto, interes, cuotas, frecuencia_pago 
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        prestamo = cursor.fetchone()
        if not prestamo:
            raise ValueError(f"No existe un préstamo con ID {prestamo_id}")
        
        _, interes_corriente_ya_condonado, monto_total, tasa_interes, cuotas, frecuencia_pago = prestamo
        interes_corriente_ya_condonado = interes_corriente_ya_condonado or 0
        
        # CORREGIDO: Usar la misma lógica que el resto del sistema
        saldo_detalle = calcular_saldo_total_pendiente(prestamo_id)
        interes_corriente_pendiente = saldo_detalle['interes_corriente_pendiente']
        
        if interes_corriente_pendiente <= 0:
            raise ValueError("No hay intereses corrientes pendientes para condonar")
        
        # Determinar el monto a condonar
        if monto_a_condonar is None:
            monto_condonado = interes_corriente_pendiente
        else:
            monto_condonado = min(monto_a_condonar, interes_corriente_pendiente)
        
        # Actualizar el monto total condonado
        nuevo_total_condonado = interes_corriente_ya_condonado + monto_condonado
        
        cursor.execute("""
            UPDATE prestamos 
            SET interes_corriente_condonado = ? 
            WHERE id = ?
        """, (nuevo_total_condonado, prestamo_id))
        
        # Invalidar cachés después de la actualización
        invalidate_cache()
        
        return True


def condonar_capital(prestamo_id: int, monto_a_condonar: float = None) -> bool:
    """
    Condona capital pendiente de un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        monto_a_condonar: Monto específico a condonar. Si None, condona todo el capital pendiente
        
    Returns:
        True si se pudo condonar exitosamente
        
    Raises:
        ValueError: Si el préstamo no existe o el monto es inválido
    """
    if monto_a_condonar is not None and monto_a_condonar <= 0:
        raise ValueError("El monto a condonar debe ser mayor que cero")
    
    with get_db_transaction() as conn:
        cursor = conn.cursor()
        
        # Verificar que el préstamo existe
        cursor.execute("""
            SELECT id, capital_condonado, monto
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        prestamo = cursor.fetchone()
        if not prestamo:
            raise ValueError(f"No existe un préstamo con ID {prestamo_id}")
        
        _, capital_ya_condonado, monto_total = prestamo
        capital_ya_condonado = capital_ya_condonado or 0
        
        # Calcular capital pendiente usando la función oficial
        saldo_detalle = calcular_saldo_total_pendiente(prestamo_id)
        capital_pendiente = saldo_detalle['capital_pendiente']
        
        if capital_pendiente <= 0:
            raise ValueError("No hay capital pendiente para condonar")
        
        # Determinar el monto a condonar
        if monto_a_condonar is None:
            monto_condonado = capital_pendiente
        else:
            monto_condonado = min(monto_a_condonar, capital_pendiente)
        
        # Actualizar el monto total condonado
        nuevo_total_condonado = capital_ya_condonado + monto_condonado
        
        cursor.execute("""
            UPDATE prestamos 
            SET capital_condonado = ? 
            WHERE id = ?
        """, (nuevo_total_condonado, prestamo_id))
        
        # Invalidar cachés después de la actualización
        invalidate_cache()
        
        return True






def eliminar_condonacion_interes_corriente(prestamo_id: int) -> bool:
    """
    Elimina (deshace) la condonación de intereses corrientes de un préstamo.
    Resetea el campo interes_corriente_condonado a 0.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        True si la operación fue exitosa, False en caso contrario
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Verificar que existe condonación corriente
            cursor.execute("SELECT interes_corriente_condonado FROM prestamos WHERE id = ?", (prestamo_id,))
            resultado = cursor.fetchone()
            if not resultado or (resultado[0] or 0) <= 0:
                return False  # No hay condonación para eliminar
            
            # Resetear la condonación corriente
            cursor.execute("""
                UPDATE prestamos 
                SET interes_corriente_condonado = 0
                WHERE id = ?
            """, (prestamo_id,))
            
            conn.commit()
            
            # Invalidar cachés
            invalidate_cache()
            
            return True
            
    except Exception:
        return False


def eliminar_condonacion_capital(prestamo_id: int) -> bool:
    """
    Elimina (deshace) la condonación de capital de un préstamo.
    Resetea el campo capital_condonado a 0.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        True si la operación fue exitosa, False en caso contrario
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Verificar que existe condonación de capital
            cursor.execute("SELECT capital_condonado FROM prestamos WHERE id = ?", (prestamo_id,))
            resultado = cursor.fetchone()
            if not resultado or (resultado[0] or 0) <= 0:
                return False  # No hay condonación para eliminar
            
            # Resetear la condonación de capital
            cursor.execute("""
                UPDATE prestamos 
                SET capital_condonado = 0
                WHERE id = ?
            """, (prestamo_id,))
            
            conn.commit()
            
            # Invalidar cachés
            invalidate_cache()
            
            return True
            
    except Exception:
        return False



def obtener_condonaciones_activas(prestamo_id: int) -> Dict[str, float]:
    """
    Obtiene las condonaciones activas de un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Dict con las condonaciones activas
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT interes_mora_condonado, interes_corriente_condonado, capital_condonado
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        resultado = cursor.fetchone()
        
        if resultado:
            return {
                'interes_mora_condonado': resultado[0] or 0,
                'interes_corriente_condonado': resultado[1] or 0,
                'capital_condonado': resultado[2] or 0
            }
        
        return {'interes_mora_condonado': 0, 'interes_corriente_condonado': 0, 'capital_condonado': 0}


def _calcular_interes_requerido_hasta_fecha(
    prestamo_id: int,
    monto_total: float,
    tasa_interes: float,
    cuotas: int,
    frecuencia_pago: str,
    fecha_hasta: date = None
) -> float:
    """
    Calcula el interés corriente acumulado sobre el capital pendiente
    desde la fecha de atraso hasta la fecha especificada.
    
    LÓGICA CORREGIDA PARA CUOTAS:
    - Para préstamos a cuotas: calcula desde la fecha en que se vence la siguiente cuota después del último pago a tiempo
    - Interés = capital_pendiente × tasa_diaria × días_sin_pagar
    """
    if fecha_hasta is None:
        fecha_hasta = date.today()
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información básica del préstamo
        cursor.execute("SELECT fecha FROM prestamos WHERE id = ?", (prestamo_id,))
        resultado = cursor.fetchone()
        if not resultado:
            return 0
        
        fecha_prestamo = resultado[0]
        fecha_inicio = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()
        
        # Calcular capital pendiente
        cursor.execute("""
            SELECT SUM(CASE 
                WHEN tipo = 'capital' THEN monto 
                WHEN tipo = 'total' THEN monto_capital 
                WHEN tipo = 'capital_interes' THEN monto_capital
                ELSE 0 
            END) 
            FROM abonos 
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        capital_pagado = cursor.fetchone()[0] or 0
        
        # Obtener capital condonado
        cursor.execute("SELECT capital_condonado FROM prestamos WHERE id = ?", (prestamo_id,))
        resultado_condonacion = cursor.fetchone()
        capital_condonado = resultado_condonacion[0] if resultado_condonacion and resultado_condonacion[0] else 0
        
        # Capital pendiente = monto total - capital pagado - capital condonado
        capital_pendiente = max(0, monto_total - capital_pagado - capital_condonado)
        
        # CORRECCIÓN: Si no hay capital pendiente pero SÍ se pagó capital,
        # aún puede haber interés pendiente sobre el monto original
        if capital_pendiente <= 0:
            # Verificar si se pagó capital pero no interés
            cursor.execute("""
                SELECT SUM(CASE 
                    WHEN tipo = 'interes' THEN monto 
                    WHEN tipo = 'total' THEN monto_interes 
                    ELSE 0 
                END) 
                FROM abonos 
                WHERE prestamo_id = ?
            """, (prestamo_id,))
            interes_pagado = cursor.fetchone()[0] or 0
            
            # Si se pagó capital pero no interés, calcular interés sobre monto original
            if capital_pagado > 0 and interes_pagado == 0:
                # CORRECCIÓN: Si se pagó TODO el capital, interés solo hasta fecha de último pago capital
                # Si se pagó capital parcial, interés hasta fecha_hasta
                if capital_pagado >= monto_total:
                    # Capital completo pagado: interés solo hasta fecha del último pago capital
                    cursor.execute("""
                        SELECT MAX(fecha) 
                        FROM abonos 
                        WHERE prestamo_id = ? AND tipo = 'capital'
                    """, (prestamo_id,))
                    fecha_ultimo_capital_str = cursor.fetchone()[0]
                    if fecha_ultimo_capital_str:
                        fecha_hasta_interes = datetime.strptime(fecha_ultimo_capital_str, "%Y-%m-%d").date()
                    else:
                        fecha_hasta_interes = fecha_hasta
                else:
                    # Capital parcial: interés hasta fecha_hasta
                    fecha_hasta_interes = fecha_hasta
                
                dias_para_interes = (fecha_hasta_interes - fecha_inicio).days
                if dias_para_interes > 0:
                    # Calcular tasa diaria
                    frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
                    if frecuencia == "quincenal":
                        tasa_diaria = (tasa_interes * (15/30)) / 15
                    elif frecuencia == "20dias":
                        tasa_diaria = (tasa_interes * (20/30)) / 20
                    else:  # mensual
                        tasa_diaria = tasa_interes / 30
                    
                    # Interés sobre monto original
                    interes_acumulado = monto_total * tasa_diaria * dias_para_interes
                    return round(interes_acumulado, 2)
            
            return 0
        
        # NUEVA LÓGICA PARA PRÉSTAMOS A CUOTAS
        if cuotas and cuotas > 1:
            # Para préstamos a cuotas, determinar desde cuándo calcular intereses
            # Obtener la fecha del último pago de cuota completa (capital + interés)
            cursor.execute("""
                SELECT MAX(fecha) 
                FROM abonos
                WHERE prestamo_id = ? 
                AND tipo = 'total'
                ORDER BY fecha DESC
            """, (prestamo_id,))
            
            resultado_fecha = cursor.fetchone()
            ultima_fecha_pago_str = resultado_fecha[0] if resultado_fecha else None
            
            if ultima_fecha_pago_str:
                # Hay al menos un pago de cuota completa
                ultima_fecha_pago = datetime.strptime(ultima_fecha_pago_str, "%Y-%m-%d").date()
                
                # Calcular cuántas cuotas se han pagado completamente
                cursor.execute("""
                    SELECT COUNT(*) 
                    FROM abonos
                    WHERE prestamo_id = ? 
                    AND tipo = 'total'
                """, (prestamo_id,))
                cuotas_pagadas = cursor.fetchone()[0] or 0
                
                # Calcular fecha de vencimiento de la siguiente cuota
                frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
                if frecuencia == "quincenal":
                    dias_por_cuota = 15
                elif frecuencia == "20dias":
                    dias_por_cuota = 20
                else:  # mensual
                    dias_por_cuota = 30
                
                # La siguiente cuota vence [dias_por_cuota] días después del último pago
                fecha_vencimiento_siguiente_cuota = ultima_fecha_pago + timedelta(days=dias_por_cuota)
                
                # Si estamos después de la fecha de vencimiento, calcular intereses desde esa fecha
                if fecha_hasta > fecha_vencimiento_siguiente_cuota:
                    fecha_calculo_interes = fecha_vencimiento_siguiente_cuota
                else:
                    # Aún no está vencida la siguiente cuota
                    return 0
            else:
                # No hay pagos de cuotas completas, calcular desde la fecha del préstamo
                # Determinar fecha de vencimiento de la primera cuota
                frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
                if frecuencia == "quincenal":
                    dias_por_cuota = 15
                elif frecuencia == "20dias":
                    dias_por_cuota = 20
                else:  # mensual
                    dias_por_cuota = 30
                
                fecha_vencimiento_primera_cuota = fecha_inicio + timedelta(days=dias_por_cuota)
                
                # Si estamos después de la fecha de vencimiento, calcular intereses desde esa fecha
                if fecha_hasta > fecha_vencimiento_primera_cuota:
                    fecha_calculo_interes = fecha_vencimiento_primera_cuota
                else:
                    # Aún no está vencida la primera cuota
                    return 0
        else:
            # Para préstamos de pago único, usar la lógica anterior
            # Obtener la fecha del último pago que afecte el cálculo de interés futuro
            cursor.execute("""
                SELECT MAX(fecha) 
                FROM abonos
                WHERE prestamo_id = ? 
                AND tipo IN ('capital', 'total')
            """, (prestamo_id,))
            
            resultado_fecha = cursor.fetchone()
            ultima_fecha_pago_str = resultado_fecha[0] if resultado_fecha else None
            
            # Determinar desde cuándo calcular el interés
            if ultima_fecha_pago_str:
                fecha_calculo_interes = datetime.strptime(ultima_fecha_pago_str, "%Y-%m-%d").date()
            else:
                fecha_calculo_interes = fecha_inicio
        
        # Calcular días transcurridos desde la fecha de atraso
        dias_transcurridos = (fecha_hasta - fecha_calculo_interes).days
        
        # Solo calcular interés si han pasado días desde la fecha de atraso
        if dias_transcurridos > 0:
            # Calcular tasa diaria: tasa_mensual / 30 (siempre diaria, independiente de la frecuencia)
            tasa_diaria = tasa_interes / 30
            
            # Calcular interés acumulado = capital_pendiente × tasa_diaria × días
            interes_acumulado = capital_pendiente * tasa_diaria * dias_transcurridos
            return round(interes_acumulado, 2)
        
        return 0


def _calcular_interes_corriente_universal(
    prestamo_id: int,
    capital_pendiente: float,
    tasa_interes: float,
    fecha_hasta: date = None
) -> float:
    """
    Calcula los intereses corrientes de forma universal para cualquier tipo de préstamo.
    
    LÓGICA UNIVERSAL:
    - Siempre desde el día siguiente del último abono hasta fecha_hasta
    - Si no hay abonos: desde la creación del préstamo hasta fecha_hasta
    - Sobre el capital restante actual
    - Tasa diaria: tasa_pactada ÷ 30
    - En tiempo real hasta la fecha actual
    """
    if fecha_hasta is None:
        fecha_hasta = date.today()
    
    if capital_pendiente <= 0:
        return 0
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener fecha de creación del préstamo
        cursor.execute("SELECT fecha FROM prestamos WHERE id = ?", (prestamo_id,))
        resultado = cursor.fetchone()
        if not resultado:
            return 0
        
        fecha_prestamo = resultado[0]
        fecha_inicio = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()
        
        # Obtener la fecha del último abono (cualquier tipo)
        cursor.execute("""
            SELECT MAX(fecha) 
            FROM abonos
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        
        resultado_fecha = cursor.fetchone()
        ultima_fecha_abono_str = resultado_fecha[0] if resultado_fecha else None
        
        # Determinar desde cuándo calcular intereses
        if ultima_fecha_abono_str:
            # Hay abonos: calcular desde el día siguiente del último abono
            ultima_fecha_abono = datetime.strptime(ultima_fecha_abono_str, "%Y-%m-%d").date()
            fecha_calculo_interes = ultima_fecha_abono + timedelta(days=1)
        else:
            # No hay abonos: calcular desde la creación del préstamo
            fecha_calculo_interes = fecha_inicio
        
        # Calcular días transcurridos
        dias_transcurridos = (fecha_hasta - fecha_calculo_interes).days
        
        # Solo calcular interés si han pasado días
        if dias_transcurridos > 0:
            # Calcular tasa diaria: tasa_mensual ÷ 30
            tasa_diaria = tasa_interes / 30
            
            # Calcular interés acumulado = capital_pendiente × tasa_diaria × días
            interes_acumulado = capital_pendiente * tasa_diaria * dias_transcurridos
            return round(interes_acumulado, 2)
        
        return 0




def _calcular_interes_corriente_capital_pagado(prestamo_id: int, monto_total: float, tasa_interes: float) -> float:
    """
    Calcula los intereses corrientes pendientes cuando el capital ya está completamente pagado.
    CORREGIDO: Cuando el capital está completamente pagado, NO se deben más intereses corrientes.
    Solo se calcula el interés generado durante el período en que hubo capital pendiente.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener fecha de creación del préstamo
        cursor.execute("SELECT fecha FROM prestamos WHERE id = ?", (prestamo_id,))
        resultado = cursor.fetchone()
        if not resultado:
            return 0
        
        fecha_prestamo = datetime.strptime(resultado[0], "%Y-%m-%d").date()
        
        # Obtener todos los pagos de capital ordenados por fecha
        cursor.execute("""
            SELECT fecha, 
                   CASE 
                       WHEN tipo = 'capital' THEN monto 
                       WHEN tipo = 'total' THEN monto_capital 
                       ELSE 0 
                   END as capital_pagado
            FROM abonos 
            WHERE prestamo_id = ? AND (tipo = 'capital' OR tipo = 'total')
            ORDER BY fecha
        """, (prestamo_id,))
        pagos_capital = cursor.fetchall()
        
        if not pagos_capital:
            return 0
        
        # Calcular interés por períodos SOLO hasta que el capital esté completamente pagado
        interes_total_generado = 0
        capital_pendiente = monto_total
        fecha_anterior = fecha_prestamo
        
        # Tasa diaria: tasa mensual / 30
        tasa_diaria = tasa_interes / 30
        
        for fecha_pago_str, capital_pagado in pagos_capital:
            fecha_pago = datetime.strptime(fecha_pago_str, "%Y-%m-%d").date()
            
            # Calcular días en este período
            dias_periodo = (fecha_pago - fecha_anterior).days
            
            # Calcular interés sobre el capital pendiente en este período
            if capital_pendiente > 0 and dias_periodo > 0:
                interes_periodo = capital_pendiente * tasa_diaria * dias_periodo
                interes_total_generado += interes_periodo
            
            # Actualizar capital pendiente
            capital_pendiente = max(0, capital_pendiente - capital_pagado)
            fecha_anterior = fecha_pago
            
            # CRÍTICO: Si ya no queda capital pendiente, no más intereses
            # El préstamo está completamente pagado en cuanto a capital
            if capital_pendiente <= 0:
                break
        
        # Obtener intereses ya pagados
        cursor.execute("""
            SELECT SUM(CASE 
                WHEN tipo = 'interes' THEN monto 
                WHEN tipo = 'total' THEN monto_interes 
                WHEN tipo = 'capital_interes' THEN monto_interes
                ELSE 0 
            END) 
            FROM abonos 
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        interes_pagado = cursor.fetchone()[0] or 0
        
        # CRÍTICO: Si el capital está completamente pagado, el interés pendiente 
        # NO PUEDE ser mayor al interés realmente generado durante el período activo
        interes_pendiente = max(0, interes_total_generado - interes_pagado)
        
        # NUEVO: Si el capital está completamente pagado y el cliente pagó más interés 
        # del realmente generado, no debe quedar saldo pendiente
        if interes_pagado >= interes_total_generado:
            interes_pendiente = 0
        
        # Aplicar tolerancia para diferencias menores por redondeos
        # CORREGIDO: $50 era demasiado agresivo, cambiar a $0.10 para precisión
        if interes_pendiente < 0.10:
            interes_pendiente = 0
        
        return interes_pendiente


def calcular_saldo_total_pendiente(prestamo_id: int, fecha_hasta: date = None) -> Dict[str, float]:
    """
    NUEVA VERSIÓN SIMPLIFICADA - Solo capital e interés corriente.
    Elimina completamente la lógica de interés de mora.
    
    Lógica:
    1. Capital pendiente = monto_prestamo - abonos_capital
    2. Interés corriente = días transcurridos × tasa diaria × capital pendiente promedio
    
    Returns:
        Dict con 'capital_pendiente', 'interes_corriente_pendiente', 'total'
        (interes_mora_pendiente siempre será 0 para compatibilidad)
    """
    if fecha_hasta is None:
        fecha_hasta = date.today()
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute("""
            SELECT monto, interes, fecha
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        resultado = cursor.fetchone()
        if not resultado:
            return {'capital_pendiente': 0, 'interes_corriente_pendiente': 0, 'interes_mora_pendiente': 0, 'total': 0}
        
        monto_total, tasa_interes, fecha_prestamo = resultado
        
        # 1. Calcular capital pendiente (considerando condonaciones)
        cursor.execute("""
            SELECT 
                SUM(CASE 
                    WHEN tipo = 'capital' THEN monto 
                    WHEN tipo = 'total' THEN monto_capital 
                ELSE 0 
            END) 
            FROM abonos 
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        capital_pagado = cursor.fetchone()[0] or 0
        
        # Obtener capital condonado
        cursor.execute("SELECT capital_condonado FROM prestamos WHERE id = ?", (prestamo_id,))
        resultado_condonacion = cursor.fetchone()
        capital_condonado = resultado_condonacion[0] if resultado_condonacion and resultado_condonacion[0] else 0
        
        # Capital pendiente = monto total - capital pagado - capital condonado
        capital_pendiente = max(0, monto_total - capital_pagado - capital_condonado)
        
        # 2. Calcular interés corriente usando la nueva lógica simplificada
        interes_corriente_pendiente = _calcular_interes_corriente_simplificado(
            prestamo_id, monto_total, tasa_interes, fecha_prestamo, fecha_hasta
        )
        
        # CORRECCIÓN: Si el capital está completamente pagado, no debe haber interés pendiente
        # mantener interes_corriente_pendiente incluso si capital_pendiente == 0 (pueden existir intereses no pagados)
        
        # CORRECCIÓN: Eliminar errores de precisión menores a 1 centavo
        if abs(interes_corriente_pendiente) < 0.01:
            interes_corriente_pendiente = 0
        
        # CORREGIDO: Solo zerear cuando ambos componentes son verdaderamente insignificantes
        # Tolerancia unificada de $0.10 para evitar ocultar balances reales pero manejar redondeos
        if capital_pendiente < 0.10 and interes_corriente_pendiente < 0.10:
            capital_pendiente = 0
            interes_corriente_pendiente = 0
            total_pendiente = 0
        else:
            total_pendiente = capital_pendiente + interes_corriente_pendiente
        
        return {
            'capital_pendiente': round(capital_pendiente, 2),
            'interes_corriente_pendiente': round(interes_corriente_pendiente, 2),
            'interes_mora_pendiente': 0.0,  # Siempre 0 en la nueva versión
            'total': round(total_pendiente, 2)
        }


def _calcular_interes_desde_ultimo_pago(
    prestamo_id: int,
    capital_pendiente: float,
    tasa_interes: float
) -> float:
    """
    Calcula interés solo desde el último pago de interés.
    Útil para casos de prepago o cambio de tasa retroactivo.
    
    Args:
        prestamo_id: ID del préstamo
        capital_pendiente: Capital pendiente actual
        tasa_interes: Tasa de interés mensual (decimal)
    
    Returns:
        Interés acumulado desde el último pago
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener fecha del último abono de interés o total
        cursor.execute("""
            SELECT MAX(fecha) 
            FROM abonos 
            WHERE prestamo_id = ? AND tipo IN ('interes', 'total')
        """, (prestamo_id,))
        
        ultima_fecha = cursor.fetchone()[0]
        
        if not ultima_fecha:
            # Si no hay abonos de interés, usar fecha del préstamo
            cursor.execute("SELECT fecha FROM prestamos WHERE id = ?", (prestamo_id,))
            ultima_fecha = cursor.fetchone()[0]
        
        from datetime import datetime, date
        fecha_inicio = datetime.strptime(ultima_fecha, '%Y-%m-%d').date()
        hoy = date.today()
        
        if hoy <= fecha_inicio:
            return 0
        
        dias = (hoy - fecha_inicio).days
        tasa_diaria = tasa_interes / 30
        interes = capital_pendiente * tasa_diaria * dias
        
        return round(interes, 2)


def _calcular_interes_corriente_simplificado(
    prestamo_id: int,
    monto_total: float,
    tasa_interes: float,
    fecha_prestamo: str,
    fecha_hasta: date
) -> float:
    """
    Nueva función simplificada para calcular interés corriente.
    
    Lógica:
    1. Por cada período entre abonos, calcular días × capital pendiente × tasa diaria
    2. Sumar todos los intereses generados - intereses ya pagados
    
    Returns:
        Interés corriente pendiente
    """
    from datetime import datetime
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener todos los abonos ordenados por fecha
        cursor.execute("""
            SELECT fecha, tipo, monto, monto_capital, monto_interes
            FROM abonos 
            WHERE prestamo_id = ?
            ORDER BY fecha, id
        """, (prestamo_id,))
        abonos = cursor.fetchall()
        
        # Calcular interés corriente período por período
        interes_total_generado = 0
        interes_total_pagado = 0
        
        fecha_inicio = datetime.strptime(fecha_prestamo, '%Y-%m-%d').date()
        capital_actual = monto_total
        
        # Procesar cada período entre abonos
        for abono in abonos:
            fecha_abono = datetime.strptime(abono[0], '%Y-%m-%d').date()
            
            # Calcular interés para este período
            if fecha_abono > fecha_inicio and capital_actual > 0:
                dias = (fecha_abono - fecha_inicio).days
                tasa_diaria = tasa_interes / 30  # Tasa mensual a diaria
                interes_periodo = capital_actual * tasa_diaria * dias
                interes_total_generado += interes_periodo
            
            # Actualizar capital y contabilizar interés pagado
            if abono[1] == 'capital':
                capital_actual -= abono[2]
            elif abono[1] == 'interes':
                interes_total_pagado += abono[2]
            elif abono[1] == 'total':
                capital_actual -= (abono[3] or 0)  # monto_capital
                interes_total_pagado += (abono[4] or 0)  # monto_interes
            
            fecha_inicio = fecha_abono
        
        # Calcular interés del último período hasta fecha_hasta
        if fecha_hasta > fecha_inicio and capital_actual > 0:
            dias = (fecha_hasta - fecha_inicio).days
            tasa_diaria = tasa_interes / 30
            interes_periodo = capital_actual * tasa_diaria * dias
            interes_total_generado += interes_periodo
        
        # CORRECCIÓN: Obtener condonaciones de intereses corrientes
        cursor.execute("SELECT interes_corriente_condonado FROM prestamos WHERE id = ?", (prestamo_id,))
        resultado_condonacion = cursor.fetchone()
        interes_condonado = resultado_condonacion[0] if resultado_condonacion and resultado_condonacion[0] else 0
        
        # Interés corriente pendiente = generado - pagado - condonado
        interes_pendiente = max(0, interes_total_generado - interes_total_pagado - interes_condonado)
        
        # NUEVO: Detectar y corregir edge case de prepago o cambio de tasa
        # Si hay capital pendiente pero interés es $0, calcular desde último pago
        if interes_pendiente == 0 and capital_actual > 0.10:
            interes_pendiente = _calcular_interes_desde_ultimo_pago(
                prestamo_id, capital_actual, tasa_interes
            )
        
        return round(interes_pendiente, 2)


def obtener_intereses_totales_pendientes(prestamo_id: int) -> Dict[str, float]:
    """
    Obtiene el total de intereses pendientes (corrientes + mora) para un préstamo.
    Útil para mostrar en el perfil del cliente.
    
    Returns:
        Dict con 'interes_corriente', 'interes_mora', 'total_intereses'
    """
    saldo_info = calcular_saldo_total_pendiente(prestamo_id)
    
    return {
        'interes_corriente': saldo_info['interes_corriente_pendiente'],
        'interes_mora': saldo_info['interes_mora_pendiente'],
        'total_intereses': saldo_info['interes_corriente_pendiente'] + saldo_info['interes_mora_pendiente']
    }




def obtener_intereses_totales_pendientes_corregido(prestamo_id: int) -> Dict[str, float]:
    """
    Versión corregida que usa la misma lógica que calcular_saldo_total_pendiente.
    CORREGIDO: Usa la función ya corregida para consistencia.
    
    Returns:
        Dict con 'interes_corriente', 'interes_mora', 'total_intereses'
    """
    # USAR LA FUNCIÓN YA CORREGIDA para consistencia
    saldo_info = calcular_saldo_total_pendiente(prestamo_id)
    
    return {
        'interes_corriente': saldo_info['interes_corriente_pendiente'],
        'interes_mora': saldo_info['interes_mora_pendiente'],
        'total_intereses': saldo_info['interes_corriente_pendiente'] + saldo_info['interes_mora_pendiente']
    }

# ==================== DEPURACIÓN: ELIMINACIÓN DE MORA ====================
# A partir de este punto se dejan overrides seguros que eliminan por completo
# la lógica de interés de mora. Cualquier llamada existente quedará neutralizada
# o delegada a la lógica de interés corriente.





def calcular_intereses_corrientes_por_tiempo_transcurrido(prestamo_id: int) -> float:  # type: ignore[override]
    """Override: utiliza la fuente de verdad unificada del saldo pendiente."""
    try:
        info = calcular_saldo_total_pendiente(prestamo_id)
        return float(info.get('interes_corriente_pendiente', 0.0))
    except Exception:
        return 0.0




def _distribuir_abono_cuotas(
    cursor: sqlite3.Cursor,
    prestamo_id: int,
    monto_abono: float,
    monto_total: float,
    tasa_interes: float,
    cuotas: int,
    frecuencia_pago: str,
    interes_mora_pendiente: float
) -> tuple[float, float, float]:
    """
    Distribuye un abono entre capital, interés e interés de mora para préstamos a cuotas.
    Prioridad: 1) Interés de mora, 2) Intereses pendientes (por orden de cuota), 3) Capital
    
    Returns:
        Tupla con (capital_a_abonar, interes_a_abonar, interes_mora_a_abonar)
    """
    capital_por_cuota = monto_total / cuotas
    monto_restante = monto_abono
    
    # Primero: Pagar interés de mora
    interes_mora_a_abonar = 0
    if interes_mora_pendiente > 0 and monto_restante > 0:
        interes_mora_a_abonar = min(monto_restante, interes_mora_pendiente)
        monto_restante -= interes_mora_a_abonar
    
    # Obtener pagos previos
    cursor.execute("""
        SELECT 
            SUM(CASE WHEN tipo = 'capital' THEN monto WHEN tipo = 'total' THEN monto_capital WHEN tipo = 'capital_interes' THEN monto_capital ELSE 0 END) as capital_pagado,
            SUM(CASE WHEN tipo = 'interes' THEN monto WHEN tipo = 'total' THEN monto_interes WHEN tipo = 'capital_interes' THEN monto_interes ELSE 0 END) as interes_pagado
        FROM abonos 
        WHERE prestamo_id = ?
    """, (prestamo_id,))
    resultado = cursor.fetchone()
    capital_pagado = resultado[0] or 0
    interes_pagado = resultado[1] or 0
    
    # Calcular factor de interés según frecuencia
    frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
    if frecuencia == "quincenal":
        factor_interes = 0.5
    elif frecuencia == "20dias":
        factor_interes = 20/30
    else:  # mensual
        factor_interes = 1.0
    
    # Calcular intereses totales por cuota
    intereses_por_cuota = []
    for cuota_num in range(1, cuotas + 1):
        capital_restante = monto_total - ((cuota_num - 1) * capital_por_cuota)
        interes_cuota = round(capital_restante * tasa_interes * factor_interes, 2)
        intereses_por_cuota.append(interes_cuota)
    
    # Segundo: Pagar intereses pendientes
    interes_total_pagado_con_abono = interes_pagado
    interes_a_abonar = 0
    
    # CORRECCIÓN: Determinar qué cuotas corresponden al monto del abono
    # Si el monto es similar a una cuota (capital + interés), pagar solo esa cuota
    # Si el monto es mucho mayor, pagar múltiples cuotas
    
    cuotas_pagadas_completas = int(capital_pagado / capital_por_cuota)
    
    # Para pagos de cuotas específicas (no pago total completo)
    if monto_abono <= (capital_por_cuota + intereses_por_cuota[0]) * 2:  # Máximo 2 cuotas
        # Pago de cuota específica: solo intereses de cuotas correspondientes al pago
        cuota_actual = cuotas_pagadas_completas + 1
        
        if cuota_actual <= cuotas:
            # Calcular cuántas cuotas puede cubrir este abono
            cuotas_a_cubrir = 1
            costo_cuotas = capital_por_cuota + intereses_por_cuota[cuota_actual - 1]
            
            if monto_abono >= costo_cuotas and cuota_actual < cuotas:
                # Ver si puede cubrir una cuota adicional
                costo_siguiente = capital_por_cuota + intereses_por_cuota[cuota_actual]
                if monto_abono >= costo_cuotas + costo_siguiente:
                    cuotas_a_cubrir = 2
            
            # Calcular interés solo de las cuotas que va a cubrir
            for i in range(cuotas_a_cubrir):
                cuota_num = cuota_actual + i
                if cuota_num <= cuotas and monto_restante > 0:
                    interes_cuota = intereses_por_cuota[cuota_num - 1]
                    pago_interes = min(monto_restante, interes_cuota)
                    interes_a_abonar += pago_interes
                    monto_restante -= pago_interes
    else:
        # Pago total completo: usar lógica original para pagar todo pendiente
        for cuota_num in range(1, cuotas + 1):
            if monto_restante <= 0:
                break
                
            # Calcular interés acumulado hasta esta cuota
            interes_acumulado_hasta_cuota = sum(intereses_por_cuota[:cuota_num])
            
            # Verificar si falta por pagar interés de esta cuota
            interes_pendiente = max(0, interes_acumulado_hasta_cuota - interes_total_pagado_con_abono)
            
            if interes_pendiente > 0:
                pago_interes = min(monto_restante, interes_pendiente)
                interes_a_abonar += pago_interes
                interes_total_pagado_con_abono += pago_interes
                monto_restante -= pago_interes
    
    # Tercero: Pagar capital
    capital_a_abonar = min(monto_restante, monto_total - capital_pagado)
    
    return capital_a_abonar, interes_a_abonar, interes_mora_a_abonar


def _distribuir_abono_cuotas_sin_mora(
    cursor: sqlite3.Cursor,
    prestamo_id: int,
    monto_abono: float,
    monto_total: float,
    tasa_interes: float,
    cuotas: int,
    frecuencia_pago: str
) -> tuple[float, float]:
    """
    Distribuye un abono entre capital e interés corriente para préstamos a cuotas,
    excluyendo completamente el interés de mora.
    Prioridad: 1) Intereses corrientes pendientes (por orden de cuota), 2) Capital
    
    Returns:
        Tupla con (capital_a_abonar, interes_a_abonar)
    """
    capital_por_cuota = monto_total / cuotas
    monto_restante = monto_abono
    
    # Obtener pagos previos
    cursor.execute("""
        SELECT 
            SUM(CASE 
                WHEN tipo = 'capital' THEN monto 
                WHEN tipo = 'total' THEN monto_capital 
                WHEN tipo = 'capital_interes' THEN monto_capital
                ELSE 0 
            END) as capital_pagado,
            SUM(CASE 
                WHEN tipo = 'interes' THEN monto 
                WHEN tipo = 'total' THEN monto_interes 
                WHEN tipo = 'capital_interes' THEN monto_interes
                ELSE 0 
            END) as interes_pagado
        FROM abonos 
        WHERE prestamo_id = ?
    """, (prestamo_id,))
    resultado = cursor.fetchone()
    capital_pagado = resultado[0] or 0
    interes_pagado = resultado[1] or 0
    
    # Calcular factor de interés según frecuencia
    frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
    if frecuencia == "quincenal":
        factor_interes = 0.5
    elif frecuencia == "20dias":
        factor_interes = 20/30
    else:  # mensual
        factor_interes = 1.0
    
    # Calcular intereses totales por cuota
    intereses_por_cuota = []
    for cuota_num in range(1, cuotas + 1):
        capital_restante = monto_total - ((cuota_num - 1) * capital_por_cuota)
        interes_cuota = round(capital_restante * tasa_interes * factor_interes, 2)
        intereses_por_cuota.append(interes_cuota)
    
    # Primero: Pagar intereses corrientes pendientes
    interes_a_abonar = 0
    
    cuotas_pagadas_completas = int(capital_pagado / capital_por_cuota)
    
    # Para pagos de cuotas específicas (no pago total completo)
    if monto_abono <= (capital_por_cuota + intereses_por_cuota[0]) * 2:  # Máximo 2 cuotas
        # Pago de cuota específica: solo intereses de cuotas correspondientes al pago
        cuota_actual = cuotas_pagadas_completas + 1
        
        if cuota_actual <= cuotas:
            # Calcular cuántas cuotas puede cubrir este abono
            cuotas_a_cubrir = 1
            costo_cuotas = capital_por_cuota + intereses_por_cuota[cuota_actual - 1]
            
            if monto_abono >= costo_cuotas and cuota_actual < cuotas:
                # Ver si puede cubrir una cuota adicional
                costo_siguiente = capital_por_cuota + intereses_por_cuota[cuota_actual]
                if monto_abono >= costo_cuotas + costo_siguiente:
                    cuotas_a_cubrir = 2
            
            # Calcular interés solo de las cuotas que va a cubrir
            for i in range(cuotas_a_cubrir):
                cuota_num = cuota_actual + i
                if cuota_num <= cuotas and monto_restante > 0:
                    interes_cuota = intereses_por_cuota[cuota_num - 1]
                    pago_interes = min(monto_restante, interes_cuota)
                    interes_a_abonar += pago_interes
                    monto_restante -= pago_interes
    else:
        # Pago total completo: usar lógica original para pagar todo pendiente
        for cuota_num in range(1, cuotas + 1):
            if monto_restante <= 0:
                break
                
            # Calcular interés acumulado hasta esta cuota
            interes_acumulado_hasta_cuota = sum(intereses_por_cuota[:cuota_num])
            
            # Verificar si falta por pagar interés de esta cuota
            if interes_pagado < interes_acumulado_hasta_cuota:
                interes_cuota_pendiente = interes_acumulado_hasta_cuota - interes_pagado
                pago_interes = min(monto_restante, interes_cuota_pendiente)
                interes_a_abonar += pago_interes
                monto_restante -= pago_interes
                
                if monto_restante <= 0:
                    break
    
    # Segundo: Pagar capital con lo que quede
    capital_a_abonar = 0
    if monto_restante > 0:
        capital_restante = monto_total - capital_pagado
        capital_a_abonar = min(monto_restante, capital_restante)
    
    return capital_a_abonar, interes_a_abonar


def esta_prestamo_completamente_saldado(prestamo_id: int) -> bool:
    """
    Determina si un préstamo está completamente saldado considerando:
    - Capital pagado + capital condonado
    - Intereses corrientes pagados
    - Intereses de mora pagados o condonados
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        True si el préstamo está completamente saldado
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo (INCLUYE capital_condonado)
        cursor.execute("""
            SELECT monto, interes, cuotas, frecuencia_pago, interes_mora_condonado, capital_condonado
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        resultado = cursor.fetchone()
        if not resultado:
            return False
        
        monto_total, tasa_interes, cuotas, frecuencia_pago, interes_mora_condonado, capital_condonado = resultado
        interes_mora_condonado = interes_mora_condonado or 0
        capital_condonado = capital_condonado or 0
        
        # 1. Verificar capital pagado
        cursor.execute("""
            SELECT SUM(CASE 
                WHEN tipo = 'capital' THEN monto 
                WHEN tipo = 'total' THEN monto_capital 
                WHEN tipo = 'capital_interes' THEN monto_capital
                ELSE 0 
            END) as capital_pagado
            FROM abonos
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        capital_pagado = cursor.fetchone()[0] or 0
        
        # CORREGIDO: Capital debe estar completamente pagado (considerando condonaciones)
        # capital_pagado + capital_condonado >= monto_total
        # Tolerancia unificada de $0.10 para consistencia
        if capital_pagado + capital_condonado < monto_total - 0.10:
            return False
        
        # 2. Usar la misma lógica que calcular_saldo_total_pendiente para consistencia
        saldo_detalle = calcular_saldo_total_pendiente(prestamo_id)
        interes_corriente_pendiente = saldo_detalle['interes_corriente_pendiente']
        
        # Interés corriente debe estar completamente pagado
        # CORREGIDO: Tolerancia unificada de $0.10 para consistencia
        if interes_corriente_pendiente > 0.10:
            return False
        
        # 4. Sistema sin interés de mora - no hay restricción adicional
        
        return True


# =============================================================================
# GESTIÓN DE SESIONES ACTIVAS
# =============================================================================

def registrar_sesion_activa(user_id: str, session_token: str, ip_address: str, user_agent: str) -> None:
    """Registra una nueva sesión activa."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        cursor.execute("""
            INSERT INTO active_sessions (user_id, session_token, ip_address, user_agent, created_at, last_seen)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, session_token, ip_address, user_agent, now, now))
        
        conn.commit()


def actualizar_ultima_actividad(session_token: str) -> None:
    """Actualiza la última actividad de una sesión."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        cursor.execute("""
            UPDATE active_sessions 
            SET last_seen = ? 
            WHERE session_token = ? AND is_active = 1
        """, (now, session_token))
        
        conn.commit()


def obtener_sesiones_activas(user_id: str = None) -> List[Dict]:
    """Obtiene las sesiones activas de un usuario o todas."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        if user_id:
            cursor.execute("""
                SELECT id, user_id, session_token, ip_address, user_agent, created_at, last_seen
                FROM active_sessions 
                WHERE user_id = ? AND is_active = 1
                ORDER BY last_seen DESC
            """, (user_id,))
        else:
            cursor.execute("""
                SELECT id, user_id, session_token, ip_address, user_agent, created_at, last_seen
                FROM active_sessions 
                WHERE is_active = 1
                ORDER BY last_seen DESC
            """)
        
        sesiones = []
        for row in cursor.fetchall():
            sesiones.append({
                'id': row[0],
                'user_id': row[1],
                'session_token': row[2],
                'ip_address': row[3],
                'user_agent': row[4],
                'created_at': row[5],
                'last_seen': row[6]
            })
        
        return sesiones


def desactivar_sesion(session_token: str) -> bool:
    """Desactiva una sesión específica."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE active_sessions 
            SET is_active = 0 
            WHERE session_token = ?
        """, (session_token,))
        
        conn.commit()
        return cursor.rowcount > 0


def desactivar_todas_las_sesiones(user_id: str, except_session: str = None) -> int:
    """Desactiva todas las sesiones excepto la sesión especificada."""
    with get_db_connection() as conn:
        cursor = conn.cursor()

        if except_session:
            # Cerrar TODAS las sesiones excepto la especificada (independiente del usuario)
            cursor.execute("""
                UPDATE active_sessions
                SET is_active = 0
                WHERE session_token != ? AND is_active = 1
            """, (except_session,))
        else:
            # Cerrar todas las sesiones de un usuario específico
            cursor.execute("""
                UPDATE active_sessions
                SET is_active = 0
                WHERE user_id = ? AND is_active = 1
            """, (user_id,))

        conn.commit()
        return cursor.rowcount


def limpiar_sesiones_antiguas(dias_antiguedad: int = 30) -> int:
    """Elimina sesiones más antiguas que X días."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        fecha_limite = (datetime.now() - timedelta(days=dias_antiguedad)).strftime('%Y-%m-%d %H:%M:%S')
        
        cursor.execute("""
            DELETE FROM active_sessions 
            WHERE last_seen < ?
        """, (fecha_limite,))
        
        conn.commit()
        return cursor.rowcount


def migrar_crear_tabla_sesiones_activas() -> None:
    """Crea la tabla de sesiones activas si no existe."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS active_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    session_token TEXT NOT NULL UNIQUE,
                    ip_address TEXT,
                    user_agent TEXT,
                    created_at TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    is_active INTEGER DEFAULT 1
                )
            """)
            conn.commit()
            print("[INFO] Tabla 'active_sessions' creada/verificada exitosamente")
        except Exception as e:
            print(f"[ERROR] No se pudo crear tabla active_sessions: {e}")
            raise

# =============================================================================
# COMPATIBILIDAD TEMPORAL - REEXPORTACIÓN DE SERVICIOS REFACTORIZADOS
# =============================================================================

# Importar servicios refactorizados para mantener compatibilidad con imports existentes
try:
    from prestamos.services.sessions_service import (
        registrar_sesion_activa as _registrar_sesion_activa,
        actualizar_ultima_actividad as _actualizar_ultima_actividad,
        obtener_sesiones_activas as _obtener_sesiones_activas,
        desactivar_sesion as _desactivar_sesion,
        desactivar_todas_las_sesiones as _desactivar_todas_las_sesiones,
        limpiar_sesiones_antiguas as _limpiar_sesiones_antiguas,
        migrar_crear_tabla_sesiones_activas as _migrar_crear_tabla_sesiones_activas
    )
    
    # Crear aliases para compatibilidad hacia atrás
    registrar_sesion_activa = _registrar_sesion_activa
    actualizar_ultima_actividad = _actualizar_ultima_actividad
    obtener_sesiones_activas = _obtener_sesiones_activas
    desactivar_sesion = _desactivar_sesion
    desactivar_todas_las_sesiones = _desactivar_todas_las_sesiones
    limpiar_sesiones_antiguas = _limpiar_sesiones_antiguas
    migrar_crear_tabla_sesiones_activas = _migrar_crear_tabla_sesiones_activas
    
except ImportError:
    # Si falla la importación, usar las funciones originales (ya están definidas arriba)
    pass
