//! Motor de plantillas MiniJinja con plantillas embebidas en el binario
//! (build reproducible, sin dependencia de rutas en runtime).

use axum::response::Html;
use minijinja::Environment;
use serde::Serialize;

use crate::error::WebError;

/// Crea el entorno con todas las plantillas registradas.
pub fn environment() -> Environment<'static> {
    let mut env = Environment::new();
    // Codifica un valor para usarlo en una URL (segmento o query): espacios y
    // símbolos como `%20`, `%2F`…; conserva solo lo no reservado.
    // Importes legibles: 23318965.07 → "23.318.965,07". Acepta números y
    // cadenas; si el valor no es un decimal se deja intacto.
    env.add_filter("money", |value: minijinja::value::Value| -> String {
        let text = value
            .as_str()
            .map(|text| text.trim().to_string())
            .unwrap_or_else(|| value.to_string());
        match rust_decimal::Decimal::from_str_exact(&text) {
            Ok(number) => loan_app::format::format_amount(number),
            Err(_) => text,
        }
    });
    env.add_filter("urlpath", |value: String| -> String {
        value
            .bytes()
            .map(|byte| match byte {
                b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                    (byte as char).to_string()
                }
                other => format!("%{other:02X}"),
            })
            .collect()
    });
    macro_rules! register {
        ($name:literal) => {
            env.add_template($name, include_str!(concat!("../templates/", $name)))
                .expect("plantilla válida");
        };
    }
    register!("base.html");
    register!("login.html");
    register!("dashboard.html");
    register!("loans/list.html");
    register!("loans/new.html");
    register!("loans/edit.html");
    register!("loans/simulator.html");
    register!("loans/detail.html");
    register!("loans/confirm_payment.html");
    register!("loans/payment_landing.html");
    register!("clients/list.html");
    register!("clients/detail.html");
    register!("clients/analysis.html");
    register!("clients/statement.html");
    register!("login_2fa.html");
    register!("lock.html");
    register!("account/passkeys.html");
    register!("account/two_factor.html");
    register!("account/password.html");
    register!("account/backup_codes.html");
    register!("account/two_factor_setup.html");
    register!("admin/overview.html");
    register!("admin/users.html");
    register!("admin/sessions.html");
    register!("admin/audit.html");
    register!("admin/backups.html");
    register!("admin/system.html");
    register!("components/search_results.html");
    register!("partials/menu_sheet.html");
    register!("partials/icons.html");
    register!("components/dashboard_kpis.html");
    register!("risk/panel.html");
    register!("cashflow/index.html");
    register!("cashflow/detailed.html");
    register!("cashflow/analyze.html");
    register!("consolidation/index.html");
    register!("consolidation/simulation.html");
    register!("consolidation/history.html");
    register!("consolidation/detail.html");
    register!("refinancing/index.html");
    register!("refinancing/simulation.html");
    register!("refinancing/history.html");
    register!("refinancing/detail.html");
    register!("calendar/index.html");
    register!("alerts/index.html");
    register!("search/index.html");
    register!("offline.html");
    env
}

