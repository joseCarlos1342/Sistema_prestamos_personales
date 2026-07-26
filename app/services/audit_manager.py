# -*- coding: utf-8 -*-
"""
Audit Manager - Registro de eventos de auditoría
==============================================
"""

from typing import Dict, Optional
from app.infrastructure.database.repositories import get_log_repository
from app.utils.helpers import formatear_moneda
from app.utils.safe_math import SafeMath


class LogManager:
    """Sistema centralizado de logging para auditoría."""

    @staticmethod
    def log_prestamo(prestamo_id: int, form_data: Dict, cuotas: Optional[int]) -> None:
        from app.domain.validators import safe_float_conversion

        monto = safe_float_conversion(form_data.get("monto"))
        interes = safe_float_conversion(form_data.get("interes"))
        monto_formateado = formatear_moneda(monto)

        log_repo = get_log_repository()
        log_repo.registrar(
            "Registro de préstamo",
            f"Cliente: {form_data.get('nombre', '')}, Monto: {monto_formateado}, "
            + f"Interés: {interes}%, Fecha: {form_data.get('fecha', '')}, "
            + f"Cuotas: {cuotas or 1}, Frecuencia: {form_data.get('frecuencia', 'mensual')}",  # noqa: E501
            {
                "prestamo_id": prestamo_id,
                "cliente": form_data.get("nombre", ""),
                "monto": monto,
                "interes": SafeMath.safe_divide(interes, 100, default=0.0),
                "fecha": form_data.get("fecha", ""),
                "observaciones": form_data.get("observaciones", ""),
                "cuotas": cuotas,
                "frecuencia": form_data.get("frecuencia", "mensual"),
            },
        )

    @staticmethod
    def log_abono(
        abono_id: int,
        prestamo_id: int,
        cliente: str,
        monto: float,
        form_data: Dict,
    ) -> None:
        monto_formateado = formatear_moneda(monto)
        log_repo = get_log_repository()
        log_repo.registrar(
            "Registro de abono",
            f"ID Préstamo: {prestamo_id}, Cliente: {cliente}, Monto: {monto_formateado}, "  # noqa: E501
            + f"Tipo: {form_data.get('tipo', 'capital')}, Fecha: {form_data.get('fecha', '')}",  # noqa: E501
            {
                "abono_id": abono_id,
                "prestamo_id": prestamo_id,
                "cliente": cliente,
                "monto": monto,
                "tipo": form_data.get("tipo", "capital"),
                "fecha": form_data.get("fecha", ""),
                "observaciones": form_data.get("observaciones", ""),
            },
        )
