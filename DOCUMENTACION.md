# 📖 Documentación Técnica - Sistema de Gestión de Préstamos

## Índice
- [Descripción General](#descripción-general)
- [Arquitectura del Sistema](#arquitectura-del-sistema)
- [Base de Datos](#base-de-datos)
- [APIs y Endpoints](#apis-y-endpoints)
- [Funcionalidades Principales](#funcionalidades-principales)
- [Seguridad](#seguridad)
- [PWA y Frontend](#pwa-y-frontend)
- [Configuración y Despliegue](#configuración-y-despliegue)

## Descripción General

Sistema completo de gestión de microcréditos y préstamos personales desarrollado con Flask, diseñado para operar como Progressive Web App (PWA) con capacidades offline. 

### Características Técnicas Clave
- **Backend**: Flask 2.3+ con SQLite optimizado
- **Frontend**: HTML5/CSS3/JavaScript ES6+ con PWA
- **Base de Datos**: SQLite con 18 tablas optimizadas
- **Seguridad**: Multicapa con bcrypt, rate limiting y validación
- **Performance**: Sistema de caché LRU y pooling de conexiones

## Arquitectura del Sistema

### Estructura de Archivos Principales

```
app.py                      # Aplicación Flask principal (65+ rutas)
├── auth.py                 # Sistema de autenticación
├── db.py                   # Capa de acceso a datos optimizada
├── config.py               # Gestión de configuración por entornos
├── utils.py                # Utilidades de negocio y cálculos
├── security_middleware.py  # Middleware de seguridad
├── cache_manager.py        # Sistema de caché LRU
├── db_optimizer.py         # Optimización de base de datos
├── db_pool.py             # Pool de conexiones
├── optimization_manager.py # Monitoreo de rendimiento
└── security_validator.py   # Auditoría de seguridad
```

### Flujo de Datos
1. **Request** → Security Middleware → Rate Limiting
2. **Authentication** → Session Management → Authorization
3. **Business Logic** → Database Access → Cache Layer
4. **Response** → Template Rendering → Client

## Base de Datos

### Esquema SQLite (18 Tablas)

#### Entidades Core
```sql
-- Gestión de préstamos
prestamos (id, cliente, monto, tasa_interes, fecha_inicio, estado, ...)
clientes (id, nombre, telefono, direccion, puntaje_riesgo, ...)
abonos (id, prestamo_id, monto, fecha, tipo_abono, ...)

-- Autenticación y seguridad
usuarios (id, username, password_hash, activo, ...)
security_questions (id, usuario_id, pregunta, respuesta_hash, ...)
security_sessions (id, usuario_id, session_token, expires_at, ...)
security_logs (id, usuario_id, accion, timestamp, ip_address, ...)
active_sessions (id, usuario_id, session_id, last_activity, ...)
```

#### Análisis y Proyecciones
```sql
-- Análisis de riesgo
prestamos_riesgo (id, prestamo_id, puntaje, factores_riesgo, ...)
historial_puntajes (id, cliente_id, puntaje, fecha_calculo, ...)

-- Consolidación y flujo de caja
consolidaciones (id, nombre, fecha_creacion, estado, ...)
consolidacion_prestamos (id, consolidacion_id, prestamo_id, ...)
movimientos_proyectados (id, fecha, tipo, monto, descripcion, ...)
```

#### Sistema y Monitoreo
```sql
-- Logging y alertas
logs (id, usuario_id, accion, timestamp, datos_json, ...)
alertas_flujo (id, tipo, mensaje, fecha_creacion, ...)
configuracion_flujo (id, parametro, valor, descripcion, ...)
```

### Optimizaciones de Base de Datos
- **Índices**: Creados automáticamente en campos de búsqueda frecuente
- **Connection Pooling**: Gestión eficiente de conexiones
- **Transacciones**: Manejo seguro con rollback automático
- **Query Optimization**: Eliminación de problemas N+1

## APIs y Endpoints

### Autenticación
```
POST /login              # Iniciar sesión
POST /logout             # Cerrar sesión
POST /change-password    # Cambiar contraseña
GET  /setup-security     # Configurar preguntas de seguridad
```

### Gestión de Préstamos
```
GET    /                 # Dashboard principal
GET    /nuevo            # Formulario nuevo préstamo
POST   /crear            # Crear préstamo
GET    /editar/<id>      # Editar préstamo
POST   /actualizar/<id>  # Actualizar préstamo
DELETE /eliminar/<id>    # Eliminar préstamo
```

### Pagos y Abonos
```
GET  /abonar/<id>        # Formulario de abono
POST /procesar-abono/<id> # Procesar pago
GET  /historial/<id>     # Historial de pagos
```

### Análisis y Reportes
```
GET /dashboard-unificado     # Dashboard con métricas
GET /perfil-cliente/<id>     # Perfil detallado del cliente
GET /panel-riesgo           # Panel de análisis de riesgo
GET /simulador              # Simulador de préstamos
GET /generar-pdf/<id>       # Generar reporte PDF
```

### Flujo de Caja
```
GET  /flujo-caja-inicio     # Panel principal flujo de caja
GET  /flujo-caja-detallado  # Vista detallada
POST /flujo-caja-movimiento # Agregar movimiento
GET  /flujo-caja-analizar   # Análisis de proyecciones
```

### Administración
```
GET /admin-panel           # Panel administrativo
GET /admin-logs            # Logs del sistema
GET /active-sessions       # Sesiones activas
GET /security-logs         # Logs de seguridad
```

## Funcionalidades Principales

### 1. Gestión de Préstamos
- **CRUD completo**: Crear, leer, actualizar, eliminar préstamos
- **Cálculo automático**: Intereses, cuotas, fechas de vencimiento
- **Tipos de frecuencia**: Mensual, quincenal, cada 20 días
- **Estados**: Activo, pagado, en mora, cancelado

### 2. Sistema de Pagos
- **Tipos de abono**: Capital, intereses, mixto
- **Distribución automática**: Cálculo inteligente de aplicación
- **Historial completo**: Seguimiento detallado de pagos
- **Condonación**: Manejo de perdón de intereses

### 3. Análisis de Riesgo
- **Scoring crediticio**: Algoritmo configurable de puntuación
- **Factores de riesgo**: Historial, antigüedad, montos
- **Alertas automáticas**: Notificaciones de riesgo alto
- **Historial de puntajes**: Seguimiento temporal

### 4. Dashboard y Reportes
- **KPIs en tiempo real**: Cartera total, mora, rentabilidad
- **Gráficos interactivos**: Chart.js para visualizaciones
- **Exportación PDF**: Reportes con ReportLab
- **Filtros avanzados**: Búsqueda y filtrado multicriteria

### 5. Flujo de Caja
- **Proyecciones**: Cálculo de flujos futuros
- **Consolidación**: Análisis de múltiples préstamos
- **Alertas**: Notificaciones de vencimientos
- **Planificación**: Herramientas de análisis financiero

## Seguridad

### Autenticación Multicapa
```python
# Hash de contraseñas con bcrypt
password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

# Preguntas de seguridad
security_questions = ["Nombre de tu primera mascota", "Ciudad de nacimiento", ...]

# Gestión de sesiones
session_manager.create_session(user_id, session_token, expires_at)
```

### Rate Limiting
```python
# Configuración por endpoint
@rate_limit(limit=20, window=3600)  # 20 requests/hour
def sensitive_endpoint():
    pass
```

### Headers de Seguridad
- **HSTS**: Fuerza HTTPS
- **CSP**: Content Security Policy
- **X-Frame-Options**: Previene clickjacking
- **X-Content-Type-Options**: Previene MIME sniffing

### Validación de Entrada
- **Sanitización**: Limpieza de todos los inputs
- **Validación de tipos**: Verificación de formatos
- **Escape de SQL**: Prevención de inyección SQL
- **Validación de archivos**: Control de uploads

## PWA y Frontend

### Service Worker (static/sw.js)
```javascript
// Cache Strategy
const CACHE_NAME = 'prestamos-v1';
const urlsToCache = ['/dashboard', '/static/style.css', '/static/js/'];

// Offline functionality
self.addEventListener('fetch', (event) => {
    event.respondWith(
        caches.match(event.request)
            .then((response) => response || fetch(event.request))
    );
});
```

### Manifest (static/manifest.json)
```json
{
    "name": "Sistema de Préstamos",
    "short_name": "Préstamos",
    "start_url": "/",
    "display": "standalone",
    "theme_color": "#2196F3",
    "icons": [
        {"src": "/static/icons/icon-72x72.png", "sizes": "72x72"},
        {"src": "/static/icons/icon-512x512.png", "sizes": "512x512"}
    ]
}
```

### Módulos JavaScript
- **validacion.js**: Validación en tiempo real
- **search-system.js**: Sistema de búsqueda avanzada
- **performance-optimizer.js**: Optimizaciones de rendimiento
- **lazy-loading.js**: Carga diferida de contenido
- **keyboard-shortcuts.js**: Atajos de teclado

### CSS Modular
- **style.css**: Estilos principales con CSS Grid/Flexbox
- **loading.css**: Estados de carga y spinners
- **Responsive Design**: Mobile-first approach
- **Accesibilidad**: WCAG 2.1 AA compliance

## Configuración y Despliegue

### Variables de Entorno
```bash
# .env
FLASK_ENV=production
SECRET_KEY=clave-segura-aleatoria-32-caracteres
DATABASE_PATH=database.sqlite
PORT=5000
BACKUP_DIR=backups
```

### Configuración por Entornos
```python
# config.py
class DevelopmentConfig(Config):
    DEBUG = True

class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
```

### Despliegue en Heroku
```bash
# Procfile
web: python app.py

# Configuración
heroku config:set SECRET_KEY=tu-clave-secreta
heroku config:set FLASK_ENV=production
```

### Despliegue Local
```bash
# Instalación
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Inicialización
python -c "from db import crear_base_datos; crear_base_datos()"

# Ejecución
python app.py
```

### Docker (Opcional)
```dockerfile
FROM python:3.9-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 5000
CMD ["python", "app.py"]
```

## Monitoreo y Mantenimiento

### Logs del Sistema
- **security_logs.json**: Auditoría de seguridad
- **login_counter.json**: Control de intentos de login
- **Base de datos**: Tabla `logs` con acciones del usuario

### Optimización Automática
- **db_optimizer.py**: Optimización de índices y queries
- **cache_manager.py**: Gestión inteligente de caché
- **optimization_manager.py**: Monitoreo de rendimiento

### Backup y Recuperación
```python
# Backup automático
backup_manager.create_backup(f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db")

# Restauración
backup_manager.restore_backup("backup_20241201_120000.db")
```

### Métricas de Rendimiento
- **Tiempo de respuesta**: < 200ms promedio
- **Uso de memoria**: Monitoreo con psutil
- **Queries por segundo**: Optimización continua
- **Cache hit ratio**: > 80% objetivo

## Troubleshooting

### Problemas Comunes
1. **Error de conexión BD**: Verificar permisos de archivo SQLite
2. **Session timeout**: Configurar PERMANENT_SESSION_LIFETIME
3. **PWA no instala**: Verificar manifest.json y HTTPS
4. **Cálculos incorrectos**: Revisar utils.py y tipos de datos

### Comandos de Diagnóstico
```bash
# Test de módulos individuales
python db_optimizer.py
python security_validator.py
python optimization_manager.py

# Verificar dependencias
pip check

# Test de importación
python -c "import app; print('OK')"
```

---

**Nota**: Esta documentación se actualiza con cada versión del sistema. Para reportar issues o sugerir mejoras, usar el sistema de Issues de GitHub.