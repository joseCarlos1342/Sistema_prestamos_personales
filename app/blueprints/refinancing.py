# -*- coding: utf-8 -*-
"""
Refinancing Blueprint - Refinanciamiento de Préstamos
======================================================
Rutas para gestión de refinanciamiento.

Actualizado para usar ConsolidationService y Repositorios.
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
)
from app.domain.services import get_consolidation_service
from app.infrastructure.security.auth import login_required

# Crear blueprint con prefijo /refinanciamiento
bp = Blueprint("refinancing", __name__)


# =============================================================================
# FUNCIONES HELPER INTERNAS
# =============================================================================


def _obtener_clientes_elegibles_refinanciamiento() -> List[Dict]:
    """Obtiene clientes elegibles para refinanciamiento usando el repositorio."""
    loan_repo = get_loan_repository()
    consolidation_svc = get_consolidation_service()

    # Obtener nombres de clientes únicos con préstamos activos
    nombres_clientes = loan_repo.get_unique_clients()
    clientes_elegibles = []

    for nombre in nombres_clientes:
        # Usar función legacy optimizada para obtener refinanciables por ahora
        # o implementar lógica equivalente con repositorios
        prestamos_refinanciables = consolidation_svc.get_refinanceable_loans(nombre)

        prestamos_activos = [
            p for p in prestamos_refinanciables if p["saldo_pendiente"] > 1
        ]

        if len(prestamos_activos) >= 1:
            total_saldo_pendiente = sum(p["saldo_pendiente"] for p in prestamos_activos)

            # Promedio de interés (aprox)
            promedio_int = sum(p["interes"] for p in prestamos_activos) / len(
                prestamos_activos
            )

            clientes_elegibles.append(
                {
                    "nombre": nombre,
                    "total_prestamos": len(prestamos_activos),
                    "capital_total": sum(p["monto"] for p in prestamos_activos),
                    "saldo_pendiente": total_saldo_pendiente,
                    "promedio_interes": promedio_int,
                    "prestamos": prestamos_activos,
                }
            )

    return sorted(clientes_elegibles, key=lambda x: x["nombre"])


def _validar_datos_refinanciamiento(data: Dict) -> Dict[str, Any]:
    """Valida los datos de refinanciamiento."""
    try:
        prestamo_id = int(data.get("prestamo_id", 0))
        capital_adicional = float(data.get("capital_adicional", 0))
        nueva_tasa = float(data.get("nueva_tasa", 0)) / 100
        nuevas_cuotas = data.get("nuevas_cuotas")
        nueva_frecuencia = data.get("nueva_frecuencia", "mensual")

        if nuevas_cuotas:
            nuevas_cuotas = int(nuevas_cuotas)

        if not prestamo_id or prestamo_id <= 0:
            return {"valido": False, "error": "Préstamo inválido"}

        return {
            "valido": True,
            "prestamo_id": prestamo_id,
            "capital_adicional": capital_adicional,
            "nueva_tasa": nueva_tasa,
            "nuevas_cuotas": nuevas_cuotas,
            "nueva_frecuencia": nueva_frecuencia,
        }
    except (ValueError, TypeError) as e:
        return {"valido": False, "error": f"Error: {str(e)}"}


def _procesar_formulario_refinanciamiento(form_data) -> Dict[str, Any]:
    """Procesa y valida el formulario de refinanciamiento."""
    try:
        prestamo_id = int(form_data.get("prestamo_id", 0))
        capital_adicional = float(form_data.get("capital_adicional", 0))
        nueva_tasa = float(form_data["nueva_tasa"]) / 100
        nuevas_cuotas = form_data.get("nuevas_cuotas")
        nueva_frecuencia = form_data.get("nueva_frecuencia", "mensual")
        observaciones = form_data.get("observaciones", "")

        if nuevas_cuotas:
            nuevas_cuotas = int(nuevas_cuotas)

        return {
            "valido": True,
            "prestamo_id": prestamo_id,
            "capital_adicional": capital_adicional,
            "nueva_tasa": nueva_tasa,
            "nuevas_cuotas": nuevas_cuotas,
            "nueva_frecuencia": nueva_frecuencia,
            "observaciones": observaciones,
        }
    except (ValueError, TypeError) as e:
        return {"valido": False, "error": f"Error: {str(e)}"}


def _registrar_log_refinanciamiento(resultado: Dict, datos: Dict) -> None:
    """Registra el refinanciamiento en el log."""
    log_repo = get_log_repository()

    detalle = (
        f"Préstamo original: #{datos['prestamo_id']}, "
        f"Nuevo préstamo: #{resultado['nuevo_prestamo_id']}, "
        f"Capital adicional: ${datos['capital_adicional']:,.2f}"
    )

    log_repo.registrar("Refinanciamiento de préstamo", detalle, resultado)


# =============================================================================
# RUTAS DEL BLUEPRINT
# =============================================================================


@bp.route("/")
@login_required
def refinanciamiento_inicio():
    """Página principal de refinanciamiento de préstamos."""
    page = request.args.get("page", 1, type=int)
    buscar = request.args.get("buscar", "").strip().lower()
    per_page = 10

    todos_los_clientes = _obtener_clientes_elegibles_refinanciamiento()

    # Filtrar por búsqueda si hay término
    if buscar:
        todos_los_clientes = [
            c for c in todos_los_clientes if buscar in c["nombre"].lower()
        ]

    total_clientes = len(todos_los_clientes)
    total_pages = (total_clientes + per_page - 1) // per_page
    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page

    return render_template(
        "refinancing/refinanciamiento_inicio.html",
        clientes=todos_los_clientes[start_idx:end_idx],
        page=page,
        total_pages=total_pages,
        total_items=total_clientes,
        buscar=buscar,
    )


@bp.route("/cliente/<nombre_cliente>")
@login_required
def refinanciamiento_cliente(nombre_cliente: str):
    """Muestra los préstamos refinanciables de un cliente específico."""
    svc = get_consolidation_service()
    prestamos = svc.get_refinanceable_loans(nombre_cliente)

    if not prestamos:
        flash(
            f"El cliente {nombre_cliente} no tiene préstamos para refinanciar.",
            "warning",
        )
        return redirect(url_for("refinancing.refinanciamiento_inicio"))

    historial = svc.get_refinance_history(nombre_cliente)

    return render_template(
        "refinancing/refinanciamiento_cliente.html",
        cliente=nombre_cliente.title(),
        prestamos=prestamos,
        historial=historial,
    )


@bp.route("/simular", methods=["POST"])
@login_required
def refinanciamiento_simular():
    """Simula un refinanciamiento."""
    svc = get_consolidation_service()

    try:
        data = request.get_json()

        if not data:
            return {"error": "No data"}, 400

        datos = _validar_datos_refinanciamiento(data)

        if not datos["valido"]:
            return {"error": datos["error"]}, 400

        # NUEVO: Usar servicio de consolidación
        analisis = svc.simular_refinanciamiento(
            prestamo_id=datos["prestamo_id"],
            monto_adicional=datos["capital_adicional"],
            nueva_tasa=datos["nueva_tasa"],
            nuevas_cuotas=datos["nuevas_cuotas"],
            frecuencia_pago=datos["nueva_frecuencia"],
        )

        return analisis

    except Exception as e:
        current_app.logger.exception("Error simulando refinanciamiento: %s", e)
        return {"error": "No se pudo calcular la simulación"}, 500


@bp.route("/ejecutar", methods=["POST"])
@login_required
def refinanciamiento_ejecutar():
    """Ejecuta el refinanciamiento de un préstamo."""
    svc = get_consolidation_service()

    try:
        datos = _procesar_formulario_refinanciamiento(request.form)

        if not datos["valido"]:
            flash(datos["error"], "danger")
            # Validar referrer para prevenir Open Redirect
            from app.utils.helpers import is_safe_url

            referrer = request.referrer
            # noqa: E501  # nosemgrep: python.flask.security.audit.redirect-to-variable.redirect-to-variable, python.flask.security.audit.open-redirect.open-redirect
            return redirect(
                referrer
                if is_safe_url(referrer)
                else url_for("refinancing.refinanciamiento_inicio")
            )

        # NUEVO: Usar servicio de consolidación para ejecutar
        resultado = svc.refinanciar_prestamo(
            prestamo_id=datos["prestamo_id"],
            monto_adicional=datos["capital_adicional"],
            nueva_tasa=datos["nueva_tasa"],
            nuevas_cuotas=datos["nuevas_cuotas"],
            frecuencia_pago=datos["nueva_frecuencia"],
            observaciones=datos["observaciones"],
        )

        _registrar_log_refinanciamiento(resultado, datos)
        flash(
            f"¡Refinanciamiento exitoso! Nuevo préstamo #{resultado['nuevo_prestamo_id']} creado.",  # noqa: E501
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
            else url_for("refinancing.refinanciamiento_inicio")
        )


@bp.route("/historial")
@login_required
def refinanciamiento_historial():
    """Muestra el historial completo de refinanciamientos."""
    page = request.args.get("page", 1, type=int)
    per_page = 15
    cliente_filtro = request.args.get("cliente", "").strip()
    svc = get_consolidation_service()

    todos = svc.get_refinance_history(cliente_filtro if cliente_filtro else None)

    total = len(todos)
    total_pages = (total + per_page - 1) // per_page
    start_idx = (page - 1) * per_page

    # Obtener clientes que tienen refinanciamientos (podemos reusar lógica similar)
    from app.infrastructure.database.connection import execute_query

    clientes = [
        r[0]
        for r in execute_query(
            "SELECT DISTINCT p.nombre_cliente FROM refinanciamientos r JOIN prestamos p ON r.prestamo_original_id = p.id"  # noqa: E501
        )
    ]

    return render_template(
        "refinancing/refinanciamiento_historial.html",
        refinanciamientos=todos[start_idx : start_idx + per_page],
        clientes=clientes,
        cliente_filtro=cliente_filtro,
        page=page,
        total_pages=total_pages,
        total_items=total,
    )


@bp.route("/detalle/<int:refinanciamiento_id>")
@login_required
def refinanciamiento_detalle(refinanciamiento_id: int):
    """Muestra detalles específicos de un refinanciamiento."""
    svc = get_consolidation_service()
    refinanciamiento = svc.get_refinance_details(refinanciamiento_id)

    if not refinanciamiento:
        flash("Refinanciamiento no encontrado.", "danger")
        return redirect(url_for("refinancing.refinanciamiento_historial"))

    return render_template(
        "refinancing/refinanciamiento_detalle.html",
        refinanciamiento=refinanciamiento,
    )


@bp.route("/detalle/<int:refinanciamiento_id>/exportar")
@login_required
def exportar_comprobante_refinanciamiento(refinanciamiento_id: int):
    """Genera y descarga comprobante de refinanciamiento como PDF."""
    from flask_weasyprint import HTML, render_pdf
    from datetime import datetime

    svc = get_consolidation_service()
    refinanciamiento = svc.get_refinance_details(refinanciamiento_id)

    if not refinanciamiento:
        flash("Refinanciamiento no encontrado.", "danger")
        return redirect(url_for("refinancing.refinanciamiento_historial"))

    # Preparar contexto para el template
    context = {
        "ref": refinanciamiento,
        "fecha_generacion": datetime.now().strftime("%d/%m/%Y %H:%M"),
    }

    # Renderizar usando el template dedicado
    html_content = render_template(
        "refinancing/reporte_refinanciamiento_pdf.html", **context
    )

    # Generar nombre de archivo
    fecha = datetime.now().strftime("%Y%m%d")
    filename = f"Comprobante_Refinanciamiento_{refinanciamiento_id}_{fecha}.pdf"

    # Retornar PDF
    return render_pdf(HTML(string=html_content), download_filename=filename)


@bp.route("/deshacer/<int:refinanciamiento_id>", methods=["POST"])
@login_required
def refinanciamiento_deshacer(refinanciamiento_id: int):
    """Deshace un refinanciamiento."""
    svc = get_consolidation_service()
    log_repo = get_log_repository()

    try:
        resultado = svc.deshacer_refinanciamiento(refinanciamiento_id)

        if "error" in resultado:
            flash(f"Error: {resultado['error']}", "danger")
        else:
            flash(
                f"Refinanciamiento deshecho exitosamente. Préstamo original #{resultado['prestamo_original_id']} reactivado.",  # noqa: E501
                "success",
            )

            log_repo.registrar(
                "Deshacer refinanciamiento",
                f"ID: {refinanciamiento_id}",
                {
                    "operacion": "DESHACER",
                    "refinanciamiento_id": refinanciamiento_id,
                    "prestamo_original_id": resultado["prestamo_original_id"],
                    "nuevo_prestamo_id": resultado["nuevo_prestamo_id"],
                    "cliente": resultado["cliente"],
                },
            )

    except Exception as e:
        flash(f"Error: {str(e)}", "danger")

    return redirect(url_for("refinancing.refinanciamiento_historial"))
