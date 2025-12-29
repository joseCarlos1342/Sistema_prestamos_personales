# -*- coding: utf-8 -*-
"""
Repositorios de Base de Datos
=============================

Clases Repository para acceso a datos con operaciones CRUD.

Uso:
    from app.infrastructure.database.repositories import (
        LoanRepository,
        PaymentRepository,
        ClientRepository,
        LogRepository,
        get_loan_repository,
        get_payment_repository,
        get_client_repository,
        get_log_repository
    )

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from app.infrastructure.database.repositories.base import BaseRepository
from app.infrastructure.database.repositories.loan import (
    LoanRepository,
    get_loan_repository
)
from app.infrastructure.database.repositories.payment import (
    PaymentRepository,
    get_payment_repository
)
from app.infrastructure.database.repositories.client import (
    ClientRepository,
    get_client_repository
)
from app.infrastructure.database.repositories.log import (
    LogRepository,
    get_log_repository
)

__all__ = [
    # Base
    'BaseRepository',
    
    # Préstamos
    'LoanRepository',
    'get_loan_repository',
    
    # Pagos/Abonos
    'PaymentRepository',
    'get_payment_repository',
    
    # Clientes
    'ClientRepository',
    'get_client_repository',
    
    # Logs
    'LogRepository',
    'get_log_repository',
]
