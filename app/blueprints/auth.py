# -*- coding: utf-8 -*-
"""
Auth Blueprint - Autenticación y Seguridad Avanzada
===================================================
Gestión robusta de identidades, sesiones y recuperación de acceso.
"""

import secrets
from datetime import datetime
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

# Importar utilidades de seguridad y base de datos
from app.infrastructure.security.auth import login_required, get_auth_manager
from app.infrastructure.security.middleware import rate_limit_auth, rate_limit
from app.infrastructure.security.two_factor import get_two_factor_service
from app.infrastructure.logging.logger import logger
from app.infrastructure.database.connection import execute_write

# Crear blueprint
bp = Blueprint("auth", __name__)

# =============================================================================
# FUNCIONES AUXILIARES DE SESIÓN
# =============================================================================


def configure_user_session(username, session_token, remember=False):
    """Configura las variables de sesión para el usuario autenticado."""
    session.permanent = remember
    session["user_id"] = username
    session["username"] = username
    session["session_token"] = session_token
    session["login_time"] = datetime.now().isoformat()


# =============================================================================
# RUTAS DEL BLUEPRINT
# =============================================================================


@bp.route("/initial-setup", methods=["GET", "POST"])
def initial_setup():
    """Configuración inicial de credenciales seguras."""
    try:
        from scripts.initial_setup import InitialSetup

        setup = InitialSetup(current_app.config.get("DATABASE_PATH", "database.sqlite"))

        # Si ya está configurado, redirigir al login
        if not setup.should_force_setup():
            flash("Sistema ya configurado correctamente", "info")
            return redirect(url_for("auth.login"))

        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            password_confirm = request.form.get("password_confirm", "")

            # Validaciones
            if not username or not password:
                return render_template(
                    "auth/initial_setup.html", error="Complete todos los campos"
                )

            if password != password_confirm:
                return render_template(
                    "auth/initial_setup.html", error="Las contraseñas no coinciden"
                )

            # Validar username
            valid_username, username_msg = setup.validate_username(username)
            if not valid_username:
                return render_template("auth/initial_setup.html", error=username_msg)

            # Validar password
            valid_password, password_msg = setup.validate_password(password)
            if not valid_password:
                return render_template("auth/initial_setup.html", error=password_msg)

            # Configurar usuario administrador
            if setup.setup_admin_user(username, password):
                setup.mark_setup_complete()
                flash(
                    "✅ Credenciales configuradas exitosamente. Puede iniciar sesión.",
                    "success",
                )
                return redirect(url_for("auth.login"))
            else:
                return render_template(
                    "auth/initial_setup.html",
                    error="Error configurando credenciales. Intente nuevamente.",
                )

        return render_template("auth/initial_setup.html")

    except Exception as e:
        return render_template(
            "auth/initial_setup.html", error=f"Error del sistema: {str(e)}"
        )


