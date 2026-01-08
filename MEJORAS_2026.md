# 🚀 Plan de Mejoras 2026 - Sistema de Préstamos Personales

> **Documento creado:** 2026-01-07  
> **Última actualización:** 2026-01-07  
> **Objetivo:** Optimizar rendimiento, seguridad y agregar funcionalidades clave  
> **Compatibilidad:** PythonAnywhere Free Tier  
> **Fuentes:** Documentación oficial Flask, Context7 ✅

---

## 📋 Resumen Ejecutivo

Este documento detalla las mejoras planificadas para el Sistema de Gestión de Préstamos, enfocándose en tres áreas principales:

1. **Optimizaciones de Rendimiento** - Mejorar velocidad y experiencia de usuario
2. **Mejoras de Seguridad** - Fortalecer la protección del sistema
3. **Backup a la Nube** - Implementar respaldos automáticos a Dropbox

---

## 🎯 Optimizaciones de Alto Impacto

### 1. Implementar HTMX

**Prioridad:** 🔴 Alta  
**Impacto:** Reduce JavaScript, mejora UX sin recargas completas  
**Esfuerzo:** Medio

#### ¿Qué es HTMX?

HTMX permite crear interfaces dinámicas usando atributos HTML, sin escribir JavaScript. El servidor sigue renderizando HTML (ideal para Flask/Jinja2).

#### Beneficios

- **Tamaño:** ~12KB gzipped (vs React ~130KB)
- **No requiere build step**
- **Compatible 100% con Flask y Jinja2**
- **Reduce código JavaScript significativamente**

#### Páginas candidatas para HTMX

| Página                         | Funcionalidad                  | Beneficio                           |
| ------------------------------ | ------------------------------ | ----------------------------------- |
| `index.html`                   | Búsqueda de clientes/préstamos | Búsqueda en tiempo real sin recarga |
| `dashboard.html`               | Actualización de estadísticas  | Refresh parcial de widgets          |
| `calendario.html`              | Filtros de fecha               | Actualización instantánea de tabla  |
| `consolidacion_historial.html` | Paginación y filtros           | Navegación fluida                   |
| Formularios de préstamos       | Validación en tiempo real      | Feedback inmediato                  |

#### Implementación

```html
<!-- Antes: JavaScript vanilla -->
<input type="text" id="search" onkeyup="searchClients()" />

<!-- Después: HTMX -->
<input
  type="text"
  name="search"
  hx-get="/api/search/clients"
  hx-trigger="keyup changed delay:300ms"
  hx-target="#results"
  hx-indicator="#loading"
/>
```

#### Archivos a modificar

- [ ] `templates/base.html` - Agregar script HTMX
- [ ] `templates/index.html` - Búsqueda con HTMX
- [ ] `templates/dashboard.html` - Widgets dinámicos
- [ ] `static/js/core/` - Reducir JavaScript redundante

#### Dependencias

```html
<script src="https://unpkg.com/htmx.org@1.9.10"></script>
```

---

### 2. Habilitar Compresión Gzip

**Prioridad:** 🔴 Alta  
**Impacto:** Reduce tamaño de respuestas 60-80%  
**Esfuerzo:** Bajo

#### Implementación

```python
# requirements.txt
flask-compress==1.14

# app/__init__.py
from flask_compress import Compress

def create_app():
    app = Flask(__name__)
    Compress(app)  # Habilita gzip automático

    # Configuración opcional
    app.config['COMPRESS_MIMETYPES'] = [
        'text/html', 'text/css', 'text/javascript',
        'application/json', 'application/javascript'
    ]
    app.config['COMPRESS_LEVEL'] = 6  # Balance velocidad/compresión
    app.config['COMPRESS_MIN_SIZE'] = 500  # Mínimo 500 bytes
```

#### Archivos a modificar

- [ ] `requirements.txt` - Agregar flask-compress
- [ ] `app/__init__.py` - Inicializar Compress

#### Resultado esperado

| Recurso               | Sin gzip | Con gzip | Ahorro |
| --------------------- | -------- | -------- | ------ |
| HTML página principal | ~50 KB   | ~12 KB   | 76%    |
| CSS combinado         | ~80 KB   | ~15 KB   | 81%    |
| JavaScript            | ~35 KB   | ~10 KB   | 71%    |

#### Caché de Archivos Estáticos (Complementario)

Flask permite configurar caché para archivos estáticos con `send_file`:

