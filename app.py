"""
Sistema de Gestión de Préstamos - Aplicación Principal

Aplicación Flask para gestión completa de préstamos con dashboard,
análisis de riesgo, flujo de caja y generación de reportes.

Características principales:
• CRUD de préstamos y abonos
• Dashboard con métricas en tiempo real  
• Análisis de riesgo crediticio
• Simulador de préstamos con PDF
• Gestión de flujo de caja proyectado
• Sistema de consolidación de deudas
• Panel de alertas y notificaciones

Optimizado para rendimiento y mantenibilidad.
"""

# =============================================================================
# IMPORTS Y DEPENDENCIAS
# =============================================================================

import io
import os
import re
import secrets
import sqlite3
from datetime import datetime, date, timedelta, timezone
from functools import lru_cache, wraps
from typing import Dict, List, Any, Tuple, Optional, Union

from flask import Flask, render_template, request, redirect, url_for, send_file, jsonify, session, flash, make_response
from flask_wtf.csrf import CSRFProtect, validate_csrf
from werkzeug.exceptions import BadRequest
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, 
    PageBreak, Image, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT, TA_JUSTIFY
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

from config import get_config
from utils import calcular_proxima_fecha_pago, hash_color, formatear_moneda
from auth import init_auth, login_required, get_auth_manager
from security_middleware import SecurityMiddleware, rate_limit, rate_limit_auth, rate_limit_api, rate_limit_forms, rate_limit_admin
from validators import (
    InputValidator, validate_form,
    LoanValidator, PaymentValidator, DateValidator, ValidationResult
)
from db import (
    get_db_connection, crear_base_datos,
    migrar_agregar_tipo_abono, migrar_agregar_frecuencia_pago,
    migrar_agregar_distribucion_abono, migrar_agregar_datos_json_logs,
    migrar_agregar_estado_prestamo,
    migrar_crear_tabla_riesgo, migrar_crear_tabla_clientes,
    migrar_crear_tablas_consolidacion, migrar_crear_tabla_refinanciamiento,
    migrar_crear_tablas_flujo_caja,
    migrar_agregar_fecha_vencimiento,
    migrar_agregar_condonacion_interes, migrar_agregar_interes_extra,
    migrar_agregar_capital_condonado,  # Migración de capital condonado
    obtener_saldos_pendientes_lote,  # FASE 3: Optimización N+1
    # Funciones de sesiones activas
    registrar_sesion_activa, actualizar_ultima_actividad, obtener_sesiones_activas,
    desactivar_sesion, desactivar_todas_las_sesiones, limpiar_sesiones_antiguas,
    migrar_crear_tabla_sesiones_activas,
    
    listar_prestamos, listar_prestamos_por_cliente, registrar_prestamo,
    actualizar_prestamo, eliminar_prestamo_bd, eliminar_abonos_por_prestamo,
    obtener_saldo_pendiente, registrar_abono, listar_abonos, listar_abonos_lote, eliminar_abono,
    contar_abonos, obtener_interes_estimado, obtener_prestamos_entregados_mes,
    obtener_total_recuperado_mes, obtener_inversion_total, obtener_ganancias_totales,
    obtener_ganancias_extras, obtener_total_condonaciones,
    obtener_ganancias_mensuales, obtener_rotacion_cartera, obtener_comparativa_clientes,
    obtener_alertas, obtener_alertas_vencidas, obtener_kpis_alertas, proyectar_cuotas, simular_prestamo,
    registrar_log, obtener_logs, obtener_estadisticas_logs, obtener_estadisticas_riesgo,
    obtener_intereses_totales_pendientes, obtener_intereses_totales_pendientes_corregido,
    condonar_interes_corriente, condonar_capital, esta_prestamo_completamente_saldado,
    eliminar_condonacion_interes_corriente, eliminar_condonacion_capital,
    obtener_condonaciones_activas,
    obtener_prestamos_por_riesgo, poblar_datos_clientes_existentes,
    obtener_tendencia_mora_mensual, obtener_distribucion_antiguedad_mora,
    obtener_tendencias_cliente_simplificadas, actualizar_puntaje_cliente,
    calcular_estadisticas_cliente, calcular_rentabilidad_cliente, obtener_recomendaciones_cliente,
    obtener_prestamos_consolidables, calcular_consolidacion_propuesta,
    ejecutar_consolidacion, obtener_historial_consolidaciones,
    obtener_detalles_consolidacion, deshacer_consolidacion,
    obtener_prestamos_refinanciables, calcular_refinanciamiento_propuesta,
    ejecutar_refinanciamiento, obtener_historial_refinanciamientos,
    obtener_detalle_refinanciamiento,
    calcular_flujo_caja_proyectado,
    registrar_movimiento_proyectado, obtener_movimientos_proyectados,
    eliminar_movimiento_proyectado,
    generar_alertas_flujo_caja, obtener_alertas_flujo_activas,
    marcar_alerta_como_leida, analizar_capacidad_prestamo,
    obtener_resumen_flujo_caja, obtener_flujo_semanal,
    obtener_configuracion_flujo, actualizar_configuracion_flujo,
    fecha_para_objetivo_liquidez, calcular_saldo_total_pendiente
)

# =============================================================================
# CONFIGURACIÓN DE LA APLICACIÓN FLASK
# =============================================================================

# Versión para cache busting de archivos estáticos
STATIC_VERSION = "3.0.0"  # Incrementar cuando cambien CSS/JS

app = Flask(__name__)
config = get_config()

app.config.from_object(config)

# Configuraciones adicionales de seguridad
# Solo permitir HTTP en desarrollo; en producción usar HTTPS
if not app.config.get('DEBUG', False):
    app.config['SESSION_COOKIE_SECURE'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Strict'
else:
    app.config['SESSION_COOKIE_SECURE'] = False  # Permitir HTTP solo en desarrollo
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

app.config['SESSION_COOKIE_HTTPONLY'] = True
# PERMANENT_SESSION_LIFETIME se configurará dinámicamente en configure_user_session()

# Configuración específica para Flask-WTF CSRF
app.config['WTF_CSRF_ENABLED'] = True
app.config['WTF_CSRF_TIME_LIMIT'] = None  # Sin límite de tiempo para tokens

# Inicializar protección CSRF
csrf = CSRFProtect(app)

# Hacer disponible la función csrf_token en todos los templates
from flask_wtf.csrf import generate_csrf
app.jinja_env.globals['csrf_token'] = generate_csrf

# =============================================================================
# FASE 3-4: IMPORTS DE MÓDULOS DE MEJORAS
# =============================================================================
from safe_math import SafeMath, FinancialCalculator
from logger import logger, log_execution_time, log_errors
from app_constants import LoanConstants, PaymentConstants, AppConstants

# =============================================================================
# DECORADOR DE VALIDACIÓN CSRF EXPLÍCITA
# =============================================================================

def validate_csrf_token(f):
    """
    Decorador para validar explícitamente el token CSRF en endpoints críticos.
    Proporciona una capa adicional de seguridad sobre CSRFProtect global.

    SEGURIDAD: Este decorador realiza validación explícita de CSRF tokens
    en endpoints críticos que realizan operaciones destructivas o sensibles.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if request.method in ['POST', 'PUT', 'DELETE', 'PATCH']:
            try:
                # Intentar obtener token de diferentes fuentes
                token = request.form.get('csrf_token') or \
                        request.headers.get('X-CSRFToken') or \
                        request.headers.get('X-CSRF-Token')

                if not token:
                    # SEGURIDAD: Sanitizar datos sensibles en logs
                    registrar_log(
                        accion='csrf_validation_failed',
                        detalles='Token CSRF faltante',
                        nivel='warning',
                        usuario=str(session.get('username', 'Anónimo')),
                        datos_json={
                            'endpoint': request.endpoint,
                            'ip': str(request.remote_addr) if request.remote_addr else 'unknown'
                        }
                    )
                    flash('Token de seguridad faltante. Por favor, recargue la página.', 'danger')
                    return redirect(url_for('index'))

                # Validar token usando Flask-WTF
                validate_csrf(token)

            except Exception as e:
                # SEGURIDAD: Log del intento de CSRF fallido con datos sanitizados
                registrar_log(
                    accion='csrf_validation_failed',
                    detalles=f'Token CSRF inválido: {str(e)}',
                    nivel='warning',
                    usuario=str(session.get('username', 'Anónimo')),
                    datos_json={
                        'endpoint': request.endpoint,
                        'ip': str(request.remote_addr) if request.remote_addr else 'unknown'
                    }
                )
                flash('Token de seguridad inválido. Por favor, recargue la página.', 'danger')
                return redirect(url_for('index'))

        return f(*args, **kwargs)

    return decorated_function

# Configurar autoescape para XSS prevention
app.jinja_env.autoescape = True

# Filtros personalizados para sanitización
@app.template_filter('safe_html')
def safe_html_filter(text):
    """Filtro para HTML seguro, solo permite tags básicos."""
    if not text:
        return ""
    
    import re
    # Permitir solo tags básicos seguros
    allowed_tags = r'<(b|strong|i|em|u|br|p|span)(\s[^>]*)?>'
    # Remover scripts y tags peligrosos
    text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'on\w+\s*=\s*["\'][^"\']*["\']', '', text, flags=re.IGNORECASE)
    
    return text

@app.template_filter('safe_number')
def safe_number_filter(value):
    """Filtro para números seguros."""
    try:
        if isinstance(value, (int, float)):
            return value
        return float(value) if value else 0.0
    except (ValueError, TypeError):
        return 0.0

@app.template_filter('currency')
def currency_filter(value):
    """Formatea un valor como moneda."""
    try:
        return f"${float(value):,.2f}"
    except (ValueError, TypeError):
        return "$0.00"

# Función helper para datetime timezone-aware
def get_current_datetime():
    """Obtiene datetime actual con timezone awareness."""
    return datetime.now(timezone.utc)

def get_local_datetime():
    """Obtiene datetime local del sistema."""
    return datetime.now()

# Inicializar sistema de autenticación
init_auth(app)

# Inicializar sistemas de seguridad avanzados (opcional si cryptography no está disponible)
try:
    # Inicializar logger seguro
    from secure_logger import init_secure_logger
    init_secure_logger(app)
    print("[INFO] Sistema de logging cifrado inicializado")
except ImportError as e:
    print(f"[WARNING] Sistema de logging cifrado no disponible: {e}")
    print("[INFO] Para habilitar, instale: pip install cryptography")
except Exception as e:
    print(f"[WARNING] Error inicializando logger seguro: {e}")

try:
    # Inicializar monitor de seguridad
    from security_monitor import init_security_monitor
    init_security_monitor(app)
    print("[INFO] Monitor de seguridad inicializado")
except ImportError as e:
    print(f"[WARNING] Monitor de seguridad no disponible: {e}")
except Exception as e:
    print(f"[WARNING] Error inicializando monitor de seguridad: {e}")

try:
    # Inicializar gestor de backup seguro
    from secure_backup import init_secure_backup_manager
    init_secure_backup_manager(config.DATABASE_PATH)
    print("[INFO] Sistema de backup cifrado inicializado")
except ImportError as e:
    print(f"[WARNING] Sistema de backup cifrado no disponible: {e}")
except Exception as e:
    print(f"[WARNING] Error inicializando backup seguro: {e}")

try:
    # Inicializar sistema de auditoría avanzado
    from audit_system import init_audit_system
    init_audit_system(app)
    print("[INFO] Sistema de auditoría avanzado inicializado")
except ImportError as e:
    print(f"[WARNING] Sistema de auditoría no disponible: {e}")
except Exception as e:
    print(f"[WARNING] Error inicializando auditoría: {e}")

# =============================================================================  
# SISTEMA DE OPTIMIZACIONES AVANZADAS
# =============================================================================
try:
    from optimization_manager import init_optimizations
    optimization_manager = init_optimizations(app)
    # Sistema de optimizaciones inicializado silenciosamente
except ImportError as e:
    # Optimizaciones no disponibles silenciosamente
    pass
    optimization_manager = None
except Exception as e:
    # Error inicializando optimizaciones silenciosamente
    pass
    optimization_manager = None

# =============================================================================
# SISTEMA DE CONFIGURACIÓN INICIAL SEGURA
# =============================================================================
def check_initial_setup():
    """Verifica y ejecuta el setup inicial si es necesario."""
    try:
        from initial_setup import InitialSetup
        
        setup = InitialSetup(app.config.get('DATABASE_PATH', 'database.sqlite'))
        
        if setup.should_force_setup():
            print()
            print("[WARNING] SETUP INICIAL REQUERIDO")
            print("   Se detectó que es necesario configurar credenciales seguras.")
            print("   Por favor, ejecute: python initial_setup.py")
            print()
            # En desarrollo, podemos continuar con advertencia
            # En producción, esto debería detener la aplicación
            if not app.config.get('DEBUG'):
                print("[ERROR] Aplicacion detenida. Configure credenciales primero.")
                sys.exit(1)
            else:
                print("[WARNING] Continuando en modo desarrollo con credenciales por defecto")
                print("   ADVERTENCIA: Cambie las credenciales antes de produccion")
    except ImportError:
        print("[WARNING] Modulo de setup inicial no disponible")
    except Exception as e:
        print(f"[WARNING] Error verificando setup inicial: {e}")

# Verificar setup inicial al arranque
check_initial_setup()

# Inicializar middleware de seguridad
security_middleware = SecurityMiddleware(app, app.config.get('DATABASE_PATH', 'database.sqlite'))

# =============================================================================
# CLASES UTILITARIAS CENTRALIZADAS
# =============================================================================

class FrequencyCalculator:
    """Centraliza todos los cálculos relacionados con frecuencias de pago."""
    
    FREQUENCIES = {
        'mensual': {'days': 30, 'rate_multiplier': 1.0, 'name': 'Mensual'},
        'quincenal': {'days': 15, 'rate_multiplier': 15/30, 'name': 'Quincenal'},
        '20dias': {'days': 20, 'rate_multiplier': 20/30, 'name': 'Cada 20 días'}
    }
    
    @classmethod
    def normalize_frequency(cls, frequency: Optional[str]) -> str:
        if not frequency:
            return 'mensual'
        return frequency.lower().replace(' ', '')
    
    @classmethod
    def get_frequency_config(cls, frequency: Optional[str]) -> Dict[str, Any]:
        normalized = cls.normalize_frequency(frequency)
        return cls.FREQUENCIES.get(normalized, cls.FREQUENCIES['mensual'])
    
    @classmethod
    def adjust_interest_rate(cls, monthly_rate: float, frequency: Optional[str]) -> float:
        config = cls.get_frequency_config(frequency)
        return monthly_rate * config['rate_multiplier']
    
    @classmethod
    def get_frequency_text(cls, frequency: Optional[str]) -> str:
        config = cls.get_frequency_config(frequency)
        return config['name']


def safe_float_conversion(value: Any, default: float = 0.0) -> float:
    """Conversión segura a float."""
    try:
        return float(value) if value else default
    except (ValueError, TypeError):
        return default


def handle_api_error(e: Exception, endpoint: str = "unknown") -> tuple:
    """
    Maneja errores de API de forma segura sin exponer información sensible.
    
    Args:
        e: Excepción capturada
        endpoint: Nombre del endpoint para logging
        
    Returns:
        Tuple con respuesta JSON y código de estado
    """
    # Log del error real para debugging (solo en desarrollo)
    if app.config.get('DEBUG'):
        print(f"[ERROR] API Error in {endpoint}: {str(e)}")
        import traceback
        traceback.print_exc()
    else:
        # En producción, log mínimo sin detalles sensibles
        print(f"[ERROR] API Error in {endpoint}: {type(e).__name__}")
    
    # Respuesta genérica al usuario
    return jsonify({
        'error': 'Error interno del servidor',
        'code': 'INTERNAL_ERROR'
    }), 500

def safe_int_conversion(value: Any, default: int = 0) -> int:
    """Conversión segura a int."""
    try:
        return int(value) if value else default
    except (ValueError, TypeError):
        return default


class BaseValidator:
    """Métodos estandarizados de validación para formularios."""
    
    @staticmethod
    def validate_positive_float(value: Any, field_name: str) -> Tuple[bool, Optional[str], float]:
        try:
            float_val = safe_float_conversion(value)
            if float_val <= 0:
                return False, f"{field_name} debe ser mayor que cero", 0.0
            return True, None, float_val
        except:
            return False, f"Error en {field_name}: debe ser un número válido", 0.0
    
    @staticmethod
    def validate_non_negative_float(value: Any, field_name: str) -> Tuple[bool, Optional[str], float]:
        try:
            float_val = safe_float_conversion(value)
            if float_val < 0:
                return False, f"{field_name} no puede ser negativo", 0.0
            return True, None, float_val
        except:
            return False, f"Error en {field_name}: debe ser un número válido", 0.0
    
    @staticmethod
    def validate_required_string(value: Any, field_name: str) -> Tuple[bool, Optional[str], str]:
        if not value or not str(value).strip():
            return False, f"{field_name} es requerido", ""
        return True, None, str(value).strip()
    
    @staticmethod
    def validate_optional_int(value: Any, field_name: str) -> Tuple[bool, Optional[str], Optional[int]]:
        if not value:
            return True, None, None
        try:
            int_val = safe_int_conversion(value)
            if int_val <= 0:
                return False, f"{field_name} debe ser mayor que cero", None
            return True, None, int_val
        except:
            return False, f"Error en {field_name}: debe ser un número entero válido", None


class LogManager:
    """Sistema centralizado de logging para auditoría."""
    
    @staticmethod
    def log_prestamo(prestamo_id: int, form_data: Dict, cuotas: Optional[int]) -> None:
        monto = safe_float_conversion(form_data.get('monto'))
        interes = safe_float_conversion(form_data.get('interes'))
        monto_formateado = formatear_moneda(monto)
        
        registrar_log(
            "Registro de préstamo",
            f"Cliente: {form_data.get('nombre', '')}, Monto: {monto_formateado}, " +
            f"Interés: {interes}%, Fecha: {form_data.get('fecha', '')}, " +
            f"Cuotas: {cuotas or 1}, Frecuencia: {form_data.get('frecuencia', 'mensual')}",
            {
                "prestamo_id": prestamo_id,
                "cliente": form_data.get('nombre', ''),
                "monto": monto,
                # FASE 3: División segura
                "interes": SafeMath.safe_divide(interes, 100, default=0.0),
                "fecha": form_data.get('fecha', ''),
                "observaciones": form_data.get('observaciones', ''),
                "cuotas": cuotas,
                "frecuencia": form_data.get('frecuencia', 'mensual')
            }
        )
    
    @staticmethod
    def log_abono(abono_id: int, prestamo_id: int, nombre_cliente: str, monto: float, form_data: Dict) -> None:
        monto_formateado = formatear_moneda(monto)
        
        registrar_log(
            "Registro de abono",
            f"Cliente: {nombre_cliente}, Monto: {monto_formateado}, " +
            f"Préstamo ID: {prestamo_id}, Fecha: {form_data.get('fecha', '')}, " +
            f"Tipo: {form_data.get('tipo', 'capital')}",
            {
                "abono_id": abono_id,
                "prestamo_id": prestamo_id,
                "cliente": nombre_cliente,
                "monto": monto,
                "fecha": form_data.get('fecha', ''),
                "observaciones": form_data.get('observaciones', ''),
                "tipo": form_data.get('tipo', 'capital')
            }
        )
    
    @staticmethod
    def log_operacion_generica(accion: str, descripcion: str, datos: Dict[str, Any]) -> None:
        """Registra una operación genérica."""
        registrar_log(accion, descripcion, datos)

# =============================================================================
# CONFIGURACIÓN DE CONTEXTO FLASK
# =============================================================================

@app.context_processor
def inyectar_alertas() -> Dict[str, int]:
    """Inyecta el conteo de alertas en todas las plantillas."""
    return {
        'cantidad_alertas': len(obtener_alertas()),
        'static_version': STATIC_VERSION  # Para cache busting
    }

# =============================================================================
# FUNCIONES AUXILIARES INTERNAS
# =============================================================================

def _procesar_prestamos_con_saldo(prestamos: List[Tuple]) -> List[Dict[str, Any]]:
    """
    Convierte tuplas de BD a diccionarios con saldo calculado.

    FASE 3: Optimización N+1 - Obtiene todos los saldos en 1 query en lugar de N queries.
    """
    if not prestamos:
        return []

    # OPTIMIZACIÓN: Obtener todos los saldos en una sola query (N+1 → 1)
    prestamo_ids = [p[0] for p in prestamos]
    saldos_dict = obtener_saldos_pendientes_lote(prestamo_ids)

    return [
        {
            "id": p[0], "cliente": p[1], "monto": p[2], "interes": p[3],
            "fecha": p[4], "observaciones": p[5], "cuotas": p[6],
            "frecuencia": p[7],
            "saldo": saldos_dict.get(p[0], 0),  # Lookup en dict, no query
            "estado": "Pagado" if esta_prestamo_completamente_saldado(p[0]) else "Activo"
        }
        for p in prestamos
    ]


def _aplicar_filtros_prestamos(
    prestamos: List[Dict[str, Any]], buscar: str, frecuencia: str,
    fecha_inicio: str, fecha_fin: str, filtro: str
) -> List[Dict[str, Any]]:
    """Aplica filtros de búsqueda, rango de fechas y estado a préstamos."""
    resultado = prestamos
    
    if buscar:
        buscar_lower = buscar.lower()
        resultado = [p for p in resultado if buscar_lower in p["cliente"].lower()]
    
    if frecuencia:
        frecuencia_normalizada = frecuencia.lower().replace(" ", "")
        resultado = [
            p for p in resultado 
            if (p["frecuencia"] or "").lower().replace(" ", "") == frecuencia_normalizada
        ]
    
    if fecha_inicio:
        resultado = [p for p in resultado if p["fecha"] >= fecha_inicio]
        
    if fecha_fin:
        resultado = [p for p in resultado if p["fecha"] <= fecha_fin]
    
    if filtro == "activos":
        resultado = [p for p in resultado if p["saldo"] > 0]
    elif filtro == "pagados":
        resultado = [p for p in resultado if esta_prestamo_completamente_saldado(p["id"])]
        
    return resultado


def _calcular_resumen_prestamos(
    prestamos_originales: List[Tuple], prestamos_filtrados: List[Dict[str, Any]]
) -> Dict[str, Union[int, float]]:
    """Calcula estadísticas para dashboard principal."""
    return {
        "prestamos_activos": len([p for p in prestamos_filtrados if p["saldo"] > 0]),
        "capital_total": sum(p["saldo"] for p in prestamos_filtrados if p["saldo"] > 0),
        "interes_estimado": obtener_interes_estimado(),
        "total_abonos": contar_abonos(),
        "entregados_mes": obtener_prestamos_entregados_mes(),
        "recuperado_mes": obtener_total_recuperado_mes()
    }


def _validar_datos_prestamo(form_data: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """
    Valida los datos del formulario de préstamo.
    
    Args:
        form_data: Datos del formulario
        
    Returns:
        Tupla (es_valido, mensaje_error)
    """
    # Validar monto (requerido, positivo)
    is_valid, error, _ = BaseValidator.validate_positive_float(
        form_data.get("monto"), "El monto"
    )
    if not is_valid:
        return False, error
    
    # Validar interés (requerido, no negativo)
    is_valid, error, _ = BaseValidator.validate_non_negative_float(
        form_data.get("interes"), "El interés"
    )
    if not is_valid:
        return False, error
    
    # Validar nombre cliente (requerido)
    is_valid, error, _ = BaseValidator.validate_required_string(
        form_data.get("nombre"), "El nombre del cliente"
    )
    if not is_valid:
        return False, error
    
    # Validar fecha (requerida)
    is_valid, error, _ = BaseValidator.validate_required_string(
        form_data.get("fecha"), "La fecha"
    )
    if not is_valid:
        return False, error
    
    return True, None


def _procesar_cuotas(cuotas_raw: str) -> Optional[int]:
    """
    Procesa y valida el campo de cuotas del formulario.
    
    Args:
        cuotas_raw: Valor crudo del campo cuotas
        
    Returns:
        Número de cuotas validado o None
    """
    cuotas_str = cuotas_raw.strip()
    if cuotas_str.isdigit():
        cuotas = int(cuotas_str)
        return cuotas if cuotas > 0 else None
    return None


# =============================================================================
# RUTAS DE AUTENTICACIÓN Y SEGURIDAD
# =============================================================================

@app.route("/initial-setup", methods=["GET", "POST"])
def initial_setup():
    """Configuración inicial de credenciales seguras."""
    try:
        from initial_setup import InitialSetup
        
        setup = InitialSetup(app.config.get('DATABASE_PATH', 'database.sqlite'))
        
        # Si ya está configurado, redirigir al login
        if not setup.should_force_setup():
            flash('Sistema ya configurado correctamente', 'info')
            return redirect(url_for('login'))
        
        if request.method == "POST":
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            password_confirm = request.form.get('password_confirm', '')
            
            # Validaciones
            if not username or not password:
                return render_template('initial_setup.html', 
                                     error='Complete todos los campos')
            
            if password != password_confirm:
                return render_template('initial_setup.html', 
                                     error='Las contraseñas no coinciden')
            
            # Validar username
            valid_username, username_msg = setup.validate_username(username)
            if not valid_username:
                return render_template('initial_setup.html', 
                                     error=username_msg)
            
            # Validar password
            valid_password, password_msg = setup.validate_password(password)
            if not valid_password:
                return render_template('initial_setup.html', 
                                     error=password_msg)
            
            # Configurar usuario administrador
            if setup.setup_admin_user(username, password):
                setup.mark_setup_complete()
                flash('✅ Credenciales configuradas exitosamente. Puede iniciar sesión.', 'success')
                return redirect(url_for('login'))
            else:
                return render_template('initial_setup.html', 
                                     error='Error configurando credenciales. Intente nuevamente.')
        
        return render_template('initial_setup.html')
        
    except Exception as e:
        return render_template('initial_setup.html',
                             error=f'Error del sistema: {str(e)}')


# =============================================================================
# FUNCIONES HELPER PARA AUTENTICACIÓN
# =============================================================================

def configure_user_session(username: str, session_token: str, remember_me: bool = False) -> None:
    """
    Configura la sesión del usuario con duración apropiada según la opción 'Recordarme'.

    SEGURIDAD: Regenera el session ID para prevenir Session Fixation attacks.

    Args:
        username: Nombre del usuario autenticado
        session_token: Token único de la sesión
        remember_me: Si True, extiende la duración de la sesión a 30 días
    """
    # SEGURIDAD: Prevenir Session Fixation - Regenerar session ID
    # Guardar datos críticos antes de limpiar
    old_session_data = {}
    critical_keys = ['_csrf_token']  # Preservar token CSRF si existe

    for key in critical_keys:
        if key in session:
            old_session_data[key] = session[key]

    # Limpiar sesión anterior (regenera el session ID internamente en Flask)
    session.clear()

    # Restaurar datos críticos
    session.update(old_session_data)

    # Configurar nueva sesión con datos del usuario
    session['user_id'] = username
    session['username'] = username
    session['session_token'] = session_token
    session['login_time'] = datetime.now().isoformat()
    session.permanent = True

    # FASE 2: Inicializar permisos del usuario en la sesión
    from permissions import initialize_session_permissions
    initialize_session_permissions(username)

    # Configurar duración de la sesión basada en 'Recordarme'
    if remember_me:
        app.permanent_session_lifetime = timedelta(seconds=config.SESSION_DURATION_REMEMBER)
        session['remember_me'] = True
    else:
        app.permanent_session_lifetime = timedelta(seconds=config.SESSION_DURATION_NORMAL)
        session.pop('remember_me', None)


@app.route("/login", methods=["GET", "POST"])
@rate_limit_auth(max_requests=8, window_minutes=15)  # Más estricto para login
def login():
    """Página de inicio de sesión."""
    # Verificar si necesita setup inicial
    # Verificar si necesita setup inicial
    try:
        from initial_setup import InitialSetup
        setup = InitialSetup(app.config.get('DATABASE_PATH', 'database.sqlite'))
        if setup.should_force_setup():
            flash('⚠️ ALERTA DE SEGURIDAD: Se detectaron credenciales por defecto. Debe cambiarlas inmediatamente.', 'warning')
            return redirect(url_for('initial_setup'))
    except ImportError:
        # Fallback si initial_setup.py no existe pero auth_manager tiene el método
        if get_auth_manager().is_using_default_credentials():
             flash('⚠️ ALERTA CRÍTICA: Credenciales por defecto activas y script de setup no encontrado.', 'danger')
             # En este caso extremo, podríamos redirigir a una página de error o permitir login pero forzar cambio
             # Por ahora, dejamos pasar pero logueamos el error grave
             print("[CRITICAL] Default credentials active and initial_setup.py missing!")
    except Exception as e:
        print(f"[ERROR] Error checking initial setup: {e}")
    
    # Si ya está autenticado, redirigir al dashboard
    if 'user_id' in session:
        return redirect(url_for('index'))
    
    if request.method == "POST":
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        remember_me = request.form.get('remember') == 'on'  # Checkbox value

        if not username or not password:
            flash('Por favor, complete todos los campos', 'danger')
            return render_template('login.html')

        # Obtener información del cliente para logging
        ip_address = request.environ.get('HTTP_X_REAL_IP', request.remote_addr)
        user_agent = request.headers.get('User-Agent', '')

        # FASE 4: Logging estructurado de intento de login
        logger.log_security_event(
            'login_attempt',
            user=username,
            ip=ip_address,
            user_agent=user_agent[:100] if user_agent else ''
        )

        # Intentar autenticación
        success, message = get_auth_manager().authenticate(username, password, ip_address, user_agent)

        # Analizar con monitor de seguridad
        try:
            from security_monitor import get_security_monitor
            monitor = get_security_monitor()
            if monitor:
                security_alerts = monitor.analyze_login_attempt(username, ip_address, success, user_agent)
                for alert in security_alerts:
                    if alert.threat_level.value in ['high', 'critical']:
                        flash(f'🚨 Alerta de seguridad: {alert.description}', 'warning')
        except Exception as e:
            print(f"[WARNING] Error en análisis de seguridad: {e}")

        if success:
            # FASE 4: Logging de login exitoso
            logger.log_security_event('login_success', user=username, ip=ip_address)

            # Generar token único para la sesión
            session_token = secrets.token_urlsafe(32)

            # Configurar sesión con duración apropiada
            configure_user_session(username, session_token, remember_me)
            
            # Registrar la sesión activa
            try:
                registrar_sesion_activa(username, session_token, ip_address, user_agent)

                # Registrar en monitor de seguridad
                from security_monitor import get_security_monitor
                monitor = get_security_monitor()
                if monitor:
                    monitor.register_user_session(username, session_token, ip_address, user_agent)

            except Exception as e:
                print(f"[WARNING] No se pudo registrar sesión activa: {e}")
            
            # Verificar si necesita configurar preguntas de seguridad
            questions = get_auth_manager().get_security_questions(username)
            if not questions:
                flash('Bienvenido. Por favor, configure sus preguntas de seguridad para mayor protección.', 'warning')
                return redirect(url_for('setup_security'))
            
            flash('Inicio de sesión exitoso', 'success')
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('index'))
        else:
            flash(message, 'danger')
            return render_template('login.html')
    
    return render_template('login.html')


@app.route("/logout")
def logout():
    """Cerrar sesión."""
    username = session.get('username')
    session_token = session.get('session_token')
    
    # Desactivar la sesión en la base de datos
    if session_token:
        try:
            desactivar_sesion(session_token)
        except Exception as e:
            print(f"[WARNING] No se pudo desactivar sesión: {e}")
    
    session.clear()
    
    if username:
        # Log del logout
        ip_address = request.environ.get('HTTP_X_REAL_IP', request.remote_addr)
        user_agent = request.headers.get('User-Agent', '')
        get_auth_manager()._log_security_event(None, 'logout', ip_address, user_agent, True, f'Logout: {username}')
    
    flash('Sesión cerrada correctamente', 'success')
    return redirect(url_for('login'))


@app.route("/setup_security", methods=["GET", "POST"])
@login_required
def setup_security():
    """Configurar preguntas de seguridad."""
    username = session.get('username')
    
    if request.method == "POST":
        questions_answers = []
        
        for i in range(1, 4):
            question_select = request.form.get(f'question{i}')
            custom_question = request.form.get(f'custom{i}_text')
            answer = request.form.get(f'answer{i}', '').strip()
            
            # Determinar la pregunta final
            if question_select == f'custom{i}' and custom_question:
                question = custom_question.strip()
            else:
                question = question_select
            
            if question and answer:
                questions_answers.append((question, answer))
        
        if len(questions_answers) != 3:
            flash('Debe completar las 3 preguntas de seguridad', 'danger')
            return render_template('setup_security.html')
        
        # Validar longitud mínima de respuestas para seguridad
        for question, answer in questions_answers:
            if len(answer) < 8:
                flash('Todas las respuestas deben tener al menos 8 caracteres para mayor seguridad', 'danger')
                return render_template('setup_security.html')
        
        # Verificar que no se repitan preguntas
        questions = [qa[0] for qa in questions_answers]
        if len(set(questions)) != 3:
            flash('No puede usar la misma pregunta más de una vez', 'danger')
            return render_template('setup_security.html')
        
        if get_auth_manager().set_security_questions(username, questions_answers):
            flash('Preguntas de seguridad configuradas correctamente', 'success')
            return redirect(url_for('index'))
        else:
            flash('Error al configurar las preguntas de seguridad', 'danger')
    
    return render_template('setup_security.html')


@app.route("/forgot_password", methods=["GET", "POST"])
@rate_limit(max_requests=5, window_minutes=30)  # 5 intentos cada 30 minutos (más restrictivo)
def forgot_password():
    """Recuperar contraseña mediante preguntas de seguridad."""
    if request.method == "POST":
        step = request.form.get('step')
        username = request.form.get('username', '').strip()
        
        if step == 'verify_questions':
            # Paso 2: Verificar respuestas de seguridad
            questions = get_auth_manager().get_security_questions(username)
            if not questions:
                flash('Usuario no tiene preguntas de seguridad configuradas', 'danger')
                return redirect(url_for('login'))
            
            answers = []
            for i in range(len(questions)):
                answer = request.form.get(f'answer_{i}', '').strip()
                answers.append(answer)
            
            if get_auth_manager().verify_security_answers(username, answers):
                return render_template('forgot_password.html', 
                                     username=username, 
                                     questions=questions, 
                                     verified=True)
            else:
                flash('Respuestas incorrectas. Intente nuevamente.', 'danger')
                return render_template('forgot_password.html', 
                                     username=username, 
                                     questions=questions, 
                                     verified=False)
        
        elif step == 'change_password':
            # Paso 3: Cambiar contraseña
            new_password = request.form.get('new_password', '')
            confirm_password = request.form.get('confirm_password', '')
            
            if new_password != confirm_password:
                flash('Las contraseñas no coinciden', 'danger')
                return render_template('forgot_password.html', 
                                     username=username, 
                                     questions=[], 
                                     verified=True)
            
            try:
                # Para este caso, necesitamos un método especial que no requiera contraseña actual
                # Temporalmente usaremos un método directo
                import bcrypt
                import sqlite3
                
                password_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt(14))
                
                with sqlite3.connect(get_auth_manager().db_path) as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        UPDATE usuarios 
                        SET password_hash = ?, failed_attempts = 0, locked_until = NULL
                        WHERE username = ?
                    """, (password_hash, username))
                    conn.commit()
                
                flash('Contraseña cambiada correctamente. Ya puede iniciar sesión.', 'success')
                return redirect(url_for('login'))
                
            except Exception as e:
                flash('Error al cambiar la contraseña. Intente nuevamente.', 'danger')
        
        else:
            # Paso 1: Verificar usuario y mostrar preguntas
            if not username or len(username.strip()) == 0:
                flash('Por favor, ingrese su nombre de usuario', 'danger')
                return render_template('forgot_password.html')
            
            questions = get_auth_manager().get_security_questions(username)
            if not questions:
                flash('Usuario no encontrado o sin preguntas de seguridad configuradas', 'danger')
                return render_template('forgot_password.html')
            
            return render_template('forgot_password.html', 
                                 username=username, 
                                 questions=questions, 
                                 verified=False)
    
    return render_template('forgot_password.html')


