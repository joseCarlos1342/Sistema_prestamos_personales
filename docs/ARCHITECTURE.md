# Arquitectura del Sistema

## Sistema de Gestión de Préstamos Personales

---

## Diagrama de Alto Nivel

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              CLIENTE (Browser/PWA)                          │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │  Templates  │  │  CSS/JS    │  │    PWA      │  │   Service Worker    │ │
│  │   Jinja2    │  │  Modules   │  │  Manifest   │  │   Cache + Offline   │ │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           SERVIDOR (Flask Application)                       │
│                                                                              │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                    CAPA DE PRESENTACIÓN (Blueprints)                 │   │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────────────┐ │   │
│  │  │  auth   │ │dashboard│ │  loans  │ │payments │ │ api (REST)      │ │   │
│  │  │ Login   │ │ Views   │ │ CRUD    │ │ CRUD    │ │ Search/Lazy     │ │   │
│  │  └─────────┘ └─────────┘ └─────────┘ └─────────┘ └─────────────────┘ │   │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────────────┐ │   │
│  │  │ clients │ │cashflow │ │  risk   │ │  admin  │ │ refinancing     │ │   │
│  │  │ Perfiles│ │ Flujo   │ │ Panel   │ │ Config  │ │ Consolidación   │ │   │
│  │  └─────────┘ └─────────┘ └─────────┘ └─────────┘ └─────────────────┘ │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                      │                                       │
│                                      ▼                                       │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                    CAPA DE SERVICIOS (Application)                   │   │
│  │  ┌───────────────┐  ┌───────────────┐  ┌───────────────────────────┐ │   │
│  │  │ RiskService   │  │ AuditService  │  │ OptimizationService       │ │   │
│  │  │ Scoring/Alertas│  │ Logs/Tracking │  │ Cache/Performance         │ │   │
│  │  └───────────────┘  └───────────────┘  └───────────────────────────┘ │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                      │                                       │
│                                      ▼                                       │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                    CAPA DE DOMINIO (Business Logic)                  │   │
│  │  ┌───────────────────────┐  ┌────────────────────────────────────┐   │   │
│  │  │      ENTITIES         │  │          DOMAIN SERVICES           │   │   │
│  │  │  • Prestamo           │  │  • LoanService (cálculos)          │   │   │
│  │  │  • Cliente            │  │  • PaymentService (abonos)         │   │   │
│  │  │  • Pago               │  │  • ClientService (perfiles)        │   │   │
│  │  │  • Consolidacion      │  │  • StatisticsService (reportes)    │   │   │
│  │  │  • FlujoDiario        │  │  • CashflowService (flujo caja)    │   │   │
│  │  └───────────────────────┘  └────────────────────────────────────┘   │   │
│  │  ┌───────────────────────────────────────────────────────────────┐   │   │
│  │  │                          VALIDATORS                           │   │   │
│  │  │  Validación de datos, reglas de negocio, restricciones       │   │   │
│  │  └───────────────────────────────────────────────────────────────┘   │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                      │                                       │
│                                      ▼                                       │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                   CAPA DE INFRAESTRUCTURA                            │   │
│  │  ┌───────────────┐  ┌───────────────┐  ┌───────────────────────────┐ │   │
│  │  │   DATABASE    │  │   SECURITY    │  │        LOGGING            │ │   │
│  │  │ • Schema      │  │ • Auth        │  │ • Logger                  │ │   │
│  │  │ • Pool        │  │ • Middleware  │  │ • Rotation                │ │   │
│  │  │ • Repositories│  │ • CSRF/CSP    │  │                           │ │   │
│  │  └───────────────┘  └───────────────┘  └───────────────────────────┘ │   │
│  │  ┌───────────────┐  ┌───────────────────────────────────────────────┐ │   │
│  │  │    BACKUP     │  │                  PDF GENERATION              │ │   │
│  │  │ • Automático  │  │  WeasyPrint (HTML → PDF)                     │ │   │
│  │  │ • Encriptado  │  │                                              │ │   │
│  │  └───────────────┘  └───────────────────────────────────────────────┘ │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                            ALMACENAMIENTO                                    │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │                         SQLite Database                                │  │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐ │  │
│  │  │clientes  │ │prestamos │ │  pagos   │ │flujo_caja│ │consolidacion │ │  │
│  │  │telefono  │ │monto     │ │monto     │ │ingresos  │ │prestamos_ids │ │  │
│  │  │direccion │ │tasa      │ │fecha     │ │egresos   │ │condiciones   │ │  │
│  │  │notas     │ │cuotas    │ │tipo      │ │saldo     │ │estado        │ │  │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └──────────────┘ │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Flujo de Datos

```
Usuario → Browser → Flask (Blueprint) → Service → Domain → Repository → SQLite
                ↓
         Response ← Template ← Data ←──────────────────────────────────────┘
```

---

## Componentes Principales

### 1. Blueprints (12 módulos)

| Blueprint     | Responsabilidad             |
| ------------- | --------------------------- |
| auth          | Login, logout, recuperación |
| dashboard     | Vista principal, calendario |
| loans         | CRUD préstamos              |
| payments      | Registro de pagos           |
| clients       | Perfiles de clientes        |
| cashflow      | Flujo de caja               |
| risk          | Panel de riesgo             |
| admin         | Configuración sistema       |
| api           | Endpoints REST              |
| pwa           | Manifest, offline           |
| consolidation | Consolidación deudas        |
| refinancing   | Refinanciamiento            |

### 2. Domain Services

| Servicio          | Función                     |
| ----------------- | --------------------------- |
| LoanService       | Cálculos de interés, cuotas |
| PaymentService    | Procesamiento de abonos     |
| RiskService       | Scoring, alertas de mora    |
| StatisticsService | Reportes, métricas          |
| CashflowService   | Proyecciones financieras    |

### 3. Infrastructure

| Componente | Tecnología                     |
| ---------- | ------------------------------ |
| Database   | SQLite + Connection Pool       |
| Auth       | Flask-Login + bcrypt           |
| Security   | CSRF, CSP, Rate Limiting       |
| PDF        | WeasyPrint                     |
| Cache      | In-memory + Context Processors |

---

## Seguridad

```
┌─────────────────────────────────────────────────────────────┐
│                    CAPAS DE SEGURIDAD                        │
│                                                              │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  1. Rate Limiting (login: 5 intentos / 15 min)         │ │
│  └────────────────────────────────────────────────────────┘ │
│                           ▼                                  │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  2. CSRF Protection (Flask-WTF en todos los forms)     │ │
│  └────────────────────────────────────────────────────────┘ │
│                           ▼                                  │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  3. CSP Headers (Content Security Policy estricto)     │ │
│  └────────────────────────────────────────────────────────┘ │
│                           ▼                                  │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  4. Input Validation (WTForms + bleach sanitization)   │ │
│  └────────────────────────────────────────────────────────┘ │
│                           ▼                                  │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  5. Password Hashing (bcrypt con salt)                 │ │
│  └────────────────────────────────────────────────────────┘ │
│                           ▼                                  │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  6. Audit Logging (todas las acciones críticas)        │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

---

## Stack Tecnológico

| Capa         | Tecnología                                  |
| ------------ | ------------------------------------------- |
| **Frontend** | HTML5, CSS3 (vanilla), JavaScript (vanilla) |
| **Backend**  | Python 3.11, Flask 2.3                      |
| **Database** | SQLite 3                                    |
| **PDF**      | WeasyPrint                                  |
| **PWA**      | Service Worker, IndexedDB                   |
| **Security** | bcrypt, Flask-WTF, bleach                   |
| **Hosting**  | PythonAnywhere                              |
