import os
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from flask import Flask

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-with-at-least-32-characters")

pytest.importorskip("flask_compress")

from app.infrastructure.database import connection as database_connection  # noqa: E402
from app.infrastructure.security import auth  # noqa: E402
from app.infrastructure.security.middleware import (  # noqa: E402
    SecurityMiddleware,
    rate_limit,
    rate_limit_auth,
)


class _CursorProbe:
    def __init__(self, result):
        self.result = result
        self.fetchone_calls = 0
        self.fetchall_calls = 0

    def execute(self, query, params):
        return self

    def fetchone(self):
        self.fetchone_calls += 1
        return self.result

    def fetchall(self):
        self.fetchall_calls += 1
        return [self.result]


class _ConnectionProbe:
    def __init__(self, cursor):
        self._cursor = cursor

    def cursor(self):
        return self._cursor


@contextmanager
def _connection_context(connection):
    yield connection


def test_auth_connection_does_not_change_journal_mode(tmp_path, monkeypatch):
    """Abrir una conexión no debe intentar obtener un bloqueo exclusivo."""
    database_path = str(tmp_path / "database.sqlite")
    sqlite3.connect(database_path).close()
    statements = []
    real_connect = sqlite3.connect

    def traced_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        conn.set_trace_callback(statements.append)
        return conn

    monkeypatch.setattr(auth.sqlite3, "connect", traced_connect)
    monkeypatch.setattr(database_connection.sqlite3, "connect", traced_connect)
    monkeypatch.setattr(database_connection, "get_db_path", lambda: database_path)

    manager = auth.AuthManager(database_path, initialize_tables=False)
    conn = manager._get_connection()
    conn.close()

    assert not any("journal_mode" in statement.lower() for statement in statements)


def test_database_connection_does_not_change_journal_mode(tmp_path, monkeypatch):
    database_path = str(tmp_path / "database.sqlite")
    sqlite3.connect(database_path).close()
    statements = []
    real_connect = sqlite3.connect

    def traced_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        conn.set_trace_callback(statements.append)
        return conn

    monkeypatch.setattr(database_connection.sqlite3, "connect", traced_connect)
    monkeypatch.setattr(database_connection, "get_db_path", lambda: database_path)

    with database_connection.get_connection():
        pass

    assert not any("journal_mode" in statement.lower() for statement in statements)


def test_security_headers_allow_caching_static_assets():
    """Los assets públicos no deben heredar la política privada de HTML."""
    app = Flask(__name__, static_folder=None)
    middleware = SecurityMiddleware(app, ":memory:")
    middleware.setup_security_headers()

    @app.get("/static/app.css")
    def static_asset():
        return "body {}", 200, {"Content-Type": "text/css"}

    @app.get("/dashboard")
    def dashboard():
        return "privado", 200, {"Content-Type": "text/html"}

    with app.test_client() as client:
        static_response = client.get("/static/app.css")
        versioned_static_response = client.get("/static/app.css?v=3.2.10")
        private_response = client.get("/dashboard")

    assert static_response.headers["Cache-Control"] == "public, max-age=3600"
    assert versioned_static_response.headers["Cache-Control"] == (
        "public, max-age=31536000, immutable"
    )
    assert private_response.headers["Cache-Control"] == (
        "no-cache, no-store, must-revalidate"
    )


def test_service_worker_does_not_queue_generic_post_requests():
    """Las operaciones financieras offline deben permanecer desactivadas."""
    service_worker = Path(__file__).parents[1] / "static" / "sw.js"
    source = service_worker.read_text(encoding="utf-8")

    assert "const OFFLINE_URL = '/offline';" in source
    assert "fetchAllOfflinePages" in source
    assert "data.has_more" in source
    assert "replaceStoreAtomically" in source
    assert "clearOfflineDataAtomically" in source
    assert "deleteOfflineDatabase" in source
    assert "requestClientsToCloseOfflineStorage" in source
    assert "DATA_REFRESH_PARTIAL" in source
    assert "SESSION_INVALID" in source
    assert "event.waitUntil(refreshOfflineData())" in source
    assert "response.redirected && responseUrl.pathname.includes('/login')" in source
    assert "!responseType.includes('application/json')" in source
    assert "if (request.method !== 'GET')" in source
    assert "status: 202" not in source

    base_template = Path(__file__).parents[1] / "templates" / "base.html"
    base_source = base_template.read_text(encoding="utf-8")
    assert "sync-pending-operations" not in base_source
    assert "Las operaciones de escritura requieren internet" in base_source


def test_offline_screen_is_self_contained_and_keeps_cached_queries():
    """La pantalla offline no puede depender de recursos externos."""
    project_root = Path(__file__).parents[1]
    offline_template = (project_root / "templates" / "offline.html").read_text(
        encoding="utf-8"
    )
    service_worker = (project_root / "static" / "sw.js").read_text(encoding="utf-8")

    assert "fonts.googleapis.com" not in offline_template
    assert "Material Symbols" not in offline_template
    assert 'href="/static/css/components/offline-ui.css"' in offline_template
    assert "OfflineStore.getLoans()" in offline_template
    assert 'id="pending-list"' in offline_template
    assert "const OFFLINE_URL = '/offline';" in service_worker
    assert "const SW_VERSION = '3.2.11';" in service_worker

    auth_source = (project_root / "app" / "blueprints" / "auth.py").read_text(
        encoding="utf-8"
    )
    assert 'response.headers["Clear-Site-Data"] = \'"storage"\'' in auth_source

    assert "clearRenderedData" in offline_template
    assert "event.data?.type === 'SESSION_INVALID'" in offline_template
    assert "OfflineStore.close" in offline_template
    assert "localStorage.setItem(probeKey" in offline_template
    assert "storageAvailable = false" in offline_template
    assert "prestamos-offline-invalidated" in offline_template

    store_path = project_root / "static" / "js" / "core" / "offline-store.js"
    store_source = store_path.read_text(encoding="utf-8")
    assert "canInitializeOfflineStore" in store_source
    assert "dbOpening" in store_source
    assert "if (window.__DEBUG__) console.error" in store_source

    base_source = (project_root / "templates" / "base.html").read_text(encoding="utf-8")
    assert (
        "localStorage.removeItem(\"prestamos-offline-invalidated\")"
        not in base_source
    )

    assert "_redirect_after_authenticated_login" in auth_source
    assert "if (sessionInvalidated) return;" in offline_template


def test_dashboard_prioritizes_overdue_loans_and_builds_attention_summary():
    """La cartera debe poner primero lo que requiere una acción inmediata."""
    from app.blueprints.dashboard import (
        _calcular_resumen_atencion,
        _priorizar_prestamos,
    )

    prestamos = [
        {"id": 1, "estado": "Activo", "saldo": 500.0, "dias_atraso": 0},
        {"id": 2, "estado": "Vencido", "saldo": 900.0, "dias_atraso": 12},
        {"id": 3, "estado": "Vencido", "saldo": 300.0, "dias_atraso": 4},
        {"id": 4, "estado": "Pagado", "saldo": 0.0, "dias_atraso": 0},
    ]

    assert [prestamo["id"] for prestamo in _priorizar_prestamos(prestamos)] == [
        2,
        3,
        1,
        4,
    ]
    assert _calcular_resumen_atencion(prestamos) == {
        "vencidos": 2,
        "saldo_vencido": 1200.0,
        "max_dias_atraso": 12,
    }


def test_alerts_template_keeps_operational_filter_contract():
    """La bandeja debe conservar filtros, historial y estados accesibles."""
    project_root = Path(__file__).parents[1]
    template = (project_root / "templates" / "dashboard" / "alertas.html").read_text(
        encoding="utf-8"
    )
    styles = (project_root / "static" / "css" / "pages" / "alertas.css").read_text(
        encoding="utf-8"
    )

    assert '<div class="alerts-page">' in template
    assert '<main class="alerts-page">' not in template
    assert 'role="tablist"' in template
    assert 'data-filter="mora-critica"' in template
    assert "loans.historial" in template
    assert 'id="alerts-filter-empty"' in template
    assert "alert-avatar" not in template
    assert "alerts-back-link" not in template
    assert ".alerts-page" in styles


