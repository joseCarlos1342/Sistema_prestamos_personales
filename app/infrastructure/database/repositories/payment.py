# -*- coding: utf-8 -*-
"""
Repositorio de Abonos/Pagos
===========================

Operaciones de base de datos para abonos y pagos.

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from typing import List, Optional, Dict, Any
from decimal import Decimal
from datetime import date, datetime
import logging

from app.infrastructure.database.repositories.base import BaseRepository
from app.infrastructure.database.connection import (
    chunked,
    execute_query,
    execute_write,
)
from app.domain.entities import Abono, TipoAbono

logger = logging.getLogger(__name__)


class PaymentRepository(BaseRepository[Abono]):
    """
    Repositorio para operaciones con abonos/pagos.
    """

    table_name = "abonos"
    entity_class = Abono
    REAL_PAYMENT_TYPES = (
        "capital",
        "interes",
        "total",
        "mixto",
        "capital_interes",
    )

    def _row_to_entity(self, row: Any) -> Abono:
        """Convierte una fila de BD a entidad Abono."""

        # Helper para conversión segura a Decimal
        def to_decimal(val):
            if val is None:
                return Decimal("0")
            return Decimal(str(val))

        return Abono(
            id=row["id"] if hasattr(row, "keys") else row[0],
            prestamo_id=row["prestamo_id"] if hasattr(row, "keys") else row[1],
            monto=to_decimal(row["monto"] if hasattr(row, "keys") else row[2]),
            fecha=self._parse_date(row["fecha"] if hasattr(row, "keys") else row[3]),
            tipo=self._parse_tipo(
                row["tipo"]
                if hasattr(row, "keys")
                else (row[5] if len(row) > 5 else None)
            ),
            observaciones=(
                row["observaciones"]
                if hasattr(row, "keys")
                else (row[4] if len(row) > 4 else "") or ""
            ),
            monto_capital=to_decimal(
                row["monto_capital"]
                if hasattr(row, "keys")
                else (row[6] if len(row) > 6 else 0)
            ),
            monto_interes=to_decimal(
                row["monto_interes"]
                if hasattr(row, "keys")
                else (row[7] if len(row) > 7 else 0)
            ),
            monto_interes_mora=to_decimal(
                row["monto_interes_mora"]
                if hasattr(row, "keys")
                else (row[8] if len(row) > 8 else 0)
            ),
            monto_interes_extra=to_decimal(
                row["monto_interes_extra"]
                if hasattr(row, "keys")
                else (row[9] if len(row) > 9 else 0)
            ),
        )

    def _entity_to_dict(self, entity: Abono) -> Dict[str, Any]:
        """Convierte entidad Abono a diccionario para BD."""
        return {
            "id": entity.id,
            "prestamo_id": entity.prestamo_id,
            "monto": float(entity.monto),
            "fecha": entity.fecha.isoformat() if entity.fecha else None,
            "tipo": entity.tipo.value if entity.tipo else "total",
            "observaciones": entity.observaciones,
            "monto_capital": float(entity.monto_capital),
            "monto_interes": float(entity.monto_interes),
            "monto_interes_mora": float(entity.monto_interes_mora),
            "monto_interes_extra": float(entity.monto_interes_extra),
        }

    @staticmethod
    def _parse_date(value) -> date:
        """Parsea una fecha de varios formatos."""
        if value is None:
            return date.today()
        if isinstance(value, date):
            return value
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, str):
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return date.today()
        return date.today()

    @staticmethod
    def _parse_tipo(value) -> TipoAbono:
        """Parsea tipo de abono."""
        if value is None:
            return TipoAbono.TOTAL
        if isinstance(value, TipoAbono):
            return value
        try:
            return TipoAbono(value)
        except ValueError:
            return TipoAbono.TOTAL

    # =========================================================================
    # OPERACIONES ESPECIALIZADAS DE LECTURA
    # =========================================================================

    def get_by_loan(self, prestamo_id: int) -> List[Abono]:
        """
        Obtiene todos los abonos de un préstamo.

        Args:
            prestamo_id: ID del préstamo

        Returns:
            Lista de abonos ordenados por fecha
        """
        query = """
            SELECT * FROM abonos
            WHERE prestamo_id = ?
            ORDER BY fecha DESC, id DESC
        """
        rows = execute_query(query, (prestamo_id,))
        return [self._row_to_entity(row) for row in rows]

    def get_by_loans_batch(self, prestamo_ids: List[int]) -> Dict[int, List[Abono]]:
        """
        Obtiene abonos de múltiples préstamos en una sola consulta.
        Optimiza el problema N+1.

        Args:
            prestamo_ids: Lista de IDs de préstamos

        Returns:
            Diccionario con prestamo_id -> lista de abonos
        """
        if not prestamo_ids:
            return {}

        result: Dict[int, List[Abono]] = {pid: [] for pid in prestamo_ids}
        for ids_chunk in chunked(prestamo_ids):
            placeholders = ", ".join("?" for _ in ids_chunk)
            query = f"""
                SELECT * FROM abonos
                WHERE prestamo_id IN ({placeholders})
                ORDER BY prestamo_id, fecha DESC, id DESC
            """
            for row in execute_query(query, tuple(ids_chunk)):
                abono = self._row_to_entity(row)
                result[abono.prestamo_id].append(abono)

        return result

    def get_total_by_loan(self, prestamo_id: int) -> Decimal:
        """
        Obtiene la suma total de abonos de un préstamo.

        Args:
            prestamo_id: ID del préstamo

        Returns:
            Suma total de abonos
        """
        query = """
            SELECT COALESCE(SUM(monto), 0)
            FROM abonos
            WHERE prestamo_id = ?
              AND tipo NOT IN (
                  'refinanciamiento', 'consolidacion', 'condonacion_capital',
                  'condonacion_interes'
              )
        """
        row = execute_query(query, (prestamo_id,), one=True)
        return Decimal(str(row[0])) if row else Decimal("0")

    def get_capital_paid(self, prestamo_id: int) -> Decimal:
        """
        Obtiene el capital pagado de un préstamo.

        Args:
            prestamo_id: ID del préstamo

        Returns:
            Total de capital pagado
        """
        query = """
            SELECT COALESCE(SUM(monto_capital), 0) +
                   COALESCE(SUM(CASE WHEN tipo = 'capital' THEN monto ELSE 0 END), 0)
            FROM abonos
            WHERE prestamo_id = ?
              AND tipo NOT IN (
                  'refinanciamiento', 'consolidacion', 'condonacion_capital',
                  'condonacion_interes'
              )
        """
        row = execute_query(query, (prestamo_id,), one=True)
        return Decimal(str(row[0])) if row else Decimal("0")

    def get_interest_paid(self, prestamo_id: int) -> Decimal:
        """
        Obtiene el interés pagado de un préstamo.

        Args:
            prestamo_id: ID del préstamo

        Returns:
            Total de interés pagado
        """
        query = """
            SELECT COALESCE(SUM(
                CASE
                    WHEN tipo = 'interes' THEN monto
                    WHEN tipo IN ('total', 'mixto', 'capital_interes')
                        THEN COALESCE(monto_interes, 0)
                    ELSE 0
                END
                + COALESCE(monto_interes_mora, 0)
            ), 0)
            FROM abonos
            WHERE prestamo_id = ?
              AND tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
        """
        row = execute_query(query, (prestamo_id,), one=True)
        return Decimal(str(row[0])) if row else Decimal("0")

    def get_last_payment_date(self, prestamo_id: int) -> Optional[date]:
        """
        Obtiene la fecha del último pago de un préstamo.

        Args:
            prestamo_id: ID del préstamo

        Returns:
            Fecha del último pago o None
        """
        query = """
            SELECT MAX(fecha) FROM abonos
            WHERE prestamo_id = ?
              AND tipo NOT IN (
                  'refinanciamiento', 'consolidacion', 'condonacion_capital',
                  'condonacion_interes'
              )
        """
        row = execute_query(query, (prestamo_id,), one=True)
        if row and row[0]:
            return self._parse_date(row[0])
        return None

    def count_payments(self, prestamo_id: Optional[int] = None) -> int:
        """
        Cuenta el total de abonos.
        Agrupa los abonos que son del mismo día y mismo préstamo (capital e interés)
        para evitar duplicados, igual que el monolítico.

        Args:
            prestamo_id: Si se especifica, cuenta solo los de ese préstamo

        Returns:
            Número de abonos
        """
        if prestamo_id:
            query = """
                SELECT COUNT(*) FROM abonos
                WHERE prestamo_id = ?
                  AND tipo NOT IN (
                       'refinanciamiento', 'consolidacion', 'condonacion_capital',
                      'condonacion_interes'
                  )
            """
            row = execute_query(query, (prestamo_id,), one=True)
        else:
            # CORRECCIÓN: Replicar lógica del monolítico
            # Agrupa por prestamo_id+fecha para tipos != 'total'/'capital_interes'
            # Cuenta individualmente los tipo 'total' y 'capital_interes'
            query = """
                SELECT COUNT(*) FROM (
                    SELECT prestamo_id, fecha
                    FROM abonos
                     WHERE tipo NOT IN (
                          'total', 'capital_interes', 'refinanciamiento',
                          'consolidacion',
                         'condonacion_capital', 'condonacion_interes'
                     )
                    GROUP BY prestamo_id, fecha
                    UNION ALL
                    SELECT prestamo_id, fecha
                    FROM abonos
                     WHERE tipo IN ('total', 'capital_interes')
                )
            """
            row = execute_query(query, one=True)

        return row[0] if row else 0

    def get_total_recovered_this_month(self) -> Decimal:
        """Obtiene el efectivo cobrado en pagos reales durante este mes."""
        query = """
            SELECT COALESCE(SUM(monto), 0)
            FROM abonos
            WHERE strftime('%Y-%m', fecha) = strftime('%Y-%m', ?)
            AND tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
              AND date(fecha) <= date(?)
        """
        today = date.today().isoformat()
        row = execute_query(query, (today, today), one=True)
        return Decimal(str(row[0])) if row else Decimal("0")

    def get_total_recovered(self) -> Decimal:
        """Obtiene todo el efectivo cobrado en pagos reales."""
        query = """
            SELECT COALESCE(SUM(monto), 0)
            FROM abonos
            WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
              AND date(fecha) <= date(?)
        """
        row = execute_query(query, (date.today().isoformat(),), one=True)
        return Decimal(str(row[0])) if row else Decimal("0")

    def get_total_capital_recovered(self) -> Decimal:
        """Obtiene el capital aplicado a pagos reales, sin intereses."""
        query = """
            SELECT COALESCE(SUM(
                CASE
                    WHEN tipo = 'capital' THEN monto
                    WHEN tipo IN ('total', 'mixto', 'capital_interes')
                        THEN COALESCE(monto_capital, 0)
                    ELSE 0
                END
            ), 0)
            FROM abonos
            WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
              AND date(fecha) <= date(?)
        """
        row = execute_query(query, (date.today().isoformat(),), one=True)
        return Decimal(str(row[0])) if row else Decimal("0")

    def get_total_interest_collected(self) -> Decimal:
        """
        Obtiene el total de intereses cobrados (ganancias).

        Returns:
            Total de ganancias por intereses
        """
        query = """
            SELECT COALESCE(SUM(
                CASE
                    WHEN tipo = 'interes' THEN monto
                    WHEN tipo IN ('total', 'mixto', 'capital_interes')
                        THEN COALESCE(monto_interes, 0)
                    ELSE 0
                END
                + COALESCE(monto_interes_extra, 0)
                + COALESCE(monto_interes_mora, 0)
            ), 0)
            FROM abonos
            WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
              AND date(fecha) <= date(?)
        """
        row = execute_query(query, (date.today().isoformat(),), one=True)
        return Decimal(str(row[0])) if row else Decimal("0")

    def get_monthly_earnings(self, months: int = 12) -> List[Dict[str, Any]]:
        """
        Obtiene ganancias por intereses agrupadas por mes.

        Args:
            months: Número de meses a obtener

        Returns:
            Lista de diccionarios con mes y ganancias
        """
        query = """
            SELECT
                strftime('%Y-%m', fecha) as mes,
                SUM(
                    CASE
                        WHEN tipo = 'interes' THEN monto
                        WHEN tipo IN ('total', 'mixto', 'capital_interes')
                            THEN COALESCE(monto_interes, 0)
                        ELSE 0
                    END
                    + COALESCE(monto_interes_extra, 0)
                    + COALESCE(monto_interes_mora, 0)
                ) as ganancias
            FROM abonos
            WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
              AND date(fecha) <= date(?)
            GROUP BY strftime('%Y-%m', fecha)
            ORDER BY mes DESC
            LIMIT ?
        """
        rows = execute_query(query, (date.today().isoformat(), months))
        return [{"mes": row[0], "ganancia": Decimal(str(row[1]))} for row in rows]

    # =========================================================================
    # OPERACIONES DE ESCRITURA
    # =========================================================================

    def create_payment(
        self,
        prestamo_id: int,
        monto: float,
        fecha: str,
        tipo: str = "total",
        observaciones: str = "",
        monto_capital: float = 0,
        monto_interes: float = 0,
        monto_interes_extra: float = 0,
        monto_interes_mora: float = 0,
    ) -> int:
        """
        Crea un nuevo abono.

        Returns:
            ID del abono creado
        """
        query = """
            INSERT INTO abonos
            (prestamo_id, monto, fecha, tipo, observaciones,
             monto_capital, monto_interes, monto_interes_extra, monto_interes_mora)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            prestamo_id,
            monto,
            fecha,
            tipo,
            observaciones,
            monto_capital,
            monto_interes,
            monto_interes_extra,
            monto_interes_mora,
        )

        payment_id = execute_write(query, params)
        logger.info(
            f"Abono creado: ID={payment_id}, Préstamo={prestamo_id}, Monto={monto}"
        )

        return payment_id

    def delete_by_loan(self, prestamo_id: int) -> int:
        """
        Elimina todos los abonos de un préstamo.

        Args:
            prestamo_id: ID del préstamo

        Returns:
            Número de abonos eliminados
        """
        query = "DELETE FROM abonos WHERE prestamo_id = ?"
        return execute_write(query, (prestamo_id,))

    def get_condonations(self, prestamo_id: int) -> Dict[str, Decimal]:
        """
        Obtiene las condonaciones activas de un préstamo.

        Args:
            prestamo_id: ID del préstamo

        Returns:
            Diccionario con capital e intereses condonados
        """
        query = """
            SELECT
                SUM(CASE WHEN tipo = 'condonacion_capital'
                    THEN monto ELSE 0 END) as capital,
                SUM(CASE WHEN tipo = 'condonacion_interes'
                    THEN monto ELSE 0 END) as interes
            FROM abonos
            WHERE prestamo_id = ?
        """
        row = execute_query(query, (prestamo_id,), one=True)
        return {
            "capital": Decimal(str(row[0] or 0)),
            "interes": Decimal(str(row[1] or 0)),
        }


# =============================================================================
# SINGLETON
# =============================================================================

_payment_repository_instance = None


def get_payment_repository() -> PaymentRepository:
    """Obtiene la instancia singleton del repositorio de pagos."""
    global _payment_repository_instance
    if _payment_repository_instance is None:
        _payment_repository_instance = PaymentRepository()
    return _payment_repository_instance