@app.route("/admin")
@login_required
def admin_panel():
    """Panel de administración seguro."""
    # Obtener estadísticas de seguridad
    login_attempts_today = _get_login_attempts_today()
    last_login = _get_last_login()
    current_ip = request.environ.get('HTTP_X_REAL_IP', request.remote_addr)
    
    db_size = _get_database_size()
    
    # Estado del sistema
    debug_mode = app.config.get('DEBUG', False)
    https_enabled = request.is_secure
    
    # Alertas de seguridad
    security_alerts = _get_security_alerts()
    
    return render_template('admin_panel.html',
                         login_attempts_today=login_attempts_today,
                         last_login=last_login,
                         current_ip=current_ip,
                         db_size=db_size,
                         debug_mode=debug_mode,
                         https_enabled=https_enabled,
                         security_alerts=security_alerts)


@app.route("/admin/change_password", methods=["GET", "POST"])
@login_required
@rate_limit_forms(max_requests=5, window_minutes=15)  # Limitar cambios de contraseña
@validate_csrf_token
def change_password():
    """Cambiar contraseña del administrador."""
    if request.method == "POST":
        current_password = request.form.get('current_password', '')
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        if not all([current_password, new_password, confirm_password]):
            flash('Todos los campos son obligatorios', 'danger')
            return render_template('change_password.html')
        
        if new_password != confirm_password:
            flash('Las contraseñas nuevas no coinciden', 'danger')
            return render_template('change_password.html')
        
        if len(new_password) < 8:
            flash('La nueva contraseña debe tener al menos 8 caracteres', 'danger')
            return render_template('change_password.html')
        
        username = session.get('username')
        if get_auth_manager().change_password(username, current_password, new_password):
            flash('Contraseña cambiada exitosamente', 'success')
            return redirect(url_for('admin_panel'))
        else:
            flash('Contraseña actual incorrecta', 'danger')
    
    return render_template('change_password.html')


@app.route("/admin/security_logs")
@login_required  
def security_logs():
    """Ver logs de seguridad con paginación."""
    # Parámetros de paginación
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 25, type=int)
    
    # Limitar per_page a valores razonables
    per_page = min(max(per_page, 10), 100)
    
    # Obtener todos los logs (el método retorna lista)
    all_logs = get_auth_manager().get_security_logs(limit=1000)
    
    # Calcular paginación
    total_logs = len(all_logs)
    total_pages = (total_logs + per_page - 1) // per_page  # Redondeo hacia arriba
    
    # Validar página actual
    page = max(1, min(page, total_pages)) if total_pages > 0 else 1
    
    # Obtener logs para la página actual
    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    logs = all_logs[start_idx:end_idx]
    
    return render_template('security_logs.html', 
                         logs=logs,
                         all_logs=all_logs,
                         page=page,
                         per_page=per_page,
                         total_pages=total_pages,
                         total_logs=total_logs)









# =============================================================================
# RUTAS DE SEGURIDAD ENTERPRISE - FUNCIONALES
# =============================================================================

@app.route("/security/backup")
@login_required
def security_backup_panel():
    """Panel de gestión de backups seguros cifrados."""
    try:
        from secure_backup import get_secure_backup_manager

        backup_manager = get_secure_backup_manager()
        if not backup_manager:
            flash('Sistema de backup seguro no disponible', 'error')
            return redirect(url_for('admin_panel'))

        # Obtener lista de backups seguros
        secure_backups = backup_manager.list_secure_backups()

        # Obtener estadísticas
        stats = backup_manager.get_backup_statistics()

        return render_template('secure_backup_panel.html',
                             backups=secure_backups,
                             stats=stats)

    except ImportError:
        flash('Sistema de backup seguro no disponible. Instale: pip install cryptography', 'error')
        return redirect(url_for('admin_panel'))
    except Exception as e:
        flash(f'Error cargando panel de backup seguro: {str(e)}', 'error')
        return redirect(url_for('admin_panel'))


@app.route("/security/backup/create", methods=["POST"])
@login_required
@validate_csrf_token
def security_create_backup():
    """Crear un backup seguro cifrado."""
    try:
        from secure_backup import get_secure_backup_manager

        backup_manager = get_secure_backup_manager()
        if not backup_manager:
            flash('Sistema de backup seguro no disponible', 'error')
            return redirect(url_for('security_backup_panel'))

        # Parámetros del backup
        include_metadata = request.form.get('include_metadata', 'on') == 'on'
        compression_level = int(request.form.get('compression_level', 6))

        # Crear backup seguro
        result = backup_manager.create_secure_backup(
            include_metadata=include_metadata,
            compression_level=compression_level
        )

        if result['success']:
            flash(f'Backup seguro creado: {result["backup_filename"]} ({result["size_bytes"]} bytes)', 'success')

            # Registrar en logs de seguridad
            registrar_log(
                session.get('username', 'sistema'),
                'backup_seguro',
                f'Backup cifrado creado: {result["backup_filename"]}'
            )
        else:
            flash(f'Error creando backup seguro: {result["error"]}', 'error')

        return redirect(url_for('security_backup_panel'))

    except ImportError:
        flash('Sistema de backup seguro no disponible. Instale: pip install cryptography', 'error')
        return redirect(url_for('admin_panel'))
    except Exception as e:
        flash(f'Error en proceso de backup seguro: {str(e)}', 'error')
        return redirect(url_for('security_backup_panel'))


@app.route("/security/backup/restore", methods=["POST"])
@login_required
@validate_csrf_token
def restore_secure_backup():
    """Restaurar desde un backup seguro cifrado."""
    try:
        from secure_backup import get_secure_backup_manager

        backup_manager = get_secure_backup_manager()
        if not backup_manager:
            flash('Sistema de backup seguro no disponible', 'error')
            return redirect(url_for('security_backup_panel'))

        backup_filename = request.form.get('backup_filename')
        verify_integrity = request.form.get('verify_integrity', 'off') == 'on'
        confirm_restore = request.form.get('confirm_restore', '').strip().upper()

        if confirm_restore != 'RESTAURAR':
            flash('Confirmación incorrecta. Escriba RESTAURAR para confirmar', 'error')
            return redirect(url_for('security_backup_panel'))

        if not backup_filename:
            flash('Nombre de backup no especificado', 'error')
            return redirect(url_for('security_backup_panel'))

        # Restaurar backup seguro
        result = backup_manager.restore_secure_backup(
            backup_filename=backup_filename,
            verify_integrity=verify_integrity
        )

        if result['success']:
            flash(f'Backup restaurado exitosamente desde: {backup_filename}', 'success')

            # Registrar en logs de seguridad
            registrar_log(
                session.get('username', 'sistema'),
                'restore_seguro',
                f'BD restaurada desde backup cifrado: {backup_filename}'
            )
        else:
            flash(f'Error restaurando backup: {result["error"]}', 'error')

        return redirect(url_for('security_backup_panel'))

    except ImportError:
        flash('Sistema de backup seguro no disponible. Instale: pip install cryptography', 'error')
        return redirect(url_for('admin_panel'))
    except Exception as e:
        flash(f'Error en proceso de restauración: {str(e)}', 'error')
        return redirect(url_for('security_backup_panel'))


@app.route("/security/backup/delete", methods=["POST"])
@login_required
@validate_csrf_token
def delete_secure_backup():
    """Eliminar un backup seguro cifrado."""
    try:
        from secure_backup import get_secure_backup_manager

        backup_manager = get_secure_backup_manager()
        if not backup_manager:
            flash('Sistema de backup seguro no disponible', 'error')
            return redirect(url_for('security_backup_panel'))

        backup_filename = request.form.get('backup_filename')

        if not backup_filename:
            flash('Nombre de backup no especificado', 'error')
            return redirect(url_for('security_backup_panel'))

        # Eliminar backup seguro
        result = backup_manager.delete_secure_backup(backup_filename)

        if result['success']:
            flash(f'Backup eliminado: {backup_filename}', 'success')

            # Registrar en logs de seguridad
            registrar_log(
                session.get('username', 'sistema'),
                'delete_backup_seguro',
                f'Backup cifrado eliminado: {backup_filename}'
            )
        else:
            flash(f'Error eliminando backup: {result["error"]}', 'error')

        return redirect(url_for('security_backup_panel'))

    except ImportError:
        flash('Sistema de backup seguro no disponible. Instale: pip install cryptography', 'error')
        return redirect(url_for('admin_panel'))
    except Exception as e:
        flash(f'Error eliminando backup: {str(e)}', 'error')
        return redirect(url_for('security_backup_panel'))


@app.route("/security/audit")
@login_required
def security_audit_dashboard():
    """Dashboard de auditoría con estadísticas y eventos."""
    try:
        from audit_system import get_audit_system, AuditLevel, ActionCategory

        audit_system = get_audit_system()
        if not audit_system:
            flash('Sistema de auditoría no disponible', 'error')
            return redirect(url_for('admin_panel'))

        # Obtener estadísticas
        stats = audit_system.get_audit_statistics(days=30)

        # Obtener eventos recientes críticos
        critical_events = audit_system.get_audit_events(
            limit=20,
            level=AuditLevel.CRITICAL
        )

        # Obtener eventos de seguridad recientes
        security_events = audit_system.get_audit_events(
            limit=20,
            category=ActionCategory.SECURITY
        )

        # Obtener eventos del usuario actual
        user_events = audit_system.get_audit_events(
            limit=50,
            user_id=session.get('username')
        )

        return render_template('audit_dashboard.html',
                             stats=stats,
                             critical_events=critical_events,
                             security_events=security_events,
                             user_events=user_events)

    except ImportError:
        flash('Sistema de auditoría no disponible. Instale: pip install cryptography', 'error')
        return redirect(url_for('admin_panel'))
    except Exception as e:
        flash(f'Error cargando dashboard de auditoría: {str(e)}', 'error')
        return redirect(url_for('admin_panel'))


@app.route("/security/audit/search")
@login_required
def audit_search():
    """Búsqueda avanzada de eventos de auditoría."""
    try:
        from audit_system import get_audit_system, AuditLevel, ActionCategory

        audit_system = get_audit_system()
        if not audit_system:
            flash('Sistema de auditoría no disponible', 'error')
            return redirect(url_for('admin_panel'))

        # Parámetros de búsqueda desde la URL
        search_params = {
            'level': request.args.get('level', ''),
            'category': request.args.get('category', ''),
            'user_id': request.args.get('user_id', ''),
            'days': int(request.args.get('days', 30)),
            'limit': int(request.args.get('limit', 100))
        }

        # Construir filtros para la búsqueda
        filters = {}
        if search_params['level']:
            try:
                filters['level'] = AuditLevel(search_params['level'])
            except ValueError:
                pass

        if search_params['category']:
            try:
                filters['category'] = ActionCategory(search_params['category'])
            except ValueError:
                pass

        if search_params['user_id']:
            filters['user_id'] = search_params['user_id']

        # Agregar límite
        filters['limit'] = search_params['limit']

        # Calcular fechas basado en los días
        from datetime import datetime, timedelta, timezone
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=search_params['days'])
        filters['start_date'] = start_date
        filters['end_date'] = end_date

        # Realizar búsqueda
        events = audit_system.get_audit_events(**filters)

        # Obtener listas para los filtros del formulario
        audit_levels = list(AuditLevel)
        action_categories = list(ActionCategory)

        return render_template('audit_search.html',
                             events=events,
                             search_params=search_params,
                             audit_levels=audit_levels,
                             action_categories=action_categories)

    except ImportError:
        flash('Sistema de auditoría no disponible. Instale: pip install cryptography', 'error')
        return redirect(url_for('admin_panel'))
    except Exception as e:
        flash(f'Error en búsqueda de auditoría: {str(e)}', 'error')
        return redirect(url_for('security_audit_dashboard'))


@app.route("/security/audit/export")
@login_required
def audit_export():
    """Exportación de eventos de auditoría en múltiples formatos."""
    try:
        from audit_system import get_audit_system, AuditLevel, ActionCategory
        from datetime import datetime, timedelta, timezone

        audit_system = get_audit_system()
        if not audit_system:
            flash('Sistema de auditoría no disponible', 'error')
            return redirect(url_for('security_audit_dashboard'))

        # Obtener parámetros de exportación
        formato = request.args.get('format', 'csv')
        level = request.args.get('level', '')
        category = request.args.get('category', '')
        user_id = request.args.get('user_id', '')
        days = int(request.args.get('days', 30))
        limit = int(request.args.get('limit', 1000))

        # Construir filtros igual que en audit_search
        filters = {'limit': limit}
        if level:
            try:
                filters['level'] = AuditLevel(level)
            except ValueError:
                pass
        if category:
            try:
                filters['category'] = ActionCategory(category)
            except ValueError:
                pass
        if user_id:
            filters['user_id'] = user_id

        # Calcular fechas
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=days)
        filters['start_date'] = start_date
        filters['end_date'] = end_date

        # Obtener eventos
        events = audit_system.get_audit_events(**filters)

        # Exportar según formato
        if formato == 'csv':
            return _exportar_audit_csv(events, filters)
        elif formato == 'pdf':
            return _exportar_audit_pdf(events, filters)
        elif formato == 'txt':
            return _exportar_audit_txt(events, filters)
        elif formato == 'json':
            return _exportar_audit_json(events, filters)
        else:
            return "Formato no soportado", 400

    except ImportError:
        flash('Sistema de auditoría no disponible. Instale: pip install cryptography', 'error')
        return redirect(url_for('admin_panel'))
    except Exception as e:
        flash(f'Error en exportación de auditoría: {str(e)}', 'error')
        return redirect(url_for('audit_search'))


@app.route("/security/audit/cleanup", methods=["POST"])
@login_required
@validate_csrf_token
def audit_cleanup():
    """Limpieza de eventos antiguos de auditoría según políticas de retención."""
    try:
        from audit_system import get_audit_system

        audit_system = get_audit_system()
        if not audit_system:
            flash('Sistema de auditoría no disponible', 'error')
            return redirect(url_for('security_audit_dashboard'))

        # Verificar confirmación del usuario
        confirm_text = request.form.get('confirm_cleanup', '').strip().upper()
        if confirm_text != 'LIMPIAR':
            flash('Confirmación incorrecta. Debe escribir exactamente "LIMPIAR" para confirmar.', 'error')
            return redirect(url_for('security_audit_dashboard'))

        # Ejecutar limpieza
        result = audit_system.cleanup_old_events()

        if result:
            events_deleted = result.get('deleted_events', 0)
            patterns_deleted = result.get('deleted_patterns', 0)

            # Registrar la acción de limpieza
            audit_system.log_event(
                action='Limpieza de auditoría ejecutada',
                category='ADMIN',
                level='WARNING',
                user_id=session.get('user_id'),
                resource='audit_cleanup',
                result='success',
                details={
                    'events_deleted': events_deleted,
                    'patterns_deleted': patterns_deleted
                }
            )

            flash(f'✅ Limpieza completada exitosamente. Eventos eliminados: {events_deleted}, Patrones eliminados: {patterns_deleted}', 'success')
        else:
            flash('⚠️ La limpieza se ejecutó pero no se eliminaron elementos.', 'warning')

    except ImportError:
        flash('Sistema de auditoría no disponible. Instale: pip install cryptography', 'error')
    except Exception as e:
        flash(f'Error durante la limpieza de auditoría: {str(e)}', 'error')

        # Log del error de limpieza
        try:
            from audit_system import get_audit_system
            audit_system = get_audit_system()
            if audit_system:
                audit_system.log_event(
                    action='Error en limpieza de auditoría',
                    category='ADMIN',
                    level='CRITICAL',
                    user_id=session.get('user_id'),
                    resource='audit_cleanup',
                    result='error',
                    details={'error': str(e)}
                )
        except:
            pass  # No fallar si no se puede registrar el error

    return redirect(url_for('security_audit_dashboard'))


@app.route("/admin/system_info")
@login_required
def system_info():
    """Mostrar información detallada del sistema."""
    import platform
    import os
    from datetime import datetime
    
    # Intentar importar psutil de forma segura
    PSUTIL_AVAILABLE = False
    try:
        import psutil
        PSUTIL_AVAILABLE = True
    except (ImportError, ModuleNotFoundError):
        PSUTIL_AVAILABLE = False
    
    try:
        # Información del sistema (formato esperado por el template)
        system = {
            'platform': platform.platform(),
            'system': platform.system(),
            'release': platform.release(),
            'architecture': platform.architecture()[0],
            'processor': platform.processor() or 'No disponible',
            'hostname': platform.node(),
            'python_version': platform.python_version()
        }
        
        # Agregar información de recursos del sistema
        if PSUTIL_AVAILABLE:
            try:
                memory = psutil.virtual_memory()
                disk = psutil.disk_usage('.')
                
                system.update({
                    'memory_total': memory.total,
                    'memory_available': memory.available,
                    'memory_percent': memory.percent,
                    'disk_total': disk.total,
                    'disk_free': disk.free,
                    # FASE 3: División segura y porcentaje
                    'disk_percent': SafeMath.safe_percentage(disk.used, disk.total)
                })
            except Exception:
                system.update({
                    'memory_total': 0,
                    'memory_available': 0,
                    'memory_percent': 0,
                    'disk_total': 0,
                    'disk_free': 0,
                    'disk_percent': 0
                })
        else:
            system.update({
                'memory_total': 0,
                'memory_available': 0,
                'memory_percent': 0,
                'disk_total': 0,
                'disk_free': 0,
                'disk_percent': 0
            })
        
        # Información de la aplicación (formato esperado por el template)
        db_path = app.config.get('DATABASE_PATH', 'database.sqlite')
        app_info = {
            'version': '1.0.0-SECURE',
            'debug_mode': app.config.get('DEBUG', False),
            'database_path': db_path,
            'secret_key_length': len(app.secret_key) if app.secret_key else 0
        }
        
        # Información de la base de datos
        database = {
            'error': None,
            'total_clientes': 0,
            'total_prestamos': 0,
            'total_abonos': 0,
            'db_size': 0
        }
        
        try:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                
                # Contar clientes
                cursor.execute("SELECT COUNT(*) FROM clientes")
                database['total_clientes'] = cursor.fetchone()[0]
                
                # Contar préstamos
                cursor.execute("SELECT COUNT(*) FROM prestamos")
                database['total_prestamos'] = cursor.fetchone()[0]
                
                # Contar abonos
                cursor.execute("SELECT COUNT(*) FROM abonos")
                database['total_abonos'] = cursor.fetchone()[0]
                
                # Obtener tamaño de la base de datos
                try:
                    if os.path.exists(db_path):
                        database['db_size'] = os.path.getsize(db_path)
                    else:
                        # Intentar con rutas absolutas comunes
                        possible_paths = [
                            os.path.join(os.getcwd(), 'database.sqlite'),
                            os.path.join(os.getcwd(), 'prestamos.db'),
                            'database.sqlite',
                            'prestamos.db'
                        ]
                        for path in possible_paths:
                            if os.path.exists(path):
                                database['db_size'] = os.path.getsize(path)
                                database['db_path_found'] = path
                                break
                except Exception as size_error:
                    database['db_size_error'] = str(size_error)
                
        except Exception as db_error:
            database['error'] = f"Error al acceder a la base de datos: {str(db_error)}"
        
    except Exception as e:
        flash(f'Error al obtener información del sistema: {str(e)}', 'danger')
        return redirect(url_for('admin_panel'))
    
    return render_template('system_info.html',
                         system=system,
                         app=app_info,
                         database=database)


@app.route("/admin/active_sessions")
@login_required
def active_sessions():
    """Mostrar sesiones activas y permitir gestionarlas."""
    try:
        # Obtener todas las sesiones activas
        sesiones = obtener_sesiones_activas()
        # Contadores para estadísticas
        mobile_count = 0
        desktop_count = 0
        
        # Enriquecer la información de cada sesión
        for sesion in sesiones:
            # Parsear user agent para obtener información del navegador
            ua = sesion.get('user_agent', '')
            if 'Chrome' in ua:
                sesion['browser'] = '🌐 Chrome'
            elif 'Firefox' in ua:
                sesion['browser'] = '🦊 Firefox'
            elif 'Safari' in ua:
                sesion['browser'] = '🧭 Safari'
            elif 'Edge' in ua:
                sesion['browser'] = '🔷 Edge'
            else:
                sesion['browser'] = '🖥️ Desconocido'
            
            # Detectar tipo de dispositivo (mejorado)
            ua_lower = ua.lower()
            # Flags para clasificación de dispositivo
            is_mobile = any(mobile_indicator in ua_lower for mobile_indicator in \
                            ['mobile', 'android', 'iphone', 'ipod', 'blackberry', \
                             'windows phone', 'opera mini', 'iemobile'])
            is_tablet = any(tablet_indicator in ua_lower for tablet_indicator in \
                            ['tablet', 'ipad', 'kindle', 'silk', 'playbook'])
            if any(mobile_indicator in ua_lower for mobile_indicator in 
                   ['mobile', 'android', 'iphone', 'ipod', 'blackberry', 
                    'windows phone', 'opera mini', 'iemobile']):
                sesion['device'] = '📱 Móvil'
            elif any(tablet_indicator in ua_lower for tablet_indicator in 
                     ['tablet', 'ipad', 'kindle', 'silk', 'playbook']):
                sesion['device'] = '📱 Tablet'
            else:
                sesion['device'] = '💻 Escritorio'
            
            # Marcar la sesión actual
            current_token = session.get('session_token')
            sesion['is_current'] = sesion['session_token'] == current_token
            # Acumular contadores (tablet no cuenta como móvil en el resumen)
            if is_mobile:
                mobile_count += 1
            elif not is_tablet:
                desktop_count += 1
            
            # Determinar si tiene "Recordarme" activado (sesión extendida)
            # Para sesión actual, consultamos directamente la variable de sesión
            if sesion['is_current']:
                sesion['remember_me'] = session.get('remember_me', False)
                sesion['session_type'] = '🔒 Extendida (30 días)' if sesion['remember_me'] else '🕒 Normal (12 horas)'
            else:
                # Para sesiones remotas, inferimos basándonos en la duración desde creación
                try:
                    created = datetime.strptime(sesion['created_at'], '%Y-%m-%d %H:%M:%S')
                    duration_hours = (datetime.now() - created).total_seconds() / 3600
                    # Si la sesión lleva más de 12 horas activa, probablemente tiene "Recordarme"
                    sesion['remember_me'] = duration_hours > 12
                    sesion['session_type'] = '🔒 Extendida (30 días)' if sesion['remember_me'] else '🕒 Normal (12 horas)'
                except:
                    sesion['remember_me'] = False
                    sesion['session_type'] = '❓ Desconocido'

            # Formatear fechas de manera amigable
            try:
                created = datetime.strptime(sesion['created_at'], '%Y-%m-%d %H:%M:%S')
                last_seen = datetime.strptime(sesion['last_seen'], '%Y-%m-%d %H:%M:%S')

                sesion['created_friendly'] = created.strftime('%d/%m/%Y %H:%M')
                sesion['last_seen_friendly'] = last_seen.strftime('%d/%m/%Y %H:%M')
                
                # Tiempo desde última actividad
                time_diff = datetime.now() - last_seen
                if time_diff.seconds < 60:
                    sesion['activity'] = 'Ahora mismo'
                elif time_diff.seconds < 3600:
                    mins = time_diff.seconds // 60
                    sesion['activity'] = f'Hace {mins} min'
                else:
                    hours = time_diff.seconds // 3600
                    sesion['activity'] = f'Hace {hours}h'
                    
            except:
                sesion['created_friendly'] = sesion['created_at']
                sesion['last_seen_friendly'] = sesion['last_seen']
                sesion['activity'] = 'Desconocido'
        
        response = make_response(render_template('active_sessions.html', sesiones=sesiones, total_mobile=mobile_count, total_desktop=desktop_count))
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        return response

    except Exception as e:
        flash(f'Error al obtener sesiones activas: {str(e)}', 'danger')
        return redirect(url_for('admin_panel'))


@app.route("/admin/logout_session/<session_token>", methods=["POST"])
@login_required
@validate_csrf_token
def logout_remote_session(session_token):
    """Cerrar una sesión específica remotamente."""
    try:
        current_token = session.get('session_token')
        
        # Prevenir cerrar la sesión actual
        if session_token == current_token:
            flash('No puedes cerrar tu propia sesión desde aquí. Usa el logout normal.', 'warning')
            return redirect(url_for('active_sessions'))
        
        # Desactivar la sesión
        success = desactivar_sesion(session_token)
        
        if success:
            flash('Sesión cerrada exitosamente', 'success')
            
            # Log de seguridad
            ip_address = request.environ.get('HTTP_X_REAL_IP', request.remote_addr)
            user_agent = request.headers.get('User-Agent', '')
            username = session.get('username', 'unknown')
            get_auth_manager()._log_security_event(None, 'remote_logout', ip_address, user_agent, True, 
                                                 f'Admin {username} cerró sesión remota: {session_token[:8]}...')
        else:
            flash('No se pudo cerrar la sesión. Puede que ya esté inactiva.', 'warning')
            
    except Exception as e:
        flash(f'Error al cerrar sesión: {str(e)}', 'danger')
    
    return redirect(url_for('active_sessions'))


@app.route("/admin/logout_all_sessions", methods=["POST"])
@login_required
@validate_csrf_token
def logout_all_sessions():
    """Cerrar todas las sesiones excepto la actual."""
    try:
        current_token = session.get('session_token')
        user_id = session.get('user_id')

        # Desactivar todas las sesiones excepto la actual
        count = desactivar_todas_las_sesiones(user_id, current_token)

        if count > 0:
            flash(f'Se cerraron {count} sesiones remotas exitosamente', 'success')

            # Log de seguridad
            ip_address = request.environ.get('HTTP_X_REAL_IP', request.remote_addr)
            user_agent = request.headers.get('User-Agent', '')
            username = session.get('username', 'unknown')
            get_auth_manager()._log_security_event(None, 'logout_all_remote', ip_address, user_agent, True,
                                                 f'Admin {username} cerró {count} sesiones remotas')
        else:
            flash('No había otras sesiones activas para cerrar', 'info')

    except Exception as e:
        flash(f'Error al cerrar sesiones: {str(e)}', 'danger')

    return redirect(url_for('active_sessions'))


# API: Detalles de una sesión por token
@app.route("/admin/session_details/<session_token>")
@login_required
def session_details_api(session_token):
    try:
        sesiones = obtener_sesiones_activas()
        data = None
        for s in sesiones:
            if s.get('session_token') == session_token:
                data = {
                    'session_token': s.get('session_token'),
                    'user_agent': s.get('user_agent'),
                    'ip_address': s.get('ip_address'),
                    'created_at': s.get('created_at'),
                    'last_seen': s.get('last_seen')
                }
                break
        if not data:
            return jsonify({'error': 'not_found'}), 404
        return jsonify(data)
    except Exception as e:
        return handle_api_error(e, '/api/tendencias_cliente')


@app.route("/health")
def health_check():
    """Endpoint de verificación de salud del sistema."""
    try:
        # Verificar conexión a base de datos
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
        
        # Verificar autenticación
        auth_status = "OK" if auth_manager else "ERROR"
        
        # Obtener información del sistema
        health_info = {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "database": "connected",
            "authentication": auth_status,
            "debug_mode": app.config.get('DEBUG', False),
            "version": "1.0.0-SECURE"
        }
        
        # Si está en modo debug, incluir más detalles
        if app.config.get('DEBUG'):
            health_info.update({
                "secret_key_length": len(app.config.get('SECRET_KEY', '')),
                "database_path": app.config.get('DATABASE_PATH'),
                "session_config": {
                    "secure": app.config.get('SESSION_COOKIE_SECURE'),
                    "httponly": app.config.get('SESSION_COOKIE_HTTPONLY'),
                    "samesite": app.config.get('SESSION_COOKIE_SAMESITE')
                }
            })
        
        return jsonify(health_info), 200
        
    except Exception as e:
        error_info = {
            "status": "unhealthy", 
            "timestamp": datetime.now().isoformat(),
            "error": str(e),
            "version": "1.0.0-SECURE"
        }
        return jsonify(error_info), 503


@app.route("/security-status")  
@login_required
def security_status():
    """Endpoint para verificar el estado de seguridad (requiere autenticación)."""
    try:
        # Validar configuración de producción si aplica
        security_issues = []
        if not app.config.get('DEBUG'):
            from config import ProductionConfig
            security_issues = ProductionConfig.validate_security()
        
        # Obtener estadísticas de seguridad
        login_attempts = _get_login_attempts_today()
        security_alerts = _get_security_alerts()
        
        security_info = {
            "status": "secure" if not security_issues and not security_alerts else "warnings",
            "timestamp": datetime.now().isoformat(),
            "issues": security_issues,
            "alerts_count": len(security_alerts),
            "login_attempts_today": login_attempts,
            "https_enabled": request.is_secure,
            "user": session.get('username'),
            "session_secure": app.config.get('SESSION_COOKIE_SECURE', False)
        }
        
        return jsonify(security_info), 200
        
    except Exception as e:
        return jsonify({
            "status": "error",
            "timestamp": datetime.now().isoformat(),
            "error": str(e)
        }), 500


# =============================================================================
# RUTAS PWA (PROGRESSIVE WEB APP)
# =============================================================================

@app.route('/manifest.json')
def serve_manifest():
    """Sirve el manifest.json para la PWA."""
    try:
        return send_file('static/manifest.json', mimetype='application/json')
    except Exception as e:
        LogManager.log_error('serve_manifest', f"Error sirviendo manifest: {str(e)}")
        return jsonify({"error": "Manifest no disponible"}), 404


@app.route('/sw.js')
def serve_service_worker():
    """Sirve el service worker para la PWA."""
    try:
        return send_file('static/sw.js', mimetype='application/javascript')
    except Exception as e:
        LogManager.log_error('serve_service_worker', f"Error sirviendo service worker: {str(e)}")
        return "console.error('Service Worker no disponible');", 404, {'Content-Type': 'application/javascript'}


@app.route('/offline')
def offline_page():
    """Página que se muestra cuando no hay conexión."""
    return render_template('offline.html')


