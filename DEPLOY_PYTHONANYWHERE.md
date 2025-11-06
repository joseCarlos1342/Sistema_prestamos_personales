# 🚀 Guía Completa de Deploy en PythonAnywhere

Guía paso a paso para deployar el Sistema de Gestión de Préstamos en PythonAnywhere.

---

## 📋 **Prerrequisitos**

- ✅ Cuenta en PythonAnywhere (gratuita o pago)
- ✅ Código de la aplicación (este repositorio)
- ✅ Acceso a Git o capacidad de subir archivos

---

## 🎯 **OPCIÓN 1: Deploy desde GitHub (Recomendado)**

### Paso 1: Preparar Repositorio en GitHub

```bash
# En tu computadora local
cd c:\Users\Jose\Documents\Negocio-Prestamos

# Inicializar Git (si no está inicializado)
git init

# Agregar archivos
git add .

# Commit
git commit -m "Preparar para deploy en PythonAnywhere"

# Crear repositorio en GitHub y pushear
git remote add origin https://github.com/TU_USUARIO/Negocio-Prestamos.git
git branch -M main
git push -u origin main
```

### Paso 2: Clonar en PythonAnywhere

1. **Ir a PythonAnywhere** → Pestaña **"Consoles"**
2. **Abrir una "Bash console"**
3. **Ejecutar los siguientes comandos:**

```bash
# Clonar tu repositorio
git clone https://github.com/TU_USUARIO/Negocio-Prestamos.git

# Entrar al directorio
cd Negocio-Prestamos

# Verificar que los archivos están ahí
ls -la
```

---

## 🎯 **OPCIÓN 2: Subir Archivos Manualmente**

### Paso 1: Comprimir Proyecto

En tu computadora local:

```bash
# Windows
# Comprimir toda la carpeta Negocio-Prestamos en un ZIP
# Usar el explorador de archivos o 7-Zip
```

### Paso 2: Subir a PythonAnywhere

1. **Ir a PythonAnywhere** → Pestaña **"Files"**
2. **Subir el archivo ZIP** usando el botón "Upload a file"
3. **Abrir Bash console** y descomprimir:

```bash
# En PythonAnywhere Bash console
unzip Negocio-Prestamos.zip
cd Negocio-Prestamos
```

---

## 📦 **Paso 3: Instalar Dependencias**

En la **Bash console** de PythonAnywhere:

```bash
# Asegurarse de estar en el directorio del proyecto
cd ~/Negocio-Prestamos

# Instalar dependencias (usar --user para instalación local)
pip3.10 install --user -r requirements.txt

# Verificar instalación
pip3.10 check
```

**⚠️ NOTA:** Si usas Python 3.9, cambia `pip3.10` por `pip3.9`

**Posibles errores:**
- Si algún paquete falla, intentar instalar uno por uno
- Algunos paquetes pueden requerir compilación (como `bcrypt`, `cryptography`)
- En plan gratuito, algunas instalaciones pueden fallar por límites de CPU

---

## 🔐 **Paso 4: Configurar Variables de Entorno**

### Crear archivo `.env`

```bash
# En Bash console
cd ~/Negocio-Prestamos
nano .env
```

### Contenido del archivo `.env`:

```bash
# Generar SECRET_KEY primero (ver comando abajo)
SECRET_KEY=PEGAR_AQUI_TU_SECRET_KEY_GENERADA

# Configuración de entorno
FLASK_ENV=production
DEBUG=false

# Base de datos
DATABASE_PATH=/home/TU_USERNAME/Negocio-Prestamos/database.sqlite

# Alertas
DIAS_ALERTA=3

# Configuración inicial
ADMIN_USERNAME=
ADMIN_PASSWORD=
FORCE_INITIAL_SETUP=true

# Servidor
PORT=5000
HOST=0.0.0.0
```

### Generar SECRET_KEY Segura:

```bash
# En Bash console, ejecutar:
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"

# Copiar el resultado completo y pegarlo en .env
```

**Guardar archivo:**
- `Ctrl + O` (Write Out)
- `Enter` (Confirmar)
- `Ctrl + X` (Salir)

