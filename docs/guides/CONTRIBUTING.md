# Guía de Contribución - Sistema de Gestión de Préstamos

¡Gracias por tu interés en contribuir al Sistema de Gestión de Préstamos! Esta guía te ayudará a participar de manera efectiva en el desarrollo del proyecto.

## 📋 Tabla de Contenidos

- [Código de Conducta](#código-de-conducta)
- [¿Cómo Contribuir?](#cómo-contribuir)
- [Configuración del Entorno de Desarrollo](#configuración-del-entorno-de-desarrollo)
- [Estructura del Proyecto](#estructura-del-proyecto)
- [Estándares de Código](#estándares-de-código)
- [Proceso de Pull Request](#proceso-de-pull-request)
- [Reportar Bugs](#reportar-bugs)
- [Sugerir Nuevas Funcionalidades](#sugerir-nuevas-funcionalidades)
- [Documentación](#documentación)
- [Testing](#testing)
- [Recursos Adicionales](#recursos-adicionales)

## 🤝 Código de Conducta

Este proyecto adhiere a un código de conducta profesional. Al participar, te comprometes a:

- **Ser respetuoso**: Trata a todos los contribuyentes con respeto y profesionalismo
- **Ser inclusivo**: Acepta diferentes perspectivas y experiencias
- **Ser constructivo**: Proporciona feedback constructivo y específico
- **Ser colaborativo**: Trabaja juntos hacia objetivos comunes
- **Ser responsable**: Asume la responsabilidad de tus contribuciones

### Comportamientos Inaceptables

- Lenguaje ofensivo o discriminatorio
- Ataques personales o políticos
- Acoso público o privado
- Publicación de información privada sin consentimiento
- Conducta poco profesional

## 🛠️ ¿Cómo Contribuir?

### Tipos de Contribuciones Bienvenidas

1. **Corrección de Bugs**: Identificar y corregir errores en el código
2. **Nuevas Funcionalidades**: Implementar características que mejoren el sistema
3. **Mejoras de Performance**: Optimizaciones de velocidad y memoria
4. **Documentación**: Mejorar la documentación existente o crear nueva
5. **Testing**: Agregar o mejorar pruebas automatizadas
6. **UI/UX**: Mejoras en la interfaz de usuario y experiencia
7. **Seguridad**: Identificar y corregir vulnerabilidades

### Workflow de Contribución

```mermaid
graph LR
    A[Fork del Repo] --> B[Clone Local]
    B --> C[Crear Branch]
    C --> D[Desarrollar]
    D --> E[Testing]
    E --> F[Commit]
    F --> G[Push Branch]
    G --> H[Pull Request]
    H --> I[Code Review]
    I --> J[Merge]
```

## 🔧 Configuración del Entorno de Desarrollo

### Requisitos Previos

- **Python 3.8+**
- **Git**
- **Editor de código** (VS Code recomendado)
- **SQLite 3**

### Configuración Inicial

```bash
# 1. Fork y clona el repositorio
git clone https://github.com/tu-usuario/Sistema_prestamos_personales.git
cd Sistema_prestamos_personales

# 2. Crea un entorno virtual
python -m venv venv

# 3. Activa el entorno virtual
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate

# 4. Instala las dependencias
pip install -r requirements.txt

# 5. Configura las variables de entorno
cp .env.example .env
# Edita .env con tus configuraciones

# 6. Inicializa la base de datos
python -c "from app.infrastructure.database.schema import init_database; init_database()"

# 7. Ejecuta el setup inicial (Crea usuario admin)
python initial_setup.py

# 8. Verifica la instalación
python app.py
# La aplicación debe iniciarse en http://localhost:5000
```

### Configuración de Pre-commit (Recomendado)

```bash
# Instala pre-commit hooks
pip install pre-commit
pre-commit install

# Ejecuta manualmente
pre-commit run --all-files
```

## 🏗️ Estructura del Proyecto

### Arquitectura General

```
Sistema_prestamos_personales/
├── 📁 app/                     # Núcleo de la aplicación (v2.5.0)
│   ├── 📁 blueprints/          # 12 Módulos de rutas y controladores
│   ├── 📁 domain/              # Entidades y servicios de negocio
│   ├── 📁 infrastructure/      # Repositorios, DB, Seguridad, Logging
│   ├── 📁 services/            # Servicios de aplicación
│   └── 📁 core/                # Configuración global
├── 📁 docs/                    # Documentación técnica exhaustiva
├── 📁 static/                  # Recursos frontend (Design System)
├── 📁 templates/               # Plantillas Jinja2
├── 📄 app.py                   # Entry point (Pattern Factory)
└── 📄 initial_setup.py         # Script de configuración inicial
```

### Módulos Principales

| Módulo | Responsabilidad |
|--------|----------------|
| `app/__init__.py` | Application Factory |
| `app/blueprints/` | 12 módulos de rutas (controladores HTTP) |
| `app/domain/services/` | Lógica de negocio (cálculos financieros, riesgo) |
| `app/infrastructure/database/` | Repositorios y conexión a BD |
| `app/infrastructure/security/` | Autenticación, middleware, permisos |
| `app/services/` | Servicios de aplicación (auditoría, reportes, cache) |

### Base de Datos (18 Tablas)

#### Tablas Core
- `prestamos`: Información de préstamos
- `clientes`: Datos de clientes
- `abonos`: Pagos realizados
- `usuarios`: Sistema de usuarios

#### Tablas de Seguridad
- `security_sessions`: Sesiones activas
- `security_logs`: Auditoría de seguridad
- `active_sessions`: Control de sesiones

#### Tablas de Análisis
- `prestamos_riesgo`: Evaluación de riesgo
- `consolidaciones`: Consolidación de deudas
- `movimientos_proyectados`: Proyecciones financieras

## 📝 Estándares de Código

### Python (Backend)

#### Convenciones de Nomenclatura

```python
# Variables y funciones: snake_case
calcular_interes_compuesto()
monto_total = 15000.00

# Clases: PascalCase
class GestorPrestamos:
    pass

# Constantes: UPPER_SNAKE_CASE
TASA_INTERES_DEFAULT = 0.15
MAX_INTENTOS_LOGIN = 3
```

#### Estructura de Funciones

```python
def calcular_cuota_mensual(monto: float, tasa_mensual: float,
                          num_cuotas: int) -> float:
    """
    Calcula la cuota mensual usando la fórmula de anualidad.

    Args:
        monto: Monto del préstamo
        tasa_mensual: Tasa de interés mensual (decimal)
        num_cuotas: Número total de cuotas

    Returns:
        Cuota mensual calculada

    Raises:
        ValueError: Si los parámetros son inválidos
    """
    if monto <= 0 or tasa_mensual < 0 or num_cuotas <= 0:
        raise ValueError("Parámetros inválidos")

    if tasa_mensual == 0:
        return monto / num_cuotas

    factor = (1 + tasa_mensual) ** num_cuotas
    cuota = monto * (tasa_mensual * factor) / (factor - 1)

    return round(cuota, 2)
```

#### Manejo de Base de Datos

```python
# Siempre usar context managers
def obtener_prestamo(prestamo_id: int) -> Optional[Dict]:
    """Obtiene un préstamo por ID."""
    with obtener_conexion_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM prestamos
            WHERE id = ? AND activo = 1
        """, (prestamo_id,))

        prestamo = cursor.fetchone()
        return dict(prestamo) if prestamo else None

# Transacciones para operaciones múltiples
def crear_prestamo_con_cliente(datos_cliente: Dict,
                              datos_prestamo: Dict) -> int:
    """Crea cliente y préstamo en una transacción."""
    with obtener_conexion_db() as conn:
        try:
            # Insertar cliente
            cliente_id = insertar_cliente(conn, datos_cliente)

            # Insertar préstamo
            datos_prestamo['cliente_id'] = cliente_id
            prestamo_id = insertar_prestamo(conn, datos_prestamo)

            conn.commit()
            return prestamo_id

        except Exception as e:
            conn.rollback()
            raise
```

### Frontend (HTML/CSS/JS)

#### CSS (ITCSS + BEM)

```css
/* Estructura ITCSS */
/* 1. Settings: Variables y configuraciones */
:root {
  --primary-color: #2563eb;
  --success-color: #059669;
  --danger-color: #dc2626;
  --border-radius: 0.5rem;
}

/* 2. Tools: Mixins y funciones */
/* 3. Generic: Reset y normalize */
/* 4. Elements: Elementos HTML base */
/* 5. Objects: Patrones de diseño */
/* 6. Components: Componentes UI */

/* Nomenclatura BEM */
.loan-card {                    /* Block */
  padding: 1rem;
  border: 1px solid var(--border-color);
  border-radius: var(--border-radius);
}

.loan-card__header {            /* Element */
  font-weight: 600;
  margin-bottom: 0.5rem;
}

.loan-card--featured {          /* Modifier */
  border-color: var(--primary-color);
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}

.loan-card__amount--overdue {   /* Element + Modifier */
  color: var(--danger-color);
  font-weight: 700;
}
```

#### JavaScript

```javascript
// Módulos ES6
class LoanCalculator {
    constructor(config) {
        this.config = {
            defaultRate: 0.15,
            maxTermMonths: 60,
            ...config
        };
    }

    /**
     * Calcula la cuota mensual del préstamo
     * @param {number} amount - Monto del préstamo
     * @param {number} rate - Tasa de interés anual
     * @param {number} termMonths - Plazo en meses
     * @returns {number} Cuota mensual
     */
    calculateMonthlyPayment(amount, rate, termMonths) {
        const monthlyRate = rate / 12;

        if (monthlyRate === 0) {
            return amount / termMonths;
        }

        const factor = Math.pow(1 + monthlyRate, termMonths);
        return (amount * monthlyRate * factor) / (factor - 1);
    }

    /**
     * Genera tabla de amortización
     * @param {Object} loanData - Datos del préstamo
     * @returns {Array} Tabla de amortización
     */
    generateAmortizationTable(loanData) {
        const { amount, rate, termMonths } = loanData;
        const monthlyPayment = this.calculateMonthlyPayment(amount, rate, termMonths);
        const table = [];

        let balance = amount;
        const monthlyRate = rate / 12;

        for (let month = 1; month <= termMonths; month++) {
            const interest = balance * monthlyRate;
            const principal = monthlyPayment - interest;
            balance -= principal;

            table.push({
                month,
                payment: monthlyPayment,
                principal: principal,
                interest: interest,
                balance: Math.max(0, balance)
            });
        }

        return table;
    }
}

// Uso del módulo
const calculator = new LoanCalculator();
const monthlyPayment = calculator.calculateMonthlyPayment(100000, 0.15, 12);
```

### HTML Templates

```html
<!-- Estructura base con accesibilidad -->
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}Sistema de Préstamos{% endblock %}</title>

    <!-- Meta tags para PWA -->
    <meta name="description" content="{% block description %}Sistema de gestión de préstamos personales{% endblock %}">
    <meta name="theme-color" content="#2563eb">
    <link rel="manifest" href="{{ url_for('static', filename='manifest.json') }}">

    <!-- Estilos -->
    <link rel="stylesheet" href="{{ url_for('static', filename='css/app.css') }}">
    {% block extra_css %}{% endblock %}
</head>
<body data-theme="light">
    <!-- Skip to main content para accesibilidad -->
    <a href="#main-content" class="skip-link">Ir al contenido principal</a>

    <header class="header" role="banner">
        <!-- Navegación accesible -->
        <nav class="nav" role="navigation" aria-label="Navegación principal">
            <!-- Contenido de navegación -->
        </nav>
    </header>

    <main id="main-content" class="main" role="main">
        {% block content %}{% endblock %}
    </main>

    <footer class="footer" role="contentinfo">
        <!-- Pie de página -->
    </footer>

    <!-- Scripts -->
    <script src="{{ url_for('static', filename='js/app.js') }}"></script>
    {% block extra_js %}{% endblock %}
</body>
</html>
```

## 🔄 Proceso de Pull Request

### 1. Preparación

```bash
# Crear rama para la feature
git checkout -b feature/nueva-funcionalidad

# O para bug fix
git checkout -b fix/corregir-calculo-interes
```

### 2. Desarrollo

- Implementa los cambios siguiendo los estándares de código
- Asegúrate de que el código compile sin errores
- Añade comentarios donde sea necesario
- Actualiza la documentación si es relevante

### 3. Testing

```bash
# Ejecuta las pruebas existentes
python -c "import app; print('✅ Import successful')"

# Prueba módulos individuales
python db_optimizer.py
python security_validator.py

# Verifica las dependencias
pip check

# Prueba la aplicación manualmente
python app.py
```

### 4. Commit

```bash
# Commits descriptivos siguiendo convenciones
git add .
git commit -m "feat: añadir cálculo de interés compuesto

- Implementar función calcular_interes_compuesto()
- Añadir validaciones para parámetros de entrada
- Actualizar documentación en utils.py
- Agregar ejemplos de uso

Closes #123"
```

#### Convenciones de Commit

- `feat:` Nueva funcionalidad
- `fix:` Corrección de bug
- `docs:` Cambios en documentación
- `style:` Cambios de formato (no afectan código)
- `refactor:` Refactorización de código
- `test:` Añadir o corregir pruebas
- `chore:` Tareas de mantenimiento

### 5. Pull Request

#### Template de PR

```markdown
## 📋 Descripción

Brief descripción de los cambios implementados.

## 🔄 Tipo de Cambio

- [ ] Bug fix (cambio que corrige un problema)
- [ ] Nueva funcionalidad (cambio que añade funcionalidad)
- [ ] Breaking change (cambio que rompe compatibilidad)
- [ ] Mejora de documentación

## ✅ Testing

- [ ] Las pruebas existentes pasan
- [ ] Se añadieron pruebas para nuevas funcionalidades
- [ ] Se verificó manualmente el funcionamiento

## 📝 Checklist

- [ ] El código sigue los estándares del proyecto
- [ ] Se realizó self-review del código
- [ ] Se añadieron comentarios en código complejo
- [ ] Se actualizó la documentación
- [ ] Los commits siguen las convenciones
- [ ] No se introducen vulnerabilidades de seguridad

## 📸 Screenshots (si aplica)

Capturas de pantalla de cambios visuales.

## 🔗 Issues Relacionados

Closes #123
Related to #456
```

### 6. Code Review

#### Criterios de Revisión

- **Funcionalidad**: ¿El código hace lo que debe hacer?
- **Legibilidad**: ¿Es fácil de entender?
- **Mantenibilidad**: ¿Es fácil de modificar en el futuro?
- **Performance**: ¿Es eficiente?
- **Seguridad**: ¿Introduce vulnerabilidades?
- **Testing**: ¿Está adecuadamente probado?

#### Proceso de Review

1. **Revisor asignado** revisa el código
2. **Comentarios** se realizan en líneas específicas
3. **Discusión** de cambios necesarios
4. **Aprobación** una vez resueltos los comentarios
5. **Merge** a la rama principal

## 🐛 Reportar Bugs

### Template de Bug Report

```markdown
## 🐛 Descripción del Bug

Descripción clara y concisa del problema.

## 🔄 Pasos para Reproducir

1. Ir a '...'
2. Hacer clic en '...'
3. Desplazarse hasta '...'
4. Ver error

## ✅ Comportamiento Esperado

Descripción de lo que esperabas que ocurriera.

## 🚨 Comportamiento Actual

Descripción de lo que ocurre actualmente.

## 📸 Screenshots

Si aplica, añade capturas de pantalla.

## 🖥️ Información del Entorno

- OS: [ej. Windows 10, Ubuntu 20.04]
- Navegador: [ej. Chrome 96, Firefox 95]
- Versión de Python: [ej. 3.9.7]
- Versión de Flask: [ej. 2.3.3]

## 📋 Información Adicional

Cualquier otra información que pueda ser útil.

## 🔍 Logs de Error

```
Copia aquí los logs de error si los hay
```
```

### Severidad de Bugs

- **Critical**: Sistema no funciona, pérdida de datos
- **High**: Funcionalidad principal afectada
- **Medium**: Funcionalidad secundaria afectada
- **Low**: Problemas menores, mejoras de UX

## 💡 Sugerir Nuevas Funcionalidades

### Template de Feature Request

```markdown
## 🚀 Feature Request

### 📋 ¿Está relacionado con un problema? Describe.

Descripción clara del problema que resuelve esta funcionalidad.

### 💡 Describe la Solución que te Gustaría

Descripción clara y concisa de lo que quieres que ocurra.

### 🔄 Describe Alternativas Consideradas

Descripción de soluciones alternativas o funcionalidades consideradas.

### 📋 Información Adicional

Cualquier otra información o screenshot sobre la funcionalidad.

### 🎯 Casos de Uso

- Como [tipo de usuario], quiero [funcionalidad] para [beneficio]
- Escenario específico donde sería útil

### 💼 Impacto en el Negocio

- Mejora en eficiencia: X%
- Reducción de errores: Y%
- Ahorro de tiempo: Z minutos/proceso
```

### Proceso de Evaluación

1. **Revisión inicial**: ¿Encaja con la visión del producto?
2. **Análisis técnico**: ¿Es técnicamente viable?
3. **Priorización**: ¿Qué tan importante es?
4. **Planificación**: ¿Cuándo se puede implementar?
5. **Asignación**: ¿Quién puede trabajar en esto?

## 📚 Documentación

### Tipos de Documentación

1. **Código**: Comentarios inline y docstrings
2. **API**: Documentación de endpoints y parámetros
3. **Usuario**: Guías de uso del sistema
4. **Desarrollador**: Arquitectura y patrones
5. **Despliegue**: Instrucciones de instalación

### Estándares de Documentación

#### Docstrings Python

```python
def calcular_tabla_amortizacion(monto: float, tasa_anual: float,
                               num_cuotas: int,
                               fecha_inicio: datetime) -> List[Dict]:
    """
    Genera una tabla de amortización para un préstamo.

    Esta función calcula la distribución de capital e intereses
    para cada cuota del préstamo, utilizando el método de
    cuotas fijas (sistema francés).

    Args:
        monto: Monto total del préstamo en pesos.
        tasa_anual: Tasa de interés anual como decimal (ej. 0.15 = 15%).
        num_cuotas: Número total de cuotas del préstamo.
        fecha_inicio: Fecha de inicio del préstamo.

    Returns:
        Lista de diccionarios, cada uno representando una cuota:
        [
            {
                'numero_cuota': 1,
                'fecha_vencimiento': datetime,
                'cuota_fija': 8500.50,
                'interes': 1250.00,
                'capital': 7250.50,
                'saldo_pendiente': 92749.50
            },
            ...
        ]

    Raises:
        ValueError: Si algún parámetro es inválido.
        TypeError: Si los tipos de parámetros son incorrectos.

    Example:
        >>> from datetime import datetime
        >>> tabla = calcular_tabla_amortizacion(
        ...     monto=100000.0,
        ...     tasa_anual=0.15,
        ...     num_cuotas=12,
        ...     fecha_inicio=datetime(2024, 1, 1)
        ... )
        >>> print(f"Primera cuota: ${tabla[0]['cuota_fija']:.2f}")
        Primera cuota: $8500.50

    Note:
        Esta función asume que los pagos se realizan mensualmente.
        Para otros períodos, ajustar la tasa correspondientemente.

    See Also:
        - calcular_cuota_fija(): Para calcular solo la cuota mensual
        - validar_parametros_prestamo(): Para validar parámetros
    """
    # Validación de parámetros
    if monto <= 0:
        raise ValueError("El monto debe ser mayor que cero")
    if tasa_anual < 0:
        raise ValueError("La tasa de interés no puede ser negativa")
    if num_cuotas <= 0:
        raise ValueError("El número de cuotas debe ser mayor que cero")
    if not isinstance(fecha_inicio, datetime):
        raise TypeError("fecha_inicio debe ser un objeto datetime")

    # Implementación de la función...
```

#### Comentarios en JavaScript

```javascript
/**
 * Maneja la validación de formularios de préstamos
 * @class LoanFormValidator
 */
class LoanFormValidator {
    /**
     * Crea una instancia del validador
     * @param {HTMLFormElement} form - El formulario a validar
     * @param {Object} options - Opciones de configuración
     * @param {boolean} options.realTimeValidation - Validación en tiempo real
     * @param {string} options.errorClass - Clase CSS para errores
     */
    constructor(form, options = {}) {
        this.form = form;
        this.options = {
            realTimeValidation: true,
            errorClass: 'field-error',
            ...options
        };

        this.init();
    }

    /**
     * Valida el monto del préstamo
     * @param {string} amount - Monto como string
     * @returns {Object} Resultado de validación
     * @returns {boolean} returns.isValid - Si el monto es válido
     * @returns {string} returns.message - Mensaje de error si aplica
     */
    validateAmount(amount) {
        const numericAmount = parseFloat(amount);

        // Verificar que sea un número válido
        if (isNaN(numericAmount)) {
            return {
                isValid: false,
                message: 'El monto debe ser un número válido'
            };
        }

        // Verificar rango mínimo
        if (numericAmount < this.MIN_AMOUNT) {
            return {
                isValid: false,
                message: `El monto mínimo es $${this.MIN_AMOUNT.toLocaleString()}`
            };
        }

        // Verificar rango máximo
        if (numericAmount > this.MAX_AMOUNT) {
            return {
                isValid: false,
                message: `El monto máximo es $${this.MAX_AMOUNT.toLocaleString()}`
            };
        }

        return { isValid: true };
    }
}
```

#### Documentación de APIs

```markdown
### POST /api/prestamos

Crea un nuevo préstamo en el sistema.

#### Request

```json
{
  "cliente_id": 123,
  "monto": 50000.00,
  "tasa_interes": 15.0,
  "numero_cuotas": 12,
  "fecha_inicio": "2024-01-15",
  "observaciones": "Préstamo para negocio familiar"
}
```

#### Response

**Success (201 Created)**

```json
{
  "success": true,
  "data": {
    "id": 456,
    "numero_prestamo": "PRE-2024-00456",
    "cliente": {
      "id": 123,
      "nombre": "Juan Pérez",
      "cedula": "12345678"
    },
    "monto": 50000.00,
    "tasa_interes": 15.0,
    "numero_cuotas": 12,
    "cuota_mensual": 4507.46,
    "fecha_inicio": "2024-01-15",
    "fecha_fin": "2024-12-15",
    "estado": "activo",
    "saldo_pendiente": 50000.00,
    "created_at": "2024-01-01T10:30:00Z",
    "observaciones": "Préstamo para negocio familiar"
  },
  "message": "Préstamo creado exitosamente"
}
```

#### Parámetros

| Campo | Tipo | Requerido | Descripción |
|-------|------|-----------|-------------|
| cliente_id | integer | Sí | ID del cliente existente |
| monto | number | Sí | Monto del préstamo (min: $10,000, max: $500,000) |
| tasa_interes | number | Sí | Tasa de interés anual (0-100) |
| numero_cuotas | integer | Sí | Número de cuotas (1-60) |
| fecha_inicio | string | Sí | Fecha de inicio en formato YYYY-MM-DD |
| observaciones | string | No | Observaciones adicionales (max: 500 chars) |

#### Errores Posibles

- `400 Bad Request`: Datos inválidos
- `401 Unauthorized`: No autenticado
- `403 Forbidden`: Sin permisos
- `404 Not Found`: Cliente no existe
- `409 Conflict`: Cliente tiene préstamo activo
- `500 Internal Server Error`: Error del servidor
```

## 🧪 Testing

### Estrategia de Testing

#### 1. Testing Manual

```bash
# Verificar funcionalidad básica
python app.py
# Navegar a http://localhost:5000
# Probar login con credenciales por defecto
# Crear cliente de prueba
# Crear préstamo de prueba
# Realizar pago de prueba
# Verificar cálculos

# Verificar módulos individuales
python db_optimizer.py
python security_validator.py
python -c "from utils import calcular_cuota_mensual; print(calcular_cuota_mensual(100000, 0.15, 12))"
```

#### 2. Testing de Integración

```python
# test_integration.py
import sqlite3
import tempfile
import os
from app import create_app
from app.infrastructure.database.schema import init_database

class TestIntegration:
    def setUp(self):
        """Configurar entorno de prueba"""
        self.db_fd, db_path = tempfile.mkstemp()
        self.app = create_app()
        self.app.config['DATABASE_PATH'] = db_path
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

        with self.app.app_context():
            init_database()

    def tearDown(self):
        """Limpiar después de pruebas"""
        os.close(self.db_fd)
        os.unlink(app.config['DATABASE'])

    def test_loan_creation_workflow(self):
        """Probar flujo completo de creación de préstamo"""
        # 1. Login
        response = self.app.post('/login', data={
            'username': 'admin',
            'password': '55118189'
        })
        assert response.status_code == 302  # Redirect después de login

        # 2. Crear cliente
        response = self.app.post('/nuevo_cliente', data={
            'cedula': '12345678',
            'nombre': 'Juan Test',
            'telefono': '1234567890',
            'direccion': 'Calle Test 123'
        })
        assert response.status_code == 302

        # 3. Crear préstamo
        response = self.app.post('/nuevo', data={
            'cedula_cliente': '12345678',
            'monto': '100000',
            'tasa_interes': '15',
            'numero_cuotas': '12'
        })
        assert response.status_code == 302

        # 4. Verificar préstamo creado
        response = self.app.get('/dashboard')
        assert b'Juan Test' in response.data
        assert b'100,000' in response.data
```

#### 3. Testing de Seguridad

```python
def test_security_features():
    """Pruebas de seguridad básicas"""

    # Test SQL Injection
    malicious_input = "'; DROP TABLE prestamos; --"
    response = app.test_client().post('/buscar', data={
        'query': malicious_input
    })
    # Verificar que la tabla sigue existiendo
    assert table_exists('prestamos')

    # Test XSS
    xss_payload = "<script>alert('xss')</script>"
    response = app.test_client().post('/nuevo_cliente', data={
        'nombre': xss_payload
    })
    # Verificar que el script no se ejecuta
    assert b'<script>' not in response.data

    # Test Rate Limiting
    for i in range(25):  # Más del límite de 20
        response = app.test_client().post('/login', data={
            'username': 'wrong',
            'password': 'wrong'
        })

    # La respuesta 21+ debería ser rate limited
    assert response.status_code == 429
```

### Testing Checklist

- [ ] **Funcionalidad Core**
  - [ ] Login/Logout funciona
  - [ ] CRUD de clientes funciona
  - [ ] CRUD de préstamos funciona
  - [ ] Cálculos matemáticos son correctos
  - [ ] Pagos se registran correctamente

- [ ] **Seguridad**
  - [ ] Autenticación requerida en rutas protegidas
  - [ ] Rate limiting funciona
  - [ ] Input sanitization previene XSS
  - [ ] SQL injection es prevenida
  - [ ] Headers de seguridad están presentes

- [ ] **Performance**
  - [ ] Páginas cargan en <3 segundos
  - [ ] Base de datos no se bloquea
  - [ ] Cache funciona correctamente
  - [ ] Conexiones se liberan apropiadamente

- [ ] **Usabilidad**
  - [ ] Formularios validan correctamente
  - [ ] Mensajes de error son claros
  - [ ] Navegación es intuitiva
  - [ ] Responsive design funciona

## 📖 Recursos Adicionales

### Documentación Oficial

- [Flask Documentation](https://flask.palletsprojects.com/)
- [SQLite Documentation](https://sqlite.org/docs.html)
- [Python Style Guide (PEP 8)](https://pep8.org/)
- [HTML5 Specification](https://html.spec.whatwg.org/)
- [CSS Guidelines](https://cssguidelin.es/)
- [JavaScript Best Practices](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide)

### Herramientas Útiles

#### Desarrollo
- **Visual Studio Code**: Editor recomendado
- **Git**: Control de versiones
- **Chrome DevTools**: Debugging frontend
- **DB Browser for SQLite**: Explorar base de datos

#### Extensions VS Code Recomendadas
- **Python**: Soporte completo para Python
- **Flask Snippets**: Snippets para Flask
- **HTML CSS Support**: Autocompletado CSS en HTML
- **JavaScript (ES6) code snippets**: Snippets ES6
- **SQLite Viewer**: Ver archivos SQLite
- **Git Graph**: Visualizar historial Git

#### Online Tools
- **RegExr**: Testing de expresiones regulares
- **JSON Formatter**: Formatear JSON
- **CSS Grid Generator**: Generar layouts CSS Grid
- **Can I Use**: Compatibilidad de navegadores

### Comunidad y Soporte

#### Canales de Comunicación
- **Issues de GitHub**: Para bugs y feature requests
- **Discussions**: Para preguntas generales
- **Wiki**: Documentación adicional

#### Mejores Prácticas de Comunicación
- **Sé específico**: Proporciona detalles completos
- **Sé paciente**: Las respuestas pueden tomar tiempo
- **Sé respetuoso**: Mantén un tono profesional
- **Busca primero**: Revisa si ya existe una solución

### Roadmap del Proyecto

#### Versión Actual (v1.0)
- ✅ Sistema básico de préstamos
- ✅ Autenticación y seguridad
- ✅ PWA funcional
- ✅ Reportes básicos

#### Próximas Versiones

**v1.1 - Mejoras de UX**
- [ ] Dashboard mejorado con gráficos
- [ ] Notificaciones push
- [ ] Modo offline avanzado
- [ ] API REST completa

**v1.2 - Integraciones**
- [ ] Integración con bancos
- [ ] Pasarela de pagos
- [ ] Sistema de notificaciones SMS
- [ ] Exportar a Excel avanzado

**v2.0 - Escalabilidad**
- [ ] Soporte multi-tenancy
- [ ] Microservicios
- [ ] Base de datos PostgreSQL
- [ ] Sistema de auditoría avanzado

### Glosario de Términos

| Término | Definición |
|---------|------------|
| **Amortización** | Proceso de reducir una deuda a través de pagos regulares |
| **API REST** | Interfaz de programación de aplicaciones que sigue principios REST |
| **BEM** | Metodología de nomenclatura CSS (Block Element Modifier) |
| **CRUD** | Create, Read, Update, Delete - operaciones básicas de datos |
| **ITCSS** | Arquitectura CSS (Inverted Triangle CSS) |
| **PWA** | Progressive Web App - aplicación web con funcionalidades nativas |
| **Rate Limiting** | Técnica para limitar el número de requests por tiempo |
| **SQLite** | Sistema de gestión de base de datos relacional ligero |
| **XSS** | Cross-Site Scripting - vulnerabilidad de seguridad web |

---

## 🎯 Conclusión

Contribuir a este proyecto es una oportunidad de aprender y mejorar un sistema que ayuda a gestionar préstamos de manera eficiente y segura. Tu contribución, sin importar su tamaño, es valiosa para la comunidad.

**Recuerda:**
- Seguir los estándares de código establecidos
- Documentar tus cambios adecuadamente
- Probar tu código antes de enviarlo
- Ser paciente durante el proceso de revisión
- Hacer preguntas cuando tengas dudas

¡Gracias por contribuir al Sistema de Gestión de Préstamos! 🚀

---

**Última actualización**: Enero 2024
**Versión del documento**: 1.0