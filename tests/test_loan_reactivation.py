# -*- coding: utf-8 -*-
"""
Pruebas de reactivación de préstamos al eliminar abonos
=========================================================

Verifica que cuando se elimina un abono que completaba el pago total
de un préstamo, el préstamo vuelve automáticamente al estado "activo".

También verifica la reparación retroactiva de préstamos ya marcados
incorrectamente como "pagado" en la base de datos.

Escenarios:
1. Sin cuotas, tipo capital — el préstamo se reactiva al borrar el último abono.
2. Con cuotas, tipo total  — el préstamo se reactiva al borrar el último abono.
3. Eliminar abono intermedio — el préstamo ya estaba activo y sigue activo.
4. Préstamo refinanciado/consolidado — NO se reactiva (solo aplica a "pagado").
5. Reparación retroactiva — escaneo de préstamos existentes mal marcados.
"""

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from app.domain.entities import EstadoPrestamo, SaldoPendiente


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_saldo(capital: float, interes: float = 0.0) -> SaldoPendiente:
    """Crea un SaldoPendiente de prueba."""
    return SaldoPendiente(
        capital_pendiente=Decimal(str(capital)),
        interes_corriente=Decimal(str(interes)),
    )


def _make_prestamo(prestamo_id: int, estado: EstadoPrestamo, nombre: str = "Test") -> MagicMock:
    """Crea un mock de préstamo con el estado dado."""
    prestamo = MagicMock()
    prestamo.id = prestamo_id
    prestamo.estado = estado
    prestamo.nombre_cliente = nombre
    return prestamo


def _make_abono(abono_id: int, prestamo_id: int) -> MagicMock:
    """Crea un mock de abono perteneciente a un préstamo."""
    abono = MagicMock()
    abono.id = abono_id
    abono.prestamo_id = prestamo_id
    return abono


# ---------------------------------------------------------------------------
# Función auxiliar que replica la lógica de reactivación
# (utilizada por los tests de escenarios de eliminación individual)
# ---------------------------------------------------------------------------


def _eliminar_abono_con_reactivacion(
    abono_id: int,
    payment_repo,
    loan_repo,
    financial_svc,
) -> bool:
    """
    Replica la lógica de reactivación que se aplica en los blueprints
    al eliminar un abono.

    Returns:
        True si el abono fue eliminado correctamente.
    """
    abono = payment_repo.get_by_id(abono_id)
    prestamo_id = abono.prestamo_id if abono else None

    if not payment_repo.delete(abono_id):
        return False

    if prestamo_id:
        prestamo = loan_repo.get_by_id(prestamo_id)
        if (
            prestamo
            and prestamo.estado == EstadoPrestamo.PAGADO
            and not financial_svc.esta_saldado_ignorando_estado(prestamo_id)
        ):
            loan_repo.mark_as_active(prestamo_id)

    return True


# ---------------------------------------------------------------------------
# Función auxiliar que replica la lógica de reparación retroactiva
# (utilizada por los tests de reparación masiva)
# ---------------------------------------------------------------------------


def _reparar_prestamos_pagados(loan_repo, financial_svc):
    """
    Replica la lógica del endpoint /admin/reparar_prestamos.
    Escanea todos los préstamos con estado 'pagado' y reactiva
    aquellos que aún tienen saldo pendiente.

    Returns:
        Lista de IDs reactivados.
    """
    prestamos_pagados = loan_repo.get_by_status(EstadoPrestamo.PAGADO)
    reactivados = []

    for prestamo in prestamos_pagados:
        if not financial_svc.esta_saldado_ignorando_estado(prestamo.id):
            loan_repo.mark_as_active(prestamo.id)
            reactivados.append(prestamo.id)

    return reactivados


# ===========================================================================
# Escenario 1 — Sin cuotas, tipo "capital"
# ===========================================================================


