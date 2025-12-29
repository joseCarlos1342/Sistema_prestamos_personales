# Sistema de Gestión de Préstamos

> **Versión:** 2.0.0  
> **Última actualización:** 26 de Diciembre, 2025  
> **Estado:** ✅ Producción

---

## 📋 Descripción

Sistema web profesional para la gestión integral de préstamos personales, desarrollado con Flask y siguiendo patrones de arquitectura modernos. Incluye funcionalidades avanzadas como:

- Gestión completa de préstamos y abonos
- Sistema de puntajes crediticios
- Flujo de caja proyectado
- Consolidación y refinanciamiento
- Panel de administración con auditoría
- Autenticación segura con control de sesiones

---

## 🏗️ Arquitectura

El proyecto utiliza el **patrón Application Factory** con **Flask Blueprints** para modularidad:

```
📁 Sistema_prestamos_personales/
│
├── app.py                 # Punto de entrada (Application Factory)
├── db.py                  # Capa de datos
│
├── 📁 app/                # Paquete principal
│   ├── __init__.py        # Factory: create_app()
│   ├── 📁 blueprints/     # 10 módulos de rutas
│   ├── 📁 core/           # Configuración
│   ├── 📁 domain/         # Validadores
│   ├── 📁 infrastructure/ # Servicios de infraestructura
│   ├── 📁 services/       # Lógica de negocio
│   └── 📁 utils/          # Utilidades
│
├── 📁 templates/          # Plantillas HTML (organizadas por dominio)
├── 📁 static/             # CSS, JS, imágenes
├── 📁 scripts/            # Scripts de administración
└── 📁 docs/               # Documentación
```

### Blueprints Registrados (79 rutas)

| Blueprint | Rutas | Prefijo | Descripción |
|-----------|-------|---------|-------------|
| admin | 16 | `/admin` | Panel de administración |
| loans | 10 | `/prestamos` | Gestión de préstamos |
| cashflow | 10 | `/flujo_caja` | Flujo de caja |
| consolidation | 7 | `/consolidacion` | Consolidación de deudas |
| auth | 6 | `/auth` | Autenticación |
| clients | 6 | `/clientes` | Gestión de clientes |
| dashboard | 6 | (raíz) | Panel principal |
| refinancing | 6 | `/refinanciamiento` | Refinanciamiento |
| api | 5 | `/api` | API REST |
| payments | 3 | (raíz) | Pagos y abonos |
| pwa | 3 | (raíz) | Soporte PWA |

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
# Editar .env con tus configuraciones

# 5. Ejecutar
python app.py
```

La aplicación estará disponible en `http://localhost:5000`

---

## 🔐 Seguridad

- Autenticación con bcrypt
- Sesiones seguras con token único
- Control de sesiones activas
- Rate limiting por IP y usuario
- CSRF Protection
- Headers de seguridad (CSP, X-Frame-Options, etc.)
- Registro de eventos de seguridad

---

## 🏗️ Nueva Arquitectura Modular (v2.0)

El sistema ha sido migrado a una arquitectura de capas moderna para mejorar la mantenibilidad y escalabilidad:

- **Domain Layers:** Ubicada en `app/domain/`, contiene las entidades de negocio y los servicios de cálculo (`FinancialService`, `StatisticsService`).
- **Infrastructure Layers:** Ubicada en `app/infrastructure/`, maneja la persistencia de datos mediante **Repositorios** (`LoanRepository`, `PaymentRepository`) y la seguridad (`AuthManager`).
- **Automatic Schema Management:** El esquema de la base de datos se gestiona automáticamente en `app/infrastructure/database/schema.py`. No es necesario correr scripts de migración manuales.

### 🧪 Testing

Para verificar la integridad del sistema:
```bash
python tests/test_suite_completo.py
```

### ⚠️ Deprecación de db.py

El archivo raíz `db.py` está **OBSOLETO**. No debe usarse para funcionalidad nueva. Toda la lógica ha sido trasladada a los servicios y repositorios dentro de la carpeta `app/`.

---

## 📁 Estructura de Archivos Clave

| Archivo | Propósito |
|---------|-----------|
| `app.py` | Punto de entrada (26 líneas) |
| `app/__init__.py` | Application Factory |
| `app/blueprints/` | Módulos de rutas |
| `app/infrastructure/security/` | Autenticación y seguridad |
| `app/services/` | Lógica de negocio |

---

## 🧪 Testing

```bash
# Ejecutar suite de pruebas
python test_suite_completo.py

# Verificar instalación
python verify_installation.py
```

---

## 📚 Documentación Adicional

- `docs/guides/CONTRIBUTING.md` - Guía para contribuir
- `docs/guides/DEPLOYMENT.md` - Despliegue en producción
- `docs/guides/TROUBLESHOOTING.md` - Solución de problemas
- `docs/reference/API_REFERENCE.md` - Referencia de API
- `docs/reference/ARCHITECTURE.md` - Arquitectura detallada
- `docs/reference/SECURITY.md` - Documentación de seguridad
- `docs/CHANGELOG.md` - Historial de cambios

---

## 📄 Licencia

Este proyecto está bajo la licencia especificada en el archivo `LICENSE`.

