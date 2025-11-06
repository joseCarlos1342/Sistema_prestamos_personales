#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Script de Instalación Completa - Sistema de Gestión de Préstamos
=================================================================

Este script instala TODAS las dependencias y configura el entorno
automáticamente para que la aplicación funcione.

USO DESDE VS CODE:
    1. Abrir este archivo en VS Code
    2. Click derecho > Run Python File in Terminal
    O simplemente: python setup.py

REQUISITOS PREVIOS:
    - Python 3.8 o superior instalado
    - pip instalado
    - Conexión a Internet

AUTOR: Sistema de Gestión de Préstamos
VERSIÓN: 1.0.0
"""

import os
import sys
import subprocess
import platform
import secrets
import shutil
from pathlib import Path
from datetime import datetime

# Colores para terminal
class Colors:
    if platform.system() == 'Windows':
        # Intentar habilitar colores en Windows
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        except:
            pass

    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    END = '\033[0m'

def print_header(text):
    """Imprime un encabezado destacado"""
    width = 76
    print(f"\n{Colors.BLUE}{Colors.BOLD}{'='*width}{Colors.END}")
    print(f"{Colors.BLUE}{Colors.BOLD}  {text.center(width-4)}{Colors.END}")
    print(f"{Colors.BLUE}{Colors.BOLD}{'='*width}{Colors.END}\n")

def print_step(current, total, text):
    """Imprime el paso actual"""
    print(f"{Colors.CYAN}{Colors.BOLD}[{current}/{total}]{Colors.END} {text}")
    print(f"{Colors.CYAN}{'─'*76}{Colors.END}\n")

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
    print(f"{Colors.CYAN}ℹ {text}{Colors.END}")

def ask_yes_no(question, default="n"):
    """Pregunta Sí/No al usuario"""
    options = "s/N" if default.lower() == "n" else "S/n"
    while True:
        response = input(f"{Colors.YELLOW}❓ {question} ({options}): {Colors.END}").strip().lower()
        if not response:
            return default.lower() == "s"
        if response in ['s', 'si', 'sí', 'y', 'yes']:
            return True
        if response in ['n', 'no']:
            return False
        print_warning("Por favor responde 's' o 'n'")

def run_command(command, description, check=True, capture_output=False):
    """Ejecuta un comando del sistema"""
    try:
        if capture_output:
            result = subprocess.run(
                command,
                shell=True,
                check=check,
                capture_output=True,
                text=True
            )
            return result.stdout.strip()
        else:
            subprocess.run(command, shell=True, check=check)
            return True
    except subprocess.CalledProcessError as e:
        if check:
            print_error(f"{description} falló")
            if hasattr(e, 'stderr') and e.stderr:
                print(f"{Colors.RED}{e.stderr}{Colors.END}")
            return False
        return False
    except Exception as e:
        print_error(f"Error ejecutando {description}: {str(e)}")
        return False

def check_python_version():
    """Verifica que la versión de Python sea adecuada"""
    version = sys.version_info
    version_str = f"{version.major}.{version.minor}.{version.micro}"

    print_info(f"Python detectado: {version_str}")

    if version.major >= 3 and version.minor >= 8:
        print_success(f"Versión de Python compatible ✓")
        return True
    else:
        print_error(f"Se requiere Python 3.8 o superior (tienes {version_str})")
        print_info("Descarga Python desde: https://www.python.org/downloads/")
        return False

def check_pip():
    """Verifica que pip esté instalado"""
    try:
        import pip
        pip_version = run_command("pip --version", "Verificar pip", capture_output=True)
        print_success(f"pip instalado: {pip_version.split()[1]}")
        return True
    except ImportError:
        print_error("pip no está instalado")
        print_info("Instala pip ejecutando: python -m ensurepip --upgrade")
        return False

def create_virtual_environment():
    """Crea el entorno virtual"""
    venv_path = Path("venv")

    if venv_path.exists():
        print_warning("Ya existe un entorno virtual")
        if ask_yes_no("¿Desea recrearlo? (se eliminarán las dependencias instaladas)"):
            print_info("Eliminando entorno virtual anterior...")
            try:
                shutil.rmtree(venv_path)
                print_success("Entorno virtual eliminado")
            except Exception as e:
                print_error(f"No se pudo eliminar el entorno virtual: {e}")
                return False
        else:
            print_info("Reutilizando entorno virtual existente")
            return True

    print_info("Creando entorno virtual...")
    if run_command(f"{sys.executable} -m venv venv", "Crear entorno virtual"):
        print_success("Entorno virtual creado exitosamente")
        return True
    return False

def get_venv_python():
    """Obtiene la ruta al Python del entorno virtual"""
    if platform.system() == "Windows":
        python_path = Path("venv/Scripts/python.exe")
    else:
        python_path = Path("venv/bin/python")

    # Verificar que exista
    if not python_path.exists():
        print_error(f"No se encontró Python en el entorno virtual: {python_path}")
        return None
    return str(python_path)

def get_venv_pip():
    """Obtiene la ruta al pip del entorno virtual"""
    if platform.system() == "Windows":
        pip_path = Path("venv/Scripts/pip.exe")
    else:
        pip_path = Path("venv/bin/pip")

    # Verificar que exista
    if not pip_path.exists():
        print_error(f"No se encontró pip en el entorno virtual: {pip_path}")
        return None
    return str(pip_path)

def upgrade_pip():
    """Actualiza pip en el entorno virtual"""
    print_info("Actualizando pip, setuptools y wheel...")
    pip_path = get_venv_pip()

    if pip_path is None:
        print_error("No se puede actualizar pip: entorno virtual no encontrado")
        return False

    if run_command(
        f'"{pip_path}" install --upgrade pip setuptools wheel',
        "Actualizar pip",
        check=False
    ):
        print_success("pip actualizado")
        return True
    else:
        print_warning("No se pudo actualizar pip, continuando con versión actual...")
        return True

def install_dependencies():
    """Instala las dependencias desde requirements.txt"""
    if not Path("requirements.txt").exists():
        print_error("No se encontró el archivo requirements.txt")
        return False

    print_info("Instalando dependencias desde requirements.txt...")
    print_info("(Esto puede tardar varios minutos según tu conexión a Internet)")
    print()

    pip_path = get_venv_pip()
    if pip_path is None:
        print_error("No se puede instalar dependencias: entorno virtual no encontrado")
        return False

    if run_command(f'"{pip_path}" install -r requirements.txt', "Instalar dependencias"):
        print()
        print_success("Todas las dependencias instaladas correctamente")
        return True
    return False

def generate_secret_key():
    """Genera una clave secreta segura"""
    return secrets.token_hex(32)

def create_env_file():
    """Crea el archivo .env con configuración"""
    env_path = Path(".env")

    if env_path.exists():
        print_warning("Ya existe un archivo .env")
        if not ask_yes_no("¿Desea sobrescribirlo? (se perderá la configuración actual)"):
            print_info("Conservando archivo .env existente")
            return True

    print_info("Generando SECRET_KEY criptográficamente segura...")
    secret_key = generate_secret_key()
    print_success(f"SECRET_KEY generada: {secret_key[:16]}... (64 caracteres)")

    print_info("Creando archivo .env...")

    env_content = f"""# Configuración automática generada por setup.py
# Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

# Entorno de ejecución
FLASK_ENV=development
DEBUG=true

# Clave secreta generada automáticamente - NO COMPARTIR
SECRET_KEY={secret_key}

# Base de datos
DATABASE_PATH=database.sqlite

# Configuración de servidor
PORT=5000
HOST=0.0.0.0

# Configuración de alertas (días de anticipación)
DIAS_ALERTA=3

# Credenciales iniciales (cambiar después del primer login)
# Dejar vacío para forzar configuración inicial segura
ADMIN_USERNAME=
ADMIN_PASSWORD=
FORCE_INITIAL_SETUP=true

# Duración de sesiones (en segundos)
SESSION_DURATION_NORMAL=43200      # 12 horas
SESSION_DURATION_REMEMBER=2592000  # 30 días
"""

    try:
        with open(env_path, 'w', encoding='utf-8') as f:
            f.write(env_content)
        print_success("Archivo .env creado exitosamente")
        return True
    except Exception as e:
        print_error(f"No se pudo crear .env: {e}")
        return False

def initialize_database():
    """Inicializa la base de datos"""
    db_path = Path("database.sqlite")

    if db_path.exists():
        print_warning("Ya existe una base de datos")
        if ask_yes_no("¿Desea recrearla? (SE PERDERÁN TODOS LOS DATOS)", default="n"):
            # Crear backup
            backup_name = f"database.sqlite.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            print_info(f"Creando respaldo: {backup_name}")
            try:
                shutil.copy2(db_path, backup_name)
                print_success(f"Backup creado: {backup_name}")
                db_path.unlink()
            except Exception as e:
                print_error(f"No se pudo crear backup: {e}")
                return False
        else:
            print_info("Conservando base de datos existente")
            return True

    print_info("Inicializando base de datos...")
    python_path = get_venv_python()

    if python_path is None:
        print_error("No se puede inicializar BD: entorno virtual no encontrado")
        return False

    if run_command(
        f'"{python_path}" -c "from db import crear_base_datos; crear_base_datos(); print(\'[OK] Base de datos creada\')"',
        "Crear base de datos"
    ):
        print_success("Base de datos inicializada correctamente")
        return True
    return False

def verify_installation():
    """Verifica que todo esté correctamente instalado"""
    print_info("Verificando módulos principales...")
    python_path = get_venv_python()

    if python_path is None:
        print_error("No se puede verificar: entorno virtual no encontrado")
        return False

    modules_to_check = [
        ('app', 'Aplicación principal'),
        ('db', 'Base de datos'),
        ('auth', 'Autenticación'),
        ('config', 'Configuración'),
        ('utils', 'Utilidades'),
        ('flask', 'Flask framework'),
        ('bcrypt', 'Encriptación'),
        ('reportlab.pdfgen', 'Generación de PDFs'),
    ]

    all_ok = True
    for module, description in modules_to_check:
        result = run_command(
            f'"{python_path}" -c "import {module}"',
            f"Verificar {description}",
            check=False,
            capture_output=True
        )
        if result is not False:
            print_success(f"{description}")
        else:
            print_error(f"{description} - NO DISPONIBLE")
            all_ok = False

    return all_ok

def print_final_instructions():
    """Imprime las instrucciones finales"""
    print_header("¡INSTALACIÓN COMPLETADA EXITOSAMENTE! 🎉")

    print(f"{Colors.GREEN}{Colors.BOLD}La aplicación está lista para ejecutarse{Colors.END}\n")

    print(f"{Colors.YELLOW}{Colors.BOLD}CREDENCIALES POR DEFECTO:{Colors.END}")
    print(f"  👤 Usuario:  {Colors.CYAN}admin{Colors.END}")
    print(f"  🔑 Password: {Colors.CYAN}55118189{Colors.END}")
    print(f"  {Colors.RED}{Colors.BOLD}⚠ IMPORTANTE: Cambiar en el primer login{Colors.END}\n")

    print(f"{Colors.CYAN}{Colors.BOLD}CÓMO INICIAR LA APLICACIÓN:{Colors.END}\n")

    if platform.system() == "Windows":
        print(f"  {Colors.GREEN}Opción 1 - Doble click:{Colors.END}")
        print(f"    📁 gestion_de_creditos.bat\n")
        print(f"  {Colors.GREEN}Opción 2 - Desde VS Code:{Colors.END}")
        print(f"    1. Abrir terminal en VS Code (Ctrl + `)")
        print(f"    2. Ejecutar: {Colors.CYAN}python app.py{Colors.END}\n")
        print(f"  {Colors.GREEN}Opción 3 - Manual:{Colors.END}")
        print(f"    {Colors.CYAN}venv\\Scripts\\activate{Colors.END}")
        print(f"    {Colors.CYAN}python app.py{Colors.END}\n")
    else:
        print(f"  {Colors.GREEN}Opción 1 - Desde terminal:{Colors.END}")
        print(f"    {Colors.CYAN}source venv/bin/activate{Colors.END}")
        print(f"    {Colors.CYAN}python app.py{Colors.END}\n")
        print(f"  {Colors.GREEN}Opción 2 - Desde VS Code:{Colors.END}")
        print(f"    1. Abrir terminal en VS Code (Ctrl + `)")
        print(f"    2. Ejecutar: {Colors.CYAN}python app.py{Colors.END}\n")

    print(f"{Colors.CYAN}{Colors.BOLD}ACCESO A LA APLICACIÓN:{Colors.END}")
    print(f"  🌐 URL: {Colors.GREEN}{Colors.BOLD}http://localhost:5000{Colors.END}\n")

    print(f"{Colors.CYAN}{Colors.BOLD}PRÓXIMOS PASOS:{Colors.END}")
    print(f"  1️⃣  Iniciar la aplicación")
    print(f"  2️⃣  Abrir navegador en http://localhost:5000")
    print(f"  3️⃣  Login con credenciales por defecto")
    print(f"  4️⃣  {Colors.RED}{Colors.BOLD}Cambiar password inmediatamente{Colors.END}")
    print(f"  5️⃣  Configurar preguntas de seguridad")
    print(f"  6️⃣  Explorar el dashboard\n")

    print(f"{Colors.CYAN}{'─'*76}{Colors.END}\n")

def main():
    """Función principal del instalador"""
    # Limpiar pantalla (opcional)
    os.system('cls' if platform.system() == 'Windows' else 'clear')

    print_header("INSTALADOR AUTOMÁTICO - Sistema de Gestión de Préstamos PWA")

    print(f"{Colors.CYAN}Este script instalará automáticamente:{Colors.END}")
    print(f"  ✓ Entorno virtual de Python")
    print(f"  ✓ Todas las dependencias necesarias (Flask, bcrypt, ReportLab, etc.)")
    print(f"  ✓ Configuración con SECRET_KEY segura")
    print(f"  ✓ Base de datos SQLite inicializada")
    print(f"  ✓ Verificación completa del sistema\n")

    print_info("Este proceso puede tardar 3-5 minutos según tu conexión a Internet\n")

    if not ask_yes_no("¿Desea continuar con la instalación?", default="s"):
        print_warning("\nInstalación cancelada por el usuario")
        return 1

    # Contador de pasos
    total_steps = 6
    current_step = 0

    # Paso 1: Verificar Python
    current_step += 1
    print_step(current_step, total_steps, "Verificando Python")
    if not check_python_version() or not check_pip():
        print_error("\nInstalación abortada: Requisitos no cumplidos")
        return 1
    print()

    # Paso 2: Crear entorno virtual
    current_step += 1
    print_step(current_step, total_steps, "Creando entorno virtual")
    if not create_virtual_environment():
        print_error("\nInstalación abortada: No se pudo crear entorno virtual")
        return 1
    print()

    # Paso 3: Actualizar pip e instalar dependencias
    current_step += 1
    print_step(current_step, total_steps, "Instalando dependencias de Python")
    if not upgrade_pip():
        print_error("\nInstalación abortada: Error al actualizar pip")
        return 1
    if not install_dependencies():
        print_error("\nInstalación abortada: Error al instalar dependencias")
        print_info("Intenta ejecutar manualmente: pip install -r requirements.txt")
        return 1
    print()

    # Paso 4: Configurar variables de entorno
    current_step += 1
    print_step(current_step, total_steps, "Configurando variables de entorno")
    if not create_env_file():
        print_error("\nInstalación abortada: Error al crear .env")
        return 1
    print()

    # Paso 5: Inicializar base de datos
    current_step += 1
    print_step(current_step, total_steps, "Inicializando base de datos")
    if not initialize_database():
        print_error("\nInstalación abortada: Error al crear base de datos")
        return 1
    print()

    # Paso 6: Verificar instalación
    current_step += 1
    print_step(current_step, total_steps, "Verificando instalación")
    if not verify_installation():
        print_warning("\nAlgunas verificaciones fallaron, pero la app podría funcionar")
        print_info("Ejecuta 'python verify_installation.py' para más detalles")
    else:
        print_success("Todas las verificaciones pasaron ✓")
    print()

    # Instrucciones finales
    print_final_instructions()

    # Preguntar si quiere iniciar la app
    if ask_yes_no("¿Desea iniciar la aplicación ahora?", default="s"):
        print()
        print_info("Iniciando aplicación...")
        print_info("Presiona Ctrl+C para detener el servidor\n")
        print(f"{Colors.CYAN}{'─'*76}{Colors.END}\n")

        python_path = get_venv_python()
        if python_path is None:
            print_error("No se puede iniciar la aplicación: entorno virtual no encontrado")
            return 1

        try:
            subprocess.run(f'"{python_path}" app.py', shell=True)
        except KeyboardInterrupt:
            print(f"\n\n{Colors.YELLOW}Servidor detenido por el usuario{Colors.END}")
    else:
        print_info("\nPara iniciar la aplicación más tarde:")
        if platform.system() == "Windows":
            print_info("  - Ejecuta: gestion_de_creditos.bat")
        print_info("  - O ejecuta: python app.py\n")

    return 0

if __name__ == '__main__':
    try:
        exit_code = main()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print(f"\n\n{Colors.YELLOW}Instalación cancelada por el usuario{Colors.END}")
        sys.exit(130)
    except Exception as e:
        print_error(f"\n\nError inesperado durante la instalación: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