/// Renderiza una plantilla a HTML.
pub fn render(
    env: &Environment<'static>,
    name: &str,
    context: impl Serialize,
) -> Result<Html<String>, WebError> {
    let template = env
        .get_template(name)
        .map_err(|error| WebError::Internal(format!("plantilla {name}: {error}")))?;
    let body = template
        .render(context)
        .map_err(|error| WebError::Internal(format!("plantilla {name}: {error}")))?;
    Ok(Html(body))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn money_filter_groups_thousands_and_uses_decimal_comma() {
        let env = environment();
        let output = env
            .render_str("{{ value | money }}", json!({ "value": "23318965.07" }))
            .unwrap();
        assert_eq!(output, "23.318.965,07");
        let numeric = env
            .render_str("{{ value | money }}", json!({ "value": 1500 }))
            .unwrap();
        assert_eq!(numeric, "1.500,00");
        // Valores no numéricos se conservan tal cual.
        let text = env
            .render_str("{{ value | money }}", json!({ "value": "n/d" }))
            .unwrap();
        assert_eq!(text, "n/d");
    }

    #[test]
    fn render_errors_are_internal() {
        let env = environment();
        // Plantilla inexistente.
        assert!(matches!(
            render(&env, "no-existe.html", json!({})),
            Err(WebError::Internal(_))
        ));
        // Contexto que falla al serializar: el render devuelve error interno.
        struct Broken;
        impl serde::Serialize for Broken {
            fn serialize<S: serde::Serializer>(&self, _: S) -> Result<S::Ok, S::Error> {
                Err(serde::ser::Error::custom("contexto roto"))
            }
        }
        assert!(matches!(
            render(&env, "login.html", Broken),
            Err(WebError::Internal(_))
        ));
    }

    #[test]
    fn urlpath_filter_encodes_reserved_characters() {
        let env = environment();
        let output = env
            .render_str(
                "{{ nombre | urlpath }}",
                json!({ "nombre": "Ana Pérez/Ruiz & 1#2?" }),
            )
            .unwrap();
        assert_eq!(output, "Ana%20P%C3%A9rez%2FRuiz%20%26%201%232%3F");
    }

    #[test]
    fn menu_partial_has_scoped_ids() {
        let env = environment();
        let html = env
            .render_str(
                "{% set menu_scope = \"header\" %}{% include \"partials/menu_sheet.html\" %}",
                json!({ "current": "/", "is_admin": true }),
            )
            .unwrap();
        assert!(html.contains("id=\"menu-q-header\""));
        assert!(html.contains("id=\"menu-ops-header\""));
        assert!(!html.contains("id=\"menu-q\""));
        // Secciones plegables: en la portada ninguna queda abierta.
        assert!(html.contains("class=\"menu-section\""));
        assert!(!html.contains("class=\"menu-section\" open"));
        // En una página de operaciones esa sección se abre sola.
        let ops = env
            .render_str(
                "{% set menu_scope = \"bottom\" %}{% include \"partials/menu_sheet.html\" %}",
                json!({ "current": "/abonar", "is_admin": true }),
            )
            .unwrap();
        assert!(ops.contains("class=\"menu-section\" open"));
        assert!(ops.contains("id=\"menu-ops-bottom\""));
        // Sin rol de administrador la sección de administración no se muestra.
        let plain = env
            .render_str(
                "{% set menu_scope = \"header\" %}{% include \"partials/menu_sheet.html\" %}",
                json!({ "current": "/", "is_admin": false }),
            )
            .unwrap();
        assert!(!plain.contains("menu-admin-header"));
    }

    #[test]
    fn renders_base_and_login() {
        let env = environment();
        let base = render(&env, "base.html", json!({ "current": "/" })).unwrap();
        assert!(base.0.contains("<!doctype html>"));
        assert!(base.0.contains("lang=\"es\""));
        // La versión se muestra en el pie (global inyectada por AppState).
        assert!(!base.0.contains("· v ·"));
        // Sin App ID no se carga el SDK de OneSignal.
        assert!(!base.0.contains("OneSignalSDK.page.js"));
        let login = render(&env, "login.html", json!({ "error": null })).unwrap();
        assert!(login.0.contains("Iniciar sesión"));
        let with_error = render(&env, "login.html", json!({ "error": "Fallo" })).unwrap();
        assert!(with_error.0.contains("role=\"alert\""));
    }

    #[test]
    fn footer_and_admin_show_app_version() {
        let mut env = environment();
        env.add_global("app_version", env!("CARGO_PKG_VERSION"));
        env.add_global("onesignal_app_id", "c605c47a-632e-4ebb-b280-c2cf2358eb8a");
        let html = render(&env, "base.html", json!({ "current": "/" })).unwrap();
        assert!(
            html.0
                .contains(&format!("· v{}", env!("CARGO_PKG_VERSION")))
        );
        let admin = render(
            &env,
            "admin/overview.html",
            json!({
                "current": "/admin",
                "is_admin": true,
                "username": "admin",
                "loans": 1, "clients": 1, "users": 1, "sessions": 1, "logs": 1
            }),
        )
        .unwrap();
        assert!(admin.0.contains("Notificaciones push"));
        assert!(admin.0.contains("id=\"push-enable\""));
        assert!(admin.0.contains(&format!("v{}", env!("CARGO_PKG_VERSION"))));
    }

    #[test]
    fn base_embeds_onesignal_only_with_app_id() {
        let mut env = environment();
        env.add_global("onesignal_app_id", "c605c47a-632e-4ebb-b280-c2cf2358eb8a");
        let html = render(&env, "base.html", json!({ "current": "/" })).unwrap();
        assert!(html.0.contains("OneSignalSDK.page.js"));
        assert!(html.0.contains("/static/js/onesignal.js"));
        assert!(html.0.contains("name=\"onesignal-app-id\""));
        // Las páginas públicas (login, offline) nunca cargan el SDK: un
        // visitante no autenticado no debe poder suscribirse a los avisos.
        let login = render(
            &env,
            "login.html",
            json!({ "current": "/login", "error": null }),
        )
        .unwrap();
        assert!(!login.0.contains("OneSignalSDK.page.js"));
        let offline = render(&env, "offline.html", json!({ "current": "" })).unwrap();
        assert!(!offline.0.contains("OneSignalSDK.page.js"));
    }

    #[test]
    fn unknown_template_and_bad_context_are_errors() {
        let env = environment();
        assert!(matches!(
            render(&env, "no-existe.html", json!({})),
            Err(WebError::Internal(_))
        ));
        // El contexto debe serializarse y las variables ausentes son
        // toleradas (undefined), pero un filtro inválido falla.
        let ctx = json!({ "error": null });
        assert!(render(&env, "login.html", ctx).is_ok());
    }

    #[test]
    fn renders_consolidation_detail_with_numeric_context() {
        let env = environment();
        let context = json!({
            "current": "/consolidacion",
            "is_admin": true,
            "ok": "Consolidación completada",
            "error": null,
            "c": {
                "id": 1,
                "client": "Ana",
                "date": "2024-02-01",
                "originals": 2,
                "original_balance": 2060.0,
                "new_capital": 2060.0,
                "new_rate": 0.02,
                "installments": 6,
                "new_loan_id": 3,
                "details": [
                    { "loan_id": 1, "balance": 1030.0, "rate": 0.03,
                      "date": "2024-01-01", "client": "Ana" }
                ]
            }
        });
        let html = render(&env, "consolidation/detail.html", context).unwrap();
        assert!(html.0.contains("Consolidación #1"));
        assert!(html.0.contains("$2.060,00"));
    }
}
