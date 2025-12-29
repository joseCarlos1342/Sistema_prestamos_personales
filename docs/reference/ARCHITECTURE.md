# 🏗️ Arquitectura del Sistema - Sistema de Gestión de Préstamos

## 📑 Tabla de Contenidos

- [Visión General](#-visión-general)
- [Arquitectura de Alto Nivel](#-arquitectura-de-alto-nivel)
- [Arquitectura del Backend](#-arquitectura-del-backend)
- [Arquitectura del Frontend](#-arquitectura-del-frontend)
- [Base de Datos y Modelo de Datos](#-base-de-datos-y-modelo-de-datos)
- [Flujo de Datos](#-flujo-de-datos)
- [Seguridad](#-seguridad)
- [Performance y Escalabilidad](#-performance-y-escalabilidad)
- [Patrones de Diseño](#-patrones-de-diseño)
- [Diagramas de Arquitectura](#-diagramas-de-arquitectura)

## 🎯 Visión General

El Sistema de Gestión de Préstamos está construido como una **aplicación web monolítica moderna** con arquitectura modular que combina:

- **Backend**: Flask + SQLite con arquitectura por capas
- **Frontend**: Server-side rendering con enhancements progresivos
- **PWA**: Service Worker para funcionalidad offline
- **Seguridad**: Multi-layer security con autenticación robusta

### Principios Arquitectónicos

1. **🔧 Simplicidad**: Monolito modular fácil de entender y mantener
2. **📈 Escalabilidad**: Diseñado para crecer desde SQLite hasta PostgreSQL
3. **🔒 Seguridad**: Security-by-design en todas las capas
4. **🚀 Performance**: Optimizado para respuesta rápida con caché inteligente
5. **♿ Accesibilidad**: WCAG 2.2 compliance desde el diseño
6. **📱 Mobile-first**: PWA con funcionalidad offline completa

## 🏛️ Arquitectura de Alto Nivel

```mermaid
graph TB
    subgraph "Cliente (Browser)"
        UI[Interface de Usuario]
        PWA[Service Worker PWA]
        Cache[Cache Local]
    end

    subgraph "Servidor Flask"
        subgraph "Capa de Presentación"
            Routes[Routes/Controllers]
            Templates[Jinja2 Templates]
            Static[Static Assets]
        end

        subgraph "Capa de Aplicación"
            Auth[Authentication Layer]
            Security[Security Middleware]
            Business[Business Logic]
            Utils[Utilities]
        end

        subgraph "Capa de Datos"
            DB[Database Layer]
            Cache_Layer[Cache Manager]
            Backup[Backup System]
        end
    end

    subgraph "Persistencia"
        SQLite[(SQLite Database)]
        Files[Static Files]
        Logs[Log Files]
    end

    UI <--> Routes
    PWA <--> Cache
    Routes --> Auth
    Auth --> Security
    Security --> Business
    Business --> DB
    DB <--> SQLite
    Cache_Layer <--> SQLite
    Business --> Utils
    Routes --> Templates
    Templates --> Static
```

### Componentes Principales

| Componente | Responsabilidad | Tecnología |
|------------|----------------|------------|
| **Web Server** | Servir requests HTTP | Flask + Werkzeug |
| **Application Server** | Lógica de negocio | Python 3.8+ |
| **Database** | Persistencia de datos | SQLite (WAL mode) |
| **Cache Layer** | Performance optimization | LRU Cache |
| **Security Layer** | Autenticación y autorización | bcrypt + middleware |
| **Frontend** | Interfaz de usuario | HTML5 + CSS3 + JS |
| **PWA Service Worker** | Funcionalidad offline | JavaScript |

## 🖥️ Arquitectura del Backend

### Estructura de Capas

```
┌─────────────────────────────────────────┐
│           Presentation Layer            │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐   │
│  │ Routes  │ │Templates│ │  Static │   │
│  └─────────┘ └─────────┘ └─────────┘   │
├─────────────────────────────────────────┤
│            Application Layer            │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐   │
│  │  Auth   │ │Security │ │Business │   │
│  └─────────┘ └─────────┘ └─────────┘   │
├─────────────────────────────────────────┤
│              Data Layer                 │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐   │
│  │Database │ │  Cache  │ │ Backup  │   │
│  └─────────┘ └─────────┘ └─────────┘   │
└─────────────────────────────────────────┘
```

### Módulos Principales

#### 📁 Capa de Presentación
```python
# app.py - Controlador principal
@app.route('/dashboard_unificado')
@login_required
@rate_limit('20 per hour')
def dashboard_unificado():
    """Dashboard con métricas completas"""
    # Lógica de presentación
    pass
```

#### 🔐 Capa de Aplicación
```python
# auth.py - Sistema de autenticación
class AuthManager:
    def __init__(self):
        self.bcrypt = Bcrypt()
        self.session_manager = SessionManager()

    def authenticate_user(self, username: str, password: str) -> bool:
        """Autenticar usuario con bcrypt"""
        pass

# security_middleware.py - Middleware de seguridad
class SecurityMiddleware:
    def __init__(self, app):
        self.app = app
        self.rate_limiter = RateLimiter()

    def process_request(self, request):
        """Procesar request con validaciones de seguridad"""
        pass
```

#### 💾 Capa de Datos
```python
# db.py - Abstracción de base de datos
@contextmanager
def get_db_connection():
    """Context manager para conexiones seguras"""
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        yield conn
    finally:
        if conn:
            conn.close()

def listar_prestamos(filtros: Dict) -> List[Row]:
    """Listar préstamos con filtros"""
    with get_db_connection() as conn:
        # Query optimizada con índices
        pass
```

### Patrón de Inyección de Dependencias

```python
# config.py - Configuración centralizada
class Config:
    def __init__(self):
        self.database = DatabaseConfig()
        self.security = SecurityConfig()
        self.cache = CacheConfig()

# Inyección en app.py
config = get_config()
app.config.from_object(config)

# Componentes acceden a config de forma centralizada
database_manager = DatabaseManager(config.database)
auth_manager = AuthManager(config.security)
```

## 🎨 Arquitectura del Frontend

### Estrategia de Renderizado

**Server-Side Rendering (SSR) + Progressive Enhancement**

```mermaid
graph LR
    Server[Flask Server] --> Template[Jinja2 Template]
    Template --> HTML[HTML Completo]
    HTML --> Browser[Browser]
    Browser --> Enhancement[JS Enhancement]
    Enhancement --> PWA[PWA Features]
```

### Arquitectura CSS (ITCSS + BEM)

```
static/css/
├── 01-settings/
│   ├── _variables.css      # Design tokens
│   └── _fonts.css         # Typography
├── 02-tools/
│   ├── _mixins.css        # CSS mixins
│   └── _functions.css     # Utility functions
├── 03-generic/
│   ├── _reset.css         # CSS reset
│   └── _box-sizing.css    # Box model
├── 04-elements/
│   ├── _typography.css    # Base typography
│   └── _forms.css         # Base form styles
├── 05-objects/
│   ├── _layout.css        # Layout patterns
│   └── _grid.css          # Grid system
├── 06-components/
│   ├── buttons.css        # Button component
│   ├── cards.css          # Card component
│   ├── tables.css         # Table component
│   └── modals.css         # Modal component
└── 07-utilities/
    ├── _spacing.css       # Margin/padding utilities
    └── _display.css       # Display utilities
```

### Componente JavaScript Modular

```javascript
// static/js/modules/LoanManager.js
class LoanManager {
    constructor(config) {
        this.apiBase = config.apiBase;
        this.cache = new Map();
        this.init();
    }

    init() {
        this.bindEvents();
        this.loadInitialData();
    }

    async loadInitialData() {
        // Carga datos iniciales con cache
        if (this.cache.has('loans')) {
            return this.cache.get('loans');
        }

        const data = await this.fetchLoans();
        this.cache.set('loans', data);
        return data;
    }

    bindEvents() {
        // Event delegation para performance
        document.addEventListener('click', this.handleClick.bind(this));
        document.addEventListener('submit', this.handleSubmit.bind(this));
    }
}

// Inicialización modular
document.addEventListener('DOMContentLoaded', () => {
    if (document.querySelector('[data-module="loan-manager"]')) {
        new LoanManager(window.AppConfig);
    }
});
```

### Progressive Web App (PWA)

```javascript
// static/sw.js - Service Worker
const CACHE_NAME = 'prestamos-v2.0.0';
const STATIC_CACHE = 'static-v1';
const DYNAMIC_CACHE = 'dynamic-v1';

// Estrategia de cache
self.addEventListener('fetch', (event) => {
    if (event.request.url.includes('/api/')) {
        // Network first para APIs
        event.respondWith(networkFirstStrategy(event.request));
    } else if (event.request.destination === 'document') {
        // Stale while revalidate para páginas
        event.respondWith(staleWhileRevalidateStrategy(event.request));
    } else {
        // Cache first para assets estáticos
        event.respondWith(cacheFirstStrategy(event.request));
    }
});

async function networkFirstStrategy(request) {
    try {
        const networkResponse = await fetch(request);
        const cache = await caches.open(DYNAMIC_CACHE);
        cache.put(request, networkResponse.clone());
        return networkResponse;
    } catch {
        const cachedResponse = await caches.match(request);
        return cachedResponse || createOfflineResponse();
    }
}
```

## 🗄️ Base de Datos y Modelo de Datos

### Esquema de Base de Datos (18 Tablas)

```mermaid
erDiagram
    PRESTAMOS ||--o{ ABONOS : tiene
    PRESTAMOS }|--|| CLIENTES : pertenece_a
    PRESTAMOS ||--o| PRESTAMOS_RIESGO : analiza
    USUARIOS ||--o{ SECURITY_SESSIONS : tiene
    USUARIOS ||--o{ SECURITY_LOGS : genera
    PRESTAMOS ||--o{ CONSOLIDACION_PRESTAMOS : incluye
    CONSOLIDACIONES ||--o{ CONSOLIDACION_PRESTAMOS : contiene
    PRESTAMOS ||--o{ MOVIMIENTOS_PROYECTADOS : proyecta

    PRESTAMOS {
        int id PK
        int cliente_id FK
        decimal monto
        decimal tasa_interes
        string frecuencia_pago
        date fecha_creacion
        date fecha_vencimiento
        string estado
        decimal saldo_pendiente
    }

    CLIENTES {
        int id PK
        string nombre
        string documento
        string telefono
        string email
        text direccion
        date fecha_registro
    }

    ABONOS {
        int id PK
        int prestamo_id FK
        decimal monto
        decimal capital
        decimal intereses
        date fecha_abono
        string tipo_abono
    }

    USUARIOS {
        int id PK
        string username
        string password_hash
        string pregunta_seguridad
        string respuesta_hash
        datetime ultimo_acceso
        boolean activo
    }
```

### Optimizaciones de Base de Datos

#### Índices Estratégicos
```sql
-- Índices para performance crítica
CREATE INDEX idx_prestamos_cliente_estado ON prestamos(cliente_id, estado);
CREATE INDEX idx_prestamos_fecha_vencimiento ON prestamos(fecha_vencimiento)
    WHERE estado = 'activo';
CREATE INDEX idx_abonos_prestamo_fecha ON abonos(prestamo_id, fecha_abono);
CREATE INDEX idx_security_logs_timestamp ON security_logs(timestamp);

-- Índice compuesto para dashboard
CREATE INDEX idx_prestamos_dashboard ON prestamos(estado, fecha_creacion, monto);
```

#### Connection Pooling
```python
# db_pool.py - Pool de conexiones
class ConnectionPool:
    def __init__(self, database_path: str, max_connections: int = 20):
        self.database_path = database_path
        self.max_connections = max_connections
        self._pool = queue.Queue(maxsize=max_connections)
        self._initialize_pool()

    def get_connection(self) -> sqlite3.Connection:
        """Obtener conexión del pool"""
        try:
            return self._pool.get(timeout=5.0)
        except queue.Empty:
            raise ConnectionPoolExhausted("No hay conexiones disponibles")

    def return_connection(self, conn: sqlite3.Connection):
        """Devolver conexión al pool"""
        if conn:
            self._pool.put(conn)
```

### Migraciones y Versionado

```python
# Migrations en db.py
CURRENT_DB_VERSION = "2.0.0"

def migrar_agregar_tipo_abono():
    """Migración para agregar campo tipo_abono"""
    with get_db_connection() as conn:
        try:
            conn.execute("""
                ALTER TABLE abonos
                ADD COLUMN tipo_abono TEXT DEFAULT 'mixto'
            """)
            conn.commit()
        except sqlite3.OperationalError:
            # Columna ya existe
            pass

def ejecutar_migraciones():
    """Ejecutar todas las migraciones pendientes"""
    migrations = [
        migrar_agregar_tipo_abono,
        migrar_agregar_frecuencia_pago,
        migrar_crear_tabla_riesgo,
        migrar_crear_tablas_consolidacion,
        # Agregar nuevas migraciones aquí
    ]

    for migration in migrations:
        try:
            migration()
            log_migration_success(migration.__name__)
        except Exception as e:
            log_migration_error(migration.__name__, str(e))
```

## 🔄 Flujo de Datos

### Flujo de Request/Response

```mermaid
sequenceDiagram
    participant U as Usuario
    participant B as Browser
    participant S as Flask Server
    participant A as Auth Layer
    participant BL as Business Logic
    participant D as Database
    participant C as Cache

    U->>B: Acción (crear préstamo)
    B->>S: POST /nuevo
    S->>A: Verificar autenticación
    A-->>S: Usuario autenticado
    S->>BL: Procesar datos del préstamo
    BL->>D: Validar cliente existe
    D-->>BL: Cliente válido
    BL->>C: Cache invalidate
    BL->>D: INSERT préstamo
    D-->>BL: Préstamo creado
    BL-->>S: Respuesta con ID
    S-->>B: Redirect /prestamo/{id}
    B-->>U: Página de confirmación
```

### Flujo de Datos en Dashboard

```mermaid
graph TD
    A[Request Dashboard] --> B[Check Authentication]
    B --> C[Check Cache]
    C -->|Cache Hit| D[Return Cached Data]
    C -->|Cache Miss| E[Query Database]
    E --> F[Calculate Metrics]
    F --> G[Update Cache]
    G --> H[Render Template]
    D --> H
    H --> I[Send HTML Response]
    I --> J[Browser Enhancement]
    J --> K[Chart.js Rendering]
```

### Estados de Préstamo

```mermaid
stateDiagram-v2
    [*] --> Borrador: Crear
    Borrador --> Activo: Aprobar
    Borrador --> Cancelado: Cancelar
    Activo --> Pagado: Pago_completo
    Activo --> Mora: Vencimiento
    Mora --> Activo: Pago_parcial
    Mora --> Pagado: Pago_completo
    Mora --> Castigo: Proceso_judicial
    Pagado --> [*]
    Cancelado --> [*]
    Castigo --> [*]
```

## 🔒 Seguridad

### Arquitectura de Seguridad Multi-Capa

```mermaid
graph TB
    subgraph "Capa 1: Transport Security"
        HTTPS[HTTPS/TLS]
        Headers[Security Headers]
    end

    subgraph "Capa 2: Application Security"
        CSRF[CSRF Protection]
        RateLimit[Rate Limiting]
        InputVal[Input Validation]
    end

    subgraph "Capa 3: Authentication & Authorization"
        Auth[bcrypt Authentication]
        Sessions[Secure Sessions]
        Permissions[Role-based Access]
    end

    subgraph "Capa 4: Data Security"
        Encryption[Data Encryption]
        Audit[Audit Logging]
        Backup[Secure Backups]
    end

    HTTPS --> CSRF
    Headers --> RateLimit
    CSRF --> Auth
    RateLimit --> Sessions
    InputVal --> Permissions
    Auth --> Encryption
    Sessions --> Audit
    Permissions --> Backup
```

### Implementación de Seguridad

#### Rate Limiting Inteligente
```python
# security_middleware.py
class RateLimiter:
    def __init__(self):
        self.requests = defaultdict(list)
        self.blocked_ips = set()

    def is_rate_limited(self, ip: str, endpoint: str) -> bool:
        """Rate limiting por IP y endpoint"""
        now = time.time()
        key = f"{ip}:{endpoint}"

        # Limpiar requests antiguos
        self.requests[key] = [
            req_time for req_time in self.requests[key]
            if now - req_time < 3600  # Ventana de 1 hora
        ]

        # Verificar límites
        limits = {
            'login': 20,      # 20 intentos por hora
            'api': 1000,      # 1000 requests API por hora
            'forms': 100,     # 100 form submissions por hora
            'admin': 50       # 50 admin actions por hora
        }

        endpoint_category = self._categorize_endpoint(endpoint)
        limit = limits.get(endpoint_category, 200)

        if len(self.requests[key]) >= limit:
            self.blocked_ips.add(ip)
            return True

        self.requests[key].append(now)
        return False
```

#### Validación de Input Avanzada
```python
# input_validator.py
class InputValidator:
    def __init__(self):
        self.sanitizers = {
            'sql_injection': self._prevent_sql_injection,
            'xss': self._prevent_xss,
            'path_traversal': self._prevent_path_traversal,
            'command_injection': self._prevent_command_injection
        }

    def validate_and_sanitize(self, data: Dict, schema: Dict) -> Dict:
        """Validar y sanitizar input según schema"""
        validated = {}

        for field, rules in schema.items():
            if field in data:
                value = data[field]

                # Aplicar sanitizers
                for sanitizer_name in rules.get('sanitizers', []):
                    value = self.sanitizers[sanitizer_name](value)

                # Aplicar validaciones
                if self._validate_field(value, rules):
                    validated[field] = value
                else:
                    raise ValidationError(f"Invalid value for {field}")

        return validated
```

## ⚡ Performance y Escalabilidad

### Estrategias de Cache

```mermaid
graph TD
    A[Request] --> B[Application Cache]
    B -->|Hit| C[Return from Cache]
    B -->|Miss| D[Query Database]
    D --> E[Store in Cache]
    E --> F[Return to Client]

    G[Cache Invalidation] --> H[Time-based TTL]
    G --> I[Event-based]
    G --> J[Manual Flush]
```

#### Implementación del Sistema de Cache
```python
# cache_manager.py
class LRUCacheManager:
    def __init__(self, max_size: int = 1000, ttl: int = 3600):
        self.cache = OrderedDict()
        self.timestamps = {}
        self.max_size = max_size
        self.ttl = ttl

    def get(self, key: str) -> Optional[Any]:
        """Obtener valor del cache con LRU"""
        if self._is_expired(key):
            self._evict(key)
            return None

        if key in self.cache:
            # Mover al final (más reciente)
            value = self.cache.pop(key)
            self.cache[key] = value
            return value

        return None

    def set(self, key: str, value: Any):
        """Almacenar en cache con LRU eviction"""
        if key in self.cache:
            self.cache.pop(key)
        elif len(self.cache) >= self.max_size:
            # Evict least recently used
            oldest_key = next(iter(self.cache))
            self._evict(oldest_key)

        self.cache[key] = value
        self.timestamps[key] = time.time()

    def invalidate_pattern(self, pattern: str):
        """Invalidar keys que coincidan con patrón"""
        keys_to_remove = [
            key for key in self.cache.keys()
            if fnmatch.fnmatch(key, pattern)
        ]
        for key in keys_to_remove:
            self._evict(key)
```

### Optimizaciones de Database

#### Query Optimization
```python
# db_optimizer.py
class DatabaseOptimizer:
    def __init__(self, database_path: str):
        self.database_path = database_path

    def optimize_database(self):
        """Aplicar todas las optimizaciones"""
        with get_db_connection() as conn:
            # Enable WAL mode para mejor concurrencia
            conn.execute("PRAGMA journal_mode=WAL")

            # Optimizar cache size
            conn.execute("PRAGMA cache_size=10000")  # 10MB cache

            # Enable foreign keys
            conn.execute("PRAGMA foreign_keys=ON")

            # Optimize synchronous mode
            conn.execute("PRAGMA synchronous=NORMAL")

            # Run ANALYZE for query planner
            conn.execute("ANALYZE")

            # Vacuum if needed
            if self._needs_vacuum(conn):
                conn.execute("VACUUM")

    def create_performance_indexes(self):
        """Crear índices para performance crítica"""
        indexes = [
            # Dashboard queries
            "CREATE INDEX IF NOT EXISTS idx_prestamos_dashboard ON prestamos(estado, fecha_creacion, monto)",

            # Search queries
            "CREATE INDEX IF NOT EXISTS idx_clientes_search ON clientes(nombre, documento)",

            # Analytics queries
            "CREATE INDEX IF NOT EXISTS idx_abonos_analytics ON abonos(fecha_abono, monto)",

            # Security queries
            "CREATE INDEX IF NOT EXISTS idx_security_logs_ip ON security_logs(ip_address, timestamp)"
        ]

        with get_db_connection() as conn:
            for index_sql in indexes:
                conn.execute(index_sql)
```

### Escalabilidad Horizontal

#### Preparación para Microservicios
```python
# services/loan_service.py
class LoanService:
    """Servicio aislado para gestión de préstamos"""

    def __init__(self, db_manager, cache_manager, event_bus):
        self.db = db_manager
        self.cache = cache_manager
        self.events = event_bus

    async def create_loan(self, loan_data: dict) -> int:
        """Crear préstamo con eventos"""
        # Validar datos
        validated = self._validate_loan_data(loan_data)

        # Crear en database
        loan_id = await self.db.insert_loan(validated)

        # Invalidar cache relacionado
        await self.cache.invalidate_pattern(f"loans:client:{validated['client_id']}:*")

        # Emitir evento
        await self.events.emit('loan_created', {
            'loan_id': loan_id,
            'client_id': validated['client_id'],
            'amount': validated['amount']
        })

        return loan_id
```

## 🎨 Patrones de Diseño

### Patrón Repository
```python
# repositories/loan_repository.py
class LoanRepository:
    def __init__(self, db_connection_factory):
        self.db_factory = db_connection_factory

    def find_by_id(self, loan_id: int) -> Optional[Loan]:
        """Buscar préstamo por ID"""
        with self.db_factory() as conn:
            row = conn.execute(
                "SELECT * FROM prestamos WHERE id = ?", (loan_id,)
            ).fetchone()
            return Loan.from_row(row) if row else None

    def find_active_loans(self, client_id: int) -> List[Loan]:
        """Buscar préstamos activos de un cliente"""
        with self.db_factory() as conn:
            rows = conn.execute("""
                SELECT * FROM prestamos
                WHERE cliente_id = ? AND estado = 'activo'
                ORDER BY fecha_creacion DESC
            """, (client_id,)).fetchall()
            return [Loan.from_row(row) for row in rows]
```

### Patrón Command para Auditoría
```python
# commands/loan_commands.py
class CreateLoanCommand:
    def __init__(self, loan_data: dict, user_id: int):
        self.loan_data = loan_data
        self.user_id = user_id
        self.timestamp = datetime.utcnow()

    def execute(self) -> int:
        """Ejecutar comando con auditoría"""
        loan_id = self._create_loan()
        self._log_action(loan_id)
        return loan_id

    def _log_action(self, loan_id: int):
        """Log para auditoría"""
        audit_log = {
            'user_id': self.user_id,
            'action': 'CREATE_LOAN',
            'resource_id': loan_id,
            'timestamp': self.timestamp.isoformat(),
            'data': self.loan_data
        }
        AuditLogger.log(audit_log)
```

### Patrón Observer para Notificaciones
```python
# observers/notification_observer.py
class NotificationObserver:
    def __init__(self):
        self.subscribers = defaultdict(list)

    def subscribe(self, event_type: str, callback: callable):
        """Suscribirse a eventos"""
        self.subscribers[event_type].append(callback)

    def notify(self, event_type: str, data: dict):
        """Notificar a todos los suscriptores"""
        for callback in self.subscribers[event_type]:
            try:
                callback(data)
            except Exception as e:
                logger.error(f"Error in notification callback: {e}")

# Uso en business logic
notification_bus = NotificationObserver()

# Suscriptores
notification_bus.subscribe('loan_overdue', send_overdue_email)
notification_bus.subscribe('loan_overdue', send_overdue_sms)
notification_bus.subscribe('payment_received', update_dashboard_cache)

# Emisor
def check_overdue_loans():
    overdue_loans = get_overdue_loans()
    for loan in overdue_loans:
        notification_bus.notify('loan_overdue', {
            'loan_id': loan.id,
            'client_name': loan.client_name,
            'days_overdue': loan.days_overdue
        })
```

## 📊 Diagramas de Arquitectura

### Diagrama de Componentes

```mermaid
graph TB
    subgraph "Frontend Layer"
        UI[User Interface]
        PWA[PWA Service Worker]
        JS[JavaScript Modules]
    end

    subgraph "Application Layer"
        Routes[Flask Routes]
        Auth[Auth Manager]
        Security[Security Middleware]
        Business[Business Logic]
    end

    subgraph "Data Layer"
        DB[Database Manager]
        Cache[Cache Manager]
        Files[File Manager]
    end

    subgraph "External Services"
        Email[Email Service]
        SMS[SMS Service]
        PDF[PDF Generator]
    end

    UI <--> Routes
    PWA <--> Cache
    JS <--> Routes
    Routes --> Auth
    Routes --> Security
    Security --> Business
    Business --> DB
    Business --> Cache
    Business --> Files
    Business --> Email
    Business --> SMS
    Business --> PDF
```

### Diagrama de Despliegue

```mermaid
graph TB
    subgraph "Production Environment"
        LB[Load Balancer]

        subgraph "Application Servers"
            App1[Flask App 1]
            App2[Flask App 2]
        end

        subgraph "Database"
            Primary[(Primary DB)]
            Replica[(Read Replica)]
        end

        subgraph "Static Assets"
            CDN[CDN]
            Files[File Storage]
        end

        subgraph "Monitoring"
            Logs[Log Aggregation]
            Metrics[Metrics Collection]
            Alerts[Alert Manager]
        end
    end

    Internet --> LB
    LB --> App1
    LB --> App2
    App1 --> Primary
    App2 --> Primary
    App1 --> Replica
    App2 --> Replica
    App1 --> CDN
    App2 --> Files
    App1 --> Logs
    App2 --> Metrics
    Metrics --> Alerts
```

### Herramientas Recomendadas para Diagramas

Para visualizar y mantener estos diagramas, recomendamos:

1. **Mermaid.js**: Para diagramas en documentación
2. **Draw.io**: Para diagramas complejos de arquitectura
3. **PlantUML**: Para diagramas UML técnicos
4. **Lucidchart**: Para colaboración en equipo
5. **Excalidraw**: Para sketches rápidos de arquitectura

### Próximos Pasos de Arquitectura

1. **Migración a PostgreSQL**: Preparar para mayor concurrencia
2. **API REST completa**: Separar frontend y backend
3. **Event-driven architecture**: Implementar bus de eventos
4. **Containerización**: Docker + Kubernetes
5. **Observabilidad**: APM y distributed tracing

---

Esta documentación de arquitectura debe actualizarse con cada cambio significativo en el diseño del sistema. Para sugerir mejoras arquitectónicas, abrir un issue en GitHub con el label `architecture`.