@bp.route("/login", methods=["GET", "POST"])
@rate_limit_auth(max_requests=8, window_minutes=15)
def login():
    """Página de inicio de sesión con validaciones de seguridad."""
    # Verificar si necesita setup inicial
    try:
        from scripts.initial_setup import InitialSetup

        setup = InitialSetup(current_app.config.get("DATABASE_PATH", "database.sqlite"))
        if setup.should_force_setup():
            flash(
                "⚠️ ALERTA DE SEGURIDAD: Se detectaron credenciales por defecto. Debe cambiarlas inmediatamente.",
                "warning",
            )
            return redirect(url_for("auth.initial_setup"))
    except (ImportError, Exception):
        if get_auth_manager().is_using_default_credentials():
            flash("⚠️ ALERTA CRÍTICA: Credenciales por defecto activas.", "danger")

    # Si ya está autenticado, redirigir al dashboard
    if "user_id" in session:
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        remember_me = request.form.get("remember") == "on"

        if not username or not password:
            flash("Por favor, complete todos los campos", "danger")
            return render_template("auth/login.html")

        ip_address = request.environ.get("HTTP_X_REAL_IP", request.remote_addr)
        user_agent = request.headers.get("User-Agent", "")

        # Logging de intento
        logger.log_security_event(
            "login_attempt", user=username, ip=ip_address, user_agent=user_agent[:100]
        )

        # Autenticación
        success, message = get_auth_manager().authenticate(
            username, password, ip_address, user_agent
        )

        # Análisis de seguridad
        try:
            from app.infrastructure.security.monitor import get_security_monitor

            monitor = get_security_monitor()
            if monitor:
                security_alerts = monitor.analyze_login_attempt(
                    username, ip_address, success, user_agent
                )
                for alert in security_alerts:
                    if alert.threat_level.value in ["high", "critical"]:
                        flash(f"🚨 Alerta de seguridad: {alert.description}", "warning")
        except Exception:
            pass

        if success:
            logger.log_security_event("login_success", user=username, ip=ip_address)
            
            # =========================================================
            # VERIFICAR SI TIENE 2FA HABILITADO
            # =========================================================
            two_factor = get_two_factor_service()
            if two_factor.is_2fa_enabled(username):
                # Guardar datos pendientes en sesión (sin crear sesión completa)
                session["pending_2fa_user"] = username
                session["pending_2fa_remember"] = remember_me
                session["pending_2fa_ip"] = ip_address
                session["pending_2fa_ua"] = user_agent
                
                logger.log_security_event("2fa_required", user=username, ip=ip_address)
                return redirect(url_for("auth.verify_2fa"))
            
            # Si no tiene 2FA, continuar con login normal
            session_token = secrets.token_urlsafe(32)
            configure_user_session(username, session_token, remember_me)

            try:
                # Registrar sesión activa en BD
                execute_write(
                    """
                    INSERT INTO active_sessions (user_id, session_token, ip_address, user_agent, created_at, last_seen, remember_me)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        username,
                        session_token,
                        ip_address,
                        user_agent,
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        1 if remember_me else 0,
                    ),
                )

                from app.infrastructure.security.monitor import get_security_monitor

                monitor = get_security_monitor()
                if monitor:
                    monitor.register_user_session(
                        username, session_token, ip_address, user_agent
                    )
            except Exception as e:
                current_app.logger.warning(f"No se pudo registrar sesión activa: {e}")
                # Flash the error to help debug
                flash(f"⚠️ Error de sistema (Sesión): {str(e)}", "danger")

            # Verificar preguntas de seguridad
            questions = get_auth_manager().get_security_questions(username)
            if not questions:
                flash(
                    "Bienvenido. Por favor, configure sus preguntas de seguridad.",
                    "warning",
                )
                return redirect(url_for("auth.setup_security"))

            # =========================================================
            # FORZAR CONFIGURACIÓN DE 2FA SI NO ESTÁ HABILITADO
            # =========================================================
            two_factor_status = two_factor.get_user_2fa_status(username)
            if not two_factor_status["enabled"]:
                flash(
                    "🔐 Por seguridad, debe configurar la autenticación de dos factores.",
                    "warning",
                )
                return redirect(url_for("auth.setup_2fa"))

            flash("Inicio de sesión exitoso", "success")
            next_page = request.args.get("next")
            return (
                redirect(next_page)
                if next_page
                else redirect(url_for("dashboard.index"))
            )
        else:
            flash(message, "danger")

    return render_template("auth/login.html")


@bp.route("/logout")
def logout():
    """Cerrar sesión de forma segura."""
    username = session.get("username")
    session_token = session.get("session_token")

    if session_token:
        try:
            # Desactivar sesión en BD
            execute_write(
                "DELETE FROM active_sessions WHERE session_token = ?", (session_token,)
            )
        except Exception:
            pass

    session.clear()

    if username:
        ip_address = request.environ.get("HTTP_X_REAL_IP", request.remote_addr)
        user_agent = request.headers.get("User-Agent", "")
        get_auth_manager()._log_security_event(
            None, "logout", ip_address, user_agent, True, f"Logout: {username}"
        )

    flash("Sesión cerrada correctamente", "success")
    return redirect(url_for("auth.login"))


@bp.route("/setup_security", methods=["GET", "POST"])
@login_required
def setup_security():
    """Configurar preguntas de seguridad para el usuario."""
    username = session.get("username")

    if request.method == "POST":
        questions_answers = []
        for i in range(1, 4):
            question_select = request.form.get(f"question{i}")
            custom_question = request.form.get(f"custom{i}_text")
            answer = request.form.get(f"answer{i}", "").strip()

            question = (
                custom_question.strip()
                if question_select == f"custom{i}" and custom_question
                else question_select
            )
            if question and answer:
                questions_answers.append((question, answer))

        if len(questions_answers) != 3:
            flash("Debe completar las 3 preguntas de seguridad", "danger")
        elif any(len(a) < 8 for q, a in questions_answers):
            flash("Respuestas deben tener al menos 8 caracteres", "danger")
        elif len(set(q for q, a in questions_answers)) != 3:
            flash("No puede repetir preguntas", "danger")
        elif get_auth_manager().set_security_questions(username, questions_answers):
            flash("Preguntas configuradas correctamente", "success")
            return redirect(url_for("dashboard.index"))
        else:
            flash("Error al configurar preguntas", "danger")

    return render_template("auth/setup_security.html")


@bp.route("/forgot_password", methods=["GET", "POST"])
@rate_limit(max_requests=5, window_minutes=30)
def forgot_password():
    """Recuperar contraseña mediante preguntas de seguridad (3 pasos)."""
    if request.method == "POST":
        step = request.form.get("step")
        username = request.form.get("username", "").strip()

        if step == "verify_questions":
            questions = get_auth_manager().get_security_questions(username)
            if not questions:
                flash(
                    "Si la cuenta existe y tiene preguntas de seguridad, podrá continuar.",
                    "info",
                )
                return redirect(url_for("auth.login"))

            answers = [
                request.form.get(f"answer_{i}", "").strip()
                for i in range(len(questions))
            ]
            if get_auth_manager().verify_security_answers(username, answers):
                session["reset_verified_user"] = username
                session["reset_verified_at"] = datetime.now().isoformat()
                session["reset_via_recovery_key"] = False
                return render_template(
                    "auth/forgot_password.html",
                    username=username,
                    questions=questions,
                    verified=True,
                )
            else:
                flash("Respuestas incorrectas", "danger")
                return render_template(
                    "auth/forgot_password.html",
                    username=username,
                    questions=questions,
                    verified=False,
                )

        elif step == "verify_recovery_key":
            from app.infrastructure.security.recovery_keys import (
                verify_and_use_recovery_key,
            )

            recovery_key = request.form.get("recovery_key", "").strip()

            success, message = verify_and_use_recovery_key(username, recovery_key)
            if success:
                session["reset_verified_user"] = username
                session["reset_verified_at"] = datetime.now().isoformat()
                session["reset_via_recovery_key"] = True
                flash(
                    "Clave de recuperación verificada. Ya puede cambiar su contraseña.",
                    "success",
                )
                return render_template(
                    "auth/forgot_password.html", username=username, verified=True
                )
            else:
                flash(message, "danger")
                return render_template(
                    "auth/forgot_password.html",
                    username=username,
                    method="recovery_key",
                )

        elif step == "change_password":
            new_password = request.form.get("new_password", "")
            confirm_password = request.form.get("confirm_password", "")

            # SECURITY FIX: Verificar que el usuario pasó por la verificación de preguntas
            verified_user = session.get("reset_verified_user")
            verified_at_str = session.get("reset_verified_at")

            # Validar: 1) Token existe, 2) Coincide con username, 3) No expiró (15 min máximo)
            is_valid_reset = False
            if verified_user and verified_user == username and verified_at_str:
                try:
                    verified_at = datetime.fromisoformat(verified_at_str)
                    if (
                        datetime.now() - verified_at
                    ).total_seconds() < 900:  # 15 minutos
                        is_valid_reset = True
                except (ValueError, TypeError):
                    pass

            if not is_valid_reset:
                logger.log_security_event(
                    "password_reset_bypass_attempt",
                    user=username,
                    ip=request.environ.get("HTTP_X_REAL_IP", request.remote_addr),
                )
                flash(
                    "Sesión de recuperación inválida o expirada. Inicie el proceso nuevamente.",
                    "danger",
                )
                session.pop("reset_verified_user", None)
                session.pop("reset_verified_at", None)
                session.pop("reset_via_recovery_key", None)
                return redirect(url_for("auth.forgot_password"))

            if new_password != confirm_password:
                flash("Las contraseñas no coinciden", "danger")
                return render_template(
                    "auth/forgot_password.html", username=username, verified=True
                )

            try:
                import bcrypt

                password_hash = bcrypt.hashpw(
                    new_password.encode("utf-8"), bcrypt.gensalt(14)
                )
                execute_write(
                    """
                    UPDATE usuarios SET password_hash = ?, failed_attempts = 0, locked_until = NULL
                    WHERE username = ?
                """,
                    (password_hash, username),
                )

                # Si se recuperó por CLAVE, obligar a reconfigurar preguntas
                if session.get("reset_via_recovery_key"):
                    from app.infrastructure.security.recovery_keys import (
                        clear_security_questions,
                        get_user_recovery_info,
                    )

                    recovery_info = get_user_recovery_info(username)
                    if recovery_info:
                        clear_security_questions(recovery_info["user_id"])
                        flash(
                            "Sus preguntas de seguridad han sido reseteadas por seguridad. Configure nuevas al entrar.",
                            "info",
                        )

                # Limpiar tokens de sesión después del cambio exitoso
                session.pop("reset_verified_user", None)
                session.pop("reset_verified_at", None)
                session.pop("reset_via_recovery_key", None)

                flash("Contraseña cambiada correctamente", "success")
                return redirect(url_for("auth.login"))
            except Exception:
                flash("Error al cambiar contraseña", "danger")

        else:
            if not username:
                flash("Ingrese su usuario", "danger")
                return render_template("auth/forgot_password.html")

            from app.infrastructure.security.recovery_keys import get_user_recovery_info

            # Obtener métodos disponibles
            method = request.form.get("method")  # Si el usuario ya eligió uno
            questions = get_auth_manager().get_security_questions(username)
            recovery_info = get_user_recovery_info(username)
            has_key = recovery_info and recovery_info.get("has_recovery_key")

            # Si no ha elegido método y tiene ambos, mostrar selección
            if not method and questions and has_key:
                return render_template(
                    "auth/forgot_password.html", username=username, show_methods=True
                )

            # Si eligió Clave o solo tiene Clave
            if method == "recovery_key" or (not questions and has_key):
                return render_template(
                    "auth/forgot_password.html",
                    username=username,
                    method="recovery_key",
                )

            # Por defecto o si solo tiene preguntas
            if questions:
                return render_template(
                    "auth/forgot_password.html",
                    username=username,
                    questions=questions,
                    verified=False,
                )

            flash(
                "No se encontraron métodos de recuperación configurados para este usuario.",
                "warning",
            )
            return render_template("auth/forgot_password.html")

    return render_template("auth/forgot_password.html")


@bp.route("/cambiar_password", methods=["GET", "POST"])
@login_required
def cambiar_password():
    """Permite al usuario logueado cambiar su contraseña."""
    username = session.get("username")

    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        auth_mgr = get_auth_manager()

        # Verificar contraseña actual usando authenticate (verify_password no existe)
        success, _ = auth_mgr.authenticate(username, current_password)
        if not success:
            flash("Contraseña actual incorrecta", "danger")
        elif new_password != confirm_password:
            flash("Contraseñas nuevas no coinciden", "danger")
        elif auth_mgr.change_password(username, current_password, new_password):
            flash("Contraseña actualizada correctamente", "success")
            return redirect(url_for("dashboard.index"))
        else:
            flash("Error al actualizar contraseña", "danger")

    return render_template("auth/change_password.html")


# =============================================================================
# RUTAS DE AUTENTICACIÓN DE DOS FACTORES (2FA)
# =============================================================================


@bp.route("/setup_2fa", methods=["GET", "POST"])
@login_required
def setup_2fa():
    """Configurar autenticación de dos factores."""
    username = session.get("username")
    two_factor = get_two_factor_service()
    
    # Verificar si ya tiene 2FA habilitado
    status = two_factor.get_user_2fa_status(username)
    if status["enabled"]:
        flash("Ya tienes 2FA habilitado. Deshabilítalo primero si deseas reconfigurarlo.", "info")
        return redirect(url_for("dashboard.index"))
    
    if request.method == "POST":
        action = request.form.get("action")
        
        if action == "generate":
            # Generar nuevo secreto y QR
            secret = two_factor.generate_secret()
            # generate_backup_codes retorna (códigos_plain, códigos_hasheados)
            plain_codes, hashed_codes = two_factor.generate_backup_codes()
            
            # Guardar en BD (sin habilitar aún) - usa códigos hasheados
            if two_factor.setup_2fa(username, secret, hashed_codes):
                provisioning_uri = two_factor.get_provisioning_uri(username, secret)
                qr_code = two_factor.generate_qr_code_base64(provisioning_uri)
                
                return render_template(
                    "auth/setup_2fa.html",
                    step="verify",
                    qr_code=qr_code,
                    secret=secret,
                    backup_codes=plain_codes  # Mostrar solo una vez al usuario
                )
            else:
                flash("Error al generar configuración 2FA", "danger")
        
        elif action == "verify":
            # Verificar código ingresado
            code = request.form.get("code", "").strip()
            secret = two_factor.get_user_secret(username)
            
            if not secret:
                flash("Error: No hay secreto configurado. Reinicie el proceso.", "danger")
                return redirect(url_for("auth.setup_2fa"))
            
            if two_factor.verify_totp(secret, code):
                # Habilitar 2FA
                if two_factor.enable_2fa(username):
                    flash("✅ Autenticación de dos factores habilitada correctamente.", "success")
                    return redirect(url_for("dashboard.index"))
                else:
                    flash("Error al habilitar 2FA", "danger")
            else:
                flash("Código incorrecto. Verifica que tu app esté sincronizada.", "danger")
                
                # Regenerar datos para mostrar de nuevo
                provisioning_uri = two_factor.get_provisioning_uri(username, secret)
                qr_code = two_factor.generate_qr_code_base64(provisioning_uri)
                
                return render_template(
                    "auth/setup_2fa.html",
                    step="verify",
                    qr_code=qr_code,
                    secret=secret,
                    error=True
                )
    
    return render_template("auth/setup_2fa.html", step="intro")


@bp.route("/verify_2fa", methods=["GET", "POST"])
@rate_limit(max_requests=5, window_minutes=5)
def verify_2fa():
    """Verificar código 2FA después del login."""
    # Verificar que hay un usuario pendiente de 2FA
    pending_user = session.get("pending_2fa_user")
    if not pending_user:
        return redirect(url_for("auth.login"))
    
    two_factor = get_two_factor_service()
    
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        use_backup = request.form.get("use_backup") == "1"
        
        secret = two_factor.get_user_secret(pending_user)
        verified = False
        
        if use_backup:
            # Verificar código de respaldo
            verified = two_factor.verify_backup_code(pending_user, code)
            if not verified:
                flash("Código de respaldo inválido o ya usado.", "danger")
        else:
            # Verificar código TOTP
            if secret and two_factor.verify_totp(secret, code):
                verified = True
            else:
                flash("Código incorrecto. Inténtalo de nuevo.", "danger")
        
        if verified:
            # Completar login
            remember_me = session.get("pending_2fa_remember", False)
            
            # Limpiar datos pendientes
            session.pop("pending_2fa_user", None)
            session.pop("pending_2fa_remember", None)
            
            # Configurar sesión completa
            ip_address = request.environ.get("HTTP_X_REAL_IP", request.remote_addr)
            user_agent = request.headers.get("User-Agent", "")
            session_token = secrets.token_urlsafe(32)
            
            configure_user_session(pending_user, session_token, remember_me)
            
            # Registrar sesión activa
            try:
                execute_write(
                    """INSERT INTO active_sessions 
                       (user_id, session_token, ip_address, user_agent, created_at, last_seen, remember_me)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        pending_user,
                        session_token,
                        ip_address,
                        user_agent,
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        1 if remember_me else 0,
                    ),
                )
            except Exception as e:
                current_app.logger.warning(f"No se pudo registrar sesión activa: {e}")
            
            logger.log_security_event("2fa_verification_success", user=pending_user, ip=ip_address)
            flash("Inicio de sesión exitoso", "success")
            return redirect(url_for("dashboard.index"))
    
    return render_template("auth/verify_2fa.html", username=pending_user)