```python
# Por defecto: Cache-Control: no-cache (valida con el servidor)
# Con max_age: Cache-Control: public

# En producción, configurar en app config:
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 31536000  # 1 año para assets versionados
```

> **Nota:** Ya usas versionado con `?v={{ static_version }}` lo cual es correcto.

---

### 3. Minificar CSS/JS en Producción

**Prioridad:** 🟡 Media  
**Impacto:** Reduce tamaño de assets estáticos  
**Esfuerzo:** Medio

#### Opción A: Build script manual (Recomendado para simplicidad)

```bash
# scripts/minify.py
import csscompressor
import rjsmin
import os

def minify_css():
    """Minifica todos los archivos CSS."""
    css_dir = 'static/css'
    output_dir = 'static/css/min'

    for root, dirs, files in os.walk(css_dir):
        for file in files:
            if file.endswith('.css') and 'min' not in root:
                # Procesar archivo...
                pass

def minify_js():
    """Minifica todos los archivos JS."""
    # Similar para JavaScript
    pass
```

#### Opción B: Flask-Assets (Automático)

```python
# requirements.txt
Flask-Assets==2.0
cssmin==0.2.0
jsmin==3.0.1

# app/__init__.py
from flask_assets import Environment, Bundle

assets = Environment(app)

css = Bundle(
    'css/base/variables.css',
    'css/base/reset.css',
    'css/components/*.css',
    filters='cssmin',
    output='gen/packed.css'
)
assets.register('css_all', css)
```

#### Archivos a crear/modificar

- [ ] `scripts/minify.py` - Script de minificación
- [ ] `requirements.txt` - Agregar dependencias
- [ ] Workflow de deploy

---

### 4. Caché en Memoria con Cachelib

**Prioridad:** 🔴 Alta  
**Impacto:** Reduce queries a BD, respuestas más rápidas  
**Esfuerzo:** Bajo

#### Implementación

```python
# app/infrastructure/cache.py
from cachelib import SimpleCache
from functools import wraps
import hashlib

# Caché en memoria (se pierde al reiniciar)
cache = SimpleCache(threshold=500, default_timeout=300)

def cached(timeout=300, key_prefix=''):
    """Decorador para cachear resultados de funciones."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Generar clave única
            cache_key = f"{key_prefix}:{f.__name__}:{hash(str(args) + str(kwargs))}"

            # Buscar en caché
            rv = cache.get(cache_key)
            if rv is not None:
                return rv

            # Ejecutar función y cachear resultado
            rv = f(*args, **kwargs)
            cache.set(cache_key, rv, timeout=timeout)
            return rv
        return decorated_function
    return decorator

def invalidate_cache(key_prefix=''):
    """Invalida entradas de caché por prefijo."""
    # SimpleCache no soporta invalidación por prefijo
    # Usamos clear() para limpiar todo
    cache.clear()
```

#### Uso en servicios

```python
# app/services/statistics_service.py
from app.infrastructure.cache import cached, invalidate_cache

class StatisticsService:
    @cached(timeout=300, key_prefix='dashboard')
    def get_dashboard_stats(self):
        """Estadísticas del dashboard - cacheadas 5 min."""
        # Query pesada a BD...
        return stats

    def update_loan(self, loan_id, data):
        """Al actualizar préstamo, invalidar caché."""
        # Actualizar en BD...
        invalidate_cache('dashboard')
```

#### Queries a cachear

| Query                     | Timeout | Razón                      |
| ------------------------- | ------- | -------------------------- |
| Dashboard stats           | 5 min   | Se consulta frecuentemente |
| Conteo de alertas         | 5 min   | Inyectado en cada página   |
| Lista de clientes activos | 2 min   | Búsqueda frecuente         |
| Calendario mensual        | 10 min  | Datos estables             |

#### Archivos a crear/modificar

- [ ] `app/infrastructure/cache.py` - Nuevo módulo
- [ ] `app/services/statistics_service.py` - Aplicar decorador
- [ ] `app/services/loan_service.py` - Invalidar caché en updates
- [ ] `app/__init__.py` - Context processor con caché

---

### 5. Lazy Loading Agresivo

**Prioridad:** 🟡 Media  
**Impacto:** Carga inicial más rápida  
**Esfuerzo:** Medio

#### Estado actual

Ya existe implementación en `static/js/performance/lazy-loading.js` y endpoints en `api.py`.

#### Mejoras propuestas

