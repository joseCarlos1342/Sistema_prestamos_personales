# 💰 Sistema de Gestión de Préstamos

![Version](https://img.shields.io/badge/version-2.5.0-blue.svg)
![Status](https://img.shields.io/badge/status-%E2%9C%85_Producci%C3%B3n-green.svg)
![License](https://img.shields.io/badge/license-MIT-purple.svg)
![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![Flask](https://img.shields.io/badge/flask-2.3+-lightgrey.svg)

---

## 📋 Descripción

Sistema web profesional para la gestión integral de préstamos personales, desarrollado con Flask y siguiendo patrones de arquitectura modernos. Incluye funcionalidades avanzadas como:

- ✅ Gestión completa de préstamos y abonos
- ✅ Sistema de puntajes crediticios con análisis de riesgo
- ✅ Flujo de caja proyectado a 12 meses
- ✅ Consolidación y refinanciamiento de deudas
- ✅ Panel de administración con auditoría de seguridad
- ✅ Autenticación segura con control de sesiones múltiples
- ✅ PWA con soporte offline
- ✅ Sistema de claves de recuperación de cuenta

---

## 🏗️ Arquitectura

El proyecto utiliza el **patrón Application Factory** con **Flask Blueprints** organizados en una arquitectura de capas:

```
📁 Sistema_prestamos_personales/
│
├── app.py                     # Punto de entrada (Application Factory)
├── requirements.txt           # Dependencias Python
├── database.sqlite            # Base de datos SQLite (WAL Mode)
│
├── 📁 app/                    # Paquete principal (61 módulos)
│   ├── __init__.py            # Factory: create_app()
│   │
│   ├── 📁 blueprints/         # 12 módulos de rutas (controladores)
│   │   ├── admin.py           # Panel de administración
│   │   ├── auth.py            # Autenticación y recuperación
│   │   ├── loans.py           # Gestión de préstamos
│   │   ├── payments.py        # Registro de abonos
│   │   ├── clients.py         # Gestión de clientes
│   │   ├── dashboard.py       # Panel principal y estadísticas
│   │   ├── cashflow.py        # Flujo de caja proyectado
│   │   ├── consolidation.py   # Consolidación de deudas
│   │   ├── refinancing.py     # Refinanciamiento
│   │   ├── api.py             # API REST
│   │   └── pwa.py             # Soporte PWA
│   │
│   ├── 📁 domain/             # Capa de dominio (lógica de negocio)
│   │   ├── entities.py        # Entidades del dominio
│   │   ├── validators.py      # Validadores de negocio
│   │   └── 📁 services/       # Servicios de cálculo
│   │       ├── financial.py   # Cálculos financieros
│   │       ├── statistics.py  # Estadísticas y métricas
│   │       ├── risk.py        # Análisis de riesgo crediticio
│   │       └── cashflow.py    # Proyecciones de flujo
│   │
│   ├── 📁 infrastructure/     # Capa de infraestructura
│   │   ├── 📁 database/       # Acceso a datos
│   │   │   ├── connection.py  # Pool de conexiones
│   │   │   ├── schema.py      # Esquema y migraciones
│   │   │   └── 📁 repositories/  # Patrón Repository
│   │   │       ├── loan.py
│   │   │       ├── client.py
│   │   │       └── payment.py
│   │   ├── 📁 security/       # Seguridad
│   │   │   ├── auth.py        # AuthManager
│   │   │   ├── middleware.py  # Middleware de seguridad
│   │   │   ├── recovery_keys.py  # Claves de recuperación
│   │   │   └── permissions.py
│   │   ├── 📁 logging/        # Logging seguro
│   │   └── 📁 backup/         # Sistema de respaldos
│   │
│   ├── 📁 services/           # Servicios de aplicación
│   │   ├── audit_service.py   # Auditoría unificada
│   │   ├── report_service.py  # Generación de reportes PDF
│   │   └── cache_service.py   # Cache de datos
│   │
│   ├── 📁 core/               # Configuración global
│   │   └── config.py          # Variables de entorno
│   │
│   └── 📁 utils/              # Utilidades
│
├── 📁 templates/              # Plantillas Jinja2 (58 archivos)
├── 📁 static/                 # Assets frontend (83 archivos)
│   ├── 📁 css/                # Design System ITCSS + BEM
│   ├── 📁 js/                 # Módulos JavaScript
│   └── 📁 icons/              # Iconos PWA
├── 📁 tests/                  # Suite de pruebas
├── 📁 scripts/                # Scripts de administración
└── 📁 docs/                   # Documentación técnica
```

### Blueprints Registrados

| Blueprint | Prefijo | Descripción |
|-----------|---------|-------------|
| `admin` | `/admin` | Panel de administración y seguridad |
| `loans` | `/prestamos` | CRUD de préstamos |
| `cashflow` | `/flujo_caja` | Análisis de flujo de caja |
| `consolidation` | `/consolidacion` | Consolidación de deudas |
| `auth` | `/auth` | Login, logout, recuperación |
| `clients` | `/clientes` | Gestión de clientes |
| `dashboard` | (raíz) | Panel principal y alertas |
| `refinancing` | `/refinanciamiento` | Refinanciamiento de préstamos |
| `api` | `/api` | Endpoints REST |
| `payments` | (raíz) | Registro de abonos |
| `pwa` | (raíz) | Manifest y Service Worker |

---

## 🚀 Instalación

### Requisitos
- Python 3.11+
- pip

### Pasos

```bash
# 1. Clonar o descargar el proyecto
cd Sistema_prestamos_personales

# 2. Crear entorno virtual
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# .venv\Scripts\activate   # Windows

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar variables de entorno
cp .env.example .env
# Editar .env con tus configuraciones (SECRET_KEY obligatoria)

# 5. Inicializar base de datos (automático en primer inicio)
python app.py
```

La aplicación estará disponible en `http://localhost:5000`

### Credenciales por Defecto
- **Usuario:** `admin`
- **Contraseña:** `55118189`

⚠️ **CRÍTICO**: Cambiar credenciales inmediatamente tras el primer login.

---

## 🔐 Seguridad

El sistema implementa múltiples capas de seguridad:

| Capa | Implementación |
|------|----------------|
| **Autenticación** | bcrypt con salt, preguntas de seguridad |
| **Sesiones** | Token único, control de sesiones múltiples, Remember Me |
| **Recuperación** | Claves maestras de 32 caracteres |
| **Rate Limiting** | Por IP y endpoint (configurable) |
| **CSRF** | Tokens en todos los formularios |
| **Headers** | CSP, X-Frame-Options, HSTS |
| **Auditoría** | Logging cifrado de eventos críticos |

---

## 🧪 Testing

```bash
# Ejecutar suite completa de pruebas
python tests/test_suite_completo.py

# Tests unitarios
python -m pytest tests/unit/

# Tests de integración
python -m pytest tests/integration/
```

---

## � Documentación

| Documento | Descripción |
|-----------|-------------|
| [CHANGELOG.md](docs/CHANGELOG.md) | Historial de versiones |
| [ARCHITECTURE.md](docs/reference/ARCHITECTURE.md) | Arquitectura detallada |
| [API_REFERENCE.md](docs/reference/API_REFERENCE.md) | Referencia de API REST |
| [SECURITY.md](docs/reference/SECURITY.md) | Políticas de seguridad |
| [DEPLOYMENT.md](docs/guides/DEPLOYMENT.md) | Guía de despliegue |
| [CONTRIBUTING.md](docs/guides/CONTRIBUTING.md) | Cómo contribuir |
| [TROUBLESHOOTING.md](docs/guides/TROUBLESHOOTING.md) | Solución de problemas |

---

## 🛠️ Tecnologías

- **Backend:** Python 3.11+, Flask 2.3+
- **Base de Datos:** SQLite (WAL Mode) con soporte para PostgreSQL
- **Frontend:** HTML5, CSS3 (ITCSS + BEM), JavaScript ES6+
- **PWA:** Service Worker, Manifest
- **Seguridad:** bcrypt, CSRF, Rate Limiting
- **Reportes:** ReportLab, WeasyPrint

---

## 📄 Licencia

Este proyecto está bajo la licencia MIT - ver el archivo [LICENSE](LICENSE) para más detalles.

---

**Versión:** 2.5.0  
**Última actualización:** 30 de Diciembre, 2025
