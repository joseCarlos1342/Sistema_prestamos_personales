#!/usr/bin/env python3
"""
Script de Preparación para Migración de Base de Datos a PythonAnywhere

Este script prepara tu base de datos existente para ser migrada a PythonAnywhere,
creando backups, verificando integridad y generando un reporte detallado.

Uso:
    python prepare_migration.py
"""

import os
import sys
import sqlite3
import shutil
from datetime import datetime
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
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*70}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text.center(70)}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*70}{Colors.END}\n")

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

def verificar_base_datos():
    """Verifica que la base de datos existe"""
    print_header("VERIFICANDO BASE DE DATOS")

    db_path = Path('database.sqlite')

    if not db_path.exists():
        print_error("No se encontró database.sqlite")
        print_info("Asegúrate de ejecutar este script en el directorio del proyecto")
        return False

    db_size = db_path.stat().st_size / 1024  # KB
    print_success(f"Base de datos encontrada: database.sqlite")
    print_info(f"Tamaño: {db_size:.2f} KB")

    return True

def verificar_integridad():
    """Verifica la integridad de la base de datos"""
    print_header("VERIFICANDO INTEGRIDAD")

    try:
        conn = sqlite3.connect('database.sqlite')
        cursor = conn.cursor()

        # Verificar integridad
        cursor.execute('PRAGMA integrity_check')
        result = cursor.fetchone()[0]

        if result == 'ok':
            print_success("Integridad de la base de datos: OK")
        else:
            print_error(f"Problemas de integridad: {result}")
            conn.close()
            return False

        conn.close()
        return True

    except Exception as e:
        print_error(f"Error al verificar integridad: {e}")
        return False

def contar_registros():
    """Cuenta registros en las tablas principales"""
    print_header("CONTANDO REGISTROS")

    try:
        conn = sqlite3.connect('database.sqlite')
        cursor = conn.cursor()

        # Obtener todas las tablas
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = cursor.fetchall()

        print(f"Total de tablas: {len(tables)}\n")

        # Tablas principales
        tablas_principales = {
            'prestamos': 'Préstamos',
            'clientes': 'Clientes',
            'abonos': 'Abonos',
            'usuarios': 'Usuarios',
            'prestamos_riesgo': 'Análisis de Riesgo',
            'logs': 'Logs del Sistema',
            'active_sessions': 'Sesiones Activas'
        }

        totals = {}

        for tabla_nombre, tabla_display in tablas_principales.items():
            try:
                cursor.execute(f'SELECT COUNT(*) FROM {tabla_nombre}')
                count = cursor.fetchone()[0]
                totals[tabla_nombre] = count
                print_success(f"{tabla_display}: {count} registros")
            except sqlite3.OperationalError:
                print_warning(f"{tabla_display}: tabla no encontrada")

        conn.close()
        return totals

    except Exception as e:
        print_error(f"Error al contar registros: {e}")
        return {}

def crear_backup():
    """Crea backup de la base de datos"""
    print_header("CREANDO BACKUP")

    try:
        # Crear directorio de backups
        backup_dir = Path('backups')
        backup_dir.mkdir(exist_ok=True)

        # Timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        # Nombre del backup
        backup_name = f'database_MIGRACION_{timestamp}.sqlite'
        backup_path = backup_dir / backup_name

        # Copiar base de datos
        shutil.copy2('database.sqlite', backup_path)

        backup_size = backup_path.stat().st_size / 1024  # KB

        print_success(f"Backup creado: {backup_path}")
        print_info(f"Tamaño: {backup_size:.2f} KB")

        return str(backup_path)

    except Exception as e:
        print_error(f"Error al crear backup: {e}")
        return None

def verificar_usuarios():
    """Verifica usuarios en la base de datos"""
    print_header("VERIFICANDO USUARIOS")

    try:
        conn = sqlite3.connect('database.sqlite')
        cursor = conn.cursor()

        cursor.execute('SELECT username, created_at FROM usuarios')
        usuarios = cursor.fetchall()

        print(f"Usuarios encontrados: {len(usuarios)}\n")

        for username, created_at in usuarios:
            print_info(f"Usuario: {username} (creado: {created_at})")

        conn.close()
        return len(usuarios) > 0

    except Exception as e:
        print_error(f"Error al verificar usuarios: {e}")
        return False

