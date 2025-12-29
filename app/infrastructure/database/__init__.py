# -*- coding: utf-8 -*-
"""
Módulo de Base de Datos
=======================

Infraestructura de acceso a datos con SQLite.
Implementa el patrón Repository para operaciones CRUD.

Uso:
    from app.infrastructure.database import get_connection, get_transaction
    from app.infrastructure.database.repositories import LoanRepository

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from app.infrastructure.database.connection import (
    get_connection,
    get_transaction,
    get_db_connection,
    get_db_transaction,
    execute_query,
    execute_write,
    execute_many,
    get_database_stats,
    DatabaseConfig
)

__all__ = [
    # Conexiones
    'get_connection',
    'get_transaction',
    'get_db_connection',  # Compatibilidad
    'get_db_transaction', # Compatibilidad
    
    # Utilidades
    'execute_query',
    'execute_write',
    'execute_many',
    'get_database_stats',
    'DatabaseConfig',
]