---

## 🗄️ **Paso 5: Inicializar Base de Datos**

```bash
# En Bash console
cd ~/Negocio-Prestamos

# Crear base de datos
python3 -c "from db import crear_base_datos; crear_base_datos()"

# Verificar que se creó
ls -lh database.sqlite

# Deberías ver un archivo de ~20-40 KB
```

**Verificar que la base de datos funciona:**

```bash
python3 -c "
from db import get_db_connection
conn = get_db_connection()
cursor = conn.cursor()
cursor.execute('SELECT name FROM sqlite_master WHERE type=\"table\"')
print('✅ Tablas creadas:', [row[0] for row in cursor.fetchall()])
conn.close()
"
```

---

## 🌐 **Paso 6: Configurar Web App**

### 6.1 Crear Web App

1. **Ir a pestaña "Web"** en PythonAnywhere
2. **Click en "Add a new web app"**
3. **Seleccionar dominio:**
   - Plan gratuito: `tuusername.pythonanywhere.com`
   - Plan pago: opción de dominio personalizado
4. **Seleccionar "Manual configuration"** (no usar Flask wizard)
5. **Seleccionar Python version:** Python 3.10 (recomendado)

### 6.2 Configurar Directorios

En la página de configuración de la Web App:

**Source code:**
```
/home/TU_USERNAME/Negocio-Prestamos
```

**Working directory:**
```
/home/TU_USERNAME/Negocio-Prestamos
```

### 6.3 Configurar Archivos Estáticos

En la sección **"Static files"**, agregar:

| URL | Directory |
|-----|-----------|
| `/static/` | `/home/TU_USERNAME/Negocio-Prestamos/static` |

**Importante:** Incluir las barras `/` al inicio y final.

---

## ⚙️ **Paso 7: Configurar WSGI File**

1. **En la pestaña "Web"**, encontrar la sección **"Code"**
2. **Click en el link del archivo WSGI** (algo como `/var/www/tuusername_pythonanywhere_com_wsgi.py`)
3. **Borrar todo el contenido** del archivo
4. **Copiar y pegar** el contenido del archivo `pythonanywhere_wsgi.py` que creé
5. **IMPORTANTE:** Cambiar `TU_USERNAME` por tu nombre de usuario real de PythonAnywhere
6. **Guardar el archivo**

**Contenido mínimo del WSGI (si prefieres versión corta):**

```python
import sys
import os

# CAMBIAR 'tuusername' por tu username real
USERNAME = 'tuusername'
project_home = f'/home/{USERNAME}/Negocio-Prestamos'

if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Cargar variables de entorno
from dotenv import load_dotenv
load_dotenv(os.path.join(project_home, '.env'))

# Configurar entorno
os.environ.setdefault('FLASK_ENV', 'production')
os.environ.setdefault('DATABASE_PATH', os.path.join(project_home, 'database.sqlite'))

# Importar aplicación
from app import app as application
```

---

## 🔄 **Paso 8: Recargar y Verificar**

### Recargar la Aplicación

1. **En la pestaña "Web"**, hacer scroll hasta arriba
2. **Click en el botón verde:** **"Reload tuusername.pythonanywhere.com"**
3. **Esperar 5-10 segundos**

### Verificar la Aplicación

1. **Visitar:** `https://tuusername.pythonanywhere.com`
2. **Deberías ver la página de login** del sistema
3. **Login con credenciales por defecto:**
   - Usuario: `admin`
   - Password: `55118189`

**⚠️ IMPORTANTE:** Cambiar el password inmediatamente después del primer login.

---

## 🐛 **Troubleshooting (Solución de Problemas)**

### Problema 1: "Something went wrong :("

**Solución:**
1. Ir a pestaña "Web" → **"Error log"** (link rojo)
2. Ver el último error
3. Errores comunes:

**Error: `ModuleNotFoundError: No module named 'flask'`**
```bash
# Reinstalar dependencias
pip3.10 install --user -r requirements.txt
```