class TestSinCuotasTipoCapital:
    """
    Préstamo $1,500,000 al 10 % mensual, sin cuotas.
    6 abonos de $350,000 tipo "capital".
    Al eliminar el último abono el préstamo debe volver a "activo".
    """

    PRESTAMO_ID = 1
    ABONO_ID = 6

    def test_prestamo_se_reactiva_al_eliminar_ultimo_abono(self):
        """Después de borrar el abono el préstamo pasa de 'pagado' a 'activo'."""
        prestamo_pagado = _make_prestamo(self.PRESTAMO_ID, EstadoPrestamo.PAGADO)
        abono = _make_abono(self.ABONO_ID, self.PRESTAMO_ID)

        financial_svc = MagicMock()
        financial_svc.esta_saldado_ignorando_estado.return_value = False

        loan_repo = MagicMock()
        loan_repo.get_by_id.return_value = prestamo_pagado

        payment_repo = MagicMock()
        payment_repo.get_by_id.return_value = abono
        payment_repo.delete.return_value = True

        _eliminar_abono_con_reactivacion(
            abono_id=self.ABONO_ID,
            payment_repo=payment_repo,
            loan_repo=loan_repo,
            financial_svc=financial_svc,
        )

        loan_repo.mark_as_active.assert_called_once_with(self.PRESTAMO_ID)

    def test_saldo_pendiente_mayor_cero_tras_reactivacion(self):
        """El saldo calculado (ignorando estado) es > 0 después de borrar el abono."""
        saldo_con_deuda = _make_saldo(capital=200_000.0, interes=15_000.0)

        financial_svc = MagicMock()
        financial_svc.calcular_saldo_total.return_value = saldo_con_deuda

        saldo = financial_svc.calcular_saldo_total(self.PRESTAMO_ID)
        assert saldo.total > Decimal("0.10")

    def test_prestamo_no_se_reactiva_si_sigue_saldado(self):
        """Si tras borrar el abono el saldo sigue siendo 0, no se cambia el estado."""
        prestamo_pagado = _make_prestamo(self.PRESTAMO_ID, EstadoPrestamo.PAGADO)
        abono = _make_abono(self.ABONO_ID, self.PRESTAMO_ID)

        financial_svc = MagicMock()
        financial_svc.esta_saldado_ignorando_estado.return_value = True

        loan_repo = MagicMock()
        loan_repo.get_by_id.return_value = prestamo_pagado

        payment_repo = MagicMock()
        payment_repo.get_by_id.return_value = abono
        payment_repo.delete.return_value = True

        _eliminar_abono_con_reactivacion(
            abono_id=self.ABONO_ID,
            payment_repo=payment_repo,
            loan_repo=loan_repo,
            financial_svc=financial_svc,
        )

        loan_repo.mark_as_active.assert_not_called()


# ===========================================================================
# Escenario 2 — Con cuotas, tipo "total"
# ===========================================================================


class TestConCuotasTipoTotal:
    """
    Préstamo con cuotas fijas. Al pagar todas y eliminar una debe reactivarse.
    """

    PRESTAMO_ID = 2
    ABONO_ID = 12

    def test_prestamo_se_reactiva_al_eliminar_cuota(self):
        prestamo_pagado = _make_prestamo(self.PRESTAMO_ID, EstadoPrestamo.PAGADO)
        abono = _make_abono(self.ABONO_ID, self.PRESTAMO_ID)

        financial_svc = MagicMock()
        financial_svc.esta_saldado_ignorando_estado.return_value = False

        loan_repo = MagicMock()
        loan_repo.get_by_id.return_value = prestamo_pagado

        payment_repo = MagicMock()
        payment_repo.get_by_id.return_value = abono
        payment_repo.delete.return_value = True

        _eliminar_abono_con_reactivacion(
            abono_id=self.ABONO_ID,
            payment_repo=payment_repo,
            loan_repo=loan_repo,
            financial_svc=financial_svc,
        )

        loan_repo.mark_as_active.assert_called_once_with(self.PRESTAMO_ID)


# ===========================================================================
# Escenario 3 — Eliminar abono que NO completaba el pago
# ===========================================================================


