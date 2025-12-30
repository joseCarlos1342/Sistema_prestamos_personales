# -*- coding: utf-8 -*-
"""
API Blueprint - Endpoints REST API
===================================
Endpoints para búsqueda, lazy loading y estadísticas del dashboard.
"""

from flask import Blueprint, request, jsonify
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

def handle_api_error(e, endpoint="unknown"):
    """Maneja errores de API de forma segura."""
    import logging
    logging.error(f"API Error in {endpoint}: {str(e)}")
    return jsonify({'error': 'Error interno del servidor'}), 500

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
