"""
Vistas centrales para el análisis de cartera y métricas.
"""

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    current_app,
    Response,
)
from werkzeug.wrappers import Response as WerkzeugResponse
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_CEILING
from typing import Dict, List, Any
import io
import csv

# Importar utilidades y autenticación
from app.infrastructure.security.auth import login_required
from app.utils.helpers import calcular_proxima_fecha_pago

# =============================================================================
# NUEVOS MÓDULOS (Arquitectura Refactorizada)
# =============================================================================
from app.infrastructure.database.repositories import (
    get_loan_repository,
    get_payment_repository,
    get_client_repository,
)
from app.infrastructure.database.connection import chunked, execute_query
from app.domain.entities import FrecuenciaPago

from app.domain.services import (
    get_financial_service,
    get_risk_service,
    get_statistics_service,
)
from app.domain.services.cashflow import get_cashflow_service


# Fin de Módulos (Arquitectura Refactorizada)

# Crear blueprint
bp = Blueprint("dashboard", __name__)


def _calcular_dias_atraso_batch(
    prestamos: List[Any], ultimas_fechas: Dict[int, Any], fecha_ref: date
) -> Dict[int, int]:
    """Calcula días de atraso para préstamos usando fechas ya cargadas."""
    financial_svc = get_financial_service()
    resultado = {}

    for prestamo in prestamos:
        frecuencia = prestamo.frecuencia_pago
        if hasattr(frecuencia, "value"):
            frecuencia = frecuencia.value

        fecha_primer_pago = prestamo.fecha_vencimiento
        if isinstance(fecha_primer_pago, str):
            fecha_primer_pago = datetime.strptime(
                fecha_primer_pago, "%Y-%m-%d"
            ).date()
        fecha_base = ultimas_fechas.get(prestamo.id)
        if fecha_base:
            if isinstance(fecha_base, str):
                fecha_base = datetime.strptime(fecha_base, "%Y-%m-%d").date()
        resultado[prestamo.id] = financial_svc.calcular_dias_atraso(
            fecha_prestamo=prestamo.fecha,
            fecha_primer_pago=fecha_primer_pago,
            fecha_ultimo_pago=fecha_base,
            frecuencia=frecuencia,
            fecha_referencia=fecha_ref,
        )

    return resultado


_PRIORIDAD_ESTADO = {
    "Vencido": 0,
    "Activo": 1,
    "Pagado": 2,
    "Refinanciado": 3,
    "Consolidado": 4,
    "Anulado": 5,
}


