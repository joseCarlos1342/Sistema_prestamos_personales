# -*- coding: utf-8 -*-
"""
Cashflow Blueprint - Flujo de Caja
===================================
Rutas para gestión de flujo de caja proyectado.

Actualizado para usar la nueva arquitectura modular.
El CashflowService proporciona la lógica de proyección y alertas.
"""

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
)
from datetime import date
from typing import Dict, List, Any

# =============================================================================
# MÓDULOS (Arquitectura Refactorizada)
# =============================================================================
from app.domain.services import get_cashflow_service
from app.infrastructure.database.repositories import get_log_repository
from app.infrastructure.security.auth import login_required
from app.utils.helpers import safe_float

# Crear blueprint con prefijo /flujo_caja
bp = Blueprint("cashflow", __name__)


# =============================================================================
# FUNCIONES HELPER INTERNAS
# =============================================================================


def _validar_datos_movimiento(form_data) -> Dict[str, Any]:
    """Valida y procesa datos de movimiento proyectado."""
    try:
        monto = safe_float(form_data.get("monto", 0))

        if monto <= 0:
            return {
                "valido": False,
                "error": "El monto debe ser mayor que cero.",
            }

        es_recurrente = "es_recurrente" in form_data
        frecuencia_recurrencia = None
        fecha_fin_recurrencia = None

        if es_recurrente:
            frecuencia_recurrencia = form_data.get("frecuencia_recurrencia")
            fecha_fin_recurrencia = form_data.get("fecha_fin_recurrencia")

        return {
            "valido": True,
            "datos": {
                "fecha": form_data["fecha_movimiento"],
                "tipo": form_data["tipo_movimiento"],
                "concepto": form_data["concepto"],
                "monto": monto,
                "cliente": form_data.get("cliente_nombre", "").strip() or None,
                "es_recurrente": es_recurrente,
                "frecuencia_recurrencia": frecuencia_recurrencia,
                "fecha_fin_recurrencia": fecha_fin_recurrencia,
                "observaciones": form_data.get("observaciones", "").strip() or None,
            },
        }
    except (ValueError, KeyError) as e:
        return {"valido": False, "error": f"Error en los datos: {str(e)}"}


def _validar_datos_analisis_prestamo(form_data) -> Dict[str, Any]:
    """Valida datos para análisis de préstamo."""
    try:
        monto_solicitado = safe_float(form_data.get("monto_solicitado", 0))
        fecha_entrega = form_data.get("fecha_entrega", "").strip()
        tipo_analisis = form_data.get("tipo_analisis", "liquidez")

        if monto_solicitado <= 0:
            return {
                "valido": False,
                "error": "El monto debe ser mayor que cero.",
            }

        if tipo_analisis not in ("liquidez", "interes"):
            tipo_analisis = "liquidez"

        return {
            "valido": True,
            "monto_solicitado": monto_solicitado,
            "fecha_entrega": fecha_entrega if fecha_entrega else None,
            "solo_intereses": tipo_analisis == "interes",
            "calcular_fecha": not fecha_entrega,  # True si no se proporcionó fecha
        }
    except (ValueError, KeyError) as e:
        return {"valido": False, "error": f"Error en los datos: {str(e)}"}


def _validar_configuracion_flujo(form_data) -> Dict[str, Any]:
    """Valida la configuración del flujo de caja."""
    try:
        saldo_inicial = safe_float(form_data.get("saldo_inicial", 0))
        dias_proyeccion = int(form_data.get("dias_proyeccion", 90))
        umbral_deficit = safe_float(form_data.get("umbral_deficit", 0))
        umbral_liquidez = safe_float(form_data.get("umbral_liquidez", 0))

        if saldo_inicial < 0:
            return {
                "valido": False,
                "error": "El saldo inicial no puede ser negativo.",
            }

        if not 30 <= dias_proyeccion <= 365:
            return {
                "valido": False,
                "error": "Los días de proyección deben estar entre 30 y 365.",
            }

        if umbral_deficit <= 0:
            return {
                "valido": False,
                "error": "El umbral de déficit debe ser mayor que cero.",
            }

        if umbral_liquidez <= 0:
            return {
                "valido": False,
                "error": "El umbral de liquidez debe ser mayor que cero.",
            }

        if umbral_deficit <= umbral_liquidez:
            return {
                "valido": False,
                "error": "El umbral de déficit debe ser mayor al umbral de liquidez saludable.",  # noqa: E501
            }

        return {
            "valido": True,
            "valores": {
                "saldo_inicial": str(saldo_inicial),
                "dias_proyeccion": str(dias_proyeccion),
                "umbral_deficit": str(umbral_deficit),
                "umbral_liquidez": str(umbral_liquidez),
            },
        }
    except (ValueError, KeyError) as e:
        return {"valido": False, "error": f"Error en los datos: {str(e)}"}