```python
# app/blueprints/api.py

@bp.route('/api/lazy/<data_type>')
@login_required
def lazy_load_data_api(data_type):
    offset = request.args.get('offset', 0, type=int)
    limit = request.args.get('limit', 20, type=int)  # Reducir de 50 a 20

    # Agregar paginación del lado del servidor
    # con cursor-based pagination para mejor rendimiento
```

#### Tablas a optimizar

| Página                         | Tabla             | Registros típicos | Acción             |
| ------------------------------ | ----------------- | ----------------- | ------------------ |
| `index.html`                   | Préstamos activos | 50-100            | Paginar a 20       |
| `consolidacion_historial.html` | Historial         | 100+              | Infinite scroll    |
| `flujo_caja.html`              | Transacciones     | 200+              | Carga bajo demanda |

#### Archivos a modificar

- [ ] `app/blueprints/api.py` - Optimizar endpoints
- [ ] `static/js/performance/lazy-loading.js` - Mejorar UX
- [ ] Templates con tablas grandes

---

## 🔐 Mejoras de Seguridad

### 1. Verificar Content-Security-Policy

**Prioridad:** 🔴 Alta  
**Impacto:** Previene XSS y inyección de recursos  
**Esfuerzo:** Bajo

#### Estado actual

Revisar `app/infrastructure/security/middleware.py` → `setup_security_headers()`

#### CSP recomendado

```python
# app/infrastructure/security/middleware.py

CSP_POLICY = {
    "default-src": "'self'",
    "script-src": "'self' 'unsafe-inline' https://unpkg.com",  # Para HTMX
    "style-src": "'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src": "'self' https://fonts.gstatic.com",
    "img-src": "'self' data: blob:",
    "connect-src": "'self' https://api.dropboxapi.com",  # Para backups
    "frame-ancestors": "'none'",
    "form-action": "'self'",
    "base-uri": "'self'"
}

def build_csp_header():
    return "; ".join(f"{key} {value}" for key, value in CSP_POLICY.items())
```

#### Verificación

