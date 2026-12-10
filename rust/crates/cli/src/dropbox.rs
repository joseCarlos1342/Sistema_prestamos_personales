//! Cliente de Dropbox con OAuth refresh token (equivalente al script
//! histórico `backup_to_dropbox.py`).
//!
//! Las URLs base son configurables por entorno para poder probar contra un
//! servidor local: `DROPBOX_API_BASE`, `DROPBOX_CONTENT_BASE`.

use std::path::Path;

use serde::Deserialize;
use serde_json::json;

use crate::error::CliError;

pub const DEFAULT_API_BASE: &str = "https://api.dropboxapi.com";
pub const DEFAULT_CONTENT_BASE: &str = "https://content.dropboxapi.com";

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
}
