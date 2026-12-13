//! Cliente de Dropbox con OAuth refresh token (equivalente al script
//! histórico `backup_to_dropbox.py`).
//!
//! Las URLs base son configurables por entorno para poder probar contra un
//! servidor local: `DROPBOX_API_BASE`, `DROPBOX_CONTENT_BASE`.

use std::path::Path;

use chrono::{DateTime, NaiveDateTime, Utc};
use serde::Deserialize;
use serde_json::json;

use crate::error::CliError;

pub const DEFAULT_API_BASE: &str = "https://api.dropboxapi.com";
pub const DEFAULT_CONTENT_BASE: &str = "https://content.dropboxapi.com";
/// Carpeta remota por defecto en Dropbox para copias cifradas de Rust
/// (separada de `/backups` heredada de Python para no mezclar formatos).
pub const DEFAULT_BACKUP_FOLDER: &str = "/backups/rust";

/// Normaliza una ruta de carpeta de Dropbox (`""` para raíz, `"/carpeta"` en otro caso).
pub fn normalize_folder(folder: &str) -> String {
    let trimmed = folder.trim().trim_matches('/');
    if trimmed.is_empty() {
        String::new()
    } else {
        format!("/{trimmed}")
    }
}

/// Construye la ruta remota completa de un archivo dentro de `folder`.
pub fn remote_backup_path(folder: &str, filename: &str) -> String {
    let base = normalize_folder(folder);
    format!("{base}/{filename}")
}

/// Determina si un nombre corresponde a un backup gestionado por `loan-cli`.
fn is_managed_backup_name(name: &str) -> bool {
    name.starts_with("secure_backup_")
        && (name.ends_with(".db.enc") || name.ends_with(".db.enc.meta"))
}

/// Extrae la marca temporal UTC embebida en `secure_backup_YYYYmmdd_HHMMSS.db.enc[.meta]`.
fn parse_backup_timestamp(name: &str) -> Option<DateTime<Utc>> {
    let rest = name.strip_prefix("secure_backup_")?;
    let stamp = rest
        .strip_suffix(".db.enc.meta")
        .or_else(|| rest.strip_suffix(".db.enc"))?;
    let naive = NaiveDateTime::parse_from_str(stamp, "%Y%m%d_%H%M%S").ok()?;
    Some(DateTime::<Utc>::from_naive_utc_and_offset(naive, Utc))
}

/// Credenciales y endpoints.
#[derive(Debug, Clone)]
pub struct DropboxConfig {
    pub app_key: String,
    pub app_secret: String,
    pub refresh_token: String,
    pub api_base: String,
    pub content_base: String,
}

impl DropboxConfig {
    /// Carga la configuración del entorno (sin exponer secretos en errores).
    pub fn from_env() -> Result<Self, CliError> {
        let read = |key: &str| std::env::var(key).unwrap_or_default();
        let config = Self {
            app_key: read("DROPBOX_APP_KEY"),
            app_secret: read("DROPBOX_APP_SECRET"),
            refresh_token: read("DROPBOX_REFRESH_TOKEN"),
            api_base: std::env::var("DROPBOX_API_BASE")
                .unwrap_or_else(|_| DEFAULT_API_BASE.to_string()),
            content_base: std::env::var("DROPBOX_CONTENT_BASE")
                .unwrap_or_else(|_| DEFAULT_CONTENT_BASE.to_string()),
        };
        config.validate()?;
        Ok(config)
    }

    pub fn validate(&self) -> Result<(), CliError> {
        if self.app_key.is_empty() || self.app_secret.is_empty() || self.refresh_token.is_empty() {
            return Err(CliError::Config(
                "faltan DROPBOX_APP_KEY, DROPBOX_APP_SECRET o DROPBOX_REFRESH_TOKEN".into(),
            ));
        }
        Ok(())
    }
}

#[derive(Debug, Deserialize)]
struct TokenResponse {
    access_token: String,
}

#[derive(Debug, Deserialize)]
struct AccountResponse {
    #[serde(default)]
    email: Option<String>,
}

#[derive(Debug, Deserialize)]
struct UploadResponse {
    #[serde(default)]
    name: String,
}