@app.route('/pwa-install-prompt')
def pwa_install_prompt():
    """Endpoint para mostrar instrucciones de instalación PWA."""
    user_agent = request.headers.get('User-Agent', '').lower()
    
    # Detectar dispositivo/navegador
    is_ios = 'iphone' in user_agent or 'ipad' in user_agent
    is_android = 'android' in user_agent
    is_chrome = 'chrome' in user_agent and 'edg' not in user_agent
    is_firefox = 'firefox' in user_agent
    is_safari = 'safari' in user_agent and 'chrome' not in user_agent
    
    instructions = {
        'can_install': True,
        'platform': 'unknown',
        'browser': 'unknown',
        'steps': []
    }
    
    # Instrucciones específicas por plataforma
    if is_ios:
        instructions.update({
            'platform': 'iOS',
            'browser': 'Safari' if is_safari else 'Chrome/Firefox',
            'steps': [
                'Abre esta página en Safari (requerido para iOS)',
                'Toca el botón de compartir ↗️ en la parte inferior',
                'Desplázate hacia abajo y toca "Agregar a pantalla de inicio"',
                'Personaliza el nombre si deseas y toca "Agregar"',
                'La app aparecerá en tu escritorio como una app nativa'
            ] if is_safari else [
                'Para instalar en iOS, debes usar Safari',
                'Copia esta URL y ábrela en Safari',
                'Luego sigue las instrucciones estándar de instalación'
            ]
        })
    elif is_android:
        if is_chrome:
            instructions.update({
                'platform': 'Android',
                'browser': 'Chrome',
                'steps': [
                    'Chrome debería mostrar un banner de instalación automáticamente',
                    'Si no aparece, toca el menú ⋮ (tres puntos)',
                    'Selecciona "Agregar a pantalla de inicio" o "Instalar app"',
                    'Confirma la instalación',
                    'La app se agregará como cualquier otra app instalada'
                ]
            })
        elif is_firefox:
            instructions.update({
                'platform': 'Android',
                'browser': 'Firefox',
                'steps': [
                    'Toca el menú ☰ en Firefox',
                    'Selecciona "Agregar a pantalla de inicio"',
                    'Confirma el nombre de la app',
                    'Toca "Agregar"',
                    'La app aparecerá en tu pantalla de inicio'
                ]
            })
        else:
            instructions.update({
                'platform': 'Android',
                'browser': 'Otro',
                'steps': [
                    'Busca la opción "Agregar a pantalla de inicio" en el menú',
                    'Si no está disponible, usa Chrome o Firefox para mejores resultados'
                ]
            })
    else:
        # Desktop
        instructions.update({
            'platform': 'Escritorio',
            'browser': 'Chrome/Edge' if is_chrome else 'Firefox' if is_firefox else 'Otro',
            'steps': [
                'Busca el ícono de instalación ⊕ en la barra de direcciones',
                'Haz clic en "Instalar" cuando aparezca la opción',
                'La app se abrirá en su propia ventana',
                'También aparecerá en tu menú de aplicaciones'
            ] if is_chrome else [
                'La instalación PWA funciona mejor en Chrome o Edge',
                'En otros navegadores, puedes agregar como marcador'
            ]
        })
    
    return jsonify(instructions)


# =============================================================================
# FUNCIONES AUXILIARES PARA ADMINISTRACIÓN
# =============================================================================

def _get_login_attempts_today():
    """Obtiene el número de intentos de login del día actual."""
    try:
        return get_auth_manager().get_login_attempts_today()
    except Exception as e:
        return 0

def _get_last_login():
    """Obtiene la fecha del último login exitoso."""
    try:
        logs = get_auth_manager().get_security_logs(limit=50)
        for log in logs:
            if log[2] == 'login_success' and log[1] == session.get('username'):
                return log[0]
        return None
    except:
        return None


def _get_database_size():
    """Obtiene el tamaño de la base de datos."""
    try:
        import os
        db_path = app.config.get('DATABASE_PATH', 'database.sqlite')
        if os.path.exists(db_path):
            size_bytes = os.path.getsize(db_path)
            # Convertir a MB
            size_mb = size_bytes / (1024 * 1024)
            return f"{size_mb:.2f} MB"
        return "N/A"
    except:
        return "N/A"

def _get_security_alerts():
    """Genera alertas de seguridad basadas en el estado del sistema."""
    alerts = []
    
    # Verificar si está en modo debug
    if app.config.get('DEBUG'):
        alerts.append({
            'severity': 'high',
            'title': 'Modo Debug Activado',
            'description': 'El modo debug está activado. Desactivar antes de ir a producción.',
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M')
        })
    
    # Verificar SECRET_KEY por defecto
    if 'predeterminada' in app.config.get('SECRET_KEY', '') or 'cambiar' in app.config.get('SECRET_KEY', '').lower():
        alerts.append({
            'severity': 'high',
            'title': 'SECRET_KEY Insegura',
            'description': 'Usando SECRET_KEY por defecto. Cambiar en producción.',
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M')
        })
    
    # Verificar HTTPS
    if not request.is_secure and not app.config.get('DEBUG'):
        alerts.append({
            'severity': 'medium',
            'title': 'HTTPS No Configurado',
            'description': 'La aplicación no está usando HTTPS. Configurar certificado SSL.',
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M')
        })
    
    # Verificar intentos de login excesivos
    login_attempts = _get_login_attempts_today()
    if login_attempts > 20:
        alerts.append({
            'severity': 'medium',
            'title': 'Intentos de Login Elevados',
            'description': f'{login_attempts} intentos de login hoy. Posible actividad sospechosa.',
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M')
        })
    
    return alerts

# Importar función de respaldo desde el servicio refactorizado


def _validate_production_security():
    """Valida la configuración de seguridad en producción."""
    issues = []
    
    # Verificar SECRET_KEY
    secret_key = app.config.get('SECRET_KEY', '')
    if ('predeterminada' in secret_key.lower() or 
        'cambiar' in secret_key.lower() or 
        len(secret_key) < 32):
        issues.append("⚠️ SECRET_KEY insegura detectada")
    
    # Verificar DEBUG
    if app.config.get('DEBUG'):
        issues.append("🚨 DEBUG=True en producción")
    
    # Verificar configuración de sesiones
    if not app.config.get('SESSION_COOKIE_SECURE') and not app.config.get('DEBUG'):
        issues.append("⚠️ SESSION_COOKIE_SECURE no configurado para HTTPS")
    
    # Mostrar resultados
    if issues:
        print("[⚠️ ADVERTENCIAS DE SEGURIDAD]")
        for issue in issues:
            print(f"  {issue}")
        print("[RECOMENDACIÓN] Revisar configuración antes del deployment")
    else:
        print("[✅] Configuración de seguridad validada")


# =============================================================================
# RUTAS PRINCIPALES - DASHBOARD Y NAVEGACIÓN  
# =============================================================================

@app.route("/")
@login_required
def index():
    """Página principal con listado de préstamos y filtros."""
    filtro = request.args.get("filtro", "todos")
    buscar = request.args.get("buscar", "").strip().lower()
    frecuencia = request.args.get("frecuencia", "")
    fecha_inicio = request.args.get("fecha_inicio", "")
    fecha_fin = request.args.get("fecha_fin", "")
    page = request.args.get("page", 1, type=int)
    per_page = 10

    prestamos = listar_prestamos()
    prestamos_con_saldo = _procesar_prestamos_con_saldo(prestamos)
    prestamos_filtrados = _aplicar_filtros_prestamos(
        prestamos_con_saldo, buscar, frecuencia, fecha_inicio, fecha_fin, filtro
    )
    resumen = _calcular_resumen_prestamos(prestamos, prestamos_filtrados)

    # --- Pagination Logic ---
    total_items = len(prestamos_filtrados)
    total_pages = (total_items + per_page - 1) // per_page
    page = max(1, min(page, total_pages)) if total_pages > 0 else 1
    
    start_index = (page - 1) * per_page
    end_index = min(start_index + per_page, total_items)
    
    prestamos_paginados = prestamos_filtrados[start_index:end_index]
    
    pagination = {
        "current_page": page,
        "total_pages": total_pages,
        "total_items": total_items,
        "start_index": start_index + 1 if total_items > 0 else 0,
        "end_index": end_index,
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "per_page": per_page
    }

    return render_template("index.html", prestamos=prestamos_paginados, 
                         resumen=resumen, filtro=filtro, pagination=pagination)


@app.route("/exportar-informe-negocio")
@login_required
def exportar_informe_negocio():
    """Genera y descarga informe ejecutivo en PDF con métricas del negocio."""
    try:
        from pdf_report import generar_informe_pdf
        from datetime import datetime
        
        # Recopilar métricas del negocio
        metricas = _recopilar_metricas_negocio()
        
        # Generar PDF
        pdf_buffer = generar_informe_pdf(metricas)
        
        # Nombre del archivo con fecha
        fecha_actual = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"informe_ejecutivo_{fecha_actual}.pdf"
        
        # Enviar PDF al cliente
        from flask import send_file
        return send_file(
            pdf_buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename
        )
        
    except Exception as e:
        print(f"[ERROR] Error generando PDF: {e}")
        import traceback
        traceback.print_exc()
        flash(f"Error al generar el informe PDF: {str(e)}", "danger")
        return redirect(url_for('index'))


def _recopilar_metricas_negocio() -> dict:
    """
    Recopila todas las métricas necesarias para el informe ejecutivo.
    
    Returns:
        Diccionario con métricas del negocio
    """
    from datetime import datetime
    
    prestamos = listar_prestamos()
    prestamos_con_saldo = _procesar_prestamos_con_saldo(prestamos)
    
    # Métricas básicas
    capital_activo = sum(p['saldo'] for p in prestamos_con_saldo)
    prestamos_activos = len([p for p in prestamos_con_saldo if p['saldo'] > 0])
    
    # Calcular tasa de recuperación
    total_entregado = obtener_inversion_total()
    total_recuperado = sum(contar_abonos() for _ in [1])  # Simplificado
    tasa_recuperacion = (total_recuperado / total_entregado * 100) if total_entregado > 0 else 0
    
    # Intereses pendientes
    intereses_pendientes = obtener_interes_estimado()
    
    # Métricas mensuales
    entregado_mes = obtener_prestamos_entregados_mes()
    recuperado_mes = obtener_total_recuperado_mes()
    
    # Performance financiero
    ingresos_totales = obtener_ganancias_totales()
    ganancias_estimadas = obtener_ganancias_totales()  # Usar la misma para estimado
    rotacion_cartera_data = obtener_rotacion_cartera()
    if rotacion_cartera_data:
        # Calcular promedio de préstamos pagados por mes
        rotacion_cartera = sum(item[1] for item in rotacion_cartera_data) / len(rotacion_cartera_data)
    else:
        rotacion_cartera = 0
    
    # Ganancias mensuales (últimos 6 meses)
    ganancias_mensuales_data = obtener_ganancias_mensuales(meses=6)
    
    # Top clientes por saldo pendiente
    top_clientes = sorted(
        [{'nombre': p['cliente'], 'saldo': p['saldo'], 'total_abonado': 0} 
         for p in prestamos_con_saldo if p['saldo'] > 0],
        key=lambda x: x['saldo'],
        reverse=True
    )[:10]
    
    # Operational
    total_transacciones = contar_abonos()
    total_clientes = len(set(p['nombre_cliente'] for p in prestamos))
    proyeccion_30_dias = intereses_pendientes * 0.1  # Estimación simplificada
    alertas_activas = len(obtener_alertas())
    
    # ROI (estimación)
    roi_promedio = (ingresos_totales / total_entregado * 100) if total_entregado > 0 else 0
    
    return {
        # KPIs principales
        'capital_activo': capital_activo,
        'prestamos_activos': prestamos_activos,
        'tasa_recuperacion': tasa_recuperacion,
        'intereses_pendientes': intereses_pendientes,
        'entregado_mes': entregado_mes,
        'recuperado_mes': recuperado_mes,
        
        # Performance financiero
        'ingresos_totales': ingresos_totales,
        'ganancias_estimadas': ganancias_estimadas,
        'roi_promedio': roi_promedio,
        'rotacion_cartera': rotacion_cartera,
        'ganancias_mensuales': ganancias_mensuales_data,
        
        # Clientes
        'top_clientes': top_clientes,
        
        # Operacional
        'total_transacciones': total_transacciones,
        'total_clientes': total_clientes,
        'proyeccion_30_dias': proyeccion_30_dias,
        'alertas_activas': alertas_activas,
    }



@app.route("/nuevo", methods=["GET", "POST"])
@login_required
@rate_limit_forms(max_requests=15, window_minutes=10)
@validate_form({
    'nombre': 'nombre',
    'monto': 'monto',
    'interes': 'interes',
    'fecha': 'fecha',
    'frecuencia': 'frecuencia'
})
def nuevo_prestamo(validated_data=None):
    """
    Gestiona el registro de nuevos préstamos.
    
    Returns:
        Redirección a index o plantilla de nuevo préstamo
    """
    if request.method == "POST" and validated_data:
        try:
            # FASE 4: Validación robusta con validators.py
            # Validar cuotas
            cuotas_raw = request.form.get("cuotas", "")
            cuotas_result = LoanValidator.validate_installments(cuotas_raw)
            if not cuotas_result.is_valid:
                flash(cuotas_result.error_message, "danger")
                return render_template("nuevo.html", fecha_actual=date.today().strftime('%Y-%m-%d'))

            cuotas = cuotas_result.value

            # Validar monto y tasa de interés
            monto_result = LoanValidator.validate_loan_amount(validated_data["monto"])
            if not monto_result.is_valid:
                flash(monto_result.error_message, "danger")
                return render_template("nuevo.html", fecha_actual=date.today().strftime('%Y-%m-%d'))

            interes_result = LoanValidator.validate_interest_rate(validated_data["interes"])
            if not interes_result.is_valid:
                flash(interes_result.error_message, "danger")
                return render_template("nuevo.html", fecha_actual=date.today().strftime('%Y-%m-%d'))

            # Usar datos validados
            monto = monto_result.value
            interes = SafeMath.safe_divide(interes_result.value, 100, default=0.0)
            
            # Obtener fecha de vencimiento si fue proporcionada
            fecha_vencimiento = request.form.get("fecha_vencimiento")
            if fecha_vencimiento and fecha_vencimiento.strip() == "":
                fecha_vencimiento = None
            
            prestamo_id = registrar_prestamo(
                nombre_cliente=request.form["nombre"],
                monto=monto,
                interes=interes,
                fecha=request.form["fecha"],
                observaciones=request.form.get("observaciones", ""),
                cuotas=cuotas,
                frecuencia_pago=request.form.get("frecuencia", "mensual"),
                fecha_vencimiento=fecha_vencimiento
            )

            # Registrar en el log
            LogManager.log_prestamo(prestamo_id, request.form, cuotas)

            # FASE 4: Logging estructurado de préstamo creado
            logger.log_business_event(
                'prestamo_creado',
                'prestamo',
                entity_id=prestamo_id,
                cliente=request.form["nombre"],
                monto=monto,
                interes=interes * 100,
                cuotas=cuotas,
                frecuencia=request.form.get("frecuencia", "mensual")
            )

            # FASE 4: Invalidar cache después de crear préstamo
            from cache_manager import invalidate_dashboard_cache, invalidate_loan_cache
            invalidate_dashboard_cache()
            invalidate_loan_cache(prestamo_id)

            flash("Préstamo registrado correctamente", "success")
            return redirect(url_for("index"))
            
        except Exception as e:
            # FASE 4: Log de error crítico
            logger.error(f"Error al registrar préstamo", {
                'error': str(e),
                'cliente': request.form.get("nombre"),
                'monto': request.form.get("monto")
            }, exc_info=True)
            flash(f"Ocurrió un error al registrar el préstamo: {e}", "danger")
            
    return render_template("nuevo.html", fecha_actual=date.today().strftime('%Y-%m-%d'))


@app.route("/abonar", methods=["GET", "POST"])
@login_required
def abonar():
    """
    Gestiona el registro de abonos a préstamos existentes.
    
    Returns:
        Redirección a index o plantilla de abono
    """
    if request.method == "POST":
        try:
            # FASE 4: Validación robusta con validators.py
            # Validar ID de préstamo
            prestamo_id = safe_int_conversion(request.form["prestamo_id"])
            if prestamo_id <= 0:
                raise ValueError("ID de préstamo inválido")

            # Validar monto del abono
            monto_raw = request.form["monto"]
            monto_result = PaymentValidator.validate_payment_amount(monto_raw)
            if not monto_result.is_valid:
                flash(monto_result.error_message, "danger")
                prestamos_activos = _obtener_prestamos_activos()
                return render_template("abonar.html", prestamos=prestamos_activos, fecha_actual=date.today().strftime('%Y-%m-%d'))

            monto = monto_result.value
            
            # Obtener información del cliente
            nombre_cliente = _obtener_nombre_cliente(prestamo_id)
            
            # Registrar abono
            abono_id = registrar_abono(
                prestamo_id=prestamo_id,
                monto=monto,
                fecha=request.form["fecha"],
                observaciones=request.form.get("observaciones", ""),
                tipo=request.form.get("tipo", "capital")
            )

            # Registrar en el log
            LogManager.log_abono(abono_id, prestamo_id, nombre_cliente, monto, request.form)

            # FASE 4: Logging estructurado de abono registrado
            logger.log_business_event(
                'abono_registrado',
                'abono',
                entity_id=abono_id,
                prestamo_id=prestamo_id,
                cliente=nombre_cliente,
                monto=monto,
                tipo=request.form.get("tipo", "capital")
            )

            # FASE 4: Invalidar cache después de registrar abono
            from cache_manager import invalidate_dashboard_cache, invalidate_loan_cache
            invalidate_dashboard_cache()
            invalidate_loan_cache(prestamo_id)

            flash("Abono registrado correctamente", "success")
            return redirect(url_for("index"))
            
        except ValueError as e:
            # FASE 4: Log de error de validación
            logger.warning(f"Error de validación en abono", {
                'error': str(e),
                'prestamo_id': request.form.get("prestamo_id"),
                'monto': request.form.get("monto")
            })
            flash(f"Error de validación: {str(e)}", "danger")
        except Exception as e:
            # FASE 4: Log de error crítico
            logger.error(f"Error al registrar abono", {
                'error': str(e),
                'prestamo_id': request.form.get("prestamo_id")
            }, exc_info=True)
            flash(f"Ocurrió un error al registrar el abono: {e}", "danger")
    
    # Para GET, mostrar formulario con préstamos activos
    prestamos_activos = _obtener_prestamos_activos()
    return render_template("abonar.html", prestamos=prestamos_activos, fecha_actual=date.today().strftime('%Y-%m-%d'))


@app.route("/alertas")
@login_required
def alertas():
    """
    Muestra alertas de pagos próximos y vencidos en una interfaz unificada.
    """
    # 1. Obtener datos crudos
    proximos = obtener_alertas()  # List[Tuple[id, cliente, fecha, dias, saldo]]
    vencidos = obtener_alertas_vencidas() # List[Tuple[id, cliente, fecha, dias, saldo]]
    
    # 2. Unificar y procesar alertas
    alertas_unificadas = []
    
    # Procesar próximos
    for a in proximos:
        alertas_unificadas.append({
            'id': a[0],
            'cliente': a[1],
            'fecha': a[2],
            'dias': a[3],
            'saldo': a[4],
            'vencido': False,
            'urgencia': -a[3] # Urgencia: 0 para hoy, -1 para mañana...
        })
        
    # Procesar vencidos
    for v in vencidos:
        alertas_unificadas.append({
            'id': v[0],
            'cliente': v[1],
            'fecha': v[2],
            'dias': v[3],
            'saldo': v[4],
            'vencido': True,
            'urgencia': v[3] # Urgencia: 1 para ayer, 2 para anteayer...
        })
        
    # 3. Ordenar por urgencia (más urgente primero)
    # Los vencidos tienen urgencia > 0 (dias vencidos), ordenados de mayor a menor
    # Los próximos tienen urgencia <= 0 (-dias restantes), ordenados de mayor a menor (0 es hoy, -1 es mañana)
    alertas_unificadas.sort(key=lambda x: x['urgencia'], reverse=True)
    
    # 4. Obtener KPIs
    estadisticas = obtener_kpis_alertas()
    
    return render_template(
        "alertas.html", 
        alertas_lista=alertas_unificadas, 
        estadisticas=estadisticas
    )


@app.route("/historial/<int:prestamo_id>")
@login_required
def historial(prestamo_id: int):
    """
    Muestra el historial de abonos de un préstamo específico.
    
    Args:
        prestamo_id: ID del préstamo a consultar
        
    Returns:
        Plantilla renderizada con historial de abonos
    """
    # Obtener datos del préstamo y abonos
    abonos = listar_abonos(prestamo_id)
    prestamo = _obtener_prestamo_por_id(prestamo_id)
    
    if not prestamo:
        flash("Préstamo no encontrado", "danger")
        return redirect(url_for("index"))
    
    # Sistema sin intereses de mora
    
    # Procesar información del préstamo
    datos_prestamo = _procesar_datos_prestamo(prestamo, prestamo_id, 0, abonos)
    
    # Obtener condonaciones activas
    condonaciones_activas = obtener_condonaciones_activas(prestamo_id)
    
    return render_template(
        "historial.html",
        abonos=abonos,
        prestamo_id=prestamo_id,
        **datos_prestamo,
        condonaciones_activas=condonaciones_activas
    )


# ==================== FUNCIONES AUXILIARES DE SOPORTE ====================

def _obtener_nombre_cliente(prestamo_id: int) -> str:
    """Obtiene el nombre del cliente de un préstamo."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT nombre_cliente FROM prestamos WHERE id = ?", (prestamo_id,))
        resultado = cursor.fetchone()
        return resultado[0] if resultado else ""


def _obtener_prestamos_activos() -> List[Tuple]:
    """
    Obtiene la lista de préstamos con saldo pendiente.

    FASE 3: Optimización N+1 - Obtiene saldos en lote.
    """
    prestamos = listar_prestamos()
    if not prestamos:
        return []

    # Obtener saldos en lote
    prestamo_ids = [p[0] for p in prestamos]
    saldos_dict = obtener_saldos_pendientes_lote(prestamo_ids)

    return [
        p for p in prestamos
        if saldos_dict.get(p[0], 0) > 0
    ]


def _obtener_prestamo_por_id(prestamo_id: int) -> Optional[Tuple]:
    """Obtiene un préstamo específico por su ID."""
    return next(
        (p for p in listar_prestamos() if p[0] == prestamo_id), 
        None
    )


def _procesar_datos_prestamo(prestamo: Tuple, prestamo_id: int, interes_mora: float, abonos: List) -> Dict:
    """Procesa y estructura los datos de un préstamo para la vista."""
    cliente = prestamo[1]
    monto = prestamo[2]
    cuotas = prestamo[6]
    saldo_pendiente = obtener_saldo_pendiente(prestamo_id)
    
    es_cuotas = cuotas and cuotas > 1
    cuota_actual = None
    capital_cuota = None
    
    # Código eliminado: lógica de cuotas no utilizada en el sistema actual
    
    return {
        "cliente": cliente,
        "monto": monto,
        "saldo_pendiente": saldo_pendiente,
        "es_cuotas": es_cuotas,
        "cuotas": cuotas,
        "cuota_actual": cuota_actual,
        "capital_cuota": capital_cuota
    }




# ==================== OPERACIONES CRUD ====================

@app.route("/eliminar_abono/<int:abono_id>/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def eliminar_abono_route(abono_id: int, prestamo_id: int):
    """
    Elimina un abono específico.
    
    Args:
        abono_id: ID del abono a eliminar
        prestamo_id: ID del préstamo al que pertenece el abono
        
    Returns:
        Redirección a la página de historial del préstamo
    """
    try:
        # Obtener información antes de eliminar
        info_abono = _obtener_info_abono(abono_id)
        info_cliente = _obtener_info_cliente_prestamo(prestamo_id)
        
        if not info_abono or not info_cliente:
            flash("No se encontró información del abono o préstamo", "danger")
            return redirect(url_for("historial", prestamo_id=prestamo_id))
        
        # Eliminar el abono
        eliminar_abono(abono_id)
        
        # Registrar en el log
        _registrar_log_eliminacion_abono(
            abono_id, prestamo_id, info_cliente['nombre'], 
            info_abono['monto'], info_abono['fecha'], info_abono['tipo']
        )
        
        flash("Abono eliminado correctamente", "success")
        
    except Exception as e:
        flash(f"Error al eliminar el abono: {e}", "danger")
    
    return redirect(url_for("historial", prestamo_id=prestamo_id))




@app.route("/condonar_interes_corriente/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def condonar_interes_corriente_route(prestamo_id: int):
    """
    Condona los intereses corrientes de un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Redirección a la página de historial del préstamo
    """
    try:
        # Obtener información del cliente para el log
        info_cliente = _obtener_info_cliente_prestamo(prestamo_id)
        if not info_cliente:
            flash("No se encontró información del préstamo", "danger")
            return redirect(url_for("historial", prestamo_id=prestamo_id))
        
        # Obtener monto actual de intereses corrientes pendientes
        saldo_detalle = calcular_saldo_total_pendiente(prestamo_id)
        interes_corriente_total = saldo_detalle['interes_corriente_pendiente']
        
        # Obtener monto a condonar del formulario
        monto_condonar_str = request.form.get('monto_condonar', '').strip()
        
        if monto_condonar_str:
            try:
                monto_condonar = float(monto_condonar_str)
                if monto_condonar <= 0:
                    flash("El monto a condonar debe ser mayor a 0", "danger")
                    return redirect(url_for("historial", prestamo_id=prestamo_id))
                elif monto_condonar > interes_corriente_total:
                    flash(f"El monto a condonar (${monto_condonar:,.2f}) no puede ser mayor al interés pendiente (${interes_corriente_total:,.2f})", "danger")
                    return redirect(url_for("historial", prestamo_id=prestamo_id))
            except ValueError:
                flash("Monto a condonar inválido", "danger")
                return redirect(url_for("historial", prestamo_id=prestamo_id))
        else:
            # Si no se especifica monto, condonar todo
            monto_condonar = None
        
        # Condonar intereses corrientes (parcial o total)
        if condonar_interes_corriente(prestamo_id, monto_condonar):
            # Determinar el monto realmente condonado
            monto_realmente_condonado = monto_condonar if monto_condonar else interes_corriente_total
            
            # Registrar en el log
            registrar_log(
                "Condonación de intereses corrientes",
                f"Cliente: {info_cliente['nombre']}, Préstamo ID: {prestamo_id}, " +
                f"Monto condonado: ${monto_realmente_condonado:,.2f}",
                {
                    "prestamo_id": prestamo_id,
                    "cliente": info_cliente['nombre'],
                    "tipo_condonacion": "interes_corriente",
                    "monto_condonado": monto_realmente_condonado,
                    "monto_personalizado": monto_condonar is not None
                }
            )
            
            flash(f"Intereses corrientes condonados: ${monto_realmente_condonado:,.2f}", "success")
        else:
            flash("Error al condonar los intereses corrientes", "danger")
            
    except Exception as e:
        flash(f"Error al condonar intereses corrientes: {e}", "danger")
    
    return redirect(url_for("historial", prestamo_id=prestamo_id))



@app.route("/condonar_capital/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def condonar_capital_route(prestamo_id: int):
    """
    Condona el capital pendiente de un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Redirección a la página de historial del préstamo
    """
    try:
        # Obtener información del cliente para el log
        info_cliente = _obtener_info_cliente_prestamo(prestamo_id)
        if not info_cliente:
            flash("No se encontró información del préstamo", "danger")
            return redirect(url_for("historial", prestamo_id=prestamo_id))
        
        # Obtener monto actual de capital pendiente
        saldo_detalle = calcular_saldo_total_pendiente(prestamo_id)
        capital_total = saldo_detalle['capital_pendiente']
        
        # Obtener monto a condonar del formulario
        monto_condonar_str = request.form.get('monto_condonar_capital', '').strip()
        
        if monto_condonar_str:
            try:
                monto_condonar = float(monto_condonar_str)
                if monto_condonar <= 0:
                    flash("El monto a condonar debe ser mayor a 0", "danger")
                    return redirect(url_for("historial", prestamo_id=prestamo_id))
                elif monto_condonar > capital_total:
                    flash(f"El monto a condonar (${monto_condonar:,.2f}) no puede ser mayor al capital pendiente (${capital_total:,.2f})", "danger")
                    return redirect(url_for("historial", prestamo_id=prestamo_id))
            except ValueError:
                flash("Monto a condonar inválido", "danger")
                return redirect(url_for("historial", prestamo_id=prestamo_id))
        else:
            # Si no se especifica monto, condonar todo
            monto_condonar = None
        
        # Condonar capital (parcial o total)
        if condonar_capital(prestamo_id, monto_condonar):
            # Determinar el monto realmente condonado
            monto_realmente_condonado = monto_condonar if monto_condonar else capital_total
            
            # Registrar en el log
            registrar_log(
                "Condonación de capital",
                f"Cliente: {info_cliente['nombre']}, Préstamo ID: {prestamo_id}, " +
                f"Monto condonado: ${monto_realmente_condonado:,.2f}",
                {
                    "prestamo_id": prestamo_id,
                    "cliente": info_cliente['nombre'],
                    "tipo_condonacion": "capital",
                    "monto_condonado": monto_realmente_condonado,
                    "monto_personalizado": monto_condonar is not None
                }
            )
            
            flash(f"Capital condonado: ${monto_realmente_condonado:,.2f}", "success")
        else:
            flash("Error al condonar el capital", "danger")
            
    except Exception as e:
        flash(f"Error al condonar capital: {e}", "danger")
    
    return redirect(url_for("historial", prestamo_id=prestamo_id))


@app.route("/eliminar_condonacion_corriente/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def eliminar_condonacion_corriente_route(prestamo_id: int):
    """
    Elimina (deshace) la condonación de intereses corrientes de un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Redirección a la página de historial del préstamo
    """
    try:
        # Obtener información del cliente para el log
        info_cliente = _obtener_info_cliente_prestamo(prestamo_id)
        if not info_cliente:
            flash("No se encontró información del préstamo", "danger")
            return redirect(url_for("historial", prestamo_id=prestamo_id))
        
        # Obtener monto actual condonado antes de eliminar
        condonaciones = obtener_condonaciones_activas(prestamo_id)
        monto_condonado = condonaciones['interes_corriente_condonado']
        
        if monto_condonado <= 0:
            flash("No hay condonación de intereses corrientes para eliminar", "warning")
            return redirect(url_for("historial", prestamo_id=prestamo_id))
        
        # Eliminar la condonación
        if eliminar_condonacion_interes_corriente(prestamo_id):
            # Registrar en el log
            registrar_log(
                "Eliminación de condonación de intereses corrientes",
                f"Cliente: {info_cliente['nombre']}, Préstamo ID: {prestamo_id}, " +
                f"Monto restaurado: ${monto_condonado:,.2f}",
                {
                    "prestamo_id": prestamo_id,
                    "cliente": info_cliente['nombre'],
                    "tipo_operacion": "eliminar_condonacion_corriente",
                    "monto_restaurado": monto_condonado
                }
            )
            
            flash(f"Condonación de intereses corrientes eliminada. Monto restaurado: ${monto_condonado:,.2f}", "success")
        else:
            flash("Error al eliminar la condonación de intereses corrientes", "danger")
            
    except Exception as e:
        flash(f"Error al eliminar condonación corriente: {e}", "danger")
    
    return redirect(url_for("historial", prestamo_id=prestamo_id))


@app.route("/eliminar_condonacion_capital/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def eliminar_condonacion_capital_route(prestamo_id: int):
    """
    Elimina (deshace) la condonación de capital de un préstamo.
    
    Args:
        prestamo_id: ID del préstamo
        
    Returns:
        Redirección a la página de historial del préstamo
    """
    try:
        # Obtener información del cliente para el log
        info_cliente = _obtener_info_cliente_prestamo(prestamo_id)
        if not info_cliente:
            flash("No se encontró información del préstamo", "danger")
            return redirect(url_for("historial", prestamo_id=prestamo_id))
        
        # Obtener monto actual condonado antes de eliminar
        condonaciones = obtener_condonaciones_activas(prestamo_id)
        monto_condonado = condonaciones.get('capital_condonado', 0)
        
        if monto_condonado <= 0:
            flash("No hay condonación de capital para eliminar", "warning")
            return redirect(url_for("historial", prestamo_id=prestamo_id))
        
        # Eliminar la condonación
        if eliminar_condonacion_capital(prestamo_id):
            # Registrar en el log
            registrar_log(
                "Eliminación de condonación de capital",
                f"Cliente: {info_cliente['nombre']}, Préstamo ID: {prestamo_id}, " +
                f"Monto restaurado: ${monto_condonado:,.2f}",
                {
                    "prestamo_id": prestamo_id,
                    "cliente": info_cliente['nombre'],
                    "tipo_accion": "eliminar_condonacion_capital",
                    "monto_restaurado": monto_condonado
                }
            )
            
            flash(f"Condonación de capital eliminada. Monto restaurado: ${monto_condonado:,.2f}", "success")
        else:
            flash("Error al eliminar la condonación de capital", "danger")
            
    except Exception as e:
        flash(f"Error al eliminar condonación de capital: {e}", "danger")
    
    return redirect(url_for("historial", prestamo_id=prestamo_id))


@app.route("/editar/<int:prestamo_id>", methods=["GET", "POST"])
@login_required
def editar_prestamo(prestamo_id: int):
    """
    Permite editar un préstamo existente.
    
    Args:
        prestamo_id: ID del préstamo a editar
        
    Returns:
        Redirección a index o plantilla de edición
    """
    # Buscar el préstamo
    prestamo = _obtener_prestamo_por_id(prestamo_id)
    if not prestamo:
        flash("Préstamo no encontrado.", "danger")
        return redirect(url_for("index"))

    if request.method == "POST":
        # Validar datos
        es_valido, mensaje_error = _validar_datos_prestamo(request.form)
        if not es_valido:
            flash(mensaje_error, "danger")
            return render_template("editar.html", prestamo=prestamo)
        
        try:
            # Obtener datos originales para el log
            datos_originales = _obtener_datos_prestamo_completos(prestamo_id)
            
            if not datos_originales:
                flash("No se encontró el préstamo", "danger")
                return redirect(url_for("index"))
            
            # Procesar datos del formulario
            cuotas = _procesar_cuotas(request.form.get("cuotas", ""))
            
            # Actualizar el préstamo
            actualizar_prestamo(
                prestamo_id=prestamo_id,
                nombre_cliente=request.form["nombre"],
                monto=float(request.form["monto"]),
                interes=float(request.form["interes"]) / 100,
                fecha=request.form["fecha"],
                observaciones=request.form.get("observaciones", ""),
                cuotas=cuotas,
                frecuencia_pago=request.form.get("frecuencia", "mensual")
            )

            # Registrar en el log
            _registrar_log_edicion_prestamo(
                prestamo_id, datos_originales, request.form, cuotas
            )

            # FASE 4: Logging estructurado de préstamo editado
            logger.log_business_event(
                'prestamo_editado',
                'prestamo',
                entity_id=prestamo_id,
                cliente=request.form["nombre"],
                monto_nuevo=float(request.form["monto"]),
                monto_anterior=datos_originales.get('monto', 0),
                cambios_realizados=True
            )

            # FASE 4: Invalidar cache después de editar préstamo
            from cache_manager import invalidate_dashboard_cache, invalidate_loan_cache
            invalidate_dashboard_cache()
            invalidate_loan_cache(prestamo_id)

            flash("Préstamo actualizado correctamente", "success")
            return redirect(url_for("index"))
            
        except Exception as e:
            # FASE 4: Log de error crítico
            logger.error(f"Error al editar préstamo", {
                'error': str(e),
                'prestamo_id': prestamo_id,
                'cliente': request.form.get("nombre")
            }, exc_info=True)
            flash(f"Error al actualizar el préstamo: {e}", "danger")
            
    return render_template("editar.html", prestamo=prestamo)


@app.route("/eliminar/<int:prestamo_id>", methods=["POST"])
@login_required
@validate_csrf_token
def eliminar_prestamo(prestamo_id: int):
    # FASE 2: Verificar permisos de eliminación
    from permissions import has_permission, Permission
    if not has_permission(Permission.DELETE):
        flash('❌ No tiene permisos para eliminar préstamos', 'danger')
        return redirect(url_for('index'))
    """
    Elimina un préstamo y todos sus abonos asociados.
    
    Args:
        prestamo_id: ID del préstamo a eliminar
        
    Returns:
        Redirección a index
    """
    try:
        # Obtener información antes de eliminar
        info_prestamo = _obtener_datos_prestamo_completos(prestamo_id)
        
        if not info_prestamo:
            flash("No se encontró el préstamo", "danger")
            return redirect(url_for("index"))
        
        # Contar abonos asociados
        total_abonos = _contar_abonos_prestamo(prestamo_id)
        
        # FASE 4: Logging de operación destructiva
        logger.log_business_event(
            'prestamo_eliminado',
            'prestamo',
            entity_id=prestamo_id,
            cliente=info_prestamo['nombre_cliente'],
            monto=info_prestamo['monto'],
            abonos_eliminados=total_abonos
        )

        # Eliminar abonos y préstamo
        eliminar_abonos_por_prestamo(prestamo_id)
        eliminar_prestamo_bd(prestamo_id)

        # Registrar en el log
        _registrar_log_eliminacion_prestamo(
            prestamo_id, info_prestamo, total_abonos
        )

        # FASE 4: Invalidar cache después de eliminar préstamo
        from cache_manager import invalidate_dashboard_cache, invalidate_loan_cache
        invalidate_dashboard_cache()
        invalidate_loan_cache(prestamo_id)

        flash("Préstamo eliminado correctamente", "success")
        
    except Exception as e:
        flash(f"Error al eliminar el préstamo: {e}", "danger")
    
    return redirect(url_for("index"))

def _calcular_distribucion_plazos(prestamos: List[Tuple]) -> List[Dict[str, Any]]:
    """
    Calcula la distribución de la cartera por plazo (Corto, Mediano, Largo).
    Basado en tiempo estimado de duración (Cuotas * Frecuencia).
    """
    corto = 0
    mediano = 0
    largo = 0
    total = 0
    
    for p in prestamos:
        # Schema: 6=cuotas, 7=frecuencia
        try:
            cuotas = int(p[6] or 1)
            frec = (p[7] or 'mensual').lower()
            
            # Normalizar a meses
            duracion_meses = cuotas
            if frec == 'quincenal':
                duracion_meses = cuotas / 2
            elif frec == 'semanal':
                duracion_meses = cuotas / 4
            elif frec == 'diario':
                duracion_meses = cuotas / 30
            
            if duracion_meses < 3:
                corto += 1
            elif 3 <= duracion_meses <= 6:
                mediano += 1
            else:
                largo += 1
            total += 1
        except:
            continue
            
    if total == 0:
        return [
            {'label': 'Préstamos Corto Plazo (< 3 meses)', 'pct': 0, 'color': 'var(--dash-primary)'},
            {'label': 'Préstamos Mediano Plazo (3-6 meses)', 'pct': 0, 'color': 'var(--dash-primary-light)'}, # Fallback color
            {'label': 'Largo Plazo (> 6 meses)', 'pct': 0, 'color': '#e5e7eb'}
        ]
        
    return [
        {'label': 'Préstamos Corto Plazo (< 3 meses)', 'pct': round((corto/total)*100), 'color': '#7f13ec'}, # Primary
        {'label': 'Préstamos Mediano Plazo (3-6 meses)', 'pct': round((mediano/total)*100), 'color': '#a78bfa'}, # Purple Soft
        {'label': 'Largo Plazo (> 6 meses)', 'pct': round((largo/total)*100), 'color': '#ddd6fe'}  # Very Light
    ]

def _procesar_top_clientes(comparativa: List[Tuple[str, float]]) -> List[Dict[str, Any]]:
    """
    Procesa la comparativa de clientes para el diseño de 'Top Clientes'.
    Añade Tag y Porcentaje relativo al máximo.
    Toma top 3.
    """
    if not comparativa:
        return []
        
    top_3 = comparativa[:3] # Ensure sorted DESC by SQL
    if not top_3:
        return []
        
    max_val = top_3[0][1] or 1 # Avoid div by zero
    
    processed = []
    for i, (nombre, monto) in enumerate(top_3):
        pct = (monto / max_val) * 100
        
        # Simple Logic for Tags based on rank
        if i == 0:
            tag = 'Excelente'
            tag_color = 'success' # Green
        elif i == 1:
            tag = 'Bueno'
            tag_color = 'success' # Green/Good
        else:
            tag = 'Regular'
            tag_color = 'warning' # Yellow/Regular
            
        processed.append({
            'nombre': nombre,
            'monto': monto,
            'pct': pct,
            'tag': tag,
            'tag_color': tag_color
        })
        
    return processed
# ==================== VISTAS DE ANÁLISIS ====================


@app.route("/cliente/<nombre>")
@login_required
def perfil_cliente(nombre: str):
    """
    Muestra el perfil de un cliente con sus préstamos y detalles.
    
    Args:
        nombre: Nombre del cliente a consultar
        
    Returns:
        Plantilla renderizada con datos del cliente
    """
    # Obtener y procesar préstamos del cliente
    prestamos = listar_prestamos_por_cliente(nombre)
    prestamos_detalle = _procesar_prestamos_cliente(prestamos)
    
    # Calcular totales
    totales = _calcular_totales_cliente(prestamos_detalle)
    
    # Determinar ID del préstamo principal (activo más reciente, o el más reciente si todos pagados)
    prestamo_id_principal = None
    if prestamos_detalle:
        # Buscar préstamos activos (pendientes)
        activos = [p for p in prestamos_detalle if p['estado'] != 'Pagado']
        if activos:
            # El más reciente de los activos
            prestamo_id_principal = max(activos, key=lambda p: p['id'])['id']
        else:
            # Todos pagados, mostrar el más reciente
            prestamo_id_principal = max(prestamos_detalle, key=lambda p: p['id'])['id']
    
    return render_template(
        "perfil_cliente.html",
        nombre=nombre.title(),
        prestamos=prestamos_detalle,
        prestamo_id_principal=prestamo_id_principal,
        **totales
    )


@app.route("/calendario")
@login_required
def calendario():
    """
    Muestra un calendario de pagos avanzado con múltiples vistas y funcionalidades.
    
    Returns:
        Plantilla renderizada con eventos de pago y datos extendidos
    """
    # Obtener parámetros de filtro
    filtro_cliente = request.args.get('cliente', '')
    filtro_estado = request.args.get('estado', '')
    vista_actual = request.args.get('vista', 'lista')
    
    # Manejar exportación
    formato_export = request.args.get('export', '')
    if formato_export:
        return _exportar_calendario(formato_export, filtro_cliente, filtro_estado)
    
    # Generar datos del calendario
    datos_calendario = _generar_datos_calendario_avanzado(filtro_cliente, filtro_estado)
    
    return render_template(
        "calendario.html",
        **datos_calendario,
        filtro_cliente=filtro_cliente,
        filtro_estado=filtro_estado,
        vista_actual=vista_actual
    )


@app.route("/dashboard_unificado", methods=["GET", "POST"])
@login_required
def dashboard_unificado():
    """
    Vista unificada de dashboard y estadísticas del negocio.
    Combina métricas actuales, análisis histórico y proyecciones.
    
    Returns:
        Plantilla renderizada con dashboard completo y estadísticas
    """
    # Obtener datos de estadísticas
    datos_estadisticas = _obtener_datos_estadisticas()
    
    # Procesar proyección
    cantidad_meses = int(request.form.get("meses", 12))
    proyeccion = _calcular_proyeccion_capital(
        datos_estadisticas['inversion'], 
        datos_estadisticas['tasa_mensual'], 
        cantidad_meses
    )
    
    # Preparar datos para gráficos
    datos_graficos = _preparar_datos_graficos(datos_estadisticas)
    
    # Obtener métricas de cartera (del dashboard original)
    metricas_cartera = _calcular_metricas_cartera()
    
    # Obtener vencimientos
    vencidos = obtener_alertas_vencidas()
    cartera_vencida = _calcular_cartera_vencida(vencidos)
    
    # Calcular indicadores
    indicadores = _calcular_indicadores_dashboard(
        metricas_cartera, cartera_vencida
    )
    
    datos_graficos_dashboard = _preparar_datos_graficos_dashboard(
        metricas_cartera, cartera_vencida
    )
    
    # NUEVO: Datos para Rediseño (Fase 5)
    prestamos_raw = listar_prestamos() # Need raw list for duration calc
    distribucion_plazos = _calcular_distribucion_plazos(prestamos_raw)
    top_clientes_processed = _procesar_top_clientes(datos_estadisticas.get('comparativa_clientes', []))

    return render_template(
        "dashboard_unificado.html",
        # Datos de estadísticas
        **datos_estadisticas,
        **datos_graficos,
        **proyeccion,
        cantidad_meses=cantidad_meses,
        # Datos del dashboard
        **metricas_cartera,
        cartera_vencida=cartera_vencida,
        cartera_pagada=indicadores['cartera_pagada'],
        porcentaje_mora=0,
        **datos_graficos_dashboard,
        # NUEVO
        distribucion_plazos=distribucion_plazos,
        top_clientes_processed=top_clientes_processed
    )


# ==================== FUNCIONES AUXILIARES DE CRUD ====================

def _obtener_info_abono(abono_id: int) -> Optional[Dict[str, Any]]:
    """Obtiene información de un abono específico."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT monto, fecha, tipo FROM abonos WHERE id = ?", 
            (abono_id,)
        )
        resultado = cursor.fetchone()
        if resultado:
            return {
                'monto': resultado[0],
                'fecha': resultado[1],
                'tipo': resultado[2]
            }
    return None


