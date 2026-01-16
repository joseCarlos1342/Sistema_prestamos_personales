# Architecture Decision Records (ADR)

## Sistema de Gestión de Préstamos

Este documento registra las decisiones arquitectónicas importantes del proyecto.

---

## ADR-001: Flask como Framework Web

**Estado:** Aceptado  
**Fecha:** 2024-01-01

### Contexto

Se necesitaba un framework web para una aplicación de gestión financiera PYME.

### Decisión

Usar **Flask** en lugar de Django o FastAPI.

### Razones

- ✅ Ligero y flexible para aplicaciones pequeñas-medianas
- ✅ Curva de aprendizaje baja
- ✅ Excelente para aplicaciones con templates Jinja2
- ✅ Extensible con blueprints para modularidad
- ✅ Ecosistema maduro y bien documentado

### Alternativas consideradas

- **Django**: Demasiado opinado para este caso de uso
- **FastAPI**: Mejor para APIs puras, no tanto para SSR

---

## ADR-002: SQLite como Base de Datos

**Estado:** Aceptado  
**Fecha:** 2024-01-01

### Contexto

Necesidad de almacenamiento persistente para préstamos, clientes y pagos.

### Decisión

Usar **SQLite** como base de datos principal.

### Razones

- ✅ Sin configuración de servidor
- ✅ Backup simple (un solo archivo)
- ✅ Suficiente para <50 usuarios concurrentes
- ✅ Compatible con PythonAnywhere sin costo adicional

### Tradeoffs

- ⚠️ Limitado para alta concurrencia
- ⚠️ No escalable horizontalmente

### Evolución futura

Migrar a PostgreSQL cuando se superen los 50 usuarios concurrentes.

---

## ADR-003: Arquitectura DDD (Domain-Driven Design)

**Estado:** Aceptado  
**Fecha:** 2024-06-01

### Contexto

Código inicial era monolítico (~15,000 líneas en un archivo).

### Decisión

Refactorizar a arquitectura **DDD** con capas separadas:

```
app/
├── blueprints/      # Presentación
├── domain/          # Entidades y lógica de negocio
├── infrastructure/  # BD, seguridad, logs
├── services/        # Servicios de aplicación
└── utils/           # Utilidades
```

### Razones

- ✅ Separación clara de responsabilidades
- ✅ Código más testeable
- ✅ Facilita mantenimiento a largo plazo
- ✅ Permite cambiar componentes sin afectar otros

---

## ADR-004: PWA con Service Worker

**Estado:** Aceptado  
**Fecha:** 2024-08-01

### Contexto

Usuarios necesitan acceso móvil en zonas con conectividad intermitente.

### Decisión

Implementar **Progressive Web App** con Service Worker para capacidad offline.

### Razones

- ✅ Funciona sin conexión para operaciones básicas
- ✅ Instalable en dispositivos móviles
- ✅ Sin costo de tiendas de apps
- ✅ Una sola codebase para web y móvil

### Implementación

- Cache de recursos estáticos
- IndexedDB para datos offline
- Background sync para operaciones pendientes

---

## ADR-005: CSS Modular sin Framework

**Estado:** Aceptado  
**Fecha:** 2024-06-01

### Contexto

Necesidad de diseño responsive y mantenible.

### Decisión

Usar **CSS vanilla modular** en lugar de Tailwind o Bootstrap.

### Razones

- ✅ Control total sobre estilos
- ✅ Sin dependencias de build
- ✅ Menor tamaño final
- ✅ Organización por componentes y páginas

### Estructura

```
static/css/
├── core/        # Variables, reset, themes
├── components/  # Botones, cards, modals
└── pages/       # Estilos específicos por página
```

---

## ADR-006: bcrypt para Hashing de Passwords

**Estado:** Aceptado  
**Fecha:** 2024-01-01

### Contexto

Necesidad de almacenar passwords de forma segura.

### Decisión

Usar **bcrypt** con salt automático.

### Razones

- ✅ Estándar de la industria
- ✅ Resistente a ataques de rainbow tables
- ✅ Factor de trabajo configurable
- ✅ Recomendado por OWASP

---

## ADR-007: WeasyPrint para Generación de PDFs

**Estado:** Aceptado  
**Fecha:** 2024-03-01

### Contexto

Necesidad de generar reportes PDF profesionales.

### Decisión

Usar **WeasyPrint** para renderizar HTML a PDF.

### Razones

- ✅ Reutiliza templates HTML existentes
- ✅ CSS completo soportado
- ✅ Integración natural con Flask

### Tradeoffs

- ⚠️ Requiere dependencias del sistema (libcairo, libpango)
- ⚠️ Puede ser lento para documentos muy grandes

---

## ADR-008: Rate Limiting Personalizado

**Estado:** Aceptado  
**Fecha:** 2024-09-01

### Contexto

Protección contra ataques de fuerza bruta en login.

### Decisión

Implementar **rate limiting** personalizado en middleware.

### Razones

- ✅ Control granular por endpoint
- ✅ Sin dependencias externas (Redis)
- ✅ Configurable por tipo de ruta

### Implementación

- 5 intentos en 15 minutos para login
- Bloqueo automático con tiempo exponencial

---

## Historial de Cambios

| Fecha      | ADR           | Cambio                |
| ---------- | ------------- | --------------------- |
| 2024-01-01 | 001, 002, 006 | Decisiones iniciales  |
| 2024-03-01 | 007           | Añadido WeasyPrint    |
| 2024-06-01 | 003, 005      | Refactorización a DDD |
| 2024-08-01 | 004           | PWA implementado      |
| 2024-09-01 | 008           | Rate limiting añadido |
