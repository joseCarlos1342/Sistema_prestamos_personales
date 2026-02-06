# -*- coding: utf-8 -*-
"""
API Blueprint - Endpoints REST API
===================================
Endpoints para búsqueda, lazy loading y estadísticas del dashboard.
"""

from flask import Blueprint, request, jsonify

# =============================================================================
# NUEVOS MÓDULOS (Arquitectura Refactorizada)
# =============================================================================
from app.infrastructure.database.repositories import (
    get_loan_repository,
    get_client_repository,
)
from app.domain.services import get_financial_service, get_statistics_service
from app.infrastructure.security.auth import login_required

# Crear blueprint con prefijo /api
bp = Blueprint("api", __name__)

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
    return jsonify({"error": "Error interno del servidor"}), 500


# =============================================================================
# PING / HEALTH CHECK
# =============================================================================


@bp.route("/ping")
@csrf_exempt_api
def api_ping():
    """Endpoint simple para verificar conexión (no requiere login)."""
    return jsonify({"pong": True, "online": True})


# =============================================================================
# RUTAS DE BÚSQUEDA
# =============================================================================


@bp.route("/search/clients")
@login_required
def search_clients_api():
    """API para búsqueda de clientes en tiempo real."""
    client_repo = get_client_repository()
    try:
        query = request.args.get("q", "").strip()
        if len(query) < 2:
            return jsonify({"results": []})

        # El repositorio ya debería manejar la búsqueda si lo extendimos,
        # o podemos usar búsqueda manual filtrada por ahora.
        clients = client_repo.get_all()
        filtered = [c for c in clients if query.lower() in c.nombre.lower()]

        results = []
        for c in filtered[:10]:
            results.append(
                {
                    "id": c.nombre,
                    "title": c.nombre,
                    "subtitle": f"Riesgo: {c.categoria_riesgo} • Score: {c.puntaje_crediticio}",
                    "type": "client",
                    "url": f"/cliente/{c.nombre}",
                }
            )

        return jsonify({"results": results})

    except Exception as e:
        return handle_api_error(e, "search_clients")


@bp.route("/search/loans")
@login_required
def search_loans_api():
    """API para búsqueda de préstamos en tiempo real."""
    loan_repo = get_loan_repository()
    try:
        query = request.args.get("q", "").strip()
        if len(query) < 2:
            return jsonify({"results": []})

        # Búsqueda por ID o nombre cliente (CORREGIDO: nombre_cliente no cliente_nombre)
        loans = loan_repo.get_all()
        filtered = [
            loan
            for loan in loans
            if query.lower() in str(loan.id)
            or query.lower() in loan.nombre_cliente.lower()
        ]

        results = []
        for loan in filtered[:10]:
            m_formated = f"${loan.monto:,.0f}" if loan.monto else "N/A"
            f_str = loan.fecha.isoformat() if loan.fecha else "N/A"
            results.append(
                {
                    "id": loan.id,
                    "title": f"Préstamo #{loan.id}",
                    "subtitle": f"{loan.nombre_cliente} • {m_formated} • {f_str[:10]}",
                    "type": "loan",
                    "url": f"/prestamo/{loan.id}",
                }
            )

        return jsonify({"results": results})

    except Exception as e:
        return handle_api_error(e, "search_loans")


# =============================================================================
# LAZY LOADING
# =============================================================================


@bp.route("/lazy/<data_type>")
@login_required
def lazy_load_data_api(data_type):
    """API para lazy loading de datos paginados."""
    try:
        offset = int(request.args.get("offset", 0))
        limit = int(request.args.get("limit", 20))
        last_id = request.args.get("last_id")
        last_val = request.args.get("last_val")

        if data_type == "loans":
            return _lazy_load_loans(offset, limit, last_id)
        elif data_type == "payments":
            return _lazy_load_payments(offset, limit, last_id)
        elif data_type == "clients":
            return _lazy_load_clients(offset, limit, last_val)
        elif data_type == "consolidations":
            return _lazy_load_consolidations(offset, limit, last_id)
        elif data_type == "cashflow":
            return _lazy_load_cashflow(offset, limit)
        elif data_type == "calendar":
            return _lazy_load_calendar(offset, limit)
        else:
            return jsonify({"error": "Tipo de datos no válido"}), 400

    except Exception as e:
        return handle_api_error(e, "lazy_load")