def test_dashboard_actions_menu_exposes_payment_route_on_both_layouts():
    """El menú contextual debe ofrecer registrar un abono por préstamo."""
    template_path = Path(__file__).parents[1] / "templates" / "dashboard" / "index.html"
    template = template_path.read_text(encoding="utf-8")

    assert template.count("url_for('payments.abonar', prestamo_id=p.id)") >= 3
    assert 'aria-label="Ver historial de abonos del préstamo #{{ p.id }}"' in template


def test_unified_dashboard_keeps_chart_and_projection_contract():
    """El dashboard debe conservar sus superficies de análisis principales."""
    project_root = Path(__file__).parents[1]
    template = (
        project_root / "templates" / "dashboard" / "dashboard_unificado.html"
    ).read_text(encoding="utf-8")
    styles = (
        project_root / "static" / "css" / "pages" / "dashboard_unificado.css"
    ).read_text(encoding="utf-8")

    assert '<div class="dash-container">' in template
    assert '<main class="dash-container">' not in template
    assert "pastelCartera" in template
    assert "graficaGanancias" in template
    assert "graficaProyeccion" in template
    assert "btnCalcularProyeccion" in template
    assert "exportar_informe_negocio" in template
    assert "fonts.googleapis.com" not in template
    assert ".dash-container" in styles
    assert ".kpi-card:hover" in styles
    assert "transform: translateY(-2px)" not in styles
    hover_start = styles.index(".kpi-card:hover")
    hover_block = styles[hover_start : styles.index("}", hover_start)]
    assert "transform" not in hover_block


def test_client_profile_keeps_loan_filters_schedule_and_actions():
    """El perfil debe conservar navegación y detalles de cada préstamo."""
    project_root = Path(__file__).parents[1]
    template = (
        project_root / "templates" / "clients" / "perfil_cliente.html"
    ).read_text(encoding="utf-8")
    styles = (
        project_root / "static" / "css" / "pages" / "perfil_cliente.css"
    ).read_text(encoding="utf-8")

    assert '<div class="page-perfil">' in template
    assert '<main class="page-perfil">' not in template
    assert 'role="tablist"' in template
    assert 'data-filter="pendiente"' in template
    assert "loans.historial" in template
    assert "clients.estado_cuenta" in template
    assert "profile-account-btn" in template
    assert "data-has-schedule" in template
    assert "loan-card__schedule" in template
    assert "animate-in" not in template
    assert "client-avatar" not in template
    assert "btn-shimmer" not in template
    assert ".page-perfil" in styles
    assert ".profile-grid" in styles


def test_account_statement_keeps_financial_breakdown_and_print_action():
    """El estado de cuenta debe conservar el extracto y sus filtros."""
    project_root = Path(__file__).parents[1]
    template = (
        project_root / "templates" / "clients" / "estado_cuenta.html"
    ).read_text(encoding="utf-8")
    styles = (
        project_root / "static" / "css" / "pages" / "estado_cuenta.css"
    ).read_text(encoding="utf-8")

    assert '<div class="page-estado-cuenta">' in template
    assert '<main class="page-estado-cuenta">' not in template
    assert "window.print()" in template
    assert 'data-filter="activos"' in template
    assert 'role="tablist"' in template
    assert 'aria-selected="true"' in template
    assert "Análisis de Capital" in template
    assert "Análisis de Interés" in template
    assert 'data-label="Total Pagado"' in template
    assert "ec-loan-card--initial-hidden" in template
    assert "Clear-Site-Data" not in template
    assert ".page-estado-cuenta" in styles
    assert ".desktop-sidebar" in styles


def test_payment_history_keeps_delete_csrf_forgiveness_and_empty_states():
    """El historial debe conservar acciones financieras sensibles."""
    project_root = Path(__file__).parents[1]
    template = (project_root / "templates" / "loans" / "historial.html").read_text(
        encoding="utf-8"
    )
    styles = (project_root / "static" / "css" / "pages" / "historial.css").read_text(
        encoding="utf-8"
    )

    assert '<div class="historial-page">' in template
    assert '<main class="historial-page">' not in template
    assert "eliminar_abono_route" in template
    assert template.count('name="csrf_token"') >= 3
    assert "condonar_interes_corriente_route" in template
    assert "condonar_capital_route" in template
    assert "Sin abonos registrados" in template
    assert "animate-in" not in template
    assert "btn-shimmer" not in template
    assert "padding: 10px 12px 10px 56px !important" in styles
    assert ".historial-page" in styles


def test_simulator_keeps_calculation_pdf_and_schedule_contract():
    """El simulador debe conservar cálculo, exportación y detalle de cuotas."""
    project_root = Path(__file__).parents[1]
    template = (project_root / "templates" / "loans" / "simulador.html").read_text(
        encoding="utf-8"
    )
    styles = (project_root / "static" / "css" / "pages" / "simulador.css").read_text(
        encoding="utf-8"
    )

    assert '<div class="simulator-container">' in template
    assert '<main class="simulator-container">' not in template
    assert 'id="form-simulador"' in template
    assert 'id="form-pdf"' in template
    assert "Detalle de Cuotas" in template
    assert "resultado.error" in template
    assert "Volver al inicio" not in template
    assert "navegacion-principal" not in template
    assert "animate-in" not in template
    assert "btn-shimmer" not in template
    assert ".simulator-container" in styles


def test_clients_queue_keeps_risk_filters_ajax_and_responsive_contract():
    """La cola de clientes debe priorizar riesgo sin perder operaciones."""
    project_root = Path(__file__).parents[1]
    template = (
        project_root / "templates" / "clients" / "clientes_avanzado.html"
    ).read_text(encoding="utf-8")
    styles = (
        project_root / "static" / "css" / "pages" / "clientes_avanzado.css"
    ).read_text(encoding="utf-8")

    assert '<div class="clients-page clients-risk-queue">' in template
    assert '<main class="clients-page clients-risk-queue">' not in template
    assert 'id="searchInput"' in template
    assert 'id="categoryFilter"' in template
    assert 'id="sortFilter"' in template
    assert 'id="btnUpdateScores"' in template
    assert "api_lista_clientes" in template
    assert "api_actualizar_puntajes" in template
    assert "No disponible" in template
    assert "AbortController" in template
    assert "pageInfoTotal" in template
    assert "animate-in" not in template
    assert "btn-shimmer" not in template
    assert ".clients-risk-queue" in styles
    assert "body:has(.clients-risk-queue) .app-wrapper" in styles
    assert "body:has(.clients-risk-queue) #main-content" in styles
    assert "background-color: transparent !important" in styles
    assert ".clients-table td:nth-child(7)" in styles
    assert ".clients-risk-queue .clients-table tbody" in styles
    assert "overflow-wrap: anywhere" in styles
    assert ".clients-table td:nth-child(4)," in styles
    assert ".clients-table td:nth-child(7) { display: block; }" in styles
    assert "grid-template-columns: minmax(0, 0.95fr) minmax(0, 1.05fr)" in styles
    assert (
        ".clients-table td:nth-child(3) { align-items: center; flex-direction: row;"
        in styles
    )
    assert ".snapshot-item-total { min-height: 74px; flex-direction: row;" in styles
    assert ".clients-risk-queue .clients-table td { border: 0 !important; }" in styles
    assert ".clients-risk-queue { padding: 22px 0 88px; }" in styles
    assert ".clients-list-panel { padding: 16px 8px;" in styles
    assert "scoring-factor-grid" in template
    assert ".scoring-factor-grid" in styles

    clients_source = (project_root / "app" / "blueprints" / "clients.py").read_text(
        encoding="utf-8"
    )
    assert "rate_limit_api(max_requests=5, window_minutes=10)" in clients_source
    assert '"message": f"Error en actualización masiva: {str(e)}"' not in clients_source


