# -*- coding: utf-8 -*-
"""
Repositorio Base
================

Clase abstracta base para todos los repositorios.
Implementa operaciones CRUD genéricas con SQLite.

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from abc import ABC, abstractmethod
from typing import TypeVar, Generic, List, Optional, Any, Dict
import logging

from app.infrastructure.database.connection import (
    get_connection,
    get_transaction,
    execute_query,
    execute_write
)

logger = logging.getLogger(__name__)

# Tipo genérico para entidades
T = TypeVar('T')


class BaseRepository(ABC, Generic[T]):
    """
    Repositorio base abstracto con operaciones CRUD genéricas.
    
    Cada repositorio concreto debe definir:
    - table_name: Nombre de la tabla
    - entity_class: Clase de la entidad
    - _row_to_entity(): Método para convertir filas a entidades
    """
    
    # Subclases deben definir estos atributos
    table_name: str = ""
    entity_class: type = None
    
    def __init__(self):
        if not self.table_name:
            raise NotImplementedError(
                f"{self.__class__.__name__} debe definir 'table_name'"
            )
    
    @abstractmethod
    def _row_to_entity(self, row: Any) -> T:
        """
        Convierte una fila de la base de datos a una entidad.
        
        Args:
            row: Fila de sqlite3 (puede ser tuple o Row)
            
        Returns:
            Instancia de la entidad
        """
        pass
    
    @abstractmethod
    def _entity_to_dict(self, entity: T) -> Dict[str, Any]:
        """
        Convierte una entidad a diccionario para inserción/actualización.
        
        Args:
            entity: Instancia de la entidad
            
        Returns:
            Diccionario con los campos a guardar
        """
        pass
    
    # =========================================================================
    # OPERACIONES DE LECTURA
    # =========================================================================
    
    def get_by_id(self, entity_id: int) -> Optional[T]:
        """
        Obtiene una entidad por su ID.
        
        Args:
            entity_id: ID de la entidad
            
        Returns:
            Entidad encontrada o None
        """
        query = f"SELECT * FROM {self.table_name} WHERE id = ?"
        row = execute_query(query, (entity_id,), one=True)
        
        if row:
            return self._row_to_entity(row)
        return None
    
    def get_all(self, limit: int = 1000, offset: int = 0) -> List[T]:
        """
        Obtiene todas las entidades con paginación.
        
        Args:
            limit: Número máximo de resultados
            offset: Número de registros a saltar
            
        Returns:
            Lista de entidades
        """
        query = f"SELECT * FROM {self.table_name} LIMIT ? OFFSET ?"
        rows = execute_query(query, (limit, offset))
        return [self._row_to_entity(row) for row in rows]
    
    def count(self) -> int:
        """
        Cuenta el total de registros.
        
        Returns:
            Número total de registros
        """
        query = f"SELECT COUNT(*) FROM {self.table_name}"
        row = execute_query(query, one=True)
        return row[0] if row else 0
    
    def exists(self, entity_id: int) -> bool:
        """
        Verifica si existe una entidad con el ID dado.
        
        Args:
            entity_id: ID a verificar
            
        Returns:
            True si existe, False si no
        """
        query = f"SELECT 1 FROM {self.table_name} WHERE id = ? LIMIT 1"
        row = execute_query(query, (entity_id,), one=True)
        return row is not None
    
    def find_by(self, **kwargs) -> List[T]:
        """
        Busca entidades por campos específicos.
        
        Args:
            **kwargs: Campos y valores para filtrar
            
        Returns:
            Lista de entidades encontradas
        """
        if not kwargs:
            return self.get_all()
        
        conditions = " AND ".join([f"{k} = ?" for k in kwargs.keys()])
        query = f"SELECT * FROM {self.table_name} WHERE {conditions}"
        rows = execute_query(query, tuple(kwargs.values()))
        return [self._row_to_entity(row) for row in rows]
    
    def find_one_by(self, **kwargs) -> Optional[T]:
        """
        Busca una única entidad por campos específicos.
        
        Args:
            **kwargs: Campos y valores para filtrar
            
        Returns:
            Entidad encontrada o None
        """
        results = self.find_by(**kwargs)
        return results[0] if results else None
    
    # =========================================================================
    # OPERACIONES DE ESCRITURA
    # =========================================================================
    
    def create(self, entity: T) -> int:
        """
        Crea una nueva entidad en la base de datos.
        
        Args:
            entity: Entidad a crear
            
        Returns:
            ID del nuevo registro
        """
        data = self._entity_to_dict(entity)
        
        # Excluir el ID (auto-generado)
        if 'id' in data:
            del data['id']
        
        columns = ", ".join(data.keys())
        placeholders = ", ".join(["?" for _ in data])
        query = f"INSERT INTO {self.table_name} ({columns}) VALUES ({placeholders})"
        
        return execute_write(query, tuple(data.values()))
    
    def update(self, entity_id: int, **kwargs) -> bool:
        """
        Actualiza campos específicos de una entidad.
        
        Args:
            entity_id: ID de la entidad a actualizar
            **kwargs: Campos y valores a actualizar
            
        Returns:
            True si se actualizó, False si no existía
        """
        if not kwargs:
            return False
        
        set_clause = ", ".join([f"{k} = ?" for k in kwargs.keys()])
        query = f"UPDATE {self.table_name} SET {set_clause} WHERE id = ?"
        params = tuple(kwargs.values()) + (entity_id,)
        
        affected = execute_write(query, params)
        return affected > 0
    
    def update_entity(self, entity: T) -> bool:
        """
        Actualiza una entidad completa.
        
        Args:
            entity: Entidad con los datos actualizados
            
        Returns:
            True si se actualizó, False si no existía
        """
        data = self._entity_to_dict(entity)
        entity_id = data.pop('id', None)
        
        if entity_id is None:
            raise ValueError("La entidad debe tener un ID para actualizarse")
        
        return self.update(entity_id, **data)
    
    def delete(self, entity_id: int) -> bool:
        """
        Elimina una entidad por su ID.
        
        Args:
            entity_id: ID de la entidad a eliminar
            
        Returns:
            True si se eliminó, False si no existía
        """
        query = f"DELETE FROM {self.table_name} WHERE id = ?"
        affected = execute_write(query, (entity_id,))
        return affected > 0
    
    def delete_by(self, **kwargs) -> int:
        """
        Elimina entidades que cumplan con los criterios.
        
        Args:
            **kwargs: Campos y valores para filtrar
            
        Returns:
            Número de registros eliminados
        """
        if not kwargs:
            raise ValueError("delete_by requiere al menos un criterio")
        
        conditions = " AND ".join([f"{k} = ?" for k in kwargs.keys()])
        query = f"DELETE FROM {self.table_name} WHERE {conditions}"
        
        return execute_write(query, tuple(kwargs.values()))
    
    # =========================================================================
    # OPERACIONES EN LOTE
    # =========================================================================
    
    def create_many(self, entities: List[T]) -> int:
        """
        Crea múltiples entidades en una transacción.
        
        Args:
            entities: Lista de entidades a crear
            
        Returns:
            Número de registros creados
        """
        if not entities:
            return 0
        
        # Obtener estructura del primer elemento
        first_data = self._entity_to_dict(entities[0])
        if 'id' in first_data:
            del first_data['id']
        
        columns = ", ".join(first_data.keys())
        placeholders = ", ".join(["?" for _ in first_data])
        query = f"INSERT INTO {self.table_name} ({columns}) VALUES ({placeholders})"
        
        # Preparar datos
        params_list = []
        for entity in entities:
            data = self._entity_to_dict(entity)
            if 'id' in data:
                del data['id']
            params_list.append(tuple(data.values()))
        
        with get_transaction() as conn:
            cursor = conn.cursor()
            cursor.executemany(query, params_list)
            return cursor.rowcount
    
    def get_by_ids(self, ids: List[int]) -> List[T]:
        """
        Obtiene múltiples entidades por sus IDs.
        
        Args:
            ids: Lista de IDs a buscar
            
        Returns:
            Lista de entidades encontradas
        """
        if not ids:
            return []
        
        placeholders = ", ".join(["?" for _ in ids])
        query = f"SELECT * FROM {self.table_name} WHERE id IN ({placeholders})"
        rows = execute_query(query, tuple(ids))
        return [self._row_to_entity(row) for row in rows]
    
    # =========================================================================
    # CONSULTAS PERSONALIZADAS
    # =========================================================================
    
    def execute_custom_query(
        self, 
        query: str, 
        params: tuple = (), 
        as_entities: bool = True
    ) -> List[Any]:
        """
        Ejecuta una consulta personalizada.
        
        Args:
            query: Consulta SQL
            params: Parámetros de la consulta
            as_entities: Si True, convierte a entidades
            
        Returns:
            Lista de resultados
        """
        rows = execute_query(query, params)
        
        if as_entities:
            return [self._row_to_entity(row) for row in rows]
        return list(rows)
    
    def execute_custom_write(self, query: str, params: tuple = ()) -> int:
        """
        Ejecuta una operación de escritura personalizada.
        
        Args:
            query: Consulta SQL
            params: Parámetros de la consulta
            
        Returns:
            ID o número de filas afectadas
        """
        return execute_write(query, params)
