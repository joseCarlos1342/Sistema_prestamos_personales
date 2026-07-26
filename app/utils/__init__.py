# -*- coding: utf-8 -*-
"""
Utils - Utilidades Transversales
================================
Helpers generales y funciones matemáticas seguras.
"""

from app.utils.safe_math import SafeMath, FinancialCalculator
from app.utils.helpers import (
    calcular_proxima_fecha_pago,
    hash_color,
    formatear_moneda,
)

__all__ = [
    "SafeMath",
    "FinancialCalculator",
    "calcular_proxima_fecha_pago",
    "hash_color",
    "formatear_moneda",
]