def test_client_detail_keeps_credit_analysis_contract():
    """El detalle debe conservar análisis, acciones y vistas responsive."""
    project_root = Path(__file__).parents[1]
    template = (
        project_root / "templates" / "clients" / "cliente_detalle_avanzado.html"
    ).read_text(encoding="utf-8")
    styles = (
        project_root / "static" / "css" / "pages" / "cliente_detalle_avanzado.css"
    ).read_text(encoding="utf-8")

    assert '<div class="page-cliente-detalle cda-page">' in template
    assert '<main class="seccion-principal page-cliente-detalle">' not in template
    assert 'id="graficoEvolucionPuntaje"' in template
    assert 'id="graficoDistribucionMontos"' in template
    assert 'id="graficoTendenciasAbonos"' in template
    assert "exportar_reporte_cliente_v2" in template
    assert "actualizar_puntaje_manual" in template
    assert "Detalle Completo de Préstamos" in template
    assert "animate-in" not in template
    assert "btn-shimmer" not in template
    assert ".cda-page" in styles
    assert "prefers-reduced-motion" in styles
    assert "var(--color-card-bg" in styles
    assert "var(--color-fg)" in styles
    assert ".cda-empty-state" in styles
    assert ".cda-page .cda-header { display: grid; }" in styles
    assert "cda-recommendation-item" in template
    assert "border-top: 2px solid var(--cda-warning)" in styles

    api_source = (project_root / "app" / "blueprints" / "api.py").read_text(
        encoding="utf-8"
    )
    assert "rate_limit_api(max_requests=30, window_minutes=10)" in api_source


def test_cashflow_home_keeps_projection_actions_and_responsive_contract():
    """El inicio de flujo debe conservar proyección, gráfica y acciones."""
    project_root = Path(__file__).parents[1]
    template = (
        project_root / "templates" / "cashflow" / "flujo_caja_inicio.html"
    ).read_text(encoding="utf-8")
    styles = (
        project_root / "static" / "css" / "pages" / "flujo_caja_inicio.css"
    ).read_text(encoding="utf-8")

    assert '<div class="cashflow-page cashflow-dashboard">' in template
    assert '<main class="cashflow-page">' not in template
    assert 'id="graficoFlujoSemanal"' in template
    assert "flujo-semanal-data" in template
    assert "item.saldo" in template
    assert "item.saldo_final" not in template
    assert "flujo-semanal-empty" in template
    assert "flujo_caja_detallado" in template
    assert "flujo_caja_movimiento" in template
    assert "flujo_caja_analizar_prestamo" in template
    assert "flujo_caja_configuracion" in template
    assert "flujo_caja_alertas" in template
    assert "animate-in" not in template
    assert "btn-shimmer" not in template
    assert ".cashflow-dashboard" in styles
    assert "prefers-reduced-motion" in styles
    assert "body:has(.cashflow-dashboard) #main-content" in styles
    assert ".health-panel--deficit" in styles
    assert ".health-panel--deficit .health-panel__icon" in styles
    assert "Déficit" in template
    assert 'aria-label="Prioridad ' in template


def test_cashflow_subtemplates_keep_their_operational_contracts():
    """Las subplantillas conservan navegación, acciones y controles propios."""
    project_root = Path(__file__).parents[1]
    surfaces = {
        "flujo_caja_detallado": (
            ["cashflow-table", "mobile-cashflow-list", "Nuevo Movimiento"],
            ".cashflow-detail-page",
        ),
        "flujo_caja_movimiento": (
            ["movementForm", "es_recurrente", "movementPreview"],
            ".movement-page",
        ),
        "flujo_caja_analizar": (
            ["analyzeForm", "monto_solicitado", "Calcular Viabilidad"],
            ".analyze-page",
        ),
        "flujo_caja_configuracion": (
            ["configForm", "dias_proyeccion", "Guardar Configuración"],
            ".config-page",
        ),
        "flujo_caja_alertas": (
            ["alerts-list", "marcar_alerta_leida", "alerts-info"],
            ".cashflow-alerts-page",
        ),
    }

    for name, (markers, style_marker) in surfaces.items():
        template = (
            project_root / "templates" / "cashflow" / f"{name}.html"
        ).read_text(encoding="utf-8")
        styles = (
            project_root / "static" / "css" / "pages" / f"{name}.css"
        ).read_text(encoding="utf-8")
        assert all(marker in template for marker in markers)
        assert "animate-in" not in template
        assert "btn-shimmer" not in template
        assert style_marker in styles

    movement_template = (
        project_root / "templates" / "cashflow" / "flujo_caja_movimiento.html"
    ).read_text(encoding="utf-8")
    assert 'id="es_recurrente"' in movement_template
    assert "Recurrencia (próximamente)" in movement_template
    assert "disabled" in movement_template

    detail_styles = (
        project_root / "static" / "css" / "pages" / "flujo_caja_detallado.css"
    ).read_text(encoding="utf-8")
    assert ".detailed-kpis .kpi-card--period{grid-column:1/-1}" in detail_styles


def test_consolidation_surfaces_keep_financial_and_responsive_contracts():
    """Consolidación conserva selección, detalle, historial y acciones críticas."""
    project_root = Path(__file__).parents[1]
    surfaces = {
        "inicio": (
            "consolidation-home",
            ["Clientes Elegibles", "consolidacion_historial"],
        ),
        "cliente": (
            "consolidation-client-page",
            ["form-consolidacion", "btn-simular", "btn-ejecutar"],
        ),
        "historial": (
            "consolidation-history-page",
            ["consolidations-table", "mobile-filter-toggle"],
        ),
        "detalle": (
            "consolidation-detail-page",
            ["Resultado de la Operación", "Préstamos Unificados"],
        ),
    }

    for name, (root_class, markers) in surfaces.items():
        template = (
            project_root / "templates" / "consolidation" / f"consolidacion_{name}.html"
        ).read_text(encoding="utf-8")
        styles = (
            project_root / "static" / "css" / "pages" / f"consolidacion_{name}.css"
        ).read_text(encoding="utf-8")
        assert root_class in template
        assert all(marker in template for marker in markers)
        assert "animate-in" not in template
        assert "btn-shimmer" not in template
        assert root_class in styles

    client_template = (
        project_root / "templates" / "consolidation" / "consolidacion_cliente.html"
    ).read_text(encoding="utf-8")
    assert 'name="csrf_token"' in client_template
    assert "prestamo-card-content" in client_template


def test_financial_forms_keep_shared_submission_contracts():
    """Los tres formularios deben conservar sus campos y shell semántico."""
    project_root = Path(__file__).parents[1]
    templates = {
        "abonar": (project_root / "templates" / "payments" / "abonar.html").read_text(
            encoding="utf-8"
        ),
        "nuevo": (project_root / "templates" / "loans" / "nuevo.html").read_text(
            encoding="utf-8"
        ),
        "editar": (project_root / "templates" / "loans" / "editar.html").read_text(
            encoding="utf-8"
        ),
    }

    for template in templates.values():
        assert '<main class="' not in template
        assert 'name="csrf_token"' in template
        assert "fonts.googleapis.com" not in template
        assert "animate-in" not in template

    assert 'id="paymentForm"' in templates["abonar"]
    assert 'id="prestamo_id"' in templates["abonar"]
    assert 'id="loanForm"' in templates["nuevo"]
    assert 'id="projection-modal"' in templates["nuevo"]
    assert 'aria-modal="true"' in templates["nuevo"]
    assert 'tabindex="-1" aria-disabled="true"' in templates["nuevo"]
    assert (
        'fechaVencimiento: document.getElementById("fecha_vencimiento")'
        in templates["nuevo"]
    )
    assert "const parseLocalDate = (value)" in templates["nuevo"]
    assert "modal.querySelectorAll" in templates["nuevo"]
    assert 'class="btn-submit btn-shimmer" disabled' in templates["abonar"]
    assert 'id="loanForm"' in templates["editar"]
    assert 'name="fecha_vencimiento"' in templates["editar"]


def test_login_required_throttles_session_activity_writes(monkeypatch):
    """La actividad no debe escribir SQLite en cada request protegido."""
    app = Flask(__name__, static_folder=None)
    app.config["SECRET_KEY"] = "test-secret-key"
    query_calls = []
    write_calls = []

    monkeypatch.setattr(
        database_connection,
        "execute_query",
        lambda *args, **kwargs: query_calls.append((args, kwargs)) or (1,),
    )
    monkeypatch.setattr(
        database_connection,
        "execute_write",
        lambda *args, **kwargs: write_calls.append((args, kwargs)) or 1,
    )

    @app.get("/protected")
    @auth.login_required
    def protected():
        return "ok"

    with app.test_client() as client:
        with client.session_transaction() as current_session:
            current_session.update(
                {"user_id": 1, "username": "test", "session_token": "token"}
            )

        assert client.get("/protected").status_code == 200
        assert client.get("/protected").status_code == 200

    assert len(query_calls) == 2
    assert len(write_calls) == 1


