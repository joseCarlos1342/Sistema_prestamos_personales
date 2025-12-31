# -*- coding: utf-8 -*-
"""
API Blueprint - Endpoints REST API
===================================
Endpoints para búsqueda, lazy loading y estadísticas del dashboard.
"""

from flask import Blueprint, request, jsonify
from flask_wtf.csrf import CSRFProtect
from functools import wraps

# =============================================================================
# NUEVOS MÓDULOS (Arquitectura Refactorizada)
# =============================================================================
from app.infrastructure.database.repositories import (
    get_loan_repository,
    get_payment_repository,
    get_client_repository
)
from app.domain.services import (
    get_financial_service,
    get_statistics_service
)
from app.infrastructure.security.auth import login_required

# Crear blueprint con prefijo /api
bp = Blueprint('api', __name__)

# Lista de vistas exentas de CSRF (se registran después)
_csrf_exempt_views = []

def csrf_exempt_api(f):
    """Marca una vista como exenta de verificación CSRF."""
    _csrf_exempt_views.append(f)
    return f

def get_csrf_exempt_views():
    """Retorna las vistas que deben ser exentas de CSRF."""
    return _csrf_exempt_views

def handle_api_error(e, endpoint="unknown"):
    """Maneja errores de API de forma segura."""
    import logging
    logging.error(f"API Error in {endpoint}: {str(e)}")
    return jsonify({'error': 'Error interno del servidor'}), 500

# =============================================================================
# PING / HEALTH CHECK
# =============================================================================

@bp.route("/ping")
@csrf_exempt_api
def api_ping():
    """Endpoint simple para verificar conexión (no requiere login)."""
    return jsonify({'pong': True, 'online': True})

# =============================================================================
# RUTAS DE BÚSQUEDA
# =============================================================================

@bp.route("/search/clients")
@login_required
def search_clients_api():
    """API para búsqueda de clientes en tiempo real."""
    client_repo = get_client_repository()
    try:
        query = request.args.get('q', '').strip()
        if len(query) < 2:
            return jsonify({'results': []})
        
        # El repositorio ya debería manejar la búsqueda si lo extendimos, 
        # o podemos usar búsqueda manual filtrada por ahora.
        clients = client_repo.get_all()
        filtered = [c for c in clients if query.lower() in c.nombre.lower()]
        
        results = []
        for c in filtered[:10]:
            results.append({
                'id': c.nombre,
                'title': c.nombre,
                'subtitle': f"Riesgo: {c.categoria_riesgo} • Score: {c.puntaje_crediticio}",
                'type': 'client',
                'url': f'/cliente/{c.nombre}'
            })
        
        return jsonify({'results': results})
            
    except Exception as e:
        return handle_api_error(e, 'search_clients')

@bp.route("/search/loans")
@login_required
def search_loans_api():
    """API para búsqueda de préstamos en tiempo real."""
    loan_repo = get_loan_repository()
    try:
        query = request.args.get('q', '').strip()
        if len(query) < 2:
            return jsonify({'results': []})
        
        # Búsqueda por ID o nombre cliente (CORREGIDO: nombre_cliente no cliente_nombre)
        loans = loan_repo.get_all()
        filtered = [l for l in loans if query.lower() in str(l.id) or query.lower() in l.nombre_cliente.lower()]
        
        results = []
        for l in filtered[:10]:
            monto_formateado = f"${l.monto:,.0f}" if l.monto else "N/A"
            fecha_str = l.fecha.isoformat() if l.fecha else "N/A"
            results.append({
                'id': l.id,
                'title': f"Préstamo #{l.id}",
                'subtitle': f"{l.nombre_cliente} • {monto_formateado} • {fecha_str[:10]}",
                'type': 'loan', 
                'url': f'/prestamo/{l.id}'
            })
        
        return jsonify({'results': results})
            
    except Exception as e:
        return handle_api_error(e, 'search_loans')

# =============================================================================
# LAZY LOADING
# =============================================================================

@bp.route("/lazy/<data_type>")
@login_required
def lazy_load_data_api(data_type):
    """API para lazy loading de datos paginados."""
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
        return handle_api_error(e, 'lazy_load')