def _lazy_load_loans(offset, limit, last_id=None):
    """Cargar préstamos paginados usando cursor sobre ID."""
    from app.infrastructure.database.connection import execute_query

    if last_id:
        query = (
            "SELECT id, nombre_cliente, monto, fecha, fecha_vencimiento "
            "FROM prestamos WHERE id < ? ORDER BY id DESC LIMIT ?"
        )
        params = (last_id, limit)
    else:
        query = (
            "SELECT id, nombre_cliente, monto, fecha, fecha_vencimiento "
            "FROM prestamos ORDER BY id DESC LIMIT ? OFFSET ?"
        )
        params = (limit, offset)

    loans = execute_query(query, params)

    html_rows = []
    for loan in loans:
        monto_fmt = f"${loan[2]:,.0f}" if loan[2] else "N/A"
        fecha_fmt = loan[3][:10] if loan[3] else "N/A"
        venc_fmt = loan[4][:10] if loan[4] else "N/A"

        html_rows.append(
            f"""
            <tr data-loan-id="{loan[0]}">
                <td>{loan[0]}</td>
                <td class="loan-client">{loan[1]}</td>
                <td class="loan-amount">{monto_fmt}</td>
                <td class="loan-date">{fecha_fmt}</td>
                <td>{venc_fmt}</td>
            </tr>
        """
        )
    return jsonify({"html": "".join(html_rows)})


def _lazy_load_payments(offset, limit, last_id=None):
    """Cargar abonos paginados usando cursor."""
    from app.infrastructure.database.connection import execute_query

    if last_id:
        query = (
            "SELECT a.id, p.nombre_cliente, a.monto, a.fecha, a.tipo "
            "FROM abonos a JOIN prestamos p ON a.prestamo_id = p.id "
            "WHERE a.id < ? ORDER BY a.id DESC LIMIT ?"
        )
        params = (last_id, limit)
    else:
        query = (
            "SELECT a.id, p.nombre_cliente, a.monto, a.fecha, a.tipo "
            "FROM abonos a JOIN prestamos p ON a.prestamo_id = p.id "
            "ORDER BY a.fecha DESC LIMIT ? OFFSET ?"
        )
        params = (limit, offset)

    payments = execute_query(query, params)

    html_rows = []
    for payment in payments:
        monto_fmt = f"${payment[2]:,.0f}" if payment[2] else "N/A"
        fecha_fmt = payment[3][:10] if payment[3] else "N/A"
        html_rows.append(
            f"""
            <tr data-payment-id="{payment[0]}">
                <td>{payment[0]}</td>
                <td>{payment[1]}</td>
                <td>{monto_fmt}</td>
                <td>{fecha_fmt}</td>
                <td>{payment[4] or 'capital'}</td>
            </tr>
        """
        )
    return jsonify({"html": "".join(html_rows)})


def _lazy_load_clients(offset, limit, last_val=None):
    """Cargar clientes paginados usando cursor sobre nombre."""
    from app.infrastructure.database.connection import execute_query

    if last_val:
        query = (
            "SELECT nombre, puntaje_crediticio, categoria_riesgo, prestamos_activos "
            "FROM clientes WHERE nombre > ? ORDER BY nombre LIMIT ?"
        )
        params = (last_val, limit)
    else:
        query = (
            "SELECT nombre, puntaje_crediticio, categoria_riesgo, prestamos_activos "
            "FROM clientes ORDER BY nombre LIMIT ? OFFSET ?"
        )
        params = (limit, offset)

    clients = execute_query(query, params)

    html_rows = []
    for client in clients:
        html_rows.append(
            f"""
            <tr data-client-name="{client[0]}">
                <td class="client-name">{client[0]}</td>
                <td>{client[1]}</td>
                <td class="client-category">{client[2]}</td>
                <td>{client[3]}</td>
            </tr>
        """
        )
    return jsonify({"html": "".join(html_rows)})