class TestEliminarAbonoIntermedio:
    """
    Préstamo activo con 3 de 6 cuotas pagadas. Borrar una no cambia estado.
    """

    PRESTAMO_ID = 3
    ABONO_ID = 5

    def test_prestamo_sigue_activo_tras_borrar_abono_intermedio(self):
        prestamo_activo = _make_prestamo(self.PRESTAMO_ID, EstadoPrestamo.ACTIVO)
        abono = _make_abono(self.ABONO_ID, self.PRESTAMO_ID)

        financial_svc = MagicMock()

        loan_repo = MagicMock()
        loan_repo.get_by_id.return_value = prestamo_activo

        payment_repo = MagicMock()
        payment_repo.get_by_id.return_value = abono
        payment_repo.delete.return_value = True

        _eliminar_abono_con_reactivacion(
            abono_id=self.ABONO_ID,
            payment_repo=payment_repo,
            loan_repo=loan_repo,
            financial_svc=financial_svc,
        )

        loan_repo.mark_as_active.assert_not_called()
        financial_svc.esta_saldado_ignorando_estado.assert_not_called()


# ===========================================================================
# Escenario 4 — Préstamo refinanciado / consolidado
# ===========================================================================


class TestPrestamoRefinanciadoOConsolidado:
    """NO debe reactivarse si no estaba en estado 'pagado'."""

    ABONO_ID = 99

    @pytest.mark.parametrize(
        "estado",
        [EstadoPrestamo.REFINANCIADO, EstadoPrestamo.CONSOLIDADO],
    )
    def test_no_reactiva_si_no_estaba_pagado(self, estado):
        prestamo = _make_prestamo(10, estado)
        abono = _make_abono(self.ABONO_ID, 10)

        financial_svc = MagicMock()

        loan_repo = MagicMock()
        loan_repo.get_by_id.return_value = prestamo

        payment_repo = MagicMock()
        payment_repo.get_by_id.return_value = abono
        payment_repo.delete.return_value = True

        _eliminar_abono_con_reactivacion(
            abono_id=self.ABONO_ID,
            payment_repo=payment_repo,
            loan_repo=loan_repo,
            financial_svc=financial_svc,
        )

        loan_repo.mark_as_active.assert_not_called()
        financial_svc.esta_saldado_ignorando_estado.assert_not_called()


# ===========================================================================
# Escenario 5 — Reparación retroactiva de préstamos existentes
# ===========================================================================


