# -*- coding: utf-8 -*-
"""
Clients Blueprint - Gestión de Clientes
========================================
Rutas para gestión de clientes, puntajes crediticios y análisis.

Actualizado para usar la nueva arquitectura modular.
El ClientRepository proporciona acceso a datos de clientes.
"""

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    current_app,
    jsonify,
)

try:
    from flask_weasyprint import HTML, render_pdf

    WEASYPRINT_AVAILABLE = True
except (ImportError, OSError):
    # OSError puede ocurrir si faltan librerías del sistema como libpango
    WEASYPRINT_AVAILABLE = False
    HTML = None
    render_pdf = None

from app.infrastructure.security.auth import login_required
from app.infrastructure.security.middleware import rate_limit_api
from datetime import datetime
from typing import Dict, List, Any, Optional

# =============================================================================
# MÓDULOS (Arquitectura Refactorizada)
# =============================================================================
from app.infrastructure.database.repositories import (
    get_client_repository,
    get_loan_repository,
    get_payment_repository,
    get_log_repository,
)
from app.domain.services import get_risk_service, get_financial_service

# Crear blueprint
bp = Blueprint("clients", __name__)


# =============================================================================
# FUNCIONES HELPER INTERNAS
# =============================================================================


def _obtener_filtros_clientes() -> Dict[str, Any]:
    """Obtiene filtros de la lista de clientes desde request."""
    return {
        "buscar": request.args.get("buscar", "").strip(),
        "categoria": request.args.get("categoria", ""),
        "orden": request.args.get("orden", "nombre"),
    }


def _obtener_clientes_filtrados(filtros: Dict[str, Any]) -> List[Dict]:
    """Obtiene lista de clientes aplicando filtros usando el repositorio."""
    client_repo = get_client_repository()
    risk_svc = get_risk_service()

    clientes_entities = client_repo.get_all()

    clientes_filtrados = []
    for c in clientes_entities:
        # Filtrar por nombre
        if filtros["buscar"] and filtros["buscar"].lower() not in c.nombre.lower():
            continue

        # Filtrar por categoría (Búsqueda insensible a mayúsculas para mayor robustez)
        if (
            filtros["categoria"]
            and (c.categoria_riesgo or "").lower() != filtros["categoria"].lower()
        ):
            continue

        recoms = risk_svc.obtener_recomendaciones(c.nombre)
        clientes_filtrados.append(
            {
                "id": c.id,
                "nombre": c.nombre,
                "puntaje": c.puntaje_crediticio,
                "categoria": c.categoria_riesgo or "MEDIO",
                "activos": c.prestamos_activos or 0,
                "total_prestamos": c.total_prestamos_historicos or 0,
                "finalizados": c.prestamos_finalizados or 0,
                "total_abonado": c.total_abonado_historico or 0,
                "promedio_dias": c.promedio_dias_pago or 0,
                "ultimo_prestamo": (
                    c.ultimo_prestamo.isoformat() if c.ultimo_prestamo else None
                ),
                "recomendaciones": recoms[:2],
            }
        )

    # Ordenar
    if filtros["orden"] == "puntaje":
        clientes_filtrados.sort(key=lambda x: x["puntaje"], reverse=True)
    elif filtros["orden"] == "prestamos":
        clientes_filtrados.sort(key=lambda x: x["activos"], reverse=True)
    else:
        clientes_filtrados.sort(key=lambda x: x["nombre"])

    return clientes_filtrados


def _obtener_estadisticas_clientes() -> Dict[str, Any]:
    """Obtiene estadísticas generales de clientes usando el repositorio."""
    client_repo = get_client_repository()
    clientes = client_repo.get_all()

    total = len(clientes)
    if total == 0:
        return {
            "total_clientes": 0,
            "puntaje_promedio": 0,
            "bajo_riesgo": 0,
            "medio_riesgo": 0,
            "alto_riesgo": 0,
        }

    promedio = sum(c.puntaje_crediticio for c in clientes) / total
    bajo = len([c for c in clientes if c.categoria_riesgo == "BAJO"])
    # Agrupamos los nuevos niveles intermedios en la categoría 'Medio' para el resumen
    # visual
    medio = len(
        [
            c
            for c in clientes
            if c.categoria_riesgo in ("MEDIO", "MEDIO-BAJO", "MEDIO-ALTO")
        ]
    )
    alto = len([c for c in clientes if c.categoria_riesgo == "ALTO"])

    return {
        "total_clientes": total,
        "puntaje_promedio": round(promedio, 1),
        "bajo_riesgo": bajo,
        "medio_riesgo": medio,
        "alto_riesgo": alto,
    }


