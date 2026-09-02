# -*- coding: utf-8 -*-
"""
Payments Blueprint - Gestión de Abonos y Pagos
=============================================
Rutas para registro, visualización y anulación de pagos/abonos.

Actualizado para usar la nueva arquitectura modular de repositorios y servicios.
"""

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
)
from datetime import date, datetime

# Importar utilidades, validadores y seguridad
from app.infrastructure.security.auth import login_required
from app.infrastructure.security.middleware import rate_limit_api, rate_limit_forms
from app.domain.validators import PaymentValidator
from app.infrastructure.logging.logger import logger
from app.services.audit_manager import LogManager

# =============================================================================
# NUEVOS MÓDULOS (Arquitectura Refactorizada)
# =============================================================================
from app.infrastructure.database.repositories import (
    get_payment_repository,
    get_loan_repository,
)
from app.domain.services import get_financial_service

# Fin de Módulos (Arquitectura Refactorizada)

# Crear blueprint
bp = Blueprint("payments", __name__)

# =============================================================================
# RUTAS DEL BLUEPRINT
# =============================================================================


@bp.route("/abonar", methods=["GET", "POST"])
@login_required
def abonar():
    """Gestiona el registro de abonos a préstamos."""
    financial_svc = get_financial_service()

    if request.method == "POST":
        try:
            # Validar ID de préstamo
            prestamo_id = _parse_prestamo_id(request.form.get("prestamo_id"))

            # Validar monto
            monto_raw = request.form.get("monto")
            monto_result = PaymentValidator.validate_payment_amount(monto_raw)
            if not monto_result.is_valid:
                flash(monto_result.error_message, "danger")
                return redirect(url_for("payments.abonar"))

            monto = monto_result.value
            nombre_cliente = _obtener_nombre_cliente(prestamo_id)

            fecha_str = request.form.get("fecha")
            fecha = (
                datetime.strptime(fecha_str, "%Y-%m-%d").date()
                if fecha_str
                else date.today()
            )

            # NUEVO: Usar FinancialService para registro centralizado
            abono_id = financial_svc.registrar_abono(
                prestamo_id=prestamo_id,
                monto=monto,
                fecha=fecha,
                observaciones=request.form.get("observaciones", ""),
            )

            audit_data = request.form.to_dict(flat=True)
            audit_data["tipo"] = "total"
            audit_data["aplicacion"] = "automatica"
            try:
                LogManager.log_abono(
                    abono_id,
                    prestamo_id,
                    nombre_cliente,
                    float(monto),
                    audit_data,
                )
                logger.log_business_event(
                    "abono_registrado",
                    "abono",
                    entity_id=abono_id,
                    prestamo_id=prestamo_id,
                    cliente=nombre_cliente,
                    monto=float(monto),
                    aplicacion="automatica",
                )
            except Exception as audit_error:
                logger.error(
                    "Abono registrado, pero falló su auditoría",
                    {"abono_id": abono_id, "error": str(audit_error)},
                    exc_info=True,
                )

            try:
                from app.services.cache_service import (
                    invalidate_dashboard_cache,
                    invalidate_loan_cache,
                )

                invalidate_dashboard_cache()
                invalidate_loan_cache(prestamo_id)
            except Exception as cache_error:
                logger.error(
                    "Abono registrado, pero falló la invalidación de caché",
                    {"abono_id": abono_id, "error": str(cache_error)},
                    exc_info=True,
                )

            flash("Abono registrado correctamente", "success")
            return redirect(url_for("dashboard.index"))

        except ValueError as e:
            flash(f"Error de validación: {str(e)}", "danger")
        except Exception as e:
            logger.error("Error al registrar abono", {"error": str(e)}, exc_info=True)
            flash("No se pudo registrar el abono. Intente nuevamente.", "danger")

    # GET: Listar préstamos activos para el select
    prestamos_activos = _obtener_prestamos_activos_con_saldo()
    prestamo_seleccionado = request.args.get("prestamo_id", type=int)
    return render_template(
        "payments/abonar.html",
        prestamos=prestamos_activos,
        fecha_actual=date.today().strftime("%Y-%m-%d"),
        prestamo_seleccionado=prestamo_seleccionado,
    )


