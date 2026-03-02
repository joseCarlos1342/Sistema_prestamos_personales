# Changelog - Sistema de Gestión de Préstamos

Todos los cambios notables de este proyecto serán documentados en este archivo.

El formato está basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/),
y este proyecto adhiere al [Versionado Semántico](https://semver.org/spec/v2.0.0.html).

## [Unreleased] - Por Implementar

### ⚡ Performance

- **Optimización Página Clientes**: Reducción de ~7N+3 a 2-3 queries SQL fijas por carga de página
  - Nuevos métodos `get_all_paginated()` y `get_stats_summary()` en `ClientRepository`
  - API endpoints AJAX: `GET /clientes/api/lista` (paginado) y `GET /clientes/api/recomendaciones/<nombre>` (lazy load)
  - Migración de paginación client-side a server-side con `LIMIT`/`OFFSET`
  - Skeleton loaders y animaciones durante la carga
  - Debounce de 300ms en búsqueda para reducir llamadas API

### 🚀 Planificado

- Dashboard con gráficos interactivos
- Sistema de notificaciones push
- API REST completa con documentación OpenAPI
- Integración con pasarelas de pago
- Soporte para múltiples monedas
- Sistema de respaldos automáticos
- Modo offline avanzado con sincronización
- Reportes avanzados con exportación Excel/PDF

### 🔧 Mejoras Técnicas Planificadas

- Migración a PostgreSQL como opción
- Implementación de microservicios
- Sistema de logging estructurado
- Contenedores Docker para desarrollo
- CI/CD con GitHub Actions
- Testing automatizado completo

---

## [2.6.0] - 2025-01-15

### 🔐 Seguridad - Autenticación de Dos Factores (2FA)

- **TOTP Completo**: Implementación de autenticación de dos factores basada en TOTP (RFC 6238)
- **Encriptación de Secretos**: Los secretos TOTP se encriptan con AES-128 (Fernet) antes de almacenarse
- **Códigos de Respaldo**: 8 códigos de recuperación hasheados con bcrypt
- **Prevención de Replay Attacks**: Registro de timestamp del último código usado
- **Comparación Timing-Safe**: Verificaciones de códigos resistentes a ataques de tiempo
- **Configuración Obligatoria**: Redirección automática a configuración 2FA en primer login

### 🐳 DevOps - Containerización Docker

- **Dockerfile**: Imagen optimizada con Python 3.11, dependencias del sistema y Gunicorn
- **docker-compose.yml**: Orquestación de la aplicación con soporte opcional para PostgreSQL
- **Multi-stage build**: Imagen de producción optimizada y ligera
- **.dockerignore**: Exclusión de archivos innecesarios del contexto de build

### 📚 Documentación

- **docs/guides/2FA.md**: Guía completa del sistema de autenticación de dos factores
- **docs/API.md**: Documentación actualizada de la API REST
- **docs/ADR.md**: Decisiones arquitectónicas documentadas
- **docs/ARCHITECTURE.md**: Diagrama de arquitectura visual en ASCII art

### 🎨 UI/UX

- **Rediseño 2FA**: Páginas de setup, verificación y backup codes con diseño premium
- **Inputs de código**: Campos separados para cada dígito con auto-avance
- **Modo oscuro**: Soporte completo para dark mode en páginas 2FA
- **Responsive**: Diseño adaptativo para móviles sin navs innecesarios
- **Sidebar fix**: Corrección de overflow en email de usuario largo

### 🔧 Técnico

- **Nuevas dependencias**: pyotp, qrcode[pil], cryptography, bcrypt
- **Esquema BD**: Columnas `totp_secret`, `totp_enabled`, `totp_backup_codes`, `totp_verified_at`, `totp_last_used_at`
- **Service Worker**: Exclusión de dominios externos del cache
- **CSP**: Actualización de Content Security Policy para recursos externos

---

## [2.5.0] - 2025-12-30

### 🔐 Seguridad

- **Sistema de Claves de Recuperación**: Implementación de llaves maestras para recuperación de cuenta sin intervención de soporte.
- **Auditoría de Seguridad Deep Scan**: Limpieza exhaustiva de vulnerabilidades frontend (XSS), mitigación de redirecciones abiertas y endurecimiento de la lógica de negocio.
- **Gestión de Sesiones Proactiva**: Mejora en la persistencia de sesiones ("Remember Me") y control granular de sesiones activas.
- **Refactorización de Excepciones**: Migración de `except:` bare a `except Exception:` en todo el core para evitar fallos silenciosos y mejorar la resiliencia del sistema.

### 🎨 Frontend & UX

- **Design System ITCSS/BEM**: Reestructuración completa del CSS siguiendo estándares profesionales de escalabilidad.
- **Validación Multicapa**: Implementación de validación asincrónica en tiempo real en formularios complejos para mejorar la tasa de éxito de los usuarios.
- **Dark Mode Optimizado**: Refinamiento total del tema oscuro con corrección de contraste y variables dinámicas.
- **Mejoras de Accesibilidad**: Cumplimiento de estándares WCAG 2.2 en componentes clave como el simulador y el calendario.

### ⚡ Performance

- **Estrategias de Cache Avanzadas**: Optimización del Service Worker para carga ultra-rápida de assets críticos.
- **Lazy Loading Robusto**: Implementación de timeouts y reintentos automáticos en la carga diferida de datos pesados del dashboard.

---

## [2.0.0] - 2025-12-15

### 🚀 Nueva Arquitectura Modular

- **Migración a Blueprints**: El sistema monolítico se ha dividido en 12 Blueprints independientes (Admin, Loans, Cashflow, Auth, etc.).
- **Patrón Repository**: Implementación de una capa de infraestructura para desacoplar la lógica de negocio de la base de datos.
- **Domain Services**: Centralización de cálculos financieros y análisis de riesgo en servicios especializados.

### ✨ Funcionalidades Mayores

- **Sistema de Refinanciamiento**: Nuevo flujo para modificar condiciones de préstamos existentes.
- **Consolidación Masiva**: Herramienta para unificar múltiples deudas en una sola obligación optimizada.
- **Flujo de Caja Proyectado**: Panel de visualización a 12 meses con detección automática de brechas de liquidez.

---

## [1.2.1] - 2025-12-04

### 🐛 Corregido

- **Fix Crítico: Préstamos Refinanciados en Listado Activo**
  - Préstamos con `estado='refinanciado'` ya no aparecen como activos
  - Modificado `listar_prestamos_por_cliente()` con parámetro `incluir_refinanciados`
  - Previene confusión de clientes mostrando préstamos cerrados
  - **Impacto**: 2 de 42 préstamos corregidos (4.8%)

- **Fix: Cálculo de Intereses con Prepago/Cambio de Tasa**
  - Nueva función `_calcular_interes_desde_ultimo_pago()` para manejar edge cases
  - Detecta cuando capital > $0 pero interés = $0 (indicador de prepago)
  - Recalcula interés desde último pago de interés/total
  - Resuelve problema de préstamos con tasa editada después de pagos
  - **Impacto**: 1 de 42 préstamos corregido (2.4%)

- **Fix: Condonaciones no Consideradas en Totales de Cliente**
  - Modificado `_calcular_totales_cliente()` para restar `capital_condonado`
  - Corrige visualización de capital pendiente en perfil de cliente
  - **Impacto**: 1 de 42 préstamos corregido (2.4%)

### 🔒 Seguridad

- Tolerancias unificadas a **$0.10** en todo el sistema
  - Consistencia entre cálculos de saldo y visualización
  - Previene ocultar balances reales pequeños
  - Evita mostrar valores insignificantes por redondeo

### 🛠️ Técnico

- Creado suite de testing comprehensivo (`test_suite_completo.py` - solo local)
- 11 tests automatizados cubriendo áreas críticas:
  - Refinanciamiento
  - Cálculo de intereses
  - Condonaciones
  - Tolerancia consistente
  - Suma de componentes
  - Integridad de abonos

---

## [1.2.0] - 2025-11-23

### ✨ Agregado

- **Módulo de Refinanciamiento**:
  - Simulación de nuevas condiciones para préstamos existentes.
  - Aplicación de refinanciamiento con ajuste de tasas y plazos.
  - Historial detallado de refinanciamientos por cliente.
- **Módulo de Consolidación**:
  - Unificación de múltiples préstamos en una sola obligación.
  - Recálculo de cuotas y plazos optimizados.
- **Páginas de Error Rediseñadas**:
  - Diseño moderno "Glassmorphism" para errores 400, 403, 404, 429, 500.
  - Aislamiento total de estilos para evitar conflictos.
  - Animaciones y mejor experiencia de usuario en situaciones de fallo.

### 🛠️ Mejorado

- **Flujo de Caja**: Nuevas herramientas de análisis y proyección detallada.
- **Seguridad**: Mejoras en la validación de archivos importados.
- **UX/UI**: Ajustes de responsividad en tablas y formularios complejos.

---

## [1.1.0] - 2024-01-01

### ✨ Agregado

- **GitHub Codespaces**: Configuración completa para desarrollo en la nube
- **Demo Data**: Datos de demostración para testing y desarrollo
- **Documentación Técnica**: Suite completa de documentación profesional
  - README.md profesional con badges y arquitectura
  - docs/ARCHITECTURE.md con diagramas Mermaid
  - docs/DEPLOYMENT.md con guías paso a paso
  - docs/SECURITY.md con políticas y procedimientos
  - docs/API_REFERENCE.md con documentación completa de endpoints
  - docs/CONTRIBUTING.md con guías de desarrollo
  - docs/TROUBLESHOOTING.md con soluciones comunes

### 🛠️ Mejorado

- **Performance**: Optimizaciones en consultas de base de datos
- **Seguridad**: Headers de seguridad mejorados y validaciones
- **UX/UI**: Refinamientos en la interfaz de usuario
- **PWA**: Mejoras en el service worker y manifest

### 🔧 Técnico

- Limpieza de código: Eliminación de prints innecesarios
- Optimización de imports y dependencias
- Mejoras en la estructura de archivos CSS
- Actualización de iconos PWA

---

## [1.0.0] - 2023-12-01

### 🎉 Release Inicial

#### ✨ Funcionalidades Core

- **Sistema de Autenticación**
  - Login seguro con bcrypt
  - Gestión de sesiones
  - Preguntas de seguridad
  - Rate limiting (20 intentos/hora)

- **Gestión de Clientes**
  - CRUD completo de clientes
  - Validación de cédulas
  - Historial de interacciones
  - Búsqueda avanzada

- **Sistema de Préstamos**
  - Creación y gestión de préstamos
  - Cálculo automático de intereses
  - Sistema de cuotas flexible
  - Amortización francesa
  - Estados: Activo, Pagado, Vencido

- **Gestión de Pagos**
  - Registro de abonos
  - Cálculo automático de saldos
  - Distribución capital/interés
  - Historial completo de pagos

#### 🏗️ Arquitectura

- **Backend (Python/Flask)**
  - 65+ rutas HTTP organizadas
  - SQLite con 18 tablas optimizadas
  - Middleware de seguridad multicapa
  - Sistema de caché LRU
  - Pool de conexiones de BD

- **Base de Datos (SQLite)**
  - **Tablas Core**: prestamos, clientes, abonos, usuarios
  - **Seguridad**: security_sessions, security_logs, active_sessions
  - **Análisis**: prestamos_riesgo, consolidaciones, movimientos_proyectados
  - **Sistema**: logs, alertas_flujo, configuracion_flujo
  - Índices optimizados y constraints

- **Frontend (PWA)**
  - 36+ plantillas HTML responsive
  - CSS modular (ITCSS + BEM)
  - JavaScript ES6+ con módulos
  - Service Worker para offline
  - Manifest PWA completo
  - Accesibilidad WCAG 2.1 AA

#### 🔒 Seguridad

- **Autenticación Robusta**
  - Hashing bcrypt con salt
  - Tokens de sesión seguros
  - Validación CSRF
  - Headers de seguridad (HSTS, CSP, X-Frame-Options)

- **Protección de Datos**
  - Sanitización de inputs
  - Prepared statements (anti SQL injection)
  - Escape de outputs (anti XSS)
  - Logging de auditoría completo

- **Rate Limiting**
  - 20 requests/hora en endpoints sensibles
  - Bloqueo temporal por IPs sospechosas
  - Monitoreo de intentos fallidos

#### 📊 Funcionalidades Avanzadas

- **Análisis de Riesgo**
  - Scoring crediticio configurable
  - Evaluación automática de capacidad de pago
  - Alertas de riesgo en tiempo real
  - Historial de puntajes

- **Consolidación de Deudas**
  - Unificación de múltiples préstamos
  - Recálculo automático de condiciones
  - Proyecciones financieras
  - Optimización de pagos

- **Flujo de Caja**
  - Proyecciones a 12 meses
  - Análisis de liquidez
  - Alertas de vencimientos
  - Configuración de parámetros

- **Reportes y Documentos**
  - Generación de PDFs con ReportLab
  - Tablas de amortización
  - Estados de cuenta
  - Reportes de cartera

#### 🎨 Interfaz de Usuario

- **Design System**
  - Paleta de colores consistente
  - Tipografía fluida y responsive
  - Componentes reutilizables
  - Estados de crisis configurables

- **Experiencia de Usuario**
  - Navegación intuitiva
  - Formularios con validación en tiempo real
  - Feedback visual inmediato
  - Shortcuts de teclado

- **Progressive Web App**
  - Instalable en dispositivos móviles
  - Funcionamiento offline
  - Notificaciones push (preparado)
  - Actualización automática

#### ⚡ Performance

- **Optimizaciones Backend**
  - Connection pooling
  - Caché LRU para consultas frecuentes
  - Consultas SQL optimizadas
  - Lazy loading de datos

- **Optimizaciones Frontend**
  - CSS crítico inline
  - Lazy loading de imágenes
  - Minificación de assets
  - Service Worker con cache strategy

#### 🛠️ Herramientas de Desarrollo

- **Módulos de Utilidad**
  - `db_optimizer.py`: Optimización automática de BD
  - `security_validator.py`: Auditoría de seguridad
  - `cache_manager.py`: Gestión de caché avanzada
  - `utils.py`: Funciones de cálculo financiero

- **Scripts de Mantenimiento**
  - Respaldo automático de BD
  - Limpieza de logs antiguos
  - Optimización de índices
  - Migración de esquemas

#### 📱 Compatibilidad

- **Navegadores Soportados**
  - Chrome 90+
  - Firefox 88+
  - Safari 14+
  - Edge 90+

- **Dispositivos**
  - Responsive design mobile-first
  - Tablets y desktop
  - PWA instalable
  - Soporte touch y teclado

#### 🌍 Localización

- **Idioma**: Español (Colombia)
- **Moneda**: Pesos Colombianos (COP)
- **Formato de Fecha**: DD/MM/YYYY
- **Timezone**: America/Bogota

---

## [0.9.0-beta] - 2023-11-15

### 🧪 Beta Release

#### ✨ Funcionalidades Beta

- Sistema básico de préstamos
- Autenticación simple
- CRUD de clientes básico
- Cálculos de interés simple

#### 🔧 Correcciones Críticas

- **Fix**: Corrección crítica en cálculo de intereses
  - Error en fórmula de interés compuesto
  - Validación de parámetros mejorada
  - Precisión decimal corregida

#### 🎨 Mejoras UI/UX

- Interfaz básica responsive
- Formularios con validación
- Mensajes de error mejorados
- Navegación simplificada

#### 🛠️ Técnico

- Estructura básica de BD SQLite
- Sistema de logging implementado
- Configuración de entornos
- Scripts de inicialización

---

## [0.5.0-alpha] - 2023-10-01

### 🚀 Alpha Release

#### ✨ Funcionalidades Alpha

- Prototipo inicial del sistema
- Login básico sin cifrado
- Gestión mínima de préstamos
- Interfaz de prueba

#### 🔧 Arquitectura Inicial

- Flask app básica
- SQLite sin optimizar
- Templates HTML simples
- CSS básico sin framework

#### 🐛 Limitaciones Conocidas

- Sin cifrado de passwords
- Sin validaciones robustas
- Performance no optimizada
- UI básica sin responsive design

---

## Tipos de Cambios

- `✨ Agregado` - Para nuevas funcionalidades
- `🔧 Cambiado` - Para cambios en funcionalidad existente
- `🗑️ Deprecado` - Para funcionalidades que se eliminarán pronto
- `❌ Removido` - Para funcionalidades eliminadas
- `🔒 Seguridad` - Para vulnerabilidades corregidas
- `🐛 Corregido` - Para bugs corregidos
- `🛠️ Técnico` - Para cambios técnicos internos
- `📚 Documentación` - Para cambios solo en documentación
- `⚡ Performance` - Para mejoras de rendimiento

## Versionado

Este proyecto usa [Semantic Versioning](https://semver.org/) (SemVer):

- **MAJOR version** (X.y.z): Cambios incompatibles en la API
- **MINOR version** (x.Y.z): Nuevas funcionalidades compatibles hacia atrás
- **PATCH version** (x.y.Z): Correcciones de bugs compatibles

### Ejemplo de Versionado

- `1.0.0` → `1.0.1`: Bug fix (patch)
- `1.0.0` → `1.1.0`: Nueva funcionalidad (minor)
- `1.0.0` → `2.0.0`: Breaking change (major)

## Convenciones de Commits

Los commits siguen el formato [Conventional Commits](https://www.conventionalcommits.org/):

```
<tipo>[alcance opcional]: <descripción>

[cuerpo opcional]

[nota de pie opcional]
```

### Tipos de Commit

- `feat`: Nueva funcionalidad
- `fix`: Corrección de bug
- `docs`: Solo cambios de documentación
- `style`: Cambios de formato (espacios, comas, etc)
- `refactor`: Cambio de código que no corrige bug ni añade funcionalidad
- `perf`: Cambio que mejora performance
- `test`: Añadir tests faltantes o corregir tests existentes
- `chore`: Cambios en build process o herramientas auxiliares

### Ejemplos de Commits

```bash
feat: añadir cálculo de interés compuesto
fix: corregir error en validación de cédula
docs: actualizar README con instrucciones de instalación
style: formatear código según PEP8
refactor: reestructurar módulo de autenticación
perf: optimizar consultas de dashboard
test: añadir tests para módulo de préstamos
chore: actualizar dependencias de desarrollo
```

## Roadmap Detallado

### Q1 2024 - Mejoras Core

- [ ] **Dashboard Mejorado**
  - Gráficos interactivos con Chart.js
  - KPIs en tiempo real
  - Filtros avanzados
  - Export a Excel/PDF

- [ ] **API REST Completa**
  - Documentación OpenAPI/Swagger
  - Autenticación JWT
  - Rate limiting por usuario
  - Webhooks para integraciones

- [ ] **Notificaciones**
  - Push notifications PWA
  - Email notifications
  - SMS via Twilio
  - Plantillas personalizables

### Q2 2024 - Integraciones

- [ ] **Pasarelas de Pago**
  - PayU Colombia
  - PSE (Pagos Seguros en Línea)
  - Tarjetas de crédito
  - Transferencias bancarias

- [ ] **Integraciones Bancarias**
  - Consulta de centrales de riesgo
  - Validación de cuentas bancarias
  - Movimientos bancarios automáticos
  - Conciliación automática

- [ ] **Documentos Legales**
  - Contratos automáticos
  - Pagarés digitales
  - Firma electrónica
  - Certificados timestamping

### Q3 2024 - Escalabilidad

- [ ] **Multi-tenancy**
  - Soporte para múltiples organizaciones
  - Aislamiento de datos
  - Configuración por tenant
  - Billing por uso

- [ ] **Microservicios**
  - Separación en servicios independientes
  - API Gateway
  - Event-driven architecture
  - Container orchestration

- [ ] **Base de Datos**
  - Migración opcional a PostgreSQL
  - Sharding horizontal
  - Read replicas
  - Backup automático cloud

### Q4 2024 - Inteligencia Artificial

- [ ] **Credit Scoring ML**
  - Modelo de machine learning
  - Análisis de patrones de pago
  - Predicción de defaults
  - Risk assessment automático

- [ ] **Chatbot**
  - Asistente virtual para clientes
  - Respuestas automáticas FAQ
  - Integración WhatsApp Business
  - NLP en español

- [ ] **Analytics Avanzado**
  - Business Intelligence
  - Predictive analytics
  - Portfolio optimization
  - Market trend analysis

## Contribuciones

### Contributors Hall of Fame

#### Core Team

- **José Carlos** - _Founder & Lead Developer_ - Arquitectura inicial, desarrollo core
- **Claude AI** - _Documentation Engineer_ - Documentación técnica completa

#### Contributors

_¡Sé el primero en contribuir al proyecto!_

### Como Contribuir

1. **Fork** el repositorio
2. **Clone** tu fork localmente
3. **Crea** una rama para tu feature (`git checkout -b feat/amazing-feature`)
4. **Commit** tus cambios (`git commit -m 'feat: add amazing feature'`)
5. **Push** a la rama (`git push origin feat/amazing-feature`)
6. **Abre** un Pull Request

Ver [CONTRIBUTING.md](CONTRIBUTING.md) para guías detalladas.

## Soporte y Comunidad

### Canales de Soporte

- **GitHub Issues**: Reportar bugs y solicitar features
- **GitHub Discussions**: Preguntas y discusiones generales
- **Documentation**: Documentación técnica completa
- **Email**: soporte@prestamos-system.com (próximamente)

### Recursos

- [Documentación Completa](docs/)
- [API Reference](docs/API_REFERENCE.md)
- [Guía de Despliegue](docs/DEPLOYMENT.md)
- [Guía de Seguridad](docs/SECURITY.md)
- [Solución de Problemas](docs/TROUBLESHOOTING.md)

## Licencia

Este proyecto está licenciado bajo la **MIT License** - ver el archivo [LICENSE](LICENSE) para detalles.

### Dependencias y Licencias

| Dependencia     | Versión | Licencia     |
| --------------- | ------- | ------------ |
| Flask           | 2.3.3+  | BSD-3-Clause |
| bcrypt          | 4.0+    | Apache-2.0   |
| ReportLab       | 4.0+    | BSD-3-Clause |
| python-dateutil | 2.8+    | Apache-2.0   |
| psutil          | 7.0+    | BSD-3-Clause |
| Pillow          | 11.3+   | PIL License  |

## Agradecimientos

- **Flask Community** - Por el excelente framework web
- **SQLite Team** - Por la base de datos embebida confiable
- **ReportLab** - Por la generación de PDFs profesionales
- **Python Community** - Por el ecosistema de librerías
- **Open Source Contributors** - Por hacer posible el software libre
- **Testing Community** - Por probar y reportar bugs

---

**Nota**: Este changelog se mantiene manualmente y se actualiza con cada release.
Para ver todos los commits, usa: `git log --oneline`

**Última actualización**: 2025-12-30
**Versión actual**: 2.5.0