def test_execute_query_one_reads_one_row_without_fetchall(monkeypatch):
    """Las consultas escalares no deben materializar todos sus resultados."""
    cursor = _CursorProbe((1,))
    connection = _ConnectionProbe(cursor)

    monkeypatch.setattr(
        database_connection,
        "get_connection",
        lambda readonly=False: _connection_context(connection),
    )

    assert database_connection.execute_query("SELECT 1", one=True) == (1,)
    assert cursor.fetchone_calls == 1
    assert cursor.fetchall_calls == 0


def test_execute_query_does_not_hide_sql_errors_when_pool_is_enabled(monkeypatch):
    """Un error de SQL debe propagarse, no ejecutarse otra vez en fallback."""

    class FailingCursor(_CursorProbe):
        def execute(self, query, params):
            raise sqlite3.OperationalError("query inválida")

    cursor = FailingCursor((1,))
    connection = _ConnectionProbe(cursor)

    class PoolProbe:
        @contextmanager
        def get_db_connection(self):
            yield connection

    monkeypatch.setattr(
        "app.infrastructure.database.pool.get_db_pool", lambda: PoolProbe()
    )

    with pytest.raises(sqlite3.OperationalError, match="query inválida"):
        database_connection.execute_query("SELECT inválida")


def test_alertas_carga_abonos_y_condonaciones_en_lote(monkeypatch):
    """Alertas no deben consultar abonos ni condonaciones por préstamo."""
    from app.domain.services import statistics

    loan = SimpleNamespace(
        id=7,
        nombre_cliente="Cliente de prueba",
        monto=Decimal("100"),
        fecha=date.today(),
        frecuencia_pago="mensual",
        cuotas=None,
        fecha_vencimiento=None,
    )
    service = statistics.StatisticsService.__new__(statistics.StatisticsService)
    service.loan_repo = SimpleNamespace(get_active_loans=lambda: [loan])
    batch_ids = []

    class PaymentRepositoryProbe:
        REAL_PAYMENT_TYPES = {"total"}

        def get_by_loans_batch(self, prestamo_ids):
            batch_ids.extend(prestamo_ids)
            return {7: []}

    service.payment_repo = PaymentRepositoryProbe()

    query_calls = []
    monkeypatch.setattr(
        "app.domain.services.get_financial_service",
        lambda: SimpleNamespace(
            calcular_saldo_lote=lambda _ids: {
                7: SimpleNamespace(
                    total=Decimal("100"),
                    capital_pendiente=Decimal("100"),
                    interes_corriente=Decimal("0"),
                )
            },
            calcular_proximo_vencimiento=lambda **_kwargs: date.today()
            + timedelta(days=30),
        ),
    )
    monkeypatch.setattr(
        statistics,
        "execute_query",
        lambda query, params=(): query_calls.append((query, params)) or [(7, 0, 0, 0)],
    )

    proximas, vencidas = service.obtener_alertas_sistema_ambas()

    assert proximas == []
    assert vencidas == []
    assert batch_ids == [7]
    assert len(query_calls) == 1
    assert "FROM prestamos" in query_calls[0][0]


def test_cashflow_views_reuse_a_projection(monkeypatch):
    """Resumen, alertas y semanas deben aceptar una proyección ya calculada."""
    from app.domain.services.cashflow import CashflowService

    service = CashflowService()
    projection = {
        "saldo_inicial": 1000.0,
        "saldo_final": 1200.0,
        "total_ingresos": 300.0,
        "total_egresos": 100.0,
        "flujo_diario": [
            {
                "fecha": date.today().isoformat(),
                "saldo_final": 1200.0,
                "ingresos": 300.0,
                "egresos": 100.0,
                "detalle_ingresos": [],
            }
        ],
    }

    def fail_if_recalculated(*_args):
        raise AssertionError("recalculó")

    monkeypatch.setattr(service, "calcular_flujo_proyectado", fail_if_recalculated)
    monkeypatch.setattr(service, "get_config", lambda key: "90")
    monkeypatch.setattr(service, "get_active_alerts", lambda: [])

    assert service.generar_alertas(projection)[0]["tipo"] == "SALDO_BAJO"
    assert service.get_summary(projection)["saldo_final_proyectado"] == 1200.0
    assert service.get_weekly_flow(projection)[0]["saldo"] == 1200.0


def test_risk_panel_calculates_delay_from_batch_dates():
    """El cálculo batch conserva mora por vencimiento y por frecuencia."""
    from app.blueprints.dashboard import _calcular_dias_atraso_batch

    today = date(2026, 7, 26)
    loans = [
        SimpleNamespace(
            id=1,
            fecha_vencimiento=date(2026, 7, 20),
            fecha=date(2026, 1, 1),
            frecuencia_pago="mensual",
        ),
        SimpleNamespace(
            id=2,
            fecha_vencimiento=None,
            fecha=date(2026, 5, 1),
            frecuencia_pago="mensual",
        ),
    ]

    result = _calcular_dias_atraso_batch(loans, {2: date(2026, 6, 1)}, today)

    assert result == {1: 6, 2: 25}


def test_risk_scoring_batch_avoids_per_loan_queries(monkeypatch):
    """El scoring batch precarga préstamos, pagos y clientes."""
    from app.domain.services import risk
    from app.domain.entities import NivelRiesgo

    service = risk.RiskService()
    queries = []
    ultimo_pago = date.today() - timedelta(days=20)

    def fake_execute_query(query, params=(), one=False, dict_format=False):
        queries.append(query)
        if "FROM prestamos" in query:
            return [(1, "Cliente", "2026-01-01", "mensual", None, "activo")]
        if "FROM abonos" in query:
            return [(1, ultimo_pago.isoformat())]
        if "FROM clientes" in query:
            return [("Cliente", 500)]
        raise AssertionError(f"Consulta inesperada: {query}")

    class FinancialProbe:
        def calcular_saldo_lote(self, prestamo_ids):
            return {1: SimpleNamespace(total=Decimal("100"))}

    monkeypatch.setattr(risk, "execute_query", fake_execute_query)
    monkeypatch.setattr(
        "app.domain.services.financial.get_financial_service",
        lambda: FinancialProbe(),
    )

    resultado = service.evaluar_riesgo_lote([1])

    assert resultado[1].nivel == NivelRiesgo.BAJO
    assert resultado[1].puntaje == 710
    assert len(queries) == 3

    queries.clear()
    resultado_precargado = service.evaluar_riesgo_lote(
        [1],
        preloaded_loans={
            1: {
                "id": 1,
                "nombre_cliente": "Cliente",
                "fecha": "2026-01-01",
                "frecuencia_pago": "mensual",
                "fecha_vencimiento": None,
                "estado": "activo",
            }
        },
        preloaded_saldos={1: SimpleNamespace(total=Decimal("100"))},
        preloaded_last_payments={1: ultimo_pago},
    )

    assert resultado_precargado[1].puntaje == 710
    assert len(queries) == 1


def test_calendar_dataset_uses_batch_payments_and_balances(monkeypatch):
    """El calendario no debe consultar pagos ni saldo dentro del bucle."""
    from app.blueprints import dashboard

    loan = SimpleNamespace(
        id=1,
        estado="activo",
        nombre_cliente="Cliente",
        fecha=date(2026, 7, 1),
        frecuencia_pago="mensual",
        monto=Decimal("1000"),
        interes=Decimal("3"),
        cuotas=10,
    )

    class LoanRepositoryProbe:
        def get_all(self):
            return [loan]

    class FinancialProbe:
        def calcular_saldo_lote(self, prestamo_ids):
            return {
                1: SimpleNamespace(
                    total=Decimal("900"),
                    capital_pendiente=Decimal("900"),
                )
            }

        def calcular_saldo_pendiente(self, _prestamo_id):
            raise AssertionError("se usó cálculo individual")

        def calcular_pago_lineal(self, **_kwargs):
            return {"total": Decimal("390")}

    monkeypatch.setattr(dashboard, "get_loan_repository", lambda: LoanRepositoryProbe())
    monkeypatch.setattr(dashboard, "get_financial_service", lambda: FinancialProbe())
    monkeypatch.setattr(
        dashboard,
        "execute_query",
        lambda query, params=(): [(1, "2026-07-01")],
    )
    monkeypatch.setattr(
        dashboard,
        "get_payment_repository",
        lambda: (_ for _ in ()).throw(AssertionError("se usó repositorio de pagos")),
    )

    result = dashboard._generar_datos_calendario_avanzado_v2()

    assert len(result["eventos_detallados"]) == 1
    assert result["eventos_detallados"][0]["saldo"] == 900.0