def _obtener_datos_cliente_completos(nombre: str) -> Optional[Dict]:
    """Obtiene todos los datos de un cliente usando el repositorio."""
    client_repo = get_client_repository()
    c = client_repo.get_by_name(nombre)

    if not c:
        return None

    return {
        "id": c.id,
        "nombre": c.nombre,
        "puntaje_crediticio": c.puntaje_crediticio,
        "categoria_riesgo": c.categoria_riesgo or "MEDIO",
        "prestamos_activos": c.prestamos_activos or 0,
        "total_prestamos": c.total_prestamos_historicos or 0,
        "monto_pagado": float(c.total_abonado_historico or 0),
        "fecha_registro": (c.fecha_registro.isoformat() if c.fecha_registro else None),
        "ultimo_prestamo": (
            c.ultimo_prestamo.isoformat() if c.ultimo_prestamo else None
        ),
    }


def _obtener_historial_puntajes(cliente_id: int):
    """Obtiene historial de puntajes de un cliente usando el repositorio."""
    from app.infrastructure.database.connection import execute_query

    query = """
        SELECT puntaje_anterior, puntaje_nuevo, motivo, fecha_cambio
        FROM historial_puntajes
        WHERE cliente_id = ?
        ORDER BY fecha_cambio ASC
        LIMIT 20
    """
    return execute_query(query, (cliente_id,))


def _preparar_graficos_cliente(cliente_id: int, nombre: str) -> Dict[str, Any]:
    """Prepara datos para gráficos del cliente."""
    loan_repo = get_loan_repository()
    financial_svc = get_financial_service()

    prestamos_entities = loan_repo.get_by_client(nombre)
    saldos_lote = financial_svc.calcular_saldo_lote(
        [prestamo.id for prestamo in prestamos_entities]
    )

    prestamos_detalle = []
    for p in prestamos_entities:
        saldo_info = saldos_lote.get(p.id)
        if saldo_info is None:
            continue
        estado = {
            "pagado": "Pagado",
            "refinanciado": "Refinanciado",
            "consolidado": "Consolidado",
            "anulado": "Anulado",
        }.get(p.estado.value, "Activo")

        prestamos_detalle.append(
            {
                "id": p.id,
                "monto": float(p.monto),
                "interes": float(p.interes),
                "fecha": p.fecha,
                "saldo": float(saldo_info.total),
                "estado": estado,
            }
        )

    # Datos de historial de puntajes
    historial = _obtener_historial_puntajes(cliente_id)
    fechas_puntaje = [str(h[3])[:10] if h[3] else "" for h in historial]
    valores_puntaje = [h[1] for h in historial]

    activos = len([p for p in prestamos_detalle if p["estado"] == "Activo"])
    pagados = len([p for p in prestamos_detalle if p["estado"] == "Pagado"])

    return {
        "prestamos_detalle": prestamos_detalle,
        "datos_graficos": {
            "total_prestamos": len(prestamos_entities),
            "montos": [float(p.monto) for p in prestamos_entities[-12:]],
            "fechas_puntaje": fechas_puntaje,
            "valores_puntaje": valores_puntaje,
            "labels_distribucion": ["Activos", "Finalizados"],
            "datos_distribucion": [activos, pagados],
        },
    }