def _priorizar_prestamos(prestamos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Ordena la cartera por urgencia operativa sin mutar la lista original."""
    return sorted(
        prestamos,
        key=lambda prestamo: (
            _PRIORIDAD_ESTADO.get(prestamo.get("estado", ""), 6),
            -int(prestamo.get("dias_atraso") or 0),
            int(prestamo.get("id") or 0),
        ),
    )


def _calcular_resumen_atencion(
    prestamos: List[Dict[str, Any]],
) -> Dict[str, float | int]:
    """Resume los préstamos vencidos para la primera acción del dashboard."""
    vencidos = [
        prestamo for prestamo in prestamos if prestamo.get("estado") == "Vencido"
    ]
    return {
        "vencidos": len(vencidos),
        "saldo_vencido": sum(
            float(prestamo.get("saldo") or 0) for prestamo in vencidos
        ),
        "max_dias_atraso": max(
            (int(prestamo.get("dias_atraso") or 0) for prestamo in vencidos),
            default=0,
        ),
    }


# =============================================================================
# RUTAS DEL BLUEPRINT
# =============================================================================


@bp.route("/")
@login_required
def index():
    """Página principal con listado de préstamos y filtros avanzados."""
    loan_repo = get_loan_repository()
    financial_svc = get_financial_service()
    stats_svc = get_statistics_service()

    filtro = request.args.get("filtro", "activos")
    buscar = request.args.get("buscar", "").strip()
    frecuencia = request.args.get("frecuencia", "")
    fecha_inicio = request.args.get("fecha_inicio", "")
    fecha_fin = request.args.get("fecha_fin", "")
    page = request.args.get("page", 1, type=int)
    per_page = 10

    # Obtener préstamos usando repositorio
    # Incluir todos los estados si el filtro los requiere
    include_all = filtro in ("todos", "consolidados", "refinanciados", "anulados")
    prestamos_entities = loan_repo.get_all(include_all_states=include_all)
    payment_counts = loan_repo.get_payment_counts([p.id for p in prestamos_entities])

    # OPTIMIZACIÓN: Calcular saldos en lote (2 queries en lugar de N queries)
    prestamo_ids = [p.id for p in prestamos_entities]
    saldos_lote = financial_svc.calcular_saldo_lote(prestamo_ids)

    # Procesar con saldo y filtrar
    prestamos_con_saldo = []
    prestamos_operativos = []
    for p in prestamos_entities:
        saldo_info = saldos_lote.get(p.id)
        if not saldo_info:
            continue

        # Obtener estado real del préstamo
        estado_db = p.estado.value if hasattr(p.estado, "value") else p.estado

        freq_val = (
            p.frecuencia_pago.value
            if hasattr(p.frecuencia_pago, "value")
            else p.frecuencia_pago
        )

        # Convertir fechas string a date para comparación
        fecha_prestamo = (
            p.fecha
            if isinstance(p.fecha, date)
            else datetime.strptime(p.fecha, "%Y-%m-%d").date()
        )

        # Helper para parsear fechas con diferentes formatos
        def parse_fecha(fecha_str):
            if not fecha_str:
                return None
            # Normalizar: reemplazar _ por -
            fecha_str = fecha_str.replace("_", "-")
            try:
                return datetime.strptime(fecha_str, "%Y-%m-%d").date()
            except ValueError:
                return None

        # Determinar estado para mostrar
        saldo_total = float(saldo_info.total)
        dias_atraso = getattr(saldo_info, "dias_atraso", 0)

        # Prioridad de estados cerrados > pagado > vencido > activo.
        if estado_db == "anulado":
            estado_desc = "Anulado"
        elif estado_db == "consolidado":
            estado_desc = "Consolidado"
        elif estado_db == "refinanciado":
            estado_desc = "Refinanciado"
        elif saldo_total <= 1.0:
            estado_desc = "Pagado"
        elif dias_atraso > 0:
            estado_desc = "Vencido"
        else:
            estado_desc = "Activo"

        prestamo_view = {
            "id": p.id,
            "cliente": p.nombre_cliente,
            "monto": p.monto,
            "interes": p.interes,
            "fecha": p.fecha,
            "cuotas": p.cuotas,
            "observaciones": p.observaciones,
            "estado": estado_desc,
            "frecuencia": freq_val,
            "saldo": float(saldo_info.total),
            "dias_atraso": dias_atraso,
            "puede_anular": (
                estado_db == "activo" and payment_counts.get(p.id, 0) > 0
            ),
            "puede_eliminar": (
                estado_db == "activo" and payment_counts.get(p.id, 0) == 0
            ),
        }
        prestamos_operativos.append(prestamo_view)

        # Aplicar filtros de exploración después de conservar el resumen global.
        if buscar and buscar.lower() not in p.nombre_cliente.lower():
            continue
        if frecuencia and freq_val != frecuencia:
            continue
        if fecha_inicio:
            fecha_inicio_date = parse_fecha(fecha_inicio)
            if fecha_inicio_date and fecha_prestamo < fecha_inicio_date:
                continue
        if fecha_fin:
            fecha_fin_date = parse_fecha(fecha_fin)
            if fecha_fin_date and fecha_prestamo > fecha_fin_date:
                continue

        # Aplicar filtros de estado
        if filtro == "activos" and estado_desc not in ("Activo", "Vencido"):
            continue
        if filtro == "pagados" and estado_desc != "Pagado":
            continue
        if filtro == "consolidados" and estado_desc != "Consolidado":
            continue
        if filtro == "refinanciados" and estado_desc != "Refinanciado":
            continue
        if filtro == "anulados" and estado_desc != "Anulado":
            continue
        if filtro in ("vencidos", "mora") and estado_desc != "Vencido":
            continue
        # 'todos' - no filtra nada

        prestamos_con_saldo.append(prestamo_view)

    prestamos_con_saldo = _priorizar_prestamos(prestamos_con_saldo)
    prestamos_operativos = _priorizar_prestamos(prestamos_operativos)
    prestamos_atencion = [
        prestamo
        for prestamo in prestamos_operativos
        if prestamo.get("estado") == "Vencido"
    ]
    resumen_atencion = _calcular_resumen_atencion(prestamos_operativos)

    # CORRECCIÓN: Calcular resumen desde préstamos procesados (igual que monolítico)
    # El monolítico calcula el resumen desde prestamos_filtrados, no de forma global
    from app.infrastructure.database.repositories.payment import (
        get_payment_repository,
    )

    payment_repo = get_payment_repository()

    # Calcular desde préstamos con saldo (antes de filtrar por estado activo/pagado)
    # Para esto necesito una lista sin filtro de estado
    prestamos_para_resumen = []
    for p in prestamos_entities:
        estado_val = p.estado.value if hasattr(p.estado, "value") else p.estado
        if estado_val in ("refinanciado", "consolidado", "anulado"):
            continue
        # Reutilizar el cálculo batch realizado antes de renderizar el listado.
        # Volver a calcularlo aquí convertía el resumen en una consulta por
        # préstamo aunque `saldos_lote` ya contenía exactamente esos datos.
        saldo_info = saldos_lote.get(p.id)
        if not saldo_info:
            continue
        prestamos_para_resumen.append(
            {
                "id": p.id,
                "saldo": float(saldo_info.total),
                "interes": float(saldo_info.interes_corriente),
            }
        )

    prestamos_activos = len([p for p in prestamos_para_resumen if p["saldo"] > 1.0])
    capital_total = sum(p["saldo"] for p in prestamos_para_resumen if p["saldo"] > 1.0)

    # El Interés Estimado en el monolítico es SIEMPRE el total global de la DB
    kpis_globales = stats_svc.obtener_kpis_dashboard()
    interes_estimado = float(kpis_globales["interes_estimado"])

    resumen = {
        "prestamos_activos": prestamos_activos,
        "capital_total": capital_total,
        "interes_estimado": interes_estimado,
        "total_abonos": payment_repo.count_payments(),
        "entregados_mes": loan_repo.get_loans_this_month(),
        "recuperado_mes": float(payment_repo.get_total_recovered_this_month()),
    }

    # Paginación
    total_items = len(prestamos_con_saldo)
    total_pages = (total_items + per_page - 1) // per_page
    page = max(1, min(page, total_pages)) if total_pages > 0 else 1
    start_index = (page - 1) * per_page
    end_index = min(start_index + per_page, total_items)
    prestamos_paginados = prestamos_con_saldo[start_index:end_index]

    pagination = {
        "current_page": page,
        "total_pages": total_pages,
        "total_items": total_items,
        "start_index": start_index + 1 if total_items > 0 else 0,
        "end_index": end_index,
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "per_page": per_page,
    }

    return render_template(
        "dashboard/index.html",
        prestamos=prestamos_paginados,
        prestamos_atencion=prestamos_atencion,
        resumen=resumen,
        resumen_atencion=resumen_atencion,
        filtro=filtro,
        pagination=pagination,
    )


@bp.route("/dashboard_unificado", methods=["GET", "POST"])
@login_required
def dashboard_unificado():
    """Vista unificada de métricas y proyecciones de negocio."""
    cantidad_meses = request.form.get("meses", 12, type=int) or 12
    cantidad_meses = max(1, min(cantidad_meses, 36))
    context = _preparar_contexto_dashboard(cantidad_meses)
    return render_template("dashboard/dashboard_unificado.html", **context)


def _obtener_prestamos_activos_para_informe() -> List[Dict[str, Any]]:
    """
    Obtiene préstamos activos con datos detallados para el informe PDF.
    Incluye saldo pendiente, interés pendiente y cuotas restantes.
    """
    loan_repo = get_loan_repository()
    financial_svc = get_financial_service()

    # Usar get_active_loans() que es más robusto
    prestamos_activos = loan_repo.get_active_loans()
    prestamo_ids = [p.id for p in prestamos_activos]
    saldos_lote = financial_svc.calcular_saldo_lote(prestamo_ids)
    resultado: List[Dict[str, Any]] = []

    for p in prestamos_activos:
        try:
            saldo_info = saldos_lote.get(p.id)
            if not saldo_info:
                continue
            saldo_total = float(saldo_info.total if saldo_info else 0)

            # Solo incluir préstamos con saldo > 0
            if saldo_total <= 0:
                continue

            # Obtener interés pendiente del cálculo
            interes_pendiente = float(saldo_info.interes_corriente if saldo_info else 0)

            # Calcular cuotas restantes correctamente
            cuotas_restantes = None
            if p.cuotas is not None and p.cuotas > 0:
                # Derivar cuotas restantes del capital pendiente, no del número
                # de filas de abonos (un pago puede ser parcial o mixto).
                capital_periodo = Decimal(str(p.monto)) / Decimal(str(p.cuotas))
                cuotas_restantes = int(
                    (
                        saldo_info.capital_pendiente / capital_periodo
                    ).to_integral_value(rounding=ROUND_CEILING)
                )
                cuotas_restantes = min(p.cuotas, max(0, cuotas_restantes))

            resultado.append(
                {
                    "id": p.id,
                    "cliente": p.nombre_cliente,
                    "capital": float(p.monto),
                    "saldo_pendiente": saldo_total,
                    "interes_pendiente": round(interes_pendiente, 2),
                    "cuotas_restantes": cuotas_restantes,  # None si no hay cuotas definidas  # noqa: E501
                    "frecuencia": (
                        p.frecuencia_pago.value
                        if hasattr(p.frecuencia_pago, "value")
                        else str(p.frecuencia_pago)
                    ),
                }
            )
        except Exception as exc:
            current_app.logger.warning(
                "No se pudo calcular el préstamo %s para el informe: %s",
                p.id,
                exc,
            )
            continue  # Saltar préstamos con errores

    # Ordenar por saldo descendente
    resultado.sort(key=lambda x: x["saldo_pendiente"], reverse=True)
    return resultado


def _calcular_resumen_mensual_informe() -> Dict[str, Any]:
    """
    Calcula métricas del mes actual para el informe PDF.
    """
    loan_repo = get_loan_repository()
    payment_repo = get_payment_repository()
    financial_svc = get_financial_service()

    # Préstamos entregados este mes (conteo)
    entregados_mes_count = loan_repo.get_loans_this_month()

    # Préstamos entregados este mes (lista detallada)
    prestamos_mes_detallados = []
    for p in loan_repo.get_loans_this_month_detailed():
        prestamos_mes_detallados.append(
            {
                "id": p.id,
                "cliente": p.nombre_cliente,
                "monto": float(p.monto),
                "interes": float(p.interes) * 100,  # Convertir a porcentaje
                "frecuencia": (
                    p.frecuencia_pago.value
                    if hasattr(p.frecuencia_pago, "value")
                    else str(p.frecuencia_pago)
                ),
                "fecha": p.fecha.strftime("%d/%m/%Y") if p.fecha else "-",
            }
        )

    # Total recuperado este mes
    recuperado_mes = float(payment_repo.get_total_recovered_this_month())

    # Calcular interés pendiente global (suma de intereses de préstamos activos)
    prestamos_activos = loan_repo.get_active_loans()
    saldos_lote = financial_svc.calcular_saldo_lote([p.id for p in prestamos_activos])
    interes_pendiente_global = 0.0

    for p in prestamos_activos:
        try:
            saldo_info = saldos_lote.get(p.id)
            interes_pendiente_global += float(
                saldo_info.interes_corriente if saldo_info else 0
            )
        except Exception:
            continue

    return {
        "entregados_mes": entregados_mes_count,
        "recuperado_mes": recuperado_mes,
        "interes_pendiente_global": round(interes_pendiente_global, 2),
        "total_prestamos_activos": len(prestamos_activos),
        "prestamos_mes_detallados": prestamos_mes_detallados,
    }


def _preparar_contexto_dashboard(cantidad_meses: int = 12) -> Dict[str, Any]:
    """Helper para consolidar todos los datos del dashboard para web y PDF.

    OPTIMIZADO: Usa funciones cacheadas (5 min TTL) para reducir queries.
    Los datos de PDF se calculan solo al exportar (no en cada carga).
    """
    from app.domain.services.statistics import (
        get_cached_kpis,
        get_cached_ganancias_mensuales,
        get_cached_rotacion_cartera,
        get_cached_comparativa_clientes,
        get_cached_ganancias_extras,
        get_cached_total_condonaciones,
        get_cached_top_deudores,
        get_cached_alertas_vencidas,
    )

    loan_repo = get_loan_repository()

    # 1. KPIs y Estadísticas (CACHEADOS - 5 min TTL)
    kpis = get_cached_kpis()
    ganancias_extras = get_cached_ganancias_extras()
    total_condonaciones = get_cached_total_condonaciones()
    ganancias_mensuales = get_cached_ganancias_mensuales()
    rotacion = get_cached_rotacion_cartera()
    comparativa_clientes = get_cached_comparativa_clientes()
    top_deudores = get_cached_top_deudores(5)

    # 2. Proyección (cómputo ligero, no necesita cache)
    inversion = kpis["inversion_total"]
    capital_proyeccion = kpis["cartera_activa"]
    tasa_mensual = kpis.get("tasa_retorno", 0)

    labels_proy = []
    valores_proy = []
    capital = capital_proyeccion
    for i in range(1, cantidad_meses + 1):
        capital *= 1 + tasa_mensual
        labels_proy.append(f"Mes {i}")
        valores_proy.append(round(capital, 2))

    # 3. Procesar Ganancias (Montos y Acumulados)
    meses_ganancias = [m["mes"] for m in ganancias_mensuales]
    montos_ganancias = [float(m["ganancia"]) for m in ganancias_mensuales]

    current_mes = date.today().strftime("%Y-%m")
    ganancia_mes = 0.0
    for m in ganancias_mensuales:
        if m["mes"] == current_mes:
            ganancia_mes = float(m["ganancia"])
            break

    ganancias_asc = ganancias_mensuales[::-1]
    acumulado_calc = 0.0
    ganancias_mensuales_con_acumulado = []
    for m in ganancias_asc:
        monto_val = float(m["ganancia"])
        acumulado_calc += monto_val
        ganancias_mensuales_con_acumulado.append((m["mes"], monto_val, acumulado_calc))

    ganancias_tendencia = None
    if len(ganancias_mensuales) >= 2:
        ganancia_actual = float(ganancias_mensuales[0]["ganancia"])
        ganancia_anterior = float(ganancias_mensuales[1]["ganancia"])
        if ganancia_anterior:
            ganancias_tendencia = round(
                (ganancia_actual - ganancia_anterior) / ganancia_anterior * 100,
                1,
            )

    # 4. Métricas de Cartera (CACHEADO - alertas vencidas)
    cartera_activa = kpis["cartera_activa"]
    total_recuperado = kpis["total_recuperado"]
    vencidos = get_cached_alertas_vencidas()
    cartera_vencida = sum(float(v[4] or 0) for v in vencidos)
    base_mora = cartera_activa + cartera_vencida
    porcentaje_mora = (cartera_vencida / base_mora * 100) if base_mora > 0 else 0

    # 5. Distribución y Tops
    prestamos_all = loan_repo.get_all()
    dist_plazos = _calcular_distribucion_plazos_v2(prestamos_all)
    top_clientes = _procesar_top_clientes_v2(comparativa_clientes)

    clientes_nombres = [c["cliente"] for c in comparativa_clientes]
    clientes_montos = [float(c["abonado"]) for c in comparativa_clientes]

    return {
        "inversion": inversion,
        "total_ganancias": kpis["ganancias_totales"],
        "interes_pendiente": kpis["interes_pendiente"],
        "ganancia_mes": ganancia_mes,
        "ganancias_mensuales_con_acumulado": ganancias_mensuales_con_acumulado,
        "ganancias_extras": ganancias_extras,
        "total_condonaciones": total_condonaciones,
        "capital_proyeccion": cartera_activa,
        "ganancias_tendencia": ganancias_tendencia,
        "proyeccion_meses": labels_proy,
        "proyeccion_capital": valores_proy,
        "cantidad_meses": cantidad_meses,
        "tasa_mensual": tasa_mensual,
        "meses": meses_ganancias[::-1],
        "montos": montos_ganancias[::-1],
        "cartera_total": kpis["cartera_total"],
        "cartera_activa": cartera_activa,
        "total_recuperado": total_recuperado,
        "cartera_vencida": cartera_vencida,
        "cartera_pagada": kpis["capital_recuperado"],
        "porcentaje_mora": porcentaje_mora,
        "labels_pastel": [
            "Capital pendiente",
            "Capital recuperado",
            "Intereses cobrados",
        ],
        "datos_pastel": [
            cartera_activa,
            kpis["capital_recuperado"],
            kpis["ganancias_totales"],
        ],
        "distribucion_plazos": dist_plazos,
        "top_clientes_processed": top_clientes,
        "clientes_nombres": clientes_nombres,
        "clientes_montos": clientes_montos,
        "meses_rotacion": [m["mes"] for m in rotacion][::-1],
        "cantidad_rotacion": [m["cantidad"] for m in rotacion][::-1],
        "top_deudores": top_deudores,
    }


@bp.route("/alertas")
@login_required
def alertas():
    """Bandeja de alertas unificada."""
    stats_svc = get_statistics_service()

    proximos_raw, vencidos_raw = stats_svc.obtener_alertas_sistema_ambas()
    kpis = stats_svc.obtener_kpis_alertas()

    alertas_lista = []
    UMBRAL_SALDO_MINIMO = 100.0  # Filtrar saldos residuales (ej. 0.01)

    for v in vencidos_raw:
        if float(v[4] or 0) < UMBRAL_SALDO_MINIMO:
            continue
        alertas_lista.append(
            {
                "id": v[0],
                "cliente": v[1],
                "fecha": v[2],
                "dias": v[3],
                "saldo": v[4],
                "monto": v[5] if len(v) > 5 else 0,
                "vencido": True,
            }
        )
    for p in proximos_raw:
        if float(p[4] or 0) < UMBRAL_SALDO_MINIMO:
            continue
        alertas_lista.append(
            {
                "id": p[0],
                "cliente": p[1],
                "fecha": p[2],
                "dias": p[3],
                "saldo": p[4],
                "monto": p[5] if len(p) > 5 else 0,
                "vencido": False,
            }
        )

    total_alertas = len(alertas_lista)
    alertas_lista.sort(
        key=lambda alerta: (
            not alerta["vencido"],
            -alerta["dias"] if alerta["vencido"] else alerta["dias"],
        )
    )
    max_alertas = max(1, current_app.config.get("MAX_ALERTS_DISPLAY", 200))
    alertas_lista = alertas_lista[:max_alertas]

    return render_template(
        "dashboard/alertas.html",
        alertas_lista=alertas_lista,
        estadisticas=kpis,
        total_alertas=total_alertas,
    )


@bp.route("/panel_riesgo")
@login_required
def panel_riesgo():
    """Panel de Control de Riesgo con análisis detallado de mora y scoring."""
    risk_svc = get_risk_service()
    loan_repo = get_loan_repository()
    financial_svc = get_financial_service()

    nivel_filtro = request.args.get("nivel", "").upper()
    pagina = request.args.get("pagina", 1, type=int)
    por_pagina = 10

    # 1. Obtener todos los préstamos activos para análisis
    prestamos_activos = loan_repo.get_active_loans()

    # 2. Evaluar riesgo para todos (en lote para eficiencia si es posible, o individual)
    prestamo_ids = [p.id for p in prestamos_activos]

    # Cargar una sola vez saldos y fechas de último pago para la tabla, el
    # scoring y el gráfico. Antes se recalculaban por préstamo y luego se
    # repetían los días de atraso para la distribución de mora.
    saldos_lote = financial_svc.calcular_saldo_lote(prestamo_ids)
    ultimas_fechas = {}
    if prestamo_ids:
        placeholders = ", ".join("?" for _ in prestamo_ids)
        query_ultimos_pagos = f"""
            SELECT prestamo_id, MAX(fecha)
            FROM abonos
            WHERE prestamo_id IN ({placeholders})
              AND tipo IN (
                  'capital', 'interes', 'total', 'mixto', 'capital_interes'
              )
              AND fecha <= ?
            GROUP BY prestamo_id
        """
        ultimas_fechas = {
            row[0]: row[1]
            for row in execute_query(
                query_ultimos_pagos,
                tuple(prestamo_ids) + (date.today().isoformat(),),
            )
        }
    dias_atraso_lote = _calcular_dias_atraso_batch(
        prestamos_activos, ultimas_fechas, date.today()
    )

    prestamos_precargados = {
        p.id: {
            "id": p.id,
            "nombre_cliente": p.nombre_cliente,
            "fecha": p.fecha,
            "frecuencia_pago": (
                p.frecuencia_pago.value
                if hasattr(p.frecuencia_pago, "value")
                else p.frecuencia_pago
            ),
            "fecha_vencimiento": p.fecha_vencimiento,
            "estado": p.estado.value if hasattr(p.estado, "value") else p.estado,
        }
        for p in prestamos_activos
    }
    evaluaciones = risk_svc.evaluar_riesgo_lote(
        prestamo_ids,
        preloaded_loans=prestamos_precargados,
        preloaded_saldos=saldos_lote,
        preloaded_last_payments=ultimas_fechas,
    )

    # 3. Preparar lista de préstamos para la tabla con sus datos de riesgo
    prestamos_data = []
    conteo_alto = 0
    conteo_medio = 0
    conteo_bajo = 0

    for p in prestamos_activos:
        res_riesgo = evaluaciones.get(p.id)
        nivel = res_riesgo.nivel.value if res_riesgo else "BAJO"

        if nivel == "ALTO":
            conteo_alto += 1
        elif nivel == "MEDIO":
            conteo_medio += 1
        else:
            conteo_bajo += 1

        # Filtrar si es necesario
        if nivel_filtro and nivel != nivel_filtro:
            continue

        saldo_info = saldos_lote.get(p.id)
        if not saldo_info:
            continue

        # Un GET solo diagnostica; nunca cambia estados financieros.
        if saldo_info.total <= financial_svc.TOLERANCIA_SALDO:
            continue  # No mostrar en tabla de mora reciente

        dias_mora = dias_atraso_lote.get(p.id, 0)
        fecha_pago = ultimas_fechas.get(p.id)
        if isinstance(fecha_pago, str):
            fecha_pago = datetime.strptime(fecha_pago, "%Y-%m-%d").date()

        prestamos_data.append(
            {
                "id": p.id,
                "cliente": p.nombre_cliente,
                "nivel_riesgo": nivel,
                "puntaje": res_riesgo.puntaje if res_riesgo else 300,
                "dias_atraso": dias_mora,
                "saldo": float(saldo_info.total),
                "fecha_ultimo_pago": (
                    fecha_pago.strftime("%d/%m/%Y") if fecha_pago else None
                ),
            }
        )

    # Ordenar por nivel de riesgo (ALTO -> MEDIO -> BAJO) y luego por días de mora
    prioridad = {"ALTO": 0, "MEDIO": 1, "BAJO": 2}
    prestamos_data.sort(
        key=lambda x: (prioridad.get(x["nivel_riesgo"], 9), -x["dias_atraso"])
    )

    # 4. Estadísticas globales
    total_clientes = len(prestamos_activos)

    # Calcular promedios de score
    scores_alto = [p["puntaje"] for p in prestamos_data if p["nivel_riesgo"] == "ALTO"]
    scores_medio = [
        p["puntaje"] for p in prestamos_data if p["nivel_riesgo"] == "MEDIO"
    ]
    scores_bajo = [p["puntaje"] for p in prestamos_data if p["nivel_riesgo"] == "BAJO"]

    estadisticas = {
        "cantidad_alto_riesgo": conteo_alto,
        "porcentaje_alto_riesgo": (
            round(conteo_alto / total_clientes * 100, 1) if total_clientes > 0 else 0
        ),
        "avg_score_alto": (
            int(sum(scores_alto) / len(scores_alto)) if scores_alto else 0
        ),
        "cantidad_medio_riesgo": conteo_medio,
        "porcentaje_medio_riesgo": (
            round(conteo_medio / total_clientes * 100, 1) if total_clientes > 0 else 0
        ),
        "avg_score_medio": (
            int(sum(scores_medio) / len(scores_medio)) if scores_medio else 0
        ),
        "cantidad_bajo_riesgo": conteo_bajo,
        "porcentaje_bajo_riesgo": (
            round(conteo_bajo / total_clientes * 100, 1) if total_clientes > 0 else 0
        ),
        "avg_score_bajo": (
            int(sum(scores_bajo) / len(scores_bajo)) if scores_bajo else 0
        ),
    }

    # 5. Paginación
    total_total_prestamos = len(prestamos_data)
    total_paginas = (total_total_prestamos + por_pagina - 1) // por_pagina
    pagina = max(1, min(pagina, total_paginas)) if total_paginas > 0 else 1
    start = (pagina - 1) * por_pagina
    end = start + por_pagina
    prestamos_paginados = prestamos_data[start:end]

    # 6. Datos para gráficos (DATOS REALES E HISTÓRICOS)
    # Obtener tendencia usando la nueva lógica de reconstrucción automática
    tendencia_mora = risk_svc.obtener_datos_tendencia()

    # Distribución de Mora Actual (Dona)
    count_30 = 0
    count_60 = 0
    count_90 = 0
    count_90_plus = 0

    for p in prestamos_activos:
        dias = dias_atraso_lote.get(p.id, 0)
        if dias <= 0:
            continue
        elif dias <= 30:
            count_30 += 1
        elif dias <= 60:
            count_60 += 1
        elif dias <= 90:
            count_90 += 1
        else:
            count_90_plus += 1

    distribucion_antiguedad = {
        "labels": ["1-30 Días", "31-60 Días", "61-90 Días", "+90 Días"],
        "data": [count_30, count_60, count_90, count_90_plus],
        "colors": ["#22c55e", "#eab308", "#f97316", "#ef4444"],
        "cantidades": [count_30, count_60, count_90, count_90_plus],
    }

    return render_template(
        "risk/panel_riesgo.html",
        estadisticas=estadisticas,
        prestamos=prestamos_paginados,
        nivel_filtro=nivel_filtro,
        pagina=pagina,
        por_pagina=por_pagina,
        total_paginas=total_paginas,
        total_total_prestamos=total_total_prestamos,
        tendencia_mora=tendencia_mora,
        distribucion_antiguedad=distribucion_antiguedad,
    )


@bp.route("/calendario")
@login_required
def calendario():
    """Vista de calendario de pagos proyectados."""
    filtro_cliente = request.args.get("cliente", "")
    filtro_estado = request.args.get("estado", "")
    vista_actual = request.args.get("vista", "lista")
    buscar = request.args.get("buscar", "").strip().lower()
    page = request.args.get("page", 1, type=int)
    per_page = 10

    datos_calendario = _generar_datos_calendario_avanzado_v2(
        filtro_cliente, filtro_estado
    )

    # Filtrar por búsqueda de texto
    eventos = datos_calendario["eventos_detallados"]
    if buscar:
        eventos = [
            e
            for e in eventos
            if buscar in e["cliente"].lower() or buscar in str(e["prestamo_id"])
        ]

    # Calcular paginación
    total_eventos = len(eventos)
    total_pages = max(1, (total_eventos + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    eventos_paginados = eventos[start_idx:end_idx]

    # Datos de paginación
    pagination = {
        "current_page": page,
        "total_pages": total_pages,
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "total_items": total_eventos,
        "start_item": start_idx + 1 if total_eventos > 0 else 0,
        "end_item": min(end_idx, total_eventos),
    }

    # Manejar exportaciones
    export_type = request.args.get("export", "")
    if export_type == "txt":
        return _exportar_calendario_txt(datos_calendario)
    elif export_type == "csv":
        return _exportar_calendario_csv(datos_calendario)
    elif export_type == "pdf":
        return _exportar_calendario_pdf(datos_calendario)

    # Si es una petición AJAX (paginación en tiempo real), retornar solo el parcial
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return render_template(
            "dashboard/partials/_calendario_lista.html",
            **datos_calendario,
            eventos_paginados=eventos_paginados,
            pagination=pagination,
            filtro_cliente=filtro_cliente,
            filtro_estado=filtro_estado,
            vista_actual=vista_actual,
            buscar=buscar,
        )

    return render_template(
        "dashboard/calendario.html",
        **datos_calendario,
        eventos_paginados=eventos_paginados,
        pagination=pagination,
        filtro_cliente=filtro_cliente,
        filtro_estado=filtro_estado,
        vista_actual=vista_actual,
        buscar=buscar,
    )


def _exportar_calendario_txt(datos: Dict) -> Response:
    """Genera exportación en formato TXT legible."""
    output = io.StringIO()
    hoy = datetime.now().strftime("%d/%m/%Y %H:%M")

    output.write("PROYECCIÓN MENSUAL DE COBRANZA\n")
    output.write("==============================\n")
    output.write(f"Generado: {hoy}\n\n")

    resumen = datos.get("resumen", {})
    output.write("RESUMEN GENERAL (PRÓXIMOS 30 DÍAS):\n")
    output.write(f"- Cobranza Total: ${resumen.get('total_esperado_30d', 0):,.0f}\n")
    output.write(
        f"- Pagos Vencidos: {resumen.get('pagos_vencidos', 0)} (${resumen.get('monto_vencido', 0):,.0f})\n"  # noqa: E501
    )
    output.write(f"- Pagos Próximos: {resumen.get('pagos_proximos_7d', 0)}\n\n")

    output.write("DETALLE DE PAGOS:\n")
    output.write(f"{'FECHA':<12} | {'CLIENTE':<20} | {'CUOTA':<12} | {'ESTADO':<10}\n")
    output.write("-" * 60 + "\n")

    for e in datos.get("eventos_detallados", []):
        output.write(
            f"{e['fecha_formateada']:<12} | {e['cliente'][:20]:<20} | ${e['cuota']:>10,.0f} | {e['estado'].upper():<10}\n"  # noqa: E501
        )

    response = Response(output.getvalue(), mimetype="text/plain")
    response.headers["Content-Disposition"] = (
        f"attachment; filename=proyeccion_cobranza_{date.today().strftime('%Y%m%d')}.txt"  # noqa: E501
    )
    return response


def _exportar_calendario_csv(datos: Dict) -> Response:
    """Genera exportación en formato CSV."""
    output = io.StringIO()
    writer = csv.writer(output)

    # Encabezados
    writer.writerow(
        [
            "Fecha",
            "Cliente",
            "Prestamo ID",
            "Frecuencia",
            "Estado",
            "Cuota Esperada",
            "Saldo Pendiente",
        ]
    )

    for e in datos.get("eventos_detallados", []):
        writer.writerow(
            [
                e["fecha"],
                e["cliente"],
                e["prestamo_id"],
                e["frecuencia"],
                e["estado"],
                round(e["cuota"], 2),
                round(e["saldo"], 2),
            ]
        )

    response = Response(output.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = (
        f"attachment; filename=proyeccion_cobranza_{date.today().strftime('%Y%m%d')}.csv"  # noqa: E501
    )
    return response


def _exportar_calendario_pdf(datos: Dict) -> Response | WerkzeugResponse:
    """Genera exportación en formato PDF premium."""
    try:
        from flask_weasyprint import HTML, render_pdf
    except (ImportError, OSError):
        flash(
            "El módulo de reportes PDF no está disponible en este sistema (Falta GTK+/WeasyPrint).",  # noqa: E501
            "warning",
        )
        return redirect(url_for("dashboard.calendario"))

    datos["fecha_generacion"] = datetime.now().strftime("%d/%m/%Y %H:%M")

    # Agrupar eventos por semana para el PDF (más limpio para el template)
    eventos_por_semana = []
    hoy = date.today()
    for i in range(4):
        inicio = hoy + timedelta(weeks=i)
        fin = inicio + timedelta(days=6)
        ev_sem = [
            e
            for e in datos["eventos_detallados"]
            if inicio <= datetime.strptime(e["fecha"], "%Y-%m-%d").date() <= fin
        ]
        if ev_sem:
            eventos_por_semana.append(
                {
                    "numero": i + 1,
                    "rango": f"{inicio.strftime('%d/%m')} - {fin.strftime('%d/%m')}",
                    "eventos": ev_sem,
                }
            )

    datos["semanas_pdf"] = eventos_por_semana
    html_content = render_template("dashboard/calendario_pdf.html", **datos)
    filename = f"proyeccion_cobranza_{date.today().strftime('%Y%m%d')}.pdf"
    return render_pdf(HTML(string=html_content), download_filename=filename)


def _generar_datos_calendario_avanzado_v2(
    filtro_cliente: str = "", filtro_estado: str = ""
) -> Dict[str, Any]:
    """Genera datos completos para el calendario avanzado usando repositorios."""
    loan_repo = get_loan_repository()
    financial_svc = get_financial_service()

    prestamos = [
        p
        for p in loan_repo.get_all()
        if not (
            p.estado.value == "pagado"
            if hasattr(p.estado, "value")
            else p.estado == "pagado"
        )
    ]
    eventos_detallados = []
    eventos_calendario = []
    hoy = date.today()
    clientes_activos = set()

    prestamo_ids = [p.id for p in prestamos]
    saldos_lote = financial_svc.calcular_saldo_lote(prestamo_ids)
    ultimas_fechas = {}
    for ids_chunk in chunked(prestamo_ids):
        placeholders = ", ".join("?" for _ in ids_chunk)
        query_ultimos_pagos = f"""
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
                row[0]: row[1]
                for row in execute_query(
                    query_ultimos_pagos,
                    tuple(ids_chunk) + (hoy.isoformat(),),
                )
            }
        )

    for p in prestamos:
        clientes_activos.add(p.nombre_cliente)
        if filtro_cliente and p.nombre_cliente.lower() != filtro_cliente.lower():
            continue

        # La última fecha y el saldo ya fueron cargados en lote.
        ultima_fecha = (
            ultimas_fechas.get(p.id) or p.fecha_vencimiento or p.fecha
        )

        # Asegurar que sea date
        if isinstance(ultima_fecha, str):
            ultima_fecha = datetime.strptime(ultima_fecha, "%Y-%m-%d").date()

        # Frecuencia como string para la utilidad
        frecuencia_str = (
            p.frecuencia_pago.value
            if hasattr(p.frecuencia_pago, "value")
            else str(p.frecuencia_pago)
        )
        frecuencia_enum = (
            FrecuenciaPago(frecuencia_str)
            if frecuencia_str in {frecuencia.value for frecuencia in FrecuenciaPago}
            else FrecuenciaPago.MENSUAL
        )
        proxima = calcular_proxima_fecha_pago(ultima_fecha, frecuencia_str)

        dias_diferencia = (proxima - hoy).days
        saldo_info = saldos_lote.get(p.id)
        if not saldo_info:
            continue
        saldo = float(saldo_info.total)

        pago_periodo = financial_svc.calcular_pago_lineal(
            monto=p.monto,
            tasa_interes=p.interes,
            saldo_capital=saldo_info.capital_pendiente,
            num_cuotas=p.cuotas,
            frecuencia=frecuencia_enum,
        )
        cuota_calculada = float(pago_periodo["total"])

        estado = (
            "vencido"
            if dias_diferencia < 0
            else ("proximo" if dias_diferencia <= 7 else "futuro")
        )
        if filtro_estado and estado != filtro_estado:
            continue

        evento = {
            "fecha": proxima.strftime("%Y-%m-%d"),
            "fecha_formateada": proxima.strftime("%d/%m/%Y"),
            "cliente": p.nombre_cliente,
            "prestamo_id": p.id,
            "cuota": cuota_calculada,
            "saldo": saldo,  # Mantener saldo para referencia
            "dias_mora": abs(dias_diferencia) if dias_diferencia < 0 else 0,
            "frecuencia": frecuencia_str,
            "estado": estado,
            "dias_diferencia": dias_diferencia,
            "telefono": "",
        }

        eventos_detallados.append(evento)
        eventos_calendario.append(
            {
                "fecha": proxima.strftime("%Y-%m-%d"),
                "cliente": p.nombre_cliente,
                "prestamo_id": p.id,
                "cuota": cuota_calculada,
                "saldo": saldo,
                "estado": estado,
            }
        )

    eventos_detallados.sort(key=lambda x: (x["fecha"], x["estado"]))
    resumen = _calcular_resumen_calendario_v2(eventos_detallados, hoy)
    resumen_semanal = _generar_resumen_semanal_v2(eventos_detallados, hoy)

    return {
        "eventos": len(eventos_detallados) > 0,
        "eventos_detallados": eventos_detallados,
        "eventos_calendario": eventos_calendario,
        "clientes_activos": sorted(list(clientes_activos)),
        "resumen": resumen,
        "resumen_semanal": resumen_semanal,
    }