def test_rate_limit_does_not_use_filesystem_per_request():
    """El rate limiter debe operar en memoria dentro del worker."""
    app = Flask(__name__, static_folder=None)

    @app.get("/limited")
    @rate_limit(max_requests=1, window_minutes=15)
    def limited():
        return "ok"

    with app.test_client() as client:
        assert client.get("/limited").status_code == 200
        response = client.get("/limited")

    assert response.status_code == 429


def test_auth_rate_limit_uses_shared_sqlite_state(tmp_path):
    """El límite de autenticación debe compartirse entre workers."""
    app = Flask(__name__, static_folder=None)
    app.config["DATABASE_PATH"] = str(tmp_path / "rate-limit.sqlite")

    @app.get("/auth-limited")
    @rate_limit_auth(max_requests=1, window_minutes=15)
    def auth_limited():
        return "ok"

    with app.test_client() as client:
        assert client.get("/auth-limited").status_code == 200
        response = client.get("/auth-limited")

    assert response.status_code == 429


def test_two_factor_policy_is_disabled_only_for_nonproduction_configs():
    """Performance/dev facilitan E2E; producción mantiene 2FA obligatorio."""
    from app.core.config import get_config

    assert get_config("development").REQUIRE_2FA is False
    assert get_config("testing").REQUIRE_2FA is False
    assert get_config("performance").REQUIRE_2FA is False
    assert get_config("production").REQUIRE_2FA is True


