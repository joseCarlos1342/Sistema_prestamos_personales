# -*- coding: utf-8 -*-
"""
Consolidation Blueprint - Consolidación de Deudas
==================================================
Rutas para gestión de consolidación de préstamos.

Actualizado para usar la nueva arquitectura modular.
El ConsolidationService proporciona la lógica de consolidación y refinanciamiento.
"""

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from typing import Dict, List, Any

# =============================================================================
# MÓDULOS (Arquitectura Refactorizada)
# =============================================================================
from app.infrastructure.database.repositories import (
    get_loan_repository,
    get_log_repository,
    get_client_repository,
)
from app.domain.services import (
    get_consolidation_service,
    get_financial_service,
)
from app.infrastructure.security.auth import login_required

# Crear blueprint con prefijo /consolidacion
bp = Blueprint("consolidation", __name__)


# =============================================================================
# FUNCIONES HELPER INTERNAS
# =============================================================================


def _obtener_clientes_elegibles_consolidacion() -> List[Dict]:
    """Obtiene clientes elegibles para consolidación usando repositorios."""
    loan_repo = get_loan_repository()
    client_repo = get_client_repository()
    consolidation_svc = get_consolidation_service()

    # Obtener nombres de clientes únicos con préstamos activos
    nombres_clientes = loan_repo.get_unique_clients()
    clientes_elegibles = []

    for nombre in nombres_clientes:
        # Usar servicio de consolidación para obtener préstamos consolidables
        prestamos_consolidables = consolidation_svc.get_consolidatable_loans(nombre)

        prestamos_activos = [
            p for p in prestamos_consolidables if p["saldo_actual"] > 1
        ]

        if len(prestamos_activos) >= 2:
            total_saldo_pendiente = sum(p["saldo_actual"] for p in prestamos_activos)

            # Promedio de interés (aprox)
            promedio_int = sum(p["interes"] for p in prestamos_activos) / len(
                prestamos_activos
            )

            # Obtener ID real del cliente
            cliente_db = client_repo.get_by_name(nombre)
            id_cliente = cliente_db.id if cliente_db else None

            clientes_elegibles.append(
                {
                    "id": id_cliente,
                    "nombre": nombre,
                    "total_prestamos": len(prestamos_activos),
                    "capital_total": sum(p["monto"] for p in prestamos_activos),
                    "saldo_pendiente": total_saldo_pendiente,
                    "promedio_interes": promedio_int,
                    "prestamos": prestamos_activos,
                }
            )

    return sorted(clientes_elegibles, key=lambda x: x["total_prestamos"], reverse=True)


def _tiene_prestamos_en_atraso(prestamos_activos: List[Dict]) -> bool:
    """Verifica si al menos uno de los préstamos tiene pagos en atraso."""
    financial_svc = get_financial_service()
    saldos_lote = financial_svc.calcular_saldo_lote(
        [prestamo["id"] for prestamo in prestamos_activos]
    )

    for prestamo in prestamos_activos:
        saldo_info = saldos_lote.get(prestamo["id"])

        if saldo_info and saldo_info.dias_atraso > 0:
            return True

    return False


def _validar_datos_consolidacion(data: Dict) -> Dict[str, Any]:
    """Valida los datos de consolidación."""
    try:
        prestamos_ids = data.get("prestamos_ids", [])
        nueva_tasa = float(data.get("nueva_tasa", 0)) / 100
        nuevas_cuotas = data.get("nuevas_cuotas")
        nueva_frecuencia = data.get("nueva_frecuencia", "mensual")

        if nuevas_cuotas:
            nuevas_cuotas = int(nuevas_cuotas)

        if not prestamos_ids or len(prestamos_ids) < 2:
            return {
                "valido": False,
                "error": "Debe seleccionar al menos 2 préstamos",
            }

        if nueva_tasa < 0:
            return {"valido": False, "error": "La tasa no puede ser negativa"}

        return {
            "valido": True,
            "prestamos_ids": prestamos_ids,
            "nueva_tasa": nueva_tasa,
            "nuevas_cuotas": nuevas_cuotas,
            "nueva_frecuencia": nueva_frecuencia,
        }

    except (ValueError, TypeError) as e:
        return {"valido": False, "error": f"Error en los datos: {str(e)}"}