def _calcular_resumen_calendario_v2(eventos: List[Dict], hoy: date) -> Dict[str, Any]:
    """Calcula métricas de resumen para el calendario."""
    fecha_limite_30d = hoy + timedelta(days=30)
    res = {
        "pagos_vencidos": 0,
        "monto_vencido": 0.0,
        "pagos_proximos_7d": 0,
        "monto_proximo_7d": 0.0,
        "pagos_esperados_30d": 0,
        "total_esperado_30d": 0.0,
        "pagos_al_dia": 0,
    }
    for e in eventos:
        fecha_e = datetime.strptime(e["fecha"], "%Y-%m-%d").date()
        if e["estado"] == "vencido":
            res["pagos_vencidos"] += 1
            res["monto_vencido"] += e["cuota"]
        elif e["estado"] == "proximo":
            res["pagos_proximos_7d"] += 1
            res["monto_proximo_7d"] += e["cuota"]
        else:
            res["pagos_al_dia"] += 1
        if fecha_e <= fecha_limite_30d:
            res["pagos_esperados_30d"] += 1
            res["total_esperado_30d"] += e["cuota"]
    return res


def _generar_resumen_semanal_v2(eventos: List[Dict], hoy: date) -> List[Dict[str, Any]]:
    """
    Genera Proyección Mensual de Cobranza agrupada por semanas.

    CORREGIDO: Ahora usa 'cuota' (lo que se cobra) no 'saldo' (deuda total).
    """
    semanas = []
    for i in range(4):
        inicio = hoy + timedelta(weeks=i)
        fin = inicio + timedelta(days=6)
        ev_sem = [
            e
            for e in eventos
            if inicio <= datetime.strptime(e["fecha"], "%Y-%m-%d").date() <= fin
        ]

        if ev_sem:
            # Diferenciar por estado
            vencidos = [e for e in ev_sem if e["estado"] == "vencido"]
            proximos = [e for e in ev_sem if e["estado"] == "proximo"]
            futuros = [e for e in ev_sem if e["estado"] == "futuro"]

            # Usar 'cuota' en lugar de 'saldo'
            cuota_total = sum(e.get("cuota", e.get("saldo", 0)) for e in ev_sem)
            cuota_vencida = sum(e.get("cuota", e.get("saldo", 0)) for e in vencidos)
            cuota_proxima = sum(e.get("cuota", e.get("saldo", 0)) for e in proximos)

            # Eventos importantes (cuotas grandes o vencidos)
            eventos_importantes = []
            for e in vencidos[:2]:  # Máximo 2 vencidos destacados
                eventos_importantes.append(
                    {
                        "tipo": "vencido",
                        "descripcion": f"⚠️ {e['cliente']} - Vencido (${e.get('cuota', 0):,.0f})",  # noqa: E501
                    }
                )
            # Pago más grande de la semana
            if ev_sem:
                mayor = max(ev_sem, key=lambda x: x.get("cuota", 0))
                if mayor.get("cuota", 0) >= 300000:  # Umbral de "pago grande"
                    eventos_importantes.append(
                        {
                            "tipo": "grande",
                            "descripcion": f"💰 {mayor['cliente']} - Cuota alta (${mayor.get('cuota', 0):,.0f})",  # noqa: E501
                        }
                    )

            semanas.append(
                {
                    "numero": i + 1,
                    "fecha_inicio": inicio.strftime("%d/%m"),
                    "fecha_fin": fin.strftime("%d/%m"),
                    "total_pagos": len(ev_sem),
                    "pagos_vencidos": len(vencidos),
                    "pagos_proximos": len(proximos),
                    "pagos_futuros": len(futuros),
                    "cuota_total": cuota_total,  # NUEVO: Cuota real, no saldo
                    "cuota_vencida": cuota_vencida,  # NUEVO
                    "cuota_proxima": cuota_proxima,  # NUEVO
                    "monto_total": cuota_total,  # Retrocompatibilidad
                    "clientes_unicos": len(set(e["cliente"] for e in ev_sem)),
                    "eventos_importantes": eventos_importantes[:3],  # Máximo 3
                }
            )
    return semanas


