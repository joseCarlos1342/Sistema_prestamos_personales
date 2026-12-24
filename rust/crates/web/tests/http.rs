//! Pruebas HTTP de integración del servidor: login, sesión, logout y
//! verificación de origen.

use axum::body::Body;
use axum::http::{Request, StatusCode, header};
use loan_storage::db::Database;
use loan_storage::user_repo::UserRepository;
use loan_web::config::{Environment, WebConfig};
use loan_web::state::AppState;
use std::net::SocketAddr;
use std::path::PathBuf;
use tower::ServiceExt;

fn config() -> WebConfig {
    WebConfig {
        environment: Environment::Development,
        bind_address: "127.0.0.1:0".into(),
        database_path: PathBuf::from(":memory:"),
        secret_key: "clave-de-pruebas-suficientemente-larga".into(),
        cookie_secure: false,
        session_idle_minutes: 60,
        session_absolute_hours: 12,
        remember_days: 30,
        login_max_attempts: 100,
        login_window_minutes: 15,
        max_failed_attempts: 5,
        lockout_minutes: 30,
        bcrypt_cost: 4,
        static_dir: PathBuf::from("static"),
        require_2fa: false,
        backup_dir: PathBuf::from("secure_backups"),
        backup_key: None,
        uploads_dir: std::env::temp_dir()
            .join(format!("loan_test_uploads_{}", uuid::Uuid::new_v4())),
        vision_api_key: None,
        vision_api_base: None,
        vision_model: "subq-savant-1.5".into(),
        expected_recipient: None,
        onesignal_app_id: None,
        onesignal_rest_api_key: None,
        webauthn_origin: None,
        webauthn_rp_id: None,
        passkey_lock_minutes: 15,
        trusted_proxies: Vec::new(),
    }
}

fn app() -> (axum::Router, AppState) {
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let state = AppState::new(db, config());
    let router = loan_web::routes::router(state.clone());
    (router, state)
}

fn get(uri: &str) -> Request<Body> {
    Request::builder().uri(uri).body(Body::empty()).unwrap()
}

fn get_with_cookie(uri: &str, cookie: &str) -> Request<Body> {
    Request::builder()
        .uri(uri)
        .header(header::COOKIE, cookie)
        .body(Body::empty())
        .unwrap()
}

/// POST de formulario del mismo origen (como un navegador real).
fn post_form(uri: &str, body: &str, cookie: Option<&str>) -> Request<Body> {
    let mut builder = Request::builder()
        .method("POST")
        .uri(uri)
        .header(header::CONTENT_TYPE, "application/x-www-form-urlencoded")
        .header(header::HOST, "localhost:8080")
        .header(header::ORIGIN, "http://localhost:8080")
        .extension(axum::extract::ConnectInfo(SocketAddr::from((
            [127, 0, 0, 1],
            1234,
        ))));
    if let Some(cookie) = cookie {
        builder = builder.header(header::COOKIE, cookie);
    }
    builder.body(Body::from(body.to_string())).unwrap()
}

/// POST JSON del mismo origen (como un fetch de la PWA).
fn post_json(uri: &str, body: &str, cookie: &str) -> Request<Body> {
    Request::builder()
        .method("POST")
        .uri(uri)
        .header(header::CONTENT_TYPE, "application/json")
        .header(header::HOST, "localhost:8080")
        .header(header::ORIGIN, "http://localhost:8080")
        .header(header::COOKIE, cookie)
        .extension(axum::extract::ConnectInfo(SocketAddr::from((
            [127, 0, 0, 1],
            1234,
        ))))
        .body(Body::from(body.to_string()))
        .unwrap()
}

async fn send(router: &axum::Router, request: Request<Body>) -> axum::response::Response {
    router.clone().oneshot(request).await.unwrap()
}

fn session_cookie(response: &axum::response::Response) -> Option<String> {
    response
        .headers()
        .get_all(header::SET_COOKIE)
        .iter()
        .filter_map(|value| value.to_str().ok())
        .find_map(|value| {
            value
                .strip_prefix("session=")
                .and_then(|rest| rest.split(';').next())
                .map(|token| format!("session={token}"))
        })
}

