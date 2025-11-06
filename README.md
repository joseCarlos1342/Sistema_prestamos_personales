# 💰 Sistema de Gestión de Préstamos PWA

<div align="center">

[![Flask](https://img.shields.io/badge/Flask-2.3.3-blue.svg?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Python](https://img.shields.io/badge/Python-3.8+-green.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![SQLite](https://img.shields.io/badge/SQLite-3-orange.svg?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![PWA](https://img.shields.io/badge/PWA-Ready-purple.svg?style=for-the-badge&logo=pwa&logoColor=white)](https://web.dev/progressive-web-apps/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](#licencia)

**Sistema completo de gestión de préstamos y microcréditos** con análisis de riesgo, proyección de flujo de caja y funcionalidades PWA.

Diseñado para instituciones financieras pequeñas y medianas, cooperativas de crédito y prestamistas individuales.

[📚 **Documentación Completa**](DOCUMENTACION.md) | [🚀 Demo](#) | [🐛 Issues](../../issues) | [🤝 Contribuir](docs/CONTRIBUTING.md)

</div>

## ✨ Características Principales

- 💼 **Gestión completa de préstamos** con cálculos automáticos
- 📊 **Dashboard en tiempo real** con métricas y analytics
- 🔍 **Análisis de riesgo crediticio** automático
- 📱 **PWA instalable** con funcionalidad offline
- 🔒 **Seguridad multicapa** con auditoría completa
- 📄 **Generación de PDFs** profesionales
- 🔌 **API REST** para integraciones
- 💹 **Proyección de flujo de caja** avanzada

## 🚀 Instalación Rápida

### Método 1: Instalación Automática (Recomendado) ⚡

```bash
# Simplemente ejecuta el instalador:
python setup.py
```

**Desde VS Code:**
1. Abre `setup.py` en el editor
2. Click derecho → "Run Python File in Terminal"
3. ¡Listo! El instalador configurará todo automáticamente

### Método 2: Instalación Manual

```bash
# Clonar repositorio
git clone https://github.com/joseCarlos1342/Sistema_prestamos_personales.git
cd Sistema_prestamos_personales

# Configurar entorno
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Instalar dependencias
pip install -r requirements.txt

# Inicializar base de datos
python -c "from db import crear_base_datos; crear_base_datos()"

# Ejecutar aplicación
python app.py
```

## 🔑 Acceso Inicial

- **URL**: http://localhost:5000
- **Usuario**: `admin`
- **Password**: `55118189`
- **⚠️ IMPORTANTE**: Cambiar credenciales inmediatamente

## 🏗️ Arquitectura

- **Backend**: Flask + SQLite (18 tablas optimizadas)
- **Frontend**: PWA con HTML5 + CSS3 + JavaScript
- **Seguridad**: bcrypt, CSRF, rate limiting, auditoría
- **Performance**: Caché LRU, optimización automática BD

## 📱 PWA Features

- ✅ **Instalable** en móviles y desktop
- ✅ **Offline** con sincronización
- ✅ **Notificaciones** push
- ✅ **Responsive** design
- ✅ **Service Worker** optimizado

## 🔒 Seguridad

- **Autenticación**: bcrypt + preguntas de seguridad
- **Rate Limiting**: 20 intentos/hora
- **Protección**: XSS, CSRF, SQL injection
- **Cumplimiento**: GDPR/CCPA ready
- **Auditoría**: Logs completos de acciones

## 📚 Documentación

Para información técnica completa, consulta:

- **[DOCUMENTACION.md](DOCUMENTACION.md)** - Guía técnica consolidada
- **[docs/](docs/)** - Documentación detallada por módulos

## 🤝 Contribuciones

¡Las contribuciones son bienvenidas! Lee [CONTRIBUTING.md](docs/CONTRIBUTING.md) para:

- Estándares de código
- Proceso de Pull Request
- Areas prioritarias
- Configuración de desarrollo

## 📄 Licencia

Este proyecto está bajo la **[Licencia MIT](LICENSE)** - puedes usarlo libremente, incluso comercialmente.

## 🆘 Soporte

- 📖 [Documentación completa](DOCUMENTACION.md)
- 🐛 [Reportar problemas](../../issues)
- 💬 [Discusiones](../../discussions)
- 🔧 [Troubleshooting](docs/TROUBLESHOOTING.md)

---

<div align="center">
⭐ Si este proyecto te resulta útil, ¡considera darle una estrella!
</div>