@bp.route("/buscar")
@login_required
def buscar():
    """Búsqueda global simplificada usando repositorios."""
    query = request.args.get("q", "").strip()
    client_repo = get_client_repository()
    loan_repo = get_loan_repository()

    resultados_clientes = []
    resultados_prestamos = []

    if query:
        # Búsqueda manual por ahora a través de repositorios
        all_clients = client_repo.get_all()
        resultados_clientes = [
            {"nombre": c.nombre, "puntaje": c.puntaje_crediticio}
            for c in all_clients
            if query.lower() in c.nombre.lower()
        ]

        all_loans = loan_repo.get_all()
        resultados_prestamos = [
            {
                "id": p.id,
                "cliente": p.nombre_cliente,
                "monto": p.monto,
                "estado": p.estado,
            }
            for p in all_loans
            if query.lower() in p.nombre_cliente.lower()
        ]

    return render_template(
        "dashboard/buscar.html",
        query=query,
        clientes=resultados_clientes,
        prestamos=resultados_prestamos,
    )


@bp.route("/exportar_informe")
@login_required
def exportar_informe_negocio():
    """Genera y descarga informe ejecutivo en PDF usando WeasyPrint."""
    try:
        from flask_weasyprint import HTML, render_pdf
    except (ImportError, OSError):
        flash(
            "El módulo de reportes PDF no está disponible en este sistema (Falta GTK+/WeasyPrint).",  # noqa: E501
            "warning",
        )
        return redirect(url_for("dashboard.dashboard_unificado"))

    try:
        # 1. Obtener los mismos datos que el dashboard (cacheados)
        context = _preparar_contexto_dashboard(cantidad_meses=12)

        # 2. Añadir datos pesados SOLO para el PDF (no se cargan en el dashboard)
        try:
            cashflow_svc = get_cashflow_service()
            cashflow_summary = cashflow_svc.get_summary()
        except Exception:
            cashflow_summary = {
                "intereses_30d": 0,
                "saldo_final_proyectado": 0,
            }

        prestamos_activos_detallados = _obtener_prestamos_activos_para_informe()
        resumen_mensual = _calcular_resumen_mensual_informe()

        context.update(
            {
                "cashflow_intereses_30d": cashflow_summary.get("intereses_30d", 0),
                "cashflow_efectivo_esperado": cashflow_summary.get(
                    "saldo_final_proyectado", 0
                ),
                "prestamos_activos_detallados": prestamos_activos_detallados,
                "total_prestamos_activos": resumen_mensual["total_prestamos_activos"],
                "entregados_mes": resumen_mensual["entregados_mes"],
                "recuperado_mes": resumen_mensual["recuperado_mes"],
                "interes_pendiente_global": resumen_mensual["interes_pendiente_global"],
                "prestamos_mes_detallados": resumen_mensual["prestamos_mes_detallados"],
            }
        )

        # 3. Añadir metadatos para el PDF
        context["fecha_generacion"] = datetime.now().strftime("%d/%m/%Y %H:%M")

        # 4. Renderizar usando el template dedicado
        html_content = render_template("dashboard/informe_negocio_pdf.html", **context)

        # 5. Generar nombre de archivo
        filename = f"informe_ejecutivo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

        # 6. Retornar render_pdf
        return render_pdf(HTML(string=html_content), download_filename=filename)

    except Exception as e:
        import traceback

        current_app.logger.error(
            f"Error al generar el informe PDF: {str(e)}\n{traceback.format_exc()}"
        )
        flash(f"Error al generar el informe PDF: {str(e)}", "danger")
        return redirect(url_for("dashboard.dashboard_unificado"))


