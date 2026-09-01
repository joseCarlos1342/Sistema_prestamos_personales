import sqlite3
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from flask import Flask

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
    assert "if (request.method !== 'GET')" in source
    assert "status: 202" not in source

    base_template = Path(__file__).parents[1] / "templates" / "base.html"
    base_source = base_template.read_text(encoding="utf-8")
    assert "sync-pending-operations" not in base_source
    assert "Las operaciones de escritura requieren internet" in base_source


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


def test_alertas_carga_saldos_y_ultimos_abonos_en_lote(monkeypatch):
    """Alertas no deben consultar saldo ni último abono por préstamo."""
    from app.domain.services import statistics

    loan = SimpleNamespace(
        id=7,
        nombre_cliente="Cliente de prueba",
        monto=Decimal("100"),
        fecha=date.today(),
        frecuencia_pago="mensual",
    )
    service = statistics.StatisticsService.__new__(statistics.StatisticsService)
    service.loan_repo = SimpleNamespace(get_active_loans=lambda: [loan])
    batch_ids = []

    class FinancialProbe:
        def calcular_saldo_lote(self, prestamo_ids):
            batch_ids.extend(prestamo_ids)
            return {7: SimpleNamespace(total=Decimal("100"))}

    query_calls = []
    monkeypatch.setattr(
        "app.domain.services.get_financial_service", lambda: FinancialProbe()
    )
    monkeypatch.setattr(
        statistics,
        "execute_query",
        lambda query, params=(): query_calls.append((query, params))
        or [(7, date.today().isoformat())],
    )

    proximas, vencidas = service.obtener_alertas_sistema_ambas()

    assert proximas == []
    assert vencidas == []
    assert batch_ids == [7]
    assert len(query_calls) == 1
    assert "GROUP BY prestamo_id" in query_calls[0][0]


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

    result = _calcular_dias_atraso_batch(
        loans, {2: date(2026, 6, 1)}, today
    )

    assert result == {1: 6, 2: 25}


def test_risk_scoring_batch_avoids_per_loan_queries(monkeypatch):
    """El scoring batch precarga préstamos, pagos y clientes."""
    from app.domain.services import risk
    from app.domain.entities import NivelRiesgo

    service = risk.RiskService()
    queries = []

    def fake_execute_query(query, params=(), one=False, dict_format=False):
        queries.append(query)
        if "FROM prestamos" in query:
            return [(1, "Cliente", "2026-01-01", "mensual", None, "activo")]
        if "FROM abonos" in query:
            return [(1, "2026-07-01")]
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
        preloaded_last_payments={1: date(2026, 7, 1)},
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
            return {1: SimpleNamespace(total=Decimal("900"))}

        def calcular_saldo_pendiente(self, _prestamo_id):
            raise AssertionError("se usó cálculo individual")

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


def test_report_active_loans_uses_batch_balance_and_payment_counts(monkeypatch):
    """El informe no debe consultar saldo y abonos una vez por préstamo."""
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
                    total=Decimal("750"), interes_corriente=Decimal("25")
                )
            }

        def calcular_saldo_pendiente(self, _prestamo_id):
            raise AssertionError("se usó cálculo individual")

    monkeypatch.setattr(dashboard, "get_loan_repository", lambda: LoanRepositoryProbe())
    monkeypatch.setattr(dashboard, "get_financial_service", lambda: FinancialProbe())
    monkeypatch.setattr(dashboard, "execute_query", lambda query, params: [(1, 2)])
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

    assert repository.get_total_interest_collected() == Decimal("120")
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