def _calcular_metricas_rendimiento_cliente(
    estadisticas: Dict,
) -> Dict[str, Any]:
    """Calcula métricas de rendimiento del cliente."""
    total = estadisticas.get("total_prestamos", 0)
    finalizados = estadisticas.get("prestamos_finalizados", 0)
    tasa = round((finalizados / total * 100), 1) if total > 0 else 0

    return {
        "tasa_cumplimiento": tasa,
        "dias_promedio_pago": estadisticas.get("promedio_dias_pago", 0),
        "tendencia": "estable",
    }


def actualizar_puntajes_todos_clientes() -> int:
    """
    Sincroniza y actualiza puntajes de todos los clientes.
    Descubre clientes nuevos desde préstamos y limpia huérfanos.
    """
    from app.infrastructure.database.connection import (
        execute_query,
        execute_write,
    )

    risk_svc = get_risk_service()
    client_repo = get_client_repository()

    # 1. Descubrir nombres únicos desde la tabla de préstamos
    query_nombres = "SELECT DISTINCT nombre_cliente FROM prestamos"
    nombres_prestamos = [row[0] for row in execute_query(query_nombres)]

    # 2. Asegurar que existan en la tabla clientes
    for nombre in nombres_prestamos:
        client_repo.get_or_create(nombre)

    # 3. Limpiar clientes que ya no existen en préstamos (huérfanos/borrados)
    # Identificar IDs primero para manejar las claves foráneas (como historial_puntajes)
    query_ids = "SELECT id FROM clientes WHERE nombre NOT IN (SELECT DISTINCT nombre_cliente FROM prestamos)"  # noqa: E501
    ids_a_borrar = [row[0] for row in execute_query(query_ids)]

    if ids_a_borrar:
        # Borrar primero las referencias para evitar IntegrityError (FK)
        placeholders = ",".join(["?"] * len(ids_a_borrar))
        execute_write(
            f"DELETE FROM historial_puntajes WHERE cliente_id IN ({placeholders})",
            tuple(ids_a_borrar),
        )
        execute_write(
            f"DELETE FROM clientes WHERE id IN ({placeholders})",
            tuple(ids_a_borrar),
        )

    # 4. Actualizar puntajes de todos los que quedaron
    clientes = client_repo.get_all()
    count = 0
    for c in clientes:
        if risk_svc.actualizar_puntaje(c.nombre):
            count += 1
    return count