def _lazy_load_loans(offset, limit):
    """Cargar préstamos paginados."""
    loan_repo = get_loan_repository()
    # Usar query directa o extender repo para paginación
    from app.infrastructure.database.connection import execute_query
    loans = execute_query("SELECT id, nombre_cliente, monto, fecha, fecha_vencimiento "
                         "FROM prestamos ORDER BY fecha DESC LIMIT ? OFFSET ?", (limit, offset))
    
    html_rows = []
    for l in loans:
        monto_fmt = f"${l[2]:,.0f}" if l[2] else "N/A"
        fecha_fmt = l[3][:10] if l[3] else "N/A"
        venc_fmt = l[4][:10] if l[4] else "N/A"
        
        html_rows.append(f"""
            <tr data-loan-id="{l[0]}">
                <td>{l[0]}</td>
                <td class="loan-client">{l[1]}</td>
                <td class="loan-amount">{monto_fmt}</td>
                <td class="loan-date">{fecha_fmt}</td>
                <td>{venc_fmt}</td>
            </tr>
        """)
    return jsonify({'html': ''.join(html_rows)})

def _lazy_load_payments(offset, limit):
    """Cargar abonos paginados."""
    from app.infrastructure.database.connection import execute_query
    payments = execute_query("SELECT a.id, p.nombre_cliente, a.monto, a.fecha, a.tipo "
                            "FROM abonos a JOIN prestamos p ON a.prestamo_id = p.id "
                            "ORDER BY a.fecha DESC LIMIT ? OFFSET ?", (limit, offset))
    
    html_rows = []
    for p in payments:
        monto_fmt = f"${p[2]:,.0f}" if p[2] else "N/A"
        fecha_fmt = p[3][:10] if p[3] else "N/A"
        html_rows.append(f"""
            <tr>
                <td>{p[0]}</td>
                <td>{p[1]}</td>
                <td>{monto_fmt}</td>
                <td>{fecha_fmt}</td>
                <td>{p[4] or 'capital'}</td>
            </tr>
        """)
    return jsonify({'html': ''.join(html_rows)})

def _lazy_load_clients(offset, limit):
    """Cargar clientes paginados."""
    from app.infrastructure.database.connection import execute_query
    clients = execute_query("SELECT nombre, puntaje_crediticio, categoria_riesgo, prestamos_activos "
                           "FROM clientes ORDER BY nombre LIMIT ? OFFSET ?", (limit, offset))
    
    html_rows = []
    for c in clients:
        html_rows.append(f"""
            <tr data-client-id="{c[0]}">
                <td class="client-name">{c[0]}</td>
                <td>{c[1]}</td>
                <td class="client-category">{c[2]}</td>
                <td>{c[3]}</td>
            </tr>
        """)
    return jsonify({'html': ''.join(html_rows)})

# =============================================================================
# ESTADÍSTICAS DASHBOARD
# =============================================================================

@bp.route('/dashboard-stats')
@login_required
def api_dashboard_stats():
    """API para obtener estadísticas rápidas del dashboard."""
    stats_svc = get_statistics_service()
    try:
        kpis = stats_svc.obtener_kpis_dashboard()
        # Buscar cliente top (puedes extender stats_svc o usar execute_query)
        from app.infrastructure.database.connection import execute_query
        top = execute_query("SELECT nombre_cliente FROM prestamos GROUP BY nombre_cliente "
                           "ORDER BY COUNT(*) DESC LIMIT 1", one=True)
        
        return jsonify({
            'prestamos_activos': kpis.get('prestamos_activos_conteo', 0),
            'total_inversion': kpis['inversion_total'],
            'cliente_destacado': top[0] if top else 'N/A'
        })
            
    except Exception as e:
        return handle_api_error(e, 'dashboard_stats')

@bp.route("/cliente/<nombre>/tendencias")
@login_required
def api_cliente_tendencias(nombre: str):
    """API endpoint que devuelve datos de tendencias."""
    # En un sistema real usaríamos un servicio dedicado.
    # Por ahora replicamos el comportamiento usando execute_query.
    from app.infrastructure.database.connection import execute_query
    try:
        # Evolución abonos (últimos 6 meses)
        abonos = execute_query("""
            SELECT strftime('%Y-%m', a.fecha) as mes, SUM(a.monto) 
            FROM abonos a JOIN prestamos p ON a.prestamo_id = p.id
            WHERE LOWER(p.nombre_cliente) = LOWER(?)
            GROUP BY mes ORDER BY mes DESC LIMIT 6
        """, (nombre,))
        
        # Invertir para gráfico ascendente
        meses = [row[0] for row in reversed(abonos)]
        montos = [row[1] for row in reversed(abonos)]
        
        return jsonify({
            "evolucion_abonos": {"meses": meses, "montos": montos},
            "puntualidad": {"meses": meses, "porcentajes": [100] * len(meses)}
        })
        
    except Exception as e:
        return handle_api_error(e, 'cliente_tendencias')

