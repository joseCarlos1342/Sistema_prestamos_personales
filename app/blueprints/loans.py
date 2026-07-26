# -*- coding: utf-8 -*-
"""
Loans Blueprint - Gestión de Préstamos
=======================================
Rutas para creación, edición, eliminación e historial de créditos.

Actualizado para usar la nueva arquitectura modular.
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

# Importar utilidades, validadores y seguridad
from app.infrastructure.security.auth import login_required
from app.infrastructure.security.middleware import (
    rate_limit_forms,
    validate_csrf_token,
)
from app.domain.validators import (
    validate_form,
    LoanValidator,
    InputValidator,
)
from app.infrastructure.logging.logger import logger
from app.utils.safe_math import SafeMath

# =============================================================================
# MÓDULOS (Arquitectura Refactorizada)
# =============================================================================
from app.infrastructure.database.repositories import (
    get_loan_repository,
    get_payment_repository,
    get_log_repository,
)
from app.domain.services import get_financial_service
from decimal import Decimal

# Crear blueprint
bp = Blueprint("loans", __name__)

# =============================================================================
# RUTAS DEL BLUEPRINT
# =============================================================================


@bp.route("/nuevo", methods=["GET", "POST"])
@login_required
@rate_limit_forms(max_requests=15, window_minutes=10)
@validate_form(
    {
        "nombre": "nombre",
        "monto": "monto",
        "interes": "interes",
        "fecha": "fecha",
        "frecuencia": "frecuencia",
    }
)
def nuevo_prestamo(validated_data=None):
    """Gestión del registro de nuevos préstamos con validación robusta."""
    if request.method == "POST" and validated_data:
        try:
            loan_repo = get_loan_repository()

            # Validar cuotas
            cuotas_raw = request.form.get("cuotas", "")
            cuotas_result = LoanValidator.validate_installments(cuotas_raw)
            if not cuotas_result.is_valid:
                flash(cuotas_result.error_message, "danger")
                return render_template(
                    "loans/nuevo.html",
                    fecha_actual=date.today().strftime("%Y-%m-%d"),
                )

            cuotas = cuotas_result.value

            # Validar monto y tasa
            monto_result = LoanValidator.validate_loan_amount(validated_data["monto"])
            interes_result = LoanValidator.validate_interest_rate(
                validated_data["interes"]
            )

            if not monto_result.is_valid or not interes_result.is_valid:
                flash(
                    monto_result.error_message or interes_result.error_message,
                    "danger",
                )
                return render_template(
                    "loans/nuevo.html",
                    fecha_actual=date.today().strftime("%Y-%m-%d"),
                )

            monto = monto_result.value
            interes = SafeMath.safe_divide(interes_result.value, 100, default=0.0)

            fecha_vencimiento = request.form.get("fecha_vencimiento")
            if fecha_vencimiento and not fecha_vencimiento.strip():
                fecha_vencimiento = None

            # NUEVO: Usar repositorio con datos validados y sanitizados
            prestamo_id = loan_repo.create_loan(
                nombre_cliente=validated_data["nombre"],
                monto=float(monto),
                interes=float(interes),
                fecha=validated_data["fecha"],
                observaciones=request.form.get(
                    "observaciones", ""
                ).strip(),  # Observaciones sanitizadas manualmente si no están en validador  # noqa: E501
                cuotas=cuotas,
                frecuencia_pago=validated_data["frecuencia"],
                fecha_vencimiento=fecha_vencimiento,
            )

            # Log y limpieza
            from app.services.audit_manager import LogManager

            LogManager.log_prestamo(prestamo_id, request.form, cuotas)

            logger.log_business_event(
                "prestamo_creado",
                "prestamo",
                entity_id=prestamo_id,
                cliente=request.form["nombre"],
                monto=monto,
            )

            from app.services.cache_service import (
                invalidate_dashboard_cache,
                invalidate_loan_cache,
            )

            invalidate_dashboard_cache()
            invalidate_loan_cache(prestamo_id)

            flash("Préstamo registrado correctamente", "success")
            return redirect(url_for("dashboard.index"))

        except Exception as e:
            logger.error(
                "Error al registrar préstamo", {"error": str(e)}, exc_info=True
            )
            flash(f"Ocurrió un error: {e}", "danger")

    return render_template(
        "loans/nuevo.html", fecha_actual=date.today().strftime("%Y-%m-%d")
    )


@bp.route("/simulador", methods=["GET", "POST"])
@login_required
def simulador():
    """
    Simulador de préstamos con cálculo de cuotas.

    MIGRADO: Usa FinancialService para cálculos de amortización.
    """
    resultado = None
    detalle = None

    if request.method == "POST":
        try:
            from decimal import Decimal
            import re

            # Sanitizar valores monetarios (remover $, %, espacios, comas)
            def sanitize_currency(value: str) -> str:
                if not value:
                    return "0"
                # Remover símbolos de moneda, porcentaje, espacios (incluyendo \xa0),
                # comas
                cleaned = re.sub(r"[$%\s,\xa0]", "", str(value))
                return cleaned if cleaned else "0"

            monto_raw = request.form.get("monto", "0")
            interes_raw = request.form.get("interes", "0")

            monto = float(sanitize_currency(monto_raw))
            interes = float(sanitize_currency(interes_raw)) / 100  # Convertir a decimal
            cuotas = int(request.form.get("cuotas", 1))
            frecuencia = request.form.get("frecuencia", "mensual")

            if monto <= 0 or cuotas <= 0:
                resultado = {"error": "El monto y las cuotas deben ser mayores a 0"}
            else:
                # NUEVO: Usar FinancialService para cálculos
                financial = get_financial_service()

                # Calcular cuota fija
                monto_dec = Decimal(str(monto))
                tasa_dec = Decimal(str(interes))

                # Calcular cuota mensual/quincenal (Sistema Francés)
                cuota_calculada = financial.calcular_cuota_fija(
                    monto_dec, tasa_dec, cuotas, frecuencia
                )

                # Generar tabla de amortización (Sistema Francés para que coincida con
                # la cuota)
                # NOTA: Se cambia el sistema de amortización para que sea consistente
                # con la cuota fija mostrada
                tabla = financial.generar_tabla_amortizacion(
                    monto_dec,
                    tasa_dec,
                    cuotas,
                    date.today(),
                    frecuencia,
                    tipo="francesa",
                )

                # Calcular totales
                total_interes = sum(float(fila["interes"]) for fila in tabla)
                total_pagar = monto + total_interes

                frecuencia_texto = {
                    "mensual": "Mensual",
                    "quincenal": "Quincenal",
                }.get(frecuencia, frecuencia)

                resultado = {
                    "monto": monto,
                    "interes_mensual": interes * 100,
                    "cuotas": cuotas,
                    "frecuencia_texto": frecuencia_texto,
                    "total_interes": total_interes,
                    "total_pagar": total_pagar,
                    "cuota_aprox": float(cuota_calculada),
                }

                # Convertir tabla a formato de template
                detalle = [
                    {
                        "nro": fila["numero"],
                        "saldo_inicial": float(fila["saldo"]) + float(fila["capital"]),
                        "capital": float(fila["capital"]),
                        "interes": float(fila["interes"]),
                        "total": float(fila["cuota"]),
                        "saldo_final": float(fila["saldo"]),
                    }
                    for fila in tabla
                ]

        except ValueError as e:
            resultado = {"error": f"Error en los datos: {str(e)}"}
        except Exception as e:
            resultado = {"error": f"Error calculando: {str(e)}"}

    return render_template("loans/simulador.html", resultado=resultado, detalle=detalle)


@bp.route("/simulador/exportar-pdf", methods=["POST"])
@login_required
def exportar_simulacion_pdf():
    """
    Genera un PDF con el resultado de la simulación de préstamo.

    Usa Flask-WeasyPrint para una integración más limpia.
    """
    import re
    from datetime import datetime
    from flask_weasyprint import HTML, render_pdf

    try:
        # Sanitizar valores
        def sanitize_currency(value: str) -> str:
            if not value:
                return "0"
            cleaned = re.sub(r"[$%\s,\xa0]", "", str(value))
            return cleaned if cleaned else "0"

        # Obtener datos del formulario
        monto = float(sanitize_currency(request.form.get("monto", "0")))
        interes_raw = float(sanitize_currency(request.form.get("interes", "0")))
        interes = interes_raw / 100
        cuotas = int(request.form.get("cuotas", 1))
        frecuencia = request.form.get("frecuencia", "mensual")
        nombre_cliente = request.form.get("nombre_cliente", "").strip()

        if monto <= 0 or cuotas <= 0:
            flash("Datos de simulación inválidos", "danger")
            return redirect(url_for("loans.simulador"))

        # Calcular usando FinancialService
        financial = get_financial_service()
        monto_dec = Decimal(str(monto))
        tasa_dec = Decimal(str(interes))

        cuota_calculada = financial.calcular_cuota_fija(
            monto_dec, tasa_dec, cuotas, frecuencia
        )
        # Generar tabla para el PDF (Sistema Francés para consistencia)
        tabla = financial.generar_tabla_amortizacion(
            monto_dec,
            tasa_dec,
            cuotas,
            date.today(),
            frecuencia,
            tipo="francesa",
        )

        total_interes = sum(float(fila["interes"]) for fila in tabla)
        total_pagar = monto + total_interes

        frecuencias_texto = {"mensual": "Mensual", "quincenal": "Quincenal"}

        # Preparar detalle para el template
        detalle = [
            {
                "nro": fila["numero"],
                "saldo_inicial": float(fila["saldo"]) + float(fila["capital"]),
                "capital": float(fila["capital"]),
                "interes": float(fila["interes"]),
                "total": float(fila["cuota"]),
                "saldo_final": float(fila["saldo"]),
            }
            for fila in tabla
        ]

        # Renderizar HTML usando el template dedicado para PDF
        html = render_template(
            "loans/simulador_pdf.html",
            monto=monto,
            interes_mensual=interes_raw,
            cuotas=cuotas,
            frecuencia_texto=frecuencias_texto.get(frecuencia, "Mensual"),
            cuota_aprox=float(cuota_calculada),
            total_interes=total_interes,
            total_pagar=total_pagar,
            detalle=detalle,
            nombre_cliente=nombre_cliente,
            fecha_generacion=datetime.now().strftime("%d/%m/%Y %H:%M"),
        )

        # Nombre del archivo
        if nombre_cliente:
            filename = f"simulacion_{nombre_cliente.replace(' ', '_')}_{date.today().isoformat()}.pdf"  # noqa: E501
        else:
            filename = f"simulacion_prestamo_{date.today().isoformat()}.pdf"

        # Usar Flask-WeasyPrint para generar PDF
        return render_pdf(HTML(string=html), download_filename=filename)

    except Exception as e:
        logger.error(f"Error generando PDF de simulación: {e}")
        flash(f"Error generando PDF: {str(e)}", "danger")
        return redirect(url_for("loans.simulador"))


@bp.route("/editar/<int:prestamo_id>", methods=["GET", "POST"])
@login_required
def editar_prestamo(prestamo_id: int):
    """
    Edición de parámetros de préstamo existente.

    MIGRADO: Usa LoanRepository para obtener datos del préstamo.
    """
    # NUEVO: Usar repositorio en lugar de función legacy
    loan_repo = get_loan_repository()
    prestamo = loan_repo.get_by_id(prestamo_id)

    if not prestamo:
        flash("Préstamo no encontrado", "danger")
        return redirect(url_for("dashboard.index"))

    # Convertir entidad a tupla para compatibilidad con template (o ajustar template)
    prestamo_data = (
        prestamo.id,
        prestamo.nombre_cliente,
        float(prestamo.monto),
        float(prestamo.interes) * 100,  # Convertir a porcentaje para el form
        prestamo.fecha.isoformat() if prestamo.fecha else "",
        prestamo.cuotas,
        prestamo.observaciones,
        (prestamo.frecuencia_pago.value if prestamo.frecuencia_pago else "mensual"),
        (prestamo.fecha_vencimiento.isoformat() if prestamo.fecha_vencimiento else ""),
    )

    if request.method == "POST":
        try:
            from app.utils.helpers import safe_float

            nombre = InputValidator.sanitize_string(request.form.get("nombre", ""), 100)
            monto = safe_float(request.form.get("monto", 0))
            interes = safe_float(request.form.get("interes", 0)) / 100
            fecha = request.form.get("fecha")
            observaciones = InputValidator.sanitize_string(
                request.form.get("observaciones", ""), 500
            )

            # Validar que cuotas sea un entero válido
            try:
                cuotas_raw = request.form.get("cuotas", "").strip()
                cuotas = int(float(cuotas_raw)) if cuotas_raw else None
            except (ValueError, TypeError):
                cuotas = None

            frecuencia = request.form.get("frecuencia", "mensual")
            fecha_venc = request.form.get("fecha_vencimiento")

            if loan_repo.update_loan(
                loan_id=prestamo_id,
                nombre_cliente=nombre,
                monto=monto,
                interes=interes,
                fecha=fecha,
                observaciones=observaciones,
                cuotas=cuotas,
                frecuencia_pago=frecuencia,
                fecha_vencimiento=fecha_venc,
            ):
                # Verificar si el estado debe cambiar (ej: de pagado a activo si aumentó
                # el monto)
                from app.domain.services.financial import get_financial_service

                financial_svc = get_financial_service()
                if not financial_svc.esta_saldado(prestamo_id):
                    from app.domain.entities import EstadoPrestamo

                    loan_repo.update_status(prestamo_id, EstadoPrestamo.ACTIVO)

                flash("Préstamo actualizado correctamente", "success")
                from app.services.cache_service import invalidate_loan_cache

                invalidate_loan_cache(prestamo_id)
                return redirect(url_for("dashboard.index"))
            else:
                flash(
                    "No se pudo encontrar el préstamo para actualizar",
                    "danger",
                )
        except Exception as e:
            flash(f"Error al actualizar préstamo: {e}", "danger")

    return render_template("loans/editar.html", prestamo=prestamo_data)


@bp.route("/historial/<int:prestamo_id>")
@login_required
def historial(prestamo_id: int):
    """Muestra el desglose de abonos y saldo de un préstamo."""
    loan_repo = get_loan_repository()
    payment_repo = get_payment_repository()
    financial_svc = get_financial_service()

    prestamo_entity = loan_repo.get_by_id(prestamo_id)
    if not prestamo_entity:
        flash("Préstamo no encontrado", "danger")
        return redirect(url_for("dashboard.index"))

    # Compatibilidad con template: convertir entidad a tupla
    prestamo = (
        prestamo_entity.id,
        prestamo_entity.nombre_cliente,
        float(prestamo_entity.monto),
        float(prestamo_entity.interes),
        prestamo_entity.fecha.isoformat() if prestamo_entity.fecha else "",
        prestamo_entity.observaciones,
        prestamo_entity.cuotas,
        (
            prestamo_entity.frecuencia_pago.value
            if prestamo_entity.frecuencia_pago
            else "mensual"
        ),
        (
            prestamo_entity.fecha_vencimiento.isoformat()
            if prestamo_entity.fecha_vencimiento
            else ""
        ),
        prestamo_entity.estado.value,
    )

    cliente = prestamo_entity.nombre_cliente
    monto = float(prestamo_entity.monto)
    cuotas = prestamo_entity.cuotas

    # Obtener abonos (convertir a formato legacy para template)
    abonos_entities = payment_repo.get_by_loan(prestamo_id)
    abonos = [
        (
            a.id,
            a.prestamo_id,
            float(a.monto),
            a.fecha.isoformat(),
            a.observaciones,
            a.tipo.value if a.tipo else "capital",
            float(a.monto_capital or 0),
            float(a.monto_interes or 0),
        )
        for a in abonos_entities
    ]

    saldo_info = financial_svc.calcular_saldo_pendiente(prestamo_id)
    # Valor numérico para compatibilidad con template
    saldo_pendiente = float(saldo_info.total)

    # Detalle adicional si el template lo requiere en el futuro
    saldo_detalle = {
        "capital_pendiente": float(saldo_info.capital_pendiente),
        "interes_corriente_pendiente": float(saldo_info.interes_corriente),
        "total": float(saldo_info.total),
    }

    condonaciones = loan_repo.get_condonations(prestamo_id)
    condonaciones_activas = {
        "interes_corriente_condonado": float(condonaciones.get("interes_corriente", 0)),
        "capital_condonado": float(condonaciones.get("capital", 0)),
        "interes_mora_condonado": float(condonaciones.get("interes_mora", 0)),
    }

    return render_template(
        "loans/historial.html",
        abonos=abonos,
        prestamo=prestamo,
        cliente=cliente,
        monto=monto,
        cuotas=cuotas,
        saldo_pendiente=saldo_pendiente,
        saldo_detalle=saldo_detalle,
        condonaciones_activas=condonaciones_activas,
        prestamo_id=prestamo_id,
    )


@bp.route("/eliminar/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def eliminar_prestamo(prestamo_id: int):
    """Elimina un préstamo y sus abonos asociados."""
    loan_repo = get_loan_repository()
    try:
        if loan_repo.delete_with_related(prestamo_id):
            logger.log_business_event(
                "prestamo_eliminado", "prestamo", entity_id=prestamo_id
            )
            flash("Préstamo eliminado exitosamente", "success")
        else:
            flash("No se pudo eliminar el préstamo", "danger")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "danger")

    return redirect(url_for("dashboard.index"))


@bp.route("/eliminar_abono/<int:abono_id>/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def eliminar_abono_route(abono_id: int, prestamo_id: int):
    """Elimina un abono específico de un préstamo."""
    payment_repo = get_payment_repository()
    loan_repo = get_loan_repository()
    log_repo = get_log_repository()

    try:
        abono = payment_repo.get_by_id(abono_id)
        prestamo = loan_repo.get_by_id(prestamo_id)

        if not abono or not prestamo:
            flash("No se encontró información del abono o préstamo", "danger")
            return redirect(url_for("loans.historial", prestamo_id=prestamo_id))

        financial_svc = get_financial_service()
        if financial_svc.eliminar_abono(abono_id):
            log_repo.registrar(
                "Eliminación de abono",
                f"Cliente: {prestamo.nombre_cliente}, Préstamo ID: {prestamo_id}, Monto: ${abono.monto:,.2f}",  # noqa: E501
                {
                    "abono_id": abono_id,
                    "prestamo_id": prestamo_id,
                    "monto": float(abono.monto),
                },
            )
            flash("Abono eliminado correctamente", "success")
        else:
            flash("No se pudo eliminar el abono", "danger")
    except Exception as e:
        flash(f"Error al eliminar abono: {e}", "danger")

    return redirect(url_for("loans.historial", prestamo_id=prestamo_id))


@bp.route("/condonar_interes/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def condonar_interes_corriente_route(prestamo_id: int):
    """Condona los intereses corrientes de un préstamo."""
    financial_svc = get_financial_service()
    loan_repo = get_loan_repository()
    log_repo = get_log_repository()

    try:
        prestamo = loan_repo.get_by_id(prestamo_id)
        if not prestamo:
            flash("No se encontró información del préstamo", "danger")
            return redirect(url_for("loans.historial", prestamo_id=prestamo_id))

        monto_str = request.form.get("monto_condonar", "").strip()
        monto = Decimal(monto_str) if monto_str else None
        monto_condonado = monto
        if monto_condonado is None:
            monto_condonado = financial_svc.calcular_saldo_pendiente(
                prestamo_id
            ).interes_corriente

        if financial_svc.condonar_interes(prestamo_id, monto):
            log_repo.registrar(
                "Condonación de intereses corrientes",
                f"Cliente: {prestamo.nombre_cliente}, ID: {prestamo_id}",
                {
                    "prestamo_id": prestamo_id,
                    "monto_condonado": float(monto_condonado or 0),
                },
            )
            flash("Intereses condonados exitosamente", "success")
        else:
            flash(
                "Error al condonar intereses o no hay saldo pendiente",
                "danger",
            )
    except Exception as e:
        flash(f"Error: {e}", "danger")

    return redirect(url_for("loans.historial", prestamo_id=prestamo_id))


@bp.route("/condonar_capital/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def condonar_capital_route(prestamo_id: int):
    """Condona el capital pendiente de un préstamo."""
    financial_svc = get_financial_service()
    loan_repo = get_loan_repository()
    log_repo = get_log_repository()

    try:
        prestamo = loan_repo.get_by_id(prestamo_id)
        if not prestamo:
            flash("No se encontró información del préstamo", "danger")
            return redirect(url_for("loans.historial", prestamo_id=prestamo_id))

        monto_str = request.form.get("monto_condonar_capital", "").strip()
        monto = Decimal(monto_str) if monto_str else None

        if financial_svc.condonar_capital(prestamo_id, monto):
            log_repo.registrar(
                "Condonación de capital",
                f"Cliente: {prestamo.nombre_cliente}, ID: {prestamo_id}",
                {
                    "prestamo_id": prestamo_id,
                    "monto_condonado": float(monto or 0),
                },
            )
            flash("Capital condonado exitosamente", "success")
        else:
            flash("Error al condonar capital o no hay saldo pendiente", "danger")
    except Exception as e:
        flash(f"Error: {e}", "danger")

    return redirect(url_for("loans.historial", prestamo_id=prestamo_id))


@bp.route("/eliminar_condonacion_corriente/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def eliminar_condonacion_corriente_route(prestamo_id: int):
    """Elimina la condonación de intereses corrientes de un préstamo."""
    financial_svc = get_financial_service()
    loan_repo = get_loan_repository()
    log_repo = get_log_repository()

    try:
        prestamo = loan_repo.get_by_id(prestamo_id)
        if financial_svc.eliminar_condonaciones(prestamo_id, tipo="interes"):
            log_repo.registrar(
                "Restauración de intereses",
                f"Cliente: {prestamo.nombre_cliente}, ID: {prestamo_id}",
            )
            flash("Condonación de intereses eliminada", "success")
        else:
            flash("Error al eliminar condonación", "danger")
    except Exception as e:
        flash(f"Error: {e}", "danger")

    return redirect(url_for("loans.historial", prestamo_id=prestamo_id))


@bp.route("/eliminar_condonacion_capital/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def eliminar_condonacion_capital_route(prestamo_id: int):
    """Elimina la condonación de capital de un préstamo."""
    financial_svc = get_financial_service()
    loan_repo = get_loan_repository()
    log_repo = get_log_repository()

    try:
        prestamo = loan_repo.get_by_id(prestamo_id)
        if financial_svc.eliminar_condonaciones(prestamo_id, tipo="capital"):
            log_repo.registrar(
                "Restauración de capital",
                f"Cliente: {prestamo.nombre_cliente}, ID: {prestamo_id}",
            )
            flash("Condonación de capital eliminada", "success")
        else:
            flash("Error al eliminar condonación", "danger")
    except Exception as e:
        flash(f"Error: {e}", "danger")

    return redirect(url_for("loans.historial", prestamo_id=prestamo_id))


# Fin del Blueprint