def _lazy_load_consolidations(offset, limit, last_id=None):
    """Cargar consolidaciones paginadas usando cursor."""
    from app.infrastructure.database.connection import execute_query

    if last_id:
        query = """
            SELECT id, fecha, cliente, total_prestamos_originales, prestamo_consolidado_id,
                   saldo_original, nuevo_capital, nueva_tasa, ahorro_estimado, reduccion_cuota
            FROM consolidaciones WHERE id < ? ORDER BY id DESC LIMIT ?
        """
        params = (last_id, limit)
    else:
        query = """
            SELECT id, fecha, cliente, total_prestamos_originales, prestamo_consolidado_id,
                   saldo_original, nuevo_capital, nueva_tasa, ahorro_estimado, reduccion_cuota
            FROM consolidaciones ORDER BY id DESC LIMIT ? OFFSET ?
        """
        params = (limit, offset)

    consolidaciones = execute_query(query, params)

    html_rows = []
    for c in consolidaciones:
        ahorro_class = "monto--success" if c[8] > 0 else "monto--muted"
        r_class = (
            "monto--success"
            if c[9] > 0
            else ("monto--danger" if c[9] < 0 else "monto--muted")
        )
        r_val = f"${abs(c[9]):,.2f}" if c[9] != 0 else "$0.00"

        html_rows.append(
            f"""
            <tr data-consolidation-id="{c[0]}">
                <td data-label="Fecha"><time datetime="{c[1]}">{c[1]}</time></td>
                <td data-label="Cliente"><strong>{c[2]}</strong></td>
                <td data-label="Préstamos"><span class="badge badge--primary">{c[3]}</span></td>
                <td data-label="ID Nuevo">
                    <a href="/prestamo/{c[4]}/historial" class="link-prestamo">#{c[4]}</a>
                </td>
                <td data-label="Saldo Original"><span class="monto">${c[5]:,.2f}</span></td>
                <td data-label="Nuevo Capital"><span class="monto">${c[6]:,.2f}</span></td>
                <td data-label="Tasa">{(c[7] * 100):.2f}%</td>
                <td data-label="Ahorro">
                    <span class="monto {ahorro_class}">${c[8]:,.2f}</span>
                </td>
                <td data-label="Reducción">
                    <span class="monto {r_class}">{r_val}</span>
                </td>
                <td data-label="Acciones">
                    <div class="btn-group btn-group--compact">
                        <a href="/consolidacion/detalle/{c[0]}" class="btn-historial-action">
                            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"></path><circle cx="12" cy="12" r="3"></circle></svg>
                        </a>
                        <button type="button" onclick="confirmarDeshacerConsolidacion({c[0]}, '{c[2]}', {c[3]})" class="btn-historial-action btn-historial-action--danger">
                            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"></path><path d="M3 3v5h5"></path></svg>
                        </button>
                    </div>
                </td>
            </tr>
        """
        )
    return jsonify({"html": "".join(html_rows)})


