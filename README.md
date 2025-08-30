# 💰 Sistema de Gestión de Préstamos PWA

<div align="center">

![Python](https://img.shields.io/badge/Python-3.8+-3776ab?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-2.3+-000000?style=for-the-badge&logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003b57?style=for-the-badge&logo=sqlite&logoColor=white)
![PWA](https://img.shields.io/badge/PWA-Ready-5A0FC8?style=for-the-badge&logo=pwa&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)

**Sistema completo de gestión de microcréditos y préstamos personales con análisis de riesgo y funcionalidad offline**

[Demo en Vivo](#) | [Documentación](DOCUMENTACION.md) | [Reportar Bug](../../issues) | [Solicitar Función](../../issues)

</div>

## 🚀 Características Principales

- **💳 Gestión Integral de Préstamos**: Creación, seguimiento y administración completa
- **📊 Dashboard Analytics**: Métricas en tiempo real con gráficos interactivos  
- **⚠️ Sistema de Alertas**: Notificaciones automáticas de vencimientos y mora
- **📱 PWA Offline**: Funciona sin conexión con sincronización automática
- **🔒 Seguridad Multicapa**: Autenticación, rate limiting y validación completa
- **📈 Análisis de Riesgo**: Sistema de scoring crediticio configurable
- **💵 Calculadora de Pagos**: Simulador con diferentes frecuencias de pago
- **📋 Reportes PDF**: Generación automática de documentos
- **♿ Accesible**: Diseño inclusivo siguiendo estándares WCAG 2.1

## 📸 Screenshots

<div align="center">
  <img src="screenshots/dashboard.png" alt="Dashboard Principal" width="45%" />
  <img src="screenshots/mobile.png" alt="Vista Mobile" width="45%" />
</div>

## 🛠️ Tecnologías

### Backend
- **Flask 2.3+** - Framework web minimalista y potente
- **SQLite** - Base de datos embebida optimizada (18 tablas)
- **bcrypt** - Hash seguro de contraseñas
- **ReportLab** - Generación de PDFs profesionales
- **python-dateutil** - Manejo avanzado de fechas

### Frontend
- **HTML5 + CSS3** - Estructura semántica y estilos modernos
- **JavaScript ES6+** - Interactividad y validaciones
- **Chart.js** - Gráficos interactivos y responsivos
- **CSS Grid + Flexbox** - Layout moderno y adaptable
- **Service Worker** - Funcionalidad offline nativa

### Seguridad
- **Rate Limiting** - Control de acceso por IP
- **CSRF Protection** - Protección contra ataques cross-site
- **SQL Injection Prevention** - Queries parametrizadas
- **XSS Protection** - Sanitización de inputs
- **HTTPS Ready** - Headers de seguridad configurados

## 🚀 Inicio Rápido

### Prerrequisitos
- Python 3.8 o superior
- Git

### Instalación

```bash
# Clonar el repositorio
git clone https://github.com/tu-usuario/negocio-prestamos.git
cd negocio-prestamos

# Crear entorno virtual
python -m venv venv

# Activar entorno virtual
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# Instalar dependencias
pip install -r requirements.txt

# Inicializar base de datos
python -c "from db import crear_base_datos; crear_base_datos()"

# Ejecutar aplicación
python app.py
```

La aplicación estará disponible en `http://localhost:5000`

### ⚡ Inicio Rápido con Windows
```cmd
# Usar script incluido
gestion_de_creditos.bat
```

## 📱 Instalación como PWA

### En Móviles
1. Abre la web en Chrome/Safari
2. Toca "Instalar aplicación" en el menú
3. La app funcionará offline tras la primera visita

### En Desktop  
1. Abre en Chrome/Edge
2. Clic en el ícono de instalación en la URL
3. Sigue las instrucciones para instalar

## 📖 Documentación

- **[Documentación Completa](DOCUMENTACION.md)** - Guía técnica detallada
- **[Guía de Desarrollo](CLAUDE.md)** - Para desarrolladores
- **[API Reference](#apis-y-endpoints)** - Documentación de endpoints
- **[Configuración](config.py)** - Variables y entornos

## 🏗️ Arquitectura

```
├── app.py                      # 🚀 Aplicación Flask principal (65+ rutas)
├── db.py                       # 🗄️ Capa de datos optimizada (18 tablas)
├── auth.py                     # 🔐 Sistema de autenticación
├── security_middleware.py      # 🛡️ Middleware de seguridad
├── utils.py                    # 🧮 Utilidades de cálculo financiero
├── config.py                   # ⚙️ Gestión de configuración
├── cache_manager.py            # ⚡ Sistema de caché LRU
├── db_optimizer.py             # 🔧 Optimización de BD
├── static/                     # 🎨 Assets frontend
│   ├── sw.js                  # 📱 Service Worker PWA
│   ├── manifest.json          # 📄 Manifiesto PWA
│   └── js/                    # ⚡ Módulos JavaScript
└── templates/                  # 🎨 36+ plantillas HTML
```

## 🔧 Configuración

### Variables de Entorno
Crea un archivo `.env` para configuración personalizada:

```env
FLASK_ENV=production
SECRET_KEY=tu-clave-super-segura-de-32-caracteres-minimo
DATABASE_PATH=database.sqlite
PORT=5000
BACKUP_DIR=backups
DIAS_ALERTA=3
```

### Configuración de Seguridad
El sistema incluye configuraciones de seguridad robustas por defecto:

- ✅ Rate limiting (20 req/hora para endpoints sensibles)
- ✅ Headers de seguridad HTTP
- ✅ Validación y sanitización de entrada
- ✅ Protección CSRF automática
- ✅ Hash bcrypt para contraseñas

## 🚀 Despliegue

### Heroku
```bash
# Configurar Heroku
heroku create tu-app-prestamos
heroku config:set SECRET_KEY=tu-clave-secreta
heroku config:set FLASK_ENV=production

# Desplegar
git push heroku main
```

### Railway/Render
1. Conecta tu repositorio GitHub
2. Configura el comando de inicio: `python app.py`
3. Deploy automático configurado ✅

### VPS/Servidor Propio
```bash
# Con gunicorn para producción
pip install gunicorn
gunicorn --workers 4 --bind 0.0.0.0:5000 app:app
```

## 📊 Funcionalidades Detalladas

### 💳 Gestión de Préstamos
- ✅ CRUD completo con validaciones
- ✅ Cálculo automático de intereses y cuotas
- ✅ Múltiples frecuencias: mensual, quincenal, 20 días
- ✅ Estados: activo, pagado, mora, cancelado
- ✅ Historial completo de transacciones

### 📈 Dashboard y Analytics
- ✅ KPIs en tiempo real (cartera total, mora %, rentabilidad)
- ✅ Gráficos interactivos con Chart.js
- ✅ Filtros avanzados y búsqueda inteligente
- ✅ Exportación de reportes PDF
- ✅ Alertas visuales de vencimientos

### 🎯 Análisis de Riesgo
- ✅ Sistema de scoring crediticio configurable
- ✅ Evaluación automática por historial
- ✅ Factores de riesgo personalizables
- ✅ Alertas de riesgo alto
- ✅ Seguimiento temporal de puntajes

### 💰 Sistema de Pagos
- ✅ Tipos de abono: capital, intereses, mixto
- ✅ Distribución automática inteligente
- ✅ Registro detallado de pagos
- ✅ Condonación de intereses
- ✅ Cálculos precisos de saldos

### 📱 PWA y Offline
- ✅ Funciona completamente sin internet
- ✅ Sincronización automática al reconectar
- ✅ Instalable en móviles y desktop
- ✅ Push notifications (configurables)
- ✅ Cache inteligente de datos críticos

## 🧪 Testing y Calidad

```bash
# Verificar módulos individuales
python db_optimizer.py
python security_validator.py
python optimization_manager.py

# Verificar dependencias
pip check

# Test de importación
python -c "import app; print('✅ Aplicación lista')"
```

## 🤝 Contribuir

¡Las contribuciones son bienvenidas! Sigue estos pasos:

1. **Fork** el proyecto
2. Crea una **rama feature** (`git checkout -b feature/nueva-funcionalidad`)
3. **Commit** tus cambios (`git commit -m 'Agregar nueva funcionalidad'`)
4. **Push** a la rama (`git push origin feature/nueva-funcionalidad`)
5. Abre un **Pull Request**

### 📋 Guidelines
- Sigue las convenciones de código existentes
- Agrega tests para nuevas funcionalidades
- Actualiza la documentación si es necesario
- Usa commits descriptivos

## 📈 Roadmap

- [ ] 🌐 API REST completa para integraciones
- [ ] 📊 Dashboard gerencial avanzado
- [ ] 🔄 Integración con servicios de pago
- [ ] 📱 App móvil nativa (React Native)
- [ ] 🤖 IA para análisis predictivo de riesgo
- [ ] 🌍 Soporte multi-idioma
- [ ] ☁️ Sincronización en la nube

## 📋 Changelog

### v2.0.0 (Actual)
- ✅ Sistema PWA completo con funcionalidad offline
- ✅ Dashboard unificado con métricas avanzadas
- ✅ Análisis de riesgo crediticio automático
- ✅ Sistema de consolidación de deudas
- ✅ Optimizaciones de rendimiento y caché

### v1.5.0
- ✅ Sistema de flujo de caja y proyecciones
- ✅ Alertas automáticas de vencimientos
- ✅ Reportes PDF con ReportLab
- ✅ Mejoras de seguridad multicapa

## 🆘 Soporte y Ayuda

- **📚 Documentación**: [DOCUMENTACION.md](DOCUMENTACION.md)
- **🐛 Reportar Bugs**: [Issues](../../issues)
- **💡 Ideas y Sugerencias**: [Discussions](../../discussions)
- **📧 Contacto**: [tu-email@dominio.com](mailto:tu-email@dominio.com)

## 📄 Licencia

Este proyecto está bajo la Licencia MIT. Ver [LICENSE](LICENSE) para más detalles.

## 🏆 Créditos

Desarrollado con ❤️ para facilitar la gestión eficiente de microcréditos y préstamos personales.

### 🎖️ Reconocimientos
- **Flask Team** por el excelente framework
- **ReportLab** por la generación de PDFs
- **Chart.js** por las visualizaciones
- **Comunidad Open Source** por las herramientas increíbles

---

<div align="center">

**⭐ Si este proyecto te fue útil, ¡no olvides darle una estrella!**

[![Starts](https://img.shields.io/github/stars/tu-usuario/negocio-prestamos?style=social)](../../stargazers)
[![Forks](https://img.shields.io/github/forks/tu-usuario/negocio-prestamos?style=social)](../../network/members)
[![Issues](https://img.shields.io/github/issues/tu-usuario/negocio-prestamos)](../../issues)

**Construido en 2024 | Mantenido con ❤️**

</div>