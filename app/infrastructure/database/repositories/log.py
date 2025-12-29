# -*- coding: utf-8 -*-
"""
Repositorio de Logs
===================

Operaciones de base de datos para logs del sistema.

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from typing import List, Optional, Dict, Any
from datetime import date, datetime
import json
import logging

from app.infrastructure.database.repositories.base import BaseRepository
from app.infrastructure.database.connection import (
    get_transaction,
    execute_query,
    execute_write
)
from app.domain.entities import LogEntry

logger = logging.getLogger(__name__)


class LogRepository(BaseRepository[LogEntry]):
    """
    Repositorio para operaciones con logs del sistema.
    """
    
    table_name = "logs"
    entity_class = LogEntry
    
    def _row_to_entity(self, row: Any) -> LogEntry:
        """Convierte una fila de BD a entidad LogEntry."""
        return LogEntry(
            id=row['id'] if hasattr(row, 'keys') else row[0],
            fecha=self._parse_datetime(row['fecha'] if hasattr(row, 'keys') else row[1]),
            accion=row['accion'] if hasattr(row, 'keys') else row[2],
            detalle=row['detalle'] if hasattr(row, 'keys') else row[3],
            datos_json=row['datos_json'] if hasattr(row, 'keys') else (row[4] if len(row) > 4 else None)
        )
    
    def _entity_to_dict(self, entity: LogEntry) -> Dict[str, Any]:
        """Convierte entidad LogEntry a diccionario para BD."""
        return {
            'id': entity.id,
            'fecha': entity.fecha.isoformat() if entity.fecha else None,
            'accion': entity.accion,
            'detalle': entity.detalle,
            'datos_json': entity.datos_json
        }
    
    @staticmethod
    def _parse_datetime(value) -> datetime:
        """Parsea un datetime de varios formatos."""
        if value is None:
            return datetime.now()
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value)
            except ValueError:
                try:
                    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    return datetime.now()
        return datetime.now()
    
    # =========================================================================
    # OPERACIONES ESPECIALIZADAS
    # =========================================================================
    
    def registrar(
        self,
        accion: str,
        detalle: str,
        datos_adicionales: Dict[str, Any] = None
    ) -> int:
        """
        Registra una nueva entrada de log.
        
        Args:
            accion: Tipo de acción (ej: 'PRESTAMO_CREADO')
            detalle: Descripción detallada
            datos_adicionales: Datos extra en formato JSON
            
        Returns:
            ID del log creado
        """
        datos_json = json.dumps(datos_adicionales) if datos_adicionales else None
        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        query = """
            INSERT INTO logs (fecha, accion, detalle, datos_json)
            VALUES (?, ?, ?, ?)
        """
        return execute_write(query, (fecha, accion, detalle, datos_json))
    
    def get_recent(
        self,
        limit: int = 100,
        offset: int = 0,
        accion: str = None,
        fecha_inicio: str = None,
        fecha_fin: str = None
    ) -> List[LogEntry]:
        """
        Obtiene logs recientes con filtros opcionales.
        
        Args:
            limit: Cantidad máxima de registros
            offset: Registros a saltar
            accion: Filtrar por tipo de acción
            fecha_inicio: Fecha mínima (YYYY-MM-DD)
            fecha_fin: Fecha máxima (YYYY-MM-DD)
            
        Returns:
            Lista de logs
        """
        conditions = []
        params = []
        
        if accion:
            conditions.append("accion = ?")
            params.append(accion)
        
        if fecha_inicio:
            conditions.append("fecha >= ?")
            params.append(fecha_inicio)
        
        if fecha_fin:
            conditions.append("fecha <= ?")
            params.append(fecha_fin + " 23:59:59")
        
        where_clause = " AND ".join(conditions) if conditions else "1=1"
        
        query = f"""
            SELECT id, fecha, accion, detalle, datos_json
            FROM logs
            WHERE {where_clause}
            ORDER BY fecha DESC
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])
        
        rows = execute_query(query, tuple(params))
        return [self._row_to_entity(row) for row in rows]
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        Obtiene estadísticas sobre los logs.
        
        Returns:
            Diccionario con estadísticas
        """
        # Total y por acción
        query_stats = """
            SELECT 
                COUNT(*) as total,
                COUNT(DISTINCT accion) as tipos_accion
            FROM logs
        """
        row = execute_query(query_stats, one=True)
        total = row[0] or 0
        tipos = row[1] or 0
        
        # Logs de hoy
        query_hoy = """
            SELECT COUNT(*) FROM logs
            WHERE date(fecha) = date('now')
        """
        row = execute_query(query_hoy, one=True)
        hoy = row[0] or 0
        
        # Acciones más frecuentes
        query_frecuentes = """
            SELECT accion, COUNT(*) as cantidad
            FROM logs
            GROUP BY accion
            ORDER BY cantidad DESC
            LIMIT 10
        """
        frecuentes = execute_query(query_frecuentes)
        
        return {
            'total': total,
            'tipos_accion': tipos,
            'logs_hoy': hoy,
            'acciones_frecuentes': [
                {'accion': row[0], 'cantidad': row[1]}
                for row in frecuentes
            ]
        }
    
    def get_by_action(self, accion: str, limit: int = 50) -> List[LogEntry]:
        """
        Obtiene logs de un tipo de acción específico.
        
        Args:
            accion: Tipo de acción
            limit: Máximo de registros
            
        Returns:
            Lista de logs
        """
        query = """
            SELECT id, fecha, accion, detalle, datos_json
            FROM logs
            WHERE accion = ?
            ORDER BY fecha DESC
            LIMIT ?
        """
        rows = execute_query(query, (accion, limit))
        return [self._row_to_entity(row) for row in rows]
    
    def cleanup_old(self, days: int = 90) -> int:
        """
        Elimina logs más antiguos que X días.
        
        Args:
            days: Días de antigüedad
            
        Returns:
            Número de logs eliminados
        """
        query = """
            DELETE FROM logs
            WHERE fecha < datetime('now', '-' || ? || ' days')
        """
        return execute_write(query, (days,))


# =============================================================================
# SINGLETON
# =============================================================================

_log_repository_instance = None


def get_log_repository() -> LogRepository:
    """Obtiene la instancia singleton del repositorio de logs."""
    global _log_repository_instance
    if _log_repository_instance is None:
        _log_repository_instance = LogRepository()
    return _log_repository_instance
