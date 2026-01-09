# -*- coding: utf-8 -*-
"""
Admin Blueprint - Administración de Sistemas y Seguridad
=========================================================
Gestión de auditoría, backups, sesiones activas e información del sistema.

Actualizado para usar la nueva arquitectura modular.
"""

import sys
import psutil
from datetime import datetime, timedelta, timezone
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    current_app,
)
from app.infrastructure.security.auth import login_required
from app.infrastructure.security.middleware import validate_csrf_token

# =============================================================================
# NUEVOS MÓDULOS (Arquitectura Refactorizada)
# =============================================================================
from app.infrastructure.database.repositories import get_log_repository

# Crear blueprint
bp = Blueprint("admin", __name__)

# =============================================================================
# PANEL DE ADMINISTRACIÓN GENERAL
# =============================================================================


@bp.route("/")
@login_required
def admin_panel():
    """Panel de administración seguro."""
    # Obtener estadísticas de seguridad
    login_attempts_today = _get_login_attempts_today()
    last_login = _get_last_login()
    current_ip = request.environ.get("HTTP_X_REAL_IP", request.remote_addr)

    db_size = _get_database_size()

    # Estado del sistema
    debug_mode = current_app.config.get("DEBUG", False)

    # Alertas de seguridad
    security_alerts = _get_security_alerts()

    return render_template(
        "admin/admin_panel.html",
        login_attempts_today=login_attempts_today,
        last_login=last_login,
        current_ip=current_ip,
        db_size=db_size,
        debug_mode=debug_mode,
        security_alerts=security_alerts,
    )


# =============================================================================
# FUNCIONES AUXILIARES DE ADMINISTRACIÓN
# =============================================================================


def _get_login_attempts_today():
    """Obtiene el número de intentos de login del día actual."""
    try:
        from app.infrastructure.security.auth import get_auth_manager

        return get_auth_manager().get_login_attempts_today()
    except Exception:
        return 0


def _get_last_login():
    """Obtiene la fecha del último login exitoso de forma legible."""
    try:
        from app.infrastructure.security.auth import get_auth_manager

        logs = get_auth_manager().get_security_logs(limit=50)
        for log in logs:
            if log[2] == "login_success" and log[1] == session.get("username"):
                fecha_raw = log[0]
                # Intentar formatear la fecha si es un string ISO
                try:
                    # El formato es usualmente YYYY-MM-DD HH:MM:SS.mmmmmm
                    dt = datetime.fromisoformat(fecha_raw.replace(" ", "T"))

                    # Formato amigable en español
                    meses = [
                        "Ene",
                        "Feb",
                        "Mar",
                        "Abr",
                        "May",
                        "Jun",
                        "Jul",
                        "Ago",
                        "Sep",
                        "Oct",
                        "Nov",
                        "Dic",
                    ]
                    return f"{dt.day} de {meses[dt.month-1]}, {dt.strftime('%I:%M %p')}"
                except Exception:
                    return fecha_raw[:19]  # Fallback a formato corto si falla el parseo
        return None
    except Exception:
        return None


def _get_database_size():
    """Obtiene el tamaño de la base de datos."""
    try:
        import os

        db_path = current_app.config.get("DATABASE_PATH", "database.sqlite")
        if os.path.exists(db_path):
            size_bytes = os.path.getsize(db_path)
            size_mb = size_bytes / (1024 * 1024)
            return f"{size_mb:.2f} MB"
        return "N/A"
    except Exception:
        return "N/A"


