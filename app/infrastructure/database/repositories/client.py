# -*- coding: utf-8 -*-
"""
Repositorio de Clientes
=======================

Operaciones de base de datos para clientes.
Gestiona el scoring crediticio y estadísticas de clientes.

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from typing import Any, Dict, List, Optional, Tuple
from decimal import Decimal
from datetime import date, datetime
import logging

from app.infrastructure.database.repositories.base import BaseRepository
from app.infrastructure.database.connection import (
    get_transaction,
    execute_query,
    execute_write,
)
from app.domain.entities import Cliente
from app.utils.normalization import normalize_client_name

logger = logging.getLogger(__name__)


class ClientRepository(BaseRepository[Cliente]):
    """
    Repositorio para operaciones con clientes.

    Gestiona la tabla 'clientes' con información de scoring
    y estadísticas calculadas.
    """

    table_name = "clientes"
    entity_class = Cliente

    def _row_to_entity(self, row: Any) -> Cliente:
        """Convierte una fila de BD a entidad Cliente."""
        is_row = hasattr(row, "keys")
        return Cliente(
            id=row["id"] if is_row else row[0],
            nombre=row["nombre"] if is_row else row[1],
            puntaje_crediticio=int(
                row["puntaje_crediticio"] if is_row else row[3] or 500
            ),
            total_prestamos_historicos=int(
                row["total_prestamos_historicos"] if is_row else row[5] or 0
            ),
            total_abonado_historico=Decimal(
                str(row["total_abonado_historico"] if is_row else row[6] or 0)
            ),
            promedio_dias_pago=float(
                row["promedio_dias_pago"] if is_row else row[7] or 0
            ),
            prestamos_activos=int(
                row["prestamos_activos"] if is_row else (row[9] if len(row) > 9 else 0)
            ),
            prestamos_finalizados=int(
                row["prestamos_finalizados"]
                if is_row
                else (row[8] if len(row) > 8 else 0)
            ),
            categoria_riesgo=(
                row["categoria_riesgo"]
                if is_row
                else (row[4] if len(row) > 4 else "MEDIO")
            ),
            fecha_registro=self._parse_date(
                row["fecha_registro"] if is_row else row[2]
            ),
            ultimo_prestamo=self._parse_date(
                row["ultimo_prestamo"]
                if is_row
                else (row[10] if len(row) > 10 else None)
            ),
            observaciones_cliente=(
                row["observaciones_cliente"]
                if is_row
                else (row[11] if len(row) > 11 else "")
            ),
        )

    def _entity_to_dict(self, entity: Cliente) -> Dict[str, Any]:
        """Convierte entidad Cliente a diccionario para BD."""
        return {
            "id": entity.id,
            "nombre": entity.nombre,
            "puntaje_crediticio": entity.puntaje_crediticio,
            "total_prestamos_historicos": entity.total_prestamos_historicos,
            "total_abonado_historico": float(entity.total_abonado_historico),
            "promedio_dias_pago": entity.promedio_dias_pago,
            "prestamos_activos": entity.prestamos_activos,
            "prestamos_finalizados": entity.prestamos_finalizados,
            "categoria_riesgo": entity.categoria_riesgo,
            "fecha_registro": (
                entity.fecha_registro.isoformat() if entity.fecha_registro else None
            ),
            "ultimo_prestamo": (
                entity.ultimo_prestamo.isoformat() if entity.ultimo_prestamo else None
            ),
            "observaciones_cliente": entity.observaciones_cliente,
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

    # =========================================================================
    # OPERACIONES ESPECIALIZADAS
    # =========================================================================

    def get_or_create(self, nombre: str) -> Cliente:
        """
        Obtiene un cliente por nombre o lo crea si no existe.

        Args:
            nombre: Nombre del cliente

        Returns:
            Cliente existente o nuevo
        """
        query = "SELECT * FROM clientes WHERE NORMALIZE(nombre) = NORMALIZE(?) LIMIT 1"
        row = execute_query(query, (nombre,), one=True)
        if row:
            return self._row_to_entity(row)

        # Crear nuevo cliente con datos iniciales
        nombre = normalize_client_name(nombre)
        stats = self._calcular_estadisticas_cliente(nombre)

        with get_transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO clientes
                (nombre, puntaje_crediticio, total_prestamos_historicos,
                total_abonado_historico,
                 promedio_dias_pago, fecha_registro, ultimo_prestamo)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    nombre,
                    stats["puntaje"],
                    stats["total_prestamos"],
                    stats["total_abonos"],
                    stats["promedio_dias_pago"],
                    stats["fecha_primer_prestamo"],
                    stats["fecha_ultimo_prestamo"],
                ),
            )
            cliente_id = cursor.lastrowid

        return self.get_by_id(cliente_id)

    def get_by_name(self, nombre: str) -> Optional[Cliente]:
        """
        Obtiene un cliente por su nombre.

        Args:
            nombre: Nombre del cliente

        Returns:
            Cliente o None
        """
        query = f"SELECT * FROM {self.table_name} WHERE NORMALIZE(nombre) = NORMALIZE(?) LIMIT 1"  # noqa: E501
        row = execute_query(query, (nombre,), one=True)
        return self._row_to_entity(row) if row else None

    def get_all_with_stats(self) -> List[Dict[str, Any]]:
        """
        Obtiene todos los clientes con estadísticas calculadas en tiempo real.

        Returns:
            Lista de diccionarios con datos de clientes
        """
        query = """
            SELECT
                MIN(p.nombre_cliente) as nombre,
                COUNT(DISTINCT p.id) as total_prestamos,
                SUM(p.monto) as total_prestado,
                COALESCE(SUM(a.total_abonado), 0) as total_abonado,
                COUNT(DISTINCT CASE WHEN p.estado = 'pagado' THEN p.id END) as
                prestamos_pagados,
                COUNT(DISTINCT CASE WHEN p.estado = 'activo' THEN p.id END) as
                prestamos_activos,
                MIN(p.fecha) as fecha_primer_prestamo,
                MAX(p.fecha) as fecha_ultimo_prestamo
            FROM prestamos p
            LEFT JOIN (
                SELECT prestamo_id, SUM(monto) AS total_abonado
                FROM abonos
                WHERE tipo NOT IN (
                    'refinanciamiento', 'consolidacion', 'condonacion_capital',
                    'condonacion_interes'
                )
                GROUP BY prestamo_id
            ) a ON a.prestamo_id = p.id
            WHERE p.estado IN ('activo', 'pagado')
            GROUP BY NORMALIZE(p.nombre_cliente)
            ORDER BY total_prestado DESC
        """
        rows = execute_query(query)

        return [
            {
                "nombre": row[0],
                "total_prestamos": row[1],
                "total_prestado": float(row[2] or 0),
                "total_abonado": float(row[3] or 0),
                "prestamos_pagados": row[4],
                "prestamos_activos": row[5],
                "fecha_primer_prestamo": row[6],
                "fecha_ultimo_prestamo": row[7],
                "tasa_cumplimiento": (
                    round((row[4] / max(1, row[1])) * 100, 1) if row[1] else 0
                ),
            }
            for row in rows
        ]

    def get_active_with_stats_page(
        self, limit: int = 500, offset: int = 0
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Obtiene estadísticas de clientes activos en una página acotada."""
        limit = max(1, min(limit, 1000))
        offset = max(0, offset)
        query = """
            SELECT
                MIN(p.nombre_cliente) as nombre,
                COUNT(DISTINCT p.id) as total_prestamos,
                SUM(p.monto) as total_prestado,
                COALESCE(SUM(a.total_abonado), 0) as total_abonado,
                COUNT(DISTINCT CASE WHEN p.estado = 'pagado' THEN p.id END),
                COUNT(DISTINCT CASE WHEN p.estado = 'activo' THEN p.id END),
                MIN(p.fecha), MAX(p.fecha)
            FROM prestamos p
            LEFT JOIN (
                SELECT prestamo_id, SUM(monto) AS total_abonado
                FROM abonos
                WHERE tipo NOT IN (
                    'refinanciamiento', 'consolidacion', 'condonacion_capital',
                    'condonacion_interes'
                )
                GROUP BY prestamo_id
            ) a ON a.prestamo_id = p.id
            WHERE p.estado IN ('activo', 'pagado')
            GROUP BY NORMALIZE(p.nombre_cliente)
            ORDER BY total_prestado DESC
            LIMIT ? OFFSET ?
        """
        rows = execute_query(query, (limit, offset))
        total_row = execute_query(
            """
            SELECT COUNT(DISTINCT NORMALIZE(nombre_cliente))
            FROM prestamos
            WHERE estado IN ('activo', 'pagado')
            """,
            one=True,
        )
        data = [
            {
                "nombre": row[0],
                "total_prestamos": row[1],
                "total_prestado": float(row[2] or 0),
                "total_abonado": float(row[3] or 0),
                "prestamos_pagados": row[4],
                "prestamos_activos": row[5],
                "fecha_primer_prestamo": row[6],
                "fecha_ultimo_prestamo": row[7],
                "tasa_cumplimiento": (
                    round((row[4] / max(1, row[1])) * 100, 1) if row[1] else 0
                ),
            }
            for row in rows
        ]
        return data, int(total_row[0] or 0)

    def get_all_paginated(
        self,
        page: int = 1,
        per_page: int = 15,
        search: str = "",
        category: str = "all",
        sort: str = "score_desc",
    ) -> Dict[str, Any]:
        """
        Obtiene clientes paginados con filtros en una sola query SQL.

        Args:
            page: Número de página (1-indexed)
            per_page: Resultados por página
            search: Texto de búsqueda (nombre)
            category: Filtro de categoría (all, bajo, medio-bajo, medio-alto, alto)
            sort: Ordenamiento (score_desc, score_asc, name)

        Returns:
            Dict con clientes, total, page, pages
        """
        # Construir condiciones WHERE dinámico
        conditions = []
        params = []

        if search:
            conditions.append("LOWER(c.nombre) LIKE '%' || LOWER(?) || '%'")
            params.append(search)

        # Mapear categoría del frontend a valor de BD
        category_map = {
            "bajo": "BAJO",
            "medio-bajo": "MEDIO-BAJO",
            "medio-alto": "MEDIO-ALTO",
            "alto": "ALTO",
        }
        if category and category != "all" and category in category_map:
            conditions.append("c.categoria_riesgo = ?")
            params.append(category_map[category])

        where_clause = ""
        if conditions:
            where_clause = "WHERE " + " AND ".join(conditions)

        # Ordenamiento
        order_map = {
            "score_desc": "c.puntaje_crediticio DESC",
            "score_asc": "c.puntaje_crediticio ASC",
            "name": "c.nombre ASC",
        }
        order_clause = order_map.get(sort, "c.puntaje_crediticio DESC")

        # Count total para paginación
        count_query = f"SELECT COUNT(*) FROM clientes c {where_clause}"
        total = execute_query(count_query, tuple(params), one=True)[0]

        # Query principal con LIMIT/OFFSET
        offset = (page - 1) * per_page
        data_query = f"""
            SELECT
                c.id, c.nombre, c.puntaje_crediticio, c.categoria_riesgo,
                c.prestamos_activos, c.prestamos_finalizados,
                c.total_abonado_historico, c.promedio_dias_pago,
                c.ultimo_prestamo
            FROM clientes c
            {where_clause}
            ORDER BY {order_clause}
            LIMIT ? OFFSET ?
        """
        data_params = tuple(params) + (per_page, offset)
        rows = execute_query(data_query, data_params)

        clientes = []
        for row in rows:
            categoria = row[3] or "MEDIO"
            clientes.append(
                {
                    "id": row[0],
                    "nombre": row[1],
                    "puntaje": int(row[2] or 500),
                    "categoria": categoria,
                    "activos": int(row[4] or 0),
                    "finalizados": int(row[5] or 0),
                    "total_abonado": float(row[6] or 0),
                    "promedio_dias": float(row[7] or 0),
                    "ultimo_prestamo": str(row[8])[:10] if row[8] else None,
                }
            )

        import math

        total_pages = math.ceil(total / per_page) if total > 0 else 1

        return {
            "clientes": clientes,
            "total": total,
            "page": page,
            "pages": total_pages,
            "per_page": per_page,
        }

    def get_stats_summary(self) -> Dict[str, Any]:
        """
        Obtiene estadísticas resumidas de todos los clientes en una sola query.

        Returns:
            Dict con total, promedio, bajo, medio, alto riesgo
        """
        query = """
            SELECT
                COUNT(*) as total,
                ROUND(COALESCE(AVG(puntaje_crediticio), 0), 1) as promedio,
                SUM(CASE WHEN categoria_riesgo = 'BAJO' THEN 1 ELSE 0 END) as bajo,
                SUM(CASE WHEN categoria_riesgo IN (
                    'MEDIO', 'MEDIO-BAJO', 'MEDIO-ALTO'
                ) THEN 1
                ELSE 0 END) as medio,
                SUM(CASE WHEN categoria_riesgo = 'ALTO' THEN 1 ELSE 0 END) as alto
            FROM clientes
        """
        row = execute_query(query, one=True)

        if not row or row[0] == 0:
            return {
                "total_clientes": 0,
                "puntaje_promedio": 0,
                "bajo_riesgo": 0,
                "medio_riesgo": 0,
                "alto_riesgo": 0,
            }

        return {
            "total_clientes": row[0],
            "puntaje_promedio": float(row[1] or 0),
            "bajo_riesgo": int(row[2] or 0),
            "medio_riesgo": int(row[3] or 0),
            "alto_riesgo": int(row[4] or 0),
        }

    def record_score_change(
        self, client_id: int, anterior: int, nuevo: int, motivo: str
    ) -> bool:
        """
        Registra un cambio de puntaje en el historial.
        """
        query = """
            INSERT INTO historial_puntajes (cliente_id, puntaje_anterior, puntaje_nuevo,
            motivo, fecha_cambio)
            VALUES (?, ?, ?, ?, ?)
        """
        return (
            execute_write(
                query,
                (
                    client_id,
                    anterior,
                    nuevo,
                    motivo,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            > 0
        )

    def update_score(
        self,
        client_id: int,
        puntaje: int,
        categoria: str,
        stats: Dict[str, Any],
    ) -> bool:
        """
        Actualiza el puntaje y estadísticas del cliente.
        """
        query = """
            UPDATE clientes
            SET puntaje_crediticio = ?,
                categoria_riesgo = ?,
                total_prestamos_historicos = ?,
                total_abonado_historico = ?,
                promedio_dias_pago = ?,
                prestamos_finalizados = ?,
                prestamos_activos = ?,
                ultimo_prestamo = ?,
                fecha_ultima_actualizacion = ?
            WHERE id = ?
        """
        params = (
            puntaje,
            categoria,
            stats.get("total", 0),
            stats.get("abonado", 0),
            stats.get("promedio_dias", 0),
            stats.get("pagados", 0),
            stats.get("activos", 0),
            stats.get("ultimo_prestamo"),
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            client_id,
        )
        return execute_write(query, params) > 0

    def get_loans_summary(self, nombre: str) -> Dict[str, Any]:
        """
        Obtiene un resumen completo de préstamos de un cliente.
        Incluye todas las métricas necesarias para el cálculo de puntaje.
        """
        # Estadísticas básicas de préstamos
        query = """
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN estado = 'pagado' THEN 1 ELSE 0 END) as pagados,
                SUM(CASE WHEN estado = 'activo' THEN 1 ELSE 0 END) as activos,
                MAX(fecha) as ultimo_prestamo,
                MIN(fecha) as primer_prestamo,
                COALESCE(SUM(monto), 0) as monto_total
            FROM prestamos
            WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?)
              AND estado <> 'anulado'
        """
        row = execute_query(query, (nombre,), one=True)

        # Obtener total abonado (capital + intereses)
        query_abono = """
            SELECT
                COALESCE(SUM(CASE WHEN a.tipo NOT IN (
                    'refinanciamiento', 'consolidacion', 'condonacion_capital',
                    'condonacion_interes'
                ) THEN a.monto ELSE 0 END), 0) as total_abonado,
                COALESCE(SUM(CASE WHEN a.tipo = 'capital' THEN a.monto
                    ELSE COALESCE(a.monto_capital, 0) END), 0) as capital_pagado,
                COALESCE(SUM(a.monto_interes), 0)
                + COALESCE(SUM(a.monto_interes_mora), 0)
                + COALESCE(SUM(a.monto_interes_mora), 0) as intereses_generados
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?)
              AND p.estado <> 'anulado'
              AND a.tipo NOT IN (
                  'refinanciamiento', 'consolidacion', 'condonacion_capital',
                  'condonacion_interes'
              )
        """
        abonado_row = execute_query(query_abono, (nombre,), one=True)

        total_prestamos = row[0] or 0
        pagados = row[1] or 0
        activos = row[2] or 0
        ultimo_prestamo = row[3]
        primer_prestamo = row[4]
        monto_total = float(row[5] or 0)
        total_abonado = float(abonado_row[0] or 0)
        capital_pagado = float(abonado_row[1] or 0)
        intereses_generados = float(abonado_row[2] or 0)

        # Calcular porcentaje de recuperación
        porcentaje_recuperacion = 0
        if monto_total > 0:
            porcentaje_recuperacion = round((capital_pagado / monto_total) * 100, 1)

        # Calcular meses de antigüedad
        meses_antiguedad = 0
        if primer_prestamo:
            from datetime import datetime, date

            if isinstance(primer_prestamo, str):
                fecha_primer = datetime.strptime(primer_prestamo, "%Y-%m-%d").date()
            else:
                fecha_primer = primer_prestamo
            dias = (date.today() - fecha_primer).days
            meses_antiguedad = max(1, dias // 30)

        return {
            "total": total_prestamos,
            "pagados": pagados,
            "activos": activos,
            "ultimo_prestamo": ultimo_prestamo,
            "abonado": total_abonado,
            "promedio_dias": self._calcular_promedio_dias_pago(nombre),
            # Nuevas métricas para scoring robusto
            "monto_total_historico": monto_total,
            "capital_pagado": capital_pagado,
            "porcentaje_recuperacion": porcentaje_recuperacion,
            "meses_antiguedad": meses_antiguedad,
            "intereses_generados": intereses_generados,
        }

    def update_score_deprecated(
        self, nombre: str, ajuste: int, razon: str = ""
    ) -> bool:
        """
        Actualiza el puntaje crediticio de un cliente (Legacy).
        """
        cliente = self.get_or_create(nombre)
        nuevo_puntaje = max(0, min(1000, cliente.puntaje_crediticio + ajuste))

        success = self.update(cliente.id, puntaje_crediticio=nuevo_puntaje)

        if success:
            logger.info(
                f"Puntaje actualizado: {nombre} {cliente.puntaje_crediticio} -> {nuevo_puntaje} ({razon})"  # noqa: E501
            )

        return success

    def recalcular_estadisticas(self, nombre: str) -> bool:
        """
        Recalcula las estadísticas de un cliente desde los préstamos.

        Args:
            nombre: Nombre del cliente

        Returns:
            True si se actualizó
        """
        stats = self._calcular_estadisticas_cliente(nombre)
        cliente = self.get_or_create(nombre)

        return self.update(
            cliente.id,
            total_prestamos=stats["total_prestamos"],
            total_abonos=stats["total_abonos"],
            promedio_dias_pago=stats["promedio_dias_pago"],
            fecha_primer_prestamo=stats["fecha_primer_prestamo"],
            fecha_ultimo_prestamo=stats["fecha_ultimo_prestamo"],
        )

    # =========================================================================
    # ESTADÍSTICAS Y ANÁLISIS
    # =========================================================================

    def _calcular_estadisticas_cliente(self, nombre: str) -> Dict[str, Any]:
        """
        Calcula estadísticas de un cliente desde los préstamos.
        """
        # Préstamos del cliente
        query_prestamos = """
            SELECT
                COUNT(*) as total,
                MIN(fecha) as primer_prestamo,
                MAX(fecha) as ultimo_prestamo
            FROM prestamos
            WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?)
              AND estado <> 'anulado'
        """
        row = execute_query(query_prestamos, (nombre,), one=True)

        total_prestamos = row[0] or 0
        fecha_primer = row[1]
        fecha_ultimo = row[2]

        # Abonos del cliente
        query_abonos = """
            SELECT COALESCE(SUM(a.monto), 0)
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?)
              AND p.estado <> 'anulado'
        """
        row = execute_query(query_abonos, (nombre,), one=True)
        total_abonos = float(row[0] or 0)

        # Promedio días de pago
        promedio_dias = self._calcular_promedio_dias_pago(nombre)

        # Puntaje inicial basado en historial
        puntaje = self._calcular_puntaje_inicial(nombre, total_prestamos)

        return {
            "total_prestamos": total_prestamos,
            "total_abonos": total_abonos,
            "promedio_dias_pago": promedio_dias,
            "fecha_primer_prestamo": fecha_primer,
            "fecha_ultimo_prestamo": fecha_ultimo,
            "puntaje": puntaje,
        }

    def _calcular_promedio_dias_pago(self, nombre: str) -> float:
        """
        Calcula el promedio de días entre pagos de un cliente.
        """
        query = """
            SELECT a.fecha
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?)
            AND a.tipo NOT IN (
                'refinanciamiento', 'consolidacion',
                'condonacion_capital', 'condonacion_interes'
            )
            ORDER BY a.fecha
        """
        rows = execute_query(query, (nombre,))

        if len(rows) < 2:
            return 0.0

        fechas = []
        for row in rows:
            if isinstance(row[0], date):
                fechas.append(row[0])
            elif isinstance(row[0], str):
                fechas.append(datetime.strptime(row[0], "%Y-%m-%d").date())

        if len(fechas) < 2:
            return 0.0

        intervalos = []
        for i in range(1, len(fechas)):
            dias = (fechas[i] - fechas[i - 1]).days
            intervalos.append(dias)

        return round(sum(intervalos) / len(intervalos), 1) if intervalos else 0.0

    def _calcular_puntaje_inicial(self, nombre: str, total_prestamos: int) -> int:
        """
        Calcula el puntaje crediticio inicial de un cliente.
        """
        if total_prestamos == 0:
            return 500  # Cliente nuevo

        # Obtener tasa de éxito
        query = """
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN estado = 'pagado' THEN 1 ELSE 0 END) as pagados
            FROM prestamos
            WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?)
        """
        row = execute_query(query, (nombre,), one=True)

        total = row[0] or 0
        pagados = row[1] or 0

        if total == 0:
            return 500

        # Puntaje base
        tasa_exito = pagados / total
        puntaje = int(400 + (tasa_exito * 500))  # 400-900 según éxito

        # Bonus por antigüedad
        if total >= 10:
            puntaje += 50
        elif total >= 5:
            puntaje += 25

        return min(1000, puntaje)

    def get_top_clients(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Obtiene los mejores clientes por puntaje.

        Args:
            limit: Número de clientes

        Returns:
            Lista de clientes con mejor puntaje
        """
        # Primero verificar si la tabla existe
        try:
            query = """
                SELECT nombre, puntaje_crediticio, total_prestamos
                FROM clientes
                ORDER BY puntaje_crediticio DESC
                LIMIT ?
            """
            rows = execute_query(query, (limit,))
            return [
                {"nombre": row[0], "puntaje": row[1], "prestamos": row[2]}
                for row in rows
            ]
        except Exception:
            # La tabla puede no existir, usar datos de préstamos
            return self.get_all_with_stats()[:limit]

    def get_client_detail(self, nombre: str) -> Dict[str, Any]:
        """
        Obtiene el detalle completo de un cliente.

        Args:
            nombre: Nombre del cliente

        Returns:
            Diccionario con todos los datos del cliente
        """
        # Estadísticas desde préstamos
        stats = self._calcular_estadisticas_cliente(nombre)

        # Préstamos activos
        query_activos = """
            SELECT id, monto, interes, fecha, estado
            FROM prestamos
            WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?) AND estado = 'activo'
            ORDER BY fecha DESC
        """
        prestamos_activos = execute_query(query_activos, (nombre,))

        # Historial de pagos recientes
        query_pagos = """
            SELECT a.fecha, a.monto, a.tipo, p.id as prestamo_id
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?)
            ORDER BY a.fecha DESC
            LIMIT 10
        """
        pagos_recientes = execute_query(query_pagos, (nombre,))

        return {
            "nombre": nombre,
            "puntaje": stats["puntaje"],
            "total_prestamos": stats["total_prestamos"],
            "total_abonado": stats["total_abonos"],
            "promedio_dias_pago": stats["promedio_dias_pago"],
            "fecha_primer_prestamo": stats["fecha_primer_prestamo"],
            "fecha_ultimo_prestamo": stats["fecha_ultimo_prestamo"],
            "prestamos_activos": [
                {
                    "id": row[0],
                    "monto": float(row[1]),
                    "interes": float(row[2]),
                    "fecha": row[3],
                    "estado": row[4],
                }
                for row in prestamos_activos
            ],
            "pagos_recientes": [
                {
                    "fecha": row[0],
                    "monto": float(row[1]),
                    "tipo": row[2],
                    "prestamo_id": row[3],
                }
                for row in pagos_recientes
            ],
        }

    def get_statistics(self, nombre: str) -> Dict[str, Any]:
        """
        Calcula estadísticas detalladas de un cliente.
        """
        query_prestamos = """
            SELECT COUNT(*) as total,
                   COALESCE(SUM(monto), 0) as monto_total,
                   COALESCE(AVG(monto), 0) as monto_promedio,
                   MAX(fecha) as ultimo_prestamo,
                   MIN(fecha) as primer_prestamo
            FROM prestamos
            WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?)
        """
        row_p = execute_query(query_prestamos, (nombre,), one=True)

        query_abonos = """
            SELECT COUNT(*) as total_abonos,
                   COALESCE(SUM(a.monto), 0) as total_abonado,
                   COALESCE(AVG(a.monto), 0) as abono_promedio
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?)
              AND a.tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
        """
        row_a = execute_query(query_abonos, (nombre,), one=True)

        # Préstamos finalizados vs activos
        query_status = """
            SELECT estado, COUNT(*)
            FROM prestamos
            WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?)
            GROUP BY estado
        """
        rows_s = execute_query(query_status, (nombre,))
        status_counts = {r[0]: r[1] for r in rows_s}

        return {
            "total_prestamos": row_p[0] or 0,
            "monto_total_historico": float(row_p[1] or 0),
            "monto_promedio": float(row_p[2] or 0),
            "ultimo_prestamo": row_p[3],
            "primer_prestamo": row_p[4],
            "total_abonado": float(row_a[1] or 0),
            "abono_promedio": float(row_a[2] or 0),
            "prestamos_finalizados": status_counts.get("pagado", 0),
            "prestamos_activos": status_counts.get("activo", 0),
            "promedio_dias_pago": self._calcular_promedio_dias_pago(nombre),
        }

    def get_profitability(self, nombre: str) -> Dict[str, Any]:
        """
        Calcula métricas de rentabilidad por cliente.
        """
        # Intereses cobrados
        query_ingresos = """
            SELECT
                SUM(COALESCE(a.monto_interes, 0) +
                    CASE WHEN a.tipo = 'interes' THEN a.monto ELSE 0 END)
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?)
              AND p.estado <> 'anulado'
              AND a.tipo NOT IN (
                  'refinanciamiento', 'consolidacion', 'condonacion_capital',
                  'condonacion_interes'
              )
        """
        intereses_cobrados = float(
            execute_query(query_ingresos, (nombre,), one=True)[0] or 0
        )

        # Capital prestado y pagado
        query_capital = """
            SELECT
                SUM(monto) as prestado,
                COUNT(*) as total
            FROM prestamos
            WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?)
              AND estado <> 'anulado'
        """
        cap_row = execute_query(query_capital, (nombre,), one=True)
        prestado = float(cap_row[0] or 0)
        total_prestamos = cap_row[1] or 0

        # Capital recuperado (abonos a capital)
        query_capital_recuperado = """
            SELECT COALESCE(
                SUM(
                    CASE WHEN a.tipo = 'capital' THEN a.monto
                         ELSE COALESCE(a.monto_capital, 0)
                    END
                ), 0
            )
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?)
              AND p.estado <> 'anulado'
              AND a.tipo NOT IN (
                  'refinanciamiento', 'consolidacion', 'condonacion_capital',
                  'condonacion_interes'
              )
        """
        capital_recuperado = float(
            execute_query(query_capital_recuperado, (nombre,), one=True)[0] or 0
        )

        # Fecha del primer préstamo para calcular meses de relación
        query_primer = """
            SELECT MIN(fecha)
            FROM prestamos
            WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?)
              AND estado <> 'anulado'
        """
        primer_row = execute_query(query_primer, (nombre,), one=True)
        meses_relacion = 0
        if primer_row and primer_row[0]:
            from datetime import datetime, date

            try:
                fecha_primer = (
                    datetime.strptime(primer_row[0], "%Y-%m-%d").date()
                    if isinstance(primer_row[0], str)
                    else primer_row[0]
                )
                meses_relacion = max(
                    1,
                    (date.today().year - fecha_primer.year) * 12
                    + (date.today().month - fecha_primer.month),
                )
            except (AttributeError, TypeError, ValueError):
                meses_relacion = 1

        # Saldos activos calculados con la fuente financiera canónica.
        query_pendiente = """
            SELECT id
            FROM prestamos
            WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?) AND estado = 'activo'
        """
        prestamo_ids = [row[0] for row in execute_query(query_pendiente, (nombre,))]
        from app.domain.services.financial import get_financial_service

        saldos = get_financial_service().calcular_saldo_lote(prestamo_ids)
        capital_pendiente = float(
            sum((saldo.capital_pendiente for saldo in saldos.values()), Decimal("0"))
        )
        interes_pendiente = float(
            sum((saldo.interes_corriente for saldo in saldos.values()), Decimal("0"))
        )

        roi = (intereses_cobrados / prestado * 100) if prestado > 0 else 0
        tasa_recuperacion = (capital_recuperado / prestado * 100) if prestado > 0 else 0
        ganancia_promedio = (
            (intereses_cobrados / total_prestamos) if total_prestamos > 0 else 0
        )
        ingresos_mensuales = (
            (intereses_cobrados / meses_relacion) if meses_relacion > 0 else 0
        )

        intereses_pendientes = interes_pendiente
        rentabilidad_potencial = intereses_cobrados + intereses_pendientes

        # Eficiencia (ROI ajustado por tiempo)
        eficiencia = (roi / max(1, meses_relacion / 12)) if meses_relacion > 0 else 0

        # Puntuación de valor (0-100)
        puntuacion = min(100, (roi * 2) + (tasa_recuperacion * 0.5))

        return {
            "intereses_cobrados": intereses_cobrados,
            "ingresos_totales": intereses_cobrados,  # Alias
            "capital_total_prestado": prestado,
            "capital_recuperado": capital_recuperado,
            "capital_pendiente": capital_pendiente,
            "roi_porcentaje": round(roi, 2),
            "tasa_recuperacion": round(tasa_recuperacion, 1),
            "total_prestamos": total_prestamos,
            "ganancia_promedio_prestamo": round(ganancia_promedio, 0),
            "margen_bruto": intereses_cobrados,
            "meses_relacion": meses_relacion,
            "ingresos_mensuales_promedio": round(ingresos_mensuales, 0),
            "eficiencia_cliente": round(eficiencia, 1),
            "intereses_pendientes_proyectados": round(intereses_pendientes, 0),
            "rentabilidad_potencial_total": round(rentabilidad_potencial, 0),
            "puntuacion_valor": round(puntuacion, 1),
        }

    def get_consolidation_history(self, nombre: str) -> List[Dict[str, Any]]:
        """
        Obtiene el historial de consolidaciones de un cliente.
        """
        query = """
            SELECT c.*, p.nombre_cliente
            FROM consolidaciones c
            JOIN prestamos p ON c.prestamo_consolidado_id = p.id
            WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?)
            ORDER BY c.fecha_consolidacion DESC
        """
        rows = execute_query(query, (nombre,))
        if not rows:
            return []
        return (
            [dict(row) for row in rows]
            if hasattr(rows[0], "keys")
            else [
                {
                    "id": r[0],
                    "fecha": r[2],
                    "nuevo_capital": float(r[6] or 0),
                    "total_saldo_original": float(r[5] or 0),
                }
                for r in rows
            ]
        )


# =============================================================================
# SINGLETON
# =============================================================================

_client_repository_instance = None


def get_client_repository() -> ClientRepository:
    """Obtiene la instancia singleton del repositorio de clientes."""
    global _client_repository_instance
    if _client_repository_instance is None:
        _client_repository_instance = ClientRepository()
    return _client_repository_instance
