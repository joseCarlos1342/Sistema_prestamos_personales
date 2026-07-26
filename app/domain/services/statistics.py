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

from decimal import Decimal
from datetime import date, datetime, timedelta
from typing import Dict, Any, List, Tuple
import logging

from app.infrastructure.database.connection import chunked, execute_query
from app.infrastructure.database.repositories import (
    get_loan_repository,
    get_payment_repository,
)
from app.infrastructure.cache import cache, cached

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

        OPTIMIZADO: Usa calcular_saldo_lote() (2 queries) en vez de N loops.

        Returns:
            Diccionario con KPIs calculados
        """
        from app.domain.services import get_financial_service

        financial_svc = get_financial_service()

        # OPTIMIZADO: Obtener IDs y estados en una sola query
        query_ids = """
            SELECT id, COALESCE(estado, 'activo') as estado
            FROM prestamos
        """
        todos = execute_query(query_ids)

        # Filtrar IDs de préstamos no refinanciados/consolidados
        ids_activos = [
            r[0] for r in todos if r[1] not in ("refinanciado", "consolidado")
        ]

        # BATCH: Calcular todos los saldos en 2 queries (en vez de N)
        saldos_lote = (
            financial_svc.calcular_saldo_lote(ids_activos) if ids_activos else {}
        )

        prestamos_activos_count = 0
        cartera_activa = Decimal("0")
        interes_estimado = Decimal("0")

        for pid in ids_activos:
            saldo = saldos_lote.get(pid)
            if not saldo:
                continue

            if saldo.total > 1.0:
                prestamos_activos_count += 1
                cartera_activa += saldo.total
                interes_estimado += saldo.interes_corriente

        # Total invertido (excluyendo refinanciados/consolidados)
        query_total = """
            SELECT COALESCE(SUM(monto), 0) FROM prestamos
            WHERE COALESCE(estado, 'activo') NOT IN ('refinanciado', 'consolidado')
        """
        inversion_total = Decimal(str(execute_query(query_total, one=True)[0] or 0))

        # Total Recuperado = suma de abonos de préstamos NO refinanciados
        query_recuperado = """
            SELECT COALESCE(SUM(a.monto), 0)
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE COALESCE(p.estado, 'activo') NOT IN ('refinanciado', 'consolidado')
        """
        total_recuperado = Decimal(
            str(execute_query(query_recuperado, one=True)[0] or 0)
        )

        # Ganancias totales
        ganancias = self.payment_repo.get_total_interest_collected()

        # Abonos totales (conteo)
        total_abonos = self.payment_repo.count_payments()

        # Clientes únicos
        clientes = len(self.loan_repo.get_unique_clients())

        # Préstamos este mes
        prestamos_mes = self.loan_repo.get_loans_this_month()

        # Recuperado este mes
        recuperado_mes = self.payment_repo.get_total_recovered_this_month()

        # Tasa de recuperación
        if inversion_total > 0:
            tasa_recuperacion = (total_recuperado / inversion_total * 100).quantize(
                Decimal("0.1")
            )
        else:
            tasa_recuperacion = Decimal("0")

        # Tasa de retorno promedio
        query_tasa = """
            SELECT COALESCE(AVG(interes), 0.05)
            FROM prestamos
            WHERE COALESCE(estado, 'activo') NOT IN ('refinanciado', 'consolidado')
        """
        tasa_retorno = Decimal(str(execute_query(query_tasa, one=True)[0] or 0.05))

        # Cartera Pagada = Inversión Total - Cartera Activa
        cartera_pagada = inversion_total - cartera_activa

        return {
            "prestamos_activos": prestamos_activos_count,
            "prestamos_activos_conteo": prestamos_activos_count,
            "prestamos_pagados": 0,
            "cartera_activa": float(cartera_activa),
            "capital_total": float(cartera_activa),
            "cartera_pagada": float(cartera_pagada),
            "cartera_total": float(inversion_total),
            "inversion_total": float(inversion_total),
            "ganancias_totales": float(ganancias),
            "total_recuperado": float(total_recuperado),
            "interes_estimado": float(interes_estimado),
            "total_abonos": total_abonos,
            "clientes_unicos": clientes,
            "prestamos_mes": prestamos_mes,
            "entregados_mes": prestamos_mes,
            "recuperado_mes": float(recuperado_mes),
            "tasa_recuperacion": float(tasa_recuperacion),
            "tasa_retorno": float(tasa_retorno),
        }

    # =========================================================================
    # GANANCIAS Y FLUJO
    # =========================================================================

    def obtener_ganancias_mensuales(self, meses: int = 12) -> List[Dict[str, Any]]:
        """
        Obtiene las ganancias por intereses agrupadas por mes.

        Args:
            meses: Número de meses a obtener

        Returns:
            Lista con datos mensuales
        """
        return self.payment_repo.get_monthly_earnings(meses)

    def obtener_ganancias_detalladas(self, meses: int = 12) -> List[Dict[str, Any]]:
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
                SUM(CASE WHEN tipo = 'interes'
                    THEN monto ELSE 0 END) as interes_directo,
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
                Decimal(str(row[1] or 0))
                + Decimal(str(row[2] or 0))
                + Decimal(str(row[3] or 0))
            )
            resultado.append(
                {
                    "mes": row[0],
                    "interes_corriente": float(row[1] or 0) + float(row[2] or 0),
                    "extras": float(row[3] or 0),
                    "total": float(total),
                }
            )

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
                SUM(COALESCE(interes_corriente_condonado, 0)) +
                SUM(COALESCE(interes_mora_condonado, 0))
            FROM prestamos
        """
        row = execute_query(query, one=True)

        capital = Decimal(str(row[0] or 0))
        interes = Decimal(str(row[1] or 0))

        return {
            "capital": capital,
            "interes": interes,
            "total": capital + interes,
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
        proximas, vencidas = self.obtener_alertas_sistema_ambas()
        return proximas if solo_proximas else vencidas

    def obtener_alertas_sistema_ambas(self) -> Tuple[List[Tuple], List[Tuple]]:
        """Calcula alertas próximas y vencidas con datos cargados en lote."""
        from app.domain.services import get_financial_service
        from app.utils.helpers import calcular_proxima_fecha_pago

        financial_svc = get_financial_service()
        hoy = date.today()

        # Obtener todos los préstamos activos
        prestamos = self.loan_repo.get_active_loans()
        if not prestamos:
            return [], []

        prestamo_ids = [p.id for p in prestamos]
        saldos_lote = financial_svc.calcular_saldo_lote(prestamo_ids)

        ultimas_fechas = {}
        for ids_chunk in chunked(prestamo_ids):
            placeholders = ", ".join("?" for _ in ids_chunk)
            query_ultimas = f"""
                SELECT prestamo_id, MAX(fecha)
                FROM abonos
                WHERE prestamo_id IN ({placeholders})
                GROUP BY prestamo_id
            """
            ultimas_fechas.update(
                {
                    row[0]: row[1]
                    for row in execute_query(query_ultimas, tuple(ids_chunk))
                }
            )

        alertas_proximas = []
        alertas_vencidas = []

        for p in prestamos:
            ultima_fecha = ultimas_fechas.get(p.id) or p.fecha

            if isinstance(ultima_fecha, str):
                ultima_fecha = datetime.strptime(ultima_fecha, "%Y-%m-%d").date()

            proximo = calcular_proxima_fecha_pago(
                ultima_fecha,
                (
                    p.frecuencia_pago.value
                    if hasattr(p.frecuencia_pago, "value")
                    else p.frecuencia_pago
                ),
            )
            diferencia = (proximo - hoy).days

            saldo_info = saldos_lote.get(p.id)
            if not saldo_info:
                continue
            saldo = float(saldo_info.total)

            if saldo <= 0:
                continue

            # Alertas próximas (0 a 3 días)
            if 0 <= diferencia <= 3:
                alertas_proximas.append(
                    (
                        p.id,
                        p.nombre_cliente,
                        proximo.strftime("%Y-%m-%d"),
                        diferencia,
                        saldo,
                        float(p.monto),
                    )
                )

            # Alertas vencidas
            if diferencia < 0:
                alertas_vencidas.append(
                    (
                        p.id,
                        p.nombre_cliente,
                        proximo.strftime("%Y-%m-%d"),
                        abs(diferencia),
                        saldo,
                        float(p.monto),
                    )
                )

        return alertas_proximas, alertas_vencidas

    # =========================================================================
    # ROTACIÓN DE CARTERA
    # =========================================================================

    def obtener_rotacion_cartera(self, meses: int = 12) -> List[Dict[str, Any]]:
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
            {"mes": row[0], "cantidad": row[1], "monto": float(row[2] or 0)}
            for row in rows
        ]

    # =========================================================================
    # TOP CLIENTES
    # =========================================================================

    def obtener_top_clientes_abonos(self, limite: int = 10) -> List[Dict[str, Any]]:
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
                "cliente": row[0],
                "total_abonado": float(row[1] or 0),
                "prestamos": row[2],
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
                COUNT(DISTINCT CASE WHEN p.estado = 'pagado' THEN p.id END) as
                prestamos_pagados,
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
                "cliente": row[0],
                "prestamos": row[1],
                "prestado": float(row[2] or 0),
                "abonado": float(row[3] or 0),
                "pagados": row[4],
                "puntaje": row[5],
            }
            for row in rows
        ]

    def obtener_top_deudores(self, limite: int = 5) -> List[Dict[str, Any]]:
        """
        Obtiene los clientes con mayor saldo pendiente (deuda activa).
        OPTIMIZADO: Usa calcular_saldo_lote() en vez de N llamadas individuales.
        """
        from app.domain.services import get_financial_service

        financial_svc = get_financial_service()

        # Obtener préstamos activos
        prestamos = self.loan_repo.get_active_loans()
        prestamo_ids = [p.id for p in prestamos]

        # BATCH: Calcular todos los saldos en 2 queries
        saldos_lote = (
            financial_svc.calcular_saldo_lote(prestamo_ids) if prestamo_ids else {}
        )

        # Calcular saldo pendiente por cliente
        saldos_por_cliente: Dict[str, float] = {}
        cartera_total = 0.0

        for p in prestamos:
            saldo_info = saldos_lote.get(p.id)
            saldo = float(saldo_info.total) if saldo_info else 0

            if saldo > 0:
                cliente = p.nombre_cliente
                saldos_por_cliente[cliente] = saldos_por_cliente.get(cliente, 0) + saldo
                cartera_total += saldo

        # Ordenar por saldo descendente y tomar top N
        top_deudores = sorted(
            saldos_por_cliente.items(), key=lambda x: x[1], reverse=True
        )[:limite]

        # Calcular porcentaje de concentración y asignar color de riesgo
        resultado = []
        for cliente, saldo in top_deudores:
            pct = (saldo / cartera_total * 100) if cartera_total > 0 else 0

            # Asignar color según nivel de riesgo
            if pct >= 20:
                color = "#ef4444"  # Rojo - Alto riesgo
                nivel = "alto"
            elif pct >= 10:
                color = "#f97316"  # Naranja - Riesgo medio
                nivel = "medio"
            else:
                color = "#10b981"  # Verde - Bajo riesgo
                nivel = "bajo"

            resultado.append(
                {
                    "cliente": cliente,
                    "saldo": saldo,
                    "porcentaje": round(pct, 1),
                    "color": color,
                    "nivel_riesgo": nivel,
                }
            )

        return resultado

    def obtener_kpis_alertas(self) -> Dict[str, Any]:
        """
        Calcula KPIs para el centro de alertas basándose en cálculos reales de saldo.

        Returns:
            Diccionario con métricas de alertas
        """
        # Reutilizamos la lógica de alertas que ya calcula saldos pendientes
        # correctamente
        # Esto evita sumar el monto original del préstamo com "mora"
        proximos_data, vencidos_data = self.obtener_alertas_sistema_ambas()

        # 1. Cartera en Mora (Suma de saldos pendientes de préstamos vencidos)
        prestamos_vencidos = len(vencidos_data)
        cartera_mora = sum(Decimal(str(item[4])) for item in vencidos_data if item[4])

        # 2. Próximos Vencimientos (Conteo)
        proximos_vencimientos = len(proximos_data)

        # 3. Tasa de Recuperación Global
        # (Total Capital Abonado / Total Capital Prestado en créditos cerrados o
        # activos)
        query_prestado = "SELECT COALESCE(SUM(monto), 0) FROM prestamos WHERE estado != 'anulado'"  # noqa: E501
        total_prestado = Decimal(str(execute_query(query_prestado, one=True)[0] or 0))

        query_abonado = """
            SELECT COALESCE(SUM(
                CASE
                    WHEN tipo IN ('capital', 'abono_capital') THEN monto
                    WHEN tipo IN ('total', 'cuota') THEN monto_capital
                    ELSE 0
                END
            ), 0) FROM abonos
        """
        total_capital_abonado = Decimal(
            str(execute_query(query_abonado, one=True)[0] or 0)
        )

        if total_prestado > 0:
            tasa = total_capital_abonado / total_prestado * 100
        else:
            tasa = Decimal("0")

        return {
            "prestamos_vencidos": prestamos_vencidos,
            "cartera_mora": float(cartera_mora),
            "proximos_vencimientos": proximos_vencimientos,
            "tasa_recuperacion": float(tasa.quantize(Decimal("0.1"))),
        }

    # =========================================================================
    # PROYECCIONES
    # =========================================================================

    def proyectar_capital_reinvertido(self, meses: int = 12) -> List[Dict[str, Any]]:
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

            proyeccion.append(
                {
                    "mes": mes_str,
                    "proyectado": float(
                        promedio * Decimal(str(1 + i * 0.02))
                    ),  # 2% crecimiento
                    "tipo": "proyeccion",
                }
            )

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