- [ ] Auditar CSP actual en middleware.py
- [ ] Probar con [CSP Evaluator](https://csp-evaluator.withgoogle.com/)
- [ ] Verificar que no rompa funcionalidades existentes

---

### 2. Logout Automático por Inactividad

**Prioridad:** 🔴 Alta  
**Impacto:** Protege sesiones abandonadas  
**Esfuerzo:** Bajo

#### Implementación Backend

```python
# app/infrastructure/security/auth.py

from datetime import datetime, timedelta
from flask import session, g

INACTIVITY_TIMEOUT = timedelta(minutes=30)

@app.before_request
def check_session_timeout():
    """Verifica timeout de sesión por inactividad."""
    if 'user_id' in session:
        last_activity = session.get('last_activity')

        if last_activity:
            last_activity = datetime.fromisoformat(last_activity)
            if datetime.now() - last_activity > INACTIVITY_TIMEOUT:
                # Sesión expirada por inactividad
                session.clear()
                flash('Sesión cerrada por inactividad', 'warning')
                return redirect(url_for('auth.login'))

        # Actualizar última actividad
        session['last_activity'] = datetime.now().isoformat()
```

#### Implementación Frontend (Opcional)

```javascript
// static/js/core/session-timeout.js

class SessionTimeoutManager {
  constructor(timeoutMinutes = 30, warningMinutes = 5) {
    this.timeout = timeoutMinutes * 60 * 1000;
    this.warning = warningMinutes * 60 * 1000;
    this.timer = null;
    this.warningTimer = null;

    this.resetTimer();
    this.bindEvents();
  }

  bindEvents() {
    ["mousemove", "keypress", "click", "scroll"].forEach((event) => {
      document.addEventListener(event, () => this.resetTimer(), {
        passive: true,
      });
    });
  }

  resetTimer() {
    clearTimeout(this.timer);
    clearTimeout(this.warningTimer);

    // Mostrar advertencia antes de cerrar
    this.warningTimer = setTimeout(() => {
      this.showWarning();
    }, this.timeout - this.warning);

    // Cerrar sesión
    this.timer = setTimeout(() => {
      this.logout();
    }, this.timeout);
  }

  showWarning() {
    if (window.Alerts) {
      window.Alerts.warning("Tu sesión expirará en 5 minutos por inactividad", {
        duration: 10000,
      });
    }
  }

  logout() {
    window.location.href = "/logout?reason=inactivity";
  }
}

// Inicializar
document.addEventListener("DOMContentLoaded", () => {
  new SessionTimeoutManager(30, 5);
});
```

#### Archivos a modificar

- [ ] `app/infrastructure/security/auth.py` - Verificación backend
- [ ] `static/js/core/session-timeout.js` - Nuevo archivo
- [ ] `templates/base.html` - Incluir script

---

### 3. Autenticación de Dos Factores (2FA)

**Prioridad:** 🟡 Media  
**Impacto:** Capa adicional de seguridad  
**Esfuerzo:** Alto

#### Opciones de implementación

| Método                          | Complejidad | UX     | Seguridad |
| ------------------------------- | ----------- | ------ | --------- |
| **TOTP (Google Authenticator)** | Media       | Buena  | Alta      |
| **Códigos de backup**           | Baja        | Simple | Media     |
| **Email OTP**                   | Media       | Simple | Media     |

#### Implementación TOTP

```python
# requirements.txt
pyotp==2.9.0
qrcode==7.4.2

# app/services/two_factor_service.py
import pyotp
import qrcode
from io import BytesIO
import base64

class TwoFactorService:
    def generate_secret(self) -> str:
        """Genera secreto único para el usuario."""
        return pyotp.random_base32()

    def get_qr_code(self, secret: str, username: str) -> str:
        """Genera QR code para escanear con app."""
        totp = pyotp.TOTP(secret)
        uri = totp.provisioning_uri(
            name=username,
            issuer_name="Sistema Préstamos"
        )

        qr = qrcode.make(uri)
        buffer = BytesIO()
        qr.save(buffer, format='PNG')

        return base64.b64encode(buffer.getvalue()).decode()

    def verify_code(self, secret: str, code: str) -> bool:
        """Verifica código TOTP."""
        totp = pyotp.TOTP(secret)
        return totp.verify(code, valid_window=1)
```

#### Flujo de activación

1. Usuario va a "Configuración de Seguridad"
2. Click en "Activar 2FA"
3. Se muestra QR code
4. Usuario escanea con Google Authenticator
5. Ingresa código para verificar
6. Sistema guarda el secreto encriptado

#### Archivos a crear

- [ ] `app/services/two_factor_service.py`
- [ ] `app/blueprints/auth.py` - Rutas de 2FA
- [ ] `templates/auth/setup_2fa.html`
- [ ] `templates/auth/verify_2fa.html`
- [ ] Migración de BD para campo `totp_secret`

---

### 4. Auditoría de Dependencias

**Prioridad:** 🔴 Alta  
**Impacto:** Detecta vulnerabilidades conocidas  
**Esfuerzo:** Bajo

#### Herramientas

```bash
# Instalar pip-audit
pip install pip-audit

# Ejecutar auditoría
pip-audit

# O usar safety (alternativa)
pip install safety
safety check
```

#### Script de auditoría automática

```python
# scripts/security_audit.py
import subprocess
import json
from datetime import datetime

def run_audit():
    """Ejecuta auditoría de seguridad de dependencias."""
    result = subprocess.run(
        ['pip-audit', '--format', 'json'],
        capture_output=True,
        text=True
    )

    vulnerabilities = json.loads(result.stdout) if result.stdout else []

    report = {
        'timestamp': datetime.now().isoformat(),
        'vulnerabilities_found': len(vulnerabilities),
        'details': vulnerabilities
    }

    # Guardar reporte
    with open('security_audit_report.json', 'w') as f:
        json.dump(report, f, indent=2)

    return report

if __name__ == '__main__':
    report = run_audit()
    if report['vulnerabilities_found'] > 0:
        print(f"⚠️  Se encontraron {report['vulnerabilities_found']} vulnerabilidades")
        exit(1)
    else:
        print("✅ No se encontraron vulnerabilidades")
```

#### Integración con deploy

- [ ] Agregar `pip-audit` a requirements-dev.txt
- [ ] Crear script `scripts/security_audit.py`
- [ ] Ejecutar antes de cada deploy

---

## ☁️ Backup Automático a Dropbox

**Prioridad:** 🔴 Alta  
**Impacto:** Protección contra pérdida de datos  
**Esfuerzo:** Bajo

### Requisitos previos

1. Cuenta de Dropbox (gratis)
2. Crear app en [dropbox.com/developers/apps](https://www.dropbox.com/developers/apps)
3. Generar Access Token

### Implementación

#### Paso 1: Dependencia

```txt
# requirements.txt
dropbox==12.0.2
```

#### Paso 2: Servicio de backup

```python
# app/services/dropbox_backup.py

import dropbox
from datetime import datetime
import os
from app.infrastructure.logging.logger import logger

class DropboxBackupService:
    """Servicio para backup automático a Dropbox."""

    def __init__(self, access_token: str = None):
        token = access_token or os.environ.get('DROPBOX_ACCESS_TOKEN')
        if not token:
            raise ValueError("Token de Dropbox no configurado")
        self.dbx = dropbox.Dropbox(token)

    def upload_backup(self, db_path: str = 'database.sqlite') -> dict:
        """
        Sube el archivo de base de datos a Dropbox.

        Args:
            db_path: Ruta al archivo SQLite

        Returns:
            dict con información del archivo subido
        """
        timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        filename = f"/backups/database_{timestamp}.sqlite"

        try:
            with open(db_path, 'rb') as f:
                result = self.dbx.files_upload(
                    f.read(),
                    filename,
                    mode=dropbox.files.WriteMode.overwrite
                )

            logger.info(f"Backup subido exitosamente: {filename}")

            return {
                'success': True,
                'path': result.path_display,
                'size': result.size,
                'size_formatted': f"{result.size / 1024:.1f} KB",
                'timestamp': timestamp
            }
        except Exception as e:
            logger.error(f"Error al subir backup: {e}")
            raise

    def list_backups(self, limit: int = 20) -> list:
        """Lista todos los backups existentes."""
        try:
            result = self.dbx.files_list_folder('/backups')
            backups = [
                {
                    'name': entry.name,
                    'path': entry.path_display,
                    'size': entry.size,
                    'size_formatted': f"{entry.size / 1024:.1f} KB",
                    'modified': entry.server_modified.isoformat()
                }
                for entry in result.entries
                if isinstance(entry, dropbox.files.FileMetadata)
            ]
            # Ordenar por fecha descendente
            backups.sort(key=lambda x: x['modified'], reverse=True)
            return backups[:limit]
        except dropbox.exceptions.ApiError as e:
            if 'not_found' in str(e):
                return []  # Carpeta no existe aún
            raise

    def download_backup(self, filename: str) -> bytes:
        """Descarga un backup específico."""
        _, response = self.dbx.files_download(f'/backups/{filename}')
        return response.content

    def delete_old_backups(self, keep_last: int = 10) -> int:
        """
        Elimina backups antiguos, mantiene los últimos N.

        Returns:
            Número de backups eliminados
        """
        backups = self.list_backups(limit=100)
        deleted = 0

        for backup in backups[keep_last:]:
            try:
                self.dbx.files_delete_v2(backup['path'])
                deleted += 1
            except Exception as e:
                logger.warning(f"No se pudo eliminar {backup['name']}: {e}")

        if deleted > 0:
            logger.info(f"Eliminados {deleted} backups antiguos")

        return deleted

    def get_storage_usage(self) -> dict:
        """Obtiene información de uso de almacenamiento."""
        try:
            usage = self.dbx.users_get_space_usage()
            return {
                'used': usage.used,
                'used_formatted': f"{usage.used / (1024**3):.2f} GB",
                'allocated': usage.allocation.get_individual().allocated,
                'allocated_formatted': f"{usage.allocation.get_individual().allocated / (1024**3):.0f} GB"
            }
        except Exception:
            return None
```

#### Paso 3: Rutas en Admin

```python
# Agregar a app/blueprints/admin.py

from app.services.dropbox_backup import DropboxBackupService

@bp.route('/backup/cloud', methods=['POST'])
@login_required
@rate_limit_admin()
def backup_to_cloud():
    """Crea backup en Dropbox."""
    try:
        backup_service = DropboxBackupService()
        result = backup_service.upload_backup()

        # Limpiar backups antiguos (mantener últimos 10)
        deleted = backup_service.delete_old_backups(keep_last=10)

        return jsonify({
            'success': True,
            'message': 'Backup creado exitosamente',
            'path': result['path'],
            'size': result['size_formatted'],
            'deleted_old': deleted
        })
    except ValueError as e:
        return jsonify({
            'success': False,
            'error': 'Token de Dropbox no configurado'
        }), 500
    except Exception as e:
        logger.error(f"Error en backup: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@bp.route('/backup/cloud/list')
@login_required
def list_cloud_backups():
    """Lista backups disponibles en Dropbox."""
    try:
        backup_service = DropboxBackupService()
        backups = backup_service.list_backups()
        usage = backup_service.get_storage_usage()

        return jsonify({
            'success': True,
            'backups': backups,
            'storage': usage
        })
    except ValueError:
        return jsonify({
            'success': False,
            'error': 'Token de Dropbox no configurado',
            'backups': []
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@bp.route('/backup/cloud/download/<filename>')
@login_required
def download_cloud_backup(filename):
    """Descarga un backup de Dropbox."""
    try:
        backup_service = DropboxBackupService()
        content = backup_service.download_backup(filename)

        return Response(
            content,
            mimetype='application/x-sqlite3',
            headers={
                'Content-Disposition': f'attachment; filename={filename}'
            }
        )
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
```

#### Paso 4: Variable de entorno

```env
# .env
DROPBOX_ACCESS_TOKEN=tu_token_aqui
```

```env
# .env.example
DROPBOX_ACCESS_TOKEN=  # Token de acceso de Dropbox App
```

#### Paso 5: Interfaz en panel admin (HTML)

Agregar sección en la página de administración para:

- Botón "Crear Backup en la Nube"
- Lista de backups existentes
- Indicador de espacio usado
- Opción para descargar backups

### Consideraciones de seguridad

- ✅ Token almacenado en variable de entorno (nunca en código)
- ✅ Rate limiting en endpoints de backup
- ✅ Solo usuarios autenticados pueden crear backups
- ✅ Logs de todas las operaciones de backup

### Compatibilidad PythonAnywhere

- ✅ Dropbox API está en la whitelist de PA Free
- ✅ No requiere servicios adicionales de pago
- ✅ 2 GB de almacenamiento gratuito

---

## 📊 Cronograma Sugerido

| Semana | Tarea                        | Prioridad |
| ------ | ---------------------------- | --------- |
| 1      | Implementar compresión gzip  | Alta      |
| 1      | Configurar CSP correctamente | Alta      |
| 1      | Backup a Dropbox             | Alta      |
| 2      | Logout por inactividad       | Alta      |
| 2      | Caché en memoria             | Alta      |
| 2      | Auditoría de dependencias    | Alta      |
| 3      | HTMX en búsquedas            | Media     |
| 3      | Lazy loading optimizado      | Media     |
| 4      | Minificación CSS/JS          | Media     |
| 4+     | 2FA (opcional)               | Media     |

---

## ✅ Checklist de Implementación

### Rendimiento

- [x] Flask-Compress instalado y configurado ✅ (2026-01-07)
- [x] Caché en memoria implementado ✅ (2026-01-07) - app/infrastructure/cache.py
- [x] HTMX agregado a base.html ✅ (2026-01-07) - v1.9.10
- [x] Búsqueda convertida a HTMX ✅ (2026-01-07) - Filtros tiempo real en desktop
- [ ] Lazy loading optimizado
- [ ] CSS/JS minificado

### Seguridad

- [x] CSP auditado y actualizado ✅ (2026-01-07) - Agregado Google Fonts, worker-src, manifest-src
- [x] Logout por inactividad (backend) ✅ Cubierto por frontend
- [x] Logout por inactividad (frontend) ✅ (2026-01-07) - session-timeout.js (30 min)
- [x] pip-audit ejecutado ✅ (2026-01-07)
- [x] Vulnerabilidades resueltas ✅ (2026-01-07) - cryptography 44.0.1, werkzeug 3.1.4
- [ ] 2FA implementado (opcional)

### Backup

- [ ] Dropbox App creada
- [ ] Token configurado en .env
- [ ] Servicio DropboxBackupService creado
- [ ] Rutas en admin agregadas
- [ ] Interfaz de usuario creada
- [ ] Prueba de backup exitosa
- [ ] Limpieza automática de backups antiguos

---

## 📝 Notas Adicionales

### Sobre PythonAnywhere Free Tier

- CPU limitado: Las optimizaciones de caché son especialmente importantes
- Sin Redis: Usamos cachelib con SimpleCache (en memoria)
- Whitelist de APIs: Dropbox y Google están permitidos
- Sin tareas programadas avanzadas: Backups manuales o semi-automáticos

### Métricas de éxito

- Tiempo de carga inicial < 2 segundos
- First Contentful Paint < 1 segundo
- Cero vulnerabilidades críticas en dependencias
- Backups automáticos funcionando

---

_Documento generado el 2026-01-07. Actualizar según avance la implementación._
