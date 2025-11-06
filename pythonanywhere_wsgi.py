"""
WSGI Configuration for PythonAnywhere Deployment

Este archivo es específico para PythonAnywhere y debe configurarse en la
pestaña 'Web' de tu cuenta de PythonAnywhere.

INSTRUCCIONES:
1. En PythonAnywhere, ve a la pestaña 'Web'
2. Edita el archivo WSGI configuration file
3. Reemplaza todo el contenido con este código
4. Ajusta las rutas según tu username de PythonAnywhere
"""

import sys
import os

# ============================================================================
# CONFIGURACIÓN DE RUTAS - AJUSTAR SEGÚN TU USERNAME
# ============================================================================

# Reemplaza 'TU_USERNAME' con tu nombre de usuario de PythonAnywhere
USERNAME = 'TU_USERNAME'  # ⚠️ CAMBIAR ESTO

# Ruta al proyecto (ajustar si es necesario)
project_home = f'/home/{USERNAME}/Negocio-Prestamos'

# Agregar proyecto al path
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Agregar virtualenv al path (si usas plan pago con virtualenv)
# Descomentar las siguientes líneas si creaste un virtualenv
# virtualenv_path = f'/home/{USERNAME}/.virtualenvs/prestamos-env'
# activate_this = os.path.join(virtualenv_path, 'bin/activate_this.py')
# with open(activate_this) as f:
#     exec(f.read(), {'__file__': activate_this})

# ============================================================================
# CONFIGURACIÓN DE VARIABLES DE ENTORNO
# ============================================================================

# Cargar variables de entorno desde archivo .env
from dotenv import load_dotenv
load_dotenv(os.path.join(project_home, '.env'))

# Configuración obligatoria para producción
os.environ.setdefault('FLASK_ENV', 'production')
os.environ.setdefault('DATABASE_PATH', os.path.join(project_home, 'database.sqlite'))

# ⚠️ IMPORTANTE: Generar SECRET_KEY segura
# En la consola de PythonAnywhere, ejecuta:
# python3 -c "import secrets; print(secrets.token_hex(32))"
# Y pega el resultado aquí o en tu archivo .env
if not os.environ.get('SECRET_KEY'):
    print("⚠️ WARNING: SECRET_KEY no configurada. Usar .env o configurar aquí.")

# ============================================================================
# IMPORTAR Y CONFIGURAR LA APLICACIÓN
# ============================================================================

from app import app as application

# Debug info (comentar en producción después de verificar)
print(f"✅ WSGI Configuration loaded")
print(f"📁 Project home: {project_home}")
print(f"🗄️ Database path: {os.environ.get('DATABASE_PATH')}")
print(f"🌍 Environment: {os.environ.get('FLASK_ENV')}")

# ============================================================================
# NOTAS IMPORTANTES
# ============================================================================
"""
PASOS PARA CONFIGURAR EN PYTHONANYWHERE:

1. SUBIR CÓDIGO:
   - Opción A: Git clone desde GitHub
   - Opción B: Upload manual desde la pestaña 'Files'

2. INSTALAR DEPENDENCIAS:
   - Ir a 'Consoles' → Abrir 'Bash console'
   - cd ~/Negocio-Prestamos
   - pip3.10 install --user -r requirements.txt
     (o pip3.9 según la versión de Python que uses)

3. CONFIGURAR BASE DE DATOS:
   - En la consola Bash:
   - cd ~/Negocio-Prestamos
   - python3 -c "from db import crear_base_datos; crear_base_datos()"

4. CONFIGURAR .env:
   - Crear archivo .env en ~/Negocio-Prestamos/
   - Copiar contenido de .env.example
   - Generar SECRET_KEY segura:
     python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"

5. CONFIGURAR WEB APP:
   - Pestaña 'Web' → 'Add a new web app'
   - Manual configuration → Python 3.10 (o tu versión)
   - Source code: /home/TU_USERNAME/Negocio-Prestamos
   - Working directory: /home/TU_USERNAME/Negocio-Prestamos
   - WSGI file: copiar este contenido
   - Static files:
     URL: /static/
     Directory: /home/TU_USERNAME/Negocio-Prestamos/static

6. RECARGAR APP:
   - Botón verde "Reload TU_USERNAME.pythonanywhere.com"

7. VERIFICAR:
   - Visitar https://TU_USERNAME.pythonanywhere.com
   - Login con credenciales por defecto (admin/55118189)
   - CAMBIAR PASSWORD INMEDIATAMENTE

TROUBLESHOOTING:

- Si ves "Something went wrong":
  → Check error log en pestaña 'Web' → Error log
  → Check server log → Server log

- Si no carga CSS/JS:
  → Verificar configuración de static files
  → Verificar permisos de archivos

- Si error de base de datos:
  → Verificar que database.sqlite existe
  → Verificar permisos de escritura
  → Ejecutar migración desde consola

- Si error de SECRET_KEY:
  → Configurar en .env
  → O descomentar línea en este archivo

RENDIMIENTO:

Plan gratuito:
- 100 segundos CPU/día (reinicia diariamente)
- Si se agota, app se pausa hasta el día siguiente
- Suficiente para pruebas y uso muy ligero

Plan Hacker ($5/mes):
- 2000 segundos CPU/día
- 100,000 visitas/día
- Suficiente para negocio pequeño/mediano
"""