def _procesar_formulario_consolidacion(form_data) -> Dict[str, Any]:
    """Procesa y valida el formulario de consolidación."""
    try:
        prestamos_ids = form_data.getlist("prestamos_ids")
        prestamos_ids = [int(id) for id in prestamos_ids if id]
        # Eliminar duplicados (pueden venir de checkboxes duplicados en móvil/desktop)
        prestamos_ids = list(dict.fromkeys(prestamos_ids))  # Mantiene el orden

        if len(prestamos_ids) < 2:
            return {
                "valido": False,
                "error": "Debe seleccionar al menos 2 préstamos para consolidar.",
            }

        nueva_tasa = float(form_data["nueva_tasa"]) / 100
        nuevas_cuotas = form_data.get("nuevas_cuotas")
        nueva_frecuencia = form_data.get("nueva_frecuencia", "mensual")
        observaciones = form_data.get("observaciones", "")

        if nuevas_cuotas:
            nuevas_cuotas = int(nuevas_cuotas)

        return {
            "valido": True,
            "prestamos_ids": prestamos_ids,
            "nueva_tasa": nueva_tasa,
            "nuevas_cuotas": nuevas_cuotas,
            "nueva_frecuencia": nueva_frecuencia,
            "observaciones": observaciones,
        }

    except (ValueError, TypeError) as e:
        return {"valido": False, "error": f"Error: {str(e)}"}


def _registrar_log_consolidacion(resultado: Dict, datos: Dict) -> None:
    """Registra la consolidación en el log."""
    log_repo = get_log_repository()

    detalle = (
        f"Préstamos consolidados: {resultado['prestamos_cerrados']}, "
        f"Nuevo préstamo ID: {resultado['nuevo_prestamo_id']}, "
        f"Monto total: ${resultado['monto_consolidado']:,.2f}"
    )

    log_repo.registrar(
        "Consolidación de préstamos",
        detalle,
        {
            "nuevo_prestamo_id": resultado["nuevo_prestamo_id"],
            "prestamos_consolidados": datos["prestamos_ids"],
            "monto_total": resultado["monto_consolidado"],
            "nueva_tasa": datos["nueva_tasa"],
        },
    )


def _obtener_clientes_con_consolidaciones() -> List[str]:
    """Obtiene lista de clientes que tienen consolidaciones."""
    from app.infrastructure.database.connection import execute_query

    query = """
        SELECT DISTINCT p.nombre_cliente
        FROM consolidaciones c
        JOIN prestamos p ON c.prestamo_consolidado_id = p.id
        ORDER BY p.nombre_cliente
    """
    rows = execute_query(query)
    return [row[0] for row in rows]


# =============================================================================
# RUTAS DEL BLUEPRINT
# =============================================================================


@bp.route("/")
@login_required
def consolidacion_inicio():
    """Página principal de consolidación de préstamos."""
    clientes_elegibles = _obtener_clientes_elegibles_consolidacion()

    return render_template(
        "consolidation/consolidacion_inicio.html", clientes=clientes_elegibles
    )


@bp.route("/cliente/<nombre_cliente>")
@login_required
def consolidacion_cliente(nombre_cliente: str):
    """Muestra los préstamos consolidables de un cliente específico."""
    consolidation_svc = get_consolidation_service()
    prestamos_consolidables = consolidation_svc.get_consolidatable_loans(nombre_cliente)

    if len(prestamos_consolidables) < 2:
        flash(
            f"El cliente {nombre_cliente} no tiene suficientes préstamos para consolidar.",  # noqa: E501
            "warning",
        )
        return redirect(url_for("consolidation.consolidacion_inicio"))

    historial = consolidation_svc.get_consolidation_history(nombre_cliente)

    return render_template(
        "consolidation/consolidacion_cliente.html",
        cliente=nombre_cliente.title(),
        prestamos=prestamos_consolidables,
        historial=historial,
    )


@bp.route("/simular", methods=["POST"])
@login_required
def consolidacion_simular():
    """Simula una consolidación."""
    consolidation_svc = get_consolidation_service()

    try:
        data = request.get_json()

        if not data:
            return {"error": "No data"}, 400

        datos = _validar_datos_consolidacion(data)

        if not datos["valido"]:
            return {"error": datos["error"]}, 400

        analisis = consolidation_svc.simular_consolidacion(
            datos["prestamos_ids"],
            nueva_tasa=datos["nueva_tasa"],
            nuevas_cuotas=datos["nuevas_cuotas"],
            frecuencia_pago=datos["nueva_frecuencia"],
        )

        return analisis

    except Exception as e:
        current_app.logger.exception("Error simulando consolidación: %s", e)
        return {"error": "No se pudo calcular la simulación"}, 500