def _procesar_prestamos_cliente(
    prestamos_entities: List[Any],
) -> List[Dict[str, Any]]:
    """Procesa los préstamos de un cliente con información detallada."""
    financial_svc = get_financial_service()
    payment_repo = get_payment_repository()

    prestamos_detalle = []

    # BATCH OPTIMIZATION: Obtener saldos y abonos en lote para evitar N+1
    prestamo_ids = [p.id for p in prestamos_entities]
    saldos_lote = (
        financial_svc.calcular_saldo_lote(prestamo_ids) if prestamo_ids else {}
    )
    abonos_lote = payment_repo.get_by_loans_batch(prestamo_ids) if prestamo_ids else {}

    for p in prestamos_entities:
        saldo_info = saldos_lote.get(p.id)
        abonos_entities = abonos_lote.get(p.id, [])
        if saldo_info is None:
            continue

        # Generar cronograma si tiene cuotas
        cuotas_proyectadas = []
        if p.cuotas and p.cuotas > 0:
            tabla = financial_svc.generar_tabla_amortizacion(
                p.monto,
                p.interes,
                p.cuotas,
                p.fecha,
                frecuencia=p.frecuencia_pago,
                fecha_primer_pago=p.fecha_vencimiento,
            )

            # Si el préstamo está completamente pagado (saldo = 0 o estado = 'pagado'),
            # todas las cuotas se marcan como pagadas para evitar inconsistencias
            # visuales
            prestamo_completamente_pagado = (
                p.estado.value == "pagado"
                or float(saldo_info.total) <= 0.01  # Tolerancia para redondeos
            )

            if prestamo_completamente_pagado:
                # Todas las cuotas son "Pagada"
                for fila in tabla:
                    cuotas_proyectadas.append(
                        {
                            "nro": fila["numero"],
                            "fecha": fila["fecha"],
                            "capital": float(fila["capital"]),
                            "interes": float(fila["interes"]),
                            "total": float(fila["cuota"]),
                            "estado": "Pagada",
                        }
                    )
            else:
                # Calcular estado cuota por cuota usando total pagado
                total_pagado_acumulado = float(sum(a.monto for a in abonos_entities))
                temp_total_pagado = total_pagado_acumulado

                for fila in tabla:
                    cuota_total = fila["cuota"]  # Total esperado (capital + interés)
                    # Tolerancia del 1% para diferencias menores de redondeo
                    tolerance = cuota_total * 0.01

                    if temp_total_pagado >= cuota_total - tolerance:
                        estado_cuota = "Pagada"
                        temp_total_pagado -= cuota_total
                    elif temp_total_pagado > tolerance:
                        estado_cuota = "Parcial"
                        temp_total_pagado = 0
                    else:
                        estado_cuota = "Pendiente"
                        temp_total_pagado = 0

                    cuotas_proyectadas.append(
                        {
                            "nro": fila["numero"],
                            "fecha": fila["fecha"],
                            "capital": float(fila["capital"]),
                            "interes": float(fila["interes"]),
                            "total": float(fila["cuota"]),
                            "estado": estado_cuota,
                        }
                    )

        # Calcular desglose de abonos: capital vs interés
        total_abonado = 0.0
        capital_abonado = 0.0
        interes_abonado = 0.0
        for a in abonos_entities:
            tipo_val = (
                a.tipo.value if hasattr(a.tipo, "value") else str(a.tipo).lower()
            )
            if tipo_val in (
                "capital",
                "interes",
                "total",
                "mixto",
                "capital_interes",
            ):
                total_abonado += float(a.monto)
            if tipo_val == "capital":
                capital_abonado += float(a.monto)
            elif tipo_val == "interes":
                interes_abonado += float(a.monto)
            elif tipo_val in ("total", "mixto", "capital_interes"):
                capital_abonado += float(a.monto_capital or 0)
                interes_abonado += float(a.monto_interes or 0)
            # Condonaciones y refinanciamientos no se cuentan como "abonado"

        prestamos_detalle.append(
            {
                "id": p.id,
                "monto": float(p.monto),
                "interes": float(p.interes),
                "fecha": p.fecha,
                "observaciones": p.observaciones or "",
                "cuotas": p.cuotas or 0,
                "frecuencia": (
                    p.frecuencia_pago.value if p.frecuencia_pago else "mensual"
                ),
                "saldo": float(saldo_info.total),
                "capital_pendiente": float(saldo_info.capital_pendiente),
                "interes_pendiente": float(saldo_info.interes_corriente),
                "estado": {
                    "pagado": "Pagado",
                    "refinanciado": "Refinanciado",
                    "consolidado": "Consolidado",
                    "anulado": "Anulado",
                }.get(p.estado.value, "Activo"),
                "total_abonado": total_abonado,
                "capital_abonado": capital_abonado,
                "interes_abonado": interes_abonado,
                "cuotas_proyectadas": cuotas_proyectadas,
                "historial_abonos": [
                    {
                        "id": a.id,
                        "fecha": a.fecha,
                        "monto": float(a.monto),
                        "tipo": (a.tipo.value if hasattr(a.tipo, "value") else a.tipo),
                        "capital": float(a.monto_capital or 0),
                        "interes": float(a.monto_interes or 0),
                        "observaciones": a.observaciones or "",
                    }
                    for a in abonos_entities
                ],
            }
        )
    return prestamos_detalle


def _calcular_totales_cliente(
    prestamos_detalle: List[Dict],
) -> Dict[str, float]:
    """Calcula los totales para un cliente.

    Total abonado representa efectivo recibido en pagos reales. El capital
    abonado se mantiene separado para calcular el saldo de capital pendiente.
    """
    total_prestado = sum(p["monto"] for p in prestamos_detalle)
    total_abonado = sum(p["total_abonado"] for p in prestamos_detalle)
    total_pendiente = sum(p["capital_pendiente"] for p in prestamos_detalle)
    total_interes = sum(p["interes_pendiente"] for p in prestamos_detalle)

    return {
        "total_prestado": total_prestado,
        "total_abonado": total_abonado,
        "total_pendiente": total_pendiente,
        "total_interes_corriente_pendiente": total_interes,
    }


