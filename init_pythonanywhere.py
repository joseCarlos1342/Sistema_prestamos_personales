#!/usr/bin/env python3
"""
Script de Inicialización para PythonAnywhere

Este script automatiza la configuración inicial de la aplicación
en PythonAnywhere, incluyendo verificación de dependencias,
creación de base de datos, y generación de SECRET_KEY.

Uso:
    python3 init_pythonanywhere.py

Desde PythonAnywhere Bash console:
    cd ~/Negocio-Prestamos
    python3 init_pythonanywhere.py
"""

import os
import sys
import secrets
from pathlib import Path

# Colores para terminal
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'

def print_header(text):
    """Imprime encabezado con formato"""
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text.center(60)}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}\n")

def print_success(text):
    """Imprime mensaje de éxito"""
    print(f"{Colors.GREEN}✅ {text}{Colors.END}")

def print_error(text):
    """Imprime mensaje de error"""
    print(f"{Colors.RED}❌ {text}{Colors.END}")

def print_warning(text):
    """Imprime mensaje de advertencia"""
    print(f"{Colors.YELLOW}⚠️  {text}{Colors.END}")

def print_info(text):
    """Imprime mensaje informativo"""
    print(f"{Colors.BLUE}ℹ️  {text}{Colors.END}")

def verificar_python_version():
    """Verifica que la versión de Python sea compatible"""
    print_header("VERIFICANDO VERSIÓN DE PYTHON")

    version = sys.version_info
    print_info(f"Python {version.major}.{version.minor}.{version.micro}")

    if version.major == 3 and version.minor >= 8:
        print_success("Versión de Python compatible")
        return True
    else:
        print_error("Se requiere Python 3.8 o superior")
        return False

def verificar_dependencias():
    """Verifica que las dependencias estén instaladas"""
    print_header("VERIFICANDO DEPENDENCIAS")

    dependencias_requeridas = [
        ('flask', 'Flask'),
        ('bcrypt', 'bcrypt'),
        ('reportlab', 'ReportLab'),
        ('dotenv', 'python-dotenv'),
        ('PIL', 'Pillow'),
        ('psutil', 'psutil'),
        ('cryptography', 'cryptography'),
        ('flask_wtf', 'Flask-WTF'),
    ]

    dependencias_faltantes = []

    for modulo, nombre in dependencias_requeridas:
        try:
            __import__(modulo)
            print_success(f"{nombre} instalado")
        except ImportError:
            print_error(f"{nombre} NO instalado")
            dependencias_faltantes.append(nombre)

    if dependencias_faltantes:
        print_warning("Dependencias faltantes detectadas")
        print_info("Ejecuta: pip3.10 install --user -r requirements.txt")
        return False
    else:
        print_success("Todas las dependencias instaladas")
        return True

def generar_secret_key():
    """Genera una SECRET_KEY segura"""
    print_header("GENERANDO SECRET_KEY")

    secret_key = secrets.token_hex(32)
    print_success("SECRET_KEY generada exitosamente")
    print_info(f"SECRET_KEY={secret_key}")

    return secret_key

def crear_archivo_env(secret_key):
    """Crea archivo .env si no existe"""
    print_header("CONFIGURANDO ARCHIVO .ENV")

    env_path = Path('.env')
    env_example_path = Path('.env.example')

    if env_path.exists():
        print_warning(".env ya existe, no se sobrescribirá")
        print_info("Si quieres recrearlo, bórralo manualmente primero")
        return False

    # Leer .env.example
    if not env_example_path.exists():
        print_error(".env.example no encontrado")
        return False

    # Leer contenido de .env.example
    with open(env_example_path, 'r', encoding='utf-8') as f:
        contenido = f.read()

    # Reemplazar SECRET_KEY
    contenido = contenido.replace(
        'SECRET_KEY=tu_clave_secreta_super_segura_aqui_debe_ser_aleatoria',
        f'SECRET_KEY={secret_key}'
    )

    # Configurar FLASK_ENV a production
    contenido = contenido.replace(
        'FLASK_ENV=production',
        'FLASK_ENV=production'
    )

    # Obtener username de PythonAnywhere (si está disponible)
    username = os.environ.get('USER', 'username')
    database_path = f'/home/{username}/Negocio-Prestamos/database.sqlite'

    contenido = contenido.replace(
        'DATABASE_PATH=database.sqlite',
        f'DATABASE_PATH={database_path}'
    )

    # Guardar .env
    with open(env_path, 'w', encoding='utf-8') as f:
        f.write(contenido)

    print_success(".env creado exitosamente")
    print_info(f"Ruta de base de datos: {database_path}")

    return True

def verificar_estructura_proyecto():
    """Verifica que la estructura del proyecto sea correcta"""
    print_header("VERIFICANDO ESTRUCTURA DEL PROYECTO")

    archivos_requeridos = [
        'app.py',
        'db.py',
        'auth.py',
        'config.py',
        'utils.py',
        'requirements.txt',
        '.env.example',
        'security_middleware.py',
        'validators.py',
    ]

    directorios_requeridos = [
        'static',
        'templates',
        'static/css',
        'static/js',
        'static/icons',
    ]

    todo_correcto = True

    # Verificar archivos
    for archivo in archivos_requeridos:
        if Path(archivo).exists():
            print_success(f"Archivo encontrado: {archivo}")
        else:
            print_error(f"Archivo faltante: {archivo}")
            todo_correcto = False

    # Verificar directorios
    for directorio in directorios_requeridos:
        if Path(directorio).is_dir():
            print_success(f"Directorio encontrado: {directorio}")
        else:
            print_error(f"Directorio faltante: {directorio}")
            todo_correcto = False

    return todo_correcto