def _actualizar_configuraciones_flujo(valores: Dict[str, str]) -> None:
    """Actualiza las configuraciones del flujo de caja usando el servicio."""
    cashflow_svc = get_cashflow_service()
    for parametro, valor in valores.items():
        cashflow_svc.update_config(parametro, valor)


def _obtener_configuracion_actual_flujo() -> Dict[str, str]:
    """Obtiene la configuración actual."""
    svc = get_cashflow_service()
    return {
        "saldo_inicial": svc.get_config("saldo_inicial") or "0",
        "dias_proyeccion": svc.get_config("dias_proyeccion") or "90",
        "umbral_deficit": svc.get_config("umbral_deficit") or "3000000",
        "umbral_liquidez": svc.get_config("umbral_liquidez") or "1000000",
    }


def _preparar_datos_graficos_flujo(flujo: Dict) -> Dict[str, List]:
    """Prepara datos del flujo para gráficos."""
    fechas = []
    saldos = []
    ingresos = []
    egresos = []

    for dia in flujo["flujo_diario"]:
        fechas.append(dia["fecha"])
        saldos.append(dia["saldo_final"])
        ingresos.append(dia["ingresos"])
        egresos.append(dia["egresos"])

    return {
        "fechas": fechas,
        "saldos": saldos,
        "ingresos": ingresos,
        "egresos": egresos,
    }


def _registrar_log_movimiento(movimiento_id: int, datos: Dict) -> None:
    """Registra un movimiento en el log usando LogRepository."""
    log_repo = get_log_repository()
    log_repo.registrar(
        "Registro de movimiento proyectado",
        f"Tipo: {datos['tipo']}, Concepto: {datos['concepto']}, "
        + f"Monto: ${datos['monto']:,.2f}, Fecha: {datos['fecha']}"
        + (
            f", Recurrente: {datos['frecuencia_recurrencia']}"
            if datos["es_recurrente"]
            else ""
        ),
        {
            "movimiento_id": movimiento_id,
            "tipo": datos["tipo"],
            "monto": datos["monto"],
            "fecha": datos["fecha"],
            "es_recurrente": datos["es_recurrente"],
        },
    )


def _registrar_log_configuracion_flujo(valores: Dict[str, str]) -> None:
    """Registra cambios en la configuración usando LogRepository."""
    log_repo = get_log_repository()
    log_repo.registrar(
        "Actualización de configuración de flujo de caja",
        f"Saldo inicial: ${float(valores['saldo_inicial']):,.2f}, "
        + f"Días proyección: {valores['dias_proyeccion']}",
        valores,
    )


# =============================================================================
# RUTAS DEL BLUEPRINT
# =============================================================================


@bp.route("/")
@login_required
def flujo_caja_inicio():
    """Página principal del flujo de caja proyectado."""
    cashflow_svc = get_cashflow_service()

    try:
        dias_config = cashflow_svc.get_config("dias_proyeccion")
        dias_proyeccion = int(dias_config) if dias_config else 90
        dias_semanales = int(dias_config) if dias_config else 60
        flujo_proyectado = cashflow_svc.calcular_flujo_proyectado(
            max(dias_proyeccion, dias_semanales)
        )

        cashflow_svc.generar_alertas(flujo_proyectado)

        resumen = cashflow_svc.get_summary(flujo_proyectado)
        alertas = cashflow_svc.get_active_alerts()
        flujo_semanal = cashflow_svc.get_weekly_flow(flujo_proyectado)

        return render_template(
            "cashflow/flujo_caja_inicio.html",
            resumen=resumen,
            alertas=alertas,
            flujo_semanal=flujo_semanal,
        )
    except Exception as e:
        import traceback

        traceback.print_exc()
        flash(f"Error al cargar flujo de caja: {str(e)}", "danger")
        return redirect(url_for("dashboard.index"))