@bp.route("/abonar/previsualizar", methods=["POST"])
@login_required
@rate_limit_api(max_requests=120, window_minutes=15)
def previsualizar_abono():
    """Devuelve el desglose automático de un abono antes de registrarlo."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"success": False, "error": "Datos requeridos"}, 400

    try:
        prestamo_id = _parse_prestamo_id(data.get("prestamo_id"))
        monto_result = PaymentValidator.validate_payment_amount(data.get("monto"))
        if not monto_result.is_valid:
            raise ValueError(monto_result.error_message)

        fecha_str = data.get("fecha")
        if not fecha_str:
            raise ValueError("La fecha del abono es requerida")
        fecha_abono = datetime.strptime(fecha_str, "%Y-%m-%d").date()

        preview = get_financial_service().previsualizar_abono(
            prestamo_id=prestamo_id,
            monto=monto_result.value,
            fecha=fecha_abono,
        )
        return {
            "success": True,
            "preview": {clave: float(valor) for clave, valor in preview.items()},
        }
    except ValueError as exc:
        return {"success": False, "error": str(exc)}, 400


@bp.route("/eliminar_abono/<int:abono_id>", methods=["POST"])
@login_required
def eliminar_abono_pago(abono_id: int):
    """Anula un abono registrado (histórico)."""
    payment_repo = get_payment_repository()
    loan_repo = get_loan_repository()
    financial_svc = get_financial_service()

    # Import local para mantener limpias las dependencias
    from app.infrastructure.database.repositories import get_log_repository

    log_repo = get_log_repository()

    try:
        abono = payment_repo.get_by_id(abono_id)
        if not abono:
            flash("No se encontró información del abono", "danger")
            from app.utils.helpers import is_safe_url

            referrer = request.referrer
            # noqa: E501  # nosemgrep: python.flask.security.audit.redirect-to-variable.redirect-to-variable, python.flask.security.audit.open-redirect.open-redirect
            return redirect(
                referrer if is_safe_url(referrer) else url_for("dashboard.index")
            )

        prestamo_id = abono.prestamo_id
        prestamo = loan_repo.get_by_id(prestamo_id)

        if financial_svc.eliminar_abono(abono_id):
            if prestamo:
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
        logger.error("Error eliminando abono", {"error": str(e)}, exc_info=True)
        flash("No se pudo eliminar el abono. Use una reversión autorizada.", "danger")

    # Validar referrer para prevenir Open Redirect
    from app.utils.helpers import is_safe_url

    referrer = request.referrer
    # noqa: E501  # nosemgrep: python.flask.security.audit.redirect-to-variable.redirect-to-variable, python.flask.security.audit.open-redirect.open-redirect
    return redirect(referrer if is_safe_url(referrer) else url_for("dashboard.index"))


@bp.route("/registrar_abono", methods=["POST"])
@login_required
@rate_limit_forms(max_requests=30, window_minutes=10)
def registrar_abono_api():
    """Endpoint simplificado para registro rápido (ej. desde calendario)."""
    financial_svc = get_financial_service()
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"success": False, "error": "Datos requeridos"}, 400

        p_id = _parse_prestamo_id(data.get("prestamo_id"))
        from decimal import Decimal

        monto = Decimal(str(data.get("monto", 0)))

        abono_id = financial_svc.registrar_abono(
            prestamo_id=p_id,
            monto=monto,
            fecha=date.today(),
        )

        if abono_id:
            return {"success": True, "abono_id": abono_id}
        return {"success": False, "error": "No se pudo registrar"}, 500
    except ValueError as e:
        return {"success": False, "error": str(e)}, 400
    except Exception as e:
        logger.error("Error en registro rápido de abono", {"error": str(e)})
        return {"success": False, "error": "No se pudo registrar el abono"}, 500


# =============================================================================
# FUNCIONES AUXILIARES
# =============================================================================


def _parse_prestamo_id(value) -> int:
    """Valida un ID entero positivo sin truncar valores decimales."""
    try:
        prestamo_id = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("ID de préstamo inválido") from exc
    if prestamo_id <= 0:
        raise ValueError("ID de préstamo inválido")
    return prestamo_id


def _obtener_nombre_cliente(prestamo_id: int) -> str:
    """Obtiene el nombre del cliente de un préstamo usando el repositorio."""
    loan_repo = get_loan_repository()
    loan = loan_repo.get_by_id(prestamo_id)
    return loan.nombre_cliente if loan else ""


def _obtener_prestamos_activos_con_saldo():
    """Lista préstamos con saldo > 0 usando servicios y repositorios."""
    loan_repo = get_loan_repository()
    financial_svc = get_financial_service()

    todos = loan_repo.get_active_loans()
    saldos_lote = financial_svc.calcular_saldo_lote([prestamo.id for prestamo in todos])
    activos = []

    for p in todos:
        saldo_info = saldos_lote.get(p.id)
        if not saldo_info:
            continue
        if saldo_info.total > 0:
            activos.append((p.id, p.nombre_cliente, float(saldo_info.total)))

    return activos