def test_initial_setup_supports_schema_without_legacy_security_questions(tmp_path):
    """El setup no depende de la tabla legacy security_questions."""
    from scripts.initial_setup import InitialSetup

    database_path = tmp_path / "initial-setup.sqlite"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash BLOB NOT NULL,
                is_active INTEGER DEFAULT 1
            );
            CREATE TABLE security_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL
            );
            """
        )

    setup = InitialSetup(str(database_path))

    assert setup.setup_admin_user("perf_admin", "local-password-123") is True


def test_report_active_loans_uses_batch_balance(monkeypatch):
    """El informe deriva las cuotas restantes desde el capital cargado en lote."""
    from app.blueprints import dashboard

    loan = SimpleNamespace(
        id=1,
        nombre_cliente="Cliente",
        monto=Decimal("1000"),
        cuotas=4,
        frecuencia_pago="mensual",
    )

    class LoanRepositoryProbe:
        def get_active_loans(self):
            return [loan]

    class FinancialProbe:
        def calcular_saldo_lote(self, prestamo_ids):
            assert prestamo_ids == [1]
            return {
                1: SimpleNamespace(
                    total=Decimal("750"),
                    interes_corriente=Decimal("250"),
                    capital_pendiente=Decimal("500"),
                )
            }

        def calcular_saldo_pendiente(self, _prestamo_id):
            raise AssertionError("se usó cálculo individual")

    monkeypatch.setattr(dashboard, "get_loan_repository", lambda: LoanRepositoryProbe())
    monkeypatch.setattr(dashboard, "get_financial_service", lambda: FinancialProbe())
    monkeypatch.setattr(
        dashboard,
        "get_payment_repository",
        lambda: (_ for _ in ()).throw(AssertionError("se usó repositorio de pagos")),
    )

    result = dashboard._obtener_prestamos_activos_para_informe()

    assert result[0]["saldo_pendiente"] == 750.0
    assert result[0]["cuotas_restantes"] == 2


def test_performance_headers_are_opt_in():
    """Server-Timing solo aparece cuando se habilita explícitamente."""
    from app import _register_performance_headers

    app = Flask(__name__, static_folder=None)
    app.config["ENABLE_PERFORMANCE_HEADERS"] = True
    _register_performance_headers(app)

    @app.get("/timed")
    def timed():
        return "ok"

    with app.test_client() as client:
        response = client.get("/timed")

    assert response.headers["Server-Timing"].startswith("app;dur=")


def test_server_timing_includes_sql_query_metrics(monkeypatch, tmp_path):
    """La instrumentación expone conteo y duración SQL por request."""
    from app import _register_performance_headers

    database_path = tmp_path / "metrics.sqlite"
    sqlite3.connect(database_path).close()
    monkeypatch.setattr(database_connection, "get_db_path", lambda: str(database_path))

    app = Flask(__name__, static_folder=None)
    app.config["ENABLE_PERFORMANCE_HEADERS"] = True
    _register_performance_headers(app)

    @app.get("/sql-metrics")
    def sql_metrics():
        database_connection.execute_query("SELECT 1")
        return "ok"

    with app.test_client() as client:
        response = client.get("/sql-metrics")

    assert "sql;dur=" in response.headers["Server-Timing"]
    assert "1 queries" in response.headers["Server-Timing"]


def test_static_asset_uses_page_bundle_only_when_available(tmp_path):
    """El helper conserva fallback de desarrollo y usa bundle en producción."""
    from app import register_context_processors

    static_folder = tmp_path / "static"
    bundle_folder = static_folder / "dist" / "pages"
    bundle_folder.mkdir(parents=True)
    (bundle_folder / "index.bundle.css").write_text("body{}", encoding="utf-8")

    app = Flask(__name__, static_folder=str(static_folder))
    app.config["USE_BUNDLES"] = True
    register_context_processors(app)

    with app.test_request_context():
        assert app.jinja_env.globals["static_asset"]("css/pages/index.css").endswith(
            "/static/dist/pages/index.bundle.css"
        )
        assert app.jinja_env.globals["static_asset"]("css/pages/missing.css").endswith(
            "/static/css/pages/missing.css"
        )


def test_financial_batch_chunks_large_sqlite_parameter_lists(monkeypatch):
    """El cálculo batch evita superar el límite de variables de SQLite."""
    from app.domain.services import financial

    service = financial.FinancialService()
    prestamo_ids = list(range(1, 902))
    calls = []

    def execute_query_probe(query, params=()):
        calls.append((query, params))
        if "FROM prestamos" in query:
            return [
                (
                    prestamo_id,
                    "Cliente",
                    1000,
                    0.03,
                    "2026-01-01",
                    "",
                    10,
                    "mensual",
                    None,
                    "activo",
                    0,
                    0,
                )
                for prestamo_id in params
            ]
        return []

    monkeypatch.setattr(financial, "execute_query", execute_query_probe)

    result = service.calcular_saldo_lote(prestamo_ids)

    assert len(result) == len(prestamo_ids)
    assert len(calls) == 4
    assert max(len(params) for _, params in calls) <= 900


def test_mora_se_calcula_desde_el_ultimo_abono_real():
    from app.blueprints.dashboard import _calcular_dias_atraso_batch

    prestamo = SimpleNamespace(
        id=110,
        fecha=date(2026, 3, 6),
        fecha_vencimiento=date(2026, 4, 10),
        frecuencia_pago="mensual",
    )

    dias_atraso = _calcular_dias_atraso_batch(
        [prestamo], {110: "2026-08-10"}, date(2026, 8, 31)
    )

    assert dias_atraso[110] == 0


def test_saldo_lote_expone_mora_desde_el_ultimo_abono(monkeypatch):
    from app.domain.services import financial

    service = financial.FinancialService()

    def execute_query_probe(query, params=(), one=False, **_kwargs):
        if "FROM prestamos" in query:
            rows = [
                (
                    110,
                    "Cliente",
                    2000000,
                    0.1,
                    "2026-03-06",
                    "",
                    7,
                    "mensual",
                    "2026-04-10",
                    "activo",
                    0,
                    0,
                )
            ]
        elif "FROM abonos" in query:
            rows = [(110, "total", "2026-08-10", 371000, 279388.89, 91611.11)]
        else:
            rows = []
        return rows[0] if one else rows

    monkeypatch.setattr(financial, "execute_query", execute_query_probe)
    resultado = service.calcular_saldo_lote(
        [110], fecha_hasta=date(2026, 8, 31)
    )

    assert resultado[110].dias_atraso == 0


def test_alertas_incluyen_abiertos_en_mora_y_proximos_en_siete_dias(monkeypatch):
    from app.domain.services import get_financial_service
    from app.domain.services import statistics

    prestamos = [
        SimpleNamespace(
            id=10,
            nombre_cliente="Jhon Osorio",
            monto=Decimal("400000"),
            interes=Decimal("0.10"),
            fecha=date(2025, 6, 25),
            fecha_vencimiento=None,
            cuotas=None,
            frecuencia_pago="mensual",
        ),
        SimpleNamespace(
            id=135,
            nombre_cliente="Jonny Joven",
            monto=Decimal("1232183.57"),
            interes=Decimal("0.05"),
            fecha=date(2026, 7, 9),
            fecha_vencimiento=None,
            cuotas=None,
            frecuencia_pago="mensual",
        ),
        SimpleNamespace(
            id=116,
            nombre_cliente="Maira Olaya",
            monto=Decimal("1500000"),
            interes=Decimal("0.10"),
            fecha=date(2026, 4, 1),
            fecha_vencimiento=None,
            cuotas=None,
            frecuencia_pago="mensual",
        ),
        SimpleNamespace(
            id=134,
            nombre_cliente="Olaya",
            monto=Decimal("1513333.33"),
            interes=Decimal("0.10"),
            fecha=date(2026, 6, 19),
            fecha_vencimiento=None,
            cuotas=None,
            frecuencia_pago="mensual",
        ),
    ]
    real_financial = get_financial_service()
    payments = {
        10: [
            SimpleNamespace(fecha=date(2026, 4, 2), tipo="total", monto=Decimal("1"))
        ],
        116: [
            SimpleNamespace(fecha=date(2026, 8, 5), tipo="total", monto=Decimal("1"))
        ],
        134: [
            SimpleNamespace(fecha=date(2026, 8, 5), tipo="total", monto=Decimal("1"))
        ],
        135: [],
    }

    service = statistics.StatisticsService.__new__(statistics.StatisticsService)
    service.loan_repo = SimpleNamespace(get_active_loans=lambda: prestamos)
    service.payment_repo = SimpleNamespace(
        REAL_PAYMENT_TYPES={"total"},
        get_by_loans_batch=lambda _ids: payments,
    )
    monkeypatch.setattr(
        "app.domain.services.get_financial_service",
        lambda: SimpleNamespace(
            calcular_saldo_lote=lambda _ids: {
                loan.id: SimpleNamespace(
                    total=Decimal("100"),
                    capital_pendiente=Decimal("100"),
                    interes_corriente=Decimal("0"),
                )
                for loan in prestamos
            },
            calcular_proximo_vencimiento=real_financial.calcular_proximo_vencimiento,
        ),
    )
    monkeypatch.setattr(statistics, "execute_query", lambda *_args, **_kwargs: [])

    # La clasificación vencida/próxima depende de la fecha actual. Fijamos
    # "hoy" a una fecha estable para que el test sea determinista y no caduque
    # con el paso del tiempo. Con hoy=2026-09-01:
    #   - 116 y 134 (último pago 2026-08-05 -> próximo 2026-09-05) vencen en 4
    #     días, por lo que son "próximas".
    #   - 10 y 135 ya tienen su vencimiento en el pasado, por lo que son
    #     "vencidas".
    fecha_referencia = date(2026, 9, 1)

    class _FechaFija(date):
        @classmethod
        def today(cls):
            return fecha_referencia

    monkeypatch.setattr(statistics, "date", _FechaFija)

    proximas, vencidas = service.obtener_alertas_sistema_ambas()

    assert {alerta[0] for alerta in vencidas} == {10, 135}
    assert {alerta[0] for alerta in proximas} == {116, 134}


def test_tendencia_de_riesgo_no_escribe_al_reconstruirse(monkeypatch):
    from app.domain.services import risk

    service = risk.RiskService()
    monkeypatch.setattr(risk, "execute_query", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(
        service,
        "reconstruir_tendencia_mora",
        lambda: [{"mes": "2026-09", "dias_30": 1, "dias_60": 0, "dias_90": 0}],
    )

    assert service.obtener_datos_tendencia() == {
        "meses": ["2026-09"],
        "dias_30": [1],
        "dias_60": [0],
        "dias_90": [0],
    }


def test_tendencia_ignora_snapshots_obsoletos(monkeypatch):
    from app.domain.services import risk

    service = risk.RiskService()
    monkeypatch.setattr(
        risk,
        "execute_query",
        lambda *_args, **_kwargs: [("2026-02", 9, 8, 7)],
    )
    monkeypatch.setattr(
        service,
        "reconstruir_tendencia_mora",
        lambda: [{"mes": "2026-09", "dias_30": 1, "dias_60": 2, "dias_90": 3}],
    )

    assert service.obtener_datos_tendencia()["meses"] == ["2026-09"]


def test_simulador_usa_capital_constante_e_interes_sobre_saldo():
    from app.blueprints.loans import _calcular_simulacion

    simulacion = _calcular_simulacion("1000000", "10", "4", "mensual")

    assert simulacion["cuota_inicial"] == Decimal("350000.00")
    assert simulacion["total_interes"] == Decimal("250000.00")
    assert simulacion["total_pagar"] == Decimal("1250000.00")
    assert [fila["capital"] for fila in simulacion["detalle"]] == [
        Decimal("250000.00"),
        Decimal("250000.00"),
        Decimal("250000.00"),
        Decimal("250000.00"),
    ]
    assert [fila["interes"] for fila in simulacion["detalle"]] == [
        Decimal("100000.00"),
        Decimal("75000.00"),
        Decimal("50000.00"),
        Decimal("25000.00"),
    ]
    assert simulacion["detalle"][-1]["saldo_final"] == Decimal("0.00")


def test_simulador_ajusta_tasa_mensual_para_frecuencia_quincenal():
    from app.blueprints.loans import _calcular_simulacion

    simulacion = _calcular_simulacion("1000000", "10", "2", "quincenal")

    assert [fila["interes"] for fila in simulacion["detalle"]] == [
        Decimal("50000.00"),
        Decimal("25000.00"),
    ]


def test_simulador_redondea_capital_y_acepta_formato_monetario_local():
    from app.blueprints.loans import _calcular_simulacion

    simulacion = _calcular_simulacion("1.000,01", "10,5", "3", "mensual")

    assert [fila["capital"] for fila in simulacion["detalle"]] == [
        Decimal("333.34"),
        Decimal("333.34"),
        Decimal("333.33"),
    ]
    assert [fila["interes"] for fila in simulacion["detalle"]] == [
        Decimal("105.00"),
        Decimal("70.00"),
        Decimal("35.00"),
    ]
    assert simulacion["total_pagar"] == Decimal("1210.01")


def test_simulador_rechaza_cuotas_no_enteras_y_mas_de_360():
    from app.blueprints.loans import _calcular_simulacion

    with pytest.raises(ValueError, match="debe ser entero"):
        _calcular_simulacion("1000", "10", "2.5", "mensual")

    with pytest.raises(ValueError, match="entre 1 y 360"):
        _calcular_simulacion("1000", "10", "361", "mensual")


@pytest.mark.parametrize(
    "cuotas_raw, cuotas_esperadas",
    [("2.0", 2), ("1e2", 100), ("360", 360)],
)
def test_simulador_acepta_cuotas_enteras_en_formatos_numericos(
    cuotas_raw, cuotas_esperadas
):
    from app.blueprints.loans import _calcular_simulacion

    simulacion = _calcular_simulacion("1000", "10", cuotas_raw, "mensual")

    assert simulacion["cuotas"] == cuotas_esperadas


def test_interes_respetar_periodo_frecuencia_y_fecha_de_corte():
    from app.domain.services.financial import FinancialService

    service = FinancialService()
    interes = service._calcular_interes_con_abonos(
        monto=Decimal("1000.00"),
        tasa_interes=Decimal("0.10"),
        frecuencia="mensual",
        fecha_prestamo=date(2026, 1, 1),
        fecha_hasta=date(2026, 1, 31),
        abonos=[
            {
                "fecha": date(2026, 2, 1),
                "tipo": "capital",
                "monto": Decimal("500.00"),
                "monto_capital": Decimal("0.00"),
                "monto_interes": Decimal("0.00"),
            }
        ],
    )

    assert interes == Decimal("100.00")


def test_pago_lineal_usa_saldo_actual_y_tasa_quincenal():
    from app.domain.services.financial import FinancialService

    pago = FinancialService().calcular_pago_lineal(
        monto=Decimal("1000.00"),
        tasa_interes=Decimal("0.10"),
        saldo_capital=Decimal("750.00"),
        num_cuotas=4,
        frecuencia="quincenal",
    )

    assert pago == {
        "capital": Decimal("250.00"),
        "interes": Decimal("37.50"),
        "total": Decimal("287.50"),
    }


def test_cronograma_restante_conserva_capital_contractual_tras_abono_parcial():
    from app.domain.services.financial import FinancialService

    tabla = FinancialService().generar_tabla_amortizacion(
        monto=Decimal("1000.00"),
        tasa_interes=Decimal("0.10"),
        num_cuotas=2,
        fecha_inicio=date(2026, 8, 5),
        frecuencia="mensual",
        saldo_inicial=Decimal("500.00"),
        capital_periodo=Decimal("250.00"),
    )

    assert [fila["capital"] for fila in tabla] == [250.0, 250.0]
    assert [fila["interes"] for fila in tabla] == [50.0, 25.0]


def test_validador_abono_conserva_decimal_y_acepta_un_centavo():
    from app.domain.validators import PaymentValidator

    resultado = PaymentValidator.validate_payment_amount("0.01")

    assert resultado.is_valid is True
    assert resultado.value == Decimal("0.01")
    assert isinstance(resultado.value, Decimal)


def test_previsualizar_abono_distribuye_sobrepago_como_excedente(monkeypatch):
    from app.domain.entities import EstadoPrestamo, SaldoPendiente
    from app.domain.services import financial
    from app.infrastructure.database.repositories import loan as loan_repository

    service = financial.FinancialService()
    prestamo = SimpleNamespace(
        estado=EstadoPrestamo.ACTIVO,
        fecha=date(2026, 1, 1),
    )
    monkeypatch.setattr(
        loan_repository,
        "get_loan_repository",
        lambda: SimpleNamespace(get_by_id=lambda _prestamo_id: prestamo),
    )
    from app.infrastructure.database.repositories import payment as payment_repository

    monkeypatch.setattr(
        payment_repository,
        "get_payment_repository",
        lambda: SimpleNamespace(get_last_payment_date=lambda _prestamo_id: None),
    )
    monkeypatch.setattr(
        service,
        "calcular_saldo_pendiente",
        lambda *_args, **_kwargs: SaldoPendiente(
            capital_pendiente=Decimal("1000.00"),
            interes_corriente=Decimal("100.00"),
        ),
    )

    preview = service.previsualizar_abono(
        prestamo_id=1,
        monto=Decimal("1250.00"),
        fecha=date(2026, 8, 27),
    )

    assert preview["interes"] == Decimal("100.00")
    assert preview["capital"] == Decimal("1000.00")
    assert preview["interes_extra"] == Decimal("150.00")
    assert preview["saldo_final"] == Decimal("0.00")


def test_registrar_abono_automatico_persiste_sobrepago(monkeypatch):
    from app.domain.services import financial

    service = financial.FinancialService()
    payment_data = {}
    statements = []

    class CursorProbe:
        lastrowid = 77

    class ConnectionProbe:
        def execute(self, query, params):
            statements.append(query)
            if "INSERT INTO abonos" in query:
                payment_data.update(
                    {
                        "tipo": params[3],
                        "monto_capital": params[5],
                        "monto_interes": params[6],
                        "monto_interes_extra": params[7],
                    }
                )
            return CursorProbe()

    @contextmanager
    def transaction_probe():
        yield ConnectionProbe()

    monkeypatch.setattr(financial, "get_transaction", transaction_probe)
    monkeypatch.setattr(
        service,
        "previsualizar_abono",
        lambda **_kwargs: {
            "monto": Decimal("1250.00"),
            "capital": Decimal("1000.00"),
            "interes": Decimal("100.00"),
            "interes_extra": Decimal("150.00"),
            "saldo_final": Decimal("0.00"),
        },
    )
    abono_id = service.registrar_abono(
        prestamo_id=1,
        monto=Decimal("1250.00"),
        fecha=date(2026, 8, 27),
    )

    assert abono_id == 77
    assert payment_data["tipo"] == "total"
    assert payment_data["monto_capital"] == 1000.0
    assert payment_data["monto_interes"] == 100.0
    assert payment_data["monto_interes_extra"] == 150.0
    assert any("UPDATE prestamos" in query for query in statements)


def test_formulario_abono_no_expone_tipo_manual_y_explica_excedente():
    template = Path(__file__).parents[1] / "templates" / "payments" / "abonar.html"
    source = template.read_text(encoding="utf-8")

    assert 'name="tipo"' not in source
    assert "Aplicación automática" in source
    assert "Excedente registrado" in source


def test_endpoint_previsualizar_abono_devuelve_desglose_automatico(monkeypatch):
    from app.blueprints import payments

    app = Flask(__name__)
    preview = {
        "monto": Decimal("1250.00"),
        "capital_pendiente": Decimal("1000.00"),
        "interes_pendiente": Decimal("100.00"),
        "saldo_inicial": Decimal("1100.00"),
        "capital": Decimal("1000.00"),
        "interes": Decimal("100.00"),
        "interes_extra": Decimal("150.00"),
        "saldo_final": Decimal("0.00"),
    }
    service = SimpleNamespace(previsualizar_abono=lambda **_kwargs: preview)
    monkeypatch.setattr(payments, "get_financial_service", lambda: service)

    with app.test_request_context(
        json={
            "prestamo_id": "1",
            "monto": "1250.00",
            "fecha": "2026-08-27",
        }
    ):
        response = payments.previsualizar_abono.__wrapped__()

    assert response["success"] is True
    assert response["preview"]["interes"] == 100.0
    assert response["preview"]["capital"] == 1000.0
    assert response["preview"]["interes_extra"] == 150.0


def test_capital_pendiente_respeta_fecha_del_abono(monkeypatch):
    from app.domain.services import financial
    from app.infrastructure.database.repositories import loan as loan_repository

    service = financial.FinancialService()
    captured = {}

    def execute_query_probe(query, params, one=False):
        captured["query"] = query
        captured["params"] = params
        captured["one"] = one
        return (Decimal("250.00"),)

    monkeypatch.setattr(financial, "execute_query", execute_query_probe)
    monkeypatch.setattr(
        loan_repository,
        "get_loan_repository",
        lambda: SimpleNamespace(
            get_condonations=lambda _prestamo_id: {"capital": Decimal("0")}
        ),
    )

    saldo = service._calcular_capital_pendiente(
        prestamo_id=1,
        monto_total=Decimal("1000.00"),
        fecha_hasta=date(2026, 8, 20),
    )

    assert "fecha <= ?" in captured["query"]
    assert captured["params"] == (1, "2026-08-20")
    assert saldo == Decimal("750.00")


@pytest.mark.parametrize("monto", ["100000000.01", "1E+1000000"])
def test_previsualizar_abono_rechaza_montos_fuera_de_rango(monto):
    from app.domain.services import financial

    service = financial.FinancialService()

    with pytest.raises(ValueError, match="monto"):
        service.previsualizar_abono(
            prestamo_id=1,
            monto=Decimal(monto),
            fecha=date(2026, 8, 27),
        )


def test_previsualizar_abono_rechaza_fecha_anterior_al_ultimo_pago(monkeypatch):
    from app.domain.entities import EstadoPrestamo
    from app.domain.services import financial
    from app.infrastructure.database.repositories import loan as loan_repository
    from app.infrastructure.database.repositories import payment as payment_repository

    service = financial.FinancialService()
    monkeypatch.setattr(
        loan_repository,
        "get_loan_repository",
        lambda: SimpleNamespace(
            get_by_id=lambda _prestamo_id: SimpleNamespace(
                estado=EstadoPrestamo.ACTIVO,
                fecha=date(2026, 1, 1),
            )
        ),
    )
    monkeypatch.setattr(
        payment_repository,
        "get_payment_repository",
        lambda: SimpleNamespace(
            get_last_payment_date=lambda _prestamo_id: date(2026, 8, 28)
        ),
    )

    with pytest.raises(ValueError, match="último pago"):
        service.previsualizar_abono(
            prestamo_id=1,
            monto=Decimal("100.00"),
            fecha=date(2026, 8, 27),
        )


def test_un_centavo_pendiente_no_marca_prestamo_como_pagado(monkeypatch):
    from app.domain.entities import SaldoPendiente
    from app.domain.services import financial

    service = financial.FinancialService()
    monkeypatch.setattr(
        service,
        "calcular_saldo_pendiente",
        lambda _prestamo_id: SaldoPendiente(
            capital_pendiente=Decimal("0.01"),
            interes_corriente=Decimal("0.00"),
        ),
    )

    assert service.esta_saldado(1) is False


def test_registrar_sobrepago_con_sqlite_real_guarda_excedente_y_cierra_prestamo(
    tmp_path, monkeypatch
):
    from app.domain.services.financial import FinancialService
    from app.infrastructure.database import schema

    database_path = tmp_path / "payments-integration.sqlite"
    monkeypatch.setattr(database_connection, "get_db_path", lambda: str(database_path))
    schema.init_database()

    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO prestamos
            (nombre_cliente, monto, interes, fecha, cuotas,
             frecuencia_pago, estado)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "Cliente integración",
                1000,
                0,
                date.today().isoformat(),
                1,
                "mensual",
                "activo",
            ),
        )

    abono_id = FinancialService().registrar_abono(
        prestamo_id=1,
        monto=Decimal("1250.00"),
        fecha=date.today(),
    )

    with sqlite3.connect(database_path) as connection:
        abono = connection.execute(
            """
            SELECT monto, tipo, monto_capital, monto_interes,
                   monto_interes_extra
            FROM abonos WHERE id = ?
            """,
            (abono_id,),
        ).fetchone()
        estado = connection.execute(
            "SELECT estado FROM prestamos WHERE id = 1"
        ).fetchone()[0]

    assert abono == (1250.0, "total", 1000.0, 0.0, 250.0)
    assert estado == "pagado"


def test_registrar_abono_revierte_insert_si_falla_actualizacion_de_estado(
    tmp_path, monkeypatch
):
    from app.domain.services.financial import FinancialService
    from app.infrastructure.database import schema

    database_path = tmp_path / "payments-rollback.sqlite"
    monkeypatch.setattr(database_connection, "get_db_path", lambda: str(database_path))
    schema.init_database()

    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO prestamos
            (nombre_cliente, monto, interes, fecha, cuotas,
             frecuencia_pago, estado)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "Cliente rollback",
                1000,
                0,
                date.today().isoformat(),
                1,
                "mensual",
                "activo",
            ),
        )
        connection.execute(
            """
            CREATE TRIGGER bloquear_cierre
            BEFORE UPDATE OF estado ON prestamos
            BEGIN
                SELECT RAISE(ABORT, 'cierre bloqueado');
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="cierre bloqueado"):
        FinancialService().registrar_abono(
            prestamo_id=1,
            monto=Decimal("1000.00"),
            fecha=date.today(),
        )

    with sqlite3.connect(database_path) as connection:
        total_abonos = connection.execute("SELECT COUNT(*) FROM abonos").fetchone()[0]
        estado = connection.execute(
            "SELECT estado FROM prestamos WHERE id = 1"
        ).fetchone()[0]

    assert total_abonos == 0
    assert estado == "activo"