def _calcular_distribucion_plazos_v2(prestamos):
    """
    Calcula la distribución de préstamos por plazo temporal (meses).
    Sincronizado con el comportamiento del despliegue.
    """
    counts = {"Corto": 0, "Mediano": 0, "Largo": 0}
    total = len(prestamos)
    for p in prestamos:
        cuotas = p.cuotas or 1
        frecuencia = (
            p.frecuencia_pago.value
            if hasattr(p.frecuencia_pago, "value")
            else p.frecuencia_pago or "mensual"
        ).lower()

        # Calcular meses aproximados
        if "quincenal" in frecuencia:
            meses = cuotas / 2
        else:
            meses = cuotas

        if meses < 3:
            counts["Corto"] += 1
        elif meses <= 6:
            counts["Mediano"] += 1
        else:
            counts["Largo"] += 1

    colors = {"Corto": "#7f13ec", "Mediano": "#10b981", "Largo": "#f97316"}
    labels = {
        "Corto": "Corto Plazo (< 3 meses)",
        "Mediano": "Mediano Plazo (3-6 meses)",
        "Largo": "Largo Plazo (> 6 meses)",
    }

    dist_list = []
    for key in ["Corto", "Mediano", "Largo"]:
        count = counts[key]
        pct = round((count / total * 100), 1) if total > 0 else 0
        dist_list.append(
            {
                "label": labels[key],
                "pct": pct,
                "color": colors.get(key, "#ccc"),
            }
        )
    return dist_list