# =============================================================================
# RUTAS DEL BLUEPRINT
# =============================================================================


@bp.route("/")
@login_required
def lista_clientes():
    """Muestra la lista de clientes con sus puntajes y estadísticas.

    OPTIMIZADO: La página carga solo las estadísticas (1 query).
    Los clientes se cargan dinámicamente via AJAX desde /api/lista.
    Antes: ~7N+3 queries. Ahora: 2-3 queries fijas.
    """
    _sincronizar_clientes_desde_prestamos()

    client_repo = get_client_repository()
    estadisticas = client_repo.get_stats_summary()

    return render_template(
        "clients/clientes_avanzado.html",
        estadisticas=estadisticas,
    )


@bp.route("/api/lista")
@login_required
def api_lista_clientes():
    """API endpoint para obtener clientes paginados con filtros.

    Query params:
        page: Número de página (default 1)
        per_page: Resultados por página (default 15, max 50)
        search: Texto de búsqueda
        category: Filtro categoría (all, bajo, medio-bajo, medio-alto, alto)
        sort: Ordenamiento (score_desc, score_asc, name)

    Returns:
        JSON con {clientes, total, page, pages, per_page}
    """
    client_repo = get_client_repository()

    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(50, max(1, request.args.get("per_page", 15, type=int)))
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "all").strip()
    sort = request.args.get("sort", "score_desc").strip()

    result = client_repo.get_all_paginated(
        page=page,
        per_page=per_page,
        search=search,
        category=category,
        sort=sort,
    )

    return jsonify(result)


@bp.route("/api/recomendaciones/<nombre>")
@login_required
def api_recomendaciones_cliente(nombre: str):
    """API endpoint para obtener recomendaciones de un cliente (lazy load).

    Returns:
        JSON con lista de recomendaciones
    """
    risk_svc = get_risk_service()
    recoms = risk_svc.obtener_recomendaciones(nombre)
    return jsonify({"recomendaciones": recoms[:2]})


def _sincronizar_clientes_desde_prestamos():
    """Sincroniza clientes nuevos desde préstamos sin recalcular puntajes (operación liviana)."""  # noqa: E501
    from app.infrastructure.database.connection import execute_query

    client_repo = get_client_repository()

    # Solo descubrir nombres que aún no existen en la tabla clientes
    query_nuevos = """
        SELECT DISTINCT p.nombre_cliente
        FROM prestamos p
        WHERE NOT EXISTS (SELECT 1 FROM clientes c WHERE c.nombre = p.nombre_cliente)
    """
    nuevos = [row[0] for row in execute_query(query_nuevos)]

    for nombre in nuevos:
        client_repo.get_or_create(nombre)


@bp.route("/<nombre>")
@login_required
def perfil_cliente(nombre: str):
    """Muestra el perfil de un cliente con sus préstamos y detalles."""
    # Normalizar el nombre del URL para evitar problemas con espacios/encoding
    nombre = nombre.strip()

    loan_repo = get_loan_repository()
    prestamos_entities = loan_repo.get_by_client(nombre)

    prestamos_detalle = _procesar_prestamos_cliente(prestamos_entities)
    totales = _calcular_totales_cliente(prestamos_detalle)

    prestamo_id_principal = None
    if prestamos_detalle:
        activos = [p for p in prestamos_detalle if p["estado"] == "Activo"]
        if activos:
            prestamo_id_principal = max(activos, key=lambda p: p["id"])["id"]
        else:
            prestamo_id_principal = max(prestamos_detalle, key=lambda p: p["id"])["id"]

    return render_template(
        "clients/perfil_cliente.html",
        nombre=nombre.title(),
        prestamos=prestamos_detalle,
        prestamo_id_principal=prestamo_id_principal,
        **totales,
    )


