# -*- coding: utf-8 -*-
"""
Módulo de Compatibilidad
========================

Proporciona funciones wrapper que conectan las funciones legacy de db.py
con los nuevos repositorios y servicios de dominio.

Este módulo facilita la migración gradual sin romper el código existente.

Uso:
    # En lugar de importar desde db:
    # from db import registrar_prestamo

    # Importar desde aquí:
    from app.infrastructure.database.compat import registrar_prestamo

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from typing import Dict, Any, Optional, List, Tuple
from decimal import Decimal
from datetime import date
import logging

from app.infrastructure.database.repositories import (
    get_loan_repository,
    get_payment_repository,
    get_client_repository,
    get_log_repository,
)
from app.domain.services import (
    get_financial_service,
    get_risk_service,
    get_statistics_service,
)

logger = logging.getLogger(__name__)


# =============================================================================
# WRAPPER FUNCTIONS - PRÉSTAMOS
# =============================================================================


def registrar_prestamo(
    nombre_cliente: str,
    monto: float,
    interes: float,
    fecha: str,
    observaciones: str,
    cuotas: Optional[int] = None,
    frecuencia_pago: str = "mensual",
    fecha_vencimiento: Optional[str] = None,
) -> int:
    """
    Registra un nuevo préstamo.
    Compatible con la función original de db.py.
    """
    repo = get_loan_repository()
    return repo.create_loan(
        nombre_cliente=nombre_cliente,
        monto=monto,
        interes=interes,
        fecha=fecha,
        observaciones=observaciones,
        cuotas=cuotas,
        frecuencia_pago=frecuencia_pago,
        fecha_vencimiento=fecha_vencimiento,
    )


def actualizar_prestamo(
    prestamo_id: int,
    nombre_cliente: str,
    monto: float,
    interes: float,
    fecha: str,
    observaciones: str,
    cuotas: Optional[int] = None,
    frecuencia_pago: str = "mensual",
    fecha_vencimiento: Optional[str] = None,
) -> bool:
    """
    Actualiza un préstamo existente.
    Compatible con la función original de db.py.
    """
    repo = get_loan_repository()
    return repo.update_loan(
        loan_id=prestamo_id,
        nombre_cliente=nombre_cliente,
        monto=monto,
        interes=interes,
        fecha=fecha,
        observaciones=observaciones,
        cuotas=cuotas,
        frecuencia_pago=frecuencia_pago,
        fecha_vencimiento=fecha_vencimiento,
    )


def obtener_prestamo(prestamo_id: int) -> Optional[Tuple]:
    """
    Obtiene los datos de un préstamo por su ID.
    Retorna tupla para compatibilidad con código existente.
    """
    repo = get_loan_repository()
    prestamo = repo.get_by_id(prestamo_id)

    if prestamo is None:
        return None

    # Convertir a tupla para compatibilidad
    return (
        prestamo.id,
        prestamo.nombre_cliente,
        float(prestamo.monto),
        float(prestamo.interes),
        prestamo.fecha.isoformat() if prestamo.fecha else None,
        prestamo.observaciones,
        prestamo.cuotas,
        (prestamo.frecuencia_pago.value if prestamo.frecuencia_pago else "mensual"),
        (
            prestamo.fecha_vencimiento.isoformat()
            if prestamo.fecha_vencimiento
            else None
        ),
        prestamo.estado.value if prestamo.estado else "activo",
    )


def listar_prestamos() -> List[Tuple]:
    """
    Obtiene la lista de todos los préstamos activos y pagados.
    Retorna lista de tuplas para compatibilidad.
    """
    repo = get_loan_repository()
    prestamos = repo.get_active_loans()

    return [
        (
            p.id,
            p.nombre_cliente,
            float(p.monto),
            float(p.interes),
            p.fecha.isoformat() if p.fecha else None,
            p.observaciones,
            p.cuotas,
            p.frecuencia_pago.value if p.frecuencia_pago else "mensual",
            p.fecha_vencimiento.isoformat() if p.fecha_vencimiento else None,
            p.estado.value if p.estado else "activo",
        )
        for p in prestamos
    ]


def eliminar_prestamo_bd(prestamo_id: int) -> bool:
    """
    Elimina un préstamo y todos sus registros relacionados.
    """
    repo = get_loan_repository()
    return repo.delete_with_related(prestamo_id)


# =============================================================================
# WRAPPER FUNCTIONS - ABONOS
# =============================================================================


def listar_abonos(prestamo_id: int) -> List[Tuple]:
    """
    Obtiene todos los abonos de un préstamo.
    Retorna lista de tuplas para compatibilidad.
    """
    repo = get_payment_repository()
    abonos = repo.get_by_loan(prestamo_id)

    return [
        (
            a.id,
            a.prestamo_id,
            float(a.monto),
            a.fecha.isoformat() if a.fecha else None,
            a.tipo.value if a.tipo else "total",
            a.observaciones,
            float(a.monto_capital),
            float(a.monto_interes),
            float(a.monto_interes_mora),
            float(a.monto_interes_extra),
        )
        for a in abonos
    ]


def eliminar_abono(abono_id: int) -> bool:
    """
    Elimina un abono específico.
    """
    service = get_financial_service()
    return service.eliminar_abono(abono_id)


# =============================================================================
# WRAPPER FUNCTIONS - CÁLCULOS FINANCIEROS
# =============================================================================


def calcular_saldo_total_pendiente(
    prestamo_id: int, fecha_hasta: date = None
) -> Dict[str, Any]:
    """
    Calcula el saldo pendiente total de un préstamo.
    Compatible con la función original de db.py.
    """
    service = get_financial_service()
    saldo = service.calcular_saldo_pendiente(prestamo_id, fecha_hasta)
    return saldo.to_dict()


def obtener_saldo_pendiente(prestamo_id: int) -> float:
    """
    Calcula el saldo pendiente total de un préstamo.
    Retorna solo el valor total para compatibilidad.
    """
    service = get_financial_service()
    saldo = service.calcular_saldo_pendiente(prestamo_id)
    return float(saldo.total)


def obtener_saldo_pendiente_detallado(prestamo_id: int) -> Dict[str, Any]:
    """
    Versión detallada que devuelve el desglose del saldo pendiente.
    """
    return calcular_saldo_total_pendiente(prestamo_id)


# =============================================================================
# WRAPPER FUNCTIONS - RIESGO
# =============================================================================


def calcular_nivel_riesgo(prestamo_id: int) -> Tuple[str, Decimal, str]:
    """
    Calcula el nivel de riesgo de un préstamo.
    Retorna tupla (nivel, probabilidad, razón) para compatibilidad.
    """
    service = get_risk_service()
    resultado = service.evaluar_riesgo(prestamo_id)

    return (
        resultado.nivel.value,
        resultado.probabilidad_impago,
        resultado.razon,
    )


def obtener_estadisticas_riesgo() -> Dict[str, Any]:
    """
    Obtiene estadísticas generales sobre el riesgo de la cartera.
    """
    service = get_risk_service()
    return service.obtener_estadisticas_riesgo()


# =============================================================================
# WRAPPER FUNCTIONS - ESTADÍSTICAS
# =============================================================================


def obtener_inversion_total() -> float:
    """
    Calcula el capital total invertido en préstamos.
    """
    stats = get_statistics_service()
    kpis = stats.obtener_kpis_dashboard()
    return kpis["inversion_total"]


def obtener_ganancias_totales() -> float:
    """
    Calcula las ganancias totales cobradas por intereses.
    """
    stats = get_statistics_service()
    kpis = stats.obtener_kpis_dashboard()
    return kpis["ganancias_totales"]


def obtener_ganancias_mensuales(meses: Optional[int] = None) -> List[Tuple]:
    """
    Obtiene las ganancias por intereses cobrados agrupadas por mes.
    Retorna lista de tuplas (mes, ganancias) para compatibilidad.
    """
    stats = get_statistics_service()
    limit = meses or 12
    datos = stats.obtener_ganancias_mensuales(limit)

    return [(d["mes"], float(d["ganancias"])) for d in datos]


def obtener_rotacion_cartera() -> List[Tuple]:
    """
    Calcula cuántos préstamos fueron pagados por mes.
    Retorna lista de tuplas (mes, cantidad) para compatibilidad.
    """
    stats = get_statistics_service()
    datos = stats.obtener_rotacion_cartera()

    return [(d["mes"], d["cantidad"]) for d in datos]


def obtener_comparativa_clientes() -> List[Tuple]:
    """
    Obtiene comparativa de clientes por total abonado.
    Retorna lista de tuplas (nombre, total_abonado) para compatibilidad.
    """
    stats = get_statistics_service()
    datos = stats.obtener_comparativa_clientes()

    return [(d["cliente"], d["abonado"]) for d in datos]


# =============================================================================
# WRAPPER FUNCTIONS - LOGS
# =============================================================================


def registrar_log(
    accion: str,
    detalle: str,
    datos_adicionales: Optional[Dict[str, Any]] = None,
) -> int:
    """
    Registra una acción en el log del sistema.
    """
    repo = get_log_repository()
    return repo.registrar(accion, detalle, datos_adicionales)


def obtener_logs(
    limit: int = 100,
    offset: int = 0,
    accion: Optional[str] = None,
    fecha_inicio: Optional[str] = None,
    fecha_fin: Optional[str] = None,
) -> List[Tuple]:
    """
    Obtiene los registros del log del sistema.
    Retorna lista de tuplas para compatibilidad.
    """
    repo = get_log_repository()
    logs = repo.get_recent(limit, offset, accion, fecha_inicio, fecha_fin)

    return [(log.id, log.fecha, log.accion, log.detalle) for log in logs]


def obtener_estadisticas_logs() -> Dict[str, Any]:
    """
    Obtiene estadísticas sobre los registros de log.
    """
    repo = get_log_repository()
    return repo.get_statistics()


# =============================================================================
# WRAPPER FUNCTIONS - CLIENTES
# =============================================================================


def obtener_clientes_unicos() -> List[str]:
    """
    Obtiene lista de clientes únicos.
    """
    repo = get_loan_repository()
    return repo.get_unique_clients()


def obtener_detalle_cliente(nombre: str) -> Dict[str, Any]:
    """
    Obtiene el detalle completo de un cliente.
    """
    repo = get_client_repository()
    return repo.get_client_detail(nombre)


# =============================================================================
# WRAPPER FUNCTIONS - CONSOLIDACIÓN Y REFINANCIAMIENTO
# =============================================================================


def consolidar_prestamos(
    prestamo_ids: List[int],
    nombre_cliente: str,
    nueva_tasa: float = None,
    nuevas_cuotas: int = None,
    frecuencia_pago: str = "mensual",
    incluir_intereses: bool = True,
    observaciones: str = "",
) -> Dict[str, Any]:
    """
    Consolida múltiples préstamos en uno nuevo.
    Compatible con la función original de db.py.
    """
    from app.domain.services import get_consolidation_service

    service = get_consolidation_service()
    return service.consolidar_prestamos(
        prestamo_ids=prestamo_ids,
        nombre_cliente=nombre_cliente,
        nueva_tasa=nueva_tasa,
        nuevas_cuotas=nuevas_cuotas,
        frecuencia_pago=frecuencia_pago,
        incluir_intereses=incluir_intereses,
        observaciones=observaciones,
    )


def simular_consolidacion(
    prestamo_ids: List[int],
    nueva_tasa: float = None,
    nuevas_cuotas: int = None,
    incluir_intereses: bool = True,
    frecuencia_pago: str = "mensual",
) -> Dict[str, Any]:
    """
    Simula una consolidación sin ejecutarla.
    """
    from app.domain.services import get_consolidation_service

    service = get_consolidation_service()
    return service.simular_consolidacion(
        prestamo_ids=prestamo_ids,
        nueva_tasa=nueva_tasa,
        nuevas_cuotas=nuevas_cuotas,
        incluir_intereses=incluir_intereses,
        frecuencia_pago=frecuencia_pago,
    )


def refinanciar_prestamo(
    prestamo_id: int,
    nueva_tasa: float = None,
    nuevas_cuotas: int = None,
    frecuencia_pago: str = None,
    monto_adicional: float = 0,
    incluir_intereses: bool = True,
    observaciones: str = "",
) -> Dict[str, Any]:
    """
    Refinancia un préstamo existente.
    Compatible con la función original de db.py.
    """
    from app.domain.services import get_consolidation_service

    service = get_consolidation_service()
    return service.refinanciar_prestamo(
        prestamo_id=prestamo_id,
        nueva_tasa=nueva_tasa,
        nuevas_cuotas=nuevas_cuotas,
        frecuencia_pago=frecuencia_pago,
        monto_adicional=monto_adicional,
        incluir_intereses=incluir_intereses,
        observaciones=observaciones,
    )


def simular_refinanciamiento(
    prestamo_id: int,
    nueva_tasa: float = None,
    nuevas_cuotas: int = None,
    monto_adicional: float = 0,
    incluir_intereses: bool = True,
    frecuencia_pago: str = "mensual",
) -> Dict[str, Any]:
    """
    Simula un refinanciamiento sin ejecutarlo.
    """
    from app.domain.services import get_consolidation_service

    service = get_consolidation_service()
    return service.simular_refinanciamiento(
        prestamo_id=prestamo_id,
        nueva_tasa=nueva_tasa,
        nuevas_cuotas=nuevas_cuotas,
        monto_adicional=monto_adicional,
        incluir_intereses=incluir_intereses,
        frecuencia_pago=frecuencia_pago,
    )


# =============================================================================
# WRAPPER FUNCTIONS - FLUJO DE CAJA
# =============================================================================


def calcular_flujo_proyectado(dias_proyeccion: int = 90) -> Dict[str, Any]:
    """
    Calcula el flujo de caja proyectado.
    Compatible con la función original de db.py.
    """
    from app.domain.services import get_cashflow_service

    service = get_cashflow_service()
    return service.calcular_flujo_proyectado(dias_proyeccion)


def generar_alertas_liquidez() -> List[Dict[str, Any]]:
    """
    Genera alertas basadas en el flujo de caja proyectado.
    """
    from app.domain.services import get_cashflow_service

    service = get_cashflow_service()
    return service.generar_alertas()


def registrar_movimiento_caja(
    fecha: str,
    tipo: str,
    concepto: str,
    monto: float,
    cliente: str = None,
    observaciones: str = None,
) -> int:
    """
    Registra un movimiento manual en el flujo de caja.
    """
    from app.domain.services import get_cashflow_service

    service = get_cashflow_service()
    return service.registrar_movimiento(
        fecha=fecha,
        tipo=tipo,
        concepto=concepto,
        monto=monto,
        cliente=cliente,
        observaciones=observaciones,
    )


# =============================================================================
# FUNCIONES DE DEPRECIACIÓN
# =============================================================================


def _deprecation_warning(old_func: str, new_module: str):
    """Emite un warning de deprecación."""
    import warnings

    warnings.warn(
        f"{old_func} está deprecado. Usar {new_module} en su lugar.",
        DeprecationWarning,
        stacklevel=3,
    )