@bp.route("/detallado")
@login_required
def flujo_caja_detallado():
    """Vista detallada del flujo de caja día por día con paginación."""
    cashflow_svc = get_cashflow_service()

    dias_proyeccion = int(request.args.get("dias", 60))
    page = int(request.args.get("page", 1))
    per_page = 15

    # Obtener el flujo proyectado completo
    flujo = cashflow_svc.calcular_flujo_proyectado(dias_proyeccion)
    flujo_diario_bruto = flujo.get("flujo_diario", [])

    # Filtrar solo días con actividad (ingresos > 0 o egresos > 0)
    # Esto resuelve el bug de visualización y conteo
    flujo_diario_filtrado = [
        dia
        for dia in flujo_diario_bruto
        if dia.get("ingresos", 0) > 0 or dia.get("egresos", 0) > 0
    ]

    total_items = len(flujo_diario_filtrado)
    total_pages = (total_items + per_page - 1) // per_page if total_items > 0 else 1
    page = max(1, min(page, total_pages))

    # Segmentar para la página actual
    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    flujo_diario_paginado = flujo_diario_filtrado[start_idx:end_idx]

    flujo["flujo_diario"] = flujo_diario_paginado

    pagination = {
        "total_items": total_items,
        "current_page": page,
        "total_pages": total_pages,
        "per_page": per_page,
        "has_next": page < total_pages,
        "has_prev": page > 1,
        "showing_start": (min(start_idx + 1, total_items) if total_items > 0 else 0),
        "showing_end": min(end_idx, total_items),
    }

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        from flask import jsonify

        return jsonify(
            {
                "success": True,
                "flujo": {"flujo_diario": flujo["flujo_diario"]},
                "pagination": pagination,
            }
        )

    return render_template(
        "cashflow/flujo_caja_detallado.html",
        flujo=flujo,
        dias_proyeccion=dias_proyeccion,
        pagination=pagination,
    )


@bp.route("/movimiento", methods=["GET", "POST"])
@login_required
def flujo_caja_movimiento():
    """Gestiona el registro de movimientos manuales proyectados."""
    cashflow_svc = get_cashflow_service()
    if request.method == "POST":
        try:
            datos = _validar_datos_movimiento(request.form)

            if not datos["valido"]:
                flash(datos["error"], "danger")
                return redirect(url_for("cashflow.flujo_caja_movimiento"))

            # Filtrar argumentos que el servicio no acepta (recurrencia no implementada
            # en backend aún)
            datos_servicio = {
                "fecha": datos["datos"]["fecha"],
                "tipo": datos["datos"]["tipo"],
                "concepto": datos["datos"]["concepto"],
                "monto": datos["datos"]["monto"],
                "cliente": datos["datos"]["cliente"],
                "observaciones": datos["datos"]["observaciones"],
            }

            mov_id = cashflow_svc.registrar_movimiento(**datos_servicio)
            _registrar_log_movimiento(mov_id, datos["datos"])

            flash(
                f"Movimiento {datos['datos']['tipo'].lower()} registrado exitosamente.",
                "success",
            )
            return redirect(url_for("cashflow.flujo_caja_inicio"))

        except Exception as e:
            flash(f"Error al registrar movimiento: {str(e)}", "danger")

    fecha_minima = date.today().strftime("%Y-%m-%d")
    resumen = cashflow_svc.get_summary()
    return render_template(
        "cashflow/flujo_caja_movimiento.html",
        fecha_minima=fecha_minima,
        resumen=resumen,
    )


@bp.route("/movimiento/<int:movimiento_id>/eliminar", methods=["POST"])
@login_required
def eliminar_movimiento_manual(movimiento_id: int):
    """Elimina un movimiento manual de flujo de caja."""
    cashflow_svc = get_cashflow_service()
    try:
        if cashflow_svc.eliminar_movimiento(movimiento_id):
            flash("Movimiento eliminado exitosamente.", "success")
        else:
            flash("No se pudo eliminar el movimiento.", "danger")
    except Exception as e:
        flash(f"Error: {str(e)}", "danger")
    return redirect(url_for("cashflow.flujo_caja_inicio"))


