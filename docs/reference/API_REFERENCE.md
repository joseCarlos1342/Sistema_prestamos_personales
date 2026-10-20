# 📋 Referencia de API - Sistema de Gestión de Préstamos

## 📑 Tabla de Contenidos

- [Introducción](#-introducción)
- [Autenticación](#-autenticación)
- [Estructura de Respuestas](#-estructura-de-respuestas)
- [Códigos de Estado HTTP](#-códigos-de-estado-http)
- [Rate Limiting](#-rate-limiting)
- [Endpoints de Autenticación](#-endpoints-de-autenticación)
- [Endpoints de Préstamos](#-endpoints-de-préstamos)
- [Endpoints de Clientes](#-endpoints-de-clientes)
- [Endpoints de Dashboard](#-endpoints-de-dashboard)
- [Endpoints de Administración](#-endpoints-de-administración)
- [Endpoints de Seguridad](#-endpoints-de-seguridad)
- [API REST (JSON)](#-api-rest-json)
- [Webhooks](#-webhooks)
- [SDKs y Ejemplos](#-sdks-y-ejemplos)

## 🚀 Introducción

El Sistema de Gestión de Préstamos ofrece tanto una interfaz web completa como endpoints de API para integración programática. La API está diseñada siguiendo principios RESTful con soporte para operaciones CRUD completas.

### Características de la API

- **🔐 Autenticación basada en sesiones** con soporte para tokens
- **📊 Respuestas JSON estructuradas** para endpoints API
- **⚡ Rate limiting configurable** por endpoint y usuario
- **🔒 Validación automática de CSRF** en formularios
- **📝 Logging completo** de todas las operaciones
- **🚨 Monitoreo de seguridad** integrado

### URL Base

```
Desarrollo: http://localhost:5000
Producción: https://tu-dominio.com
```

### Versioning

La API actual es **v1** (implícita). Futuras versiones incluirán versionado explícito:
```
/api/v2/loans
```

## 🔐 Autenticación

### Autenticación Web (Sesiones)

Para la interfaz web, la autenticación utiliza sesiones de Flask con cookies seguras:

```http
POST /login HTTP/1.1
Content-Type: application/x-www-form-urlencoded

username=admin&password=yourpassword&remember=on
```

**Respuesta exitosa:**
```http
HTTP/1.1 302 Found
Location: /
Set-Cookie: session=...; HttpOnly; Secure; SameSite=Lax
```

### Autenticación API (Tokens)

Para integraciones programáticas, usar autenticación basada en tokens:

```http
POST /api/auth/login HTTP/1.1
Content-Type: application/json

{
    "username": "admin",
    "password": "yourpassword"
}
```

**Respuesta:**
```json
{
    "status": "success",
    "data": {
        "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
        "token_type": "Bearer",
        "expires_in": 3600,
        "refresh_token": "8f2ae0c4e9f1..."
    }
}
```

**Uso del token:**
```http
GET /api/loans HTTP/1.1
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

### Renovación de Tokens

```http
POST /api/auth/refresh HTTP/1.1
Content-Type: application/json

{
    "refresh_token": "8f2ae0c4e9f1..."
}
```

## 📊 Estructura de Respuestas

### Respuesta Exitosa

```json
{
    "status": "success",
    "data": {
        "id": 123,
        "amount": 10000.00,
        "client_name": "Juan Pérez"
    },
    "message": "Operación completada exitosamente",
    "timestamp": "2024-12-15T10:30:00Z",
    "request_id": "req_123456789"
}
```

### Respuesta de Error

```json
{
    "status": "error",
    "error_code": "VALIDATION_ERROR",
    "message": "Datos inválidos proporcionados",
    "details": {
        "amount": ["El monto debe ser mayor a 0"],
        "client_name": ["El nombre del cliente es requerido"]
    },
    "timestamp": "2024-12-15T10:30:00Z",
    "request_id": "req_123456789"
}
```

### Respuesta Paginada

```json
{
    "status": "success",
    "data": [...],
    "pagination": {
        "page": 1,
        "per_page": 20,
        "total": 150,
        "pages": 8,
        "has_next": true,
        "has_prev": false
    },
    "links": {
        "first": "/api/loans?page=1",
        "last": "/api/loans?page=8",
        "next": "/api/loans?page=2",
        "prev": null
    }
}
```

## 🚨 Códigos de Estado HTTP

| Código | Significado | Uso |
|--------|-------------|-----|
| **200** | OK | Operación exitosa |
| **201** | Created | Recurso creado exitosamente |
| **204** | No Content | Operación exitosa sin contenido |
| **400** | Bad Request | Error de validación en la solicitud |
| **401** | Unauthorized | No autenticado o token inválido |
| **403** | Forbidden | Acceso denegado por permisos |
| **404** | Not Found | Recurso no encontrado |
| **409** | Conflict | Conflicto con estado actual del recurso |
| **422** | Unprocessable Entity | Error de lógica de negocio |
| **429** | Too Many Requests | Rate limit excedido |
| **500** | Internal Server Error | Error interno del servidor |

## ⚡ Rate Limiting

### Límites por Endpoint

| Endpoint | Límite | Ventana |
|----------|--------|---------|
| `/login` | 8 requests | 15 minutos |
| `/api/*` | 1000 requests | 1 hora |
| `/admin/*` | 50 requests | 1 hora |
| `/security/*` | 20 requests | 1 hora |
| Formularios | 100 requests | 1 hora |

### Headers de Rate Limiting

```http
X-RateLimit-Limit: 1000
X-RateLimit-Remaining: 999
X-RateLimit-Reset: 1640995200
X-RateLimit-RetryAfter: 3600
```

### Respuesta de Rate Limit Excedido

```json
{
    "status": "error",
    "error_code": "RATE_LIMIT_EXCEEDED",
    "message": "Too many requests. Try again later.",
    "retry_after": 3600,
    "timestamp": "2024-12-15T10:30:00Z"
}
```

## 🔑 Endpoints de Autenticación

### POST /login
Iniciar sesión en la aplicación web.

**Parámetros:**
- `username` (string, required): Nombre de usuario
- `password` (string, required): Contraseña
- `remember` (string, optional): "on" para sesión extendida

**Ejemplo:**
```http
POST /login HTTP/1.1
Content-Type: application/x-www-form-urlencoded

username=admin&password=55118189&remember=on
```

**Respuesta exitosa:**
```http
HTTP/1.1 302 Found
Location: /
```

### GET /logout
Cerrar sesión actual.

```http
GET /logout HTTP/1.1
```

**Respuesta:**
```http
HTTP/1.1 302 Found
Location: /login
```

### GET,POST /initial-setup
Configuración inicial del sistema (solo primera vez).

**Parámetros POST:**
- `username` (string, required): Nombre de usuario administrador
- `password` (string, required): Contraseña segura
- `password_confirm` (string, required): Confirmación de contraseña

### GET,POST /setup_security
Configurar preguntas de seguridad adicionales.

**Parámetros POST:**
- `pregunta_seguridad` (string, required): Pregunta de seguridad personalizada
- `respuesta_seguridad` (string, required): Respuesta a la pregunta

### GET,POST /forgot_password
Recuperación de contraseña mediante preguntas de seguridad.

**Parámetros POST:**
- `username` (string, required): Nombre de usuario
- `respuesta_seguridad` (string, required): Respuesta a pregunta de seguridad
- `nueva_password` (string, required): Nueva contraseña
- `confirmar_password` (string, required): Confirmación de contraseña

## 💰 Endpoints de Préstamos

### GET /
Página principal con listado de préstamos.

**Query Parameters:**
- `page` (int, optional): Número de página (default: 1)
- `search` (string, optional): Búsqueda por nombre de cliente
- `estado` (string, optional): Filtrar por estado (activo, pagado, mora)
- `sort` (string, optional): Ordenar por campo (fecha, monto, cliente)

**Ejemplo:**
```http
GET /?page=2&search=juan&estado=activo&sort=fecha HTTP/1.1
```

### GET,POST /nuevo
Crear nuevo préstamo.

**Parámetros POST:**
- `nombre` (string, required): Nombre del cliente
- `monto` (float, required): Monto del préstamo
- `interes` (float, required): Tasa de interés anual
- `fecha` (date, required): Fecha de inicio (YYYY-MM-DD)
- `cuotas` (int, optional): Número de cuotas
- `frecuencia_pago` (string, optional): mensual, quincenal, semanal
- `notas` (string, optional): Observaciones adicionales

**Ejemplo:**
```http
POST /nuevo HTTP/1.1
Content-Type: application/x-www-form-urlencoded

nombre=Juan Perez&monto=10000&interes=18&fecha=2024-01-15&cuotas=12&frecuencia_pago=mensual
```

**Respuesta exitosa:**
```http
HTTP/1.1 302 Found
Location: /historial/123
```

### GET,POST /editar/{prestamo_id}
Editar préstamo existente.

**Path Parameters:**
- `prestamo_id` (int, required): ID del préstamo

**Parámetros POST:** (mismos que `/nuevo`)

### POST /eliminar/{prestamo_id}
Eliminar físicamente un préstamo activo que no tenga abonos ni relaciones
financieras. Los préstamos con historial deben anularse.

**Path Parameters:**
- `prestamo_id` (int, required): ID del préstamo

**Respuesta:**
```http
HTTP/1.1 302 Found
Location: /
```

### POST /anular/{prestamo_id}
Anular un préstamo activo conservando sus abonos, riesgo y trazabilidad.

**Path Parameters:**
- `prestamo_id` (int, required): ID del préstamo

**Parámetros POST:**
- `motivo` (string, required): Razón de la anulación

Requiere sesión autenticada, token CSRF y permiso `delete_loan`. El motivo se
limita a 200 caracteres. La operación es transaccional: si no puede registrarse
la auditoría, se revierte el cambio de estado.

### GET,POST /abonar
Registrar pago/abono.

**Parámetros POST:**
- `prestamo_id` (int, required): ID del préstamo
- `monto` (float, required): Monto del abono
- `fecha_abono` (date, required): Fecha del pago
- `tipo_abono` (string, optional): capital, intereses, mixto
- `notas` (string, optional): Observaciones

### GET /historial/{prestamo_id}
Ver historial detallado de un préstamo.

**Path Parameters:**
- `prestamo_id` (int, required): ID del préstamo

**Respuesta:** Página HTML con:
- Detalles del préstamo
- Historial de abonos
- Cronograma de pagos
- Opciones de condonación

### POST /eliminar_abono/{abono_id}/{prestamo_id}
Eliminar abono específico.

**Path Parameters:**
- `abono_id` (int, required): ID del abono
- `prestamo_id` (int, required): ID del préstamo

### POST /condonar_interes_corriente/{prestamo_id}
Condonar intereses corrientes.

**Path Parameters:**
- `prestamo_id` (int, required): ID del préstamo

**Parámetros POST:**
- `motivo` (string, required): Motivo de la condonación

### POST /eliminar_condonacion_corriente/{prestamo_id}
Revertir condonación de intereses.

## 👥 Endpoints de Clientes

### GET /clientes
Listado avanzado de clientes con métricas.

**Query Parameters:**
- `sort` (string, optional): nombre, riesgo, rentabilidad
- `filter` (string, optional): activos, morosos, pagados

### GET /cliente/{nombre}
Vista básica del cliente.

**Path Parameters:**
- `nombre` (string, required): Nombre del cliente (URL encoded)

### GET /cliente/{nombre}/detalle
Vista detallada avanzada del cliente.

**Path Parameters:**
- `nombre` (string, required): Nombre del cliente

**Respuesta:** Página con:
- Perfil completo del cliente
- Análisis de riesgo
- Historial de préstamos
- Rentabilidad
- Recomendaciones

### POST /cliente/{nombre}/actualizar_puntaje
Recalcular puntaje de riesgo del cliente.

**Path Parameters:**
- `nombre` (string, required): Nombre del cliente

### POST /registrar_abono
Endpoint para registro rápido de abonos.

**Parámetros POST:**
- `prestamo_id` (int, required): ID del préstamo
- `monto` (float, required): Monto del abono

### POST /clientes/actualizar_todos
Recalcular puntajes de riesgo para todos los clientes.

## 📊 Endpoints de Dashboard

### GET,POST /dashboard_unificado
Dashboard principal con métricas completas.

**Query Parameters:**
- `periodo` (string, optional): mes, trimestre, año
- `refresh` (bool, optional): Forzar recálculo de métricas

**Features:**
- Métricas financieras en tiempo real
- Gráficos interactivos
- Alertas de vencimiento
- Análisis de cartera

### GET /calendario
Vista calendario de vencimientos.

**Query Parameters:**
- `month` (int, optional): Mes (1-12)
- `year` (int, optional): Año

### GET /alertas
Alertas de préstamos vencidos y próximos vencimientos.

**Respuesta:** Lista de alertas con:
- Préstamos vencidos
- Próximos vencimientos (configurable)
- Clientes en mora

### GET /historial_acciones
Historial de acciones del sistema.

**Query Parameters:**
- `page` (int, optional): Página
- `filter` (string, optional): Filtrar por tipo de acción
- `date_from` (date, optional): Fecha desde
- `date_to` (date, optional): Fecha hasta

### GET,POST /simulador
Simulador de préstamos con generación de PDF.

**Parámetros POST:**
- `monto` (float, required): Monto a simular
- `tasa_interes` (float, required): Tasa de interés anual
- `cuotas` (int, required): Número de cuotas
- `frecuencia` (string, required): Frecuencia de pago

### POST /exportar_simulacion_pdf
Generar PDF del cronograma de simulación.

**Parámetros POST:**
- Datos de la simulación (JSON)

## 🔄 Endpoints de Refinanciamiento

### GET /refinanciamiento
Página principal para gestión de refinanciamiento. Muestra clientes elegibles.

### GET /refinanciamiento/cliente/{nombre}
Ver deudas refinanciables de un cliente y su historial de refinanciamientos.

### POST /refinanciamiento/simular
Simular refinanciamiento para un préstamo específico.

**Request Body (JSON):**
- `prestamo_id` (int, required): ID del préstamo a refinanciar.
- `capital_adicional` (float, optional): Monto extra a desembolsar.
- `nueva_tasa` (float, required): Nueva tasa porcentual (ej: 18.5).
- `nuevas_cuotas` (int, optional): Nuevo número de cuotas.

### POST /refinanciamiento/ejecutar
Aplicar el refinanciamiento y crear el nuevo préstamo.

**Parámetros POST:**
- `prestamo_id`, `capital_adicional`, `nueva_tasa`, `nuevas_cuotas`, `nueva_frecuencia`, `observaciones`.

### GET /refinanciamiento/historial
Historial completo de operaciones de refinanciamiento.

### GET /refinanciamiento/detalle/{id}
Detalle técnico de una operación de refinanciamiento histórica.

### POST /refinanciamiento/deshacer/{id}
Revertir un refinanciamiento (solo si el nuevo préstamo no tiene abonos).

## 🔍 Endpoints de Análisis

### GET /panel_riesgo
Panel de análisis de riesgo crediticio.

**Features:**
- Distribución de riesgo por cliente
- Métricas de morosidad
- Análisis predictivo
- Recomendaciones de aprobación

### GET /consolidacion
Página principal de consolidación de deudas.

### GET /consolidacion/cliente/{nombre_cliente}
Ver préstamos consolidables de un cliente.

### POST /consolidacion/simular
Simular consolidación de préstamos.

**Parámetros POST:**
- `prestamos_ids` (array, required): IDs de préstamos a consolidar
- `nueva_tasa` (float, optional): Nueva tasa de interés
- `nuevo_plazo` (int, optional): Nuevo plazo en meses

### POST /consolidacion/ejecutar
Ejecutar consolidación de préstamos.

### GET /consolidacion/historial
Historial de consolidaciones realizadas.

### GET /consolidacion/detalle/{consolidacion_id}
Detalles de una consolidación específica.

### POST /consolidacion/deshacer/{consolidacion_id}
Revertir consolidación (si es posible).

## 💹 Endpoints de Flujo de Caja

### GET /flujo_caja
Página principal de gestión de flujo de caja.

### GET /flujo_caja/detallado
Vista detallada de proyecciones de flujo de caja.

### GET,POST /flujo_caja/movimiento
Gestión de movimientos proyectados.

**Parámetros POST:**
- `tipo` (string, required): ingreso, egreso
- `descripcion` (string, required): Descripción del movimiento
- `monto` (float, required): Monto proyectado
- `fecha_estimada` (date, required): Fecha estimada

### POST /flujo_caja/movimiento/{movimiento_id}/eliminar
Eliminar movimiento proyectado.

### GET,POST /flujo_caja/analizar_prestamo
Analizar capacidad de préstamo basada en liquidez.

### GET,POST /flujo_caja/configuracion
Configuración de parámetros de flujo de caja.

**Parámetros POST:**
- `objetivo_liquidez` (float, optional): Objetivo de liquidez mínima
- `dias_proyeccion` (int, optional): Días hacia adelante para proyectar

### GET /flujo_caja/alertas
Ver alertas de flujo de caja.

### POST /flujo_caja/alerta/{alerta_id}/marcar_leida
Marcar alerta como leída.

## 🔧 Endpoints de Administración

### GET /admin
Panel de administración principal.

**Requiere:** Permisos de administrador

**Features:**
- Estadísticas del sistema
- Gestión de usuarios
- Configuración global
- Herramientas de mantenimiento

### GET,POST /admin/change_password
Cambiar contraseña de administrador.

**Parámetros POST:**
- `current_password` (string, required): Contraseña actual
- `new_password` (string, required): Nueva contraseña
- `confirm_password` (string, required): Confirmación

### GET /admin/security_logs
Ver logs de seguridad del sistema.

**Query Parameters:**
- `page` (int, optional): Página
- `level` (string, optional): info, warning, error, critical
- `date_from` (date, optional): Fecha desde
- `date_to` (date, optional): Fecha hasta

### GET /admin/system_info
Información detallada del sistema.

**Respuesta:** JSON con:
- Información del servidor
- Estadísticas de base de datos
- Métricas de performance
- Estado de servicios

### GET /admin/active_sessions
Gestión de sesiones activas.

**Features:**
- Lista de sesiones activas
- Información de cada sesión
- Capacidad de cerrar sesiones

### GET /admin/security/recovery-key
Muestra el estado de la clave de recuperación del usuario.

### POST /admin/security/recovery-key/generate
Genera y guarda una nueva clave maestra de recuperación de 32 caracteres. Requiere contraseña actual.

### GET,POST /admin/security/reset-questions
Permite invalidar las preguntas de seguridad actuales para forzar su re-configuración. Requiere contraseña actual.

### POST /admin/logout_session/{session_token}
Cerrar sesión específica.

### POST /admin/logout_all_sessions
Cerrar todas las sesiones activas.

### GET /admin/session_details/{session_token}
Detalles de una sesión específica.

## 🛡️ Endpoints de Seguridad

### GET /security/backup
Panel de gestión de backups.

**Features:**
- Lista de backups disponibles
- Crear backup manual
- Restaurar desde backup
- Programar backups automáticos

### POST /security/backup/create
Crear backup manual del sistema.

**Parámetros POST:**
- `description` (string, optional): Descripción del backup
- `include_logs` (bool, optional): Incluir logs en el backup

### POST /security/backup/restore
Restaurar sistema desde backup.

**Parámetros POST:**
- `backup_filename` (string, required): Nombre del archivo de backup

### POST /security/backup/delete
Eliminar archivo de backup.

**Parámetros POST:**
- `backup_filename` (string, required): Nombre del archivo

### GET /security/audit
Panel de auditoría del sistema.

**Features:**
- Logs de auditoría completos
- Búsqueda avanzada
- Exportación de logs
- Análisis de patrones

### GET /security/audit/search
Búsqueda avanzada en logs de auditoría.

**Query Parameters:**
- `query` (string, optional): Término de búsqueda
- `user` (string, optional): Filtrar por usuario
- `action` (string, optional): Filtrar por acción
- `date_from` (date, optional): Fecha desde
- `date_to` (date, optional): Fecha hasta
- `ip` (string, optional): Filtrar por IP

### GET /security/audit/export
Exportar logs de auditoría.

**Query Parameters:**
- `format` (string, optional): csv, json, xlsx
- Mismos filtros que `/security/audit/search`

## 🔧 Endpoints de Sistema

### GET /health
Health check del sistema.

**Respuesta:**
```json
{
    "status": "healthy",
    "timestamp": "2024-12-15T10:30:00Z",
    "version": "2.0.0",
    "database": "connected",
    "uptime": 86400,
    "memory_usage": "45%",
    "active_sessions": 5
}
```

### GET /security-status
Estado de seguridad del sistema.

**Respuesta:**
```json
{
    "status": "secure",
    "last_security_scan": "2024-12-15T09:00:00Z",
    "active_threats": 0,
    "blocked_ips": 3,
    "failed_logins_24h": 12,
    "ssl_certificate_expiry": "2025-03-15T00:00:00Z"
}
```

### GET /manifest.json
Manifest de Progressive Web App.

### GET /sw.js
Service Worker para funcionalidad PWA offline.

### GET /offline
Página offline para PWA.

### GET /pwa-install-prompt
Prompt de instalación de PWA.

## 📡 API REST (JSON)

### GET /api/search/clients
Búsqueda de clientes por nombre.

**Query Parameters:**
- `q` (string, required): Término de búsqueda
- `limit` (int, optional): Límite de resultados (default: 10)

**Respuesta:**
```json
{
    "status": "success",
    "data": [
        {
            "id": 1,
            "nombre": "Juan Pérez",
            "documento": "12345678",
            "telefono": "555-1234"
        }
    ]
}
```

### GET /api/search/loans
Búsqueda de préstamos.

**Query Parameters:**
- `q` (string, required): Término de búsqueda
- `status` (string, optional): Estado del préstamo
- `limit` (int, optional): Límite de resultados

### GET /api/lazy/{data_type}
Carga perezosa de datos para performance.

**Path Parameters:**
- `data_type` (string, required): clients, loans, payments

**Query Parameters:**
- `offset` (int, optional): Offset para paginación
- `limit` (int, optional): Límite de resultados

### GET /api/dashboard-stats
Estadísticas del dashboard en formato JSON.

**Respuesta:**
```json
{
    "status": "success",
    "data": {
        "total_prestamos": 150,
        "monto_total": 1500000.00,
        "prestamos_activos": 120,
        "prestamos_mora": 15,
        "tasa_morosidad": 10.0,
        "ganancias_mes": 50000.00,
        "tendencia_mensual": [
            {"mes": "2024-01", "prestamos": 45, "monto": 450000},
            {"mes": "2024-02", "prestamos": 52, "monto": 520000}
        ]
    },
    "generated_at": "2024-12-15T10:30:00Z",
    "cache_expires": "2024-12-15T11:30:00Z"
}
```

### GET /api/cliente/{nombre}/tendencias
Tendencias financieras de un cliente.

**Path Parameters:**
- `nombre` (string, required): Nombre del cliente

**Query Parameters:**
- `period` (string, optional): 3m, 6m, 1y (default: 6m)

**Respuesta:**
```json
{
    "status": "success",
    "data": {
        "cliente": "Juan Pérez",
        "score_riesgo": 750,
        "tendencia_pagos": [
            {"fecha": "2024-01-15", "puntualidad": 1.0, "monto": 1000},
            {"fecha": "2024-02-15", "puntualidad": 0.8, "monto": 1000}
        ],
        "rentabilidad_total": 15000.00,
        "prestamos_activos": 2,
        "historial_completo": true
    }
}
```

### GET /api/flujo_caja/datos
Datos de flujo de caja para gráficos.

**Query Parameters:**
- `months` (int, optional): Meses hacia adelante (default: 12)

### GET /api/flujo_caja/objetivo
Análisis de objetivo de liquidez.

**Respuesta:**
```json
{
    "status": "success",
    "data": {
        "objetivo_actual": 100000.00,
        "liquidez_proyectada": 85000.00,
        "deficit_esperado": 15000.00,
        "fecha_deficit": "2024-03-15",
        "recomendaciones": [
            "Reducir préstamos nuevos en Marzo",
            "Intensificar cobranza de morosos"
        ]
    }
}
```

## 📤 Endpoints de Importación/Exportación

### POST /importar
Importar datos desde archivos CSV/Excel.

**Parámetros:**
- `file` (file, required): Archivo CSV o Excel
- `type` (string, required): loans, clients, payments
- `validate_only` (bool, optional): Solo validar sin importar

**Respuesta:**
```json
{
    "status": "success",
    "data": {
        "imported_records": 150,
        "failed_records": 5,
        "errors": [
            {"row": 10, "error": "Monto inválido"},
            {"row": 25, "error": "Cliente no encontrado"}
        ]
    },
    "import_summary": {
        "total_rows": 155,
        "success_rate": 96.7,
        "processing_time": "2.3s"
    }
}
```

### POST /share
Endpoint de compartición PWA.

**Parámetros:**
- `title` (string, optional): Título compartido
- `text` (string, optional): Texto compartido
- `url` (string, optional): URL compartida
- `files` (files, optional): Archivos compartidos

## 🎣 Webhooks

### Configuración de Webhooks

Para recibir notificaciones de eventos del sistema, configura webhooks en el archivo de configuración:

```python
# config.py
WEBHOOKS = {
    'loan_created': 'https://tu-sistema.com/webhook/loan-created',
    'payment_received': 'https://tu-sistema.com/webhook/payment',
    'loan_overdue': 'https://tu-sistema.com/webhook/overdue'
}
```

### Eventos Disponibles

#### loan_created
Se dispara cuando se crea un nuevo préstamo.

**Payload:**
```json
{
    "event": "loan_created",
    "timestamp": "2024-12-15T10:30:00Z",
    "data": {
        "loan_id": 123,
        "client_name": "Juan Pérez",
        "amount": 10000.00,
        "interest_rate": 18.0,
        "created_by": "admin"
    }
}
```

#### payment_received
Se dispara cuando se registra un pago.

**Payload:**
```json
{
    "event": "payment_received",
    "timestamp": "2024-12-15T10:30:00Z",
    "data": {
        "payment_id": 456,
        "loan_id": 123,
        "amount": 1000.00,
        "payment_date": "2024-12-15",
        "remaining_balance": 9000.00
    }
}
```

#### loan_overdue
Se dispara cuando un préstamo entra en mora.

**Payload:**
```json
{
    "event": "loan_overdue",
    "timestamp": "2024-12-15T10:30:00Z",
    "data": {
        "loan_id": 123,
        "client_name": "Juan Pérez",
        "days_overdue": 5,
        "overdue_amount": 1500.00,
        "total_debt": 9500.00
    }
}
```

### Autenticación de Webhooks

Los webhooks incluyen una firma HMAC para verificar la autenticidad:

```http
POST /webhook/loan-created HTTP/1.1
Content-Type: application/json
X-Webhook-Signature: sha256=5d41402abc4b2a76b9719d911017c592

{
    "event": "loan_created",
    ...
}
```

**Verificación en tu servidor:**
```python
import hmac
import hashlib

def verify_webhook(payload, signature, secret):
    expected_signature = 'sha256=' + hmac.new(
        secret.encode('utf-8'),
        payload.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(expected_signature, signature)
```

## 🛠️ SDKs y Ejemplos

### JavaScript/Node.js

```javascript
// prestamos-sdk.js
class PrestamosAPI {
    constructor(baseURL, token) {
        this.baseURL = baseURL;
        this.token = token;
    }

    async request(endpoint, options = {}) {
        const url = `${this.baseURL}${endpoint}`;
        const config = {
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${this.token}`,
                ...options.headers
            },
            ...options
        };

        const response = await fetch(url, config);
        return response.json();
    }

    // Métodos de la API
    async getLoans(params = {}) {
        const query = new URLSearchParams(params).toString();
        return this.request(`/api/loans?${query}`);
    }

    async createLoan(loanData) {
        return this.request('/api/loans', {
            method: 'POST',
            body: JSON.stringify(loanData)
        });
    }

    async getDashboardStats() {
        return this.request('/api/dashboard-stats');
    }

    async searchClients(query) {
        return this.request(`/api/search/clients?q=${encodeURIComponent(query)}`);
    }
}

// Uso
const api = new PrestamosAPI('https://tu-dominio.com', 'tu-token');

// Obtener préstamos activos
const activeLoans = await api.getLoans({ status: 'active' });

// Crear nuevo préstamo
const newLoan = await api.createLoan({
    client_name: 'Juan Pérez',
    amount: 10000,
    interest_rate: 18,
    start_date: '2024-01-15'
});
```

### Python

```python
# prestamos_sdk.py
import requests
from typing import Dict, List, Optional

class PrestamosAPI:
    def __init__(self, base_url: str, token: str):
        self.base_url = base_url.rstrip('/')
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json'
        })

    def _request(self, method: str, endpoint: str, **kwargs) -> Dict:
        url = f"{self.base_url}{endpoint}"
        response = self.session.request(method, url, **kwargs)
        response.raise_for_status()
        return response.json()

    def get_loans(self, **params) -> Dict:
        """Obtener lista de préstamos"""
        return self._request('GET', '/api/loans', params=params)

    def create_loan(self, loan_data: Dict) -> Dict:
        """Crear nuevo préstamo"""
        return self._request('POST', '/api/loans', json=loan_data)

    def get_loan(self, loan_id: int) -> Dict:
        """Obtener préstamo específico"""
        return self._request('GET', f'/api/loans/{loan_id}')

    def update_loan(self, loan_id: int, loan_data: Dict) -> Dict:
        """Actualizar préstamo"""
        return self._request('PUT', f'/api/loans/{loan_id}', json=loan_data)

    def delete_loan(self, loan_id: int) -> Dict:
        """Eliminar préstamo"""
        return self._request('DELETE', f'/api/loans/{loan_id}')

    def search_clients(self, query: str, limit: int = 10) -> Dict:
        """Buscar clientes"""
        return self._request('GET', '/api/search/clients',
                           params={'q': query, 'limit': limit})

    def get_dashboard_stats(self) -> Dict:
        """Obtener estadísticas del dashboard"""
        return self._request('GET', '/api/dashboard-stats')

# Uso
api = PrestamosAPI('https://tu-dominio.com', 'tu-token')

# Buscar clientes
clients = api.search_clients('Juan')
print(f"Encontrados {len(clients['data'])} clientes")

# Crear préstamo
new_loan = api.create_loan({
    'client_name': 'Juan Pérez',
    'amount': 10000.00,
    'interest_rate': 18.0,
    'start_date': '2024-01-15'
})
print(f"Préstamo creado con ID: {new_loan['data']['id']}")
```

### PHP

```php
<?php
// PrestamosAPI.php
class PrestamosAPI {
    private $baseURL;
    private $token;
    private $httpClient;

    public function __construct($baseURL, $token) {
        $this->baseURL = rtrim($baseURL, '/');
        $this->token = $token;
        $this->httpClient = new GuzzleHttp\Client([
            'base_uri' => $this->baseURL,
            'headers' => [
                'Authorization' => 'Bearer ' . $this->token,
                'Content-Type' => 'application/json',
                'Accept' => 'application/json'
            ]
        ]);
    }

    private function request($method, $endpoint, $options = []) {
        try {
            $response = $this->httpClient->request($method, $endpoint, $options);
            return json_decode($response->getBody()->getContents(), true);
        } catch (GuzzleHttp\Exception\RequestException $e) {
            throw new Exception('API Request failed: ' . $e->getMessage());
        }
    }

    public function getLoans($params = []) {
        $query = http_build_query($params);
        return $this->request('GET', '/api/loans?' . $query);
    }

    public function createLoan($loanData) {
        return $this->request('POST', '/api/loans', [
            'json' => $loanData
        ]);
    }

    public function searchClients($query, $limit = 10) {
        return $this->request('GET', '/api/search/clients', [
            'query' => ['q' => $query, 'limit' => $limit]
        ]);
    }

    public function getDashboardStats() {
        return $this->request('GET', '/api/dashboard-stats');
    }
}

// Uso
$api = new PrestamosAPI('https://tu-dominio.com', 'tu-token');

// Buscar clientes
$clients = $api->searchClients('Juan');
echo "Encontrados " . count($clients['data']) . " clientes\n";

// Crear préstamo
$newLoan = $api->createLoan([
    'client_name' => 'Juan Pérez',
    'amount' => 10000.00,
    'interest_rate' => 18.0,
    'start_date' => '2024-01-15'
]);
echo "Préstamo creado con ID: " . $newLoan['data']['id'] . "\n";
?>
```

## 🔧 Testing de la API

### Postman Collection

```json
{
    "info": {
        "name": "Sistema de Gestión de Préstamos API",
        "description": "Colección completa de endpoints",
        "version": "2.0.0"
    },
    "variable": [
        {
            "key": "baseURL",
            "value": "https://tu-dominio.com",
            "type": "string"
        },
        {
            "key": "token",
            "value": "{{auth_token}}",
            "type": "string"
        }
    ],
    "item": [
        {
            "name": "Authentication",
            "item": [
                {
                    "name": "Login",
                    "request": {
                        "method": "POST",
                        "header": [
                            {
                                "key": "Content-Type",
                                "value": "application/json"
                            }
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": "{\n    \"username\": \"admin\",\n    \"password\": \"yourpassword\"\n}"
                        },
                        "url": {
                            "raw": "{{baseURL}}/api/auth/login",
                            "host": ["{{baseURL}}"],
                            "path": ["api", "auth", "login"]
                        }
                    }
                }
            ]
        }
    ]
}
```

### cURL Examples

```bash
# Autenticación
curl -X POST https://tu-dominio.com/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "yourpassword"}'

# Obtener préstamos
curl -X GET https://tu-dominio.com/api/loans \
  -H "Authorization: Bearer your-token-here"

# Crear préstamo
curl -X POST https://tu-dominio.com/api/loans \
  -H "Authorization: Bearer your-token-here" \
  -H "Content-Type: application/json" \
  -d '{
    "client_name": "Juan Pérez",
    "amount": 10000.00,
    "interest_rate": 18.0,
    "start_date": "2024-01-15"
  }'

# Buscar clientes
curl -X GET "https://tu-dominio.com/api/search/clients?q=Juan&limit=10" \
  -H "Authorization: Bearer your-token-here"

# Dashboard stats
curl -X GET https://tu-dominio.com/api/dashboard-stats \
  -H "Authorization: Bearer your-token-here"
```

## ❗ Códigos de Error Específicos

### Errores de Autenticación
- `AUTH_001`: Token inválido o expirado
- `AUTH_002`: Credenciales incorrectas
- `AUTH_003`: Usuario bloqueado por múltiples intentos fallidos
- `AUTH_004`: Sesión expirada

### Errores de Validación
- `VAL_001`: Campo requerido faltante
- `VAL_002`: Formato de datos inválido
- `VAL_003`: Valor fuera del rango permitido
- `VAL_004`: Datos duplicados

### Errores de Negocio
- `BIZ_001`: Cliente no encontrado
- `BIZ_002`: Préstamo no encontrado
- `BIZ_003`: Operación no permitida en el estado actual
- `BIZ_004`: Límite de crédito excedido
- `BIZ_005`: Fecha inválida para la operación

### Errores de Sistema
- `SYS_001`: Error interno del servidor
- `SYS_002`: Base de datos no disponible
- `SYS_003`: Servicio externo no disponible
- `SYS_004`: Límite de recursos alcanzado

---

## 📞 Soporte de API

**API Support Email**: api-support@prestamos-system.com
**Documentation**: https://tu-dominio.com/docs/api
**Status Page**: https://status.prestamos-system.com

### Rate Limits de Desarrollo

Para desarrollo y testing, los límites son más permisivos:
- `/api/*`: 10,000 requests/hora
- Otros endpoints: 5x los límites de producción

Para obtener límites empresariales, contacta al equipo de ventas.

---

Esta documentación de API se actualiza con cada release. Para la versión más actual, consulta siempre la documentación en línea.

**¡La API está lista para integraciones robustas! 🚀**
