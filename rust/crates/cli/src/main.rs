use std::path::PathBuf;

use clap::{Parser, Subcommand};
use loan_cli::backup::BackupManager;
use loan_cli::dropbox::{DropboxClient, DropboxConfig};
use loan_cli::error::CliError;
use loan_cli::maintenance::{self, MaintenanceOptions};

#[derive(Parser)]
#[command(
    name = "loan-cli",
    version,
    about = "Operación y mantenimiento del sistema de préstamos"
)]
struct Cli {
    /// Ruta de la base de datos.
    #[arg(
        long,
        global = true,
        env = "DATABASE_PATH",
        default_value = "database.sqlite"
    )]
    database: PathBuf,
    /// Directorio de backups.
    #[arg(
        long,
        global = true,
        env = "BACKUP_DIR",
        default_value = "secure_backups"
    )]
    backup_dir: PathBuf,
    /// Clave Fernet de backup (máxima prioridad).
    #[arg(long, global = true, env = "BACKUP_KEY", hide_env_values = true)]
    backup_key: Option<String>,
    /// Secreto de la aplicación (solo se usa para derivar la clave heredada).
    #[arg(long, global = true, env = "SECRET_KEY", hide_env_values = true)]
    secret_key: Option<String>,
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Gestión de backups cifrados.
    Backup {
        #[command(subcommand)]
        command: BackupCommand,
    },
    /// Mantenimiento periódico (backup local/Dropbox + retención + limpiezas).
    Maintenance {
        /// Ejecutar optimización de BD (solo sin tráfico).
        #[arg(long)]
        optimize: bool,
        /// Días de retención de backups (local y Dropbox).
        #[arg(long, default_value_t = 15)]
        backup_retention_days: i64,
        /// Días de retención de logs.
        #[arg(long, default_value_t = 90)]
        logs_retention_days: i64,
        /// Subir el backup cifrado a Dropbox y purgar copias remotas vencidas.
        #[arg(long)]
        dropbox: bool,
        /// Carpeta remota en Dropbox para backups cifrados.
        #[arg(
            long,
            env = "DROPBOX_BACKUP_FOLDER",
            default_value = loan_cli::dropbox::DEFAULT_BACKUP_FOLDER
        )]
        dropbox_folder: String,
    },
    /// Integración con Dropbox.
    Dropbox {
        #[command(subcommand)]
        command: DropboxCommand,
    },
    /// Base de datos: migraciones y verificación.
    Db {
        #[command(subcommand)]
        command: DbCommand,
    },
    /// Usuarios: alta segura y listado.
    User {
        #[command(subcommand)]
        command: UserCommand,
    },
    /// Clientes: sincronización de agregados desde préstamos.
    Client {
        #[command(subcommand)]
        command: ClientCommand,
    },
    /// Benchmarks reproducibles del motor financiero.
    Bench {
        #[command(subcommand)]
        command: BenchCommand,
    },
    /// Evaluación, simulación y recálculo del puntaje crediticio v2.
    Risk {
        #[command(subcommand)]
        command: RiskCommand,
    },
    /// Avisos push de pagos pendientes (OneSignal).
    Notify {
        /// App ID de OneSignal (público).
        #[arg(long, env = "ONESIGNAL_APP_ID")]
        app_id: String,
        /// REST API key de OneSignal (secreta).
        #[arg(long, env = "ONESIGNAL_REST_API_KEY", hide_env_values = true)]
        api_key: String,
        /// URL que abre la notificación al pulsarla.
        #[arg(
            long,
            env = "ONESIGNAL_NOTIFICATION_URL",
            default_value = "https://vps30781.cubepath.net/alertas"
        )]
        url: String,
        /// Días de anticipación además de hoy y las cuotas vencidas (para el admin).
        #[arg(long, default_value_t = 0)]
        window_days: i64,
        /// Días de anticipación para recordatorios push enviados a clientes PWA.
        #[arg(long, default_value_t = 3)]
        client_window_days: i64,
        /// Desactiva los recordatorios push dirigidos a clientes PWA.
        #[arg(long)]
        no_client_reminders: bool,
        /// No envía nada: muestra los avisos que se enviarían.
        #[arg(long)]
        dry_run: bool,
        /// Reenvía aunque ya se haya avisado hoy.
        #[arg(long)]
        force: bool,
        /// Envía una notificación de prueba.
        #[arg(long)]
        test: bool,
    },
}

