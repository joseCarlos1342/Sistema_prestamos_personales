# -*- coding: utf-8 -*-
"""
Servicios del Dominio
=====================

Capa de servicios con la lógica de negocio.

Uso:
    from app.domain.services import (
        get_financial_service,
        get_risk_service,
        get_statistics_service,
        get_cashflow_service,
        get_consolidation_service
    )

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from app.domain.services.financial import (
    FinancialService,
    get_financial_service,
)
from app.domain.services.risk import RiskService, get_risk_service
from app.domain.services.statistics import (
    StatisticsService,
    get_statistics_service,
    get_cached_kpis,
    get_cached_ganancias_mensuales,
    get_cached_rotacion_cartera,
    invalidar_cache_estadisticas,
)
from app.domain.services.cashflow import CashflowService, get_cashflow_service
from app.domain.services.consolidation import (
    ConsolidationService,
    get_consolidation_service,
)


__all__ = [
    # Financiero
    "FinancialService",
    "get_financial_service",
    # Riesgo
    "RiskService",
    "get_risk_service",
    # Estadísticas
    "StatisticsService",
    "get_statistics_service",
    "get_cached_kpis",
    "get_cached_ganancias_mensuales",
    "get_cached_rotacion_cartera",
    "invalidar_cache_estadisticas",
    # Flujo de Caja
    "CashflowService",
    "get_cashflow_service",
    # Consolidación y Refinanciamiento
    "ConsolidationService",
    "get_consolidation_service",
]