# =============================================================================
# SINCRONIZACIÓN OFFLINE PWA
# =============================================================================

@bp.route("/offline/loans")
@login_required
def get_offline_loans():
    """
    Retorna préstamos activos para almacenamiento offline.
    Incluye información necesaria para operar sin conexión.
    """
    loan_repo = get_loan_repository()
    financial_svc = get_financial_service()
    
    try:
        # Obtener préstamos activos
        loans = loan_repo.get_active_loans()
        
        loans_data = []
        for loan in loans:
            # Calcular saldo pendiente
            try:
                saldo_info = financial_svc.calcular_saldo_pendiente(loan.id)
                saldo_pendiente = float(saldo_info.total) if saldo_info else 0
            except Exception:
                saldo_pendiente = 0
            
            loans_data.append({
                'id': loan.id,
                'nombre_cliente': loan.nombre_cliente,
                'monto': float(loan.monto) if loan.monto else 0,
                'interes': float(loan.interes) if loan.interes else 0,
                'fecha': loan.fecha.isoformat() if loan.fecha else None,
                'fecha_vencimiento': loan.fecha_vencimiento.isoformat() if loan.fecha_vencimiento else None,
                'frecuencia_pago': loan.frecuencia_pago.value if hasattr(loan.frecuencia_pago, 'value') else (loan.frecuencia_pago or 'mensual'),
                'cuotas': loan.cuotas or 0,
                'saldo_pendiente': saldo_pendiente,
                'estado': 'activo' if saldo_pendiente > 0 else 'pagado',
                'observaciones': loan.observaciones or ''
            })
        
        from datetime import datetime
        return jsonify({
            'success': True,
            'version': datetime.utcnow().isoformat() + 'Z',
            'loans': loans_data,
            'count': len(loans_data)
        })
        
    except Exception as e:
        return handle_api_error(e, 'offline_loans')


@bp.route("/offline/clients")
@login_required
def get_offline_clients():
    """
    Retorna clientes con préstamos activos para consulta offline.
    """
    client_repo = get_client_repository()
    
    try:
        # Usar el método que ya calcula estadísticas en tiempo real
        clients_data = client_repo.get_all_with_stats()
        
        # Filtrar solo clientes con préstamos activos (como antes)
        filtered_clients = [c for c in clients_data if c.get('prestamos_activos', 0) > 0]
        
        from datetime import datetime
        return jsonify({
            'success': True,
            'version': datetime.utcnow().isoformat() + 'Z',
            'clients': filtered_clients,
            'count': len(filtered_clients)
        })
        
    except Exception as e:
        return handle_api_error(e, 'offline_clients')


@bp.route("/offline/sync-status")
@login_required
def get_sync_status():
    """Estado de sincronización y versión de datos."""
    from datetime import datetime
    
    try:
        loan_repo = get_loan_repository()
        client_repo = get_client_repository()
        
        loans_count = len(loan_repo.get_active_loans())
        clients_count = len(client_repo.get_all())
        
        return jsonify({
            'success': True,
            'server_time': datetime.utcnow().isoformat() + 'Z',
            'data_counts': {
                'loans': loans_count,
                'clients': clients_count
            }
        })
        
    except Exception as e:
        return handle_api_error(e, 'sync_status')