#[derive(Subcommand)]
enum BenchCommand {
    /// Mide el cálculo de saldos de toda la cartera.
    Balances {
        #[arg(long, default_value_t = 50)]
        iterations: u32,
    },
}

#[derive(Subcommand)]
enum RiskCommand {
    /// Simula (solo lectura) el puntaje y cupo v2 frente al estado almacenado.
    Simulate {
        /// Oculta nombres reales de clientes (Cliente #01, #02...).
        #[arg(long)]
        anonymize: bool,
    },
    /// Recalcula y persiste los puntajes crediticios v2 de todos los clientes.
    Recalc,
}

#[derive(Subcommand)]
enum ClientCommand {
    /// Crea los clientes que faltan y refresca sus estadísticas.
    Sync,
}

#[derive(Subcommand)]
enum UserCommand {
    /// Crea un usuario (la contraseña se lee de la entrada estándar).
    Create {
        #[arg(long)]
        username: String,
        /// Coste de bcrypt.
        #[arg(long, default_value_t = 12)]
        bcrypt_cost: u32,
        /// Concede rol de administrador (el primer usuario lo es siempre).
        #[arg(long)]
        admin: bool,
    },
    /// Lista usuarios (sin hashes ni secretos).
    List,
    /// Restablece la contraseña (se lee de stdin) y revoca sesiones.
    ResetPassword {
        #[arg(long)]
        username: String,
        #[arg(long, default_value_t = 12)]
        bcrypt_cost: u32,
    },
    /// Desactiva el 2FA de un usuario y revoca sus sesiones.
    Reset2fa {
        #[arg(long)]
        username: String,
    },
    /// Retira el rol de administrador a todos salvo al indicado (tras migrar
    /// desde el sistema original, que concedía administración a toda sesión).
    DemoteAllAdmins {
        /// Usuario que conserva el rol (debe ser administrador activo).
        #[arg(long)]
        keep: String,
    },
    /// Re-cifra los secretos 2FA heredados al formato actual (requiere
    /// SECRET_KEY).
    Reencrypt2fa,
}

#[derive(Subcommand)]
enum BackupCommand {
    /// Crea un backup cifrado.
    Create {
        /// No escribir el archivo .meta.
        #[arg(long)]
        no_metadata: bool,
        /// Nivel de compresión (1-9).
        #[arg(long, default_value_t = 6)]
        level: u32,
    },
    /// Lista backups.
    List,
    /// Verifica que un backup se descifra y restaura.
    Verify { filename: String },
    /// Restaura un backup.
    Restore {
        filename: String,
        /// Destino (por defecto la base de datos configurada).
        #[arg(long)]
        target: Option<PathBuf>,
        /// Sobrescribir el destino si existe.
        #[arg(long)]
        force: bool,
    },
    /// Elimina un backup.
    Delete {
        filename: String,
        #[arg(long)]
        force: bool,
    },
    /// Elimina backups antiguos.
    Prune {
        #[arg(long, default_value_t = 30)]
        days: i64,
    },
}

#[derive(Subcommand)]
enum DropboxCommand {
    /// Sube un archivo a Dropbox.
    Upload {
        local: PathBuf,
        /// Ruta remota (p. ej. /backups/backup.sqlite.gz).
        remote: String,
    },
    /// Verifica las credenciales y la conexión.
    Verify,
    /// Elimina backups cifrados antiguos de una carpeta en Dropbox.
    Prune {
        /// Carpeta remota en Dropbox.
        #[arg(
            long,
            env = "DROPBOX_BACKUP_FOLDER",
            default_value = loan_cli::dropbox::DEFAULT_BACKUP_FOLDER
        )]
        folder: String,
        /// Días de retención de backups remotos.
        #[arg(long, default_value_t = 15)]
        days: i64,
    },
}

#[derive(Subcommand)]
enum DbCommand {
    /// Aplica migraciones pendientes.
    Migrate,
    /// Verifica integridad y claves foráneas.
    /// Verifica integridad. Las violaciones de FK históricas avisan pero no
    /// fallan salvo con --strict.
    Check {
        #[arg(long)]
        strict: bool,
    },
    /// Verifica la cadena HMAC de la auditoría (requiere SECRET_KEY).
    AuditVerify,
    /// Prepara la BD para volver al sistema Python (reconcilia mora,
    /// `password_hash` TEXT→BLOB y secretos 2FA `v2:`→Fernet heredado con
    /// SECRET_KEY). No borra datos.
    PythonCompat,
}