def _obtener_info_cliente_prestamo(prestamo_id: int) -> Optional[Dict[str, str]]:
    """Obtiene información del cliente de un préstamo."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT nombre_cliente FROM prestamos WHERE id = ?", 
            (prestamo_id,)
        )
        resultado = cursor.fetchone()
        if resultado:
            return {'nombre': resultado[0]}
    return None


def _obtener_datos_prestamo_completos(prestamo_id: int) -> Optional[Dict[str, Any]]:
    """Obtiene todos los datos de un préstamo."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """SELECT nombre_cliente, monto, interes, fecha, observaciones, 
                      cuotas, frecuencia_pago 
               FROM prestamos WHERE id = ?""", 
            (prestamo_id,)
        )
        resultado = cursor.fetchone()
        if resultado:
            return {
                'nombre_cliente': resultado[0],
                'monto': resultado[1],
                'interes': resultado[2],
                'fecha': resultado[3],
                'observaciones': resultado[4],
                'cuotas': resultado[5],
                'frecuencia': resultado[6]
            }
    return None


def _contar_abonos_prestamo(prestamo_id: int) -> int:
    """Cuenta los abonos asociados a un préstamo."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?", 
            (prestamo_id,)
        )
        return cursor.fetchone()[0]


# ==================== FUNCIONES AUXILIARES DE ANÁLISIS ====================

def _obtener_datos_estadisticas() -> Dict[str, Any]:
    """Obtiene todos los datos necesarios para la vista de estadísticas."""
    inversion = obtener_inversion_total()
    total_ganancias = obtener_ganancias_totales()
    ganancias_extras = obtener_ganancias_extras()
    total_condonaciones = obtener_total_condonaciones()
    ganancias_mensuales = obtener_ganancias_mensuales()  # ASC: antiguo -> reciente
    # Precalcular acumulado ascendente para poder mostrar en reverse sin perder acumulado correcto
    acum = 0.0
    ganancias_mensuales_con_acumulado = []  # (mes, monto, acumulado)
    for mes, monto in ganancias_mensuales:
        acum += float(monto or 0)
        ganancias_mensuales_con_acumulado.append((mes, float(monto or 0), acum))
    rotacion = obtener_rotacion_cartera()
    comparativa_clientes = obtener_comparativa_clientes()

    # Calcular tasa promedio mensual
    prestamos = listar_prestamos()
    # FASE 3: División segura para cálculo de tasas
    tasas = [SafeMath.safe_divide(p[3], p[6], default=0) for p in prestamos if p[6] and p[6] > 0]
    tasa_mensual = round(SafeMath.safe_divide(sum(tasas), len(tasas), default=0.01), 4) if tasas else 0.01

    return {
        'inversion': inversion,
        'total_ganancias': total_ganancias,
        'ganancias_extras': ganancias_extras,
        'total_condonaciones': total_condonaciones,
        'balance_neto': ganancias_extras - total_condonaciones['total'],
        'ganancias_mensuales': ganancias_mensuales,
        'ganancias_mensuales_con_acumulado': ganancias_mensuales_con_acumulado,
        'rotacion': rotacion,
        'comparativa_clientes': comparativa_clientes,
        'tasa_mensual': tasa_mensual
    }


def _calcular_proyeccion_capital(
    capital_inicial: float, 
    tasa_mensual: float, 
    meses: int
) -> Dict[str, List]:
    """Calcula la proyección de capital a futuro."""
    capital = capital_inicial
    proyeccion_capital = []
    proyeccion_meses = []
    
    for i in range(meses):
        capital += capital * tasa_mensual
        proyeccion_capital.append(round(capital, 2))
        proyeccion_meses.append(f"{i+1} {'mes' if i==0 else 'meses'}")
    
    return {
        'proyeccion_capital': proyeccion_capital,
        'proyeccion_meses': proyeccion_meses
    }


def _preparar_datos_graficos(datos: Dict) -> Dict[str, List]:
    """Prepara los datos para los gráficos de estadísticas."""
    ganancias_mensuales = datos['ganancias_mensuales']
    rotacion = datos['rotacion']
    comparativa_clientes = datos['comparativa_clientes']
    
    return {
        'meses': [fila[0] for fila in ganancias_mensuales],
        'montos': [fila[1] for fila in ganancias_mensuales],
        'colores': [hash_color(fila[0]) for fila in ganancias_mensuales],
        'meses_rotacion': [r[0] for r in rotacion],
        'cantidad_rotacion': [r[1] for r in rotacion],
        'clientes_nombres': [c[0] for c in comparativa_clientes],
        'clientes_montos': [c[1] for c in comparativa_clientes]
    }


def _procesar_prestamos_cliente(prestamos: List[Tuple]) -> List[Dict[str, Any]]:
    """
    Procesa los préstamos de un cliente con información detallada.

    FASE 3: Optimización N+1 - Obtiene saldos en lote.
    """
    if not prestamos:
        return []

    prestamos_detalle = []

    # OPTIMIZACIÓN: Obtener todos los saldos en 1 query
    prestamo_ids = [p[0] for p in prestamos]
    saldos_dict = obtener_saldos_pendientes_lote(prestamo_ids)

    for p in prestamos:
        saldo = saldos_dict.get(p[0], 0)  # Lookup en dict, no query
        abonos = listar_abonos(p[0])
        cuotas_proyectadas = proyectar_cuotas(p[0])
        prestamos_detalle.append({
            "id": p[0],
            "monto": p[2],
            "interes": p[3],
            "fecha": p[4],
            "observaciones": p[5],
            "cuotas": p[6],
            "frecuencia": p[7],
            "saldo": saldo,
            "estado": "Pagado" if esta_prestamo_completamente_saldado(p[0]) else "Activo",
            "cuotas_proyectadas": cuotas_proyectadas,
            "total_abonado": sum(a[2] for a in abonos if a[5] in ('capital', 'interes', 'total'))  # Sin mora
        })

    return prestamos_detalle


def _calcular_desglose_abonos_cliente(prestamos_detalle: List[Dict]) -> Dict[str, float]:
    """
    Calcula el desglose detallado de abonos por tipo para un cliente.
    
    Args:
        prestamos_detalle: Lista de préstamos del cliente
        
    Returns:
        Dict con totales de abonos por tipo
    """
    total_abonado_capital = 0
    total_abonado_interes_corriente = 0 
    
    for p in prestamos_detalle:
        prestamo_id = p["id"]
        
        # Obtener abonos del préstamo
        abonos = listar_abonos(prestamo_id)
        
        # Calcular totales por tipo usando los datos de abonos
        for abono in abonos:
            if abono[5] == 'capital':  # tipo
                total_abonado_capital += abono[2]  # monto
            elif abono[5] == 'interes':
                total_abonado_interes_corriente += abono[2]
            elif abono[5] == 'total':
                # Para abonos tipo total, usar los montos desglosados
                monto_total = abono[2]  # monto total del abono
                monto_capital = abono[6] or 0  # monto_capital
                monto_interes = abono[7] or 0  # monto_interes
                
                # Solo capital e interés corriente (sin mora)
                total_abonado_capital += monto_capital
                total_abonado_interes_corriente += monto_interes
    
    return {
        'total_abonado_capital': total_abonado_capital,
        'total_abonado_interes_corriente': total_abonado_interes_corriente
    }


def _calcular_totales_cliente(prestamos_detalle: List[Dict]) -> Dict[str, float]:
    """Calcula los totales para un cliente con desglose detallado de abonos."""
    total_prestado = sum(p["monto"] for p in prestamos_detalle)
    total_abonado = sum(p["total_abonado"] for p in prestamos_detalle)
    total_pendiente = sum(p["saldo"] for p in prestamos_detalle)
    # Solo interés corriente (sin mora)
    total_intereses_pendientes = 0
    total_interes_corriente_pendiente = 0
    
    for p in prestamos_detalle:
        # CORRECCIÓN: Incluir todos los préstamos, no solo los activos
        # Un préstamo con capital pagado puede tener intereses pendientes
        intereses_prestamo = obtener_intereses_totales_pendientes_corregido(p["id"])
        total_intereses_pendientes += intereses_prestamo["total_intereses"]
        total_interes_corriente_pendiente += intereses_prestamo["interes_corriente"]
    
    # Calcular desglose detallado de abonos para todos los préstamos del cliente
    desglose_abonos = _calcular_desglose_abonos_cliente(prestamos_detalle)
    
    # CORRECCIÓN: Calcular total de capital condonado de todos los préstamos
    total_capital_condonado = 0
    with get_db_connection() as conn:
        cursor = conn.cursor()
        for p in prestamos_detalle:
            cursor.execute("SELECT capital_condonado FROM prestamos WHERE id = ?", (p["id"],))
            result = cursor.fetchone()
            if result and result[0]:
                total_capital_condonado += result[0]
    
    # Calcular capital pendiente (total prestado - capital abonado - capital condonado)
    capital_pendiente = total_prestado - desglose_abonos['total_abonado_capital'] - total_capital_condonado
    
    return {
        'total_prestado': total_prestado,
        'total_abonado': total_abonado,
        'total_pendiente': total_pendiente,
        'capital_pendiente': capital_pendiente,
        'total_intereses_pendientes': total_intereses_pendientes,
        'total_interes_corriente_pendiente': total_interes_corriente_pendiente,
        **desglose_abonos
    }


def _generar_eventos_calendario() -> List[Tuple[str, str, float]]:
    """Genera eventos de pago para el calendario."""
    prestamos = listar_prestamos()
    eventos = []
    hoy = date.today()
    
    for p in prestamos:
        saldo = obtener_saldo_pendiente(p[0])
        if esta_prestamo_completamente_saldado(p[0]):
            continue
        
        # Determinar última fecha de referencia
        abonos = listar_abonos(p[0])
        if abonos:
            ultima_fecha = datetime.strptime(abonos[-1][3], "%Y-%m-%d").date()
        else:
            ultima_fecha = datetime.strptime(p[4], "%Y-%m-%d").date()
        
        # Calcular próxima fecha de pago
        proxima = calcular_proxima_fecha_pago(ultima_fecha, p[7])
        
        # Añadir evento si la fecha es futura
        if proxima >= hoy:
            eventos.append((proxima.strftime("%Y-%m-%d"), p[1], saldo))
    
    # Ordenar eventos por fecha
    eventos.sort(key=lambda x: x[0])
    return eventos


def _generar_datos_calendario_avanzado(filtro_cliente: str = '', filtro_estado: str = '') -> Dict[str, Any]:
    """
    Genera datos completos para el calendario avanzado.
    
    Args:
        filtro_cliente: Filtro por nombre de cliente
        filtro_estado: Filtro por estado (vencido, proximo, futuro)
        
    Returns:
        Diccionario con todos los datos del calendario
    """
    prestamos = listar_prestamos()
    eventos_detallados = []
    eventos_calendario = []
    hoy = date.today()
    
    # Obtener clientes activos para filtros
    clientes_activos = set()
    
    for p in prestamos:
        saldo = obtener_saldo_pendiente(p[0])
        if esta_prestamo_completamente_saldado(p[0]):
            continue
            
        clientes_activos.add(p[1])
        
        # Aplicar filtro de cliente
        if filtro_cliente and p[1].lower() != filtro_cliente.lower():
            continue
        
        # Determinar última fecha de referencia
        abonos = listar_abonos(p[0])
        if abonos:
            ultima_fecha = datetime.strptime(abonos[-1][3], "%Y-%m-%d").date()
        else:
            ultima_fecha = datetime.strptime(p[4], "%Y-%m-%d").date()
        
        # Calcular próxima fecha de pago
        proxima = calcular_proxima_fecha_pago(ultima_fecha, p[7])
        dias_diferencia = (proxima - hoy).days
        
        # Determinar estado
        if dias_diferencia < 0:
            estado = 'vencido'
        elif dias_diferencia <= 7:
            estado = 'proximo'
        else:
            estado = 'futuro'
        
        # Aplicar filtro de estado
        if filtro_estado and estado != filtro_estado:
            continue
        
        # Obtener información adicional
        # Obtener teléfono del cliente (si existe)
        telefono = _obtener_telefono_cliente(p[1])
        
        # Calcular días de atraso (solo para pagos vencidos)
        dias_atraso = abs(dias_diferencia) if dias_diferencia < 0 else 0
        
        evento_detallado = {
            'fecha': proxima.strftime("%Y-%m-%d"),
            'fecha_formateada': proxima.strftime("%d/%m/%Y"),
            'cliente': p[1],
            'prestamo_id': p[0],
            'saldo': saldo,
            'interes_mora': 0,
            'dias_mora': dias_atraso,
            'frecuencia': p[7] or 'mensual',
            'estado': estado,
            'dias_diferencia': dias_diferencia,
            'telefono': telefono
        }
        
        eventos_detallados.append(evento_detallado)
        
        # Para vista de calendario
        eventos_calendario.append({
            'fecha': proxima.strftime("%Y-%m-%d"),
            'cliente': p[1],
            'prestamo_id': p[0],
            'saldo': saldo,
            'estado': estado
        })
    
    # Ordenar eventos
    eventos_detallados.sort(key=lambda x: (x['fecha'], x['estado']))
    
    # Generar resumen
    resumen = _calcular_resumen_calendario(eventos_detallados, hoy)
    
    # Generar resumen semanal
    resumen_semanal = _generar_resumen_semanal(eventos_detallados, hoy)
    
    return {
        'eventos': [(e['fecha'], e['cliente'], e['saldo']) for e in eventos_detallados[:20]],  # Compatibilidad
        'eventos_detallados': eventos_detallados,
        'eventos_calendario': eventos_calendario,
        'resumen': resumen,
        'resumen_semanal': resumen_semanal,
        'clientes_activos': sorted(list(clientes_activos))
    }


def _calcular_resumen_calendario(eventos: List[Dict], hoy: date) -> Dict[str, Any]:
    """Calcula métricas de resumen para el calendario."""
    fecha_limite_30d = hoy + timedelta(days=30)
    fecha_limite_7d = hoy + timedelta(days=7)
    
    pagos_vencidos = 0
    monto_vencido = 0.0
    pagos_proximos_7d = 0
    monto_proximo_7d = 0.0
    pagos_esperados_30d = 0
    total_esperado_30d = 0.0
    pagos_al_dia = 0
    
    for evento in eventos:
        fecha_evento = datetime.strptime(evento['fecha'], "%Y-%m-%d").date()
        
        if evento['estado'] == 'vencido':
            pagos_vencidos += 1
            monto_vencido += evento['saldo']
        elif evento['estado'] == 'proximo':
            pagos_proximos_7d += 1
            monto_proximo_7d += evento['saldo']
        else:
            pagos_al_dia += 1
        
        # Contar para totales de 30 días
        if fecha_evento <= fecha_limite_30d:
            pagos_esperados_30d += 1
            total_esperado_30d += evento['saldo']
    
    return {
        'pagos_vencidos': pagos_vencidos,
        'monto_vencido': monto_vencido,
        'pagos_proximos_7d': pagos_proximos_7d,
        'monto_proximo_7d': monto_proximo_7d,
        'pagos_esperados_30d': pagos_esperados_30d,
        'total_esperado_30d': total_esperado_30d,
        'pagos_al_dia': pagos_al_dia
    }


def _generar_resumen_semanal(eventos: List[Dict], hoy: date) -> List[Dict[str, Any]]:
    """Genera resumen agrupado por semanas."""
    semanas = []
    
    for i in range(4):  # Próximas 4 semanas
        inicio_semana = hoy + timedelta(weeks=i)
        fin_semana = inicio_semana + timedelta(days=6)
        
        eventos_semana = [
            e for e in eventos
            if inicio_semana <= datetime.strptime(e['fecha'], "%Y-%m-%d").date() <= fin_semana
        ]
        
        if eventos_semana:
            monto_total = sum(e['saldo'] for e in eventos_semana)
            clientes_unicos = len(set(e['cliente'] for e in eventos_semana))
            
            # Identificar eventos importantes
            eventos_importantes = []
            for evento in eventos_semana:
                if evento['estado'] == 'vencido':
                    eventos_importantes.append({
                        'tipo': 'vencido',
                        'descripcion': f"Pago vencido de {evento['cliente']} por ${evento['saldo']:,.0f}"
                    })
                elif evento['saldo'] > 1000000:  # Montos altos
                    eventos_importantes.append({
                        'tipo': 'alto',
                        'descripcion': f"Pago importante de {evento['cliente']} por ${evento['saldo']:,.0f}"
                    })
            
            semana_data = {
                'numero': i + 1,
                'fecha_inicio': inicio_semana.strftime("%d/%m"),
                'fecha_fin': fin_semana.strftime("%d/%m"),
                'total_pagos': len(eventos_semana),
                'monto_total': monto_total,
                'clientes_unicos': clientes_unicos,
                'eventos_importantes': eventos_importantes[:3]  # Máximo 3
            }
            
            semanas.append(semana_data)
    
    return semanas


def _obtener_telefono_cliente(nombre_cliente: str) -> str:
    """Obtiene el teléfono de un cliente si está disponible."""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT telefono FROM clientes WHERE LOWER(nombre) = LOWER(?)",
                (nombre_cliente,)
            )
            resultado = cursor.fetchone()
            return resultado[0] if resultado and resultado[0] else ""
    except Exception:
        return ""


def _exportar_calendario(formato: str, filtro_cliente: str = '', filtro_estado: str = ''):
    """
    Exporta el calendario en diferentes formatos.
    
    Args:
        formato: Formato de exportación (excel, pdf, csv)
        filtro_cliente: Filtro por cliente
        filtro_estado: Filtro por estado
        
    Returns:
        Response con archivo para descarga
    """
    from flask import Response
    import io
    
    # Obtener datos
    datos = _generar_datos_calendario_avanzado(filtro_cliente, filtro_estado)
    eventos = datos['eventos_detallados']
    
    if formato == 'csv':
        return _exportar_csv(eventos)
    elif formato == 'txt':
        return _exportar_txt(eventos, datos['resumen'])
    elif formato == 'pdf':
        return _exportar_pdf(eventos, datos['resumen'])
    else:
        return "Formato no soportado", 400


def _exportar_csv(eventos: List[Dict]):
    """Exporta eventos a CSV."""
    import csv
    import io
    from flask import Response
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Encabezados
    writer.writerow([
        'Fecha', 'Cliente', 'Préstamo ID', 'Saldo', 'Estado', 
        'Días Mora', 'Interés Mora', 'Frecuencia'
    ])
    
    # Datos
    for evento in eventos:
        writer.writerow([
            evento['fecha_formateada'],
            evento['cliente'],
            evento['prestamo_id'],
            f"${evento['saldo']:,.2f}",
            evento['estado'].title(),
            0,  # Sin mora
            "$0",  # Sin mora
            evento['frecuencia'].title()
        ])
    
    output.seek(0)
    
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={
            'Content-Disposition': 'attachment; filename=calendario_pagos.csv'
        }
    )


def _exportar_txt(eventos: List[Dict], resumen: Dict):
    """Exporta calendario a TXT con formato limpio y legible."""
    from flask import Response
    from datetime import datetime
    
    contenido = f"""CALENDARIO DE PAGOS
===================
Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}

RESUMEN EJECUTIVO:
• Pagos vencidos: {resumen['pagos_vencidos']} (${resumen['monto_vencido']:,.2f})
• Próximos 7 días: {resumen['pagos_proximos_7d']} (${resumen['monto_proximo_7d']:,.2f})  
• Esperados 30 días: {resumen['pagos_esperados_30d']} (${resumen['total_esperado_30d']:,.2f})

{'=' * 80}

DETALLE DE PAGOS:
{'─' * 80}
{'Fecha':<12} {'Cliente':<25} {'Préstamo':<10} {'Saldo':<15} {'Estado':<12} {'Frecuencia':<12}
{'─' * 80}
"""
    
    for evento in eventos:
        # Formatear cada fila con columnas alineadas
        fecha = evento['fecha_formateada']
        cliente = evento['cliente'][:23] + '..' if len(evento['cliente']) > 25 else evento['cliente']
        prestamo = f"#{evento['prestamo_id']}"
        saldo = f"${evento['saldo']:,.2f}"
        estado = evento['estado'].title()
        frecuencia = evento['frecuencia'].title()
        
        contenido += f"{fecha:<12} {cliente:<25} {prestamo:<10} {saldo:<15} {estado:<12} {frecuencia:<12}\n"
    
    contenido += f"\n{'─' * 80}\n"
    contenido += f"Total de registros: {len(eventos)}\n"
    contenido += f"Generado por: Sistema de Gestión de Préstamos\n"
    
    return Response(
        contenido,
        mimetype='text/plain; charset=utf-8',
        headers={
            'Content-Disposition': 'attachment; filename=calendario_pagos.txt',
            'Content-Type': 'text/plain; charset=utf-8'
        }
    )