#[derive(Debug, Deserialize)]
struct ListFolderResponse {
    #[serde(default)]
    entries: Vec<RawEntry>,
    #[serde(default)]
    cursor: String,
    #[serde(default)]
    has_more: bool,
}

#[derive(Debug, Deserialize)]
struct RawEntry {
    #[serde(rename = ".tag", default)]
    tag: String,
    #[serde(default)]
    name: String,
    #[serde(default)]
    path_lower: String,
    #[serde(default)]
    path_display: String,
    #[serde(default)]
    server_modified: Option<String>,
}

/// Archivo remoto listado en una carpeta de Dropbox.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RemoteEntry {
    pub name: String,
    pub path: String,
    pub server_modified: Option<DateTime<Utc>>,
}

/// Cliente Dropbox de bloqueo (CLI).
#[derive(Clone)]
pub struct DropboxClient {
    http: reqwest::blocking::Client,
    config: DropboxConfig,
}

impl DropboxClient {
    pub fn new(config: DropboxConfig) -> Result<Self, CliError> {
        config.validate()?;
        let http = reqwest::blocking::Client::builder()
            .timeout(std::time::Duration::from_secs(300))
            .build()?;
        Ok(Self { http, config })
    }

    /// Obtiene un access token a partir del refresh token.
    pub fn access_token(&self) -> Result<String, CliError> {
        let response = self
            .http
            .post(format!("{}/oauth2/token", self.config.api_base))
            .form(&[
                ("grant_type", "refresh_token"),
                ("refresh_token", &self.config.refresh_token),
                ("client_id", &self.config.app_key),
                ("client_secret", &self.config.app_secret),
            ])
            .send()?;
        if !response.status().is_success() {
            return Err(CliError::Remote(format!(
                "no se pudo renovar el token de Dropbox ({})",
                response.status()
            )));
        }
        let token: TokenResponse = response.json()?;
        Ok(token.access_token)
    }

    /// Sube un archivo sobrescribiendo el remoto (modo `overwrite`).
    pub fn upload(&self, local: &Path, remote_path: &str) -> Result<String, CliError> {
        let token = self.access_token()?;
        let bytes = std::fs::read(local)?;
        let argument = json!({ "path": remote_path, "mode": "overwrite" }).to_string();
        let response = self
            .http
            .post(format!("{}/2/files/upload", self.config.content_base))
            .header("Authorization", format!("Bearer {token}"))
            .header("Dropbox-API-Arg", argument)
            .header("Content-Type", "application/octet-stream")
            .body(bytes)
            .send()?;
        if !response.status().is_success() {
            return Err(CliError::Remote(format!(
                "Dropbox rechazó la subida ({})",
                response.status()
            )));
        }
        let uploaded: UploadResponse = response.json()?;
        Ok(uploaded.name)
    }

    /// Verifica la conexión y devuelve el correo de la cuenta (si viene).
    pub fn current_account(&self) -> Result<Option<String>, CliError> {
        let token = self.access_token()?;
        let response = self
            .http
            .post(format!(
                "{}/2/users/get_current_account",
                self.config.api_base
            ))
            .header("Authorization", format!("Bearer {token}"))
            .header("Content-Type", "application/json")
            .body("null")
            .send()?;
        if !response.status().is_success() {
            return Err(CliError::Remote(format!(
                "Dropbox rechazó la verificación ({})",
                response.status()
            )));
        }
        let account: AccountResponse = response.json()?;
        Ok(account.email)
    }

    /// Lista los archivos dentro de `folder` (soporta paginación y devuelve
    /// vacío si la carpeta aún no existe en Dropbox).
    pub fn list_folder(&self, folder: &str) -> Result<Vec<RemoteEntry>, CliError> {
        let token = self.access_token()?;
        self.list_folder_with_token(&token, folder)
    }

