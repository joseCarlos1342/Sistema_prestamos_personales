# -*- coding: utf-8 -*-
"""
Servicio de Flujo de Caja
=========================

Proyección y análisis de flujo de caja:
- Ingresos proyectados de préstamos
- Egresos y gastos
- Alertas de liquidez
- Balance proyectado

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from decimal import Decimal
from datetime import date, datetime, timedelta
from typing import Dict, Any, Optional, List
import logging

from app.infrastructure.database.connection import (
    execute_query,
    execute_write,
)
from app.domain.services.financial import get_financial_service

logger = logging.getLogger(__name__)


class CashflowService:
    """
    Servicio para proyección y análisis de flujo de caja.
    """

    DIAS_POR_FRECUENCIA = {
        "mensual": 30,
        "quincenal": 15,
    }

    def __init__(self):
        pass

    # =========================================================================
    # PROYECCIÓN DE FLUJO DE CAJA
    # =========================================================================

    def calcular_flujo_proyectado(self, dias_proyeccion: int = 90) -> Dict[str, Any]:
        """
        Calcula el flujo de caja proyectado.

        Args:
            dias_proyeccion: Días a proyectar hacia adelante

        Returns:
            Diccionario con flujo diario proyectado
        """
        fecha_inicio = date.today()
        fecha_fin = fecha_inicio + timedelta(days=dias_proyeccion)

        # Obtener saldo actual
        saldo_actual = self._obtener_saldo_actual()

        # Proyectar ingresos de préstamos
        ingresos_proyectados = self._proyectar_ingresos_prestamos(
            fecha_inicio, fecha_fin
        )

        # Obtener movimientos manuales (gastos, egresos)
        movimientos_manuales = self._obtener_movimientos_proyectados(
            fecha_inicio.isoformat(), fecha_fin.isoformat()
        )

        # Construir flujo diario
        flujo_diario = self._construir_flujo_diario(
            fecha_inicio,
            dias_proyeccion,
            saldo_actual,
            ingresos_proyectados,
            movimientos_manuales,
        )

        # Calcular resumen
        total_ingresos = sum(d["ingresos"] for d in flujo_diario)
        total_egresos = sum(d["egresos"] for d in flujo_diario)
        saldo_final = flujo_diario[-1]["saldo_final"] if flujo_diario else saldo_actual

        return {
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_fin.isoformat(),
            "saldo_inicial": float(saldo_actual),
            "saldo_final": float(saldo_final),
            "saldo_final_proyectado": float(saldo_final),  # Alias
            "total_ingresos": float(total_ingresos),
            "total_ingresos_proyectados": float(total_ingresos),  # Alias
            "total_egresos": float(total_egresos),
            "total_egresos_proyectados": float(total_egresos),  # Alias
            "flujo_neto": float(total_ingresos - total_egresos),
            "dias_proyeccion": dias_proyeccion,
            "flujo_diario": flujo_diario,
        }

    def _obtener_saldo_actual(self) -> Decimal:
        """Obtiene el saldo actual en caja."""
        # 1. Obtener saldo base configurado (puede ser 0 para "empezar de cero")
        saldo_configurado = Decimal("0")
        config_val = self.get_config("saldo_inicial")
        if config_val:
            try:
                saldo_configurado = Decimal(str(config_val))
            except Exception:
                pass

        # 2. Calcular saldo basado en préstamos y abonos
        query_prestamos = """
            SELECT COALESCE(SUM(p.monto), 0)
            FROM prestamos p
            WHERE NOT EXISTS (
                SELECT 1 FROM refinanciamientos r
                WHERE r.prestamo_refinanciado_id = p.id
            )
              AND NOT EXISTS (
                SELECT 1 FROM consolidaciones c
                WHERE c.prestamo_consolidado_id = p.id
            )
        """
        row = execute_query(query_prestamos, one=True)
        capital_prestado = Decimal(str(row[0] or 0))

        query_abonos = """
            SELECT COALESCE(SUM(monto), 0) FROM abonos
            WHERE tipo NOT IN (
                'refinanciamiento', 'consolidacion', 'condonacion_capital',
                'condonacion_interes'
            )
        """
        row = execute_query(query_abonos, one=True)
        total_abonado = Decimal(str(row[0] or 0))

        saldo_calculado = total_abonado - capital_prestado

        # 3. Sumar movimientos manuales de flujo de caja (ingresos - egresos)
        query_movimientos = """
            SELECT
                COALESCE(
                    SUM(CASE WHEN tipo_movimiento = 'INGRESO'
                        THEN monto ELSE 0 END),
                    0
                ) - COALESCE(
                    SUM(CASE WHEN tipo_movimiento = 'EGRESO'
                        THEN monto ELSE 0 END),
                    0
                )
            FROM movimientos_flujo_caja
            WHERE esta_obsoleto = 0
        """
        try:
            row = execute_query(query_movimientos, one=True)
            saldo_movimientos = Decimal(str(row[0] or 0))
        except Exception:
            saldo_movimientos = Decimal("0")

        # 4. Saldo final = Configurado + Calculado + Movimientos
        return saldo_configurado + saldo_calculado + saldo_movimientos

    def _proyectar_ingresos_prestamos(
        self, fecha_inicio: date, fecha_fin: date
    ) -> List[Dict[str, Any]]:
        """Proyecta ingresos esperados de préstamos activos."""
        ingresos = []

        # Obtener préstamos activos
        query = """
            SELECT p.id, p.nombre_cliente, p.monto, p.interes, p.fecha,
                   p.cuotas, p.frecuencia_pago,
                   MAX(CASE
                       WHEN a.tipo NOT IN (
                            'refinanciamiento', 'consolidacion', 'condonacion_capital',
                           'condonacion_interes'
                       ) THEN a.fecha
                   END) AS ultima_fecha,
                   COUNT(CASE
                       WHEN a.tipo NOT IN (
                            'refinanciamiento', 'consolidacion', 'condonacion_capital',
                           'condonacion_interes'
                       ) THEN 1
                   END) AS cantidad_pagos
            FROM prestamos p
            LEFT JOIN abonos a ON a.prestamo_id = p.id
            WHERE p.estado = 'activo'
            GROUP BY p.id
        """
        prestamos = execute_query(query)
        financial_svc = get_financial_service()
        saldos = financial_svc.calcular_saldo_lote([p[0] for p in prestamos])

        for p in prestamos:
            prestamo_id = p[0]
            cliente = p[1]
            interes = Decimal(str(p[3]))
            fecha_prestamo = self._parse_date(p[4]) or fecha_inicio
            cuotas = p[5]
            frecuencia = p[6] or "mensual"

            saldo_info = saldos.get(prestamo_id)
            saldo = (
                max(Decimal("0"), saldo_info.capital_pendiente)
                if saldo_info
                else Decimal("0")
            )
            if saldo <= 0:
                continue

            cantidad_pagos = p[8] or 0
            prob_pago = (
                0.95
                if cantidad_pagos >= 6
                else 0.85
                if cantidad_pagos >= 3
                else 0.70
                if cantidad_pagos >= 1
                else 0.50
            )

            # Proyectar pagos
            pagos = self._proyectar_pagos_prestamo(
                prestamo_id,
                cliente,
                saldo,
                interes,
                fecha_prestamo,
                frecuencia,
                cuotas,
                Decimal(str(p[2] or 0)),
                fecha_inicio,
                fecha_fin,
                self._parse_date(p[7]) if p[7] else None,
                prob_pago,
            )
            ingresos.extend(pagos)

        return ingresos

    def _proyectar_pagos_prestamo(
        self,
        prestamo_id: int,
        cliente: str,
        saldo: Decimal,
        interes: Decimal,
        fecha_prestamo: date,
        frecuencia: str,
        cuotas: Optional[int],
        monto_original: Decimal,
        fecha_inicio: date,
        fecha_fin: date,
        fecha_ultimo_pago: Optional[date] = None,
        prob_pago: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """Proyecta pagos futuros de un préstamo."""
        pagos = []
        dias_periodo = self.DIAS_POR_FRECUENCIA.get(frecuencia, 30)

        # Obtener última fecha de pago
        if fecha_ultimo_pago is None and prob_pago is None:
            fecha_ultimo_pago = self._obtener_fecha_ultimo_pago(prestamo_id)
        if fecha_ultimo_pago is None:
            fecha_ultimo_pago = fecha_prestamo

        # Calcular probabilidad de pago basada en historial
        if prob_pago is None:
            prob_pago = self._calcular_probabilidad_pago(prestamo_id)

        # Proyectar hasta que se agote el saldo o llegue a fecha_fin
        fecha_pago = fecha_ultimo_pago + timedelta(days=dias_periodo)
        saldo_restante = saldo
        financial_svc = get_financial_service()

        while fecha_pago <= fecha_fin and saldo_restante > 0:
            if fecha_pago >= fecha_inicio:
                pago = financial_svc.calcular_pago_lineal(
                    monto=monto_original,
                    tasa_interes=interes,
                    saldo_capital=saldo_restante,
                    num_cuotas=cuotas,
                    frecuencia=frecuencia,
                )
                capital_cuota = pago["capital"]
                interes_periodo = pago["interes"]
                monto_esperado = pago["total"]

                pagos.append(
                    {
                        "fecha": fecha_pago.isoformat(),
                        "prestamo_id": prestamo_id,
                        "cliente": cliente,
                        "monto": float(monto_esperado),
                        "capital": float(capital_cuota),
                        "interes": float(interes_periodo),
                        "probabilidad": prob_pago,
                        "tipo": "INGRESO",
                    }
                )

                saldo_restante -= capital_cuota

            fecha_pago += timedelta(days=dias_periodo)

        return pagos

    def _obtener_movimientos_proyectados(
        self, fecha_inicio: str, fecha_fin: str
    ) -> List[Dict[str, Any]]:
        """Obtiene movimientos manuales proyectados."""
        try:
            query = """
                SELECT id, fecha_movimiento, tipo_movimiento, concepto,
                       monto, cliente_nombre
                FROM movimientos_flujo_caja
                WHERE fecha_movimiento BETWEEN ? AND ?
                AND esta_obsoleto = 0
                ORDER BY fecha_movimiento
            """
            rows = execute_query(query, (fecha_inicio, fecha_fin))

            return [
                {
                    "id": row[0],
                    "fecha": row[1],
                    "tipo": row[2],
                    "concepto": row[3],
                    "monto": float(row[4]),
                    "cliente": row[5],
                }
                for row in rows
            ]
        except Exception:
            return []

    def _construir_flujo_diario(
        self,
        fecha_inicio: date,
        dias: int,
        saldo_inicial: Decimal,
        ingresos: List[Dict],
        movimientos: List[Dict],
    ) -> List[Dict[str, Any]]:
        """Construye el flujo de caja diario."""
        flujo = []
        saldo = saldo_inicial

        # Agrupar ingresos por fecha
        ingresos_por_fecha = {}
        for ing in ingresos:
            fecha = ing["fecha"]
            if fecha not in ingresos_por_fecha:
                ingresos_por_fecha[fecha] = []
            ingresos_por_fecha[fecha].append(ing)

        # Agrupar movimientos por fecha
        movimientos_por_fecha = {}
        for mov in movimientos:
            fecha = mov["fecha"]
            if fecha not in movimientos_por_fecha:
                movimientos_por_fecha[fecha] = []
            movimientos_por_fecha[fecha].append(mov)

        for i in range(dias):
            fecha = (fecha_inicio + timedelta(days=i)).isoformat()

            # Calcular ingresos del día
            ingresos_dia = ingresos_por_fecha.get(fecha, [])
            total_ingresos = sum(
                ing["monto"] * ing.get("probabilidad", 1.0) for ing in ingresos_dia
            )

            # Calcular egresos del día
            movs_dia = movimientos_por_fecha.get(fecha, [])
            egresos = sum(m["monto"] for m in movs_dia if m["tipo"] == "EGRESO")
            ingresos_manual = sum(
                m["monto"] for m in movs_dia if m["tipo"] == "INGRESO"
            )

            total_ingresos += ingresos_manual

            # Registrar saldo inicial del día
            saldo_item_inicial = saldo

            # Actualizar saldo
            saldo = saldo + Decimal(str(total_ingresos)) - Decimal(str(egresos))

            flujo.append(
                {
                    "fecha": fecha,
                    "saldo_inicial": float(
                        saldo_item_inicial.quantize(Decimal("0.01"))
                    ),
                    "ingresos": round(total_ingresos, 2),
                    "egresos": round(egresos, 2),
                    "saldo_final": float(saldo.quantize(Decimal("0.01"))),
                    "detalle_ingresos": ingresos_dia,
                    "detalle_movimientos": movs_dia,
                    "movimientos": movs_dia,  # Alias
                }
            )

        return flujo

    # =========================================================================
    # ALERTAS DE FLUJO DE CAJA
    # =========================================================================

    def generar_alertas(
        self, flujo: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Genera alertas basadas en el flujo de caja proyectado.

        Returns:
            Lista de alertas
        """
        alertas = []
        dias_config = self.get_config("dias_proyeccion")
        dias = int(dias_config) if dias_config else 90
        if flujo is None:
            flujo = self.calcular_flujo_proyectado(dias)

        # Alerta de saldo negativo
        for dia in flujo["flujo_diario"]:
            if dia["saldo_final"] < 0:
                alertas.append(
                    {
                        "tipo": "SALDO_NEGATIVO",
                        "prioridad": "ALTA",
                        "fecha": dia["fecha"],
                        "mensaje": f"Saldo negativo proyectado: ${dia['saldo_final']:,.2f}",  # noqa: E501
                        "monto": dia["saldo_final"],
                    }
                )
                break  # Solo primera ocurrencia

        # Alerta de bajo saldo (menos de X)
        umbral_bajo = 1000000  # 1M
        for dia in flujo["flujo_diario"][:30]:  # Próximos 30 días
            if 0 < dia["saldo_final"] < umbral_bajo:
                alertas.append(
                    {
                        "tipo": "SALDO_BAJO",
                        "prioridad": "MEDIA",
                        "fecha": dia["fecha"],
                        "mensaje": f"Saldo bajo proyectado: ${dia['saldo_final']:,.2f}",
                        "monto": dia["saldo_final"],
                    }
                )
                break

        return alertas

    def fecha_para_objetivo_liquidez(
        self, monto_objetivo: float, dias_proyeccion: int = 365
    ) -> Optional[str]:
        """
        Calcula cuándo se alcanzará un monto objetivo.

        Args:
            monto_objetivo: Monto a alcanzar
            dias_proyeccion: Días máximos a proyectar

        Returns:
            Fecha en formato ISO o None si no se alcanza
        """
        flujo = self.calcular_flujo_proyectado(dias_proyeccion)

        for dia in flujo["flujo_diario"]:
            if dia["saldo_final"] >= monto_objetivo:
                return dia["fecha"]

        return None

    # =========================================================================
    # MOVIMIENTOS MANUALES
    # =========================================================================

    def registrar_movimiento(
        self,
        fecha: str,
        tipo: str,
        concepto: str,
        monto: float,
        cliente: str = None,
        observaciones: str = None,
    ) -> int:
        """
        Registra un movimiento manual proyectado.

        Args:
            fecha: Fecha del movimiento (YYYY-MM-DD)
            tipo: 'INGRESO' o 'EGRESO'
            concepto: Descripción
            monto: Monto
            cliente: Cliente asociado (opcional)
            observaciones: Notas adicionales

        Returns:
            ID del movimiento creado
        """
        query = """
            INSERT INTO movimientos_flujo_caja
            (fecha_movimiento, tipo_movimiento, concepto, monto,
             cliente_nombre, observaciones, es_automatico, esta_obsoleto)
            VALUES (?, ?, ?, ?, ?, ?, 0, 0)
        """
        return execute_write(
            query, (fecha, tipo, concepto, monto, cliente, observaciones)
        )

    def eliminar_movimiento(self, movimiento_id: int) -> bool:
        """
        Elimina un movimiento proyectado.

        Args:
            movimiento_id: ID del movimiento

        Returns:
            True si se eliminó
        """
        query = "DELETE FROM movimientos_flujo_caja WHERE id = ? AND es_automatico = 0"
        affected = execute_write(query, (movimiento_id,))
        return affected > 0

    # =========================================================================
    # MÉTODOS AUXILIARES
    # =========================================================================

    def _obtener_saldo_prestamo(self, prestamo_id: int) -> Decimal:
        """Obtiene el saldo pendiente de un préstamo."""
        return get_financial_service().calcular_saldo_pendiente(
            prestamo_id
        ).capital_pendiente

    def _obtener_fecha_ultimo_pago(self, prestamo_id: int) -> Optional[date]:
        """Obtiene la fecha del último pago."""
        query = """
            SELECT MAX(fecha) FROM abonos
            WHERE prestamo_id = ?
            AND tipo NOT IN (
                'refinanciamiento', 'consolidacion',
                'condonacion_capital', 'condonacion_interes'
            )
        """
        row = execute_query(query, (prestamo_id,), one=True)
        if row and row[0]:
            return self._parse_date(row[0])
        return None

    def _calcular_probabilidad_pago(self, prestamo_id: int) -> float:
        """Calcula la probabilidad de pago basada en historial."""
        query = """
            SELECT COUNT(*) FROM abonos
            WHERE prestamo_id = ?
            AND tipo NOT IN (
                'refinanciamiento', 'consolidacion',
                'condonacion_capital', 'condonacion_interes'
            )
        """
        row = execute_query(query, (prestamo_id,), one=True)
        num_pagos = row[0] or 0

        # Más pagos = mayor probabilidad
        if num_pagos >= 6:
            return 0.95
        elif num_pagos >= 3:
            return 0.85
        elif num_pagos >= 1:
            return 0.70
        else:
            return 0.50

    @staticmethod
    def _parse_date(value) -> Optional[date]:
        """Parsea una fecha."""
        if value is None:
            return None
        if isinstance(value, date):
            return value
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, str):
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None
        return None

    def get_summary(self, flujo: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Obtiene un resumen rápido del estado del flujo de caja.
        """
        # Leer días de proyección desde configuración (default: 90)
        dias_config = self.get_config("dias_proyeccion")
        dias_horizonte = int(dias_config) if dias_config else 90
        if flujo is None:
            flujo = self.calcular_flujo_proyectado(dias_horizonte)
        alertas_db = self.get_active_alerts()

        # Calcular intereses 30d y totales
        intereses_totales = 0
        intereses_30d = 0
        fecha_30d = (date.today() + timedelta(days=30)).isoformat()

        for dia in flujo["flujo_diario"]:
            intereses_dia = sum(
                ing.get("interes", 0) * ing.get("probabilidad", 1.0)
                for ing in dia.get("detalle_ingresos", [])
            )
            intereses_totales += intereses_dia
            if dia["fecha"] <= fecha_30d:
                intereses_30d += intereses_dia

        saldo_minimo = (
            min([d["saldo_final"] for d in flujo["flujo_diario"]])
            if flujo["flujo_diario"]
            else flujo["saldo_inicial"]
        )

        # Determinar salud financiera
        salud = "SALUDABLE"
        if saldo_minimo < 0:
            salud = "DEFICIT"
        elif saldo_minimo < 1000000:
            salud = "RIESGO"
        elif saldo_minimo < 3000000:
            salud = "PRECAUCION"

        return {
            "saldo_inicial": float(flujo["saldo_inicial"]),
            "saldo_final_proyectado": float(flujo["saldo_final"]),
            "intereses_30d": float(intereses_30d),
            "intereses_totales": float(intereses_totales),
            "total_ingresos": float(flujo["total_ingresos"]),
            "total_egresos": float(flujo["total_egresos"]),
            "saldo_minimo": float(saldo_minimo),
            "dias_proyeccion": dias_horizonte,
            "salud_financiera": salud,
            "alertas_activas": len(alertas_db),
            "alertas_criticas": len(
                [a for a in alertas_db if a.get("prioridad") in ["ALTA", 3]]
            ),
            "monto_critico": float(saldo_minimo),
        }

    def get_weekly_flow(
        self, flujo: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Obtiene el flujo agrupado por semanas.
        """
        dias_config = self.get_config("dias_proyeccion")
        dias = int(dias_config) if dias_config else 60
        if flujo is None:
            flujo = self.calcular_flujo_proyectado(dias)
        flujo = flujo["flujo_diario"]
        semanas = []

        for i in range(0, len(flujo), 7):
            semana_data = flujo[i : i + 7]
            if not semana_data:
                break

            semanas.append(
                {
                    "fecha_inicio": semana_data[0]["fecha"],
                    "ingresos": sum(d["ingresos"] for d in semana_data),
                    "egresos": sum(d["egresos"] for d in semana_data),
                    "saldo": semana_data[-1]["saldo_final"],
                }
            )

        return semanas

    def analyze_loan_capacity(
        self, monto: float, fecha_entrega: str, solo_intereses: bool = False
    ) -> Dict[str, Any]:
        """
        Analiza si hay liquidez para otorgar un préstamo.

        Args:
            monto: Monto del préstamo a analizar
            fecha_entrega: Fecha propuesta para entregar el préstamo
            solo_intereses: Si True, solo considera los intereses
                proyectados (no capital)
        """
        dias_config = self.get_config("dias_proyeccion")
        dias = int(dias_config) if dias_config else 90
        flujo = self.calcular_flujo_proyectado(dias)

        # Calcular liquidez hasta la fecha de entrega
        liquidez_en_fecha = flujo["saldo_inicial"]
        intereses_acumulados = 0
        egresos_hasta_fecha = 0

        for dia in flujo["flujo_diario"]:
            if dia["fecha"] <= fecha_entrega:
                # Acumular intereses de ese día
                intereses_dia = sum(
                    ing.get("interes", 0) * ing.get("probabilidad", 1.0)
                    for ing in dia.get("detalle_ingresos", [])
                )
                intereses_acumulados += intereses_dia
                egresos_hasta_fecha += dia.get("egresos", 0)

            if dia["fecha"] == fecha_entrega:
                liquidez_en_fecha = dia["saldo_final"]
                break

        # Determinar viabilidad según el tipo de análisis
        if solo_intereses:
            # Solo usar intereses proyectados para financiar el préstamo
            disponible = intereses_acumulados
            puede_otorgar = intereses_acumulados >= monto
            mensaje_tipo = "Con solo intereses"
        else:
            # Usar toda la liquidez proyectada
            disponible = liquidez_en_fecha
            puede_otorgar = liquidez_en_fecha >= monto
            mensaje_tipo = "Con liquidez total"

        # Determinar nivel de riesgo
        if puede_otorgar and disponible >= monto * 1.5:
            nivel_riesgo = "BAJO"
        elif puede_otorgar and disponible >= monto * 1.1:
            nivel_riesgo = "MEDIO"
        elif puede_otorgar:
            nivel_riesgo = "ALTO"
        else:
            nivel_riesgo = "CRITICO"

        # Generar recomendaciones
        recomendaciones = []
        alternativas = []

        if puede_otorgar:
            recomendaciones.append(
                f"{mensaje_tipo}: hay fondos suficientes para este préstamo."
            )
            if nivel_riesgo in ("ALTO", "MEDIO"):
                recomendaciones.append(
                    "Considera asegurar algunos cobros antes de la entrega."
                )
        else:
            faltante = monto - disponible
            recomendaciones.append(
                f"Faltan ${faltante:,.0f} para cubrir este préstamo."
            )
            if not solo_intereses and intereses_acumulados > 0:
                alternativas.append(
                    f"Máximo prestable con intereses: ${intereses_acumulados:,.0f}"
                )
            alternativas.append(
                "Postergar la fecha de entrega para acumular más liquidez."
            )

        return {
            "es_viable": puede_otorgar,
            "nivel_riesgo": nivel_riesgo,
            "monto_solicitado": monto,
            "liquidez_proyectada_fecha": liquidez_en_fecha,
            "intereses_hasta_fecha": intereses_acumulados,
            "egresos_esperados_hasta_fecha": egresos_hasta_fecha,
            "liquidez_despues_prestamo": disponible - monto,
            "solo_intereses": solo_intereses,
            "mensaje": f"{mensaje_tipo}: {'Viable' if puede_otorgar else 'No viable'}",
            "recomendaciones": recomendaciones,
            "alternativas": alternativas,
        }

    def get_active_alerts(self) -> List[Dict[str, Any]]:
        """
        Obtiene alertas activas de la base de datos mapeadas para la plantilla.
        """
        query = "SELECT * FROM alertas_flujo_caja WHERE leida = 0 ORDER BY fecha DESC"
        rows = execute_query(query)

        alertas = []
        for r in rows:
            if hasattr(r, "keys"):
                d = dict(r)
                alertas.append(
                    {
                        "id": d.get("id"),
                        "tipo_alerta": d.get("tipo"),
                        "titulo": d.get("tipo", "Alerta").replace("_", " ").title(),
                        "mensaje": d.get("mensaje"),
                        "fecha_alerta": d.get("fecha"),
                        "prioridad": d.get("prioridad", "MEDIA"),
                    }
                )
            else:
                alertas.append(
                    {
                        "id": r[0],
                        "tipo_alerta": r[1],
                        "titulo": str(r[1]).replace("_", " ").title(),
                        "mensaje": r[3],
                        "fecha_alerta": r[4],
                        "prioridad": r[2],
                    }
                )
        return alertas

    def mark_alert_read(self, alerta_id: int) -> bool:
        """
        Marca una alerta como leída.
        """
        query = "UPDATE alertas_flujo_caja SET leida = 1 WHERE id = ?"
        return execute_write(query, (alerta_id,)) > 0

    def get_config(self, clave: str) -> Optional[str]:
        """Obtiene un valor de configuración."""
        query = "SELECT valor FROM configuracion WHERE clave = ?"
        row = execute_query(query, (f"cashflow_{clave}",), one=True)
        return str(row[0]) if row else None

    def update_config(self, clave: str, valor: str) -> bool:
        """Actualiza un valor de configuración."""
        query = """
            INSERT INTO configuracion (clave, valor) VALUES (?, ?)
            ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor
        """
        return execute_write(query, (f"cashflow_{clave}", valor)) > 0

    def get_target_liquidity_date(
        self, target: float, solo_intereses: bool = False
    ) -> Optional[str]:
        """
        Calcula la fecha estimada para alcanzar un objetivo de liquidez.
        """
        flujo = self.calcular_flujo_proyectado(365)
        for dia in flujo["flujo_diario"]:
            monto = dia["saldo_final"]
            # Simplificación: si es solo intereses, podríamos necesitar más lógica,
            # pero por ahora usamos el saldo final como aproximación o ajustamos.
            if monto >= target:
                return dia["fecha"]
        return None


# =============================================================================
# SINGLETON
# =============================================================================

_cashflow_service_instance = None


def get_cashflow_service() -> CashflowService:
    """Obtiene la instancia singleton del servicio de flujo de caja."""
    global _cashflow_service_instance
    if _cashflow_service_instance is None:
        _cashflow_service_instance = CashflowService()
    return _cashflow_service_instance
