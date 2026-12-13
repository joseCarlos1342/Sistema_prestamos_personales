//! Avisos push de pagos pendientes vía OneSignal.
//!
//! Se envía un aviso por cliente (agrupando sus cuotas de hoy y vencidas) y
//! se registra en `notificaciones_enviadas` para que repetir la ejecución el
//! mismo día no duplique la notificación.

use std::collections::BTreeMap;
use std::path::PathBuf;
use std::time::Duration;

use chrono::{Local, NaiveDate};
use loan_app::format::format_amount;
use loan_app::statistics_service::{DueAlert, StatisticsService};
use loan_domain::money::Money;
use loan_storage::db::Database;
use loan_storage::notification_repo::NotificationRepository;
use serde_json::json;

use crate::error::CliError;

/// Endpoint de envío de OneSignal.
const ONESIGNAL_API: &str = "https://api.onesignal.com/notifications";

/// Opciones del comando `notify`.
#[derive(Debug, Clone)]
pub struct NotifyOptions {
    pub database_path: PathBuf,
    pub app_id: String,
    pub api_key: String,
    /// URL que abre la notificación al pulsarla.
    pub url: String,
    /// Días de anticipación además de hoy y las cuotas vencidas.
    pub window_days: i64,
    pub dry_run: bool,
    pub force: bool,
    pub test: bool,
}

/// Resumen de la ejecución.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct NotifyReport {
    pub sent: usize,
    pub skipped: usize,
    pub failed: usize,
}

/// Deuda agrupada de un cliente.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ClientDue {
    pub client: String,
    pub total: Money,
    pub earliest_due: NaiveDate,
    pub overdue: bool,
}

/// Agrupa las alertas por cliente sumando lo pendiente.
pub fn group_alerts(alerts: impl IntoIterator<Item = DueAlert>) -> Vec<ClientDue> {
    let mut grouped: BTreeMap<String, ClientDue> = BTreeMap::new();
    for alert in alerts {
        grouped
            .entry(alert.client.clone())
            .and_modify(|due| {
                due.total += alert.pending;
                due.earliest_due = due.earliest_due.min(alert.due_date);
                due.overdue = due.overdue || alert.days < 0;
            })
            .or_insert(ClientDue {
                client: alert.client,
                total: alert.pending,
                earliest_due: alert.due_date,
                overdue: alert.days < 0,
            });
    }
    grouped.into_values().collect()
}

/// Construye título y cuerpo del aviso.
pub fn build_message(
    client: &str,
    total: Money,
    overdue: bool,
    earliest_due: NaiveDate,
) -> (String, String) {
    let amount = format_amount(total.value());
    if overdue {
        (
            "Pago vencido".to_string(),
            format!(
                "{client} tiene cuota vencida desde el {}: {amount}",
                earliest_due.format("%d/%m/%Y")
            ),
        )
    } else {
        (
            "Pago de hoy".to_string(),
            format!("{client} paga hoy: {amount}"),
        )
    }
}

/// Envía una notificación push a todos los suscriptores del app.
fn send_push(
    endpoint: &str,
    options: &NotifyOptions,
    heading: &str,
    content: &str,
) -> Result<(), CliError> {
    let client = reqwest::blocking::Client::builder()
        .timeout(Duration::from_secs(20))
        .build()?;
    let response = client
        .post(endpoint)
        .header("Authorization", format!("Key {}", options.api_key))
        .json(&json!({
            "app_id": options.app_id,
            "target_channel": "push",
            "headings": { "en": heading, "es": heading },
            "contents": { "en": content, "es": content },
            "url": options.url,
            "included_segments": ["Active Subscriptions"],
        }))
        .send()?;
    let status = response.status();
    let body: serde_json::Value = response.json().unwrap_or(serde_json::Value::Null);
    let errors = body.get("errors").filter(|value| !value.is_null());
    if !status.is_success() || errors.is_some() {
        // Nunca se incluye la API key en el mensaje de error.
        let detail = errors
            .map(|value| value.to_string())
            .unwrap_or_else(|| "sin detalle".to_string());
        return Err(CliError::Remote(format!(
            "OneSignal rechazó el envío ({status}): {detail}"
        )));
    }
    Ok(())
}

