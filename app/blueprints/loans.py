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
    session,
)
from datetime import date
import re

# Importar utilidades, validadores y seguridad
from app.infrastructure.security.auth import login_required
from app.infrastructure.security.permissions import (
    Permission,
    has_permission,
    initialize_session_permissions,
)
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
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict

# Crear blueprint
bp = Blueprint("loans", __name__)

# =============================================================================
# RUTAS DEL BLUEPRINT
# =============================================================================


def _normalizar_numero_simulacion(value: Any, es_monto: bool = False) -> Decimal:
    """Convierte números monetarios o porcentajes escritos con formato local."""
    if value is None:
        raise ValueError("El valor es requerido")

    cleaned = re.sub(r"[$%\s\xa0]", "", str(value))
    if not cleaned:
        raise ValueError("El valor es requerido")

    # La interfaz usa punto para miles y coma para decimales. También acepta
    # el formato internacional con punto decimal.
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    elif cleaned.count(".") > 1:
        cleaned = cleaned.replace(".", "")
    elif es_monto and re.fullmatch(r"\d+\.\d{3}", cleaned):
        # Un monto escrito como 1.000 usa el punto como separador de miles.
        cleaned = cleaned.replace(".", "")

    try:
        number = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("El valor debe ser numérico") from exc

    if not number.is_finite():
        raise ValueError("El valor debe ser finito")
    return number