@bp.route("/disable_2fa", methods=["POST"])
@login_required
def disable_2fa():
    """Deshabilitar autenticación de dos factores."""
    username = session.get("username")
    two_factor = get_two_factor_service()
    
    # Verificar código actual antes de deshabilitar
    code = request.form.get("code", "").strip()
    secret = two_factor.get_user_secret(username)
    
    if not secret or not two_factor.verify_totp(secret, code):
        flash("Código incorrecto. Ingresa el código de tu app para confirmar.", "danger")
        return redirect(url_for("admin.admin_panel"))
    
    if two_factor.disable_2fa(username):
        flash("2FA deshabilitado correctamente.", "success")
    else:
        flash("Error al deshabilitar 2FA.", "danger")
    
    return redirect(url_for("admin.admin_panel"))


@bp.route("/regenerate_backup_codes", methods=["POST"])
@login_required
def regenerate_backup_codes():
    """Regenerar códigos de respaldo 2FA."""
    username = session.get("username")
    two_factor = get_two_factor_service()
    
    # Verificar código actual
    code = request.form.get("code", "").strip()
    secret = two_factor.get_user_secret(username)
    
    if not secret or not two_factor.verify_totp(secret, code):
        flash("Código incorrecto.", "danger")
        return redirect(url_for("admin.admin_panel"))
    
    new_codes = two_factor.regenerate_backup_codes(username)
    if new_codes:
        return render_template("auth/backup_codes.html", backup_codes=new_codes)
    else:
        flash("Error al regenerar códigos.", "danger")
        return redirect(url_for("admin.admin_panel"))