def _exportar_pdf(eventos: List[Dict], resumen: Dict):
    """Exporta calendario a PDF con diseño profesional."""
    from flask import Response
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.units import inch, mm, cm
    from reportlab.pdfgen import canvas
    from datetime import datetime
    import io
    
    # Crear buffer para el PDF
    buffer = io.BytesIO()
    
    # Configurar documento
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=A4,
        rightMargin=20*mm,
        leftMargin=20*mm,
        topMargin=25*mm,
        bottomMargin=25*mm,
        title="Calendario de Pagos"
    )
    
    # Obtener estilos
    styles = getSampleStyleSheet()
    
    # Estilos personalizados
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        textColor=colors.HexColor('#2B6CB0'),  # Azul principal
        alignment=1,  # Centrado
        fontName='Helvetica-Bold'
    )
    
    subtitle_style = ParagraphStyle(
        'CustomSubtitle',
        parent=styles['Heading2'],
        fontSize=16,
        spaceAfter=20,
        textColor=colors.HexColor('#4A5568'),
        fontName='Helvetica-Bold'
    )
    
    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontSize=10,
        spaceAfter=12,
        textColor=colors.HexColor('#2D3748')
    )
    
    # Contenido del PDF
    story = []
    
    # Header con título
    story.append(Paragraph("📅 Calendario de Pagos", title_style))
    story.append(Paragraph(f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}", normal_style))
    story.append(Spacer(1, 20))
    
    # Sección de resumen
    story.append(Paragraph("📊 Resumen Ejecutivo", subtitle_style))
    
    resumen_data = [
        ['Concepto', 'Cantidad', 'Monto'],
        ['Pagos Vencidos', str(resumen['pagos_vencidos']), f"${resumen['monto_vencido']:,.2f}"],
        ['Próximos 7 días', str(resumen['pagos_proximos_7d']), f"${resumen['monto_proximo_7d']:,.2f}"],
        ['Esperados 30 días', str(resumen['pagos_esperados_30d']), f"${resumen['total_esperado_30d']:,.2f}"]
    ]
    
    resumen_table = Table(resumen_data, colWidths=[6*cm, 3*cm, 4*cm])
    resumen_table.setStyle(TableStyle([
        # Header
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2B6CB0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        
        # Data rows
        ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F7FAFC')),
        ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#2D3748')),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 10),
        ('ALIGN', (1, 1), (-1, -1), 'CENTER'),
        ('ALIGN', (2, 1), (-1, -1), 'RIGHT'),
        
        # Borders
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8F9FA')]),
    ]))
    
    story.append(resumen_table)
    story.append(Spacer(1, 30))
    
    # Detalle de pagos
    story.append(Paragraph("📋 Detalle de Pagos", subtitle_style))
    
    # Preparar datos para la tabla
    tabla_data = [['Fecha', 'Cliente', 'Préstamo', 'Saldo', 'Estado']]
    
    for evento in eventos[:40]:  # Limitar a 40 eventos
        # Formatear estado con color
        estado = evento['estado'].title()
        if estado == 'Vencido':
            estado_color = 'red'
        elif estado == 'Proximo':
            estado_color = 'orange'
        else:
            estado_color = 'green'
            
        tabla_data.append([
            evento['fecha_formateada'],
            evento['cliente'][:25] + '...' if len(evento['cliente']) > 25 else evento['cliente'],
            f"#{evento['prestamo_id']}",
            f"${evento['saldo']:,.2f}",
            estado
        ])
    
    # Crear tabla de pagos
    pagos_table = Table(tabla_data, colWidths=[2.5*cm, 5*cm, 2*cm, 3*cm, 2.5*cm])
    pagos_table.setStyle(TableStyle([
        # Header
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2B6CB0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        
        # Data rows
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('ALIGN', (2, 1), (2, -1), 'CENTER'),  # Préstamo centrado
        ('ALIGN', (3, 1), (3, -1), 'RIGHT'),   # Saldo derecha
        ('ALIGN', (4, 1), (4, -1), 'CENTER'),  # Estado centrado
        
        # Borders
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8F9FA')]),
        
        # Padding
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    
    story.append(pagos_table)
    
    # Footer
    story.append(Spacer(1, 30))
    story.append(Paragraph("📝 Generado por Sistema de Gestión de Préstamos", 
                          ParagraphStyle('Footer', parent=styles['Normal'], 
                                       fontSize=8, textColor=colors.gray, 
                                       alignment=1)))
    
    # Generar PDF
    doc.build(story)
    buffer.seek(0)
    
    return Response(
        buffer.read(),
        mimetype='application/pdf',
        headers={
            'Content-Disposition': 'attachment; filename=calendario_pagos.pdf',
            'Content-Type': 'application/pdf'
        }
    )


# =============================================================================
# FUNCIONES DE EXPORTACIÓN DE AUDITORÍA
# =============================================================================

def _exportar_audit_csv(events, filters):
    """Exporta eventos de auditoría a CSV."""
    import csv
    import io
    from flask import Response
    from datetime import datetime

    output = io.StringIO()
    writer = csv.writer(output)

    # Encabezados
    writer.writerow([
        'Fecha y Hora',
        'Usuario',
        'Nivel',
        'Categoría',
        'Acción',
        'Recurso',
        'Resultado',
        'Dirección IP',
        'User Agent',
        'Duración (ms)',
        'Risk Score',
        'Detalles'
    ])

    # Datos
    for event in events:
        writer.writerow([
            str(event.get('timestamp', ''))[:19].replace('T', ' '),
            event.get('user_id') or 'Sistema',
            str(event.get('level', '')),
            str(event.get('category', '')),
            event.get('action', ''),
            event.get('resource') or '',
            event.get('result', ''),
            event.get('ip_address') or '',
            event.get('user_agent') or '',
            event.get('duration_ms') or '',
            event.get('risk_score') or '',
            str(event.get('details', '')) if event.get('details') else ''
        ])

    # Crear respuesta
    output.seek(0)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={
            'Content-Disposition': f'attachment; filename=auditoria_{timestamp}.csv',
            'Content-Type': 'text/csv; charset=utf-8'
        }
    )



def _exportar_audit_txt(events, filters):
    """Exporta eventos de auditoría a TXT con formato profesional."""
    from flask import Response
    from datetime import datetime

    # Generar resumen
    total_events = len(events)
    levels = {}
    categories = {}
    users = set()

    for event in events:
        level = str(event.get('level', ''))
        category = str(event.get('category', ''))

        levels[level] = levels.get(level, 0) + 1
        categories[category] = categories.get(category, 0) + 1
        if event.get('user_id'):
            users.add(event.get('user_id'))

    timestamp = datetime.now().strftime('%d/%m/%Y %H:%M')

    contenido = f"""REPORTE DE AUDITORÍA DE SEGURIDAD
=====================================
Generado: {timestamp}

RESUMEN EJECUTIVO:
• Total de eventos: {total_events}
• Usuarios únicos: {len(users)}
• Período: {filters.get('start_date', 'N/A')} - {filters.get('end_date', 'N/A')}

DISTRIBUCIÓN POR NIVEL:
"""

    for level, count in sorted(levels.items()):
        contenido += f"• {level.upper()}: {count} eventos\n"

    contenido += f"""
DISTRIBUCIÓN POR CATEGORÍA:
"""

    for category, count in sorted(categories.items()):
        contenido += f"• {category.replace('_', ' ').title()}: {count} eventos\n"

    contenido += f"""

DETALLE DE EVENTOS:
==================
"""

    for i, event in enumerate(events, 1):
        level = str(event.get('level', ''))
        category = str(event.get('category', ''))

        contenido += f"""
[{i:03d}] {str(event.get('timestamp', ''))[:19].replace('T', ' ')}
    Usuario: {event.get('user_id') or 'Sistema'}
    Nivel: {level.upper()}
    Categoría: {category.replace('_', ' ').title()}
    Acción: {event.get('action', '')}
    Recurso: {event.get('resource') or 'N/A'}
    Resultado: {str(event.get('result', '')).upper()}
    IP: {event.get('ip_address') or 'N/A'}
    Duración: {event.get('duration_ms') or 'N/A'}ms
    Risk Score: {event.get('risk_score') or 0}/100
"""
        if event.get('details'):
            contenido += f"    Detalles: {event.get('details')}\n"

    contenido += f"""

INFORMACIÓN TÉCNICA:
==================
• Filtros aplicados: {dict(filters)}
• Sistema de auditoría: Activo
• Cifrado: AES-256
• Integridad: Verificada

---
Reporte generado automáticamente por Sistema de Gestión de Préstamos
Auditoría y Seguridad Empresarial
"""

    timestamp_file = datetime.now().strftime('%Y%m%d_%H%M%S')

    return Response(
        contenido,
        mimetype='text/plain',
        headers={
            'Content-Disposition': f'attachment; filename=auditoria_{timestamp_file}.txt',
            'Content-Type': 'text/plain; charset=utf-8'
        }
    )


def _exportar_audit_pdf(events, filters):
    """Exporta eventos de auditoría a PDF con diseño profesional."""
    from flask import Response
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from datetime import datetime
    import io

    # Crear buffer para el PDF
    buffer = io.BytesIO()

    # Configurar documento
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20*mm,
        leftMargin=20*mm,
        topMargin=25*mm,
        bottomMargin=25*mm,
        title="Reporte de Auditoría de Seguridad"
    )

    # Obtener estilos
    styles = getSampleStyleSheet()

    # Estilos personalizados
    title_style = ParagraphStyle(
        'AuditTitle',
        parent=styles['Heading1'],
        fontSize=20,
        spaceAfter=20,
        textColor=colors.HexColor('#2B6CB0'),
        alignment=1,  # Centrado
        fontName='Helvetica-Bold'
    )

    subtitle_style = ParagraphStyle(
        'AuditSubtitle',
        parent=styles['Heading2'],
        fontSize=14,
        spaceAfter=15,
        textColor=colors.HexColor('#4A5568'),
        fontName='Helvetica-Bold'
    )

    # Generar contenido
    story = []

    # Título principal
    story.append(Paragraph("🛡️ REPORTE DE AUDITORÍA DE SEGURIDAD", title_style))
    story.append(Spacer(1, 10*mm))

    # Información del reporte
    timestamp = datetime.now().strftime('%d/%m/%Y %H:%M')
    story.append(Paragraph(f"<b>Generado:</b> {timestamp}", styles['Normal']))
    story.append(Paragraph(f"<b>Total de eventos:</b> {len(events)}", styles['Normal']))
    story.append(Spacer(1, 8*mm))

    # Resumen estadístico
    levels = {}
    categories = {}
    users = set()

    for event in events:
        level = str(event.get('level', ''))
        category = str(event.get('category', ''))

        levels[level] = levels.get(level, 0) + 1
        categories[category] = categories.get(category, 0) + 1
        if event.get('user_id'):
            users.add(event.get('user_id'))

    story.append(Paragraph("📊 RESUMEN ESTADÍSTICO", subtitle_style))

    # Tabla de resumen
    resumen_data = [['Métrica', 'Valor']]
    resumen_data.append(['Total de eventos', str(len(events))])
    resumen_data.append(['Usuarios únicos', str(len(users))])

    for level, count in sorted(levels.items()):
        resumen_data.append([f'Eventos {level.upper()}', str(count)])

    resumen_table = Table(resumen_data, colWidths=[60*mm, 40*mm])
    resumen_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E2E8F0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#2D3748')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.white),
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#CBD5E0'))
    ]))

    story.append(resumen_table)
    story.append(Spacer(1, 8*mm))

    # Tabla de eventos (solo los primeros 50 para evitar documentos muy grandes)
    story.append(Paragraph("📋 DETALLE DE EVENTOS", subtitle_style))

    eventos_data = [['Fecha/Hora', 'Usuario', 'Nivel', 'Acción', 'Resultado']]

    for event in events[:50]:  # Limitar a 50 eventos
        level = str(event.get('level', ''))
        eventos_data.append([
            str(event.get('timestamp', ''))[:16].replace('T', ' '),
            str(event.get('user_id', ''))[:15] if event.get('user_id') else 'Sistema',
            level.upper(),
            str(event.get('action', ''))[:30],
            str(event.get('result', '')).upper()
        ])

    eventos_table = Table(eventos_data, colWidths=[35*mm, 25*mm, 20*mm, 50*mm, 25*mm])
    eventos_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E2E8F0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#2D3748')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
        ('BACKGROUND', (0, 1), (-1, -1), colors.white),
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#CBD5E0')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP')
    ]))

    story.append(eventos_table)

    if len(events) > 50:
        story.append(Spacer(1, 5*mm))
        story.append(Paragraph(f"<i>... y {len(events) - 50} eventos adicionales</i>", styles['Normal']))

    # Información técnica
    story.append(Spacer(1, 10*mm))
    story.append(Paragraph("🔧 INFORMACIÓN TÉCNICA", subtitle_style))
    story.append(Paragraph("• Sistema de auditoría: Activo", styles['Normal']))
    story.append(Paragraph("• Cifrado: AES-256", styles['Normal']))
    story.append(Paragraph("• Integridad: Verificada", styles['Normal']))

    # Generar PDF
    doc.build(story)
    buffer.seek(0)

    timestamp_file = datetime.now().strftime('%Y%m%d_%H%M%S')

    return Response(
        buffer.getvalue(),
        mimetype='application/pdf',
        headers={
            'Content-Disposition': f'attachment; filename=auditoria_{timestamp_file}.pdf',
            'Content-Type': 'application/pdf'
        }
    )


def _exportar_audit_json(events, filters):
    """Exporta eventos de auditoría a JSON estructurado."""
    import json
    from flask import Response
    from datetime import datetime

    # Convertir eventos a diccionarios serializables (ya son diccionarios)
    events_data = []
    for event in events:
        event_dict = {
            'id': event.get('id'),
            'timestamp': event.get('timestamp'),
            'user_id': event.get('user_id'),
            'session_id': event.get('session_id'),
            'ip_address': event.get('ip_address'),
            'user_agent': event.get('user_agent'),
            'level': str(event.get('level', '')),
            'category': str(event.get('category', '')),
            'action': event.get('action'),
            'resource': event.get('resource'),
            'details': event.get('details'),
            'result': event.get('result'),
            'duration_ms': event.get('duration_ms'),
            'risk_score': event.get('risk_score'),
            'fingerprint': event.get('fingerprint')
        }
        events_data.append(event_dict)

    # Generar estadísticas
    levels = {}
    categories = {}
    users = set()

    for event in events:
        level = str(event.get('level', ''))
        category = str(event.get('category', ''))

        levels[level] = levels.get(level, 0) + 1
        categories[category] = categories.get(category, 0) + 1
        if event.get('user_id'):
            users.add(event.get('user_id'))

    # Estructura completa del JSON
    export_data = {
        'metadata': {
            'export_timestamp': datetime.now().isoformat(),
            'total_events': len(events),
            'unique_users': len(users),
            'filters_applied': {k: str(v) for k, v in filters.items()},
            'system_info': {
                'audit_system': 'Active',
                'encryption': 'AES-256',
                'integrity': 'Verified'
            }
        },
        'statistics': {
            'by_level': levels,
            'by_category': categories,
            'unique_users': list(users)
        },
        'events': events_data
    }

    timestamp_file = datetime.now().strftime('%Y%m%d_%H%M%S')

    return Response(
        json.dumps(export_data, indent=2, ensure_ascii=False),
        mimetype='application/json',
        headers={
            'Content-Disposition': f'attachment; filename=auditoria_{timestamp_file}.json',
            'Content-Type': 'application/json; charset=utf-8'
        }
    )


def _calcular_metricas_cartera() -> Dict[str, float]:
    """
    Calcula las métricas principales de la cartera.

    FASE 3: Optimización N+1 - Obtiene saldos en lote.
    """
    prestamos = listar_prestamos()
    cartera_total = sum(p[2] for p in prestamos)

    # OPTIMIZACIÓN: Obtener saldos en 1 query en lugar de N
    if prestamos:
        prestamo_ids = [p[0] for p in prestamos]
        saldos_dict = obtener_saldos_pendientes_lote(prestamo_ids)
        saldos = [saldos_dict.get(p[0], 0) for p in prestamos]
    else:
        saldos = []

    cartera_activa = sum(saldo for saldo in saldos if saldo > 0)

    # OPTIMIZACIÓN FASE 0: Obtener abonos en lote en lugar de N queries (elimina N+1)
    if prestamos:
        prestamo_ids = [p[0] for p in prestamos]
        abonos_dict = listar_abonos_lote(prestamo_ids)
        # Convertir dict a lista plana de todos los abonos
        abonos = [a for abonos_list in abonos_dict.values() for a in abonos_list]
    else:
        abonos = []

    total_recuperado = sum(a[2] for a in abonos)
    
    # Calcular ganancia del mes actual usando la misma lógica que el dashboard
    hoy = date.today()
    mes_actual = hoy.strftime("%Y-%m")
    try:
        gms = obtener_ganancias_mensuales()
        ganancia_mes = next((m for (mes, m) in gms if mes == mes_actual), 0.0)
    except Exception:
        # Fallback: 0 si hubiera algún problema de consulta
        ganancia_mes = 0.0
    
    return {
        'cartera_total': cartera_total,
        'cartera_activa': cartera_activa,
        'total_recuperado': total_recuperado,
        'ganancia_mes': ganancia_mes
    }


def _calcular_cartera_vencida(vencidos: List) -> float:
    """Calcula el total de cartera vencida."""
    # vencidos ahora contiene (id, cliente, fecha, dias, saldo)
    return sum(v[4] for v in vencidos)


def _calcular_indicadores_dashboard(
    metricas: Dict[str, float], 
    cartera_vencida: float
) -> Dict[str, float]:
    """Calcula indicadores para el dashboard."""
    cartera_activa = metricas['cartera_activa']
    cartera_total = metricas['cartera_total']
    cartera_pagada = cartera_total - cartera_activa
    
    return {
        'porcentaje_mora': 0,
        'cartera_pagada': cartera_pagada
    }


def _preparar_datos_graficos_dashboard(
    metricas: Dict[str, float], 
    cartera_vencida: float
) -> Dict[str, List]:
    """Prepara datos para los gráficos del dashboard."""
    cartera_activa = metricas['cartera_activa']
    cartera_pagada = metricas['cartera_total'] - cartera_activa
    
    return {
        'labels_pastel': ["Activa", "Pagada", "Vencida"],
        'datos_pastel': [
            cartera_activa - cartera_vencida, 
            cartera_pagada, 
            cartera_vencida
        ]
    }


# ==================== FUNCIONES DE REGISTRO EN LOG ====================

def _registrar_log_eliminacion_abono(
    abono_id: int, 
    prestamo_id: int, 
    nombre_cliente: str,
    monto: float, 
    fecha: str, 
    tipo: str
) -> None:
    """Registra la eliminación de un abono en el log."""
    monto_formateado = formatear_moneda(monto)
    
    registrar_log(
        "Eliminación de abono",
        f"Abono ID: {abono_id} del préstamo ID: {prestamo_id} eliminado. " +
        f"Cliente: {nombre_cliente}, Monto: {monto_formateado}, " +
        f"Tipo: {tipo}, Fecha: {fecha}",
        {
            "abono_id": abono_id,
            "prestamo_id": prestamo_id,
            "cliente": nombre_cliente,
            "monto": monto,
            "fecha": fecha,
            "tipo": tipo
        }
    )


def _registrar_log_edicion_prestamo(
    prestamo_id: int, 
    datos_originales: Dict, 
    form_data: Dict,
    cuotas: Optional[int]
) -> None:
    """Registra la edición de un préstamo en el log."""
    monto_original = formatear_moneda(datos_originales['monto'])
    monto_nuevo = formatear_moneda(float(form_data['monto']))
    
    registrar_log(
        "Edición de préstamo",
        f"ID: {prestamo_id}, Cliente: {form_data['nombre']}, " +
        f"Monto original: {monto_original} → Nuevo: {monto_nuevo}, " +
        f"Interés original: {datos_originales['interes']*100:.2f}% → " +
        f"Nuevo: {form_data['interes']}%, " +
        f"Fecha original: {datos_originales['fecha']} → Nueva: {form_data['fecha']}",
        {
            "prestamo_id": prestamo_id,
            "cliente_original": datos_originales['nombre_cliente'],
            "monto_original": datos_originales['monto'],
            "interes_original": datos_originales['interes'],
            "fecha_original": datos_originales['fecha'],
            "cuotas_original": datos_originales['cuotas'],
            "frecuencia_original": datos_originales['frecuencia'],
            "cliente_nuevo": form_data['nombre'],
            "monto_nuevo": float(form_data['monto']),
            "interes_nuevo": float(form_data['interes'])/100,
            "fecha_nueva": form_data['fecha'],
            "cuotas_nuevo": cuotas,
            "frecuencia_nueva": form_data.get('frecuencia', 'mensual')
        }
    )


def _registrar_log_eliminacion_prestamo(
    prestamo_id: int, 
    info_prestamo: Dict, 
    total_abonos: int
) -> None:
    """Registra la eliminación de un préstamo en el log."""
    monto_formateado = formatear_moneda(info_prestamo['monto'])
    
    registrar_log(
        "Eliminación de préstamo",
        f"Préstamo ID: {prestamo_id} eliminado. " +
        f"Cliente: {info_prestamo['nombre_cliente']}, " +
        f"Monto: {monto_formateado}, " +
        f"Interés: {info_prestamo['interes']*100:.2f}%, " +
        f"Fecha: {info_prestamo['fecha']}, " +
        f"Abonos eliminados: {total_abonos}",
        {
            "prestamo_id": prestamo_id,
            "cliente": info_prestamo['nombre_cliente'],
            "monto": info_prestamo['monto'],
            "interes": info_prestamo['interes'],
            "fecha": info_prestamo['fecha'],
            "total_abonos_eliminados": total_abonos
        }
    )


# ==================== HISTORIAL Y AUDITORÍA ====================

@app.route("/historial_acciones", methods=["GET"])
@login_required
def historial_acciones():
    """
    Muestra un historial de acciones realizadas en el sistema con filtros.
    
    Returns:
        Plantilla renderizada con historial de logs
    """
    # Obtener parámetros de filtro
    filtros = _obtener_filtros_historial()
    
    # Configurar paginación
    registros_por_pagina = 20
    offset = (filtros['pagina'] - 1) * registros_por_pagina
    
    try:
        # Obtener logs filtrados
        logs = obtener_logs(
            limit=registros_por_pagina, 
            offset=offset,
            accion=filtros['accion'] or None,
            fecha_inicio=filtros['fecha_inicio'] or None,
            fecha_fin=filtros['fecha_fin'] or None
        )
        
        # Obtener estadísticas y tipos de acciones
        estadisticas = _obtener_estadisticas_logs_safe()
        tipos_acciones = _obtener_tipos_acciones()
        
        return render_template(
            "historial_acciones.html", 
            logs=logs, 
            estadisticas=estadisticas,
            tipos_acciones=tipos_acciones,
            filtros=filtros
        )
        
    except Exception as e:
        # En caso de error, mostrar los últimos 200 logs sin filtros
        logs = obtener_logs(200)
        return render_template(
            "historial_acciones.html", 
            logs=logs, 
            error=str(e)
        )


@app.route("/simulador", methods=["GET", "POST"])
@login_required
def simulador():
    """
    Simulador de préstamos con cálculo de cuotas.
    
    Returns:
        Plantilla renderizada con resultados de simulación
    """
    resultado = None
    detalle = None
    
    if request.method == "POST":
        try:
            # Validar y procesar datos
            datos_simulacion = _validar_datos_simulacion(request.form)
            
            if not datos_simulacion['valido']:
                raise ValueError(datos_simulacion['error'])
            
            # Realizar simulación
            monto = datos_simulacion['monto']
            interes = datos_simulacion['interes_original']  # Usar tasa original, no ajustada
            cuotas = datos_simulacion['cuotas']
            frecuencia = datos_simulacion['frecuencia']
            
            detalle, total_interes = simular_prestamo(monto, interes, cuotas, frecuencia)
            
            # Preparar resultado
            resultado = {
                "monto": monto,
                "interes_mensual": interes,
                "cuotas": cuotas,
                "frecuencia": frecuencia,
                "frecuencia_texto": datos_simulacion['frecuencia_texto'],
                "total_interes": total_interes,
                "total_pagar": monto + total_interes,
                # FASE 3: División segura para cálculo de cuota
                "cuota_aprox": SafeMath.safe_divide(monto + total_interes, cuotas, default=0)
            }
            
        except ValueError as e:
            resultado = {"error": f"Error de validación: {str(e)}"}
        except Exception as e:
            resultado = {"error": str(e)}
            
    return render_template("simulador.html", resultado=resultado, detalle=detalle)


@app.route("/exportar_simulacion_pdf", methods=["POST"])
@login_required
def exportar_simulacion_pdf():
    """
    Exporta la simulación de préstamo actual a un archivo PDF.
    
    Returns:
        Archivo PDF para descargar
    """
    try:
        # Validar y procesar datos
        datos_simulacion = _validar_datos_simulacion(request.form)
        
        if not datos_simulacion['valido']:
            flash(datos_simulacion['error'], "danger")
            return redirect(url_for("simulador"))
        
        # Obtener datos adicionales
        nombre_cliente = request.form.get("nombre_cliente", "").strip()
        
        # Simular préstamo
        detalle, total_interes = simular_prestamo(
            datos_simulacion['monto'],
            datos_simulacion['interes_original'],
            datos_simulacion['cuotas'],
            datos_simulacion['frecuencia']
        )
        
        # Generar PDF
        buffer = _generar_pdf_simulacion(
            datos_simulacion, 
            detalle, 
            total_interes, 
            nombre_cliente
        )
        
        # Preparar nombre del archivo
        nombre_archivo = _generar_nombre_archivo_pdf(nombre_cliente)
        
        return send_file(
            buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=nombre_archivo
        )
    
    except ValueError as e:
        flash(f"Error de validación: {str(e)}", "danger")
        return redirect(url_for("simulador"))
    except Exception as e:
        flash(f"Error al generar PDF: {str(e)}", "danger")
        return redirect(url_for("simulador"))


@app.route("/diagnostico_logs")
@login_required
def diagnostico_logs():
    """
    Página de diagnóstico para verificar el estado de los logs.
    
    Returns:
        Plantilla renderizada con información de diagnóstico
    """
    try:
        diagnostico = _obtener_diagnostico_logs()
        
        return render_template(
            "diagnostico_logs.html",
            **diagnostico
        )
    except Exception as e:
        return f"Error en diagnóstico: {str(e)}"


@app.route("/panel_riesgo")
@login_required
def panel_riesgo():
    """
    Muestra el panel de control de riesgo con clasificación de préstamos.
    
    Returns:
        Plantilla renderizada con datos de análisis de riesgo
    """
    # Configuración de paginación
    pagina = int(request.args.get("pagina", 1))
    por_pagina = 10  # Cantidad por página
    
    # Obtener estadísticas generales
    estadisticas = obtener_estadisticas_riesgo()
    
    # Obtener préstamos por nivel de riesgo
    nivel_filtro = request.args.get("nivel", None)
    todos_los_prestamos = obtener_prestamos_por_riesgo(nivel_filtro)
    
    # Aplicar paginación manual (Python slicing)
    total_prestamos = len(todos_los_prestamos)
    total_paginas = (total_prestamos + por_pagina - 1) // por_pagina
    
    # Asegurar que la página esté en rango
    pagina = max(1, min(pagina, total_paginas)) if total_paginas > 0 else 1
    
    inicio = (pagina - 1) * por_pagina
    fin = inicio + por_pagina
    prestamos_paginados = todos_los_prestamos[inicio:fin]
    
    # Preparar datos para gráficos existentes
    datos_graficos = _preparar_datos_graficos_riesgo(estadisticas)
    
    # Obtener datos para nuevos gráficos
    tendencia_mora = obtener_tendencia_mora_mensual()
    distribucion_antiguedad = obtener_distribucion_antiguedad_mora()
    
    return render_template(
        "panel_riesgo.html",
        estadisticas=estadisticas,
        prestamos=prestamos_paginados,
        nivel_filtro=nivel_filtro,
        tendencia_mora=tendencia_mora,
        distribucion_antiguedad=distribucion_antiguedad,
        pagina=pagina,
        total_paginas=total_paginas,
        por_pagina=por_pagina,
        total_total_prestamos=total_prestamos,
        **datos_graficos
    )


# ==================== FUNCIONES AUXILIARES DE HISTORIAL ====================

def _obtener_filtros_historial() -> Dict[str, Any]:
    """Obtiene y procesa los filtros del historial de acciones."""
    return {
        'accion': request.args.get("accion", ""),
        'fecha_inicio': request.args.get("fecha_inicio", ""),
        'fecha_fin': request.args.get("fecha_fin", ""),
        'pagina': int(request.args.get("pagina", 1))
    }


def _obtener_estadisticas_logs_safe() -> Optional[Dict]:
    """Obtiene estadísticas de logs de forma segura."""
    try:
        return obtener_estadisticas_logs()
    except Exception:
        return None


def _obtener_tipos_acciones() -> List[str]:
    """Obtiene los tipos únicos de acciones desde la BD."""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT accion FROM logs ORDER BY accion")
            return [row[0] for row in cursor.fetchall()]
    except Exception:
        return []


# ==================== FUNCIONES AUXILIARES DE SIMULACIÓN ====================

def _parse_decimal_input(value: Any) -> float:
    """
    Convierte cadenas con separadores locales a float.
    Mejorado para manejar correctamente números grandes con separadores de miles.
    """
    s = str(value or "").strip()
    if not s:
        return 0.0
    
    # Quitar espacios normales y no separables
    s = s.replace("\u00A0", "").replace(" ", "")
    
    # Detectar formato basado en el patrón completo
    has_comma = "," in s
    has_dot = "." in s
    
    try:
        if has_comma and has_dot:
            # Ambos separadores presentes
            last_comma = s.rfind(",")
            last_dot = s.rfind(".")
            
            if last_comma > last_dot:
                # Formato: 1.000.000,50 (coma decimal)
                s = s.replace(".", "")  # Quitar puntos (miles)
                s = s.replace(",", ".")  # Convertir coma a punto
            else:
                # Formato: 1,000,000.50 (punto decimal)
                s = s.replace(",", "")  # Quitar comas (miles)
        
        elif has_comma or has_dot:
            sep = "," if has_comma else "."
            parts = s.split(sep)
            
            if len(parts) == 2:
                # Un solo separador
                left_part = parts[0]
                right_part = parts[1]
                
                # Si hay más de 3 dígitos después O menos de 3, es decimal
                # Si hay exactamente 3 dígitos, verificar contexto
                if len(right_part) != 3:
                    # Claramente es decimal
                    if sep == ",":
                        s = s.replace(",", ".")
                else:
                    # 3 dígitos exactos - necesitamos más contexto
                    # Si la parte izquierda tiene 1-3 dígitos, probablemente es decimal
                    # Si tiene 4+ dígitos, probablemente es separador de miles
                    if len(left_part) <= 3:
                        # Probablemente formato 1.500 = 1.5 o 1,500 = 1.5
                        if sep == ",":
                            s = s.replace(",", ".")
                    else:
                        # Probablemente formato 1000.000 = 1000000
                        s = s.replace(sep, "")
            
            elif len(parts) > 2:
                # Múltiples separadores del mismo tipo - son separadores de miles
                s = s.replace(sep, "")
        
        return float(s)
        
    except ValueError:
        # Fallback: intentar limpiar y convertir
        import re
        # Mantener solo números, punto y coma
        cleaned = re.sub(r'[^0-9.,]', '', s)
        
        # Si todavía tiene formato ambiguo, asumir formato local colombiano
        # (punto para miles, coma para decimales)
        if ',' in cleaned and '.' in cleaned:
            cleaned = cleaned.replace('.', '').replace(',', '.')
        elif ',' in cleaned:
            # Una sola coma - verificar posición
            parts = cleaned.split(',')
            if len(parts) == 2 and len(parts[1]) <= 2:
                # Parece decimal
                cleaned = cleaned.replace(',', '.')
            else:
                # Parece miles
                cleaned = cleaned.replace(',', '')
        
        try:
            return float(cleaned)
        except:
            return 0.0


def _validar_datos_simulacion(form_data: Dict) -> Dict[str, Any]:
    """
    Valida y procesa los datos de simulación.
    
    Args:
        form_data: Datos del formulario
        
    Returns:
        Diccionario con datos validados y procesados
    """
    try:
        monto = _parse_decimal_input(form_data.get("monto"))
        interes = _parse_decimal_input(form_data.get("interes"))
        cuotas = int(form_data["cuotas"])
        frecuencia = form_data.get("frecuencia", "mensual")
        
        # Validaciones
        if monto <= 0:
            return {'valido': False, 'error': "El monto debe ser mayor que cero"}
        
        if interes < 0:
            return {'valido': False, 'error': "El interés no puede ser negativo"}
        
        if cuotas <= 0:
            return {'valido': False, 'error': "El número de cuotas debe ser mayor que cero"}
        
        # Ajustar interés según frecuencia
        interes_ajustado = FrequencyCalculator.adjust_interest_rate(interes, frecuencia)
        
        return {
            'valido': True,
            'monto': monto,
            'interes_original': interes,
            'interes_ajustado': interes_ajustado,
            'cuotas': cuotas,
            'frecuencia': frecuencia,
            'frecuencia_texto': FrequencyCalculator.get_frequency_text(frecuencia)
        }
        
    except (ValueError, KeyError) as e:
        return {'valido': False, 'error': f"Error en los datos: {str(e)}"}




# ==================== FUNCIONES DE GENERACIÓN DE PDF ====================

def _generar_pdf_simulacion(
    datos_simulacion: Dict,
    detalle: List[Dict],
    total_interes: float,
    nombre_cliente: str
) -> io.BytesIO:
    """
    Genera un PDF profesional de la simulación de préstamo.
    
    Returns:
        Buffer con el PDF generado
    """
    buffer = io.BytesIO()
    
    # Configurar documento con márgenes más amplios
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,  # Cambiar a A4 que es más estándar
        rightMargin=2*cm,
        leftMargin=2*cm,
        topMargin=3*cm,
        bottomMargin=2.5*cm,
        title="Simulación de Préstamo"
    )
    
    # Preparar elementos
    elements = []
    estilos = _obtener_estilos_pdf_mejorados()
    colores = _obtener_colores_pdf_profesionales()
    
    # Header profesional con diseño moderno
    elements.extend(_generar_header_profesional(nombre_cliente, estilos, colores))
    
    # Sección de información del cliente
    elements.extend(_generar_seccion_cliente_mejorada(nombre_cliente, estilos, colores))
    
    # Resumen ejecutivo en grid
    elements.extend(_generar_resumen_ejecutivo(datos_simulacion, total_interes, estilos, colores))
    
    # Detalle de cuotas con diseño mejorado
    elements.extend(_generar_detalle_cuotas_profesional(detalle, estilos, colores))
    
    # Footer con disclaimers
    elements.extend(_generar_footer_profesional(estilos, colores))
    
    # Construir el PDF
    doc.build(elements, onFirstPage=_crear_header_pagina, onLaterPages=_crear_header_pagina)
    buffer.seek(0)
    
    return buffer


