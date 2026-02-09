# utils.py

"""
Módulo de utilidades para funciones comunes usadas en múltiples lugares de la aplicación.

Este módulo proporciona funciones de utilidad que son usadas a través de la aplicación:

- Cálculos de fechas para préstamos
- Formateo de moneda y valores
- Generación de colores para gráficos
- Funciones auxiliares de presentación

Versión optimizada: Eliminadas funciones duplicadas y no utilizadas.
"""

from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
from typing import Union
from urllib.parse import urlparse, urljoin


def is_safe_url(target: str) -> bool:
    """
    Valida que la URL de destino sea segura (mismo host).
    
    Previene ataques de Open Redirect validando que la URL
    de redirección pertenezca al mismo dominio de la aplicación.
    
    Args:
        target: URL a validar
        
    Returns:
        True si la URL es segura (interna), False en caso contrario
    """
    if not target:
        return False
    
    # Importar request aquí para evitar import circular
    from flask import request
    
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ('http', 'https') and ref_url.netloc == test_url.netloc


def calcular_proxima_fecha_pago(ultima_fecha: date, frecuencia: str) -> date:
    """
    Calcula la próxima fecha de pago según la frecuencia establecida.

    Args:
        ultima_fecha: Fecha de referencia desde la cual calcular
        frecuencia: Tipo de frecuencia (mensual, quincenal, 20dias)

    Returns:
        Fecha del próximo pago
    """
    frecuencia = (frecuencia or "mensual").lower().replace(" ", "")

    if frecuencia == "mensual":
        return ultima_fecha + relativedelta(months=1)
    elif frecuencia == "quincenal":
        return ultima_fecha + timedelta(days=15)
    else:
        # Por defecto, mensual
        return ultima_fecha + relativedelta(months=1)


def hash_color(value: str) -> str:
    """
    Genera un color hexadecimal basado en un hash del valor proporcionado.
    Útil para asignar colores consistentes a valores específicos en gráficos.

    Args:
        value: Cadena de texto para generar el color

    Returns:
        Código de color hexadecimal (#RRGGBB)
    """
    hash_value = abs(hash(value)) % 0xFFFFFF
    return f"#{hash_value:06x}"


def formatear_moneda(valor: Union[float, int]) -> str:
    """
    Formatea un valor numérico como moneda.

    Args:
        valor: Valor a formatear

    Returns:
        Cadena formateada con separador de miles y dos decimales
    """
    return "${:,.2f}".format(valor)


def safe_float(value: Union[str, float, int], default: float = 0.0) -> float:
    """
    Convierte un valor a float de forma segura, evitando NaN e Infinity.
    
    Protege contra vulnerabilidades de inyección de NaN donde un atacante
    podría enviar "NaN" o "Inf" para corromper cálculos.
    
    Args:
        value: Valor a convertir
        default: Valor por defecto si falla la conversión o es inválido
        
    Returns:
        Float validado
    """
    try:
        result = float(value)
        # Rechazar NaN, Infinity, -Infinity
        if result != result or result == float('inf') or result == float('-inf'):
            return default
        return result
    except (ValueError, TypeError):
        return default