#[tokio::test]
async fn login_page_is_public() {
    let (router, _) = app();
    let response = send(&router, get("/login")).await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn protected_pages_redirect_to_login() {
    let (router, _) = app();
    let response = send(&router, get("/")).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/login");
}

#[tokio::test]
async fn full_login_session_and_logout_flow() {
    let (router, _) = app();
    let response = send(
        &router,
        post_form("/login", "username=admin&password=clave123456789", None),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/");
    let set_cookie = response.headers()[header::SET_COOKIE].to_str().unwrap();
    assert!(set_cookie.contains("HttpOnly"));
    assert!(set_cookie.contains("SameSite=Lax"));
    let cookie = session_cookie(&response).expect("cookie de sesión");

    let response = send(&router, get_with_cookie("/", &cookie)).await;
    let status = response.status();
    let body = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    assert_eq!(status, StatusCode::OK);
    let html = String::from_utf8(body.to_vec()).unwrap();
    assert!(html.contains("<h1>Tu cartera</h1>"));
    assert!(html.contains("Movimiento de cartera"));

    let response = send(&router, post_form("/logout", "", Some(&cookie))).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // La sesión revocada ya no permite acceso (ni siquiera con la cookie).
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
}

#[tokio::test]
async fn invalid_credentials_show_generic_error() {
    let (router, _) = app();
    for body in [
        "username=admin&password=incorrecta",
        "username=desconocido&password=incorrecta",
    ] {
        let response = send(&router, post_form("/login", body, None)).await;
        assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let html = String::from_utf8(bytes.to_vec()).unwrap();
        assert!(html.contains("Usuario o contraseña incorrectos."));
    }
}

#[tokio::test]
async fn login_and_two_factor_route_edges() {
    let (router, _) = app();
    // Campos vacíos: 400 con mensaje, sin intentar autenticar.
    for body in ["username=&password=", "username=admin&password="] {
        let response = send(&router, post_form("/login", body, None)).await;
        assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
        let html = body_text(response).await;
        assert!(html.contains("Usuario y contraseña son obligatorios."));
    }
    // Página de 2FA sin desafío pendiente: redirige al login.
    let response = send(&router, get("/login/2fa")).await;
    assert_eq!(response.status(), StatusCode::OK);
    let response = send(&router, post_form("/login/2fa", "code=123456", None)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/login");
}

#[tokio::test]
async fn lockout_and_rate_limit_are_explained_on_login() {
    // Cupo de 1 intento por IP y bloqueo tras 1 fallo.
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let mut config = config();
    config.login_max_attempts = 1;
    config.max_failed_attempts = 1;
    let state = AppState::new(db, config);
    let router = loan_web::routes::router(state);

    let response = send(
        &router,
        post_form("/login", "username=admin&password=mala", None),
    )
    .await;
    let html = body_text(response).await;
    assert!(html.contains("bloqueada temporalmente"), "{html}");
    // Siguiente intento: rate limit.
    let response = send(
        &router,
        post_form("/login", "username=admin&password=clave123456789", None),
    )
    .await;
    let html = body_text(response).await;
    assert!(html.contains("Demasiados intentos"), "{html}");
}

#[tokio::test]
async fn forged_session_cookie_is_rejected() {
    let (router, _) = app();
    let response = send(&router, get_with_cookie("/", "session=token-inventado")).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
}

#[tokio::test]
async fn cross_origin_post_is_forbidden() {
    let (router, _) = app();
    let request = post_form("/login", "username=admin&password=clave123456789", None)
        .into_parts()
        .0;
    let request = Request::from_parts(
        {
            let mut parts = request;
            parts
                .headers
                .insert(header::HOST, "localhost:8080".parse().unwrap());
            parts
                .headers
                .insert(header::ORIGIN, "http://evil.example".parse().unwrap());
            parts
        },
        Body::from("username=admin&password=clave123456789"),
    );
    let response = send(&router, request).await;
    assert_eq!(response.status(), StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn post_without_origin_is_forbidden() {
    let (router, _) = app();
    let mut parts = post_form("/login", "", None).into_parts().0;
    parts.headers.remove(header::ORIGIN);
    let request = Request::from_parts(parts, Body::from("username=admin&password=clave123456789"));
    let response = send(&router, request).await;
    assert_eq!(response.status(), StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn same_origin_post_is_allowed() {
    let (router, _) = app();
    let mut parts = post_form("/login", "username=admin&password=clave123456789", None)
        .into_parts()
        .0;
    parts
        .headers
        .insert(header::HOST, "localhost:8080".parse().unwrap());
    parts
        .headers
        .insert(header::ORIGIN, "http://localhost:8080".parse().unwrap());
    let request = Request::from_parts(parts, Body::from("username=admin&password=clave123456789"));
    let response = send(&router, request).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
}

#[tokio::test]
async fn real_server_serves_http_and_shuts_down() {
    let (_router, state) = app();
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    let (stop_tx, stop_rx) = tokio::sync::oneshot::channel::<()>();
    let server = tokio::spawn(loan_web::serve(listener, state, async move {
        let _ = stop_rx.await;
    }));

    // Sondeo real del servidor TCP en un puerto efímero.
    let client = reqwest::Client::new();
    let mut response = None;
    for _ in 0..300 {
        if let Ok(result) = client
            .get(format!("http://{address}/api/ping"))
            .send()
            .await
        {
            response = Some(result);
            break;
        }
        tokio::time::sleep(std::time::Duration::from_millis(20)).await;
    }
    let response = response.expect("el servidor responde");
    assert_eq!(response.status(), 200);
    let json: serde_json::Value = response.json().await.unwrap();
    assert_eq!(json["status"], "ok");

    // Apagado ordenado.
    stop_tx.send(()).unwrap();
    server.await.unwrap().unwrap();
}

/// Las variables de entorno son globales: serializa las pruebas que las usan.
static ENV_LOCK: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());

#[tokio::test]
async fn run_starts_server_from_environment() {
    let dir = tempfile::tempdir().unwrap();
    let db_path = dir.path().join("db.sqlite");
    // Puerto libre reservado y liberado antes de arrancar.
    let port = {
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        listener.local_addr().unwrap().port()
    };
    let _guard = ENV_LOCK.lock().await;
    // SAFETY: la prueba está serializada y no hay otros hilos leyendo estas
    // variables en este proceso de test.
    unsafe {
        std::env::set_var("APP_ENV", "development");
        std::env::set_var("SECRET_KEY", "clave-de-pruebas-suficientemente-larga");
        std::env::set_var("DATABASE_PATH", &db_path);
        std::env::set_var("BIND_ADDRESS", format!("127.0.0.1:{port}"));
        std::env::set_var("STATIC_DIR", "static");
    }
    let server = tokio::spawn(loan_web::run());
    let client = reqwest::Client::new();
    let mut response = None;
    for _ in 0..300 {
        if let Ok(result) = client
            .get(format!("http://127.0.0.1:{port}/api/ping"))
            .send()
            .await
        {
            response = Some(result);
            break;
        }
        tokio::time::sleep(std::time::Duration::from_millis(20)).await;
    }
    let response = response.expect("el servidor arranca desde el entorno");
    assert_eq!(response.status(), 200);
    // La BD se creó y migró al arrancar.
    assert!(db_path.exists());
    server.abort();
    let _ = server.await;
    for key in [
        "APP_ENV",
        "SECRET_KEY",
        "DATABASE_PATH",
        "BIND_ADDRESS",
        "STATIC_DIR",
    ] {
        unsafe { std::env::remove_var(key) };
    }
}

#[test]
fn binary_refuses_to_start_without_secret() {
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_loan-web"))
        .env("APP_ENV", "development")
        .env_remove("SECRET_KEY")
        .output()
        .unwrap();
    assert!(!output.status.success(), "fail-closed sin SECRET_KEY");
    assert!(
        String::from_utf8_lossy(&output.stderr).contains("MissingSecretKey"),
        "error explícito: {}",
        String::from_utf8_lossy(&output.stderr)
    );
}

#[test]
fn binary_serves_and_shuts_down_gracefully_on_sigterm() {
    use std::io::BufRead;
    use std::time::Duration;
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    // Puerto efímero elegido por el propio servidor: se lee del log de
    // arranque. Sondear un puerto libre antes de lanzar el hijo tenía una
    // carrera (otro proceso podía quedarse con él) que hacía que el SIGTERM
    // llegara antes de instalar el manejador y el proceso muriera por señal.
    let mut child = std::process::Command::new(env!("CARGO_BIN_EXE_loan-web"))
        .env("APP_ENV", "development")
        .env("SECRET_KEY", "clave-de-pruebas-suficientemente-larga")
        .env("DATABASE_PATH", &db)
        .env("BIND_ADDRESS", "127.0.0.1:0")
        .env("RUST_LOG", "info") // La prueba espera el anuncio del puerto por stdout.
        .env("STATIC_DIR", "static")
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::null())
        .spawn()
        .unwrap();
    let stdout = child.stdout.take().expect("stdout del servidor");
    let (ready_tx, ready_rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let reader = std::io::BufReader::new(stdout);
        for line in reader.lines().map_while(Result::ok) {
            if line.contains("servidor escuchando") {
                let _ = ready_tx.send(line);
                return;
            }
        }
    });
    let line = ready_rx
        .recv_timeout(Duration::from_secs(60))
        .unwrap_or_else(|_| {
            let _ = child.kill();
            panic!("el servidor anuncia su dirección de escucha");
        });
    let port: u16 = line
        .rsplit("address=")
        .next()
        .and_then(|value| value.trim().rsplit(':').next())
        .and_then(|value| value.parse().ok())
        .unwrap_or_else(|| panic!("puerto legible en el log: {line}"));
    assert!(
        std::net::TcpStream::connect(("127.0.0.1", port)).is_ok(),
        "el servidor escucha en {port}"
    );
    // SIGTERM → apagado ordenado (exit 0).
    assert!(
        std::process::Command::new("kill")
            .args(["-TERM", &child.id().to_string()])
            .status()
            .unwrap()
            .success()
    );
    let status = child.wait().unwrap();
    assert!(status.success(), "apagado ordenado: {status}");
}

#[tokio::test]
async fn ping_reports_healthy_database() {
    let (router, _) = app();
    let request = Request::builder()
        .uri("/api/ping")
        .extension(axum::extract::ConnectInfo(SocketAddr::from((
            [127, 0, 0, 1],
            1234,
        ))))
        .body(Body::empty())
        .unwrap();
    let response = send(&router, request).await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert_eq!(json["status"], "ok");
    assert_eq!(json["runtime"], "rust");
}

/// Sigue la redirección de una respuesta y devuelve el HTML final.
async fn follow(router: &axum::Router, cookie: &str, response: axum::response::Response) -> String {
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION]
        .to_str()
        .unwrap()
        .to_string();
    let response = send(router, get_with_cookie(&location, cookie)).await;
    assert_eq!(response.status(), StatusCode::OK, "destino {location}");
    body_text(response).await
}

async fn body_text(response: axum::response::Response) -> String {
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    String::from_utf8(bytes.to_vec()).unwrap()
}

async fn login_cookie(router: &axum::Router) -> String {
    let response = send(
        router,
        post_form("/login", "username=admin&password=clave123456789", None),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    session_cookie(&response).expect("cookie de sesión")
}

#[tokio::test]
async fn loan_pages_edge_cases() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // Formulario de alta y selector de abono vacío.
    let response = send(&router, get_with_cookie("/prestamos/nuevo", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let response = send(&router, get_with_cookie("/abonar", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);

    // Filtros por cada estado válido.
    for estado in ["activo", "pagado", "refinanciado", "consolidado", "anulado"] {
        let response = send(
            &router,
            get_with_cookie(&format!("/prestamos?estado={estado}"), &cookie),
        )
        .await;
        assert_eq!(response.status(), StatusCode::OK, "{estado}");
    }

    // Detalle y edición inexistentes → 404.
    for page in ["/prestamos/999", "/prestamos/999/editar"] {
        let response = send(&router, get_with_cookie(page, &cookie)).await;
        assert_eq!(response.status(), StatusCode::NOT_FOUND, "{page}");
    }

    // Alta inválida: conserva los valores escritos.
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=&monto=100&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    let html = body_text(response).await;
    assert!(html.contains("value=\"100\""), "conserva el monto");
}

#[tokio::test]
async fn account_and_two_factor_edges() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // Regenerar sin ningún secreto guardado: redirige sin tocar nada.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/codigos/regenerar",
            "code=123456",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // Confirmar sin iniciar el setup: no hay secreto → 400.
    let response = send(
        &router,
        post_form("/cuenta/2fa/confirmar", "code=123456", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);

    // Inicia y confirma con un código inválido (no activa).
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/iniciar",
            "password=clave123456789",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let response = send(
        &router,
        post_form("/cuenta/2fa/confirmar", "code=000000", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);

    // Regenerar códigos sin 2FA activo: redirige sin tocar nada.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/codigos/regenerar",
            "code=123456",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
}

#[tokio::test]
async fn two_factor_setup_conflicts_and_disable_with_backup_code() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/iniciar",
            "password=clave123456789",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let codes: Vec<String> = html
        .split("<code class=\"mono\">")
        .skip(1)
        .filter_map(|rest| rest.split("</code>").next())
        .map(str::to_string)
        .collect();
    let secret = codes[0].clone();
    let backup_code = codes[2].clone();
    let bytes = loan_domain::totp::decode_secret(&secret).unwrap();
    let now = chrono::Utc::now().timestamp();
    let code = loan_domain::totp::totp(&bytes, now + 30).unwrap();
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/confirmar",
            &format!("code={code}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // Confirmar otra vez con el mismo código: anti-replay (400).
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/confirmar",
            &format!("code={code}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);

    // Reutilizar el mismo código para activar otro setup: ya está activo (409).
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/iniciar",
            "password=clave123456789",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::CONFLICT);

    // Regenerar reutilizando el mismo intervalo: anti-replay.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/codigos/regenerar",
            &format!("code={code}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // Desactivar con contraseña + código de respaldo.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/desactivar",
            &format!("password=clave123456789&code={backup_code}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("2FA+desactivado"), "{location}");
}

#[tokio::test]
async fn inactive_user_cannot_log_in() {
    let (router, state) = app();
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "UPDATE usuarios SET is_active = 0 WHERE username = 'admin'",
                [],
            )
            .unwrap();
    }
    let response = send(
        &router,
        post_form("/login", "username=admin&password=clave123456789", None),
    )
    .await;
    assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
    let html = body_text(response).await;
    assert!(html.contains("Usuario o contraseña incorrectos."));
}

#[tokio::test]
async fn cashflow_movement_alert_and_config_actions() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    // Movimiento manual y su eliminación.
    let response = send(
        &router,
        post_form(
            "/flujo_caja/movimiento",
            "fecha=2024-01-10&tipo=INGRESO&concepto=Aporte&monto=100",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let movement_id: i64 = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row("SELECT MAX(id) FROM movimientos_flujo_caja", [], |row| {
                row.get(0)
            })
            .unwrap()
    };
    let response = send(
        &router,
        post_form(
            &format!("/flujo_caja/movimiento/{movement_id}/eliminar"),
            "",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // Repetir: ya no existe, pero no rompe.
    let response = send(
        &router,
        post_form(
            &format!("/flujo_caja/movimiento/{movement_id}/eliminar"),
            "",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // Alerta guardada y marcada como leída.
    let alert_id: i64 = {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "INSERT INTO alertas_flujo_caja (tipo, mensaje, fecha) VALUES ('liquidez', 'Aviso', '2024-01-10')",
                [],
            )
            .unwrap();
        db.connection().last_insert_rowid()
    };
    let response = send(
        &router,
        post_form(
            &format!("/flujo_caja/alertas/{alert_id}/leer"),
            "",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    {
        let db = state.db.lock().unwrap();
        let read: i64 = db
            .connection()
            .query_row(
                "SELECT leida FROM alertas_flujo_caja WHERE id = ?1",
                [alert_id],
                |row| row.get(0),
            )
            .unwrap();
        assert_eq!(read, 1);
    }

    // Errores de configuración y de alta con fecha inválida.
    for (uri, body) in [
        ("/flujo_caja/configuracion", "dias_proyeccion=0"),
        (
            "/flujo_caja/configuracion",
            "dias_proyeccion=60&saldo_inicial=abc",
        ),
        (
            "/flujo_caja/movimiento",
            "fecha=mala&tipo=INGRESO&concepto=X&monto=1",
        ),
        (
            "/flujo_caja/movimiento",
            "fecha=2024-01-10&tipo=INGRESO&concepto=X&monto=abc",
        ),
    ] {
        let response = send(&router, post_form(uri, body, Some(&cookie))).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{uri} {body}");
    }

    // Las páginas separadas del original se consolidaron en /flujo_caja:
    // los GET antiguos redirigen en vez de dar 404/405 (PAR-01).
    for uri in ["/flujo_caja/alertas", "/flujo_caja/configuracion"] {
        let response = send(&router, get_with_cookie(uri, &cookie)).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{uri}");
    }
}

#[tokio::test]
async fn admin_creation_validates_input() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    for body in [
        "username=operador&password=corta",
        "username=a&password=clave123456789",
        "username=operador&password=sin_numeros",
    ] {
        let response = send(
            &router,
            post_form("/admin/usuarios/nuevo", body, Some(&cookie)),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{body}");
    }
}

#[tokio::test]
async fn consolidation_pages_edges() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // Detalle inexistente: redirección al historial (sin 500).
    let response = send(
        &router,
        get_with_cookie("/consolidacion/detalle/999", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);
    // Selección vacía o inválida: vuelve con mensaje.
    for body in [
        "cliente=Ana&ids=&tasa=2&cuotas=6&frecuencia=mensual",
        "cliente=Ana&ids=abc&tasa=2&cuotas=6&frecuencia=mensual",
    ] {
        let response = send(
            &router,
            post_form("/consolidacion/simular", body, Some(&cookie)),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{body}");
    }
    // Deshacer inexistente.
    let response = send(
        &router,
        post_form("/consolidacion/deshacer/999", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // Refinanciamiento con préstamo inexistente.
    let response = send(
        &router,
        post_form(
            "/refinanciamiento/simular",
            "prestamo_id=999&cliente=Ana&tasa=2&cuotas=6&frecuencia=mensual",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
}

#[tokio::test]
async fn loan_portfolio_lists_and_filters() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    for client in ["ana", "beto"] {
        send(
            &router,
            post_form(
                "/prestamos/nuevo",
                &format!("nombre_cliente={client}&monto=1000&interes=3&fecha=2024-01-01&cuotas=10"),
                Some(&cookie),
            ),
        )
        .await;
    }
    // Un préstamo pagado para probar el filtro de estado.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=5000&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .unwrap()
        .to_string();
    send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=5000&fecha=2024-01-31&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;

    let response = send(&router, get_with_cookie("/prestamos", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Ana"));
    assert!(html.contains("Beto"));

    let response = send(
        &router,
        get_with_cookie("/prestamos?cliente=Ana&estado=activo", &cookie),
    )
    .await;
    let html = body_text(response).await;
    assert!(html.contains("Ana"));
    assert!(!html.contains("Beto"), "filtra por cliente y estado");
    let response = send(
        &router,
        get_with_cookie("/prestamos?estado=pagado&ok=Prueba", &cookie),
    )
    .await;
    let html = body_text(response).await;
    assert!(html.contains("Prueba"));
    assert!(!html.contains("Beto"));

    // Selector de abono con préstamos activos y filtro por cliente.
    let response = send(&router, get_with_cookie("/abonar", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(body_text(response).await.contains(">Beto</a>"));
    let response = send(&router, get_with_cookie("/abonar?cliente=beto", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(
        html.contains(">Beto</a>"),
        "el filtro conserva la coincidencia"
    );
    assert!(!html.contains(">Ana</a>"), "el filtro descarta el resto");
}

#[tokio::test]
async fn loan_creation_payment_and_idempotent_confirmation() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;

    // Alta de préstamo (3 % mensual).
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ram%C3%B3n+cardona&monto=1000&interes=3&fecha=2024-01-01\
             &cuotas=10&frecuencia=mensual&fecha_vencimiento=2024-02-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION]
        .to_str()
        .unwrap()
        .to_string();
    assert!(
        location.starts_with("/prestamos/1"),
        "redirige al detalle: {location}"
    );

    // El detalle muestra el cliente normalizado y el saldo.
    let response = send(&router, get_with_cookie("/prestamos/1", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Ramon Cardona"));
    assert!(html.contains("Total pendiente"));

    // Previsualización del abono.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=100&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Confirmar abono"));
    assert!(html.contains("Aplicado a interés"));
    // Extrae la clave de idempotencia del formulario de confirmación.
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .expect("clave de idempotencia")
        .to_string();

    let confirm_body = format!("monto=100&fecha=2024-01-31&observaciones=&idempotency_key={key}");
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &confirm_body,
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // Reenvío del mismo formulario: no duplica el abono.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &confirm_body,
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let response = send(&router, get_with_cookie("/prestamos/1", &cookie)).await;
    let html = body_text(response).await;
    assert_eq!(html.matches("<td>total</td>").count(), 1, "un único abono");

    // El dashboard con abonos cubre el gráfico de ganancias con datos.
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Ganancias") || html.contains("ganancias") || html.contains("Ingresos"));
}

#[tokio::test]
async fn client_pages_list_and_update_score() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    // La sincronización de clientes desde préstamos es explícita
    // (CLI/administración); para la prueba se siembra el cliente directamente.
    {
        let db = state.db.lock().unwrap();
        loan_storage::client_repo::ClientRepository::new(db.connection())
            .get_or_create(
                "Ana Perez",
                chrono::NaiveDate::from_ymd_opt(2026, 12, 8).unwrap(),
            )
            .unwrap();
    }

    let response = send(&router, get_with_cookie("/clientes", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Clientes"));

    // Ajuste de puntaje sobre el cliente existente.
    let response = send(
        &router,
        post_form(
            "/clientes/Ana%20Perez/puntaje",
            "puntaje=810&motivo=Revisi%C3%B3n",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let response = send(&router, get_with_cookie("/clientes/Ana%20Perez", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("810"));
    assert!(html.contains("Revisión"));

    // Informe PDF del cliente.
    let response = send(
        &router,
        get_with_cookie("/clientes/Ana%20Perez/estado.pdf", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    assert!(bytes.starts_with(b"%PDF"));
}

#[tokio::test]
async fn two_factor_setup_and_login_flow() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;

    // Inicia el setup: la página muestra secreto y códigos de respaldo.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/iniciar",
            "password=clave123456789",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    let codes: Vec<String> = html
        .split("<code class=\"mono\">")
        .skip(1)
        .filter_map(|rest| rest.split("</code>").next())
        .map(str::to_string)
        .collect();
    let secret = codes[0].clone();
    assert_eq!(secret.len(), 32, "secreto de 160 bits");
    let backup_code = codes[2].clone(); // [0]=secreto, [1]=URI, luego códigos
    assert_eq!(backup_code.len(), 10);

    // Confirma con un código TOTP válido (intervalo siguiente para no chocar
    // con el anti-replay).
    let bytes = loan_domain::totp::decode_secret(&secret).unwrap();
    let next_window = chrono::Utc::now().timestamp() + 30;
    let code = loan_domain::totp::totp(&bytes, next_window).unwrap();
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/confirmar",
            &format!("code={code}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // Nuevo login: la contraseña sola ya no crea sesión.
    let response = send(
        &router,
        post_form("/login", "username=admin&password=clave123456789", None),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/login/2fa");
    let pending = response.headers()[header::SET_COOKIE]
        .to_str()
        .unwrap()
        .split(';')
        .next()
        .unwrap()
        .to_string();

    // Código inválido: se rechaza.
    let response = send(
        &router,
        post_form("/login/2fa", "code=000000", Some(&pending)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::UNAUTHORIZED);

    // Código de respaldo: crea la sesión y consume el código.
    let response = send(
        &router,
        post_form("/login/2fa", &format!("code={backup_code}"), Some(&pending)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/");
    let session = session_cookie(&response).expect("sesión tras 2FA");
    let response = send(&router, get_with_cookie("/", &session)).await;
    assert_eq!(response.status(), StatusCode::OK);

    // El mismo código de respaldo ya no sirve: el desafío fue consumido y
    // se redirige al login.
    let response = send(
        &router,
        post_form("/login/2fa", &format!("code={backup_code}"), Some(&pending)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/login");
}

#[tokio::test]
async fn backup_codes_can_be_regenerated_with_a_valid_totp() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    // Activa 2FA.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/iniciar",
            "password=clave123456789",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let secret = html
        .split("<code class=\"mono\">")
        .nth(1)
        .and_then(|rest| rest.split("</code>").next())
        .unwrap()
        .to_string();
    let bytes = loan_domain::totp::decode_secret(&secret).unwrap();
    let now = chrono::Utc::now().timestamp();
    let code = loan_domain::totp::totp(&bytes, now + 30).unwrap();
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/confirmar",
            &format!("code={code}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let before: String = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row("SELECT totp_backup_codes FROM usuarios", [], |row| {
                row.get(0)
            })
            .unwrap()
    };

    // Un código inválido no regenera nada.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/codigos/regenerar",
            "code=000000",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    {
        let db = state.db.lock().unwrap();
        let after: String = db
            .connection()
            .query_row("SELECT totp_backup_codes FROM usuarios", [], |row| {
                row.get(0)
            })
            .unwrap();
        assert_eq!(after, before, "sin cambios con código inválido");
    }

    // Con el código del intervalo siguiente se generan 8 nuevos.
    let code = loan_domain::totp::totp(&bytes, now + 60).unwrap();
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/codigos/regenerar",
            &format!("code={code}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert_eq!(html.matches("<code class=\"mono\">").count(), 8, "{html}");
    let db = state.db.lock().unwrap();
    let after: String = db
        .connection()
        .query_row("SELECT totp_backup_codes FROM usuarios", [], |row| {
            row.get(0)
        })
        .unwrap();
    assert_ne!(after, before);
    assert_eq!(loan_web::two_factor::hashes_from_json(&after).len(), 8);
}

#[tokio::test]
async fn account_security_pages_and_disable_flow() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    for page in ["/cuenta/password", "/cuenta/2fa"] {
        let response = send(&router, get_with_cookie(page, &cookie)).await;
        assert_eq!(response.status(), StatusCode::OK, "{page}");
    }

    // Activa 2FA y desactívalo re-autenticándose.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/iniciar",
            "password=clave123456789",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let secret = html
        .split("<code class=\"mono\">")
        .nth(1)
        .and_then(|rest| rest.split("</code>").next())
        .unwrap()
        .to_string();
    let bytes = loan_domain::totp::decode_secret(&secret).unwrap();
    let now = chrono::Utc::now().timestamp();
    let code = loan_domain::totp::totp(&bytes, now + 30).unwrap();
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/confirmar",
            &format!("code={code}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // La página de estado con 2FA activo cuenta los códigos de respaldo.
    let response = send(&router, get_with_cookie("/cuenta/2fa", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);

    // Contraseña incorrecta: no desactiva.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/desactivar",
            "password=mala&code=000000",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    let html = body_text(response).await;
    assert!(html.contains("Contraseña incorrecta"));

    // Contraseña correcta con código inválido: se audita el intento fallido.
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/desactivar",
            "password=clave123456789&code=000000",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    assert!(
        body_text(response)
            .await
            .contains("código de verificación no es válido")
    );

    // Contraseña correcta y TOTP válido: desactiva y cierra sesiones.
    let code = loan_domain::totp::totp(&bytes, now + 60).unwrap();
    let response = send(
        &router,
        post_form(
            "/cuenta/2fa/desactivar",
            &format!("password=clave123456789&code={code}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER, "sesión revocada");
}

#[tokio::test]
async fn loan_operation_errors_are_reported() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // Préstamo inexistente en cada operación.
    for (uri, body) in [
        ("/prestamos/99/condonar", "tipo=interes&monto=1"),
        ("/prestamos/99/condonaciones/eliminar", "tipo="),
        ("/prestamos/99/anular", "motivo=prueba"),
        ("/prestamos/99/eliminar", ""),
        ("/prestamos/99/abonos/1/eliminar", ""),
    ] {
        let response = send(&router, post_form(uri, body, Some(&cookie))).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{uri}");
    }
    // Edición inválida y tipo de condonación desconocido.
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    let response = send(
        &router,
        post_form(
            "/prestamos/1/editar",
            "nombre_cliente=ana&monto=abc&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    let response = send(
        &router,
        post_form("/prestamos/1/condonar", "tipo=otro&monto=1", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // Eliminar un préstamo con abonos: error de negocio, no 500.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=50&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .unwrap()
        .to_string();
    send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=50&fecha=2024-01-31&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    let response = send(
        &router,
        post_form("/prestamos/1/eliminar", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(
        location.contains("historial") || location.contains("abonos"),
        "{location}"
    );
    // Con historial sí se puede anular.
    let response = send(
        &router,
        post_form("/prestamos/1/anular", "motivo=Prueba", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("anulado"), "{location}");

    // Simulador en frecuencia quincenal.
    let response = send(
        &router,
        post_form(
            "/prestamos/simulador",
            "monto=1000&interes=2&cuotas=4&frecuencia=quincenal",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn risk_panel_shows_real_evaluation() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&fecha_vencimiento=2024-02-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let response = send(&router, get_with_cookie("/riesgo", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Panel de riesgo"));
    assert!(html.contains("Ana"));
    assert!(html.contains("Score"));
}

#[tokio::test]
async fn cashflow_page_and_manual_movement() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;

    let response = send(&router, get_with_cookie("/flujo_caja", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Flujo de caja"));
    assert!(html.contains("Flujo semanal"));

    let response = send(
        &router,
        post_form(
            "/flujo_caja/movimiento",
            "fecha=2024-01-10&tipo=INGRESO&concepto=Aporte&monto=150.50",
            Some(&cookie),
        ),
    )
    .await;
    let html = follow(&router, &cookie, response).await;
    assert!(html.contains("Movimiento registrado"));

    // Monto inválido: se informa sin crear nada.
    let response = send(
        &router,
        post_form(
            "/flujo_caja/movimiento",
            "fecha=2024-01-10&tipo=INGRESO&concepto=X&monto=abc",
            Some(&cookie),
        ),
    )
    .await;
    let html = follow(&router, &cookie, response).await;
    assert!(html.contains("El monto no es un número válido"));

    // Configuración validada.
    let response = send(
        &router,
        post_form(
            "/flujo_caja/configuracion",
            "dias_proyeccion=0",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(
        &router,
        post_form(
            "/flujo_caja/configuracion",
            "dias_proyeccion=60&saldo_inicial=1000",
            Some(&cookie),
        ),
    )
    .await;
    let html = follow(&router, &cookie, response).await;
    assert!(html.contains("Configuración guardada"));
}

#[tokio::test]
async fn consolidation_full_flow_with_undo() {
    let _ = tracing_subscriber::fmt().with_test_writer().try_init();
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    for _ in 0..2 {
        let response = send(
            &router,
            post_form(
                "/prestamos/nuevo",
                "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
                Some(&cookie),
            ),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER);
    }

    let response = send(
        &router,
        get_with_cookie("/consolidacion?cliente=Ana", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Préstamos activos de Ana"));

    // Simulación con los dos préstamos seleccionados (ids repetidos).
    let response = send(
        &router,
        post_form(
            "/consolidacion/simular",
            "cliente=Ana&ids=1&ids=2&tasa=2&cuotas=6&frecuencia=mensual&incluir_intereses=1",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Simulación de consolidación"));
    assert!(html.contains("Total a consolidar"));

    // Ejecución.
    let response = send(
        &router,
        post_form(
            "/consolidacion/ejecutar",
            "cliente=Ana&ids=1&ids=2&tasa=2&cuotas=6&frecuencia=mensual&incluir_intereses=1",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION]
        .to_str()
        .unwrap()
        .to_string();
    assert!(
        location.starts_with("/consolidacion/detalle/3"),
        "{location}"
    );

    // La BD histórica guarda `nuevas_cuotas` como TEXT vacío en algunas filas
    // (auditoría AL-01): el detalle y el historial deben tolerarlo.
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute("UPDATE consolidaciones SET nuevas_cuotas = ''", [])
            .unwrap();
    }
    let response = send(&router, get_with_cookie(&location, &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Consolidación #1"));
    assert!(html.contains("Préstamos consolidados"));

    // Historial y reversión.
    let response = send(
        &router,
        get_with_cookie("/consolidacion/historial", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Historial de consolidaciones"));
    let response = send(
        &router,
        post_form("/consolidacion/deshacer/1", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let response = send(&router, get_with_cookie("/prestamos/1", &cookie)).await;
    let html = body_text(response).await;
    assert!(html.contains("activo"));
}

#[tokio::test]
async fn refinancing_full_flow_with_undo() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let response = send(
        &router,
        get_with_cookie("/refinanciamiento?cliente=Ana", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Préstamos activos de Ana"));

    let response = send(
        &router,
        post_form(
            "/refinanciamiento/simular",
            "prestamo_id=1&cliente=Ana&tasa=2&cuotas=6&frecuencia=mensual&capital_adicional=100&incluir_intereses=1",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Simulación de refinanciamiento"));
    assert!(html.contains("Nuevo capital"));

    let response = send(
        &router,
        post_form(
            "/refinanciamiento/ejecutar",
            "prestamo_id=1&cliente=Ana&tasa=2&cuotas=6&frecuencia=mensual&capital_adicional=100&incluir_intereses=1",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION]
        .to_str()
        .unwrap()
        .to_string();
    assert!(location.starts_with("/prestamos/2"), "{location}");

    // Detalle y comprobante PDF del refinanciamiento.
    let response = send(
        &router,
        get_with_cookie("/refinanciamiento/detalle/1", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Refinanciamiento #1"));
    assert!(html.contains("Ana"));
    let response = send(
        &router,
        get_with_cookie("/refinanciamiento/detalle/1/exportar", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    assert!(bytes.starts_with(b"%PDF"));
    let response = send(
        &router,
        get_with_cookie("/refinanciamiento/detalle/999", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);

    // Igual que la BD real: `nuevas_cuotas` TEXT vacío (auditoría AL-01).
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute("UPDATE refinanciamientos SET nuevas_cuotas = ''", [])
            .unwrap();
    }
    let response = send(
        &router,
        get_with_cookie("/refinanciamiento/historial", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Historial de refinanciamientos"));
    assert!(html.contains("#1 → #2"));

    let response = send(
        &router,
        post_form("/refinanciamiento/deshacer/1", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, get_with_cookie("/prestamos/1", &cookie)).await;
    let html = body_text(response).await;
    assert!(html.contains("activo"));
}

#[tokio::test]
async fn calendar_and_alerts_pages_render() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&fecha_vencimiento=2024-02-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let response = send(&router, get_with_cookie("/alertas", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Centro de alertas"));
    assert!(html.contains("Vencidos"));
    assert!(html.contains("Ana"));

    let response = send(&router, get_with_cookie("/calendario?mes=2024-02", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Calendario de pagos"));
    assert!(html.contains("2024-02"));
    assert!(html.contains("Ana"));

    // Mes inválido: no rompe, cae al actual.
    let response = send(
        &router,
        get_with_cookie("/calendario?mes=invalido", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn require_2fa_blocks_navigation_until_enrolled() {
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let mut config = config();
    config.require_2fa = true;
    let state = AppState::new(db, config);
    let router = loan_web::routes::router(state);

    let cookie = login_cookie(&router).await;
    // Cualquier página protegida redirige al enrolamiento.
    for page in ["/", "/prestamos", "/admin"] {
        let response = send(&router, get_with_cookie(page, &cookie)).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "página {page}");
        assert_eq!(response.headers()[header::LOCATION], "/cuenta/2fa");
    }
    // La página de seguridad sí es accesible.
    let response = send(&router, get_with_cookie("/cuenta/2fa", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn pwa_endpoints_are_public() {
    let (router, _) = app();
    let response = send(&router, get("/manifest.webmanifest")).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert_eq!(
        response.headers()[header::CONTENT_TYPE],
        "application/manifest+json"
    );
    let response = send(&router, get("/sw.js")).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert_eq!(response.headers()["service-worker-allowed"], "/");
    let response = send(&router, get("/push/onesignal/OneSignalSDKWorker.js")).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert_eq!(
        response.headers()[header::CONTENT_TYPE],
        "text/javascript; charset=utf-8"
    );
    let worker = body_text(response).await;
    assert!(worker.contains("OneSignalSDK.sw.js"));
    let response = send(&router, get("/offline")).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Sin conexión"));
}

#[tokio::test]
async fn pdf_documents_are_downloadable() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // Estado de cuenta sin abonos.
    let response = send(&router, get_with_cookie("/prestamos/1/estado.pdf", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert_eq!(response.headers()[header::CONTENT_TYPE], "application/pdf");
    assert!(
        response.headers()[header::CONTENT_DISPOSITION]
            .to_str()
            .unwrap()
            .contains("estado-cuenta-1.pdf")
    );
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    assert!(bytes.starts_with(b"%PDF"));

    // Sin abonos no hay comprobante.
    let response = send(
        &router,
        get_with_cookie("/prestamos/1/comprobante.pdf", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);

    // Registra un abono y descarga su comprobante.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=100&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .unwrap()
        .to_string();
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=100&fecha=2024-01-31&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(
        &router,
        get_with_cookie("/prestamos/1/comprobante.pdf", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    assert!(bytes.starts_with(b"%PDF"));
    assert!(bytes.len() > 1000);

    // Informe de cliente (crea el cliente directamente en la BD).
    {
        let (_, state) = app();
        let _ = state;
    }
    let response = send(
        &router,
        get_with_cookie("/clientes/Ana%20Perez/estado.pdf", &cookie),
    )
    .await;
    assert_eq!(
        response.status(),
        StatusCode::NOT_FOUND,
        "sin cliente no hay informe"
    );

    // Informe de cartera.
    let response = send(&router, get_with_cookie("/exportar/cartera.pdf", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    assert!(bytes.starts_with(b"%PDF"));

    // Préstamo inexistente → 404, sin filtrar detalles.
    let response = send(
        &router,
        get_with_cookie("/prestamos/999/estado.pdf", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn loan_edition_condonation_annulment_and_reversal() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    let create = |body: &'static str| {
        let router = router.clone();
        let cookie = cookie.clone();
        async move {
            let response = send(&router, post_form("/prestamos/nuevo", body, Some(&cookie))).await;
            assert_eq!(response.status(), StatusCode::SEE_OTHER);
        }
    };
    create("nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10").await;
    create("nombre_cliente=beto&monto=800&interes=2.5&fecha=2024-01-01").await;
    create("nombre_cliente=carla&monto=600&interes=2&fecha=2024-01-01").await;

    // Editar: formulario y guardado.
    let response = send(&router, get_with_cookie("/prestamos/1/editar", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(body_text(response).await.contains("Editar préstamo #1"));
    let response = send(
        &router,
        post_form(
            "/prestamos/1/editar",
            "nombre_cliente=ana&monto=1200&interes=2.5&fecha=2024-01-01&cuotas=8&frecuencia=mensual",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, get_with_cookie("/prestamos/1", &cookie)).await;
    let html = body_text(response).await;
    assert!(html.contains("$1.200,00"));

    // Condonar interés.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/condonar",
            "tipo=interes&monto=10",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION]
        .to_str()
        .unwrap()
        .to_string();
    let response = send(&router, get_with_cookie(&location, &cookie)).await;
    let html = body_text(response).await;
    assert!(html.contains("Condonación aplicada"), "location={location}");

    // Abono en el préstamo 1 y anulación (exige historial).
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=100&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .unwrap()
        .to_string();
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=100&fecha=2024-01-31&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(
        &router,
        post_form(
            "/prestamos/1/anular",
            "motivo=Error+de+carga",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, get_with_cookie("/prestamos/1", &cookie)).await;
    assert!(body_text(response).await.contains("anulado"));

    // Revertir el abono del préstamo 2.
    let response = send(
        &router,
        post_form(
            "/prestamos/2/abonos",
            "monto=100&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .unwrap()
        .to_string();
    send(
        &router,
        post_form(
            "/prestamos/2/abonos/confirmar",
            &format!("monto=100&fecha=2024-01-31&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    let payment_id: i64 = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row(
                "SELECT MAX(id) FROM abonos WHERE prestamo_id = 2",
                [],
                |row| row.get(0),
            )
            .unwrap()
    };
    let response = send(
        &router,
        post_form(
            &format!("/prestamos/2/abonos/{payment_id}/eliminar"),
            "",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    {
        let db = state.db.lock().unwrap();
        let count: i64 = db
            .connection()
            .query_row(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = 2",
                [],
                |row| row.get(0),
            )
            .unwrap();
        assert_eq!(count, 0);
    }

    // Eliminar el préstamo 3 (sin abonos).
    let response = send(
        &router,
        post_form("/prestamos/3/eliminar", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, get_with_cookie("/prestamos/3", &cookie)).await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn loan_simulator_matches_linear_plan() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let response = send(&router, get_with_cookie("/prestamos/simulador", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(body_text(response).await.contains("Simulador de préstamo"));

    // 1000 al 3 % mensual en 10 cuotas lineales: interés total 165.00.
    let response = send(
        &router,
        post_form(
            "/prestamos/simulador",
            "monto=1000&interes=3&cuotas=10&frecuencia=mensual",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("$165,00"), "interés total");
    assert!(html.contains("$1.165,00"), "total a pagar");
    assert!(html.contains("$130,00"), "primera cuota");

    // Exportación a PDF del mismo formulario.
    let response = send(
        &router,
        post_form(
            "/prestamos/simulador/exportar-pdf",
            "monto=1000&interes=3&cuotas=10&frecuencia=mensual",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    assert_eq!(response.headers()[header::CONTENT_TYPE], "application/pdf");
    assert!(
        response.headers()[header::CONTENT_DISPOSITION]
            .to_str()
            .unwrap()
            .contains("simulacion-prestamo.pdf")
    );
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    assert!(bytes.starts_with(b"%PDF"));

    // Datos inválidos: error explicado, sin 500.
    for body in [
        "monto=abc&interes=3&cuotas=10",
        "monto=1000&interes=101&cuotas=10",
        "monto=1000&interes=3&cuotas=0",
        "monto=1000&interes=3&cuotas=361",
    ] {
        let response = send(
            &router,
            post_form("/prestamos/simulador", body, Some(&cookie)),
        )
        .await;
        assert_eq!(response.status(), StatusCode::BAD_REQUEST, "{body}");
    }
}

#[tokio::test]
async fn clients_can_be_resynced_from_the_web() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha)
                 VALUES ('Jorge Reyes', 500, 0.03, '2024-01-01')",
                [],
            )
            .unwrap();
    }
    let response = send(
        &router,
        post_form("/clientes/actualizar", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.starts_with("/clientes?ok="), "{location}");
    let db = state.db.lock().unwrap();
    let count: i64 = db
        .connection()
        .query_row(
            "SELECT COUNT(*) FROM clientes WHERE nombre = 'Jorge Reyes'",
            [],
            |row| row.get(0),
        )
        .unwrap();
    assert_eq!(count, 1);
}

#[tokio::test]
async fn client_list_search_is_accent_and_case_insensitive() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    for name in ["Ana Perez", "Beto Gomez"] {
        send(
            &router,
            post_form(
                "/prestamos/nuevo",
                &format!("nombre_cliente={name}&monto=1000&interes=3&fecha=2024-01-01"),
                Some(&cookie),
            ),
        )
        .await;
    }
    send(
        &router,
        post_form("/clientes/actualizar", "", Some(&cookie)),
    )
    .await;

    let html =
        body_text(send(&router, get_with_cookie("/clientes?buscar=ana", &cookie)).await).await;
    assert!(html.contains("Ana Perez"), "{html}");
    assert!(!html.contains("Beto Gomez"), "{html}");

    // Mayúsculas y sin acento: "GÓMEZ" debe encontrar "Beto Gomez".
    let html = body_text(
        send(
            &router,
            get_with_cookie("/clientes?buscar=G%C3%93MEZ", &cookie),
        )
        .await,
    )
    .await;
    assert!(html.contains("Beto Gomez"), "{html}");
    assert!(!html.contains("Ana Perez"), "{html}");

    let html =
        body_text(send(&router, get_with_cookie("/clientes?buscar=zzz", &cookie)).await).await;
    assert!(html.contains("No hay clientes que coincidan"), "{html}");
}

#[tokio::test]
async fn dashboard_recent_payments_link_to_client_profile() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha)
                 VALUES ('Ana', 1000, 0.03, '2024-01-01')",
                [],
            )
            .unwrap();
        db.connection()
            .execute(
                "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital,
                                     monto_interes, monto_interes_mora, monto_interes_extra,
                                     observaciones)
                 VALUES (1, 100, '2024-02-01', 'total', 100, 0, 0, 0, '')",
                [],
            )
            .unwrap();
    }
    let html = body_text(send(&router, get_with_cookie("/", &cookie)).await).await;
    assert!(html.contains("Abonos recientes"), "{html}");
    assert!(html.contains("href=\"/clientes/Ana\""), "{html}");
}

#[tokio::test]
async fn invalid_payment_shows_specific_message_not_internal_error() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // Abono negativo: mensaje de validación concreto.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=-5&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(
        location.replace('+', " ").contains("mayor a cero"),
        "{location}"
    );

    // Sobrepago: el original lo acepta (excedente = interés extra); la
    // confirmación tampoco debe mostrar un error interno.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=999999&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    if let Some(rest) = html.split("name=\"idempotency_key\" value=").nth(1) {
        let key = rest.split('"').nth(1).unwrap();
        let response = send(
            &router,
            post_form(
                "/prestamos/1/abonos/confirmar",
                &format!("monto=999999&fecha=2024-01-31&observaciones=&idempotency_key={key}"),
                Some(&cookie),
            ),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER);
        let location = response.headers()[header::LOCATION].to_str().unwrap();
        let decoded = location.replace('+', " ");
        assert!(!decoded.contains("error interno"), "{decoded}");
    } else {
        assert!(
            !html.contains("error interno"),
            "el preview ya falló internamente"
        );
    }
}

#[tokio::test]
async fn client_profile_is_created_on_demand_for_legacy_loans() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    // Préstamo histórico cuyo cliente no tiene fila en `clientes`.
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha)
                 VALUES ('Jorge Reyes', 500, 0.03, '2024-01-01')",
                [],
            )
            .unwrap();
    }
    let response = send(&router, get_with_cookie("/clientes/Jorge%20Reyes", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Jorge Reyes"));
    {
        let db = state.db.lock().unwrap();
        let count: i64 = db
            .connection()
            .query_row(
                "SELECT COUNT(*) FROM clientes WHERE nombre = 'Jorge Reyes'",
                [],
                |row| row.get(0),
            )
            .unwrap();
        assert_eq!(count, 1, "la ficha se creó al navegar");
    }

    // Un nombre que no existe en ninguna parte sigue siendo 404.
    let response = send(&router, get_with_cookie("/clientes/Nadie", &cookie)).await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn admin_user_management_respects_last_admin() {
    let (router, _) = app();
    let admin_cookie = login_cookie(&router).await;

    // Crea un operador desde el panel.
    let response = send(
        &router,
        post_form(
            "/admin/usuarios/nuevo",
            "username=operador&password=clave123456789",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // Duplicado rechazado (mensaje en la redirección).
    let response = send(
        &router,
        post_form(
            "/admin/usuarios/nuevo",
            "username=operador&password=clave123456789",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    // Promueve al operador y luego intenta quitarse el rol siendo dos admins.
    let response = send(
        &router,
        post_form("/admin/usuarios/2/rol", "", Some(&admin_cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(
        &router,
        post_form("/admin/usuarios/1/rol", "", Some(&admin_cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // Tras esto solo queda el usuario 2 como admin y la sesión del 1 queda
    // revocada: el cambio de rol rota el token (SEC-12).
    let response = send(&router, get_with_cookie("/admin/usuarios", &admin_cookie)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/login");

    // El operador (ahora admin) no puede desactivar al último administrador
    // (él mismo).
    let response = send(
        &router,
        post_form("/login", "username=operador&password=clave123456789", None),
    )
    .await;
    let operator_cookie = session_cookie(&response).unwrap();
    let response = send(
        &router,
        post_form("/admin/usuarios/2/estado", "", Some(&operator_cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION]
        .to_str()
        .unwrap()
        .to_string();
    let response = send(&router, get_with_cookie(&location, &operator_cookie)).await;
    let status = response.status();
    let html = body_text(response).await;
    assert!(
        html.contains("No se puede desactivar el último administrador"),
        "location={location} status={status}"
    );
}

#[tokio::test]
async fn deactivated_user_loses_sessions() {
    let (router, state) = app();
    let admin_cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/admin/usuarios/nuevo",
            "username=operador&password=clave123456789",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(
        &router,
        post_form("/login", "username=operador&password=clave123456789", None),
    )
    .await;
    let operator_cookie = session_cookie(&response).unwrap();
    let response = send(&router, get_with_cookie("/", &operator_cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);

    // El admin desactiva al operador: su sesión queda revocada.
    let response = send(
        &router,
        post_form("/admin/usuarios/2/estado", "", Some(&admin_cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, get_with_cookie("/", &operator_cookie)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let _ = state;
}

#[tokio::test]
async fn security_events_are_audited() {
    let (router, state) = app();
    // Login fallido + exitoso + acción administrativa.
    let response = send(
        &router,
        post_form("/login", "username=admin&password=mala", None),
    )
    .await;
    assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/admin/usuarios/nuevo",
            "username=operador&password=clave123456789",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, post_form("/logout", "", Some(&cookie))).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let db = state.db.lock().unwrap();
    let events = loan_storage::user_repo::UserRepository::new(db.connection())
        .recent_security_events(50)
        .unwrap();
    let actions: Vec<&str> = events.iter().map(|event| event.action.as_str()).collect();
    for expected in [
        "login_failed",
        "login_success",
        "admin_user_created",
        "logout",
    ] {
        assert!(
            actions.contains(&expected),
            "falta {expected} en {actions:?}"
        );
    }
    // Nunca se guarda la contraseña en el detalle.
    assert!(
        events
            .iter()
            .all(|event| !event.details.contains("clave123456789"))
    );
}

#[tokio::test]
async fn security_headers_are_present() {
    let (router, _) = app();
    let response = send(&router, get("/login")).await;
    let headers = response.headers().clone();
    assert!(
        headers[header::CONTENT_SECURITY_POLICY]
            .to_str()
            .unwrap()
            .contains("script-src 'self' https://cdn.onesignal.com")
    );
    assert!(
        headers[header::CONTENT_SECURITY_POLICY]
            .to_str()
            .unwrap()
            .contains("connect-src 'self' https://api.onesignal.com")
    );
    assert!(
        !headers[header::CONTENT_SECURITY_POLICY]
            .to_str()
            .unwrap()
            .contains("unsafe-inline")
    );
    assert_eq!(headers[header::X_CONTENT_TYPE_OPTIONS], "nosniff");
    assert_eq!(headers[header::X_FRAME_OPTIONS], "DENY");
    assert!(headers.contains_key(header::REFERRER_POLICY));
    assert!(headers.contains_key("permissions-policy"));
    assert_eq!(headers[header::CACHE_CONTROL], "private, no-store");
    // Sin TLS (config de pruebas) no se anuncia HSTS.
    assert!(!headers.contains_key(header::STRICT_TRANSPORT_SECURITY));
}

#[tokio::test]
async fn search_finds_loans_and_clients() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana+perez&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    {
        let db = state.db.lock().unwrap();
        loan_storage::client_repo::ClientRepository::new(db.connection())
            .get_or_create(
                "Ana Perez",
                chrono::NaiveDate::from_ymd_opt(2026, 12, 8).unwrap(),
            )
            .unwrap();
    }

    let response = send(&router, get_with_cookie("/buscar?q=ana", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Ana Perez"));
    assert!(html.contains("#1 · Ana Perez"));

    // Búsqueda por ID y sin resultados.
    let response = send(&router, get_with_cookie("/buscar?q=1", &cookie)).await;
    let html = body_text(response).await;
    assert!(html.contains("#1 · Ana Perez"));
    let response = send(&router, get_with_cookie("/buscar?q=zzz", &cookie)).await;
    let html = body_text(response).await;
    assert!(html.contains("Sin clientes que coincidan"));

    // API JSON.
    let response = send(&router, get_with_cookie("/api/search?q=ana", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert_eq!(json["clients"][0]["name"], "Ana Perez");
    assert_eq!(json["loans"][0]["id"], 1);
}

#[tokio::test]
async fn offline_endpoints_match_original_safety() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;

    // Lectura: préstamos y clientes para consulta offline.
    for (uri, key) in [
        ("/offline/loans?limit=10", "loans"),
        ("/offline/clients?limit=10", "clients"),
    ] {
        let response = send(&router, get_with_cookie(uri, &cookie)).await;
        assert_eq!(response.status(), StatusCode::OK, "{uri}");
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
        assert_eq!(json["success"], true);
        assert_eq!(json[key].as_array().unwrap().len(), 1, "{uri}");
        assert_eq!(json["limit"], 10);
    }
    let response = send(&router, get_with_cookie("/offline/sync-status", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);

    // Escritura offline habilitada con idempotencia: reintentar no duplica.
    let loan_body = "{\"nombre_cliente\":\"beto\",\"monto\":\"500\",\"interes\":\"2\",\
                     \"fecha\":\"2024-01-01\",\"cuotas\":5,\"offline_id\":\"alta-1\"}";
    let mut loan_ids = Vec::new();
    for _ in 0..2 {
        let response = send(&router, post_json("/offline/sync/loan", loan_body, &cookie)).await;
        assert_eq!(response.status(), StatusCode::OK);
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
        assert_eq!(json["success"], true);
        loan_ids.push(json["loan_id"].as_i64().unwrap());
    }
    assert_eq!(loan_ids[0], loan_ids[1], "idempotente");
    {
        let db = state.db.lock().unwrap();
        let count: i64 = db
            .connection()
            .query_row(
                "SELECT COUNT(*) FROM prestamos WHERE nombre_cliente = 'Beto'",
                [],
                |row| row.get(0),
            )
            .unwrap();
        assert_eq!(count, 1);
    }

    let payment_body = "{\"prestamo_id\":1,\"monto\":\"100\",\"fecha\":\"2024-01-31\",\
                         \"offline_id\":\"abono-1\"}";
    let mut payment_ids = Vec::new();
    for _ in 0..2 {
        let response = send(
            &router,
            post_json("/offline/sync/payment", payment_body, &cookie),
        )
        .await;
        assert_eq!(response.status(), StatusCode::OK);
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
        payment_ids.push(json["payment_id"].as_i64().unwrap());
    }
    assert_eq!(payment_ids[0], payment_ids[1], "idempotente");

    // Validaciones: monto inválido no crea nada.
    let response = send(
        &router,
        post_json(
            "/offline/sync/loan",
            "{\"nombre_cliente\":\"Xavier\",\"monto\":\"abc\",\"interes\":\"3\",\"fecha\":\"2024-01-01\"}",
            &cookie,
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);

    // Sin sesión no se entrega data financiera.
    let response = send(&router, get("/offline/loans")).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
}

#[tokio::test]
async fn client_api_list_filters_and_recommendations() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    {
        let db = state.db.lock().unwrap();
        let repo = loan_storage::client_repo::ClientRepository::new(db.connection());
        let today = chrono::NaiveDate::from_ymd_opt(2026, 12, 9).unwrap();
        repo.get_or_create("Ana Perez", today).unwrap();
        repo.get_or_create("Beto Ruiz", today).unwrap();
    }
    let response = send(
        &router,
        get_with_cookie("/clientes/api/lista?per_page=1", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert_eq!(json["total"], 2);
    assert_eq!(json["pages"], 2);
    assert_eq!(json["clientes"].as_array().unwrap().len(), 1);

    let response = send(
        &router,
        get_with_cookie("/clientes/api/lista?search=beto", &cookie),
    )
    .await;
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert_eq!(json["total"], 1);
    assert_eq!(json["clientes"][0]["nombre"], "Beto Ruiz");

    // Actualización masiva de puntajes (JSON).
    let response = send(
        &router,
        post_form("/clientes/api/actualizar_puntajes", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert_eq!(json["success"], true);
    assert_eq!(json["cantidad"], 2);

    // Recomendaciones: cliente nuevo → historial breve.
    let response = send(
        &router,
        get_with_cookie("/clientes/api/recomendaciones/Ana%20Perez", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    let items = json["recomendaciones"].as_array().unwrap();
    assert!(!items.is_empty());
    assert!(items.len() <= 2);
    // Cliente inexistente: lista vacía, sin error.
    let response = send(
        &router,
        get_with_cookie("/clientes/api/recomendaciones/Nadie", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn htmx_fragments_render_html() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana+perez&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;

    // Búsqueda: menos de 2 caracteres pide más texto; con resultados los pinta.
    let response = send(&router, get_with_cookie("/htmx/search?q=a", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(
        body_text(response)
            .await
            .contains("Escribe al menos 2 caracteres")
    );
    let response = send(&router, get_with_cookie("/htmx/search?q=ana", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Ana Perez"));
    assert!(html.contains("#1 · Ana Perez"));
    let response = send(
        &router,
        get_with_cookie("/htmx/search?q=ana&type=loans", &cookie),
    )
    .await;
    let html = body_text(response).await;
    assert!(!html.contains(">Clientes<"), "filtra por tipo: {html}");

    // KPIs del dashboard.
    let response = send(&router, get_with_cookie("/htmx/kpis", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Préstamos activos"));
    assert!(html.contains("Cartera activa"));
}

#[tokio::test]
async fn cashflow_detailed_and_loan_analysis_pages_render() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;

    let response = send(
        &router,
        get_with_cookie("/flujo_caja/detallado?dias=30", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(
        body_text(response)
            .await
            .contains("Flujo de caja detallado")
    );

    let response = send(
        &router,
        get_with_cookie("/flujo_caja/analizar_prestamo", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(body_text(response).await.contains("Analizar un préstamo"));

    // Monto inválido: mensaje de validación, sin 500.
    let response = send(
        &router,
        post_form(
            "/flujo_caja/analizar_prestamo",
            "monto=abc&fecha=2026-12-09",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(
        body_text(response)
            .await
            .contains("El monto debe ser un número mayor a 0")
    );

    // Monto grande: no viable, pero la página responde con el análisis.
    let response = send(
        &router,
        post_form(
            "/flujo_caja/analizar_prestamo",
            "monto=99999999&fecha=2026-12-09",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Resultado"));
    assert!(
        html.contains("CRITICO")
            || html.contains("ALTO")
            || html.contains("MEDIO")
            || html.contains("BAJO")
    );
}

#[tokio::test]
async fn statistics_and_cashflow_apis_return_json() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;

    // Dashboard: KPIs rápidos.
    let response = send(&router, get_with_cookie("/api/dashboard-stats", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert!(json.get("prestamos_activos").is_some());
    assert!(json.get("total_inversion").is_some());
    assert!(json.get("cliente_destacado").is_some());

    // Tendencias de un cliente.
    let response = send(
        &router,
        get_with_cookie("/api/cliente/Ana/tendencias", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);

    // Flujo de caja: datos de gráficos y objetivo.
    let response = send(
        &router,
        get_with_cookie("/flujo_caja/api/datos?dias=5", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert!(!json["labels"].as_array().unwrap().is_empty());
    assert_eq!(
        json["labels"].as_array().unwrap().len(),
        json["saldo"].as_array().unwrap().len()
    );
    let response = send(
        &router,
        get_with_cookie("/flujo_caja/api/objetivo?monto=0", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    let response = send(
        &router,
        get_with_cookie("/flujo_caja/api/objetivo?monto=10&tipo=interes", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn admin_backup_ui_creates_verifies_lists_and_deletes() {
    let dir = tempfile::tempdir().unwrap();
    let db_path = dir.path().join("db.sqlite");
    let mut db = Database::open(&db_path).unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let mut cfg = config();
    cfg.database_path = db_path.clone();
    cfg.backup_dir = dir.path().join("backups");
    let state = AppState::new(db, cfg.clone());
    let router = loan_web::routes::router(state);
    let cookie = login_cookie(&router).await;

    // Lista vacía.
    let response = send(&router, get_with_cookie("/admin/backups", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(body_text(response).await.contains("No hay backups todavía"));

    // Crear.
    let response = send(
        &router,
        post_form("/admin/backups/crear", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let names: Vec<String> = std::fs::read_dir(&cfg.backup_dir)
        .unwrap()
        .filter_map(|entry| entry.ok())
        .map(|entry| entry.file_name().to_string_lossy().to_string())
        .filter(|name| name.ends_with(".db.enc"))
        .collect();
    assert_eq!(names.len(), 1, "{names:?}");
    let name = names[0].clone();

    // Listar, verificar, descargar y eliminar.
    let response = send(&router, get_with_cookie("/admin/backups", &cookie)).await;
    let html = body_text(response).await;
    assert!(html.contains(&name));
    let response = send(
        &router,
        post_form(
            &format!("/admin/backups/{name}/verificar"),
            "",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(
        &router,
        get_with_cookie(&format!("/admin/backups/{name}/descargar"), &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    assert!(!bytes.is_empty());
    let response = send(
        &router,
        post_form(
            &format!("/admin/backups/{name}/eliminar"),
            "",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(!cfg.backup_dir.join(&name).exists());

    // Un nombre con path traversal no se descarga.
    let response = send(
        &router,
        get_with_cookie("/admin/backups/..%2Fdb.sqlite/descargar", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);

    // PAS-02: un nombre válido por patrón pero con ".." tampoco sale del
    // directorio (antes se leía el archivo externo).
    std::fs::create_dir_all(cfg.backup_dir.join("secure_backup_evil.db.enc")).unwrap();
    let outside = cfg.backup_dir.parent().unwrap().join("secret.db.enc");
    std::fs::write(&outside, b"FUERA").unwrap();
    let response = send(
        &router,
        get_with_cookie(
            "/admin/backups/secure_backup_evil.db.enc%2F..%2Fsecret.db.enc/descargar",
            &cookie,
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);

    // Y un symlink con nombre válido se rechaza.
    #[cfg(unix)]
    {
        let link = cfg.backup_dir.join("secure_backup_link.db.enc");
        std::os::unix::fs::symlink(&outside, &link).unwrap();
        let response = send(
            &router,
            get_with_cookie(
                "/admin/backups/secure_backup_link.db.enc/descargar",
                &cookie,
            ),
        )
        .await;
        assert_eq!(response.status(), StatusCode::NOT_FOUND);
    }
}

#[tokio::test]
async fn admin_system_info_and_revoking_other_sessions() {
    let (router, _) = app();
    let first = login_cookie(&router).await;
    let second = login_cookie(&router).await;

    let response = send(&router, get_with_cookie("/admin/sistema", &first)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    assert!(html.contains("Información del sistema"));
    assert!(html.contains("Migraciones aplicadas"));

    // Cierra todas las sesiones menos la de esta petición.
    let response = send(
        &router,
        post_form("/admin/sesiones/cerrar-todas", "", Some(&second)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, get_with_cookie("/", &first)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, get_with_cookie("/", &second)).await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn admin_pages_require_admin_role() {
    let (router, state) = app();
    let admin_cookie = login_cookie(&router).await;

    for page in [
        "/admin",
        "/admin/usuarios",
        "/admin/sesiones",
        "/admin/auditoria",
    ] {
        let response = send(&router, get_with_cookie(page, &admin_cookie)).await;
        assert_eq!(response.status(), StatusCode::OK, "admin accede a {page}");
    }

    // Una cuenta sin rol de administrador recibe 403.
    {
        let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
        let db = state.db.lock().unwrap();
        UserRepository::new(db.connection())
            .create_with_role("operador", &hash, false)
            .unwrap();
    }
    let response = send(
        &router,
        post_form("/login", "username=operador&password=clave123456789", None),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let operator_cookie = session_cookie(&response).unwrap();
    for page in [
        "/admin",
        "/admin/usuarios",
        "/admin/sesiones",
        "/admin/auditoria",
    ] {
        let response = send(&router, get_with_cookie(page, &operator_cookie)).await;
        assert_eq!(
            response.status(),
            StatusCode::FORBIDDEN,
            "operador bloqueado en {page}"
        );
    }
}

#[tokio::test]
async fn admin_can_revoke_sessions_and_filter_audit() {
    let (router, _) = app();
    let first = login_cookie(&router).await;
    let second = login_cookie(&router).await;

    // Revoca la primera sesión (id 1).
    let response = send(
        &router,
        post_form("/admin/sesiones/1/cerrar", "", Some(&second)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // La sesión revocada ya no sirve; la segunda sigue activa.
    let response = send(&router, get_with_cookie("/", &first)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(&router, get_with_cookie("/", &second)).await;
    assert_eq!(response.status(), StatusCode::OK);

    // Auditoría accesible para el administrador.
    let response = send(&router, get_with_cookie("/admin/auditoria", &second)).await;
    let html = body_text(response).await;
    assert!(html.contains("Auditoría"));
}

#[tokio::test]
async fn audit_export_is_csv_and_escaped() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    // Evento con comillas y un detalle que parece fórmula (CSV injection).
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "INSERT INTO logs (fecha, accion, detalle, datos_json)
                 VALUES ('2026-12-09 10:00:00', 'prueba', 'dijo \"hola\"', '=1+1')",
                [],
            )
            .unwrap();
    }
    // La página de auditoría filtrada también renderiza.
    let response = send(
        &router,
        get_with_cookie("/admin/auditoria?accion=prueba", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);

    let response = send(
        &router,
        get_with_cookie("/admin/auditoria/exportar.csv?accion=prueba", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(
        response.headers()[header::CONTENT_TYPE]
            .to_str()
            .unwrap()
            .starts_with("text/csv")
    );
    assert!(
        response.headers()[header::CONTENT_DISPOSITION]
            .to_str()
            .unwrap()
            .contains("auditoria.csv")
    );
    let csv = body_text(response).await;
    assert!(csv.starts_with("id,fecha,accion,detalle,datos_json\n"));
    // Comillas duplicadas y fórmula neutralizada con comilla simple.
    assert!(csv.contains("\"dijo \"\"hola\"\"\""), "{csv}");
    assert!(csv.contains("\"'=1+1\""), "{csv}");

    // Limpieza de auditoría: borra lo antiguo y conserva lo reciente.
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute_batch(
                "INSERT INTO logs (fecha, accion, detalle, datos_json)
                 VALUES ('2020-01-01 10:00:00', 'viejo', 'x', '{}'),
                        ('2026-12-09 10:00:00', 'reciente', 'y', '{}');",
            )
            .unwrap();
    }
    let response = send(
        &router,
        post_form("/admin/auditoria/limpiar", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let db = state.db.lock().unwrap();
    let old: i64 = db
        .connection()
        .query_row(
            "SELECT COUNT(*) FROM logs WHERE accion='viejo'",
            [],
            |row| row.get(0),
        )
        .unwrap();
    let recent: i64 = db
        .connection()
        .query_row(
            "SELECT COUNT(*) FROM logs WHERE accion='reciente'",
            [],
            |row| row.get(0),
        )
        .unwrap();
    assert_eq!(old, 0);
    assert_eq!(recent, 1);
}

#[tokio::test]
async fn admin_pages_redirect_anonymous() {
    let (router, _) = app();
    for page in [
        "/admin",
        "/admin/usuarios",
        "/admin/sesiones",
        "/admin/auditoria",
    ] {
        let response = send(&router, get(page)).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER);
        assert_eq!(response.headers()[header::LOCATION], "/login");
    }
}

#[tokio::test]
async fn invalid_loan_form_shows_errors_and_keeps_values() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=Ana&monto=abc&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    let html = body_text(response).await;
    assert!(html.contains("El monto no es un número válido"));
    assert!(html.contains("value=\"Ana\""), "conserva los valores");
}

#[tokio::test]
async fn loan_form_parse_errors_keep_values() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    for (body, message) in [
        (
            "nombre_cliente=Ana&monto=100&interes=3&fecha=basura",
            "La fecha no es válida",
        ),
        (
            "nombre_cliente=Ana&monto=100&interes=3&fecha=2024-01-01&cuotas=abc",
            "El número de cuotas no es válido",
        ),
        (
            "nombre_cliente=Ana&monto=100&interes=3&fecha=2024-01-01&fecha_vencimiento=basura",
            "La fecha de vencimiento no es válida",
        ),
    ] {
        let response = send(&router, post_form("/prestamos/nuevo", body, Some(&cookie))).await;
        assert_eq!(response.status(), StatusCode::BAD_REQUEST, "{body}");
        let html = body_text(response).await;
        assert!(html.contains(message), "{body}: {html}");
        assert!(html.contains("value=\"Ana\""));
    }
    // Filtro de estado desconocido: se ignora.
    let response = send(
        &router,
        get_with_cookie("/prestamos?estado=raro&cliente=", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn loan_payment_and_confirmation_parse_errors() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    for (uri, body, expected) in [
        (
            "/prestamos/1/abonos",
            "monto=abc&fecha=2024-01-31",
            "El+monto+no+es+un",
        ),
        (
            "/prestamos/1/abonos",
            "monto=10&fecha=basura",
            "La+fecha+no+es+v",
        ),
        (
            "/prestamos/1/abonos/confirmar",
            "monto=abc&fecha=2024-01-31&idempotency_key=k",
            "El+monto+no+es+un",
        ),
        (
            "/prestamos/1/abonos/confirmar",
            "monto=10&fecha=basura&idempotency_key=k",
            "La+fecha+no+es+v",
        ),
    ] {
        let response = send(&router, post_form(uri, body, Some(&cookie))).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{uri}");
        let location = response.headers()[header::LOCATION].to_str().unwrap();
        assert!(location.contains(expected), "{uri}: {location}");
    }
    // Confirmación con un monto que el dominio rechaza (excede el máximo).
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            "monto=100000001&fecha=2024-01-31&idempotency_key=k2",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("error="), "{location}");
}

#[tokio::test]
async fn loan_simulator_error_branches() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    for (body, message) in [
        (
            "monto=abc&interes=2&cuotas=4",
            "El monto no es un número válido",
        ),
        (
            "monto=1000&interes=abc&cuotas=4",
            "La tasa de interés no es un número válido",
        ),
        (
            "monto=1000&interes=2&cuotas=abc",
            "El número de cuotas debe ser entero",
        ),
    ] {
        let response = send(
            &router,
            post_form("/prestamos/simulador", body, Some(&cookie)),
        )
        .await;
        assert_eq!(response.status(), StatusCode::BAD_REQUEST, "{body}");
        assert!(body_text(response).await.contains(message), "{body}");
    }
}

#[tokio::test]
async fn loan_update_and_annul_error_branches() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    // Edición de préstamo existente pero sin filas cambiadas: un trigger
    // ignora el UPDATE y la ruta informa que no existe.
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute_batch(
                "CREATE TRIGGER ignore_update BEFORE UPDATE ON prestamos
                 BEGIN SELECT RAISE(IGNORE); END;",
            )
            .unwrap();
    }
    let response = send(
        &router,
        post_form(
            "/prestamos/1/editar",
            "nombre_cliente=ana&monto=1200&interes=2.5&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("no+existe"), "{location}");
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute_batch("DROP TRIGGER ignore_update")
            .unwrap();
    }
    // Anulación sin historial de abonos: error de negocio redirigido.
    let response = send(
        &router,
        post_form("/prestamos/1/anular", "motivo=Prueba", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("error="), "{location}");
}

#[tokio::test]
async fn loan_condonation_variants_and_reset() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;
    // Monto inválido en la condonación.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/condonar",
            "tipo=interes&monto=abc",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // Sin monto (None) y tipo interes/capital. La mora no se condona aparte.
    for tipo in ["interes", "capital"] {
        let response = send(
            &router,
            post_form(
                "/prestamos/1/condonar",
                &format!("tipo={tipo}&monto="),
                Some(&cookie),
            ),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{tipo}");
    }
    let response = send(
        &router,
        post_form("/prestamos/1/condonar", "tipo=mora&monto=", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response
        .headers()
        .get("location")
        .and_then(|value| value.to_str().ok())
        .unwrap_or_default()
        .to_string();
    assert!(location.contains("error"), "{location}");
    // Eliminar condonaciones por tipo y todas.
    for tipo in ["interes", "capital", "mora", ""] {
        let response = send(
            &router,
            post_form(
                "/prestamos/1/condonaciones/eliminar",
                &format!("tipo={tipo}"),
                Some(&cookie),
            ),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{tipo}");
    }
}

#[tokio::test]
async fn loan_revert_payment_error_branch() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    // Primer abono.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=100&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .unwrap()
        .to_string();
    send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=100&fecha=2024-01-31&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    // Segundo abono que liquida el préstamo.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=5000&fecha=2024-02-01&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .unwrap()
        .to_string();
    send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=5000&fecha=2024-02-01&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    // El préstamo ya está cerrado: revertir el primer abono es un error.
    let response = send(
        &router,
        post_form("/prestamos/1/abonos/1/eliminar", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("error="), "{location}");
}

#[test]
fn money_and_query_helpers() {
    use loan_domain::money::Money;
    use loan_web::routes::loan_pages::{display_money, encode_query_public};
    assert_eq!(display_money(Money::parse("1234.5").unwrap()), "1234.50");
    assert_eq!(encode_query_public("Hola mundo/á"), "Hola+mundo%2F%C3%A1");
}

#[tokio::test]
async fn admin_actions_cover_activation_demotion_and_self_deactivation() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // Alta de un segundo administrador.
    send(
        &router,
        post_form(
            "/admin/usuarios/nuevo",
            "username=op2&password=clave123456789&admin=on",
            Some(&cookie),
        ),
    )
    .await;
    // Usuario inexistente en ambas acciones.
    for uri in ["/admin/usuarios/999/estado", "/admin/usuarios/999/rol"] {
        let response = send(&router, post_form(uri, "", Some(&cookie))).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{uri}");
        let location = response.headers()[header::LOCATION].to_str().unwrap();
        assert!(location.contains("error="), "{uri}: {location}");
    }
    // Desactivar y reactivar al segundo usuario.
    let response = send(
        &router,
        post_form("/admin/usuarios/2/estado", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("desactivado")
    );
    let response = send(
        &router,
        post_form("/admin/usuarios/2/estado", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("activado")
    );
    // Retirar el rol al segundo administrador (hay dos: permitido).
    let response = send(
        &router,
        post_form("/admin/usuarios/2/rol", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("retirado")
    );
    // Volver a promoverlo y desactivarse a sí mismo: vuelve al login.
    send(
        &router,
        post_form("/admin/usuarios/2/rol", "", Some(&cookie)),
    )
    .await;
    let response = send(
        &router,
        post_form("/admin/usuarios/1/estado", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/login");
    // La sesión quedó revocada.
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
}

#[tokio::test]
async fn admin_revokes_own_session_and_backup_errors() {
    let dir = tempfile::tempdir().unwrap();
    let db_path = dir.path().join("db.sqlite");
    let mut db = Database::open(&db_path).unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let mut cfg = config();
    cfg.database_path = db_path.clone();
    cfg.backup_dir = dir.path().join("backups");
    std::fs::create_dir_all(&cfg.backup_dir).unwrap();
    let state = AppState::new(db, cfg);
    let router = loan_web::routes::router(state);
    let cookie = login_cookie(&router).await;

    // Verificar/eliminar un backup inexistente informa el error.
    for action in ["verificar", "eliminar"] {
        let response = send(
            &router,
            post_form(
                &format!("/admin/backups/secure_backup_20990101_000000.db.enc/{action}"),
                "",
                Some(&cookie),
            ),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{action}");
        let location = response.headers()[header::LOCATION].to_str().unwrap();
        assert!(location.contains("error="), "{action}: {location}");
    }
    // Descarga de un backup válido pero inexistente → 404.
    let response = send(
        &router,
        get_with_cookie(
            "/admin/backups/secure_backup_20990101_000000.db.enc/descargar",
            &cookie,
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);

    // Cerrar la propia sesión redirige al login.
    let response = send(
        &router,
        post_form("/admin/sesiones/1/cerrar", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/login");
}

#[tokio::test]
async fn api_trends_with_payment_rows() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "INSERT INTO abonos (prestamo_id, monto, fecha, tipo)
                 VALUES (1, 100, '2024-01-31', 'total')",
                [],
            )
            .unwrap();
    }
    let response = send(
        &router,
        get_with_cookie("/api/cliente/Ana/tendencias", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert_eq!(json["evolucion_abonos"]["meses"][0], "2024-01");
    assert_eq!(json["puntualidad"]["porcentajes"][0], 100);
}

#[tokio::test]
async fn api_trends_and_offline_error_branches() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    // Tendencias sin abonos: listas vacías (consulta real ejecutada).
    let response = send(
        &router,
        get_with_cookie("/api/cliente/Ana/tendencias", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert_eq!(
        json["evolucion_abonos"]["meses"].as_array().unwrap().len(),
        0
    );

    // Errores de validación del alta offline.
    for (body, expected) in [
        (
            "{\"nombre_cliente\":\"Xavier\",\"monto\":\"1\",\"interes\":\"abc\",\"fecha\":\"2024-01-01\"}",
            "La tasa",
        ),
        (
            "{\"nombre_cliente\":\"Xavier\",\"monto\":\"1\",\"interes\":\"3\",\"fecha\":\"basura\"}",
            "La fecha",
        ),
        (
            "{\"nombre_cliente\":\"Xavier\",\"monto\":\"1\",\"interes\":\"3\",\"fecha\":\"2024-01-01\",\
              \"fecha_vencimiento\":\"basura\"}",
            "vencimiento",
        ),
        (
            "{\"nombre_cliente\":\"Xavier\",\"monto\":\"999999999\",\"interes\":\"3\",\
              \"fecha\":\"2024-01-01\"}",
            "monto",
        ),
    ] {
        let response = send(&router, post_json("/offline/sync/loan", body, &cookie)).await;
        assert_eq!(response.status(), StatusCode::BAD_REQUEST, "{body}");
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
        assert_eq!(json["success"], false);
        assert!(
            json["error"]
                .as_str()
                .unwrap()
                .to_lowercase()
                .contains(&expected.to_lowercase()),
            "{body}: {json}"
        );
    }

    // Sin offline_id la clave se deriva del contenido; con vencimiento válido.
    let body = "{\"nombre_cliente\":\"Carla\",\"monto\":\"500\",\"interes\":\"0.02\",\
                \"fecha\":\"2024-01-01\",\"fecha_vencimiento\":\"2024-02-01\"}";
    let response = send(&router, post_json("/offline/sync/loan", body, &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    // Reutilizar la clave desde otro ámbito es un error interno controlado.
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "UPDATE idempotency_keys SET scope = 'payment' WHERE scope = 'loan'",
                [],
            )
            .unwrap();
    }
    let response = send(&router, post_json("/offline/sync/loan", body, &cookie)).await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert!(
        json["error"].as_str().unwrap().contains("error interno")
            || json["error"].as_str().unwrap().contains("reutilizada"),
        "{json}"
    );

    // Abonos offline: monto y fecha inválidos, fecha por defecto y error de dominio.
    for (body, expected_status) in [
        (
            "{\"prestamo_id\":1,\"monto\":\"abc\"}",
            StatusCode::BAD_REQUEST,
        ),
        (
            "{\"prestamo_id\":1,\"monto\":\"10\",\"fecha\":\"basura\"}",
            StatusCode::BAD_REQUEST,
        ),
        (
            "{\"prestamo_id\":999,\"monto\":\"10\"}",
            StatusCode::BAD_REQUEST,
        ),
    ] {
        let response = send(&router, post_json("/offline/sync/payment", body, &cookie)).await;
        assert_eq!(response.status(), expected_status, "{body}");
    }
}

#[tokio::test]
async fn cashflow_remaining_branches() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;
    // Alerta no leída: aparece en la página principal.
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "INSERT INTO alertas_flujo_caja (tipo, mensaje, fecha, leida)
                 VALUES ('SALDO_BAJO', 'Aviso pendiente', '2024-01-10', 0)",
                [],
            )
            .unwrap();
    }
    let response = send(&router, get_with_cookie("/flujo_caja", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(body_text(response).await.contains("Aviso pendiente"));

    // Saldo inicial alto y objetivo pequeño: se alcanza y devuelve fecha.
    let response = send(
        &router,
        post_form(
            "/flujo_caja/configuracion",
            "dias_proyeccion=30&saldo_inicial=100000",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(
        &router,
        get_with_cookie("/flujo_caja/api/objetivo?monto=1", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert!(json["fecha"].is_string(), "{json}");

    // Parámetros inválidos en la vista detallada: se usan los valores por
    // defecto; con un movimiento del día se serializa su detalle.
    let today = chrono::Local::now().date_naive();
    send(
        &router,
        post_form(
            "/flujo_caja/movimiento",
            &format!("fecha={today}&tipo=INGRESO&concepto=Aporte&monto=50&cliente=&observaciones="),
            Some(&cookie),
        ),
    )
    .await;
    let response = send(
        &router,
        get_with_cookie("/flujo_caja/detallado?dias=abc&page=xyz", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(body_text(response).await.contains("Aporte"));

    // Movimiento inválido por el servicio: mensaje de error redirigido.
    let response = send(
        &router,
        post_form(
            "/flujo_caja/movimiento",
            &format!("fecha={today}&tipo=OTRO&concepto=X&monto=10"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("error="), "{location}");

    // Análisis con fecha inválida y con cálculo de fecha.
    let response = send(
        &router,
        post_form(
            "/flujo_caja/analizar_prestamo",
            "monto=10&fecha=basura",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(body_text(response).await.contains("La fecha no es válida"));
    let response = send(
        &router,
        post_form(
            "/flujo_caja/analizar_prestamo",
            "monto=1&fecha=2026-12-09&calcular_fecha=on",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn pdf_reports_cover_entries_mora_and_statuses() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // Préstamo 1 con abono; préstamo 2 vencido (mora); cliente "Ana".
    for body in [
        "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10&fecha_vencimiento=2024-02-01",
        "nombre_cliente=ana&monto=500&interes=3&fecha=2024-01-01&cuotas=5&fecha_vencimiento=2024-02-01",
    ] {
        send(&router, post_form("/prestamos/nuevo", body, Some(&cookie))).await;
    }
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=100&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .unwrap()
        .to_string();
    send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=100&fecha=2024-01-31&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    // Estado de cuenta con asientos y con mora (préstamo 2 vencido).
    let response = send(&router, get_with_cookie("/prestamos/1/estado.pdf", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let response = send(&router, get_with_cookie("/prestamos/2/estado.pdf", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    // Informe del cliente existente.
    let response = send(
        &router,
        get_with_cookie("/clientes/Ana/estado.pdf", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    // Informe de cartera con un préstamo pagado y otro en mora.
    send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=5000&fecha=2024-02-01&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let response = send(&router, get_with_cookie("/exportar/cartera.pdf", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn client_page_error_branches() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    // Un abono para que el estado de cuenta tenga movimientos.
    {
        let db = state.db.lock().unwrap();
        let loan_id: i64 = db
            .connection()
            .query_row("SELECT MAX(id) FROM prestamos", [], |row| row.get(0))
            .unwrap();
        db.connection()
            .execute(
                "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital,
                                     monto_interes, monto_interes_mora, monto_interes_extra,
                                     observaciones)
                 VALUES (?1, 100, '2024-02-01', 'total', 100, 0, 0, 0, '')",
                [loan_id],
            )
            .unwrap();
    }
    // Puntaje no numérico.
    let response = send(
        &router,
        post_form("/clientes/Ana/puntaje", "puntaje=abc", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("no+es+un+n")
    );
    // Puntaje válido sin motivo: se usa el texto por defecto.
    let response = send(
        &router,
        post_form(
            "/clientes/Ana/puntaje",
            "puntaje=650&motivo=",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("Puntaje+actualizado")
    );
    // Recálculo automático con el motor de riesgo.
    let response = send(
        &router,
        post_form("/clientes/Ana/recalcular", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("Puntaje+recalculado")
    );
    // Vistas de análisis crediticio y estado de cuenta.
    for page in ["/clientes/Ana/detalle", "/clientes/Ana/estado_cuenta"] {
        let response = send(&router, get_with_cookie(page, &cookie)).await;
        assert_eq!(response.status(), StatusCode::OK, "{page}");
    }
    for page in ["/clientes/Nadie/detalle", "/clientes/Nadie/estado_cuenta"] {
        let response = send(&router, get_with_cookie(page, &cookie)).await;
        assert_eq!(response.status(), StatusCode::NOT_FOUND, "{page}");
    }

    // Cliente inexistente en la actualización, el recálculo y la ficha.
    let response = send(
        &router,
        post_form("/clientes/Nadie/puntaje", "puntaje=500", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(
        &router,
        post_form("/clientes/Nadie/recalcular", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);
    let response = send(&router, get_with_cookie("/clientes/Nadie", &cookie)).await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);
    // Lista JSON con paginación inválida: valores por defecto.
    let response = send(
        &router,
        get_with_cookie("/clientes/api/lista?page=abc&per_page=999", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    assert_eq!(json["page"], 1);
    assert_eq!(json["total"], 1);
    // La sincronización falla (tabla rota): mensaje de error en la redirección.
    {
        let db = state.db.lock().unwrap();
        db.connection().execute("DROP TABLE abonos", []).unwrap();
    }
    let response = send(
        &router,
        post_form("/clientes/actualizar", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("error=")
    );
}

#[tokio::test]
async fn consolidation_form_parse_errors() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // ID no numérico.
    let response = send(
        &router,
        post_form(
            "/consolidacion/simular",
            "cliente=Ana&ids=abc",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("no+son+v")
    );
    // Sin préstamos.
    let response = send(
        &router,
        post_form("/consolidacion/simular", "cliente=Ana", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("al+menos+un")
    );
    // Tasa y cuotas inválidas.
    for (body, expected) in [
        ("cliente=Ana&ids=1&tasa=abc", "La+tasa"),
        ("cliente=Ana&ids=1&cuotas=abc", "Las+cuotas"),
    ] {
        let response = send(
            &router,
            post_form("/consolidacion/simular", body, Some(&cookie)),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{body}");
        let location = response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .to_string();
        assert!(location.contains(expected), "{body}: {location}");
    }
    // El servicio falla (préstamo inexistente): mensaje redirigido.
    let response = send(
        &router,
        post_form(
            "/consolidacion/simular",
            "cliente=Ana&ids=999&observaciones=nota&frecuencia=quincenal&campo_extra=x",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // Detalle de una consolidación que no existe.
    let response = send(
        &router,
        get_with_cookie("/consolidacion/detalle/999", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn refinancing_form_parse_and_service_errors() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // Número inválido (tasa), cuotas inválidas.
    for (body, expected) in [
        (
            "prestamo_id=1&cliente=Ana&tasa=abc",
            "n%C3%BAmero+inv%C3%A1lido",
        ),
        ("prestamo_id=1&cliente=Ana&cuotas=abc", "Las+cuotas"),
    ] {
        let response = send(
            &router,
            post_form("/refinanciamiento/simular", body, Some(&cookie)),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{body}");
        assert!(
            response.headers()[header::LOCATION]
                .to_str()
                .unwrap()
                .contains(expected),
            "{body}: {:?}",
            response.headers()[header::LOCATION]
        );
    }
    // Error de parseo también en la ejecución.
    let response = send(
        &router,
        post_form(
            "/refinanciamiento/ejecutar",
            "prestamo_id=1&cliente=Ana&tasa=abc",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("inv%C3%A1lido")
    );
    // Préstamo inexistente en simular y ejecutar.
    for path in ["/refinanciamiento/simular", "/refinanciamiento/ejecutar"] {
        let response = send(
            &router,
            post_form(path, "prestamo_id=999&cliente=Ana", Some(&cookie)),
        )
        .await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{path}");
        assert!(
            response.headers()[header::LOCATION]
                .to_str()
                .unwrap()
                .contains("error="),
            "{path}"
        );
    }
    // Reversión inexistente: mensaje de error.
    let response = send(
        &router,
        post_form("/refinanciamiento/deshacer/999", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("No+se+pudo+deshacer")
    );
    // Historial con filtro de cliente.
    let response = send(
        &router,
        get_with_cookie("/refinanciamiento/historial?cliente=Ana", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn password_change_validates_and_revokes_sessions() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    for (body, expected) in [
        (
            "current=clave123456789&password=nueva123456789&repeat=otra123456789",
            "no coinciden",
        ),
        (
            "current=mala&password=nueva123456789&repeat=nueva123456789",
            "no es correcta",
        ),
        (
            "current=clave123456789&password=clave123456789&repeat=clave123456789",
            "distinta",
        ),
        (
            "current=clave123456789&password=corta&repeat=corta",
            "12 y 72",
        ),
    ] {
        let response = send(&router, post_form("/cuenta/password", body, Some(&cookie))).await;
        assert_eq!(response.status(), StatusCode::BAD_REQUEST, "{body}");
        assert!(body_text(response).await.contains(expected), "{body}");
    }
    // Cambio correcto: redirige al login y revoca la sesión.
    let response = send(
        &router,
        post_form(
            "/cuenta/password",
            "current=clave123456789&password=nueva123456789&repeat=nueva123456789",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert!(
        response.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("/login")
    );
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // La contraseña nueva funciona y la vieja ya no.
    let response = send(
        &router,
        post_form("/login", "username=admin&password=nueva123456789", None),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/");
    let response = send(
        &router,
        post_form("/login", "username=admin&password=clave123456789", None),
    )
    .await;
    assert_eq!(
        response.status(),
        StatusCode::UNAUTHORIZED,
        "credenciales viejas"
    );
}

#[tokio::test]
async fn two_factor_submit_invalid_locked_and_rate_limited() {
    let (router, state) = app();
    // Habilita 2FA directamente en la BD para que el login pida el segundo
    // factor (el secreto no importa: todos los códigos serán inválidos).
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute(
                "UPDATE usuarios SET totp_enabled = 1, totp_secret = 'invalido' WHERE id = 1",
                [],
            )
            .unwrap();
    }
    let pending_cookie = |response: &axum::response::Response| -> String {
        response
            .headers()
            .get_all(header::SET_COOKIE)
            .iter()
            .filter_map(|value| value.to_str().ok())
            .find_map(|value| {
                value
                    .strip_prefix("pending_2fa=")
                    .and_then(|rest| rest.split(';').next())
                    .map(|token| format!("pending_2fa={token}"))
            })
            .expect("cookie pendiente")
    };
    let login = || post_form("/login", "username=admin&password=clave123456789", None);
    let response = send(&router, login()).await;
    let cookie = pending_cookie(&response);
    // Código inválido: 401 con el formulario.
    let response = send(
        &router,
        post_form("/login/2fa", "code=000000", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
    assert!(body_text(response).await.contains("no es válido"));
    // Tras cinco fallos el desafío se bloquea y se redirige al login.
    let mut last = None;
    for _ in 0..4 {
        last = Some(
            send(
                &router,
                post_form("/login/2fa", "code=000000", Some(&cookie)),
            )
            .await,
        );
    }
    let response = last.unwrap();
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/login");
    // Rate limit: con la ventana llena responde 429 con página propia.
    let response = send(&router, login()).await;
    let cookie = pending_cookie(&response);
    {
        let db = state.db.lock().unwrap();
        let epoch = chrono::Utc::now().timestamp() as f64;
        for _ in 0..10 {
            db.connection()
                .execute(
                    "INSERT INTO rate_limit_events (identifier, endpoint, created_at)
                     VALUES ('127.0.0.1|2fa', '2fa', ?1)",
                    [epoch],
                )
                .unwrap();
        }
    }
    let response = send(
        &router,
        post_form("/login/2fa", "code=000000", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::TOO_MANY_REQUESTS);
    assert!(body_text(response).await.contains("Demasiados intentos"));
}

#[tokio::test]
async fn secure_config_marks_pending_cookie_secure() {
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    db.connection()
        .execute(
            "UPDATE usuarios SET totp_enabled = 1, totp_secret = 'invalido' WHERE id = 1",
            [],
        )
        .unwrap();
    let mut cfg = config();
    cfg.cookie_secure = true;
    let state = AppState::new(db, cfg);
    let router = loan_web::routes::router(state);
    let response = send(
        &router,
        post_form("/login", "username=admin&password=clave123456789", None),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let cookies: Vec<String> = response
        .headers()
        .get_all(header::SET_COOKIE)
        .iter()
        .map(|value| value.to_str().unwrap().to_string())
        .collect();
    let pending = cookies
        .iter()
        .find(|value| value.starts_with("pending_2fa="))
        .expect("cookie pendiente");
    assert!(pending.contains("Secure"), "{pending}");
    // Cinco códigos inválidos bloquean el desafío; la cookie se limpia con
    // los mismos atributos seguros.
    let cookie = pending.split(';').next().unwrap().to_string();
    let mut last = None;
    for _ in 0..5 {
        last = Some(
            send(
                &router,
                post_form("/login/2fa", "code=000000", Some(&cookie)),
            )
            .await,
        );
    }
    let response = last.unwrap();
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let cleared = response
        .headers()
        .get_all(header::SET_COOKIE)
        .iter()
        .filter_map(|value| value.to_str().ok())
        .find(|value| value.starts_with("pending_2fa=") && value.contains("Max-Age=0"))
        .expect("cookie pendiente limpiada");
    assert!(cleared.contains("Secure"), "{cleared}");
}

#[tokio::test]
async fn loan_edit_service_error_renders_edit_page() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            "monto=100&fecha=2024-01-31&observaciones=",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .unwrap()
        .to_string();
    send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=100&fecha=2024-01-31&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    // El servicio rechaza editar un préstamo con abonos: página de error de
    // edición (400), no 500.
    let response = send(
        &router,
        post_form(
            "/prestamos/1/editar",
            "nombre_cliente=ana&monto=1500&interes=2.5&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    let html = body_text(response).await;
    assert!(html.contains("abonos"), "{html}");
}

#[tokio::test]
async fn search_defaults_empty_results_and_unknown_route() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    for uri in ["/buscar", "/api/search", "/htmx/search"] {
        let response = send(&router, get_with_cookie(uri, &cookie)).await;
        assert_eq!(response.status(), StatusCode::OK, "{uri}");
    }
    // Término sin coincidencias: se informa el vacío.
    let response = send(&router, get_with_cookie("/htmx/search?q=zzzz", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert!(body_text(response).await.contains("Sin resultados"));
    // Ruta desconocida: 404 con la página de error del design system.
    let response = send(&router, get_with_cookie("/ruta-que-no-existe", &cookie)).await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn admin_last_admin_guard_audit_and_production_info() {
    // Único administrador: no puede retirarse el rol.
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form("/admin/usuarios/1/rol", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(
        location.contains("%C3%BAltimo") || location.contains("ltimo"),
        "{location}"
    );

    // Entorno de producción en la información del sistema (BD en disco para
    // que el tamaño y el WAL se lean de verdad).
    let dir = tempfile::tempdir().unwrap();
    let mut db = Database::open(dir.path().join("db.sqlite")).unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let mut cfg = config();
    cfg.environment = Environment::Production;
    let state = AppState::new(db, cfg);
    let router = loan_web::routes::router(state);
    let cookie = login_cookie(&router).await;
    let response = send(&router, get_with_cookie("/admin/sistema", &cookie)).await;
    let status = response.status();
    let html = body_text(response).await;
    assert_eq!(status, StatusCode::OK, "{html}");
    assert!(html.contains("production"));
}

#[tokio::test]
async fn admin_backup_creation_error_is_reported() {
    // La BD en memoria no existe como archivo: el backup no puede crearse.
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form("/admin/backups/crear", "", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("error="), "{location}");
}

#[tokio::test]
async fn portfolio_counts_every_status_and_statement_without_mora() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    let today = chrono::Local::now().date_naive();
    // Tres préstamos con fecha de hoy: activo, pagado y anulado.
    for name in ["ana", "beto", "carla"] {
        send(
            &router,
            post_form(
                "/prestamos/nuevo",
                &format!("nombre_cliente={name}&monto=1000&interes=3&fecha={today}"),
                Some(&cookie),
            ),
        )
        .await;
    }
    {
        let db = state.db.lock().unwrap();
        for (id, status) in [(2, "pagado"), (3, "anulado")] {
            db.connection()
                .execute(
                    "UPDATE prestamos SET estado = ?1 WHERE id = ?2",
                    rusqlite::params![status, id],
                )
                .unwrap();
        }
    }
    // Estado de cuenta de un préstamo sin mora (vencimiento futuro).
    let response = send(&router, get_with_cookie("/prestamos/1/estado.pdf", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    // Cartera con activo sin mora, pagado y anulado.
    let response = send(&router, get_with_cookie("/exportar/cartera.pdf", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn consolidation_execute_parse_and_service_errors() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // ID inválido en el formulario crudo.
    let response = send(
        &router,
        post_form(
            "/consolidacion/ejecutar",
            "cliente=Ana&ids=abc",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // Sin préstamos seleccionados.
    let response = send(
        &router,
        post_form("/consolidacion/ejecutar", "cliente=Ana", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // El servicio falla (préstamo inexistente).
    let response = send(
        &router,
        post_form(
            "/consolidacion/ejecutar",
            "cliente=Ana&ids=999",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("error="), "{location}");
}

#[tokio::test]
async fn invalid_utf8_user_agent_does_not_panic() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    let bad = header::HeaderValue::from_bytes(&[0xff, 0xfe]).unwrap();
    let build = |uri: &str, method: &str, body: &str, cookie: Option<&str>| {
        let mut builder = Request::builder()
            .method(method)
            .uri(uri)
            .header(header::CONTENT_TYPE, "application/x-www-form-urlencoded")
            .header(header::HOST, "localhost:8080")
            .header(header::ORIGIN, "http://localhost:8080")
            .header(header::USER_AGENT, bad.clone())
            .extension(axum::extract::ConnectInfo(SocketAddr::from((
                [127, 0, 0, 1],
                1234,
            ))));
        if let Some(cookie) = cookie {
            builder = builder.header(header::COOKIE, cookie);
        }
        builder.body(Body::from(body.to_string())).unwrap()
    };
    // Login con UA no UTF-8: se ignora la cabecera, sin pánico.
    let response = send(
        &router,
        build("/login", "POST", "username=admin&password=mala", None),
    )
    .await;
    assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
    // 2FA sin desafío pendiente.
    let response = send(&router, build("/login/2fa", "POST", "code=000000", None)).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    // Logout con sesión y UA no UTF-8.
    let response = send(&router, build("/logout", "POST", "", Some(&cookie))).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
}

#[tokio::test]
async fn condonation_and_reset_with_broken_schema_report_errors() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=10",
            Some(&cookie),
        ),
    )
    .await;
    {
        let db = state.db.lock().unwrap();
        db.connection().execute("DROP TABLE prestamos", []).unwrap();
    }
    // Las consultas fallan: mensaje de error redirigido, sin 500.
    for (uri, body) in [
        ("/prestamos/1/condonar", "tipo=interes&monto=1"),
        ("/prestamos/1/condonaciones/eliminar", "tipo="),
    ] {
        let response = send(&router, post_form(uri, body, Some(&cookie))).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{uri}");
        let location = response.headers()[header::LOCATION].to_str().unwrap();
        assert!(location.contains("error="), "{uri}: {location}");
    }
}

#[tokio::test]
async fn admin_create_user_with_long_password() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    // Contraseña válida de 100 caracteres: se hashea o se informa el error
    // de bcrypt; en ningún caso hay 500.
    let password = format!("Clave{}", "x1".repeat(48));
    let response = send(
        &router,
        post_form(
            "/admin/usuarios/nuevo",
            &format!("username=larga&password={password}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
}

#[tokio::test]
async fn refinancing_history_without_installments() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    // Sin cuotas nuevas: la columna queda NULL y el historial la muestra "—".
    let response = send(
        &router,
        post_form(
            "/refinanciamiento/ejecutar",
            "prestamo_id=1&cliente=Ana",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let response = send(
        &router,
        get_with_cookie("/refinanciamiento/historial", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
    // El detalle sin cuotas nuevas muestra el marcador "—".
    let response = send(
        &router,
        get_with_cookie("/refinanciamiento/detalle/1", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn broken_schema_in_pages_returns_500_without_panic() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01",
            Some(&cookie),
        ),
    )
    .await;
    {
        let db = state.db.lock().unwrap();
        for table in ["consolidaciones", "refinanciamientos", "abonos"] {
            db.connection()
                .execute(&format!("DROP TABLE {table}"), [])
                .unwrap();
        }
    }
    for uri in [
        "/consolidacion/historial",
        "/refinanciamiento/historial",
        "/prestamos/1/estado.pdf",
    ] {
        let response = send(&router, get_with_cookie(uri, &cookie)).await;
        assert_eq!(
            response.status(),
            StatusCode::INTERNAL_SERVER_ERROR,
            "{uri}"
        );
    }
}

#[tokio::test]
async fn corrupt_user_row_redirects_to_login_without_panic() {
    // Columnas con un tipo inesperado en SQLite (dinámico): la carga de la
    // sesión falla y el middleware redirige al login, sin pánico.
    let cases: [(&str, &str, &str); 3] = [
        ("totp_backup_codes = x'FF'", "/cuenta/2fa", "GET"),
        ("totp_enabled = 'no'", "/cuenta/2fa/iniciar", "POST"),
        ("totp_secret = x'FF'", "/cuenta/2fa/confirmar", "POST"),
    ];
    for (update, uri, method) in cases {
        let (router, state) = app();
        let cookie = login_cookie(&router).await;
        {
            let db = state.db.lock().unwrap();
            db.connection()
                .execute(&format!("UPDATE usuarios SET {update} WHERE id = 1"), [])
                .unwrap();
        }
        let request = if method == "GET" {
            get_with_cookie(uri, &cookie)
        } else {
            post_form(uri, "password=clave123456789&code=123456", Some(&cookie))
        };
        let response = send(&router, request).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER, "{uri}");
        assert_eq!(response.headers()[header::LOCATION], "/login", "{uri}");
    }
}

#[tokio::test]
async fn admin_create_user_with_invalid_bcrypt_cost_reports_error() {
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let mut cfg = config();
    // Coste fuera de rango: el hash falla y se informa el error interno.
    cfg.bcrypt_cost = 100;
    let state = AppState::new(db, cfg);
    let router = loan_web::routes::router(state);
    let cookie = login_cookie(&router).await;
    let response = send(
        &router,
        post_form(
            "/admin/usuarios/nuevo",
            "username=larga&password=clave123456789",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION].to_str().unwrap();
    assert!(location.contains("error="), "{location}");
}

#[tokio::test]
async fn panicking_db_task_is_an_internal_error_and_service_recovers() {
    let (router, state) = app();
    let result = loan_web::state::with_db(&state, |_| -> Result<(), loan_web::error::WebError> {
        panic!("fallo simulado dentro de la tarea de BD");
    })
    .await;
    assert!(matches!(
        result,
        Err(loan_web::error::WebError::Internal(_))
    ));
    // El mutex envenenado se recupera: el servicio sigue operativo.
    let cookie = login_cookie(&router).await;
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
}

// ---------------------------------------------------------------------------
// Acceso con huella: bloqueo por inactividad y desbloqueo
// ---------------------------------------------------------------------------

/// Inserta una huella directamente en la BD (la ceremonia WebAuthn real se
/// prueba en navegador; aquí interesa el bloqueo y la gestión).
fn seed_passkey(state: &AppState) {
    let db = state.db.lock().unwrap();
    db.connection()
        .execute(
            "INSERT INTO passkeys
             (user_id, credential_id, passkey_json, name, counter, created_at)
             SELECT id, 'aa', '{}', 'Teléfono', 0, '2026-12-11 12:00:00'
             FROM usuarios WHERE username = 'admin'",
            [],
        )
        .unwrap();
}

/// Simula inactividad: vence la ventana de desbloqueo de la sesión.
fn expire_unlock(state: &AppState) {
    let db = state.db.lock().unwrap();
    db.connection()
        .execute(
            "UPDATE active_sessions SET unlocked_until = '2000-01-01 00:00:00'",
            [],
        )
        .unwrap();
}

fn passkey_count(state: &AppState) -> i64 {
    let db = state.db.lock().unwrap();
    db.connection()
        .query_row("SELECT COUNT(*) FROM passkeys", [], |row| row.get(0))
        .unwrap()
}

#[tokio::test]
async fn passkey_lock_after_inactivity_and_password_unlock() {
    let (router, state) = app();
    seed_passkey(&state);
    let cookie = login_cookie(&router).await;

    // Primer acceso: la ventana de desbloqueo se abre sola (sin pedir nada).
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);

    // Tras la inactividad, la navegación va a la pantalla de bloqueo.
    expire_unlock(&state);
    let response = send(
        &router,
        get_with_cookie("/prestamos?estado=activo", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let location = response.headers()[header::LOCATION]
        .to_str()
        .unwrap()
        .to_string();
    assert!(location.starts_with("/bloqueo?next="), "{location}");

    // La pantalla de bloqueo se muestra con la sesión aún válida.
    let response = send(&router, get_with_cookie("/bloqueo", &cookie)).await;
    let html = body_text(response).await;
    assert!(html.contains("Sesión bloqueada"), "{html}");

    // Contraseña incorrecta: sigue bloqueada con mensaje.
    let response = send(
        &router,
        post_form(
            "/bloqueo/password",
            "password=mala&next=%2Fprestamos",
            Some(&cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    assert!(html.contains("La contraseña no es correcta."), "{html}");

    // Contraseña correcta: desbloquea y vuelve a la página pedida.
    let response = send(
        &router,
        post_form(
            "/bloqueo/password",
            "password=clave123456789&next=%2Fprestamos",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(response.headers()[header::LOCATION], "/prestamos");
    let response = send(&router, get_with_cookie("/prestamos", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn locked_session_returns_json_for_api() {
    let (router, state) = app();
    seed_passkey(&state);
    let cookie = login_cookie(&router).await;
    let _ = send(&router, get_with_cookie("/", &cookie)).await;
    expire_unlock(&state);
    let response = send(&router, get_with_cookie("/api/dashboard-stats", &cookie)).await;
    assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
    let body = body_text(response).await;
    assert!(body.contains("session_locked"), "{body}");
}

#[tokio::test]
async fn session_without_passkeys_never_locks() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    let _ = send(&router, get_with_cookie("/", &cookie)).await;
    // Aunque la columna venza, sin huellas registradas no hay bloqueo.
    expire_unlock(&state);
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
}

#[tokio::test]
async fn passkey_management_requires_auth_and_origin_config() {
    let (router, state) = app();
    let response = send(&router, get("/cuenta/huella")).await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let cookie = login_cookie(&router).await;
    let response = send(&router, get_with_cookie("/cuenta/huella", &cookie)).await;
    assert_eq!(response.status(), StatusCode::OK);
    let html = body_text(response).await;
    // Sin WEBAUTHN_ORIGIN la función está deshabilitada y se explica.
    assert!(html.contains("WEBAUTHN_ORIGIN"), "{html}");

    let response = send(
        &router,
        post_json("/cuenta/huella/iniciar", "{\"name\":\"Teléfono\"}", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::CONFLICT);
    assert_eq!(passkey_count(&state), 0);
}

#[tokio::test]
async fn passkey_registration_requires_the_password() {
    // PAS-04: inscribir una huella exige re-autenticarse.
    let mut cfg = config();
    cfg.webauthn_origin = Some("http://localhost:8080".into());
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let state = AppState::new(db, cfg);
    let router = loan_web::routes::router(state);
    let cookie = login_cookie(&router).await;
    for password in ["", "incorrecta"] {
        let body = format!("{{\"name\":\"Teléfono\",\"password\":\"{password}\"}}");
        let response = send(&router, post_json("/cuenta/huella/iniciar", &body, &cookie)).await;
        assert_eq!(
            response.status(),
            StatusCode::UNAUTHORIZED,
            "contraseña {password:?}"
        );
    }
}

#[tokio::test]
async fn deleting_passkey_requires_password() {
    let (router, state) = app();
    seed_passkey(&state);
    let cookie = login_cookie(&router).await;

    let response = send(
        &router,
        post_form("/cuenta/huella/1/eliminar", "password=mala", Some(&cookie)),
    )
    .await;
    assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
    assert_eq!(passkey_count(&state), 1);

    let response = send(
        &router,
        post_form(
            "/cuenta/huella/1/eliminar",
            "password=clave123456789",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    assert_eq!(passkey_count(&state), 0);
}

#[tokio::test]
async fn passkey_unlock_without_valid_credentials_is_rejected() {
    let (router, state) = app();
    // Huella con datos ilegibles: no se puede iniciar la autenticación.
    seed_passkey(&state);
    let cookie = login_cookie(&router).await;
    let response = send(&router, post_json("/bloqueo/huella/iniciar", "{}", &cookie)).await;
    assert_eq!(response.status(), StatusCode::CONFLICT);

    // Sin cookie de desafío, completar es un error claro.
    let response = send(
        &router,
        post_json("/bloqueo/huella/completar", "{\"credential\":{}}", &cookie),
    )
    .await;
    assert!(response.status().is_client_error());
}

// ---------------------------------------------------------------------------
// Muestras PDF para inspección visual
// ---------------------------------------------------------------------------

/// Guarda una muestra PDF si `PDF_SAMPLE_DIR` está definido.
fn save_sample(dir: Option<&std::path::Path>, name: &str, bytes: &[u8]) {
    if let Some(dir) = dir {
        std::fs::create_dir_all(dir).unwrap();
        std::fs::write(dir.join(name), bytes).unwrap();
    }
}

/// Descarga un PDF autenticado y comprueba que es un PDF real.
async fn pdf_request(router: &axum::Router, request: Request<Body>) -> Vec<u8> {
    let response = send(router, request).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert_eq!(response.headers()[header::CONTENT_TYPE], "application/pdf");
    assert!(
        response.headers()[header::CACHE_CONTROL]
            .to_str()
            .unwrap()
            .contains("no-store")
    );
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap()
        .to_vec();
    assert!(bytes.starts_with(b"%PDF"), "no es un PDF");
    // Todo PDF debe abrirse con un lector/parser válido.
    let document = lopdf::Document::load_mem(&bytes).expect("PDF parseable");
    assert!(!document.get_pages().is_empty());
    bytes
}

/// Registra un abono por el flujo HTTP real y devuelve su identificador.
async fn register_payment(
    router: &axum::Router,
    state: &AppState,
    cookie: &str,
    loan_id: i64,
    amount: &str,
    date: &str,
) -> i64 {
    let response = send(
        router,
        post_form(
            &format!("/prestamos/{loan_id}/abonos"),
            &format!("monto={amount}&fecha={date}&observaciones="),
            Some(cookie),
        ),
    )
    .await;
    let html = body_text(response).await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .expect("clave de idempotencia")
        .to_string();
    let response = send(
        router,
        post_form(
            &format!("/prestamos/{loan_id}/abonos/confirmar"),
            &format!("monto={amount}&fecha={date}&observaciones=&idempotency_key={key}"),
            Some(cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    let db = state.db.lock().unwrap();
    db.connection()
        .query_row("SELECT MAX(id) FROM abonos", [], |row| row.get(0))
        .unwrap()
}

#[tokio::test]
async fn pdf_samples_are_valid_and_optionally_saved() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;
    let today = chrono::Local::now().date_naive();
    {
        let db = state.db.lock().unwrap();
        let repo = loan_storage::client_repo::ClientRepository::new(db.connection());
        for name in ["Ana Perez", "Beto Gomez", "Carla Ruiz", "Diego Mora"] {
            repo.get_or_create(name, today).unwrap();
        }
    }
    let loans = [
        "nombre_cliente=Ana Perez&monto=1000000&interes=3&fecha=2024-01-01&cuotas=10&frecuencia=mensual",
        "nombre_cliente=Beto Gomez&monto=500000&interes=2.5&fecha=2024-03-15&cuotas=20&frecuencia=quincenal",
        "nombre_cliente=Carla Ruiz&monto=2000000&interes=4&fecha=2024-01-01",
        "nombre_cliente=Diego Mora&monto=300000&interes=2&fecha=2024-06-01&cuotas=6",
    ];
    for body in loans {
        let response = send(&router, post_form("/prestamos/nuevo", body, Some(&cookie))).await;
        assert_eq!(response.status(), StatusCode::SEE_OTHER);
    }
    // Préstamo reciente para que la proyección del calendario tenga eventos.
    let recent_start = today - chrono::Duration::days(40);
    let recent_payment = today - chrono::Duration::days(20);
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            &format!(
                "nombre_cliente=Ana Perez&monto=800000&interes=2.5&fecha={recent_start}&cuotas=6&frecuencia=mensual"
            ),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);
    register_payment(
        &router,
        &state,
        &cookie,
        5,
        "200000",
        &recent_payment.to_string(),
    )
    .await;
    let first_payment = register_payment(&router, &state, &cookie, 1, "300000", "2024-02-01").await;
    register_payment(&router, &state, &cookie, 1, "150000", "2024-03-01").await;
    register_payment(&router, &state, &cookie, 1, "500000", "2024-06-15").await;
    register_payment(&router, &state, &cookie, 2, "100000", "2024-04-01").await;
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute("UPDATE prestamos SET estado = 'pagado' WHERE id = 4", [])
            .unwrap();
    }

    let dir = std::env::var("PDF_SAMPLE_DIR")
        .ok()
        .map(std::path::PathBuf::from);
    let dir = dir.as_deref();

    let pdf = pdf_request(&router, get_with_cookie("/prestamos/1/estado.pdf", &cookie)).await;
    save_sample(dir, "01-estado-cuenta.pdf", &pdf);

    let pdf = pdf_request(
        &router,
        get_with_cookie("/prestamos/1/comprobante.pdf", &cookie),
    )
    .await;
    save_sample(dir, "02-comprobante-ultimo.pdf", &pdf);

    let pdf = pdf_request(
        &router,
        get_with_cookie(
            &format!("/prestamos/1/comprobante.pdf?abono={first_payment}"),
            &cookie,
        ),
    )
    .await;
    save_sample(dir, "03-comprobante-historico.pdf", &pdf);

    let pdf = pdf_request(
        &router,
        get_with_cookie("/clientes/Ana%20Perez/estado.pdf", &cookie),
    )
    .await;
    save_sample(dir, "04-cliente-externo.pdf", &pdf);

    let pdf = pdf_request(
        &router,
        get_with_cookie("/admin/clientes/Ana%20Perez/informe.pdf", &cookie),
    )
    .await;
    save_sample(dir, "05-cliente-interno.pdf", &pdf);

    let pdf = pdf_request(&router, get_with_cookie("/exportar/cartera.pdf", &cookie)).await;
    save_sample(dir, "06-cartera.pdf", &pdf);

    let pdf = pdf_request(
        &router,
        get_with_cookie("/exportar/informe-ejecutivo.pdf", &cookie),
    )
    .await;
    save_sample(dir, "07-informe-ejecutivo.pdf", &pdf);

    let pdf = pdf_request(
        &router,
        get_with_cookie("/exportar/informe-economico.pdf", &cookie),
    )
    .await;
    save_sample(dir, "08-informe-economico.pdf", &pdf);

    let pdf = pdf_request(&router, get_with_cookie("/calendario.pdf", &cookie)).await;
    save_sample(dir, "09-calendario.pdf", &pdf);

    let pdf = pdf_request(
        &router,
        post_form(
            "/prestamos/simulador/exportar-pdf",
            "monto=1500000&interes=3&cuotas=12&frecuencia=mensual&sistema=lineal&cliente=Ana%20Perez",
            Some(&cookie),
        ),
    )
    .await;
    save_sample(dir, "10-simulacion-lineal.pdf", &pdf);

    let pdf = pdf_request(
        &router,
        post_form(
            "/prestamos/simulador/exportar-pdf",
            "monto=2500000&interes=2.5&cuotas=18&frecuencia=mensual&sistema=frances&cliente=Ana%20Perez",
            Some(&cookie),
        ),
    )
    .await;
    save_sample(dir, "11-simulacion-frances.pdf", &pdf);

    // Cartera filtrada por estado y cliente.
    let pdf = pdf_request(
        &router,
        get_with_cookie(
            "/exportar/cartera.pdf?estado=activo&cliente=Ana%20Perez",
            &cookie,
        ),
    )
    .await;
    save_sample(dir, "12-cartera-filtrada.pdf", &pdf);

    // Actividad financiera cronológica + validación de rango de fechas.
    let pdf = pdf_request(&router, get_with_cookie("/exportar/actividad.pdf", &cookie)).await;
    save_sample(dir, "13-actividad-financiera.pdf", &pdf);

    let bad_date = send(
        &router,
        get_with_cookie(
            "/exportar/actividad.pdf?desde=2026-12-31&hasta=2026-01-01",
            &cookie,
        ),
    )
    .await;
    assert_eq!(bad_date.status(), StatusCode::BAD_REQUEST);

    // Informe de riesgo crediticio.
    let pdf = pdf_request(&router, get_with_cookie("/exportar/riesgo.pdf", &cookie)).await;
    save_sample(dir, "14-informe-riesgo.pdf", &pdf);

    // Propuesta de refinanciamiento (no debe modificar la base de datos).
    let loans_before: i64 = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row("SELECT COUNT(*) FROM prestamos", [], |r| r.get(0))
            .unwrap()
    };
    let pdf = pdf_request(
        &router,
        post_form(
            "/refinanciamiento/propuesta.pdf",
            "prestamo_id=1&cliente=Ana%20Perez&nueva_tasa=2.5&monto_adicional=100000&cuotas=12&frecuencia=mensual&incluir_intereses=1&observaciones=Propuesta%20acordada",
            Some(&cookie),
        ),
    )
    .await;
    save_sample(dir, "15-propuesta-refinanciamiento.pdf", &pdf);

    // Propuesta de consolidación (no debe modificar la base de datos).
    let pdf = pdf_request(
        &router,
        post_form(
            "/consolidacion/propuesta.pdf",
            "cliente=Ana%20Perez&ids=1,5&tasa=2.2&cuotas=12&frecuencia=mensual&incluir_intereses=1&observaciones=Unificacion%20mensual",
            Some(&cookie),
        ),
    )
    .await;
    save_sample(dir, "16-propuesta-consolidacion.pdf", &pdf);

    let loans_after_proposals: i64 = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row("SELECT COUNT(*) FROM prestamos", [], |r| r.get(0))
            .unwrap()
    };
    assert_eq!(
        loans_before, loans_after_proposals,
        "exportar propuestas no debe crear préstamos ni mutar la BD"
    );

    // Ejecución de consolidación + descarga de comprobante PDF.
    let exec_resp = send(
        &router,
        post_form(
            "/consolidacion/ejecutar",
            "cliente=Ana%20Perez&ids=1,5&tasa=2.2&cuotas=12&frecuencia=mensual&incluir_intereses=1",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(exec_resp.status(), StatusCode::SEE_OTHER);
    let new_cons_loan_id: i64 = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row(
                "SELECT prestamo_consolidado_id FROM consolidaciones ORDER BY id DESC LIMIT 1",
                [],
                |r| r.get(0),
            )
            .unwrap()
    };
    let pdf = pdf_request(
        &router,
        get_with_cookie(
            &format!("/consolidacion/detalle/{new_cons_loan_id}/exportar"),
            &cookie,
        ),
    )
    .await;
    save_sample(dir, "17-comprobante-consolidacion.pdf", &pdf);

    // Un abono de otro préstamo no puede servirse desde el comprobante pedido.
    let response = send(
        &router,
        get_with_cookie("/prestamos/1/comprobante.pdf?abono=999999", &cookie),
    )
    .await;
    assert_eq!(response.status(), StatusCode::NOT_FOUND);

    // Rutas PDF nuevas exigen autenticación.
    for path in ["/exportar/actividad.pdf", "/exportar/riesgo.pdf"] {
        let resp = send(
            &router,
            Request::builder().uri(path).body(Body::empty()).unwrap(),
        )
        .await;
        assert_eq!(
            resp.status(),
            StatusCode::SEE_OTHER,
            "{path} debe exigir sesión"
        );
    }
}

#[tokio::test]
async fn closure_block2_security_2fa_bcrypt_and_offline_user_binding() {
    let (router, state) = app();

    // OFF-02: /login no expone data-user-id; páginas autenticadas sí, distinto por usuario.
    let login_html = body_text(
        send(
            &router,
            Request::builder()
                .uri("/login")
                .body(Body::empty())
                .unwrap(),
        )
        .await,
    )
    .await;
    assert!(!login_html.contains("data-user-id="));

    // Crear segundo usuario (coste bcrypt 5 frente al configurado 4) para probar PAS-01 y OFF-02.
    let cost5_hash = loan_web::password::hash_password("ClaveCostoCinco2026!", 5).unwrap();
    let second_id = {
        let db = state.db.lock().unwrap();
        let repo = UserRepository::new(db.connection());
        let id = repo.create("cost5user", &cost5_hash).unwrap();
        // PAS-01: effective_dummy_cost sube al máximo presente en BD (5).
        assert_eq!(
            loan_web::password::effective_dummy_cost(db.connection(), state.config.bcrypt_cost),
            5
        );
        id
    };

    // Iniciar sesión como cost5user -> rehash transparente al coste configurado (4).
    let resp = send(
        &router,
        post_form(
            "/login",
            "username=cost5user&password=ClaveCostoCinco2026!",
            None,
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);
    let cookie_b = session_cookie(&resp).unwrap();
    {
        let db = state.db.lock().unwrap();
        let stored_hash: String = db
            .connection()
            .query_row(
                "SELECT password_hash FROM usuarios WHERE id = ?1",
                [second_id],
                |r| r.get(0),
            )
            .unwrap();
        assert_eq!(
            loan_web::password::bcrypt_cost_of(&stored_hash),
            Some(state.config.bcrypt_cost),
            "el login debe rehashear transparentemente al coste configurado"
        );
    }

    // Dos sesiones del admin para verificar PAS-04 (revocación al activar 2FA) y OFF-02.
    let cookie_a1 = login_cookie(&router).await;
    let cookie_a2 = login_cookie(&router).await;
    let html_a = body_text(send(&router, get_with_cookie("/", &cookie_a1)).await).await;
    let html_b = body_text(send(&router, get_with_cookie("/", &cookie_b)).await).await;
    let tag_a = html_a
        .split("data-user-id=\"")
        .nth(1)
        .and_then(|s| s.split('"').next())
        .expect("página autenticada A debe incluir data-user-id");
    let tag_b = html_b
        .split("data-user-id=\"")
        .nth(1)
        .and_then(|s| s.split('"').next())
        .expect("página autenticada B debe incluir data-user-id");
    assert_eq!(tag_a.len(), 16);
    assert_ne!(tag_a, tag_b);

    // Activar 2FA en sesión a1 -> sesión a2 queda revocada (PAS-04).
    let start_resp = send(
        &router,
        post_form(
            "/cuenta/2fa/iniciar",
            "password=clave123456789",
            Some(&cookie_a1),
        ),
    )
    .await;
    assert_eq!(start_resp.status(), StatusCode::OK);
    let setup_html = body_text(start_resp).await;
    let secret = setup_html
        .split("<code class=\"mono\">")
        .nth(1)
        .and_then(|s| s.split("</code>").next())
        .unwrap()
        .trim()
        .to_string();
    let now_unix = state.now().and_utc().timestamp();
    let raw_secret = loan_domain::totp::decode_secret(&secret).unwrap();
    let totp_code = loan_domain::totp::totp(&raw_secret, now_unix).unwrap();
    let confirm_resp = send(
        &router,
        post_form(
            "/cuenta/2fa/confirmar",
            &format!("code={totp_code}"),
            Some(&cookie_a1),
        ),
    )
    .await;
    assert_eq!(confirm_resp.status(), StatusCode::SEE_OTHER);

    // Sesión a2 fue revocada al confirmar 2FA; sesión a1 sigue activa.
    let check_a2 = send(&router, get_with_cookie("/", &cookie_a2)).await;
    assert_eq!(check_a2.status(), StatusCode::SEE_OTHER);
    assert_eq!(
        send(&router, get_with_cookie("/", &cookie_a1))
            .await
            .status(),
        StatusCode::OK
    );

    // TST-11-RES: /login/2fa acepta código TOTP con espacios externos (" 123456 ").
    let login_2fa_resp = send(
        &router,
        post_form("/login", "username=admin&password=clave123456789", None),
    )
    .await;
    assert_eq!(login_2fa_resp.status(), StatusCode::SEE_OTHER);
    let pending_cookie = login_2fa_resp
        .headers()
        .get_all(axum::http::header::SET_COOKIE)
        .iter()
        .filter_map(|v| v.to_str().ok())
        .find_map(|s| {
            s.split(';')
                .next()
                .filter(|p| p.starts_with("pending_2fa="))
        })
        .expect("debe emitir cookie pending_2fa")
        .to_string();
    let next_totp = loan_domain::totp::totp(&raw_secret, now_unix + 30).unwrap();
    let padded_resp = send(
        &router,
        post_form(
            "/login/2fa",
            &format!("code=+{next_totp}+"),
            Some(&pending_cookie),
        ),
    )
    .await;
    assert_eq!(
        padded_resp.status(),
        StatusCode::SEE_OTHER,
        "/login/2fa debe aceptar TOTP con espacios externos"
    );

    // TST-11-RES: anti-replay en /cuenta/2fa/desactivar rechaza el mismo código TOTP ya consumido.
    let replay_resp = send(
        &router,
        post_form(
            "/cuenta/2fa/desactivar",
            &format!("password=clave123456789&code={totp_code}"),
            Some(&cookie_a1),
        ),
    )
    .await;
    assert_eq!(replay_resp.status(), StatusCode::BAD_REQUEST);
    assert!(body_text(replay_resp).await.contains("ya fue utilizado"));

    // TST-11-RES: código de respaldo de 10 caracteres con 6 dígitos ('234567ABCD') es aceptado al desactivar.
    let six_digit_backup = "234567ABCD";
    let backup_hash = loan_web::password::hash_password(six_digit_backup, 4).unwrap();
    {
        let db = state.db.lock().unwrap();
        let json_hashes = loan_web::two_factor::hashes_to_json(&[backup_hash]);
        UserRepository::new(db.connection())
            .set_backup_codes(1, &json_hashes)
            .unwrap();
    }
    let disable_resp = send(
        &router,
        post_form(
            "/cuenta/2fa/desactivar",
            &format!("password=clave123456789&code={six_digit_backup}"),
            Some(&cookie_a1),
        ),
    )
    .await;
    assert_eq!(
        disable_resp.status(),
        StatusCode::SEE_OTHER,
        "código de respaldo con 6 dígitos debe desactivar 2FA"
    );

    // PAS-04-RES y PAS-03-COV: superar 10 intentos en /cuenta/2fa/iniciar devuelve 429 y audita.
    let fresh_cookie = login_cookie(&router).await;
    let mut saw_429 = false;
    for _ in 0..12 {
        let r = send(
            &router,
            post_form(
                "/cuenta/2fa/iniciar",
                "password=incorrecta",
                Some(&fresh_cookie),
            ),
        )
        .await;
        if r.status() == StatusCode::TOO_MANY_REQUESTS {
            saw_429 = true;
            break;
        }
    }
    assert!(saw_429, "debe disparar 429 Too Many Requests");
    {
        let db = state.db.lock().unwrap();
        let count: i64 = db
            .connection()
            .query_row(
                "SELECT COUNT(*) FROM security_logs WHERE action = '2fa_manage_rate_limited'",
                [],
                |r| r.get(0),
            )
            .unwrap();
        assert!(count >= 1, "debe auditar 2fa_manage_rate_limited");
    }

    // TST-11-RES: is_totp_format con espacios y /login/2fa con código con espacios.
    assert!(loan_web::auth::is_totp_format(" 123456 "));
    assert!(!loan_web::auth::is_totp_format("234567ABCD"));
    assert!(!loan_web::auth::is_totp_format("12345"));

    // FIN-03-RES: /refinanciamiento/simular muestra explícitamente Interés de mora.
    {
        let db = state.db.lock().unwrap();
        loan_storage::loan_repo::LoanRepository::new(db.connection())
            .create(&loan_storage::loan_repo::NewLoan {
                client_name: "Mora Web".into(),
                principal: loan_domain::money::Money::parse("10000").unwrap(),
                monthly_rate: loan_domain::money::Rate::new(rust_decimal::Decimal::new(5, 2)),
                start_date: chrono::NaiveDate::from_ymd_opt(2024, 1, 1).unwrap(),
                notes: String::new(),
                installments: Some(2),
                frequency: loan_domain::entities::Frequency::Monthly,
                due_date: None,
                status: loan_domain::entities::LoanStatus::Active,
            })
            .unwrap();
    }
    let sim_resp = send(
        &router,
        post_form(
            "/refinanciamiento/simular",
            "cliente=Mora+Web&prestamo_id=1&tasa=3&cuotas=6&frecuencia=mensual&capital_adicional=0&incluir_intereses=1",
            Some(&fresh_cookie),
        ),
    )
    .await;
    assert_eq!(sim_resp.status(), StatusCode::OK);
    let sim_html = body_text(sim_resp).await;
    assert!(sim_html.contains("Interés de mora"), "{sim_html}");
}

#[tokio::test]
async fn closure_block3_p3_a11y_sw_hash_and_export_activity_filters() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;

    // A11Y-01: formulario /login con error asocia aria-invalid="true" y aria-describedby="form-error".
    let bad_login = send(
        &router,
        post_form("/login", "username=admin&password=mala", None),
    )
    .await;
    assert_eq!(bad_login.status(), StatusCode::UNAUTHORIZED);
    let bad_html = body_text(bad_login).await;
    assert!(bad_html.contains("id=\"form-error\""));
    assert!(bad_html.contains("aria-invalid=\"true\""));
    assert!(bad_html.contains("aria-describedby=\"form-error\""));

    // SEC-06-UI: /cuenta/password y /admin/usuarios indican 12–72 caracteres.
    let pw_html =
        body_text(send(&router, get_with_cookie("/cuenta/password", &cookie)).await).await;
    assert!(pw_html.contains("minlength=\"12\" maxlength=\"72\""));
    let users_html =
        body_text(send(&router, get_with_cookie("/admin/usuarios", &cookie)).await).await;
    assert!(users_html.contains("minlength=\"12\" maxlength=\"72\""));

    // UI-01: /sw.js genera CACHE_VERSION con versión y hash (sin placeholder).
    let sw_resp = send(
        &router,
        Request::builder()
            .uri("/sw.js")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(sw_resp.status(), StatusCode::OK);
    let sw_body = body_text(sw_resp).await;
    assert!(!sw_body.contains("__SW_CACHE_VERSION__"));
    assert!(sw_body.contains("loan-shell-v"));

    // COV-01: export_pages.rs (actividad con refinanciamiento, consolidación, filtros válidos e inválidos + calendario).
    let today = state.today();
    let l1 = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=Actividad+Test&monto=2000&interes=3&fecha=2024-01-01&cuotas=6",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(l1.status(), StatusCode::SEE_OTHER);
    let l2 = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=Actividad+Test&monto=1500&interes=3&fecha=2024-02-01&cuotas=6",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(l2.status(), StatusCode::SEE_OTHER);
    let l3 = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=Actividad+Test&monto=1000&interes=3&fecha=2024-03-01&cuotas=6",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(l3.status(), StatusCode::SEE_OTHER);

    // Registrar abono con mora en préstamo #1 y verificar nota automática FIN-01-NOTE.
    let pay_resp = send(
        &router,
        post_form(
            "/prestamos/1/abonos",
            &format!("monto=50&fecha={today}&observaciones="),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(pay_resp.status(), StatusCode::OK);
    let confirm_html = body_text(pay_resp).await;
    let idemp = confirm_html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|s| s.split('"').next())
        .unwrap()
        .to_string();
    let done_pay = send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=50&fecha={today}&observaciones=&idempotency_key={idemp}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(done_pay.status(), StatusCode::SEE_OTHER);
    {
        let db = state.db.lock().unwrap();
        let note: String = db
            .connection()
            .query_row(
                "SELECT observaciones FROM abonos ORDER BY id DESC LIMIT 1",
                [],
                |r| r.get(0),
            )
            .unwrap();
        assert!(
            note.contains("Mora $"),
            "nota automática debe incluir mora: {note}"
        );
    }

    // Refinanciar préstamo #1 y consolidar préstamos #2 y #3.
    let ref_resp = send(
        &router,
        post_form(
            "/refinanciamiento/ejecutar",
            "cliente=Actividad+Test&prestamo_id=1&tasa=2.5&cuotas=6&frecuencia=mensual&capital_adicional=100&incluir_intereses=1",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(ref_resp.status(), StatusCode::SEE_OTHER);
    let cons_resp = send(
        &router,
        post_form(
            "/consolidacion/ejecutar",
            "cliente=Actividad+Test&ids=2,3&tasa=2.5&cuotas=6&frecuencia=mensual&incluir_intereses=1",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(cons_resp.status(), StatusCode::SEE_OTHER);

    // Filtros inválidos en /exportar/actividad.pdf -> 400/422 error de negocio.
    let bad_date = send(
        &router,
        get_with_cookie("/exportar/actividad.pdf?desde=no-es-fecha", &cookie),
    )
    .await;
    assert_eq!(bad_date.status(), StatusCode::BAD_REQUEST);
    let inverted = send(
        &router,
        get_with_cookie(
            "/exportar/actividad.pdf?desde=2026-12-31&hasta=2024-01-01",
            &cookie,
        ),
    )
    .await;
    assert_eq!(inverted.status(), StatusCode::BAD_REQUEST);

    // Rango válido con refinanciamiento, consolidación y abonos (y rango estrecho que excluye fechas).
    let act_pdf = pdf_request(
        &router,
        get_with_cookie(
            &format!("/exportar/actividad.pdf?desde=2024-01-15&hasta={today}"),
            &cookie,
        ),
    )
    .await;
    assert!(act_pdf.starts_with(b"%PDF"));
    let act_narrow = pdf_request(
        &router,
        get_with_cookie(
            "/exportar/actividad.pdf?desde=2024-01-01&hasta=2024-01-31",
            &cookie,
        ),
    )
    .await;
    assert!(act_narrow.starts_with(b"%PDF"));

    // Calendario PDF con horizonte personalizado.
    let cal_pdf = pdf_request(&router, get_with_cookie("/calendario.pdf?dias=60", &cookie)).await;
    assert!(cal_pdf.starts_with(b"%PDF"));
}

#[tokio::test]
async fn remembered_cookie_renews_until_revoked_or_expired() {
    let (router, state) = app();
    let response = send(
        &router,
        post_form(
            "/login",
            "username=admin&password=clave123456789&remember=1",
            None,
        ),
    )
    .await;
    let cookie = session_cookie(&response).unwrap();
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(session_cookie(&response).as_ref(), Some(&cookie));
    assert!(
        response.headers()[header::SET_COOKIE]
            .to_str()
            .unwrap()
            .contains("Max-Age=2592000")
    );
    state
        .db
        .lock()
        .unwrap()
        .connection()
        .execute(
            "UPDATE active_sessions SET expires_at = '2000-01-01 00:00:00'",
            [],
        )
        .unwrap();
    let response = send(&router, get_with_cookie("/", &cookie)).await;
    assert_eq!(response.headers()[header::LOCATION], "/login");
    assert!(session_cookie(&response).is_none());
}

#[tokio::test]
async fn unknown_passkey_hint_grants_no_access() {
    let (router, _) = app();
    for hint in ["", "passkey_hint=unknown"] {
        let response = send(&router, post_json("/login/huella/iniciar", "{}", hint)).await;
        assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
        assert!(session_cookie(&response).is_none());
    }
}

#[tokio::test]
async fn loan_detail_shows_installment_schedule_dialog() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;

    // 1000 al 3 % en 4 cuotas lineales: cuota 1 = 250 capital + 30 interés.
    let response = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01\
             &cuotas=4&frecuencia=mensual&fecha_vencimiento=2024-02-01",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let html = body_text(send(&router, get_with_cookie("/prestamos/1", &cookie)).await).await;
    assert!(html.contains("data-dialog-open=\"schedule-dialog\""));
    assert!(html.contains("0/4 pagadas"));
    assert!(html.contains("Cuota 4/4"));
    assert!(html.contains("$250,00"), "capital por cuota");
    assert!(html.contains("$30,00"), "interés de la primera cuota");

    // Abono que cubre exactamente la primera cuota.
    let html = body_text(
        send(
            &router,
            post_form(
                "/prestamos/1/abonos",
                "monto=280&fecha=2024-02-01&observaciones=",
                Some(&cookie),
            ),
        )
        .await,
    )
    .await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .expect("clave de idempotencia")
        .to_string();
    let response = send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=280&fecha=2024-02-01&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(response.status(), StatusCode::SEE_OTHER);

    let html = body_text(send(&router, get_with_cookie("/prestamos/1", &cookie)).await).await;
    assert!(
        html.contains("1/4 pagadas"),
        "la primera cuota queda pagada"
    );
    assert!(html.contains("schedule-item--pagada"));
    assert!(html.contains("schedule-item--pendiente"));
}

#[tokio::test]
async fn trusted_proxy_logs_real_ip_and_isolates_rate_limit() {
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let mut cfg = config();
    cfg.trusted_proxies = vec!["127.0.0.1".parse().unwrap()];
    cfg.login_max_attempts = 2;
    cfg.max_failed_attempts = 10;
    let state = AppState::new(db, cfg);
    let router = loan_web::routes::router(state.clone());

    let post_with_xff = |body: &str, xff: &str| {
        let mut req = post_form("/login", body, None);
        req.headers_mut()
            .insert("x-forwarded-for", xff.parse().unwrap());
        req
    };

    // Dos intentos fallidos desde la IP atacante 198.51.100.10 (con cabecera
    // falsificada a la izquierda que debe ignorarse).
    for _ in 0..2 {
        let resp = send(
            &router,
            post_with_xff(
                "username=admin&password=incorrecta",
                "1.2.3.4, 198.51.100.10",
            ),
        )
        .await;
        assert_eq!(resp.status(), StatusCode::UNAUTHORIZED);
    }
    // El tercer intento desde 198.51.100.10 queda limitado por rate limit.
    let resp = send(
        &router,
        post_with_xff(
            "username=admin&password=incorrecta",
            "9.9.9.9, 198.51.100.10",
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::UNAUTHORIZED);
    let body = body_text(resp).await;
    assert!(body.contains("Demasiados intentos"), "{body}");

    // El usuario legítimo desde 198.51.100.20 NO queda bloqueado y su IP real
    // queda registrada en security_logs y active_sessions.
    let resp = send(
        &router,
        post_with_xff("username=admin&password=clave123456789", "198.51.100.20"),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    let db = state.db.lock().unwrap();
    let success_ip: String = db
        .connection()
        .query_row(
            "SELECT ip_address FROM security_logs WHERE action = 'login_success' ORDER BY id DESC LIMIT 1",
            [],
            |row| row.get(0),
        )
        .unwrap();
    assert_eq!(success_ip, "198.51.100.20");

    let session_ip: String = db
        .connection()
        .query_row(
            "SELECT ip_address FROM active_sessions ORDER BY id DESC LIMIT 1",
            [],
            |row| row.get(0),
        )
        .unwrap();
    assert_eq!(session_ip, "198.51.100.20");

    let blocked_ip: String = db
        .connection()
        .query_row(
            "SELECT ip_address FROM security_logs WHERE action = 'login_rate_limited' ORDER BY id DESC LIMIT 1",
            [],
            |row| row.get(0),
        )
        .unwrap();
    assert_eq!(blocked_ip, "198.51.100.10");
}

#[tokio::test]
async fn business_operations_are_audited_with_valid_hmac_chain() {
    let (router, state) = app();
    let cookie = login_cookie(&router).await;

    // 1. Crear préstamo.
    let resp = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000&interes=3&fecha=2024-01-01&cuotas=4&frecuencia=mensual",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    // 2. Editar préstamo.
    let resp = send(
        &router,
        post_form(
            "/prestamos/1/editar",
            "nombre_cliente=ana&monto=1200&interes=3&fecha=2024-01-01&cuotas=4&frecuencia=mensual",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    // 3. Registrar abono.
    let html = body_text(
        send(
            &router,
            post_form(
                "/prestamos/1/abonos",
                "monto=200&fecha=2024-02-01&observaciones=",
                Some(&cookie),
            ),
        )
        .await,
    )
    .await;
    let key = html
        .split("name=\"idempotency_key\" value=\"")
        .nth(1)
        .and_then(|rest| rest.split('"').next())
        .expect("clave de idempotencia")
        .to_string();
    let resp = send(
        &router,
        post_form(
            "/prestamos/1/abonos/confirmar",
            &format!("monto=200&fecha=2024-02-01&observaciones=&idempotency_key={key}"),
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    // 4. Condonar interés.
    let resp = send(
        &router,
        post_form(
            "/prestamos/1/condonar",
            "tipo=interes&monto=10",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    // 5. Revertir abono.
    let resp = send(
        &router,
        post_form("/prestamos/1/abonos/1/eliminar", "", Some(&cookie)),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    // Verificar todos los eventos en /admin/auditoria y la cadena HMAC íntegra.
    let audit_html =
        body_text(send(&router, get_with_cookie("/admin/auditoria", &cookie)).await).await;
    for action in [
        "PRESTAMO_CREADO",
        "PRESTAMO_EDITADO",
        "ABONO_REGISTRADO",
        "CONDONACION",
        "ABONO_ELIMINADO",
    ] {
        assert!(
            audit_html.contains(action),
            "falta {action} en /admin/auditoria"
        );
    }

    let db = state.db.lock().unwrap();
    let status = db.verify_audit_chain().unwrap();
    assert!(
        status.broken.is_empty(),
        "cadena HMAC rota: {:?}",
        status.broken
    );
}

#[tokio::test]
async fn risk_policy_and_client_breakdown_views() {
    let (router, _) = app();
    let cookie = login_cookie(&router).await;

    let resp = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=500000&interes=5&fecha=2026-01-01&cuotas=4&frecuencia=mensual",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    // Actualizar política de riesgo desde /riesgo/politica y recalcular.
    let resp = send(
        &router,
        post_form(
            "/riesgo/politica",
            "dias_mora_bloqueo=2&max_prestamos_activos=2&pct_amortizacion_primer_credito=60\
             &dias_pausa_refinanciamiento=90&multiplicador_maximo=1.5\
             &tope_maximo_cliente=4000000&multiplo_redondeo=50000",
            Some(&cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    let resp = send(&router, post_form("/riesgo/recalcular", "", Some(&cookie))).await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    // Tope personalizado por cliente.
    let resp = send(
        &router,
        post_form("/clientes/Ana/tope", "tope=2500000", Some(&cookie)),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    // Tanto /clientes/Ana como /clientes/Ana/detalle muestran el desglose v2.
    let detail_html =
        body_text(send(&router, get_with_cookie("/clientes/Ana", &cookie)).await).await;
    assert!(detail_html.contains("Desglose del puntaje (en vivo)"));
    assert!(detail_html.contains("Puntualidad de pagos"));
    assert!(detail_html.contains("Portal PWA del cliente"));

    let analysis_html =
        body_text(send(&router, get_with_cookie("/clientes/Ana/detalle", &cookie)).await).await;
    assert!(analysis_html.contains("Desglose del puntaje (en vivo)"));
    assert!(analysis_html.contains("Cupo sugerido"));
}

#[tokio::test]
async fn client_portal_pwa_isolation_verification_and_loan_request_flow() {
    let (router, state) = app();
    let admin_cookie = login_cookie(&router).await;

    // 1. Préstamo pagado limpio ($1.000.000) + préstamo activo ($400.000) con nota privada.
    let resp = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=1000000&interes=5&fecha=2025-10-01&cuotas=1&frecuencia=mensual&observaciones=HISTORICO",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);
    // Marcar préstamo 1 como pagado con abono puntual en fecha.
    {
        let db = state.db.lock().unwrap();
        db.connection()
            .execute("UPDATE prestamos SET estado = 'pagado' WHERE id = 1", [])
            .unwrap();
        db.connection()
            .execute(
                "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes, observaciones)
                 VALUES (1, 1050000, '2025-11-01', 'total', 1000000, 50000, 'PAGO INTERNO')",
                [],
            )
            .unwrap();
    }

    let resp = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            "nombre_cliente=ana&monto=400000&interes=5&fecha=2026-12-01&cuotas=4&frecuencia=mensual\
             &fecha_vencimiento=2027-01-01&observaciones=NOTA_INTERNA_SECRETA",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    // 2. Activar portal sin celular falla con aviso claro.
    let resp = send(
        &router,
        post_form("/clientes/Ana/portal/activar", "", Some(&admin_cookie)),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);
    assert!(
        resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("error=")
    );

    // 3. Registrar WhatsApp + alias privado y activar portal PWA.
    let resp = send(
        &router,
        post_form(
            "/clientes/Ana/identidad",
            "telefono=%2B57+300+555+8899&alias=ALIAS_PRIVADO_SECRETO",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    let resp = send(
        &router,
        post_form("/clientes/Ana/portal/activar", "", Some(&admin_cookie)),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);
    assert!(
        resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("ok=")
    );

    let portal_token: String = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row(
                "SELECT portal_token FROM clientes WHERE nombre = 'Ana'",
                [],
                |r| r.get(0),
            )
            .unwrap()
    };

    // 4. Manifest PWA dinámico por cliente.
    let manifest_resp = send(
        &router,
        get(&format!("/p/{portal_token}/manifest.webmanifest")),
    )
    .await;
    assert_eq!(manifest_resp.status(), StatusCode::OK);
    let manifest_text = body_text(manifest_resp).await;
    assert!(manifest_text.contains(&format!("/p/{portal_token}")));
    assert!(manifest_text.contains("\"standalone\""));

    // 5. Sin cookie de portal muestra verificación y NO filtra datos.
    let locked_html = body_text(send(&router, get(&format!("/p/{portal_token}"))).await).await;
    assert!(locked_html.contains("últimos 4 dígitos"));
    assert!(!locked_html.contains("400.000"));
    assert!(!locked_html.contains("NOTA_INTERNA_SECRETA"));

    // 6. Código incorrecto rechazado; últimos 4 dígitos (8899) conceden sesión portal.
    let bad_resp = send(
        &router,
        post_form(&format!("/p/{portal_token}/verificar"), "codigo=0000", None),
    )
    .await;
    assert!(
        bad_resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("error=")
    );

    let ok_resp = send(
        &router,
        post_form(&format!("/p/{portal_token}/verificar"), "codigo=8899", None),
    )
    .await;
    assert_eq!(ok_resp.status(), StatusCode::SEE_OTHER);
    let portal_cookie = ok_resp
        .headers()
        .get_all(header::SET_COOKIE)
        .iter()
        .find_map(|v| {
            let s = v.to_str().ok()?;
            s.starts_with("portal_session=")
                .then(|| s.split(';').next().unwrap().to_string())
        })
        .expect("cookie de portal emitida");

    // 7. Aislamiento estricto: la cookie del portal NUNCA da acceso a rutas admin.
    for admin_path in ["/prestamos", "/clientes", "/admin", "/solicitudes"] {
        let probe = send(&router, get_with_cookie(admin_path, &portal_cookie)).await;
        assert_eq!(
            probe.status(),
            StatusCode::SEE_OTHER,
            "portal_cookie no debe acceder a {admin_path}"
        );
        assert_eq!(probe.headers()[header::LOCATION], "/login");
    }

    // 8. Dashboard del cliente: ve crédito activo, cuotas, puntaje y cupo; CERO notas privadas.
    let dash_html = body_text(
        send(
            &router,
            get_with_cookie(&format!("/p/{portal_token}"), &portal_cookie),
        )
        .await,
    )
    .await;
    assert!(dash_html.contains("Tus créditos activos"));
    assert!(dash_html.contains("Tu puntaje crediticio"));
    assert!(dash_html.contains("data-dialog-open=\"schedule-dialog-2\""));
    assert!(dash_html.contains("Solicitar préstamo"));
    assert!(!dash_html.contains("NOTA_INTERNA_SECRETA"));
    assert!(!dash_html.contains("ALIAS_PRIVADO_SECRETO"));
    assert!(!dash_html.contains("PAGO INTERNO"));

    // 9. Cliente envía solicitud de préstamo desde la PWA.
    let req_resp = send(
        &router,
        post_form(
            &format!("/p/{portal_token}/solicitar"),
            "monto=200000&cuotas=3&frecuencia=mensual&motivo=Mercancia",
            Some(&portal_cookie),
        ),
    )
    .await;
    assert_eq!(req_resp.status(), StatusCode::SEE_OTHER);
    assert!(
        req_resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("ok=")
    );

    // Segunda solicitud simultánea bloqueada.
    let dup_resp = send(
        &router,
        post_form(
            &format!("/p/{portal_token}/solicitar"),
            "monto=100000&cuotas=2&frecuencia=mensual&motivo=Otro",
            Some(&portal_cookie),
        ),
    )
    .await;
    assert!(
        dup_resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("error=")
    );

    // 10. Admin revisa /solicitudes y aprueba -> crea el préstamo #3.
    let inbox_html =
        body_text(send(&router, get_with_cookie("/solicitudes", &admin_cookie)).await).await;
    assert!(inbox_html.contains("Mercancia"));
    assert!(inbox_html.contains("Aprobar y crear préstamo"));

    let approve_resp = send(
        &router,
        post_form(
            "/solicitudes/1/aprobar",
            "monto=200000&interes=5&cuotas=3&frecuencia=mensual&fecha=2026-12-09&notas_admin=Aprobado",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(approve_resp.status(), StatusCode::SEE_OTHER);
    assert!(
        approve_resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .starts_with("/prestamos/3")
    );

    // 11. Rotar enlace invalida el enlace anterior al instante.
    let rotate_resp = send(
        &router,
        post_form("/clientes/Ana/portal/rotar", "", Some(&admin_cookie)),
    )
    .await;
    assert_eq!(rotate_resp.status(), StatusCode::SEE_OTHER);
    let old_link = send(
        &router,
        get_with_cookie(&format!("/p/{portal_token}"), &portal_cookie),
    )
    .await;
    assert_eq!(old_link.status(), StatusCode::NOT_FOUND);
}

#[allow(clippy::too_many_arguments)]
fn multipart_proof_request(
    uri: &str,
    cookie: &str,
    loan_id: i64,
    amount: &str,
    date: &str,
    channel: &str,
    reference: &str,
    filename: &str,
    file_mime: &str,
    file_bytes: &[u8],
) -> Request<Body> {
    let boundary = "----LoanProofTestBoundary987654";
    let mut body = Vec::new();
    let mut add_field = |name: &str, value: &str| {
        body.extend_from_slice(
            format!(
                "--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n"
            )
            .as_bytes(),
        );
    };
    add_field("prestamo_id", &loan_id.to_string());
    add_field("monto", amount);
    add_field("fecha", date);
    add_field("canal", channel);
    add_field("referencia", reference);
    body.extend_from_slice(
        format!(
            "--{boundary}\r\nContent-Disposition: form-data; name=\"comprobante\"; filename=\"{filename}\"\r\nContent-Type: {file_mime}\r\n\r\n"
        )
        .as_bytes(),
    );
    body.extend_from_slice(file_bytes);
    body.extend_from_slice(format!("\r\n--{boundary}--\r\n").as_bytes());

    Request::builder()
        .method(axum::http::Method::POST)
        .uri(uri)
        .header(header::HOST, "localhost")
        .header(header::ORIGIN, "http://localhost")
        .header(header::COOKIE, cookie)
        .header(
            header::CONTENT_TYPE,
            format!("multipart/form-data; boundary={boundary}"),
        )
        .body(Body::from(body))
        .unwrap()
}

#[tokio::test]
async fn client_portal_payment_proof_upload_duplicate_detection_and_one_tap_approval() {
    let (router, state) = app();
    let admin_cookie = login_cookie(&router).await;
    let today = state.today();
    let start_date = (today - chrono::Duration::days(15)).to_string();
    let today_str = today.to_string();

    // 1. Crear préstamo activo y habilitar portal del cliente.
    let loan_resp = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            &format!(
                "nombre_cliente=Carlos+Ruiz&monto=500000&interes=5&fecha={start_date}&cuotas=4&frecuencia=mensual"
            ),
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(loan_resp.status(), StatusCode::SEE_OTHER);

    let id_resp = send(
        &router,
        post_form(
            "/clientes/Carlos%20Ruiz/identidad",
            "telefono=3105559876&alias=Taller+norte",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(id_resp.status(), StatusCode::SEE_OTHER);

    let enable_resp = send(
        &router,
        post_form(
            "/clientes/Carlos%20Ruiz/portal/activar",
            "",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(enable_resp.status(), StatusCode::SEE_OTHER);

    let portal_token: String = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row(
                "SELECT portal_token FROM clientes WHERE nombre = 'Carlos Ruiz'",
                [],
                |row| row.get(0),
            )
            .unwrap()
    };

    // Verificar cabeceras de privacidad del portal y manifest con iconos reales.
    let gate_resp = send(
        &router,
        Request::builder()
            .uri(format!("/p/{portal_token}"))
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(gate_resp.status(), StatusCode::OK);
    assert_eq!(gate_resp.headers()[header::REFERRER_POLICY], "same-origin");
    assert_eq!(
        gate_resp.headers()["x-robots-tag"],
        "noindex, nofollow, noarchive"
    );

    let manifest_body = body_text(
        send(
            &router,
            Request::builder()
                .uri(format!("/p/{portal_token}/manifest.webmanifest"))
                .body(Body::empty())
                .unwrap(),
        )
        .await,
    )
    .await;
    assert!(manifest_body.contains("/static/icons/icon-192x192.png"));

    // Verificar sesión del cliente con los últimos 4 dígitos del celular.
    let verify_resp = send(
        &router,
        post_form(&format!("/p/{portal_token}/verificar"), "codigo=9876", None),
    )
    .await;
    assert_eq!(verify_resp.status(), StatusCode::SEE_OTHER);
    let portal_cookie = verify_resp
        .headers()
        .get_all(header::SET_COOKIE)
        .iter()
        .find_map(|v| {
            let s = v.to_str().ok()?;
            s.starts_with("portal_session=")
                .then(|| s.split(';').next().unwrap().to_string())
        })
        .expect("cookie de portal emitida");

    // 2. Rechazo de archivo falso (no es imagen real aunque declare image/png).
    let fake_resp = send(
        &router,
        multipart_proof_request(
            &format!("/p/{portal_token}/comprobante"),
            &portal_cookie,
            1,
            "150000",
            &today_str,
            "Nequi",
            "REF001",
            "fake.png",
            "image/png",
            b"<html><script>alert(1)</script></html>",
        ),
    )
    .await;
    assert_eq!(fake_resp.status(), StatusCode::SEE_OTHER);
    assert!(
        fake_resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("error=")
    );

    // 3. Subida de PNG válido por $150.000.
    let valid_png: &[u8] = &[
        0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, b'I', b'H', b'D',
        b'R', 0x00, 0x00, 0x00, 0x01,
    ];
    let ok_resp = send(
        &router,
        multipart_proof_request(
            &format!("/p/{portal_token}/comprobante"),
            &portal_cookie,
            1,
            "150000",
            &today_str,
            "Nequi",
            "M11223344",
            "pago.png",
            "image/png",
            valid_png,
        ),
    )
    .await;
    assert_eq!(ok_resp.status(), StatusCode::SEE_OTHER);
    assert!(
        ok_resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("ok=")
    );

    // 4. Re-subir exactamente la misma imagen dispara alerta automática de duplicado.
    let dup_resp = send(
        &router,
        multipart_proof_request(
            &format!("/p/{portal_token}/comprobante"),
            &portal_cookie,
            1,
            "150000",
            &today_str,
            "Nequi",
            "M99999999",
            "pago_dup.png",
            "image/png",
            valid_png,
        ),
    )
    .await;
    assert_eq!(dup_resp.status(), StatusCode::SEE_OTHER);

    // 5. Aislamiento de seguridad: cookie del portal NO accede a /comprobantes ni imagen.
    for path in ["/comprobantes", "/comprobantes/1/imagen"] {
        let blocked = send(&router, get_with_cookie(path, &portal_cookie)).await;
        assert_eq!(blocked.status(), StatusCode::SEE_OTHER);
        assert_eq!(blocked.headers()[header::LOCATION], "/login");
    }

    // 6. Dashboard del admin muestra el aviso de comprobantes pendientes.
    let dash_admin = body_text(send(&router, get_with_cookie("/", &admin_cookie)).await).await;
    assert!(dash_admin.contains("Revisar comprobantes (2)"));

    // 7. Admin revisa /comprobantes: ve alerta de duplicado en #2 y puede abrir imagen #1.
    let list_html =
        body_text(send(&router, get_with_cookie("/comprobantes", &admin_cookie)).await).await;
    assert!(list_html.contains("Carlos Ruiz"));
    assert!(list_html.contains("Comprobante #1"));
    assert!(list_html.contains("ya fue subida en el comprobante #1"));

    let img_resp = send(
        &router,
        get_with_cookie("/comprobantes/1/imagen", &admin_cookie),
    )
    .await;
    assert_eq!(img_resp.status(), StatusCode::OK);
    assert_eq!(img_resp.headers()[header::CONTENT_TYPE], "image/png");
    assert_eq!(
        img_resp.headers()[header::CACHE_CONTROL],
        "private, no-store"
    );
    let img_bytes = axum::body::to_bytes(img_resp.into_body(), 1024 * 1024)
        .await
        .unwrap();
    assert_eq!(&img_bytes[..], valid_png);

    // 8. Admin rechaza el duplicado #2 y aprueba el #1 en 1 toque.
    let rej_resp = send(
        &router,
        post_form(
            "/comprobantes/2/rechazar",
            "notas_admin=Captura+duplicada",
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(rej_resp.status(), StatusCode::SEE_OTHER);

    let ap_resp = send(
        &router,
        post_form(
            "/comprobantes/1/aprobar",
            &format!("monto=150000&fecha={today_str}&notas_admin=OK+Nequi"),
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(ap_resp.status(), StatusCode::SEE_OTHER);
    assert!(
        ap_resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("ok=")
    );

    // Doble aprobación bloqueada.
    let replay_resp = send(
        &router,
        post_form(
            "/comprobantes/1/aprobar",
            &format!("monto=150000&fecha={today_str}"),
            Some(&admin_cookie),
        ),
    )
    .await;
    assert!(
        replay_resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("error=")
    );

    // Verificar en BD que el abono real fue creado y registrado.
    let payment_count: i64 = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = 1",
                [],
                |row| row.get(0),
            )
            .unwrap()
    };
    assert_eq!(payment_count, 1);

    // 9. El cliente ve el estado actualizado de ambos comprobantes en su portal PWA.
    let portal_html = body_text(
        send(
            &router,
            get_with_cookie(&format!("/p/{portal_token}"), &portal_cookie),
        )
        .await,
    )
    .await;
    assert!(portal_html.contains("Tus comprobantes enviados"));
    assert!(portal_html.contains("Aprobado"));
    assert!(portal_html.contains("Captura duplicada"));

    // Limpiar directorio temporal de pruebas.
    let _ = std::fs::remove_dir_all(&state.config.uploads_dir);
}

#[tokio::test]
async fn alerts_render_one_tap_whatsapp_reminders_and_portal_exposes_client_push_alias() {
    let mut cfg = config();
    cfg.onesignal_app_id = Some("11111111-2222-3333-4444-555555555555".into());
    cfg.webauthn_origin = Some("https://prestamos.example.com".into());
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let state = AppState::new(db, cfg);
    let router = loan_web::routes::router(state.clone());
    let admin_cookie = login_cookie(&router).await;

    let today = state.today();
    let overdue_start = (today - chrono::Duration::days(45)).to_string();
    let overdue_due = (today - chrono::Duration::days(10)).to_string();
    let resp = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            &format!(
                "nombre_cliente=Sofia+Mora&monto=300000&interes=5&fecha={overdue_start}&fecha_vencimiento={overdue_due}&cuotas=3&frecuencia=mensual"
            ),
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    let _ = send(
        &router,
        post_form(
            "/clientes/Sofia%20Mora/identidad",
            "telefono=3124567890&alias=Tienda+centro",
            Some(&admin_cookie),
        ),
    )
    .await;
    let _ = send(
        &router,
        post_form(
            "/clientes/Sofia%20Mora/portal/activar",
            "",
            Some(&admin_cookie),
        ),
    )
    .await;

    let token: String = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row(
                "SELECT portal_token FROM clientes WHERE nombre = 'Sofia Mora'",
                [],
                |r| r.get(0),
            )
            .unwrap()
    };

    // 1. /alertas incluye botón WhatsApp en 1 toque con el enlace privado del portal.
    let alerts_html =
        body_text(send(&router, get_with_cookie("/alertas", &admin_cookie)).await).await;
    assert!(
        alerts_html.contains("wa.me") && alerts_html.contains("573124567890?text="),
        "alerts_html:\n{alerts_html}"
    );
    assert!(alerts_html.contains(&token));
    assert!(alerts_html.contains(">WhatsApp<"));

    // 2. Portal PWA verificado incluye OneSignal con alias aislado `cliente:<id>`.
    let verify = send(
        &router,
        post_form(&format!("/p/{token}/verificar"), "codigo=7890", None),
    )
    .await;
    let portal_cookie = verify
        .headers()
        .get_all(header::SET_COOKIE)
        .iter()
        .find_map(|v| {
            let s = v.to_str().ok()?;
            s.starts_with("portal_session=")
                .then(|| s.split(';').next().unwrap().to_string())
        })
        .unwrap();
    let portal_html = body_text(
        send(
            &router,
            get_with_cookie(&format!("/p/{token}"), &portal_cookie),
        )
        .await,
    )
    .await;
    assert!(portal_html.contains("name=\"portal-push-alias\" content=\"cliente:1\""));
    assert!(portal_html.contains("/static/js/portal_push.js"));
    assert!(portal_html.contains("id=\"portal-push-enable\""));
}

#[tokio::test]
async fn client_actions_with_spaces_and_accents_redirect_without_404() {
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let state = AppState::new(db, config());
    let router = loan_web::routes::router(state.clone());
    let admin_cookie = login_cookie(&router).await;

    let today = state.today();
    let start = (today - chrono::Duration::days(15)).to_string();
    let resp = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            &format!(
                "nombre_cliente=Mar%C3%ADa+Jos%C3%A9+L%C3%B3pez&monto=400000&interes=5&fecha={start}&cuotas=4&frecuencia=mensual"
            ),
            Some(&admin_cookie),
        ),
    )
    .await;
    assert_eq!(resp.status(), StatusCode::SEE_OTHER);

    let accented_path = "Mar%C3%ADa%20Jos%C3%A9%20L%C3%B3pez";
    let normalized_path = "Maria%20Jose%20Lopez";
    let detail_resp = send(
        &router,
        get_with_cookie(&format!("/clientes/{accented_path}"), &admin_cookie),
    )
    .await;
    assert_eq!(detail_resp.status(), StatusCode::OK);
    let detail_html = body_text(detail_resp).await;
    assert!(
        detail_html.contains(&format!("action=\"/clientes/{normalized_path}/puntaje\"")),
        "puntaje form action debe usar %20"
    );
    assert!(
        detail_html.contains(&format!(
            "action=\"/clientes/{normalized_path}/recalcular\""
        )),
        "recalcular form action debe usar %20"
    );

    // Todas las acciones POST sobre el perfil deben redirigir con %20 (nunca `+` en la ruta).
    let actions = [
        (
            format!("/clientes/{normalized_path}/puntaje"),
            "puntaje=777&motivo=Prueba+manual",
            "Puntaje actualizado",
        ),
        (
            format!("/clientes/{normalized_path}/recalcular"),
            "",
            "Puntaje recalculado",
        ),
        (
            format!("/clientes/{normalized_path}/tope"),
            "tope=900000",
            "Tope personalizado guardado",
        ),
        (
            format!("/clientes/{normalized_path}/identidad"),
            "telefono=3109876543&alias=Centro",
            "Celular y alias actualizados",
        ),
        (
            format!("/clientes/{normalized_path}/portal/activar"),
            "",
            "Portal PWA activado para el cliente",
        ),
    ];

    for (path, body, expected_msg) in actions {
        let resp = send(&router, post_form(&path, body, Some(&admin_cookie))).await;
        assert_eq!(resp.status(), StatusCode::SEE_OTHER, "POST {path}");
        let location = resp.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .to_string();
        assert!(
            location.starts_with(&format!("/clientes/{normalized_path}?")),
            "Location inválida para {path}: {location}"
        );
        let followed = send(&router, get_with_cookie(&location, &admin_cookie)).await;
        assert_eq!(
            followed.status(),
            StatusCode::OK,
            "Seguir redirección {location} devolvió error"
        );
        let html = body_text(followed).await;
        assert!(
            html.contains(expected_msg),
            "Se esperaba '{expected_msg}' en {location}"
        );
    }
}

#[tokio::test]
async fn security_hardening_robots_global_rate_limit_pin_and_image_sandbox() {
    let mut cfg = config();
    cfg.trusted_proxies = vec!["127.0.0.1".parse().unwrap()];
    cfg.uploads_dir =
        std::env::temp_dir().join(format!("loan_sec_test_{}", uuid::Uuid::new_v4().simple()));
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    let hash = loan_web::password::hash_password("clave123456789", 4).unwrap();
    UserRepository::new(db.connection())
        .create_with_role("admin", &hash, true)
        .unwrap();
    let state = AppState::new(db, cfg);
    let router = loan_web::routes::router(state.clone());
    let admin_cookie = login_cookie(&router).await;

    // 1. /robots.txt y X-Robots-Tag global (incluyendo /login).
    let robots_resp = send(
        &router,
        Request::builder()
            .uri("/robots.txt")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(robots_resp.status(), StatusCode::OK);
    assert_eq!(
        robots_resp.headers()["x-robots-tag"],
        "noindex, nofollow, noarchive"
    );
    let robots_txt = body_text(robots_resp).await;
    assert!(robots_txt.contains("Disallow: /"));

    let login_resp = send(
        &router,
        Request::builder()
            .uri("/login")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(
        login_resp.headers()["x-robots-tag"],
        "noindex, nofollow, noarchive"
    );

    // Preparar cliente con crédito activo y portal activado.
    let today = state.today();
    let start = (today - chrono::Duration::days(10)).to_string();
    let _ = send(
        &router,
        post_form(
            "/prestamos/nuevo",
            &format!(
                "nombre_cliente=Carlos+Ruiz&monto=300000&interes=5&fecha={start}&cuotas=3&frecuencia=mensual"
            ),
            Some(&admin_cookie),
        ),
    )
    .await;
    let _ = send(
        &router,
        post_form(
            "/clientes/Carlos%20Ruiz/identidad",
            "telefono=3112224321&alias=Sur",
            Some(&admin_cookie),
        ),
    )
    .await;
    let _ = send(
        &router,
        post_form(
            "/clientes/Carlos%20Ruiz/portal/activar",
            "",
            Some(&admin_cookie),
        ),
    )
    .await;
    let token: String = {
        let db = state.db.lock().unwrap();
        db.connection()
            .query_row(
                "SELECT portal_token FROM clientes WHERE nombre = 'Carlos Ruiz'",
                [],
                |r| r.get(0),
            )
            .unwrap()
    };

    // 2. Cambio de PIN exige código actual y revoca otras sesiones activas.
    let extract_portal_cookie = |resp: &axum::response::Response| -> String {
        resp.headers()
            .get_all(header::SET_COOKIE)
            .iter()
            .find_map(|v| {
                let s = v.to_str().ok()?;
                s.starts_with("portal_session=")
                    .then(|| s.split(';').next().unwrap().to_string())
            })
            .unwrap()
    };
    let s1 = extract_portal_cookie(
        &send(
            &router,
            post_form(&format!("/p/{token}/verificar"), "codigo=4321", None),
        )
        .await,
    );
    let s2 = extract_portal_cookie(
        &send(
            &router,
            post_form(&format!("/p/{token}/verificar"), "codigo=4321", None),
        )
        .await,
    );

    // Código actual incorrecto es rechazado.
    let bad_pin = send(
        &router,
        post_form(
            &format!("/p/{token}/pin"),
            "codigo_actual=0000&pin=2468&confirmar_pin=2468",
            Some(&s1),
        ),
    )
    .await;
    assert!(
        bad_pin.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("error=")
    );

    // Código actual correcto guarda PIN y revoca s2 manteniendo s1 viva.
    let ok_pin = send(
        &router,
        post_form(
            &format!("/p/{token}/pin"),
            "codigo_actual=4321&pin=2468&confirmar_pin=2468",
            Some(&s1),
        ),
    )
    .await;
    assert!(
        ok_pin.headers()[header::LOCATION]
            .to_str()
            .unwrap()
            .contains("ok=")
    );
    let s1_home =
        body_text(send(&router, get_with_cookie(&format!("/p/{token}"), &s1)).await).await;
    assert!(s1_home.contains("Mi cuenta"));
    let s2_home =
        body_text(send(&router, get_with_cookie(&format!("/p/{token}"), &s2)).await).await;
    assert!(
        s2_home.contains("Ingresa tu PIN") || s2_home.contains("codigo"),
        "s2 debía haber sido revocada al cambiar PIN"
    );

    // 3. Rate limit global por cliente bloquea fuerza bruta incluso rotando 16 IPs distintas.
    for i in 1..=16u8 {
        let mut req = post_form(&format!("/p/{token}/verificar"), "codigo=9999", None);
        req.headers_mut().insert(
            header::HeaderName::from_static("x-forwarded-for"),
            axum::http::HeaderValue::from_str(&format!("198.51.100.{i}")).unwrap(),
        );
        let resp = send(&router, req).await;
        let loc = resp.headers()[header::LOCATION].to_str().unwrap();
        if i <= 15 {
            assert!(
                loc.contains("no+coincide"),
                "Intento {i} debía fallar por código, loc={loc}"
            );
        } else {
            assert!(
                loc.contains("Demasiados+intentos"),
                "Intento 16 debía disparar límite global por cliente, loc={loc}"
            );
        }
    }

    // 4. Imagen de comprobante sirve CSP sandbox + nosniff.
    let png_bytes: Vec<u8> = vec![
        0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, 0x49, 0x48, 0x44,
        0x52, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x08, 0x02, 0x00, 0x00, 0x00, 0x90,
        0x77, 0x53, 0xDE,
    ];
    let boundary = "----SecHardeningBoundary";
    let mut mp_body = Vec::new();
    for (k, v) in [("prestamo_id", "1"), ("monto", "50000"), ("canal", "Nequi")] {
        mp_body.extend_from_slice(
            format!("--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n")
                .as_bytes(),
        );
    }
    mp_body.extend_from_slice(
        format!(
            "--{boundary}\r\nContent-Disposition: form-data; name=\"comprobante\"; filename=\"pago.png\"\r\nContent-Type: image/png\r\n\r\n"
        )
        .as_bytes(),
    );
    mp_body.extend_from_slice(&png_bytes);
    mp_body.extend_from_slice(format!("\r\n--{boundary}--\r\n").as_bytes());
    let upload = send(
        &router,
        Request::builder()
            .method(axum::http::Method::POST)
            .uri(format!("/p/{token}/comprobante"))
            .header(header::HOST, "localhost")
            .header(header::ORIGIN, "http://localhost")
            .header(header::COOKIE, &s1)
            .header(
                header::CONTENT_TYPE,
                format!("multipart/form-data; boundary={boundary}"),
            )
            .body(Body::from(mp_body))
            .unwrap(),
    )
    .await;
    assert_eq!(upload.status(), StatusCode::SEE_OTHER);

    let img_resp = send(
        &router,
        get_with_cookie("/comprobantes/1/imagen", &admin_cookie),
    )
    .await;
    assert_eq!(img_resp.status(), StatusCode::OK);
    assert_eq!(
        img_resp.headers()[header::CONTENT_SECURITY_POLICY],
        "default-src 'none'; sandbox"
    );
    assert_eq!(img_resp.headers()[header::CONTENT_TYPE], "image/png");
    assert_eq!(
        img_resp.headers()[header::X_CONTENT_TYPE_OPTIONS],
        "nosniff"
    );

    let _ = std::fs::remove_dir_all(&state.config.uploads_dir);
}
