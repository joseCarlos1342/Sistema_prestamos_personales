//! Panel de administración: resumen, usuarios, sesiones activas y auditoría.
//!
//! Todas las rutas exigen sesión y rol de administrador verificado en BD
//! (`require_admin`). Los tokens de sesión nunca se renderizan (SEC-15).

use axum::Extension;
use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Form, Path, Query, State};
use axum::http::{HeaderMap, StatusCode, header};
use axum::response::{Html, IntoResponse, Redirect, Response};
use loan_storage::loan_repo::LoanRepository;
use loan_storage::user_repo::UserRepository;
use serde::Deserialize;
use serde_json::json;

use crate::auth::CurrentUser;
use crate::error::WebError;
use crate::state::{AppState, with_db};
use crate::templates::render;

/// Query de auditoría.
#[derive(Debug, Default, Deserialize)]
pub struct AuditQuery {
    pub accion: Option<String>,
    pub ok: Option<String>,
    pub error: Option<String>,
}

/// Query con mensajes de resultado.
#[derive(Debug, Default, Deserialize)]
pub struct UsersQuery {
    pub ok: Option<String>,
    pub error: Option<String>,
}

/// Formulario de creación de usuario.
#[derive(Debug, Deserialize)]
pub struct NewUserForm {
    pub username: String,
    pub password: String,
    #[serde(default)]
    pub admin: Option<String>,
}

/// GET /admin
pub async fn overview(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    let now = state.now();
    let data = with_db(&state, move |db| {
        let loans = LoanRepository::new(db.connection()).count(&Default::default())?;
        let clients: i64 =
            db.connection()
                .query_row("SELECT COUNT(*) FROM clientes", [], |row| row.get(0))?;
        let users = UserRepository::new(db.connection()).count()?;
        let sessions = UserRepository::new(db.connection())
            .list_active_sessions(now)?
            .len();
        let logs: i64 = db
            .connection()
            .query_row("SELECT COUNT(*) FROM logs", [], |row| row.get(0))?;
        Ok(json!({
            "loans": loans,
            "clients": clients,
            "users": users,
            "sessions": sessions,
            "logs": logs,
        }))
    })
    .await?;
    render(
        &state.templates,
        "admin/overview.html",
        json!({
            "current": "/admin",
            "is_admin": true,
            "username": user.username,
            "loans": data["loans"],
            "clients": data["clients"],
            "users": data["users"],
            "sessions": data["sessions"],
            "logs": data["logs"],
        }),
    )
}

