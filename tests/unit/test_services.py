# -*- coding: utf-8 -*-
"""
Tests para Servicios de Dominio
===============================

Tests unitarios para la capa de servicios.
Verifica la lógica de negocio de cálculos financieros, riesgo y estadísticas.
"""

import pytest
import sys
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime

# Agregar ruta del proyecto
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestFinancialService:
    """Tests para FinancialService."""
    
    def test_import(self):
        """Verifica que el servicio se puede importar."""
        from app.domain.services import get_financial_service
        service = get_financial_service()
        assert service is not None
    
    def test_singleton(self):
        """Verifica el patrón singleton."""
        from app.domain.services import get_financial_service
        svc1 = get_financial_service()
        svc2 = get_financial_service()
        assert svc1 is svc2
    
    def test_calcular_saldo_pendiente(self):
        """Verifica cálculo de saldo pendiente."""
        from app.domain.services import get_financial_service
        from app.infrastructure.database.repositories import get_loan_repository
        
        service = get_financial_service()
        loan_repo = get_loan_repository()
        
        loans = loan_repo.get_active_loans()
        if loans:
            loan_id = loans[0].id
            saldo = service.calcular_saldo_pendiente(loan_id)
            
            # Debe retornar un SaldoPendiente
            assert hasattr(saldo, 'capital_pendiente')
            assert hasattr(saldo, 'interes_corriente')
            assert hasattr(saldo, 'total')
            
            # Valores deben ser Decimal
            assert isinstance(saldo.capital_pendiente, Decimal)
            assert isinstance(saldo.total, Decimal)
    
    def test_calcular_saldo_loan_not_found(self):
        """Verifica comportamiento con préstamo inexistente."""
        from app.domain.services import get_financial_service
        
        service = get_financial_service()
        saldo = service.calcular_saldo_pendiente(999999)
        
        # Debe retornar saldo cero
        assert saldo.total == Decimal("0")
    
    def test_calcular_cuota_fija(self):
        """Verifica cálculo de cuota fija."""
        from app.domain.services import get_financial_service
        
        service = get_financial_service()
        
        # Préstamo de 100,000 al 3% mensual en 12 cuotas
        monto = Decimal("100000")
        tasa = Decimal("0.03")
        cuotas = 12
        
        cuota = service.calcular_cuota_fija(monto, tasa, cuotas)
        
        assert isinstance(cuota, Decimal)
        assert cuota > 0
        # La cuota debe ser mayor que el capital dividido entre cuotas
        assert cuota > monto / cuotas
    
    def test_generar_tabla_amortizacion(self):
        """Verifica generación de tabla de amortización."""
        from app.domain.services import get_financial_service
        from datetime import date
        
        service = get_financial_service()
        
        monto = Decimal("100000")
        tasa = Decimal("0.03")
        cuotas = 6
        fecha_inicio = date.today()
        
        tabla = service.generar_tabla_amortizacion(monto, tasa, cuotas, fecha_inicio)
        
        assert len(tabla) == cuotas
        
        # Cada fila debe tener los campos esperados
        for fila in tabla:
            assert 'cuota' in fila
            assert 'capital' in fila
            assert 'interes' in fila
            assert 'saldo' in fila


class TestRiskService:
    """Tests para RiskService."""
    
    def test_import(self):
        """Verifica que el servicio se puede importar."""
        from app.domain.services import get_risk_service
        service = get_risk_service()
        assert service is not None
    
    def test_singleton(self):
        """Verifica el patrón singleton."""
        from app.domain.services import get_risk_service
        svc1 = get_risk_service()
        svc2 = get_risk_service()
        assert svc1 is svc2
    
    def test_evaluar_riesgo(self):
        """Verifica evaluación de riesgo."""
        from app.domain.services import get_risk_service
        from app.infrastructure.database.repositories import get_loan_repository
        
        service = get_risk_service()
        loan_repo = get_loan_repository()
        
        loans = loan_repo.get_active_loans()
        if loans:
            loan_id = loans[0].id
            resultado = service.evaluar_riesgo(loan_id)
            
            # Debe retornar un ResultadoRiesgo
            assert hasattr(resultado, 'nivel')
            assert hasattr(resultado, 'probabilidad_impago')
            assert hasattr(resultado, 'razon')
            
            # El nivel debe ser un NivelRiesgo válido
            from app.domain.entities import NivelRiesgo
            assert isinstance(resultado.nivel, NivelRiesgo)
    
    def test_obtener_estadisticas_riesgo(self):
        """Verifica obtención de estadísticas de riesgo."""
        from app.domain.services import get_risk_service
        
        service = get_risk_service()
        stats = service.obtener_estadisticas_riesgo()
        
        assert 'riesgo_bajo' in stats
        assert 'riesgo_medio' in stats
        assert 'riesgo_alto' in stats
        # El campo es 'total_prestamos' no 'total'
        assert 'total_prestamos' in stats or 'cartera_total' in stats


