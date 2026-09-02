# -*- coding: utf-8 -*-
"""
Auth Blueprint - Autenticación y Seguridad Avanzada
===================================================
Gestión robusta de identidades, sesiones y recuperación de acceso.
"""

import secrets
import hmac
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
from app.infrastructure.security.middleware import rate_limit_auth, validate_csrf_token
from app.infrastructure.security.two_factor import get_two_factor_service
from app.infrastructure.logging.logger import logger
from app.infrastructure.database.connection import execute_write

# Crear blueprint
bp = Blueprint("auth", __name__)


def _redirect_after_authenticated_login(location):
    """Limpia almacenamiento local antes de iniciar una nueva sesión."""
    response = redirect(location)
    response.headers["Clear-Site-Data"] = '"storage"'
    return response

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
        requires_token = current_app.config.get("REQUIRE_2FA", False)
        setup_token = current_app.config.get("INITIAL_SETUP_TOKEN")
        if requires_token and not setup_token:
            return (
                "La configuración inicial requiere INITIAL_SETUP_TOKEN",
                503,
            )
        if request.method == "POST" and requires_token:
            supplied_token = request.form.get("setup_token", "")
            if not hmac.compare_digest(supplied_token, setup_token):
                return render_template(
                    "auth/initial_setup.html",
                    error="Token de configuración inválido",
                    setup_requires_token=True,
                ), 403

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
    # El chequeo de setup implica bcrypt y no debe ejecutarse en cada GET de
    # producción. La preparación de la BD se realiza fuera de los workers web.
    if current_app.config.get("AUTO_INIT_DATABASE", True):
        try:
            from scripts.initial_setup import InitialSetup

            setup = InitialSetup(
                current_app.config.get("DATABASE_PATH", "database.sqlite")
            )
            if setup.should_force_setup():
                flash(
                    "⚠️ ALERTA DE SEGURIDAD: Se detectaron credenciales por defecto. Debe cambiarlas inmediatamente.",
                    "warning",
                )
                return redirect(url_for("auth.initial_setup"))
        except Exception:
            pass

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
            require_2fa = current_app.config.get("REQUIRE_2FA", True)
            if require_2fa and two_factor.is_2fa_enabled(username):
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

            # =========================================================
            # FORZAR CONFIGURACIÓN DE 2FA SI NO ESTÁ HABILITADO
            # =========================================================
            two_factor_status = two_factor.get_user_2fa_status(username)
            if require_2fa and not two_factor_status["enabled"]:
                flash(
                    "🔐 Por seguridad, debe configurar la autenticación de dos factores.",
                    "warning",
                )
                return _redirect_after_authenticated_login(url_for("auth.setup_2fa"))

            flash("Inicio de sesión exitoso", "success")
            next_page = request.args.get("next")
            # Validar que la URL sea segura (mismo dominio) para prevenir Open Redirect
            from app.utils.helpers import is_safe_url
            if next_page and is_safe_url(next_page):
                # nosemgrep: python.flask.security.audit.redirect-to-variable.redirect-to-variable, python.flask.security.audit.open-redirect.open-redirect
                return _redirect_after_authenticated_login(next_page)
            return _redirect_after_authenticated_login(url_for("dashboard.index"))
        else:
            flash(message, "danger")

    return render_template("auth/login.html")


@bp.route("/logout", methods=["GET", "POST"])
@validate_csrf_token
def logout():
    """Cerrar sesión de forma segura."""
    username = session.get("username")
    session_token = session.get("session_token")

    if session_token and request.method == "POST":
        try:
            # Desactivar sesión en BD
            execute_write(
                "DELETE FROM active_sessions WHERE session_token = ?", (session_token,)
            )
        except Exception:
            pass

    session.clear()

    if username and request.method == "POST":
        ip_address = request.environ.get("HTTP_X_REAL_IP", request.remote_addr)
        user_agent = request.headers.get("User-Agent", "")
        get_auth_manager()._log_security_event(
            None, "logout", ip_address, user_agent, True, f"Logout: {username}"
        )

    flash("Sesión cerrada correctamente", "success")
    response = redirect(url_for("auth.login"))
    response.headers["Clear-Site-Data"] = '"storage"'
    return response