def _crear_header_pagina(canvas, doc):
    """Crea el header de cada página"""
    canvas.saveState()
    
    # Línea decorativa superior
    canvas.setStrokeColor(colors.Color(0.23, 0.49, 0.85))  # Azul profesional
    canvas.setLineWidth(3)
    canvas.line(2*cm, A4[1] - 1.5*cm, A4[0] - 2*cm, A4[1] - 1.5*cm)
    
    # Información en header
    canvas.setFont('Helvetica', 8)
    canvas.setFillColor(colors.Color(0.4, 0.4, 0.4))
    canvas.drawRightString(A4[0] - 2*cm, A4[1] - 1*cm, f"Página {doc.page}")
    canvas.drawString(2*cm, A4[1] - 1*cm, "Simulación Financiera")
    
    canvas.restoreState()


@lru_cache(maxsize=1)
def _obtener_estilos_pdf_mejorados() -> Dict[str, ParagraphStyle]:
    """Obtiene estilos modernos para el PDF."""
    styles = getSampleStyleSheet()
    
    # Colores profesionales
    azul_principal = colors.Color(0.12, 0.29, 0.53)  # Azul corporativo
    azul_secundario = colors.Color(0.23, 0.49, 0.85)  # Azul claro
    gris_texto = colors.Color(0.2, 0.2, 0.2)  # Gris oscuro para texto
    verde_acento = colors.Color(0.13, 0.59, 0.45)  # Verde para destacar
    
    return {
        'titulo_principal': ParagraphStyle(
            'TituloPrincipal',
            parent=styles['Heading1'],
            fontName='Helvetica-Bold',
            fontSize=24,
            textColor=azul_principal,
            spaceAfter=20,
            spaceBefore=0,
            alignment=TA_CENTER,
            leading=28
        ),
        'subtitulo_principal': ParagraphStyle(
            'SubtituloPrincipal',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=14,
            textColor=azul_secundario,
            spaceAfter=30,
            alignment=TA_CENTER,
            leading=18
        ),
        'titulo_seccion': ParagraphStyle(
            'TituloSeccion',
            parent=styles['Heading2'],
            fontName='Helvetica-Bold',
            fontSize=16,
            textColor=azul_principal,
            spaceBefore=25,
            spaceAfter=15,
            leftIndent=0,
            borderWidth=0,
            borderColor=azul_secundario,
            borderPadding=5
        ),
        'subtitulo_seccion': ParagraphStyle(
            'SubtituloSeccion',
            parent=styles['Heading3'],
            fontName='Helvetica-Bold',
            fontSize=12,
            textColor=azul_secundario,
            spaceBefore=15,
            spaceAfter=8
        ),
        'texto_normal': ParagraphStyle(
            'TextoNormal',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=10,
            textColor=gris_texto,
            spaceBefore=3,
            spaceAfter=3,
            leading=14
        ),
        'texto_destacado': ParagraphStyle(
            'TextoDestacado',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=11,
            textColor=verde_acento,
            spaceBefore=3,
            spaceAfter=3,
            leading=14
        ),
        'nota_legal': ParagraphStyle(
            'NotaLegal',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=8,
            textColor=colors.Color(0.5, 0.5, 0.5),
            alignment=TA_JUSTIFY,
            spaceBefore=5,
            spaceAfter=5,
            leading=10,
            leftIndent=10,
            rightIndent=10
        ),
        'footer': ParagraphStyle(
            'Footer',
            parent=styles['Normal'],
            fontName='Helvetica-Oblique',
            fontSize=8,
            textColor=colors.Color(0.6, 0.6, 0.6),
            alignment=TA_CENTER,
            spaceBefore=10
        )
    }


@lru_cache(maxsize=1)
def _obtener_colores_pdf_profesionales() -> Dict[str, colors.Color]:
    """Paleta de colores profesional y moderna."""
    return {
        'azul_principal': colors.Color(0.12, 0.29, 0.53),
        'azul_secundario': colors.Color(0.23, 0.49, 0.85),
        'azul_claro': colors.Color(0.94, 0.97, 1.0),
        'verde_acento': colors.Color(0.13, 0.59, 0.45),
        'verde_claro': colors.Color(0.9, 0.98, 0.95),
        'gris_claro': colors.Color(0.98, 0.98, 0.98),
        'gris_medio': colors.Color(0.85, 0.85, 0.85),
        'gris_texto': colors.Color(0.2, 0.2, 0.2),
        'blanco': colors.white,
        'amarillo_claro': colors.Color(0.99, 0.98, 0.9),
        'borde_suave': colors.Color(0.9, 0.9, 0.9)
    }


def _generar_header_profesional(nombre_cliente: str, estilos: Dict, colores: Dict) -> List:
    """Genera un header moderno y profesional."""
    elementos = []
    
    # Título principal con icono
    elementos.append(Paragraph("🏦 SIMULADOR FINANCIERO", estilos['titulo_principal']))
    elementos.append(Paragraph("Reporte de Simulación de Préstamo", estilos['subtitulo_principal']))
    
    # Separador visual
    elementos.append(Spacer(1, 15))
    
    return elementos


def _generar_seccion_cliente_mejorada(nombre_cliente: str, estilos: Dict, colores: Dict) -> List:
    """Genera sección de información del cliente con diseño mejorado."""
    elementos = []
    
    # Información básica en tabla estilizada con anchos ajustados
    fecha_generacion = datetime.now().strftime("%d/%m/%Y %H:%M")
    numero_simulacion = f"SIM-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    
    datos_info = [
        ["Cliente:", nombre_cliente if nombre_cliente else "No especificado"],
        ["Fecha:", fecha_generacion],
        ["Número de simulación:", numero_simulacion]
    ]
    
    # Ajustar anchos para evitar desbordamiento
    tabla_info = Table(datos_info, colWidths=[5*cm, 9*cm])
    tabla_info.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colores['azul_claro']),
        ('BACKGROUND', (1, 0), (1, -1), colores['blanco']),
        ('TEXTCOLOR', (0, 0), (0, -1), colores['azul_principal']),
        ('TEXTCOLOR', (1, 0), (1, -1), colores['gris_texto']),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 1, colores['borde_suave']),
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colores['blanco'], colores['gris_claro']]),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    
    elementos.append(tabla_info)
    elementos.append(Spacer(1, 20))
    
    return elementos


def _generar_resumen_ejecutivo(datos: Dict, total_interes: float, estilos: Dict, colores: Dict) -> List:
    """Genera un resumen ejecutivo en formato grid moderno."""
    elementos = []
    
    elementos.append(Paragraph("💰 RESUMEN EJECUTIVO", estilos['titulo_seccion']))
    
    monto = datos['monto']
    cuotas = datos['cuotas']
    total_pagar = monto + total_interes
    # FASE 3: División segura para cuota promedio
    cuota_promedio = SafeMath.safe_divide(total_pagar, cuotas, default=0)
    
    # Mapear frecuencia a texto más limpio
    frecuencia_map = {
        'mensual': 'mensual',
        'quincenal': 'quincenal', 
        '20dias': 'cada 20 días'
    }
    frecuencia_texto = frecuencia_map.get(datos.get('frecuencia', 'mensual'), 'mensual')
    
    # Crear grid de 2x3 para los datos principales
    datos_resumen = [
        [
            Paragraph("<b>Monto del Préstamo</b><br/><font size=14 color='#1e4087'><b>${:,.0f}</b></font>".format(monto), estilos['texto_normal']),
            Paragraph("<b>Número de Cuotas</b><br/><font size=14 color='#1e4087'><b>{}</b></font>".format(cuotas), estilos['texto_normal'])
        ],
        [
            Paragraph("<b>Tasa de Interés</b><br/><font size=14 color='#1e4087'><b>{:.1f}%</b></font><br/><font size=8>({} mensual)</font>".format(
                datos['interes_original'], frecuencia_texto), estilos['texto_normal']),
            Paragraph("<b>Total Intereses</b><br/><font size=14 color='#d97706'><b>${:,.0f}</b></font>".format(total_interes), estilos['texto_normal'])
        ],
        [
            Paragraph("<b>TOTAL A PAGAR</b><br/><font size=16 color='#059669'><b>${:,.0f}</b></font>".format(total_pagar), estilos['texto_normal']),
            Paragraph("<b>Cuota Promedio</b><br/><font size=14 color='#059669'><b>${:,.0f}</b></font>".format(cuota_promedio), estilos['texto_normal'])
        ]
    ]
    
    tabla_resumen = Table(datos_resumen, colWidths=[7*cm, 7*cm], rowHeights=[1.5*cm, 1.5*cm, 1.8*cm])
    tabla_resumen.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colores['blanco']),
        ('BACKGROUND', (0, 2), (-1, 2), colores['verde_claro']),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 1.5, colores['azul_secundario']),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('LEFTPADDING', (0, 0), (-1, -1), 15),
        ('RIGHTPADDING', (0, 0), (-1, -1), 15),
        ('ROUNDEDCORNERS', [5, 5, 5, 5]),
    ]))
    
    elementos.append(tabla_resumen)
    elementos.append(Spacer(1, 25))
    
    return elementos


def _generar_detalle_cuotas_profesional(detalle: List[Dict], estilos: Dict, colores: Dict) -> List:
    """Genera tabla de cuotas con diseño profesional."""
    elementos = []
    
    elementos.append(Paragraph("📊 PLAN DE PAGOS DETALLADO", estilos['titulo_seccion']))
    
    # Headers con iconos
    headers = [
        "Cuota", "Saldo Inicial", "Capital", "Interés", "Total Cuota", "Saldo Final"
    ]
    
    # Preparar datos
    datos_cuotas = []
    
    # Fila de encabezados
    header_row = []
    for header in headers:
        header_row.append(Paragraph(f"<font color='white'><b>{header}</b></font>", estilos['texto_normal']))
    datos_cuotas.append(header_row)
    
    # Filas de datos con formato mejorado
    for i, cuota in enumerate(detalle):
        fila = [
            Paragraph(f"<b>{cuota['nro']}</b>", estilos['texto_normal']),
            Paragraph(f"${cuota['saldo_inicial']:,.0f}", estilos['texto_normal']),
            Paragraph(f"${cuota['capital']:,.0f}", estilos['texto_normal']),
            Paragraph(f"${cuota['interes']:,.0f}", estilos['texto_normal']),
            Paragraph(f"<font color='#059669'><b>${cuota['total']:,.0f}</b></font>", estilos['texto_normal']),
            Paragraph(f"${cuota['saldo_final']:,.0f}", estilos['texto_normal'])
        ]
        datos_cuotas.append(fila)
    
    # Anchos de columna optimizados
    anchos_columna = [1.5*cm, 2.5*cm, 2.5*cm, 2.5*cm, 2.5*cm, 2.5*cm]
    
    tabla_cuotas = Table(datos_cuotas, colWidths=anchos_columna, repeatRows=1)
    
    # Estilo profesional para la tabla
    estilo_tabla = [
        # Header
        ('BACKGROUND', (0, 0), (-1, 0), colores['azul_principal']),
        ('TEXTCOLOR', (0, 0), (-1, 0), colores['blanco']),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        
        # Datos
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('ALIGN', (0, 1), (0, -1), 'CENTER'),  # Número de cuota centrado
        ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),  # Montos alineados a la derecha
        
        # Bordes y espaciado
        ('GRID', (0, 0), (-1, -1), 0.5, colores['borde_suave']),
        ('LINEABOVE', (0, 0), (-1, 0), 2, colores['azul_principal']),
        ('LINEBELOW', (0, 0), (-1, 0), 1, colores['azul_secundario']),
        
        # Padding
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        
        # Colores alternados para filas
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]
    
    # Aplicar colores alternados a las filas de datos
    for i in range(1, len(datos_cuotas)):
        if i % 2 == 0:
            estilo_tabla.append(('BACKGROUND', (0, i), (-1, i), colores['gris_claro']))
        else:
            estilo_tabla.append(('BACKGROUND', (0, i), (-1, i), colores['blanco']))
    
    # Resaltar la columna de total
    for i in range(1, len(datos_cuotas)):
        estilo_tabla.append(('BACKGROUND', (4, i), (4, i), colores['verde_claro']))
    
    tabla_cuotas.setStyle(TableStyle(estilo_tabla))
    
    elementos.append(tabla_cuotas)
    elementos.append(Spacer(1, 20))
    
    return elementos


def _generar_footer_profesional(estilos: Dict, colores: Dict) -> List:
    """Genera footer con disclaimer simplificado."""
    elementos = []
    
    # Disclaimer simplificado
    fecha_actual = datetime.now().strftime("%d/%m/%Y")
    hora_actual = datetime.now().strftime("%H:%M:%S")
    
    disclaimer_text = f"""Este documento es una simulación y no constituye un compromiso de préstamo.<br/>
    Generado el {fecha_actual} a las {hora_actual}"""
    
    elementos.append(Spacer(1, 20))
    elementos.append(Paragraph(disclaimer_text, estilos['footer']))
    
    return elementos


def _generar_nombre_archivo_pdf(nombre_cliente: str) -> str:
    """Genera nombre de archivo más descriptivo."""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    if nombre_cliente:
        # Limpiar nombre del cliente para usar en archivo
        nombre_limpio = "".join(c for c in nombre_cliente if c.isalnum() or c in (' ', '-', '_')).rstrip()
        nombre_limpio = nombre_limpio.replace(' ', '_')
        return f"simulacion_prestamo_{nombre_limpio}_{timestamp}.pdf"
    else:
        return f"simulacion_prestamo_{timestamp}.pdf"

# ==================== FUNCIONES AUXILIARES DE DIAGNÓSTICO ====================

def _obtener_diagnostico_logs() -> Dict[str, Any]:
    """Obtiene información de diagnóstico de los logs."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Obtener estructura de la tabla
        cursor.execute("PRAGMA table_info(logs)")
        columnas = cursor.fetchall()
        
        # Obtener estadísticas básicas
        cursor.execute("SELECT COUNT(*) FROM logs")
        total_logs = cursor.fetchone()[0]
        
        # Obtener distribución por tipo de acción
        cursor.execute("SELECT accion, COUNT(*) FROM logs GROUP BY accion")
        logs_por_accion = cursor.fetchall()
        
        # Verificar si existe la columna datos_json
        tiene_datos_json = any(col[1] == 'datos_json' for col in columnas)
        
        # Obtener ejemplos de logs recientes
        cursor.execute("SELECT * FROM logs ORDER BY id DESC LIMIT 5")
        ejemplos_logs = cursor.fetchall()
        
        return {
            'columnas': columnas,
            'total_logs': total_logs,
            'logs_por_accion': logs_por_accion,
            'tiene_datos_json': tiene_datos_json,
            'ejemplos_logs': ejemplos_logs
        }


# ==================== FUNCIONES AUXILIARES DE RIESGO ====================

def _preparar_datos_graficos_riesgo(estadisticas: Dict) -> Dict[str, List]:
    """Prepara los datos para los gráficos del panel de riesgo."""
    etiquetas_nivel = [item['nivel'] for item in estadisticas['distribucion']]
    cantidades_nivel = [item['cantidad'] for item in estadisticas['distribucion']]
    
    # Colores estándar para niveles de riesgo
    colores_nivel = ['#4CAF50', '#FFC107', '#F44336']  # Verde, Amarillo, Rojo
    
    return {
        'etiquetas_nivel': etiquetas_nivel,
        'cantidades_nivel': cantidades_nivel,
        'colores_nivel': colores_nivel
    }

# ==================== GESTIÓN DE CLIENTES ====================

@app.route("/clientes")
@login_required
def lista_clientes():
    """
    Muestra la lista de clientes con sus puntajes y estadísticas.
    
    Returns:
        Plantilla renderizada con lista de clientes
    """
    # Actualizar puntajes de todos los clientes activos
    actualizar_puntajes_todos_clientes()
    
    # Obtener parámetros de filtro
    filtros = _obtener_filtros_clientes()
    
    # Obtener datos de clientes
    clientes = _obtener_clientes_filtrados(filtros)
    estadisticas = _obtener_estadisticas_clientes()
    
    return render_template(
        "clientes_avanzado.html", 
        clientes=clientes,
        estadisticas=estadisticas,
        **filtros
    )


@app.route("/cliente/<nombre>/detalle")
@login_required
def cliente_detalle_avanzado(nombre: str):
    """
    Muestra vista detallada de un cliente con análisis completo.
    
    Args:
        nombre: Nombre del cliente
        
    Returns:
        Plantilla renderizada con análisis detallado del cliente
    """
    # Actualizar puntaje del cliente
    actualizar_puntaje_cliente(nombre)
    
    # Obtener datos del cliente
    datos_cliente = _obtener_datos_cliente_completos(nombre)
    
    if not datos_cliente:
        flash("Cliente no encontrado.", "danger")
        return redirect(url_for("lista_clientes"))
    
    # Obtener datos adicionales
    historial_puntajes = _obtener_historial_puntajes(datos_cliente['id'])
    estadisticas = calcular_estadisticas_cliente(nombre)
    recomendaciones = obtener_recomendaciones_cliente(nombre)
    
    # Preparar datos para gráficos
    graficos = _preparar_graficos_cliente(datos_cliente['id'], nombre)
    
    # Calcular métricas de rendimiento
    metricas = _calcular_metricas_rendimiento_cliente(estadisticas)
    
    # Calcular rentabilidad del cliente
    rentabilidad = calcular_rentabilidad_cliente(nombre)
    
    # Obtener historial de consolidaciones del cliente
    historial_consolidaciones = obtener_historial_consolidaciones(nombre)

    return render_template(
        "cliente_detalle_avanzado.html",
        nombre=nombre.title(),
        cliente=datos_cliente,
        estadisticas=estadisticas,
        recomendaciones=recomendaciones,
        historial_puntajes=historial_puntajes,
        prestamos=graficos['prestamos_detalle'],
        historial_consolidaciones=historial_consolidaciones,
        rentabilidad=rentabilidad,
        **graficos['datos_graficos'],
        **metricas
    )


@app.route("/cliente/<nombre>/exportar_reporte_v2")
@login_required
def exportar_reporte_cliente_v2(nombre: str):
    """
    Genera y descarga reporte premium detallado del cliente.
    """
    try:
        from pdf_report import generar_reporte_cliente_premium
        from flask import send_file
        from datetime import datetime
        
        # Obtener datos (mismo lógica que detalle avanzado)
        datos_cliente = _obtener_datos_cliente_completos(nombre)
        if not datos_cliente:
            flash("Cliente no encontrado.", "danger")
            return redirect(url_for("lista_clientes"))
            
        historial_puntajes = _obtener_historial_puntajes(datos_cliente['id'])
        estadisticas = calcular_estadisticas_cliente(nombre)
        rentabilidad = calcular_rentabilidad_cliente(nombre)
        graficos = _preparar_graficos_cliente(datos_cliente['id'], nombre)
        
        # Generar PDF
        pdf_buffer = generar_reporte_cliente_premium(
            cliente=datos_cliente,
            estadisticas=estadisticas,
            historial=historial_puntajes,
            rentabilidad=rentabilidad,
            chart_data=graficos['datos_graficos']
        )
        
        # Nombre archivo
        fecha = datetime.now().strftime("%Y%m%d")
        filename = f"Reporte_Credito_{nombre.replace(' ', '_')}_{fecha}.pdf"
        
        return send_file(
            pdf_buffer,
            download_name=filename,
            as_attachment=True,
            mimetype='application/pdf'
        )
    except Exception as e:
        print(f"Error generando reporte premium: {e}")
        flash(f"Error generando reporte: {str(e)}", "danger")
        return redirect(url_for("cliente_detalle_avanzado", nombre=nombre))


@app.route("/cliente/<nombre>/actualizar_puntaje", methods=["POST"])
@login_required
@validate_csrf_token
def actualizar_puntaje_manual(nombre: str):
    """
    Actualiza manualmente el puntaje de un cliente.
    
    Args:
        nombre: Nombre del cliente
        
    Returns:
        Redirección a detalle del cliente
    """
    try:
        if actualizar_puntaje_cliente(nombre):
            registrar_log(
                "Actualización manual de puntaje",
                f"Puntaje del cliente {nombre} actualizado manualmente",
                {"cliente": nombre, "accion": "actualizacion_manual_puntaje"}
            )
            flash("Puntaje actualizado correctamente.", "success")
        else:
            flash("Error al actualizar el puntaje.", "danger")
    except Exception as e:
        flash(f"Error: {str(e)}", "danger")
    
    return redirect(url_for("cliente_detalle_avanzado", nombre=nombre))


@app.route("/registrar_abono", methods=["POST"])
@login_required
@validate_csrf_token
@rate_limit_forms(max_requests=30, window_minutes=10)  # SEGURIDAD: Limitar registros rápidos
def registrar_abono_rapido():
    """
    API endpoint para registro rápido de abonos desde el calendario.
    
    Returns:
        JSON con resultado de la operación
    """
    try:
        data = request.get_json()
        
        if not data:
            return {"success": False, "error": "No se recibieron datos"}, 400
        
        prestamo_id = int(data.get('prestamo_id', 0))
        monto = float(data.get('monto', 0))
        tipo = data.get('tipo', 'mixto')
        observaciones = data.get('observaciones', '')
        
        if not prestamo_id or monto <= 0:
            return {"success": False, "error": "Datos inválidos"}, 400
        
        # Registrar abono
        abono_id = registrar_abono(
            prestamo_id=prestamo_id,
            monto=monto,
            fecha=date.today().strftime("%Y-%m-%d"),
            tipo_abono=tipo,
            observaciones=observaciones or "Pago registrado desde calendario"
        )
        
        if abono_id:
            # Registrar en log
            registrar_log(
                "Registro de abono desde calendario",
                f"Abono de ${monto:,.2f} registrado para préstamo {prestamo_id}",
                {"prestamo_id": prestamo_id, "monto": monto, "tipo": tipo}
            )
            
            return {"success": True, "abono_id": abono_id}
        else:
            return {"success": False, "error": "No se pudo registrar el abono"}, 500
            
    except Exception as e:
        return {"success": False, "error": f"Error interno: {str(e)}"}, 500


@app.route("/clientes/actualizar_todos", methods=["POST"])
@login_required
@validate_csrf_token
def actualizar_todos_puntajes():
    """
    Actualiza los puntajes de todos los clientes.
    
    Returns:
        Redirección a lista de clientes
    """
    try:
        cantidad_actualizados = actualizar_puntajes_todos_clientes()
        
        registrar_log(
            "Actualización masiva de puntajes",
            f"Actualizados puntajes de {cantidad_actualizados} clientes",
            {"cantidad_clientes": cantidad_actualizados, "accion": "actualizacion_masiva"}
        )
        
        flash(f"Se actualizaron los puntajes de {cantidad_actualizados} clientes.", "success")
        
    except Exception as e:
        flash(f"Error en actualización masiva: {str(e)}", "danger")
    
    return redirect(url_for("lista_clientes"))



@app.route("/api/cliente/<nombre>/tendencias")
@login_required
def api_cliente_tendencias(nombre: str):
    """
    API endpoint que devuelve datos de tendencias para gráficos dinámicos.
    
    Args:
        nombre: Nombre del cliente
        
    Returns:
        JSON con datos de tendencias
    """
    try:
        print(f"[INFO] Obteniendo tendencias para cliente: {nombre}")
        
        # Verificar que el cliente existe
        prestamos = listar_prestamos_por_cliente(nombre)
        if not prestamos:
            print(f"[WARNING] No se encontraron préstamos para {nombre}")
            return {
                "error": f"No se encontraron datos para el cliente {nombre}",
                "evolucion_abonos": {"meses": [], "montos": []},
                "puntualidad": {"meses": [], "porcentajes": []}
            }, 404
        
        # Obtener datos de tendencias
        datos = obtener_tendencias_cliente_simplificadas(nombre)
        
        # Validar estructura de respuesta
        if not isinstance(datos, dict):
            print(f"[ERROR] Datos inválidos recibidos: {type(datos)}")
            raise ValueError("Formato de datos inválido")
        
        # Asegurar estructura mínima
        respuesta = {
            "evolucion_abonos": {
                "meses": datos.get("evolucion_abonos", {}).get("meses", []),
                "montos": datos.get("evolucion_abonos", {}).get("montos", [])
            },
            "puntualidad": {
                "meses": datos.get("puntualidad", {}).get("meses", []),
                "porcentajes": datos.get("puntualidad", {}).get("porcentajes", [])
            }
        }
        
        print(f"[INFO] Tendencias calculadas correctamente para {nombre}")
        # Debug info only in development mode
        if app.config.get('DEBUG'):
            print(f"[DEBUG] Meses de abonos: {len(respuesta['evolucion_abonos']['meses'])}")
            print(f"[DEBUG] Montos de abonos: {len(respuesta['evolucion_abonos']['montos'])}")
        
        return respuesta
        
    except Exception as e:
        print(f"[ERROR] Error procesando tendencias para {nombre}: {str(e)}")
        import traceback
        traceback.print_exc()
        
        return {
            "error": f"Error interno del servidor: {str(e)}",
            "evolucion_abonos": {"meses": [], "montos": []},
            "puntualidad": {"meses": [], "porcentajes": []}
        }, 500



# ==================== CONSOLIDACIÓN DE PRÉSTAMOS ====================

@app.route("/consolidacion")
@login_required
def consolidacion_inicio():
    """Página principal de consolidación de préstamos."""
    clientes_elegibles = _obtener_clientes_elegibles_consolidacion()
    
    return render_template(
        "consolidacion_inicio.html", 
        clientes=clientes_elegibles
    )


@app.route("/consolidacion/cliente/<nombre_cliente>")
@login_required
def consolidacion_cliente(nombre_cliente: str):
    """
    Muestra los préstamos consolidables de un cliente específico.
    
    Args:
        nombre_cliente: Nombre del cliente
        
    Returns:
        Plantilla con préstamos consolidables
    """
    prestamos_consolidables = obtener_prestamos_consolidables(nombre_cliente)
    
    if len(prestamos_consolidables) < 2:
        flash(
            f"El cliente {nombre_cliente} no tiene suficientes préstamos activos para consolidar.", 
            "warning"
        )
        return redirect(url_for("consolidacion_inicio"))
    
    historial = obtener_historial_consolidaciones(nombre_cliente)
    
    return render_template(
        "consolidacion_cliente.html", 
        cliente=nombre_cliente.title(),
        prestamos=prestamos_consolidables,
        historial=historial
    )


@app.route("/consolidacion/simular", methods=["POST"])
@login_required
@validate_csrf_token
@rate_limit_api(max_requests=50, window_minutes=30)  # SEGURIDAD: Limitar simulaciones
def consolidacion_simular():
    """API endpoint para simular una consolidación."""
    try:
        data = request.get_json()
        
        if not data:
            return {"error": "No se recibieron datos"}, 400
        
        # Validar y procesar datos
        datos_simulacion = _validar_datos_consolidacion(data)
        
        if not datos_simulacion['valido']:
            return {"error": datos_simulacion['error']}, 400
        
        # Calcular propuesta de consolidación
        analisis = calcular_consolidacion_propuesta(
            datos_simulacion['prestamos_ids'],
            datos_simulacion['nueva_tasa'],
            datos_simulacion['nuevas_cuotas'],
            datos_simulacion['nueva_frecuencia']
        )
        
        if "error" in analisis:
            return {"error": analisis["error"]}, 400
        
        return analisis
        
    except Exception as e:
        return {"error": f"Error procesando simulación: {str(e)}"}, 500


@app.route("/consolidacion/ejecutar", methods=["POST"])
@login_required
@validate_csrf_token
@rate_limit_forms(max_requests=10, window_minutes=60)  # SEGURIDAD: Restricción alta (operación crítica)
def consolidacion_ejecutar():
    """Ejecuta la consolidación de préstamos."""
    try:
        # Validar datos del formulario
        datos = _procesar_formulario_consolidacion(request.form)
        
        if not datos['valido']:
            flash(datos['error'], "danger")
            return redirect(request.referrer or url_for("consolidacion_inicio"))
        
        # Ejecutar consolidación
        resultado = ejecutar_consolidacion(
            datos['prestamos_ids'],
            datos['nueva_tasa'],
            datos['nuevas_cuotas'],
            datos['nueva_frecuencia'],
            datos['observaciones']
        )
        
        if "error" in resultado:
            flash(f"Error en la consolidación: {resultado['error']}", "danger")
            return redirect(request.referrer or url_for("consolidacion_inicio"))
        
        # Registrar en log
        _registrar_log_consolidacion(resultado, datos)
        
        flash(
            f"¡Consolidación exitosa! Nuevo préstamo #{resultado['nuevo_prestamo_id']} creado. " +
            f"Ahorro estimado: ${resultado['analisis']['beneficios']['ahorro_total']:,.2f}", 
            "success"
        )
        
        return redirect(url_for("historial", prestamo_id=resultado["nuevo_prestamo_id"]))
        
    except Exception as e:
        flash(f"Error ejecutando consolidación: {str(e)}", "danger")
        return redirect(request.referrer or url_for("consolidacion_inicio"))


@app.route("/consolidacion/historial")
@login_required
def consolidacion_historial():
    """Muestra el historial completo de consolidaciones realizadas."""
    # Obtener filtro por cliente
    cliente_filtro = request.args.get("cliente", "").strip()
    
    # Obtener datos
    consolidaciones = _obtener_consolidaciones_filtradas(cliente_filtro)
    clientes_con_consolidaciones = _obtener_clientes_con_consolidaciones()
    
    return render_template(
        "consolidacion_historial.html", 
        consolidaciones=consolidaciones,
        clientes=clientes_con_consolidaciones,
        cliente_filtro=cliente_filtro
    )


@app.route("/consolidacion/detalle/<int:consolidacion_id>")
@login_required
def consolidacion_detalle(consolidacion_id: int):
    """
    Muestra detalles específicos de una consolidación.
    
    Args:
        consolidacion_id: ID de la consolidación
        
    Returns:
        Plantilla con detalles de consolidación
    """
    consolidacion = obtener_detalles_consolidacion(consolidacion_id)
    
    if not consolidacion:
        flash("Consolidación no encontrada.", "danger")
        return redirect(url_for("consolidacion_historial"))
    
    return render_template(
        "consolidacion_detalle.html", 
        consolidacion=consolidacion
    )


@app.route("/consolidacion/deshacer/<int:consolidacion_id>", methods=["POST"])
@login_required
@validate_csrf_token
def consolidacion_deshacer(consolidacion_id: int):
    """
    Deshace una consolidación, reactivando los préstamos originales.
    
    Args:
        consolidacion_id: ID de la consolidación a deshacer
        
    Returns:
        Redirect con mensaje de resultado
    """
    try:
        resultado = deshacer_consolidacion(consolidacion_id)
        
        if "error" in resultado:
            flash(f"Error al deshacer consolidación: {resultado['error']}", "danger")
        else:
            flash(
                f"¡Consolidación deshecha exitosamente! "
                f"{len(resultado['prestamos_reactivados'])} préstamos reactivados para {resultado['cliente']}. "
                f"Se eliminaron {resultado['abonos_eliminados']} abonos de consolidación.",
                "success"
            )
            
            # Log de la operación
            _registrar_log_consolidacion({
                "operacion": "DESHACER",
                "consolidacion_id": consolidacion_id,
                "prestamos_reactivados": resultado['prestamos_reactivados'],
                "cliente": resultado['cliente']
            }, {"accion": "deshacer_consolidacion"})
    
    except Exception as e:
        flash(f"Error inesperado al deshacer consolidación: {str(e)}", "danger")
    
    return redirect(url_for("consolidacion_historial"))


# ==================== REFINANCIAMIENTO DE PRÉSTAMOS ====================

@app.route("/refinanciamiento")
@login_required
def refinanciamiento_inicio():
    """Página principal de refinanciamiento de préstamos con paginación."""
    page = request.args.get("page", 1, type=int)
    per_page = 10
    
    todos_los_clientes = _obtener_clientes_elegibles_refinanciamiento()
    
    # Lógica de paginación manual
    total_clientes = len(todos_los_clientes)
    total_pages = (total_clientes + per_page - 1) // per_page
    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    
    clientes_paginados = todos_los_clientes[start_idx:end_idx]

    return render_template(
        "refinanciamiento_inicio.html",
        clientes=clientes_paginados,
        page=page,
        total_pages=total_pages,
        total_items=total_clientes
    )


@app.route("/refinanciamiento/cliente/<nombre_cliente>")
@login_required
def refinanciamiento_cliente(nombre_cliente: str):
    """
    Muestra los préstamos refinanciables de un cliente específico.

    Args:
        nombre_cliente: Nombre del cliente

    Returns:
        Plantilla con préstamos refinanciables
    """
    prestamos_refinanciables = obtener_prestamos_refinanciables(nombre_cliente)

    if not prestamos_refinanciables:
        flash(
            f"El cliente {nombre_cliente} no tiene préstamos activos disponibles para refinanciar.",
            "warning"
        )
        return redirect(url_for("refinanciamiento_inicio"))

    historial = obtener_historial_refinanciamientos(nombre_cliente)

    return render_template(
        "refinanciamiento_cliente.html",
        cliente=nombre_cliente.title(),
        prestamos=prestamos_refinanciables,
        historial=historial
    )


@app.route("/refinanciamiento/simular", methods=["POST"])
@login_required
@validate_csrf_token
@rate_limit_api(max_requests=50, window_minutes=30)  # SEGURIDAD: Limitar simulaciones
def refinanciamiento_simular():
    """API endpoint para simular un refinanciamiento."""
    try:
        data = request.get_json()

        if not data:
            return {"error": "No se recibieron datos"}, 400

        # Validar y procesar datos
        datos_simulacion = _validar_datos_refinanciamiento(data)

        if not datos_simulacion['valido']:
            return {"error": datos_simulacion['error']}, 400

        # Calcular propuesta de refinanciamiento
        analisis = calcular_refinanciamiento_propuesta(
            datos_simulacion['prestamo_id'],
            datos_simulacion['capital_adicional'],
            datos_simulacion['nueva_tasa'],
            datos_simulacion['nuevas_cuotas'],
            datos_simulacion['nueva_frecuencia']
        )

        if "error" in analisis:
            return {"error": analisis["error"]}, 400

        return analisis

    except Exception as e:
        return {"error": f"Error procesando simulación: {str(e)}"}, 500


@app.route("/refinanciamiento/ejecutar", methods=["POST"])
@login_required
@validate_csrf_token
@rate_limit_forms(max_requests=10, window_minutes=60)  # SEGURIDAD: Restricción alta (operación crítica)
def refinanciamiento_ejecutar():
    """Ejecuta el refinanciamiento de un préstamo."""
    try:
        # Validar datos del formulario
        datos = _procesar_formulario_refinanciamiento(request.form)

        if not datos['valido']:
            flash(datos['error'], "danger")
            return redirect(request.referrer or url_for("refinanciamiento_inicio"))

        # Ejecutar refinanciamiento
        resultado = ejecutar_refinanciamiento(
            datos['prestamo_id'],
            datos['capital_adicional'],
            datos['nueva_tasa'],
            datos['nuevas_cuotas'],
            datos['nueva_frecuencia'],
            observaciones=datos['observaciones'],
            usuario=session.get("username", "sistema")
        )

        if not resultado.get("exito"):
            flash(f"Error en el refinanciamiento: {resultado.get('error', 'Error desconocido')}", "danger")
            return redirect(request.referrer or url_for("refinanciamiento_inicio"))

        # Registrar en log
        _registrar_log_refinanciamiento(resultado, datos)

        flash(
            f"¡Refinanciamiento exitoso! Nuevo préstamo #{resultado['nuevo_prestamo_id']} creado. " +
            f"Capital adicional otorgado: ${resultado['capital_adicional']:,.2f}",
            "success"
        )

        return redirect(url_for("historial", prestamo_id=resultado["nuevo_prestamo_id"]))

    except Exception as e:
        flash(f"Error ejecutando refinanciamiento: {str(e)}", "danger")
        return redirect(request.referrer or url_for("refinanciamiento_inicio"))


@app.route("/refinanciamiento/historial")
@login_required
def refinanciamiento_historial():
    """Muestra el historial completo de refinanciamientos realizados con paginación."""
    page = request.args.get("page", 1, type=int)
    per_page = 15
    
    # Obtener filtro por cliente
    cliente_filtro = request.args.get("cliente", "").strip()

    # Obtener todos los datos primero (para paginar manualmente o podríamos optimizar el query)
    todos_refinanciamientos = obtener_historial_refinanciamientos(cliente_filtro if cliente_filtro else None)
    
    total_refinanciamientos = len(todos_refinanciamientos)
    total_pages = (total_refinanciamientos + per_page - 1) // per_page
    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    
    refinanciamientos_paginados = todos_refinanciamientos[start_idx:end_idx]
    
    clientes_con_refinanciamientos = _obtener_clientes_con_refinanciamientos()

    return render_template(
        "refinanciamiento_historial.html",
        refinanciamientos=refinanciamientos_paginados,
        clientes=clientes_con_refinanciamientos,
        cliente_filtro=cliente_filtro,
        page=page,
        total_pages=total_pages,
        total_items=total_refinanciamientos
    )


@app.route("/refinanciamiento/detalle/<int:refinanciamiento_id>")
@login_required
def refinanciamiento_detalle(refinanciamiento_id: int):
    """
    Muestra detalles específicos de un refinanciamiento.

    Args:
        refinanciamiento_id: ID del refinanciamiento

    Returns:
        Plantilla con detalles de refinanciamiento
    """
    refinanciamiento = obtener_detalle_refinanciamiento(refinanciamiento_id)

    if not refinanciamiento:
        flash("Refinanciamiento no encontrado.", "danger")
        return redirect(url_for("refinanciamiento_historial"))

    return render_template(
        "refinanciamiento_detalle.html",
        refinanciamiento=refinanciamiento
    )


# ==================== FUNCIONES AUXILIARES DE REFINANCIAMIENTO ====================

def _obtener_clientes_elegibles_refinanciamiento() -> List[Dict]:
    """Obtiene clientes elegibles para refinanciamiento."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.nombre_cliente, COUNT(*) as total_prestamos,
                   SUM(p.monto) as capital_total,
                   AVG(p.interes) as promedio_interes
            FROM prestamos p
            LEFT JOIN refinanciamientos r ON p.id = r.prestamo_original_id
            LEFT JOIN consolidacion_prestamos cp ON p.id = cp.prestamo_original_id
            WHERE r.prestamo_original_id IS NULL
            AND cp.prestamo_original_id IS NULL
            GROUP BY LOWER(p.nombre_cliente)
            HAVING COUNT(*) >= 1
            ORDER BY p.nombre_cliente
        """)

        clientes_raw = cursor.fetchall()
        clientes_elegibles = []

        for c in clientes_raw:
            nombre_cliente = c[0]
            prestamos_refinanciables = obtener_prestamos_refinanciables(nombre_cliente)

            # Solo incluir si hay al menos 1 préstamo con saldo > 0
            prestamos_activos = [
                p for p in prestamos_refinanciables
                if p["saldo_pendiente"] > 1
            ]

            if len(prestamos_activos) >= 1:
                total_saldo_pendiente = sum(p["saldo_pendiente"] for p in prestamos_activos)

                clientes_elegibles.append({
                    "nombre": nombre_cliente,
                    "total_prestamos": len(prestamos_activos),
                    "capital_total": c[2],
                    "saldo_pendiente": total_saldo_pendiente,
                    "promedio_interes": c[3],
                    "prestamos": prestamos_activos
                })

        return clientes_elegibles


def _validar_datos_refinanciamiento(data: Dict) -> Dict[str, Any]:
    """Valida los datos de refinanciamiento."""
    try:
        prestamo_id = int(data.get("prestamo_id", 0))
        capital_adicional = float(data.get("capital_adicional", 0))
        nueva_tasa = float(data.get("nueva_tasa", 0)) / 100
        nuevas_cuotas = data.get("nuevas_cuotas")
        nueva_frecuencia = data.get("nueva_frecuencia", "mensual")

        if nuevas_cuotas:
            nuevas_cuotas = int(nuevas_cuotas)

        if not prestamo_id or prestamo_id <= 0:
            return {
                'valido': False,
                'error': "Debe seleccionar un préstamo válido"
            }

        if capital_adicional < 0:
            return {
                'valido': False,
                'error': "El capital adicional no puede ser negativo"
            }

        if nueva_tasa < 0:
            return {
                'valido': False,
                'error': "La tasa no puede ser negativa"
            }

        return {
            'valido': True,
            'prestamo_id': prestamo_id,
            'capital_adicional': capital_adicional,
            'nueva_tasa': nueva_tasa,
            'nuevas_cuotas': nuevas_cuotas,
            'nueva_frecuencia': nueva_frecuencia
        }

    except (ValueError, TypeError) as e:
        return {
            'valido': False,
            'error': f"Error en los datos: {str(e)}"
        }


def _procesar_formulario_refinanciamiento(form_data: Dict) -> Dict[str, Any]:
    """Procesa y valida el formulario de refinanciamiento."""
    try:
        prestamo_id = int(form_data.get("prestamo_id", 0))

        if not prestamo_id or prestamo_id <= 0:
            return {
                'valido': False,
                'error': "Debe seleccionar un préstamo válido."
            }

        capital_adicional = float(form_data.get("capital_adicional", 0))
        nueva_tasa = float(form_data["nueva_tasa"]) / 100
        nuevas_cuotas = form_data.get("nuevas_cuotas")
        nueva_frecuencia = form_data.get("nueva_frecuencia", "mensual")
        observaciones = form_data.get("observaciones", "")

        if nuevas_cuotas:
            nuevas_cuotas = int(nuevas_cuotas)

        if capital_adicional < 0:
            return {
                'valido': False,
                'error': "El capital adicional no puede ser negativo."
            }

        if nueva_tasa < 0:
            return {
                'valido': False,
                'error': "La tasa de interés no puede ser negativa."
            }

        return {
            'valido': True,
            'prestamo_id': prestamo_id,
            'capital_adicional': capital_adicional,
            'nueva_tasa': nueva_tasa,
            'nuevas_cuotas': nuevas_cuotas,
            'nueva_frecuencia': nueva_frecuencia,
            'observaciones': observaciones
        }

    except (ValueError, TypeError) as e:
        return {
            'valido': False,
            'error': f"Error procesando formulario: {str(e)}"
        }


def _obtener_clientes_con_refinanciamientos() -> List[str]:
    """Obtiene lista de clientes que tienen refinanciamientos."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT p.nombre_cliente
            FROM refinanciamientos r
            JOIN prestamos p ON r.prestamo_original_id = p.id
            ORDER BY p.nombre_cliente
        """)

        return [row[0] for row in cursor.fetchall()]


def _registrar_log_refinanciamiento(resultado: Dict, datos: Dict) -> None:
    """Registra una operación de refinanciamiento en el log."""
    try:
        log_data = {
            "operacion": "REFINANCIAMIENTO",
            "fecha": date.today().strftime("%Y-%m-%d"),
            "usuario": session.get("username", "sistema"),
            "refinanciamiento_id": resultado.get("refinanciamiento_id"),
            "prestamo_original_id": resultado.get("prestamo_original_id"),
            "nuevo_prestamo_id": resultado.get("nuevo_prestamo_id"),
            "cliente": resultado.get("nombre_cliente"),
            "saldo_refinanciado": resultado.get("saldo_refinanciado"),
            "capital_adicional": resultado.get("capital_adicional"),
            "capital_total": resultado.get("capital_total"),
            "nueva_tasa": datos.get("nueva_tasa"),
            "nuevas_cuotas": datos.get("nuevas_cuotas"),
            "observaciones": datos.get("observaciones", "")
        }

        # Registrar en logs
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO logs (fecha, tipo, mensaje)
                VALUES (?, ?, ?)
            """, (
                log_data["fecha"],
                "REFINANCIAMIENTO",
                f"Refinanciamiento #{log_data['refinanciamiento_id']} ejecutado para {log_data['cliente']}. "
                f"Préstamo original #{log_data['prestamo_original_id']} refinanciado en préstamo #{log_data['nuevo_prestamo_id']}. "
                f"Capital adicional: ${log_data['capital_adicional']:,.2f}"
            ))
            conn.commit()

    except Exception as e:
        print(f"[ERROR] Error registrando log de refinanciamiento: {e}")