**Error: `No such file or directory: 'database.sqlite'`**
```bash
# Verificar ruta de base de datos en .env
# Debe ser ruta absoluta: /home/username/Negocio-Prestamos/database.sqlite
```

**Error: `SECRET_KEY not configured`**
```bash
# Generar y configurar SECRET_KEY en .env
python3 -c "import secrets; print(secrets.token_hex(32))"
```

### Problema 2: La página carga pero sin CSS/Imágenes

**Solución:**
1. Verificar configuración de "Static files" en pestaña Web
2. URL debe ser: `/static/`
3. Directory debe ser: `/home/USERNAME/Negocio-Prestamos/static`
4. Reload de la app

### Problema 3: Error de Base de Datos

**Solución:**
```bash
# En Bash console
cd ~/Negocio-Prestamos

# Verificar permisos
chmod 664 database.sqlite

# Verificar que existe
ls -lh database.sqlite

# Si no existe, crearla
python3 -c "from db import crear_base_datos; crear_base_datos()"
```

### Problema 4: CPU Limit Exceeded (Plan Gratuito)

**Síntomas:** App se pausa, mensaje de límite de CPU

**Solución:**
- Plan gratuito: 100 segundos/día
- Se resetea a medianoche UTC
- Esperar al día siguiente o upgrade a plan pago ($5/mes)

### Problema 5: Cambios no se Reflejan

**Solución:**
```bash
# 1. Si usaste Git, hacer pull
cd ~/Negocio-Prestamos
git pull origin main

# 2. Reload de la app
# Ir a pestaña Web → Botón "Reload"

# 3. Limpiar caché del navegador
# Ctrl + Shift + R (o Cmd + Shift + R en Mac)
```

---

## 🔐 **Paso 9: Seguridad Post-Deploy**

### Checklist de Seguridad:

- [ ] **Cambiar password de admin** (primera prioridad)
- [ ] **Verificar SECRET_KEY** es única y segura
- [ ] **Verificar que `.env` NO** está en Git (`.gitignore`)
- [ ] **Configurar HTTPS** (PythonAnywhere lo hace automático)
- [ ] **Crear backup de base de datos**
- [ ] **Configurar dominio personalizado** (opcional, plan pago)
- [ ] **Revisar logs de seguridad** regularmente

### Crear Backup Manual:

```bash
# En Bash console
cd ~/Negocio-Prestamos

# Crear directorio de backups
mkdir -p backups

# Backup de base de datos
cp database.sqlite backups/database-$(date +%Y%m%d-%H%M%S).sqlite

# Backup de logs
cp security_logs.json backups/security_logs-$(date +%Y%m%d-%H%M%S).json
cp login_counter.json backups/login_counter-$(date +%Y%m%d-%H%M%S).json
```

### Automatizar Backups (Plan Pago):

En plan pago, puedes crear una "Scheduled task":

```bash
#!/bin/bash
cd /home/TU_USERNAME/Negocio-Prestamos
cp database.sqlite backups/database-$(date +\%Y\%m\%d).sqlite
find backups/ -name "database-*.sqlite" -mtime +30 -delete
```

**Configurar:** Pestaña "Tasks" → Daily at 03:00 UTC

---

## 🔄 **Actualizar la Aplicación**

### Si usas Git:

```bash
# En Bash console
cd ~/Negocio-Prestamos

# Hacer backup antes de actualizar
cp database.sqlite database-backup-$(date +%Y%m%d).sqlite

# Pull cambios
git pull origin main

# Reinstalar dependencias (si cambiaron)
pip3.10 install --user -r requirements.txt

# Reload de la app
# Ir a pestaña Web → Botón "Reload"
```

### Si subes archivos manualmente:

1. Hacer backup de `database.sqlite` y `.env`
2. Subir archivos nuevos
3. Restaurar `database.sqlite` y `.env`
4. Reload de la app

---

## 📊 **Monitoreo y Mantenimiento**

### Ver Logs en Tiempo Real:

```bash
# Error log
tail -f /var/log/tuusername.pythonanywhere.com.error.log

# Server log
tail -f /var/log/tuusername.pythonanywhere.com.server.log
```

