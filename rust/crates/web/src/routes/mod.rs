//! Rutas HTTP del servidor.

pub mod account_pages;
pub mod admin_pages;
pub mod api;
pub mod auth_routes;
pub mod cashflow_pages;
pub mod client_pages;
pub mod consolidation_pages;
pub mod dashboard;
pub mod dashboard_pages;
pub mod export_pages;
pub mod loan_pages;
pub mod passkey_pages;
pub mod portal_pages;
pub mod proof_pages;
pub mod pwa;
pub mod refinancing_pages;
pub mod report_pages;
pub mod risk_pages;

use axum::Router;
use axum::middleware;
use axum::routing::{get, post};
use tower_http::services::ServeDir;
use tower_http::trace::TraceLayer;

use crate::middleware::{check_origin, require_admin, require_auth, security_headers};
use crate::state::AppState;

/// Construye el router completo.
pub fn router(state: AppState) -> Router {
    let protected = Router::new()
        .route("/", get(dashboard::index))
        .route("/prestamos", get(loan_pages::list))
        .route(
            "/prestamos/nuevo",
            get(loan_pages::new_form).post(loan_pages::create),
        )
        .route(
            "/prestamos/simulador",
            get(loan_pages::simulator_form).post(loan_pages::simulate),
        )
        .route(
            "/prestamos/simulador/exportar-pdf",
            post(loan_pages::simulate_pdf),
        )
        .route("/prestamos/{id}", get(loan_pages::detail))
        .route(
            "/prestamos/{id}/editar",
            get(loan_pages::edit_form).post(loan_pages::update),
        )
        .route("/prestamos/{id}/eliminar", post(loan_pages::delete))
        .route("/prestamos/{id}/anular", post(loan_pages::annul))
        .route("/prestamos/{id}/condonar", post(loan_pages::condone))
        .route(
            "/prestamos/{id}/condonaciones/eliminar",
            post(loan_pages::reset_condonations),
        )
        .route(
            "/prestamos/{id}/abonos/{payment_id}/eliminar",
            post(loan_pages::revert_payment),
        )
        .route("/prestamos/{id}/abonos", post(loan_pages::preview_payment))
        .route(
            "/prestamos/{id}/abonos/confirmar",
            post(loan_pages::confirm_payment),
        )
        .route("/abonar", get(loan_pages::payment_landing))
        .route("/riesgo", get(risk_pages::panel))
        .route("/flujo_caja", get(cashflow_pages::index))
        .route("/flujo_caja/detallado", get(cashflow_pages::detailed))
        .route(
            "/flujo_caja/analizar_prestamo",
            get(cashflow_pages::analyze_form).post(cashflow_pages::analyze),
        )
        .route(
            "/flujo_caja/alertas",
            get(cashflow_pages::redirect_to_index),
        )
        .route("/flujo_caja/api/datos", get(cashflow_pages::api_data))
        .route("/flujo_caja/api/objetivo", get(cashflow_pages::api_target))
        .route(
            "/flujo_caja/movimiento",
            post(cashflow_pages::create_movement),
        )
        .route(
            "/flujo_caja/movimiento/{id}/eliminar",
            post(cashflow_pages::delete_movement),
        )
        .route(
            "/flujo_caja/alertas/{id}/leer",
            post(cashflow_pages::mark_alert),
        )
        .route(
            "/flujo_caja/configuracion",
            get(cashflow_pages::redirect_to_index).post(cashflow_pages::update_config),
        )
        .route("/clientes", get(client_pages::list))
        .route("/clientes/actualizar", post(client_pages::sync_all))
        .route(
            "/clientes/api/actualizar_puntajes",
            post(client_pages::api_update_scores),
        )
        .route("/clientes/api/lista", get(client_pages::api_list))
        .route(
            "/clientes/api/recomendaciones/{name}",
            get(client_pages::api_recommendations),
        )
        .route("/clientes/{name}", get(client_pages::detail))
        .route("/clientes/{name}/detalle", get(client_pages::analysis))
        .route(
            "/clientes/{name}/estado_cuenta",
            get(client_pages::statement),
        )
        .route("/clientes/{name}/puntaje", post(client_pages::update_score))
        .route(
            "/clientes/{name}/recalcular",
            post(client_pages::recalculate_score),
        )
        .route("/cuenta/2fa", get(account_pages::status))
        .route("/cuenta/huella", get(passkey_pages::manage))
        .route(
            "/cuenta/huella/iniciar",
            post(passkey_pages::register_start),
        )
        .route(
            "/cuenta/huella/completar",
            post(passkey_pages::register_complete),
        )
        .route("/cuenta/huella/{id}/eliminar", post(passkey_pages::delete))
        .route("/bloqueo", get(passkey_pages::lock_page))
        .route("/bloqueo/huella/iniciar", post(passkey_pages::unlock_start))
        .route(
            "/bloqueo/huella/completar",
            post(passkey_pages::unlock_complete),
        )
        .route("/bloqueo/password", post(passkey_pages::unlock_password))
        .route(
            "/cuenta/password",
            get(account_pages::password_form).post(account_pages::change_password),
        )
        .route("/cuenta/2fa/iniciar", post(account_pages::start_setup))
        .route("/cuenta/2fa/confirmar", post(account_pages::confirm_setup))
        .route("/cuenta/2fa/desactivar", post(account_pages::disable))
        .route(
            "/cuenta/2fa/codigos/regenerar",
            post(account_pages::regenerate_backup_codes),
        )
        .route("/consolidacion", get(consolidation_pages::index))
        .route(
            "/consolidacion/simular",
            post(consolidation_pages::simulate),
        )
        .route(
            "/consolidacion/ejecutar",
            post(consolidation_pages::execute),
        )
        .route(
            "/consolidacion/propuesta.pdf",
            post(consolidation_pages::proposal_pdf),
        )
        .route(
            "/consolidacion/historial",
            get(consolidation_pages::history),
        )
        .route(
            "/consolidacion/detalle/{id}",
            get(consolidation_pages::detail),
        )
        .route(
            "/consolidacion/detalle/{id}/exportar",
            get(consolidation_pages::export_detail),
        )
        .route(
            "/consolidacion/deshacer/{id}",
            post(consolidation_pages::undo),
        )
        .route("/refinanciamiento", get(refinancing_pages::index))
        .route(
            "/refinanciamiento/simular",
            post(refinancing_pages::simulate),
        )
        .route(
            "/refinanciamiento/ejecutar",
            post(refinancing_pages::execute),
        )
        .route(
            "/refinanciamiento/propuesta.pdf",
            post(refinancing_pages::proposal_pdf),
        )
        .route(
            "/refinanciamiento/historial",
            get(refinancing_pages::history),
        )
        .route(
            "/refinanciamiento/deshacer/{id}",
            post(refinancing_pages::undo),
        )
        .route(
            "/refinanciamiento/detalle/{id}",
            get(refinancing_pages::detail),
        )
        .route(
            "/refinanciamiento/detalle/{id}/exportar",
            get(refinancing_pages::export_detail),
        )
        .route("/calendario", get(dashboard_pages::calendar))
        .route("/alertas", get(dashboard_pages::alerts))
        .route("/solicitudes", get(portal_pages::requests_list))
        .route("/comprobantes", get(proof_pages::admin_list))
        .route("/comprobantes/{id}/imagen", get(proof_pages::serve_image))
        .route("/buscar", get(dashboard_pages::search))
        .route("/api/search", get(dashboard_pages::search_api))
        .route("/htmx/search", get(dashboard_pages::htmx_search))
        .route("/htmx/kpis", get(dashboard_pages::htmx_kpis))
        .route("/api/dashboard-stats", get(api::dashboard_stats))
        .route("/api/cliente/{nombre}/tendencias", get(api::client_trends))
        .route("/offline/loans", get(api::offline_loans))
        .route("/offline/clients", get(api::offline_clients))
        .route("/offline/sync-status", get(api::offline_sync_status))
        .route("/offline/sync/loan", post(api::offline_sync_loan))
        .route("/offline/sync/payment", post(api::offline_sync_payment))
        .route("/prestamos/{id}/estado.pdf", get(report_pages::statement))
        .route(
            "/prestamos/{id}/comprobante.pdf",
            get(report_pages::receipt),
        )
        .route("/exportar/cartera.pdf", get(report_pages::portfolio))
        .route(
            "/exportar/informe-ejecutivo.pdf",
            get(export_pages::executive_report),
        )
        .route(
            "/exportar/informe-economico.pdf",
            get(export_pages::economic_report),
        )
        .route(
            "/exportar/actividad.pdf",
            get(export_pages::activity_report),
        )
        .route("/exportar/riesgo.pdf", get(export_pages::risk_report))
        .route("/calendario.pdf", get(export_pages::calendar_report))
        .route(
            "/clientes/{name}/estado.pdf",
            get(report_pages::client_report),
        )
        .route_layer(middleware::from_fn_with_state(state.clone(), require_auth));

    // Administración: sesión + rol de administrador verificado en BD.
    let admin = Router::new()
        .route("/admin", get(admin_pages::overview))
        .route("/admin/usuarios", get(admin_pages::users))
        .route("/admin/usuarios/nuevo", post(admin_pages::create_user))
        .route(
            "/admin/usuarios/{id}/estado",
            post(admin_pages::toggle_active),
        )
        .route("/admin/usuarios/{id}/rol", post(admin_pages::toggle_admin))
        .route("/admin/sesiones", get(admin_pages::sessions))
        .route(
            "/admin/sesiones/{id}/cerrar",
            post(admin_pages::revoke_session),
        )
        .route(
            "/admin/sesiones/cerrar-todas",
            post(admin_pages::revoke_all_sessions),
        )
        .route("/admin/sistema", get(admin_pages::system_info))
        .route(
            "/admin/clientes/{name}/informe.pdf",
            get(report_pages::client_report_internal),
        )
        .route("/admin/auditoria", get(admin_pages::audit))
        .route("/admin/auditoria/limpiar", post(admin_pages::audit_cleanup))
        .route(
            "/admin/auditoria/exportar.csv",
            get(admin_pages::audit_export),
        )
        .route("/admin/backups", get(admin_pages::backups))
        .route("/riesgo/politica", post(risk_pages::save_policy))
        .route("/riesgo/recalcular", post(risk_pages::recalculate_all))
        .route("/clientes/{name}/tope", post(client_pages::update_cap))
        .route(
            "/clientes/{name}/identidad",
            post(portal_pages::update_identity),
        )
        .route(
            "/clientes/{name}/portal/activar",
            post(portal_pages::enable_portal),
        )
        .route(
            "/clientes/{name}/portal/rotar",
            post(portal_pages::rotate_portal),
        )
        .route(
            "/clientes/{name}/portal/desactivar",
            post(portal_pages::disable_portal),
        )
        .route(
            "/clientes/{name}/portal/reset-pin",
            post(portal_pages::reset_portal_pin),
        )
        .route(
            "/solicitudes/{id}/aprobar",
            post(portal_pages::approve_request),
        )
        .route(
            "/solicitudes/{id}/rechazar",
            post(portal_pages::reject_request),
        )
        .route("/comprobantes/{id}/aprobar", post(proof_pages::approve))
        .route("/comprobantes/{id}/rechazar", post(proof_pages::reject))
        .route("/comprobantes/{id}/analizar", post(proof_pages::reanalyze))
        .route("/admin/backups/crear", post(admin_pages::create_backup))
        .route(
            "/admin/backups/{filename}/verificar",
            post(admin_pages::verify_backup),
        )
        .route(
            "/admin/backups/{filename}/eliminar",
            post(admin_pages::delete_backup),
        )
        .route(
            "/admin/backups/{filename}/descargar",
            get(admin_pages::download_backup),
        )
        .route_layer(middleware::from_fn(require_admin))
        .route_layer(middleware::from_fn_with_state(state.clone(), require_auth));

    Router::new()
        .merge(protected)
        .merge(admin)
        .route(
            "/login",
            get(auth_routes::login_form).post(auth_routes::login_submit),
        )
        .route(
            "/login/2fa",
            get(auth_routes::two_factor_form).post(auth_routes::two_factor_submit),
        )
        .route("/login/huella/iniciar", post(passkey_pages::login_start))
        .route(
            "/login/huella/completar",
            post(passkey_pages::login_complete),
        )
        .route("/logout", post(auth_routes::logout))
        .route("/api/ping", get(api::ping))
        // Portal PWA aislado para clientes (sin sesión ni rutas administrativas).
        .route("/p/{token}", get(portal_pages::portal_home))
        .route(
            "/p/{token}/manifest.webmanifest",
            get(portal_pages::manifest),
        )
        .route("/p/{token}/verificar", post(portal_pages::portal_verify))
        .route(
            "/p/{token}/solicitar",
            post(portal_pages::portal_request_loan),
        )
        .route(
            "/p/{token}/comprobante",
            post(proof_pages::portal_upload_proof)
                .layer(axum::extract::DefaultBodyLimit::max(6 * 1024 * 1024)),
        )
        .route("/p/{token}/pin", post(portal_pages::portal_set_pin))
        .route("/p/{token}/salir", post(portal_pages::portal_logout))
        .merge(pwa::routes())
        .nest_service(
            "/static",
            tower::ServiceBuilder::new()
                .layer(tower_http::set_header::SetResponseHeaderLayer::overriding(
                    axum::http::header::CACHE_CONTROL,
                    // Revalidación obligatoria: tras un despliegue, la
                    // siguiente recarga ve el CSS/JS nuevos (304 si no
                    // cambian). El service worker cubre el uso offline.
                    axum::http::HeaderValue::from_static("no-cache"),
                ))
                .service(ServeDir::new(state.config.static_dir.clone())),
        )
        .fallback(not_found)
        .layer(middleware::from_fn_with_state(
            state.clone(),
            security_headers,
        ))
        .layer(middleware::from_fn(check_origin))
        .layer(TraceLayer::new_for_http())
        .with_state(state)
}

async fn not_found() -> axum::response::Response {
    use axum::response::IntoResponse;
    crate::error::WebError::NotFound.into_response()
}
