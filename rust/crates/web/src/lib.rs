//! Servidor web del sistema de préstamos (axum + Tokio + MiniJinja).

pub mod audit;
pub mod auth;
pub mod config;
pub mod error;
pub mod middleware;
pub mod passkey;
pub mod password;
pub mod routes;
pub mod state;
pub mod templates;
pub mod vision;

// El cifrado de secretos TOTP vive en `loan-app` para que también lo use el CLI
// (re-cifrado masivo); se reexporta para no cambiar las rutas internas.
pub use loan_app::two_factor;

use std::net::SocketAddr;

use loan_storage::db::Database;

use crate::config::WebConfig;
use crate::state::AppState;

/// Arranca el servidor HTTP leyendo la configuración del entorno.
pub async fn run() -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    let config = WebConfig::from_env()?;
    let mut db = Database::open(&config.database_path)?;
    let applied = db.migrate()?;
    if !applied.is_empty() {
        tracing::info!(count = applied.len(), "migraciones aplicadas");
    }
    // La señal se registra antes de escuchar: un SIGTERM justo tras abrir el
    // puerto debe apagarse ordenadamente en vez de matar el proceso.
    #[cfg(unix)]
    let mut terminate = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())?;
    let address: SocketAddr = config.bind_address.parse()?;
    let listener = tokio::net::TcpListener::bind(address).await?;
    let shutdown = async move {
        #[cfg(unix)]
        tokio::select! {
            _ = tokio::signal::ctrl_c() => {},
            _ = terminate.recv() => {},
        }
        #[cfg(not(unix))]
        {
            let _ = tokio::signal::ctrl_c().await;
        }
        tracing::info!("apagado ordenado solicitado");
    };
    serve(listener, AppState::new(db, config), shutdown).await
}

/// Sirve la aplicación sobre un listener ya abierto hasta que `shutdown`
/// termine. Separado de [`run`] para poder probarlo con un puerto efímero.
pub async fn serve(
    listener: tokio::net::TcpListener,
    state: AppState,
    shutdown: impl Future<Output = ()> + Send + 'static,
) -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    tracing::info!(address = %listener.local_addr()?, "servidor escuchando");
    let router = routes::router(state);
    axum::serve(
        listener,
        router.into_make_service_with_connect_info::<SocketAddr>(),
    )
    .with_graceful_shutdown(shutdown)
    .await?;
    Ok(())
}
