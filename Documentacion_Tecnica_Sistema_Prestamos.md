# Documentación Técnica Completa del Sistema de Gestión de Préstamos
*Versión 2.0 - Actualizada con Implementaciones de Seguridad y Nuevas Funcionalidades*

## Tabla de Contenido

1. [Resumen Ejecutivo](#1-resumen-ejecutivo)
2. [Arquitectura del Sistema](#2-arquitectura-del-sistema)
3. [Sistema de Seguridad y Autenticación](#3-sistema-de-seguridad-y-autenticación)
4. [Base de Datos](#4-base-de-datos)
5. [Módulos y Funcionalidades](#5-módulos-y-funcionalidades)
6. [API y Rutas](#6-api-y-rutas)
7. [Interfaz de Usuario y Frontend](#7-interfaz-de-usuario-y-frontend)
8. [Funciones Críticas](#8-funciones-críticas)
9. [Configuración y Despliegue](#9-configuración-y-despliegue)
10. [Casos de Uso Comunes](#10-casos-de-uso-comunes)
11. [Glosario de Términos](#11-glosario-de-términos)
12. [Apéndices](#12-apéndices)
13. [Nuevas Implementaciones y Funcionalidades](#13-nuevas-implementaciones-y-funcionalidades)
14. [Validación de Seguridad](#14-validación-de-seguridad)

---

## 1. RESUMEN EJECUTIVO

### 1.1 Propósito del Sistema

El **Sistema de Gestión de Préstamos** es una aplicación web empresarial desarrollada en Python/Flask para administrar operaciones completas de microcréditos y préstamos personales. El sistema proporciona una solución integral que abarca desde la gestión básica de préstamos hasta análisis financieros avanzados, con implementaciones robustas de seguridad, autenticación multi-factor y herramientas administrativas de nivel empresarial.

**Características Principales:**
- **Gestión Completa de Préstamos**: Desde creación hasta liquidación total
- **Sistema de Seguridad Robusto**: Autenticación bcrypt, preguntas de seguridad, gestión de sesiones
- **Análisis Financiero Avanzado**: Cálculos de intereses, análisis de riesgo, proyecciones de flujo de caja
- **Dashboard Administrativo**: Monitoreo de seguridad, logs de auditoría, gestión de respaldos
- **Interfaz Responsive**: 36 plantillas HTML con accesibilidad WCAG 2.1
- **API Completa**: 57+ endpoints con documentación completa y validación de entrada

### 1.2 Arquitectura General

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Frontend      │    │    Backend      │    │   Base de Datos│
│  36 Templates   │◄──►│   Flask App     │◄──►│    SQLite       │
│   Responsive    │    │ + Seguridad     │    │  18 Tablas      │
│   WCAG 2.1      │    │ + Middleware    │    │  Optimizada     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         │              ┌─────────────────┐               │
         │              │ Middleware de   │               │
         │              │   Seguridad     │               │
         │              │ • Rate Limiting │               │
         │              │ • Headers CSP   │               │
         │              │ • Logging       │               │
         │              └─────────────────┘               │
         │                       │                       │
         └───────────────────────┼───────────────────────┘
                                 │
                    ┌─────────────────┐
                    │   Capa de Datos │
                    │    (db.py)      │
                    │   142 funciones │
                    │ + Migraciones   │
                    │ + Transacciones │
                    └─────────────────┘
```

### 1.3 Tecnologías Utilizadas

#### Core Technologies
- **Backend**: Python 3.x, Flask 2.x
- **Base de Datos**: SQLite 3 (con WAL mode para concurrencia)
- **Frontend**: HTML5, CSS3, JavaScript ES6+
- **Reportes**: ReportLab (PDF)

#### Security Stack
- **Autenticación**: bcrypt para hash de contraseñas
- **Sesiones**: Flask sessions con tokens seguros
- **Middleware**: SecurityMiddleware personalizado
- **Headers**: CSP, HSTS, X-Frame-Options
- **Rate Limiting**: Sistema personalizado con almacenamiento temporal

#### Frontend Technologies
- **CSS Framework**: Sistema de design tokens personalizado
- **JavaScript**: Validación client-side, Chart.js para visualizaciones
- **Templates**: Jinja2 con 36 plantillas especializadas
- **Accesibilidad**: Implementación WCAG 2.1 AA

#### Development & Operations
- **Dependencias**: dateutil, typing, contextlib, secrets
- **Logging**: Sistema dual (seguridad + aplicación)
- **Respaldos**: Sistema automatizado de respaldos SQLite
- **Monitoreo**: Health checks y métricas de sistema

### 1.4 Funcionalidades Principales

#### Core Business Functions
1. **Gestión de Préstamos**: CRUD completo con tipos personalizados y validación avanzada
2. **Sistema de Abonos**: Distribución automática de pagos con algoritmos optimizados
3. **Cálculos Financieros**: Intereses corrientes y de mora con múltiples frecuencias de pago
4. **Análisis de Riesgo**: Scoring crediticio automático y clasificación de riesgo
5. **Flujo de Caja**: Proyecciones avanzadas y análisis de liquidez
6. **Consolidación**: Unificación inteligente de múltiples préstamos
7. **Condonaciones**: Gestión granular de perdones de intereses

#### Advanced Features
8. **Dashboard Unificado**: Métricas en tiempo real con Chart.js
9. **Sistema de Alertas**: Notificaciones automáticas y configurables
10. **Gestión de Clientes**: Perfiles avanzados con scoring crediticio
11. **Simulador de Préstamos**: Calculadora con exportación a PDF
12. **Calendario Avanzado**: Vista temporal de vencimientos y pagos

#### Security & Administration
13. **Sistema de Autenticación**: Login seguro con preguntas de seguridad
14. **Panel Administrativo**: Monitoreo completo del sistema
15. **Logs de Seguridad**: Auditoría completa con tracking de IP
16. **Gestión de Sesiones**: Control de sesiones activas y timeouts
17. **Respaldos Automáticos**: Sistema de backup con retención configurable
18. **Validación de Seguridad**: Herramienta de diagnóstico de seguridad

#### API & Integration
19. **API REST Completa**: 57+ endpoints documentados
20. **Endpoints JSON**: APIs para dashboards y gráficos
21. **Health Checks**: Monitoreo de estado del sistema
22. **Rate Limiting**: Protección contra abuso de API

---

## 2. ARQUITECTURA DEL SISTEMA

### 2.1 Diagrama de Componentes

```
Sistema de Gestión de Préstamos
├── app.py (Aplicación Principal - 3,400+ líneas)
│   ├── 40+ rutas Flask
│   ├── Validadores de formularios
│   ├── Generación de PDFs
│   └── Lógica de presentación
│
├── db.py (Capa de Datos - 5,900+ líneas)
│   ├── 142 funciones de base de datos
│   ├── Gestión de conexiones y transacciones
│   ├── Cálculos financieros complejos
│   └── Sistema de migraciones
│
├── utils.py (Utilidades - 73 líneas)
│   ├── Cálculos de fechas
│   ├── Formateo de datos
│   └── Generación de colores
│
├── config.py (Configuración - 107 líneas)
│   ├── Variables de entorno
│   ├── Configuración multi-ambiente
│   └── Parámetros de negocio
│
└── templates/ (Interfaz de Usuario)
    ├── 24 templates HTML
    ├── Componentes reutilizables
    └── JavaScript de validación
```

### 2.2 Flujo de Datos

```
Usuario → Frontend → Flask Routes → Validadores → DB Functions → SQLite
   ↑                                                              ↓
   └── Templates ← Procesamiento ← Response ← Business Logic ←────┘
```

### 2.3 Patrones de Diseño Utilizados

1. **MVC (Model-View-Controller)**: Separación clara de responsabilidades
2. **Repository Pattern**: Centralización de operaciones de datos en db.py
3. **Factory Pattern**: Configuración multi-ambiente
4. **Context Manager**: Gestión automática de conexiones de BD
5. **Strategy Pattern**: Diferentes frecuencias de pago

### 2.4 Estructura de Archivos

```
C:\Users\JOSE\Documents\Negocio-Prestamos\
├── app.py                 # Aplicación Flask principal
├── db.py                  # Capa de acceso a datos
├── utils.py               # Funciones utilitarias
├── config.py              # Configuración del sistema
├── database.sqlite        # Base de datos SQLite
├── static/
│   ├── style.css          # Estilos principales
│   ├── js/
│   │   └── validacion.js  # Validaciones del frontend
│   └── favicon.ico        # Icono de la aplicación
├── templates/             # Plantillas HTML (24 archivos)
├── iconos/               # Iconos de la aplicación
├── backups/              # Respaldos automáticos
└── venv/                 # Entorno virtual Python
```

---

## 3. SISTEMA DE SEGURIDAD Y AUTENTICACIÓN

### 3.1 Arquitectura de Seguridad

El sistema implementa una arquitectura de seguridad multicapa con autenticación robusta, middleware de protección, y auditoría completa. Esta es una implementación completamente nueva que eleva el sistema a nivel empresarial.

```
                        CAPAS DE SEGURIDAD

┌────────────────────────────────────────────────────────────┐
│1. CAPA DE TRANSPORTE                                              │
│   • Headers de Seguridad (CSP, HSTS, X-Frame-Options)           │
│   • Protección anti-clickjacking                                  │
│   • Prevención de MIME sniffing                                   │
├────────────────────────────────────────────────────────────┤
│2. CAPA DE RATE LIMITING                                           │
│   • 20 intentos por hora en endpoints sensibles                  │
│   • 25 intentos por 15 minutos en login                          │
│   • Tracking por IP individual                                    │
├────────────────────────────────────────────────────────────┤
│3. CAPA DE AUTENTICACIÓN                                         │
│   • Bcrypt con salt automático                                  │
│   • Preguntas de seguridad multi-factor                          │
│   • Bloqueo de cuenta tras 5 intentos fallidos                   │
│   • Sesiones seguras con tokens de 32 bytes                      │
├────────────────────────────────────────────────────────────┤
│4. CAPA DE AUTORIZACIÓN                                          │
│   • Decorador @login_required en todas las rutas protegidas     │
│   • Validación de sesión activa                                 │
│   • Timeout de sesión (12 horas)                               │
├────────────────────────────────────────────────────────────┤
│5. CAPA DE AUDITORÍA                                              │
│   • Logging completo de eventos de seguridad                     │
│   • Tracking de IP y User-Agent                                  │
│   • Timestamps precisos de todas las acciones                    │
│   • Rotación automática de logs (1000 entradas máx)               │
└────────────────────────────────────────────────────────────┘
```

### 3.2 Sistema de Autenticación (auth.py)

#### 3.2.1 AuthManager - Gestor Principal

El `AuthManager` es el componente central que maneja toda la autenticación y autorización:

```python
class AuthManager:
    """
    Gestor completo de autenticación y autorización.
    • Manejo de usuarios con bcrypt
    • Preguntas de seguridad multi-factor
    • Gestión de sesiones seguras
    • Bloqueos de cuenta automáticos
    • Auditoría completa de eventos
    """
```

**Características Principales:**
- **Hash de Contraseñas**: bcrypt con salt automático y configuración segura
- **Gestión de Usuarios**: CRUD completo con validación de integridad
- **Sesiones Seguras**: Tokens de 32 bytes URL-safe con expiración
- **Multi-Factor Authentication**: 3 preguntas de seguridad obligatorias
- **Account Lockout**: Bloqueo automático tras 5 intentos fallidos

#### 3.2.2 Tablas de Seguridad

**usuarios:**
```sql
CREATE TABLE usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,           -- bcrypt hash
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP,
    is_active BOOLEAN DEFAULT 1,
    failed_attempts INTEGER DEFAULT 0,     -- contador de intentos
    locked_until TIMESTAMP NULL            -- bloqueo temporal
);
```

**security_questions:**
```sql
CREATE TABLE security_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    question TEXT NOT NULL,
    answer_hash TEXT NOT NULL,              -- respuestas hasheadas
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES usuarios (id)
);
```

**security_sessions:**
```sql
CREATE TABLE security_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT NOT NULL,
    token TEXT UNIQUE NOT NULL,             -- token seguro único
    expires_at TIMESTAMP NOT NULL,
    used BOOLEAN DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**security_logs:**
```sql
CREATE TABLE security_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NULL,                   -- nullable para eventos anónimos
    action TEXT NOT NULL,
    ip_address TEXT,                        -- tracking de IP
    user_agent TEXT,                        -- fingerprinting de navegador
    success BOOLEAN NOT NULL,
    details TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 3.3 Middleware de Seguridad (security_middleware.py)

#### 3.3.1 SecurityMiddleware

Capa de protección que se ejecuta en cada request:

```python
class SecurityMiddleware:
    """
    Middleware para aplicar medidas de seguridad transversales:
    • Headers de seguridad automáticos
    • Rate limiting por IP
    • Logging de eventos de seguridad
    • Protección contra ataques comunes
    """
```

#### 3.3.2 Headers de Seguridad Aplicados

```python
# Content Security Policy
response.headers['Content-Security-Policy'] = (
    "default-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'"
)

# Anti-clickjacking
response.headers['X-Frame-Options'] = 'DENY'

# Prevenir MIME sniffing
response.headers['X-Content-Type-Options'] = 'nosniff'

# Protección XSS
response.headers['X-XSS-Protection'] = '1; mode=block'

# Referrer Policy
response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'

# HSTS en producción
response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
```

#### 3.3.3 Rate Limiting Inteligente

**Configuración por Tipo de Endpoint:**
- **Login/Password Reset**: 25 intentos por 15 minutos
- **Endpoints Sensibles**: 20 intentos por hora
- **Endpoints Generales**: Sin limitación

**Almacenamiento:**
- Archivos JSON por IP: `temp/rate_limit_{ip}.json`
- Limpieza automática de requests antiguos
- Escalamiento lineal sin bloqueo de BD

### 3.4 Validación de Seguridad (security_validator.py)

#### 3.4.1 SecurityValidator - Herramienta de Diagnóstico

Sistema automatizado de validación de configuración de seguridad:

```python
class SecurityValidator:
    """
    Validador automático de configuraciones de seguridad:
    • Verificación de SECRET_KEY
    • Validación de modo de entorno
    • Verificación de permisos de archivos
    • Diagnóstico de dependencias
    • Generación de reportes de seguridad
    """
```

#### 3.4.2 Validaciones Implementadas

**1. Validación de SECRET_KEY:**
- Longitud mínima: 32 caracteres
- Detección de valores por defecto
- Verificación de entropía
- Generador de claves seguras

**2. Configuración de Entorno:**
- Verificación FLASK_ENV vs DEBUG
- Alertas de configuración de producción
- Validación de variables críticas

**3. Seguridad de Archivos:**
- Permisos de base de datos (600 recomendado)
- Permisos de archivos de configuración
- Detección de archivos expuestos

**4. Dependencias de Seguridad:**
- Verificación de bcrypt
- Validación de requirements.txt
- Detección de librerías de seguridad

### 3.5 Sistema de Sesiones Activas

#### 3.5.1 Gestión de Sesiones

**Tabla active_sessions:**
```sql
CREATE TABLE active_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    session_token TEXT NOT NULL UNIQUE,    -- token único por sesión
    ip_address TEXT,                        -- IP del cliente
    user_agent TEXT,                        -- navegador/dispositivo
    created_at TEXT NOT NULL,
    last_seen TEXT NOT NULL,               -- última actividad
    is_active INTEGER DEFAULT 1
);
```

**Funcionalidades:**
- **Tracking en Tiempo Real**: Actualización automática de `last_seen`
- **Multi-Device Support**: Múltiples sesiones por usuario
- **Admin Control**: Logout remoto desde panel administrativo
- **Session Cleanup**: Limpieza automática de sesiones antiguas
- **Security Monitoring**: Detección de sesiones sospechosas

#### 3.5.2 Funciones de Gestión

```python
# Funciones principales implementadas:
registrar_sesion_activa(user_id, session_token, ip, user_agent)
actualizar_ultima_actividad(session_token)
obtener_sesiones_activas(user_id=None)
desactivar_sesion(session_token)
desactivar_todas_las_sesiones(user_id, except_token=None)
limpiar_sesiones_antiguas(horas=24)
```

### 3.6 Auditoría y Logging de Seguridad

#### 3.6.1 Sistema de Logs Duales

**security_logs.json:**
- Eventos de autenticación
- Intentos de acceso
- Cambios de configuración
- Alertas de seguridad

**login_counter.json:**
- Contadores diarios de intentos por IP
- Retención de 7 días
- Detección de patrones de ataque

#### 3.6.2 Eventos Registrados

**Autenticación:**
- Login exitoso/fallido
- Logout manual/automático
- Cambio de contraseña
- Configuración de preguntas de seguridad
- Bloqueos de cuenta

**Acceso:**
- Rate limiting triggered
- Intentos de acceso a endpoints protegidos
- Sesiones inactivas/expiradas
- Logout de sesiones remotas

**Administración:**
- Acceso al panel admin
- Creación de respaldos
- Consulta de logs
- Cambios de configuración

### 3.7 Panel Administrativo de Seguridad

#### 3.7.1 Dashboard de Seguridad

El sistema incluye un panel administrativo completo con:

**Métricas en Tiempo Real:**
- Intentos de login del día
- Sesiones activas
- Alertas de seguridad
- Estado de respaldos
- Configuración de seguridad

**Herramientas de Administración:**
- Visualización de logs de seguridad
- Gestión de sesiones activas
- Logout remoto de usuarios
- Creación manual de respaldos
- Diagnóstico del sistema

#### 3.7.2 Templates de Seguridad (NUEVOS)

- **admin_panel.html**: Dashboard principal administrativo
- **security_logs.html**: Visualización de logs de seguridad
- **active_sessions.html**: Gestión de sesiones activas
- **login.html**: Login seguro con validación
- **forgot_password.html**: Recuperación de contraseña
- **setup_security.html**: Configuración de preguntas de seguridad
- **change_password.html**: Cambio de contraseña
- **backup_history.html**: Historial de respaldos
- **system_info.html**: Información del sistema

### 3.8 Integración con la Aplicación Principal

#### 3.8.1 Inicialización Segura

```python
# En app.py
from auth import init_auth, login_required, get_auth_manager
from security_middleware import SecurityMiddleware

# Inicializar autenticación
init_auth(app)

# Configurar middleware
security_middleware = SecurityMiddleware(app, app.config.get('DATABASE_PATH'))

# Configuración de sesiones seguras
app.config['SESSION_COOKIE_SECURE'] = False  # HTTP para desarrollo
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=12)
```

#### 3.8.2 Protección de Rutas

Todas las rutas están protegidas con el decorador `@login_required`:

```python
@app.route('/dashboard')
@login_required
def dashboard():
    # Lógica protegida
    pass
```

#### 3.8.3 Health Checks de Seguridad

Endpoints especializados para monitoreo:

```python
@app.route('/health')
def health():
    # Verifica estado general del sistema
    # Incluye diagnóstico de seguridad

@app.route('/security-status')
@login_required
def security_status():
    # Estado detallado de seguridad
    # Solo para usuarios autenticados
```

---

## 4. BASE DE DATOS

### 4.1 Arquitectura de Base de Datos

La base de datos ha evolucionado significativamente desde la implementación original, ahora incluye **18 tablas especializadas** que cubren desde la funcionalidad core hasta sistemas avanzados de seguridad, gestión de clientes, y proyecciones financieras.

#### 4.1.1 Evolución del Esquema

**Estado Actual:**
- **18 tablas** (vs 3 originales)
- **12 migraciones automáticas** ejecutadas
- **Configuración optimizada**: WAL mode, cache de 10,000 páginas
- **Índices especializados**: 15+ índices para consultas optimizadas
- **Integridad referencial**: 10+ relaciones de clave foránea

### 4.2 Tablas Core de Negocio

#### Tabla: `prestamos` (Núcleo del Sistema)
```sql
CREATE TABLE prestamos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre_cliente TEXT NOT NULL,
    monto REAL NOT NULL,
    interes REAL,
    fecha TEXT NOT NULL,
    observaciones TEXT,
    
    -- Funcionalidades Avanzadas (Añadidas vía Migración)
    cuotas INTEGER DEFAULT 1,
    frecuencia_pago TEXT DEFAULT 'mensual',  -- mensual|quincenal|20dias
    fecha_vencimiento TEXT DEFAULT NULL,     -- fechas de vencimiento personalizadas
    
    -- Sistema de Condonaciones (NUEVO)
    interes_mora_condonado REAL DEFAULT 0,      -- perdones de mora
    interes_corriente_condonado REAL DEFAULT 0  -- perdones de interés corriente
);
```
**Registros Actuales:** 26 préstamos activos
**Relaciones:** Referenciada por abonos, riesgo, consolidaciones, flujo de caja
```

#### Tabla: `abonos` (Sistema de Pagos Avanzado)
```sql
CREATE TABLE abonos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prestamo_id INTEGER NOT NULL,
    monto REAL NOT NULL,
    fecha TEXT NOT NULL,
    observaciones TEXT,
    
    -- Clasificación de Pagos (Migración 1)
    tipo TEXT DEFAULT 'capital',          -- capital|interes|total
    
    -- Distribución Granular (Migración 3)
    monto_capital REAL DEFAULT NULL,      -- cantidad aplicada a capital
    monto_interes REAL DEFAULT NULL,      -- cantidad aplicada a interés corriente
    monto_interes_mora REAL DEFAULT NULL, -- cantidad aplicada a mora (Migración 10)
    
    -- Auditoría de Distribución
    distribucion_detalle TEXT,            -- JSON con detalles completos
    
    FOREIGN KEY (prestamo_id) REFERENCES prestamos(id)
);
```
**Registros Actuales:** 32 pagos registrados
**Algoritmo de Distribución:** Mora → Interés Corriente → Capital
```

### 4.3 Sistema Avanzado de Gestión de Clientes

#### Tabla: `clientes` (Perfiles Inteligentes)
```sql
CREATE TABLE clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL UNIQUE,
    fecha_registro TEXT NOT NULL,
    
    -- Sistema de Scoring Crediticio
    puntaje_crediticio INTEGER DEFAULT 500,     -- 0-1000 puntos
    categoria_riesgo TEXT DEFAULT 'MEDIO',       -- EXCELENTE|BUENO|MEDIO|ALTO|CRÍTICO
    
    -- Métricas Históricas Automáticas
    total_prestamos_historicos INTEGER DEFAULT 0,
    total_abonado_historico REAL DEFAULT 0,
    promedio_dias_pago REAL DEFAULT 0,
    prestamos_finalizados INTEGER DEFAULT 0,
    prestamos_activos INTEGER DEFAULT 0,
    ultimo_prestamo TEXT,                        -- fecha del último préstamo
    
    -- Métricas de Rendimiento
    observaciones_cliente TEXT,
    fecha_ultima_actualizacion TEXT
);
```
**Registros Actuales:** 22 clientes con scoring
**Índices Optimizados:**
- `idx_clientes_nombre` ON `nombre`
- `idx_clientes_puntaje` ON `puntaje_crediticio`
```

#### Tabla: `historial_puntajes` (Trazabilidad de Scoring)
```sql
CREATE TABLE historial_puntajes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id INTEGER NOT NULL,
    puntaje_anterior INTEGER,
    puntaje_nuevo INTEGER,
    motivo TEXT,                         -- razón del cambio
    fecha_cambio TEXT NOT NULL,
    FOREIGN KEY (cliente_id) REFERENCES clientes(id)
);
```
**Registros Actuales:** 48 cambios de puntaje registrados
**Índice:** `idx_historial_cliente` ON `cliente_id`

### 4.4 Sistema de Análisis de Riesgo

#### Tabla: `prestamos_riesgo` (Clasificación Inteligente)
```sql
CREATE TABLE prestamos_riesgo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prestamo_id INTEGER NOT NULL,
    nivel_riesgo TEXT NOT NULL,          -- BAJO|MEDIO|ALTO|CRÍTICO
    dias_atraso INTEGER,
    probabilidad_impago REAL,            -- 0.0 - 1.0
    fecha_clasificacion TEXT NOT NULL,
    razon_clasificacion TEXT,            -- justificación del nivel
    FOREIGN KEY (prestamo_id) REFERENCES prestamos(id)
);
```
**Registros Actuales:** 23 evaluaciones de riesgo
**Algoritmo:** Combina días de atraso (40%) + % mora (35%) + historial cliente (25%)

#### Tabla: `config_riesgo` (Configuración de Parámetros)
```sql
CREATE TABLE config_riesgo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,                -- nombre del parámetro
    valor REAL NOT NULL,                 -- valor numérico
    descripcion TEXT,
    fecha_actualizacion TEXT NOT NULL
);
```
**Funcionalidad:** Parámetros configurables para cálculos de riesgo
```

### 4.5 Sistema de Consolidación de Préstamos

#### Tabla: `consolidaciones` (Unificación Inteligente)
```sql
CREATE TABLE consolidaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prestamo_consolidado_id INTEGER NOT NULL,
    fecha_consolidacion TEXT NOT NULL,
    usuario TEXT DEFAULT 'sistema',
    observaciones TEXT,
    
    -- Datos de Situación Original
    total_prestamos_originales INTEGER NOT NULL,
    total_capital_original REAL NOT NULL,
    total_saldo_original REAL NOT NULL,
    promedio_interes_original REAL NOT NULL,
    
    -- Nuevos Términos
    nuevo_capital REAL NOT NULL,
    nueva_tasa_interes REAL NOT NULL,
    nuevas_cuotas INTEGER,
    nueva_frecuencia TEXT DEFAULT 'mensual',
    
    -- Métricas de Beneficio
    ahorro_interes_estimado REAL DEFAULT 0,
    reduccion_cuota_mensual REAL DEFAULT 0,
    
    FOREIGN KEY (prestamo_consolidado_id) REFERENCES prestamos(id)
);
```
**Registros Actuales:** 0 consolidaciones (funcionalidad lista para usar)
**Índice:** `idx_consolidaciones_fecha` ON `fecha_consolidacion`
```

#### Tabla: `consolidacion_prestamos` (Relaciones de Consolidación)
```sql
CREATE TABLE consolidacion_prestamos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    consolidacion_id INTEGER NOT NULL,
    prestamo_original_id INTEGER NOT NULL,
    saldo_al_consolidar REAL NOT NULL,
    interes_original REAL NOT NULL,
    fecha_original TEXT NOT NULL,
    FOREIGN KEY (consolidacion_id) REFERENCES consolidaciones(id),
    FOREIGN KEY (prestamo_original_id) REFERENCES prestamos(id)
);
```
**Índices Especializados:**
- `idx_consolidacion_prestamos_consolidacion` ON `consolidacion_id`
- `idx_consolidacion_prestamos_original` ON `prestamo_original_id`

### 4.6 Sistema de Proyección de Flujo de Caja

#### Tabla: `movimientos_proyectados` (Proyecciones Inteligentes)
```sql
CREATE TABLE movimientos_proyectados (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha_movimiento TEXT NOT NULL,
    tipo_movimiento TEXT NOT NULL,       -- 'INGRESO' | 'EGRESO'
    concepto TEXT NOT NULL,
    monto REAL NOT NULL,
    
    -- Referencias Opcionales
    prestamo_id INTEGER DEFAULT NULL,
    cliente_nombre TEXT DEFAULT NULL,
    
    -- Sistema de Recurrencia
    es_recurrente INTEGER DEFAULT 0,
    frecuencia_recurrencia TEXT DEFAULT NULL,  -- semanal|mensual|trimestral
    fecha_fin_recurrencia TEXT DEFAULT NULL,
    
    -- Estado y Metadatos
    estado TEXT DEFAULT 'PENDIENTE',     -- PENDIENTE|REALIZADO|CANCELADO
    observaciones TEXT,
    fecha_creacion TEXT NOT NULL
);
```
**Registros Actuales:** 0 movimientos (sistema configurado)
**Índices de Rendimiento:**
- `idx_movimientos_fecha` ON `fecha_movimiento`
- `idx_movimientos_tipo` ON `tipo_movimiento`
- `idx_movimientos_estado` ON `estado`
```

#### Tabla: `configuracion_flujo` (Configuración de Parámetros)
```sql
CREATE TABLE configuracion_flujo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parametro TEXT NOT NULL UNIQUE,      -- nombre del parámetro
    valor TEXT NOT NULL,                 -- valor (puede ser numérico o texto)
    descripcion TEXT,
    fecha_actualizacion TEXT NOT NULL
);
```
**Parámetros Predefinidos:**
- `saldo_inicial`: Balance inicial del sistema
- `dias_proyeccion`: Días por defecto para proyecciones (90)
- `umbral_deficit`: Umbral de alerta de déficit (100,000)
- `umbral_liquidez`: Umbral mínimo de liquidez (500,000)

#### Tabla: `alertas_flujo` (Sistema de Alertas)
```sql
CREATE TABLE alertas_flujo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha_alerta TEXT NOT NULL,
    tipo_alerta TEXT NOT NULL,           -- DÉFICIT|LIQUIDEZ|VENCIMIENTO
    titulo TEXT NOT NULL,
    mensaje TEXT NOT NULL,
    monto_involucrado REAL DEFAULT NULL,
    fecha_generacion TEXT NOT NULL,
    estado TEXT DEFAULT 'ACTIVA',        -- ACTIVA|LEÍDA|RESUELTA
    prioridad INTEGER DEFAULT 1          -- 1=BAJA, 2=MEDIA, 3=ALTA, 4=CRÍTICA
);
```
**Registros Actuales:** 109 alertas generadas
**Índices de Consulta:**
- `idx_alertas_fecha` ON `fecha_alerta`
- `idx_alertas_estado` ON `estado`

### 4.7 Sistema de Auditoría y Logs

#### Tabla: `logs` (Auditoría del Sistema)
```sql
CREATE TABLE logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    accion TEXT NOT NULL,
    detalle TEXT,
    datos_json TEXT                      -- Datos estructurados (Migración 4)
);
```
**Registros Actuales:** 155 acciones registradas
**Funcionalidad:** Logging estructurado con soporte JSON para datos complejos
```

### 4.8 Arquitectura de Relaciones

```
                         RELACIONES ENTRE TABLAS

                              prestamos (26)
                        ┌───────┼───────┐
                        │       │       │
                   abonos (32)  │  prestamos_riesgo (23)
                        │       │       │
                        │       │  movimientos_proyectados (0)
                        │       │       │
                        │  consolidacion_prestamos (0)
                        │       │
                        │  consolidaciones (0)
                        │
                   clientes (22)
                        │
               historial_puntajes (48)

              SISTEMA DE SEGURIDAD (NUEVO)
                        usuarios (1)
                     ┌───┼───┐
            security_questions (3) security_sessions (0)
                     │           │
            security_logs (3)  active_sessions (5)

              CONFIGURACIÓN Y ALERTAS
                   configuracion_flujo (4)
                         │
                   alertas_flujo (109)
                         │
               config_riesgo + logs (155)
```

### 4.9 Índices y Optimizaciones de Rendimiento

#### Índices Especializados (15+ Índices):

**Gestión de Clientes:**
- `idx_clientes_nombre` ON clientes(nombre) - Búsquedas rápidas
- `idx_clientes_puntaje` ON clientes(puntaje_crediticio) - Consultas por scoring
- `idx_historial_cliente` ON historial_puntajes(cliente_id) - Historial de cambios

**Sistema de Consolidación:**
- `idx_consolidaciones_fecha` ON consolidaciones(fecha_consolidacion)
- `idx_consolidacion_prestamos_consolidacion` ON consolidacion_prestamos(consolidacion_id)
- `idx_consolidacion_prestamos_original` ON consolidacion_prestamos(prestamo_original_id)

**Flujo de Caja:**
- `idx_movimientos_fecha` ON movimientos_proyectados(fecha_movimiento)
- `idx_movimientos_tipo` ON movimientos_proyectados(tipo_movimiento)
- `idx_movimientos_estado` ON movimientos_proyectados(estado)
- `idx_alertas_fecha` ON alertas_flujo(fecha_alerta)
- `idx_alertas_estado` ON alertas_flujo(estado)

#### Restricciones de Integridad:

**Restricciones UNIQUE:**
- `clientes.nombre` - Previene clientes duplicados
- `usuarios.username` - Usuarios únicos
- `security_sessions.token` - Tokens de sesión únicos
- `active_sessions.session_token` - Sesiones únicas
- `configuracion_flujo.parametro` - Parámetros únicos

**Restricciones de Negocio (Validadas en Aplicación):**
- `prestamos.monto > 0`
- `prestamos.interes >= 0`
- `abonos.monto > 0`
- `clientes.puntaje_crediticio BETWEEN 0 AND 1000`
- `alertas_flujo.prioridad BETWEEN 1 AND 4`

#### Configuración de Rendimiento:

**Optimizaciones SQLite:**
- **WAL Mode**: `PRAGMA journal_mode = WAL` - Mejor concurrencia
- **Cache Size**: `PRAGMA cache_size = 10000` - 10,000 páginas en memoria
- **Synchronous**: `PRAGMA synchronous = NORMAL` - Balance seguridad/rendimiento
- **Busy Timeout**: `PRAGMA busy_timeout = 30000` - 30 segundos de timeout

### 4.10 Historia de Migraciones (12 Migraciones)

El sistema ha evolucionado a través de **12 migraciones automáticas** que han transformado la base de datos desde un sistema básico a una plataforma empresarial:

#### Migraciones de Funcionalidad Core (1-4):
1. **`migrar_agregar_tipo_abono()`**
   - **Agrega**: Campo `tipo` a tabla `abonos`
   - **Propósito**: Diferenciar tipos de pago (capital|interes|total)
   - **Valor por Defecto**: 'capital'

2. **`migrar_agregar_frecuencia_pago()`**
   - **Agrega**: Campo `frecuencia_pago` a tabla `prestamos`
   - **Propósito**: Soporte para pagos mensuales, quincenales, cada 20 días
   - **Valor por Defecto**: 'mensual'

3. **`migrar_agregar_distribucion_abono()`**
   - **Agrega**: `monto_capital`, `monto_interes` a tabla `abonos`
   - **Propósito**: Rastreo granular de distribución de pagos
   - **Permite**: Asignación retroactiva (NULL por defecto)

4. **`migrar_agregar_datos_json_logs()`**
   - **Agrega**: Campo `datos_json` a tabla `logs`
   - **Propósito**: Logging estructurado con datos complejos
   - **Formato**: JSON válido para metadatos

#### Migraciones de Sistemas Avanzados (5-8):
5. **`migrar_crear_tabla_riesgo()`**
   - **Crea**: `prestamos_riesgo` y `config_riesgo`
   - **Propósito**: Sistema completo de evaluación de riesgo crediticio
   - **Algoritmo**: Scoring basado en días atraso + % mora + historial

6. **`migrar_crear_tabla_clientes()`**
   - **Crea**: `clientes` y `historial_puntajes`
   - **Propósito**: Gestión avanzada de clientes con scoring crediticio
   - **Funciones**: Scoring 0-1000, categorías de riesgo, tracking de rendimiento
   - **Índices**: Optimización para consultas por nombre y puntaje

7. **`migrar_crear_tablas_consolidacion()`**
   - **Crea**: `consolidaciones` y `consolidacion_prestamos`
   - **Propósito**: Consolidación inteligente de múltiples préstamos
   - **Características**: Cálculo de beneficios, auditoría completa, reversibilidad
   - **Índices**: Optimizados para consultas de consolidación

8. **`migrar_crear_tablas_flujo_caja()`**
   - **Crea**: `movimientos_proyectados`, `configuracion_flujo`, `alertas_flujo`
   - **Propósito**: Sistema completo de gestión de flujo de caja
   - **Funciones**: Proyecciones, movimientos recurrentes, alertas automáticas
   - **Configuración**: Parámetros iniciales de flujo de caja

#### Migraciones de Refinamiento (9-12):
9. **`migrar_agregar_fecha_vencimiento()`**
   - **Agrega**: Campo `fecha_vencimiento` a tabla `prestamos`
   - **Propósito**: Fechas de vencimiento personalizadas opcionales
   - **Flexibilidad**: NULL permite cálculos automáticos

10. **`migrar_agregar_campos_interes_mora()`**
    - **Agrega**: Campo `monto_interes_mora` a tabla `abonos`
    - **Propósito**: Tracking separado de pagos de interés de mora
    - **Granularidad**: Diferenciación entre interés corriente y mora

11. **`migrar_agregar_condonacion_mora()` + `migrar_agregar_condonacion_interes()`**
    - **Agrega**: `interes_mora_condonado`, `interes_corriente_condonado` a `prestamos`
    - **Propósito**: Sistema de perdones de intereses
    - **Funcionalidad**: Condonaciones granulares con trazabilidad completa
    - **Valor por Defecto**: 0 (sin condonaciones iniciales)

12. **`migrar_crear_tabla_sesiones_activas()`**
    - **Crea**: Tabla `active_sessions` (duplicación del sistema auth)
    - **Propósito**: Gestión de sesiones activas
    - **Nota**: Parece ser duplicado del sistema de auth existente

#### Impacto de las Migraciones:

**Transformación Cuantitativa:**
- **Tablas**: 3 → 18 (600% incremento)
- **Funcionalidades**: Básica → Empresarial
- **Capacidades**: CRUD simple → Sistema integral

**Nuevas Capacidades Añadidas:**
- Sistema de scoring crediticio automático
- Análisis de riesgo en tiempo real
- Proyecciones de flujo de caja
- Consolidación inteligente de deudas
- Sistema de alertas configurables
- Condonaciones granulares
- Auditoría completa de operaciones

---

## 5. MÓDULOS Y FUNCIONALIDADES

### 4.1 Gestión de Préstamos

#### 4.1.1 Creación de Préstamos

**Función Principal**: `registrar_prestamo()`

```python
def registrar_prestamo(
    nombre_cliente: str,
    monto: float,
    interes: Optional[float] = None,
    fecha: Optional[str] = None,
    observaciones: str = "",
    cuotas: int = 1,
    frecuencia_pago: str = "mensual",
    fecha_vencimiento: Optional[str] = None,
    interes_mora_mensual: Optional[float] = None
) -> int
```

**Características**:
- Validación automática de datos de entrada
- Cálculo automático de fechas de vencimiento
- Registro en logs de auditoría
- Integración con sistema de clientes
- Soporte para múltiples frecuencias de pago

#### 4.1.2 Tipos de Préstamos

1. **Préstamo de Cuota Única** (`cuotas = 1`)
   - Pago total al vencimiento
   - Interés calculado sobre período completo
   - Fecha de vencimiento fija

2. **Préstamo de Múltiples Cuotas** (`cuotas > 1`)
   - Pagos periódicos según frecuencia
   - Interés calculado por períodos
   - Fechas de vencimiento automáticas

#### 4.1.3 Frecuencias de Pago

```python
FRECUENCIAS_PAGO = {
    'mensual': {'days': 30, 'rate_multiplier': 1.0},
    'quincenal': {'days': 15, 'rate_multiplier': 0.5},
    '20dias': {'days': 20, 'rate_multiplier': 20/30}
}
```

#### 4.1.4 Fechas de Vencimiento

- **Automáticas**: Calculadas según frecuencia de pago
- **Personalizadas**: Definidas manualmente por el usuario
- **Función de Cálculo**: `calcular_proxima_fecha_pago()`

### 4.2 Sistema de Pagos (Abonos)

#### 4.2.1 Tipos de Abonos

1. **Abono Total**: Liquida completamente el préstamo
2. **Abono Parcial**: Pago hacia el saldo pendiente
3. **Abono Específico**: Dirigido a capital o intereses

#### 4.2.2 Distribución Automática de Pagos

**Orden de Prioridad**:
1. **Intereses de Mora** (más alta prioridad)
2. **Intereses Corrientes**
3. **Capital** (más baja prioridad)

**Función Principal**: `_distribuir_abono_cuotas()`

```python
def _distribuir_abono_cuotas(
    monto_abono: float,
    saldo_capital: float,
    interes_corriente: float,
    interes_mora: float,
    condonacion_mora: float = 0,
    condonacion_interes: float = 0
) -> Dict[str, float]
```

#### 4.2.3 Algoritmo de Distribución

```
ENTRADA: Monto del abono
│
├── Paso 1: Calcular interés de mora pendiente
│   └── mora_pendiente = interes_mora - condonacion_mora
│
├── Paso 2: Aplicar a mora (si existe)
│   ├── Si monto >= mora_pendiente:
│   │   ├── Aplicar mora_pendiente a mora
│   │   └── Restar mora_pendiente del monto
│   └── Si monto < mora_pendiente:
│       ├── Aplicar todo el monto a mora
│       └── Finalizar distribución
│
├── Paso 3: Aplicar a interés corriente (si queda monto)
│   ├── interes_pendiente = interes_corriente - condonacion_interes
│   ├── Si monto >= interes_pendiente:
│   │   ├── Aplicar interes_pendiente a interés
│   │   └── Restar interes_pendiente del monto
│   └── Si monto < interes_pendiente:
│       ├── Aplicar todo el monto a interés
│       └── Finalizar distribución
│
└── Paso 4: Aplicar a capital (si queda monto)
    └── Aplicar monto restante a capital
```

### 4.3 Cálculos Financieros

#### 4.3.1 Intereses Corrientes

**Metodología**: Interés simple sobre saldo pendiente

**Fórmula Base**:
```
Interés = Capital × Tasa × Tiempo
```

**Función Principal**: `_calcular_interes_corriente_universal()`

**Casos de Cálculo**:

1. **Préstamo de 1 Cuota**:
   ```
   Interés = Monto × Tasa × (Días transcurridos / 30)
   ```

2. **Préstamo de Múltiples Cuotas**:
   ```
   Interés = Saldo_Capital × Tasa_Período × Períodos_transcurridos
   ```

**Ajuste por Frecuencia**:
```python
def _tasa_periodo(interes_mensual: float, frecuencia: str) -> float:
    multipliers = {
        'mensual': 1.0,
        'quincenal': 0.5,
        '20dias': 20/30
    }
    return interes_mensual * multipliers.get(frecuencia, 1.0)
```

#### 4.3.2 Intereses de Mora

**Metodología**: Interés sobre capital en mora por días de atraso

**Fórmula**:
```
Interés_Mora = Capital_en_Mora × Tasa_Mora × (Días_Mora / 30)
```

**Función Principal**: `calcular_interes_mora()`

**Lógica de Cálculo**:

1. **Identificar Capital en Mora**:
   ```python
   def _calcular_capital_en_mora(prestamo_id: int) -> float:
       # Analiza cuotas vencidas no pagadas
       # Calcula proporción de capital en mora
   ```

2. **Calcular Días de Mora**:
   ```python
   def calcular_dias_mora(prestamo_id: int) -> int:
       # Días desde vencimiento más antiguo
       # Hasta fecha actual
   ```

3. **Aplicar Tasa de Mora**:
   - Tasa por defecto: 10% mensual
   - Configurable por préstamo
   - Aplicada proporcionalmente

#### 4.3.3 Saldos Pendientes

**Función Principal**: `obtener_saldo_pendiente_detallado()`

**Componentes del Saldo**:
```python
{
    'capital_pendiente': float,
    'interes_corriente': float,
    'interes_mora': float,
    'total_pendiente': float,
    'condonacion_mora': float,
    'condonacion_interes': float
}
```

**Algoritmo de Cálculo**:

1. **Capital Pendiente**:
   ```
   Capital_Pendiente = Monto_Original - Suma(Abonos_Capital)
   ```

2. **Interés Corriente**:
   ```
   Interés_Corriente = Interés_Generado - Abonos_Interés - Condonación_Interés
   ```

3. **Interés de Mora**:
   ```
   Interés_Mora = Mora_Generada - Abonos_Mora - Condonación_Mora
   ```

#### 4.3.4 Proyección de Cuotas

**Función**: `proyectar_cuotas()`

**Algoritmo**:

1. **Para Préstamos de 1 Cuota**:
   - Una sola fecha de vencimiento
   - Todo el saldo al vencimiento

2. **Para Múltiples Cuotas**:
   ```python
   cuota_mensual = saldo_pendiente / cuotas_restantes
   ```

3. **Proyección Futura**:
   ```python
   for i in range(cuotas_restantes):
       fecha_cuota = fecha_actual + (i * frecuencia)
       cuota = {
           'numero': i + cuotas_pagadas + 1,
           'fecha': fecha_cuota,
           'monto': cuota_mensual,
           'estado': 'pendiente'
       }
   ```

### 4.4 Sistema de Riesgo Crediticio

#### 4.4.1 Scoring de Clientes

**Función**: `calcular_puntaje_cliente()`

**Rango**: 0 - 1000 puntos

**Factores de Evaluación**:

1. **Historial de Pagos (40%)**:
   ```python
   factor_pagos = (prestamos_finalizados / total_prestamos) * 400
   ```

2. **Puntualidad (25%)**:
   ```python
   if promedio_dias_pago <= 0:
       factor_puntualidad = 250
   else:
       factor_puntualidad = max(0, 250 - (promedio_dias_pago * 10))
   ```

3. **Volumen de Transacciones (20%)**:
   ```python
   factor_volumen = min(200, (total_abonado / 100000) * 200)
   ```

4. **Antigüedad (15%)**:
   ```python
   dias_antigüedad = (hoy - fecha_registro).days
   factor_antiguedad = min(150, (dias_antigüedad / 365) * 150)
   ```

#### 4.4.2 Categorías de Riesgo

```python
CATEGORIAS_RIESGO = {
    (750, 1000): ('EXCELENTE', 'Cliente modelo con historial impecable'),
    (650, 749): ('BUENO', 'Cliente confiable con buen historial'),
    (500, 649): ('MEDIO', 'Cliente estándar con riesgo moderado'),
    (350, 499): ('ALTO', 'Cliente con historial irregular'),
    (0, 349): ('CRÍTICO', 'Cliente de alto riesgo')
}
```

#### 4.4.3 Análisis de Riesgo por Préstamo

**Función**: `calcular_nivel_riesgo()`

**Factores Evaluados**:

1. **Días de Atraso**:
   ```python
   if dias_atraso == 0: peso_atraso = 0
   elif dias_atraso <= 15: peso_atraso = 30
   elif dias_atraso <= 30: peso_atraso = 50
   else: peso_atraso = 80
   ```

2. **Porcentaje de Mora**:
   ```python
   porcentaje_mora = (saldo_mora / saldo_total) * 100
   peso_mora = min(porcentaje_mora * 2, 100)
   ```

3. **Historial del Cliente**:
   ```python
   puntaje_cliente = obtener_puntaje_cliente(nombre_cliente)
   peso_historial = (1000 - puntaje_cliente) / 10
   ```

#### 4.4.4 Alertas Automáticas

**Tipos de Alertas**:

1. **Próximos a Vencer** (3 días antes)
2. **Vencidos** (1+ días de atraso)
3. **Mora Alta** (>30 días de atraso)
4. **Riesgo Crítico** (scoring < 350)

### 4.5 Flujo de Caja

#### 4.5.1 Proyecciones Financieras

**Función Principal**: `calcular_flujo_caja_proyectado()`

**Horizontes de Proyección**:
- 30 días (corto plazo)
- 90 días (mediano plazo)
- 180 días (largo plazo)

**Componentes del Flujo**:

1. **Ingresos Proyectados**:
   ```python
   def proyectar_ingresos_prestamos(fecha_inicio: date, fecha_fin: date):
       # Pagos esperados según cronograma
       # Ajustados por probabilidad de pago
       # Basados en scoring del cliente
   ```

2. **Egresos Planificados**:
   ```python
   # Nuevos préstamos programados
   # Gastos operativos
   # Otros compromisos registrados
   ```

#### 4.5.2 Análisis de Liquidez

**Métricas Calculadas**:

1. **Saldo Actual**:
   ```python
   saldo_actual = total_recuperado - total_prestado + saldo_inicial
   ```

2. **Liquidez Proyectada**:
   ```python
   liquidez_fecha = saldo_actual + ingresos_proyectados - egresos_proyectados
   ```

3. **Días de Liquidez**:
   ```python
   dias_liquidez = saldo_actual / promedio_egresos_diarios
   ```

#### 4.5.3 Configuración de Parámetros

**Parámetros Configurables**:

```python
PARAMETROS_FLUJO = {
    'saldo_inicial': 'Saldo de caja inicial',
    'umbral_liquidez_minima': 'Liquidez mínima operativa',
    'umbral_liquidez_critica': 'Nivel crítico de alerta',
    'tasa_cumplimiento_general': 'Tasa de cumplimiento promedio',
    'gastos_operativos_mensuales': 'Gastos fijos mensuales'
}
```

#### 4.5.4 Reportes Automáticos

**Tipos de Reportes**:

1. **Resumen Diario**:
   - Saldo actual
   - Movimientos del día
   - Alertas activas

2. **Proyección Semanal**:
   - Flujo esperado por semana
   - Identificación de períodos críticos

3. **Análisis Mensual**:
   - Tendencias de largo plazo
   - Capacidad de nuevos préstamos

### 4.6 Consolidación de Préstamos

#### 4.6.1 Identificación de Préstamos Consolidables

**Función**: `obtener_prestamos_consolidables()`

**Criterios**:
- Mismo cliente
- Préstamos activos (saldo > 0)
- Sin restricciones específicas

#### 4.6.2 Cálculo de Consolidación

**Función**: `calcular_consolidacion_propuesta()`

**Algoritmo**:

1. **Totalizar Saldos**:
   ```python
   total_capital = sum([p['capital_pendiente'] for p in prestamos])
   total_intereses = sum([p['interes_corriente'] for p in prestamos])
   total_mora = sum([p['interes_mora'] for p in prestamos])
   ```

2. **Calcular Nuevo Monto**:
   ```python
   nuevo_monto = total_capital + total_intereses + total_mora
   ```

3. **Determinar Nuevos Términos**:
   ```python
   nueva_tasa = promedio_ponderado_tasas
   nuevas_cuotas = cuotas_sugeridas_por_monto
   nueva_frecuencia = frecuencia_mas_comun
   ```

#### 4.6.3 Ejecución de Consolidación

**Proceso**:

1. **Crear Nuevo Préstamo** con términos consolidados
2. **Registrar Transacción** de consolidación
3. **Cerrar Préstamos Originales** con abonos totales
4. **Generar Auditoría** completa del proceso

#### 4.6.4 Historia de Consolidaciones

**Trazabilidad Completa**:
- Préstamos originales incluidos
- Saldos al momento de consolidación
- Términos del nuevo préstamo
- Posibilidad de reversión

### 4.7 Condonaciones

#### 4.7.1 Tipos de Condonación

1. **Condonación de Intereses de Mora**:
   ```python
   def condonar_interes_mora(prestamo_id: int, monto: float = None):
       # Perdona total o parcialmente los intereses de mora
       # Registra en auditoría
       # Actualiza cálculos futuros
   ```

2. **Condonación de Intereses Corrientes**:
   ```python
   def condonar_interes_corriente(prestamo_id: int, monto: float = None):
       # Perdona intereses corrientes generados
       # Mantiene trazabilidad
       # Ajusta proyecciones
   ```

#### 4.7.2 Impacto en Cálculos

**Intereses de Mora**:
```python
interes_mora_efectivo = interes_mora_calculado - condonacion_mora
```

**Intereses Corrientes**:
```python
interes_corriente_efectivo = interes_corriente_calculado - condonacion_interes
```

#### 4.7.3 Auditoría de Condonaciones

**Registro Completo**:
- Fecha y hora de la condonación
- Usuario que la realizó
- Monto condonado
- Justificación (si se proporciona)
- Estado del préstamo antes y después

---

## 5. API Y RUTAS

### 5.1 Rutas Principales de la Aplicación

#### 5.1.1 Dashboard y Navegación

| Ruta | Método | Descripción | Parámetros |
|------|---------|-------------|------------|
| `/` | GET | Página principal con resumen de préstamos | - |
| `/dashboard_unificado` | GET/POST | Dashboard completo con estadísticas y filtros | `fecha_inicio`, `fecha_fin` |
| `/calendario` | GET | Vista de calendario con vencimientos | - |
| `/alertas` | GET | Lista de alertas activas | - |

#### 5.1.2 Gestión de Préstamos

| Ruta | Método | Descripción | Parámetros |
|------|---------|-------------|------------|
| `/nuevo` | GET/POST | Crear nuevo préstamo | `nombre_cliente`, `monto`, `interes`, `cuotas`, `frecuencia_pago` |
| `/editar/<int:prestamo_id>` | GET/POST | Editar préstamo existente | `prestamo_id` (URL) + datos del formulario |
| `/eliminar/<int:prestamo_id>` | POST | Eliminar préstamo | `prestamo_id` (URL) |
| `/historial/<int:prestamo_id>` | GET | Ver historial de abonos | `prestamo_id` (URL) |

#### 5.1.3 Sistema de Abonos

| Ruta | Método | Descripción | Parámetros |
|------|---------|-------------|------------|
| `/abonar` | GET/POST | Registrar nuevo abono | `prestamo_id`, `monto`, `fecha`, `observaciones` |
| `/registrar_abono` | POST | API para registro de abonos | JSON con datos del abono |
| `/eliminar_abono/<int:abono_id>/<int:prestamo_id>` | POST | Eliminar abono específico | `abono_id`, `prestamo_id` (URL) |

#### 5.1.4 Condonaciones

| Ruta | Método | Descripción | Parámetros |
|------|---------|-------------|------------|
| `/condonar_interes_mora/<int:prestamo_id>` | POST | Condonar intereses de mora | `prestamo_id` (URL), `monto_condonacion` |
| `/condonar_interes_corriente/<int:prestamo_id>` | POST | Condonar intereses corrientes | `prestamo_id` (URL), `monto_condonacion` |
| `/eliminar_condonacion_mora/<int:prestamo_id>` | POST | Eliminar condonación de mora | `prestamo_id` (URL) |
| `/eliminar_condonacion_corriente/<int:prestamo_id>` | POST | Eliminar condonación de interés | `prestamo_id` (URL) |

### 5.2 API de Clientes

| Ruta | Método | Descripción | Parámetros |
|------|---------|-------------|------------|
| `/clientes` | GET | Lista de todos los clientes | - |
| `/cliente/<nombre>` | GET | Perfil básico del cliente | `nombre` (URL) |
| `/cliente/<nombre>/detalle` | GET | Perfil detallado del cliente | `nombre` (URL) |
| `/cliente/<nombre>/actualizar_puntaje` | POST | Actualizar scoring del cliente | `nombre` (URL) |
| `/api/cliente/<nombre>/tendencias` | GET | API JSON con tendencias del cliente | `nombre` (URL) |

### 5.3 Sistema de Consolidación

| Ruta | Método | Descripción | Parámetros |
|------|---------|-------------|------------|
| `/consolidacion` | GET | Página principal de consolidación | - |
| `/consolidacion/cliente/<nombre_cliente>` | GET | Préstamos consolidables del cliente | `nombre_cliente` (URL) |
| `/consolidacion/simular` | POST | Simular consolidación | JSON con IDs de préstamos |
| `/consolidacion/ejecutar` | POST | Ejecutar consolidación | Datos de la simulación |
| `/consolidacion/historial` | GET | Historial de consolidaciones | - |
| `/consolidacion/detalle/<int:consolidacion_id>` | GET | Detalles de consolidación específica | `consolidacion_id` (URL) |
| `/consolidacion/deshacer/<int:consolidacion_id>` | POST | Deshacer consolidación | `consolidacion_id` (URL) |

### 5.4 Flujo de Caja

| Ruta | Método | Descripción | Parámetros |
|------|---------|-------------|------------|
| `/flujo_caja` | GET | Resumen de flujo de caja | - |
| `/flujo_caja/detallado` | GET | Vista detallada del flujo | - |
| `/flujo_caja/movimiento` | GET/POST | Registrar movimiento manual | `fecha`, `tipo`, `concepto`, `monto` |
| `/flujo_caja/analizar_prestamo` | GET/POST | Analizar capacidad para nuevo préstamo | `monto`, `fecha_entrega` |
| `/flujo_caja/configuracion` | GET/POST | Configurar parámetros del flujo | Parámetros específicos |
| `/flujo_caja/alertas` | GET | Ver alertas de flujo de caja | - |
| `/api/flujo_caja/datos` | GET | API JSON con datos del flujo | - |

### 5.5 Herramientas y Reportes

| Ruta | Método | Descripción | Parámetros |
|------|---------|-------------|------------|
| `/simulador` | GET/POST | Simulador de préstamos | `monto`, `tasa`, `cuotas`, `frecuencia` |
| `/exportar_simulacion_pdf` | POST | Generar PDF de simulación | Datos de la simulación |
| `/panel_riesgo` | GET | Panel de análisis de riesgo | - |
| `/historial_acciones` | GET | Log de acciones del sistema | `fecha_inicio`, `fecha_fin` |
| `/diagnostico_logs` | GET | Diagnóstico del sistema de logs | - |

### 5.6 Códigos de Respuesta

#### 5.6.1 Respuestas Exitosas
- **200 OK**: Operación exitosa
- **201 Created**: Recurso creado exitosamente
- **302 Found**: Redirección después de operación POST

#### 5.6.2 Errores del Cliente
- **400 Bad Request**: Datos de entrada inválidos
- **404 Not Found**: Recurso no encontrado
- **422 Unprocessable Entity**: Error de validación

#### 5.6.3 Errores del Servidor
- **500 Internal Server Error**: Error interno del sistema

### 5.7 Formatos de Respuesta

#### 5.7.1 Respuestas HTML
- Páginas renderizadas con templates Jinja2
- Mensajes flash para retroalimentación
- Redirecciones después de operaciones POST

#### 5.7.2 Respuestas JSON (APIs)
```json
{
    "success": true,
    "data": { ... },
    "message": "Operación exitosa"
}
```

#### 5.7.3 Respuestas de Archivo
- PDFs generados dinámicamente
- Archivos de exportación
- Reportes descargables

---

## 6. FUNCIONES CRÍTICAS

### 6.1 Gestión de Conexiones de Base de Datos

#### 6.1.1 `get_db_connection()`

**Propósito**: Proporcionar conexiones SQLite con gestión automática de recursos

**Parámetros**: Ninguno

**Lógica de Negocio**:
```python
@contextmanager
def get_db_connection() -> ContextManager[sqlite3.Connection]:
    """Conexión SQLite con manejo automático de recursos."""
    conn = None
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row  # Permite acceso por nombre de columna
        yield conn
    finally:
        if conn:
            conn.close()
```

**Valor de Retorno**: Context manager que proporciona conexión SQLite

**Casos de Uso**:
- Consultas de solo lectura
- Operaciones que no requieren transacciones

**Dependencias**: 
- Variable global `DB_NAME`
- Módulo `sqlite3`

#### 6.1.2 `get_db_transaction()`

**Propósito**: Transacciones SQLite con commit/rollback automático

**Parámetros**: Ninguno

**Lógica de Negocio**:
```python
@contextmanager
def get_db_transaction() -> ContextManager[sqlite3.Connection]:
    """Transacción SQLite con commit/rollback automático."""
    conn = None
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")  # Inicia transacción explícita
        yield conn
        conn.commit()  # Commit automático si no hay excepciones
    except Exception:
        if conn:
            conn.rollback()  # Rollback automático en caso de error
        raise
    finally:
        if conn:
            conn.close()
```

**Valor de Retorno**: Context manager con transacción SQLite

**Casos de Uso**:
- Operaciones que modifican datos
- Operaciones que requieren atomicidad
- Registros complejos que involucran múltiples tablas

### 6.2 Cálculos de Saldos Pendientes

#### 6.2.1 `obtener_saldo_pendiente_detallado()`

**Propósito**: Calcular todos los componentes del saldo pendiente de un préstamo

**Parámetros de Entrada**:
- `prestamo_id: int` - ID del préstamo a analizar

**Lógica de Negocio**:

1. **Obtener Datos Base**:
   ```python
   # Consulta optimizada con JOIN para evitar N+1
   query = """
   SELECT p.*, 
          COALESCE(SUM(CASE WHEN a.tipo = 'capital' THEN a.monto ELSE 0 END), 0) as total_abonado_capital,
          COALESCE(SUM(CASE WHEN a.tipo = 'interes' THEN a.monto ELSE 0 END), 0) as total_abonado_interes
   FROM prestamos p
   LEFT JOIN abonos a ON p.id = a.prestamo_id
   WHERE p.id = ?
   GROUP BY p.id
   """
   ```

2. **Calcular Capital Pendiente**:
   ```python
   capital_pendiente = prestamo['monto'] - total_abonado_capital
   ```

3. **Calcular Interés Corriente**:
   ```python
   interes_generado = _calcular_interes_corriente_universal(prestamo_id)
   interes_corriente = max(0, interes_generado - total_abonado_interes - condonacion_interes)
   ```

4. **Calcular Interés de Mora**:
   ```python
   mora_generada = calcular_interes_mora(prestamo_id)
   interes_mora = max(0, mora_generada - condonacion_mora)
   ```

**Fórmulas Matemáticas**:

- **Capital Pendiente**: `CP = Monto_Original - Σ(Abonos_Capital)`
- **Interés Corriente**: `IC = Interés_Generado - Σ(Abonos_Interés) - Condonación_Interés`
- **Interés de Mora**: `IM = Mora_Generada - Condonación_Mora`
- **Total Pendiente**: `TP = CP + IC + IM`

**Valor de Retorno**:
```python
{
    'capital_pendiente': float,
    'interes_corriente': float,
    'interes_mora': float,
    'total_pendiente': float,
    'condonacion_mora': float,
    'condonacion_interes': float
}
```

**Casos de Uso**:
- Mostrar saldo en interfaz de usuario
- Calcular distribución de abonos
- Generar reportes financieros
- Determinar estado de liquidación

**Dependencias**:
- `_calcular_interes_corriente_universal()`
- `calcular_interes_mora()`

### 6.3 Cálculo de Intereses Corrientes

#### 6.3.1 `_calcular_interes_corriente_universal()`

**Propósito**: Calcular intereses corrientes para cualquier tipo de préstamo

**Parámetros de Entrada**:
- `prestamo_id: int` - ID del préstamo
- `fecha_hasta: date` - Fecha hasta la cual calcular (opcional)

**Lógica de Negocio**:

1. **Determinar Tipo de Préstamo**:
   ```python
   if prestamo['cuotas'] == 1:
       return _calcular_interes_prestamo_cuota_unica(prestamo_id, fecha_hasta)
   else:
       return _calcular_interes_prestamo_multiple_cuotas(prestamo_id, fecha_hasta)
   ```

2. **Para Préstamos de Cuota Única**:
   ```python
   dias_transcurridos = (fecha_hasta - fecha_inicio).days
   interes = monto * (tasa / 100) * (dias_transcurridos / 30)
   ```

3. **Para Múltiples Cuotas**:
   ```python
   # Calcular por períodos completados
   periodos_transcurridos = calcular_periodos(fecha_inicio, fecha_hasta, frecuencia)
   tasa_periodo = _tasa_periodo(tasa, frecuencia)
   
   # Interés sobre saldo pendiente por período
   for periodo in range(periodos_transcurridos):
       saldo_en_periodo = calcular_saldo_en_fecha(periodo)
       interes_periodo = saldo_en_periodo * (tasa_periodo / 100)
       interes_total += interes_periodo
   ```

**Fórmulas Matemáticas**:

- **Cuota Única**: `I = M × (r/100) × (d/30)`
  - `I` = Interés
  - `M` = Monto del préstamo
  - `r` = Tasa de interés mensual
  - `d` = Días transcurridos

- **Múltiples Cuotas**: `I = Σ(Si × (rp/100))`
  - `I` = Interés total
  - `Si` = Saldo en período i
  - `rp` = Tasa de interés por período

**Casos de Uso**:
- Cálculo de saldos pendientes
- Proyección de cuotas
- Generación de estados de cuenta

### 6.4 Cálculo de Intereses de Mora

#### 6.4.1 `calcular_interes_mora()`

**Propósito**: Calcular intereses de mora sobre capital vencido

**Parámetros de Entrada**:
- `prestamo_id: int` - ID del préstamo
- `fecha_hasta: date` - Fecha límite de cálculo (opcional)
- `incluir_condonacion: bool` - Si incluir montos condonados

**Lógica de Negocio**:

1. **Identificar Capital en Mora**:
   ```python
   capital_en_mora = _calcular_capital_en_mora(prestamo_id, fecha_hasta)
   ```

2. **Calcular Días de Mora**:
   ```python
   dias_mora = calcular_dias_mora(prestamo_id, fecha_hasta)
   ```

3. **Aplicar Fórmula de Mora**:
   ```python
   tasa_mora = prestamo.get('interes_mora_mensual', 0.1)  # 10% por defecto
   interes_mora = capital_en_mora * tasa_mora * (dias_mora / 30)
   ```

4. **Ajustar por Condonaciones**:
   ```python
   if incluir_condonacion:
       interes_mora = max(0, interes_mora - condonacion_mora)
   ```

**Fórmulas Matemáticas**:

- **Interés de Mora**: `IM = CM × rm × (dm/30)`
  - `IM` = Interés de mora
  - `CM` = Capital en mora
  - `rm` = Tasa de mora mensual
  - `dm` = Días de mora

**Valor de Retorno**: `float` - Monto de interés de mora

**Casos de Uso**:
- Cálculo de penalizaciones
- Estados de cuenta con mora
- Análisis de cartera vencida

### 6.5 Distribución de Abonos

#### 6.5.1 `_distribuir_abono_cuotas()`

**Propósito**: Distribuir un abono según la prioridad establecida

**Parámetros de Entrada**:
- `monto_abono: float` - Cantidad a distribuir
- `saldo_capital: float` - Capital pendiente
- `interes_corriente: float` - Interés corriente pendiente
- `interes_mora: float` - Interés de mora pendiente
- `condonacion_mora: float` - Monto condonado de mora
- `condonacion_interes: float` - Monto condonado de interés

**Lógica de Negocio**:

```python
def _distribuir_abono_cuotas(
    monto_abono: float,
    saldo_capital: float,
    interes_corriente: float,
    interes_mora: float,
    condonacion_mora: float = 0,
    condonacion_interes: float = 0
) -> Dict[str, float]:
    
    distribucion = {
        'mora': 0.0,
        'interes': 0.0,
        'capital': 0.0
    }
    
    monto_restante = monto_abono
    
    # Paso 1: Aplicar a mora (prioridad más alta)
    mora_pendiente = max(0, interes_mora - condonacion_mora)
    if mora_pendiente > 0 and monto_restante > 0:
        aplicar_mora = min(monto_restante, mora_pendiente)
        distribucion['mora'] = aplicar_mora
        monto_restante -= aplicar_mora
    
    # Paso 2: Aplicar a interés corriente
    interes_pendiente = max(0, interes_corriente - condonacion_interes)
    if interes_pendiente > 0 and monto_restante > 0:
        aplicar_interes = min(monto_restante, interes_pendiente)
        distribucion['interes'] = aplicar_interes
        monto_restante -= aplicar_interes
    
    # Paso 3: Aplicar a capital
    if saldo_capital > 0 and monto_restante > 0:
        aplicar_capital = min(monto_restante, saldo_capital)
        distribucion['capital'] = aplicar_capital
        monto_restante -= aplicar_capital
    
    return distribucion
```

**Orden de Prioridad**:
1. **Intereses de Mora** (más alta)
2. **Intereses Corrientes**
3. **Capital** (más baja)

**Valor de Retorno**:
```python
{
    'mora': float,      # Monto aplicado a mora
    'interes': float,   # Monto aplicado a interés corriente
    'capital': float    # Monto aplicado a capital
}
```

**Casos de Uso**:
- Registro de abonos automáticos
- Simulación de pagos
- Cálculo de liquidaciones

### 6.6 Análisis de Riesgo

#### 6.6.1 `calcular_nivel_riesgo()`

**Propósito**: Evaluar el nivel de riesgo de un préstamo específico

**Parámetros de Entrada**:
- `prestamo_id: int` - ID del préstamo a evaluar

**Lógica de Negocio**:

1. **Calcular Factores de Riesgo**:
   ```python
   # Factor días de atraso (peso: 40%)
   dias_atraso = calcular_dias_mora(prestamo_id)
   if dias_atraso == 0:
       peso_atraso = 0
   elif dias_atraso <= 15:
       peso_atraso = 30
   elif dias_atraso <= 30:
       peso_atraso = 50
   else:
       peso_atraso = 80
   
   # Factor porcentaje de mora (peso: 35%)
   saldo_total = obtener_saldo_pendiente(prestamo_id)
   saldo_mora = obtener_interes_mora(prestamo_id)
   porcentaje_mora = (saldo_mora / saldo_total * 100) if saldo_total > 0 else 0
   peso_mora = min(porcentaje_mora * 2, 100)
   
   # Factor historial del cliente (peso: 25%)
   puntaje_cliente = obtener_puntaje_cliente(nombre_cliente)
   peso_historial = (1000 - puntaje_cliente) / 10
   ```

2. **Calcular Puntuación Total**:
   ```python
   puntuacion_riesgo = (peso_atraso * 0.4) + (peso_mora * 0.35) + (peso_historial * 0.25)
   ```

3. **Determinar Nivel**:
   ```python
   if puntuacion_riesgo <= 20:
       nivel = "BAJO"
   elif puntuacion_riesgo <= 40:
       nivel = "MEDIO"
   elif puntuacion_riesgo <= 60:
       nivel = "ALTO"
   else:
       nivel = "CRÍTICO"
   ```

**Fórmulas Matemáticas**:

- **Puntuación de Riesgo**: `PR = (PA × 0.4) + (PM × 0.35) + (PH × 0.25)`
  - `PR` = Puntuación de riesgo
  - `PA` = Peso por días de atraso
  - `PM` = Peso por porcentaje de mora
  - `PH` = Peso por historial del cliente

**Valor de Retorno**:
```python
Tuple[str, float, str]  # (nivel, puntuacion, razon_clasificacion)
```

### 6.7 Proyección de Flujo de Caja

#### 6.7.1 `calcular_flujo_caja_proyectado()`

**Propósito**: Calcular proyección de flujo de caja para un período determinado

**Parámetros de Entrada**:
- `dias_proyeccion: int` - Días hacia adelante a proyectar (default: 90)

**Lógica de Negocio**:

1. **Calcular Saldo Inicial**:
   ```python
   saldo_actual = obtener_saldo_real_para_flujo()
   ```

2. **Proyectar Ingresos**:
   ```python
   ingresos_proyectados = proyectar_ingresos_prestamos(
       date.today(),
       date.today() + timedelta(days=dias_proyeccion)
   )
   ```

3. **Proyectar Egresos**:
   ```python
   egresos_proyectados = obtener_movimientos_proyectados(
       tipo='EGRESO',
       fecha_inicio=date.today(),
       fecha_fin=date.today() + timedelta(days=dias_proyeccion)
   )
   ```

4. **Calcular Flujo Neto por Período**:
   ```python
   for dia in range(dias_proyeccion):
       fecha = date.today() + timedelta(days=dia)
       ingresos_dia = sum([ing['monto'] for ing in ingresos if ing['fecha'] == fecha])
       egresos_dia = sum([egr['monto'] for egr in egresos if egr['fecha'] == fecha])
       flujo_neto_dia = ingresos_dia - egresos_dia
       saldo_acumulado += flujo_neto_dia
   ```

**Valor de Retorno**:
```python
{
    'saldo_inicial': float,
    'saldo_final': float,
    'total_ingresos': float,
    'total_egresos': float,
    'flujo_neto': float,
    'proyeccion_diaria': List[Dict],
    'alertas': List[str]
}
```

**Casos de Uso**:
- Planificación financiera
- Análisis de capacidad de nuevos préstamos
- Identificación de períodos críticos

---

## 7. CONFIGURACIÓN Y DESPLIEGUE

### 7.1 Variables de Entorno

#### 7.1.1 Configuración Básica

```python
# Configuración de la aplicación
DEBUG = os.environ.get('DEBUG', 'True').lower() == 'true'
SECRET_KEY = os.environ.get('SECRET_KEY', 'clave_secreta_predeterminada')
FLASK_ENV = os.environ.get('FLASK_ENV', 'development')

# Base de datos
DATABASE_PATH = os.environ.get('DATABASE_PATH', 'database.sqlite')

# Respaldos
BACKUP_DIR = os.environ.get('BACKUP_DIR', r"C:\Users\JOSE\Documents\Negocio-Prestamos\backups")
BACKUP_RETENTION_DAYS = int(os.environ.get('BACKUP_RETENTION_DAYS', 90))

# Parámetros de negocio
DIAS_ALERTA = int(os.environ.get('DIAS_ALERTA', 3))
```

#### 7.1.2 Configuración Multi-Ambiente

```python
# Desarrollo
FLASK_ENV=development
DEBUG=True
DATABASE_PATH=database_dev.sqlite

# Producción
FLASK_ENV=production
DEBUG=False
DATABASE_PATH=/var/lib/prestamos/database.sqlite
SECRET_KEY=tu_clave_secreta_muy_segura

# Pruebas
FLASK_ENV=testing
DATABASE_PATH=database_test.sqlite
TESTING=True
```

### 7.2 Configuración de Base de Datos

#### 7.2.1 Inicialización Automática

```python
def inicializar_aplicacion():
    """Inicializa la base de datos y ejecuta migraciones."""
    crear_base_datos()
    ejecutar_migraciones()
    poblar_datos_iniciales()

def ejecutar_migraciones():
    """Ejecuta todas las migraciones en orden."""
    migraciones = [
        migrar_agregar_tipo_abono,
        migrar_agregar_frecuencia_pago,
        migrar_agregar_distribucion_abono,
        migrar_agregar_datos_json_logs,
        migrar_crear_tabla_riesgo,
        migrar_crear_tabla_clientes,
        migrar_crear_tablas_consolidacion,
        migrar_crear_tablas_flujo_caja,
        migrar_agregar_fecha_vencimiento,
        migrar_agregar_campos_interes_mora,
        migrar_agregar_condonacion_mora,
        migrar_agregar_condonacion_interes
    ]
    
    for migracion in migraciones:
        try:
            migracion()
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e):
                raise
```

#### 7.2.2 Respaldos Automáticos

El sistema incluye respaldos automáticos configurables:

```python
# En config.py
BACKUP_DIR = r"C:\Users\JOSE\Documents\Negocio-Prestamos\backups"
BACKUP_RETENTION_DAYS = 90

# Función de respaldo (implementación sugerida)
def crear_respaldo():
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    backup_file = f"backup_{timestamp}.sqlite"
    backup_path = os.path.join(BACKUP_DIR, backup_file)
    shutil.copy2(DATABASE_PATH, backup_path)
```

### 7.3 Proceso de Instalación

#### 7.3.1 Requisitos del Sistema

```
Python >= 3.8
pip >= 21.0
```

#### 7.3.2 Dependencias Python

```txt
Flask>=2.0.0
reportlab>=3.6.0
python-dateutil>=2.8.0
```

#### 7.3.3 Instalación Paso a Paso

1. **Clonar/Descargar el Proyecto**:
   ```bash
   # Descomprimir archivos en directorio deseado
   cd C:\Users\JOSE\Documents\Negocio-Prestamos
   ```

2. **Crear Entorno Virtual**:
   ```bash
   python -m venv venv
   ```

3. **Activar Entorno Virtual**:
   ```bash
   # Windows
   venv\Scripts\activate
   
   # Linux/Mac
   source venv/bin/activate
   ```

4. **Instalar Dependencias**:
   ```bash
   pip install Flask reportlab python-dateutil
   ```

5. **Configurar Variables de Entorno** (opcional):
   ```bash
   # Windows
   set FLASK_ENV=development
   set DEBUG=True
   
   # Linux/Mac
   export FLASK_ENV=development
   export DEBUG=True
   ```

6. **Inicializar Base de Datos**:
   ```bash
   python -c "from db import crear_base_datos; crear_base_datos()"
   ```

7. **Ejecutar Aplicación**:
   ```bash
   python app.py
   ```

### 7.4 Configuración de Producción

#### 7.4.1 Servidor Web

Para producción, se recomienda usar un servidor WSGI como Gunicorn:

```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:8000 app:app
```

#### 7.4.2 Variables de Entorno de Producción

```bash
export FLASK_ENV=production
export DEBUG=False
export SECRET_KEY=tu_clave_muy_segura_y_aleatoria
export DATABASE_PATH=/var/lib/prestamos/database.sqlite
export BACKUP_DIR=/var/backups/prestamos
```

#### 7.4.3 Proxy Reverso (Nginx)

```nginx
server {
    listen 80;
    server_name tu-dominio.com;
    
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
    
    location /static {
        alias /ruta/a/tu/app/static;
    }
}
```

#### 7.4.4 Seguridad

1. **HTTPS**: Configurar certificado SSL
2. **Firewall**: Permitir solo puertos necesarios
3. **Respaldos**: Configurar respaldos automáticos regulares
4. **Monitoreo**: Implementar logging y monitoreo

---

## 8. CASOS DE USO COMUNES

### 8.1 Caso de Uso 1: Crear Préstamo Simple

#### 8.1.1 Escenario
Un cliente solicita un préstamo de $100,000 a 3% mensual, para pagar en una sola cuota en 30 días.

#### 8.1.2 Pasos del Sistema

1. **Acceder a Nuevo Préstamo**:
   - Ir a `/nuevo`
   - Completar formulario:
     ```
     Nombre del Cliente: Juan Pérez
     Monto: 100000
     Interés Mensual: 3
     Cuotas: 1
     Frecuencia: mensual
     Observaciones: Préstamo para capital de trabajo
     ```

2. **Validación del Sistema**:
   ```python
   # En app.py - ruta /nuevo
   def validar_prestamo():
       if monto <= 0:
           return "El monto debe ser mayor que cero"
       if interes < 0:
           return "El interés no puede ser negativo"
       # ... más validaciones
   ```

3. **Registro en Base de Datos**:
   ```python
   prestamo_id = registrar_prestamo(
       nombre_cliente="Juan Pérez",
       monto=100000.0,
       interes=3.0,
       fecha="2025-08-21",
       observaciones="Préstamo para capital de trabajo",
       cuotas=1,
       frecuencia_pago="mensual"
   )
   ```

4. **Cálculos Automáticos**:
   - Fecha de vencimiento: 2025-09-20 (30 días después)
   - Interés esperado: $3,000 (100,000 × 3%)
   - Total a pagar: $103,000

#### 8.1.3 Resultado Esperado
- Préstamo creado con ID único
- Cliente registrado/actualizado en sistema
- Log de auditoría generado
- Alerta de vencimiento programada

### 8.2 Caso de Uso 2: Registrar Abono Parcial

#### 8.2.1 Escenario
El cliente Juan Pérez abona $50,000 hacia su préstamo antes del vencimiento.

#### 8.2.2 Estado Antes del Abono
```python
saldo_detallado = {
    'capital_pendiente': 100000.0,
    'interes_corriente': 2000.0,  # 20 días transcurridos
    'interes_mora': 0.0,
    'total_pendiente': 102000.0
}
```

#### 8.2.3 Pasos del Sistema

1. **Acceder a Registro de Abono**:
   - Ir a `/abonar`
   - Seleccionar préstamo de Juan Pérez
   - Ingresar monto: $50,000

2. **Distribución Automática**:
   ```python
   distribucion = _distribuir_abono_cuotas(
       monto_abono=50000.0,
       saldo_capital=100000.0,
       interes_corriente=2000.0,
       interes_mora=0.0
   )
   # Resultado:
   # {'mora': 0.0, 'interes': 2000.0, 'capital': 48000.0}
   ```

3. **Registro en Base de Datos**:
   ```python
   registrar_abono(
       prestamo_id=1,
       monto=50000.0,
       fecha="2025-08-21",
       observaciones="Abono parcial",
       distribucion_detalle=json.dumps(distribucion)
   )
   ```

#### 8.2.4 Estado Después del Abono
```python
nuevo_saldo = {
    'capital_pendiente': 52000.0,   # 100,000 - 48,000
    'interes_corriente': 0.0,       # 2,000 - 2,000
    'interes_mora': 0.0,
    'total_pendiente': 52000.0
}
```

### 8.3 Caso de Uso 3: Préstamo con Múltiples Cuotas

#### 8.3.1 Escenario
Cliente María García solicita $200,000 a 2.5% mensual, para pagar en 6 cuotas mensuales.

#### 8.3.2 Configuración del Préstamo
```python
prestamo_config = {
    'nombre_cliente': 'María García',
    'monto': 200000.0,
    'interes': 2.5,
    'cuotas': 6,
    'frecuencia_pago': 'mensual',
    'fecha_inicio': '2025-08-21'
}
```

#### 8.3.3 Proyección de Cuotas
```python
proyeccion = proyectar_cuotas(prestamo_id)
# Resultado:
[
    {'numero': 1, 'fecha': '2025-09-21', 'monto': 33333.33, 'estado': 'pendiente'},
    {'numero': 2, 'fecha': '2025-10-21', 'monto': 33333.33, 'estado': 'pendiente'},
    {'numero': 3, 'fecha': '2025-11-21', 'monto': 33333.33, 'estado': 'pendiente'},
    {'numero': 4, 'fecha': '2025-12-21', 'monto': 33333.33, 'estado': 'pendiente'},
    {'numero': 5, 'fecha': '2026-01-21', 'monto': 33333.33, 'estado': 'pendiente'},
    {'numero': 6, 'fecha': '2026-02-21', 'monto': 33333.35, 'estado': 'pendiente'}
]
```

#### 8.3.4 Cálculo de Intereses por Período
```python
# Mes 1: Interés sobre $200,000
interes_mes_1 = 200000 * 0.025 = 5000

# Mes 2: Interés sobre saldo restante después del primer pago
# Si se pagó cuota completa: saldo = 200,000 - 33,333.33 = 166,666.67
interes_mes_2 = 166666.67 * 0.025 = 4166.67

# Y así sucesivamente...
```

### 8.4 Caso de Uso 4: Manejo de Mora

#### 8.4.1 Escenario
El préstamo de Juan Pérez vence el 2025-09-20 pero no realiza el pago. Hoy es 2025-10-05 (15 días de mora).

#### 8.4.2 Cálculo de Mora
```python
# Estado del préstamo al vencimiento
estado_vencimiento = {
    'capital_pendiente': 100000.0,
    'interes_corriente': 3000.0,
    'fecha_vencimiento': '2025-09-20'
}

# Cálculo de mora (tasa por defecto: 10% mensual)
dias_mora = 15
capital_en_mora = 103000.0  # Capital + interés vencido
tasa_mora_mensual = 10.0
interes_mora = 103000 * 0.10 * (15/30) = 5150.0
```

#### 8.4.3 Estado Actual del Préstamo
```python
saldo_actual = {
    'capital_pendiente': 100000.0,
    'interes_corriente': 3000.0,
    'interes_mora': 5150.0,
    'total_pendiente': 108150.0,
    'dias_mora': 15
}
```

#### 8.4.4 Clasificación de Riesgo
```python
nivel_riesgo = calcular_nivel_riesgo(prestamo_id)
# Resultado: ("MEDIO", 45.0, "15 días de atraso, mora del 4.8%")
```

### 8.5 Caso de Uso 5: Consolidación de Préstamos

#### 8.5.1 Escenario
Cliente Pedro López tiene 3 préstamos activos y desea consolidarlos:

```python
prestamos_activos = [
    {'id': 1, 'capital': 50000, 'interes': 1500, 'mora': 0, 'tasa': 3.0},
    {'id': 2, 'capital': 30000, 'interes': 600, 'mora': 500, 'tasa': 2.5},
    {'id': 3, 'capital': 20000, 'interes': 400, 'mora': 0, 'tasa': 3.5}
]
```

#### 8.5.2 Cálculo de Consolidación
```python
propuesta = calcular_consolidacion_propuesta([1, 2, 3])

# Resultado:
{
    'total_capital': 100000.0,      # 50,000 + 30,000 + 20,000
    'total_intereses': 2500.0,      # 1,500 + 600 + 400
    'total_mora': 500.0,            # 0 + 500 + 0
    'nuevo_monto': 103000.0,        # Total a consolidar
    'nueva_tasa': 2.83,             # Promedio ponderado
    'sugerencia_cuotas': 6,         # Basado en monto
    'fecha_vencimiento': '2026-02-21'
}
```

#### 8.5.3 Ejecución de la Consolidación
```python
resultado = ejecutar_consolidacion(
    prestamos_ids=[1, 2, 3],
    nuevo_monto=103000.0,
    nueva_tasa=2.8,
    nuevas_cuotas=6,
    nueva_frecuencia='mensual'
)
```

#### 8.5.4 Resultado Final
- 3 préstamos originales cerrados con abonos totales
- 1 nuevo préstamo por $103,000 a 2.8% en 6 cuotas
- Registro de consolidación para auditoría
- Historial mantenido para referencia

### 8.6 Caso de Uso 6: Análisis de Flujo de Caja

#### 8.6.1 Escenario
El negocio quiere analizar su capacidad para otorgar un préstamo de $500,000 el próximo mes.

#### 8.6.2 Estado Actual
```python
saldo_actual = obtener_saldo_real_actual()
# Resultado: 250000.0  (saldo actual en caja)
```

#### 8.6.3 Proyección de Ingresos (30 días)
```python
ingresos_proyectados = proyectar_ingresos_prestamos(
    fecha_inicio=date.today(),
    fecha_fin=date.today() + timedelta(days=30)
)

# Resultado esperado:
total_ingresos = 180000.0  # Pagos esperados en 30 días
```

#### 8.6.4 Análisis de Capacidad
```python
analisis = analizar_capacidad_prestamo(
    monto_solicitado=500000.0,
    fecha_entrega='2025-09-21'
)

# Resultado:
{
    'factible': False,
    'saldo_despues': -70000.0,     # 250,000 + 180,000 - 500,000
    'nivel_riesgo': 'ALTO',
    'recomendacion': 'Esperar ingresos adicionales o reducir monto',
    'monto_maximo_recomendado': 430000.0,
    'fecha_factible': '2025-10-15'
}
```

---

## 9. GLOSARIO DE TÉRMINOS

### 9.1 Términos Financieros

**Abono**: Pago realizado hacia un préstamo, que puede ser parcial o total.

**Capital**: Monto principal del préstamo, sin incluir intereses.

**Consolidación**: Proceso de unificar múltiples préstamos en uno solo con nuevos términos.

**Condonación**: Perdón parcial o total de intereses (corrientes o de mora) por decisión del prestamista.

**Cuota**: Cada uno de los pagos periódicos en un préstamo de múltiples cuotas.

**Frecuencia de Pago**: Periodicidad establecida para los pagos (mensual, quincenal, cada 20 días).

**Interés Corriente**: Interés calculado sobre el capital pendiente según la tasa acordada.

**Interés de Mora**: Penalización aplicada sobre capital vencido no pagado.

**Liquidación**: Pago total que salda completamente un préstamo.

**Mora**: Estado de un préstamo cuando ha vencido y no ha sido pagado.

**Préstamo de Cuota Única**: Préstamo que se paga en una sola exhibición al vencimiento.

**Préstamo de Múltiples Cuotas**: Préstamo dividido en varios pagos periódicos.

**Saldo Pendiente**: Monto total que resta por pagar, incluyendo capital, intereses y mora.

**Scoring Crediticio**: Calificación numérica (0-1000) que evalúa la confiabilidad de un cliente.

**Tasa de Interés**: Porcentaje que se aplica al capital para calcular los intereses.

### 9.2 Términos Técnicos

**API**: Interfaz de Programación de Aplicaciones, conjunto de rutas que permiten interactuar con el sistema.

**Context Manager**: Patrón de Python que garantiza la gestión correcta de recursos (conexiones de BD).

**CRUD**: Create, Read, Update, Delete - operaciones básicas de base de datos.

**Flask**: Framework web de Python utilizado para construir la aplicación.

**Migración**: Script que modifica la estructura de la base de datos de forma controlada.

**ORM**: Object-Relational Mapping, aunque este sistema usa SQL directo.

**Query**: Consulta a la base de datos.

**SQLite**: Sistema de gestión de base de datos utilizado por la aplicación.

**Template**: Plantilla HTML con lógica de presentación usando Jinja2.

**Transaction**: Conjunto de operaciones de base de datos que se ejecutan como una unidad atómica.

### 9.3 Términos del Sistema

**Dashboard**: Panel principal con métricas y estadísticas del negocio.

**Distribución de Abono**: Algoritmo que asigna un pago a mora, interés corriente y capital según prioridades.

**Flujo de Caja**: Análisis de entradas y salidas de dinero proyectadas en el tiempo.

**Log de Auditoría**: Registro de todas las acciones realizadas en el sistema para trazabilidad.

**Panel de Riesgo**: Interfaz para monitorear y analizar riesgos crediticios.

**Proyección de Cuotas**: Cálculo de fechas y montos futuros de pago.

**Simulador**: Herramienta para calcular escenarios de préstamos antes de crearlos.

---

## 10. APÉNDICES

### 10.1 Diagrama de Flujo: Registro de Abono

```
Inicio
  │
  ├── Seleccionar Préstamo
  │   ├── ¿Préstamo Existe?
  │   │   ├── No → Error: Préstamo no encontrado
  │   │   └── Sí → Continuar
  │
  ├── Ingresar Monto del Abono
  │   ├── ¿Monto > 0?
  │   │   ├── No → Error: Monto inválido
  │   │   └── Sí → Continuar
  │
  ├── Obtener Saldo Detallado
  │   ├── Capital Pendiente
  │   ├── Interés Corriente
  │   ├── Interés de Mora
  │   └── Condonaciones
  │
  ├── Distribuir Abono
  │   ├── Aplicar a Mora (Prioridad 1)
  │   ├── Aplicar a Interés (Prioridad 2)
  │   └── Aplicar a Capital (Prioridad 3)
  │
  ├── Registrar en Base de Datos
  │   ├── Tabla: abonos
  │   ├── Incluir distribución detallada
  │   └── Generar log de auditoría
  │
  ├── Actualizar Métricas
  │   ├── Invalidar cachés
  │   ├── Recalcular saldos
  │   └── Actualizar scoring cliente
  │
  └── Fin → Mostrar confirmación
```

### 10.2 Diagrama de Flujo: Cálculo de Intereses

```
Inicio: Calcular Intereses
  │
  ├── Obtener Datos del Préstamo
  │   ├── Monto, Tasa, Fecha Inicio
  │   ├── Cuotas, Frecuencia
  │   └── Abonos Realizados
  │
  ├── ¿Tipo de Préstamo?
  │   ├── Cuota Única
  │   │   ├── Calcular días transcurridos
  │   │   ├── Interés = Monto × Tasa × (Días/30)
  │   │   └── Descontar abonos a interés
  │   │
  │   └── Múltiples Cuotas
  │       ├── Por cada período:
  │       │   ├── Calcular saldo en el período
  │       │   ├── Aplicar tasa ajustada por frecuencia
  │       │   └── Acumular interés del período
  │       └── Descontar abonos a interés
  │
  ├── Aplicar Condonaciones
  │   └── Interés Efectivo = Interés Calculado - Condonación
  │
  └── Fin → Retornar Interés Corriente
```

### 10.3 Diagrama de Flujo: Análisis de Riesgo

```
Inicio: Evaluar Riesgo del Préstamo
  │
  ├── Calcular Factor de Atraso (Peso: 40%)
  │   ├── Días de mora = 0 → Peso = 0
  │   ├── Días de mora ≤ 15 → Peso = 30
  │   ├── Días de mora ≤ 30 → Peso = 50
  │   └── Días de mora > 30 → Peso = 80
  │
  ├── Calcular Factor de Mora (Peso: 35%)
  │   ├── % Mora = (Saldo Mora / Saldo Total) × 100
  │   └── Peso = min(% Mora × 2, 100)
  │
  ├── Calcular Factor Historial (Peso: 25%)
  │   ├── Obtener scoring del cliente
  │   └── Peso = (1000 - Scoring) / 10
  │
  ├── Calcular Puntuación Total
  │   └── Puntuación = (F_Atraso×0.4) + (F_Mora×0.35) + (F_Historial×0.25)
  │
  ├── Determinar Nivel de Riesgo
  │   ├── Puntuación ≤ 20 → BAJO
  │   ├── Puntuación ≤ 40 → MEDIO
  │   ├── Puntuación ≤ 60 → ALTO
  │   └── Puntuación > 60 → CRÍTICO
  │
  └── Fin → Retornar (Nivel, Puntuación, Razón)
```

### 10.4 Estructura de Datos: Saldo Detallado

```python
SaldoDetallado = {
    'capital_pendiente': float,      # Capital sin pagar
    'interes_corriente': float,      # Interés normal generado
    'interes_mora': float,           # Interés por mora
    'total_pendiente': float,        # Suma de todos los componentes
    'condonacion_mora': float,       # Mora condonada
    'condonacion_interes': float,    # Interés condonado
    'dias_mora': int,                # Días en mora
    'fecha_vencimiento': str,        # Fecha límite de pago
    'cuotas_pagadas': int,           # Cuotas completadas
    'cuotas_totales': int,           # Total de cuotas del préstamo
    'ultimo_abono_fecha': str,       # Fecha del último pago
    'ultimo_abono_monto': float      # Monto del último pago
}
```

### 10.5 Estructura de Datos: Distribución de Abono

```python
DistribucionAbono = {
    'monto_total': float,            # Monto total del abono
    'aplicado_mora': float,          # Cantidad aplicada a mora
    'aplicado_interes': float,       # Cantidad aplicada a interés corriente
    'aplicado_capital': float,       # Cantidad aplicada a capital
    'sobrante': float,               # Dinero no aplicado (edge case)
    'orden_aplicacion': List[str],   # ["mora", "interes", "capital"]
    'detalles': {
        'mora_pendiente_antes': float,
        'mora_pendiente_después': float,
        'interes_pendiente_antes': float,
        'interes_pendiente_después': float,
        'capital_pendiente_antes': float,
        'capital_pendiente_después': float
    }
}
```

### 10.6 Ejemplo de Código: Cálculo Completo de Saldo

```python
def ejemplo_calculo_saldo_completo(prestamo_id: int) -> Dict[str, Any]:
    """
    Ejemplo completo de cómo el sistema calcula el saldo de un préstamo.
    Demuestra la integración de todas las funciones principales.
    """
    
    # 1. Obtener datos básicos del préstamo
    with get_db_connection() as conn:
        prestamo = conn.execute(
            "SELECT * FROM prestamos WHERE id = ?", (prestamo_id,)
        ).fetchone()
    
    if not prestamo:
        return {'error': 'Préstamo no encontrado'}
    
    # 2. Calcular capital pendiente
    total_abonado_capital = conn.execute("""
        SELECT COALESCE(SUM(
            CASE 
                WHEN tipo = 'capital' THEN monto 
                ELSE COALESCE(monto_capital, 0) 
            END
        ), 0) as total
        FROM abonos WHERE prestamo_id = ?
    """, (prestamo_id,)).fetchone()['total']
    
    capital_pendiente = prestamo['monto'] - total_abonado_capital
    
    # 3. Calcular interés corriente
    interes_generado = _calcular_interes_corriente_universal(prestamo_id)
    total_abonado_interes = conn.execute("""
        SELECT COALESCE(SUM(
            CASE 
                WHEN tipo = 'interes' THEN monto 
                ELSE COALESCE(monto_interes, 0) 
            END
        ), 0) as total
        FROM abonos WHERE prestamo_id = ?
    """, (prestamo_id,)).fetchone()['total']
    
    interes_corriente = max(0, 
        interes_generado - 
        total_abonado_interes - 
        (prestamo.get('condonacion_interes', 0) or 0)
    )
    
    # 4. Calcular interés de mora
    mora_generada = calcular_interes_mora(prestamo_id)
    interes_mora = max(0, 
        mora_generada - 
        (prestamo.get('condonacion_mora', 0) or 0)
    )
    
    # 5. Calcular métricas adicionales
    dias_mora = calcular_dias_mora(prestamo_id)
    cuotas_pagadas, _, _ = calcular_cuotas_pagadas(prestamo_id)
    
    # 6. Ensamblar resultado completo
    return {
        'prestamo_id': prestamo_id,
        'cliente': prestamo['nombre_cliente'],
        'monto_original': prestamo['monto'],
        'tasa_interes': prestamo['interes'],
        'cuotas_totales': prestamo['cuotas'],
        'frecuencia': prestamo['frecuencia_pago'],
        
        'capital_pendiente': capital_pendiente,
        'interes_corriente': interes_corriente,
        'interes_mora': interes_mora,
        'total_pendiente': capital_pendiente + interes_corriente + interes_mora,
        
        'dias_mora': dias_mora,
        'cuotas_pagadas': cuotas_pagadas,
        'cuotas_restantes': prestamo['cuotas'] - cuotas_pagadas,
        
        'esta_vencido': dias_mora > 0,
        'esta_saldado': (capital_pendiente + interes_corriente + interes_mora) <= 0.01,
        
        'fecha_calculo': date.today().isoformat(),
        'interes_generado_bruto': interes_generado,
        'mora_generada_bruta': mora_generada,
        'condonacion_interes': prestamo.get('condonacion_interes', 0) or 0,
        'condonacion_mora': prestamo.get('condonacion_mora', 0) or 0
    }
```

### 10.7 Referencias Técnicas

#### 10.7.1 Documentación de Flask
- [Flask Documentation](https://flask.palletsprojects.com/)
- [Jinja2 Templates](https://jinja.palletsprojects.com/)

#### 10.7.2 Documentación de SQLite
- [SQLite Documentation](https://www.sqlite.org/docs.html)
- [Python sqlite3 module](https://docs.python.org/3/library/sqlite3.html)

#### 10.7.3 Documentación de ReportLab
- [ReportLab User Guide](https://www.reportlab.com/docs/reportlab-userguide.pdf)

#### 10.7.4 Recursos de Python
- [Python datetime module](https://docs.python.org/3/library/datetime.html)
- [Python dateutil library](https://dateutil.readthedocs.io/)

---

## CONCLUSIÓN

Este sistema de gestión de préstamos representa una solución completa y robusta para operaciones de microcrédito, implementando desde funcionalidades básicas hasta análisis financieros avanzados. La arquitectura modular, el sistema de migraciones automáticas y la documentación completa facilitan tanto el mantenimiento como la extensión del sistema.

**Características destacadas**:
- 142 funciones de base de datos optimizadas
- Sistema de distribución automática de abonos
- Análisis de riesgo crediticio integrado
- Proyecciones de flujo de caja
- Consolidación de préstamos
- Auditoría completa de operaciones

**Fortalezas del sistema**:
- Cálculos financieros precisos y auditables
- Interfaz intuitiva y responsive
- Escalabilidad mediante SQLite
- Respaldos automáticos
- Trazabilidad completa de operaciones

Este documento técnico proporciona toda la información necesaria para desarrolladores, auditores y stakeholders que necesiten entender, mantener o extender el sistema.

---

*Documento generado el 21 de agosto de 2025*  
*Sistema de Gestión de Préstamos v1.0*  
*Total de líneas de código analizadas: 12,000+*  
*Total de funciones documentadas: 142*