# 🏗️ Arquitectura del Sistema - Sistema de Gestión de Préstamos

> **Versión:** 2.5.0  
> **Última actualización:** 30 de Diciembre, 2025

## 📑 Tabla de Contenidos

- [Visión General](#-visión-general)
- [Arquitectura de Alto Nivel](#-arquitectura-de-alto-nivel)
- [Estructura del Proyecto](#-estructura-del-proyecto)
- [Capa de Presentación (Blueprints)](#-capa-de-presentación-blueprints)
- [Capa de Dominio](#-capa-de-dominio)
- [Capa de Infraestructura](#-capa-de-infraestructura)
- [Capa de Servicios de Aplicación](#-capa-de-servicios-de-aplicación)
- [Base de Datos](#-base-de-datos)
- [Frontend y PWA](#-frontend-y-pwa)
- [Seguridad](#-seguridad)
- [Patrones de Diseño](#-patrones-de-diseño)

---

## 🎯 Visión General

El Sistema de Gestión de Préstamos v2.5.0 es una **aplicación web monolítica moderna** construida con Flask, siguiendo una arquitectura de capas limpia que separa:

- **Presentación**: Manejo de requests HTTP (Blueprints)
- **Dominio**: Lógica de negocio pura (Entidades, Servicios)
- **Infraestructura**: Persistencia, Seguridad, Logging

### Principios Arquitectónicos

| Principio | Implementación |
|-----------|----------------|
| **Separation of Concerns** | Capas independientes con responsabilidades claras |
| **Dependency Inversion** | Los Blueprints dependen de abstracciones (Services), no de implementaciones |
| **Single Responsibility** | Cada módulo tiene una única razón para cambiar |
| **Security by Design** | Seguridad integrada en cada capa |

---

## 🏛️ Arquitectura de Alto Nivel

```mermaid
graph TB
    subgraph "Cliente (Browser/PWA)"
        UI[Templates Jinja2]
        JS[JavaScript Modules]
        SW[Service Worker]
    end

    subgraph "Flask Application"
        subgraph "app/blueprints/ (12 módulos)"
            BP_Admin[admin.py]
            BP_Loans[loans.py]
            BP_Auth[auth.py]
            BP_Dashboard[dashboard.py]
            BP_Clients[clients.py]
            BP_Payments[payments.py]
            BP_Cashflow[cashflow.py]
            BP_Consolidation[consolidation.py]
            BP_Refinancing[refinancing.py]
            BP_API[api.py]
            BP_PWA[pwa.py]
        end

        subgraph "app/domain/"
            Entities[entities.py]
            Validators[validators.py]
            subgraph "services/"
                SVC_Financial[financial.py]
                SVC_Statistics[statistics.py]
                SVC_Risk[risk.py]
                SVC_Cashflow[cashflow.py]
                SVC_Consolidation[consolidation.py]
            end
        end

        subgraph "app/infrastructure/"
            subgraph "database/"
                Connection[connection.py + pool.py]
                Schema[schema.py]
                subgraph "repositories/"
                    Repo_Loan[loan.py]
                    Repo_Client[client.py]
                    Repo_Payment[payment.py]
                    Repo_Log[log.py]
                end
            end
            subgraph "security/"
                Auth[auth.py]
                Middleware[middleware.py]
                RecoveryKeys[recovery_keys.py]
                Permissions[permissions.py]
            end
            subgraph "logging/"
                Logger[logger.py]
                SecureLogger[secure_logger.py]
            end
            subgraph "backup/"
                SecureBackup[secure_backup.py]
            end
        end

        subgraph "app/services/"
            AuditService[audit_service.py]
            ReportService[report_service.py]
            CacheService[cache_service.py]
        end
    end

    subgraph "Persistencia"
        SQLite[(database.sqlite)]
        Logs[(logs/)]
        Backups[(secure_backups/)]
    end

    UI --> BP_Admin & BP_Loans & BP_Dashboard
    BP_Admin --> SVC_Statistics
    BP_Loans --> SVC_Financial & Repo_Loan
    BP_Auth --> Auth
    SVC_Financial --> Repo_Loan & Repo_Payment
    Repo_Loan --> Connection
    Connection --> SQLite
    Auth --> Middleware
    AuditService --> SecureLogger
```

---

## 📁 Estructura del Proyecto

```
Sistema_prestamos_personales/
│
├── app.py                          # Entry point (26 líneas)
├── requirements.txt                # Dependencias Python
├── database.sqlite                 # Base de datos SQLite (WAL mode)
│
├── app/                            # Paquete principal (61 módulos Python)
│   ├── __init__.py                 # Application Factory: create_app()
│   │
│   ├── blueprints/                 # Capa de Presentación (12 módulos)
│   │   ├── __init__.py             # register_blueprints()
│   │   ├── admin.py                # 677 líneas - Panel admin, seguridad
│   │   ├── auth.py                 # 470 líneas - Login, logout, recovery
│   │   ├── loans.py                # 615 líneas - CRUD préstamos
│   │   ├── payments.py             # 160 líneas - Registro de abonos
│   │   ├── clients.py              # 530 líneas - Gestión clientes
│   │   ├── dashboard.py            # 870 líneas - Panel principal
│   │   ├── cashflow.py             # 435 líneas - Flujo de caja
│   │   ├── consolidation.py        # 315 líneas - Consolidación
│   │   ├── refinancing.py          # 346 líneas - Refinanciamiento
│   │   ├── api.py                  # 230 líneas - API REST
│   │   └── pwa.py                  # 25 líneas - Manifest, SW
│   │
│   ├── domain/                     # Capa de Dominio
│   │   ├── entities.py             # Entidades del dominio
│   │   ├── validators.py           # Validadores de negocio
│   │   └── services/               # Servicios de dominio
│   │       ├── financial.py        # Cálculos financieros
│   │       ├── statistics.py       # Estadísticas y métricas
│   │       ├── risk.py             # Scoring crediticio
│   │       ├── cashflow.py         # Proyecciones de flujo
│   │       └── consolidation.py    # Lógica de consolidación
│   │
│   ├── infrastructure/             # Capa de Infraestructura
│   │   ├── database/               # Acceso a datos
│   │   │   ├── connection.py       # get_db_connection()
│   │   │   ├── pool.py             # Connection pooling
│   │   │   ├── schema.py           # DDL y migraciones
│   │   │   ├── optimizer.py        # Optimizaciones SQLite
│   │   │   └── repositories/       # Patrón Repository
│   │   │       ├── base.py         # BaseRepository
│   │   │       ├── loan.py         # LoanRepository
│   │   │       ├── client.py       # ClientRepository
│   │   │       ├── payment.py      # PaymentRepository
│   │   │       └── log.py          # LogRepository
│   │   ├── security/               # Seguridad
│   │   │   ├── auth.py             # AuthManager
│   │   │   ├── middleware.py       # SecurityMiddleware
│   │   │   ├── recovery_keys.py    # Claves de recuperación
│   │   │   ├── permissions.py      # Control de acceso
│   │   │   ├── validator.py        # Validación de entrada
│   │   │   └── monitor.py          # Monitoreo de seguridad
│   │   ├── logging/                # Logging
│   │   │   ├── logger.py           # Logger general
│   │   │   └── secure_logger.py    # Logging cifrado
│   │   └── backup/                 # Backups
│   │       └── secure_backup.py    # Backup cifrado
│   │
│   ├── services/                   # Servicios de Aplicación
│   │   ├── audit_service.py        # Auditoría unificada
│   │   ├── report_service.py       # Generación de PDFs
│   │   ├── cache_service.py        # Cache LRU
│   │   └── optimization_service.py # Optimizaciones
│   │
│   ├── core/                       # Configuración
│   │   ├── config.py               # Variables de entorno
│   │   └── constants.py            # Constantes globales
│   │
│   └── utils/                      # Utilidades
│
├── templates/                      # Plantillas Jinja2 (58 archivos)
│   ├── base.html                   # Layout principal
│   ├── admin/                      # Templates de admin
│   ├── auth/                       # Templates de auth
│   ├── loans/                      # Templates de préstamos
│   ├── clients/                    # Templates de clientes
│   ├── refinancing/                # Templates refinanciamiento
│   └── errors/                     # Páginas de error
│
├── static/                         # Assets frontend (83 archivos)
│   ├── css/                        # Design System ITCSS + BEM
│   ├── js/                         # Módulos JavaScript
│   ├── icons/                      # Iconos PWA
│   └── manifest.json               # PWA manifest
│
├── tests/                          # Suite de pruebas
│   ├── unit/                       # Tests unitarios
│   ├── integration/                # Tests de integración
│   └── test_suite_completo.py      # Suite completa
│
├── scripts/                        # Scripts de administración
└── docs/                           # Documentación
```

---

## 🎨 Capa de Presentación (Blueprints)

Los **Blueprints** manejan el routing HTTP y la interacción con el usuario. No contienen lógica de negocio, solo:

1. Validación de entrada (formularios, parámetros)
2. Autenticación/Autorización (decoradores)
3. Llamadas a servicios de dominio
4. Renderizado de templates o respuestas JSON

### Blueprints Registrados

| Blueprint | Archivo | Prefijo URL | Responsabilidad |
|-----------|---------|-------------|-----------------|
| `admin` | `admin.py` | `/admin` | Panel de administración, auditoría, seguridad |
| `auth` | `auth.py` | `/auth` | Login, logout, forgot password, recovery keys |
| `loans` | `loans.py` | `/prestamos` | CRUD de préstamos, simulador |
| `payments` | `payments.py` | (raíz) | Registro y gestión de abonos |
| `clients` | `clients.py` | `/clientes` | CRUD de clientes, historial |
| `dashboard` | `dashboard.py` | (raíz) | Panel principal, alertas, estadísticas |
| `cashflow` | `cashflow.py` | `/flujo_caja` | Proyecciones, calendario de pagos |
| `consolidation` | `consolidation.py` | `/consolidacion` | Unificación de deudas |
| `refinancing` | `refinancing.py` | `/refinanciamiento` | Modificación de condiciones |
| `api` | `api.py` | `/api` | Endpoints REST para integración |
| `pwa` | `pwa.py` | (raíz) | Manifest, service worker |

### Ejemplo de Blueprint

```python
# app/blueprints/loans.py
from flask import Blueprint, render_template, request, flash, redirect, url_for
from app.infrastructure.security.auth import login_required
from app.domain.services import get_financial_service
from app.infrastructure.database.repositories import get_loan_repository

bp = Blueprint('loans', __name__, url_prefix='/prestamos')

@bp.route('/nuevo', methods=['GET', 'POST'])
@login_required
def nuevo_prestamo():
    if request.method == 'POST':
        # 1. Validar entrada
        datos = validar_formulario_prestamo(request.form)
        
        # 2. Usar servicio de dominio para lógica de negocio
        financial_svc = get_financial_service()
        cronograma = financial_svc.calcular_cronograma(datos)
        
        # 3. Persistir usando repositorio
        loan_repo = get_loan_repository()
        prestamo_id = loan_repo.crear(datos, cronograma)
        
        flash('Préstamo creado exitosamente', 'success')
        return redirect(url_for('loans.detalle', id=prestamo_id))
    
    return render_template('loans/nuevo.html')
```

---

## 🧠 Capa de Dominio

La capa de dominio contiene la **lógica de negocio pura**, sin dependencias de frameworks o infraestructura.

### Módulos del Dominio

| Módulo | Ubicación | Responsabilidad |
|--------|-----------|-----------------|
| **Entities** | `domain/entities.py` | Definición de entidades (Prestamo, Cliente, Abono) |
| **Validators** | `domain/validators.py` | Reglas de validación de negocio |
| **FinancialService** | `domain/services/financial.py` | Cálculos de cuotas, intereses, amortización |
| **StatisticsService** | `domain/services/statistics.py` | Métricas, KPIs, alertas |
| **RiskService** | `domain/services/risk.py` | Scoring crediticio, análisis de riesgo |
| **CashflowService** | `domain/services/cashflow.py` | Proyecciones de flujo de caja |
| **ConsolidationService** | `domain/services/consolidation.py` | Lógica de consolidación y refinanciamiento |

### Ejemplo de Servicio de Dominio

```python
# app/domain/services/financial.py
from decimal import Decimal
from typing import List, Dict

class FinancialService:
    """Servicio de cálculos financieros (lógica pura, sin I/O)."""
    
    def calcular_cuota_fija(self, monto: Decimal, tasa_mensual: Decimal, 
                           num_cuotas: int) -> Decimal:
        """Calcula cuota fija usando fórmula de anualidad (sistema francés)."""
        if tasa_mensual == 0:
            return monto / num_cuotas
        
        factor = (1 + tasa_mensual) ** num_cuotas
        return monto * (tasa_mensual * factor) / (factor - 1)
    
    def generar_cronograma(self, monto: Decimal, tasa_anual: Decimal,
                          num_cuotas: int, fecha_inicio: date) -> List[Dict]:
        """Genera tabla de amortización completa."""
        tasa_mensual = tasa_anual / 12
        cuota = self.calcular_cuota_fija(monto, tasa_mensual, num_cuotas)
        
        cronograma = []
        saldo = monto
        
        for i in range(1, num_cuotas + 1):
            interes = saldo * tasa_mensual
            capital = cuota - interes
            saldo -= capital
            
            cronograma.append({
                'numero': i,
                'fecha': fecha_inicio + timedelta(days=30*i),
                'cuota': round(cuota, 2),
                'capital': round(capital, 2),
                'interes': round(interes, 2),
                'saldo': round(max(0, saldo), 2)
            })
        
        return cronograma
```

---

## 🔧 Capa de Infraestructura

La capa de infraestructura implementa los detalles técnicos: persistencia, seguridad, logging.

### Módulos de Infraestructura

#### Database (`infrastructure/database/`)

| Módulo | Responsabilidad |
|--------|-----------------|
| `connection.py` | Context manager para conexiones SQLite |
| `pool.py` | Pool de conexiones con límite configurable |
| `schema.py` | DDL, migraciones automáticas, init_database() |
| `optimizer.py` | PRAGMA optimizations, índices |

#### Repositories (`infrastructure/database/repositories/`)

Implementan el **patrón Repository** para abstraer el acceso a datos:

```python
# app/infrastructure/database/repositories/loan.py
from app.infrastructure.database.connection import get_db_connection

class LoanRepository:
    """Repositorio para operaciones de Préstamos."""
    
    def get_by_id(self, prestamo_id: int) -> Optional[Dict]:
        with get_db_connection() as conn:
            row = conn.execute(
                "SELECT * FROM prestamos WHERE id = ?", 
                (prestamo_id,)
            ).fetchone()
            return dict(row) if row else None
    
    def get_activos_por_cliente(self, nombre_cliente: str) -> List[Dict]:
        with get_db_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM prestamos 
                WHERE nombre_cliente = ? 
                  AND estado IN ('activo', 'vencido')
                ORDER BY fecha_prestamo DESC
            """, (nombre_cliente,)).fetchall()
            return [dict(r) for r in rows]
    
    def crear(self, datos: Dict) -> int:
        with get_db_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO prestamos (nombre_cliente, monto, tasa_interes, ...)
                VALUES (?, ?, ?, ...)
            """, (...))
            conn.commit()
            return cursor.lastrowid
```

#### Security (`infrastructure/security/`)

| Módulo | Responsabilidad |
|--------|-----------------|
| `auth.py` | AuthManager: login, logout, verificación de contraseñas |
| `middleware.py` | SecurityMiddleware: rate limiting, headers, CSRF |
| `recovery_keys.py` | Generación y validación de claves de recuperación |
| `permissions.py` | Control de acceso basado en roles |
| `validator.py` | Sanitización y validación de entrada |
| `monitor.py` | Detección de actividad sospechosa |

---

## 🛠️ Capa de Servicios de Aplicación

Los servicios de aplicación orquestan operaciones que involucran múltiples capas:

| Servicio | Archivo | Responsabilidad |
|----------|---------|-----------------|
| **AuditService** | `audit_service.py` | Logging unificado de eventos de negocio y seguridad |
| **ReportService** | `report_service.py` | Generación de PDFs (ReportLab, WeasyPrint) |
| **CacheService** | `cache_service.py` | Cache LRU para estadísticas del dashboard |
| **OptimizationService** | `optimization_service.py` | Optimizaciones de rendimiento |

---

## 💾 Base de Datos

### Tecnología

- **Motor**: SQLite 3 con **WAL Mode** (Write-Ahead Logging)
- **Ubicación**: `database.sqlite` en la raíz del proyecto
- **Migraciones**: Automáticas en `schema.py`

### Tablas Principales

| Tabla | Descripción |
|-------|-------------|
| `usuarios` | Usuarios del sistema |
| `security_questions` | Preguntas de seguridad |
| `recovery_keys` | Claves de recuperación |
| `active_sessions` | Sesiones activas |
| `prestamos` | Préstamos registrados |
| `abonos` | Pagos realizados |
| `refinanciamientos` | Historial de refinanciamientos |
| `consolidaciones` | Consolidaciones de deuda |
| `logs` | Logs de auditoría |
| `security_logs` | Logs de seguridad |

### Optimizaciones SQLite

```python
# app/infrastructure/database/optimizer.py
PRAGMAS = {
    'journal_mode': 'WAL',           # Write-Ahead Logging
    'synchronous': 'NORMAL',         # Balance seguridad/velocidad
    'cache_size': -64000,            # 64MB cache
    'foreign_keys': 'ON',            # Integridad referencial
    'temp_store': 'MEMORY',          # Temp tables en RAM
}
```

---

## 🎨 Frontend y PWA

### CSS Architecture (ITCSS + BEM)

```
static/css/
├── settings/       # Variables CSS
├── tools/          # Mixins (si usamos preprocesador)
├── generic/        # Reset, normalize
├── elements/       # Elementos HTML base
├── objects/        # Patrones de layout
├── components/     # Componentes UI (BEM)
└── utilities/      # Helpers (!important)
```

### PWA Features

- **Service Worker**: Cache-first para assets, network-first para API
- **Manifest**: Instalable como app nativa
- **Offline**: Páginas críticas disponibles offline

---

## 🔒 Seguridad

### Capas de Seguridad

1. **Transporte**: HTTPS obligatorio en producción
2. **Autenticación**: bcrypt (14 rounds), preguntas de seguridad
3. **Sesiones**: Tokens únicos, rotación, control de múltiples sesiones
4. **Recuperación**: Claves maestras de 32 caracteres
5. **Rate Limiting**: Por IP y por endpoint
6. **CSRF**: Tokens en todos los formularios POST
7. **Headers**: CSP, X-Frame-Options, HSTS
8. **Auditoría**: Logging cifrado de eventos críticos

---

## 🎯 Patrones de Diseño

| Patrón | Uso en el Sistema |
|--------|-------------------|
| **Application Factory** | `app/__init__.py` - `create_app()` |
| **Blueprint** | Modularización de rutas |
| **Repository** | Abstracción de acceso a datos |
| **Service Layer** | Lógica de negocio encapsulada |
| **Dependency Injection** | `get_*_service()`, `get_*_repository()` |
| **Context Manager** | Conexiones a BD |
| **Decorator** | `@login_required`, `@validate_csrf_token` |

---

## 📈 Próximos Pasos Arquitectónicos

1. **Migración a PostgreSQL**: Para mayor concurrencia
2. **API REST Completa**: Separación frontend/backend
3. **Event-Driven**: Bus de eventos para notificaciones
4. **Containerización**: Docker + Kubernetes
5. **Observabilidad**: APM, distributed tracing

---

*Esta documentación refleja el estado del proyecto a v2.5.0 (30 Dic 2025).*