def test_ganancias_no_duplica_abonos_de_interes(monkeypatch, tmp_path):
    """Un pago directo de interés debe contar una sola vez como ganancia."""
    from app.infrastructure.database.repositories import payment

    database_path = tmp_path / "payments.sqlite"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE abonos (
                id INTEGER PRIMARY KEY,
                prestamo_id INTEGER,
                monto REAL,
                fecha TEXT,
                tipo TEXT,
                monto_capital REAL,
                monto_interes REAL,
                monto_interes_extra REAL,
                monto_interes_mora REAL
            );
            INSERT INTO abonos VALUES
                (1, 1, 100, '2026-08-01', 'interes', 0, 100, 0, 0),
                (2, 1, 150, '2026-08-02', 'total', 130, 15, 5, 0),
                (3, 1, 999, '2026-08-03', 'refinanciamiento', 999, 0, 0, 0);
            """
        )

    def execute_query_local(query, params=(), one=False, dict_format=False):
        with sqlite3.connect(database_path) as connection:
            cursor = connection.execute(query, params)
            rows = cursor.fetchone() if one else cursor.fetchall()
        return rows

    monkeypatch.setattr(payment, "execute_query", execute_query_local)
    repository = payment.PaymentRepository()

    assert repository.get_total_interest_collected() == Decimal("115")
    assert repository.get_monthly_earnings(12) == [
        {"mes": "2026-08", "ganancia": Decimal("120")}
    ]


def test_recuperacion_separa_capital_de_efectivo(monkeypatch, tmp_path):
    """La cartera pagada debe ser capital, no el total de efectivo cobrado."""
    from app.infrastructure.database.repositories import payment

    database_path = tmp_path / "recoveries.sqlite"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE abonos (
                id INTEGER PRIMARY KEY,
                prestamo_id INTEGER,
                monto REAL,
                fecha TEXT,
                tipo TEXT,
                monto_capital REAL,
                monto_interes REAL,
                monto_interes_extra REAL,
                monto_interes_mora REAL
            );
            INSERT INTO abonos VALUES
                (1, 1, 150, '2026-08-01', 'total', 130, 15, 5, 0),
                (2, 1, 100, '2026-08-02', 'interes', 0, 100, 0, 0),
                (3, 1, 999, '2026-08-03', 'refinanciamiento', 999, 0, 0, 0);
            """
        )

    def execute_query_local(query, params=(), one=False, dict_format=False):
        with sqlite3.connect(database_path) as connection:
            cursor = connection.execute(query, params)
            rows = cursor.fetchone() if one else cursor.fetchall()
        return rows

    monkeypatch.setattr(payment, "execute_query", execute_query_local)
    repository = payment.PaymentRepository()

    assert repository.get_total_recovered() == Decimal("250")
    assert repository.get_total_capital_recovered() == Decimal("130")


