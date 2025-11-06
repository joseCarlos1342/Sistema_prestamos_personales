# 🚀 Guía de Instalación Completa

Esta guía detalla cómo instalar y configurar el Sistema de Gestión de Préstamos en tu equipo.

## 📋 Requisitos Previos

Antes de comenzar, asegúrate de tener instalado:

- **Python 3.8 o superior** ([Descargar Python](https://www.python.org/downloads/))
- **pip** (gestor de paquetes de Python, incluido con Python)
- **Conexión a Internet** (para descargar dependencias)
- **10 MB de espacio en disco** (para la aplicación y dependencias)

### Verificar Instalación de Python

**Windows:**
```cmd
python --version
pip --version
```

**Linux/Mac:**
```bash
python3 --version
pip3 --version
```

Deberías ver algo como `Python 3.8.x` o superior.

---

## 🎯 Instalación Automática (Recomendado)

La forma más fácil es usar el instalador automático en Python.

### Método Simple (Cualquier plataforma)

```bash
python setup.py
```

### Desde VS Code (Recomendado)

1. **Abre** `setup.py` en VS Code
2. **Click derecho** en el editor
3. **Selecciona** "Run Python File in Terminal"
4. **¡Listo!** Sigue las instrucciones en pantalla

### Desde Terminal Integrada

1. **Abre terminal** en VS Code (`Ctrl + Ñ` o `Ctrl + \``)
2. **Ejecuta:**
   ```bash
   python setup.py
   ```
3. **Sigue las instrucciones** en pantalla

### ¿Qué hace el instalador automático?

El script de instalación realizará automáticamente:

✅ Verificar que Python esté instalado correctamente
✅ Crear un entorno virtual aislado
✅ Instalar todas las dependencias necesarias (Flask, bcrypt, ReportLab, etc.)
✅ Generar una clave secreta criptográficamente segura
✅ Crear el archivo de configuración `.env`
✅ Inicializar la base de datos SQLite con todas las tablas
✅ Verificar que todo funcione correctamente
✅ Ofrecer iniciar la aplicación inmediatamente

---

## 🔧 Instalación Manual

Si prefieres instalar manualmente o el instalador automático falla, sigue estos pasos:

### 1. Crear Entorno Virtual

**Windows:**
```cmd
python -m venv venv
venv\Scripts\activate
```

**Linux/Mac:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 2. Actualizar pip

```bash
python -m pip install --upgrade pip
```

### 3. Instalar Dependencias

```bash
pip install -r requirements.txt
```

Esto instalará:
- Flask 2.3.3 (framework web)
- bcrypt 4.3.0 (encriptación de contraseñas)
- ReportLab 4.4.3 (generación de PDFs)
- python-dateutil 2.9.0 (manejo de fechas)
- psutil 7.0.0 (monitoreo del sistema)
- Pillow 11.3.0 (procesamiento de imágenes)
- Flask-WTF 1.2.1 (formularios y CSRF)
- Flask-Session 0.5.0 (sesiones)
- python-dotenv 1.1.1 (variables de entorno)
- cryptography 43.0.1 (encriptación)
- Y más...

### 4. Configurar Variables de Entorno

Copia el archivo de ejemplo y personalízalo:

**Windows:**
```cmd
copy .env.example .env
```

**Linux/Mac:**
```bash
cp .env.example .env
```

Edita el archivo `.env` y configura al menos:

```ini
# IMPORTANTE: Genera una clave segura
SECRET_KEY=tu_clave_super_secreta_aqui

# Entorno
FLASK_ENV=development
DEBUG=true

# Base de datos
DATABASE_PATH=database.sqlite

# Servidor
PORT=5000
HOST=0.0.0.0
```

**Generar SECRET_KEY segura:**
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

### 5. Inicializar Base de Datos

```bash
python -c "from db import crear_base_datos; crear_base_datos()"
```

### 6. Verificar Instalación

```bash
python verify_installation.py
```

Este script verificará que todo esté correctamente instalado.

---

## ✅ Verificación Post-Instalación

Ejecuta el script de verificación para asegurarte de que todo funciona:

```bash
python verify_installation.py
```

Deberías ver algo como:

```
✓ Versión de Python: Python 3.11.x
✓ Archivos principales
✓ Estructura de directorios
✓ Dependencias de Python
✓ Módulos de la aplicación
✓ Configuración de entorno
✓ Base de datos

✓ TODAS LAS VERIFICACIONES PASARON
```

---

## 🚀 Iniciar la Aplicación

### Método 1: Desde el instalador

Al finalizar la instalación automática (`python setup.py`), el script te preguntará si deseas iniciar la app inmediatamente.

### Método 2: Script de Windows (solo Windows)

```cmd
gestion_de_creditos.bat
```

### Método 3: Desde VS Code

1. Abre `app.py` en el editor
2. Click derecho → "Run Python File in Terminal"
3. O presiona `F5` para modo debug

### Método 4: Manual

**Activar entorno virtual:**

Windows:
```cmd
venv\Scripts\activate
```

Linux/Mac:
```bash
source venv/bin/activate
```

**Ejecutar aplicación:**
```bash
python app.py
```

---

## 🌐 Acceder a la Aplicación

Una vez iniciada, abre tu navegador en:

```
http://localhost:5000
```

### 🔐 Credenciales por Defecto

**Usuario:** `admin`
**Contraseña:** `55118189`

> ⚠️ **IMPORTANTE:** Cambia estas credenciales en el primer inicio de sesión por seguridad.

---

## 🔍 Solución de Problemas

### Error: "Python no está instalado"

**Solución:** Instala Python desde [python.org](https://www.python.org/downloads/)

- En Windows, marca la opción **"Add Python to PATH"** durante la instalación

### Error: "pip no reconocido"

**Solución:**

Windows:
```cmd
python -m ensurepip --upgrade
```

Linux/Mac:
```bash
sudo apt-get install python3-pip  # Ubuntu/Debian
brew install python3              # macOS
```

### Error: "No module named 'venv'"

**Solución:**

Ubuntu/Debian:
```bash
sudo apt-get install python3-venv
```

Fedora/RHEL:
```bash
sudo dnf install python3-venv
```

### Error al instalar dependencias

**Solución 1:** Actualizar pip
```bash
python -m pip install --upgrade pip setuptools wheel
```

**Solución 2:** Instalar dependencias una por una
```bash
pip install flask
pip install bcrypt
pip install reportlab
# ... etc
```

**Solución 3:** Usar un mirror alternativo
```bash
pip install -r requirements.txt -i https://pypi.org/simple
```

### Error: "Permission denied"

**Linux/Mac:** Ejecuta con permisos de usuario (NO uses sudo en el entorno virtual)

**Windows:** Ejecuta CMD/PowerShell como Administrador

### La base de datos no se crea

**Solución:**
1. Verifica que tienes permisos de escritura en la carpeta
2. Elimina `database.sqlite` si existe y vuelve a crear
3. Ejecuta manualmente:
   ```bash
   python
   >>> from db import crear_base_datos
   >>> crear_base_datos()
   >>> exit()
   ```

### Puerto 5000 en uso

**Solución:** Cambia el puerto en `.env`:
```ini
PORT=8000
```

O al ejecutar:
```bash
PORT=8000 python app.py
```

### Error: "ModuleNotFoundError"

**Solución:** Asegúrate de que el entorno virtual esté activado:

Windows:
```cmd
venv\Scripts\activate
```

Linux/Mac:
```bash
source venv/bin/activate
```

Luego reinstala dependencias:
```bash
pip install -r requirements.txt
```

---

## 📦 Estructura de Archivos Después de la Instalación

```
Negocio-Prestamos/
├── venv/                          # Entorno virtual (auto-generado)
├── database.sqlite                # Base de datos (auto-generado)
├── .env                          # Configuración (auto-generado)
├── security_logs.json            # Logs de seguridad (auto-generado)
├── login_counter.json            # Contador de intentos (auto-generado)
├── app.py                        # Aplicación principal
├── db.py                         # Capa de base de datos
├── auth.py                       # Sistema de autenticación
├── requirements.txt              # Dependencias
├── install.bat                   # Instalador Windows
├── install.sh                    # Instalador Linux/Mac
├── verify_installation.py        # Script de verificación
├── gestion_de_creditos.bat      # Iniciador Windows
├── templates/                    # Plantillas HTML
├── static/                       # Archivos estáticos (CSS, JS, iconos)
└── ...
```

---

## 🔄 Actualización

Para actualizar a una nueva versión:

1. **Respaldar base de datos:**
   ```bash
   cp database.sqlite database.sqlite.backup
   ```

2. **Actualizar código:**
   ```bash
   git pull origin main
   ```

3. **Activar entorno virtual:**
   ```bash
   source venv/bin/activate  # Linux/Mac
   venv\Scripts\activate     # Windows
   ```

4. **Actualizar dependencias:**
   ```bash
   pip install -r requirements.txt --upgrade
   ```

5. **Verificar instalación:**
   ```bash
   python verify_installation.py
   ```

---

## 🧹 Desinstalación

Para desinstalar completamente:

1. **Desactivar entorno virtual:**
   ```bash
   deactivate
   ```

2. **Eliminar carpeta del proyecto:**

   Windows:
   ```cmd
   rmdir /s /q C:\ruta\a\Negocio-Prestamos
   ```

   Linux/Mac:
   ```bash
   rm -rf /ruta/a/Negocio-Prestamos
   ```

---

## 📚 Próximos Pasos

Después de instalar:

1. ✅ [Cambiar credenciales por defecto](README.md#credenciales)
2. ✅ Configurar preguntas de seguridad
3. ✅ Explorar el dashboard
4. ✅ Crear tu primer préstamo
5. ✅ Configurar backups automáticos
6. ✅ Revisar la [documentación completa](DOCUMENTACION.md)

---

## 🆘 Soporte

Si tienes problemas con la instalación:

1. **Revisa esta guía** de solución de problemas
2. **Ejecuta el verificador:** `python verify_installation.py`
3. **Consulta los logs:** Revisa los errores en la consola
4. **Reporta el problema:** [Issues en GitHub](../../issues)

---

## 📝 Notas Adicionales

### Requisitos de Sistema

- **CPU:** Procesador de 1 GHz o superior
- **RAM:** 512 MB mínimo (1 GB recomendado)
- **Disco:** 100 MB de espacio libre
- **Sistema Operativo:** Windows 7+, Linux, macOS 10.12+

### Navegadores Compatibles

- ✅ Google Chrome 90+
- ✅ Firefox 88+
- ✅ Microsoft Edge 90+
- ✅ Safari 14+
- ✅ Opera 76+

### Modo Producción

Para desplegar en producción, consulta [DEPLOYMENT.md](docs/DEPLOYMENT.md)

Consideraciones importantes:
- Usa `FLASK_ENV=production` en `.env`
- Genera una `SECRET_KEY` única y segura
- Configura HTTPS
- Usa un servidor WSGI (Gunicorn, uWSGI)
- Configura backups automáticos

---

**Versión:** 1.1.0
**Última actualización:** 2025-10-14