def crear_base_datos():
    """Crea la base de datos si no existe"""
    print_header("INICIALIZANDO BASE DE DATOS")

    try:
        from db import crear_base_datos as init_db

        # Verificar si ya existe
        if Path('database.sqlite').exists():
            print_warning("database.sqlite ya existe")
            respuesta = input("¿Deseas recrearla? (ADVERTENCIA: Se perderán todos los datos) [y/N]: ")
            if respuesta.lower() != 'y':
                print_info("Conservando base de datos existente")
                return True

            # Backup de la base de datos existente
            import shutil
            from datetime import datetime
            backup_name = f"database-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.sqlite"
            shutil.copy('database.sqlite', backup_name)
            print_success(f"Backup creado: {backup_name}")

        # Crear base de datos
        init_db()
        print_success("Base de datos creada exitosamente")

        # Verificar tablas creadas
        import sqlite3
        conn = sqlite3.connect('database.sqlite')
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tablas = cursor.fetchall()
        conn.close()

        print_info(f"Tablas creadas: {len(tablas)}")
        for tabla in tablas[:5]:  # Mostrar solo primeras 5
            print(f"  - {tabla[0]}")
        if len(tablas) > 5:
            print(f"  ... y {len(tablas) - 5} más")

        return True

    except Exception as e:
        print_error(f"Error al crear base de datos: {e}")
        import traceback
        traceback.print_exc()
        return False

def verificar_permisos():
    """Verifica permisos de escritura"""
    print_header("VERIFICANDO PERMISOS")

    # Verificar escritura en directorio actual
    try:
        test_file = Path('test_permisos.tmp')
        test_file.write_text('test')
        test_file.unlink()
        print_success("Permisos de escritura correctos")
        return True
    except Exception as e:
        print_error(f"No hay permisos de escritura: {e}")
        return False

def mostrar_resumen_configuracion():
    """Muestra resumen de la configuración"""
    print_header("RESUMEN DE CONFIGURACIÓN")

    username = os.environ.get('USER', 'unknown')
    home_dir = Path.home()
    project_dir = Path.cwd()

    print_info(f"Usuario PythonAnywhere: {username}")
    print_info(f"Directorio home: {home_dir}")
    print_info(f"Directorio del proyecto: {project_dir}")

    if Path('.env').exists():
        print_success("Archivo .env configurado")
    else:
        print_warning("Archivo .env NO configurado")

    if Path('database.sqlite').exists():
        db_size = Path('database.sqlite').stat().st_size
        print_success(f"Base de datos creada ({db_size / 1024:.1f} KB)")
    else:
        print_warning("Base de datos NO creada")

def mostrar_siguientes_pasos():
    """Muestra los siguientes pasos a seguir"""
    print_header("SIGUIENTES PASOS")

    print(f"{Colors.BOLD}1. Configurar Web App en PythonAnywhere:{Colors.END}")
    print("   - Ir a pestaña 'Web'")
    print("   - Click en 'Add a new web app'")
    print("   - Seleccionar 'Manual configuration'")
    print("   - Python 3.10")
    print()

    print(f"{Colors.BOLD}2. Configurar rutas:{Colors.END}")
    username = os.environ.get('USER', 'username')
    print(f"   Source code: /home/{username}/Negocio-Prestamos")
    print(f"   Working directory: /home/{username}/Negocio-Prestamos")
    print()

    print(f"{Colors.BOLD}3. Configurar archivos estáticos:{Colors.END}")
    print(f"   URL: /static/")
    print(f"   Directory: /home/{username}/Negocio-Prestamos/static")
    print()

    print(f"{Colors.BOLD}4. Configurar WSGI file:{Colors.END}")
    print("   - Copiar contenido de pythonanywhere_wsgi.py")
    print(f"   - Cambiar USERNAME por: {username}")
    print()

    print(f"{Colors.BOLD}5. Reload de la aplicación:{Colors.END}")
    print("   - Botón verde 'Reload' en pestaña Web")
    print()

    print(f"{Colors.BOLD}6. Visitar tu aplicación:{Colors.END}")
    print(f"   https://{username}.pythonanywhere.com")
    print()

    print(f"{Colors.BOLD}7. Login inicial:{Colors.END}")
    print("   Usuario: admin")
    print("   Password: 55118189")
    print("   ⚠️  CAMBIAR PASSWORD INMEDIATAMENTE")
    print()

def main():
    """Función principal"""
    print_header("INICIALIZACIÓN DE PYTHONANYWHERE")
    print_info("Sistema de Gestión de Préstamos")

    # Verificaciones
    checks = [
        ("Versión de Python", verificar_python_version),
        ("Estructura del proyecto", verificar_estructura_proyecto),
        ("Permisos de escritura", verificar_permisos),
        ("Dependencias", verificar_dependencias),
    ]

    for nombre, funcion in checks:
        if not funcion():
            print_error(f"Fallo en verificación: {nombre}")
            print_warning("Soluciona este problema antes de continuar")
            return False

    # Generar SECRET_KEY
    secret_key = generar_secret_key()

    # Crear archivo .env
    crear_archivo_env(secret_key)

    # Crear base de datos
    if not crear_base_datos():
        print_error("No se pudo crear la base de datos")
        return False

    # Mostrar resumen
    mostrar_resumen_configuracion()

    # Mostrar siguientes pasos
    mostrar_siguientes_pasos()

    print_header("INICIALIZACIÓN COMPLETADA")
    print_success("¡Todo listo para configurar la Web App!")
    print_info("Sigue los pasos indicados arriba")

    return True

if __name__ == '__main__':
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print_error("\n\nProceso interrumpido por el usuario")
        sys.exit(1)
    except Exception as e:
        print_error(f"\n\nError inesperado: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