def test_comparativa_clientes_no_multiplica_monto_por_cada_abono(monkeypatch):
    """El ranking debe sumar cada préstamo una sola vez."""
    from app.domain.services import statistics

    def execute_query_local(query, params=(), one=False, dict_format=False):
        assert "WITH prestamos_resumen" in query
        return [("Cliente", 1, 100, 150, 0, 700)]

    monkeypatch.setattr(statistics, "execute_query", execute_query_local)
    service = statistics.StatisticsService.__new__(statistics.StatisticsService)

    assert service.obtener_comparativa_clientes() == [
        {
            "cliente": "Cliente",
            "prestamos": 1,
            "prestado": 100.0,
            "abonado": 150.0,
            "pagados": 0,
            "puntaje": 700,
        }
    ]


def test_top_clientes_escala_barras_con_el_mayor_abonado():
    """Ninguna barra del top debe superar el 100 %."""
    from app.blueprints.dashboard import _procesar_top_clientes_v2

    top = _procesar_top_clientes_v2(
        [
            {"cliente": "A", "abonado": 1000, "puntaje": 850},
            {"cliente": "B", "abonado": 2000, "puntaje": 700},
        ]
    )

    assert max(item["pct"] for item in top) == 100


def test_payment_repository_alinea_tuplas_con_el_schema_sqlite():
    """Las filas tuple respetan observaciones, tipo, mora y extra."""
    from app.infrastructure.database.repositories.payment import PaymentRepository

    payment = PaymentRepository()._row_to_entity(
        (1, 7, 100, "2026-08-01", "nota", "total", 80, 15, 3, 2)
    )

    assert payment.observaciones == "nota"
    assert payment.tipo.value == "total"
    assert payment.monto_interes_mora == Decimal("3")
    assert payment.monto_interes_extra == Decimal("2")