class TestStatisticsService:
    """Tests para StatisticsService."""
    
    def test_import(self):
        """Verifica que el servicio se puede importar."""
        from app.domain.services import get_statistics_service
        service = get_statistics_service()
        assert service is not None
    
    def test_singleton(self):
        """Verifica el patrón singleton."""
        from app.domain.services import get_statistics_service
        svc1 = get_statistics_service()
        svc2 = get_statistics_service()
        assert svc1 is svc2
    
    def test_obtener_kpis_dashboard(self):
        """Verifica obtención de KPIs del dashboard."""
        from app.domain.services import get_statistics_service
        
        service = get_statistics_service()
        kpis = service.obtener_kpis_dashboard()
        
        # Debe tener los KPIs esperados
        assert 'prestamos_activos' in kpis
        assert 'prestamos_pagados' in kpis
        assert 'inversion_total' in kpis
        assert 'ganancias_totales' in kpis
        
        # Valores deben ser numéricos
        assert isinstance(kpis['prestamos_activos'], int)
        assert isinstance(kpis['inversion_total'], (int, float))
    
    def test_obtener_ganancias_mensuales(self):
        """Verifica obtención de ganancias mensuales."""
        from app.domain.services import get_statistics_service
        
        service = get_statistics_service()
        # El método usa 'meses' no 'limit'
        ganancias = service.obtener_ganancias_mensuales(meses=6)
        
        assert isinstance(ganancias, list)
        
        for item in ganancias:
            assert 'mes' in item
            assert 'ganancias' in item
    
    def test_obtener_comparativa_clientes(self):
        """Verifica obtención de comparativa de clientes."""
        from app.domain.services import get_statistics_service
        
        service = get_statistics_service()
        # El método no toma parámetros
        comparativa = service.obtener_comparativa_clientes()
        
        assert isinstance(comparativa, list)
        
        for item in comparativa:
            assert 'cliente' in item
            assert 'abonado' in item


class TestCashflowService:
    """Tests para CashflowService."""
    
    def test_import(self):
        """Verifica que el servicio se puede importar."""
        from app.domain.services import get_cashflow_service
        service = get_cashflow_service()
        assert service is not None
    
    def test_singleton(self):
        """Verifica el patrón singleton."""
        from app.domain.services import get_cashflow_service
        svc1 = get_cashflow_service()
        svc2 = get_cashflow_service()
        assert svc1 is svc2
    
    def test_calcular_flujo_proyectado(self):
        """Verifica cálculo de flujo de caja proyectado."""
        from app.domain.services import get_cashflow_service
        
        service = get_cashflow_service()
        flujo = service.calcular_flujo_proyectado(dias_proyeccion=30)
        
        assert 'saldo_inicial' in flujo
        assert 'saldo_final' in flujo
        assert 'total_ingresos' in flujo
        assert 'flujo_diario' in flujo
        
        # Debe tener 30 días proyectados
        assert len(flujo['flujo_diario']) == 30
    
    def test_generar_alertas(self):
        """Verifica generación de alertas de liquidez."""
        from app.domain.services import get_cashflow_service
        
        service = get_cashflow_service()
        alertas = service.generar_alertas()
        
        assert isinstance(alertas, list)
        
        for alerta in alertas:
            assert 'tipo' in alerta
            assert 'prioridad' in alerta
            assert 'mensaje' in alerta


class TestConsolidationService:
    """Tests para ConsolidationService."""
    
    def test_import(self):
        """Verifica que el servicio se puede importar."""
        from app.domain.services import get_consolidation_service
        service = get_consolidation_service()
        assert service is not None
    
    def test_singleton(self):
        """Verifica el patrón singleton."""
        from app.domain.services import get_consolidation_service
        svc1 = get_consolidation_service()
        svc2 = get_consolidation_service()
        assert svc1 is svc2
    
    def test_simular_refinanciamiento(self):
        """Verifica simulación de refinanciamiento."""
        from app.domain.services import get_consolidation_service
        from app.infrastructure.database.repositories import get_loan_repository
        
        service = get_consolidation_service()
        loan_repo = get_loan_repository()
        
        loans = loan_repo.get_active_loans()
        if loans:
            loan_id = loans[0].id
            resultado = service.simular_refinanciamiento(
                prestamo_id=loan_id,
                monto_adicional=100000
            )
            
            assert 'monto_nuevo_total' in resultado
            assert 'saldo_actual' in resultado
            
            # El monto nuevo debe incluir el adicional
            if 'monto_nuevo_total' in resultado:
                assert resultado['monto_nuevo_total'] >= 100000


# =============================================================================
# EJECUTAR TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