def generar_reporte(totals, backup_path):
    """Genera reporte de migración"""
    print_header("GENERANDO REPORTE")

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    report_path = f'REPORTE_MIGRACION_{timestamp}.txt'

    try:
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write("="*70 + "\n")
            f.write("REPORTE DE PREPARACIÓN PARA MIGRACIÓN A PYTHONANYWHERE\n")
            f.write("="*70 + "\n\n")

            f.write(f"Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Base de datos: database.sqlite\n")
            f.write(f"Backup creado: {backup_path}\n\n")

            f.write("RESUMEN DE DATOS:\n")
            f.write("-"*70 + "\n")

            for tabla, count in totals.items():
                f.write(f"{tabla:30} {count:>10} registros\n")

            f.write("\n")
            f.write("PRÓXIMOS PASOS:\n")
            f.write("-"*70 + "\n")
            f.write("1. Subir database.sqlite a PythonAnywhere (pestaña Files)\n")
            f.write("2. Clonar código desde GitHub\n")
            f.write("3. Instalar dependencias: pip3.10 install --user -r requirements.txt\n")
            f.write("4. Configurar .env con SECRET_KEY y rutas\n")
            f.write("5. Configurar Web App en PythonAnywhere\n")
            f.write("6. Verificar que los datos aparezcan correctamente\n\n")

            f.write("IMPORTANTE:\n")
            f.write("-"*70 + "\n")
            f.write("- NO ejecutar init_pythonanywhere.py (crearía BD vacía)\n")
            f.write("- NO subir database.sqlite a Git (datos sensibles)\n")
            f.write("- Configurar FORCE_INITIAL_SETUP=false en .env\n")
            f.write("- Guardar este backup en lugar seguro\n\n")

            f.write("CONSULTAR:\n")
            f.write("-"*70 + "\n")
            f.write("- MIGRAR_BASE_DE_DATOS.md - Guía detallada\n")
            f.write("- DEPLOY_PYTHONANYWHERE.md - Deploy general\n")

        print_success(f"Reporte generado: {report_path}")
        return report_path

    except Exception as e:
        print_error(f"Error al generar reporte: {e}")
        return None

def mostrar_instrucciones(totals, backup_path, report_path):
    """Muestra instrucciones finales"""
    print_header("PRÓXIMOS PASOS")

    print(f"{Colors.BOLD}Tu base de datos está lista para migrar:{Colors.END}\n")

    total_prestamos = totals.get('prestamos', 0)
    total_clientes = totals.get('clientes', 0)
    total_abonos = totals.get('abonos', 0)

    print(f"  📊 {total_prestamos} préstamos")
    print(f"  👥 {total_clientes} clientes")
    print(f"  💰 {total_abonos} abonos")
    print(f"  💾 Backup: {backup_path}")
    print(f"  📄 Reporte: {report_path}")

    print(f"\n{Colors.BOLD}Pasos para migrar a PythonAnywhere:{Colors.END}\n")

    print("1️⃣  Ir a PythonAnywhere → Pestaña 'Files'")
    print("2️⃣  Subir database.sqlite desde tu computadora")
    print("3️⃣  Abrir Bash Console:")
    print("     git clone https://github.com/joseCarlos1342/Sistema_prestamos_personales.git")
    print("     cd Sistema_prestamos_personales")
    print("     pip3.10 install --user -r requirements.txt")
    print("4️⃣  Configurar .env (ver MIGRAR_BASE_DE_DATOS.md)")
    print("5️⃣  Configurar Web App (ver guía)")
    print("6️⃣  ¡Verificar que tus datos aparezcan!")

    print(f"\n{Colors.BOLD}{Colors.YELLOW}⚠️  IMPORTANTE:{Colors.END}")
    print(f"{Colors.YELLOW}  • NO ejecutar init_pythonanywhere.py (crearía BD vacía)")
    print(f"  • NO subir database.sqlite a Git (datos sensibles)")
    print(f"  • Guardar backup en lugar seguro")
    print(f"  • Consultar MIGRAR_BASE_DE_DATOS.md para detalles{Colors.END}")

    print(f"\n{Colors.BOLD}{Colors.GREEN}✅ ¡Todo listo para migrar!{Colors.END}\n")

def main():
    """Función principal"""
    print_header("PREPARACIÓN PARA MIGRACIÓN A PYTHONANYWHERE")
    print_info("Sistema de Gestión de Préstamos")

    # Verificar base de datos
    if not verificar_base_datos():
        return False

    # Verificar integridad
    if not verificar_integridad():
        print_error("La base de datos tiene problemas de integridad")
        print_info("Restaura desde un backup antes de continuar")
        return False

    # Contar registros
    totals = contar_registros()

    if not totals:
        print_error("No se pudieron contar registros")
        return False

    # Verificar usuarios
    if not verificar_usuarios():
        print_warning("No se encontraron usuarios en la base de datos")
        print_info("Necesitarás crear un usuario después de la migración")

    # Crear backup
    backup_path = crear_backup()

    if not backup_path:
        print_error("No se pudo crear backup")
        return False

    # Generar reporte
    report_path = generar_reporte(totals, backup_path)

    # Mostrar instrucciones
    mostrar_instrucciones(totals, backup_path, report_path)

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
