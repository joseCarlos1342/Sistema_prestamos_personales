#!/usr/bin/env python3
"""
Script de Mantenimiento Diario
==============================
Este script está diseñado para ejecutarse una vez al día (por ejemplo, a las 3:00 AM)
como una tarea programada (Scheduled Task) en PythonAnywhere o mediante cron.

Realiza las siguientes tareas críticas:
1. 🛡️ Crea un backup seguro y cifrado de la base de datos.
2. 🧹 Limpia backups antiguos (retiene los últimos 30 días).
3. ⚡ Optimiza la base de datos (índices y estadísticas).
4. 🔍 Limpia logs de seguridad antiguos y datos temporales.
5. 📊 Genera un reporte de ejecución.

Uso:
    python daily_maintenance.py
"""

import os
import sys
import time
from datetime import datetime, timedelta, timezone
import logging

# Configurar logging con ruta absoluta
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(BASE_DIR, "maintenance.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_FILE),
    ],
)
logger = logging.getLogger(__name__)

# Asegurar que podemos importar los módulos del proyecto
sys.path.append(BASE_DIR)

try:
    # Imports actualizados a la estructura "app/"
    from app.core.config import get_config
    from app.infrastructure.backup.secure_backup import (
        init_secure_backup_manager,
    )
    from app.infrastructure.database.optimizer import optimize_database
    from app.infrastructure.security.monitor import init_security_monitor
    from app.infrastructure.database.pool import initialize_db_pool
except ImportError as e:
    logger.error(f"Error importando módulos del proyecto: {e}")
    sys.exit(1)


def run_daily_maintenance():
    """Ejecuta todas las tareas de mantenimiento diario."""
    start_time = time.time()
    logger.info("🚀 Iniciando mantenimiento diario del sistema...")

    config = get_config()
    db_path = config.DATABASE_PATH

    # La optimización puede bloquear la aplicación web y queda desactivada
    # por defecto. Solo habilitarla en una ventana sin tráfico.
    run_db_optimization = (
        os.environ.get("RUN_DATABASE_OPTIMIZATION", "false").lower() == "true"
    )

    # 1. Backup de Base de Datos
    logger.info("📦 Ejecutando backup de base de datos...")

    # Definir directorio de backups en el root del proyecto
    project_root = os.path.dirname(BASE_DIR)
    backup_dir = os.path.join(project_root, "secure_backups")

    backup_manager = init_secure_backup_manager(db_path, backup_dir)
    if backup_manager:
        result = backup_manager.create_secure_backup()
        if result.get("success"):
            logger.info(
                f"✅ Backup creado exitosamente: {result.get('backup_filename')}"
            )

            # Limpieza de backups antiguos (Retener 30 días)
            cleanup_old_backups(backup_manager, retention_days=30)
        else:
            logger.error(f"❌ Error creando backup: {result.get('error')}")
    else:
        logger.error("❌ No se pudo inicializar el gestor de backups")

    # 2. Optimización de Base de Datos (solo ventana controlada)
    if run_db_optimization:
        logger.info("⚡ Optimizando base de datos...")
        db_pool = initialize_db_pool(db_path, max_connections=3)
        try:
            opt_result = optimize_database()
            if opt_result.get("success"):
                logger.info(
                    "✅ Optimización completada en "
                    f"{opt_result.get('optimization_time')}s"
                )
                logger.info(
                    "   Índices creados/verificados: "
                    f"{opt_result.get('indexes_created')}"
                )
            else:
                logger.warning("⚠️ La optimización finalizó con advertencias")
        except Exception as e:
            logger.error(f"❌ Error durante la optimización: {e}")
        finally:
            db_pool.close_all()
    else:
        logger.info(
            "ℹ️ Optimización de BD omitida para evitar locks durante tráfico web"
        )

    # 3. Limpieza de Logs de Seguridad
    logger.info("🔍 Limpiando datos de seguridad antiguos...")
    security_monitor = init_security_monitor(
        None
    )  # App es None porque solo necesitamos utilidades
    if security_monitor:
        try:
            # Limpiar datos de más de 90 días
            security_monitor.cleanup_old_data(days=90)
            logger.info("✅ Limpieza de logs de seguridad completada")
        except Exception as e:
            logger.error(f"❌ Error limpiando logs de seguridad: {e}")

    elapsed_time = round(time.time() - start_time, 2)
    logger.info(f"🏁 Mantenimiento diario finalizado en {elapsed_time} segundos.")


def cleanup_old_backups(backup_manager, retention_days=30):
    """Elimina backups más antiguos que el periodo de retención."""
    try:
        backups = backup_manager.list_secure_backups()
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=retention_days)

        deleted_count = 0
        for backup in backups:
            # Parsear fecha de creación (ISO format)
            try:
                created_at = datetime.fromisoformat(backup["created_at"])
                if created_at < cutoff_date:
                    backup_manager.delete_secure_backup(backup["filename"])
                    deleted_count += 1
                    logger.info(f"🗑️ Backup antiguo eliminado: {backup['filename']}")
            except ValueError:
                continue

        if deleted_count > 0:
            logger.info(
                f"✅ Se eliminaron {deleted_count} backups antiguos (>{retention_days} días)"  # noqa: E501
            )
        else:
            logger.info("ℹ️ No hay backups antiguos para eliminar")

    except Exception as e:
        logger.error(f"⚠️ Error durante la limpieza de backups: {e}")


if __name__ == "__main__":
    run_daily_maintenance()
