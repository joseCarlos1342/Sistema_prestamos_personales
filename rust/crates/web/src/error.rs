//! Errores HTTP y su representación como respuesta.

use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};

use loan_app::AppError;

/// Error de la capa web con su código HTTP.
#[derive(Debug, thiserror::Error)]
pub enum WebError {
    #[error(transparent)]
    App(#[from] AppError),
    #[error("no autenticado")]
    Unauthorized,
    #[error("acceso denegado")]
    Forbidden,
    #[error("no encontrado")]
    NotFound,
    #[error("demasiados intentos; reintente más tarde")]
    RateLimited,
    #[error("cuenta bloqueada temporalmente")]
    AccountLocked,
    #[error("credenciales inválidas")]
    InvalidCredentials,
    #[error("error interno")]
    Internal(String),
}

impl From<anyhow::Error> for WebError {
    fn from(value: anyhow::Error) -> Self {
        Self::Internal(value.to_string())
    }
}

impl From<rusqlite::Error> for WebError {
    fn from(value: rusqlite::Error) -> Self {
        Self::App(AppError::Storage(loan_storage::StorageError::Sqlite(value)))
    }
}

impl From<loan_storage::StorageError> for WebError {
    fn from(value: loan_storage::StorageError) -> Self {
        Self::App(AppError::Storage(value))
    }
}

impl From<loan_domain::FinancialError> for WebError {
    fn from(value: loan_domain::FinancialError) -> Self {
        Self::App(AppError::Domain(value))
    }
}

impl WebError {
    pub fn status(&self) -> StatusCode {
        match self {
            Self::App(AppError::NotFound(_)) | Self::NotFound => StatusCode::NOT_FOUND,
            Self::Unauthorized => StatusCode::UNAUTHORIZED,
            Self::Forbidden => StatusCode::FORBIDDEN,
            Self::RateLimited | Self::AccountLocked => StatusCode::TOO_MANY_REQUESTS,
            Self::InvalidCredentials => StatusCode::UNAUTHORIZED,
            Self::App(AppError::Validation(_)) | Self::App(AppError::Business(_)) => {
                StatusCode::BAD_REQUEST
            }
            Self::App(_) | Self::Internal(_) => StatusCode::INTERNAL_SERVER_ERROR,
        }
    }

    /// Mensaje público seguro (sin detalles internos).
    pub fn public_message(&self) -> &'static str {
        match self {
            Self::InvalidCredentials => "Usuario o contraseña incorrectos.",
            Self::Unauthorized => "Debe iniciar sesión.",
            Self::Forbidden => "No tiene permisos para esta operación.",
            Self::NotFound | Self::App(AppError::NotFound(_)) => "Recurso no encontrado.",
            Self::RateLimited => "Demasiados intentos. Intente de nuevo más tarde.",
            Self::AccountLocked => "La cuenta está bloqueada temporalmente.",
            Self::App(AppError::Validation(_)) | Self::App(AppError::Business(_)) => {
                "La operación no es válida."
            }
            Self::App(_) | Self::Internal(_) => "Ha ocurrido un error interno.",
        }
    }

    /// Mensaje apto para el usuario: los errores de negocio y validación se
    /// muestran tal cual (están redactados en español y no exponen detalles
    /// técnicos); el resto usa el mensaje genérico (SEC-21).
    pub fn user_message(&self) -> String {
        match self {
            Self::App(AppError::Business(message)) => message.clone(),
            Self::App(AppError::Validation(error)) => error.to_string(),
            // Los errores financieros del dominio son mensajes de negocio en
            // español (nunca detalles internos).
            Self::App(AppError::Domain(error)) => error.to_string(),
            other => other.public_message().to_string(),
        }
    }
}