@bp.route("/<nombre>/detalle")
@login_required
def cliente_detalle_avanzado(nombre: str):
    """Muestra vista detallada de un cliente con análisis completo."""
    risk_svc = get_risk_service()
    client_repo = get_client_repository()

    datos_cliente = _obtener_datos_cliente_completos(nombre)

    if not datos_cliente:
        flash("Cliente no encontrado.", "danger")
        return redirect(url_for("clients.lista_clientes"))

    historial_puntajes = _obtener_historial_puntajes(datos_cliente["id"])
    estadisticas = client_repo.get_statistics(nombre)
    recomendaciones = risk_svc.obtener_recomendaciones(nombre)

    graficos = _preparar_graficos_cliente(datos_cliente["id"], nombre)
    metricas = _calcular_metricas_rendimiento_cliente(estadisticas)
    rentabilidad = client_repo.get_profitability(nombre)
    historial_consolidaciones = client_repo.get_consolidation_history(nombre)
    limite_credito = risk_svc.obtener_limite_credito(nombre)

    total_hist = estadisticas["monto_total_historico"]
    porcentaje_recuperacion = (
        round((estadisticas["total_abonado"] / total_hist * 100), 1)
        if total_hist > 0
        else 0
    )

    return render_template(
        "clients/cliente_detalle_avanzado.html",
        nombre=nombre.title(),
        cliente=datos_cliente,
        estadisticas=estadisticas,
        recomendaciones=recomendaciones,
        historial_puntajes=reversed(historial_puntajes),
        porcentaje_recuperacion=porcentaje_recuperacion,
        prestamos=graficos["prestamos_detalle"],
        historial_consolidaciones=historial_consolidaciones,
        rentabilidad=rentabilidad,
        limite_credito=limite_credito,
        **graficos["datos_graficos"],
        **metricas,
    )


@bp.route("/<nombre>/exportar_reporte_v2")
@login_required
def exportar_reporte_cliente_v2(nombre: str):
    """Genera y descarga reporte premium detallado del cliente usando WeasyPrint (HTML)."""  # noqa: E501
    if not WEASYPRINT_AVAILABLE:
        flash(
            "El módulo de reportes PDF no está disponible. Contacte al administrador. (Falta WeasyPrint/Pango)",  # noqa: E501
            "warning",
        )
        return redirect(url_for("clients.cliente_detalle_avanzado", nombre=nombre))

    try:
        risk_svc = get_risk_service()
        client_repo = get_client_repository()

        datos_cliente = _obtener_datos_cliente_completos(nombre)
        if not datos_cliente:
            flash("Cliente no encontrado.", "danger")
            return redirect(url_for("clients.lista_clientes"))

        # 1. Obtener toda la inteligencia de riesgo
        recomendaciones = risk_svc.obtener_recomendaciones(nombre)
        limite_info = risk_svc.obtener_limite_credito(nombre)

        # 2. Datos financieros y estadísticos
        historial_puntajes = _obtener_historial_puntajes(datos_cliente["id"])
        estadisticas = client_repo.get_statistics(nombre)
        rentabilidad = client_repo.get_profitability(nombre)
        graficos = _preparar_graficos_cliente(datos_cliente["id"], nombre)

        # 3. Preparar contexto para el template HTML
        context = {
            "cliente": datos_cliente,
            "estadisticas": estadisticas,
            "historial": historial_puntajes,
            "rentabilidad": rentabilidad,
            "chart_data": graficos["datos_graficos"],
            "recomendaciones": recomendaciones,
            "limite_info": limite_info,
            "prestamos_detalle": graficos["prestamos_detalle"],
            "fecha_generacion": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "hasattr": hasattr,  # Para llamar desde el template
        }

        # 4. Renderizar usando el template dedicado
        html_content = render_template("clients/reporte_cliente_pdf.html", **context)

        # 5. Generar nombre de archivo
        fecha = datetime.now().strftime("%Y%m%d")
        filename = f"Reporte_Credito_{nombre.replace(' ', '_')}_{fecha}.pdf"

        # 6. Retornar render_pdf
        return render_pdf(HTML(string=html_content), download_filename=filename)

    except Exception as e:
        import traceback

        current_app.logger.error(
            f"Error generando reporte PDF: {str(e)}\n{traceback.format_exc()}"
        )
        flash(f"Error generando reporte: {str(e)}", "danger")
        return redirect(url_for("clients.cliente_detalle_avanzado", nombre=nombre))