/// Ejecuta el envío diario (o una prueba).
pub fn run(options: &NotifyOptions) -> Result<NotifyReport, CliError> {
    run_with_endpoint(options, ONESIGNAL_API)
}

/// Igual que [`run`] pero permite inyectar el endpoint HTTP (para pruebas con
/// servidor mock local).
pub fn run_with_endpoint(
    options: &NotifyOptions,
    endpoint: &str,
) -> Result<NotifyReport, CliError> {
    if options.app_id.trim().is_empty() || options.api_key.trim().is_empty() {
        return Err(CliError::Config(
            "faltan ONESIGNAL_APP_ID u ONESIGNAL_REST_API_KEY".into(),
        ));
    }
    if options.test {
        send_push(
            endpoint,
            options,
            "Prueba",
            "Notificación de prueba del sistema de préstamos",
        )?;
        return Ok(NotifyReport {
            sent: 1,
            ..NotifyReport::default()
        });
    }

    let mut db = Database::open(&options.database_path)?;
    db.migrate()?;
    let today = Local::now().date_naive();
    let (upcoming, overdue) =
        StatisticsService::due_alerts(db.connection(), today, options.window_days)?;
    let clients = group_alerts(upcoming.into_iter().chain(overdue));
    let repo = NotificationRepository::new(db.connection());
    let mut report = NotifyReport::default();

    for due in clients {
        let kind = if due.overdue { "overdue" } else { "today" };
        let key = format!("{}|{}|{}", due.client, today, kind);
        if !options.force && repo.was_sent(&key)? {
            report.skipped += 1;
            continue;
        }
        let (heading, content) =
            build_message(&due.client, due.total, due.overdue, due.earliest_due);
        if options.dry_run {
            println!("[dry-run] {heading}: {content} ({key})");
            report.skipped += 1;
            continue;
        }
        match send_push(endpoint, options, &heading, &content) {
            Ok(()) => {
                repo.mark_sent(
                    &key,
                    &due.client,
                    kind,
                    &format_amount(due.total.value()),
                    &today.to_string(),
                )?;
                println!("Enviado: {content}");
                report.sent += 1;
            }
            Err(error) => {
                eprintln!("Fallo al enviar a {}: {error}", due.client);
                report.failed += 1;
            }
        }
    }
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn date(text: &str) -> NaiveDate {
        NaiveDate::parse_from_str(text, "%Y-%m-%d").unwrap()
    }

    fn alert(client: &str, due: &str, days: i64, pending: &str) -> DueAlert {
        DueAlert {
            loan_id: 1,
            client: client.into(),
            due_date: date(due),
            days,
            pending: Money::parse(pending).unwrap(),
            loan_amount: Money::parse("1000").unwrap(),
        }
    }

    #[test]
    fn groups_by_client_summing_pending() {
        let grouped = group_alerts(vec![
            alert("Ana", "2026-12-11", 0, "100.00"),
            alert("Ana", "2026-12-05", -6, "50.00"),
            alert("Beto", "2026-12-11", 0, "30.00"),
        ]);
        assert_eq!(grouped.len(), 2);
        assert_eq!(grouped[0].client, "Ana");
        assert_eq!(grouped[0].total, Money::parse("150.00").unwrap());
        assert!(grouped[0].overdue);
        assert_eq!(grouped[0].earliest_due, date("2026-12-05"));
        assert!(!grouped[1].overdue);
        assert_eq!(grouped[1].total, Money::parse("30.00").unwrap());
    }

    #[test]
    fn messages_show_amount_and_due_date() {
        let (heading, content) = build_message(
            "Ana Pérez",
            Money::parse("1250.5").unwrap(),
            false,
            date("2026-12-11"),
        );
        assert_eq!(heading, "Pago de hoy");
        assert_eq!(content, "Ana Pérez paga hoy: 1.250,50");

        let (heading, content) = build_message(
            "Ana Pérez",
            Money::parse("1250.5").unwrap(),
            true,
            date("2026-12-05"),
        );
        assert_eq!(heading, "Pago vencido");
        assert!(content.contains("desde el 05/12/2026"));
        assert!(content.contains("1.250,50"));
    }

    fn mock_onesignal(responses: Vec<(&'static str, &'static str)>) -> String {
        use std::io::{Read, Write};
        use std::net::TcpListener;
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        std::thread::spawn(move || {
            for (status, body) in responses {
                let (mut stream, _) = listener.accept().unwrap();
                let mut buf = [0u8; 4096];
                let _ = stream.read(&mut buf);
                let reply = format!(
                    "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                    body.len()
                );
                let _ = stream.write_all(reply.as_bytes());
            }
        });
        format!("http://{addr}/notifications")
    }

    #[test]
    fn run_covers_validation_test_mode_dry_run_dedup_force_and_errors() {
        let dir = tempfile::tempdir().unwrap();
        let db_path = dir.path().join("notify.sqlite");
        let mut opts = NotifyOptions {
            database_path: db_path.clone(),
            app_id: String::new(),
            api_key: String::new(),
            url: "https://example.com/alertas".into(),
            window_days: 0,
            dry_run: false,
            force: false,
            test: false,
        };
        assert!(run_with_endpoint(&opts, "http://127.0.0.1:1").is_err());

        opts.app_id = "app-1".into();
        opts.api_key = "secret-key".into();

        // --test exitoso, error HTTP 500 y error en campo JSON `errors`.
        let ep = mock_onesignal(vec![
            ("200 OK", r#"{"id":"notif-1"}"#),
            ("500 Internal Server Error", r#"{}"#),
            ("200 OK", r#"{"errors":["no subscribers"]}"#),
        ]);
        opts.test = true;
        assert_eq!(run_with_endpoint(&opts, &ep).unwrap().sent, 1);
        assert!(run_with_endpoint(&opts, &ep).is_err());
        assert!(run_with_endpoint(&opts, &ep).is_err());

        // Crear BD con un préstamo vencido (genera 1 alerta).
        let mut db = Database::open(&db_path).unwrap();
        db.migrate().unwrap();
        let past = Local::now().date_naive() - chrono::Duration::days(45);
        db.connection()
            .execute(
                "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha, estado, cuotas, frecuencia_pago)
                 VALUES ('Ana Atraso', 1000, 0.03, ?1, 'activo', 1, 'mensual')",
                [past.to_string()],
            )
            .unwrap();
        drop(db);

        // dry_run omite envío pero cuenta skipped.
        opts.test = false;
        opts.dry_run = true;
        let dry = run_with_endpoint(&opts, "http://127.0.0.1:1").unwrap();
        assert_eq!((dry.sent, dry.skipped, dry.failed), (0, 1, 0));

        // Envío real -> 1 enviado; segunda ejecución -> 1 omitido por deduplicación;
        // --force con error remoto -> 1 fallido.
        opts.dry_run = false;
        let ep = mock_onesignal(vec![
            ("200 OK", r#"{"id":"n-2"}"#),
            ("500 Internal Server Error", r#"{"errors":["boom"]}"#),
        ]);
        let first = run_with_endpoint(&opts, &ep).unwrap();
        assert_eq!((first.sent, first.skipped, first.failed), (1, 0, 0));
        let second = run_with_endpoint(&opts, &ep).unwrap();
        assert_eq!((second.sent, second.skipped, second.failed), (0, 1, 0));
        opts.force = true;
        let forced = run_with_endpoint(&opts, &ep).unwrap();
        assert_eq!((forced.sent, forced.skipped, forced.failed), (0, 0, 1));
    }
}
