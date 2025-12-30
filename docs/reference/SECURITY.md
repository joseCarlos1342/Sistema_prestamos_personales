# 🛡️ Documentación de Seguridad - Sistema de Gestión de Préstamos

## 📑 Tabla de Contenidos

- [Postura de Seguridad](#-postura-de-seguridad)
- [Modelo de Amenazas](#-modelo-de-amenazas)
- [Controles de Seguridad](#-controles-de-seguridad)
- [Autenticación y Autorización](#-autenticación-y-autorización)
- [Protección de Datos](#-protección-de-datos)
- [Seguridad de Aplicación](#-seguridad-de-aplicación)
- [Seguridad de Infraestructura](#-seguridad-de-infraestructura)
- [Monitoreo y Auditoría](#-monitoreo-y-auditoría)
- [Gestión de Incidentes](#-gestión-de-incidentes)
- [Cumplimiento Normativo](#-cumplimiento-normativo)
- [Configuración Segura](#-configuración-segura)

## 🎯 Postura de Seguridad

### Principios Fundamentales

El Sistema de Gestión de Préstamos adopta un enfoque de **seguridad por diseño** basado en los siguientes principios:

1. **🔐 Defense in Depth**: Múltiples capas de protección
2. **🔒 Principle of Least Privilege**: Acceso mínimo necesario
3. **🛡️ Security by Default**: Configuración segura por defecto
4. **📊 Fail Secure**: Fallo seguro en caso de error
5. **🔍 Complete Mediation**: Validación en cada punto de acceso
6. **📝 Open Design**: Transparencia en mecanismos de seguridad

### Marco de Seguridad

```mermaid
graph TB
    subgraph "Capa 1: Perímetro"
        Firewall[Firewall/WAF]
        DDoS[Protección DDoS]
        SSL[SSL/TLS]
    end

    subgraph "Capa 2: Aplicación"
        Auth[Autenticación]
        AuthZ[Autorización]
        RateLimit[Rate Limiting]
        InputVal[Validación Input]
        CSRF[CSRF Protection]
    end

    subgraph "Capa 3: Datos"
        Encryption[Encriptación]
        Audit[Auditoría]
        Backup[Backup Seguro]
        Privacy[Protección Privacidad]
    end

    subgraph "Capa 4: Infraestructura"
        OS[OS Hardening]
        Network[Segmentación Red]
        Monitoring[Monitoreo]
        IDS[Sistema Detección]
    end

    Firewall --> Auth
    DDoS --> AuthZ
    SSL --> RateLimit
    Auth --> Encryption
    AuthZ --> Audit
    InputVal --> Backup
    Encryption --> OS
    Audit --> Network
    Backup --> Monitoring
```

### Clasificación de Datos

| Nivel | Tipo de Datos | Ejemplos | Protección Requerida |
|-------|---------------|----------|---------------------|
| **🔴 Crítico** | Credenciales, datos financieros | Contraseñas, números de cuenta | Encriptación + Auditoría |
| **🟠 Confidencial** | Información personal | Nombres, direcciones, teléfonos | Acceso controlado + Logs |
| **🟡 Interno** | Datos operativos | Métricas, configuraciones | Autenticación requerida |
| **🟢 Público** | Información general | Documentación, políticas | Sin restricciones especiales |

## ⚠️ Modelo de Amenazas

### Análisis STRIDE

#### Spoofing (Suplantación de Identidad)
**Amenaza**: Atacante se hace pasar por usuario legítimo
- **Vector**: Login con credenciales robadas/adivinadas
- **Impacto**: Acceso no autorizado a datos financieros
- **Mitigación**:
  - Autenticación multi-factor
  - Políticas de contraseña robustas
  - Bloqueo por intentos fallidos

#### Tampering (Alteración de Datos)
**Amenaza**: Modificación no autorizada de información
- **Vector**: SQL injection, manipulación de formularios
- **Impacto**: Corrupción de datos de préstamos
- **Mitigación**:
  - Queries parametrizadas
  - Validación de entrada
  - Integridad de base de datos

#### Repudiation (Repudio)
**Amenaza**: Negación de acciones realizadas
- **Vector**: Falta de trazabilidad en operaciones
- **Impacto**: Imposibilidad de probar transacciones
- **Mitigación**:
  - Logs de auditoría completos
  - Timestamps con zona horaria
  - Firma digital de transacciones

#### Information Disclosure (Revelación de Información)
**Amenaza**: Exposición de datos confidenciales
- **Vector**: Path traversal, información en logs
- **Impacto**: Violación de privacidad de clientes
- **Mitigación**:
  - Cifrado de datos sensibles
  - Sanitización de logs
  - Control de acceso granular

#### Denial of Service (Denegación de Servicio)
**Amenaza**: Interrupción del servicio
- **Vector**: Ataques de volumen, resource exhaustion
- **Impacto**: Sistema inaccesible para usuarios legítimos
- **Mitigación**:
  - Rate limiting
  - Resource quotas
  - Load balancing

#### Elevation of Privilege (Escalada de Privilegios)
**Amenaza**: Obtención de permisos elevados
- **Vector**: Vulnerabilidades en autorización
- **Impacto**: Acceso administrativo no autorizado
- **Mitigación**:
  - Principio de menor privilegio
  - Revisión de permisos
  - Separación de roles

### Vectores de Ataque Comunes

```mermaid
graph LR
    subgraph "External Attacks"
        A1[Web Application Attacks]
        A2[Brute Force]
        A3[Social Engineering]
        A4[Phishing]
    end

    subgraph "Internal Threats"
        B1[Insider Threats]
        B2[Privilege Abuse]
        B3[Data Exfiltration]
    end

    subgraph "Technical Vulnerabilities"
        C1[SQL Injection]
        C2[XSS]
        C3[CSRF]
        C4[Path Traversal]
        C5[Configuration Errors]
    end

    A1 --> C1
    A1 --> C2
    A1 --> C3
    A2 --> B2
    B1 --> B3
    C5 --> B3
```

## 🛡️ Controles de Seguridad

### Controles Preventivos

#### 1. Autenticación Robusta
```python
# Implementación bcrypt con configuración segura
class AuthManager:
    def __init__(self):
        self.bcrypt_rounds = 14  # Aumentar para mayor seguridad
        self.password_policy = {
            'min_length': 12,
            'require_uppercase': True,
            'require_lowercase': True,
            'require_numbers': True,
            'require_symbols': True,
            'prevent_common': True
        }

    def hash_password(self, password: str) -> str:
        """Hash password con salt seguro"""
        if not self._validate_password_strength(password):
            raise WeakPasswordError("Password does not meet security requirements")

        return bcrypt.hashpw(
            password.encode('utf-8'),
            bcrypt.gensalt(rounds=self.bcrypt_rounds)
        ).decode('utf-8')
```

#### 2. Rate Limiting Avanzado
```python
# Rate limiting con algoritmo sliding window
class AdvancedRateLimiter:
    def __init__(self):
        self.windows = {
            'login': {'limit': 5, 'window': 900},      # 5 intentos en 15 min
            'api': {'limit': 1000, 'window': 3600},    # 1000 requests en 1 hora
            'admin': {'limit': 50, 'window': 3600},    # 50 admin actions por hora
        }
        self.storage = Redis()  # En producción usar Redis

    def is_rate_limited(self, key: str, category: str, ip: str) -> bool:
        """Rate limiting con sliding window log"""
        window_config = self.windows.get(category, {'limit': 100, 'window': 3600})

        now = time.time()
        window_start = now - window_config['window']

        # Limpiar requests antiguos
        self.storage.zremrangebyscore(f"{key}:{ip}", 0, window_start)

        # Contar requests en ventana actual
        current_requests = self.storage.zcard(f"{key}:{ip}")

        if current_requests >= window_config['limit']:
            self._log_rate_limit_violation(key, ip, category)
            return True

        # Registrar request actual
        self.storage.zadd(f"{key}:{ip}", {str(uuid.uuid4()): now})
        self.storage.expire(f"{key}:{ip}", window_config['window'])

        return False
```

#### 3. Validación de Entrada Exhaustiva
```python
# Sistema de validación con múltiples capas
class SecurityValidator:
    def __init__(self):
        self.patterns = {
            'sql_injection': re.compile(r'(\'|(\'|\")\s*(or|and|union|select|insert|update|delete|drop|create|alter)\s)', re.IGNORECASE),
            'xss': re.compile(r'<\s*script|javascript:|on\w+\s*=', re.IGNORECASE),
            'path_traversal': re.compile(r'\.\.[/\\]'),
            'command_injection': re.compile(r'[;&|`$(){}]')
        }

    def validate_input(self, data: str, field_type: str) -> str:
        """Validación multi-capa de entrada"""

        # 1. Verificar patrones maliciosos
        for threat, pattern in self.patterns.items():
            if pattern.search(data):
                self._log_security_violation(threat, data)
                raise SecurityValidationError(f"Malicious pattern detected: {threat}")

        # 2. Sanitización específica por tipo
        if field_type == 'sql':
            return self._escape_sql(data)
        elif field_type == 'html':
            return html.escape(data)
        elif field_type == 'url':
            return urllib.parse.quote(data)

        # 3. Validación de longitud y caracteres
        return self._validate_format(data, field_type)
```

### Controles Detectivos

#### 1. Sistema de Monitoreo de Seguridad
```python
# Monitor de seguridad en tiempo real
class SecurityMonitor:
    def __init__(self):
        self.threat_indicators = {
            'brute_force': {'threshold': 10, 'window': 300},
            'sql_injection': {'threshold': 1, 'window': 60},
            'unusual_access': {'threshold': 5, 'window': 600}
        }

    def analyze_request(self, request_data: dict):
        """Análisis de request en tiempo real"""
        risk_score = 0
        alerts = []

        # Análisis de patrones de comportamiento
        risk_score += self._analyze_access_pattern(request_data)
        risk_score += self._analyze_request_anomalies(request_data)
        risk_score += self._analyze_payload_content(request_data)

        # Determinar nivel de alerta
        if risk_score > 8:
            alerts.append(self._create_critical_alert(request_data, risk_score))
            self._block_request(request_data['ip'])
        elif risk_score > 5:
            alerts.append(self._create_warning_alert(request_data, risk_score))

        return {'risk_score': risk_score, 'alerts': alerts}
```

#### 2. Detección de Anomalías
```python
# Sistema de detección basado en machine learning
class AnomalyDetector:
    def __init__(self):
        self.baseline_behavior = {}
        self.ml_model = IsolationForest(contamination=0.1)

    def detect_user_anomalies(self, user_id: int, current_session: dict) -> float:
        """Detectar comportamiento anómalo del usuario"""

        # Obtener comportamiento histórico
        historical_data = self._get_user_baseline(user_id)

        # Extraer características de sesión actual
        features = self._extract_session_features(current_session)

        # Calcular score de anomalía
        anomaly_score = self.ml_model.decision_function([features])[0]

        if anomaly_score < -0.5:  # Umbral de anomalía
            self._create_anomaly_alert(user_id, features, anomaly_score)

        return anomaly_score
```

### Controles Correctivos

#### 1. Sistema de Respuesta a Incidentes
```python
# Respuesta automática a incidentes
class IncidentResponse:
    def __init__(self):
        self.response_actions = {
            'brute_force': [self._block_ip, self._notify_admin],
            'sql_injection': [self._block_ip, self._log_critical, self._backup_data],
            'privilege_escalation': [self._lock_account, self._notify_security_team]
        }

    def handle_incident(self, incident_type: str, incident_data: dict):
        """Manejo automático de incidentes"""
        actions = self.response_actions.get(incident_type, [])

        for action in actions:
            try:
                action(incident_data)
                self._log_response_action(action.__name__, incident_data)
            except Exception as e:
                self._log_response_failure(action.__name__, str(e))
```

## 🔐 Autenticación y Autorización

### Arquitectura de Autenticación

```mermaid
sequenceDiagram
    participant U as Usuario
    participant W as Web App
    participant A as Auth Service
    participant D as Database
    participant L as Logger

    U->>W: POST /login (credenciales)
    W->>A: Validar credenciales
    A->>D: Query usuario
    D-->>A: Datos usuario
    A->>A: Verificar bcrypt hash
    A->>A: Verificar pregunta seguridad
    A->>L: Log intento autenticación
    A-->>W: Token de sesión
    W-->>U: Redirect dashboard + cookie

    Note over U,L: Subsecuentes requests
    U->>W: Request con cookie
    W->>A: Validar sesión
    A->>D: Verificar sesión activa
    D-->>A: Estado sesión
    A-->>W: Usuario autorizado
    W-->>U: Respuesta
```

### Implementación de Sesiones Seguras

```python
# Gestión de sesiones con seguridad avanzada
class SecureSessionManager:
    def __init__(self):
        self.session_config = {
            'duration_normal': 12 * 3600,      # 12 horas
            'duration_remember': 30 * 24 * 3600,  # 30 días
            'rotation_interval': 3600,          # Rotar cada hora
            'max_concurrent': 3                 # Max sesiones concurrentes
        }

    def create_session(self, user_id: int, remember_me: bool = False) -> str:
        """Crear sesión segura"""
        session_id = secrets.token_urlsafe(32)
        duration = (self.session_config['duration_remember']
                   if remember_me
                   else self.session_config['duration_normal'])

        session_data = {
            'user_id': user_id,
            'created_at': datetime.utcnow(),
            'expires_at': datetime.utcnow() + timedelta(seconds=duration),
            'ip_address': request.remote_addr,
            'user_agent': request.headers.get('User-Agent'),
            'csrf_token': secrets.token_hex(16),
            'last_activity': datetime.utcnow()
        }

        # Limpiar sesiones antiguas del usuario
        self._cleanup_user_sessions(user_id)

        # Guardar nueva sesión
        self._store_session(session_id, session_data)

        # Log creación de sesión
        self._log_session_event('created', session_id, user_id)

        return session_id

    def validate_session(self, session_id: str) -> Optional[dict]:
        """Validar y actualizar sesión"""
        session_data = self._get_session(session_id)

        if not session_data:
            return None

        now = datetime.utcnow()

        # Verificar expiración
        if now > session_data['expires_at']:
            self._destroy_session(session_id)
            return None

        # Verificar IP (opcional, puede causar problemas con proxies)
        if self._should_validate_ip() and session_data['ip_address'] != request.remote_addr:
            self._log_session_anomaly('ip_change', session_id, session_data['user_id'])

        # Rotar sesión si es necesario
        if self._should_rotate_session(session_data):
            return self._rotate_session(session_id, session_data)

        # Actualizar última actividad
        session_data['last_activity'] = now
        self._store_session(session_id, session_data)

        return session_data
```

### Control de Acceso Basado en Roles (RBAC)

```python
# Sistema de roles y permisos
class RoleBasedAccessControl:
    def __init__(self):
        self.roles = {
            'admin': {
                'permissions': ['read', 'write', 'delete', 'admin'],
                'resources': ['loans', 'clients', 'users', 'settings', 'reports']
            },
            'manager': {
                'permissions': ['read', 'write'],
                'resources': ['loans', 'clients', 'reports']
            },
            'operator': {
                'permissions': ['read', 'write'],
                'resources': ['loans', 'clients']
            },
            'viewer': {
                'permissions': ['read'],
                'resources': ['loans', 'clients']
            }
        }

    def check_permission(self, user_role: str, resource: str, action: str) -> bool:
        """Verificar permiso específico"""
        role_config = self.roles.get(user_role)

        if not role_config:
            return False

        # Verificar recurso permitido
        if resource not in role_config['resources']:
            return False

        # Verificar acción permitida
        if action not in role_config['permissions']:
            return False

        return True

# Decorador para proteger endpoints
def require_permission(resource: str, action: str):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('login'))

            rbac = RoleBasedAccessControl()
            if not rbac.check_permission(current_user.role, resource, action):
                self._log_access_denied(current_user.id, resource, action)
                abort(403)

            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Uso del decorador
#### 4. Sistema de Claves de Recuperación
El sistema incluye una capa de redundancia para la recuperación de acceso en caso de pérdida de credenciales o bloqueo de cuenta:

- **Claves Maestras Offline**: Los usuarios pueden generar una clave de 32 caracteres criptográficamente segura.
- **Almacenamiento Seguro**: Las claves se almacenan utilizando hashes irreversibles. El sistema solo muestra la clave una vez al momento de la generación.
- **Acciones Críticas**: El uso de la clave de recuperación permite resetear preguntas de seguridad y restablecer contraseñas sin intervención manual del administrador.
- **Audit Logging**: Cada generación y uso de clave de recuperación se registra con metadatos completos (IP, User-Agent, Timestamp).

@app.route('/admin/users')
@require_permission('users', 'admin')
def manage_users():
    return render_template('admin/users.html')
```

## 🔒 Protección de Datos

### Encriptación en Reposo

```python
# Sistema de encriptación para datos sensibles
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

class DataEncryption:
    def __init__(self, master_key: str):
        self.fernet = self._derive_key(master_key)

    def _derive_key(self, master_key: str) -> Fernet:
        """Derivar clave de encriptación"""
        salt = b'stable_salt_for_production_change_this'  # En producción usar salt único
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(master_key.encode()))
        return Fernet(key)

    def encrypt_sensitive_data(self, data: str) -> str:
        """Encriptar datos sensibles"""
        if not data:
            return data

        encrypted = self.fernet.encrypt(data.encode('utf-8'))
        return base64.b64encode(encrypted).decode('utf-8')

    def decrypt_sensitive_data(self, encrypted_data: str) -> str:
        """Desencriptar datos sensibles"""
        if not encrypted_data:
            return encrypted_data

        try:
            encrypted = base64.b64decode(encrypted_data.encode('utf-8'))
            decrypted = self.fernet.decrypt(encrypted)
            return decrypted.decode('utf-8')
        except Exception as e:
            self._log_decryption_error(str(e))
            raise DecryptionError("Failed to decrypt data")

# Configuración en models
class SecureClientModel:
    def __init__(self):
        self.encryption = DataEncryption(os.getenv('ENCRYPTION_KEY'))

    def save_client(self, client_data: dict):
        """Guardar cliente con datos encriptados"""
        # Encriptar campos sensibles
        if 'documento' in client_data:
            client_data['documento'] = self.encryption.encrypt_sensitive_data(client_data['documento'])

        if 'telefono' in client_data:
            client_data['telefono'] = self.encryption.encrypt_sensitive_data(client_data['telefono'])

        # Guardar en base de datos
        return self._save_to_database(client_data)
```

### Protección de Comunicaciones

```python
# Configuración SSL/TLS segura
class SSLConfiguration:
    @staticmethod
    def get_secure_ssl_context():
        """Configuración SSL segura"""
        import ssl

        context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)

        # Configuraciones de seguridad
        context.options |= ssl.OP_NO_SSLv2
        context.options |= ssl.OP_NO_SSLv3
        context.options |= ssl.OP_NO_TLSv1
        context.options |= ssl.OP_NO_TLSv1_1
        context.options |= ssl.OP_SINGLE_DH_USE
        context.options |= ssl.OP_SINGLE_ECDH_USE

        # Cipher suites seguros
        context.set_ciphers('ECDHE+AESGCM:ECDHE+CHACHA20:DHE+AESGCM:DHE+CHACHA20:!aNULL:!MD5:!DSS')

        return context

# Headers de seguridad HTTP
@app.after_request
def add_security_headers(response):
    """Agregar headers de seguridad"""
    security_headers = {
        'Strict-Transport-Security': 'max-age=31536000; includeSubDomains',
        'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'SAMEORIGIN',
        'X-XSS-Protection': '1; mode=block',
        'Content-Security-Policy': "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'",
        'Referrer-Policy': 'strict-origin-when-cross-origin'
    }

    for header, value in security_headers.items():
        response.headers[header] = value

    return response
```

### Protección de Datos Personales (GDPR/CCPA)

```python
# Implementación de derechos GDPR
class PrivacyManager:
    def __init__(self):
        self.data_categories = {
            'personal': ['nombre', 'email', 'telefono', 'direccion'],
            'financial': ['documento', 'ingresos', 'referencias_credito'],
            'behavioral': ['accesos', 'preferencias', 'historial_navegacion']
        }

    def export_user_data(self, user_id: int) -> dict:
        """Derecho a la portabilidad - GDPR Art. 20"""
        user_data = {}

        # Recopilar todos los datos del usuario
        user_data['personal_info'] = self._get_personal_data(user_id)
        user_data['loans'] = self._get_loan_data(user_id)
        user_data['payments'] = self._get_payment_history(user_id)
        user_data['interactions'] = self._get_interaction_logs(user_id)

        # Logs de auditoría
        self._log_data_export(user_id)

        return user_data

    def anonymize_user_data(self, user_id: int):
        """Derecho al olvido - GDPR Art. 17"""
        # Identificar datos a anonimizar
        tables_to_anonymize = [
            ('clientes', 'id'),
            ('prestamos', 'cliente_id'),
            ('abonos', 'prestamo_id'),
            ('logs', 'user_id')
        ]

        with get_db_connection() as conn:
            for table, id_field in tables_to_anonymize:
                # Anonimizar datos personales manteniendo integridad referencial
                self._anonymize_table_data(conn, table, id_field, user_id)

        # Log de anonimización
        self._log_data_anonymization(user_id)

    def _anonymize_table_data(self, conn, table: str, id_field: str, user_id: int):
        """Anonimizar datos específicos de tabla"""
        anonymization_rules = {
            'clientes': {
                'nombre': lambda: f"Cliente_Anonimo_{secrets.token_hex(4)}",
                'email': lambda: f"anonimo_{secrets.token_hex(4)}@example.com",
                'telefono': lambda: "XXX-XXX-XXXX",
                'direccion': lambda: "Dirección anonimizada"
            }
        }

        rules = anonymization_rules.get(table, {})

        for field, generator in rules.items():
            conn.execute(
                f"UPDATE {table} SET {field} = ? WHERE {id_field} = ?",
                (generator(), user_id)
            )
```

## 🔐 Seguridad de Aplicación

### Protección Contra OWASP Top 10

#### 1. Injection (A03:2021)
```python
# Prevención de SQL Injection
class SafeDatabase:
    @staticmethod
    def safe_query(query: str, params: tuple):
        """Query segura con parámetros"""
        with get_db_connection() as conn:
            return conn.execute(query, params).fetchall()

    @staticmethod
    def get_loans_by_client(client_id: int):
        """Ejemplo de query segura"""
        # ✅ SEGURO - Parámetros enlazados
        return SafeDatabase.safe_query(
            "SELECT * FROM prestamos WHERE cliente_id = ? AND estado = ?",
            (client_id, 'activo')
        )

        # ❌ INSEGURO - String concatenation
        # return conn.execute(f"SELECT * FROM prestamos WHERE cliente_id = {client_id}")
```

#### 2. Cryptographic Failures (A02:2021)
```python
# Gestión segura de claves y algoritmos
class CryptographicSecurity:
    @staticmethod
    def generate_secure_password():
        """Generar contraseña segura"""
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        password = ''.join(secrets.choice(alphabet) for _ in range(16))
        return password

    @staticmethod
    def secure_random_token(length: int = 32) -> str:
        """Generar token criptográficamente seguro"""
        return secrets.token_urlsafe(length)

    @staticmethod
    def hash_with_salt(data: str, salt: bytes = None) -> tuple:
        """Hash con salt seguro"""
        if salt is None:
            salt = secrets.token_bytes(32)

        pwdhash = hashlib.pbkdf2_hmac('sha256', data.encode('utf-8'), salt, 100000)
        return pwdhash, salt
```

#### 3. Insecure Design (A04:2021)
```python
# Principios de diseño seguro
class SecureDesign:
    def __init__(self):
        self.security_controls = {
            'authentication': ['multi_factor', 'strong_passwords', 'account_lockout'],
            'authorization': ['rbac', 'least_privilege', 'segregation_of_duties'],
            'data_protection': ['encryption_at_rest', 'encryption_in_transit', 'data_classification']
        }

    def validate_business_logic(self, operation: str, user_context: dict, data: dict):
        """Validación de lógica de negocio"""
        # Ejemplo: Validar que un usuario solo puede ver sus propios préstamos
        if operation == 'view_loan' and data.get('loan_owner') != user_context.get('user_id'):
            raise AuthorizationError("User can only view own loans")

        # Ejemplo: Validar límites de negocio
        if operation == 'create_loan' and data.get('amount') > user_context.get('credit_limit'):
            raise BusinessRuleError("Loan amount exceeds credit limit")
```

#### 4. Security Misconfiguration (A05:2021)
```python
# Configuración segura por defecto
class SecurityConfiguration:
    DEFAULT_CONFIG = {
        'DEBUG': False,
        'TESTING': False,
        'SECRET_KEY': None,  # Must be provided
        'SESSION_COOKIE_SECURE': True,
        'SESSION_COOKIE_HTTPONLY': True,
        'SESSION_COOKIE_SAMESITE': 'Lax',
        'PERMANENT_SESSION_LIFETIME': 12 * 3600,  # 12 hours
        'MAX_CONTENT_LENGTH': 16 * 1024 * 1024,   # 16MB
        'RATE_LIMIT_ENABLED': True,
        'CSRF_ENABLED': True
    }

    def validate_production_config(self, config: dict):
        """Validar configuración de producción"""
        security_checks = [
            ('DEBUG', False, "DEBUG must be False in production"),
            ('SECRET_KEY', lambda x: x and len(x) >= 32, "SECRET_KEY must be strong"),
            ('SESSION_COOKIE_SECURE', True, "Cookies must be secure in production"),
        ]

        for key, expected, message in security_checks:
            if callable(expected):
                if not expected(config.get(key)):
                    raise ConfigurationError(f"Security issue: {message}")
            else:
                if config.get(key) != expected:
                    raise ConfigurationError(f"Security issue: {message}")
```

#### 5. Vulnerable Components (A06:2021)
```python
# Gestión de dependencias seguras
class DependencyManager:
    def __init__(self):
        self.vulnerability_db = self._load_vulnerability_database()

    def check_vulnerable_dependencies(self):
        """Verificar dependencias vulnerables"""
        import pkg_resources

        installed_packages = [d for d in pkg_resources.working_set]
        vulnerable_packages = []

        for package in installed_packages:
            vulnerabilities = self._check_package_vulnerabilities(
                package.project_name,
                package.version
            )

            if vulnerabilities:
                vulnerable_packages.append({
                    'package': package.project_name,
                    'version': package.version,
                    'vulnerabilities': vulnerabilities
                })

        if vulnerable_packages:
            self._alert_vulnerable_dependencies(vulnerable_packages)

        return vulnerable_packages
```

### Secure Coding Practices

```python
# Ejemplo de función segura completa
@app.route('/api/loan/<int:loan_id>', methods=['PUT'])
@login_required
@rate_limit('api')
@validate_csrf
def update_loan(loan_id: int):
    """Actualizar préstamo con todos los controles de seguridad"""

    try:
        # 1. Autorización - verificar acceso al recurso
        if not rbac.check_permission(current_user.role, 'loans', 'write'):
            audit_logger.log_access_denied(current_user.id, 'loans', 'write')
            abort(403)

        # 2. Validación de entrada
        loan_data = request.get_json()
        validated_data = input_validator.validate_and_sanitize(
            loan_data,
            schema=LOAN_UPDATE_SCHEMA
        )

        # 3. Verificación de propiedad del recurso (si no es admin)
        if current_user.role != 'admin':
            existing_loan = loan_repository.find_by_id(loan_id)
            if not existing_loan or existing_loan.owner_id != current_user.id:
                audit_logger.log_unauthorized_access_attempt(
                    current_user.id, 'loan', loan_id
                )
                abort(404)  # No revelar existencia del recurso

        # 4. Validación de lógica de negocio
        business_validator.validate_loan_update(loan_id, validated_data)

        # 5. Actualización con transacción
        with database.transaction():
            updated_loan = loan_service.update_loan(loan_id, validated_data)

            # 6. Auditoría
            audit_logger.log_loan_update(
                user_id=current_user.id,
                loan_id=loan_id,
                changes=validated_data,
                timestamp=datetime.utcnow()
            )

        # 7. Respuesta segura (no exponer datos internos)
        response_data = loan_serializer.to_public_dict(updated_loan)

        return jsonify({
            'status': 'success',
            'data': response_data,
            'message': 'Loan updated successfully'
        }), 200

    except ValidationError as e:
        return jsonify({
            'status': 'error',
            'error_code': 'VALIDATION_ERROR',
            'message': str(e)
        }), 400

    except BusinessRuleError as e:
        return jsonify({
            'status': 'error',
            'error_code': 'BUSINESS_RULE_ERROR',
            'message': str(e)
        }), 422

    except Exception as e:
        # Log error sin exponer detalles internos
        error_id = str(uuid.uuid4())
        security_logger.log_error(error_id, str(e), traceback.format_exc())

        return jsonify({
            'status': 'error',
            'error_code': 'INTERNAL_ERROR',
            'message': 'An internal error occurred',
            'error_id': error_id
        }), 500
```

## 🖥️ Seguridad de Infraestructura

### Hardening del Servidor

```bash
#!/bin/bash
# server_hardening.sh - Script de hardening para Ubuntu/Debian

# 1. Actualizaciones de seguridad
apt update && apt upgrade -y
apt install -y unattended-upgrades

# 2. Configurar firewall
ufw default deny incoming
ufw default allow outgoing
ufw allow ssh
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

# 3. Configurar fail2ban
apt install -y fail2ban
cat > /etc/fail2ban/jail.local <<EOF
[DEFAULT]
bantime = 1h
findtime = 10m
maxretry = 5

[sshd]
enabled = true
port = ssh
logpath = %(sshd_log)s
backend = %(sshd_backend)s

[nginx-http-auth]
enabled = true
filter = nginx-http-auth
logpath = /var/log/nginx/error.log
maxretry = 3

[nginx-req-limit]
enabled = true
filter = nginx-req-limit
logpath = /var/log/nginx/error.log
maxretry = 10
EOF

systemctl enable fail2ban
systemctl start fail2ban

# 4. Hardening SSH
sed -i 's/#PermitRootLogin yes/PermitRootLogin no/' /etc/ssh/sshd_config
sed -i 's/#PasswordAuthentication yes/PasswordAuthentication no/' /etc/ssh/sshd_config
sed -i 's/#PermitEmptyPasswords no/PermitEmptyPasswords no/' /etc/ssh/sshd_config
echo "AllowUsers prestamos" >> /etc/ssh/sshd_config
systemctl restart sshd

# 5. Configurar logrotate
cat > /etc/logrotate.d/prestamos <<EOF
/home/prestamos/logs/*.log {
    daily
    missingok
    rotate 90
    compress
    delaycompress
    notifempty
    create 644 prestamos prestamos
    postrotate
        /bin/kill -USR1 \`cat /var/run/supervisor.pid\` 2>/dev/null || true
    endscript
}
EOF

# 6. Configurar auditd
apt install -y auditd audispd-plugins
cat > /etc/audit/rules.d/prestamos.rules <<EOF
# Monitor accesos a archivos críticos
-w /home/prestamos/Sistema_prestamos_personales/database.sqlite -p rwxa -k database_access
-w /home/prestamos/Sistema_prestamos_personales/.env -p rwxa -k config_access
-w /var/log/nginx/ -p wa -k webserver_logs

# Monitor comandos privilegiados
-a always,exit -F arch=b64 -S execve -F euid=0 -k root_commands
EOF

systemctl enable auditd
systemctl start auditd

echo "✅ Server hardening completed"
```

### Monitoreo de Seguridad

```python
# Sistema de monitoreo de seguridad
class SecurityMonitoringSystem:
    def __init__(self):
        self.monitors = [
            FileIntegrityMonitor(),
            NetworkMonitor(),
            ProcessMonitor(),
            LogMonitor()
        ]
        self.alert_channels = [
            EmailAlerts(),
            SlackAlerts(),
            SMSAlerts()
        ]

    def run_monitoring(self):
        """Ejecutar todos los monitores"""
        while True:
            try:
                for monitor in self.monitors:
                    alerts = monitor.check()

                    for alert in alerts:
                        self._process_alert(alert)

                time.sleep(60)  # Check every minute

            except Exception as e:
                self._log_monitoring_error(str(e))

class FileIntegrityMonitor:
    def __init__(self):
        self.critical_files = [
            '/home/prestamos/Sistema_prestamos_personales/app.py',
            '/home/prestamos/Sistema_prestamos_personales/database.sqlite',
            '/home/prestamos/Sistema_prestamos_personales/.env',
            '/etc/nginx/sites-available/prestamos',
            '/etc/supervisor/conf.d/prestamos.conf'
        ]
        self.file_hashes = {}
        self._calculate_initial_hashes()

    def check(self) -> List[dict]:
        """Verificar integridad de archivos"""
        alerts = []

        for file_path in self.critical_files:
            if not os.path.exists(file_path):
                alerts.append({
                    'type': 'file_missing',
                    'severity': 'critical',
                    'file': file_path,
                    'timestamp': datetime.utcnow()
                })
                continue

            current_hash = self._calculate_file_hash(file_path)
            expected_hash = self.file_hashes.get(file_path)

            if current_hash != expected_hash:
                alerts.append({
                    'type': 'file_modified',
                    'severity': 'high',
                    'file': file_path,
                    'expected_hash': expected_hash,
                    'current_hash': current_hash,
                    'timestamp': datetime.utcnow()
                })

                # Actualizar hash para evitar alertas repetidas
                self.file_hashes[file_path] = current_hash

        return alerts
```

## 📊 Monitoreo y Auditoría

### Sistema de Auditoría Completo

```python
# Sistema de auditoría empresarial
class ComprehensiveAuditSystem:
    def __init__(self):
        self.audit_categories = {
            'authentication': ['login', 'logout', 'failed_login', 'password_change'],
            'authorization': ['access_granted', 'access_denied', 'privilege_escalation'],
            'data_access': ['read', 'create', 'update', 'delete', 'export'],
            'system_events': ['startup', 'shutdown', 'configuration_change'],
            'security_events': ['threat_detected', 'attack_blocked', 'vulnerability_found']
        }

        self.audit_storage = AuditStorage()
        self.compliance_reporter = ComplianceReporter()

    def log_event(self, category: str, event_type: str, details: dict):
        """Registrar evento de auditoría"""
        if category not in self.audit_categories:
            raise ValueError(f"Invalid audit category: {category}")

        if event_type not in self.audit_categories[category]:
            raise ValueError(f"Invalid event type: {event_type} for category: {category}")

        audit_record = {
            'id': str(uuid.uuid4()),
            'timestamp': datetime.utcnow().isoformat(),
            'category': category,
            'event_type': event_type,
            'user_id': details.get('user_id'),
            'session_id': details.get('session_id'),
            'ip_address': details.get('ip_address'),
            'user_agent': details.get('user_agent'),
            'resource_type': details.get('resource_type'),
            'resource_id': details.get('resource_id'),
            'action': details.get('action'),
            'result': details.get('result'),
            'additional_data': details.get('additional_data', {}),
            'risk_level': self._calculate_risk_level(category, event_type, details)
        }

        # Almacenar registro
        self.audit_storage.store(audit_record)

        # Alertas en tiempo real para eventos críticos
        if audit_record['risk_level'] >= 8:
            self._trigger_security_alert(audit_record)

        # Compliance reporting
        self.compliance_reporter.process_record(audit_record)

class AuditStorage:
    def __init__(self):
        self.storage_backends = [
            DatabaseAuditStorage(),
            FileAuditStorage(),
            RemoteAuditStorage()  # Para compliance
        ]

    def store(self, audit_record: dict):
        """Almacenar en múltiples backends"""
        for backend in self.storage_backends:
            try:
                backend.store(audit_record)
            except Exception as e:
                # Log error but continue with other backends
                logger.error(f"Failed to store audit record in {backend.__class__.__name__}: {e}")

# Decorador para auditoría automática
def audit_action(category: str, event_type: str):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            audit_system = ComprehensiveAuditSystem()

            # Preparar datos de auditoría
            audit_details = {
                'user_id': getattr(current_user, 'id', None),
                'session_id': session.get('session_id'),
                'ip_address': request.remote_addr,
                'user_agent': request.headers.get('User-Agent'),
                'function_name': f.__name__,
                'arguments': args,
                'keyword_arguments': kwargs
            }

            try:
                result = f(*args, **kwargs)

                audit_details.update({
                    'result': 'success',
                    'return_value': str(result) if result else None
                })

                audit_system.log_event(category, event_type, audit_details)
                return result

            except Exception as e:
                audit_details.update({
                    'result': 'failure',
                    'error': str(e),
                    'error_type': type(e).__name__
                })

                audit_system.log_event(category, event_type, audit_details)
                raise

        return decorated_function
    return decorator

# Uso del decorador
@app.route('/api/loans', methods=['POST'])
@login_required
@audit_action('data_access', 'create')
def create_loan():
    # Lógica de creación de préstamo
    pass
```

### Dashboard de Seguridad

```python
# Dashboard de métricas de seguridad
class SecurityDashboard:
    def __init__(self):
        self.metrics_calculator = SecurityMetricsCalculator()
        self.threat_analyzer = ThreatAnalyzer()

    def get_security_overview(self, time_range: str = '24h') -> dict:
        """Obtener overview de seguridad"""
        return {
            'threat_level': self._get_current_threat_level(),
            'active_sessions': self._get_active_sessions_count(),
            'failed_logins': self.metrics_calculator.count_failed_logins(time_range),
            'blocked_ips': self._get_blocked_ips_count(),
            'security_alerts': self._get_recent_alerts(time_range),
            'vulnerability_summary': self._get_vulnerability_summary(),
            'compliance_score': self._calculate_compliance_score()
        }

    def get_security_metrics(self, time_range: str = '7d') -> dict:
        """Métricas detalladas de seguridad"""
        return {
            'authentication_metrics': {
                'total_logins': self.metrics_calculator.count_logins(time_range),
                'failed_login_attempts': self.metrics_calculator.count_failed_logins(time_range),
                'unique_users': self.metrics_calculator.count_unique_users(time_range),
                'average_session_duration': self.metrics_calculator.avg_session_duration(time_range)
            },
            'threat_metrics': {
                'blocked_attacks': self.threat_analyzer.count_blocked_attacks(time_range),
                'attack_types': self.threat_analyzer.get_attack_type_distribution(time_range),
                'top_attacking_ips': self.threat_analyzer.get_top_attacking_ips(time_range),
                'geographical_threats': self.threat_analyzer.get_threat_geography(time_range)
            },
            'system_metrics': {
                'uptime_percentage': self._calculate_uptime(time_range),
                'error_rate': self.metrics_calculator.calculate_error_rate(time_range),
                'response_time_p95': self.metrics_calculator.get_response_time_percentile(time_range, 95)
            }
        }
```

## 🚨 Gestión de Incidentes

### Plan de Respuesta a Incidentes

```python
# Sistema de respuesta a incidentes
class IncidentResponseSystem:
    def __init__(self):
        self.severity_levels = {
            'critical': {'sla_minutes': 15, 'escalation_chain': ['security_team', 'management', 'board']},
            'high': {'sla_minutes': 60, 'escalation_chain': ['security_team', 'management']},
            'medium': {'sla_minutes': 240, 'escalation_chain': ['security_team']},
            'low': {'sla_minutes': 1440, 'escalation_chain': ['security_team']}
        }

        self.incident_playbooks = {
            'data_breach': DataBreachPlaybook(),
            'ddos_attack': DDoSPlaybook(),
            'malware_detected': MalwarePlaybook(),
            'insider_threat': InsiderThreatPlaybook(),
            'system_compromise': SystemCompromisePlaybook()
        }

    def handle_incident(self, incident_type: str, incident_data: dict):
        """Manejo automático de incidentes"""
        incident_id = str(uuid.uuid4())

        # Crear registro de incidente
        incident_record = {
            'id': incident_id,
            'type': incident_type,
            'severity': self._determine_severity(incident_type, incident_data),
            'status': 'open',
            'created_at': datetime.utcnow(),
            'data': incident_data,
            'timeline': []
        }

        # Ejecutar playbook correspondiente
        playbook = self.incident_playbooks.get(incident_type)
        if playbook:
            playbook.execute(incident_record)

        # Notificar stakeholders
        self._notify_stakeholders(incident_record)

        # Iniciar investigación
        self._start_investigation(incident_record)

        return incident_id

class DataBreachPlaybook:
    def execute(self, incident_record: dict):
        """Playbook para breach de datos"""
        steps = [
            self._isolate_affected_systems,
            self._assess_scope_of_breach,
            self._preserve_evidence,
            self._notify_authorities,
            self._communicate_to_stakeholders,
            self._implement_containment,
            self._begin_recovery
        ]

        for step in steps:
            try:
                step(incident_record)
                incident_record['timeline'].append({
                    'timestamp': datetime.utcnow(),
                    'action': step.__name__,
                    'status': 'completed'
                })
            except Exception as e:
                incident_record['timeline'].append({
                    'timestamp': datetime.utcnow(),
                    'action': step.__name__,
                    'status': 'failed',
                    'error': str(e)
                })
```

### Notification System

```python
# Sistema de notificaciones de seguridad
class SecurityNotificationSystem:
    def __init__(self):
        self.notification_channels = {
            'email': EmailNotifier(),
            'sms': SMSNotifier(),
            'slack': SlackNotifier(),
            'webhook': WebhookNotifier()
        }

        self.escalation_rules = {
            'critical': ['email', 'sms', 'slack'],
            'high': ['email', 'slack'],
            'medium': ['email'],
            'low': ['email']
        }

    def send_security_alert(self, alert: dict):
        """Enviar alerta de seguridad"""
        severity = alert.get('severity', 'low')
        channels = self.escalation_rules.get(severity, ['email'])

        message = self._format_alert_message(alert)

        for channel_name in channels:
            try:
                channel = self.notification_channels[channel_name]
                channel.send(message, alert['recipients'])
            except Exception as e:
                logger.error(f"Failed to send alert via {channel_name}: {e}")

class EmailNotifier:
    def send(self, message: dict, recipients: list):
        """Enviar notificación por email"""
        # Implementación de envío de email
        pass

class SlackNotifier:
    def send(self, message: dict, recipients: list):
        """Enviar notificación a Slack"""
        # Implementación de webhook Slack
        pass
```

## ⚖️ Cumplimiento Normativo

### GDPR Compliance

```python
# Implementación de cumplimiento GDPR
class GDPRCompliance:
    def __init__(self):
        self.legal_basis = {
            'consent': 'Article 6(1)(a)',
            'contract': 'Article 6(1)(b)',
            'legal_obligation': 'Article 6(1)(c)',
            'vital_interests': 'Article 6(1)(d)',
            'public_task': 'Article 6(1)(e)',
            'legitimate_interests': 'Article 6(1)(f)'
        }

        self.data_categories = {
            'personal': ['name', 'email', 'phone', 'address'],
            'financial': ['income', 'credit_score', 'bank_account'],
            'special': ['biometric', 'health', 'political_opinions']
        }

    def record_processing_activity(self, activity: dict):
        """Registrar actividad de procesamiento (Art. 30)"""
        processing_record = {
            'id': str(uuid.uuid4()),
            'controller': activity.get('controller', 'Sistema de Préstamos'),
            'purpose': activity['purpose'],
            'categories_of_data_subjects': activity['data_subjects'],
            'categories_of_data': activity['data_categories'],
            'recipients': activity.get('recipients', []),
            'third_country_transfers': activity.get('third_countries', []),
            'retention_period': activity.get('retention', 'Business requirement + 3 years'),
            'security_measures': activity.get('security_measures', []),
            'legal_basis': activity['legal_basis'],
            'timestamp': datetime.utcnow()
        }

        self._store_processing_record(processing_record)

    def handle_subject_request(self, request_type: str, data_subject_id: str, request_data: dict):
        """Manejar solicitudes de derechos del sujeto"""
        handlers = {
            'access': self._handle_access_request,       # Art. 15
            'rectification': self._handle_rectification, # Art. 16
            'erasure': self._handle_erasure_request,     # Art. 17
            'restriction': self._handle_restriction,     # Art. 18
            'portability': self._handle_portability,     # Art. 20
            'objection': self._handle_objection         # Art. 21
        }

        handler = handlers.get(request_type)
        if not handler:
            raise ValueError(f"Unknown request type: {request_type}")

        # Log the request
        self._log_subject_request(request_type, data_subject_id, request_data)

        # Execute handler
        return handler(data_subject_id, request_data)

    def _handle_access_request(self, data_subject_id: str, request_data: dict):
        """Manejar solicitud de acceso (Art. 15)"""
        # Compilar todos los datos del sujeto
        personal_data = self._collect_personal_data(data_subject_id)

        response = {
            'confirmation': True,
            'purposes': self._get_processing_purposes(data_subject_id),
            'categories': self._get_data_categories(data_subject_id),
            'recipients': self._get_recipients(data_subject_id),
            'retention_period': self._get_retention_period(data_subject_id),
            'rights': self._get_available_rights(),
            'source': self._get_data_source(data_subject_id),
            'personal_data': personal_data
        }

        # Debe proporcionarse en formato accesible
        return self._format_access_response(response)
```

### PCI DSS Compliance (si se manejan pagos)

```python
# Implementación de cumplimiento PCI DSS
class PCIDSSCompliance:
    def __init__(self):
        self.security_requirements = {
            'firewall_config': 'Requirement 1',
            'default_passwords': 'Requirement 2',
            'cardholder_data_protection': 'Requirement 3',
            'data_transmission_encryption': 'Requirement 4',
            'antivirus_software': 'Requirement 5',
            'secure_systems': 'Requirement 6',
            'access_control': 'Requirement 7',
            'unique_ids': 'Requirement 8',
            'physical_access': 'Requirement 9',
            'network_monitoring': 'Requirement 10',
            'security_testing': 'Requirement 11',
            'security_policy': 'Requirement 12'
        }

    def validate_cardholder_data_environment(self):
        """Validar entorno de datos de tarjetahabientes"""
        # Nota: Este sistema no maneja tarjetas de crédito directamente
        # pero si se implementa, estas validaciones serían necesarias

        validation_results = {}

        # Requirement 3: Protect stored cardholder data
        validation_results['data_encryption'] = self._validate_data_encryption()

        # Requirement 4: Encrypt transmission of cardholder data
        validation_results['transmission_encryption'] = self._validate_transmission_encryption()

        # Requirement 7: Restrict access by business need-to-know
        validation_results['access_control'] = self._validate_access_controls()

        # Requirement 8: Identify and authenticate access
        validation_results['authentication'] = self._validate_authentication()

        return validation_results
```

## 🔧 Configuración Segura

### Checklist de Configuración de Producción

```bash
#!/bin/bash
# security_checklist.sh - Verificación de configuración segura

echo "🔍 Security Configuration Checklist"
echo "=================================="

# 1. Verificar variables de entorno críticas
check_env_var() {
    if [ -z "${!1}" ]; then
        echo "❌ $1 is not set"
        return 1
    else
        echo "✅ $1 is configured"
        return 0
    fi
}

echo "📋 Environment Variables:"
check_env_var "SECRET_KEY"
check_env_var "DATABASE_PATH"
check_env_var "FLASK_ENV"

# 2. Verificar configuración de Flask
echo -e "\n🔧 Flask Configuration:"
if [ "$FLASK_ENV" = "production" ]; then
    echo "✅ FLASK_ENV is set to production"
else
    echo "❌ FLASK_ENV should be 'production' in production"
fi

if [ "$DEBUG" = "false" ] || [ -z "$DEBUG" ]; then
    echo "✅ DEBUG is disabled"
else
    echo "❌ DEBUG should be disabled in production"
fi

# 3. Verificar permisos de archivos
echo -e "\n📁 File Permissions:"
check_file_permissions() {
    local file=$1
    local expected_perm=$2

    if [ -f "$file" ]; then
        actual_perm=$(stat -c "%a" "$file")
        if [ "$actual_perm" = "$expected_perm" ]; then
            echo "✅ $file has correct permissions ($actual_perm)"
        else
            echo "❌ $file has incorrect permissions ($actual_perm, expected: $expected_perm)"
        fi
    else
        echo "❌ $file not found"
    fi
}

check_file_permissions ".env" "600"
check_file_permissions "database.sqlite" "644"

# 4. Verificar configuración SSL
echo -e "\n🔐 SSL Configuration:"
if command -v openssl &> /dev/null; then
    if [ -f "/etc/letsencrypt/live/$(hostname)/fullchain.pem" ]; then
        echo "✅ SSL certificate found"

        # Verificar expiración del certificado
        expiry_date=$(openssl x509 -enddate -noout -in "/etc/letsencrypt/live/$(hostname)/fullchain.pem" | cut -d= -f2)
        echo "📅 Certificate expires: $expiry_date"
    else
        echo "❌ SSL certificate not found"
    fi
else
    echo "⚠️  OpenSSL not available for certificate check"
fi

# 5. Verificar servicios de seguridad
echo -e "\n🛡️ Security Services:"
check_service_status() {
    local service=$1
    if systemctl is-active --quiet "$service"; then
        echo "✅ $service is running"
    else
        echo "❌ $service is not running"
    fi
}

check_service_status "fail2ban"
check_service_status "ufw"

# 6. Verificar configuración de firewall
echo -e "\n🔥 Firewall Configuration:"
if command -v ufw &> /dev/null; then
    ufw_status=$(ufw status | head -1)
    if [[ $ufw_status == *"active"* ]]; then
        echo "✅ UFW firewall is active"
    else
        echo "❌ UFW firewall is not active"
    fi
else
    echo "⚠️  UFW not installed"
fi

echo -e "\n✨ Security check completed!"
```

### Configuración de Secrets Management

```python
# Gestión segura de secretos
class SecretsManager:
    def __init__(self):
        self.secret_sources = {
            'env_vars': EnvironmentVariablesSource(),
            'file': FileSecretSource(),
            'vault': HashicorpVaultSource(),  # Para uso enterprise
            'aws_ssm': AWSParameterStoreSource()  # Para AWS deployments
        }

    def get_secret(self, key: str, source: str = 'env_vars'):
        """Obtener secreto de fuente configurada"""
        secret_source = self.secret_sources.get(source)
        if not secret_source:
            raise ValueError(f"Unknown secret source: {source}")

        secret_value = secret_source.get(key)

        if not secret_value:
            raise SecretNotFoundError(f"Secret '{key}' not found in source '{source}'")

        # Log acceso al secreto (sin el valor)
        self._log_secret_access(key, source)

        return secret_value

    def rotate_secret(self, key: str, source: str = 'env_vars'):
        """Rotar secreto automáticamente"""
        secret_source = self.secret_sources.get(source)

        # Generar nuevo secreto
        new_secret = self._generate_secure_secret(key)

        # Actualizar en la fuente
        secret_source.update(key, new_secret)

        # Log rotación
        self._log_secret_rotation(key, source)

        return new_secret

class EnvironmentVariablesSource:
    def get(self, key: str) -> Optional[str]:
        return os.getenv(key)

    def update(self, key: str, value: str):
        os.environ[key] = value
        # En producción, esto requeriría restart de la aplicación

class FileSecretSource:
    def __init__(self, secrets_file: str = '/etc/prestamos/secrets'):
        self.secrets_file = secrets_file

    def get(self, key: str) -> Optional[str]:
        if not os.path.exists(self.secrets_file):
            return None

        with open(self.secrets_file, 'r') as f:
            for line in f:
                if line.startswith(f"{key}="):
                    return line.split('=', 1)[1].strip()

        return None
```

---

## 📞 Contacto de Seguridad

### Reporte de Vulnerabilidades

**Security Email**: security@prestamos-system.com

**GPG Key**: [Disponible en keyserver]

**Response Time**: 24 horas para vulnerabilidades críticas

### Divulgación Responsable

Seguimos un proceso de divulgación responsable:

1. **Reporte confidencial** a security@prestamos-system.com
2. **Acknowledgment** en 24 horas
3. **Investigación y fix** en 30-90 días según severidad
4. **Divulgación coordinada** tras fix y testing

### Bug Bounty Program

Consideramos implementar un programa de bug bounty para:
- Vulnerabilidades de seguridad críticas
- Bypass de controles de autenticación
- Exposición de datos sensibles
- Vulnerabilidades de inyección

---

Esta documentación de seguridad debe revisarse trimestralmente y actualizarse con cada cambio significativo en el sistema. Para reportar problemas de seguridad, usar únicamente el email de seguridad designado.

**¡La seguridad es responsabilidad de todos! 🛡️**