# =============================================================================
# FUNCIONES CACHEADAS PARA ALTO RENDIMIENTO
# =============================================================================


@cached(timeout=300, key_prefix="dashboard")
def get_cached_kpis() -> Dict[str, Any]:
    """
    Obtiene KPIs del dashboard con caché de 5 minutos.
    Reduce significativamente las consultas a la BD.
    """
    return get_statistics_service().obtener_kpis_dashboard()


@cached(timeout=600, key_prefix="stats")
def get_cached_ganancias_mensuales(meses: int = 12) -> List[Dict[str, Any]]:
    """Ganancias mensuales cacheadas por 10 minutos."""
    return get_statistics_service().obtener_ganancias_mensuales(meses)


@cached(timeout=600, key_prefix="stats")
def get_cached_rotacion_cartera(meses: int = 12) -> List[Dict[str, Any]]:
    """Rotación de cartera cacheada por 10 minutos."""
    return get_statistics_service().obtener_rotacion_cartera(meses)


@cached(timeout=300, key_prefix="dashboard")
def get_cached_comparativa_clientes() -> List[Dict[str, Any]]:
    """Comparativa clientes cacheada por 5 minutos."""
    return get_statistics_service().obtener_comparativa_clientes()


@cached(timeout=300, key_prefix="dashboard")
def get_cached_ganancias_extras() -> float:
    """Ganancias extras cacheadas por 5 minutos."""
    return get_statistics_service().obtener_ganancias_extras()


@cached(timeout=300, key_prefix="dashboard")
def get_cached_total_condonaciones() -> Dict[str, Decimal]:
    """Total condonaciones cacheado por 5 minutos."""
    return get_statistics_service().obtener_total_condonaciones()


@cached(timeout=300, key_prefix="dashboard")
def get_cached_top_deudores(limite: int = 5) -> List[Dict[str, Any]]:
    """Top deudores cacheado por 5 minutos."""
    return get_statistics_service().obtener_top_deudores(limite)


@cached(timeout=120, key_prefix="dashboard")
def get_cached_alertas_vencidas() -> List:
    """Alertas de vencimiento cacheadas por 2 minutos."""
    return get_statistics_service().obtener_alertas_sistema(solo_proximas=False)


def invalidar_cache_estadisticas():
    """
    Invalida todo el caché de estadísticas.
    Llamar después de operaciones que modifican préstamos o abonos.
    """
    cache.clear()