def _calcular_simulacion(
    monto_raw: Any,
    interes_raw: Any,
    cuotas_raw: Any,
    frecuencia_raw: Any,
) -> Dict[str, Any]:
    """Calcula el simulador con capital constante e interés sobre saldo."""
    monto = _normalizar_numero_simulacion(monto_raw, es_monto=True).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    interes_porcentaje = _normalizar_numero_simulacion(interes_raw)

    try:
        cuotas_decimal = _normalizar_numero_simulacion(cuotas_raw)
        if cuotas_decimal != cuotas_decimal.to_integral_value():
            raise ValueError("El número de cuotas debe ser entero")
        cuotas = int(cuotas_decimal)
    except (TypeError, ValueError, InvalidOperation) as exc:
        raise ValueError("El número de cuotas debe ser entero") from exc

    frecuencia = (frecuencia_raw or "mensual").strip().lower()
    if monto <= 0:
        raise ValueError("El monto y las cuotas deben ser mayores a 0")
    if interes_porcentaje < 0 or interes_porcentaje > 100:
        raise ValueError("La tasa de interés debe estar entre 0% y 100%")
    if cuotas <= 0 or cuotas > 360:
        raise ValueError("El número de cuotas debe estar entre 1 y 360")
    if frecuencia not in ("mensual", "quincenal"):
        raise ValueError("La frecuencia debe ser mensual o quincenal")

    financial = get_financial_service()
    tasa = interes_porcentaje / Decimal("100")
    tabla = financial.generar_tabla_amortizacion(
        monto,
        tasa,
        cuotas,
        date.today(),
        frecuencia,
        tipo="linear",
    )

    detalle = []
    for fila in tabla:
        capital = Decimal(str(fila["capital"])).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        interes = Decimal(str(fila["interes"])).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        saldo_final = Decimal(str(fila["saldo"])).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        detalle.append(
            {
                "nro": fila["numero"],
                "saldo_inicial": saldo_final + capital,
                "capital": capital,
                "interes": interes,
                "total": capital + interes,
                "saldo_final": saldo_final,
            }
        )

    total_interes = sum(
        (fila["interes"] for fila in detalle), Decimal("0.00")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total_pagar = (monto + total_interes).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    cuota_inicial = detalle[0]["total"] if detalle else Decimal("0.00")

    return {
        "monto": monto,
        "interes_mensual": interes_porcentaje,
        "cuotas": cuotas,
        "frecuencia": frecuencia,
        "frecuencia_texto": {
            "mensual": "Mensual",
            "quincenal": "Quincenal",
        }[frecuencia],
        "cuota_inicial": cuota_inicial,
        "total_interes": total_interes,
        "total_pagar": total_pagar,
        "detalle": detalle,
    }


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
            simulacion = _calcular_simulacion(
                request.form.get("monto"),
                request.form.get("interes"),
                request.form.get("cuotas"),
                request.form.get("frecuencia", "mensual"),
            )
            detalle = simulacion.pop("detalle")
            resultado = simulacion

        except (ValueError, InvalidOperation) as e:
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
    from datetime import datetime
    from flask_weasyprint import HTML, render_pdf

    try:
        simulacion = _calcular_simulacion(
            request.form.get("monto"),
            request.form.get("interes"),
            request.form.get("cuotas"),
            request.form.get("frecuencia", "mensual"),
        )
        monto = simulacion["monto"]
        interes_raw = simulacion["interes_mensual"]
        cuotas = simulacion["cuotas"]
        nombre_cliente = request.form.get("nombre_cliente", "").strip()

        # Renderizar HTML usando el template dedicado para PDF
        html = render_template(
            "loans/simulador_pdf.html",
            monto=monto,
            interes_mensual=interes_raw,
            cuotas=cuotas,
            frecuencia_texto=simulacion["frecuencia_texto"],
            cuota_inicial=simulacion["cuota_inicial"],
            total_interes=simulacion["total_interes"],
            total_pagar=simulacion["total_pagar"],
            detalle=simulacion["detalle"],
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

            # Validar que cuotas sea un entero válido sin truncar fracciones.
            cuotas_raw = request.form.get("cuotas", "").strip()
            if cuotas_raw:
                cuotas_decimal = _normalizar_numero_simulacion(cuotas_raw)
                if cuotas_decimal == 0:
                    cuotas = None
                elif (
                    cuotas_decimal < 0
                    or cuotas_decimal > 360
                    or cuotas_decimal != cuotas_decimal.to_integral_value()
                ):
                    raise ValueError(
                        "El número de cuotas debe ser un entero entre 1 y 360"
                    )
                else:
                    cuotas = int(cuotas_decimal)
            else:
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
    except ValueError as e:
        flash(str(e), "danger")
    except Exception as e:
        logger.error("Error eliminando préstamo", {"error": str(e)}, exc_info=True)
        flash(
            "No se pudo eliminar el préstamo. Revise su estado e historial.",
            "danger",
        )

    return redirect(url_for("dashboard.index"))


@bp.route("/anular/<int:prestamo_id>", methods=["POST"])
@login_required
@rate_limit_forms(max_requests=10, window_minutes=10)
@validate_csrf_token
def anular_prestamo(prestamo_id: int):
    """Anula un préstamo y conserva todos sus registros financieros."""
    if "permissions" not in session:
        initialize_session_permissions(str(session.get("username", "")))
    if not has_permission(Permission.DELETE_LOAN):
        flash("No tiene permisos para anular préstamos", "danger")
        return redirect(url_for("dashboard.index"))

    reason = request.form.get("motivo", "").strip()
    if not reason:
        flash("Debe indicar el motivo de anulación", "danger")
        return redirect(url_for("dashboard.index"))

    try:
        loan_repo = get_loan_repository()
        actor = str(session.get("username", "sistema"))
        if loan_repo.annul_loan(prestamo_id, reason, actor):
            try:
                from app.services.cache_service import (
                    invalidate_dashboard_cache,
                    invalidate_loan_cache,
                )

                invalidate_dashboard_cache()
                invalidate_loan_cache(prestamo_id)
            except Exception as cache_error:
                logger.warning(
                    "Préstamo anulado, pero no se invalidó el caché: %s",
                    cache_error,
                )

            try:
                logger.log_business_event(
                    "prestamo_anulado",
                    "prestamo",
                    entity_id=prestamo_id,
                    actor=actor,
                    motivo=reason,
                )
            except Exception as log_error:
                logger.warning(
                    "Préstamo anulado, pero falló el log operativo: %s", log_error
                )
            flash("Préstamo anulado; su historial se conservó correctamente", "success")
        else:
            flash("No se encontró el préstamo para anular", "danger")
    except ValueError as exc:
        flash(str(exc), "danger")
    except Exception as exc:
        logger.error("Error anulando préstamo", {"error": str(exc)}, exc_info=True)
        flash(
            "No se pudo anular el préstamo. Revise el estado e inténtelo de nuevo.",
            "danger",
        )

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
