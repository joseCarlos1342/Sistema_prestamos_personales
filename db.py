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
    """Conexión SQLite con manejo automático de recursos."""
    conn = None
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        yield conn
    finally:
        if conn:
            conn.close()


@contextmanager
def get_db_transaction() -> ContextManager[sqlite3.Connection]:
    """Transacción SQLite con commit/rollback automático."""
    conn = None
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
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
    Elimina un préstamo de la base de datos.
    
    Args:
        prestamo_id: ID del préstamo a eliminar
        
    Returns:
        True si se eliminó correctamente, False si no se encontró
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM prestamos WHERE id = ?", (prestamo_id,))
        conn.commit()
        return cursor.rowcount > 0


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
    Obtiene la lista de todos los préstamos.
    
    Returns:
        Lista de tuplas con información de préstamos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM prestamos ORDER BY fecha DESC")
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
        
        # Obtener todos los préstamos
        cursor.execute("SELECT * FROM prestamos ORDER BY fecha DESC")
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


def listar_prestamos_por_cliente(nombre_cliente: str) -> List[Tuple]:
    """
    Obtiene la lista de préstamos de un cliente específico.
    
    Args:
        nombre_cliente: Nombre del cliente a buscar
        
    Returns:
        Lista de tuplas con información de préstamos
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM prestamos WHERE lower(nombre_cliente) = lower(?) ORDER BY fecha DESC", 
            (nombre_cliente,)
        )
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
    
    # CORRECCIÓN: Obtener interés de mora hasta la fecha del abono, no hasta hoy
    fecha_abono = datetime.strptime(fecha, "%Y-%m-%d").date()
    interes_mora_actual = obtener_interes_mora_hasta_fecha(prestamo_id, fecha_abono)
    
    # Obtener intereses de mora ya pagados
    cursor.execute("""
        SELECT SUM(monto_interes_mora) 
        FROM abonos 
        WHERE prestamo_id = ? AND monto_interes_mora IS NOT NULL
    """, (prestamo_id,))
    interes_mora_pagado = cursor.fetchone()[0] or 0
    
    # Calcular interés de mora pendiente
    interes_mora_pendiente = max(0, interes_mora_actual - interes_mora_pagado)
    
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
    
    # Crear observaciones detalladas
    detalles = f"Capital: ${capital_a_abonar:.2f}, Interés corriente: ${interes_a_abonar:.2f}"
    detalles += f" ({dias_transcurridos} días x {tasa_interes*100:.1f}% mensual)"
    
    if observaciones:
        observaciones_completas = f"{observaciones} ({detalles})"
    else:
        observaciones_completas = detalles
    
    # Registrar el abono
    cursor.execute("""
        INSERT INTO abonos (prestamo_id, monto, fecha, observaciones, tipo, monto_capital, monto_interes)
        VALUES (?, ?, ?, ?, 'total', ?, ?)
    """, (prestamo_id, monto, fecha, observaciones_completas, capital_a_abonar, interes_a_abonar))
    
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
        """, (prestamo_id,))
        return cursor.fetchall()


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
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Saldo pendiente total
    """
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
    
    Esta función optimiza el rendimiento cuando se necesitan múltiples saldos,
    eliminando el problema N+1 de obtener_saldo_pendiente individual.
    
    Args:
        prestamo_ids: Lista de IDs de préstamos
        
    Returns:
        Diccionario con prestamo_id -> saldo_pendiente
    """
    if not prestamo_ids:
        return {}
    
    saldos = {}
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información de todos los préstamos
        placeholders = ",".join("?" * len(prestamo_ids))
        cursor.execute(f"""
            SELECT id, monto, interes, cuotas, fecha, frecuencia_pago
            FROM prestamos 
            WHERE id IN ({placeholders})
        """, prestamo_ids)
        
        prestamos_info = {row[0]: row[1:] for row in cursor.fetchall()}
        
        # Obtener abonos agrupados por préstamo
        cursor.execute(f"""
            SELECT 
                prestamo_id,
                SUM(CASE 
                    WHEN tipo = 'capital' THEN monto 
                    WHEN tipo = 'total' THEN COALESCE(monto_capital, 0)
                    ELSE 0 
                END) as total_capital,
                SUM(CASE 
                    WHEN tipo = 'interes' THEN monto 
                    WHEN tipo = 'total' THEN COALESCE(monto_interes, 0)
                    ELSE 0 
                END) as total_interes,
                MAX(fecha) as ultima_fecha
            FROM abonos
            WHERE prestamo_id IN ({placeholders})
            GROUP BY prestamo_id
        """, prestamo_ids)
        
        abonos_info = {row[0]: row[1:] for row in cursor.fetchall()}
        
        # Calcular saldo para cada préstamo
        hoy = date.today()
        
        for prestamo_id in prestamo_ids:
            if prestamo_id not in prestamos_info:
                saldos[prestamo_id] = 0
                continue
                
            monto_total, tasa_interes, cuotas, fecha_inicio, frecuencia_pago = prestamos_info[prestamo_id]
            
            # Obtener datos de abonos
            if prestamo_id in abonos_info:
                total_pagado_capital, total_pagado_interes, ultima_fecha_pago = abonos_info[prestamo_id]
                total_pagado_capital = total_pagado_capital or 0
                total_pagado_interes = total_pagado_interes or 0
            else:
                total_pagado_capital = 0
                total_pagado_interes = 0
                ultima_fecha_pago = None
            
            # Capital pendiente
            capital_pendiente = max(0, monto_total - total_pagado_capital)
            
            if capital_pendiente <= 0.01:
                saldos[prestamo_id] = 0
                continue
            
            # Calcular interés simplificado (lógica básica para rendimiento)
            frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
            
            if frecuencia == "mensual":
                tasa_periodo = tasa_interes
                dias_periodo = 30
            elif frecuencia == "quincenal":
                tasa_periodo = tasa_interes * (15/30)
                dias_periodo = 15
            elif frecuencia == "20dias":
                tasa_periodo = tasa_interes * (20/30)
                dias_periodo = 20
            else:
                tasa_periodo = tasa_interes
                dias_periodo = 30
            
            # Fecha desde la cual calcular interés
            if ultima_fecha_pago:
                fecha_calculo = datetime.strptime(ultima_fecha_pago, "%Y-%m-%d").date()
            else:
                fecha_calculo = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
            
            # Calcular períodos transcurridos
            dias_transcurridos = (hoy - fecha_calculo).days
            if dias_transcurridos <= 0:
                interes_acumulado = 0
            else:
                periodos_transcurridos = dias_transcurridos / dias_periodo
                
                if cuotas and cuotas > 0:
                    # Con cuotas: interés sobre capital de cuota
                    capital_cuota = monto_total / cuotas
                    interes_acumulado = capital_cuota * tasa_periodo * periodos_transcurridos
                else:
                    # Sin cuotas: interés sobre capital pendiente
                    interes_acumulado = capital_pendiente * tasa_periodo * periodos_transcurridos
            
            saldo_total = capital_pendiente + max(0, interes_acumulado - total_pagado_interes)
            saldos[prestamo_id] = round(saldo_total, 2)
    
    return saldos


