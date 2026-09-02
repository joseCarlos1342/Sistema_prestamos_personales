# -*- coding: utf-8 -*-
"""
Servicio de Cálculos Financieros
================================

Centraliza toda la lógica de cálculos financieros:
- Saldos pendientes (capital + interés)
- Interés corriente por tiempo transcurrido
- Distribución de abonos
- Proyección de cuotas

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import date, datetime, timedelta
from typing import Dict, Any, Optional, List, Union
import logging

from app.domain.entities import (
    Prestamo,
    SaldoPendiente,
    FrecuenciaPago,
    EstadoPrestamo,
)
from app.infrastructure.database.connection import (
    chunked,
    execute_query,
    get_transaction,
)

logger = logging.getLogger(__name__)


class FinancialService:
    """
    Servicio para cálculos financieros de préstamos.

    Proporciona métodos para calcular saldos, intereses,
    y distribución de pagos de forma precisa y consistente.
    """

    # Días por tipo de frecuencia
    DIAS_POR_FRECUENCIA = {
        FrecuenciaPago.MENSUAL: 30,
        FrecuenciaPago.QUINCENAL: 15,
        "mensual": 30,
        "quincenal": 15,
    }
    CENTAVOS = Decimal("0.01")
    TOLERANCIA_SALDO = Decimal("0.00")
    TIPO_ABONO_AUTOMATICO = "total"

    def __init__(self):
        pass

    # =========================================================================
    # CÁLCULO DE SALDOS
    # =========================================================================

    def calcular_saldo_pendiente(
        self, prestamo_id: int, fecha_hasta: Optional[date] = None
    ) -> SaldoPendiente:
        """
        Calcula el saldo pendiente total de un préstamo.

        Implementa la lógica simplificada:
        - Capital pendiente = monto - abonos a capital - condonaciones capital
        - Interés corriente = interés generado - interés pagado - condonaciones interés

        Args:
            prestamo_id: ID del préstamo
            fecha_hasta: Fecha hasta la cual calcular (default: hoy)

        Returns:
            SaldoPendiente con el desglose
        """
        if fecha_hasta is None:
            fecha_hasta = date.today()

        # Obtener datos del préstamo
        prestamo = self._obtener_prestamo(prestamo_id)
        if prestamo is None:
            return SaldoPendiente(
                capital_pendiente=Decimal("0"),
                interes_corriente=Decimal("0"),
                interes_mora=Decimal("0"),
            )

        # Si está pagado, refinanciado o consolidado, saldo es 0
        if prestamo.estado in [
            EstadoPrestamo.PAGADO,
            EstadoPrestamo.REFINANCIADO,
            EstadoPrestamo.CONSOLIDADO,
            EstadoPrestamo.ANULADO,
        ]:
            return SaldoPendiente(
                capital_pendiente=Decimal("0"), interes_corriente=Decimal("0")
            )

        # Calcular capital pendiente
        capital_pendiente = self._calcular_capital_pendiente(
            prestamo_id, prestamo.monto, fecha_hasta
        )

        # Calcular interés corriente pendiente
        interes_pendiente = self._calcular_interes_corriente_pendiente(
            prestamo_id,
            prestamo.monto,
            float(prestamo.interes),
            prestamo.fecha,
            prestamo.frecuencia_pago,
            fecha_hasta,
        )

        # Calcular días de atraso desde el último pago real.
        if prestamo.fecha_vencimiento:
            fecha_primer_pago = prestamo.fecha_vencimiento
        else:
            fecha_primer_pago = None

        ultimo_pago_row = execute_query(
            """
            SELECT MAX(fecha)
            FROM abonos
            WHERE prestamo_id = ?
              AND tipo IN (
                  'capital', 'interes', 'total', 'mixto', 'capital_interes'
              )
              AND fecha <= ?
            """,
            (prestamo_id, fecha_hasta.isoformat()),
            one=True,
        )
        ultimo_pago = ultimo_pago_row[0] if ultimo_pago_row else None
        if isinstance(ultimo_pago, str):
            ultimo_pago = datetime.strptime(ultimo_pago, "%Y-%m-%d").date()
        dias_atraso = self.calcular_dias_atraso(
            fecha_prestamo=prestamo.fecha,
            fecha_primer_pago=fecha_primer_pago,
            fecha_ultimo_pago=ultimo_pago,
            frecuencia=prestamo.frecuencia_pago,
            fecha_referencia=fecha_hasta,
        )

        return SaldoPendiente(
            capital_pendiente=capital_pendiente,
            interes_corriente=interes_pendiente,
            dias_atraso=dias_atraso,
        )

    def calcular_saldo_total(
        self, prestamo_id: int, fecha_hasta: Optional[date] = None
    ) -> SaldoPendiente:
        """
        Calcula el saldo total ignorando el estado del préstamo (Activo, Pagado,
        Refinanciado).
        Imita calcular_saldo_total_pendiente del monolítico.
        """
        if fecha_hasta is None:
            fecha_hasta = date.today()

        prestamo = self._obtener_prestamo(prestamo_id)
        if not prestamo:
            return SaldoPendiente(
                capital_pendiente=Decimal("0"),
                interes_corriente=Decimal("0"),
            )

        capital_pendiente = self._calcular_capital_pendiente(
            prestamo_id, prestamo.monto, fecha_hasta
        )
        interes_pendiente = self._calcular_interes_corriente_pendiente(
            prestamo_id,
            prestamo.monto,
            float(prestamo.interes),
            prestamo.fecha,
            prestamo.frecuencia_pago,
            fecha_hasta,
        )

        return SaldoPendiente(
            capital_pendiente=capital_pendiente,
            interes_corriente=interes_pendiente,
        )

    def calcular_saldo_lote(
        self, prestamo_ids: List[int], fecha_hasta: Optional[date] = None
    ) -> Dict[int, SaldoPendiente]:
        """
        Calcula saldos para múltiples préstamos eficientemente.

        OPTIMIZACIÓN: Reduce de 3N consultas a 2 consultas totales.

        Args:
            prestamo_ids: Lista de IDs de préstamos

        Returns:
            Diccionario con ID -> SaldoPendiente
        """
        if not prestamo_ids:
            return {}

        # SQLite limita el número de variables enlazadas por sentencia. Los
        # listados grandes se procesan por bloques sin cambiar el resultado.
        max_ids_por_consulta = 899
        if len(prestamo_ids) > max_ids_por_consulta:
            resultado = {}
            for ids_chunk in chunked(prestamo_ids, max_ids_por_consulta):
                resultado.update(self.calcular_saldo_lote(list(ids_chunk), fecha_hasta))
            return resultado

        resultado = {}
        fecha_calculo = fecha_hasta or date.today()

        # Query 1: Obtener todos los préstamos en una sola consulta
        placeholders = ",".join(["?" for _ in prestamo_ids])
        query_prestamos = f"""
            SELECT id, nombre_cliente, monto, interes, fecha, observaciones,
                   cuotas, frecuencia_pago, fecha_vencimiento, estado,
                   capital_condonado, interes_corriente_condonado
            FROM prestamos
            WHERE id IN ({placeholders})
        """
        prestamos_raw = execute_query(query_prestamos, tuple(prestamo_ids))

        # Crear mapa de préstamos
        prestamos_map = {}
        for row in prestamos_raw:
            prestamos_map[row[0]] = {
                "id": row[0],
                "monto": Decimal(str(row[2] or 0)).quantize(
                    self.CENTAVOS, rounding=ROUND_HALF_UP
                ),
                "interes": float(row[3] or 0),
                "fecha": (
                    datetime.strptime(row[4], "%Y-%m-%d").date()
                    if isinstance(row[4], str)
                    else row[4]
                ),
                "frecuencia": row[7] or "mensual",
                "fecha_vencimiento": (
                    datetime.strptime(row[8], "%Y-%m-%d").date()
                    if row[8] and isinstance(row[8], str)
                    else row[8]
                ),
                "estado": row[9] or "activo",
                "capital_condonado": Decimal(str(row[10] or 0)).quantize(
                    self.CENTAVOS, rounding=ROUND_HALF_UP
                ),
                "interes_condonado": Decimal(str(row[11] or 0)).quantize(
                    self.CENTAVOS, rounding=ROUND_HALF_UP
                ),
            }

        # Query 2: Obtener todos los abonos agrupados por préstamo
        query_abonos = f"""
            SELECT prestamo_id, tipo, fecha, monto, monto_capital, monto_interes
            FROM abonos
            WHERE prestamo_id IN ({placeholders})
            AND fecha <= ?
            ORDER BY prestamo_id, fecha, id
        """
        abonos_params = tuple(prestamo_ids) + (fecha_calculo.isoformat(),)
        abonos_raw = execute_query(query_abonos, abonos_params)

        # Agrupar abonos por préstamo
        abonos_map: Dict[int, List] = {pid: [] for pid in prestamo_ids}
        for row in abonos_raw:
            pid = row[0]
            if pid in abonos_map:
                abonos_map[pid].append(
                    {
                        "tipo": row[1],
                        "fecha": (
                            datetime.strptime(row[2], "%Y-%m-%d").date()
                            if isinstance(row[2], str)
                            else row[2]
                        ),
                        "monto": Decimal(str(row[3] or 0)).quantize(
                            self.CENTAVOS, rounding=ROUND_HALF_UP
                        ),
                        "monto_capital": Decimal(str(row[4] or 0)).quantize(
                            self.CENTAVOS, rounding=ROUND_HALF_UP
                        ),
                        "monto_interes": Decimal(str(row[5] or 0)).quantize(
                            self.CENTAVOS, rounding=ROUND_HALF_UP
                        ),
                    }
                )

        # Calcular saldos para cada préstamo usando datos ya cargados
        for pid in prestamo_ids:
            if pid not in prestamos_map:
                resultado[pid] = SaldoPendiente(
                    capital_pendiente=Decimal("0"),
                    interes_corriente=Decimal("0"),
                )
                continue

            p = prestamos_map[pid]

            # Si está pagado, refinanciado o consolidado, saldo es 0
            if (
                fecha_hasta is None
                and p["estado"]
                in ["pagado", "refinanciado", "consolidado", "anulado"]
            ):
                resultado[pid] = SaldoPendiente(
                    capital_pendiente=Decimal("0"),
                    interes_corriente=Decimal("0"),
                )
                continue

            abonos = abonos_map.get(pid, [])

            # Calcular capital pendiente
            capital_pagado = Decimal("0")
            for a in abonos:
                tipo_str = str(a["tipo"]).lower()
                if tipo_str == "capital":
                    capital_pagado += a["monto"]
                elif tipo_str in ("total", "mixto", "capital_interes"):
                    capital_pagado += a["monto_capital"]

            capital_pendiente = max(
                Decimal("0"),
                p["monto"] - capital_pagado - p["capital_condonado"],
            ).quantize(self.CENTAVOS, rounding=ROUND_HALF_UP)

            interes_pendiente = self._calcular_interes_con_abonos(
                monto=p["monto"],
                tasa_interes=Decimal(str(p["interes"])),
                frecuencia=p["frecuencia"],
                fecha_prestamo=p["fecha"],
                fecha_hasta=fecha_calculo,
                abonos=abonos,
                interes_condonado=p["interes_condonado"],
            )

            ultima_fecha_pago = max(
                (
                    abono["fecha"]
                    for abono in abonos
                    if str(abono["tipo"]).lower()
                    in ("capital", "interes", "total", "mixto", "capital_interes")
                ),
                default=None,
            )
            dias_atraso = self.calcular_dias_atraso(
                fecha_prestamo=p["fecha"],
                fecha_primer_pago=p["fecha_vencimiento"],
                fecha_ultimo_pago=ultima_fecha_pago,
                frecuencia=p["frecuencia"],
                fecha_referencia=fecha_calculo,
            )

            resultado[pid] = SaldoPendiente(
                capital_pendiente=capital_pendiente,
                interes_corriente=interes_pendiente.quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                ),
                dias_atraso=dias_atraso,
            )

        return resultado

    def _calcular_capital_pendiente(
        self, prestamo_id: int, monto_total: Decimal, fecha_hasta: date
    ) -> Decimal:
        """
        Calcula el capital pendiente de un préstamo.

        Capital pendiente = Monto original - Abonos a capital - Condonaciones de capital
        """
        query = """
            SELECT
                COALESCE(SUM(CASE
                    WHEN LOWER(tipo) = 'capital' THEN monto
                    WHEN LOWER(tipo) IN ('total', 'mixto', 'capital_interes') THEN
                    COALESCE(monto_capital, 0)
                    ELSE 0
                END), 0) as capital_pagado
            FROM abonos
            WHERE prestamo_id = ?
              AND fecha <= ?
        """
        row = execute_query(query, (prestamo_id, fecha_hasta.isoformat()), one=True)
        capital_pagado = Decimal(str(row[0] or 0)).quantize(
            self.CENTAVOS, rounding=ROUND_HALF_UP
        )

        # Obtener capital condonado desde prestamos
        from app.infrastructure.database.repositories.loan import (
            get_loan_repository,
        )

        condonaciones = get_loan_repository().get_condonations(prestamo_id)
        capital_condonado = condonaciones.get("capital", Decimal("0")).quantize(
            self.CENTAVOS, rounding=ROUND_HALF_UP
        )

        capital_pendiente = monto_total.quantize(
            self.CENTAVOS, rounding=ROUND_HALF_UP
        ) - capital_pagado - capital_condonado
        return max(Decimal("0"), capital_pendiente).quantize(
            self.CENTAVOS, rounding=ROUND_HALF_UP
        )

    def _calcular_interes_corriente_pendiente(
        self,
        prestamo_id: int,
        monto_total: Decimal,
        tasa_interes: float,
        fecha_prestamo: date,
        frecuencia_pago: FrecuenciaPago,
        fecha_hasta: date,
    ) -> Decimal:
        """
        Calcula el interés corriente pendiente con precisión por períodos.

        Lógica:
        1. Por cada período entre abonos, calcular días × capital pendiente × tasa
        diaria.
        2. Sumar todos los intereses generados.
        3. Restar intereses ya pagados y condonaciones registradas en la tabla
        préstamos.
        """
        # Obtener todos los abonos ordenados por fecha
        query_abonos = """
            SELECT fecha, tipo, monto, monto_capital, monto_interes
            FROM abonos
            WHERE prestamo_id = ?
              AND fecha <= ?
            ORDER BY fecha, id
        """
        abonos = execute_query(query_abonos, (prestamo_id, fecha_hasta.isoformat()))
        abonos_normalizados = [
            {
                "fecha": (
                    datetime.strptime(abono[0], "%Y-%m-%d").date()
                    if isinstance(abono[0], str)
                    else abono[0]
                ),
                "tipo": abono[1],
                "monto": Decimal(str(abono[2] or 0)),
                "monto_capital": Decimal(str(abono[3] or 0)),
                "monto_interes": Decimal(str(abono[4] or 0)),
            }
            for abono in abonos
        ]

        # Obtener condonación desde la tabla prestamos (Centralizado en LoanRepository)
        from app.infrastructure.database.repositories.loan import (
            get_loan_repository,
        )

        condonaciones = get_loan_repository().get_condonations(prestamo_id)
        interes_condonado = condonaciones.get("interes_corriente", Decimal("0"))

        return self._calcular_interes_con_abonos(
            monto=monto_total,
            tasa_interes=Decimal(str(tasa_interes)),
            frecuencia=frecuencia_pago,
            fecha_prestamo=fecha_prestamo,
            fecha_hasta=fecha_hasta,
            abonos=abonos_normalizados,
            interes_condonado=interes_condonado,
        )

    def _calcular_interes_con_abonos(
        self,
        monto: Decimal,
        tasa_interes: Decimal,
        frecuencia: FrecuenciaPago,
        fecha_prestamo: date,
        fecha_hasta: date,
        abonos: List[Dict[str, Any]],
        interes_condonado: Decimal = Decimal("0"),
    ) -> Decimal:
        """Calcula interés por período contractual sobre el capital pendiente."""
        monto = monto.quantize(self.CENTAVOS, rounding=ROUND_HALF_UP)
        interes_condonado = interes_condonado.quantize(
            self.CENTAVOS, rounding=ROUND_HALF_UP
        )
        dias_periodo = self.DIAS_POR_FRECUENCIA.get(frecuencia, 30)
        tasa_periodo = (tasa_interes * Decimal(str(dias_periodo))) / Decimal("30")
        fecha_inicio = fecha_prestamo
        capital_actual = monto
        interes_generado = Decimal("0")
        interes_pagado = Decimal("0")

        for abono in abonos:
            fecha_abono = abono["fecha"]
            if fecha_abono < fecha_prestamo or fecha_abono > fecha_hasta:
                continue
            tipo = str(abono["tipo"]).lower()
            if tipo in (
                "refinanciamiento",
                "consolidacion",
                "condonacion_capital",
                "condonacion_interes",
            ):
                continue

            if fecha_abono > fecha_inicio and capital_actual > 0:
                dias = (fecha_abono - fecha_inicio).days
                interes_generado += (
                    capital_actual
                    * tasa_periodo
                    * Decimal(str(dias))
                    / Decimal(str(dias_periodo))
                )

            if tipo == "capital":
                capital_actual = max(Decimal("0"), capital_actual - abono["monto"])
            elif tipo == "interes":
                interes_pagado += abono["monto"]
            elif tipo in ("total", "mixto", "capital_interes"):
                capital_actual = max(
                    Decimal("0"), capital_actual - abono["monto_capital"]
                )
                interes_pagado += abono["monto_interes"]

            fecha_inicio = max(fecha_inicio, fecha_abono)

        if fecha_hasta > fecha_inicio and capital_actual > 0:
            dias = (fecha_hasta - fecha_inicio).days
            interes_generado += (
                capital_actual
                * tasa_periodo
                * Decimal(str(dias))
                / Decimal(str(dias_periodo))
            )

        return max(
            Decimal("0"),
            (interes_generado - interes_pagado - interes_condonado).quantize(
                self.CENTAVOS, rounding=ROUND_HALF_UP
            ),
        )

    # =========================================================================
    # MÉTODOS AUXILIARES DE CONSULTA
    # =========================================================================

    def _obtener_prestamo(self, prestamo_id: int) -> Optional[Prestamo]:
        """Obtiene datos de un préstamo."""
        query = """
            SELECT id, nombre_cliente, monto, interes, fecha, observaciones,
                   cuotas, frecuencia_pago, fecha_vencimiento, estado
            FROM prestamos WHERE id = ?
        """
        row = execute_query(query, (prestamo_id,), one=True)
        if row:
            from app.infrastructure.database.repositories.loan import (
                LoanRepository,
            )

            repo = LoanRepository()
            return repo._row_to_entity(row)
        return None

    # =========================================================================
    # CÁLCULO DE CUOTAS
    # =========================================================================

    def calcular_cuota_fija(
        self,
        monto: Decimal,
        tasa_interes: Decimal,
        num_cuotas: int,
        frecuencia: Union[FrecuenciaPago, str] = FrecuenciaPago.MENSUAL,
    ) -> Decimal:
        """
        Calcula el monto de cuota fija usando fórmula de amortización francesa.

        Args:
            monto: Monto del préstamo
            tasa_interes: Tasa de interés por período
            num_cuotas: Número de cuotas
            frecuencia: Frecuencia de pagos

        Returns:
            Monto de cada cuota
        """
        if num_cuotas <= 0:
            return Decimal("0")

        # Ajustar tasa según frecuencia
        dias_periodo = self.DIAS_POR_FRECUENCIA.get(frecuencia, 30)
        tasa_periodo = (tasa_interes * Decimal(str(dias_periodo))) / Decimal("30")

        if tasa_periodo == 0:
            return (monto / Decimal(str(num_cuotas))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

        # Fórmula: C = P * [r(1+r)^n] / [(1+r)^n - 1]
        r = tasa_periodo
        n = num_cuotas

        factor = (1 + r) ** n
        cuota = monto * (r * factor) / (factor - 1)

        return cuota.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def calcular_pago_lineal(
        self,
        monto: Decimal,
        tasa_interes: Decimal,
        saldo_capital: Decimal,
        num_cuotas: Optional[int],
        frecuencia: Union[FrecuenciaPago, str] = FrecuenciaPago.MENSUAL,
    ) -> Dict[str, Decimal]:
        """Calcula un pago de capital constante sobre el saldo actual."""
        monto = monto.quantize(self.CENTAVOS, rounding=ROUND_HALF_UP)
        saldo_capital = saldo_capital.quantize(self.CENTAVOS, rounding=ROUND_HALF_UP)
        if saldo_capital <= 0:
            return {
                "capital": Decimal("0.00"),
                "interes": Decimal("0.00"),
                "total": Decimal("0.00"),
            }

        dias_periodo = self.DIAS_POR_FRECUENCIA.get(frecuencia, 30)
        tasa_periodo = (tasa_interes * Decimal(str(dias_periodo))) / Decimal("30")
        interes = (saldo_capital * tasa_periodo).quantize(
            self.CENTAVOS, rounding=ROUND_HALF_UP
        )

        if num_cuotas and num_cuotas > 0:
            capital_periodo = (monto / Decimal(str(num_cuotas))).quantize(
                self.CENTAVOS, rounding=ROUND_HALF_UP
            )
            capital = min(capital_periodo, saldo_capital)
        else:
            capital = Decimal("0.00")

        capital = capital.quantize(self.CENTAVOS, rounding=ROUND_HALF_UP)
        return {
            "capital": capital,
            "interes": interes,
            "total": (capital + interes).quantize(
                self.CENTAVOS, rounding=ROUND_HALF_UP
            ),
        }

    def _sumar_meses(self, fecha_base: date, meses: int) -> date:
        """Suma meses a una fecha manteniendo el mismo día del mes si es posible."""
        month = fecha_base.month - 1 + meses
        year = fecha_base.year + month // 12
        month = month % 12 + 1
        day = fecha_base.day

        # Ajustar si el mes destino tiene menos días (ej: 31 de enero -> 28/29 de
        # febrero)
        import calendar

        last_day = calendar.monthrange(year, month)[1]
        day = min(day, last_day)

        return date(year, month, day)

    def generar_tabla_amortizacion(
        self,
        monto: Decimal,
        tasa_interes: Decimal,
        num_cuotas: int,
        fecha_inicio: date,
        frecuencia: Union[FrecuenciaPago, str] = FrecuenciaPago.MENSUAL,
        tipo: str = "linear",
        fecha_primer_pago: Optional[date] = None,
        saldo_inicial: Optional[Decimal] = None,
        capital_periodo: Optional[Decimal] = None,
    ) -> List[Dict[str, Any]]:
        """
        Genera tabla de amortización usando el sistema de Capital Constante (Linear)
        o Cuota Fija (Francés).
        """
        tabla = []
        saldo = saldo_inicial if saldo_inicial is not None else monto

        if num_cuotas <= 0:
            return []

        dias_periodo_fijo = self.DIAS_POR_FRECUENCIA.get(frecuencia, 30)
        tasa_mensual = tasa_interes
        tasa_periodo = (tasa_mensual * Decimal(str(dias_periodo_fijo))) / Decimal("30")

        # Preparar cuota fija si es sistema francés
        cuota_fija = None
        if tipo == "francesa":
            cuota_fija = self.calcular_cuota_fija(
                monto, tasa_interes, num_cuotas, frecuencia
            )
        else:
            capital_periodo = (
                capital_periodo
                if capital_periodo is not None
                else monto / Decimal(str(num_cuotas))
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        for i in range(1, num_cuotas + 1):
            # Calcular fecha de pago
            if fecha_primer_pago:
                if frecuencia == FrecuenciaPago.MENSUAL or frecuencia == "mensual":
                    fecha_pago = self._sumar_meses(fecha_primer_pago, i - 1)
                else:
                    fecha_pago = fecha_primer_pago + timedelta(
                        days=dias_periodo_fijo * (i - 1)
                    )
            elif frecuencia == FrecuenciaPago.MENSUAL or frecuencia == "mensual":
                fecha_pago = self._sumar_meses(fecha_inicio, i)
            else:
                fecha_pago = fecha_inicio + timedelta(days=dias_periodo_fijo * i)

            interes = (saldo * tasa_periodo).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

            if tipo == "francesa":
                assert cuota_fija is not None
                if i == num_cuotas:
                    capital = saldo
                    cuota_total = capital + interes
                else:
                    capital = cuota_fija - interes
                    cuota_total = cuota_fija
            else:
                if i == num_cuotas:
                    capital = saldo
                else:
                    capital = capital_periodo
                cuota_total = capital + interes

            saldo -= capital

            tabla.append(
                {
                    "numero": i,
                    "fecha": fecha_pago.isoformat(),
                    "cuota": float(cuota_total),
                    "capital": float(capital),
                    "interes": float(interes),
                    "saldo": float(max(Decimal("0"), saldo)),
                }
            )

        return tabla

    # =========================================================================
    # CÁLCULOS DE PERÍODOS
    # =========================================================================

    def calcular_periodos_transcurridos(
        self, fecha_inicio: date, fecha_fin: date, frecuencia: FrecuenciaPago
    ) -> int:
        """
        Calcula cuántos períodos completos han transcurrido.

        Args:
            fecha_inicio: Fecha inicial
            fecha_fin: Fecha final
            frecuencia: Tipo de frecuencia

        Returns:
            Número de períodos completos
        """
        dias = (fecha_fin - fecha_inicio).days
        dias_periodo = self.DIAS_POR_FRECUENCIA.get(frecuencia, 30)
        return max(0, dias // dias_periodo)

    def calcular_proxima_fecha_pago(
        self, fecha_ultimo_pago: date, frecuencia: FrecuenciaPago
    ) -> date:
        """
        Calcula la próxima fecha de pago esperada.
        Mantiene el mismo día del mes para frecuencia mensual.
        """
        if frecuencia == FrecuenciaPago.MENSUAL or frecuencia == "mensual":
            return self._sumar_meses(fecha_ultimo_pago, 1)

        dias = self.DIAS_POR_FRECUENCIA.get(frecuencia, 30)
        return fecha_ultimo_pago + timedelta(days=dias)

    def calcular_proximo_vencimiento(
        self,
        fecha_prestamo: date,
        fecha_primer_pago: Optional[date],
        fecha_ultimo_pago: Optional[date],
        frecuencia: Union[FrecuenciaPago, str],
    ) -> date:
        """Obtiene el siguiente vencimiento contractual de un préstamo."""
        if fecha_ultimo_pago:
            return self.calcular_proxima_fecha_pago(fecha_ultimo_pago, frecuencia)
        if fecha_primer_pago:
            return fecha_primer_pago
        dias_periodo = self.DIAS_POR_FRECUENCIA.get(frecuencia, 30)
        return fecha_prestamo + timedelta(days=dias_periodo)

    def calcular_dias_atraso(
        self,
        fecha_prestamo: date,
        fecha_primer_pago: Optional[date],
        fecha_ultimo_pago: Optional[date],
        frecuencia: Union[FrecuenciaPago, str],
        fecha_referencia: date,
    ) -> int:
        """Calcula mora desde el siguiente vencimiento contractual."""
        proximo_vencimiento = self.calcular_proximo_vencimiento(
            fecha_prestamo,
            fecha_primer_pago,
            fecha_ultimo_pago,
            frecuencia,
        )
        return max(0, (fecha_referencia - proximo_vencimiento).days)

    # =========================================================================
    # CONDONACIONES
    # =========================================================================

    def condonar_interes(
        self, prestamo_id: int, monto: Optional[Decimal] = None
    ) -> bool:
        """
        Condona intereses corrientes de un préstamo.
        """
        from app.infrastructure.database.repositories.loan import (
            get_loan_repository,
        )

        repo = get_loan_repository()
        prestamo = repo.get_by_id(prestamo_id)
        if prestamo is None or prestamo.estado != EstadoPrestamo.ACTIVO:
            return False

        saldo = self.calcular_saldo_pendiente(prestamo_id)
        if saldo.interes_corriente <= 0:
            return False

        monto_final = self._normalizar_monto_condonacion(
            monto, saldo.interes_corriente
        )
        if monto_final <= 0:
            return False
        condonaciones = repo.get_condonations(prestamo_id)
        anterior = condonaciones["interes_corriente"]
        nuevo_total = anterior + monto_final
        with get_transaction() as connection:
            exito = connection.execute(
                """
                UPDATE prestamos
                SET interes_corriente_condonado = ?
                WHERE id = ? AND estado = 'activo'
                  AND interes_corriente_condonado = ?
                """,
                (float(nuevo_total), prestamo_id, float(anterior)),
            ).rowcount > 0
            if not exito:
                raise RuntimeError("La condonación cambió durante la operación")
        if exito:
            from app.services.cache_service import invalidate_loan_cache

            invalidate_loan_cache(prestamo_id)
        return exito

    def condonar_capital(
        self, prestamo_id: int, monto: Optional[Decimal] = None
    ) -> bool:
        """
        Condona capital de un préstamo.
        """
        from app.infrastructure.database.repositories.loan import (
            get_loan_repository,
        )

        repo = get_loan_repository()
        prestamo = repo.get_by_id(prestamo_id)
        if prestamo is None or prestamo.estado != EstadoPrestamo.ACTIVO:
            return False

        saldo = self.calcular_saldo_pendiente(prestamo_id)
        if saldo.capital_pendiente <= 0:
            return False

        monto_final = self._normalizar_monto_condonacion(
            monto, saldo.capital_pendiente
        )
        if monto_final <= 0:
            return False
        condonaciones = repo.get_condonations(prestamo_id)
        anterior = condonaciones["capital"]
        nuevo_total = anterior + monto_final
        with get_transaction() as connection:
            exito = connection.execute(
                """
                UPDATE prestamos
                SET capital_condonado = ?
                WHERE id = ? AND estado = 'activo' AND capital_condonado = ?
                """,
                (float(nuevo_total), prestamo_id, float(anterior)),
            ).rowcount > 0
            if not exito:
                raise RuntimeError("La condonación cambió durante la operación")
        if exito:
            from app.services.cache_service import invalidate_loan_cache

            invalidate_loan_cache(prestamo_id)
        return exito

    def eliminar_condonaciones(self, prestamo_id: int, tipo: str = "todas") -> bool:
        """
        Elimina las condonaciones registradas.
        """
        from app.infrastructure.database.repositories.loan import (
            get_loan_repository,
        )

        repo = get_loan_repository()

        prestamo = repo.get_by_id(prestamo_id)
        if prestamo is None or prestamo.estado != EstadoPrestamo.ACTIVO:
            return False

        if tipo not in ("interes", "capital", "todas"):
            raise ValueError("Tipo de condonación inválido")

        with get_transaction() as connection:
            if tipo == "interes":
                query = """
                    UPDATE prestamos SET interes_corriente_condonado = 0
                    WHERE id = ? AND estado = 'activo'
                """
            elif tipo == "capital":
                query = """
                    UPDATE prestamos SET capital_condonado = 0
                    WHERE id = ? AND estado = 'activo'
                """
            else:
                query = """
                    UPDATE prestamos
                    SET interes_corriente_condonado = 0, capital_condonado = 0
                    WHERE id = ? AND estado = 'activo'
                """
            exito = connection.execute(query, (prestamo_id,)).rowcount > 0

        if exito:
            from app.services.cache_service import invalidate_loan_cache

            invalidate_loan_cache(prestamo_id)
        return exito

    @staticmethod
    def _normalizar_monto_condonacion(
        monto: Optional[Decimal], limite: Decimal
    ) -> Decimal:
        """Valida y limita una condonación a su saldo disponible."""
        if monto is None:
            return limite
        try:
            valor = Decimal(str(monto))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError("El monto de condonación no es válido") from exc
        if not valor.is_finite() or valor < 0:
            raise ValueError("El monto de condonación no puede ser negativo")
        valor = valor.quantize(FinancialService.CENTAVOS, rounding=ROUND_HALF_UP)
        return min(valor, limite)

    def distribuir_pago(
        self, prestamo_id: int, monto: Decimal, fecha: date
    ) -> Dict[str, Decimal]:
        """
        Calcula la distribución de un pago entre interés y capital.
        """
        preview = self.previsualizar_abono(prestamo_id, monto, fecha)
        return {
            "capital": preview["capital"],
            "interes": preview["interes"],
            "interes_extra": preview["interes_extra"],
        }

    def previsualizar_abono(
        self, prestamo_id: int, monto: Decimal, fecha: date
    ) -> Dict[str, Decimal]:
        """Valida y calcula la aplicación automática de un abono."""
        from app.infrastructure.database.repositories.loan import (
            get_loan_repository,
        )
        from app.infrastructure.database.repositories.payment import (
            get_payment_repository,
        )

        if not isinstance(prestamo_id, int) or prestamo_id <= 0:
            raise ValueError("El préstamo no es válido")
        if isinstance(fecha, datetime):
            fecha = fecha.date()
        if not isinstance(fecha, date):
            raise ValueError("La fecha del abono no es válida")
        if fecha > date.today():
            raise ValueError("No se pueden registrar abonos futuros")

        try:
            monto = Decimal(str(monto))
            monto = monto.quantize(self.CENTAVOS, rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError("El monto del abono no es válido") from exc
        if not monto.is_finite() or monto <= 0:
            raise ValueError("El monto del abono debe ser mayor a cero")
        if monto <= 0:
            raise ValueError("El monto del abono debe ser al menos un centavo")
        if monto > Decimal("100000000.00"):
            raise ValueError("El monto del abono no puede exceder $100,000,000")

        prestamo = get_loan_repository().get_by_id(prestamo_id)
        if prestamo is None:
            raise ValueError("El préstamo no existe")
        if prestamo.estado != EstadoPrestamo.ACTIVO:
            raise ValueError("Solo se pueden abonar préstamos activos")
        if fecha < prestamo.fecha:
            raise ValueError("La fecha del abono no puede ser anterior al préstamo")
        ultima_fecha = get_payment_repository().get_last_payment_date(prestamo_id)
        if ultima_fecha and fecha < ultima_fecha:
            raise ValueError(
                "La fecha del abono no puede ser anterior al último pago registrado"
            )

        saldo = self.calcular_saldo_pendiente(prestamo_id, fecha_hasta=fecha)
        monto_restante = monto
        interes = min(monto_restante, saldo.interes_corriente)
        monto_restante -= interes
        capital = min(monto_restante, saldo.capital_pendiente)
        monto_restante -= capital

        return {
            "monto": monto,
            "capital_pendiente": saldo.capital_pendiente,
            "interes_pendiente": saldo.interes_corriente,
            "saldo_inicial": saldo.total,
            "capital": capital,
            "interes": interes,
            "interes_extra": monto_restante,
            "saldo_final": max(Decimal("0"), saldo.total - monto),
        }

    def esta_saldado(self, prestamo_id: int) -> bool:
        """
        Verifica si un préstamo está completamente saldado (capital e interés).
        """
        saldo = self.calcular_saldo_pendiente(prestamo_id)
        # Tolerancia para redondeos
        return saldo.total <= self.TOLERANCIA_SALDO

    def registrar_abono(
        self,
        prestamo_id: int,
        monto: Decimal,
        fecha: date,
        observaciones: str = "",
    ) -> int:
        """
        Registra un abono con distribución automática y acepta sobrepagos.
        """
        if not isinstance(observaciones, str):
            raise ValueError("Las observaciones no son válidas")
        observaciones = observaciones.strip()
        if len(observaciones) > 500:
            raise ValueError("Las observaciones no pueden exceder 500 caracteres")

        with get_transaction() as connection:
            distribucion = self.previsualizar_abono(
                prestamo_id=prestamo_id,
                monto=monto,
                fecha=fecha,
            )
            monto = distribucion["monto"]
            total_distribuido = (
                distribucion["capital"]
                + distribucion["interes"]
                + distribucion["interes_extra"]
            )
            if total_distribuido != monto:
                raise RuntimeError("La distribución del abono no coincide con el monto")

            if not observaciones:
                observaciones = (
                    "Distribución automática: "
                    f"Interés ${distribucion['interes']:,.2f}, "
                    f"Capital ${distribucion['capital']:,.2f}, "
                    f"Excedente ${distribucion['interes_extra']:,.2f}"
                )

            cursor = connection.execute(
                """
                INSERT INTO abonos
                (prestamo_id, monto, fecha, tipo, observaciones,
                 monto_capital, monto_interes, monto_interes_extra)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prestamo_id,
                    float(monto),
                    fecha.isoformat(),
                    self.TIPO_ABONO_AUTOMATICO,
                    observaciones,
                    float(distribucion["capital"]),
                    float(distribucion["interes"]),
                    float(distribucion["interes_extra"]),
                ),
            )
            abono_id = cursor.lastrowid

            if distribucion["saldo_final"] <= self.TOLERANCIA_SALDO:
                connection.execute(
                    """
                    UPDATE prestamos
                    SET estado = ?
                    WHERE id = ? AND estado = ?
                    """,
                    (
                        EstadoPrestamo.PAGADO.value,
                        prestamo_id,
                        EstadoPrestamo.ACTIVO.value,
                    ),
                )

        # Invalidar caché de estadísticas después de cada abono
        try:
            from app.domain.services.statistics import (
                invalidar_cache_estadisticas,
            )

            invalidar_cache_estadisticas()
        except Exception as cache_error:
            logger.warning(
                "Abono registrado, pero no se invalidó el caché estadístico: %s",
                cache_error,
            )

        if abono_id is None:
            raise RuntimeError("No se pudo identificar el abono creado")
        return abono_id

    def eliminar_abono(self, abono_id: int) -> bool:
        """
        Elimina un abono real sin modificar el estado del préstamo.
        """
        from app.infrastructure.database.repositories.payment import (
            get_payment_repository,
        )
        from app.infrastructure.database.repositories.loan import (
            get_loan_repository,
        )
        payment_repo = get_payment_repository()
        loan_repo = get_loan_repository()

        abono = payment_repo.get_by_id(abono_id)
        if not abono:
            return False

        prestamo_id = abono.prestamo_id
        prestamo = loan_repo.get_by_id(prestamo_id)
        if prestamo is None:
            raise ValueError("El préstamo no existe")
        if prestamo.estado != EstadoPrestamo.ACTIVO:
            raise ValueError(
                "Los abonos de préstamos cerrados solo se revierten desde su operación"
            )
        tipo_abono = (
            abono.tipo.value if hasattr(abono.tipo, "value") else str(abono.tipo)
        )
        if tipo_abono in ("refinanciamiento", "consolidacion"):
            raise ValueError(
                "Los asientos de reestructuración solo se revierten desde su operación"
            )

        # Eliminar el abono
        if payment_repo.delete(abono_id):
            # Invalidar cachés
            try:
                from app.services.cache_service import (
                    invalidate_dashboard_cache,
                    invalidate_loan_cache,
                )

                invalidate_dashboard_cache()
                invalidate_loan_cache(prestamo_id)
            except ImportError:
                pass

            try:
                from app.domain.services.statistics import (
                    invalidar_cache_estadisticas,
                )

                invalidar_cache_estadisticas()
            except ImportError:
                pass

            return True

        return False


# =============================================================================
# SINGLETON
# =============================================================================

_financial_service_instance = None


def get_financial_service() -> FinancialService:
    """Obtiene la instancia singleton del servicio financiero."""
    global _financial_service_instance
    if _financial_service_instance is None:
        _financial_service_instance = FinancialService()
    return _financial_service_instance
