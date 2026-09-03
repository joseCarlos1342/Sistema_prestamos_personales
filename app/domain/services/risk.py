# -*- coding: utf-8 -*-
"""
Servicio de Evaluación de Riesgo
================================

Evalúa el riesgo crediticio de préstamos basado en:
- Días de atraso en cronograma
- Consistencia de pagos
- Historial del cliente

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from decimal import Decimal
from datetime import date, datetime, timedelta
from typing import Dict, Any, Optional, List
import logging

from app.domain.entities import (
    NivelRiesgo,
    ResultadoRiesgo,
)
from app.infrastructure.database.connection import chunked, execute_query
from app.utils.normalization import normalize_string

logger = logging.getLogger(__name__)


class RiskService:
    """
    Servicio para evaluación de riesgo crediticio.

    Implementa un sistema de scoring basado en múltiples factores
    para determinar el nivel de riesgo de cada préstamo.
    """

    # Pesos para el cálculo de riesgo
    PESO_DIAS_ATRASO = 0.40
    PESO_CONSISTENCIA = 0.30
    PESO_HISTORIAL_CLIENTE = 0.30

    # Umbrales de riesgo
    UMBRAL_RIESGO_BAJO = 0.30
    UMBRAL_RIESGO_MEDIO = 0.60

    # Días por frecuencia
    DIAS_POR_FRECUENCIA = {
        "mensual": 30,
        "quincenal": 15,
    }

    def __init__(self):
        pass

    # =========================================================================
    # EVALUACIÓN DE RIESGO
    # =========================================================================

    def evaluar_riesgo(self, prestamo_id: int) -> ResultadoRiesgo:
        """
        Evalúa el riesgo usando SCORING HÍBRIDO (300-850).

        Combina:
        - 40% = Historial del cliente (scoring global)
        - 60% = Estado actual del préstamo (días de mora)

        Esto garantiza que la mora actual tenga mayor peso que el historial.
        """
        from app.infrastructure.database.repositories.client import (
            get_client_repository,
        )

        client_repo = get_client_repository()

        # 1. Obtener datos del préstamo
        prestamo = self._obtener_datos_prestamo(prestamo_id)
        if prestamo is None:
            return ResultadoRiesgo(
                NivelRiesgo.ALTO, Decimal("1.0"), "Préstamo no encontrado", 300
            )

        # 2. Verificación de Saldo (Préstamos pagados = Riesgo Bajo automático)
        from app.domain.services.financial import get_financial_service

        financial_svc = get_financial_service()
        saldo_info = financial_svc.calcular_saldo_pendiente(prestamo_id)

        if saldo_info.total < Decimal("1.0"):
            return ResultadoRiesgo(
                NivelRiesgo.BAJO,
                Decimal("0.0"),
                "Préstamo liquidado (Saldo $0)",
                850,
            )

        # 3. Estados seguros
        status_safe = ["pagado", "refinanciado", "consolidado"]
        if prestamo["estado"] in status_safe:
            return ResultadoRiesgo(
                NivelRiesgo.BAJO,
                Decimal("0.0"),
                f"Estado: {prestamo['estado']}",
                850,
            )

        # 4. Obtener Score Histórico del Cliente (Factor 40%)
        cliente = client_repo.get_by_name(prestamo["nombre_cliente"])
        score_historico = 500  # Default neutral para clientes nuevos

        if cliente:
            score_historico = cliente.puntaje_crediticio if cliente else 500

        # 5. Calcular Factor de Mora Actual (Factor 60%)
        dias_atraso = self.calcular_dias_atraso(prestamo_id, prestamo)

        # Tabla de Score por Mora (max 850, min 50)
        if dias_atraso <= 0:
            score_mora = 850  # Al día = Excelente
        elif dias_atraso <= 7:
            score_mora = 700  # Retraso leve
        elif dias_atraso <= 15:
            score_mora = 500  # Retraso moderado
        elif dias_atraso <= 30:
            score_mora = 350  # Retraso significativo
        elif dias_atraso <= 60:
            score_mora = 200  # Mora preocupante
        elif dias_atraso <= 90:
            score_mora = 100  # Mora crítica
        else:
            score_mora = 50  # Mora severa (>90 días)

        # 6. SCORE HÍBRIDO FINAL
        # 40% historial + 60% estado actual
        score_final = int((score_historico * 0.40) + (score_mora * 0.60))
        score_final = max(300, min(850, score_final))  # Clamp [300, 850]

        # 7. Determinar Nivel de Riesgo basado en SCORE FINAL
        # Score alto = Riesgo Bajo, Score bajo = Riesgo Alto (correlación inversa)
        if score_final >= 650:
            nivel = NivelRiesgo.BAJO
            probabilidad = Decimal("0.15")
            razon = f"Buen perfil (Score: {score_final})."
            if dias_atraso > 0:
                razon += f" Retraso menor de {dias_atraso}d."

        elif score_final >= 450:
            nivel = NivelRiesgo.MEDIO
            probabilidad = Decimal("0.45")
            razon = f"Monitorear (Score: {score_final})."
            if dias_atraso > 0:
                razon += f" {dias_atraso}d de atraso."
        else:
            nivel = NivelRiesgo.ALTO
            probabilidad = Decimal("0.80")
            razon = f"Riesgo Alto (Score: {score_final})."
            if dias_atraso > 0:
                razon += f" Mora de {dias_atraso} días."

        return ResultadoRiesgo(
            nivel=nivel,
            probabilidad_impago=probabilidad,
            razon=razon,
            puntaje=score_final,
        )

    def evaluar_riesgo_lote(
        self,
        prestamo_ids: List[int],
        preloaded_loans: Optional[Dict[int, Dict[str, Any]]] = None,
        preloaded_saldos: Optional[Dict[int, Any]] = None,
        preloaded_last_payments: Optional[Dict[int, Optional[date]]] = None,
    ) -> Dict[int, ResultadoRiesgo]:
        """
        Evalúa riesgo para múltiples préstamos.

        Args:
            prestamo_ids: Lista de IDs

        Returns:
            Diccionario con ID -> ResultadoRiesgo
        """
        if not prestamo_ids:
            return {}

        unique_ids = list(dict.fromkeys(prestamo_ids))

        if preloaded_loans is None:
            prestamos = {}
            for ids_chunk in chunked(unique_ids):
                placeholders = ", ".join("?" for _ in ids_chunk)
                query_prestamos = f"""
                    SELECT id, nombre_cliente, fecha, frecuencia_pago,
                           fecha_vencimiento, estado
                    FROM prestamos
                    WHERE id IN ({placeholders})
                """
                prestamos.update(
                    {
                        row[0]: {
                            "id": row[0],
                            "nombre_cliente": row[1],
                            "fecha": row[2],
                            "frecuencia_pago": row[3] or "mensual",
                            "fecha_vencimiento": row[4],
                            "estado": row[5] or "activo",
                        }
                        for row in execute_query(query_prestamos, tuple(ids_chunk))
                    }
                )
        else:
            prestamos = preloaded_loans

        from app.domain.services.financial import get_financial_service

        saldos = (
            preloaded_saldos
            if preloaded_saldos is not None
            else get_financial_service().calcular_saldo_lote(unique_ids)
        )

        if preloaded_last_payments is None:
            ultimas_fechas = {}
            for ids_chunk in chunked(unique_ids):
                placeholders = ", ".join("?" for _ in ids_chunk)
                query_ultimos = f"""
                    SELECT prestamo_id, MAX(fecha)
                    FROM abonos
                    WHERE prestamo_id IN ({placeholders})
                      AND tipo IN (
                          'capital', 'interes', 'total', 'mixto', 'capital_interes'
                      )
                      AND fecha <= ?
                      GROUP BY prestamo_id
                """
                ultimas_fechas.update(
                    {
                        row[0]: self._parse_date(row[1])
                        for row in execute_query(
                            query_ultimos,
                            tuple(ids_chunk) + (date.today().isoformat(),),
                        )
                    }
                )
        else:
            ultimas_fechas = preloaded_last_payments

        nombres = [
            p["nombre_cliente"] for p in prestamos.values() if p.get("nombre_cliente")
        ]
        scores_clientes = {}
        if nombres:
            nombres_unicos = list(
                dict.fromkeys(normalize_string(nombre) for nombre in nombres)
            )
            for nombres_chunk in chunked(nombres_unicos):
                client_placeholders = ", ".join("?" for _ in nombres_chunk)
                query_clientes = f"""
                    SELECT nombre, puntaje_crediticio
                    FROM clientes
                    WHERE NORMALIZE(nombre) IN ({client_placeholders})
                """
                scores_clientes.update(
                    {
                        normalize_string(row[0]): int(row[1] or 500)
                        for row in execute_query(query_clientes, tuple(nombres_chunk))
                    }
                )

        client_repo = None
        resultados = {}
        fecha_ref = date.today()
        for prestamo_id in unique_ids:
            prestamo = prestamos.get(prestamo_id)
            if prestamo is None:
                resultados[prestamo_id] = ResultadoRiesgo(
                    NivelRiesgo.ALTO,
                    Decimal("1.0"),
                    "Préstamo no encontrado",
                    300,
                )
                continue

            saldo_info = saldos.get(prestamo_id)
            if not saldo_info or saldo_info.total < Decimal("1.0"):
                resultados[prestamo_id] = ResultadoRiesgo(
                    NivelRiesgo.BAJO,
                    Decimal("0.0"),
                    "Préstamo liquidado (Saldo $0)",
                    850,
                )
                continue

            if prestamo["estado"] in {"pagado", "refinanciado", "consolidado"}:
                resultados[prestamo_id] = ResultadoRiesgo(
                    NivelRiesgo.BAJO,
                    Decimal("0.0"),
                    f"Estado: {prestamo['estado']}",
                    850,
                )
                continue

            nombre = prestamo["nombre_cliente"]
            score_historico = scores_clientes.get(normalize_string(nombre), 500)
            if score_historico <= 0:
                if client_repo is None:
                    from app.infrastructure.database.repositories.client import (
                        get_client_repository,
                    )

                    client_repo = get_client_repository()
                cliente = client_repo.get_by_name(nombre)
                score_historico = cliente.puntaje_crediticio if cliente else 500

            dias_atraso = self._calcular_dias_atraso_con_fecha(
                prestamo, ultimas_fechas.get(prestamo_id), fecha_ref
            )
            resultados[prestamo_id] = self._resultado_desde_score(
                score_historico, dias_atraso
            )

        return resultados

    def _resultado_desde_score(
        self, score_historico: int, dias_atraso: int
    ) -> ResultadoRiesgo:
        """Aplica las reglas vigentes de score a datos ya precargados."""
        if dias_atraso <= 0:
            score_mora = 850
        elif dias_atraso <= 7:
            score_mora = 700
        elif dias_atraso <= 15:
            score_mora = 500
        elif dias_atraso <= 30:
            score_mora = 350
        elif dias_atraso <= 60:
            score_mora = 200
        elif dias_atraso <= 90:
            score_mora = 100
        else:
            score_mora = 50

        score_final = int((score_historico * 0.40) + (score_mora * 0.60))
        score_final = max(300, min(850, score_final))

        if score_final >= 650:
            nivel = NivelRiesgo.BAJO
            probabilidad = Decimal("0.15")
            razon = f"Buen perfil (Score: {score_final})."
            if dias_atraso > 0:
                razon += f" Retraso menor de {dias_atraso}d."
        elif score_final >= 450:
            nivel = NivelRiesgo.MEDIO
            probabilidad = Decimal("0.45")
            razon = f"Monitorear (Score: {score_final})."
            if dias_atraso > 0:
                razon += f" {dias_atraso}d de atraso."
        else:
            nivel = NivelRiesgo.ALTO
            probabilidad = Decimal("0.80")
            razon = f"Riesgo Alto (Score: {score_final})."
            if dias_atraso > 0:
                razon += f" Mora de {dias_atraso} días."

        return ResultadoRiesgo(nivel, probabilidad, razon, score_final)

    # =========================================================================
    # FACTORES DE RIESGO
    # =========================================================================

    def _calcular_factor_atraso(
        self, prestamo_id: int, prestamo: Dict[str, Any]
    ) -> Decimal:
        """
        Calcula factor de riesgo basado en días de atraso.

        Retorna valor entre 0 (sin atraso) y 1 (atraso severo).
        """
        dias_atraso = self.calcular_dias_atraso(prestamo_id, prestamo)

        if dias_atraso <= 0:
            return Decimal("0.0")
        elif dias_atraso <= 7:
            return Decimal("0.1")
        elif dias_atraso <= 15:
            return Decimal("0.3")
        elif dias_atraso <= 30:
            return Decimal("0.5")
        elif dias_atraso <= 60:
            return Decimal("0.7")
        elif dias_atraso <= 90:
            return Decimal("0.85")
        else:
            return Decimal("1.0")

    def _calcular_factor_consistencia(self, prestamo_id: int) -> Decimal:
        """
        Calcula factor de riesgo basado en consistencia de pagos.

        Retorna valor entre 0 (muy consistente) y 1 (muy inconsistente).
        """
        # Obtener historial de pagos
        query = """
            SELECT fecha
            FROM abonos
            WHERE prestamo_id = ?
            AND tipo NOT IN ('condonacion_capital', 'condonacion_interes')
            ORDER BY fecha
        """
        rows = execute_query(query, (prestamo_id,))

        if len(rows) < 2:
            return Decimal("0.5")  # Sin datos suficientes, riesgo medio

        # Calcular variabilidad en intervalos de pago
        fechas = []
        for row in rows:
            if isinstance(row[0], date):
                fechas.append(row[0])
            elif isinstance(row[0], str):
                fechas.append(datetime.strptime(row[0], "%Y-%m-%d").date())

        if len(fechas) < 2:
            return Decimal("0.5")

        # Calcular intervalos
        intervalos = []
        for i in range(1, len(fechas)):
            dias = (fechas[i] - fechas[i - 1]).days
            intervalos.append(dias)

        if not intervalos:
            return Decimal("0.5")

        # Calcular coeficiente de variación
        promedio = sum(intervalos) / len(intervalos)
        if promedio == 0:
            return Decimal("0.0")

        varianza = sum((x - promedio) ** 2 for x in intervalos) / len(intervalos)
        desviacion = varianza**0.5
        cv = desviacion / promedio

        # Normalizar a escala 0-1
        factor = min(Decimal("1.0"), Decimal(str(cv)))
        return factor.quantize(Decimal("0.01"))

    def _calcular_factor_historial(self, nombre_cliente: str) -> Decimal:
        """
        Calcula factor de riesgo basado en historial del cliente.

        Considera préstamos anteriores y su cumplimiento.
        """
        query = """
            SELECT
                COUNT(*) as total_prestamos,
                SUM(CASE WHEN estado = 'pagado' THEN 1 ELSE 0 END) as pagados
            FROM prestamos
            WHERE nombre_cliente = ?
        """
        row = execute_query(query, (nombre_cliente,), one=True)

        total = row[0] or 0
        pagados = row[1] or 0

        if total == 0:
            return Decimal("0.5")  # Cliente nuevo, riesgo medio

        # Tasa de éxito
        tasa_exito = Decimal(str(pagados)) / Decimal(str(total))

        # Invertir para obtener factor de riesgo
        factor_riesgo = Decimal("1.0") - tasa_exito

        # Ajustar por experiencia (clientes con más historial son más predecibles)
        if total >= 5:
            factor_riesgo *= Decimal("0.8")  # Reducir 20%
        elif total >= 3:
            factor_riesgo *= Decimal("0.9")  # Reducir 10%

        return factor_riesgo.quantize(Decimal("0.01"))

    # =========================================================================
    # CÁLCULOS DE ATRASO
    # =========================================================================

    def calcular_dias_atraso(
        self,
        prestamo_id: int,
        prestamo: Dict[str, Any] = None,
        fecha_ref: date = None,
    ) -> int:
        """
        Calcula los días de atraso de un préstamo respecto a una fecha.
        """
        if fecha_ref is None:
            fecha_ref = date.today()

        if prestamo is None:
            prestamo = self._obtener_datos_prestamo(prestamo_id)
            if prestamo is None:
                return 0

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
            (prestamo_id, fecha_ref.isoformat()),
            one=True,
        )
        fecha_ultimo = ultimo_pago_row[0] if ultimo_pago_row else None
        fecha_ultimo = self._parse_date(fecha_ultimo)
        return self._calcular_dias_atraso_con_fecha(
            prestamo, fecha_ultimo, fecha_ref
        )

    def _calcular_dias_atraso_cronograma(
        self, prestamo_id: int, prestamo: Dict[str, Any], fecha_ref: date
    ) -> int:
        """
        Calcula días de atraso basado en el cronograma esperado.
        """
        frecuencia = prestamo.get("frecuencia_pago", "mensual")
        dias_periodo = self._dias_por_frecuencia(frecuencia)

        # Fecha del préstamo
        fecha_prestamo = prestamo["fecha"]
        if isinstance(fecha_prestamo, str):
            fecha_prestamo = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()

        # Obtener fecha último pago ANTES de la fecha de referencia
        fecha_ultimo = self._obtener_fecha_ultimo_pago(prestamo_id, fecha_ref)
        if fecha_ultimo is None:
            fecha_base = fecha_prestamo
        else:
            fecha_base = fecha_ultimo

        proxima_esperada = fecha_base + timedelta(days=dias_periodo)

        dias = (fecha_ref - proxima_esperada).days
        return max(0, dias)

    def calcular_dias_sin_pago(self, prestamo_id: int) -> int:
        """
        Calcula los días desde el último pago.

        Args:
            prestamo_id: ID del préstamo

        Returns:
            Días desde el último pago
        """
        fecha_ultimo = self._obtener_fecha_ultimo_pago(
            prestamo_id, hasta_fecha=date.today()
        )
        if fecha_ultimo is None:
            # Sin pagos, calcular desde fecha del préstamo
            prestamo = self._obtener_datos_prestamo(prestamo_id)
            if prestamo is None:
                return 0
            fecha_prestamo = prestamo["fecha"]
            if isinstance(fecha_prestamo, str):
                fecha_prestamo = datetime.strptime(fecha_prestamo, "%Y-%m-%d").date()
            return (date.today() - fecha_prestamo).days

        return (date.today() - fecha_ultimo).days

    # =========================================================================
    # MÉTODOS AUXILIARES
    # =========================================================================

    @staticmethod
    def _parse_date(value) -> Optional[date]:
        """Convierte fechas SQLite a objetos date."""
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None
        return None

    @classmethod
    def _dias_por_frecuencia(cls, frecuencia: Any) -> int:
        """Normaliza una frecuencia y devuelve días de período seguros."""
        frecuencia_value = (
            frecuencia.value if hasattr(frecuencia, "value") else frecuencia
        )
        if isinstance(frecuencia_value, str):
            frecuencia_value = frecuencia_value.strip().lower()

        dias_periodo = cls.DIAS_POR_FRECUENCIA.get(frecuencia_value, 30)
        try:
            return int(dias_periodo)
        except (TypeError, ValueError):
            return 30

    def _calcular_dias_atraso_con_fecha(
        self, prestamo: Dict[str, Any], fecha_ultimo: Optional[date], fecha_ref: date
    ) -> int:
        """Calcula mora con datos de préstamo y último pago ya precargados."""
        fecha_prestamo = self._parse_date(prestamo.get("fecha"))
        if not fecha_prestamo:
            return 0
        from app.domain.services.financial import FinancialService

        fecha_primer_pago = self._parse_date(prestamo.get("fecha_vencimiento"))
        frecuencia = prestamo.get("frecuencia_pago", "mensual")
        return FinancialService().calcular_dias_atraso(
            fecha_prestamo=fecha_prestamo,
            fecha_primer_pago=fecha_primer_pago,
            fecha_ultimo_pago=fecha_ultimo,
            frecuencia=frecuencia,
            fecha_referencia=fecha_ref,
        )

    def _obtener_datos_prestamo(self, prestamo_id: int) -> Optional[Dict[str, Any]]:
        """Obtiene datos básicos de un préstamo."""
        query = """
            SELECT id, nombre_cliente, monto, interes, fecha,
                   cuotas, frecuencia_pago, fecha_vencimiento, estado
            FROM prestamos WHERE id = ?
        """
        row = execute_query(query, (prestamo_id,), one=True)
        if row:
            return {
                "id": row[0],
                "nombre_cliente": row[1],
                "monto": row[2],
                "interes": row[3],
                "fecha": row[4],
                "cuotas": row[5],
                "frecuencia_pago": row[6] or "mensual",
                "fecha_vencimiento": row[7],
                "estado": row[8] or "activo",
            }
        return None

    def _obtener_fecha_ultimo_pago(
        self, prestamo_id: int, hasta_fecha: date = None
    ) -> Optional[date]:
        """Obtiene la fecha del último pago, opcionalmente hasta una fecha de referencia."""  # noqa: E501
        query = """
            SELECT MAX(fecha) FROM abonos
            WHERE prestamo_id = ?
            AND tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
        """
        params = [prestamo_id]
        if hasta_fecha:
            query += " AND fecha <= ?"
            params.append(hasta_fecha.strftime("%Y-%m-%d"))

        row = execute_query(query, tuple(params), one=True)
        if row and row[0]:
            if isinstance(row[0], date):
                return row[0]
            return datetime.strptime(row[0], "%Y-%m-%d").date()
        return None

    def _generar_justificacion(
        self,
        factor_atraso: Decimal,
        factor_consistencia: Decimal,
        factor_historial: Decimal,
        nivel: NivelRiesgo,
    ) -> str:
        """Genera una justificación legible del resultado."""
        razones = []

        if factor_atraso > Decimal("0.5"):
            razones.append("Atraso significativo en pagos")
        elif factor_atraso > Decimal("0.2"):
            razones.append("Leve retraso en cronograma")

        if factor_consistencia > Decimal("0.5"):
            razones.append("Pagos irregulares")

        if factor_historial > Decimal("0.5"):
            razones.append("Historial crediticio desfavorable")
        elif factor_historial < Decimal("0.2"):
            razones.append("Buen historial crediticio")

        if not razones:
            if nivel == NivelRiesgo.BAJO:
                return "Cliente cumplido con buen historial"
            elif nivel == NivelRiesgo.MEDIO:
                return "Riesgo moderado, monitorear"
            else:
                return "Requiere atención inmediata"

        return "; ".join(razones)

    def obtener_estadisticas_riesgo(self) -> Dict[str, Any]:
        """
        Genera un resumen estadístico de la distribución de riesgo en la cartera.
        """
        query = "SELECT id FROM prestamos WHERE estado = 'activo' OR estado IS NULL"
        rows = execute_query(query)
        prestamo_ids = [row[0] for row in rows]

        stats = {
            "riesgo_bajo": 0,
            "riesgo_medio": 0,
            "riesgo_alto": 0,
            "total_prestamos": len(prestamo_ids),
        }

        for pid in prestamo_ids:
            resultado = self.evaluar_riesgo(pid)
            if resultado.nivel == NivelRiesgo.BAJO:
                stats["riesgo_bajo"] += 1
            elif resultado.nivel == NivelRiesgo.MEDIO:
                stats["riesgo_medio"] += 1
            elif resultado.nivel == NivelRiesgo.ALTO:
                stats["riesgo_alto"] += 1

        return stats

    # =========================================================================
    # ESTADÍSTICAS DE RIESGO
    # =========================================================================

    def actualizar_puntaje(self, nombre_cliente: str) -> bool:
        """
        Calcula el puntaje crediticio usando modelo FICO/Datacrédito.

        5 Factores Ponderados:
        - Historial de Pagos (35%): Promedio días entre pagos
        - Nivel de Endeudamiento (30%): Deuda activa / Capacidad histórica
        - Antigüedad Crediticia (15%): Meses como cliente
        - Comportamiento Reciente (10%): Estado últimos 3 préstamos
        - Rentabilidad Generada (10%): Intereses pagados al negocio

        Score resultante: 300-850
        """
        from app.infrastructure.database.repositories.client import (
            get_client_repository,
        )

        client_repo = get_client_repository()

        client = client_repo.get_by_name(nombre_cliente)
        if not client:
            return False

        puntaje_anterior = client.puntaje_crediticio

        # Obtener estadísticas completas del cliente
        stats = client_repo.get_loans_summary(nombre_cliente)

        # === MODELO FICO/DATACRÉDITO (5 FACTORES) ===

        # -----------------------------------------------------------------
        # FACTOR 1: HISTORIAL DE PAGOS (35%)
        # Evalúa puntualidad promedio en días entre pagos
        # -----------------------------------------------------------------
        promedio_dias = stats.get("promedio_dias", 30) or 30

        if promedio_dias <= 20:
            factor_pago = 1.0  # Excelente
        elif promedio_dias <= 30:
            factor_pago = 0.8  # Bueno
        elif promedio_dias <= 45:
            factor_pago = 0.5  # Regular
        elif promedio_dias <= 60:
            factor_pago = 0.3  # Malo
        else:
            factor_pago = 0.1  # Muy malo

        # -----------------------------------------------------------------
        # FACTOR 2: NIVEL DE ENDEUDAMIENTO (30%)
        # Deuda activa vs. Capacidad (monto histórico total)
        # Umbral ideal: < 30% = excelente, > 50% = preocupante
        # -----------------------------------------------------------------
        monto_historico = stats.get("monto_total_historico", 0) or 1

        # Obtener deuda activa actual
        query_deuda = """
            SELECT COALESCE(SUM(monto), 0)
            FROM prestamos
            WHERE nombre_cliente = ? AND estado = 'activo'
        """
        deuda_activa = float(
            execute_query(query_deuda, (nombre_cliente,), one=True)[0] or 0
        )

        if monto_historico > 0:
            ratio_endeudamiento = deuda_activa / monto_historico
        else:
            ratio_endeudamiento = 0

        if ratio_endeudamiento == 0:
            factor_deuda = 1.0  # Sin deuda activa
        elif ratio_endeudamiento <= 0.20:
            factor_deuda = 0.9  # Muy bajo
        elif ratio_endeudamiento <= 0.30:
            factor_deuda = 0.7  # Saludable (umbral Datacrédito)
        elif ratio_endeudamiento <= 0.50:
            factor_deuda = 0.5  # Moderado
        elif ratio_endeudamiento <= 0.70:
            factor_deuda = 0.3  # Alto
        else:
            factor_deuda = 0.1  # Sobre-endeudado

        # -----------------------------------------------------------------
        # FACTOR 3: ANTIGÜEDAD CREDITICIA (15%)
        # Meses desde primer préstamo
        # -----------------------------------------------------------------
        meses_cliente = stats.get("meses_antiguedad", 0) or 0

        if meses_cliente >= 24:
            factor_antiguedad = 1.0  # 2+ años
        elif meses_cliente >= 12:
            factor_antiguedad = 0.7  # 1+ año
        elif meses_cliente >= 6:
            factor_antiguedad = 0.5  # 6+ meses
        else:
            factor_antiguedad = 0.3  # Cliente nuevo

        # -----------------------------------------------------------------
        # FACTOR 4: COMPORTAMIENTO RECIENTE (10%)
        # Estado de los últimos 3 préstamos
        # -----------------------------------------------------------------
        query_recientes = """
            SELECT estado FROM prestamos
            WHERE nombre_cliente = ?
            ORDER BY fecha DESC, id DESC
            LIMIT 3
        """
        recientes = execute_query(query_recientes, (nombre_cliente,))

        if recientes:
            pagados_recientes = sum(1 for r in recientes if r[0] == "pagado")
            total_recientes = len(recientes)
            factor_reciente = (
                pagados_recientes / total_recientes if total_recientes > 0 else 0.3
            )
        else:
            factor_reciente = 0.3  # Sin datos

        # -----------------------------------------------------------------
        # FACTOR 5: RENTABILIDAD GENERADA (10%)
        # Intereses pagados al negocio
        # -----------------------------------------------------------------
        intereses = stats.get("intereses_generados", 0) or 0

        if intereses >= 500_000:
            factor_rentabilidad = 1.0  # Cliente muy rentable
        elif intereses >= 200_000:
            factor_rentabilidad = 0.7  # Rentable
        elif intereses >= 100_000:
            factor_rentabilidad = 0.5  # Buen margen
        else:
            factor_rentabilidad = 0.3  # Bajo margen

        # -----------------------------------------------------------------
        # CÁLCULO FINAL DEL SCORE
        # Base: 300, Máximo adicional: 550 (total 850)
        # -----------------------------------------------------------------
        score_ponderado = (
            (factor_pago * 0.35)
            + (factor_deuda * 0.30)
            + (factor_antiguedad * 0.15)
            + (factor_reciente * 0.10)
            + (factor_rentabilidad * 0.10)
        )

        puntaje = int(300 + (score_ponderado * 550))
        puntaje = max(300, min(850, puntaje))  # Clamp [300, 850]

        # -----------------------------------------------------------------
        # AJUSTES POR EVENTOS ESPECIALES
        # -----------------------------------------------------------------

        # Penalización por consolidaciones (indica incumplimiento previo)
        query_cons = """
            SELECT COUNT(*) FROM consolidaciones c
            JOIN prestamos p ON c.prestamo_consolidado_id = p.id
            WHERE p.nombre_cliente = ?
        """
        num_cons = execute_query(query_cons, (nombre_cliente,), one=True)[0] or 0
        puntaje -= num_cons * 50  # -50 pts por cada consolidación

        # Límite final
        puntaje = max(300, min(850, puntaje))

        # Determinar categoría
        if puntaje >= 750:
            categoria = "BAJO"  # Excelente (Riesgo Bajo)
        elif puntaje >= 650:
            categoria = "MEDIO-BAJO"  # Bueno
        elif puntaje >= 500:
            categoria = "MEDIO-ALTO"  # Regular
        else:
            categoria = "ALTO"  # Crítico (Riesgo Alto)

        # Actualizar repositorio
        client_repo.update_score(
            client_id=client.id,
            puntaje=puntaje,
            categoria=categoria,
            stats=stats,
        )

        # Registrar en historial si hay cambio significativo
        if abs(puntaje - puntaje_anterior) >= 5:
            client_repo.record_score_change(
                client_id=client.id,
                anterior=puntaje_anterior,
                nuevo=puntaje,
                motivo="Scoring FICO/Datacrédito automático",
            )

        return True

    def obtener_recomendaciones(self, nombre_cliente: str) -> List[Dict[str, str]]:
        """
        Genera recomendaciones estratégicas y accionables para el cliente.
        Analiza: Puntaje, Deuda, Límite Sugerido y Puntualidad.
        """
        from app.infrastructure.database.repositories.client import (
            get_client_repository,
        )

        client_repo = get_client_repository()

        client = client_repo.get_by_name(nombre_cliente)
        if not client:
            return []

        stats = client_repo.get_loans_summary(nombre_cliente)
        limite_info = self.obtener_limite_credito(nombre_cliente)

        puntaje = client.puntaje_crediticio
        deuda_actual = limite_info.get("deuda_actual", 0)
        sugerido = limite_info.get("sugerido", 0)
        promedio_dias = stats.get("promedio_dias", 0)
        total_p = client.total_prestamos_historicos or 0

        recoms = []

        # 1. CRÍTICO: Sobreendeudamiento
        if deuda_actual > (sugerido * 1.2) and deuda_actual > 0:
            recoms.append(
                {
                    "tipo": "RESTRICCIÓN",
                    "mensaje": "CAPACIDAD EXCEDIDA. Detener nuevos créditos hasta reducir deuda actual.",  # noqa: E501
                    "icono": "⛔",
                    "prioridad": 1,
                }
            )

        # 2. ESTRATÉGICO: Expansión / Crecimiento
        elif (
            puntaje >= 700 and sugerido > (deuda_actual + 100000) and promedio_dias <= 5
        ):
            mensaje = "OPORTUNIDAD: Perfil sólido. Aumentar cupo en próximo desembolso."
            if total_p > 5:
                mensaje = "VIP: Cliente leal e impecable. Ofrecer tasa preferencial."
            recoms.append(
                {
                    "tipo": "CRECIMIENTO",
                    "mensaje": mensaje,
                    "icono": "🚀",
                    "prioridad": 2,
                }
            )

        # 3. OPERATIVO: Consolidación
        if client.prestamos_activos > 2:
            recoms.append(
                {
                    "tipo": "ESTRUCTURA",
                    "mensaje": f"CONSOLIDAR: Posee {client.prestamos_activos} préstamos activos. Unificar para control.",  # noqa: E501
                    "icono": "⚖️",
                    "prioridad": 3,
                }
            )

        # 4. PREVENTIVO: Puntualidad / Seguimiento
        if promedio_dias > 15:
            recoms.append(
                {
                    "tipo": "SEGUIMIENTO",
                    "mensaje": "ALERTA PREVENTIVA: Retrasos frecuentes. Acortar plazos o frecuencia de abono.",  # noqa: E501
                    "icono": "⏰",
                    "prioridad": 4,
                }
            )
        elif total_p < 2:
            recoms.append(
                {
                    "tipo": "NUEVO",
                    "mensaje": "HISTORIAL BREVE: Validar referencias antes de incrementos fuertes.",  # noqa: E501
                    "icono": "🌱",
                    "prioridad": 5,
                }
            )

        # Si no hay nada especial y el puntaje es bueno
        if not recoms and puntaje >= 650:
            recoms.append(
                {
                    "tipo": "MANTENER",
                    "mensaje": "COMPORTAMIENTO ESTABLE. Mantener condiciones actuales.",
                    "icono": "✅",
                    "prioridad": 10,
                }
            )

        # Ordenar por prioridad
        recoms.sort(key=lambda x: x.get("prioridad", 99))
        return recoms

    def obtener_limite_credito(self, nombre_cliente: str) -> Dict[str, Any]:
        """
        Calcula el límite de crédito sugerido para un cliente.

        Algoritmo:
        - Base: Promedio de los montos pagados exitosamente.
        - Factor Multiplicador: Según el puntaje crediticio.
        - Ajuste por Deuda: Restar capital de préstamos activos.
        """
        from app.infrastructure.database.repositories.client import (
            get_client_repository,
        )

        client_repo = get_client_repository()

        client = client_repo.get_by_name(nombre_cliente)
        if not client:
            return {
                "sugerido": 0,
                "confianza": 0,
                "justificacion": "No se encontró el cliente.",
            }

        stats = client_repo.get_loans_summary(nombre_cliente)
        puntaje = client.puntaje_crediticio

        # 1. Calcular base (Máximo pagado anteriormente o promedio)
        # Consultamos el máximo monto pagado
        query_max = "SELECT MAX(monto) FROM prestamos WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?) AND estado = 'pagado'"  # noqa: E501
        row_max = execute_query(query_max, (nombre_cliente,), one=True)
        max_pagado = float(row_max[0] or 100000)  # Base mínima si no hay historial

        # 2. Factor multiplicador por scoring
        if puntaje >= 750:
            factor = 1.5  # 150% del anterior
        elif puntaje >= 650:
            factor = 1.2  # 120% del anterior
        elif puntaje >= 500:
            factor = 0.9  # 90% (conservador)
        else:
            factor = 0.5  # 50% (restricción)

        # 3. Ajuste por deuda activa
        query_activa = "SELECT COALESCE(SUM(monto), 0) FROM prestamos WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?) AND estado = 'activo'"  # noqa: E501
        deuda_activa = float(
            execute_query(query_activa, (nombre_cliente,), one=True)[0] or 0
        )

        sugerido = (max_pagado * factor) - deuda_activa
        sugerido = max(0, round(sugerido, -2))  # Redondear a la centena

        # Generar justificación
        if puntaje >= 750:
            just = f"Basado en su excelente historial y cumplimiento puntual ({stats['promedio_dias']} días promedio)."  # noqa: E501
        elif deuda_activa > sugerido:
            just = "El cliente posee una carga de deuda activa elevada para su perfil actual."  # noqa: E501
        elif factor < 1.0:
            just = "Se sugiere cautela debido a retrasos puntuales o historial breve."
        else:
            just = "Monto calculado según su historial de pagos previos y capacidad demostrada."  # noqa: E501

        return {
            "sugerido": sugerido,
            "confianza": int((puntaje / 850) * 100),
            "justificacion": just,
            "max_pagado": max_pagado,
            "deuda_actual": deuda_activa,
        }

    def reconstruir_tendencia_mora(self) -> List[Dict[str, Any]]:
        """
        Reconstruye la tendencia histórica de mora basada en los datos actuales.
        Simula el estado de todos los préstamos para cada fin de mes de los últimos 6
        meses.
        """
        hoy = date.today()
        snapshots = []

        # Iterar últimos 6 meses (hacia atrás)
        for i in range(5, -1, -1):
            # Calcular último día del mes i meses atrás
            referencia_delta = hoy.replace(day=1)
            for _ in range(i):
                referencia_delta = (referencia_delta - timedelta(days=1)).replace(day=1)

            # Fin de ese mes:
            siguiente_mes = (referencia_delta + timedelta(days=32)).replace(day=1)
            fecha_ref = siguiente_mes - timedelta(days=1)

            # Si es el mes actual, usar hoy
            if i == 0:
                fecha_ref = hoy

            mes_label = fecha_ref.strftime("%Y-%m")

            # Obtener préstamos que estaban creados en esa fecha
            from app.domain.services.financial import get_financial_service

            financial_svc = get_financial_service()
            query_historica = "SELECT id, nombre_cliente, monto, interes, fecha, cuotas, frecuencia_pago, fecha_vencimiento, estado FROM prestamos WHERE fecha <= ?"  # noqa: E501
            rows = execute_query(query_historica, (fecha_ref.strftime("%Y-%m-%d"),))
            prestamo_ids = [row[0] for row in rows]
            saldos_lote = financial_svc.calcular_saldo_lote(
                prestamo_ids, fecha_hasta=fecha_ref
            )
            ultimas_fechas = {}
            for ids_chunk in chunked(prestamo_ids):
                placeholders = ", ".join("?" for _ in ids_chunk)
                query_ultimos = f"""
                    SELECT prestamo_id, MAX(fecha)
                    FROM abonos
                    WHERE prestamo_id IN ({placeholders})
                      AND tipo IN (
                          'capital', 'interes', 'total', 'mixto', 'capital_interes'
                      )
                      AND fecha <= ?
                    GROUP BY prestamo_id
                """
                ultimas_fechas.update(
                    {
                        row[0]: self._parse_date(row[1])
                        for row in execute_query(
                            query_ultimos,
                            tuple(ids_chunk) + (fecha_ref.strftime("%Y-%m-%d"),),
                        )
                    }
                )

            count_30 = 0
            count_60 = 0
            count_90 = 0

            for row in rows:
                p_id = row[0]
                p_data = {
                    "id": row[0],
                    "nombre_cliente": row[1],
                    "monto": row[2],
                    "interes": row[3],
                    "fecha": row[4],
                    "cuotas": row[5],
                    "frecuencia_pago": row[6] or "mensual",
                    "fecha_vencimiento": row[7],
                    "estado": row[8],
                }

                # Calcular saldo a esa fecha (esto es pesado, pero es para
                # reconstrucción inicial)
                saldo_a_fecha = saldos_lote.get(p_id)
                if not saldo_a_fecha:
                    continue

                if saldo_a_fecha.total < Decimal("1.0"):
                    continue  # Estaba pagado o no existía deuda aún

                dias = self._calcular_dias_atraso_con_fecha(
                    p_data, ultimas_fechas.get(p_id), fecha_ref
                )

                if dias <= 0:
                    continue
                elif dias <= 30:
                    count_30 += 1
                elif dias <= 60:
                    count_60 += 1
                else:
                    count_90 += 1

            snapshots.append(
                {
                    "mes": mes_label,
                    "dias_30": count_30,
                    "dias_60": count_60,
                    "dias_90": count_90,
                }
            )

        return snapshots

    def obtener_datos_tendencia(self) -> Dict[str, List[Any]]:
        """
        Obtiene los datos de tendencia sin escribir durante una lectura.
        """
        # 1. Intentar leer de la tabla de snapshots
        query = "SELECT mes, count_30, count_60, count_90 FROM snapshots_mora ORDER BY mes ASC"  # noqa: E501
        rows = execute_query(query)

        # 2. Si no hay 6 snapshots, reconstruir (o si el más reciente tiene > 1 día)
        # Para simplificar: si está vacío, reconstruir.
        ultimo_mes = rows[-1][0] if rows else None
        mes_actual = date.today().strftime("%Y-%m")
        if not rows or ultimo_mes < mes_actual:
            logger.info("Reconstruyendo tendencia histórica de mora...")
            rows = [
                (
                    snap["mes"],
                    snap["dias_30"],
                    snap["dias_60"],
                    snap["dias_90"],
                )
                for snap in self.reconstruir_tendencia_mora()
            ]

        # 3. Formatear para el gráfico
        return {
            "meses": [r[0] for r in rows],
            "dias_30": [r[1] for r in rows],
            "dias_60": [r[2] for r in rows],
            "dias_90": [r[3] for r in rows],
        }


# =============================================================================
# SINGLETON
# =============================================================================

_risk_service_instance = None


def get_risk_service() -> RiskService:
    """Obtiene la instancia singleton del servicio de riesgo."""
    global _risk_service_instance
    if _risk_service_instance is None:
        _risk_service_instance = RiskService()
    return _risk_service_instance