def obtener_saldo_pendiente_detallado(prestamo_id: int) -> Dict[str, Any]:
    """
    Versión detallada que devuelve el desglose del saldo pendiente.
    Útil para debugging y mostrar información detallada al usuario.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Diccionario con el desglose completo del saldo
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute("""
            SELECT monto, interes, cuotas, fecha, frecuencia_pago, nombre_cliente
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        
        resultado = cursor.fetchone()
        if resultado is None:
            return {
                "capital_pendiente": 0,
                "interes_acumulado": 0,
                "saldo_total": 0,
                "dias_transcurridos": 0,
                "estado": "No encontrado",
                "cliente": "N/A"
            }

        monto_total, tasa_interes, cuotas, fecha_inicio, frecuencia_pago, nombre_cliente = resultado
        fecha_inicio_dt = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
        hoy = date.today()
        
        # Obtener totales abonados
        cursor.execute("""
            SELECT 
                SUM(CASE 
                    WHEN tipo = 'capital' THEN monto 
                    WHEN tipo = 'total' THEN COALESCE(monto_capital, 0)
                    ELSE 0 
                END) as total_capital,
                SUM(CASE 
                    WHEN tipo = 'interes' THEN monto 
                    WHEN tipo = 'total' THEN COALESCE(monto_interes, 0)
                    ELSE 0 
                END) as total_interes,
                MAX(fecha) as ultima_fecha_pago,
                COUNT(*) as total_pagos
            FROM abonos
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        
        resultado_abonos = cursor.fetchone()
        total_pagado_capital = resultado_abonos[0] or 0
        total_pagado_interes = resultado_abonos[1] or 0
        ultima_fecha_pago_str = resultado_abonos[2]
        total_pagos = resultado_abonos[3] or 0
        
        # Capital pendiente
        capital_pendiente = max(0, monto_total - total_pagado_capital)
        
        # Calcular interés acumulado usando la función principal
        saldo_total = obtener_saldo_pendiente(prestamo_id)
        interes_acumulado = saldo_total - capital_pendiente
        
        # Calcular días transcurridos desde el último pago
        if ultima_fecha_pago_str:
            ultima_fecha = datetime.strptime(ultima_fecha_pago_str, "%Y-%m-%d").date()
            dias_desde_ultimo_pago = (hoy - ultima_fecha).days
            dias_totales = (hoy - fecha_inicio_dt).days
        else:
            dias_desde_ultimo_pago = (hoy - fecha_inicio_dt).days
            dias_totales = dias_desde_ultimo_pago
        
        # Determinar frecuencia y período
        frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
        if frecuencia == "mensual":
            dias_periodo = 30
            tasa_periodo = tasa_interes
        elif frecuencia == "quincenal":
            dias_periodo = 15
            tasa_periodo = tasa_interes * (15/30)
        elif frecuencia == "20dias":
            dias_periodo = 20
            tasa_periodo = tasa_interes * (20/30)
        else:
            dias_periodo = 30
            tasa_periodo = tasa_interes
        
        # Determinar estado
        if capital_pendiente <= 0.01:
            estado = "Pagado"
        elif fecha_inicio_dt > hoy:
            estado = "Futuro"
        elif dias_desde_ultimo_pago > dias_periodo:
            estado = "En mora"
        else:
            estado = "Al día"
        
        # Información de cuotas si aplica
        info_cuotas = {}
        if cuotas and cuotas > 1:
            capital_por_cuota = monto_total / cuotas
            cuotas_pagadas = int(total_pagado_capital / capital_por_cuota)
            capital_pagado_cuota_actual = total_pagado_capital - (cuotas_pagadas * capital_por_cuota)
            
            info_cuotas = {
                "es_cuotas": True,
                "cuotas_totales": cuotas,
                "cuotas_pagadas": cuotas_pagadas,
                "cuota_actual": cuotas_pagadas + 1 if cuotas_pagadas < cuotas else cuotas,
                "capital_por_cuota": round(capital_por_cuota, 2),
                "capital_pagado_cuota_actual": round(capital_pagado_cuota_actual, 2),
                "capital_pendiente_cuota_actual": round(capital_por_cuota - capital_pagado_cuota_actual, 2) if capital_pagado_cuota_actual > 0 else round(capital_por_cuota, 2)
            }
        else:
            info_cuotas = {
                "es_cuotas": False,
                "cuotas_totales": 1
            }
        
        return {
            "prestamo_id": prestamo_id,
            "cliente": nombre_cliente,
            "monto_original": round(monto_total, 2),
            "capital_pendiente": round(capital_pendiente, 2),
            "interes_acumulado": round(interes_acumulado, 2),
            "saldo_total": round(saldo_total, 2),
            "total_pagado_capital": round(total_pagado_capital, 2),
            "total_pagado_interes": round(total_pagado_interes, 2),
            "total_pagos": total_pagos,
            "dias_desde_ultimo_pago": dias_desde_ultimo_pago,
            "dias_totales": dias_totales,
            "ultima_fecha_pago": ultima_fecha_pago_str or "Sin pagos",
            "fecha_prestamo": fecha_inicio,
            "estado": estado,
            "tasa_interes": round(tasa_interes * 100, 2),
            "frecuencia": frecuencia_pago,
            "dias_periodo": dias_periodo,
            **info_cuotas
        }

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


def calcular_interes_mora(
    prestamo_id: int, 
    ultima_fecha_abono: date, 
    fecha_actual: date, 
    monto_prestamo: float, 
    tasa_interes: float, 
    frecuencia_pago: str
) -> float:
    """
    Calcula el interés en mora para un préstamo usando cálculo por períodos específicos.
    
    Args:
        prestamo_id: ID del préstamo
        ultima_fecha_abono: Última fecha de abono registrada
        fecha_actual: Fecha actual
        monto_prestamo: Monto original del préstamo
        tasa_interes: Tasa de interés en formato decimal
        frecuencia_pago: Frecuencia de pago (mensual, quincenal, 20dias)
        
    Returns:
        Monto del interés en mora
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute("SELECT cuotas, fecha_vencimiento, fecha FROM prestamos WHERE id = ?", (prestamo_id,))
        prestamo_info = cursor.fetchone()
        cuotas, fecha_vencimiento_personalizada, fecha_prestamo = prestamo_info
        
        if not cuotas or cuotas <= 1:
            # Para préstamos de pago único, usar la lógica anterior
            if ultima_fecha_abono is None:
                ultima_fecha_abono = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()
            
            frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
            if frecuencia == "mensual":
                dias_periodo = 30
            elif frecuencia == "quincenal":
                dias_periodo = 15
            elif frecuencia == "20dias":
                dias_periodo = 20
            else:
                dias_periodo = 30
            
            if fecha_vencimiento_personalizada and ultima_fecha_abono == datetime.strptime(fecha_prestamo, "%Y-%m-%d").date():
                proxima_fecha_pago = datetime.strptime(fecha_vencimiento_personalizada, "%Y-%m-%d").date()
            else:
                if frecuencia == "mensual":
                    proxima_fecha_pago = ultima_fecha_abono + relativedelta(months=1)
                elif frecuencia == "quincenal":
                    proxima_fecha_pago = ultima_fecha_abono + timedelta(days=15)
                elif frecuencia == "20dias":
                    proxima_fecha_pago = ultima_fecha_abono + timedelta(days=20)
                else:
                    proxima_fecha_pago = ultima_fecha_abono + relativedelta(months=1)
            
            if fecha_actual > proxima_fecha_pago:
                dias_mora = (fecha_actual - proxima_fecha_pago).days
                # La tasa de interés siempre es mensual, se prorratea según la frecuencia
                tasa_periodo = tasa_interes * (dias_periodo / 30)
                tasa_diaria = tasa_periodo / dias_periodo
                capital_en_mora = _calcular_capital_en_mora(prestamo_id, fecha_actual)
                interes_mora = round(capital_en_mora * tasa_diaria * dias_mora, 2)
                return interes_mora
            return 0
        
        # Para préstamos a cuotas: calcular mora por períodos específicos
        return _calcular_interes_mora_por_periodos(prestamo_id, fecha_actual, monto_prestamo, tasa_interes, frecuencia_pago)


def _calcular_interes_mora_por_periodos(
    prestamo_id: int, 
    fecha_actual: date, 
    monto_prestamo: float, 
    tasa_interes: float, 
    frecuencia_pago: str
) -> float:
    """
    Calcula el interés de mora por períodos acumulativos para préstamos a cuotas.
    Cada período de mora se calcula solo sobre las cuotas que estaban vencidas en ese momento.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute("SELECT cuotas, fecha, fecha_vencimiento FROM prestamos WHERE id = ?", (prestamo_id,))
        resultado = cursor.fetchone()
        cuotas, fecha_prestamo, fecha_vencimiento_personalizada = resultado
        
        # Si no hay cuotas o es pago único, no aplicar este cálculo
        if not cuotas or cuotas <= 1:
            return 0
        
        # Obtener capital pagado total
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
        capital_pagado_total = cursor.fetchone()[0] or 0
        
        # Validar para evitar división por cero
        if cuotas <= 0 or monto_prestamo <= 0:
            return 0
            
        capital_por_cuota = monto_prestamo / cuotas
        cuotas_capital_pagadas = int(capital_pagado_total / capital_por_cuota) if capital_por_cuota > 0 else 0
        
        # Determinar frecuencia y tasa diaria
        frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
        if frecuencia == "mensual":
            dias_periodo = 30
        elif frecuencia == "quincenal":
            dias_periodo = 15
        elif frecuencia == "20dias":
            dias_periodo = 20
        else:
            dias_periodo = 30
        
        # La tasa de interés siempre es mensual, se prorratea según la frecuencia
        tasa_periodo = tasa_interes * (dias_periodo / 30)  # Prorratea la tasa mensual
        tasa_diaria = tasa_periodo / dias_periodo  # Tasa diaria para esa frecuencia
        fecha_inicio = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()
        
        # Crear lista de fechas de vencimiento de cuotas impagadas
        cuotas_vencidas = []
        for cuota_num in range(1, cuotas + 1):
            if cuota_num > cuotas_capital_pagadas:
                # Calcular fecha de vencimiento de esta cuota
                if cuota_num == 1 and fecha_vencimiento_personalizada:
                    fecha_venc_cuota = datetime.strptime(fecha_vencimiento_personalizada, "%Y-%m-%d").date()
                else:
                    if frecuencia == "mensual":
                        fecha_venc_cuota = fecha_inicio + relativedelta(months=cuota_num)
                    elif frecuencia == "quincenal":
                        fecha_venc_cuota = fecha_inicio + timedelta(days=15 * cuota_num)
                    elif frecuencia == "20dias":
                        fecha_venc_cuota = fecha_inicio + timedelta(days=20 * cuota_num)
                    else:
                        fecha_venc_cuota = fecha_inicio + relativedelta(months=cuota_num)
                
                # Determinar el capital en mora de esta cuota
                if cuota_num == cuotas_capital_pagadas + 1:
                    # Cuota parcialmente pagada
                    capital_pagado_cuota = capital_pagado_total - (cuotas_capital_pagadas * capital_por_cuota)
                    capital_mora_cuota = capital_por_cuota - capital_pagado_cuota
                else:
                    # Cuota completamente impaga
                    capital_mora_cuota = capital_por_cuota
                
                if capital_mora_cuota > 0 and fecha_actual > fecha_venc_cuota:
                    cuotas_vencidas.append({
                        'cuota': cuota_num,
                        'fecha_vencimiento': fecha_venc_cuota,
                        'capital_mora': capital_mora_cuota
                    })
        
        if not cuotas_vencidas:
            return 0
        
        # Ordenar por fecha de vencimiento
        cuotas_vencidas.sort(key=lambda x: x['fecha_vencimiento'])
        
        # Calcular mora por períodos acumulativos correctamente
        interes_mora_total = 0
        
        # Crear períodos basados en fechas de vencimiento
        fechas_importantes = [cuota['fecha_vencimiento'] for cuota in cuotas_vencidas] + [fecha_actual]
        fechas_importantes = sorted(set(fechas_importantes))  # Eliminar duplicados y ordenar
        
        # Para cada período entre fechas importantes
        for i in range(len(fechas_importantes) - 1):
            fecha_inicio_periodo = fechas_importantes[i]
            fecha_fin_periodo = fechas_importantes[i + 1]
            dias_periodo = (fecha_fin_periodo - fecha_inicio_periodo).days
            
            if dias_periodo > 0:
                # Calcular cuánto capital está en mora durante este período
                capital_en_mora_periodo = 0
                for cuota in cuotas_vencidas:
                    # Si esta cuota ya estaba vencida al inicio del período
                    if cuota['fecha_vencimiento'] <= fecha_inicio_periodo:
                        capital_en_mora_periodo += cuota['capital_mora']
                
                # Calcular interés de mora para este período
                if capital_en_mora_periodo > 0:
                    interes_periodo = capital_en_mora_periodo * tasa_diaria * dias_periodo
                    interes_mora_total += interes_periodo
        
        return round(interes_mora_total, 2)


def obtener_interes_mora_hasta_fecha(prestamo_id: int, fecha_hasta: date) -> float:
    """
    Obtiene el monto de interés en mora para un préstamo hasta una fecha específica.
    
    Args:
        prestamo_id: ID del préstamo
        fecha_hasta: Fecha hasta la cual calcular la mora
        
    Returns:
        Monto del interés en mora hasta la fecha especificada
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute(
            "SELECT monto, interes, fecha, frecuencia_pago FROM prestamos WHERE id = ?", 
            (prestamo_id,)
        )
        resultado = cursor.fetchone()
        if resultado is None:
            return 0

        monto_total, tasa_interes, fecha_inicio, frecuencia_pago = resultado
        
        # Obtener la última fecha de abono QUE PAGÓ MORA
        # Los abonos tipo 'capital_interes' NO deben afectar el cálculo de mora base
        cursor.execute("""
            SELECT MAX(fecha) FROM abonos 
            WHERE prestamo_id = ? 
            AND (tipo = 'total' OR tipo = 'interes_mora' OR monto_interes_mora IS NOT NULL)
        """, (prestamo_id,))
        ultima_fecha_mora_str = cursor.fetchone()[0]
        
        # Si no hay abonos que pagaron mora, usar la fecha del préstamo
        if ultima_fecha_mora_str is None:
            ultima_fecha = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
        else:
            ultima_fecha = datetime.strptime(ultima_fecha_mora_str, "%Y-%m-%d").date()
        
        # Obtener capital restante considerando todos los abonos hasta la fecha
        cursor.execute("""
            SELECT SUM(CASE 
                WHEN tipo = 'capital' THEN monto 
                WHEN tipo = 'total' THEN monto_capital 
                WHEN tipo = 'capital_interes' THEN monto_capital
                ELSE 0 
            END) 
            FROM abonos 
            WHERE prestamo_id = ? AND fecha <= ?
        """, (prestamo_id, fecha_hasta.strftime('%Y-%m-%d')))
        capital_abonado = cursor.fetchone()[0] or 0
        
        # El capital base para mora debe considerar abonos hasta la fecha específica
        capital_base = monto_total - capital_abonado
        
        # Calcular interés en mora hasta la fecha especificada
        interes_mora_total = calcular_interes_mora(
            prestamo_id, ultima_fecha, fecha_hasta, max(capital_base, 0), 
            tasa_interes, frecuencia_pago
        )
        
        # Obtener intereses de mora ya pagados
        cursor.execute("""
            SELECT SUM(monto_interes_mora) 
            FROM abonos 
            WHERE prestamo_id = ? AND monto_interes_mora IS NOT NULL
        """, (prestamo_id,))
        interes_mora_pagado = cursor.fetchone()[0] or 0
        
        # Retornar el interés de mora pendiente hasta la fecha
        return max(0, interes_mora_total - interes_mora_pagado)


def obtener_interes_mora(prestamo_id: int) -> float:
    """
    Obtiene únicamente el monto de interés en mora para un préstamo específico.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Monto del interés en mora
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute(
            "SELECT monto, interes, fecha, frecuencia_pago FROM prestamos WHERE id = ?", 
            (prestamo_id,)
        )
        resultado = cursor.fetchone()
        if resultado is None:
            return 0

        monto_total, tasa_interes, fecha_inicio, frecuencia_pago = resultado
        
        # Obtener la última fecha de abono QUE PAGÓ MORA
        # Los abonos tipo 'capital_interes' NO deben afectar el cálculo de mora base
        cursor.execute("""
            SELECT MAX(fecha) FROM abonos 
            WHERE prestamo_id = ? 
            AND (tipo = 'total' OR tipo = 'interes_mora' OR monto_interes_mora IS NOT NULL)
        """, (prestamo_id,))
        ultima_fecha_mora_str = cursor.fetchone()[0]
        
        # Si no hay abonos que pagaron mora, usar la fecha del préstamo
        if ultima_fecha_mora_str is None:
            ultima_fecha = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
        else:
            ultima_fecha = datetime.strptime(ultima_fecha_mora_str, "%Y-%m-%d").date()
        
        # Obtener capital restante considerando todos los abonos hasta hoy
        hoy = date.today()
        cursor.execute("""
            SELECT SUM(CASE 
                WHEN tipo = 'capital' THEN monto 
                WHEN tipo = 'total' THEN monto_capital 
                WHEN tipo = 'capital_interes' THEN monto_capital
                ELSE 0 
            END) 
            FROM abonos 
            WHERE prestamo_id = ? AND fecha <= ?
        """, (prestamo_id, hoy.strftime('%Y-%m-%d')))
        capital_abonado = cursor.fetchone()[0] or 0
        
        # El capital base para mora debe considerar abonos hasta hoy
        capital_base = monto_total - capital_abonado
        
        # Calcular interés en mora total
        interes_mora_total = calcular_interes_mora(
            prestamo_id, ultima_fecha, hoy, max(capital_base, 0), 
            tasa_interes, frecuencia_pago
        )
        
        # Obtener intereses de mora ya pagados
        cursor.execute("""
            SELECT SUM(monto_interes_mora) 
            FROM abonos 
            WHERE prestamo_id = ? AND monto_interes_mora IS NOT NULL
        """, (prestamo_id,))
        interes_mora_pagado = cursor.fetchone()[0] or 0
        
        # Obtener condonaciones de interés de mora
        cursor.execute("SELECT interes_mora_condonado FROM prestamos WHERE id = ?", (prestamo_id,))
        interes_mora_condonado = cursor.fetchone()[0] or 0
        
        # Retornar interés pendiente
        return max(0, interes_mora_total - interes_mora_pagado - interes_mora_condonado)


def calcular_dias_mora(prestamo_id: int) -> int:
    """
    Calcula los días de mora para un préstamo específico.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Número de días en mora (0 si no hay mora)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute(
            "SELECT fecha, frecuencia_pago FROM prestamos WHERE id = ?", 
            (prestamo_id,)
        )
        resultado = cursor.fetchone()
        if resultado is None:
            return 0

        fecha_inicio, frecuencia_pago = resultado
        
        # Obtener la última fecha de abono
        cursor.execute(
            "SELECT MAX(fecha) FROM abonos WHERE prestamo_id = ?", 
            (prestamo_id,)
        )
        ultima_fecha_str = cursor.fetchone()[0]
        
        # Si no hay abonos, usar la fecha del préstamo
        if ultima_fecha_str is None:
            ultima_fecha = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
        else:
            ultima_fecha = datetime.strptime(ultima_fecha_str, "%Y-%m-%d").date()
        
        # Calcular próxima fecha de pago según frecuencia
        frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
        if frecuencia == "mensual":
            proxima_fecha_pago = ultima_fecha + relativedelta(months=1)
        elif frecuencia == "quincenal":
            proxima_fecha_pago = ultima_fecha + timedelta(days=15)
        elif frecuencia == "20dias":
            proxima_fecha_pago = ultima_fecha + timedelta(days=20)
        else:
            proxima_fecha_pago = ultima_fecha + relativedelta(months=1)
        
        # Verificar si hay mora
        hoy = date.today()
        if hoy > proxima_fecha_pago:
            return (hoy - proxima_fecha_pago).days
        
        # No hay mora
        return 0


def obtener_info_mora_cliente(nombre_cliente: str) -> List[Dict[str, Any]]:
    """
    Obtiene información de préstamos en mora para un cliente específico.
    
    Args:
        nombre_cliente: Nombre del cliente
        
    Returns:
        Lista de diccionarios con información de préstamos en mora
    """
    prestamos_en_mora = []
    
    # Obtener todos los préstamos del cliente
    prestamos = listar_prestamos_por_cliente(nombre_cliente)
    
    for p in prestamos:
        prestamo_id = p[0]
        # Verificar si tiene saldo pendiente
        saldo = obtener_saldo_pendiente(prestamo_id)
        if saldo > 0:
            # Verificar si tiene mora
            interes_mora = obtener_interes_mora(prestamo_id)
            if interes_mora > 0:
                dias_mora = calcular_dias_mora(prestamo_id)
                
                # Determinar si es préstamo a cuotas
                es_cuotas = p[6] and p[6] > 1
                
                # Mejorar la lógica para determinar la cuota actual
                if es_cuotas:
                    with get_db_connection() as conn:
                        cursor = conn.cursor()
                        # Obtener capital por cuota
                        capital_cuota = p[2] / p[6]
                        
                        # Obtener abonos a capital ordenados por fecha
                        cursor.execute(
                            "SELECT fecha, monto FROM abonos WHERE prestamo_id = ? AND tipo = 'capital' ORDER BY fecha", 
                            (prestamo_id,)
                        )
                        abonos_capital = cursor.fetchall()
                        
                        # Calcular total abonado
                        total_abonado = sum(monto for _, monto in abonos_capital)
                        
                        # Calcular cuota actual de manera más precisa
                        cuotas_completas = int(total_abonado / capital_cuota)
                        cuota_actual = cuotas_completas + 1  # La siguiente cuota después de las pagadas
                    
                    # Agregar información de cuota a los datos de mora
                    prestamos_en_mora.append({
                        "id": prestamo_id,
                        "monto": p[2],
                        "fecha": p[4],
                        "interes_mora": interes_mora,
                        "dias_mora": dias_mora,
                        "es_cuotas": True,
                        "cuota_actual": cuota_actual,
                        "total_cuotas": p[6],
                        "capital_cuota": capital_cuota
                    })
                else:
                    # Si no es a cuotas, añadir la información estándar
                    prestamos_en_mora.append({
                        "id": prestamo_id,
                        "monto": p[2],
                        "fecha": p[4],
                        "interes_mora": interes_mora,
                        "dias_mora": dias_mora,
                        "es_cuotas": False
                    })
    
    return prestamos_en_mora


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

        # Obtener abonos a capital (incluidos los que son parte de abonos totales)
        cursor.execute("""
            SELECT SUM(CASE 
                WHEN tipo = 'capital' THEN monto 
                WHEN tipo = 'total' THEN monto_capital 
                WHEN tipo = 'capital_interes' THEN monto_capital
                ELSE 0 
            END) as total_pagado
            FROM abonos
            WHERE prestamo_id = ?
        """, (prestamo_id,))
        total_pagado_result = cursor.fetchone()
        total_pagado = total_pagado_result[0] if total_pagado_result[0] is not None else 0
        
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
            
            # Determinar si esta cuota ya está pagada
            # Si el préstamo está completamente pagado, TODAS las cuotas deben marcarse como pagadas
            if esta_pagado:
                estado = "Pagada"
            else:
                # Si no está totalmente pagado, verificar si se ha cubierto esta cuota específica
                estado = "Pagada" if total_pagado >= capital_acumulado_cuota else "Pendiente"
            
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
    Calcula las ganancias totales por intereses (corrientes y mora).
    
    Returns:
        Suma de todos los intereses cobrados
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT SUM(monto) 
            FROM abonos 
            WHERE tipo IN ('interes', 'interes_mora')
        """)
        total = cursor.fetchone()[0] or 0
    
    return total


def obtener_ganancias_mensuales() -> List[Tuple[str, float]]:
    """
    Obtiene las ganancias agrupadas por mes.
    
    Returns:
        Lista de tuplas (mes, monto)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT strftime('%Y-%m', fecha) AS mes, SUM(monto)
            FROM abonos
            WHERE tipo IN ('interes', 'interes_mora')
            GROUP BY mes
            ORDER BY mes DESC
        """)
        resultados = cursor.fetchall()
    
    return resultados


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
    
    return resultado


# ==================== ALERTAS Y VENCIMIENTOS ====================

def obtener_alertas() -> List[Tuple[int, str, str, int]]:
    """
    Retorna préstamos con pagos próximos (0-3 días).
    
    Returns:
        Lista de tuplas (id, cliente, fecha_pago, dias_restantes)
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
            if 0 <= dias <= 3 and obtener_saldo_pendiente(pid) > 0:
                alertas.append((pid, cliente, proximo.strftime("%Y-%m-%d"), dias))
                
    return alertas


def obtener_alertas_vencidas() -> List[Tuple[int, str, str, int]]:
    """
    Retorna préstamos con pagos vencidos (fecha pasada y saldo > 0).
    
    Returns:
        Lista de tuplas (id, cliente, fecha_vencimiento, dias_vencidos)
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
            if dias_vencido > 0 and obtener_saldo_pendiente(pid) > 0:
                vencidos.append((pid, cliente, proximo.strftime("%Y-%m-%d"), dias_vencido))
                
    return vencidos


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


def calcular_nivel_riesgo(prestamo_id: int) -> Tuple[str, float, str]:
    """
    Calcula el nivel de riesgo de un préstamo basado en múltiples factores.
    
    Args:
        prestamo_id: ID del préstamo a evaluar
        
    Returns:
        Tupla con (nivel_riesgo, probabilidad_impago, razon)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Umbrales fijos
        UMBRAL_RIESGO_BAJO = 15
        UMBRAL_RIESGO_MEDIO = 30
        UMBRAL_RIESGO_ALTO = 45
        
        # Factores de riesgo y pesos
        PESO_DIAS_MORA = 0.5        # 50% del riesgo
        PESO_HISTORIAL = 0.2         # 20% del riesgo
        PESO_PAGOS_PARCIALES = 0.15  # 15% del riesgo
        PESO_PRESTAMOS_MULTIPLES = 0.15  # 15% del riesgo
        
        # Obtener días de mora actual
        dias_mora = calcular_dias_mora(prestamo_id)
        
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
        
        # 1. Factor: Días de mora (50% del peso total)
        factor_mora = 0.0
        if dias_mora <= 0:
            factor_mora = 0.0
        elif dias_mora < UMBRAL_RIESGO_BAJO:  # < 15 días
            factor_mora = dias_mora / UMBRAL_RIESGO_ALTO  # Normalizado a escala 0-1
            razones.append(f"Retraso de {dias_mora} días")
        elif dias_mora < UMBRAL_RIESGO_MEDIO:  # 15-29 días
            factor_mora = 0.5 + (dias_mora - UMBRAL_RIESGO_BAJO) / (UMBRAL_RIESGO_ALTO - UMBRAL_RIESGO_BAJO) * 0.3
            razones.append(f"Retraso significativo de {dias_mora} días")
        else:  # >= 30 días
            factor_mora = 0.8 + (min(dias_mora, UMBRAL_RIESGO_ALTO) - UMBRAL_RIESGO_MEDIO) / (UMBRAL_RIESGO_ALTO - UMBRAL_RIESGO_MEDIO) * 0.2
            razones.append(f"Retraso grave de {dias_mora} días")
            
        puntuacion_riesgo += factor_mora * PESO_DIAS_MORA
        
        # 2. Factor: Historial de pagos (20% del peso total)
        # Obtener historial de abonos
        cursor.execute("SELECT fecha, monto FROM abonos WHERE prestamo_id = ? ORDER BY fecha", (prestamo_id,))
        abonos = cursor.fetchall()
        
        factor_historial = 0.0
        if len(abonos) >= 2:
            retrasos_previos = 0
            pagos_totales = len(abonos)
            fecha_ant = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
            
            for fecha_str, _ in abonos:
                fecha_actual = datetime.strptime(fecha_str, "%Y-%m-%d").date()
                proxima_esperada = calcular_proxima_fecha_pago(fecha_ant, frecuencia)
                
                if fecha_actual > proxima_esperada:
                    retrasos_previos += 1
                
                fecha_ant = fecha_actual
            
            # Porcentaje de pagos retrasados
            porcentaje_retrasos = retrasos_previos / pagos_totales
            factor_historial = porcentaje_retrasos
            
            if porcentaje_retrasos > 0.3:  # Más del 30% de pagos retrasados
                razones.append(f"{retrasos_previos} pagos tardíos de {pagos_totales} totales ({porcentaje_retrasos:.0%})")
        
        puntuacion_riesgo += factor_historial * PESO_HISTORIAL
        
        # 3. Factor: Pagos parciales (15% del peso total)
        factor_pagos_parciales = 0.0
        if cuotas and cuotas > 1:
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
            elif frecuencia == "20dias":
                dias_transcurridos = (hoy - fecha_inicio_dt).days
                cuotas_esperadas = min(cuotas, dias_transcurridos // 20 + 1)
            else:
                meses_transcurridos = (hoy.year - fecha_inicio_dt.year) * 12 + (hoy.month - fecha_inicio_dt.month)
                cuotas_esperadas = min(cuotas, meses_transcurridos + 1)
            
            capital_esperado = capital_por_cuota * cuotas_esperadas
            
            if capital_esperado > 0 and cuotas_esperadas > 1:
                porcentaje_pagado = abonos_a_capital / capital_esperado
                factor_pagos_parciales = max(0, 1 - porcentaje_pagado)  # 0% pagado = 1.0, 100% pagado = 0.0
                
                if porcentaje_pagado < 0.8:  # Menos del 80% pagado
                    razones.append(f"Pagos parciales ({porcentaje_pagado:.0%} de lo esperado)")
        
        puntuacion_riesgo += factor_pagos_parciales * PESO_PAGOS_PARCIALES
        
        # 4. Factor: Préstamos múltiples activos (15% del peso total)
        factor_prestamos_multiples = 0.0
        
        # Contar préstamos activos del mismo cliente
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
            # Escala: 2 préstamos = 0.3, 3+ préstamos = 0.7+
            factor_prestamos_multiples = min(1.0, (num_prestamos_activos - 1) * 0.3)
            razones.append(f"Cliente con {num_prestamos_activos} préstamos activos")
        
        puntuacion_riesgo += factor_prestamos_multiples * PESO_PRESTAMOS_MULTIPLES
        
        # Determinar nivel de riesgo basado en días de mora y puntuación
        if dias_mora >= UMBRAL_RIESGO_ALTO:  # >= 45 días
            nivel_riesgo = "ALTO"
        elif dias_mora >= UMBRAL_RIESGO_MEDIO:  # >= 30 días
            nivel_riesgo = "MEDIO"
        elif dias_mora >= UMBRAL_RIESGO_BAJO:  # >= 15 días
            nivel_riesgo = "BAJO"
        else:
            # Si no hay mora significativa, basarse en puntuación
            if puntuacion_riesgo >= 0.7:
                nivel_riesgo = "ALTO"
            elif puntuacion_riesgo >= 0.3:
                nivel_riesgo = "MEDIO"
            elif puntuacion_riesgo > 0.1:
                nivel_riesgo = "BAJO"
            else:
                nivel_riesgo = "BAJO"
        
        # Si no hay razones específicas
        if not razones:
            if puntuacion_riesgo > 0:
                razones.append("Factores combinados de riesgo")
            else:
                razones.append("Sin factores de riesgo detectados")
        
        # Convertir lista de razones a texto
        razon = " y ".join(razones)
        
        # Guardar clasificación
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
            """, (nivel_riesgo, dias_mora, puntuacion_riesgo, fecha_actual, razon, prestamo_id))
        else:
            cursor.execute("""
                INSERT INTO prestamos_riesgo 
                (prestamo_id, nivel_riesgo, dias_atraso, probabilidad_impago, 
                 fecha_clasificacion, razon_clasificacion)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (prestamo_id, nivel_riesgo, dias_mora, puntuacion_riesgo, fecha_actual, razon))
        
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
        
        for item in distribucion:
            cantidad_total += item['cantidad']
            monto_total += item['monto'] if item['monto'] else 0
            
            if item['nivel'] == 'ALTO':
                cantidad_alto = item['cantidad']
                monto_alto = item['monto'] if item['monto'] else 0
            elif item['nivel'] == 'MEDIO':
                cantidad_medio = item['cantidad']
                monto_medio = item['monto'] if item['monto'] else 0
        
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
            'porcentaje_monto_medio_riesgo': round((monto_medio / monto_total) * 100, 2) if monto_total > 0 else 0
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
                    'saldo': saldo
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


def calcular_puntaje_cliente(nombre_cliente: str) -> Tuple[int, str, str]:
    """
    Calcula el puntaje crediticio de un cliente basado en múltiples factores.
    VERSIÓN SIMPLIFICADA compatible con SQLite básico.
    
    Args:
        nombre_cliente: Nombre del cliente a evaluar
        
    Returns:
        Tupla con (puntaje, categoría, justificación)
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Puntaje base
        puntaje_base = 500
        
        # Factor 1: Total de abonos realizados (simplicado)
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
        
        # Bonificación por préstamos finalizados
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
        
        # Factor 4: Penalización por mora actual
        penalizacion_mora = 0
        prestamos = listar_prestamos_por_cliente(nombre_cliente)
        
        for prestamo in prestamos:
            saldo = obtener_saldo_pendiente(prestamo[0])
            if saldo > 0:
                dias_mora = calcular_dias_mora(prestamo[0])
                if dias_mora > 0:
                    if dias_mora <= 15:
                        penalizacion_mora -= 30
                    elif dias_mora <= 30:
                        penalizacion_mora -= 60
                    else:
                        penalizacion_mora -= 100
        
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
        
        # Calcular puntaje final
        puntaje_final = (puntaje_base + ajuste_puntualidad + ajuste_finalizados + 
                        ajuste_diversidad + penalizacion_mora + ajuste_volumen)
        puntaje_final = max(300, min(850, puntaje_final))
        
        # Determinar categoría de riesgo
        if puntaje_final >= 700:
            categoria = "BAJO"
        elif puntaje_final >= 550:
            categoria = "MEDIO"
        else:
            categoria = "ALTO"
        
        # Generar justificación
        justificaciones = []
        
        if total_pagos > 0:
            justificaciones.append(f"{total_pagos} abonos registrados")
        
        if prestamos_finalizados > 0:
            justificaciones.append(f"{prestamos_finalizados} préstamos finalizados")
        
        if penalizacion_mora < 0:
            justificaciones.append("Préstamos en mora afectan el puntaje")
        
        if diversidad > 1:
            justificaciones.append(f"Experiencia con {diversidad} tipos de préstamos")
        
        if monto_total > 2000000:
            justificaciones.append(f"Alto volumen manejado (${monto_total:,.0f})")
        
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
            
            print(f"[DEBUG] Consultando tendencias para: {nombre_cliente}")
            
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
            print(f"[DEBUG] Registros de abonos encontrados: {len(evolucion_abonos)}")
            
            # Si no hay datos de los últimos 12 meses, buscar todos los datos
            if not evolucion_abonos:
                print(f"[DEBUG] No hay datos recientes, buscando todos los abonos...")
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
                print(f"[DEBUG] Total de registros históricos: {len(evolucion_abonos)}")
            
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
                
                print(f"[DEBUG] Meses procesados: {meses_abonos}")
                print(f"[DEBUG] Montos procesados: {montos_abonos}")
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
            
            # Obtener préstamos activos con mora
            prestamos_mora = obtener_info_mora_cliente(nombre_cliente)
            
            # Recomendaciones basadas en mora
            if prestamos_mora:
                if len(prestamos_mora) == 1:
                    recomendaciones.append({
                        'tipo': 'URGENTE',
                        'mensaje': f'Tiene 1 préstamo en mora. Regularice su situación para evitar que afecte su puntaje crediticio.',
                        'icono': '⚠️'
                    })
                else:
                    recomendaciones.append({
                        'tipo': 'CRÍTICO',
                        'mensaje': f'Tiene {len(prestamos_mora)} préstamos en mora. Se recomienda contactar para reestructuración.',
                        'icono': '🚨'
                    })
            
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
                   c.ahorro_interes_estimado, c.reduccion_cuota_mensual, c.observaciones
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
                SELECT cp.prestamo_original_id, cp.saldo_al_consolidar, cp.interes_original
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
        
        # Obtener información de mora y pagos
        dias_mora = calcular_dias_mora(prestamo_id)
        
        # Contar abonos realizados
        cursor.execute("SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?", (prestamo_id,))
        total_abonos = cursor.fetchone()[0]
        
        # Calcular probabilidad basada en historial
        if dias_mora <= 0:
            probabilidad_base = 0.9
        elif dias_mora <= 15:
            probabilidad_base = 0.7
        elif dias_mora <= 30:
            probabilidad_base = 0.5
        else:
            probabilidad_base = 0.3
        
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
                frecuencia_recurrencia, fecha_fin_recurrencia, observaciones
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            fecha_movimiento, tipo_movimiento, concepto, monto,
            cliente_nombre, fecha_actual, 1 if es_recurrente else 0,
            frecuencia_recurrencia, fecha_fin_recurrencia, observaciones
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
    Genera alertas basadas en el flujo de caja proyectado.
    Corregida para modelo de negocio con saldos negativos normales.
    
    Returns:
        Lista de alertas generadas
    """
    flujo = calcular_flujo_caja_proyectado()
    alertas = []
    
    # Obtener umbrales de configuración
    umbral_deficit = float(obtener_configuracion_flujo('umbral_deficit') or '3000000')
    umbral_liquidez = float(obtener_configuracion_flujo('umbral_liquidez') or '1000000')
    
    fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # Limpiar alertas anteriores del mismo tipo
    _limpiar_alertas_obsoletas()
    
    # LÓGICA CORREGIDA: Buscar déficits que SUPEREN el umbral tolerable
    for dia in flujo['flujo_diario']:
        saldo_dia = dia['saldo_final']
        
        # 1. ALERTA CRÍTICA: Déficit supera umbral tolerable
        if saldo_dia < 0 and abs(saldo_dia) > umbral_deficit:
            deficit_exceso = abs(saldo_dia) - umbral_deficit
            alertas.append({
                'fecha_alerta': dia['fecha'],
                'tipo_alerta': 'DEFICIT',
                'titulo': f'Déficit crítico: ${abs(saldo_dia):,.2f}',
                'mensaje': f'El déficit proyectado (${abs(saldo_dia):,.2f}) supera en ${deficit_exceso:,.2f} ' +
                          f'el umbral tolerable de ${umbral_deficit:,.2f} para el {dia["fecha"]}.',
                'monto_involucrado': abs(saldo_dia),
                'fecha_generacion': fecha_actual,
                'prioridad': 3  # Crítica
            })
        
        # 2. ALERTA DE LIQUIDEZ BAJA: Saldo positivo pero bajo
        elif saldo_dia > 0 and saldo_dia < umbral_liquidez:
            alertas.append({
                'fecha_alerta': dia['fecha'],
                'tipo_alerta': 'LIQUIDEZ_BAJA',
                'titulo': f'Liquidez baja: ${saldo_dia:,.2f}',
                'mensaje': f'El saldo proyectado para el {dia["fecha"]} (${saldo_dia:,.2f}) ' +
                          f'está por debajo del umbral de comodidad (${umbral_liquidez:,.2f}). ' +
                          'Considera ser cauteloso con nuevos préstamos.',
                'monto_involucrado': saldo_dia,
                'fecha_generacion': fecha_actual,
                'prioridad': 2  # Media
            })
    
    # 3. OPORTUNIDADES: Liquidez alta sostenida
    dias_con_liquidez_alta = [d for d in flujo['flujo_diario'] 
                             if d['saldo_final'] > umbral_liquidez * 2]
    
    if len(dias_con_liquidez_alta) >= 7:  # Al menos una semana con liquidez alta
        primer_dia_alto = dias_con_liquidez_alta[0]
        alertas.append({
            'fecha_alerta': primer_dia_alto['fecha'],
            'tipo_alerta': 'OPORTUNIDAD',
            'titulo': f'Oportunidad de inversión: ${primer_dia_alto["saldo_final"]:,.2f}',
            'mensaje': f'Se proyecta liquidez alta sostenida desde el {primer_dia_alto["fecha"]}. ' +
                      f'Con ${primer_dia_alto["saldo_final"]:,.2f} disponibles, ' +
                      'es un buen momento para evaluar nuevos préstamos.',
            'monto_involucrado': primer_dia_alto['saldo_final'],
            'fecha_generacion': fecha_actual,
            'prioridad': 1  # Baja
        })
    
    # Guardar alertas en la base de datos
    if alertas:
        _guardar_alertas_flujo(alertas)
    
    return alertas


def _limpiar_alertas_obsoletas() -> None:
    """
    Marca como obsoletas las alertas de días pasados o muy antiguas.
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
        
        # Marcar como obsoletas alertas muy antiguas (más de 7 días)
        cursor.execute("""
            UPDATE alertas_flujo 
            SET estado = 'OBSOLETA' 
            WHERE fecha_generacion < datetime('now', '-7 days') 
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
            # Verificar si ya existe una alerta similar para la misma fecha
            cursor.execute("""
                SELECT id FROM alertas_flujo 
                WHERE fecha_alerta = ? AND tipo_alerta = ? AND estado = 'ACTIVA'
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

    intereses_30d = round(sum(d.get('intereses', 0.0) for d in flujo['flujo_diario'][:30]), 2)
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
        
        # Obtener interés de mora actual y ya condonado
        interes_mora_actual = obtener_interes_mora(prestamo_id)
        interes_mora_ya_condonado = prestamo[1] or 0
        
        # Obtener intereses de mora ya pagados
        cursor.execute("""
            SELECT SUM(monto_interes_mora) 
            FROM abonos 
            WHERE prestamo_id = ? AND monto_interes_mora IS NOT NULL
        """, (prestamo_id,))
        interes_mora_pagado = cursor.fetchone()[0] or 0
        
        # Calcular interés de mora pendiente
        interes_mora_pendiente = max(0, interes_mora_actual - interes_mora_pagado - interes_mora_ya_condonado)
        
        if interes_mora_pendiente <= 0:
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


def obtener_interes_mora_pendiente(prestamo_id: int) -> float:
    """
    Obtiene el interés de mora pendiente de pago (no pagado ni condonado).
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Monto del interés de mora pendiente
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute("SELECT interes_mora_condonado FROM prestamos WHERE id = ?", (prestamo_id,))
        resultado = cursor.fetchone()
        if not resultado:
            return 0
        
        interes_mora_condonado = resultado[0] or 0
        
        # Obtener interés de mora actual
        interes_mora_actual = obtener_interes_mora(prestamo_id)
        
        # Obtener intereses de mora ya pagados
        cursor.execute("""
            SELECT SUM(monto_interes_mora) 
            FROM abonos 
            WHERE prestamo_id = ? AND monto_interes_mora IS NOT NULL
        """, (prestamo_id,))
        interes_mora_pagado = cursor.fetchone()[0] or 0
        
        # Calcular interés de mora pendiente
        interes_mora_pendiente = max(0, interes_mora_actual - interes_mora_pagado - interes_mora_condonado)
        
        return round(interes_mora_pendiente, 2)


def eliminar_condonacion_interes_mora(prestamo_id: int) -> bool:
    """
    Elimina (deshace) la condonación de intereses de mora de un préstamo.
    Resetea el campo interes_mora_condonado a 0.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        True si la operación fue exitosa, False en caso contrario
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Verificar que existe condonación de mora
            cursor.execute("SELECT interes_mora_condonado FROM prestamos WHERE id = ?", (prestamo_id,))
            resultado = cursor.fetchone()
            if not resultado or (resultado[0] or 0) <= 0:
                return False  # No hay condonación para eliminar
            
            # Resetear la condonación de mora
            cursor.execute("""
                UPDATE prestamos 
                SET interes_mora_condonado = 0
                WHERE id = ?
            """, (prestamo_id,))
            
            conn.commit()
            
            # Invalidar cachés
            invalidate_cache()
            
            return True
            
    except Exception:
        return False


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
            SELECT interes_mora_condonado, interes_corriente_condonado 
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        resultado = cursor.fetchone()
        
        if resultado:
            return {
                'interes_mora_condonado': resultado[0] or 0,
                'interes_corriente_condonado': resultado[1] or 0
            }
        
        return {'interes_mora_condonado': 0, 'interes_corriente_condonado': 0}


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
        capital_pendiente = max(0, monto_total - capital_pagado)
        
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


def _calcular_capital_en_mora(prestamo_id: int, fecha_actual: date = None) -> float:
    """
    Calcula el capital que está efectivamente en mora (cuotas vencidas no pagadas).
    """
    if fecha_actual is None:
        fecha_actual = date.today()
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute("""
            SELECT monto, cuotas, fecha, frecuencia_pago, fecha_vencimiento 
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        resultado = cursor.fetchone()
        if not resultado:
            return 0
        
        monto_total, cuotas, fecha_prestamo, frecuencia_pago, fecha_vencimiento_personalizada = resultado
        
        if not cuotas or cuotas <= 1:
            # Para préstamos de pago único, verificar si está vencido
            fecha_inicio = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()
            
            # Determinar fecha de vencimiento
            if fecha_vencimiento_personalizada:
                fecha_vencimiento = datetime.strptime(fecha_vencimiento_personalizada, "%Y-%m-%d").date()
            else:
                frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
                if frecuencia == "quincenal":
                    fecha_vencimiento = fecha_inicio + timedelta(days=15)
                elif frecuencia == "20dias":
                    fecha_vencimiento = fecha_inicio + timedelta(days=20)
                else:
                    fecha_vencimiento = fecha_inicio + relativedelta(months=1)
            
            if fecha_actual > fecha_vencimiento:
                # Obtener capital pagado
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
                return max(0, monto_total - capital_pagado)
            return 0
        
        # Para préstamos a cuotas
        capital_por_cuota = monto_total / cuotas
        fecha_inicio = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()
        
        # Obtener capital pagado total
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
        capital_pagado_total = cursor.fetchone()[0] or 0
        
        # Calcular cuántas cuotas de capital han sido pagadas completamente
        cuotas_capital_pagadas = int(capital_pagado_total / capital_por_cuota)
        
        # Determinar frecuencia
        frecuencia = (frecuencia_pago or "mensual").lower().replace(" ", "")
        
        capital_en_mora = 0
        
        for cuota_num in range(1, cuotas + 1):
            # Calcular fecha de vencimiento de esta cuota
            if cuota_num == 1 and fecha_vencimiento_personalizada:
                fecha_venc_cuota = datetime.strptime(fecha_vencimiento_personalizada, "%Y-%m-%d").date()
            else:
                if frecuencia == "mensual":
                    fecha_venc_cuota = fecha_inicio + relativedelta(months=cuota_num)
                elif frecuencia == "quincenal":
                    fecha_venc_cuota = fecha_inicio + timedelta(days=15 * cuota_num)
                elif frecuencia == "20dias":
                    fecha_venc_cuota = fecha_inicio + timedelta(days=20 * cuota_num)
                else:
                    fecha_venc_cuota = fecha_inicio + relativedelta(months=cuota_num)
            
            # Verificar si esta cuota está vencida y no pagada
            if fecha_actual > fecha_venc_cuota and cuota_num > cuotas_capital_pagadas:
                # Esta cuota está vencida y no ha sido pagada completamente
                if cuota_num == cuotas_capital_pagadas + 1:
                    # Cuota parcialmente pagada
                    capital_pagado_cuota = capital_pagado_total - (cuotas_capital_pagadas * capital_por_cuota)
                    capital_pendiente_cuota = capital_por_cuota - capital_pagado_cuota
                    capital_en_mora += max(0, capital_pendiente_cuota)
                else:
                    # Cuota completamente impaga
                    capital_en_mora += capital_por_cuota
        
        return capital_en_mora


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
        
        # Aplicar tolerancia para diferencias menores a $50 por redondeos
        if interes_pendiente < 50:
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
        
        # 1. Calcular capital pendiente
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
        capital_pendiente = max(0, monto_total - capital_pagado)
        
        # 2. Calcular interés corriente usando la nueva lógica simplificada
        interes_corriente_pendiente = _calcular_interes_corriente_simplificado(
            prestamo_id, monto_total, tasa_interes, fecha_prestamo, fecha_hasta
        )
        
        # CORRECCIÓN: Si el capital está completamente pagado, no debe haber interés pendiente
        if capital_pendiente <= 0:
            interes_corriente_pendiente = 0
        
        # CORRECCIÓN: Eliminar errores de precisión menores a 1 centavo
        if abs(interes_corriente_pendiente) < 0.01:
            interes_corriente_pendiente = 0
            
        total_pendiente = capital_pendiente + interes_corriente_pendiente
        
        return {
            'capital_pendiente': round(capital_pendiente, 2),
            'interes_corriente_pendiente': round(interes_corriente_pendiente, 2),
            'interes_mora_pendiente': 0.0,  # Siempre 0 en la nueva versión
            'total': round(total_pendiente, 2)
        }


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
        
        # Interés corriente pendiente = generado - pagado
        interes_pendiente = max(0, interes_total_generado - interes_total_pagado)
        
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


def calcular_intereses_corrientes_por_tiempo_transcurrido(prestamo_id: int) -> float:
    """
    Calcula los intereses corrientes basado en el capital pendiente × tiempo transcurrido total.
    Esta es la lógica correcta para clientes que no han pagado cuotas a tiempo.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Monto de intereses corrientes calculado por tiempo transcurrido
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute("""
            SELECT monto, interes, fecha, interes_corriente_condonado
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        resultado = cursor.fetchone()
        if not resultado:
            return 0
        
        monto_total, tasa_interes, fecha_prestamo, interes_corriente_condonado = resultado
        interes_corriente_condonado = interes_corriente_condonado or 0
        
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
        capital_pendiente = max(0, monto_total - capital_pagado)
        
        # CORRECCIÓN: Aunque el capital esté pagado, pueden existir intereses corrientes pendientes
        # Solo retornar 0 si no hay abonos (préstamo sin movimientos)
        
        # Calcular días transcurridos desde el día SIGUIENTE al último abono
        cursor.execute("""
            SELECT MAX(fecha) FROM abonos WHERE prestamo_id = ?
        """, (prestamo_id,))
        fecha_ultimo_abono = cursor.fetchone()[0]
        
        if fecha_ultimo_abono:
            # CORRECCIÓN: Empezar a contar desde el día SIGUIENTE al último abono
            fecha_ultimo_abono_dt = datetime.strptime(fecha_ultimo_abono, "%Y-%m-%d").date()
            fecha_inicio_calculo = fecha_ultimo_abono_dt + timedelta(days=1)
        else:
            # Si no hay abonos, usar fecha del préstamo
            fecha_inicio_calculo = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()
        
        fecha_actual = date.today()
        dias_transcurridos = (fecha_actual - fecha_inicio_calculo).days
        
        # Asegurar que no sean días negativos
        dias_transcurridos = max(0, dias_transcurridos)
        
        # Si no hay días transcurridos, no hay intereses pendientes
        if dias_transcurridos <= 0:
            return 0
        
        # Calcular interés usando tasa diaria
        tasa_diaria = tasa_interes / 30  # 0.1 / 30 = 0.003333 (0.33% diario)
        
        # CORRECCIÓN: Si el capital está pagado, calcular intereses sobre el monto original
        # Esto representa los intereses corrientes que se generaron pero no se pagaron
        if capital_pendiente <= 0:
            # Capital pagado: calcular intereses sobre monto original
            interes_corriente_calculado = monto_total * tasa_diaria * dias_transcurridos
        else:
            # Capital pendiente: calcular intereses sobre capital pendiente
            interes_corriente_calculado = capital_pendiente * tasa_diaria * dias_transcurridos
        
        # CORRECCIÓN: Los intereses corrientes se calculan sobre el capital pendiente actual
        # NO se restan los intereses ya pagados, solo las condonaciones
        interes_corriente_pendiente = max(0, interes_corriente_calculado - interes_corriente_condonado)
        
        return round(interes_corriente_pendiente, 2)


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
    - Capital pagado
    - Intereses corrientes pagados
    - Intereses de mora pagados o condonados
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        True si el préstamo está completamente saldado
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener información del préstamo
        cursor.execute("""
            SELECT monto, interes, cuotas, frecuencia_pago, interes_mora_condonado 
            FROM prestamos 
            WHERE id = ?
        """, (prestamo_id,))
        resultado = cursor.fetchone()
        if not resultado:
            return False
        
        monto_total, tasa_interes, cuotas, frecuencia_pago, interes_mora_condonado = resultado
        interes_mora_condonado = interes_mora_condonado or 0
        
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
        
        # Capital debe estar completamente pagado
        if capital_pagado < monto_total - 0.01:
            return False
        
        # 2. Usar la misma lógica que calcular_saldo_total_pendiente para consistencia
        saldo_detalle = calcular_saldo_total_pendiente(prestamo_id)
        interes_corriente_pendiente = saldo_detalle['interes_corriente_pendiente']
        
        # Interés corriente debe estar completamente pagado (tolerancia de $1)
        if interes_corriente_pendiente > 1.00:
            return False
        
        # 4. Verificar interés de mora
        interes_mora_pendiente = obtener_interes_mora_pendiente(prestamo_id)
        
        # No debe haber interés de mora pendiente
        if interes_mora_pendiente > 0.01:
            return False
        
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
    """Desactiva todas las sesiones de un usuario excepto una opcional."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        if except_session:
            cursor.execute("""
                UPDATE active_sessions 
                SET is_active = 0 
                WHERE user_id = ? AND session_token != ?
            """, (user_id, except_session))
        else:
            cursor.execute("""
                UPDATE active_sessions 
                SET is_active = 0 
                WHERE user_id = ?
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
