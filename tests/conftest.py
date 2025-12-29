# -*- coding: utf-8 -*-
"""
Pytest Configuration
====================
Fixtures y configuración compartida para tests.
"""

import pytest
import sys
from pathlib import Path

# Agregar el directorio raíz al path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Los fixtures se agregarán conforme se desarrollen los tests