/// GET /admin/usuarios
pub async fn users(
    State(state): State<AppState>,
    Query(query): Query<UsersQuery>,
) -> Result<Html<String>, WebError> {
    let users = with_db(&state, |db| {
        Ok(UserRepository::new(db.connection()).admin_list()?)
    })
    .await?;
    let items: Vec<_> = users
        .iter()
        .map(|user| {
            json!({
                "id": user.id,
                "username": user.username,
                "is_active": user.is_active,
                "totp_enabled": user.totp_enabled,
                "is_admin": user.is_admin,
                "last_login": user.last_login,
            })
        })
        .collect();
    render(
        &state.templates,
        "admin/users.html",
        json!({
            "current": "/admin",
            "is_admin": true,
            "users": items,
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

fn users_back(success: bool, message: &str) -> Response {
    let key = if success { "ok" } else { "error" };
    Redirect::to(&format!(
        "/admin/usuarios?{key}={}",
        crate::routes::loan_pages::encode_query_public(message)
    ))
    .into_response()
}

/// POST /admin/usuarios/nuevo
pub async fn create_user(
    State(state): State<AppState>,
    Extension(current): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Form(form): Form<NewUserForm>,
) -> Result<Response, WebError> {
    let username = form.username;
    let password = form.password;
    let admin = form.admin.is_some();
    let cost = state.config.bcrypt_cost;
    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    // Validación y bcrypt FUERA del lock de la conexión (REV-M14).
    let username = match loan_domain::validators::validate_username(&username) {
        Ok(username) => username,
        Err(error) => return Ok(users_back(false, &error.to_string())),
    };
    let password = match loan_domain::validators::validate_password(&password) {
        Ok(password) => password,
        Err(error) => return Ok(users_back(false, &error.to_string())),
    };
    let hash = match crate::password::hash_password(&password, cost) {
        Ok(hash) => hash,
        Err(error) => {
            let error = WebError::Internal(format!("bcrypt: {error}"));
            return Ok(users_back(false, &error.user_message()));
        }
    };
    let result = with_db(&state, move |db| {
        let repo = UserRepository::new(db.connection());
        if repo.get_by_username(&username)?.is_some() {
            return Err(
                loan_app::AppError::Business(format!("el usuario '{username}' ya existe")).into(),
            );
        }
        let id = repo.create_with_role(&username, &hash, admin)?;
        crate::audit::record(
            db.connection(),
            crate::audit::actions::ADMIN_USER_CREATED,
            Some(current.user_id),
            &ip,
            "",
            true,
            &format!("usuario {username} creado (id {id}, admin: {admin})"),
            now,
        );
        Ok(())
    })
    .await;
    Ok(match result {
        Ok(()) => users_back(true, "Usuario creado"),
        Err(error) => users_back(false, &error.user_message()),
    })
}

/// POST /admin/usuarios/{id}/estado
pub async fn toggle_active(
    State(state): State<AppState>,
    Extension(admin): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(id): Path<i64>,
) -> Result<Response, WebError> {
    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let result = with_db(&state, move |db| {
        let repo = UserRepository::new(db.connection());
        let users = repo.admin_list()?;
        let Some(target) = users.iter().find(|user| user.id == id) else {
            return Err(loan_app::AppError::NotFound("usuario").into());
        };
        let activate = !target.is_active;
        if !activate && target.is_admin && repo.count_active_admins()? <= 1 {
            return Err(loan_app::AppError::Business(
                "No se puede desactivar el último administrador".into(),
            )
            .into());
        }
        repo.set_active(id, activate)?;
        if !activate {
            // Sesiones revocadas al desactivar (SEC-09).
            repo.revoke_user_sessions(id, None)?;
        }
        crate::audit::record(
            db.connection(),
            if activate {
                crate::audit::actions::ADMIN_USER_ACTIVATED
            } else {
                crate::audit::actions::ADMIN_USER_DEACTIVATED
            },
            Some(admin.user_id),
            &ip,
            "",
            true,
            &format!("usuario {} (id {id})", target.username),
            now,
        );
        Ok(activate)
    })
    .await;
    Ok(match result {
        Ok(true) => users_back(true, "Usuario activado"),
        Ok(false) => {
            if id == admin.user_id {
                Redirect::to("/login").into_response()
            } else {
                users_back(true, "Usuario desactivado")
            }
        }
        Err(error) => users_back(false, &error.user_message()),
    })
}

/// POST /admin/usuarios/{id}/rol
pub async fn toggle_admin(
    State(state): State<AppState>,
    Extension(admin): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(id): Path<i64>,
) -> Result<Response, WebError> {
    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    let result = with_db(&state, move |db| {
        let repo = UserRepository::new(db.connection());
        let users = repo.admin_list()?;
        let Some(target) = users.iter().find(|user| user.id == id) else {
            return Err(loan_app::AppError::NotFound("usuario").into());
        };
        let promote = !target.is_admin;
        if !promote && target.is_admin && repo.count_active_admins()? <= 1 {
            return Err(loan_app::AppError::Business(
                "No se puede retirar el rol al último administrador".into(),
            )
            .into());
        }
        repo.set_admin(id, promote)?;
        // Un cambio de privilegios invalida las sesiones del afectado: el rol
        // se relee de la BD, pero rotar el token evita reutilizar una sesión
        // emitida con otro nivel de privilegio (SEC-12).
        repo.revoke_user_sessions(id, None)?;
        crate::audit::record(
            db.connection(),
            if promote {
                crate::audit::actions::ADMIN_ROLE_GRANTED
            } else {
                crate::audit::actions::ADMIN_ROLE_REVOKED
            },
            Some(admin.user_id),
            &ip,
            "",
            true,
            &format!("usuario {} (id {id})", target.username),
            now,
        );
        Ok(promote)
    })
    .await;
    Ok(match result {
        Ok(true) => users_back(true, "Rol de administrador concedido"),
        Ok(false) => users_back(true, "Rol de administrador retirado"),
        Err(error) => users_back(false, &error.user_message()),
    })
}

/// GET /admin/sesiones
pub async fn sessions(State(state): State<AppState>) -> Result<Html<String>, WebError> {
    let now = state.now();
    let sessions = with_db(&state, move |db| {
        Ok(UserRepository::new(db.connection()).list_active_sessions(now)?)
    })
    .await?;
    let items: Vec<_> = sessions
        .iter()
        .map(|session| {
            json!({
                "id": session.id,
                "user_id": session.user_id,
                "last_seen": session.last_seen,
                "expires_at": session.expires_at,
                "ip_address": session.ip_address,
                "user_agent": session.user_agent,
                "remember": session.remember_me,
            })
        })
        .collect();
    render(
        &state.templates,
        "admin/sessions.html",
        json!({ "current": "/admin", "is_admin": true, "sessions": items }),
    )
}

/// POST /admin/sesiones/cerrar-todas (las demás sesiones del sistema).
pub async fn revoke_all_sessions(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    let keep = user.session_id;
    let revoked = with_db(&state, move |db| {
        Ok(UserRepository::new(db.connection()).revoke_sessions_except(None, keep)?)
    })
    .await?;
    Ok(Redirect::to(&format!(
        "/admin/sesiones?ok={}",
        crate::routes::loan_pages::encode_query_public(&format!(
            "Se cerraron {revoked} sesiones remotas"
        ))
    ))
    .into_response())
}

/// GET /admin/sistema
pub async fn system_info(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Html<String>, WebError> {
    let started = state.started_at;
    let uptime = state.now() - started;
    let database_path = state.config.database_path.clone();
    let environment = state.config.environment;
    let data = with_db(&state, move |db| {
        let version: i64 = db
            .connection()
            .query_row("PRAGMA user_version", [], |row| row.get(0))?;
        let migrations: i64 =
            db.connection()
                .query_row("SELECT COUNT(*) FROM _rust_migrations", [], |row| {
                    row.get(0)
                })?;
        let size = std::fs::metadata(&database_path)
            .map(|meta| meta.len())
            .unwrap_or(0);
        let wal = std::fs::metadata(database_path.with_file_name(format!(
            "{}-wal",
            database_path
                .file_name()
                .map(|name| name.to_string_lossy().to_string())
                .unwrap_or_default()
        )))
        .map(|meta| meta.len())
        .unwrap_or(0);
        let memory_kb = std::fs::read_to_string("/proc/self/status")
            .ok()
            .and_then(|status| {
                status
                    .lines()
                    .find(|line| line.starts_with("VmRSS:"))
                    .and_then(|line| line.split_whitespace().nth(1))
                    .and_then(|value| value.parse::<u64>().ok())
            });
        let foreign_keys = db.foreign_key_violations()?.len();
        let integrity = db.integrity_check()?;
        Ok(json!({
            "version": env!("CARGO_PKG_VERSION"),
            "runtime": format!("Rust {}", std::env::consts::ARCH),
            "os": format!("{} {}", std::env::consts::OS, std::env::consts::FAMILY),
            "environment": match environment {
                crate::config::Environment::Production => "production",
                crate::config::Environment::Development => "development",
            },
            "database_path": database_path.to_string_lossy(),
            "database_size": size,
            "wal_size": wal,
            "schema_version": version,
            "migrations": migrations,
            "integrity": integrity,
            "foreign_key_violations": foreign_keys,
            "memory_kb": memory_kb,
            "started_at": started.format("%Y-%m-%d %H:%M:%S").to_string(),
            "uptime_minutes": uptime.num_minutes(),
        }))
    })
    .await?;
    render(
        &state.templates,
        "admin/system.html",
        json!({ "current": "/admin", "is_admin": user.is_admin, "info": data }),
    )
}

/// POST /admin/sesiones/{id}/cerrar
pub async fn revoke_session(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(session_id): Path<i64>,
) -> Result<Response, WebError> {
    let now = state.now();
    let ip = crate::middleware::client_ip(address.ip(), &headers, &state.config.trusted_proxies);
    with_db(&state, move |db| {
        UserRepository::new(db.connection()).revoke_session(session_id)?;
        crate::audit::record(
            db.connection(),
            crate::audit::actions::ADMIN_SESSION_REVOKED,
            Some(user.user_id),
            &ip,
            "",
            true,
            &format!("sesión {session_id} revocada"),
            now,
        );
        Ok(())
    })
    .await?;
    // Si se cerró la propia sesión, volver al login.
    if session_id == user.session_id {
        return Ok(Redirect::to("/login").into_response());
    }
    Ok(Redirect::to("/admin/sesiones").into_response())
}

/// GET /admin/auditoria
pub async fn audit(
    State(state): State<AppState>,
    Query(query): Query<AuditQuery>,
) -> Result<Html<String>, WebError> {
    let action = query.accion.filter(|value| !value.trim().is_empty());
    let action_for_db = action.clone();
    let entries = with_db(&state, move |db| {
        Ok(loan_storage::log_repo::LogRepository::new(db.connection())
            .recent(200, action_for_db.as_deref())?)
    })
    .await?;
    let items: Vec<_> = entries
        .iter()
        .map(|entry| {
            json!({
                "id": entry.id,
                "date": entry.date,
                "action": entry.action,
                "detail": entry.detail,
                "data": entry.data_json,
            })
        })
        .collect();
    let accion_text = action.unwrap_or_default();
    render(
        &state.templates,
        "admin/audit.html",
        json!({
            "current": "/admin",
            "is_admin": true,
            "entries": items,
            "accion": accion_text,
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// POST /admin/auditoria/limpiar
///
/// Elimina eventos de auditoría de más de 90 días (misma retención que el
/// mantenimiento diario). Equivalente a `/admin/security/audit/cleanup`.
pub async fn audit_cleanup(State(state): State<AppState>) -> Result<Response, WebError> {
    let today = state.today();
    let deleted = with_db(&state, move |db| {
        let logs =
            loan_storage::log_repo::LogRepository::new(db.connection()).cleanup_old(90, today)?;
        let security = loan_storage::user_repo::UserRepository::new(db.connection())
            .cleanup_security_logs(90, today)?;
        Ok(logs + security)
    })
    .await?;
    Ok(Redirect::to(&format!(
        "/admin/auditoria?ok={}",
        crate::routes::loan_pages::encode_query_public(&format!("Eventos eliminados: {deleted}"))
    ))
    .into_response())
}

/// Mensajes de la UI de backups.
#[derive(Debug, Default, Deserialize)]
pub struct BackupQuery {
    pub ok: Option<String>,
    pub error: Option<String>,
}

/// Ejecuta una operación de backup (I/O de disco y SQLite) fuera del runtime.
async fn run_backup<T, F>(state: &AppState, operation: F) -> Result<T, WebError>
where
    T: Send + 'static,
    F: FnOnce(&loan_backup::BackupManager) -> Result<T, loan_backup::BackupError> + Send + 'static,
{
    let database_path = state.config.database_path.clone();
    let backup_dir = state.config.backup_dir.clone();
    let secret_key = state.config.secret_key.clone();
    let backup_key = state.config.backup_key.clone();
    tokio::task::spawn_blocking(move || {
        let manager = loan_backup::BackupManager::new(
            database_path,
            backup_dir,
            Some(&secret_key),
            backup_key.as_deref(),
        )?;
        operation(&manager)
    })
    .await
    .map_err(|_| WebError::Internal("la tarea de backup falló".into()))?
    .map_err(|error| WebError::Internal(format!("backup: {error}")))
}

fn backups_back(success: bool, message: &str) -> Response {
    let key = if success { "ok" } else { "error" };
    Redirect::to(&format!(
        "/admin/backups?{key}={}",
        crate::routes::loan_pages::encode_query_public(message)
    ))
    .into_response()
}

/// GET /admin/backups
pub async fn backups(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Query(query): Query<BackupQuery>,
) -> Result<Html<String>, WebError> {
    let entries = run_backup(&state, |manager| manager.list()).await?;
    let items: Vec<_> = entries
        .iter()
        .map(|entry| {
            json!({
                "filename": entry.filename,
                "size": entry.size_bytes,
                "date": entry.created_at.format("%Y-%m-%d %H:%M").to_string(),
                "records": entry.metadata.as_ref().map(|meta| meta.record_count),
            })
        })
        .collect();
    render(
        &state.templates,
        "admin/backups.html",
        json!({
            "current": "/admin",
            "is_admin": user.is_admin,
            "entries": items,
            "dir": state.config.backup_dir.to_string_lossy(),
            "ok": query.ok,
            "error": query.error,
        }),
    )
}

/// POST /admin/backups/crear
pub async fn create_backup(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
) -> Result<Response, WebError> {
    match run_backup(&state, |manager| manager.create(true, 6)).await {
        Ok(created) => {
            let filename = created.filename.clone();
            let username = user.username.clone();
            let _ = with_db(&state, move |db| {
                let audit = json!({ "archivo": filename, "actor": username }).to_string();
                let _ = loan_storage::log_repo::LogRepository::new(db.connection()).append(
                    "BACKUP",
                    &format!("Backup manual creado por {username}: {filename}"),
                    Some(&audit),
                );
                Ok(())
            })
            .await;
            Ok(backups_back(
                true,
                &format!("Backup creado: {}", created.filename),
            ))
        }
        Err(error) => Ok(backups_back(false, &error.user_message())),
    }
}

/// POST /admin/backups/{filename}/verificar
pub async fn verify_backup(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(filename): Path<String>,
) -> Result<Response, WebError> {
    let name = filename.clone();
    match run_backup(&state, move |manager| manager.verify(&name)).await {
        Ok(outcome) => Ok(backups_back(
            true,
            &format!("Backup válido: {} registros", outcome.record_count),
        )),
        Err(error) => Ok(backups_back(false, &error.user_message())),
    }
}

/// POST /admin/backups/{filename}/eliminar
pub async fn delete_backup(
    State(state): State<AppState>,
    Extension(user): Extension<CurrentUser>,
    Path(filename): Path<String>,
) -> Result<Response, WebError> {
    let name = filename.clone();
    match run_backup(&state, move |manager| manager.delete(&name)).await {
        Ok(()) => {
            let logged_name = filename.clone();
            let username = user.username.clone();
            let _ = with_db(&state, move |db| {
                let audit = json!({ "archivo": logged_name, "actor": username }).to_string();
                let _ = loan_storage::log_repo::LogRepository::new(db.connection()).append(
                    "BACKUP_ELIMINADO",
                    &format!("Backup eliminado por {username}: {logged_name}"),
                    Some(&audit),
                );
                Ok(())
            })
            .await;
            Ok(backups_back(true, &format!("Backup eliminado: {filename}")))
        }
        Err(error) => Ok(backups_back(false, &error.user_message())),
    }
}

/// GET /admin/backups/{filename}/descargar
pub async fn download_backup(
    State(state): State<AppState>,
    Extension(_user): Extension<CurrentUser>,
    Path(filename): Path<String>,
) -> Result<Response, WebError> {
    // SEC (PAS-02): el nombre debe ser un nombre simple (sin separadores) y el
    // archivo debe ser regular: no se siguen symlinks ni se sale del
    // directorio de backups.
    let simple = std::path::Path::new(&filename)
        .file_name()
        .and_then(|value| value.to_str())
        .is_some_and(|value| value == filename);
    if !simple || !loan_backup::is_valid_backup_name(&filename) {
        return Err(WebError::NotFound);
    }
    let directory = tokio::fs::canonicalize(&state.config.backup_dir)
        .await
        .map_err(|_| WebError::NotFound)?;
    let path = directory.join(&filename);
    let metadata = tokio::fs::symlink_metadata(&path)
        .await
        .map_err(|_| WebError::NotFound)?;
    if !metadata.file_type().is_file() {
        return Err(WebError::NotFound);
    }
    let bytes = tokio::fs::read(&path)
        .await
        .map_err(|_| WebError::NotFound)?;
    Ok((
        StatusCode::OK,
        [
            (header::CONTENT_TYPE, "application/octet-stream".to_string()),
            (
                header::CONTENT_DISPOSITION,
                format!("attachment; filename=\"{filename}\""),
            ),
        ],
        bytes,
    )
        .into_response())
}

/// GET /admin/auditoria/exportar.csv
pub async fn audit_export(
    State(state): State<AppState>,
    Query(query): Query<AuditQuery>,
) -> Result<Response, WebError> {
    let action = query.accion.filter(|value| !value.trim().is_empty());
    let entries = with_db(&state, move |db| {
        Ok(loan_storage::log_repo::LogRepository::new(db.connection())
            .recent(5000, action.as_deref())?)
    })
    .await?;
    let mut csv = String::from("id,fecha,accion,detalle,datos_json\n");
    for entry in entries {
        csv.push_str(&format!(
            "{},{},{},{},{}\n",
            entry.id,
            csv_field(&entry.date),
            csv_field(&entry.action),
            csv_field(&entry.detail),
            csv_field(entry.data_json.as_deref().unwrap_or("")),
        ));
    }
    Ok((
        StatusCode::OK,
        [
            (header::CONTENT_TYPE, "text/csv; charset=utf-8".to_string()),
            (
                header::CONTENT_DISPOSITION,
                "attachment; filename=\"auditoria.csv\"".to_string(),
            ),
        ],
        csv,
    )
        .into_response())
}

/// Escapa un campo CSV y neutraliza fórmulas (=, +, -, @) al inicio.
fn csv_field(value: &str) -> String {
    // Neutraliza fórmulas de hoja de cálculo, también tras tabulador o CR
    // (Excel los ignora al inicio de celda).
    let trimmed = value.trim_start_matches(['\t', '\r']);
    let guarded = if trimmed.starts_with(['=', '+', '-', '@']) {
        format!("'{value}")
    } else {
        value.to_string()
    };
    format!("\"{}\"", guarded.replace('"', "\"\""))
}