def _lazy_load_cashflow(offset, limit):
    """Cargar flujo de caja diario paginado."""
    from app.domain.services import get_statistics_service

    stats_svc = get_statistics_service()
    hoja_flujo = stats_svc.generar_flujo_caja_detallado(dias_proyeccion=180)

    start = offset
    end = offset + limit
    dias_slice = hoja_flujo["flujo_diario"][start:end]

    html_rows = []
    for dia in dias_slice:
        if dia["ingresos"] > 0 or dia["egresos"] > 0:
            d_class = "row-deficit" if dia["saldo_final"] < 0 else "row-active"
            ing_fmt = f"+${dia['ingresos']:,.2f}" if dia["ingresos"] > 0 else "—"
            egr_fmt = f"-${dia['egresos']:,.2f}" if dia["egresos"] > 0 else "—"

            m_html = ""
            if dia["movimientos"]:
                for mov in dia["movimientos"][:2]:
                    m_html += (
                        f'<span class="movimiento-badge '
                        f'movimiento-badge--{mov["tipo"].lower()}" '
                        f'title="{mov["concepto"]}">{mov["concepto"][:20]}</span>'
                    )
                if len(dia["movimientos"]) > 2:
                    m_html += f'<span class="movimiento-badge movimiento-badge--more">+{len(dia["movimientos"]) - 2} más</span>'
            else:
                m_html = '<span class="no-movimientos">—</span>'

            html_rows.append(
                f"""
                <tr class="{d_class}">
                    <td class="col-fecha"><time datetime="{dia['fecha']}">{dia['fecha']}</time></td>
                    <td class="col-monto">${dia['saldo_inicial']:,.2f}</td>
                    <td class="col-monto {'text-success' if dia['ingresos'] > 0 else ''}">{ing_fmt}</td>
                    <td class="col-monto {'text-danger' if dia['egresos'] > 0 else ''}">{egr_fmt}</td>
                    <td class="col-monto col-saldo-final {'text-danger' if dia['saldo_final'] < 0 else ''}">${dia['saldo_final']:,.2f}</td>
                    <td class="col-movimientos"><div class="movimientos-list">{m_html}</div></td>
                </tr>
            """
            )

    return jsonify({"html": "".join(html_rows)})


def _lazy_load_calendar(offset, limit):
    """Cargar eventos del calendario paginados."""
    from app.blueprints.dashboard import _generar_datos_calendario_avanzado_v2

    filtro_cliente = request.args.get("cliente", "")
    filtro_estado = request.args.get("estado", "")

    datos = _generar_datos_calendario_avanzado_v2(filtro_cliente, filtro_estado)
    eventos = datos.get("eventos_detallados", [])

    start = offset
    end = offset + limit
    eventos_slice = eventos[start:end]

    html_rows = []
    for e in eventos_slice:
        diff = e["dias_diferencia"]
        d_info = (
            f"En {diff} días"
            if diff > 0
            else (f"Hace {abs(diff)} días" if diff < 0 else "Hoy")
        )

        html_rows.append(
            f"""
            <tr class="fila-evento evento-{e['estado']}">
                <td class="estado-cell" data-label="Estado">
                    <span class="estado-badge estado-{e['estado']}">
                        {'🚨' if e['estado'] == 'vencido' else ('⚠️' if e['estado'] == 'proximo' else '📅')} {e['estado'].title()}
                    </span>
                </td>
                <td class="fecha-cell" data-label="Fecha">
                    <time datetime="{e['fecha']}">{e['fecha_formateada']}</time>
                    <small class="dias-info">{d_info}</small>
                </td>
                <td class="cliente-cell" data-label="Cliente"><strong>{e['cliente']}</strong></td>
                <td class="prestamo-cell" data-label="Préstamo ID">
                    <a href="/prestamo/{e['prestamo_id']}/historial" class="link-prestamo">#{e['prestamo_id']}</a>
                </td>
                <td class="saldo-cell" data-label="Saldo">${e['saldo']:,.2f}</td>
                <td class="td-frecuencia" data-label="Frecuencia">{e['frecuencia'].title()}</td>
            </tr>
        """
        )

    return jsonify({"html": "".join(html_rows)})


# =============================================================================
# ESTADÍSTICAS DASHBOARD
# =============================================================================


@bp.route("/dashboard-stats")
@login_required
def api_dashboard_stats():
    """API para obtener estadísticas rápidas del dashboard."""
    stats_svc = get_statistics_service()
    try:
        kpis = stats_svc.obtener_kpis_dashboard()
        # Buscar cliente top (puedes extender stats_svc o usar execute_query)
        from app.infrastructure.database.connection import execute_query

        top = execute_query(
            "SELECT nombre_cliente FROM prestamos GROUP BY nombre_cliente "
            "ORDER BY COUNT(*) DESC LIMIT 1",
            one=True,
        )

        return jsonify(
            {
                "prestamos_activos": kpis.get("prestamos_activos_conteo", 0),
                "total_inversion": kpis["inversion_total"],
                "cliente_destacado": top[0] if top else "N/A",
            }
        )

    except Exception as e:
        return handle_api_error(e, "dashboard_stats")