@bp.route("/ejecutar", methods=["POST"])
@login_required
def consolidacion_ejecutar():
    """Ejecuta la consolidación de préstamos."""
    consolidation_svc = get_consolidation_service()

    try:
        datos = _procesar_formulario_consolidacion(request.form)

        if not datos["valido"]:
            flash(datos["error"], "danger")
            # Validar referrer para prevenir Open Redirect
            from app.utils.helpers import is_safe_url

            referrer = request.referrer
            # noqa: E501  # nosemgrep: python.flask.security.audit.redirect-to-variable.redirect-to-variable, python.flask.security.audit.open-redirect.open-redirect
            return redirect(
                referrer
                if is_safe_url(referrer)
                else url_for("consolidation.consolidacion_inicio")
            )

        # Obtener nombre cliente del primer préstamo
        loan_repo = get_loan_repository()
        first_loan = loan_repo.get_by_id(datos["prestamos_ids"][0])
        nombre_cliente = first_loan.nombre_cliente if first_loan else ""

        resultado = consolidation_svc.consolidar_prestamos(
            prestamo_ids=datos["prestamos_ids"],
            nombre_cliente=nombre_cliente,
            nueva_tasa=datos["nueva_tasa"],
            nuevas_cuotas=datos["nuevas_cuotas"],
            frecuencia_pago=datos["nueva_frecuencia"],
            observaciones=datos["observaciones"],
        )

        _registrar_log_consolidacion(resultado, datos)

        flash(
            f"¡Consolidación exitosa! Nuevo préstamo #{resultado['nuevo_prestamo_id']} creado.",  # noqa: E501
            "success",
        )

        return redirect(
            url_for("loans.historial", prestamo_id=resultado["nuevo_prestamo_id"])
        )

    except Exception as e:
        flash(f"Error: {str(e)}", "danger")
        # Validar referrer para prevenir Open Redirect
        from app.utils.helpers import is_safe_url

        referrer = request.referrer
        # noqa: E501  # nosemgrep: python.flask.security.audit.redirect-to-variable.redirect-to-variable, python.flask.security.audit.open-redirect.open-redirect
        return redirect(
            referrer
            if is_safe_url(referrer)
            else url_for("consolidation.consolidacion_inicio")
        )


@bp.route("/historial")
@login_required
def consolidacion_historial():
    """Muestra el historial completo de consolidaciones."""
    cliente_filtro = request.args.get("cliente", "").strip()
    consolidation_svc = get_consolidation_service()

    consolidaciones = consolidation_svc.get_consolidation_history(cliente_filtro)
    total_consolidaciones = len(consolidaciones)
    clientes_con_consolidaciones = _obtener_clientes_con_consolidaciones()

    # Solo cargar las primeras 20 para el renderizado inicial si es lazy loading
    consolidaciones_inicial = consolidaciones[:20]

    return render_template(
        "consolidation/consolidacion_historial.html",
        consolidaciones=consolidaciones_inicial,
        total_consolidaciones=total_consolidaciones,
        clientes=clientes_con_consolidaciones,
        cliente_filtro=cliente_filtro,
    )


@bp.route("/detalle/<int:consolidacion_id>")
@login_required
def consolidacion_detalle(consolidacion_id: int):
    """Muestra detalles específicos de una consolidación."""
    svc = get_consolidation_service()
    consolidacion = svc.get_consolidation_details(consolidacion_id)

    if not consolidacion:
        flash("Consolidación no encontrada.", "danger")
        return redirect(url_for("consolidation.consolidacion_historial"))

    return render_template(
        "consolidation/consolidacion_detalle.html", consolidacion=consolidacion
    )


@bp.route("/deshacer/<int:consolidacion_id>", methods=["POST"])
@login_required
def consolidacion_deshacer(consolidacion_id: int):
    """Deshace una consolidación."""
    svc = get_consolidation_service()
    log_repo = get_log_repository()

    try:
        resultado = svc.deshacer_consolidacion(consolidacion_id)

        if "error" in resultado:
            flash(f"Error: {resultado['error']}", "danger")
        else:
            flash("Consolidación deshecha exitosamente.", "success")

            log_repo.registrar(
                "Deshacer consolidación",
                f"ID: {consolidacion_id}",
                {
                    "operacion": "DESHACER",
                    "consolidacion_id": consolidacion_id,
                    "prestamos_reactivados": resultado["prestamos_reactivados"],
                    "cliente": resultado["cliente"],
                },
            )

    except Exception as e:
        flash(f"Error: {str(e)}", "danger")

    return redirect(url_for("consolidation.consolidacion_historial"))
