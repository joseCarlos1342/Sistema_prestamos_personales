# 💰 Sistema de Gestión de Préstamos

![Version](https://img.shields.io/badge/version-2.6.0-blue.svg)
![Status](https://img.shields.io/badge/status-%E2%9C%85_Producci%C3%B3n-green.svg)
![License](https://img.shields.io/badge/license-MIT-purple.svg)
![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![Flask](https://img.shields.io/badge/flask-2.3+-lightgrey.svg)
![GSAP](https://img.shields.io/badge/frontend-GSAP_Animations-green.svg)

---

## 📋 Descripción

Sistema web profesional para la gestión integral de préstamos personales, desarrollado con Flask y diseñado para alta disponibilidad y seguridad. Incorpora una interfaz moderna con animaciones **GSAP**, sistema de **bakcups híbridos (Local + Nube)** y herramientas de auditoría financiera.

### ✨ Funcionalidades Clave

- **Gestión Financiera Core**: Préstamos, abonos, refinanciamientos y consolidaciones.
- **Análisis de Riesgo**: Scoring crediticio en tiempo real basado en historial de pagos.
- **Automatización Robusta**: Sistema de mantenimiento diario que optimiza la BD y gestiona backups.
- **Seguridad de Grado Bancario**: Encriptación AES-256 para backups locales y autenticación OAuth para Dropbox.
- **Frontend Dinámico**: Interfaz fluida potenciada por GSAP para micro-interacciones y transiciones.
- **PWA Ready**: Soporte offline y funcionamiento como aplicación nativa.

---

## 🏗️ Arquitectura del Proyecto

El sistema sigue una arquitectura modular basada en el patrón **Application Factory** de Flask:

```
📁 Sistema_prestamos_personales/
│
├── 📁 app/                    # Núcleo de la aplicación
│   ├── __init__.py            # Application Factory
│   ├── 📁 blueprints/         # Módulos funcionales (Rutas)
│   ├── 📁 domain/             # Lógica de negocio y entidades
│   ├── 📁 infrastructure/     # Capa de datos y servicios externos
│   │   ├── 📁 backup/         # Gestor de Backups (Cifrado + Nube)
│   │   └── 📁 database/       # Pool de conexiones y optimizador
│   └── 📁 services/           # Servicios de aplicación (Audit, Cache)
│
├── 📁 scripts/                # Herramientas de automatización y mantenimiento
│   ├── backup_to_dropbox.py   # Script Maestro: Mantenimiento + Backup Nube
│   ├── daily_maintenance.py   # Tareas de limpieza y optimización
│   ├── minify.py              # Optimizador de assets (CSS/JS)
│   └── frontend_audit.py      # Auditoría de calidad de código frontend
│
├── 📁 secure_backups/         # Almacenamiento local cifrado (GitIgnored)
└── 📁 static/                 # Frontend Assets
    ├── 📁 js/core/            # Librerías base (GSAP incluido)
    └── 📁 dist/               # Bundles minificados (Producción)
```

---

## 🛡️ Sistema de Respaldo y Mantenimiento

El proyecto cuenta con una estrategia de respaldo de "Defensa en Profundidad":

1.  **Cifrado Local (AES-256)**: Antes de cualquier operación, se genera una copia local de la base de datos, cifrada con una clave derivada del `SECRET_KEY` del proyecto.
2.  **Nube (Dropbox)**: Posteriormente, el archivo cifrado se comprime y se sube a Dropbox usando una conexión segura OAuth con Refresh Tokens (sin expiración).
3.  **Mantenimiento Seguro**: El mismo script crea el backup y limpia logs antiguos. La optimización de índices/estadísticas queda desactivada por defecto porque puede bloquear SQLite durante el uso web; solo se habilita en una ventana sin tráfico con `RUN_DATABASE_OPTIMIZATION=true`.

### ⚙️ Configuración de Tarea Programada (PythonAnywhere)

Para garantizar la ejecución diaria, configura una tarea programada con el siguiente comando:

```bash
cd /home/TuUsuario/Sistema_prestamos_personales && /home/TuUsuario/.local/bin/python scripts/backup_to_dropbox.py
```

> **Nota**: Este script unificado (`backup_to_dropbox.py`) ejecuta primero el mantenimiento interno (`daily_maintenance.py`) y luego la subida a la nube, optimizando el uso de recursos (1 sola tarea programada).

---

## 🚀 Instalación y Despliegue

### Requisitos Previos

- Python 3.11+
- Cuenta de Dropbox (para backups en la nube)
- Entorno virtual recomendado

### Pasos de Instalación

1.  **Clonar el repositorio:**

    ```bash
    git clone https://github.com/tu-usuario/Sistema_prestamos_personales.git
    cd Sistema_prestamos_personales
    ```

2.  **Configurar Entorno Virtual:**

    ```bash
    python -m venv .venv
    source .venv/bin/activate  # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    ```

3.  **Variables de Entorno:**
    Copia `.env.example` a `.env` y configura:
    - `SECRET_KEY`: Crítico para el cifrado de backups.
    - `DROPBOX_APP_KEY`, `_SECRET`, `_REFRESH_TOKEN`: Para backups en la nube.

4.  **Inicialización:**
    Ejecuta el script de setup para verificar la base de datos y crear usuario admin:

    ```bash
    python scripts/initial_setup.py
    ```

5.  **Compilar Assets (Producción):**
    Minifica CSS y JS para mejor rendimiento:

    ```bash
    python scripts/minify.py
    ```

6.  **Iniciar Servidor:**
     ```bash
     .venv/bin/python scripts/start_dev.py
     ```

     El lanzador prepara el entorno de desarrollo, libera el puerto 5000 si
     está ocupado, inicia Flask y verifica `/api/ping` antes de terminar.
     Para ejecutarlo en primer plano usa `--foreground`.

### WSGI en PythonAnywhere

En el archivo WSGI usa la factory explícitamente para evitar inicializar la aplicación al importar módulos auxiliares:

```python
from app import create_app

application = create_app("production")
```

---

## 🎨 Frontend y Experiencia de Usuario

El frontend ha sido modernizado utilizando **GSAP (GreenSock Animation Platform)** para ofrecer una experiencia fluida:

- Transiciones suaves entre páginas.
- Feedback visual interactivo en formularios y botones.
- Animaciones de entrada para tablas y tarjetas de datos.

### Herramientas de Desarrollo Frontend

- **`sw.js`**: Service Worker para capacidades PWA y funcionamiento offline.
- **`scripts/minify.py`**: Genera bundles optimizados en `static/dist/`.
- **`scripts/frontend_audit.py`**: Escanea el proyecto buscando imágenes pesadas o estilos hardcodeados.

---

## 🤝 Contribución

1.  Hacer fork del repositorio.
2.  Crear rama de feature (`git checkout -b feature/NuevaFuncionalidad`).
3.  Commit de cambios (`git commit -m 'Add: Nueva funcionalidad'`).
4.  Push a la rama (`git push origin feature/NuevaFuncionalidad`).
5.  Abrir Pull Request.

---

## 📄 Licencia

Este proyecto está bajo la licencia **MIT**.