    fn list_folder_with_token(
        &self,
        token: &str,
        folder: &str,
    ) -> Result<Vec<RemoteEntry>, CliError> {
        let path = normalize_folder(folder);
        let response = self
            .http
            .post(format!("{}/2/files/list_folder", self.config.api_base))
            .header("Authorization", format!("Bearer {token}"))
            .header("Content-Type", "application/json")
            .json(&json!({ "path": path, "recursive": false }))
            .send()?;
        if response.status().as_u16() == 409 {
            // Carpeta remota inexistente (p. ej. primera ejecución): nada que purgar.
            return Ok(Vec::new());
        }
        if !response.status().is_success() {
            return Err(CliError::Remote(format!(
                "Dropbox rechazó el listado de carpeta ({})",
                response.status()
            )));
        }
        let mut page: ListFolderResponse = response.json()?;
        let mut files = Vec::new();
        loop {
            for entry in page.entries {
                if entry.tag != "file" {
                    continue;
                }
                let path = if !entry.path_display.is_empty() {
                    entry.path_display
                } else {
                    entry.path_lower
                };
                let server_modified = entry
                    .server_modified
                    .as_deref()
                    .and_then(|value| DateTime::parse_from_rfc3339(value).ok())
                    .map(|dt| dt.with_timezone(&Utc));
                files.push(RemoteEntry {
                    name: entry.name,
                    path,
                    server_modified,
                });
            }
            if !page.has_more {
                break;
            }
            let next = self
                .http
                .post(format!(
                    "{}/2/files/list_folder/continue",
                    self.config.api_base
                ))
                .header("Authorization", format!("Bearer {token}"))
                .header("Content-Type", "application/json")
                .json(&json!({ "cursor": page.cursor }))
                .send()?;
            if !next.status().is_success() {
                return Err(CliError::Remote(format!(
                    "Dropbox rechazó la paginación del listado ({})",
                    next.status()
                )));
            }
            page = next.json()?;
        }
        Ok(files)
    }

    /// Elimina un archivo remoto en Dropbox (`/2/files/delete_v2`).
    pub fn delete(&self, remote_path: &str) -> Result<(), CliError> {
        let token = self.access_token()?;
        self.delete_with_token(&token, remote_path)
    }

    fn delete_with_token(&self, token: &str, remote_path: &str) -> Result<(), CliError> {
        let response = self
            .http
            .post(format!("{}/2/files/delete_v2", self.config.api_base))
            .header("Authorization", format!("Bearer {token}"))
            .header("Content-Type", "application/json")
            .json(&json!({ "path": remote_path }))
            .send()?;
        if !response.status().is_success() {
            return Err(CliError::Remote(format!(
                "Dropbox rechazó el borrado de {remote_path} ({})",
                response.status()
            )));
        }
        Ok(())
    }

    /// Elimina backups cifrados (`secure_backup_*.db.enc[.meta]`) en `folder`
    /// más antiguos que `retention_days`, preservando siempre `keep_filename`.
    pub fn prune_folder(
        &self,
        folder: &str,
        retention_days: i64,
        keep_filename: Option<&str>,
    ) -> Result<Vec<String>, CliError> {
        self.prune_folder_at(folder, retention_days, keep_filename, Utc::now())
    }

