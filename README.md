# 💰 Sistema de Gestión de Préstamos PWA

Sistema completo de gestión de microcréditos y préstamos personales con análisis de riesgo, proyecciones de flujo de caja y funcionalidad offline como Progressive Web App (PWA).

## 🚀 Características Principales

- **💳 Gestión Integral de Préstamos**: Creación, seguimiento y administración completa
- **👥 Base de Datos de Clientes**: Registro detallado con historial crediticio
- **📊 Análisis de Rentabilidad**: Métricas avanzadas por cliente y período
- **⚠️ Sistema de Alertas**: Notificaciones de vencimientos y mora
- **📱 PWA Offline**: Funciona sin conexión con sincronización automática
- **🔒 Seguridad Multicapa**: Autenticación, rate limiting, validación de datos
- **📈 Dashboard Analytics**: Visualización de KPIs con Chart.js
- **♿ Accesibilidad WCAG 2.1**: Diseño inclusivo y responsive

## 🛠️ Tecnologías Utilizadas

### Backend
- **Flask 2.3+** - Framework web Python
- **SQLite** - Base de datos embebida
- **bcrypt** - Hash seguro de contraseñas
- **Werkzeug** - Utilidades WSGI

### Frontend
- **HTML5 + CSS3** - Estructura y estilos modernos
- **JavaScript ES6+** - Interactividad y validaciones
- **Chart.js** - Gráficos interactivos
- **CSS Grid + Flexbox** - Layout responsive

### PWA
- **Service Worker** - Cache offline y sincronización
- **Web App Manifest** - Instalabilidad nativa
- **IndexedDB** - Almacenamiento offline

## 📦 Instalación

### Prerrequisitos
- Python 3.8+
- Git

### Configuración Local
```bash
# Clonar repositorio
git clone <tu-repositorio-url>
cd Negocio-Prestamos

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
python -c "from database import init_db; init_db()"

# Ejecutar aplicación
python app.py
```

La aplicación estará disponible en `http://localhost:5000`

## 📱 Instalación como PWA

### En Móviles
1. Abrir la web en Chrome/Safari
2. Buscar opción "Instalar aplicación" o "Agregar a pantalla de inicio"
3. La app funcionará offline después de la primera visita

### En Desktop
1. Abrir en Chrome/Edge
2. Clic en el ícono de instalación en la barra de direcciones
3. Seguir las instrucciones de instalación

## 🗂️ Estructura del Proyecto

```
Negocio-Prestamos/
├── app.py                 # Aplicación principal Flask
├── database.py            # Gestión de base de datos
├── auth.py                # Sistema de autenticación
├── security_middleware.py # Middleware de seguridad
├── requirements.txt       # Dependencias Python
├── database.sqlite        # Base de datos SQLite
├── static/
│   ├── style.css         # Estilos principales
│   ├── manifest.json     # Manifiesto PWA
│   ├── sw.js            # Service Worker
│   └── icons/           # Iconos PWA (múltiples tamaños)
├── templates/
│   ├── base.html        # Template base
│   ├── dashboard.html   # Dashboard principal
│   └── ...              # 36+ templates HTML
└── migrations/          # Scripts de migración BD
```

## 🔧 Configuración

### Variables de Entorno
Crear archivo `.env` (opcional):
```env
FLASK_ENV=development
SECRET_KEY=tu-clave-secreta-aqui
DB_PATH=database.sqlite
```

### Configuración de Seguridad
El sistema incluye configuración de seguridad por defecto:
- Rate limiting por IP
- Validación de entrada de datos
- Headers de seguridad HTTP
- Protección CSRF
- Hash de contraseñas con bcrypt

## 📊 Base de Datos

### Tablas Principales
- **prestamos**: Información de préstamos
- **clientes**: Base de datos de clientes
- **abonos**: Registro de pagos
- **alertas**: Sistema de notificaciones
- **consolidacion**: Análisis consolidados
- **flujo_caja**: Proyecciones financieras

### Migraciones
```bash
# Ejecutar migraciones pendientes
python -c "from database import run_migrations; run_migrations()"
```

## 🔒 Seguridad

- **Autenticación**: Sistema robusto con bcrypt
- **Rate Limiting**: 100 requests/hora por IP
- **Validación**: Sanitización de todos los inputs
- **Headers Seguros**: HSTS, CSP, X-Frame-Options
- **Sesiones**: Gestión segura de sesiones de usuario

## 📱 Funcionalidades PWA

### Offline
- Cache inteligente de páginas visitadas
- Funcionamiento sin conexión
- Sincronización automática al restaurar conexión
- Almacenamiento local con IndexedDB

### Instalación
- Iconos optimizados (72px a 512px)
- Splash screens para iOS
- Shortcuts de aplicación
- Experiencia nativa en móviles

## 🚀 Deployment

### Heroku
```bash
# Instalar Heroku CLI y ejecutar:
heroku create tu-app-prestamos
git push heroku main
```

### Railway/Render
1. Conectar repositorio GitHub
2. Configurar `python app.py` como comando de inicio
3. Deploy automático

## 📈 Métricas y Analytics

- Dashboard con KPIs principales
- Análisis de rentabilidad por cliente
- Proyecciones de flujo de caja
- Gráficos interactivos con Chart.js
- Exportación de reportes

## 🤝 Contribuir

1. Fork del repositorio
2. Crear rama feature (`git checkout -b feature/nueva-funcionalidad`)
3. Commit cambios (`git commit -am 'Agregar nueva funcionalidad'`)
4. Push a la rama (`git push origin feature/nueva-funcionalidad`)
5. Crear Pull Request

## 📄 Licencia

Este proyecto está bajo licencia MIT. Ver archivo `LICENSE` para más detalles.

## 📞 Soporte

Para reportar bugs o solicitar funcionalidades:
- Crear un [Issue](../../issues)
- Contactar al desarrollador

## 🏆 Créditos

Desarrollado con ❤️ para la gestión eficiente de microcréditos y préstamos personales.

---

**⭐ Si este proyecto te fue útil, no olvides darle una estrella!**