### Ver Logs de Seguridad de la App:

```bash
cd ~/Negocio-Prestamos

# Ver últimos 20 eventos de seguridad
tail -20 security_logs.json | python3 -m json.tool

# Ver intentos de login fallidos
cat login_counter.json | python3 -m json.tool
```

### Monitorear Uso de CPU:

En la pestaña "Web" de PythonAnywhere:
- Ver "CPU seconds used today"
- Plan gratuito: 100/día
- Plan Hacker: 2000/día

---

## 💰 **Upgrade a Plan Pago**

### Cuándo hacer Upgrade:

- ✅ Superas el límite de CPU constantemente
- ✅ Necesitas dominio personalizado
- ✅ Quieres eliminar el auto-sleep
- ✅ Necesitas SSH access
- ✅ Quieres scheduled tasks para backups

### Cómo hacer Upgrade:

1. Ir a pestaña "Account"
2. Click en "Upgrade account"
3. Seleccionar plan (Hacker $5/mes recomendado)
4. Configurar pago

### Después del Upgrade:

```bash
# Crear virtualenv (mejor práctica)
mkvirtualenv --python=/usr/bin/python3.10 prestamos-env

# Instalar dependencias en virtualenv
pip install -r ~/Negocio-Prestamos/requirements.txt

# Actualizar WSGI file para usar virtualenv
# (descomentar líneas en pythonanywhere_wsgi.py)
```

---

## 🌐 **Configurar Dominio Personalizado (Plan Pago)**

### Prerrequisitos:
- Plan Hacker o superior
- Dominio registrado (GoDaddy, Namecheap, etc.)

### Pasos:

1. **En PythonAnywhere:**
   - Pestaña "Web" → "Add a new web app"
   - Seleccionar "Use a custom domain"
   - Ingresar: `tudominio.com`

2. **En tu registrador de dominios:**
   - Agregar registro CNAME:
     - Host: `www`
     - Points to: `webapp-XXXX.pythonanywhere.com`
   - Agregar registro A (para dominio raíz):
     - Host: `@`
     - IP: (la que te proporcione PythonAnywhere)

3. **Configurar HTTPS:**
   - PythonAnywhere → Pestaña "Web" → Sección "Security"
   - Click "Force HTTPS"
   - Certificado SSL se genera automáticamente (Let's Encrypt)

---

## 📞 **Soporte y Ayuda**

### Recursos Oficiales:
- **Documentación:** https://help.pythonanywhere.com/
- **Forum:** https://www.pythonanywhere.com/forums/
- **Email:** support@pythonanywhere.com

### Documentación de la App:
- `README.md` - Información general
- `CLAUDE.md` - Comandos y desarrollo
- `.env.example` - Variables de entorno

### Errores Comunes:
Consultar la sección de Troubleshooting arriba.

---

## ✅ **Checklist Final**

Antes de considerar el deploy completo:

- [ ] ✅ App carga correctamente en el navegador
- [ ] ✅ Login funciona con credenciales por defecto
- [ ] ✅ Password de admin cambiado
- [ ] ✅ CSS y JavaScript cargando correctamente
- [ ] ✅ Puedes crear un préstamo de prueba
- [ ] ✅ Puedes registrar un abono
- [ ] ✅ Dashboard muestra datos correctamente
- [ ] ✅ SECRET_KEY configurada y segura
- [ ] ✅ Backup de base de datos creado
- [ ] ✅ Logs de errores revisados (sin errores críticos)
- [ ] ✅ HTTPS funcionando (candado verde en navegador)

---

## 🎉 **¡Felicidades!**

Tu Sistema de Gestión de Préstamos está ahora en producción en PythonAnywhere.

**Próximos pasos:**
1. Familiarizarte con la interfaz
2. Agregar tus clientes reales
3. Configurar alertas según tus necesidades
4. Revisar logs de seguridad regularmente
5. Crear backups periódicos

**¿Necesitas ayuda?** Revisa la documentación o contacta soporte.

---

**Última actualización:** 2025-11-05
**Versión de la guía:** 1.0