fn run(cli: Cli) -> Result<(), CliError> {
    match cli.command {
        Command::Backup { command } => {
            let manager = BackupManager::new(
                &cli.database,
                &cli.backup_dir,
                cli.secret_key.as_deref(),
                cli.backup_key.as_deref(),
            )?;
            match command {
                BackupCommand::Create { no_metadata, level } => {
                    let created = manager.create(!no_metadata, level)?;
                    println!("Backup creado: {}", created.path.display());
                    println!("Tamaño: {} bytes", created.size_bytes);
                    println!(
                        "Tablas: {} · Registros: {}",
                        created.metadata.table_count, created.metadata.record_count
                    );
                }
                BackupCommand::List => {
                    let entries = manager.list()?;
                    if entries.is_empty() {
                        println!("No hay backups disponibles.");
                    }
                    for entry in entries {
                        println!(
                            "{} · {} bytes · {}",
                            entry.filename, entry.size_bytes, entry.created_at
                        );
                    }
                }
                BackupCommand::Verify { filename } => {
                    let outcome = manager.verify(&filename)?;
                    println!(
                        "Backup válido: {} · integridad {} · {} tablas · {} registros",
                        filename, outcome.integrity, outcome.table_count, outcome.record_count
                    );
                }
                BackupCommand::Restore {
                    filename,
                    target,
                    force,
                } => {
                    let outcome = manager.restore(&filename, target.as_deref(), force)?;
                    println!(
                        "Restaurado en {} · integridad {} · {} tablas · {} registros",
                        outcome.restored_path.display(),
                        outcome.integrity,
                        outcome.table_count,
                        outcome.record_count
                    );
                }
                BackupCommand::Delete { filename, force } => {
                    if !force {
                        return Err(CliError::Config(
                            "borrar un backup es destructivo: repita con --force".into(),
                        ));
                    }
                    manager.delete(&filename)?;
                    println!("Backup eliminado: {filename}");
                }
                BackupCommand::Prune { days } => {
                    let deleted = manager.prune(days)?;
                    println!("Backups eliminados: {}", deleted.len());
                    for name in deleted {
                        println!("- {name}");
                    }
                }
            }
        }
        Command::Maintenance {
            optimize,
            backup_retention_days,
            logs_retention_days,
            dropbox,
            dropbox_folder,
        } => {
            let report = maintenance::run(&MaintenanceOptions {
                database_path: cli.database,
                backup_dir: cli.backup_dir,
                secret_key: cli.secret_key,
                backup_key: cli.backup_key,
                backup_retention_days,
                optimize,
                logs_retention_days,
                dropbox_folder: dropbox.then_some(dropbox_folder),
            })?;
            if let Some(backup) = report.backup {
                println!("Backup: {} ({} bytes)", backup.filename, backup.size_bytes);
            }
            println!(
                "Backups antiguos eliminados: {}",
                report.pruned_backups.len()
            );
            if let Some(uploaded) = report.dropbox_uploaded {
                println!("Subido a Dropbox: {uploaded}");
                println!(
                    "Backups antiguos eliminados en Dropbox: {}",
                    report.dropbox_pruned.len()
                );
            }
            println!("Optimización ejecutada: {}", report.optimized);
            println!("Logs eliminados: {}", report.deleted_logs);
            println!("Sesiones eliminadas: {}", report.deleted_sessions);
            println!(
                "Eventos de rate limit eliminados: {}",
                report.deleted_rate_events
            );
            println!("Puntajes actualizados: {}", report.updated_scores);
        }
        Command::Dropbox { command } => {
            let client = DropboxClient::new(DropboxConfig::from_env()?)?;
            match command {
                DropboxCommand::Upload { local, remote } => {
                    let name = client.upload(&local, &remote)?;
                    println!("Subido a Dropbox: {name}");
                }
                DropboxCommand::Verify => match client.current_account()? {
                    Some(email) => println!("Conexión correcta: {email}"),
                    None => println!("Conexión correcta."),
                },
                DropboxCommand::Prune { folder, days } => {
                    let deleted = client.prune_folder(&folder, days, None)?;
                    println!("Backups eliminados en Dropbox: {}", deleted.len());
                    for name in deleted {
                        println!("- {name}");
                    }
                }
            }
        }
        Command::Db { command } => match command {
            DbCommand::Migrate => {
                let applied = loan_cli::db::migrate(&cli.database)?;
                println!("Migraciones aplicadas: {applied}");
            }
            DbCommand::Check { strict } => {
                let check = loan_cli::db::check(&cli.database)?;
                println!("Integridad: {}", check.integrity);
                println!("Violaciones de FK: {}", check.foreign_key_violations);
                println!("Tablas: {}", check.tables);
                for (table, rowid, parent, _) in &check.violations {
                    println!("  · {table} fila {rowid} referencia {parent} inexistente");
                }
                if check.integrity != "ok" {
                    return Err(CliError::Config(
                        "la base de datos no pasó la verificación de integridad".into(),
                    ));
                }
                if check.foreign_key_violations > 0 {
                    if strict {
                        return Err(CliError::Config("hay violaciones de FK (--strict)".into()));
                    }
                    println!(
                        "Aviso: violaciones de FK preexistentes; la aplicación las tolera. \
                         Corrígelas con backup previo o usa --strict para exigir cero."
                    );
                }
            }
            DbCommand::AuditVerify => {
                let secret = cli.secret_key.as_deref().ok_or_else(|| {
                    CliError::Config("SECRET_KEY es necesaria para verificar la auditoría".into())
                })?;
                let status = loan_cli::db::audit_verify(&cli.database, secret)?;
                if !status.key_configured {
                    return Err(CliError::Config(
                        "no se pudo configurar la clave de auditoría".into(),
                    ));
                }
                println!("Registros verificados: {}", status.checked);
                println!("Sin verificar (sin clave): {}", status.unverifiable);
                println!("Rupturas: {}", status.broken.len());
                for broken in &status.broken {
                    println!(
                        "  · {} fila {} ({})",
                        broken.table, broken.id, broken.reason
                    );
                }
                if !status.broken.is_empty() {
                    return Err(CliError::Config(
                        "la cadena de auditoría no verifica".into(),
                    ));
                }
            }
            DbCommand::PythonCompat => {
                let summary =
                    loan_cli::db::reconcile_for_python(&cli.database, cli.secret_key.as_deref())?;
                println!(
                    "Preparado para Python: {} abono(s), {} condonación(es), \
                     {} contraseña(s) y {} secreto(s) 2FA reconciliados.",
                    summary.payments,
                    summary.condonations,
                    summary.password_hashes,
                    summary.totp_secrets
                );
            }
        },
        Command::Bench { command } => match command {
            BenchCommand::Balances { iterations } => {
                let result = loan_cli::benchmark::balances(&cli.database, iterations)?;
                println!(
                    "rust iterations={} loans={} elapsed={:.6}s per_iteration={:.6}s checksum={}",
                    result.iterations,
                    result.loans,
                    result.elapsed.as_secs_f64(),
                    result.per_iteration.as_secs_f64(),
                    result.checksum
                );
            }
        },
        Command::Risk { command } => {
            let db = loan_storage::db::Database::open(&cli.database)?;
            let today = chrono::Local::now().date_naive();
            match command {
                RiskCommand::Simulate { anonymize } => {
                    let clients =
                        loan_app::client_service::ClientService::list(db.connection(), 10_000, 0)?;
                    let policy = loan_app::risk_service::RiskService::load_policy(db.connection());
                    println!(
                        "{:<14} | {:>5} | {:>5} | {:<11} | {:>3} | {:>3} | {:>4} | {:>12} | {:>12} | Estado / Motivo",
                        "Cliente",
                        "Ant.",
                        "Nuevo",
                        "Banda",
                        "Pag",
                        "Act",
                        "Mora",
                        "Cap.Pend.",
                        "Cupo v2",
                    );
                    println!("{}", "-".repeat(115));
                    let mut eligible_count = 0usize;
                    let mut total_suggested = 0.0_f64;
                    for (idx, client) in clients.iter().enumerate() {
                        let profile = loan_app::risk_service::RiskService::build_credit_profile(
                            db.connection(),
                            client,
                            today,
                            &policy,
                        )?;
                        let breakdown =
                            loan_domain::scoring::compute_credit_score(&profile, &policy);
                        let limit = loan_domain::scoring::compute_credit_limit(
                            &profile, &breakdown, &policy,
                        );
                        if limit.eligible {
                            eligible_count += 1;
                            total_suggested += limit.suggested;
                        }
                        let label = if anonymize {
                            format!("Cliente #{:02}", idx + 1)
                        } else {
                            client.name.chars().take(14).collect()
                        };
                        let note = if let Some(ref reason) = limit.block_reason {
                            format!("BLOQ: {reason}")
                        } else if !limit.eligible {
                            format!(
                                "{:.2}x (cupo cubierto por saldo)",
                                limit.effective_multiplier
                            )
                        } else if limit.limited_by_liquidity {
                            format!(
                                "{:.2}x (caja; pers. ${:.0})",
                                limit.effective_multiplier, limit.personal_available
                            )
                        } else if limit.growth_frozen {
                            format!("{:.2}x (pausa refi/cond)", limit.effective_multiplier)
                        } else {
                            format!("{:.2}x OK", limit.effective_multiplier)
                        };
                        println!(
                            "{:<14} | {:>5} | {:>5} | {:<11} | {:>3} | {:>3} | {:>4} | {:>12.0} | {:>12.0} | {}",
                            label,
                            client.credit_score,
                            breakdown.score,
                            breakdown.band.label(),
                            profile.clean_paid_loans,
                            profile.active_loans,
                            profile.max_days_overdue,
                            profile.real_active_capital,
                            limit.suggested,
                            note,
                        );
                    }
                    println!("{}", "-".repeat(115));
                    println!(
                        "Total clientes: {} · Aptos hoy: {} · Suma cupos sugeridos: ${:.0}",
                        clients.len(),
                        eligible_count,
                        total_suggested
                    );
                }
                RiskCommand::Recalc => {
                    let updated = loan_app::risk_service::RiskService::recalculate_all(
                        db.connection(),
                        today,
                    )?;
                    println!("Puntajes recalculados y actualizados: {updated}");
                }
            }
        }
        Command::Notify {
            app_id,
            api_key,
            url,
            window_days,
            client_window_days,
            no_client_reminders,
            dry_run,
            force,
            test,
        } => {
            let report = loan_cli::notify::run(&loan_cli::notify::NotifyOptions {
                database_path: cli.database,
                app_id,
                api_key,
                url,
                window_days,
                client_window_days,
                send_client_reminders: !no_client_reminders,
                dry_run,
                force,
                test,
            })?;
            println!(
                "Avisos enviados: {} · omitidos: {} · fallidos: {}",
                report.sent, report.skipped, report.failed
            );
            if report.failed > 0 {
                return Err(CliError::Remote(format!(
                    "{} aviso(s) no se pudieron enviar",
                    report.failed
                )));
            }
        }
        Command::Client { command } => match command {
            ClientCommand::Sync => {
                let processed = loan_cli::clients::sync(&cli.database)?;
                println!("Clientes sincronizados: {processed}");
            }
        },
        Command::User { command } => match command {
            UserCommand::Create {
                username,
                bcrypt_cost,
                admin,
            } => {
                eprintln!("Introduce la contraseña (se lee de stdin):");
                let password = loan_cli::users::read_password_from_stdin()?;
                let id = loan_cli::users::create(
                    &cli.database,
                    &username,
                    &password,
                    bcrypt_cost,
                    admin,
                )?;
                println!("Usuario creado: {username} (id {id})");
            }
            UserCommand::ResetPassword {
                username,
                bcrypt_cost,
            } => {
                eprintln!("Introduce la nueva contraseña (se lee de stdin):");
                let password = loan_cli::users::read_password_from_stdin()?;
                loan_cli::users::reset_password(&cli.database, &username, &password, bcrypt_cost)?;
                println!("Contraseña restablecida para {username} (sesiones revocadas).");
            }
            UserCommand::Reset2fa { username } => {
                loan_cli::users::reset_two_factor(&cli.database, &username)?;
                println!("2FA desactivado para {username} (sesiones revocadas).");
            }
            UserCommand::DemoteAllAdmins { keep } => {
                let demoted = loan_cli::users::demote_all_admins(&cli.database, &keep)?;
                println!("Administradores retirados: {demoted} (se conserva {keep}).");
            }
            UserCommand::Reencrypt2fa => {
                let secret = cli.secret_key.as_deref().ok_or_else(|| {
                    CliError::Config("SECRET_KEY es necesaria para re-cifrar el 2FA".into())
                })?;
                let updated = loan_cli::users::reencrypt_two_factor_secrets(&cli.database, secret)?;
                println!("Secretos 2FA re-cifrados: {updated}.");
            }
            UserCommand::List => {
                let users = loan_cli::users::list(&cli.database)?;
                if users.is_empty() {
                    println!("No hay usuarios registrados.");
                }
                for user in users {
                    println!(
                        "{} · {} · activo: {} · 2FA: {}",
                        user.id, user.username, user.is_active, user.totp_enabled
                    );
                }
            }
        },
    }
    Ok(())
}

fn main() {
    let cli = Cli::parse();
    if let Err(error) = run(cli) {
        eprintln!("error: {error}");
        std::process::exit(1);
    }
}