@bp.route("/analizar_prestamo", methods=["GET", "POST"])
@login_required
def flujo_caja_analizar_prestamo():
    """Analiza la viabilidad de un nuevo préstamo basado en flujo de caja."""
    analisis = None
    cashflow_svc = get_cashflow_service()

    if request.method == "POST":
        try:
            datos = _validar_datos_analisis_prestamo(request.form)
            if not datos["valido"]:
                flash(datos["error"], "danger")
                return redirect(url_for("cashflow.flujo_caja_analizar_prestamo"))

            if datos.get("calcular_fecha"):
                # Modo: Calcular cuándo tendré ese monto
                fecha_objetivo = cashflow_svc.get_target_liquidity_date(
                    datos["monto_solicitado"],
                    solo_intereses=datos.get("solo_intereses", False),
                )
                analisis = {
                    "modo_calculo_fecha": True,
                    "monto_solicitado": datos["monto_solicitado"],
                    "solo_intereses": datos.get("solo_intereses", False),
                    "fecha_objetivo": fecha_objetivo,
                    "es_viable": fecha_objetivo is not None,
                    "nivel_riesgo": "BAJO" if fecha_objetivo else "CRITICO",
                    "mensaje": (
                        f"Alcanzarás ${datos['monto_solicitado']:,.0f} para el {fecha_objetivo}"  # noqa: E501
                        if fecha_objetivo
                        else "No se alcanza ese monto en el horizonte de proyección"
                    ),
                    "recomendaciones": [
                        (
                            f"Podrás prestar este monto a partir del {fecha_objetivo}"
                            if fecha_objetivo
                            else "Considera un monto menor o espera más tiempo"
                        )
                    ],
                    "alternativas": [],
                }
            else:
                # Modo: Analizar viabilidad en fecha específica
                analisis = cashflow_svc.analyze_loan_capacity(
                    datos["monto_solicitado"],
                    datos["fecha_entrega"],
                    solo_intereses=datos.get("solo_intereses", False),
                )
        except Exception as e:
            import traceback

            traceback.print_exc()
            flash(f"Error: {str(e)}", "danger")

    fecha_minima = date.today().strftime("%Y-%m-%d")
    return render_template(
        "cashflow/flujo_caja_analizar.html",
        analisis=analisis,
        fecha_minima=fecha_minima,
    )


@bp.route("/configuracion", methods=["GET", "POST"])
@login_required
def flujo_caja_configuracion():
    """Gestiona la configuración del sistema de flujo de caja."""
    cashflow_svc = get_cashflow_service()
    if request.method == "POST":
        try:
            config = _validar_configuracion_flujo(request.form)
            if not config["valido"]:
                flash(config["error"], "danger")
                return redirect(url_for("cashflow.flujo_caja_configuracion"))

            for k, v in config["valores"].items():
                cashflow_svc.update_config(k, v)

            _registrar_log_configuracion_flujo(config["valores"])

            flash("Configuración actualizada.", "success")
            return redirect(url_for("cashflow.flujo_caja_inicio"))
        except Exception as e:
            flash(f"Error: {str(e)}", "danger")

    configuracion = _obtener_configuracion_actual_flujo()
    return render_template(
        "cashflow/flujo_caja_configuracion.html", configuracion=configuracion
    )


@bp.route("/alertas")
@login_required
def flujo_caja_alertas():
    """Muestra las alertas de flujo de caja."""
    cashflow_svc = get_cashflow_service()
    return render_template(
        "cashflow/flujo_caja_alertas.html",
        alertas=cashflow_svc.get_active_alerts(),
    )


@bp.route("/alerta/<int:alerta_id>/marcar_leida", methods=["POST"])
@login_required
def flujo_caja_marcar_alerta_leida(alerta_id: int):
    """Marca una alerta como leída."""
    cashflow_svc = get_cashflow_service()
    try:
        if cashflow_svc.mark_alert_read(alerta_id):
            flash("Alerta marcada como leída.", "success")
        else:
            flash("No se pudo marcar la alerta.", "danger")
    except Exception as e:
        flash(f"Error al marcar alerta: {str(e)}", "danger")

    return redirect(url_for("cashflow.flujo_caja_alertas"))


# =============================================================================
# API ENDPOINTS
# =============================================================================


@bp.route("/api/datos")
def api_flujo_caja_datos():
    """API endpoint que devuelve datos del flujo de caja para gráficos."""
    cashflow_svc = get_cashflow_service()

    try:
        dias = int(request.args.get("dias", 30))
        flujo = cashflow_svc.calcular_flujo_proyectado(dias)
        datos_graficos = _preparar_datos_graficos_flujo(flujo)

        return {
            **datos_graficos,
            "saldo_inicial": flujo["saldo_inicial"],
            "saldo_final": flujo["saldo_final_proyectado"],
        }

    except Exception as e:
        return {"error": str(e)}, 500


@bp.route("/api/objetivo")
def api_flujo_caja_objetivo():
    """Devuelve la fecha estimada para alcanzar un monto objetivo."""
    cashflow_svc = get_cashflow_service()

    try:
        monto = safe_float(request.args.get("monto", "0"))
        tipo = request.args.get("tipo", "interes").lower()
        if monto <= 0:
            return {"ok": False, "error": "El monto debe ser > 0"}, 400

        solo_intereses = tipo == "interes"
        fecha = cashflow_svc.get_target_liquidity_date(
            monto, solo_intereses=solo_intereses
        )
        return {"ok": True, "fecha": fecha, "tipo": tipo}
    except Exception as e:
        return {"ok": False, "error": str(e)}, 500