@bp.route("/offline/sync/loan", methods=['POST'])
@csrf_exempt_api
@login_required
def sync_offline_loan():
    """
    Sincroniza un préstamo creado offline.
    Recibe los datos del préstamo y lo crea en el servidor.
    """
    import logging
    loan_repo = get_loan_repository()
    
    try:
        data = request.get_json()
        logging.info(f"[Offline Sync] Recibido datos: {data}")
        
        if not data:
            logging.warning("[Offline Sync] No se recibieron datos JSON")
            return jsonify({'success': False, 'error': 'Datos requeridos'}), 400
        
        # Validar campos requeridos con logging detallado
        required = ['nombre_cliente', 'monto', 'interes', 'fecha']
        missing_fields = []
        for field in required:
            if field not in data:
                missing_fields.append(f"{field} (no existe)")
            elif not data[field] and data[field] != 0:
                missing_fields.append(f"{field} (vacío)")
        
        if missing_fields:
            error_msg = f"Campos faltantes: {', '.join(missing_fields)}"
            logging.warning(f"[Offline Sync] {error_msg}")
            return jsonify({'success': False, 'error': error_msg}), 400
        
        # Crear el préstamo (convertir cuotas 0 a None)
        cuotas_value = int(data.get('cuotas', 0))
        cuotas_final = None if cuotas_value <= 0 else cuotas_value
        
        prestamo_id = loan_repo.create_loan(
            nombre_cliente=data['nombre_cliente'],
            monto=float(data['monto']),
            interes=float(data['interes']) / 100 if float(data['interes']) > 1 else float(data['interes']),
            fecha=data['fecha'],
            observaciones=data.get('observaciones', ''),
            cuotas=cuotas_final,
            frecuencia_pago=data.get('frecuencia_pago', 'mensual'),
            fecha_vencimiento=data.get('fecha_vencimiento')
        )
        
        # Audit log
        from app.services.audit_manager import LogManager
        from app.infrastructure.logging.logger import logger
        
        LogManager.log_prestamo(prestamo_id, data, data.get('cuotas', 0))
        logger.log_business_event('prestamo_creado_offline', 'prestamo', 
                                  entity_id=prestamo_id, 
                                  cliente=data['nombre_cliente'], 
                                  monto=data['monto'])
        
        # Invalidar cache
        from app.services.cache_service import invalidate_dashboard_cache, invalidate_loan_cache
        invalidate_dashboard_cache()
        invalidate_loan_cache(prestamo_id)
        
        return jsonify({
            'success': True,
            'loan_id': prestamo_id,
            'message': 'Préstamo sincronizado correctamente',
            'offline_id': data.get('offline_id')  # Para mapeo en cliente
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'error': f'Error de validación: {str(e)}'}), 400
    except Exception as e:
        return handle_api_error(e, 'sync_loan')


@bp.route("/offline/sync/payment", methods=['POST'])
@csrf_exempt_api
@login_required
def sync_offline_payment():
    """
    Sincroniza un abono creado offline.
    """
    financial_svc = get_financial_service()
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'error': 'Datos requeridos'}), 400
        
        # Validar campos requeridos
        if not data.get('prestamo_id') or not data.get('monto'):
            return jsonify({'success': False, 'error': 'prestamo_id y monto son requeridos'}), 400
        
        from decimal import Decimal
        from datetime import date, datetime
        
        # Parsear fecha
        fecha = date.today()
        if data.get('fecha'):
            try:
                fecha = datetime.strptime(data['fecha'], '%Y-%m-%d').date()
            except ValueError:
                pass
        
        # Registrar abono
        abono_id = financial_svc.registrar_abono(
            prestamo_id=int(data['prestamo_id']),
            monto=Decimal(str(data['monto'])),
            fecha=fecha,
            observaciones=data.get('observaciones', 'Sincronizado desde modo offline'),
            tipo=data.get('tipo', 'capital')
        )
        
        # Audit log
        from app.services.audit_manager import LogManager
        from app.infrastructure.logging.logger import logger
        
        LogManager.log_abono(abono_id, data['prestamo_id'], 
                           data.get('nombre_cliente', ''), 
                           float(data['monto']), data)
        
        logger.log_business_event('abono_registrado_offline', 'abono', 
                                  entity_id=abono_id, 
                                  prestamo_id=data['prestamo_id'], 
                                  monto=float(data['monto']))
        
        # Invalidar cache
        from app.services.cache_service import invalidate_dashboard_cache, invalidate_loan_cache
        invalidate_dashboard_cache()
        invalidate_loan_cache(data['prestamo_id'])
        
        return jsonify({
            'success': True,
            'payment_id': abono_id,
            'message': 'Abono sincronizado correctamente',
            'offline_id': data.get('offline_id')
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'error': f'Error de validación: {str(e)}'}), 400
    except Exception as e:
        return handle_api_error(e, 'sync_payment')