@bp.route("/<nombre>/actualizar_puntaje", methods=["POST"])
@login_required
def actualizar_puntaje_manual(nombre: str):
    """Actualiza manualmente el puntaje de un cliente."""
    risk_svc = get_risk_service()
    log_repo = get_log_repository()

    try:
        if risk_svc.actualizar_puntaje(nombre):
            log_repo.registrar(
                "Actualización manual de puntaje",
                f"Puntaje del cliente {nombre} actualizado manualmente",
                {"cliente": nombre},
            )
            flash("Puntaje actualizado correctamente.", "success")
        else:
            flash("Error al actualizar el puntaje.", "danger")
    except Exception as e:
        flash(f"Error: {str(e)}", "danger")

    return redirect(url_for("clients.cliente_detalle_avanzado", nombre=nombre))


@bp.route("/actualizar_todos", methods=["POST"])
@login_required
def actualizar_todos_puntajes():
    """Actualiza los puntajes de todos los clientes."""
    log_repo = get_log_repository()

    try:
        cantidad_actualizados = actualizar_puntajes_todos_clientes()

        log_repo.registrar(
            "Actualización masiva de puntajes",
            f"Actualizados puntajes de {cantidad_actualizados} clientes",
            {"cantidad": cantidad_actualizados},
        )

        flash(
            f"Se actualizaron los puntajes de {cantidad_actualizados} clientes.",
            "success",
        )

    except Exception as e:
        flash(f"Error en actualización masiva: {str(e)}", "danger")

    return redirect(url_for("clients.lista_clientes"))


@bp.route("/api/actualizar_puntajes", methods=["POST"])
@login_required
@rate_limit_api(max_requests=5, window_minutes=10)
def api_actualizar_puntajes():
    """API: Actualiza los puntajes de todos los clientes (JSON response)."""
    log_repo = get_log_repository()

    try:
        cantidad_actualizados = actualizar_puntajes_todos_clientes()

        log_repo.registrar(
            "Actualización masiva de puntajes",
            f"Actualizados puntajes de {cantidad_actualizados} clientes",
            {"cantidad": cantidad_actualizados},
        )

        # Return refreshed stats
        client_repo = get_client_repository()
        estadisticas = client_repo.get_stats_summary()

        return jsonify(
            {
                "success": True,
                "message": f"Se actualizaron los puntajes de {cantidad_actualizados} clientes.",  # noqa: E501
                "cantidad": cantidad_actualizados,
                "estadisticas": estadisticas,
            }
        )

    except Exception:
        current_app.logger.exception("Error en actualización masiva de puntajes")
        return (
            jsonify(
                {
                    "success": False,
                    "message": (
                        "No fue posible actualizar los puntajes. "
                        "Intenta nuevamente."
                    ),
                }
            ),
            500,
        )


@bp.route("/<nombre>/estado_cuenta")
@login_required
def estado_cuenta(nombre):
    """Vista detallada tipo estado de cuenta del cliente y sus créditos."""
    client_repo = get_client_repository()
    loan_repo = get_loan_repository()

    cliente = client_repo.get_by_name(nombre)
    if not cliente:
        flash("Cliente no encontrado", "error")
        return redirect(url_for("clients.lista_clientes"))

    prestamos_entities = loan_repo.get_by_client(nombre)
    prestamos_detalle = _procesar_prestamos_cliente(prestamos_entities)
    totales = _calcular_totales_cliente(prestamos_detalle)

    return render_template(
        "clients/estado_cuenta.html",
        cliente=cliente,
        nombre=nombre,
        prestamos=prestamos_detalle,
        totales=totales,
    )