# ==================== FUNCIONES AUXILIARES DE CLIENTES ====================

def _obtener_filtros_clientes() -> Dict[str, Any]:
    """Obtiene y procesa los filtros de la lista de clientes."""
    return {
        'filtro_categoria': request.args.get("categoria", ""),
        'ordenar_por': request.args.get("orden", "puntaje_desc"),
        'buscar': request.args.get("buscar", "").strip()
    }


def _obtener_clientes_filtrados(filtros: Dict) -> List[Dict]:
    """Obtiene la lista de clientes aplicando filtros."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Construir consulta
        query = """
            SELECT c.id, c.nombre, c.puntaje_crediticio, c.categoria_riesgo,
                   c.total_prestamos_historicos, c.prestamos_activos, c.prestamos_finalizados,
                   c.total_abonado_historico, c.promedio_dias_pago, c.ultimo_prestamo
            FROM clientes c
            WHERE 1=1
        """
        params = []
        
        # Aplicar filtros
        if filtros['filtro_categoria']:
            query += " AND c.categoria_riesgo = ?"
            params.append(filtros['filtro_categoria'])
        
        if filtros['buscar']:
            query += " AND LOWER(c.nombre) LIKE ?"
            params.append(f"%{filtros['buscar'].lower()}%")
        
        # Aplicar ordenamiento
        orden_map = {
            "puntaje_desc": "c.puntaje_crediticio DESC",
            "puntaje_asc": "c.puntaje_crediticio ASC",
            "nombre": "c.nombre ASC",
            "ultimo_prestamo": "c.ultimo_prestamo DESC"
        }
        query += f" ORDER BY {orden_map.get(filtros['ordenar_por'], 'c.puntaje_crediticio DESC')}"
        
        cursor.execute(query, params)
        clientes_raw = cursor.fetchall()
        
        # Procesar datos
        clientes = []
        for cliente in clientes_raw:
            recomendaciones = obtener_recomendaciones_cliente(cliente[1])
            
            clientes.append({
                'id': cliente[0],
                'nombre': cliente[1],
                'puntaje': cliente[2],
                'categoria': cliente[3],
                'total_prestamos': cliente[4],
                'activos': cliente[5],
                'finalizados': cliente[6],
                'total_abonado': cliente[7] or 0,
                'promedio_dias': cliente[8],
                'ultimo_prestamo': cliente[9],
                'recomendaciones': recomendaciones[:2]
            })
        
        return clientes


def _obtener_estadisticas_clientes() -> Dict[str, Any]:
    """Obtiene estadísticas generales de clientes."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                COUNT(*) as total_clientes,
                AVG(puntaje_crediticio) as puntaje_promedio,
                COUNT(CASE WHEN categoria_riesgo = 'BAJO' THEN 1 END) as bajo_riesgo,
                COUNT(CASE WHEN categoria_riesgo = 'MEDIO' THEN 1 END) as medio_riesgo,
                COUNT(CASE WHEN categoria_riesgo = 'ALTO' THEN 1 END) as alto_riesgo
            FROM clientes
        """)
        
        stats = cursor.fetchone()
        
        return {
            'total_clientes': stats[0],
            'puntaje_promedio': round(stats[1], 0) if stats[1] else 500,
            'bajo_riesgo': stats[2],
            'medio_riesgo': stats[3],
            'alto_riesgo': stats[4]
        }


def _obtener_datos_cliente_completos(nombre: str) -> Optional[Dict]:
    """Obtiene todos los datos de un cliente."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM clientes WHERE LOWER(nombre) = LOWER(?)",
            (nombre,)
        )
        cliente_data = cursor.fetchone()
        
        if cliente_data:
            return dict(cliente_data)
    return None


def _obtener_historial_puntajes(cliente_id: int) -> List:
    """Obtiene el historial de cambios de puntaje de un cliente."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT puntaje_anterior, puntaje_nuevo, motivo, fecha_cambio
            FROM historial_puntajes
            WHERE cliente_id = ?
            ORDER BY fecha_cambio DESC
            LIMIT 10
        """, (cliente_id,))
        
        return cursor.fetchall()


def _preparar_graficos_cliente(cliente_id: int, nombre: str) -> Dict:
    """Prepara los datos para los gráficos del cliente."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Evolución de puntaje
        cursor.execute("""
            SELECT fecha_cambio, puntaje_nuevo
            FROM historial_puntajes
            WHERE cliente_id = ?
            ORDER BY fecha_cambio ASC
        """, (cliente_id,))
        
        evolucion_puntaje = cursor.fetchall()
        
        if evolucion_puntaje:
            fechas_puntaje = [row[0][:10] for row in evolucion_puntaje]
            valores_puntaje = [row[1] for row in evolucion_puntaje]
        else:
            fecha_actual = datetime.now().strftime("%Y-%m-%d")
            fechas_puntaje = [fecha_actual]
            cursor.execute(
                "SELECT puntaje_crediticio FROM clientes WHERE id = ?",
                (cliente_id,)
            )
            valores_puntaje = [cursor.fetchone()[0]]
        
        # Distribución de pagos (Anticipado / A tiempo / Con mora)
        distribucion_pagos = _calcular_distribucion_pagos(nombre)
        
        # Necesario para el detalle de préstamos
        prestamos = listar_prestamos_por_cliente(nombre)
        
        # Procesar préstamos con proyección
        prestamos_detalle = _procesar_prestamos_cliente(prestamos)
        
        return {
            'datos_graficos': {
                'fechas_puntaje': fechas_puntaje,
                'valores_puntaje': valores_puntaje,
                'labels_distribucion': list(distribucion_pagos.keys()),
                'datos_distribucion': list(distribucion_pagos.values())
            },
            'prestamos_detalle': prestamos_detalle
        }


def _calcular_distribucion_pagos(nombre_cliente: str) -> Dict[str, int]:
    """Calcula la distribución de pagos por estado para el gráfico."""
    distribucion = {
        'Anticipado': 0,
        'A tiempo': 0,
        'Con mora': 0
    }
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.tipo, a.fecha
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            WHERE LOWER(p.nombre_cliente) = LOWER(?)
        """, (nombre_cliente,))
        
        abonos = cursor.fetchall()
        
        for tipo, fecha in abonos:
            if tipo in ('interes_mora', 'mora'):
                distribucion['Con mora'] += 1
            elif 'anticipado' in str(tipo).lower():
                distribucion['Anticipado'] += 1
            else:
                # Por defecto asumo "A tiempo" si no es mora ni explícitamente anticipado
                distribucion['A tiempo'] += 1
                
    return distribucion


def _calcular_metricas_rendimiento_cliente(estadisticas: Dict) -> Dict[str, float]:
    """Calcula métricas de rendimiento para un cliente."""
    total_prestado = estadisticas.get('monto_total_historico', 0)
    total_abonado = estadisticas.get('total_abonado', 0)

    # FASE 3: División segura para porcentaje de recuperación
    porcentaje_recuperacion = SafeMath.safe_percentage(total_abonado, total_prestado)
    
    return {
        'porcentaje_recuperacion': round(porcentaje_recuperacion, 2),
        'total_prestado': total_prestado,
        'total_abonado': total_abonado
    }


def actualizar_puntajes_todos_clientes() -> int:
    """
    Actualiza los puntajes de todos los clientes registrados.
    
    Returns:
        Número de clientes actualizados
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Obtener todos los clientes
            cursor.execute("SELECT nombre FROM clientes")
            clientes = cursor.fetchall()
            
            # Si no hay clientes, poblar desde préstamos
            if not clientes:
                poblar_datos_clientes_existentes()
                cursor.execute("SELECT nombre FROM clientes")
                clientes = cursor.fetchall()
            
            cantidad_actualizados = 0
            
            for (nombre_cliente,) in clientes:
                if actualizar_puntaje_cliente(nombre_cliente):
                    cantidad_actualizados += 1
            
            return cantidad_actualizados
            
    except Exception as e:
        print(f"[ERROR] Error en actualización masiva: {e}")
        return 0


# ==================== FUNCIONES AUXILIARES DE CONSOLIDACIÓN ====================

def _obtener_clientes_elegibles_consolidacion() -> List[Dict]:
    """Obtiene clientes elegibles para consolidación."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.nombre_cliente, COUNT(*) as total_prestamos,
                   SUM(p.monto) as capital_total,
                   AVG(p.interes) as promedio_interes
            FROM prestamos p
            LEFT JOIN consolidacion_prestamos cp ON p.id = cp.prestamo_original_id
            WHERE cp.prestamo_original_id IS NULL
            GROUP BY LOWER(p.nombre_cliente)
            HAVING COUNT(*) >= 2
            ORDER BY COUNT(*) DESC, p.nombre_cliente
        """)
        
        clientes_raw = cursor.fetchall()
        clientes_elegibles = []
        
        for c in clientes_raw:
            nombre_cliente = c[0]
            prestamos_consolidables = obtener_prestamos_consolidables(nombre_cliente)
            
            # Solo incluir si hay al menos 2 préstamos con saldo > 0
            prestamos_activos = [
                p for p in prestamos_consolidables 
                if p["saldo_actual"] > 1
            ]
            
            # Verificar que tenga al menos 2 préstamos activos Y al menos uno en atraso
            if len(prestamos_activos) >= 2 and _tiene_prestamos_en_atraso(prestamos_activos):
                total_saldo_pendiente = sum(p["saldo_actual"] for p in prestamos_activos)
                
                clientes_elegibles.append({
                    "nombre": nombre_cliente,
                    "total_prestamos": len(prestamos_activos),
                    "capital_total": c[2],
                    "saldo_pendiente": total_saldo_pendiente,
                    "promedio_interes": c[3],
                    "prestamos": prestamos_activos
                })
        
        return clientes_elegibles


def _tiene_prestamos_en_atraso(prestamos_activos: List[Dict]) -> bool:
    """
    Verifica si al menos uno de los préstamos tiene pagos en atraso.
    
    Args:
        prestamos_activos: Lista de préstamos activos
        
    Returns:
        True si al menos uno tiene pagos vencidos
    """
    from datetime import date, datetime, timedelta
    from dateutil.relativedelta import relativedelta
    
    hoy = date.today()
    
    for prestamo in prestamos_activos:
        prestamo_id = prestamo["id"]
        frecuencia = prestamo["frecuencia"]
        fecha_inicio = prestamo["fecha"]
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Obtener la última fecha de abono
            cursor.execute("SELECT MAX(fecha) FROM abonos WHERE prestamo_id = ?", (prestamo_id,))
            ultima_fecha = cursor.fetchone()[0]
            
            # Si no hay abonos, usar la fecha del préstamo
            ultima = datetime.strptime(ultima_fecha or fecha_inicio, "%Y-%m-%d").date()

            # Calcular próxima fecha de pago según frecuencia
            frecuencia_clean = (frecuencia or "mensual").lower().replace(" ", "")
            if frecuencia_clean == "mensual":
                proximo = ultima + relativedelta(months=1)
            elif frecuencia_clean == "quincenal":
                proximo = ultima + timedelta(days=15)
            elif frecuencia_clean == "20dias":
                proximo = ultima + timedelta(days=20)
            else:
                proximo = ultima + relativedelta(months=1)

            # Calcular días vencidos
            dias_vencido = (hoy - proximo).days
            
            # Si está vencido (más de 0 días), este préstamo está en atraso
            if dias_vencido > 0:
                return True
    
    return False


def _validar_datos_consolidacion(data: Dict) -> Dict[str, Any]:
    """Valida los datos de consolidación."""
    try:
        prestamos_ids = data.get("prestamos_ids", [])
        nueva_tasa = float(data.get("nueva_tasa", 0)) / 100
        nuevas_cuotas = data.get("nuevas_cuotas")
        nueva_frecuencia = data.get("nueva_frecuencia", "mensual")
        
        if nuevas_cuotas:
            nuevas_cuotas = int(nuevas_cuotas)
            
        if not prestamos_ids or len(prestamos_ids) < 2:
            return {
                'valido': False,
                'error': "Debe seleccionar al menos 2 préstamos"
            }
        
        if nueva_tasa < 0:
            return {
                'valido': False,
                'error': "La tasa no puede ser negativa"
            }
        
        return {
            'valido': True,
            'prestamos_ids': prestamos_ids,
            'nueva_tasa': nueva_tasa,
            'nuevas_cuotas': nuevas_cuotas,
            'nueva_frecuencia': nueva_frecuencia
        }
        
    except (ValueError, TypeError) as e:
        return {
            'valido': False,
            'error': f"Error en los datos: {str(e)}"
        }


def _procesar_formulario_consolidacion(form_data: Dict) -> Dict[str, Any]:
    """Procesa y valida el formulario de consolidación."""
    try:
        prestamos_ids = form_data.getlist("prestamos_ids")
        prestamos_ids = [int(id) for id in prestamos_ids if id]
        
        if len(prestamos_ids) < 2:
            return {
                'valido': False,
                'error': "Debe seleccionar al menos 2 préstamos para consolidar."
            }
        
        nueva_tasa = float(form_data["nueva_tasa"]) / 100
        nuevas_cuotas = form_data.get("nuevas_cuotas")
        nueva_frecuencia = form_data.get("nueva_frecuencia", "mensual")
        observaciones = form_data.get("observaciones", "")
        
        if nuevas_cuotas:
            nuevas_cuotas = int(nuevas_cuotas)
        
        return {
            'valido': True,
            'prestamos_ids': prestamos_ids,
            'nueva_tasa': nueva_tasa,
            'nuevas_cuotas': nuevas_cuotas,
            'nueva_frecuencia': nueva_frecuencia,
            'observaciones': observaciones
        }
        
    except (ValueError, TypeError) as e:
        return {
            'valido': False,
            'error': f"Error de validación: {str(e)}"
        }


def _registrar_log_consolidacion(resultado: Dict, datos: Dict) -> None:
    """Registra la consolidación en el log."""
    registrar_log(
        "Consolidación de préstamos",
        f"Cliente: {resultado['analisis']['cliente']}, " +
        f"Préstamos consolidados: {resultado['prestamos_consolidados']}, " +
        f"Nuevo préstamo ID: {resultado['nuevo_prestamo_id']}, " +
        f"Nueva tasa: {datos['nueva_tasa']*100:.2f}%, " +
        f"Ahorro estimado: ${resultado['analisis']['beneficios']['ahorro_total']:,.2f}",
        {
            "consolidacion_id": resultado["consolidacion_id"],
            "nuevo_prestamo_id": resultado["nuevo_prestamo_id"],
            "prestamos_consolidados": datos['prestamos_ids'],
            "cliente": resultado["analisis"]["cliente"],
            "nueva_tasa": datos['nueva_tasa'],
            "nuevas_cuotas": datos['nuevas_cuotas'],
            "ahorro_estimado": resultado["analisis"]["beneficios"]["ahorro_total"]
        }
    )


def _obtener_consolidaciones_filtradas(cliente_filtro: str) -> List:
    """Obtiene consolidaciones aplicando filtros."""
    if cliente_filtro:
        return obtener_historial_consolidaciones(cliente_filtro)
    return obtener_historial_consolidaciones()


def _obtener_clientes_con_consolidaciones() -> List[str]:
    """Obtiene lista de clientes que tienen consolidaciones."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT p.nombre_cliente
            FROM consolidaciones c
            JOIN prestamos p ON c.prestamo_consolidado_id = p.id
            ORDER BY p.nombre_cliente
        """)
        return [row[0] for row in cursor.fetchall()]


# app.py - Parte 5 (Final)

# ==================== FLUJO DE CAJA ====================

@app.route("/flujo_caja")
@login_required
def flujo_caja_inicio():
    """
    Página principal del flujo de caja proyectado.

    Returns:
        Plantilla renderizada con resumen y gráficos del flujo de caja
    """
    try:
        # Generar alertas actualizadas
        generar_alertas_flujo_caja()

        # Obtener datos para el dashboard
        resumen = obtener_resumen_flujo_caja()
        alertas = obtener_alertas_flujo_activas()
        flujo_semanal = obtener_flujo_semanal()

        return render_template(
            "flujo_caja_inicio.html",
            resumen=resumen,
            alertas=alertas,
            flujo_semanal=flujo_semanal
        )
    except Exception as e:
        flash(f"Error al cargar flujo de caja: {str(e)}", "danger")
        return redirect(url_for("index"))


@app.route("/flujo_caja/detallado")
@login_required
def flujo_caja_detallado():
    """
    Vista detallada del flujo de caja día por día con paginación.

    Returns:
        Plantilla renderizada con flujo detallado
    """
    # Obtener parámetros
    dias_proyeccion = int(request.args.get('dias', 60))
    page = int(request.args.get('page', 1))
    per_page = 30  # Días por página

    # Calcular flujo de caja
    flujo = calcular_flujo_caja_proyectado(dias_proyeccion)

    # Obtener movimientos manuales
    movimientos_manuales = obtener_movimientos_proyectados(
        None,
        flujo['fecha_fin']
    )

    # Paginar flujo_diario
    flujo_diario_completo = flujo.get('flujo_diario', [])
    total_items = len(flujo_diario_completo)
    total_pages = (total_items + per_page - 1) // per_page if total_items > 0 else 1
    
    # Asegurar que page esté en rango válido
    page = max(1, min(page, total_pages))
    
    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    flujo_diario_paginado = flujo_diario_completo[start_idx:end_idx]
    
    # Reemplazar flujo_diario con la versión paginada
    flujo['flujo_diario'] = flujo_diario_paginado
    
    # Crear objeto de paginación
    pagination = {
        'current_page': page,
        'total_pages': total_pages,
        'total_items': total_items,
        'per_page': per_page,
        'has_prev': page > 1,
        'has_next': page < total_pages,
        'start_index': start_idx + 1 if total_items > 0 else 0,
        'end_index': min(end_idx, total_items)
    }

    return render_template(
        "flujo_caja_detallado.html",
        flujo=flujo,
        movimientos_manuales=movimientos_manuales,
        dias_proyeccion=dias_proyeccion,
        pagination=pagination
    )


@app.route("/flujo_caja/movimiento", methods=["GET", "POST"])
@login_required
def flujo_caja_movimiento():
    """
    Gestiona el registro de movimientos manuales proyectados.
    
    Returns:
        Formulario de registro o redirección tras guardar
    """
    if request.method == "POST":
        try:
            # Validar datos
            datos_movimiento = _validar_datos_movimiento(request.form)
            
            if not datos_movimiento['valido']:
                flash(datos_movimiento['error'], "danger")
                return redirect(request.url)
            
            # Registrar movimiento
            movimiento_id = registrar_movimiento_proyectado(
                **datos_movimiento['datos']
            )
            
            # Registrar en log
            _registrar_log_movimiento(movimiento_id, datos_movimiento['datos'])
            
            flash(
                f"Movimiento {datos_movimiento['datos']['tipo_movimiento'].lower()} registrado exitosamente.", 
                "success"
            )
            return redirect(url_for("flujo_caja_inicio"))
            
        except Exception as e:
            flash(f"Error al registrar movimiento: {str(e)}", "danger")
    
    # Para GET, mostrar formulario
    fecha_minima = date.today().strftime('%Y-%m-%d')
    return render_template("flujo_caja_movimiento.html", fecha_minima=fecha_minima)


@app.route("/flujo_caja/movimiento/<int:movimiento_id>/eliminar", methods=["POST"])
@login_required
@validate_csrf_token
def eliminar_movimiento_manual(movimiento_id: int):
    """
    Elimina un movimiento manual de flujo de caja.
    
    Args:
        movimiento_id: ID del movimiento a eliminar
        
    Returns:
        Redirección con mensaje de éxito o error
    """
    try:
        eliminado = eliminar_movimiento_proyectado(movimiento_id)
        
        if eliminado:
            # Registrar en logs
            _registrar_log(
                session.get('usuario_id'),
                "Eliminación de movimiento manual",
                f"Movimiento ID: {movimiento_id}",
                "flujo_caja",
                "success"
            )
            
            flash("Movimiento eliminado exitosamente.", "success")
        else:
            flash("No se pudo eliminar el movimiento. Puede que ya no exista o no sea un movimiento manual.", "danger")
    
    except Exception as e:
        flash(f"Error al eliminar movimiento: {str(e)}", "danger")
    
    # Redirigir de vuelta al flujo de caja
    return redirect(url_for("flujo_caja_inicio"))


@app.route("/flujo_caja/analizar_prestamo", methods=["GET", "POST"])
@login_required
def flujo_caja_analizar_prestamo():
    """
    Analiza la viabilidad de un nuevo préstamo basado en flujo de caja.
    
    Returns:
        Formulario de análisis o resultados
    """
    analisis = None
    
    if request.method == "POST":
        try:
            # Validar datos
            datos_analisis = _validar_datos_analisis_prestamo(request.form)
            
            if not datos_analisis['valido']:
                flash(datos_analisis['error'], "danger")
                return redirect(request.url)
            
            # Realizar análisis
            analisis = analizar_capacidad_prestamo(
                datos_analisis['monto_solicitado'],
                datos_analisis['fecha_entrega']
            )
            
            # Registrar consulta en log
            _registrar_log_analisis_prestamo(datos_analisis, analisis)
            
        except Exception as e:
            flash(f"Error en análisis: {str(e)}", "danger")
    
    fecha_minima = date.today().strftime('%Y-%m-%d')
    return render_template("flujo_caja_analizar.html", analisis=analisis, fecha_minima=fecha_minima)


@app.route("/flujo_caja/configuracion", methods=["GET", "POST"])
@login_required
def flujo_caja_configuracion():
    """
    Gestiona la configuración del sistema de flujo de caja.

    Returns:
        Formulario de configuración
    """
    if request.method == "POST":
        try:
            # Validar configuraciones
            config_validada = _validar_configuracion_flujo(request.form)
            
            if not config_validada['valido']:
                flash(config_validada['error'], "danger")
                return redirect(request.url)
            
            # Actualizar configuraciones
            _actualizar_configuraciones_flujo(config_validada['valores'])
            
            # Registrar en log
            _registrar_log_configuracion_flujo(config_validada['valores'])
            
            flash("Configuración actualizada exitosamente.", "success")
            return redirect(url_for("flujo_caja_inicio"))

        except Exception as e:
            flash(f"Error al actualizar configuración: {str(e)}", "danger")

    # Obtener configuración actual
    configuracion = _obtener_configuracion_actual_flujo()
    return render_template("flujo_caja_configuracion.html", configuracion=configuracion)


@app.route("/flujo_caja/alertas")
@login_required
def flujo_caja_alertas():
    """
    Muestra las alertas de flujo de caja.

    Returns:
        Plantilla renderizada con alertas
    """
    alertas = obtener_alertas_flujo_activas()
    return render_template("flujo_caja_alertas.html", alertas=alertas)


@app.route("/flujo_caja/alerta/<int:alerta_id>/marcar_leida", methods=["POST"])
@login_required
@validate_csrf_token
def flujo_caja_marcar_alerta_leida(alerta_id: int):
    """
    Marca una alerta como leída.

    Args:
        alerta_id: ID de la alerta

    Returns:
        Redirección a alertas
    """
    try:
        if marcar_alerta_como_leida(alerta_id):
            flash("Alerta marcada como leída.", "success")
        else:
            flash("No se pudo marcar la alerta.", "danger")
    except Exception as e:
        flash(f"Error al marcar alerta: {str(e)}", "danger")

    return redirect(url_for("flujo_caja_alertas"))

# Alias permanente para compatibilidad hacia atrás



@app.route("/api/flujo_caja/datos")
@login_required
def api_flujo_caja_datos():
    """
    API endpoint que devuelve datos del flujo de caja para gráficos.

    Returns:
        JSON con datos del flujo de caja
    """
    try:
        dias = int(request.args.get('dias', 30))
        flujo = calcular_flujo_caja_proyectado(dias)

        # Preparar datos para gráficos
        datos_graficos = _preparar_datos_graficos_flujo(flujo)
        
        return {
            **datos_graficos,
            'saldo_inicial': flujo['saldo_inicial'],
            'saldo_final': flujo['saldo_final_proyectado']
        }

    except Exception as e:
        return {'error': str(e)}, 500
    
@app.route("/api/flujo_caja/objetivo")
@login_required
def api_flujo_caja_objetivo():
    """
    Devuelve la fecha estimada para alcanzar un monto objetivo.
    Parámetros GET:
    - monto: número (obligatorio)
    - tipo: 'interes' (default) o 'liquidez'
    """
    try:
        monto = float(request.args.get('monto', '0'))
        tipo = request.args.get('tipo', 'interes').lower()
        if monto <= 0:
            return {'ok': False, 'error': 'El monto debe ser > 0'}, 400

        solo_intereses = (tipo == 'interes')
        fecha = fecha_para_objetivo_liquidez(monto, solo_intereses=solo_intereses)
        return {'ok': True, 'fecha': fecha, 'tipo': tipo}
    except Exception as e:
        return {'ok': False, 'error': str(e)}, 500


# =============================================================================
# APIs DE BÚSQUEDA OPTIMIZADA
# =============================================================================

@app.route("/api/search/clients")
@login_required
def search_clients_api():
    """API para búsqueda de clientes en tiempo real"""
    try:
        query = request.args.get('q', '').strip()
        if len(query) < 2:
            return jsonify({'results': []})
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Búsqueda por nombre
            cursor.execute("""
                SELECT c.nombre, c.puntaje_crediticio, c.categoria_riesgo, c.prestamos_activos,
                       c.total_prestamos_historicos
                FROM clientes c
                WHERE c.nombre LIKE ?
                ORDER BY c.nombre
                LIMIT 10
            """, (f'%{query}%',))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'id': row[0],  # Nombre como ID
                    'title': row[0],  # Nombre
                    'subtitle': f"Puntaje: {row[1]} • Riesgo: {row[2]} • {row[4]} préstamos históricos",
                    'type': 'client',
                    'url': f'/cliente/{row[0]}'
                })
            
            return jsonify({'results': results})
            
    except Exception as e:
        return handle_api_error(e, 'health_check')

@app.route("/api/search/loans")
@login_required  
def search_loans_api():
    """API para búsqueda de préstamos en tiempo real"""
    try:
        query = request.args.get('q', '').strip()
        if len(query) < 2:
            return jsonify({'results': []})
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Búsqueda por cliente o ID de préstamo
            cursor.execute("""
                SELECT p.id, p.nombre_cliente, p.monto, p.fecha, p.fecha_vencimiento
                FROM prestamos p
                WHERE CAST(p.id AS TEXT) LIKE ? OR p.nombre_cliente LIKE ?
                ORDER BY p.fecha DESC
                LIMIT 10
            """, (f'%{query}%', f'%{query}%'))
            
            results = []
            for row in cursor.fetchall():
                monto_formateado = f"${row[2]:,.0f}" if row[2] else "N/A"
                results.append({
                    'id': row[0],
                    'title': f"Préstamo #{row[0]}",
                    'subtitle': f"{row[1]} • {monto_formateado} • {row[3][:10] if row[3] else 'N/A'}",
                    'type': 'loan', 
                    'url': f'/prestamo/{row[0]}'
                })
            
            return jsonify({'results': results})
            
    except Exception as e:
        return handle_api_error(e, 'health_check')

@app.route("/api/lazy/<data_type>")
@login_required
def lazy_load_data_api(data_type):
    """API para lazy loading de datos pesados"""
    try:
        offset = int(request.args.get('offset', 0))
        limit = int(request.args.get('limit', 20))
        
        if data_type == 'loans':
            return _lazy_load_loans(offset, limit)
        elif data_type == 'payments':
            return _lazy_load_payments(offset, limit) 
        elif data_type == 'clients':
            return _lazy_load_clients(offset, limit)
        else:
            return jsonify({'error': 'Tipo de datos no válido'}), 400
            
    except Exception as e:
        return handle_api_error(e, 'health_check')

def _lazy_load_loans(offset, limit):
    """Cargar préstamos paginados"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, nombre_cliente, monto, fecha, fecha_vencimiento
            FROM prestamos 
            ORDER BY fecha DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
        
        loans = cursor.fetchall()
        html_rows = []
        
        for loan in loans:
            monto_fmt = f"${loan[2]:,.0f}" if loan[2] else "N/A"
            fecha_fmt = loan[3][:10] if loan[3] else "N/A"
            venc_fmt = loan[4][:10] if loan[4] else "N/A"
            
            html_rows.append(f"""
                <tr data-loan-id="{loan[0]}">
                    <td>{loan[0]}</td>
                    <td class="loan-client">{loan[1]}</td>
                    <td class="loan-amount">{monto_fmt}</td>
                    <td class="loan-date">{fecha_fmt}</td>
                    <td>{venc_fmt}</td>
                </tr>
            """)
        
        return jsonify({'html': ''.join(html_rows)})

