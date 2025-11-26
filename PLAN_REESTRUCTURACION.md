# Plan de Reestructuración - Sistema de Préstamos

**Fecha de creación:** 2025-11-26  
**Objetivo:** Migrar de estructura monolítica a arquitectura modular con Flask Blueprints y Application Factory

---

## 📋 Tabla de Contenidos

1. [Análisis de Situación Actual](#1-análisis-de-situación-actual)
2. [Estructura Objetivo](#2-estructura-objetivo)
3. [Plan de Migración Detallado](#3-plan-de-migración-detallado)
4. [Actualizaciones de Rutas y Endpoints](#4-actualizaciones-de-rutas-y-endpoints)
5. [Checklist de Verificación](#5-checklist-de-verificación)
6. [Rollback Plan](#6-rollback-plan)

---

## 1. Análisis de Situación Actual

### 1.1 Problemas Identificados

**Archivos Python en la raíz (20+ archivos):**
- `app.py` (275KB, 7655 líneas) ❌ MONOLÍTICO
- `auth.py`, `db.py` (277KB), `validators.py`, `utils.py`
- `security_*.py` (5 archivos), `audit_system.py`
- `cache_manager.py`, `db_pool.py`, `db_optimizer.py`
- `optimization_manager.py`, `logger.py`, `permissions.py`
- `safe_math.py`, `secure_backup.py`, `secure_logger.py`
- `config.py`, `setup.py`, `initial_setup.py`
- Scripts utilitarios: `daily_maintenance.py`, `verify_installation.py`, `optimize_icons.py`

**Estructura Actual:**
```
Sistema_prestamos_personales/
├── app.py (ARCHIVO MONOLÍTICO DE 7655 LÍNEAS)
├── auth.py
├── db.py (ARCHIVO MASIVO DE 277KB)
├── config.py
├── validators.py
├── utils.py
├── security_middleware.py
├── security_monitor.py
├── security_validator.py
├── secure_logger.py
├── secure_backup.py
├── audit_system.py
├── permissions.py
├── logger.py
├── safe_math.py
├── cache_manager.py
├── db_pool.py
├── db_optimizer.py
├── optimization_manager.py
├── app_constants.py
├── initial_setup.py
├── setup.py
├── daily_maintenance.py
├── verify_installation.py
├── optimize_icons.py
├── templates/ (49 archivos HTML)
├── static/
│   ├── css/ (61 archivos)
│   ├── js/ (9 archivos)
│   └── icons/
├── docs/
├── logs/
├── audit_data/
├── security_data/
├── secure_backups/
└── database.sqlite
```

### 1.2 Consecuencias de la Estructura Actual

- ❌ **Mantenibilidad:** Difícil modificar código sin romper dependencias
- ❌ **Testing:** Imposible hacer unit tests efectivos
- ❌ **Escalabilidad:** No se puede dividir en módulos independientes
- ❌ **Colaboración:** Conflictos de merge constantes
- ❌ **Reutilización:** Código duplicado entre módulos
- ❌ **Performance:** Imports innecesarios cargan toda la aplicación

---

## 2. Estructura Objetivo

### 2.1 Estructura Final Propuesta

```
Sistema_prestamos_personales/
│
├── app/                          # PAQUETE PRINCIPAL DE LA APLICACIÓN
│   ├── __init__.py              # Application Factory
│   │
│   ├── blueprints/              # MÓDULOS FUNCIONALES (Blueprints)
│   │   ├── __init__.py
│   │   ├── auth/               # Autenticación y sesiones
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── utils.py
│   │   ├── prestamos/          # CRUD de préstamos
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── services.py
│   │   ├── abonos/             # Gestión de abonos
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── services.py
│   │   ├── dashboard/          # Dashboard y métricas
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── analytics.py
│   │   ├── clientes/           # Gestión de clientes
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── services.py
│   │   ├── riesgo/             # Análisis de riesgo
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── calculator.py
│   │   ├── consolidacion/      # Consolidación de deudas
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── services.py
│   │   ├── refinanciamiento/   # Refinanciamiento
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── services.py
│   │   ├── flujo_caja/         # Flujo de caja
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── projections.py
│   │   ├── reportes/           # Generación de reportes
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── generators.py
│   │   ├── admin/              # Panel administrativo
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── audit.py
│   │   └── api/                # API REST (opcional)
│   │       ├── __init__.py
│   │       └── routes.py
│   │
│   ├── models/                  # MODELOS DE DATOS
│   │   ├── __init__.py
│   │   ├── database.py         # Conexión y configuración DB
│   │   ├── prestamo.py         # Modelo de préstamos
│   │   ├── abono.py            # Modelo de abonos
│   │   ├── cliente.py          # Modelo de clientes
│   │   ├── usuario.py          # Modelo de usuarios
│   │   └── migrations.py       # Sistema de migraciones
│   │
│   ├── services/                # LÓGICA DE NEGOCIO
│   │   ├── __init__.py
│   │   ├── loan_calculator.py  # Cálculos de préstamos
│   │   ├── interest_calculator.py
│   │   ├── risk_analyzer.py    # Análisis de riesgo
│   │   ├── cash_flow.py        # Flujo de caja
│   │   └── pdf_generator.py    # Generación de PDFs
│   │
│   ├── core/                    # FUNCIONALIDADES CORE
│   │   ├── __init__.py
│   │   ├── config.py           # Configuración
│   │   ├── constants.py        # Constantes
│   │   ├── safe_math.py        # Matemáticas seguras
│   │   └── utils.py            # Utilidades generales
│   │
│   ├── security/                # MÓDULOS DE SEGURIDAD
│   │   ├── __init__.py
│   │   ├── middleware.py       # Security middleware
│   │   ├── validators.py       # Validadores
│   │   ├── monitor.py          # Monitor de seguridad
│   │   ├── logger.py           # Logger seguro
│   │   ├── backup.py           # Sistema de backups
│   │   └── audit.py            # Sistema de auditoría
│   │
│   ├── extensions/              # EXTENSIONES FLASK
│   │   ├── __init__.py
│   │   ├── csrf.py             # CSRF Protection
│   │   ├── cache.py            # Cache manager
│   │   └── db_pool.py          # Database pool
│   │
│   ├── templates/               # PLANTILLAS HTML (MOVIDAS)
│   │   ├── base.html
│   │   ├── auth/
│   │   ├── prestamos/
│   │   ├── dashboard/
│   │   ├── clientes/
│   │   └── ...
│   │
│   └── static/                  # ARCHIVOS ESTÁTICOS (MOVIDOS)
│       ├── css/
│       ├── js/
│       └── icons/
│
├── instance/                    # DATOS SENSIBLES (NO EN GIT)
│   ├── database.sqlite
│   ├── logs/
│   ├── audit_data/
│   ├── security_data/
│   └── secure_backups/
│
├── scripts/                     # SCRIPTS DE UTILIDAD
│   ├── __init__.py
│   ├── setup.py
│   ├── initial_setup.py
│   ├── daily_maintenance.py
│   ├── verify_installation.py
│   └── optimize_icons.py
│
├── tests/                       # TESTS UNITARIOS
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_prestamos.py
│   └── ...
│
├── docs/                        # DOCUMENTACIÓN
│   └── ...
│
├── .env                         # Variables de entorno
├── .gitignore
├── requirements.txt
├── run.py                       # PUNTO DE ENTRADA
├── wsgi.py                      # Para producción (Gunicorn)
├── config.py                    # Config principal
├── README.md
└── LICENSE
```

### 2.2 Beneficios de la Nueva Estructura

✅ **Modularidad:** Cada blueprint es independiente  
✅ **Testeable:** Unit tests por módulo  
✅ **Escalable:** Agregar features sin tocar código existente  
✅ **Mantenible:** Código organizado y fácil de encontrar  
✅ **Reusable:** Servicios compartidos entre blueprints  
✅ **Seguro:** Datos sensibles en `instance/` (excluido de git)

---

## 3. Plan de Migración Detallado

### FASE 1: Preparación y Backup (30 min)

#### 1.1 Crear Backup Completo
```bash
# Backup de base de datos
cp database.sqlite database.sqlite.backup-$(date +%Y%m%d_%H%M%S)

# Backup del código actual
git add -A
git commit -m "feat: backup antes de reestructuración"
git tag -a v1.0-pre-refactor -m "Estado antes de reestructuración"

# Crear rama para la migración
git checkout -b refactor/project-structure
```

#### 1.2 Crear Estructura de Carpetas Base
```bash
mkdir -p app/{blueprints,models,services,core,security,extensions}
mkdir -p app/blueprints/{auth,prestamos,abonos,dashboard,clientes,riesgo,consolidacion,refinanciamiento,flujo_caja,reportes,admin,api}
mkdir -p instance/{logs,audit_data,security_data,secure_backups}
mkdir -p scripts tests
```

#### 1.3 Crear Archivos `__init__.py`
```bash
# Crear __init__.py en todos los paquetes
touch app/__init__.py
touch app/blueprints/__init__.py
touch app/{models,services,core,security,extensions}/__init__.py
find app/blueprints -type d -exec touch {}/__init__.py \;
touch scripts/__init__.py
touch tests/__init__.py
```

---

### FASE 2: Migración de Configuración y Core (1 hora)

#### 2.1 Migrar `config.py`
**Acción:** Mover `config.py` → `app/core/config.py`

**Cambios necesarios:**
```python
# app/core/config.py
import os
from pathlib import Path
from dotenv import load_dotenv

# Cargar variables de entorno
load_dotenv()

# Rutas base
BASE_DIR = Path(__file__).resolve().parent.parent.parent
INSTANCE_DIR = BASE_DIR / 'instance'

class Config:
    """Configuración base"""
    SECRET_KEY = os.getenv('SECRET_KEY', 'default-secret-key-change-in-production')
    
    # Base de datos
    DATABASE_PATH = str(INSTANCE_DIR / 'database.sqlite')
    
    # Seguridad
    SESSION_COOKIE_SECURE = False  # True en producción
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    WTF_CSRF_ENABLED = True
    
    # Logging
    LOG_DIR = str(INSTANCE_DIR / 'logs')
    AUDIT_DIR = str(INSTANCE_DIR / 'audit_data')
    
class DevelopmentConfig(Config):
    DEBUG = True
    TESTING = False

class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = 'Strict'

class TestingConfig(Config):
    TESTING = True
    DATABASE_PATH = ':memory:'

# Configuración activa
config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}
```

#### 2.2 Migrar Módulos Core
```bash
# Mover archivos a app/core/
mv app_constants.py app/core/constants.py
mv safe_math.py app/core/safe_math.py
mv utils.py app/core/utils.py
mv logger.py app/core/logger.py
```

**Actualizar imports en cada archivo:**
```python
# Ejemplo en app/core/utils.py
from app.core.constants import LoanConstants, PaymentConstants
from app.core.safe_math import SafeMath
```

#### 2.3 Migrar Módulos de Seguridad
```bash
mv security_middleware.py app/security/middleware.py
mv security_monitor.py app/security/monitor.py
mv security_validator.py app/security/validators.py
mv secure_logger.py app/security/logger.py
mv secure_backup.py app/security/backup.py
mv audit_system.py app/security/audit.py
mv validators.py app/security/form_validators.py
```

#### 2.4 Migrar Extensiones
```bash
mv cache_manager.py app/extensions/cache.py
mv db_pool.py app/extensions/db_pool.py
mv db_optimizer.py app/extensions/db_optimizer.py
mv optimization_manager.py app/extensions/optimization.py
```

---

### FASE 3: Migración de Modelos (2 horas)

#### 3.1 Dividir `db.py` en Modelos

**db.py actual:** 277KB con todas las funciones mezcladas

**Estrategia de división:**

**`app/models/database.py`** - Conexión y utilidades base
```python
"""Conexión y utilidades de base de datos"""
import sqlite3
from contextlib import contextmanager
from app.core.config import config

@contextmanager
def get_db_connection():
    """Context manager para conexiones de BD"""
    conn = sqlite3.connect(config['default'].DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def crear_base_datos():
    """Crea las tablas de la base de datos"""
    # ... código actual de crear_base_datos()
```

**`app/models/migrations.py`** - Sistema de migraciones
```python
"""Sistema de migraciones de base de datos"""
from app.models.database import get_db_connection

def migrar_agregar_tipo_abono():
    """Migración: Agregar columna tipo_abono"""
    # ... código actual

def migrar_agregar_frecuencia_pago():
    """Migración: Agregar columna frecuencia_pago"""
    # ... código actual

# ...resto de migraciones...
```

**`app/models/prestamo.py`** - Modelo de préstamos
```python
"""Modelo y operaciones de préstamos"""
from typing import List, Tuple, Optional
from app.models.database import get_db_connection

def listar_prestamos() -> List[Tuple]:
    """Lista todos los préstamos"""
    # ... código actual de db.py

def registrar_prestamo(nombre, monto, interes, fecha, observaciones, cuotas, frecuencia):
    """Registra un nuevo préstamo"""
    # ... código actual

def actualizar_prestamo(prestamo_id, nombre, monto, interes, fecha, observaciones, cuotas, frecuencia):
    """Actualiza un préstamo existente"""
    # ... código actual

def eliminar_prestamo_bd(prestamo_id):
    """Elimina un préstamo"""
    # ... código actual

# ... resto de funciones de préstamos
```

**`app/models/abono.py`** - Modelo de abonos
```python
"""Modelo y operaciones de abonos"""
from app.models.database import get_db_connection

def registrar_abono(prestamo_id, monto, fecha, observaciones, tipo):
    """Registra un nuevo abono"""
    # ... código actual

def listar_abonos(prestamo_id):
    """Lista abonos de un préstamo"""
    # ... código actual

# ... resto de funciones de abonos
```

**`app/models/cliente.py`** - Modelo de clientes
```python
"""Modelo y operaciones de clientes"""
from app.models.database import get_db_connection

# Todas las funciones relacionadas con clientes de db.py
```

**`app/models/usuario.py`** - Modelo de usuarios y sesiones
```python
"""Modelo de usuarios y gestión de sesiones"""
from app.models.database import get_db_connection

def registrar_sesion_activa(user_id, session_id, ip_address, user_agent):
    """Registra una nueva sesión activa"""
    # ... código actual

# ... resto de funciones de sesiones
```

#### 3.2 Actualizar Imports en Nuevos Modelos

En cada archivo de modelo, actualizar imports:
```python
# Ejemplo en app/models/prestamo.py
from app.models.database import get_db_connection
from app.core.safe_math import SafeMath
from app.core.utils import formatear_moneda
```

---

### FASE 4: Migración de Servicios (2 horas)

#### 4.1 Crear Servicios de Lógica de Negocio

**`app/services/loan_calculator.py`**
```python
"""Servicios de cálculo de préstamos"""
from app.core.safe_math import SafeMath, FinancialCalculator
from app.models.prestamo import obtener_saldo_pendiente

class LoanCalculator:
    @staticmethod
    def calcular_cuota(monto, interes, plazo):
        """Calcula la cuota de un préstamo"""
        return FinancialCalculator.calculate_monthly_payment(monto, interes, plazo)
    
    @staticmethod
    def proyectar_amortizacion(prestamo_id):
        """Proyecta tabla de amortización"""
        # ... lógica actual de proyectar_cuotas()
```

**`app/services/interest_calculator.py`**
```python
"""Cálculos de intereses"""
from app.models.prestamo import listar_prestamos
from app.core.safe_math import SafeMath

def obtener_interes_estimado():
    """Calcula interés total estimado"""
    # ... código actual de db.py
```

**`app/services/risk_analyzer.py`**
```python
"""Análisis de riesgo crediticio"""
from app.models.prestamo import listar_prestamos_por_cliente
from app.models.cliente import obtener_tendencias_cliente_simplificadas

def calcular_score_riesgo(cliente_id):
    """Calcula score de riesgo de un cliente"""
    # ... lógica actual
```

**`app/services/pdf_generator.py`**
```python
"""Generación de reportes PDF"""
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph

class PDFGenerator:
    @staticmethod
    def generar_simulacion(datos):
        """Genera PDF de simulación"""
        # ... código actual de generar_pdf_simulacion()
    
    @staticmethod
    def generar_estado_cuenta(prestamo_id):
        """Genera PDF de estado de cuenta"""
        # ... código actual
```

**`app/services/cash_flow.py`**
```python
"""Servicios de flujo de caja"""
from app.models.database import get_db_connection

def calcular_flujo_proyectado(periodo):
    """Calcula flujo de caja proyectado"""
    # ... código de db.py relacionado con flujo de caja
```

---

### FASE 5: Creación de Blueprints (4 horas)

#### 5.1 Blueprint de Autenticación

**`app/blueprints/auth/__init__.py`**
```python
"""Blueprint de autenticación"""
from flask import Blueprint

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

from app.blueprints.auth import routes
```

**`app/blueprints/auth/routes.py`**
```python
"""Rutas de autenticación"""
from flask import render_template, request, redirect, url_for, flash, session
from app.blueprints.auth import auth_bp
from app.security.middleware import rate_limit_auth
from app.models.usuario import verificar_credenciales, registrar_sesion_activa

@auth_bp.route('/login', methods=['GET', 'POST'])
@rate_limit_auth(max_requests=8, window_minutes=15)
def login():
    """Inicio de sesión"""
    # ... código actual de la ruta /login en app.py
    # Cambiar render_template() para incluir folder: 'auth/login.html'
    
@auth_bp.route('/logout')
def logout():
    """Cerrar sesión"""
    # ... código actual

@auth_bp.route('/change-password', methods=['GET', 'POST'])
def change_password():
    """Cambiar contraseña"""
    # ... código actual
```

**`app/blueprints/auth/forms.py`**
```python
"""Formularios de autenticación"""
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField
from wtforms.validators import DataRequired, Length

class LoginForm(FlaskForm):
    username = StringField('Usuario', validators=[DataRequired()])
    password = PasswordField('Contraseña', validators=[DataRequired()])
    remember = BooleanField('Recordarme')
```

#### 5.2 Blueprint de Préstamos

**`app/blueprints/prestamos/__init__.py`**
```python
from flask import Blueprint

prestamos_bp = Blueprint('prestamos', __name__, url_prefix='/prestamos')

from app.blueprints.prestamos import routes
```

**`app/blueprints/prestamos/routes.py`**
```python
"""Rutas CRUD de préstamos"""
from flask import render_template, request, redirect, url_for, flash
from app.blueprints.prestamos import prestamos_bp
from app.models.prestamo import listar_prestamos, registrar_prestamo, actualizar_prestamo, eliminar_prestamo_bd
from app.security.middleware import login_required, validate_csrf_token

@prestamos_bp.route('/')
@login_required
def index():
    """Lista de préstamos"""
    # ... código actual de la ruta / en app.py (vista principal)
    prestamos = listar_prestamos()
    return render_template('prestamos/index.html', prestamos=prestamos)

@prestamos_bp.route('/nuevo', methods=['GET', 'POST'])
@login_required
@validate_csrf_token
def nuevo():
    """Crear nuevo préstamo"""
    # ... código actual de /nuevo
    return render_template('prestamos/nuevo.html')

@prestamos_bp.route('/editar/<int:id>', methods=['GET', 'POST'])
@login_required
@validate_csrf_token
def editar(id):
    """Editar préstamo"""
    # ... código actual de /editar/<id>
    return render_template('prestamos/editar.html')

@prestamos_bp.route('/eliminar/<int:id>')
@login_required
def eliminar(id):
    """Eliminar préstamo"""
    # ... código actual de /eliminar/<id>
```

**`app/blueprints/prestamos/services.py`**
```python
"""Lógica de negocio específica de préstamos"""
from app.models.prestamo import obtener_saldo_pendiente
from app.services.loan_calculator import LoanCalculator

def procesar_datos_prestamo(form_data):
    """Procesa y valida datos de formulario de préstamo"""
    # Lógica de validación y procesamiento
    pass

def calcular_resumen_prestamo(prestamo_id):
    """Calcula resumen completo de un préstamo"""
    pass
```

#### 5.3 Blueprint de Dashboard

**`app/blueprints/dashboard/__init__.py`**
```python
from flask import Blueprint

dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')

from app.blueprints.dashboard import routes
```

**`app/blueprints/dashboard/routes.py`**
```python
"""Dashboard principal y métricas"""
from flask import render_template
from app.blueprints.dashboard import dashboard_bp
from app.services.interest_calculator import obtener_interes_estimado
from app.models.prestamo import listar_prestamos

@dashboard_bp.route('/')
@login_required
def index():
    """Dashboard principal"""
    # Código de métricas y estadísticas
    return render_template('dashboard/index.html')
```

#### 5.4 Blueprint de Abonos

**`app/blueprints/abonos/__init__.py`**
```python
from flask import Blueprint

abonos_bp = Blueprint('abonos', __name__, url_prefix='/abonos')

from app.blueprints.abonos import routes
```

**`app/blueprints/abonos/routes.py`**
```python
"""Rutas de gestión de abonos"""
from flask import render_template, request, redirect, url_for
from app.blueprints.abonos import abonos_bp
from app.models.abono import registrar_abono, listar_abonos

@abonos_bp.route('/<int:prestamo_id>/abonar', methods=['GET', 'POST'])
@login_required
def abonar(prestamo_id):
    """Registrar abono"""
    # ... código actual de /abonar/<prestamo_id>
    return render_template('abonos/abonar.html')

@abonos_bp.route('/<int:prestamo_id>/historial')
@login_required
def historial(prestamo_id):
    """Historial de abonos"""
    # ... código actual de /historial/<prestamo_id>
    return render_template('abonos/historial.html')
```

#### 5.5 Blueprints Adicionales

**Crear de manera similar para:**
- `app/blueprints/clientes/` - Gestión de clientes
- `app/blueprints/riesgo/` - Análisis de riesgo
- `app/blueprints/consolidacion/` - Consolidación de deudas
- `app/blueprints/refinanciamiento/` - Refinanciamiento
- `app/blueprints/flujo_caja/` - Flujo de caja
- `app/blueprints/reportes/` - Reportes y exportaciones
- `app/blueprints/admin/` - Panel administrativo
- `app/blueprints/api/` - API REST

---

### FASE 6: Application Factory (1 hora)

#### 6.1 Crear `app/__init__.py` (Application Factory)

**`app/__init__.py`**
```python
"""
Application Factory para Sistema de Préstamos
"""
from flask import Flask
from app.core.config import config
from app.extensions import csrf, cache, db_pool
from app.security import init_security

def create_app(config_name='default'):
    """
    Application Factory Pattern
    
    Args:
        config_name: Nombre de configuración ('development', 'production', 'testing')
    
    Returns:
        Aplicación Flask configurada
    """
    app = Flask(__name__, instance_relative_config=True)
    
    # Cargar configuración
    app.config.from_object(config[config_name])
    
    # Asegurar que la carpeta instance existe
    try:
        import os
        os.makedirs(app.instance_path, exist_ok=True)
    except OSError:
        pass
    
    # Inicializar extensiones
    init_extensions(app)
    
    # Inicializar seguridad
    init_security(app)
    
    # Registrar blueprints
    register_blueprints(app)
    
    # Registrar error handlers
    register_error_handlers(app)
    
    # Registrar context processors
    register_context_processors(app)
    
    # Registrar filtros de templates
    register_template_filters(app)
    
    return app

def init_extensions(app):
    """Inicializa extensiones Flask"""
    from app.extensions.csrf import init_csrf
    from app.extensions.cache import init_cache
    from app.extensions.db_pool import init_db_pool
    
    init_csrf(app)
    init_cache(app)
    init_db_pool(app)

def register_blueprints(app):
    """Registra todos los blueprints"""
    from app.blueprints.auth import auth_bp
    from app.blueprints.prestamos import prestamos_bp
    from app.blueprints.abonos import abonos_bp
    from app.blueprints.dashboard import dashboard_bp
    from app.blueprints.clientes import clientes_bp
    from app.blueprints.riesgo import riesgo_bp
    from app.blueprints.consolidacion import consolidacion_bp
    from app.blueprints.refinanciamiento import refinanciamiento_bp
    from app.blueprints.flujo_caja import flujo_caja_bp
    from app.blueprints.reportes import reportes_bp
    from app.blueprints.admin import admin_bp
    from app.blueprints.api import api_bp
    
    # Registrar blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(prestamos_bp)
    app.register_blueprint(abonos_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(clientes_bp)
    app.register_blueprint(riesgo_bp)
    app.register_blueprint(consolidacion_bp)
    app.register_blueprint(refinanciamiento_bp)
    app.register_blueprint(flujo_caja_bp)
    app.register_blueprint(reportes_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)

def register_error_handlers(app):
    """Registra manejadores de errores"""
    from flask import render_template
    
    @app.errorhandler(404)
    def not_found(error):
        return render_template('errors/404.html'), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        return render_template('errors/500.html'), 500
    
    @app.errorhandler(403)
    def forbidden(error):
        return render_template('errors/403.html'), 403

def register_context_processors(app):
    """Registra procesadores de contexto"""
    from app.models.prestamo import obtener_alertas
    
    @app.context_processor
    def inject_alerts():
        return {'cantidad_alertas': len(obtener_alertas())}

def register_template_filters(app):
    """Registra filtros de templates"""
    from app.core.utils import formatear_moneda
    
    @app.template_filter('currency')
    def currency_filter(value):
        return formatear_moneda(value)
```

#### 6.2 Crear Punto de Entrada `run.py`

**`run.py`** (en la raíz del proyecto)
```python
"""
Punto de entrada principal para el servidor de desarrollo
"""
import os
from app import create_app

# Determinar entorno
env = os.getenv('FLASK_ENV', 'development')

# Crear aplicación
app = create_app(env)

if __name__ == '__main__':
    # Servidor de desarrollo
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=(env == 'development')
    )
```

#### 6.3 Crear WSGI Entry Point

**`wsgi.py`** (para producción con Gunicorn)
```python
"""
WSGI entry point para producción
Uso: gunicorn -w 4 -b 0.0.0.0:5000 wsgi:app
"""
import os
from app import create_app

# Crear app en modo producción
app = create_app('production')

if __name__ == '__main__':
    app.run()
```

---

### FASE 7: Migración de Templates y Static (1 hora)

#### 7.1 Mover Templates

```bash
# Mover templates a app/templates/
mv templates app/

# Organizar por blueprint
mkdir -p app/templates/{auth,prestamos,abonos,dashboard,clientes,riesgo,consolidacion,refinanciamiento,flujo_caja,reportes,admin}

# Mover templates a sus carpetas correspondientes
mv app/templates/login.html app/templates/auth/
mv app/templates/change_password.html app/templates/auth/
mv app/templates/forgot_password.html app/templates/auth/
mv app/templates/initial_setup.html app/templates/auth/

mv app/templates/nuevo.html app/templates/prestamos/
mv app/templates/editar.html app/templates/prestamos/
mv app/templates/index.html app/templates/prestamos/

mv app/templates/abonar.html app/templates/abonos/
mv app/templates/historial.html app/templates/abonos/

# ... continuar con el resto de templates ...
```

#### 7.2 Actualizar Referencias en Templates

**Actualizar `url_for()` en todos los templates:**

```html
<!-- ANTES -->
<a href="{{ url_for('login') }}">Login</a>
<a href="{{ url_for('nuevo') }}">Nuevo Préstamo</a>

<!-- DESPUÉS -->
<a href="{{ url_for('auth.login') }}">Login</a>
<a href="{{ url_for('prestamos.nuevo') }}">Nuevo Préstamo</a>
```

**Buscar y reemplazar en masa:**
```bash
# En Linux/Mac
find app/templates -name "*.html" -exec sed -i "s/url_for('login'/url_for('auth.login'/g" {} +
find app/templates -name "*.html" -exec sed -i "s/url_for('logout'/url_for('auth.logout'/g" {} +
find app/templates -name "*.html" -exec sed -i "s/url_for('index'/url_for('prestamos.index'/g" {} +
find app/templates -name "*.html" -exec sed -i "s/url_for('nuevo'/url_for('prestamos.nuevo'/g" {} +
# ... continuar con todos los endpoints ...
```

#### 7.3 Mover Archivos Estáticos

```bash
# Mover static a app/static/
mv static app/
```

**Actualizar referencias en templates (si es necesario):**
```html
<!-- Las rutas de static/ se mantienen igual gracias a Flask -->
<link rel="stylesheet" href="{{ url_for('static', filename='css/index.css') }}">
```

---

### FASE 8: Migración de Scripts Utilitarios (30 min)

```bash
# Mover scripts a carpeta scripts/
mv setup.py scripts/
mv initial_setup.py scripts/
mv daily_maintenance.py scripts/
mv verify_installation.py scripts/
mv optimize_icons.py scripts/
```

**Actualizar imports en scripts:**
```python
# scripts/setup.py
import sys
from pathlib import Path

# Agregar raíz del proyecto al path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app
from app.models.database import crear_base_datos

# ... resto del código
```

---

### FASE 9: Migración de Datos Sensibles a Instance (30 min)

```bash
# Mover base de datos y datos sensibles
mv database.sqlite instance/
mv logs instance/
mv audit_data instance/
mv security_data instance/
mv secure_backups instance/
mv security_logs.json instance/
mv login_counter.json instance/
mv maintenance.log instance/
```

**Actualizar `.gitignore`:**
```gitignore
# Carpeta instance con datos sensibles
instance/
!instance/.gitkeep

# Mantener archivos de configuración
!instance/config.py

# Python
__pycache__/
*.py[cod]
*$py.class
.venv/
venv/
.env

# IDEs
.vscode/
.idea/

# Temporales
temp/
*.log
```

**Crear `instance/.gitkeep`:**
```bash
touch instance/.gitkeep
```

---

## 4. Actualizaciones de Rutas y Endpoints

### 4.1 Tabla de Mapeo de Rutas

| Ruta Anterior | Ruta Nueva | Blueprint | Método |
|---------------|------------|-----------|--------|
| `/login` | `/auth/login` | auth | GET, POST |
| `/logout` | `/auth/logout` | auth | GET |
| `/change-password` | `/auth/change-password` | auth | GET, POST |
| `/forgot-password` | `/auth/forgot-password` | auth | GET, POST |
| `/initial-setup` | `/auth/initial-setup` | auth | GET, POST |
| `/` | `/prestamos/` | prestamos | GET |
| `/nuevo` | `/prestamos/nuevo` | prestamos | GET, POST |
| `/editar/<id>` | `/prestamos/editar/<id>` | prestamos | GET, POST |
| `/eliminar/<id>` | `/prestamos/eliminar/<id>` | prestamos | POST |
| `/abonar/<id>` | `/abonos/<id>/abonar` | abonos | GET, POST |
| `/historial/<id>` | `/abonos/<id>/historial` | abonos | GET |
| `/eliminar_abono/<id>` | `/abonos/<id>/eliminar` | abonos | POST |
| `/dashboard` | `/dashboard/` | dashboard | GET |
| `/clientes` | `/clientes/` | clientes | GET |
| `/cliente/<id>` | `/clientes/<id>` | clientes | GET |
| `/panel-riesgo` | `/riesgo/panel` | riesgo | GET |
| `/consolidacion` | `/consolidacion/` | consolidacion | GET |
| `/refinanciamiento` | `/refinanciamiento/` | refinanciamiento | GET |
| `/flujo-caja` | `/flujo-caja/` | flujo_caja | GET |
| `/simulador` | `/reportes/simulador` | reportes | GET, POST |
| `/api/...` | `/api/...` | api | GET, POST |
| `/admin/...` | `/admin/...` | admin | GET, POST |

### 4.2 Actualización de Redirects

**Buscar y reemplazar en código Python:**
```python
# ANTES
return redirect(url_for('index'))
return redirect(url_for('login'))
return redirect(url_for('nuevo'))

# DESPUÉS
return redirect(url_for('prestamos.index'))
return redirect(url_for('auth.login'))
return redirect(url_for('prestamos.nuevo'))
```

### 4.3 Actualización de API Endpoints

Si tienes llamadas AJAX en JavaScript, actualizar:

```javascript
// static/js/app.js

// ANTES
fetch('/api/prestamos')

// DESPUÉS
fetch('/api/prestamos') // Se mantiene igual si api_bp tiene prefix='/api'
```

---

## 5. Checklist de Verificación

### 5.1 Pre-Migración
- [ ] Backup completo de base de datos
- [ ] Commit en Git con tag de versión
- [ ] Crear rama de refactoring
- [ ] Documentar estado actual

### 5.2 Durante Migración

**Estructura:**
- [ ] Carpetas creadas correctamente
- [ ] Todos los `__init__.py` en su lugar
- [ ] `instance/` creado y configurado

**Módulos Core:**
- [ ] `app/core/config.py` migrado
- [ ] `app/core/constants.py` migrado
- [ ] `app/core/safe_math.py` migrado
- [ ] `app/core/utils.py` migrado
- [ ] Imports actualizados en módulos core

**Seguridad:**
- [ ] Todos los módulos `security_*.py` migrados
- [ ] Imports actualizados
- [ ] Middleware configurado correctamente

**Modelos:**
- [ ] `app/models/database.py` creado
- [ ] `app/models/migrations.py` creado
- [ ] `app/models/prestamo.py` creado
- [ ] `app/models/abono.py` creado
- [ ] `app/models/cliente.py` creado
- [ ] `app/models/usuario.py` creado
- [ ] Imports actualizados

**Servicios:**
- [ ] `app/services/loan_calculator.py` creado
- [ ] `app/services/interest_calculator.py` creado
- [ ] `app/services/risk_analyzer.py` creado
- [ ] `app/services/pdf_generator.py` creado
- [ ] `app/services/cash_flow.py` creado

**Blueprints:**
- [ ] `auth` blueprint creado y registrado
- [ ] `prestamos` blueprint creado y registrado
- [ ] `abonos` blueprint creado y registrado
- [ ] `dashboard` blueprint creado y registrado
- [ ] `clientes` blueprint creado y registrado
- [ ] `riesgo` blueprint creado y registrado
- [ ] `consolidacion` blueprint creado y registrado
- [ ] `refinanciamiento` blueprint creado y registrado
- [ ] `flujo_caja` blueprint creado y registrado
- [ ] `reportes` blueprint creado y registrado
- [ ] `admin` blueprint creado y registrado
- [ ] `api` blueprint creado y registrado

**Application Factory:**
- [ ] `app/__init__.py` implementado
- [ ] `run.py` creado
- [ ] `wsgi.py` creado
- [ ] Extensiones inicializadas correctamente
- [ ] Blueprints registrados
- [ ] Error handlers configurados

**Templates y Static:**
- [ ] Templates movidos a `app/templates/`
- [ ] Templates organizados por blueprint
- [ ] `url_for()` actualizado en templates
- [ ] Static movido a `app/static/`

**Scripts:**
- [ ] Scripts movidos a `scripts/`
- [ ] Imports actualizados en scripts
- [ ] `scripts/__init__.py` creado

**Instance:**
- [ ] Database movido a `instance/`
- [ ] Logs movidos a `instance/`
- [ ] Datos sensibles movidos a `instance/`
- [ ] `.gitignore` actualizado

### 5.3 Testing Post-Migración

**Funcionalidad Básica:**
- [ ] Aplicación inicia sin errores
- [ ] Página de login se muestra correctamente
- [ ] Login funciona
- [ ] Logout funciona
- [ ] Dashboard carga correctamente

**Préstamos:**
- [ ] Listar préstamos funciona
- [ ] Crear préstamo funciona
- [ ] Editar préstamo funciona
- [ ] Eliminar préstamo funciona
- [ ] Calcular saldo funciona

**Abonos:**
- [ ] Registrar abono funciona
- [ ] Listar abonos funciona
- [ ] Eliminar abono funciona

**Clientes:**
- [ ] Listar clientes funciona
- [ ] Ver detalle de cliente funciona
- [ ] Análisis de riesgo funciona

**Reportes:**
- [ ] Simulador funciona
- [ ] Generación de PDF funciona
- [ ] Exportación de datos funciona

**Seguridad:**
- [ ] CSRF protection activo
- [ ] Rate limiting funciona
- [ ] Logging de auditoría funciona
- [ ] Backup system funciona

**Performance:**
- [ ] Tiempo de carga aceptable
- [ ] Sin N+1 queries
- [ ] Cache funcionando

### 5.4 Limpieza Final
- [ ] Eliminar archivos antiguos de la raíz
- [ ] Verificar que no queden imports rotos
- [ ] Actualizar `README.md`
- [ ] Actualizar documentación en `docs/`
- [ ] Commit final de migración

---

## 6. Rollback Plan

### 6.1 Si algo sale mal DURANTE la migración:

```bash
# Descartar cambios y volver al estado anterior
git checkout .
git clean -fd

# Volver al commit anterior
git reset --hard HEAD

# O volver al tag
git checkout v1.0-pre-refactor
```

### 6.2 Si los problemas aparecen DESPUÉS del deployment:

```bash
# Volver a la versión anterior desde el tag
git checkout v1.0-pre-refactor

# Crear branch de hotfix
git checkout -b hotfix/rollback-refactor

# Restaurar base de datos
cp instance/database.sqlite.backup-YYYYMMDD_HHMMSS instance/database.sqlite

# Reiniciar servidor
```

### 6.3 Backup Continuo Durante Migración

**Después de cada FASE completada:**
```bash
git add -A
git commit -m "refactor: FASE X completada - [descripción]"
git tag -a v1.1-phase-X -m "FASE X de reestructuración completada"
```

De esta manera, siempre puedes volver a cualquier fase.

---

## 📝 Notas Importantes

### Consideraciones de Imports

**Regla general:** Imports relativos dentro del paquete `app/`

```python
# ✅ CORRECTO
from app.models.prestamo import listar_prestamos
from app.services.loan_calculator import LoanCalculator
from app.core.utils import formatear_moneda

# ❌ INCORRECTO
from models.prestamo import listar_prestamos  # No funciona
from ..models.prestamo import listar_prestamos  # Solo en subpaquetes
```

### Testing Durante la Migración

**Crear tests básicos desde el principio:**

```python
# tests/test_basic.py
def test_app_creation():
    """Test que la app se crea correctamente"""
    from app import create_app
    app = create_app('testing')
    assert app is not None

def test_config():
    """Test que la configuración se carga"""
    from app import create_app
    app = create_app('testing')
    assert app.config['TESTING'] is True
```

**Ejecutar:**
```bash
pytest tests/
```

### Base de Datos

**No modificar la estructura de la BD**, solo cambiar las rutas de acceso:

```python
# app/core/config.py
DATABASE_PATH = str(INSTANCE_DIR / 'database.sqlite')
```

### Variables de Entorno

**Actualizar `.env` si es necesario:**
```bash
FLASK_APP=run.py
FLASK_ENV=development
SECRET_KEY=tu-clave-secreta-aqui
DATABASE_PATH=instance/database.sqlite
```

### Deployment a Producción

**Actualizar scripts de deployment:**
```bash
# Antes
python app.py

# Después con Gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 wsgi:app
```

---

## ✅ Resultado Esperado

Al finalizar este plan, tendrás:

1. ✅ **Código modular:** Cada módulo tiene responsabilidad única
2. ✅ **Fácil mantenimiento:** Cambios aislados por blueprint
3. ✅ **Testeable:** Unit tests por módulo
4. ✅ **Escalable:** Fácil agregar nuevas features
5. ✅ **Profesional:** Sigue best practices de Flask
6. ✅ **Seguro:** Datos sensibles fuera de git
7. ✅ **Documentado:** Estructura clara y comprensible

---

## 🚀 Comando para Empezar

```bash
# 1. Crear backup
git add -A
git commit -m "feat: backup pre-reestructuración"
git tag -a v1.0-pre-refactor -m "Estado antes de reestructuración"

# 2. Crear rama de trabajo
git checkout -b refactor/project-structure

# 3. Seguir FASE 1 del plan
echo "¡Empecemos! 💪"
```

---

**Autor:** Antigravity AI  
**Fecha:** 2025-11-26  
**Versión:** 1.0