def _procesar_top_clientes_v2(comparativa):
    """
    Procesa resumen de los mejores clientes con clasificación por puntaje.
    Escala: 300-499: Malo, 500-649: Regular, 650-749: Bueno, 750-850: Excelente.
    """
    if not comparativa:
        return []
    # Ordenar por puntaje (Calidad) primero, luego por abono (Volumen)
    top = sorted(
        comparativa,
        key=lambda x: (x.get("puntaje", 300) or 300, x["abonado"]),
        reverse=True,
    )[:5]
    max_abonado = max((cliente["abonado"] for cliente in top), default=0)
    max_abonado = max_abonado if max_abonado > 0 else 1

    processed = []
    for c in top:
        pct = round(c["abonado"] / max_abonado * 100, 1)
        puntaje = c.get("puntaje", 300) or 300

        # Mapeo de puntaje a humano
        if puntaje >= 750:
            tag, color_class = "Excelente", "success"
        elif puntaje >= 650:
            tag, color_class = "Bueno", "success"
        elif puntaje >= 500:
            tag, color_class = "Regular", "warning"
        else:
            tag, color_class = "Malo", "danger"

        processed.append(
            {
                "nombre": c["cliente"],
                "total_abonado": c["abonado"],
                "pct": pct,
                "tag": tag,
                "tag_color": color_class,
            }
        )
    return processed


def _recopilar_metricas_negocio_v2() -> dict:
    """Recopila métricas para el informe usando servicios."""
    stats_svc = get_statistics_service()
    kpis = stats_svc.obtener_kpis_dashboard()

    return {
        "capital_activo": kpis["cartera_activa"],
        "prestamos_activos": kpis.get(
            "prestamos_activos_conteo", 0
        ),  # Suponiendo que lo tiene
        "tasa_recuperacion": (
            (kpis["total_recuperado"] / kpis["inversion_total"] * 100)
            if kpis["inversion_total"] > 0
            else 0
        ),
        "ingresos_totales": kpis["ganancias_totales"],
        "fecha_informe": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
