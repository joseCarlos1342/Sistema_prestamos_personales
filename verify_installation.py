#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Script de Verificación de Instalación
======================================

Este script verifica que todos los componentes del sistema estén
correctamente instalados y configurados.

Uso:
    python verify_installation.py
"""

import sys
import os
from pathlib import Path
import importlib.util

# Colores ANSI para terminal
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'

def print_header(text):
    """Imprime encabezado con formato"""
    print(f"\n{Colors.BLUE}{Colors.BOLD}{'='*70}{Colors.END}")
    print(f"{Colors.BLUE}{Colors.BOLD}  {text}{Colors.END}")
    print(f"{Colors.BLUE}{Colors.BOLD}{'='*70}{Colors.END}\n")

def print_success(text):
    """Imprime mensaje de éxito"""
    print(f"{Colors.GREEN}✓ {text}{Colors.END}")

def print_error(text):
    """Imprime mensaje de error"""
    print(f"{Colors.RED}✗ {text}{Colors.END}")

def print_warning(text):
    """Imprime mensaje de advertencia"""
    print(f"{Colors.YELLOW}⚠ {text}{Colors.END}")

def print_info(text):
    """Imprime mensaje informativo"""
    print(f"{Colors.BLUE}ℹ {text}{Colors.END}")

def check_python_version():
    """Verifica la versión de Python"""
    print_info("Verificando versión de Python...")
    version = sys.version_info

    if version.major >= 3 and version.minor >= 8:
        print_success(f"Python {version.major}.{version.minor}.{version.micro}")
        return True
    else:
        print_error(f"Python {version.major}.{version.minor}.{version.micro} - Se requiere Python 3.8+")
        return False

def check_required_files():
    """Verifica que existan los archivos requeridos"""
    print_info("Verificando archivos principales...")

    required_files = [
        'app.py',
        'db.py',
        'auth.py',
        'config.py',
        'utils.py',
        'requirements.txt',
        '.env.example',
        'gestion_de_creditos.bat'
    ]

    all_exist = True
    for file in required_files:
        if Path(file).exists():
            print_success(f"{file}")
        else:
            print_error(f"{file} - NO ENCONTRADO")
            all_exist = False

    return all_exist

def check_directories():
    """Verifica que existan los directorios necesarios"""
    print_info("Verificando estructura de directorios...")

    required_dirs = [
        'templates',
        'static',
        'static/css',
        'static/js',
        'static/icons'
    ]

    all_exist = True
    for directory in required_dirs:
        if Path(directory).is_dir():
            file_count = len(list(Path(directory).iterdir()))
            print_success(f"{directory}/ ({file_count} archivos)")
        else:
            print_error(f"{directory}/ - NO ENCONTRADO")
            all_exist = False

    return all_exist

def check_module(module_name, display_name=None):
    """Verifica que un módulo de Python pueda importarse"""
    if display_name is None:
        display_name = module_name

    try:
        __import__(module_name)
        print_success(f"{display_name}")
        return True
    except ImportError as e:
        print_error(f"{display_name} - {str(e)}")
        return False

def check_python_dependencies():
    """Verifica las dependencias de Python"""
    print_info("Verificando dependencias de Python...")

    dependencies = [
        ('flask', 'Flask'),
        ('werkzeug', 'Werkzeug'),
        ('jinja2', 'Jinja2'),
        ('bcrypt', 'bcrypt'),
        ('reportlab', 'ReportLab'),
        ('dateutil', 'python-dateutil'),
        ('psutil', 'psutil'),
        ('PIL', 'Pillow'),
        ('flask_wtf', 'Flask-WTF'),
        ('flask_session', 'Flask-Session'),
        ('dotenv', 'python-dotenv'),
        ('cryptography', 'cryptography')
    ]

    all_installed = True
    for module, name in dependencies:
        if not check_module(module, name):
            all_installed = False

    return all_installed

def check_application_modules():
    """Verifica los módulos propios de la aplicación"""
    print_info("Verificando módulos de la aplicación...")

    app_modules = [
        'app',
        'db',
        'auth',
        'config',
        'utils',
        'security_middleware',
        'validators',
        'cache_manager',
        'db_optimizer',
        'audit_system',
        'secure_backup',
        'security_validator'
    ]

    all_ok = True
    for module in app_modules:
        if not check_module(module):
            all_ok = False

    return all_ok

def check_environment_file():
    """Verifica el archivo de configuración .env"""
    print_info("Verificando configuración de entorno...")

    if Path('.env').exists():
        print_success("Archivo .env encontrado")

        # Verificar contenido básico
        with open('.env', 'r', encoding='utf-8') as f:
            content = f.read()

        required_vars = ['SECRET_KEY', 'FLASK_ENV', 'DATABASE_PATH']
        missing_vars = []

        for var in required_vars:
            if var not in content:
                missing_vars.append(var)

        if missing_vars:
            print_warning(f"Variables faltantes en .env: {', '.join(missing_vars)}")
            return False
        else:
            print_success("Todas las variables requeridas están presentes")
            return True
    else:
        print_warning("Archivo .env no encontrado - se usará .env.example")
        return Path('.env.example').exists()

def check_database():
    """Verifica la base de datos"""
    print_info("Verificando base de datos...")

    if Path('database.sqlite').exists():
        size = Path('database.sqlite').stat().st_size
        print_success(f"database.sqlite encontrada ({size:,} bytes)")

        # Intentar conectar a la base de datos
        try:
            import sqlite3
            conn = sqlite3.connect('database.sqlite')
            cursor = conn.cursor()

            # Verificar tablas principales
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]

            required_tables = ['prestamos', 'abonos', 'usuarios', 'logs']
            missing_tables = [t for t in required_tables if t not in tables]

            if missing_tables:
                print_warning(f"Tablas faltantes: {', '.join(missing_tables)}")
                conn.close()
                return False

            print_success(f"Base de datos válida con {len(tables)} tablas")
            conn.close()
            return True

        except Exception as e:
            print_error(f"Error al verificar base de datos: {str(e)}")
            return False
    else:
        print_warning("Base de datos no encontrada - se creará al iniciar la aplicación")
        return True

def check_virtual_environment():
    """Verifica si se está ejecutando en un entorno virtual"""
    print_info("Verificando entorno virtual...")

    in_venv = hasattr(sys, 'real_prefix') or (
        hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix
    )

    if in_venv:
        print_success("Ejecutando en entorno virtual")
        return True
    else:
        print_warning("NO está ejecutando en entorno virtual (recomendado)")
        return True  # No es crítico, solo recomendado

def get_module_version(module_name):
    """Obtiene la versión de un módulo si está disponible"""
    try:
        module = __import__(module_name)
        if hasattr(module, '__version__'):
            return module.__version__
        return "instalado"
    except:
        return "NO INSTALADO"

def print_summary():
    """Imprime un resumen de versiones de dependencias principales"""
    print_info("Resumen de versiones:")

    key_modules = {
        'Flask': 'flask',
        'bcrypt': 'bcrypt',
        'ReportLab': 'reportlab',
        'Pillow': 'PIL',
        'cryptography': 'cryptography'
    }

    for name, module in key_modules.items():
        version = get_module_version(module)
        if version != "NO INSTALADO":
            print(f"  • {name}: {version}")
        else:
            print_error(f"  • {name}: {version}")

def main():
    """Función principal de verificación"""
    print_header("VERIFICACIÓN DE INSTALACIÓN - Sistema de Gestión de Préstamos")

    checks = []

    # Ejecutar todas las verificaciones
    checks.append(("Versión de Python", check_python_version()))
    print()

    checks.append(("Archivos principales", check_required_files()))
    print()

    checks.append(("Estructura de directorios", check_directories()))
    print()

    checks.append(("Entorno virtual", check_virtual_environment()))
    print()

    checks.append(("Dependencias de Python", check_python_dependencies()))
    print()

    checks.append(("Módulos de la aplicación", check_application_modules()))
    print()

    checks.append(("Configuración de entorno", check_environment_file()))
    print()

    checks.append(("Base de datos", check_database()))
    print()

    # Resumen de versiones
    print_summary()
    print()

    # Resultado final
    print_header("RESULTADO DE LA VERIFICACIÓN")

    passed = sum(1 for _, status in checks if status)
    total = len(checks)

    print(f"\nVerificaciones completadas: {passed}/{total}\n")

    for name, status in checks:
        if status:
            print_success(f"{name}")
        else:
            print_error(f"{name}")

    print()

    if passed == total:
        print_success("✓ TODAS LAS VERIFICACIONES PASARON")
        print_info("La aplicación está lista para ejecutarse: python app.py")
        return 0
    else:
        print_warning(f"⚠ {total - passed} VERIFICACIONES FALLARON")
        print_info("Revise los errores anteriores antes de ejecutar la aplicación")

        if not check_module('flask'):
            print_error("\nDependencias no instaladas. Ejecute:")
            print_error("  pip install -r requirements.txt")

        return 1

if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print_warning("\n\nVerificación cancelada por el usuario")
        sys.exit(130)
    except Exception as e:
        print_error(f"\n\nError inesperado: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
