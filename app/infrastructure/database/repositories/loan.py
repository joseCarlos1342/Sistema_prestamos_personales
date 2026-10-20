# -*- coding: utf-8 -*-
"""
Repositorio de Préstamos
========================

Operaciones de base de datos para préstamos.
Implementa el patrón Repository sobre SQLite.

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from typing import Dict, Any, List, Optional, Tuple
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
import json
import logging

from app.infrastructure.database.repositories.base import BaseRepository
from app.infrastructure.database.connection import (
    chunked,
    get_transaction,
    execute_query,
    execute_write,
)
from app.domain.entities import Prestamo, EstadoPrestamo, FrecuenciaPago
from app.utils.normalization import normalize_client_name

logger = logging.getLogger(__name__)


def _invalidate_statistics_cache() -> None:
    """Invalida los KPIs cuando cambia un préstamo."""
    try:
        from app.domain.services.statistics import invalidar_cache_estadisticas

        invalidar_cache_estadisticas()
    except ImportError:
        pass


class LoanRepository(BaseRepository[Prestamo]):
    """
    Repositorio para operaciones con préstamos.

    Maneja todas las operaciones CRUD y consultas especializadas
    para la entidad Prestamo.
    """

    table_name = "prestamos"
    entity_class = Prestamo

    def _row_to_entity(self, row: Any) -> Prestamo:
        """Convierte una fila de BD a entidad Prestamo."""

        # Helper para conversión segura a Decimal
        def to_decimal(val):
            if val is None:
                return Decimal("0")
            return Decimal(str(val))

        # Convertir cuotas 0 a None (para préstamos creados offline)
        cuotas_raw = (
            row["cuotas"]
            if hasattr(row, "keys")
            else (row[6] if len(row) > 6 else None)
        )
        # Manejar casos: None, string vacío, "0", 0, etc.
        if cuotas_raw is None or cuotas_raw == "" or cuotas_raw == "None":
            cuotas = None
        else:
            try:
                cuotas_int = int(cuotas_raw)
                cuotas = None if cuotas_int <= 0 else cuotas_int
            except (ValueError, TypeError):
                cuotas = None

        return Prestamo(
            id=row["id"] if hasattr(row, "keys") else row[0],
            nombre_cliente=(row["nombre_cliente"] if hasattr(row, "keys") else row[1]),
            monto=to_decimal(row["monto"] if hasattr(row, "keys") else row[2]),
            interes=to_decimal(row["interes"] if hasattr(row, "keys") else row[3]),
            fecha=self._parse_date(row["fecha"] if hasattr(row, "keys") else row[4])
            or date.today(),
            observaciones=(
                row["observaciones"] if hasattr(row, "keys") else row[5] or ""
            ),
            cuotas=cuotas,
            frecuencia_pago=self._parse_frecuencia(
                row["frecuencia_pago"]
                if hasattr(row, "keys")
                else (row[7] if len(row) > 7 else None)
            ),
            fecha_vencimiento=self._parse_date(
                row["fecha_vencimiento"]
                if hasattr(row, "keys")
                else (row[8] if len(row) > 8 else None)
            ),
            estado=self._parse_estado(
                row["estado"]
                if hasattr(row, "keys")
                else (row[9] if len(row) > 9 else None)
            ),
        )

    def _entity_to_dict(self, entity: Prestamo) -> Dict[str, Any]:
        """Convierte entidad Prestamo a diccionario para BD."""
        return {
            "id": entity.id,
            "nombre_cliente": entity.nombre_cliente,
            "monto": float(entity.monto),
            "interes": float(entity.interes),
            "fecha": entity.fecha.isoformat() if entity.fecha else None,
            "observaciones": entity.observaciones,
            "cuotas": entity.cuotas,
            "frecuencia_pago": (
                entity.frecuencia_pago.value if entity.frecuencia_pago else "mensual"
            ),
            "fecha_vencimiento": (
                entity.fecha_vencimiento.isoformat()
                if entity.fecha_vencimiento
                else None
            ),
            "estado": entity.estado.value if entity.estado else "activo",
        }

    @staticmethod
    def _parse_date(value) -> Optional[date]:
        """Parsea una fecha de varios formatos."""
        if value is None:
            return None
        if isinstance(value, date):
            return value
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, str):
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None
        return None

    @staticmethod
    def _parse_frecuencia(value) -> FrecuenciaPago:
        """Parsea frecuencia de pago."""
        if value is None:
            return FrecuenciaPago.MENSUAL
        if isinstance(value, FrecuenciaPago):
            return value
        try:
            return FrecuenciaPago(value)
        except ValueError:
            return FrecuenciaPago.MENSUAL

    @staticmethod
    def _parse_estado(value) -> EstadoPrestamo:
        """Parsea estado de préstamo."""
        if value is None:
            return EstadoPrestamo.ACTIVO
        if isinstance(value, EstadoPrestamo):
            return value
        try:
            return EstadoPrestamo(value)
        except ValueError as exc:
            raise ValueError(f"Estado de préstamo no reconocido: {value}") from exc

    # =========================================================================
    # OPERACIONES ESPECIALIZADAS DE LECTURA
    # =========================================================================

    def get_all(
        self,
        limit: int = 1000,
        offset: int = 0,
        include_all_states: bool = False,
    ) -> List[Prestamo]:
        """
        Obtiene todos los préstamos con paginación, ordenados por ID descendente.

        Args:
            limit: Límite de resultados
            offset: Offset para paginación
            include_all_states: Si True, incluye consolidados y refinanciados
        """
        if include_all_states:
            # nosemgrep: python.lang.security.audit.hardcoded-sql-expression
            query = f"""
                SELECT * FROM {self.table_name}
                ORDER BY id DESC LIMIT ? OFFSET ?
            """
        else:
            # nosemgrep: python.lang.security.audit.hardcoded-sql-expression
            query = f"""
                SELECT * FROM {self.table_name}
                WHERE COALESCE(estado, 'activo') NOT IN (
                    'refinanciado', 'consolidado', 'anulado'
                )
                ORDER BY id DESC LIMIT ? OFFSET ?
            """
        rows = execute_query(query, (limit, offset))
        return [self._row_to_entity(row) for row in rows]

    def get_paginated_with_count(
        self,
        page: int = 1,
        per_page: int = 10,
        include_all_states: bool = False,
        search: str = "",
        frecuencia: str = "",
        estado_filtro: str = "todos",
    ) -> tuple:
        """
        Obtiene préstamos paginados con conteo total.

        OPTIMIZACIÓN: Usa LIMIT/OFFSET a nivel SQL para evitar cargar
        toda la base de datos en memoria.

        Args:
            page: Número de página (1-indexed)
            per_page: Resultados por página
            include_all_states: Si incluir consolidados y refinanciados
            search: Búsqueda por nombre de cliente
            frecuencia: Filtro por frecuencia de pago
            estado_filtro: Filtro por estado ('todos', 'activos', 'pagados', etc.)

        Returns:
            Tupla (lista_prestamos, total_count, total_pages)
        """
        # Construir condiciones WHERE dinámicamente
        conditions = []
        params = []

        # Filtro de estados especiales
        if not include_all_states and estado_filtro not in (
            "consolidados",
            "refinanciados",
        ):
            conditions.append(
                "COALESCE(estado, 'activo') NOT IN "
                "('refinanciado', 'consolidado', 'anulado')"
            )

        # Filtro por estado específico
        if estado_filtro == "activos":
            conditions.append("estado = 'activo'")
        elif estado_filtro == "pagados":
            conditions.append("estado = 'pagado'")
        elif estado_filtro == "consolidados":
            conditions.append("estado = 'consolidado'")
        elif estado_filtro == "refinanciados":
            conditions.append("estado = 'refinanciado'")
        elif estado_filtro == "anulados":
            conditions.append("estado = 'anulado'")

        # Búsqueda por nombre
        if search:
            conditions.append(
                "NORMALIZE(nombre_cliente) LIKE '%' || NORMALIZE(?) || '%'"
            )
            params.append(search)

        # Filtro por frecuencia
        if frecuencia:
            conditions.append("frecuencia_pago = ?")
            params.append(frecuencia)

        # Construir WHERE clause
        where_clause = ""
        if conditions:
            where_clause = "WHERE " + " AND ".join(conditions)

        # Query para contar total
        # nosemgrep: python.lang.security.audit.hardcoded-sql-expression
        count_query = f"SELECT COUNT(*) FROM {self.table_name} {where_clause}"
        count_result = execute_query(count_query, tuple(params), one=True)
        total_count = count_result[0] if count_result else 0

        # Calcular paginación
        total_pages = (total_count + per_page - 1) // per_page if total_count > 0 else 1
        page = max(1, min(page, total_pages))
        offset = (page - 1) * per_page

        # Query para obtener datos paginados
        # nosemgrep: python.lang.security.audit.hardcoded-sql-expression
        data_query = f"""
            SELECT * FROM {self.table_name}
            {where_clause}
            ORDER BY id DESC
            LIMIT ? OFFSET ?
        """
        data_params = tuple(params) + (per_page, offset)
        rows = execute_query(data_query, data_params)

        prestamos = [self._row_to_entity(row) for row in rows]

        return prestamos, total_count, total_pages

    def get_active_loans(self) -> List[Prestamo]:
        """
        Obtiene todos los préstamos activos (excluyendo pagados, refinanciados y
        consolidados).

        Returns:
            Lista de préstamos con estado 'activo' únicamente
        """
        query = """
            SELECT * FROM prestamos
            WHERE estado = 'activo'
            ORDER BY fecha DESC
        """
        rows = execute_query(query)
        return [self._row_to_entity(row) for row in rows]

    def get_active_loans_page(
        self, limit: int = 500, offset: int = 0
    ) -> Tuple[List[Prestamo], int]:
        """Obtiene una página de préstamos activos para sincronización offline."""
        limit = max(1, min(limit, 1000))
        offset = max(0, offset)
        total_row = execute_query(
            "SELECT COUNT(*) FROM prestamos WHERE estado = 'activo'", one=True
        )
        rows = execute_query(
            """
            SELECT * FROM prestamos
            WHERE estado = 'activo'
            ORDER BY fecha DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        return [self._row_to_entity(row) for row in rows], int(total_row[0] or 0)

    def get_by_client(
        self, nombre_cliente: str, include_refinanced: bool = False
    ) -> List[Prestamo]:
        """
        Obtiene préstamos de un cliente específico.

        Args:
            nombre_cliente: Nombre del cliente
            include_refinanced: Si incluir préstamos refinanciados

        Returns:
            Lista de préstamos del cliente
        """
        if include_refinanced:
            query = """
                SELECT * FROM prestamos
                WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?)
                ORDER BY fecha DESC
            """
        else:
            query = """
                SELECT * FROM prestamos
                WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?) AND estado NOT IN
                ('refinanciado', 'consolidado', 'anulado')
                ORDER BY fecha DESC
            """

        rows = execute_query(query, (nombre_cliente.strip(),))
        return [self._row_to_entity(row) for row in rows]

    def get_by_status(self, estado: EstadoPrestamo) -> List[Prestamo]:
        """
        Obtiene préstamos por estado.

        Args:
            estado: Estado a filtrar

        Returns:
            Lista de préstamos con ese estado
        """
        query = "SELECT * FROM prestamos WHERE estado = ? ORDER BY fecha DESC"
        rows = execute_query(query, (estado.value,))
        return [self._row_to_entity(row) for row in rows]

    def get_expiring_soon(self, days: int = 3) -> List[Prestamo]:
        """
        Obtiene préstamos próximos a vencer.

        Args:
            days: Días de anticipación

        Returns:
            Lista de préstamos próximos a vencer
        """
        query = """
            SELECT * FROM prestamos
            WHERE estado = 'activo'
            AND fecha_vencimiento IS NOT NULL
            AND fecha_vencimiento <= date('now', '+' || ? || ' days')
            AND fecha_vencimiento >= date('now')
            ORDER BY fecha_vencimiento
        """
        rows = execute_query(query, (days,))
        return [self._row_to_entity(row) for row in rows]

    def get_overdue(self) -> List[Prestamo]:
        """
        Obtiene préstamos vencidos (con saldo pendiente).

        Returns:
            Lista de préstamos vencidos
        """
        query = """
            SELECT * FROM prestamos
            WHERE estado = 'activo'
            AND fecha_vencimiento IS NOT NULL
            AND fecha_vencimiento < date('now')
            ORDER BY fecha_vencimiento
        """
        rows = execute_query(query)
        return [self._row_to_entity(row) for row in rows]

    def get_unique_clients(self) -> List[str]:
        """
        Obtiene lista de clientes únicos.

        Returns:
            Lista de nombres de clientes
        """
        query = """
            SELECT DISTINCT nombre_cliente
            FROM prestamos
            ORDER BY nombre_cliente
        """
        rows = execute_query(query)
        return [row[0] for row in rows]

    def get_payment_counts(self, loan_ids: List[int]) -> Dict[int, int]:
        """Obtiene el número de abonos por préstamo para acciones seguras."""
        if not loan_ids:
            return {}

        counts: Dict[int, int] = {}
        for loan_id_chunk in chunked(loan_ids):
            placeholders = ", ".join("?" for _ in loan_id_chunk)
            rows = execute_query(
                f"""
                SELECT prestamo_id, COUNT(*)
                FROM abonos
                WHERE prestamo_id IN ({placeholders})
                GROUP BY prestamo_id
                """,
                tuple(loan_id_chunk),
            )
            counts.update({int(row[0]): int(row[1]) for row in rows})

        return counts

    def count_by_status(self) -> Dict[str, int]:
        """
        Cuenta préstamos por estado.

        Returns:
            Diccionario con conteos por estado
        """
        query = """
            SELECT estado, COUNT(*) as count
            FROM prestamos
            GROUP BY estado
        """
        rows = execute_query(query)
        return {row[0] or "activo": row[1] for row in rows}

    def get_total_invested(self) -> Decimal:
        """
        Obtiene el total de capital invertido en préstamos activos.

        Returns:
            Suma total de montos
        """
        query = """
            SELECT COALESCE(SUM(monto), 0)
            FROM prestamos
            WHERE estado IN ('activo', 'pagado')
        """
        row = execute_query(query, one=True)
        return Decimal(str(row[0])) if row else Decimal("0")

    def get_loans_this_month(self) -> int:
        """
        Cuenta préstamos entregados este mes.

        Returns:
            Número de préstamos
        """
        query = """
            SELECT COUNT(*) FROM prestamos
            WHERE strftime('%Y-%m', fecha) = strftime('%Y-%m', 'now')
        """
        row = execute_query(query, one=True)
        return row[0] if row else 0

    def get_loans_this_month_detailed(self) -> List[Prestamo]:
        """
        Obtiene lista de préstamos entregados este mes con todos sus detalles.

        Returns:
            Lista de préstamos creados este mes
        """
        query = """
            SELECT * FROM prestamos
            WHERE strftime('%Y-%m', fecha) = strftime('%Y-%m', 'now')
            ORDER BY fecha DESC
        """
        rows = execute_query(query)
        return [self._row_to_entity(row) for row in rows]

    # =========================================================================
    # OPERACIONES DE ESCRITURA ESPECIALIZADAS
    # =========================================================================

    def create_loan(
        self,
        nombre_cliente: str,
        monto: float,
        interes: float,
        fecha: str,
        observaciones: str = "",
        cuotas: Optional[int] = None,
        frecuencia_pago: str = "mensual",
        fecha_vencimiento: Optional[str] = None,
    ) -> int:
        """
        Crea un nuevo préstamo.

        Args:
            nombre_cliente: Nombre del cliente
            monto: Monto del préstamo
            interes: Tasa de interés (decimal)
            fecha: Fecha del préstamo (YYYY-MM-DD)
            observaciones: Notas adicionales
            cuotas: Número de cuotas (opcional)
            frecuencia_pago: Frecuencia de pago
            fecha_vencimiento: Fecha de vencimiento (opcional)

        Returns:
            ID del préstamo creado
        """
        # Normalizar nombre: quitar acentos, espacios extra, capitalizar
        nombre_cliente = normalize_client_name(nombre_cliente)

        query = """
            INSERT INTO prestamos
            (nombre_cliente, monto, interes, fecha, observaciones,
             cuotas, frecuencia_pago, fecha_vencimiento, estado)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'activo')
        """
        params = (
            nombre_cliente,
            monto,
            interes,
            fecha,
            observaciones,
            cuotas,
            frecuencia_pago,
            fecha_vencimiento,
        )

        loan_id = execute_write(query, params)
        logger.info(
            f"Préstamo creado: ID={loan_id}, Cliente={nombre_cliente}, Monto={monto}"
        )

        # Invalidar caché de estadísticas
        try:
            from app.domain.services.statistics import (
                invalidar_cache_estadisticas,
            )

            invalidar_cache_estadisticas()
        except ImportError:
            pass

        return loan_id

    def update_loan(
        self,
        loan_id: int,
        nombre_cliente: str,
        monto: float,
        interes: float,
        fecha: str,
        observaciones: str = "",
        cuotas: Optional[int] = None,
        frecuencia_pago: str = "mensual",
        fecha_vencimiento: Optional[str] = None,
    ) -> bool:
        """
        Actualiza un préstamo existente.

        Returns:
            True si se actualizó, False si no existía
        """
        current = execute_query(
            "SELECT estado FROM prestamos WHERE id = ?", (loan_id,), one=True
        )
        if not current:
            return False
        if current[0] != EstadoPrestamo.ACTIVO.value:
            raise ValueError(
                "Los préstamos cerrados solo pueden cambiarse mediante reversión"
            )
        payment_count = execute_query(
            "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?", (loan_id,), one=True
        )
        if payment_count and payment_count[0] > 0:
            raise ValueError(
                "No se pueden modificar las condiciones de un préstamo con abonos"
            )
        derived = execute_query(
            """
            SELECT EXISTS(
                SELECT 1 FROM refinanciamientos
                WHERE prestamo_refinanciado_id = ?
                UNION ALL
                SELECT 1 FROM consolidaciones
                WHERE prestamo_consolidado_id = ?
            )
            """,
            (loan_id, loan_id),
            one=True,
        )
        if derived and derived[0]:
            raise ValueError(
                "Los préstamos derivados solo se modifican mediante reversión"
            )

        # Normalizar nombre: quitar acentos, espacios extra, capitalizar
        nombre_cliente = normalize_client_name(nombre_cliente)

        query = """
            UPDATE prestamos SET
                nombre_cliente = ?,
                monto = ?,
                interes = ?,
                fecha = ?,
                observaciones = ?,
                cuotas = ?,
                frecuencia_pago = ?,
                fecha_vencimiento = ?
            WHERE id = ?
        """
        params = (
            nombre_cliente,
            monto,
            interes,
            fecha,
            observaciones,
            cuotas,
            frecuencia_pago,
            fecha_vencimiento,
            loan_id,
        )

        affected = execute_write(query, params)
        if affected:
            logger.info(f"Préstamo actualizado: ID={loan_id}")
            _invalidate_statistics_cache()
        return affected > 0

    def update(self, entity_id: int, **kwargs) -> bool:
        """Actualiza un préstamo e invalida las métricas derivadas."""
        current = execute_query(
            "SELECT estado FROM prestamos WHERE id = ?", (entity_id,), one=True
        )
        if not current:
            return False
        closed_states = {
            EstadoPrestamo.PAGADO.value,
            EstadoPrestamo.REFINANCIADO.value,
            EstadoPrestamo.CONSOLIDADO.value,
            EstadoPrestamo.ANULADO.value,
        }
        if current[0] in closed_states and any(
            key != "estado" for key in kwargs
        ):
            raise ValueError(
                "Los préstamos cerrados solo cambian mediante reversión"
            )
        affected = super().update(entity_id, **kwargs)
        if affected:
            _invalidate_statistics_cache()
        return affected

    def update_status(self, loan_id: int, estado: EstadoPrestamo) -> bool:
        """
        Actualiza el estado de un préstamo.

        Args:
            loan_id: ID del préstamo
            estado: Nuevo estado

        Returns:
            True si se actualizó
        """
        current = execute_query(
            "SELECT estado FROM prestamos WHERE id = ?", (loan_id,), one=True
        )
        if not current:
            return False
        if current[0] != estado.value:
            raise ValueError(
                "Los estados solo cambian mediante una operación financiera explícita"
            )
        return self.update(loan_id, estado=estado.value)

    def mark_as_paid(self, loan_id: int) -> bool:
        """
        Marca un préstamo como pagado.

        Args:
            loan_id: ID del préstamo

        Returns:
            True si se actualizó
        """
        return self.update_status(loan_id, EstadoPrestamo.PAGADO)

    def mark_as_refinanced(self, loan_id: int) -> bool:
        """
        Marca un préstamo como refinanciado.

        Args:
            loan_id: ID del préstamo

        Returns:
            True si se actualizó
        """
        return self.update_status(loan_id, EstadoPrestamo.REFINANCIADO)

    def mark_as_consolidated(self, loan_id: int) -> bool:
        """
        Marca un préstamo como consolidado.

        Args:
            loan_id: ID del préstamo

        Returns:
            True si se actualizó
        """
        return self.update_status(loan_id, EstadoPrestamo.CONSOLIDADO)

    def update_condonations(
        self,
        loan_id: int,
        interes_condonado: Optional[float] = None,
        capital_condonado: Optional[float] = None,
    ) -> bool:
        """
        Actualiza los montos de condonación de un préstamo.

        Args:
            loan_id: ID del préstamo
            interes_condonado: Nuevo monto total de interés condonado
            capital_condonado: Nuevo monto total de capital condonado

        Returns:
            True si se actualizó al menos un campo
        """
        updates = []
        params = []

        for value in (interes_condonado, capital_condonado):
            if value is None:
                continue
            try:
                decimal_value = Decimal(str(value))
            except (InvalidOperation, ValueError, TypeError) as exc:
                raise ValueError("El monto de condonación no es válido") from exc
            if not decimal_value.is_finite() or decimal_value < 0:
                raise ValueError("El monto de condonación no puede ser negativo")

        if interes_condonado is not None:
            updates.append("interes_corriente_condonado = ?")
            params.append(interes_condonado)

        if capital_condonado is not None:
            updates.append("capital_condonado = ?")
            params.append(capital_condonado)

        if not updates:
            return False

        query = (
            f"UPDATE prestamos SET {', '.join(updates)} "
            "WHERE id = ? AND estado = 'activo'"
        )
        params.append(loan_id)

        affected = execute_write(query, tuple(params)) > 0
        if affected:
            _invalidate_statistics_cache()
        return affected

    def get_condonations(self, loan_id: int) -> Dict[str, Decimal]:
        """
        Obtiene los montos actuales de condonación.
        """
        query = "SELECT interes_corriente_condonado, capital_condonado FROM prestamos WHERE id = ?"  # noqa: E501
        row = execute_query(query, (loan_id,), one=True)

        return {
            "interes_corriente": (Decimal(str(row[0] or "0")) if row else Decimal("0")),
            "capital": Decimal(str(row[1] or "0")) if row else Decimal("0"),
        }

    def delete_with_related(self, loan_id: int) -> bool:
        """
        Elimina un préstamo y todos sus registros relacionados.

        IMPORTANTE: Elimina en orden correcto para respetar foreign keys.

        Args:
            loan_id: ID del préstamo

        Returns:
            True si se eliminó correctamente
        """
        with get_transaction() as conn:
            cursor = conn.cursor()

            state_row = cursor.execute(
                "SELECT estado FROM prestamos WHERE id = ?", (loan_id,)
            ).fetchone()
            if not state_row:
                return False
            if state_row[0] != EstadoPrestamo.ACTIVO.value:
                raise ValueError(
                    "Solo se pueden eliminar préstamos activos; use una reversión"
                )
            payment_row = cursor.execute(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?", (loan_id,)
            ).fetchone()
            if payment_row and payment_row[0] > 0:
                raise ValueError(
                    "No se pueden eliminar préstamos con historial de abonos"
                )
            derived_row = cursor.execute(
                """
                SELECT EXISTS(
                    SELECT 1 FROM refinanciamientos
                    WHERE prestamo_refinanciado_id = ?
                    UNION ALL
                    SELECT 1 FROM consolidaciones
                    WHERE prestamo_consolidado_id = ?
                )
                """,
                (loan_id, loan_id),
            ).fetchone()
            if derived_row and derived_row[0]:
                raise ValueError(
                    "Los préstamos derivados solo se eliminan mediante reversión"
                )

            # Tablas relacionadas a limpiar (orden importa)
            related_tables = [
                ("abonos", "prestamo_id"),
                ("prestamos_riesgo", "prestamo_id"),
                ("consolidaciones", "prestamo_consolidado_id"),
                ("consolidacion_prestamos", "prestamo_original_id"),
                ("movimientos_proyectados", "prestamo_id"),
                ("refinanciamientos", "prestamo_original_id"),
                ("refinanciamientos", "prestamo_refinanciado_id"),
            ]

            for table, column in related_tables:
                try:
                    # Verificar si la tabla existe antes de intentar borrar
                    check_query = "SELECT name FROM sqlite_master WHERE type='table' AND name=?"  # noqa: E501
                    table_exists = cursor.execute(check_query, (table,)).fetchone()

                    if table_exists:
                        # nosemgrep: python.lang.security.audit.formatted-sql-
                        # query.formatted-sql-query,
                        # python.sqlalchemy.security.sqlalchemy-execute-raw-
                        # query.sqlalchemy-execute-raw-query
                        cursor.execute(
                            f"DELETE FROM {table} WHERE {column} = ?",
                            (loan_id,),
                        )
                except Exception as e:
                    logger.warning(f"Error al limpiar tabla relacionada {table}: {e}")

            # Eliminar el préstamo
            cursor.execute("DELETE FROM prestamos WHERE id = ?", (loan_id,))
            deleted = cursor.rowcount > 0

            if deleted:
                logger.info(
                    f"Préstamo eliminado con registros relacionados: ID={loan_id}"
                )

            return deleted

    def annul_loan(
        self,
        loan_id: int,
        reason: str,
        actor: str = "sistema",
    ) -> bool:
        """Anula un préstamo activo sin borrar su historial financiero.

        La transición y su registro de auditoría se ejecutan en la misma
        transacción para evitar estados anulados sin trazabilidad.
        """
        normalized_reason = reason.strip()
        if not normalized_reason:
            raise ValueError("El motivo de anulación es obligatorio")
        if len(normalized_reason) > 200:
            raise ValueError("El motivo de anulación no puede superar 200 caracteres")

        normalized_actor = actor.strip() or "sistema"
        with get_transaction() as conn:
            cursor = conn.cursor()
            loan_row = cursor.execute(
                "SELECT estado, nombre_cliente FROM prestamos WHERE id = ?",
                (loan_id,),
            ).fetchone()
            if not loan_row:
                return False
            if loan_row[0] != EstadoPrestamo.ACTIVO.value:
                raise ValueError("Solo se pueden anular préstamos activos")

            payment_count = cursor.execute(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?",
                (loan_id,),
            ).fetchone()[0]
            if payment_count == 0:
                raise ValueError(
                    "Los préstamos sin historial pueden eliminarse directamente"
                )

            cursor.execute(
                """
                UPDATE prestamos
                SET estado = ?
                WHERE id = ? AND estado = ?
                """,
                (
                    EstadoPrestamo.ANULADO.value,
                    loan_id,
                    EstadoPrestamo.ACTIVO.value,
                ),
            )
            if cursor.rowcount != 1:
                return False

            logs_table = cursor.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table' AND name = 'logs'
                """
            ).fetchone()
            if not logs_table:
                raise RuntimeError(
                    "No se puede anular sin la tabla de auditoría disponible"
                )

            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            detail = (
                f"Préstamo #{loan_id} de {loan_row[1]} anulado. "
                f"Motivo: {normalized_reason}"
            )
            audit_data = json.dumps(
                {
                    "prestamo_id": loan_id,
                    "cliente": loan_row[1],
                    "actor": normalized_actor,
                    "motivo": normalized_reason,
                    "estado_anterior": EstadoPrestamo.ACTIVO.value,
                    "estado_nuevo": EstadoPrestamo.ANULADO.value,
                },
                ensure_ascii=False,
            )
            cursor.execute(
                """
                INSERT INTO logs (fecha, accion, detalle, datos_json)
                VALUES (?, ?, ?, ?)
                """,
                (timestamp, "PRESTAMO_ANULADO", detail, audit_data),
            )

            _invalidate_statistics_cache()
            return True


# =============================================================================
# SINGLETON PARA ACCESO GLOBAL
# =============================================================================

_loan_repository_instance = None


def get_loan_repository() -> LoanRepository:
    """
    Obtiene la instancia singleton del repositorio de préstamos.

    Returns:
        Instancia de LoanRepository
    """
    global _loan_repository_instance
    if _loan_repository_instance is None:
        _loan_repository_instance = LoanRepository()
    return _loan_repository_instance