@bp.route("/cliente/<nombre>/tendencias")
@login_required
def api_cliente_tendencias(nombre: str):
    """API endpoint que devuelve datos de tendencias."""
    # En un sistema real usaríamos un servicio dedicado.
    # Por ahora replicamos el comportamiento usando execute_query.
    from app.infrastructure.database.connection import execute_query

    try:
        # Evolución abonos (últimos 6 meses)
        abonos = execute_query(
            """
            SELECT strftime('%Y-%m', a.fecha) as mes, SUM(a.monto)
            FROM abonos a JOIN prestamos p ON a.prestamo_id = p.id
            WHERE LOWER(p.nombre_cliente) = LOWER(?)
            GROUP BY mes ORDER BY mes DESC LIMIT 6
        """,
            (nombre,),
        )

        # Invertir para gráfico ascendente
        meses = [row[0] for row in reversed(abonos)]
        montos = [row[1] for row in reversed(abonos)]

        return jsonify(
            {
                "evolucion_abonos": {"meses": meses, "montos": montos},
                "puntualidad": {"meses": meses, "porcentajes": [100] * len(meses)},
            }
        )

    except Exception as e:
        return handle_api_error(e, "cliente_tendencias")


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

            loans_data.append(
                {
                    "id": loan.id,
                    "nombre_cliente": loan.nombre_cliente,
                    "monto": float(loan.monto) if loan.monto else 0,
                    "interes": float(loan.interes) if loan.interes else 0,
                    "fecha": loan.fecha.isoformat() if loan.fecha else None,
                    "fecha_vencimiento": (
                        loan.fecha_vencimiento.isoformat()
                        if loan.fecha_vencimiento
                        else None
                    ),
                    "frecuencia_pago": (
                        loan.frecuencia_pago.value
                        if hasattr(loan.frecuencia_pago, "value")
                        else (loan.frecuencia_pago or "mensual")
                    ),
                    "cuotas": loan.cuotas or 0,
                    "saldo_pendiente": saldo_pendiente,
                    "estado": "activo" if saldo_pendiente > 0 else "pagado",
                    "observaciones": loan.observaciones or "",
                }
            )

        from datetime import datetime

        return jsonify(
            {
                "success": True,
                "version": datetime.utcnow().isoformat() + "Z",
                "loans": loans_data,
                "count": len(loans_data),
            }
        )

    except Exception as e:
        return handle_api_error(e, "offline_loans")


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
        filtered_clients = [
            c for c in clients_data if c.get("prestamos_activos", 0) > 0
        ]

        from datetime import datetime

        return jsonify(
            {
                "success": True,
                "version": datetime.utcnow().isoformat() + "Z",
                "clients": filtered_clients,
                "count": len(filtered_clients),
            }
        )

    except Exception as e:
        return handle_api_error(e, "offline_clients")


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

        return jsonify(
            {
                "success": True,
                "server_time": datetime.utcnow().isoformat() + "Z",
                "data_counts": {"loans": loans_count, "clients": clients_count},
            }
        )

    except Exception as e:
        return handle_api_error(e, "sync_status")


