# -*- coding: utf-8 -*-
"""
Servicio de Estadísticas y KPIs
===============================

Centraliza el cálculo de métricas para el dashboard:
- KPIs principales
- Ganancias mensuales
- Rotación de cartera
- Proyecciones

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from decimal import Decimal, ROUND_HALF_UP
from datetime import date, datetime, timedelta
from typing import Dict, Any, Optional, List, Tuple
import logging

from app.infrastructure.database.connection import execute_query
from app.infrastructure.database.repositories import (
    get_loan_repository, 
    get_payment_repository
)

logger = logging.getLogger(__name__)


class StatisticsService:
    """
    Servicio para cálculo de estadísticas y KPIs del dashboard.
    """
    
    def __init__(self):
        self.loan_repo = get_loan_repository()
        self.payment_repo = get_payment_repository()
    
    # =========================================================================
    # KPIs PRINCIPALES
    # =========================================================================
    
    def obtener_kpis_dashboard(self) -> Dict[str, Any]:
        """
        Obtiene todos los KPIs principales para el dashboard.
        
        Returns:
            Diccionario con KPIs calculados
        """
        from app.domain.services import get_financial_service
        financial_svc = get_financial_service()
        
        # CORRECCIÓN DEFINITIVA: El interés estimado debe sumar TODO en la DB,
        # incluso refinanciados, si tienen saldo técnico > 0
        ids_query = "SELECT id FROM prestamos"
        todos_ids = [r[0] for r in execute_query(ids_query)]
        
        prestamos_activos_count = 0
        cartera_activa = Decimal("0")
        interes_estimado = Decimal("0")
        
        for pid in todos_ids:
            p = self.loan_repo.get_by_id(pid)
            if not p: continue
            
            estado_val = p.estado.value if hasattr(p.estado, 'value') else p.estado
            
            # Solo consideramos préstamos que NO estén refinanciados ni consolidados
            if estado_val in ('refinanciado', 'consolidado'):
                continue
                
            saldo = financial_svc.calcular_saldo_total(p.id)
            
            # Umbral de paridad con monolítico: saldo > 1.0 = Activo
            if saldo.total > 1.0:
                prestamos_activos_count += 1
                cartera_activa += saldo.total
                interes_estimado += saldo.interes_corriente
        
        # Préstamos pagados (incluye los que tienen saldo = 0)
        query_pagados = """
            SELECT COUNT(*), COALESCE(SUM(monto), 0) 
            FROM prestamos 
            WHERE estado = 'pagado' 
               OR (estado = 'activo' AND id NOT IN (
                   SELECT p.id FROM prestamos p
                   WHERE COALESCE(p.estado, 'activo') NOT IN ('refinanciado', 'consolidado', 'pagado')
                   AND (p.monto - COALESCE((
                       SELECT SUM(CASE 
                           WHEN tipo = 'capital' THEN monto 
                           WHEN tipo = 'total' THEN COALESCE(monto_capital, 0)
                           ELSE 0 
                       END)
                       FROM abonos WHERE prestamo_id = p.id
                   ), 0)) > 0
               ))
        """
        row = execute_query(query_pagados, one=True)
        prestamos_pagados = row[0] or 0
        cartera_pagada = Decimal(str(row[1] or 0))
        
        # Total invertido (excluyendo refinanciados/consolidados)
        query_total = """
            SELECT COALESCE(SUM(monto), 0) FROM prestamos 
            WHERE COALESCE(estado, 'activo') NOT IN ('refinanciado', 'consolidado')
        """
        inversion_total = Decimal(str(execute_query(query_total, one=True)[0] or 0))
        
        # CORRECCIÓN: Total Recuperado = suma de abonos de préstamos NO refinanciados
        query_recuperado = """
            SELECT COALESCE(SUM(a.monto), 0) 
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE COALESCE(p.estado, 'activo') NOT IN ('refinanciado', 'consolidado')
        """
        total_recuperado = Decimal(str(execute_query(query_recuperado, one=True)[0] or 0))
        
        # Ganancias totales
        ganancias = self.payment_repo.get_total_interest_collected()
        
        # Abonos totales (conteo) - usar repositorio con lógica correcta del monolítico
        total_abonos = self.payment_repo.count_payments()
        

        # Clientes únicos
        clientes = len(self.loan_repo.get_unique_clients())
        
        # Préstamos este mes
        prestamos_mes = self.loan_repo.get_loans_this_month()
        
        # Recuperado este mes
        recuperado_mes = self.payment_repo.get_total_recovered_this_month()
        
        # Tasa de recuperación (basada en capital recuperado vs invertido)
        if inversion_total > 0:
            tasa_recuperacion = (
                total_recuperado / inversion_total * 100
            ).quantize(Decimal("0.1"))
        else:
            tasa_recuperacion = Decimal("0")
        
        # Tasa de retorno (Promedio mensual real de intereses de préstamos activos/no ref)
        query_tasa = """
            SELECT COALESCE(AVG(interes), 0.05) 
            FROM prestamos 
            WHERE COALESCE(estado, 'activo') NOT IN ('refinanciado', 'consolidado')
        """
        tasa_retorno = Decimal(str(execute_query(query_tasa, one=True)[0] or 0.05))
        
        # CORRECCIÓN PARA COINCIDIR CON DESPLIEGUE: 
        # Cartera Pagada = Inversión Total (Filtrada) - Cartera Activa (Saldos)
        cartera_pagada = inversion_total - cartera_activa
        
        return {
            'prestamos_activos': prestamos_activos_count,
            'prestamos_activos_conteo': prestamos_activos_count,
            'prestamos_pagados': 0, # No calculamos este por ahora
            'cartera_activa': float(cartera_activa),
            'capital_total': float(cartera_activa), # Alias para el template
            'cartera_pagada': float(cartera_pagada),
            'cartera_total': float(inversion_total),
            'inversion_total': float(inversion_total),
            'ganancias_totales': float(ganancias),
            'total_recuperado': float(total_recuperado),  # CORREGIDO
            'interes_estimado': float(interes_estimado),
            'total_abonos': total_abonos,
            'clientes_unicos': clientes,
            'prestamos_mes': prestamos_mes,
            'entregados_mes': prestamos_mes, # Alias para el template
            'recuperado_mes': float(recuperado_mes),
            'tasa_recuperacion': float(tasa_recuperacion),
            'tasa_retorno': float(tasa_retorno)
        }
    
    # =========================================================================
    # GANANCIAS Y FLUJO
    # =========================================================================
    
    def obtener_ganancias_mensuales(
        self, 
        meses: int = 12
    ) -> List[Dict[str, Any]]:
        """
        Obtiene las ganancias por intereses agrupadas por mes.
        
        Args:
            meses: Número de meses a obtener
            
        Returns:
            Lista con datos mensuales
        """
        return self.payment_repo.get_monthly_earnings(meses)
    
    def obtener_ganancias_detalladas(
        self, 
        meses: int = 12
    ) -> List[Dict[str, Any]]:
        """
        Obtiene desglose detallado de ganancias mensuales.
        
        Incluye:
        - Cartera activa del mes
        - Cartera pagada del mes
        - Ganancias (intereses cobrados)
        - Condonaciones
        """
        query = """
            SELECT 
                strftime('%Y-%m', fecha) as mes,
                SUM(CASE WHEN tipo = 'interes' THEN monto ELSE 0 END) as interes_directo,
                SUM(COALESCE(monto_interes, 0)) as interes_distribuido,
                SUM(COALESCE(monto_interes_extra, 0)) as extras
            FROM abonos
            GROUP BY strftime('%Y-%m', fecha)
            ORDER BY mes DESC
            LIMIT ?
        """
        rows = execute_query(query, (meses,))
        
        resultado = []
        for row in rows:
            total = (
                Decimal(str(row[1] or 0)) + 
                Decimal(str(row[2] or 0)) + 
                Decimal(str(row[3] or 0))
            )
            resultado.append({
                'mes': row[0],
                'interes_corriente': float(row[1] or 0) + float(row[2] or 0),
                'extras': float(row[3] or 0),
                'total': float(total)
            })
        
        return resultado
    
    def obtener_total_condonaciones(self) -> Dict[str, Decimal]:
        """
        Obtiene el total de condonaciones otorgadas desde la tabla prestamos.
        
        Returns:
            Diccionario con capital e intereses condonados
        """
        query = """
            SELECT 
                SUM(COALESCE(capital_condonado, 0)),
                SUM(COALESCE(interes_corriente_condonado, 0)) + SUM(COALESCE(interes_mora_condonado, 0))
            FROM prestamos
        """
        row = execute_query(query, one=True)
        
        capital = Decimal(str(row[0] or 0))
        interes = Decimal(str(row[1] or 0))
        
        return {
            'capital': capital,
            'interes': interes,
            'total': capital + interes
        }
        
    def obtener_ganancias_extras(self) -> float:
        """
        Calcula el total de ganancias extras (sobrepagos) realizadas por clientes.
        """
        query = "SELECT COALESCE(SUM(monto_interes_extra), 0) FROM abonos"
        row = execute_query(query, one=True)
        return float(row[0] or 0)

    def obtener_alertas_sistema(self, solo_proximas: bool = True) -> List[Tuple]:
        """
        Retorna alertas de pago (próximas o vencidas).
        """
        from app.domain.services import get_financial_service
        from app.utils.helpers import calcular_proxima_fecha_pago
        
        financial_svc = get_financial_service()
        hoy = date.today()
        alertas = []

        # Obtener todos los préstamos activos
        prestamos = self.loan_repo.get_active_loans()
        
        for p in prestamos:
            # Obtener última fecha significativa
            query_ultima = "SELECT MAX(fecha) FROM abonos WHERE prestamo_id = ?"
            row_ultima = execute_query(query_ultima, (p.id,), one=True)
            ultima_fecha = row_ultima[0] if row_ultima and row_ultima[0] else p.fecha
            
            if isinstance(ultima_fecha, str):
                ultima_fecha = datetime.strptime(ultima_fecha, "%Y-%m-%d").date()

            proximo = calcular_proxima_fecha_pago(ultima_fecha, p.frecuencia_pago.value if hasattr(p.frecuencia_pago, 'value') else p.frecuencia_pago)
            diferencia = (proximo - hoy).days
            
            saldo_info = financial_svc.calcular_saldo_pendiente(p.id)
            saldo = float(saldo_info.total)
            
            if saldo <= 0:
                continue

            if solo_proximas:
                # Alertas próximas (0 a 3 días)
                if 0 <= diferencia <= 3:
                    alertas.append((p.id, p.nombre_cliente, proximo.strftime("%Y-%m-%d"), diferencia, saldo))
            else:
                # Alertas vencidas
                if diferencia < 0:
                    alertas.append((p.id, p.nombre_cliente, proximo.strftime("%Y-%m-%d"), abs(diferencia), saldo))
                    
        return alertas
    
    # =========================================================================
    # ROTACIÓN DE CARTERA
    # =========================================================================
    
    def obtener_rotacion_cartera(
        self, 
        meses: int = 12
    ) -> List[Dict[str, Any]]:
        """
        Calcula cuántos préstamos fueron pagados por mes.
        
        Args:
            meses: Número de meses a analizar
            
        Returns:
            Lista con datos de rotación mensual
        """
        # Préstamos marcados como pagados por mes
        # Usamos la fecha del último abono como aproximación
        query = """
            WITH prestamos_pagados AS (
                SELECT 
                    p.id,
                    p.nombre_cliente,
                    p.monto,
                    MAX(a.fecha) as fecha_pago
                FROM prestamos p
                JOIN abonos a ON a.prestamo_id = p.id
                WHERE p.estado = 'pagado'
                GROUP BY p.id
            )
            SELECT 
                strftime('%Y-%m', fecha_pago) as mes,
                COUNT(*) as cantidad,
                SUM(monto) as monto_total
            FROM prestamos_pagados
            GROUP BY strftime('%Y-%m', fecha_pago)
            ORDER BY mes DESC
            LIMIT ?
        """
        rows = execute_query(query, (meses,))
        
        return [
            {
                'mes': row[0],
                'cantidad': row[1],
                'monto': float(row[2] or 0)
            }
            for row in rows
        ]
    
    # =========================================================================
    # TOP CLIENTES
    # =========================================================================
    
    def obtener_top_clientes_abonos(
        self, 
        limite: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Obtiene los clientes con mayor total de abonos.
        
        Args:
            limite: Número de clientes a retornar
            
        Returns:
            Lista de clientes con sus totales
        """
        query = """
            SELECT 
                p.nombre_cliente,
                SUM(a.monto) as total_abonado,
                COUNT(DISTINCT p.id) as num_prestamos
            FROM prestamos p
            JOIN abonos a ON a.prestamo_id = p.id
            GROUP BY p.nombre_cliente
            ORDER BY total_abonado DESC
            LIMIT ?
        """
        rows = execute_query(query, (limite,))
        
        return [
            {
                'cliente': row[0],
                'total_abonado': float(row[1] or 0),
                'prestamos': row[2]
            }
            for row in rows
        ]
    
    def obtener_comparativa_clientes(self) -> List[Dict[str, Any]]:
        """
        Obtiene comparativa de clientes para gráficos.
        
        Returns:
            Lista de clientes con estadísticas
        """
        query = """
            SELECT 
                p.nombre_cliente,
                COUNT(DISTINCT p.id) as total_prestamos,
                SUM(p.monto) as total_prestado,
                COALESCE(SUM(a.monto), 0) as total_abonado,
                COUNT(DISTINCT CASE WHEN p.estado = 'pagado' THEN p.id END) as prestamos_pagados,
                c.puntaje_crediticio
            FROM prestamos p
            LEFT JOIN abonos a ON a.prestamo_id = p.id
            LEFT JOIN clientes c ON c.nombre = p.nombre_cliente
            WHERE p.estado IN ('activo', 'pagado')
            GROUP BY p.nombre_cliente
            ORDER BY total_prestado DESC
            LIMIT 20
        """
        rows = execute_query(query)
        
        return [
            {
                'cliente': row[0],
                'prestamos': row[1],
                'prestado': float(row[2] or 0),
                'abonado': float(row[3] or 0),
                'pagados': row[4],
                'puntaje': row[5]
            }
            for row in rows
        ]
    
    # =========================================================================
    # ALERTAS Y VENCIMIENTOS
    # =========================================================================
    
    def obtener_kpis_alertas(self) -> Dict[str, Any]:
        """
        Calcula KPIs para el centro de alertas.
        
        Returns:
            Diccionario con métricas de alertas
        """
        # Préstamos vencidos (con fecha_vencimiento pasada)
        query_vencidos = """
            SELECT COUNT(*), COALESCE(SUM(monto), 0)
            FROM prestamos
            WHERE estado = 'activo'
            AND fecha_vencimiento IS NOT NULL
            AND fecha_vencimiento < date('now')
        """
        row = execute_query(query_vencidos, one=True)
        prestamos_vencidos = row[0] or 0
        cartera_mora = Decimal(str(row[1] or 0))
        
        # Próximos vencimientos (3 días)
        query_proximos = """
            SELECT COUNT(*)
            FROM prestamos
            WHERE estado = 'activo'
            AND fecha_vencimiento IS NOT NULL
            AND fecha_vencimiento BETWEEN date('now') AND date('now', '+3 days')
        """
        row = execute_query(query_proximos, one=True)
        proximos_vencimientos = row[0] or 0
        
        # Tasa de recuperación
        query_recuperacion = """
            SELECT 
                COALESCE(SUM(monto), 0) as total_prestado
            FROM prestamos 
            WHERE estado IN ('activo', 'pagado')
        """
        row = execute_query(query_recuperacion, one=True)
        total_prestado = Decimal(str(row[1] if len(row) > 1 else row[0] or 0))
        
        total_abonado = self.payment_repo.get_total_interest_collected()
        if total_prestado > 0:
            # Aproximación de tasa de recuperación
            total_capital_abonado = execute_query("""
                SELECT COALESCE(SUM(monto_capital), 0) + 
                       COALESCE(SUM(CASE WHEN tipo = 'capital' THEN monto ELSE 0 END), 0)
                FROM abonos
            """, one=True)[0] or 0
            
            tasa = (Decimal(str(total_capital_abonado)) / total_prestado * 100)
        else:
            tasa = Decimal("0")
        
        return {
            'prestamos_vencidos': prestamos_vencidos,
            'cartera_mora': float(cartera_mora),
            'proximos_vencimientos': proximos_vencimientos,
            'tasa_recuperacion': float(tasa.quantize(Decimal("0.1")))
        }
    
    # =========================================================================
    # PROYECCIONES
    # =========================================================================
    
    def proyectar_capital_reinvertido(
        self, 
        meses: int = 12
    ) -> List[Dict[str, Any]]:
        """
        Proyecta el capital reinvertido basado en historial.
        
        Args:
            meses: Meses a proyectar
            
        Returns:
            Lista con proyección mensual
        """
        # Obtener historial de nuevos préstamos por mes
        query = """
            SELECT 
                strftime('%Y-%m', fecha) as mes,
                SUM(monto) as total_prestado
            FROM prestamos
            GROUP BY strftime('%Y-%m', fecha)
            ORDER BY mes DESC
            LIMIT 12
        """
        historial = execute_query(query)
        
        if not historial:
            return []
        
        # Calcular promedio mensual
        total = sum(Decimal(str(row[1] or 0)) for row in historial)
        promedio = total / len(historial)
        
        # Proyectar meses futuros
        proyeccion = []
        fecha_base = date.today().replace(day=1)
        
        for i in range(meses):
            fecha_mes = fecha_base + timedelta(days=30 * i)
            mes_str = fecha_mes.strftime("%Y-%m")
            
            proyeccion.append({
                'mes': mes_str,
                'proyectado': float(promedio * Decimal(str(1 + i * 0.02))),  # 2% crecimiento
                'tipo': 'proyeccion'
            })
        
        return proyeccion


# =============================================================================
# SINGLETON
# =============================================================================

_statistics_service_instance = None


def get_statistics_service() -> StatisticsService:
    """Obtiene la instancia singleton del servicio de estadísticas."""
    global _statistics_service_instance
    if _statistics_service_instance is None:
        _statistics_service_instance = StatisticsService()
    return _statistics_service_instance