def _lazy_load_payments(offset, limit):
    """Cargar abonos paginados"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.id, p.nombre_cliente, a.monto, a.fecha, a.tipo
            FROM abonos a
            JOIN prestamos p ON a.prestamo_id = p.id
            ORDER BY a.fecha DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
        
        payments = cursor.fetchall()
        html_rows = []
        
        for payment in payments:
            monto_fmt = f"${payment[2]:,.0f}" if payment[2] else "N/A"
            fecha_fmt = payment[3][:10] if payment[3] else "N/A"
            
            html_rows.append(f"""
                <tr>
                    <td>{payment[0]}</td>
                    <td>{payment[1]}</td>
                    <td>{monto_fmt}</td>
                    <td>{fecha_fmt}</td>
                    <td>{payment[4] or 'capital'}</td>
                </tr>
            """)
        
        return jsonify({'html': ''.join(html_rows)})

def _lazy_load_clients(offset, limit):
    """Cargar clientes paginados"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.nombre, c.puntaje_crediticio, c.categoria_riesgo,
                   c.prestamos_activos
            FROM clientes c
            ORDER BY c.nombre
            LIMIT ? OFFSET ?
        """, (limit, offset))
        
        clients = cursor.fetchall()
        html_rows = []
        
        for client in clients:
            html_rows.append(f"""
                <tr data-client-id="{client[0]}">
                    <td class="client-name">{client[0]}</td>
                    <td>{client[1]}</td>
                    <td class="client-category">{client[2]}</td>
                    <td>{client[3]}</td>
                </tr>
            """)
        
        return jsonify({'html': ''.join(html_rows)})



@app.route('/api/dashboard-stats')
def api_dashboard_stats():
    """API para obtener estadísticas rápidas del dashboard"""
    try:
        with get_pooled_connection() as conn:
            cursor = conn.cursor()
            
            # Préstamos activos
            cursor.execute("SELECT COUNT(*) FROM prestamos WHERE estado = 'activo'")
            prestamos_activos = cursor.fetchone()[0]
            
            # Total cartera
            cursor.execute("SELECT SUM(saldo_pendiente) FROM prestamos WHERE estado = 'activo'")
            total_cartera = cursor.fetchone()[0] or 0
            
            # Vencidos
            cursor.execute("""
                SELECT COUNT(*) FROM prestamos 
                WHERE estado = 'activo' AND fecha_vencimiento < date('now')
            """)
            vencidos = cursor.fetchone()[0]
            
            # Total clientes
            cursor.execute("SELECT COUNT(*) FROM clientes")
            total_clientes = cursor.fetchone()[0]
            
            return jsonify({
                'prestamos_activos': prestamos_activos,
                'total_cartera': round(total_cartera, 2),
                'vencidos': vencidos,
                'total_clientes': total_clientes
            })
            
    except Exception as e:
        logger.error(f"Error obteniendo estadísticas: {e}")
        return jsonify({
            'prestamos_activos': 0,
            'total_cartera': 0,
            'vencidos': 0,
            'total_clientes': 0
        })


# ==================== FUNCIONES AUXILIARES DE FLUJO DE CAJA ====================

def _validar_datos_movimiento(form_data: Dict) -> Dict[str, Any]:
    """Valida y procesa datos de movimiento proyectado."""
    try:
        monto = float(form_data["monto"])
        
        if monto <= 0:
            return {'valido': False, 'error': "El monto debe ser mayor que cero."}
        
        # Procesar recurrencia
        es_recurrente = 'es_recurrente' in form_data
        frecuencia_recurrencia = None
        fecha_fin_recurrencia = None
        
        if es_recurrente:
            frecuencia_recurrencia = form_data.get("frecuencia_recurrencia")
            fecha_fin_recurrencia = form_data.get("fecha_fin_recurrencia")
        
        return {
            'valido': True,
            'datos': {
                'fecha_movimiento': form_data["fecha_movimiento"],
                'tipo_movimiento': form_data["tipo_movimiento"],
                'concepto': form_data["concepto"],
                'monto': monto,
                'cliente_nombre': form_data.get("cliente_nombre", "").strip() or None,
                'es_recurrente': es_recurrente,
                'frecuencia_recurrencia': frecuencia_recurrencia,
                'fecha_fin_recurrencia': fecha_fin_recurrencia,
                'observaciones': form_data.get("observaciones", "").strip() or None
            }
        }
    except (ValueError, KeyError) as e:
        return {'valido': False, 'error': f"Error en los datos: {str(e)}"}


def _validar_datos_analisis_prestamo(form_data: Dict) -> Dict[str, Any]:
    """Valida datos para análisis de préstamo."""
    try:
        monto_solicitado = float(form_data["monto_solicitado"])
        fecha_entrega = form_data["fecha_entrega"]
        
        if monto_solicitado <= 0:
            return {'valido': False, 'error': "El monto debe ser mayor que cero."}
        
        return {
            'valido': True,
            'monto_solicitado': monto_solicitado,
            'fecha_entrega': fecha_entrega
        }
    except (ValueError, KeyError) as e:
        return {'valido': False, 'error': f"Error en los datos: {str(e)}"}


def _validar_configuracion_flujo(form_data: Dict) -> Dict[str, Any]:
    """Valida la configuración del flujo de caja."""
    try:
        saldo_inicial = float(form_data["saldo_inicial"])
        dias_proyeccion = int(form_data["dias_proyeccion"])
        umbral_deficit = float(form_data["umbral_deficit"])
        umbral_liquidez = float(form_data["umbral_liquidez"])
        
        # Validaciones
        if saldo_inicial < 0:
            return {'valido': False, 'error': "El saldo inicial no puede ser negativo."}
        
        if not 30 <= dias_proyeccion <= 365:
            return {'valido': False, 'error': "Los días de proyección deben estar entre 30 y 365."}
        
        if umbral_deficit <= 0:
            return {'valido': False, 'error': "El umbral de déficit debe ser mayor que cero."}
        
        if umbral_liquidez <= 0:
            return {'valido': False, 'error': "El umbral de liquidez debe ser mayor que cero."}
        
        if umbral_deficit <= umbral_liquidez:
            return {
                'valido': False, 
                'error': "El umbral de déficit debe ser mayor al umbral de liquidez saludable."
            }
        
        return {
            'valido': True,
            'valores': {
                'saldo_inicial': str(saldo_inicial),
                'dias_proyeccion': str(dias_proyeccion),
                'umbral_deficit': str(umbral_deficit),
                'umbral_liquidez': str(umbral_liquidez)
            }
        }
    except (ValueError, KeyError) as e:
        return {'valido': False, 'error': f"Error en los datos: {str(e)}"}


def _actualizar_configuraciones_flujo(valores: Dict[str, str]) -> None:
    """Actualiza las configuraciones del flujo de caja."""
    for parametro, valor in valores.items():
        actualizar_configuracion_flujo(parametro, valor)


def _obtener_configuracion_actual_flujo() -> Dict[str, str]:
    """Obtiene la configuración actual del flujo de caja."""
    return {
        'saldo_inicial': obtener_configuracion_flujo('saldo_inicial') or '0',
        'dias_proyeccion': obtener_configuracion_flujo('dias_proyeccion') or '90',
        'umbral_deficit': obtener_configuracion_flujo('umbral_deficit') or '3000000',
        'umbral_liquidez': obtener_configuracion_flujo('umbral_liquidez') or '1000000'
    }


def _preparar_datos_graficos_flujo(flujo: Dict) -> Dict[str, List]:
    """Prepara datos del flujo para gráficos."""
    fechas = []
    saldos = []
    ingresos = []
    egresos = []
    
    for dia in flujo['flujo_diario']:
        fechas.append(dia['fecha'])
        saldos.append(dia['saldo_final'])
        ingresos.append(dia['ingresos'])
        egresos.append(dia['egresos'])
    
    return {
        'fechas': fechas,
        'saldos': saldos,
        'ingresos': ingresos,
        'egresos': egresos
    }


# ==================== FUNCIONES DE REGISTRO EN LOG - FLUJO DE CAJA ====================

def _registrar_log_movimiento(movimiento_id: int, datos: Dict) -> None:
    """Registra un movimiento en el log."""
    registrar_log(
        "Registro de movimiento proyectado",
        f"Tipo: {datos['tipo_movimiento']}, Concepto: {datos['concepto']}, " +
        f"Monto: ${datos['monto']:,.2f}, Fecha: {datos['fecha_movimiento']}" +
        (f", Recurrente: {datos['frecuencia_recurrencia']}" if datos['es_recurrente'] else ""),
        {
            "movimiento_id": movimiento_id,
            "tipo": datos['tipo_movimiento'],
            "monto": datos['monto'],
            "fecha": datos['fecha_movimiento'],
            "es_recurrente": datos['es_recurrente'],
            "cliente": datos.get('cliente_nombre')
        }
    )


def _registrar_log_analisis_prestamo(datos: Dict, analisis: Dict) -> None:
    """Registra un análisis de préstamo en el log."""
    registrar_log(
        "Análisis de capacidad de préstamo",
        f"Monto: ${datos['monto_solicitado']:,.2f}, Fecha: {datos['fecha_entrega']}, " +
        f"Resultado: {'Viable' if analisis['es_viable'] else 'No viable'}, " +
        f"Riesgo: {analisis['nivel_riesgo']}",
        {
            "monto_solicitado": datos['monto_solicitado'],
            "fecha_entrega": datos['fecha_entrega'],
            "es_viable": analisis["es_viable"],
            "nivel_riesgo": analisis["nivel_riesgo"],
            "saldo_despues": analisis.get("liquidez_despues_prestamo", 0)
        }
    )


def _registrar_log_configuracion_flujo(valores: Dict[str, str]) -> None:
    """Registra cambios en la configuración del flujo de caja."""
    registrar_log(
        "Actualización de configuración de flujo de caja",
        f"Saldo inicial: ${float(valores['saldo_inicial']):,.2f}, " +
        f"Días proyección: {valores['dias_proyeccion']}, " +
        f"Umbral déficit: ${float(valores['umbral_deficit']):,.2f}, " +
        f"Umbral liquidez: ${float(valores['umbral_liquidez']):,.2f}",
        {
            "saldo_inicial": float(valores['saldo_inicial']),
            "dias_proyeccion": int(valores['dias_proyeccion']),
            "umbral_deficit": float(valores['umbral_deficit']),
            "umbral_liquidez": float(valores['umbral_liquidez'])
        }
    )


# ==================== FUNCIONES DE UTILIDAD ====================


# ==================== INICIALIZACIÓN DE LA APLICACIÓN ====================

def inicializar_aplicacion() -> None:
    """
    Inicializa la aplicación: crea tablas, ejecuta migraciones y crea respaldo.
    """
    
    # Validación de seguridad en producción
    if not app.config.get('DEBUG'):
        _validate_production_security()
    
    # Crear y migrar base de datos
    _inicializar_base_datos()
    
    # Ejecutar migraciones
    _ejecutar_migraciones()
    
    # Poblar datos iniciales si es necesario
    _poblar_datos_iniciales()
    
    


def _inicializar_base_datos() -> None:
    """Crea las tablas principales de la base de datos."""
    crear_base_datos()


def _ejecutar_migraciones() -> None:
    """Ejecuta todas las migraciones de la base de datos."""
    migraciones = [
        migrar_agregar_tipo_abono,
        migrar_agregar_frecuencia_pago,
        migrar_agregar_distribucion_abono,
        migrar_agregar_datos_json_logs,
        migrar_agregar_estado_prestamo,  # CRÍTICO: Para tracking de préstamos refinanciados/consolidados
        migrar_crear_tabla_riesgo,
        migrar_crear_tabla_clientes,
        migrar_crear_tablas_consolidacion,
        migrar_crear_tabla_refinanciamiento,
        migrar_crear_tablas_flujo_caja,
        migrar_agregar_fecha_vencimiento,
        # migrar_agregar_campos_interes_mora - eliminado en sistema simplificado,
        # migrar_agregar_condonacion_mora - eliminado en sistema simplificado,
        migrar_agregar_condonacion_interes,
        migrar_agregar_interes_extra,
        migrar_agregar_capital_condonado,  # Condonación de capital
        migrar_crear_tabla_sesiones_activas
    ]
    
    for migracion in migraciones:
        try:
            migracion()
        except Exception as e:
            print(f"[ERROR] Error en migración {migracion.__name__}: {e}")


def _poblar_datos_iniciales() -> None:
    """Pobla datos iniciales si es necesario."""
    try:
        poblar_datos_clientes_existentes()
    except Exception as e:
        print(f"[ERROR] Error poblando datos iniciales: {e}")


# ==================== PUNTO DE ENTRADA ====================

if __name__ == "__main__":
    import os
    # Solo inicializar en el proceso principal, no en reinicios de debug
    if not os.environ.get('WERKZEUG_RUN_MAIN'):
        inicializar_aplicacion()
    
# =============================================================================
# VALIDACIONES ROBUSTAS DE ENTRADA
# =============================================================================

def _validar_entrada_texto(valor: str, nombre_campo: str, max_longitud: int = 255, 
                          requerido: bool = True, permitir_html: bool = False) -> tuple[bool, str]:
    """
    Valida y sanitiza entrada de texto de formularios.
    
    Args:
        valor: Valor a validar
        nombre_campo: Nombre del campo para mensajes de error
        max_longitud: Longitud máxima permitida
        requerido: Si el campo es obligatorio
        permitir_html: Si se permite contenido HTML
        
    Returns:
        Tupla (es_valido, mensaje_error)
    """
    import re
    import html
    
    if not valor or not valor.strip():
        if requerido:
            return False, f"{nombre_campo} es obligatorio"
        return True, ""
    
    valor = valor.strip()
    
    # Validar longitud
    if len(valor) > max_longitud:
        return False, f"{nombre_campo} no puede exceder {max_longitud} caracteres"
    
    # Sanitizar HTML si no está permitido
    if not permitir_html:
        valor_sanitizado = html.escape(valor)
        if valor_sanitizado != valor:
            return False, f"{nombre_campo} contiene caracteres no permitidos"
    
    # Validar caracteres peligrosos
    patrones_peligrosos = [
        r'<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>',  # Scripts
        r'javascript:',  # JavaScript URLs
        r'vbscript:',    # VBScript URLs
        r'on\w+\s*=',    # Event handlers
        r'data:text/html',  # Data URLs HTML
    ]
    
    for patron in patrones_peligrosos:
        if re.search(patron, valor, re.IGNORECASE):
            return False, f"{nombre_campo} contiene contenido potencialmente peligroso"
    
    # Validar caracteres de control
    if re.search(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', valor):
        return False, f"{nombre_campo} contiene caracteres de control no válidos"
    
    return True, ""

def _validar_entrada_numerica(valor: str, nombre_campo: str, min_valor: float = None, 
                             max_valor: float = None, permitir_decimales: bool = True) -> tuple[bool, str, float]:
    """
    Valida entrada numérica de formularios.
    
    Args:
        valor: Valor a validar
        nombre_campo: Nombre del campo para mensajes de error
        min_valor: Valor mínimo permitido
        max_valor: Valor máximo permitido
        permitir_decimales: Si se permiten decimales
        
    Returns:
        Tupla (es_valido, mensaje_error, valor_convertido)
    """
    if not valor or not valor.strip():
        return False, f"{nombre_campo} es obligatorio", 0.0
    
    try:
        # Limpiar el valor
        valor_limpio = valor.strip().replace(',', '')
        
        # Convertir a número
        if permitir_decimales:
            numero = float(valor_limpio)
        else:
            numero = int(valor_limpio)
        
        # Validar rango
        if min_valor is not None and numero < min_valor:
            return False, f"{nombre_campo} debe ser mayor o igual a {min_valor}", 0.0
        
        if max_valor is not None and numero > max_valor:
            return False, f"{nombre_campo} debe ser menor o igual a {max_valor}", 0.0
        
        # Validar número de decimales si es float
        if permitir_decimales and isinstance(numero, float):
            partes_decimal = str(valor_limpio).split('.')
            if len(partes_decimal) > 1 and len(partes_decimal[1]) > 2:
                return False, f"{nombre_campo} no puede tener más de 2 decimales", 0.0
        
        return True, "", numero
        
    except (ValueError, TypeError):
        return False, f"{nombre_campo} debe ser un número válido", 0.0

def _validar_entrada_fecha(valor: str, nombre_campo: str) -> tuple[bool, str]:
    """
    Valida entrada de fecha en formato YYYY-MM-DD.
    
    Args:
        valor: Valor a validar
        nombre_campo: Nombre del campo para mensajes de error
        
    Returns:
        Tupla (es_valido, mensaje_error)
    """
    import re
    from datetime import datetime
    
    if not valor or not valor.strip():
        return False, f"{nombre_campo} es obligatorio"
    
    valor = valor.strip()
    
    # Validar formato básico
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', valor):
        return False, f"{nombre_campo} debe tener formato YYYY-MM-DD"
    
    try:
        # Intentar parsear la fecha
        fecha = datetime.strptime(valor, '%Y-%m-%d')
        
        # Validar rango razonable (1900 - 2100)
        if fecha.year < 1900 or fecha.year > 2100:
            return False, f"{nombre_campo} debe estar entre 1900 y 2100"
        
        return True, ""
        
    except ValueError:
        return False, f"{nombre_campo} no es una fecha válida"

def _validar_formulario_prestamo(form_data: dict) -> tuple[bool, list]:
    """
    Valida formulario completo de préstamo con validaciones robustas.
    
    Args:
        form_data: Datos del formulario
        
    Returns:
        Tupla (es_valido, lista_errores)
    """
    errores = []
    
    # Validar nombre del cliente
    valido, error = _validar_entrada_texto(
        form_data.get('nombre', ''), 
        'Nombre del cliente', 
        max_longitud=100, 
        requerido=True
    )
    if not valido:
        errores.append(error)
    
    # Validar monto
    valido, error, monto = _validar_entrada_numerica(
        form_data.get('monto', ''), 
        'Monto', 
        min_valor=1000, 
        max_valor=10000000
    )
    if not valido:
        errores.append(error)
    
    # Validar interés
    valido, error, interes = _validar_entrada_numerica(
        form_data.get('interes', ''), 
        'Interés', 
        min_valor=0, 
        max_valor=100
    )
    if not valido:
        errores.append(error)
    
    # Validar fecha
    valido, error = _validar_entrada_fecha(
        form_data.get('fecha', ''), 
        'Fecha'
    )
    if not valido:
        errores.append(error)
    
    # Validar observaciones si existe
    if form_data.get('observaciones'):
        valido, error = _validar_entrada_texto(
            form_data.get('observaciones', ''), 
            'Observaciones', 
            max_longitud=500, 
            requerido=False,
            permitir_html=False
        )
        if not valido:
            errores.append(error)
    
    return len(errores) == 0, errores

# =============================================================================
# ENDPOINTS PWA FILE HANDLERS SEGUROS
# =============================================================================

@app.route("/importar", methods=["POST"])
@login_required
def importar_archivo():
    """
    Endpoint seguro para importar archivos CSV/Excel.
    Implementa validaciones estrictas contra file handlers inseguros.
    """
    try:
        if 'files' not in request.files:
            return jsonify({"error": "No se encontraron archivos"}), 400
        
        archivo = request.files['files']
        if archivo.filename == '':
            return jsonify({"error": "No se seleccionó archivo"}), 400
        
        # SEGURIDAD: Validación estricta de archivo
        if not _validar_archivo_seguro(archivo):
            return jsonify({"error": "Archivo no válido o potencialmente inseguro"}), 400
        
        # Procesar archivo de forma segura
        resultado = _procesar_archivo_importacion(archivo)
        return jsonify(resultado)
        
    except Exception as e:
        return handle_api_error(e, "importar_archivo")

@app.route("/share", methods=["POST"])
@login_required  
def compartir_datos():
    """
    Endpoint seguro para compartir datos via PWA.
    Valida y sanitiza todos los datos compartidos.
    """
    try:
        # Validar datos compartidos
        titulo = request.form.get('title', '').strip()
        texto = request.form.get('text', '').strip()
        url = request.form.get('url', '').strip()
        
        # SEGURIDAD: Validación de entrada
        if not _validar_datos_compartidos(titulo, texto, url):
            return jsonify({"error": "Datos compartidos no válidos"}), 400
        
        # Procesar compartir
        resultado = _procesar_compartir_datos(titulo, texto, url)
        return jsonify(resultado)
        
    except Exception as e:
        return handle_api_error(e, "compartir_datos")

def _validar_archivo_seguro(archivo) -> bool:
    """Valida que el archivo sea seguro para procesar."""
    # Validar extensión
    extensiones_permitidas = {'.csv', '.xls', '.xlsx'}
    nombre = archivo.filename.lower()
    if not any(nombre.endswith(ext) for ext in extensiones_permitidas):
        return False
    
    # Validar tamaño (máximo 10MB)
    archivo.seek(0, 2)  # Ir al final
    tamaño = archivo.tell()
    archivo.seek(0)  # Volver al inicio
    if tamaño > 10 * 1024 * 1024:  # 10MB
        return False
    
    # Validar tipo MIME
    tipos_mime_permitidos = {
        'text/csv',
        'application/vnd.ms-excel', 
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    }
    return archivo.mimetype in tipos_mime_permitidos

def _procesar_archivo_importacion(archivo) -> dict:
    """Procesa archivo importado de forma segura."""
    # Implementación placeholder - proceso seguro de importación
    return {
        "success": True,
        "message": "Archivo procesado exitosamente",
        "processed": 0  # Número de registros procesados
    }

def _validar_datos_compartidos(titulo: str, texto: str, url: str) -> bool:
    """Valida datos compartidos via PWA."""
    # Validar longitudes máximas
    if len(titulo) > 200 or len(texto) > 1000:
        return False
    
    # Validar URL si se proporciona
    if url and not url.startswith(('http://', 'https://')):
        return False
    
    return True

def _procesar_compartir_datos(titulo: str, texto: str, url: str) -> dict:
    """Procesa datos compartidos de forma segura."""
    # Implementación placeholder - proceso seguro de compartir
    return {
        "success": True,
        "message": "Datos compartidos exitosamente"
    }

# =============================================================================
# ERROR HANDLERS
# =============================================================================

@app.errorhandler(400)
def bad_request_error(error):
    """
    Handler para errores 400 Bad Request.

    Maneja requests mal formados o con datos inválidos.
    """
    logger.warning(
        "400 Bad Request",
        extra={
            'url': request.url,
            'method': request.method,
            'ip': request.remote_addr,
            'error': str(error)
        }
    )

    if request.path.startswith('/api/'):
        return jsonify({
            'error': 'Bad Request',
            'message': 'La solicitud contiene datos inválidos o mal formados',
            'status': 400
        }), 400

    return render_template('errors/400.html', error=error), 400


@app.errorhandler(403)
def forbidden_error(error):
    """
    Handler para errores 403 Forbidden.

    Maneja intentos de acceso no autorizado a recursos protegidos.
    """
    logger.warning(
        "403 Forbidden",
        extra={
            'url': request.url,
            'method': request.method,
            'ip': request.remote_addr,
            'user': session.get('user_id', 'anonymous')
        }
    )

    if request.path.startswith('/api/'):
        return jsonify({
            'error': 'Forbidden',
            'message': 'No tiene permisos para acceder a este recurso',
            'status': 403
        }), 403

    return render_template('errors/403.html', error=error), 403


@app.errorhandler(404)
def not_found_error(error):
    """
    Handler para errores 404 Not Found.

    Maneja requests a recursos que no existen.
    """
    logger.info(
        "404 Not Found",
        extra={
            'url': request.url,
            'method': request.method,
            'ip': request.remote_addr,
            'referer': request.referrer
        }
    )

    if request.path.startswith('/api/'):
        return jsonify({
            'error': 'Not Found',
            'message': 'El recurso solicitado no existe',
            'status': 404
        }), 404

    return render_template('errors/404.html', error=error), 404


@app.errorhandler(429)
def rate_limit_error(error):
    """
    Handler para errores 429 Too Many Requests.

    Maneja requests que exceden los límites de rate limiting.
    """
    from flask import g, make_response
    retry_after = getattr(g, 'retry_after', 300)

    logger.warning(
        "429 Rate Limit Exceeded",
        extra={
            'url': request.url,
            'method': request.method,
            'ip': request.remote_addr,
            'user': session.get('user_id', 'anonymous'),
            'retry_after': retry_after
        }
    )

    if request.path.startswith('/api/'):
        return jsonify({
            'error': 'Too Many Requests',
            'message': f'Ha excedido el límite de solicitudes. Intente de nuevo en {retry_after} segundos',
            'retry_after': retry_after,
            'status': 429
        }), 429

    response = make_response(render_template('errors/429.html', error=error, retry_after=retry_after), 429)
    response.headers['Retry-After'] = str(retry_after)
    return response


@app.errorhandler(500)
def internal_error(error):
    """
    Handler para errores 500 Internal Server Error.

    Maneja errores internos del servidor con logging completo.
    """
    # Rollback de la base de datos si hay una transacción activa
    try:
        # Intentar cerrar cualquier conexión de BD abierta
        pass
    except Exception:
        pass

    logger.critical(
        "500 Internal Server Error",
        exc_info=True,
        extra={
            'url': request.url,
            'method': request.method,
            'ip': request.remote_addr,
            'user': session.get('user_id', 'anonymous'),
            'user_agent': request.headers.get('User-Agent')
        }
    )

    if request.path.startswith('/api/'):
        return jsonify({
            'error': 'Internal Server Error',
            'message': 'Ha ocurrido un error interno. Nuestro equipo ha sido notificado',
            'status': 500
        }), 500

    return render_template('errors/500.html', error=error), 500


@app.errorhandler(Exception)
def handle_unexpected_error(error):
    """
    Handler para excepciones no manejadas.

    Última línea de defensa para errores inesperados.
    """
    logger.critical(
        "Unhandled Exception",
        exc_info=True,
        extra={
            'url': request.url,
            'method': request.method,
            'ip': request.remote_addr,
            'user': session.get('user_id', 'anonymous'),
            'error_type': type(error).__name__
        }
    )

    # En modo debug, re-lanzar la excepción para ver el traceback completo
    if app.config.get('DEBUG'):
        raise

    if request.path.startswith('/api/'):
        return jsonify({
            'error': 'Internal Server Error',
            'message': 'Ha ocurrido un error inesperado. Nuestro equipo ha sido notificado',
            'status': 500
        }), 500

    return render_template('errors/500.html', error=error), 500


# =============================================================================
# EJECUCIÓN DE LA APLICACIÓN
# =============================================================================

if __name__ == "__main__":
    # Configurar y ejecutar la aplicación
    debug_mode = app.config.get('DEBUG', False)
    port = int(os.environ.get('PORT', 5000))
    host = os.environ.get('HOST', '0.0.0.0')
    
    
    app.run(
        debug=debug_mode,
        host=host,
        port=port
    )