@bp.route("/forgot_password", methods=["GET", "POST"])
@rate_limit_auth(max_requests=5, window_minutes=30)
def forgot_password():
    """Recuperar contraseña mediante 2FA (código TOTP o códigos de respaldo)."""
    two_factor = get_two_factor_service()
    
    if request.method == "POST":
        step = request.form.get("step", "check_user")
        username = request.form.get("username", "").strip()
        
        if step == "check_user":
            # Paso 1: Verificar que el usuario existe y tiene 2FA
            if not username:
                flash("Ingrese su nombre de usuario", "danger")
                return render_template("auth/forgot_password.html")
            
            # Verificar si el usuario tiene 2FA habilitado
            if not two_factor.is_2fa_enabled(username):
                flash(
                    "Este usuario no tiene 2FA configurado. Contacte al administrador para recuperar su cuenta.",
                    "warning",
                )
                return render_template("auth/forgot_password.html")
            
            # Guardar usuario en sesión para el siguiente paso
            session["reset_pending_user"] = username
            return render_template(
                "auth/forgot_password.html",
                username=username,
                step="verify_2fa",
            )
        
        elif step == "verify_2fa":
            # Paso 2: Verificar código 2FA (TOTP o backup)
            pending_user = session.get("reset_pending_user")
            if not pending_user or pending_user != username:
                flash("Sesión inválida. Inicie el proceso nuevamente.", "danger")
                session.pop("reset_pending_user", None)
                return redirect(url_for("auth.forgot_password"))
            
            code = request.form.get("code", "").strip()
            use_backup = request.form.get("use_backup") == "1"
            
            verified = False
            if use_backup:
                # Verificar código de respaldo
                verified = two_factor.verify_backup_code(username, code)
                if not verified:
                    flash("Código de respaldo inválido o ya usado.", "danger")
            else:
                # Verificar código TOTP
                secret = two_factor.get_user_secret(username)
                if secret and two_factor.verify_totp(secret, code, username):
                    verified = True
                else:
                    flash("Código incorrecto. Inténtalo de nuevo.", "danger")
            
            if verified:
                # Marcar como verificado para el cambio de contraseña
                session["reset_verified_user"] = username
                session["reset_verified_at"] = datetime.now().isoformat()
                session.pop("reset_pending_user", None)
                
                logger.log_security_event(
                    "password_reset_2fa_verified",
                    user=username,
                    ip=request.environ.get("HTTP_X_REAL_IP", request.remote_addr),
                )
                
                return render_template(
                    "auth/forgot_password.html",
                    username=username,
                    step="change_password",
                    verified=True,
                )
            else:
                return render_template(
                    "auth/forgot_password.html",
                    username=username,
                    step="verify_2fa",
                )
        
        elif step == "change_password":
            # Paso 3: Cambiar contraseña
            new_password = request.form.get("new_password", "")
            confirm_password = request.form.get("confirm_password", "")
            
            # Verificar que el usuario pasó por la verificación 2FA
            verified_user = session.get("reset_verified_user")
            verified_at_str = session.get("reset_verified_at")
            
            is_valid_reset = False
            if verified_user and verified_user == username and verified_at_str:
                try:
                    verified_at = datetime.fromisoformat(verified_at_str)
                    if (datetime.now() - verified_at).total_seconds() < 900:  # 15 minutos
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
                return redirect(url_for("auth.forgot_password"))
            
            # Validar contraseñas
            if len(new_password) < 8:
                flash("La contraseña debe tener al menos 8 caracteres", "danger")
                return render_template(
                    "auth/forgot_password.html",
                    username=username,
                    step="change_password",
                    verified=True,
                )
            
            if new_password != confirm_password:
                flash("Las contraseñas no coinciden", "danger")
                return render_template(
                    "auth/forgot_password.html",
                    username=username,
                    step="change_password",
                    verified=True,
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
                
                # Limpiar tokens de sesión
                session.pop("reset_verified_user", None)
                session.pop("reset_verified_at", None)
                
                logger.log_security_event(
                    "password_reset_success",
                    user=username,
                    ip=request.environ.get("HTTP_X_REAL_IP", request.remote_addr),
                )
                
                flash("Contraseña cambiada correctamente. Puede iniciar sesión.", "success")
                return redirect(url_for("auth.login"))
            except Exception as e:
                current_app.logger.error(f"Error cambiando contraseña: {e}")
                flash("Error al cambiar contraseña", "danger")
    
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
@rate_limit_auth(max_requests=5, window_minutes=5)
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
            return _redirect_after_authenticated_login(url_for("dashboard.index"))
    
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