impl IntoResponse for WebError {
    fn into_response(self) -> Response {
        // Los detalles completos solo van al log del servidor (SEC-21).
        tracing::warn!(error = %self, "petición fallida");
        let status = self.status();
        let message = self.public_message();
        let title = match status {
            StatusCode::BAD_REQUEST => "Solicitud inválida",
            StatusCode::UNAUTHORIZED => "No autenticado",
            StatusCode::FORBIDDEN => "Acceso denegado",
            StatusCode::NOT_FOUND => "No encontrado",
            StatusCode::TOO_MANY_REQUESTS => "Demasiados intentos",
            _ => "Error interno",
        };
        // Página de error con el design system (sin estilos ni scripts inline:
        // compatible con la CSP).
        let body = format!(
            "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">\
             <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\
             <meta name=\"color-scheme\" content=\"light dark\">\
             <title>{code} · {title}</title>\
             <link rel=\"stylesheet\" href=\"/static/css/app.css\"></head>\
             <body><main id=\"main-content\" class=\"app-main\">\
             <section class=\"auth-card\">\
             <p class=\"badge\">{code}</p>\
             <h1>{title}</h1>\
             <p class=\"text-muted\">{message}</p>\
             <p><a class=\"button button--primary button--block\" href=\"/\">Volver al inicio</a></p>\
             </section></main></body></html>",
            code = status.as_u16(),
        );
        (status, [("content-type", "text/html; charset=utf-8")], body).into_response()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use loan_app::AppError;

    fn status_of(error: WebError) -> StatusCode {
        error.status()
    }

    #[test]
    fn maps_errors_to_http_codes() {
        assert_eq!(status_of(WebError::Unauthorized), StatusCode::UNAUTHORIZED);
        assert_eq!(status_of(WebError::Forbidden), StatusCode::FORBIDDEN);
        assert_eq!(status_of(WebError::NotFound), StatusCode::NOT_FOUND);
        assert_eq!(
            status_of(WebError::RateLimited),
            StatusCode::TOO_MANY_REQUESTS
        );
        assert_eq!(
            status_of(WebError::AccountLocked),
            StatusCode::TOO_MANY_REQUESTS
        );
        assert_eq!(
            status_of(WebError::InvalidCredentials),
            StatusCode::UNAUTHORIZED
        );
        assert_eq!(
            status_of(WebError::App(AppError::Validation(
                loan_domain::validators::ValidationError::AmountRequired
            ))),
            StatusCode::BAD_REQUEST
        );
        assert_eq!(
            status_of(WebError::App(AppError::Business("x".into()))),
            StatusCode::BAD_REQUEST
        );
        assert_eq!(
            status_of(WebError::App(AppError::NotFound("x"))),
            StatusCode::NOT_FOUND
        );
        assert_eq!(
            status_of(WebError::App(AppError::Domain(
                loan_domain::FinancialError::InvalidAmount
            ))),
            StatusCode::INTERNAL_SERVER_ERROR
        );
        assert_eq!(
            status_of(WebError::Internal("fallo".into())),
            StatusCode::INTERNAL_SERVER_ERROR
        );
    }

    #[test]
    fn public_messages_do_not_leak_internal_details() {
        assert_eq!(
            WebError::Internal("sql: error en tabla secreta".into()).public_message(),
            "Ha ocurrido un error interno."
        );
        assert_eq!(
            WebError::InvalidCredentials.public_message(),
            "Usuario o contraseña incorrectos."
        );
        assert!(!WebError::RateLimited.public_message().is_empty());
        assert!(!WebError::Forbidden.public_message().is_empty());
    }

    #[test]
    fn conversions_and_user_messages() {
        let error: WebError = anyhow::anyhow!("fallo").into();
        assert!(matches!(&error, WebError::Internal(message) if message == "fallo"));
        let error: WebError = rusqlite::Error::QueryReturnedNoRows.into();
        assert!(matches!(
            error,
            WebError::App(AppError::Storage(loan_storage::StorageError::Sqlite(_)))
        ));
        let error: WebError = loan_storage::StorageError::NotFound.into();
        assert!(matches!(
            error,
            WebError::App(AppError::Storage(loan_storage::StorageError::NotFound))
        ));
        let error: WebError = loan_domain::FinancialError::InvalidAmount.into();
        assert!(matches!(
            error,
            WebError::App(AppError::Domain(loan_domain::FinancialError::InvalidAmount))
        ));

        // Mensajes públicos sin prueba previa.
        assert_eq!(
            WebError::Unauthorized.public_message(),
            "Debe iniciar sesión."
        );
        assert_eq!(
            WebError::AccountLocked.public_message(),
            "La cuenta está bloqueada temporalmente."
        );
        assert_eq!(
            WebError::App(AppError::Validation(
                loan_domain::validators::ValidationError::AmountRequired
            ))
            .public_message(),
            "La operación no es válida."
        );

        // user_message: validación y dominio se muestran; el resto, genérico.
        assert_eq!(
            WebError::App(AppError::Validation(
                loan_domain::validators::ValidationError::AmountRequired
            ))
            .user_message(),
            "El monto es requerido"
        );
        assert!(
            !WebError::App(AppError::Domain(loan_domain::FinancialError::InvalidAmount))
                .user_message()
                .is_empty()
        );
        assert_eq!(
            WebError::Forbidden.user_message(),
            "No tiene permisos para esta operación."
        );
    }

    #[tokio::test]
    async fn into_response_titles_for_client_errors() {
        for (error, title) in [
            (
                WebError::App(AppError::Validation(
                    loan_domain::validators::ValidationError::AmountRequired,
                )),
                "Solicitud inválida",
            ),
            (WebError::Unauthorized, "No autenticado"),
            (WebError::Forbidden, "Acceso denegado"),
            (WebError::NotFound, "No encontrado"),
            (WebError::RateLimited, "Demasiados intentos"),
        ] {
            let response = error.into_response();
            let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
                .await
                .unwrap();
            let html = String::from_utf8(bytes.to_vec()).unwrap();
            assert!(html.contains(title), "{title}");
        }
    }

    #[tokio::test]
    async fn into_response_renders_html_without_details() {
        let response = WebError::Internal("detalle interno".into()).into_response();
        assert_eq!(response.status(), StatusCode::INTERNAL_SERVER_ERROR);
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let html = String::from_utf8(bytes.to_vec()).unwrap();
        assert!(html.contains("Ha ocurrido un error interno."));
        assert!(!html.contains("detalle interno"));
    }
}