def _get_security_alerts():
    """Genera alertas de seguridad basadas en el estado del sistema."""
    alerts = []

    if current_app.config.get("DEBUG"):
        alerts.append(
            {
                "severity": "high",
                "title": "Modo Debug Activado",
                "description": "El modo debug está activado.",
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )

    secret_key = current_app.config.get("SECRET_KEY", "")
    if "predeterminada" in secret_key or "cambiar" in secret_key.lower():
        alerts.append(
            {
                "severity": "high",
                "title": "SECRET_KEY Insegura",
                "description": "Usando SECRET_KEY por defecto.",
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )

    return alerts


@bp.route("/usuarios")
@login_required
def gestion_usuarios():
    """Gestión de cuentas de usuario."""
    from app.infrastructure.security.auth import get_auth_manager

    usuarios = get_auth_manager().listar_usuarios()
    return render_template("admin/usuarios.html", usuarios=usuarios)


# =============================================================================
# SEGURIDAD: BACKUPS
# =============================================================================


@bp.route("/security/backup")
@login_required
def security_backup_panel():
    """Panel de gestión de backups seguros cifrados."""
    try:
        from app.infrastructure.backup.secure_backup import get_secure_backup_manager

        backup_manager = get_secure_backup_manager()
        secure_backups = backup_manager.list_secure_backups()
        stats = backup_manager.get_backup_statistics()
        return render_template(
            "admin/secure_backup_panel.html", backups=secure_backups, stats=stats
        )
    except Exception as e:
        flash(f"Error: {e}", "error")
        return redirect(url_for("admin.admin_panel"))


@bp.route("/security/backup/create", methods=["POST"])
@login_required
@validate_csrf_token
def security_create_backup():
    """Crea un nuevo backup seguro."""
    log_repo = get_log_repository()
    try:
        from app.infrastructure.backup.secure_backup import get_secure_backup_manager

        result = get_secure_backup_manager().create_secure_backup(
            include_metadata=request.form.get("include_metadata") == "on",
            compression_level=int(request.form.get("compression_level", 6)),
        )
        if result["success"]:
            flash(f"Backup creado: {result['backup_filename']}", "success")
            log_repo.registrar("BACKUP", f"Creado: {result['backup_filename']}")
        else:
            flash(f"Error: {result['error']}", "error")
    except Exception as e:
        flash(f"Error: {e}", "error")
    return redirect(url_for("admin.security_backup_panel"))


@bp.route("/security/backup/restore", methods=["POST"])
@login_required
@validate_csrf_token
def restore_secure_backup():
    """Restaurar desde un backup seguro cifrado."""
    log_repo = get_log_repository()
    try:
        from app.infrastructure.backup.secure_backup import get_secure_backup_manager

        backup_manager = get_secure_backup_manager()

        backup_filename = request.form.get("backup_filename")
        verify_integrity = request.form.get("verify_integrity", "off") == "on"
        confirm_restore = request.form.get("confirm_restore", "").strip().upper()

        if confirm_restore != "RESTAURAR":
            flash("Confirmación incorrecta. Escriba RESTAURAR para confirmar", "error")
            return redirect(url_for("admin.security_backup_panel"))

        if not backup_filename:
            flash("Nombre de backup no especificado", "error")
            return redirect(url_for("admin.security_backup_panel"))

        result = backup_manager.restore_secure_backup(
            backup_filename=backup_filename, verify_integrity=verify_integrity
        )

        if result["success"]:
            flash(f"Backup restaurado: {backup_filename}", "success")
            log_repo.registrar("RESTORE", f"BD restaurada: {backup_filename}")
        else:
            flash(f'Error restaurando: {result["error"]}', "error")
    except Exception as e:
        flash(f"Error: {e}", "error")
    return redirect(url_for("admin.security_backup_panel"))


@bp.route("/security/backup/delete", methods=["POST"])
@login_required
@validate_csrf_token
def delete_secure_backup():
    """Eliminar un backup seguro cifrado."""
    log_repo = get_log_repository()
    try:
        from app.infrastructure.backup.secure_backup import get_secure_backup_manager

        backup_manager = get_secure_backup_manager()

        backup_filename = request.form.get("backup_filename")
        if not backup_filename:
            flash("Nombre no especificado", "error")
            return redirect(url_for("admin.security_backup_panel"))

        result = backup_manager.delete_secure_backup(backup_filename)
        if result["success"]:
            flash(f"Backup eliminado: {backup_filename}", "success")
            log_repo.registrar("BACKUP_DELETE", f"Eliminado: {backup_filename}")
        else:
            flash(f'Error: {result["error"]}', "error")
    except Exception as e:
        flash(f"Error: {e}", "error")
    return redirect(url_for("admin.security_backup_panel"))


# =============================================================================
# SEGURIDAD: AUDITORÍA
# =============================================================================


@bp.route("/security/audit")
@login_required
def security_audit_dashboard():
    """Dashboard de auditoría avanzada."""
    try:
        from app.services.audit_service import (
            get_audit_system,
            AuditLevel,
            ActionCategory,
        )

        audit = get_audit_system()
        return render_template(
            "admin/audit_dashboard.html",
            stats=audit.get_audit_statistics(days=30),
            critical_events=audit.get_audit_events(limit=20, level=AuditLevel.CRITICAL),
            security_events=audit.get_audit_events(
                limit=20, category=ActionCategory.SECURITY
            ),
            user_events=audit.get_audit_events(
                limit=50, user_id=session.get("username")
            ),
        )
    except Exception as e:
        flash(f"Error cargando panel de auditoría: {str(e)}", "error")
        current_app.logger.error(f"Audit Dashboard Error: {str(e)}")
        return redirect(url_for("admin.admin_panel"))


@bp.route("/security/audit/search")
@login_required
def audit_search():
    """Búsqueda avanzada de eventos de auditoría."""
    try:
        from app.services.audit_service import (
            get_audit_system,
            AuditLevel,
            ActionCategory,
        )

        audit_system = get_audit_system()

        search_params = {
            "level": request.args.get("level", ""),
            "category": request.args.get("category", ""),
            "user_id": request.args.get("user_id", ""),
            "days": int(request.args.get("days", 30)),
            "limit": int(request.args.get("limit", 100)),
        }

        filters = {"limit": search_params["limit"]}
        if search_params["level"]:
            filters["level"] = AuditLevel(search_params["level"])
        if search_params["category"]:
            filters["category"] = ActionCategory(search_params["category"])
        if search_params["user_id"]:
            filters["user_id"] = search_params["user_id"]

        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=search_params["days"])
        filters["start_date"] = start_date
        filters["end_date"] = end_date

        events = audit_system.get_audit_events(**filters)
        return render_template(
            "admin/audit_search.html",
            events=events,
            search_params=search_params,
            audit_levels=list(AuditLevel),
            action_categories=list(ActionCategory),
        )
    except Exception as e:
        flash(f"Error en búsqueda: {e}", "error")
        return redirect(url_for("admin.security_audit_dashboard"))


@bp.route("/security/audit/export")
@login_required
def audit_export():
    """Exportación de eventos de auditoría."""
    flash("Funcionalidad de exportación en desarrollo para Blueprints", "info")
    return redirect(url_for("admin.audit_search"))


@bp.route("/security/audit/cleanup", methods=["POST"])
@login_required
@validate_csrf_token
def audit_cleanup():
    """Limpieza de eventos antiguos de auditoría."""
    log_repo = get_log_repository()
    try:
        from app.services.audit_service import get_audit_system

        audit_system = get_audit_system()
        result = audit_system.cleanup_old_events()

        if result:
            deleted = result.get("deleted_events", 0)
            flash(f"Limpieza completada. Eventos eliminados: {deleted}", "success")
            log_repo.registrar("AUDIT_CLEANUP", f"Eliminados: {deleted}")
        else:
            flash("No se eliminaron elementos.", "warning")
    except Exception as e:
        flash(f"Error: {e}", "error")
    return redirect(url_for("admin.security_audit_dashboard"))


# =============================================================================
# SEGURIDAD: LOGS Y SESIONES
# =============================================================================


@bp.route("/security/logs")
@login_required
def security_logs():
    """Centro de Auditoría Unificado - Fusiona logs de seguridad y acciones del sistema."""
    from app.infrastructure.security.auth import get_auth_manager

    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 20))
    categoria_filtro = request.args.get("categoria", "")

    # 1. Obtener logs de seguridad (LOGIN, LOGOUT, etc.)
    security_logs_raw = get_auth_manager().get_security_logs(limit=500)

    # 2. Obtener logs de acciones del sistema
    log_repo = get_log_repository()
    action_logs_raw = log_repo.get_recent(limit=500)

    # 3. Unificar en formato común
    unified_logs = []

    # Categorías de eventos
    CATEGORIAS = {
        "login_success": ("seguridad", "🔑"),
        "login_failed": ("seguridad", "🔑"),
        "logout": ("seguridad", "🔑"),
        "cambio_password": ("seguridad", "🔑"),
        "BACKUP": ("sistema", "🔧"),
        "RESTORE": ("sistema", "🔧"),
        "BACKUP_DELETE": ("sistema", "🔧"),
        "AUDIT_CLEANUP": ("sistema", "🔧"),
        "Consolidación de préstamos": ("financiero", "💰"),
        "Refinanciamiento de préstamo": ("financiero", "💰"),
        "Registro de abono": ("operaciones", "💼"),
        "Registro de préstamo": ("operaciones", "💼"),
        "Eliminación de abono": ("operaciones", "💼"),
        "Eliminación de préstamo": ("operaciones", "💼"),
        "ELIMINACIÓN DE PRÉSTAMO": ("operaciones", "💼"),
        "Actualización masiva de puntajes": ("operaciones", "💼"),
    }

    # Procesar logs de seguridad
    for log in security_logs_raw:
        accion = log[2] if len(log) > 2 else "desconocido"
        cat_info = CATEGORIAS.get(accion, ("seguridad", "🔑"))

        unified_logs.append(
            {
                "fecha": log[0][:19] if log[0] else "N/A",
                "usuario": log[1] if len(log) > 1 else "Sistema",
                "accion": accion.replace("_", " ").title(),
                "categoria": cat_info[0],
                "icono": cat_info[1],
                "ip": log[3] if len(log) > 3 else "N/A",
                "exito": log[5] if len(log) > 5 else True,
                "detalle": log[6] if len(log) > 6 else "",
            }
        )

    # Procesar logs de acciones
    for log in action_logs_raw:
        cat_info = CATEGORIAS.get(log.accion, ("operaciones", "💼"))

        unified_logs.append(
            {
                "fecha": (
                    log.fecha.strftime("%Y-%m-%d %H:%M:%S") if log.fecha else "N/A"
                ),
                "usuario": "admin",  # Los logs de acciones no tienen usuario por ahora
                "accion": log.accion,
                "categoria": cat_info[0],
                "icono": cat_info[1],
                "ip": "N/A",
                "exito": True,
                "detalle": log.detalle or "",
            }
        )

    # Ordenar por fecha descendente
    unified_logs.sort(key=lambda x: x["fecha"], reverse=True)

    # Calcular estadísticas por categoría
    stats = {
        "total": len(unified_logs),
        "seguridad": len(
            [
                log_entry
                for log_entry in unified_logs
                if log_entry["categoria"] == "seguridad"
            ]
        ),
        "operaciones": len(
            [
                log_entry
                for log_entry in unified_logs
                if log_entry["categoria"] == "operaciones"
            ]
        ),
        "financiero": len(
            [
                log_entry
                for log_entry in unified_logs
                if log_entry["categoria"] == "financiero"
            ]
        ),
        "sistema": len(
            [
                log_entry
                for log_entry in unified_logs
                if log_entry["categoria"] == "sistema"
            ]
        ),
        "exitosos": len(
            [log_entry for log_entry in unified_logs if log_entry["exito"]]
        ),
        "fallidos": len(
            [log_entry for log_entry in unified_logs if not log_entry["exito"]]
        ),
    }

    # Filtrar por categoría si se especifica
    if categoria_filtro:
        unified_logs = [
            log_entry
            for log_entry in unified_logs
            if log_entry["categoria"] == categoria_filtro
        ]

    total_logs = len(unified_logs)
    total_pages = max(1, (total_logs + per_page - 1) // per_page)

    start = (page - 1) * per_page
    end = start + per_page
    logs_paginated = unified_logs[start:end]

    return render_template(
        "admin/security_logs.html",
        logs=logs_paginated,
        all_logs=unified_logs,
        stats=stats,
        total_logs=total_logs,
        page=page,
        per_page=per_page,
        total_pages=total_pages,
        categoria_filtro=categoria_filtro,
    )


@bp.route("/security/sessions")
@login_required
def security_sessions():
    """Monitoreo de sesiones activas en tiempo real."""
    from app.infrastructure.database.connection import execute_query

    # Obtener sesiones (usando query directa por ahora o repo de sesiones si existiera)
    raw_sessions = execute_query(
        "SELECT * FROM active_sessions WHERE is_active = 1", dict_format=True
    )
    current_token = session.get("session_token")

    sessions_processed = []
    total_desktop = 0
    total_mobile = 0

    for s in raw_sessions:
        ua = (s.get("user_agent") or "").lower()
        is_mobile = "mobile" in ua or "android" in ua or "iphone" in ua

        if is_mobile:
            total_mobile += 1
        else:
            total_desktop += 1

        # Formatear fecha amigable
        created_raw = s.get("created_at")
        created_friendly = "N/A"
        if created_raw:
            try:
                created_dt = datetime.strptime(created_raw, "%Y-%m-%d %H:%M:%S")
                created_friendly = created_dt.strftime("%d %b %Y, %H:%M")
            except Exception:
                created_friendly = str(created_raw)

        sessions_processed.append(
            {
                "session_token": s.get("session_token", "N/A"),
                "user_id": s.get("user_id", "Desconocido"),
                "ip_address": s.get("ip_address", "?.?.?.?"),
                "user_agent": s.get("user_agent", "Desconocido"),
                "browser": "Navegador" if "mozilla" in ua else "Desconocido",
                "device": "Móvil" if is_mobile else "Escritorio",
                "activity": (
                    "Ahora mismo"
                    if s.get("session_token") == current_token
                    else (s.get("last_seen") or "Inactivo")
                ),
                "created_friendly": created_friendly,
                "is_current": s.get("session_token") == current_token,
                "session_type": "Persistente" if s.get("remember_me") else "Normal",
                "remember_me": s.get("remember_me", False),
            }
        )

    return render_template(
        "admin/active_sessions.html",
        sesiones=sessions_processed,
        total_desktop=total_desktop,
        total_mobile=total_mobile,
    )


@bp.route("/logout_session/<session_token>", methods=["POST"])
@login_required
@validate_csrf_token
def logout_remote_session(session_token):
    """Cierra una sesión remota específica."""
    try:
        from app.infrastructure.database.connection import execute_write

        # Desactivar sesión (marcando como inactiva o eliminando)
        execute_write(
            "DELETE FROM active_sessions WHERE session_token = ?", (session_token,)
        )
        flash("Sesión cerrada exitosamente", "success")
    except Exception as e:
        flash(f"Error: {e}", "danger")
    return redirect(url_for("admin.security_sessions"))


@bp.route("/logout_all_sessions", methods=["POST"])
@login_required
@validate_csrf_token
def logout_all_sessions():
    """Cierra todas las sesiones excepto la actual."""
    try:
        from app.infrastructure.database.connection import execute_write

        current_token = session.get("session_token")
        username = session.get("username")
        count = execute_write(
            "DELETE FROM active_sessions WHERE user_id = ? AND session_token != ?",
            (username, current_token),
        )
        flash(f"Se cerraron {count} sesiones remotas", "success")
    except Exception as e:
        flash(f"Error: {e}", "danger")
    return redirect(url_for("admin.security_sessions"))


# =============================================================================
# INFORMACIÓN DEL SISTEMA
# =============================================================================


@bp.route("/info_sistema")
@login_required
def info_sistema():
    """Métricas de rendimiento y salud del servidor."""
    import platform
    import os

    # Recursos del sistema
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")

    system_data = {
        "platform": sys.platform,
        "system": platform.system(),
        "release": platform.release(),
        "architecture": platform.machine(),
        "processor": platform.processor(),
        "hostname": platform.node(),
        "cpu_percent": psutil.cpu_percent(),
        "memory_percent": mem.percent,
        "memory_available": mem.available,
        "memory_total": mem.total,
        "disk_percent": disk.percent,
        "disk_free": disk.free,
        "disk_total": disk.total,
        "python_version": sys.version,
        "boot_time": datetime.fromtimestamp(psutil.boot_time()).strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
    }

    # Aplicación
    app_data = {
        "version": "2.5.0",
        "debug_mode": current_app.config.get("DEBUG", False),
        "secret_key_length": len(current_app.config.get("SECRET_KEY", "")),
        "database_path": current_app.config.get("DATABASE_PATH", "database.sqlite"),
    }

    # Base de datos
    db_info = {"error": None}
    try:
        from app.infrastructure.database.connection import execute_query

        db_info["total_clientes"] = execute_query(
            "SELECT COUNT(*) FROM clientes", one=True
        )[0]
        db_info["total_prestamos"] = execute_query(
            "SELECT COUNT(*) FROM prestamos", one=True
        )[0]
        db_info["total_abonos"] = execute_query(
            "SELECT COUNT(*) FROM abonos", one=True
        )[0]

        db_path = current_app.config.get("DATABASE_PATH", "database.sqlite")
        if os.path.exists(db_path):
            db_info["db_size"] = os.path.getsize(db_path)
        else:
            db_info["db_size"] = 0
    except Exception as e:
        db_info["error"] = str(e)

    return render_template(
        "admin/system_info.html", system=system_data, app=app_data, database=db_info
    )


# =============================================================================
# SISTEMA DE CLAVES DE RECUPERACIÓN
# =============================================================================


@bp.route("/security/recovery-key", methods=["GET"])
@login_required
def recovery_key_status():
    """Muestra el estado de la clave de recuperación del usuario actual."""
    from app.infrastructure.security.recovery_keys import get_user_recovery_info

    username = session.get("username")
    recovery_info = get_user_recovery_info(username)

    return render_template(
        "admin/recovery_key.html", recovery_info=recovery_info, username=username
    )


@bp.route("/security/recovery-key/generate", methods=["POST"])
@login_required
@validate_csrf_token
def generate_recovery_key():
    """Genera una nueva clave de recuperación."""
    from app.infrastructure.security.recovery_keys import (
        generate_and_save_recovery_key,
        get_user_recovery_info,
    )
    from app.infrastructure.security.auth import get_auth_manager

    username = session.get("username")
    password = request.form.get("password", "")

    # Verificar contraseña antes de generar clave
    auth = get_auth_manager()
    if not auth.verify_password(username, password):
        flash("Contraseña incorrecta", "danger")
        return redirect(url_for("admin.recovery_key_status"))

    # Obtener user_id
    recovery_info = get_user_recovery_info(username)
    if not recovery_info:
        flash("Usuario no encontrado", "danger")
        return redirect(url_for("admin.admin_panel"))

    # Generar nueva clave
    new_key = generate_and_save_recovery_key(recovery_info["user_id"])

    if new_key:
        # Registrar en log
        log_repo = get_log_repository()
        log_repo.registrar(
            "RECOVERY_KEY_GENERATED", f"Clave de recuperación generada para {username}"
        )

        # Mostrar la clave al usuario (una sola vez)
        return render_template(
            "admin/recovery_key_display.html", recovery_key=new_key, username=username
        )
    else:
        flash("Error generando clave de recuperación", "danger")
        return redirect(url_for("admin.recovery_key_status"))


@bp.route("/security/reset-questions", methods=["GET", "POST"])
@login_required
def reset_security_questions():
    """Permite resetear las preguntas de seguridad con la contraseña actual."""
    from app.infrastructure.security.auth import get_auth_manager
    from app.infrastructure.security.recovery_keys import (
        clear_security_questions,
        get_user_recovery_info,
    )

    username = session.get("username")

    if request.method == "POST":
        password = request.form.get("password", "")

        # Verificar contraseña
        auth = get_auth_manager()
        if not auth.verify_password(username, password):
            flash("Contraseña incorrecta", "danger")
            return redirect(url_for("admin.reset_security_questions"))

        # Obtener user_id
        recovery_info = get_user_recovery_info(username)
        if not recovery_info:
            flash("Usuario no encontrado", "danger")
            return redirect(url_for("admin.admin_panel"))

        # Eliminar preguntas actuales
        if clear_security_questions(recovery_info["user_id"]):
            log_repo = get_log_repository()
            log_repo.registrar(
                "SECURITY_QUESTIONS_RESET",
                f"Preguntas de seguridad reseteadas para {username}",
            )

            flash(
                "Preguntas de seguridad eliminadas. Configure nuevas preguntas en su próximo inicio de sesión.",
                "success",
            )
            return redirect(url_for("admin.admin_panel"))
        else:
            flash("Error eliminando preguntas de seguridad", "danger")

    return render_template("admin/reset_security_questions.html", username=username)
