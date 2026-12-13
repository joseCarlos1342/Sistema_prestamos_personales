//! Pruebas de integración del binario: argumentos, códigos de salida y
//! mensajes reales (sin mocks del proceso).

use std::path::Path;
use std::process::Command;

fn cli(db: &Path, args: &[&str]) -> std::process::Output {
    Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("--database")
        .arg(db)
        .arg("--backup-dir")
        .arg(db.parent().unwrap().join("backups"))
        .args(args)
        .output()
        .expect("el binario se ejecuta")
}

fn text(output: &std::process::Output) -> String {
    format!(
        "{}{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    )
}

#[test]
fn help_lists_commands() {
    let output = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("--help")
        .output()
        .unwrap();
    assert!(output.status.success());
    assert!(text(&output).contains("backup"));
}

#[test]
fn db_migrate_check_and_user_management() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    let output = cli(&db, &["db", "migrate"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Migraciones aplicadas"));

    let output = cli(&db, &["db", "check"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Integridad: ok"));

    // Alta leyendo la contraseña de stdin.
    let mut child = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("--database")
        .arg(&db)
        .args(["user", "create", "--username", "ana", "--bcrypt-cost", "4"])
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    {
        use std::io::Write;
        child
            .stdin
            .as_mut()
            .unwrap()
            .write_all(b"clave123456789\n")
            .unwrap();
    }
    let output = child.wait_with_output().unwrap();
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("ana"));

    let output = cli(&db, &["user", "list"]);
    assert!(output.status.success());
    let out = text(&output);
    assert!(out.contains("ana"));
    assert!(!out.contains("$2b$"), "nunca se imprime el hash");
}

#[test]
fn strict_check_fails_with_legacy_foreign_keys() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    {
        let conn = rusqlite::Connection::open(&db).unwrap();
        conn.execute_batch(
            "PRAGMA foreign_keys = OFF;
             INSERT INTO prestamos_riesgo (prestamo_id, nivel_riesgo, fecha_clasificacion)
             VALUES (9999, 'alto', '2024-01-01');",
        )
        .unwrap();
    }
    // Sin --strict avisa pero no falla (BD histórica con deuda preexistente).
    let output = cli(&db, &["db", "check"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Aviso"));
    // Con --strict exige cero violaciones.
    let output = cli(&db, &["db", "check", "--strict"]);
    assert!(!output.status.success());
}

#[test]
fn invalid_arguments_fail_with_message() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    let output = cli(&db, &["user", "reset2fa", "--username", "nadie"]);
    assert!(!output.status.success());
    assert!(text(&output).contains("no existe"));
    let output = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("comando-inventado")
        .output()
        .unwrap();
    assert!(!output.status.success());
}

#[test]
fn benchmark_runs_on_a_small_database() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    let output = cli(&db, &["bench", "balances", "--iterations", "2"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("per_iteration="));
}

#[test]
fn backup_lifecycle_from_the_binary() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    let env_key = "clave-de-pruebas-suficientemente-larga";
    let run = |args: &[&str]| {
        Command::new(env!("CARGO_BIN_EXE_loan-cli"))
            .arg("--database")
            .arg(&db)
            .arg("--backup-dir")
            .arg(dir.path().join("backups"))
            .args(args)
            .env("SECRET_KEY", env_key)
            .output()
            .unwrap()
    };
    let output = run(&["backup", "create"]);
    assert!(output.status.success(), "{}", text(&output));
    let filename = text(&output)
        .split_whitespace()
        .find(|word| word.ends_with(".db.enc"))
        .and_then(|path| path.rsplit('/').next())
        .expect("nombre del backup")
        .to_string();

    let output = run(&["backup", "list"]);
    assert!(output.status.success());
    assert!(text(&output).contains(&filename));

    let output = run(&["backup", "verify", &filename]);
    assert!(output.status.success(), "{}", text(&output));

    let output = run(&["backup", "delete", &filename, "--force"]);
    assert!(output.status.success(), "{}", text(&output));
    let output = run(&["backup", "verify", &filename]);
    assert!(!output.status.success(), "ya no existe");
}

#[test]
fn client_sync_and_user_reset_from_the_binary() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    {
        let conn = rusqlite::Connection::open(&db).unwrap();
        conn.execute(
            "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha)
             VALUES ('Ana Perez', 500, 0.03, '2024-01-01')",
            [],
        )
        .unwrap();
    }
    let output = cli(&db, &["client", "sync"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Clientes sincronizados"));

    let mut child = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("--database")
        .arg(&db)
        .args([
            "user",
            "reset-password",
            "--username",
            "ana",
            "--bcrypt-cost",
            "4",
        ])
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    {
        use std::io::Write;
        child
            .stdin
            .as_mut()
            .unwrap()
            .write_all(b"nuevaClave99\n")
            .unwrap();
    }
    let output = child.wait_with_output().unwrap();
    assert!(!output.status.success(), "ana no existe todavía");
}

#[test]
fn backup_delete_requires_force_and_prune_reports() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    let env_key = "clave-de-pruebas-suficientemente-larga";
    let run = |args: &[&str]| {
        Command::new(env!("CARGO_BIN_EXE_loan-cli"))
            .arg("--database")
            .arg(&db)
            .arg("--backup-dir")
            .arg(dir.path().join("backups"))
            .args(args)
            .env("SECRET_KEY", env_key)
            .output()
            .unwrap()
    };
    let output = run(&["backup", "create"]);
    assert!(output.status.success(), "{}", text(&output));
    let filename = text(&output)
        .split_whitespace()
        .find(|word| word.ends_with(".db.enc"))
        .and_then(|path| path.rsplit('/').next())
        .expect("nombre del backup")
        .to_string();
    // Sin --force no se borra.
    let output = run(&["backup", "delete", &filename]);
    assert!(!output.status.success());
    assert!(text(&output).contains("destructivo"));
    // Prune con retención negativa borra el recién creado y lo lista.
    let output = run(&["backup", "prune", "--days=-1"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Backups eliminados: 1"));
    assert!(text(&output).contains(&filename));
}

#[test]
fn user_reset_2fa_and_empty_list_from_the_binary() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    // Lista vacía en una BD recién migrada.
    let output = cli(&db, &["user", "list"]);
    assert!(output.status.success());
    assert!(text(&output).contains("No hay usuarios registrados"));

    // Alta y reseteo de 2FA.
    let mut child = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("--database")
        .arg(&db)
        .args(["user", "create", "--username", "ana", "--bcrypt-cost", "4"])
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    {
        use std::io::Write;
        child
            .stdin
            .as_mut()
            .unwrap()
            .write_all(b"clave123456789\n")
            .unwrap();
    }
    assert!(child.wait_with_output().unwrap().status.success());
    let output = cli(&db, &["user", "reset2fa", "--username", "ana"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("2FA desactivado"));
}

#[test]
fn backup_restore_roundtrip_from_the_binary() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    let env_key = "clave-de-pruebas-suficientemente-larga";
    let run = |args: &[&str]| {
        Command::new(env!("CARGO_BIN_EXE_loan-cli"))
            .arg("--database")
            .arg(&db)
            .arg("--backup-dir")
            .arg(dir.path().join("backups"))
            .args(args)
            .env("SECRET_KEY", env_key)
            .output()
            .unwrap()
    };
    let output = run(&["backup", "create"]);
    assert!(output.status.success(), "{}", text(&output));
    let filename = text(&output)
        .split_whitespace()
        .find(|word| word.ends_with(".db.enc"))
        .and_then(|path| path.rsplit('/').next())
        .unwrap()
        .to_string();

    let target = dir.path().join("restored.sqlite");
    let output = run(&[
        "backup",
        "restore",
        &filename,
        "--target",
        target.to_str().unwrap(),
    ]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Restaurado en"));
    // Sin --force no se pisa un destino existente.
    let output = run(&[
        "backup",
        "restore",
        &filename,
        "--target",
        target.to_str().unwrap(),
    ]);
    assert!(!output.status.success(), "destino existente sin --force");
    let output = run(&[
        "backup",
        "restore",
        &filename,
        "--target",
        target.to_str().unwrap(),
        "--force",
    ]);
    assert!(output.status.success(), "{}", text(&output));
    let conn = rusqlite::Connection::open(&target).unwrap();
    let tables: i64 = conn
        .query_row(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'",
            [],
            |row| row.get(0),
        )
        .unwrap();
    assert!(tables >= 20);

    // Un backup inexistente es un error claro.
    let output = run(&["backup", "verify", "secure_backup_inventado.db.enc"]);
    assert!(!output.status.success());
    // Listado sin backups en un directorio nuevo: informa, no falla.
    let empty = tempfile::tempdir().unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("--database")
        .arg(&db)
        .arg("--backup-dir")
        .arg(empty.path())
        .args(["backup", "list"])
        .env("SECRET_KEY", env_key)
        .output()
        .unwrap();
    assert!(output.status.success(), "{}", text(&output));
}

#[test]
fn dropbox_without_credentials_reports_error() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    let output = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("--database")
        .arg(&db)
        .args(["dropbox", "verify"])
        .env_remove("DROPBOX_REFRESH_TOKEN")
        .env_remove("DROPBOX_APP_KEY")
        .env_remove("DROPBOX_APP_SECRET")
        .output()
        .unwrap();
    assert!(!output.status.success());
    assert!(text(&output).to_lowercase().contains("dropbox"));
}

#[test]
fn maintenance_runs_from_the_binary() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    let output = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("--database")
        .arg(&db)
        .arg("--backup-dir")
        .arg(dir.path().join("backups"))
        .args([
            "maintenance",
            "--backup-retention-days",
            "30",
            "--logs-retention-days",
            "90",
        ])
        .env("SECRET_KEY", "clave-de-pruebas-suficientemente-larga")
        .output()
        .unwrap();
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Backup"));
}

/// Servidor HTTP mínimo: responde secuencialmente con cada cuerpo dado.
fn mock_server(
    responses: Vec<(&'static str, &'static str)>,
) -> (String, std::thread::JoinHandle<()>) {
    use std::io::{Read, Write};
    use std::net::TcpListener;
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let address = listener.local_addr().unwrap();
    let handle = std::thread::spawn(move || {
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
        }
    });
    (format!("http://{address}"), handle)
}

#[test]
fn dropbox_upload_and_verify_from_the_binary() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    let file = dir.path().join("backup.bin");
    std::fs::write(&file, b"contenido").unwrap();
    let run = |base: &str, args: &[&str], extra: Option<&std::path::Path>| {
        let mut command = Command::new(env!("CARGO_BIN_EXE_loan-cli"));
        command
            .arg("--database")
            .arg(&db)
            .arg("--backup-dir")
            .arg(dir.path().join("backups"))
            .args(args)
            .env("DROPBOX_APP_KEY", "key")
            .env("DROPBOX_APP_SECRET", "secret")
            .env("DROPBOX_REFRESH_TOKEN", "refresh")
            .env("DROPBOX_API_BASE", base)
            .env("DROPBOX_CONTENT_BASE", base);
        if let Some(path) = extra {
            command.arg(path).arg("/backups/x.bin");
        }
        command.output().unwrap()
    };

    let (base, handle) = mock_server(vec![
        ("200 OK", r#"{"access_token":"abc"}"#),
        ("200 OK", r#"{"name":"x.bin"}"#),
    ]);
    let output = run(&base, &["dropbox", "upload"], Some(&file));
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Subido a Dropbox: x.bin"));
    handle.join().unwrap();

    let (base, handle) = mock_server(vec![
        ("200 OK", r#"{"access_token":"abc"}"#),
        ("200 OK", r#"{"email":"ana@example.com"}"#),
    ]);
    let output = run(&base, &["dropbox", "verify"], None);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Conexión correcta: ana@example.com"));
    handle.join().unwrap();

    // Purga remota en Dropbox desde el binario.
    let (base, handle) = mock_server(vec![
        ("200 OK", r#"{"access_token":"abc"}"#),
        (
            "200 OK",
            r#"{"entries":[
                {".tag":"file","name":"secure_backup_20200101_000000.db.enc","path_display":"/backups/rust/secure_backup_20200101_000000.db.enc","server_modified":"2020-01-01T00:00:00Z"}
            ],"cursor":"c","has_more":false}"#,
        ),
        (
            "200 OK",
            r#"{"metadata":{"name":"secure_backup_20200101_000000.db.enc"}}"#,
        ),
    ]);
    let output = run(&base, &["dropbox", "prune", "--days", "15"], None);
    assert!(output.status.success(), "{}", text(&output));
    assert!(
        text(&output).contains("Backups eliminados en Dropbox: 1"),
        "{}",
        text(&output)
    );
    handle.join().unwrap();

    // Mantenimiento integrado con Dropbox (crea local + sube + purga >15 días).
    let (base, handle) = mock_server(vec![
        ("200 OK", r#"{"access_token":"abc"}"#),
        ("200 OK", r#"{"name":"secure_backup_nuevo.db.enc"}"#),
        ("200 OK", r#"{"access_token":"abc"}"#),
        (
            "200 OK",
            r#"{"entries":[
                {".tag":"file","name":"secure_backup_20200101_000000.db.enc","path_display":"/backups/rust/secure_backup_20200101_000000.db.enc","server_modified":"2020-01-01T00:00:00Z"}
            ],"cursor":"c","has_more":false}"#,
        ),
        (
            "200 OK",
            r#"{"metadata":{"name":"secure_backup_20200101_000000.db.enc"}}"#,
        ),
    ]);
    let output = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
        .arg("--database")
        .arg(&db)
        .arg("--backup-dir")
        .arg(dir.path().join("backups_dropbox"))
        .arg("--secret-key")
        .arg("clave-de-pruebas-suficientemente-larga")
        .args([
            "maintenance",
            "--backup-retention-days",
            "15",
            "--dropbox",
            "--dropbox-folder",
            "/backups/rust",
        ])
        .env("DROPBOX_APP_KEY", "key")
        .env("DROPBOX_APP_SECRET", "secret")
        .env("DROPBOX_REFRESH_TOKEN", "refresh")
        .env("DROPBOX_API_BASE", &base)
        .env("DROPBOX_CONTENT_BASE", &base)
        .output()
        .unwrap();
    assert!(output.status.success(), "{}", text(&output));
    let out = text(&output);
    assert!(
        out.contains("Subido a Dropbox: secure_backup_nuevo.db.enc"),
        "{out}"
    );
    assert!(
        out.contains("Backups antiguos eliminados en Dropbox: 1"),
        "{out}"
    );
    handle.join().unwrap();

    // Cuenta sin correo.
    let (base, handle) = mock_server(vec![
        ("200 OK", r#"{"access_token":"abc"}"#),
        ("200 OK", r#"{}"#),
    ]);
    let output = run(&base, &["dropbox", "verify"], None);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Conexión correcta."));
    handle.join().unwrap();
}

#[test]
fn user_reset_password_success_from_the_binary() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    let run_with_stdin = |args: &[&str], stdin: &str| {
        use std::io::Write;
        let mut child = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
            .arg("--database")
            .arg(&db)
            .args(args)
            .stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::piped())
            .spawn()
            .unwrap();
        child
            .stdin
            .as_mut()
            .unwrap()
            .write_all(stdin.as_bytes())
            .unwrap();
        child.wait_with_output().unwrap()
    };
    let output = run_with_stdin(
        &["user", "create", "--username", "ana", "--bcrypt-cost", "4"],
        "clave123456789\n",
    );
    assert!(output.status.success(), "{}", text(&output));
    let output = run_with_stdin(
        &[
            "user",
            "reset-password",
            "--username",
            "ana",
            "--bcrypt-cost",
            "4",
        ],
        "nuevaClave99\n",
    );
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Contraseña restablecida para ana"));
    // Sin contraseña por stdin se informa el error.
    let output = run_with_stdin(
        &[
            "user",
            "reset-password",
            "--username",
            "ana",
            "--bcrypt-cost",
            "4",
        ],
        "\n",
    );
    assert!(!output.status.success());
    assert!(text(&output).contains("no se recibió contraseña"));
}

#[test]
fn user_password_input_and_hash_errors() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());
    let run = |args: &[&str], stdin: &[u8]| {
        use std::io::Write;
        let mut child = Command::new(env!("CARGO_BIN_EXE_loan-cli"))
            .arg("--database")
            .arg(&db)
            .args(args)
            .stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::piped())
            .spawn()
            .unwrap();
        child.stdin.as_mut().unwrap().write_all(stdin).unwrap();
        child.wait_with_output().unwrap()
    };
    // Coste bcrypt fuera de rango al crear.
    let output = run(
        &[
            "user",
            "create",
            "--username",
            "ana",
            "--bcrypt-cost",
            "100",
        ],
        b"clave123456789\n",
    );
    assert!(!output.status.success());
    assert!(
        text(&output).contains("no se pudo hashear"),
        "{}",
        text(&output)
    );
    // Alta válida y coste inválido al restablecer.
    assert!(
        run(
            &["user", "create", "--username", "ana", "--bcrypt-cost", "4"],
            b"clave123456789\n"
        )
        .status
        .success()
    );
    let output = run(
        &[
            "user",
            "reset-password",
            "--username",
            "ana",
            "--bcrypt-cost",
            "100",
        ],
        b"nuevaClave99\n",
    );
    assert!(!output.status.success());
    assert!(
        text(&output).contains("no se pudo hashear"),
        "{}",
        text(&output)
    );
    // Entrada que no es UTF-8 válido: error de lectura controlado.
    let output = run(
        &["user", "create", "--username", "beto", "--bcrypt-cost", "4"],
        &[0xFF, 0x0A],
    );
    assert!(!output.status.success());
    assert!(
        text(&output).contains("no se pudo leer"),
        "{}",
        text(&output)
    );
}

#[test]
fn db_check_fails_on_integrity_problems() {
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    {
        let conn = rusqlite::Connection::open(&db).unwrap();
        conn.execute_batch(
            "CREATE TABLE t (x INTEGER);
             INSERT INTO t VALUES (1), (2), (3);
             CREATE INDEX i ON t(x);",
        )
        .unwrap();
        // Deja la página del índice huérfana: integrity_check la reporta.
        conn.execute_batch("PRAGMA writable_schema=ON; DELETE FROM sqlite_master WHERE name='i';")
            .unwrap();
    }
    let output = cli(&db, &["db", "check"]);
    assert!(!output.status.success());
    assert!(
        text(&output).contains("no pasó la verificación de integridad"),
        "{}",
        text(&output)
    );
}

#[test]
fn audit_chain_rollback_and_admin_commands_from_the_binary() {
    const SECRET: &str = "clave-de-pruebas-suficientemente-larga";
    let dir = tempfile::tempdir().unwrap();
    let db = dir.path().join("db.sqlite");
    assert!(cli(&db, &["db", "migrate"]).status.success());

    // Dos administradores heredados: se conserva solo el indicado.
    loan_cli::users::create(&db, "ana", "clave123456789", 4, true).unwrap();
    loan_cli::users::create(&db, "beto", "clave123456789", 4, true).unwrap();
    let output = cli(&db, &["user", "demote-all-admins", "--keep", "ana"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Administradores retirados: 1"));

    // Un evento encadenado (con clave) y su verificación desde el CLI.
    {
        let dbh = loan_storage::db::Database::open(&db).unwrap();
        dbh.set_audit_key_from_secret(SECRET);
        let mut event = loan_storage::user_repo::SecurityLogEntry::new(
            "login",
            chrono::NaiveDateTime::parse_from_str("2026-12-11 10:00:00", "%Y-%m-%d %H:%M:%S")
                .unwrap(),
        );
        event.details = "evento de prueba".into();
        loan_storage::user_repo::UserRepository::new(dbh.connection())
            .log_security_event(&event)
            .unwrap();
    }
    let output = cli(&db, &["--secret-key", SECRET, "db", "audit-verify"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("Rupturas: 0"), "{}", text(&output));

    // Manipular el evento hace fallar la verificación.
    {
        let conn = rusqlite::Connection::open(&db).unwrap();
        conn.execute(
            "UPDATE security_logs SET details = 'manipulado' WHERE hmac IS NOT NULL",
            [],
        )
        .unwrap();
    }
    let output = cli(&db, &["--secret-key", SECRET, "db", "audit-verify"]);
    assert!(!output.status.success());
    assert!(text(&output).contains("Rupturas: 1"), "{}", text(&output));

    // Preparación para Python: reubica la mora sin borrar nada.
    {
        let conn = rusqlite::Connection::open(&db).unwrap();
        conn.execute(
            "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha, estado)
             VALUES ('Ana', 1000, 0.03, '2024-01-01', 'activo')",
            [],
        )
        .unwrap();
        conn.execute(
            "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_interes, monto_interes_mora)
             VALUES (1, 100, '2024-02-01', 'total', 60, 40)",
            [],
        )
        .unwrap();
    }
    let output = cli(&db, &["db", "python-compat"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("1 abono(s)"), "{}", text(&output));
    assert!(text(&output).contains("contraseña(s)"), "{}", text(&output));

    // Re-cifrado de 2FA: un secreto heredado en claro pasa a v2.
    {
        let conn = rusqlite::Connection::open(&db).unwrap();
        conn.execute(
            "UPDATE usuarios SET totp_secret = 'JBSWY3DPEHPK3PXP' WHERE username = 'ana'",
            [],
        )
        .unwrap();
    }
    let output = cli(&db, &["--secret-key", SECRET, "user", "reencrypt2fa"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(
        text(&output).contains("re-cifrados: 1"),
        "{}",
        text(&output)
    );

    // Con secretos v2:, python-compat exige SECRET_KEY y los reconvierte a Fernet heredado.
    let output = cli(&db, &["db", "python-compat"]);
    assert!(!output.status.success(), "{}", text(&output));
    assert!(text(&output).contains("SECRET_KEY"), "{}", text(&output));

    let output = cli(&db, &["--secret-key", SECRET, "db", "python-compat"]);
    assert!(output.status.success(), "{}", text(&output));
    assert!(
        text(&output).contains("1 secreto(s) 2FA reconciliados"),
        "{}",
        text(&output)
    );
}