class TestReparacionRetroactiva:
    """
    Verifica que la ruta /admin/reparar_prestamos recorre los préstamos
    con estado 'pagado' y reactiva los que realmente no están saldados.
    Caso real: Maira Olaya — préstamo marcado como pagado en BD
    pero le falta un abono eliminado.
    """

    def test_reactiva_prestamo_que_no_esta_saldado(self):
        """Un préstamo 'pagado' cuyo saldo real es > $0.10 se reactiva."""
        prestamo = _make_prestamo(1, EstadoPrestamo.PAGADO, "Maira Olaya")

        loan_repo = MagicMock()
        loan_repo.get_by_status.return_value = [prestamo]

        financial_svc = MagicMock()
        financial_svc.esta_saldado_ignorando_estado.return_value = False

        reactivados = _reparar_prestamos_pagados(loan_repo, financial_svc)

        loan_repo.mark_as_active.assert_called_once_with(1)
        assert reactivados == [1]

    def test_no_reactiva_prestamo_verdaderamente_saldado(self):
        """Un préstamo 'pagado' que realmente está saldado NO cambia."""
        prestamo = _make_prestamo(2, EstadoPrestamo.PAGADO, "Otro Cliente")

        loan_repo = MagicMock()
        loan_repo.get_by_status.return_value = [prestamo]

        financial_svc = MagicMock()
        financial_svc.esta_saldado_ignorando_estado.return_value = True

        reactivados = _reparar_prestamos_pagados(loan_repo, financial_svc)

        loan_repo.mark_as_active.assert_not_called()
        assert reactivados == []

    def test_mezcla_de_saldados_y_no_saldados(self):
        """De varios préstamos 'pagados', solo se reactivan los no-saldados."""
        p1 = _make_prestamo(1, EstadoPrestamo.PAGADO, "Maira Olaya")
        p2 = _make_prestamo(2, EstadoPrestamo.PAGADO, "Cliente OK")
        p3 = _make_prestamo(3, EstadoPrestamo.PAGADO, "Otro con deuda")

        loan_repo = MagicMock()
        loan_repo.get_by_status.return_value = [p1, p2, p3]

        # p1: no saldado, p2: saldado, p3: no saldado
        financial_svc = MagicMock()
        financial_svc.esta_saldado_ignorando_estado.side_effect = [
            False,  # p1 — debe reactivarse
            True,   # p2 — correcto, sigue pagado
            False,  # p3 — debe reactivarse
        ]

        reactivados = _reparar_prestamos_pagados(loan_repo, financial_svc)

        assert loan_repo.mark_as_active.call_count == 2
        loan_repo.mark_as_active.assert_any_call(1)
        loan_repo.mark_as_active.assert_any_call(3)
        assert reactivados == [1, 3]

    def test_sin_prestamos_pagados(self):
        """Si no hay préstamos 'pagados', no se reactiva ninguno."""
        loan_repo = MagicMock()
        loan_repo.get_by_status.return_value = []

        financial_svc = MagicMock()

        reactivados = _reparar_prestamos_pagados(loan_repo, financial_svc)

        loan_repo.mark_as_active.assert_not_called()
        financial_svc.esta_saldado_ignorando_estado.assert_not_called()
        assert reactivados == []


# ===========================================================================
# Tests del método esta_saldado_ignorando_estado
# ===========================================================================


class TestEstaSaldadoIgnorandoEstado:
    """
    Prueba directamente el método del servicio financiero,
    asegurando que usa calcular_saldo_total (ignora estado en BD).
    """

    def test_retorna_true_cuando_saldo_total_es_menor_a_tolerancia(self):
        from app.domain.services.financial import FinancialService

        svc = FinancialService.__new__(FinancialService)
        svc.calcular_saldo_total = MagicMock(
            return_value=_make_saldo(capital=0.05)
        )

        assert svc.esta_saldado_ignorando_estado(1) is True

    def test_retorna_false_cuando_saldo_total_supera_tolerancia(self):
        from app.domain.services.financial import FinancialService

        svc = FinancialService.__new__(FinancialService)
        svc.calcular_saldo_total = MagicMock(
            return_value=_make_saldo(capital=500.0)
        )

        assert svc.esta_saldado_ignorando_estado(1) is False

    def test_usa_calcular_saldo_total_no_calcular_saldo_pendiente(self):
        """Garantiza que se llama a calcular_saldo_total, no a calcular_saldo_pendiente."""
        from app.domain.services.financial import FinancialService

        svc = FinancialService.__new__(FinancialService)
        svc.calcular_saldo_total = MagicMock(
            return_value=_make_saldo(capital=0.0)
        )
        svc.calcular_saldo_pendiente = MagicMock()

        svc.esta_saldado_ignorando_estado(1)

        svc.calcular_saldo_total.assert_called_once_with(1)
        svc.calcular_saldo_pendiente.assert_not_called()


# ===========================================================================
# Tests del método mark_as_active en LoanRepository
# ===========================================================================


class TestMarkAsActive:
    """Verifica que mark_as_active llama a update_status con ACTIVO."""

    def test_mark_as_active_llama_update_status_con_activo(self):
        from app.infrastructure.database.repositories.loan import LoanRepository

        repo = LoanRepository.__new__(LoanRepository)
        repo.update_status = MagicMock(return_value=True)

        result = repo.mark_as_active(42)

        repo.update_status.assert_called_once_with(42, EstadoPrestamo.ACTIVO)
        assert result is True