@bp.route("/offline/sync/loan", methods=["POST"])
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
            return jsonify({"success": False, "error": "Datos requeridos"}), 400

        # Validar campos requeridos con logging detallado
        required = ["nombre_cliente", "monto", "interes", "fecha"]
        missing_fields = []
        for field in required:
            if field not in data:
                missing_fields.append(f"{field} (no existe)")
            elif not data[field] and data[field] != 0:
                missing_fields.append(f"{field} (vacío)")

        if missing_fields:
            error_msg = f"Campos faltantes: {', '.join(missing_fields)}"
            logging.warning(f"[Offline Sync] {error_msg}")
            return jsonify({"success": False, "error": error_msg}), 400

        # Crear el préstamo (convertir cuotas 0 a None)
        cuotas_value = int(data.get("cuotas", 0))
        cuotas_final = None if cuotas_value <= 0 else cuotas_value

        prestamo_id = loan_repo.create_loan(
            nombre_cliente=data["nombre_cliente"],
            monto=float(data["monto"]),
            interes=(
                float(data["interes"]) / 100
                if float(data["interes"]) > 1
                else float(data["interes"])
            ),
            fecha=data["fecha"],
            observaciones=data.get("observaciones", ""),
            cuotas=cuotas_final,
            frecuencia_pago=data.get("frecuencia_pago", "mensual"),
            fecha_vencimiento=data.get("fecha_vencimiento"),
        )

        # Audit log
        from app.services.audit_manager import LogManager
        from app.infrastructure.logging.logger import logger

        LogManager.log_prestamo(prestamo_id, data, data.get("cuotas", 0))
        logger.log_business_event(
            "prestamo_creado_offline",
            "prestamo",
            entity_id=prestamo_id,
            cliente=data["nombre_cliente"],
            monto=data["monto"],
        )

        # Invalidar cache
        from app.services.cache_service import (
            invalidate_dashboard_cache,
            invalidate_loan_cache,
        )

        invalidate_dashboard_cache()
        invalidate_loan_cache(prestamo_id)

        return jsonify(
            {
                "success": True,
                "loan_id": prestamo_id,
                "message": "Préstamo sincronizado correctamente",
                "offline_id": data.get("offline_id"),  # Para mapeo en cliente
            }
        )

    except ValueError as e:
        return (
            jsonify({"success": False, "error": f"Error de validación: {str(e)}"}),
            400,
        )
    except Exception as e:
        return handle_api_error(e, "sync_loan")


@bp.route("/offline/sync/payment", methods=["POST"])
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
            return jsonify({"success": False, "error": "Datos requeridos"}), 400

        # Validar campos requeridos
        if not data.get("prestamo_id") or not data.get("monto"):
            return (
                jsonify(
                    {"success": False, "error": "prestamo_id y monto son requeridos"}
                ),
                400,
            )

        from decimal import Decimal
        from datetime import date, datetime

        # Parsear fecha
        fecha = date.today()
        if data.get("fecha"):
            try:
                fecha = datetime.strptime(data["fecha"], "%Y-%m-%d").date()
            except ValueError:
                pass

        # Registrar abono
        abono_id = financial_svc.registrar_abono(
            prestamo_id=int(data["prestamo_id"]),
            monto=Decimal(str(data["monto"])),
            fecha=fecha,
            observaciones=data.get("observaciones", "Sincronizado desde modo offline"),
            tipo=data.get("tipo", "capital"),
        )

        # Audit log
        from app.services.audit_manager import LogManager
        from app.infrastructure.logging.logger import logger

        LogManager.log_abono(
            abono_id,
            data["prestamo_id"],
            data.get("nombre_cliente", ""),
            float(data["monto"]),
            data,
        )

        logger.log_business_event(
            "abono_registrado_offline",
            "abono",
            entity_id=abono_id,
            prestamo_id=data["prestamo_id"],
            monto=float(data["monto"]),
        )

        # Invalidar cache
        from app.services.cache_service import (
            invalidate_dashboard_cache,
            invalidate_loan_cache,
        )

        invalidate_dashboard_cache()
        invalidate_loan_cache(data["prestamo_id"])

        return jsonify(
            {
                "success": True,
                "payment_id": abono_id,
                "message": "Abono sincronizado correctamente",
                "offline_id": data.get("offline_id"),
            }
        )

    except ValueError as e:
        return (
            jsonify({"success": False, "error": f"Error de validación: {str(e)}"}),
            400,
        )
    except Exception as e:
        return handle_api_error(e, "sync_payment")


# =============================================================================
# HTMX ENDPOINTS (HTML Fragments)
# =============================================================================