    /// Igual que [`Self::prune_folder`] con fecha de referencia explícita (para pruebas).
    pub fn prune_folder_at(
        &self,
        folder: &str,
        retention_days: i64,
        keep_filename: Option<&str>,
        now: DateTime<Utc>,
    ) -> Result<Vec<String>, CliError> {
        let token = self.access_token()?;
        let entries = self.list_folder_with_token(&token, folder)?;
        let cutoff = now - chrono::Duration::days(retention_days.max(0));
        let mut deleted = Vec::new();
        for entry in entries {
            if !is_managed_backup_name(&entry.name) {
                continue;
            }
            if keep_filename.is_some_and(|keep| keep == entry.name) {
                continue;
            }
            let modified = entry
                .server_modified
                .or_else(|| parse_backup_timestamp(&entry.name));
            if modified.is_some_and(|ts| ts < cutoff) {
                self.delete_with_token(&token, &entry.path)?;
                deleted.push(entry.name);
            }
        }
        Ok(deleted)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;
    use std::sync::mpsc;

    /// Servidor HTTP mínimo: responde secuencialmente con cada cuerpo dado y
    /// devuelve las peticiones recibidas.
    fn mock_server(
        responses: Vec<(&'static str, &'static str)>,
    ) -> (String, mpsc::Receiver<String>) {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let address = listener.local_addr().unwrap();
        let (sender, receiver) = mpsc::channel();
        std::thread::spawn(move || {
            for (status, body) in responses {
                let (mut stream, _) = listener.accept().unwrap();
                let mut request = Vec::new();
                let mut buffer = [0u8; 4096];
                loop {
                    let read = stream.read(&mut buffer).unwrap_or(0);
                    if read == 0 {
                        break;
                    }
                    request.extend_from_slice(&buffer[..read]);
                    let text = String::from_utf8_lossy(&request).to_string();
                    if let Some(headers_end) = text.find("\r\n\r\n") {
                        let headers = &text[..headers_end];
                        let length: usize = headers
                            .lines()
                            .find_map(|line| {
                                line.to_lowercase()
                                    .strip_prefix("content-length:")
                                    .map(|value| value.trim().parse().unwrap_or(0))
                            })
                            .unwrap_or(0);
                        if request.len() >= headers_end + 4 + length {
                            break;
                        }
                    }
                }
                let response = format!(
                    "HTTP/1.1 {status}\r\nContent-Type: application/json\r\n\
                     Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
                    body.len()
                );
                stream.write_all(response.as_bytes()).unwrap();
                sender
                    .send(String::from_utf8_lossy(&request).to_string())
                    .unwrap();
            }
        });
        (format!("http://{address}"), receiver)
    }

    fn config(api_base: &str, content_base: &str) -> DropboxConfig {
        DropboxConfig {
            app_key: "key".into(),
            app_secret: "secret".into(),
            refresh_token: "refresh".into(),
            api_base: api_base.into(),
            content_base: content_base.into(),
        }
    }

    #[test]
    fn missing_credentials_are_rejected() {
        let mut config = config("http://x", "http://y");
        config.refresh_token.clear();
        assert!(matches!(config.validate(), Err(CliError::Config(_))));
    }

    #[test]
    fn upload_uses_refresh_token_and_api_arg() {
        let (token_base, token_rx) = mock_server(vec![(
            "200 OK",
            r#"{"access_token":"abc","token_type":"bearer"}"#,
        )]);
        let (content_base, upload_rx) =
            mock_server(vec![("200 OK", r#"{"name":"backup.sqlite.gz"}"#)]);
        let client = DropboxClient::new(config(&token_base, &content_base)).unwrap();

        let dir = tempfile::tempdir().unwrap();
        let file = dir.path().join("backup.sqlite.gz");
        std::fs::write(&file, b"contenido").unwrap();
        let name = client.upload(&file, "/backups/backup.sqlite.gz").unwrap();
        assert_eq!(name, "backup.sqlite.gz");

        let token_request = token_rx.recv().unwrap();
        assert!(token_request.contains("grant_type=refresh_token"));
        assert!(token_request.contains("refresh_token=refresh"));
        let upload_request = upload_rx.recv().unwrap().to_lowercase();
        assert!(upload_request.contains("authorization: bearer abc"));
        assert!(upload_request.contains("dropbox-api-arg"));
        assert!(upload_request.contains("/backups/backup.sqlite.gz"));
        assert!(upload_request.contains("contenido"));
    }

    #[test]
    fn failed_token_refresh_is_reported() {
        let (token_base, _rx) = mock_server(vec![("401 Unauthorized", r#"{"error":"invalid"}"#)]);
        let client = DropboxClient::new(config(&token_base, &token_base)).unwrap();
        assert!(matches!(client.access_token(), Err(CliError::Remote(_))));
    }

    #[test]
    fn rejected_upload_is_reported() {
        let (token_base, _token_rx) = mock_server(vec![(
            "200 OK",
            r#"{"access_token":"abc","token_type":"bearer"}"#,
        )]);
        let (content_base, _upload_rx) =
            mock_server(vec![("401 Unauthorized", r#"{"error":"nope"}"#)]);
        let client = DropboxClient::new(config(&token_base, &content_base)).unwrap();
        let dir = tempfile::tempdir().unwrap();
        let file = dir.path().join("backup.bin");
        std::fs::write(&file, b"x").unwrap();
        let err = client.upload(&file, "/backups/backup.bin").unwrap_err();
        assert!(err.to_string().contains("rechazó la subida"), "{err}");
    }

    #[test]
    fn rejected_account_check_is_reported() {
        let (api_base, _rx) = mock_server(vec![
            ("200 OK", r#"{"access_token":"abc"}"#),
            ("401 Unauthorized", r#"{"error":"nope"}"#),
        ]);
        let client = DropboxClient::new(config(&api_base, &api_base)).unwrap();
        let err = client.current_account().unwrap_err();
        assert!(err.to_string().contains("rechazó la verificación"), "{err}");
    }

    #[test]
    fn account_without_email_is_none() {
        let (api_base, _rx) = mock_server(vec![
            ("200 OK", r#"{"access_token":"abc"}"#),
            ("200 OK", r#"{"account_id":"dbid:1"}"#),
        ]);
        let client = DropboxClient::new(config(&api_base, &api_base)).unwrap();
        assert_eq!(client.current_account().unwrap(), None);
    }

    #[test]
    fn account_verification_returns_email() {
        let (api_base, rx) = mock_server(vec![
            ("200 OK", r#"{"access_token":"abc"}"#),
            ("200 OK", r#"{"email":"ana@example.com"}"#),
        ]);
        let client = DropboxClient::new(config(&api_base, &api_base)).unwrap();
        assert_eq!(
            client.current_account().unwrap(),
            Some("ana@example.com".into())
        );
        let _token = rx.recv().unwrap();
        let request = rx.recv().unwrap();
        assert!(request.contains("/2/users/get_current_account"));
    }

    #[test]
    fn folder_normalization_and_remote_paths() {
        assert_eq!(normalize_folder("/backups/rust/"), "/backups/rust");
        assert_eq!(normalize_folder("backups/rust"), "/backups/rust");
        assert_eq!(normalize_folder("/"), "");
        assert_eq!(normalize_folder("   "), "");
        assert_eq!(
            remote_backup_path("/backups/rust/", "secure_backup_20261212_000000.db.enc"),
            "/backups/rust/secure_backup_20261212_000000.db.enc"
        );
        assert_eq!(
            remote_backup_path("/", "secure_backup_20261212_000000.db.enc"),
            "/secure_backup_20261212_000000.db.enc"
        );
    }

    #[test]
    fn list_folder_handles_pagination_and_missing_folder() {
        let (api_base, rx) = mock_server(vec![
            ("200 OK", r#"{"access_token":"abc"}"#),
            (
                "200 OK",
                r#"{"entries":[
                    {".tag":"folder","name":"sub","path_display":"/backups/rust/sub"},
                    {".tag":"file","name":"secure_backup_20261101_000000.db.enc","path_display":"/backups/rust/secure_backup_20261101_000000.db.enc","server_modified":"2026-11-01T00:00:00Z"}
                ],"cursor":"cur1","has_more":true}"#,
            ),
            (
                "200 OK",
                r#"{"entries":[
                    {".tag":"file","name":"secure_backup_20261210_000000.db.enc","path_lower":"/backups/rust/secure_backup_20261210_000000.db.enc"}
                ],"cursor":"cur2","has_more":false}"#,
            ),
        ]);
        let client = DropboxClient::new(config(&api_base, &api_base)).unwrap();
        let entries = client.list_folder("/backups/rust").unwrap();
        assert_eq!(entries.len(), 2);
        assert_eq!(entries[0].name, "secure_backup_20261101_000000.db.enc");
        assert!(entries[0].server_modified.is_some());
        assert_eq!(
            entries[1].path,
            "/backups/rust/secure_backup_20261210_000000.db.enc"
        );
        let _ = rx.recv().unwrap();
        assert!(rx.recv().unwrap().contains("/2/files/list_folder"));
        assert!(rx.recv().unwrap().contains("/2/files/list_folder/continue"));

        // Carpeta inexistente (409) devuelve lista vacía sin error.
        let (api_base, _rx) = mock_server(vec![
            ("200 OK", r#"{"access_token":"abc"}"#),
            ("409 Conflict", r#"{"error_summary":"path/not_found/."}"#),
        ]);
        let client = DropboxClient::new(config(&api_base, &api_base)).unwrap();
        assert!(client.list_folder("/backups/rust").unwrap().is_empty());
    }

    #[test]
    fn list_and_delete_errors_are_reported() {
        let (api_base, _rx) = mock_server(vec![
            ("200 OK", r#"{"access_token":"abc"}"#),
            ("500 Internal Server Error", r#"{"error":"boom"}"#),
        ]);
        let client = DropboxClient::new(config(&api_base, &api_base)).unwrap();
        assert!(
            client
                .list_folder("/backups/rust")
                .unwrap_err()
                .to_string()
                .contains("listado")
        );

        let (api_base, _rx) = mock_server(vec![
            ("200 OK", r#"{"access_token":"abc"}"#),
            ("200 OK", r#"{"entries":[],"cursor":"c","has_more":true}"#),
            ("500 Internal Server Error", r#"{"error":"boom"}"#),
        ]);
        let client = DropboxClient::new(config(&api_base, &api_base)).unwrap();
        assert!(
            client
                .list_folder("/backups/rust")
                .unwrap_err()
                .to_string()
                .contains("paginación")
        );

        let (api_base, _rx) = mock_server(vec![
            ("200 OK", r#"{"access_token":"abc"}"#),
            ("500 Internal Server Error", r#"{"error":"boom"}"#),
        ]);
        let client = DropboxClient::new(config(&api_base, &api_base)).unwrap();
        assert!(
            client
                .delete("/backups/rust/old.db.enc")
                .unwrap_err()
                .to_string()
                .contains("borrado")
        );
    }

    #[test]
    fn prune_folder_deletes_only_expired_managed_backups() {
        let (api_base, rx) = mock_server(vec![
            ("200 OK", r#"{"access_token":"abc"}"#),
            (
                "200 OK",
                r#"{"entries":[
                    {".tag":"file","name":"secure_backup_20261101_000000.db.enc","path_display":"/backups/rust/secure_backup_20261101_000000.db.enc","server_modified":"2026-11-01T00:00:00Z"},
                    {".tag":"file","name":"secure_backup_20261110_000000.db.enc","path_display":"/backups/rust/secure_backup_20261110_000000.db.enc"},
                    {".tag":"file","name":"secure_backup_20261101_050000.db.enc","path_display":"/backups/rust/secure_backup_20261101_050000.db.enc","server_modified":"2026-11-01T05:00:00Z"},
                    {".tag":"file","name":"secure_backup_20261210_000000.db.enc","path_display":"/backups/rust/secure_backup_20261210_000000.db.enc","server_modified":"2026-12-10T00:00:00Z"},
                    {".tag":"file","name":"legacy_python_20250101.sqlite.gz","path_display":"/backups/rust/legacy_python_20250101.sqlite.gz","server_modified":"2025-01-01T00:00:00Z"}
                ],"cursor":"c","has_more":false}"#,
            ),
            (
                "200 OK",
                r#"{"metadata":{"name":"secure_backup_20261101_000000.db.enc"}}"#,
            ),
            (
                "200 OK",
                r#"{"metadata":{"name":"secure_backup_20261110_000000.db.enc"}}"#,
            ),
        ]);
        let client = DropboxClient::new(config(&api_base, &api_base)).unwrap();
        let now = DateTime::parse_from_rfc3339("2026-12-12T12:00:00Z")
            .unwrap()
            .with_timezone(&Utc);
        let deleted = client
            .prune_folder_at(
                "/backups/rust",
                15,
                Some("secure_backup_20261101_050000.db.enc"),
                now,
            )
            .unwrap();
        assert_eq!(
            deleted,
            vec![
                "secure_backup_20261101_000000.db.enc",
                "secure_backup_20261110_000000.db.enc",
            ]
        );
        let _ = rx.recv().unwrap();
        let _ = rx.recv().unwrap();
        let del1 = rx.recv().unwrap();
        let del2 = rx.recv().unwrap();
        assert!(del1.contains("/2/files/delete_v2"));
        assert!(del1.contains("secure_backup_20261101_000000.db.enc"));
        assert!(del2.contains("secure_backup_20261110_000000.db.enc"));
    }
}
