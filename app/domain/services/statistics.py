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

from decimal import Decimal, ROUND_CEILING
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

        # Excluir únicamente anulados de la cartera operativa. Los préstamos
        # refinanciados/consolidados no son activos por su estado.
        ids_activos = [
            r[0]
            for r in todos
            if r[1] not in ("refinanciado", "consolidado", "anulado")
        ]

        # BATCH: Calcular todos los saldos en 2 queries (en vez de N)
        saldos_lote = (
            financial_svc.calcular_saldo_lote(ids_activos) if ids_activos else {}
        )

        prestamos_activos_count = 0
        cartera_activa = Decimal("0")
        interes_pendiente = Decimal("0")

        for pid in ids_activos:
            saldo = saldos_lote.get(pid)
            if not saldo:
                continue

            if saldo.total > 1.0:
                prestamos_activos_count += 1
                cartera_activa += saldo.capital_pendiente
                interes_pendiente += saldo.interes_corriente

        # Total histórico sin duplicar préstamos derivados de reestructuraciones.
        query_total = """
            SELECT COALESCE(SUM(p.monto), 0)
            FROM prestamos p
            WHERE COALESCE(p.estado, 'activo') <> 'anulado'
              AND NOT EXISTS (
                  SELECT 1 FROM refinanciamientos r
                  WHERE r.prestamo_refinanciado_id = p.id
              )
              AND NOT EXISTS (
                  SELECT 1 FROM consolidaciones c
                  WHERE c.prestamo_consolidado_id = p.id
              )
        """
        inversion_total = Decimal(str(execute_query(query_total, one=True)[0] or 0))

        # Recuperación histórica: los pagos reales no dejan de ser cobros
        # porque el préstamo se haya refinanciado o consolidado después.
        total_recuperado = self.payment_repo.get_total_recovered()
        capital_recuperado = self.payment_repo.get_total_capital_recovered()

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
            tasa_recuperacion = (capital_recuperado / inversion_total * 100).quantize(
                Decimal("0.1")
            )
        else:
            tasa_recuperacion = Decimal("0")

        # Tasa de retorno promedio
        query_tasa = """
            SELECT COALESCE(
                SUM(monto * interes) / NULLIF(SUM(monto), 0),
                0
            )
            FROM prestamos
            WHERE COALESCE(estado, 'activo') = 'activo' AND monto > 0
        """
        tasa_retorno = Decimal(str(execute_query(query_tasa, one=True)[0] or 0))

        # Cartera Pagada = Inversión Total - Cartera Activa
        prestamos_pagados = sum(1 for row in todos if row[1] == "pagado")

        return {
            "prestamos_activos": prestamos_activos_count,
            "prestamos_activos_conteo": prestamos_activos_count,
            "prestamos_pagados": prestamos_pagados,
            "cartera_activa": float(cartera_activa),
            "capital_total": float(cartera_activa),
            "cartera_pagada": float(capital_recuperado),
            "cartera_total": float(inversion_total),
            "inversion_total": float(inversion_total),
            "ganancias_totales": float(ganancias),
            "total_recuperado": float(total_recuperado),
            "capital_recuperado": float(capital_recuperado),
            "interes_pendiente": float(interes_pendiente),
            "interes_estimado": float(interes_pendiente),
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
                    THEN monto ELSE COALESCE(monto_interes, 0) END) as interes_directo,
                SUM(COALESCE(monto_interes_mora, 0)) as interes_mora,
                SUM(COALESCE(monto_interes_extra, 0)) as extras
            FROM abonos
            WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
              AND date(fecha) <= date(?)
            GROUP BY strftime('%Y-%m', fecha)
            ORDER BY mes DESC
            LIMIT ?
        """
        rows = execute_query(query, (date.today().isoformat(), meses))

        resultado = []
        for row in rows:
            total = (
                Decimal(str(row[1] or 0)) + Decimal(str(row[2] or 0))
            )
            resultado.append(
                {
                    "mes": row[0],
                    "interes_corriente": float(row[1] or 0),
                    "interes_mora": float(row[2] or 0),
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
        query = """
            SELECT COALESCE(SUM(monto_interes_extra), 0)
            FROM abonos
            WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
              AND date(fecha) <= date(?)
        """
        row = execute_query(query, (date.today().isoformat(),), one=True)
        return float(row[0] or 0)

    def obtener_alertas_sistema(self, solo_proximas: bool = True) -> List[Tuple]:
        """
        Retorna alertas de pago (próximas o vencidas).
        """
        proximas, vencidas = self.obtener_alertas_sistema_ambas()
        return proximas if solo_proximas else vencidas

    def obtener_alertas_sistema_ambas(self) -> Tuple[List[Tuple], List[Tuple]]:
        """Calcula alertas según cuotas contractuales y pagos aplicados.

        Cuando un préstamo tiene cuotas, la deuda vencida es la suma de las
        cuotas cuyo vencimiento ya pasó menos los pagos que pueden cubrirlas.
        Para préstamos sin cuotas solo se puede determinar vencimiento si
        existe una fecha de vencimiento explícita.
        """
        from app.domain.services import get_financial_service

        financial_svc = get_financial_service()
        hoy = date.today()
        ventana_proxima = self._obtener_ventana_alerta()

        # Obtener todos los préstamos activos
        prestamos = self.loan_repo.get_active_loans()
        if not prestamos:
            return [], []

        prestamo_ids = [p.id for p in prestamos]
        pagos_por_prestamo = self.payment_repo.get_by_loans_batch(prestamo_ids)
        saldos_lote = financial_svc.calcular_saldo_lote(prestamo_ids)

        condonaciones = {}
        for ids_chunk in chunked(prestamo_ids):
            placeholders = ", ".join("?" for _ in ids_chunk)
            query_condonaciones = f"""
                SELECT id,
                       COALESCE(capital_condonado, 0),
                       COALESCE(interes_corriente_condonado, 0),
                       COALESCE(interes_mora_condonado, 0)
                FROM prestamos
                WHERE id IN ({placeholders})
            """
            condonaciones.update(
                {
                    row[0]: Decimal(str(row[1] or 0))
                    + Decimal(str(row[2] or 0))
                    + Decimal(str(row[3] or 0))
                    for row in execute_query(query_condonaciones, tuple(ids_chunk))
                }
            )

        alertas_proximas = []
        alertas_vencidas = []

        for p in prestamos:
            pagos = pagos_por_prestamo.get(p.id, [])
            pagos_reales = []
            for pago in pagos:
                tipo = pago.tipo.value if hasattr(pago.tipo, "value") else pago.tipo
                if (
                    tipo in self.payment_repo.REAL_PAYMENT_TYPES
                    and pago.fecha <= hoy
                ):
                    pagos_reales.append(pago)

            if p.cuotas and p.cuotas > 0:
                ultima_fecha_pago = max(
                    (pago.fecha for pago in pagos_reales),
                    default=None,
                )
                saldo_info = saldos_lote.get(p.id)
                cuotas_calendario = p.cuotas
                fecha_calendario = p.fecha
                fecha_primer_pago = p.fecha_vencimiento
                if ultima_fecha_pago and saldo_info:
                    capital_periodo = Decimal(str(p.monto)) / Decimal(str(p.cuotas))
                    cuotas_calendario = int(
                        (
                            saldo_info.capital_pendiente / capital_periodo
                        ).to_integral_value(rounding=ROUND_CEILING)
                    )
                    if cuotas_calendario <= 0:
                        continue
                    fecha_calendario = ultima_fecha_pago
                    fecha_primer_pago = None
                calendario = financial_svc.generar_tabla_amortizacion(
                    monto=Decimal(str(p.monto)),
                    tasa_interes=Decimal(str(p.interes)),
                    num_cuotas=cuotas_calendario,
                    fecha_inicio=fecha_calendario,
                    frecuencia=p.frecuencia_pago,
                    fecha_primer_pago=fecha_primer_pago,
                    saldo_inicial=(
                        saldo_info.capital_pendiente if ultima_fecha_pago else None
                    ),
                    capital_periodo=(
                        Decimal(str(p.monto)) / Decimal(str(p.cuotas))
                        if ultima_fecha_pago
                        else None
                    ),
                )
                cuotas_vencidas = [
                    cuota
                    for cuota in calendario
                    if datetime.strptime(cuota["fecha"], "%Y-%m-%d").date() <= hoy
                ]
                cuotas_futuras = [
                    cuota
                    for cuota in calendario
                    if datetime.strptime(cuota["fecha"], "%Y-%m-%d").date() > hoy
                ]
                total_cuotas_vencidas = sum(
                    (Decimal(str(cuota["cuota"])) for cuota in cuotas_vencidas),
                    Decimal("0"),
                )
                total_pagado = (
                    Decimal("0")
                    if ultima_fecha_pago
                    else sum(
                        (pago.monto for pago in pagos_reales), Decimal("0")
                    )
                )
                credito_condonaciones = condonaciones.get(p.id, Decimal("0"))
                deuda_vencida = max(
                    Decimal("0"),
                    total_cuotas_vencidas
                    - min(
                        total_cuotas_vencidas,
                        total_pagado + credito_condonaciones,
                    ),
                )

                if deuda_vencida > 0 and cuotas_vencidas:
                    primera_vencida = cuotas_vencidas[0]["fecha"]
                    dias = (
                        hoy
                        - datetime.strptime(primera_vencida, "%Y-%m-%d").date()
                    ).days
                    alertas_vencidas.append(
                        (
                            p.id,
                            p.nombre_cliente,
                            primera_vencida,
                            dias,
                            float(deuda_vencida),
                            float(p.monto),
                        )
                    )
                elif cuotas_futuras:
                    proxima = cuotas_futuras[0]
                    proxima_fecha = datetime.strptime(
                        proxima["fecha"], "%Y-%m-%d"
                    ).date()
                    diferencia = (proxima_fecha - hoy).days
                    if 0 <= diferencia <= ventana_proxima:
                        alertas_proximas.append(
                            (
                                p.id,
                                p.nombre_cliente,
                                proxima["fecha"],
                                diferencia,
                                float(proxima["cuota"]),
                                float(p.monto),
                            )
                        )
                continue

            ultima_fecha = max(
                (pago.fecha for pago in pagos_reales),
                default=None,
            )
            proxima_fecha = financial_svc.calcular_proximo_vencimiento(
                fecha_prestamo=p.fecha,
                fecha_primer_pago=p.fecha_vencimiento,
                fecha_ultimo_pago=ultima_fecha,
                frecuencia=p.frecuencia_pago,
            )
            diferencia = (proxima_fecha - hoy).days
            saldo_info = saldos_lote.get(p.id)
            saldo = saldo_info.total if saldo_info else Decimal("0")
            if saldo <= 0:
                continue
            alerta = (
                p.id,
                p.nombre_cliente,
                proxima_fecha.isoformat(),
                abs(diferencia),
                float(saldo),
                float(p.monto),
            )
            if 0 <= diferencia <= ventana_proxima:
                alertas_proximas.append(alerta)
            elif diferencia < 0:
                alertas_vencidas.append(alerta)

        return alertas_proximas, alertas_vencidas

    @staticmethod
    def _obtener_ventana_alerta() -> int:
        """Obtiene la ventana de próximos vencimientos configurada."""
        return 7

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
            WITH prestamos_resumen AS (
                SELECT
                    nombre_cliente,
                    COUNT(*) AS total_prestamos,
                    SUM(monto) AS total_prestado,
                    SUM(CASE WHEN estado = 'pagado' THEN 1 ELSE 0 END)
                        AS prestamos_pagados
                FROM prestamos
                WHERE estado IN ('activo', 'pagado')
                GROUP BY nombre_cliente
            ), pagos_resumen AS (
                SELECT
                    p.nombre_cliente,
                    COALESCE(SUM(a.monto), 0) AS total_abonado
                FROM prestamos p
                LEFT JOIN abonos a
                    ON a.prestamo_id = p.id
                   AND a.tipo IN (
                       'capital', 'interes', 'total', 'mixto', 'capital_interes'
                   )
                WHERE p.estado IN ('activo', 'pagado')
                GROUP BY p.nombre_cliente
            )
            SELECT
                pr.nombre_cliente,
                pr.total_prestamos,
                pr.total_prestado,
                COALESCE(pa.total_abonado, 0),
                pr.prestamos_pagados,
                c.puntaje_crediticio
            FROM prestamos_resumen pr
            LEFT JOIN pagos_resumen pa ON pa.nombre_cliente = pr.nombre_cliente
            LEFT JOIN clientes c ON c.nombre = pr.nombre_cliente
            ORDER BY pr.total_prestado DESC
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

            if saldo > 1.0:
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
        query_prestado = """
            SELECT COALESCE(SUM(p.monto), 0)
            FROM prestamos p
            WHERE COALESCE(p.estado, 'activo') <> 'anulado'
              AND NOT EXISTS (
                  SELECT 1 FROM refinanciamientos r
                  WHERE r.prestamo_refinanciado_id = p.id
              )
              AND NOT EXISTS (
                  SELECT 1 FROM consolidaciones c
                  WHERE c.prestamo_consolidado_id = p.id
              )
        """
        total_prestado = Decimal(str(execute_query(query_prestado, one=True)[0] or 0))

        query_abonado = """
            SELECT COALESCE(SUM(
                CASE
                    WHEN tipo = 'capital' THEN monto
                    WHEN tipo IN ('total', 'mixto', 'capital_interes')
                        THEN monto_capital
                    ELSE 0
                END
            ), 0)
            FROM abonos
            WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
              AND date(fecha) <= date(?)
        """
        total_capital_abonado = Decimal(
            str(
                execute_query(
                    query_abonado,
                    (date.today().isoformat(),),
                    one=True,
                )[0]
                or 0
            )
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
            WHERE estado <> 'anulado'
              AND NOT EXISTS (
                  SELECT 1 FROM refinanciamientos r
                  WHERE r.prestamo_refinanciado_id = prestamos.id
              )
              AND NOT EXISTS (
                  SELECT 1 FROM consolidaciones c
                  WHERE c.prestamo_consolidado_id = prestamos.id
              )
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
                        Decimal(str(promedio)) * Decimal(str(1 + i * 0.02))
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