@bp.route("/htmx/search")
@login_required
def htmx_search():
    """
    Búsqueda global HTMX que retorna fragmentos HTML.
    Soporta búsqueda de clientes y préstamos.
    """
    from flask import Response
    
    query = request.args.get("q", "").strip()
    search_type = request.args.get("type", "all")  # all, clients, loans
    
    # Import html for escaping user content to prevent XSS
    import html
    
    if len(query) < 2:
        return Response("<div class='search-empty'>Escribe al menos 2 caracteres...</div>", 
                       mimetype="text/html")
    
    loan_repo = get_loan_repository()
    client_repo = get_client_repository()
    
    html_parts = []
    
    try:
        # Buscar clientes
        if search_type in ("all", "clients"):
            clients = client_repo.get_all()
            filtered_clients = [c for c in clients if query.lower() in c.nombre.lower()][:5]
            
            if filtered_clients:
                html_parts.append('<div class="search-section"><h6>Clientes</h6>')
                for c in filtered_clients:
                    # Escape client data to prevent XSS
                    safe_nombre = html.escape(c.nombre)
                    safe_riesgo = html.escape(str(c.categoria_riesgo))
                    safe_score = html.escape(str(c.puntaje_crediticio))
                    html_parts.append(f'''
                        <a href="/cliente/{safe_nombre}" class="search-result">
                            <span class="search-result__icon">👤</span>
                            <span class="search-result__text">
                                <strong>{safe_nombre}</strong>
                                <small>Riesgo: {safe_riesgo} • Score: {safe_score}</small>
                            </span>
                        </a>
                    ''')
                html_parts.append('</div>')
        
        # Buscar préstamos
        if search_type in ("all", "loans"):
            loans = loan_repo.get_all()
            filtered_loans = [
                loan for loan in loans
                if query.lower() in str(loan.id) or query.lower() in loan.nombre_cliente.lower()
            ][:5]
            
            if filtered_loans:
                html_parts.append('<div class="search-section"><h6>Préstamos</h6>')
                for loan in filtered_loans:
                    monto_fmt = f"${loan.monto:,.0f}" if loan.monto else "N/A"
                    # Escape loan data to prevent XSS
                    safe_cliente = html.escape(loan.nombre_cliente)
                    html_parts.append(f'''
                        <a href="/prestamo/{loan.id}/historial" class="search-result">
                            <span class="search-result__icon">📋</span>
                            <span class="search-result__text">
                                <strong>#{loan.id} - {safe_cliente}</strong>
                                <small>{monto_fmt}</small>
                            </span>
                        </a>
                    ''')
                html_parts.append('</div>')
        
        if not html_parts:
            safe_query = html.escape(query)
            return Response(
                f"<div class='search-empty'>No se encontraron resultados para '{safe_query}'</div>",
                mimetype="text/html"
            )
        
        return Response("".join(html_parts), mimetype="text/html")
        
    except Exception as e:
        # Escape exception message to prevent potential XSS
        safe_error = html.escape(str(e))
        return Response(
            f"<div class='search-error'>Error en búsqueda: {safe_error}</div>",
            mimetype="text/html"
        )


@bp.route("/htmx/kpis")
@login_required
def htmx_dashboard_kpis():
    """
    Retorna KPIs del dashboard como fragmento HTML.
    Usa la versión cacheada para mejor rendimiento.
    """
    from flask import Response
    from app.domain.services.statistics import get_cached_kpis
    
    try:
        kpis = get_cached_kpis()
        
        html = f'''
        <div class="kpi-grid" id="kpi-container">
            <div class="kpi-card">
                <span class="kpi-label">Préstamos Activos</span>
                <span class="kpi-value">{kpis.get('prestamos_activos', 0)}</span>
            </div>
            <div class="kpi-card">
                <span class="kpi-label">Cartera Activa</span>
                <span class="kpi-value">${kpis.get('cartera_activa', 0):,.0f}</span>
            </div>
            <div class="kpi-card">
                <span class="kpi-label">Inversión Total</span>
                <span class="kpi-value">${kpis.get('inversion_total', 0):,.0f}</span>
            </div>
            <div class="kpi-card">
                <span class="kpi-label">Ganancias</span>
                <span class="kpi-value">${kpis.get('ganancias_totales', 0):,.0f}</span>
            </div>
        </div>
        '''
        
        return Response(html, mimetype="text/html")
        
    except Exception as e:
        return Response(
            f"<div class='kpi-error'>Error cargando KPIs: {str(e)}</div>",
            mimetype="text/html"
        )

