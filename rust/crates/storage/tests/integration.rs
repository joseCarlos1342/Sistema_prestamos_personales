//! Pruebas de integración de la capa de persistencia.

use chrono::NaiveDate;
use loan_domain::entities::{Frequency, LoanStatus, PaymentKind};
use loan_domain::money::{Money, Rate};
use loan_storage::client_repo::ClientRepository;
use loan_storage::config_repo::ConfigRepository;
use loan_storage::db::Database;
use loan_storage::loan_repo::{CondonationKind, LoanFilter, LoanOrder, LoanRepository, NewLoan};
use loan_storage::log_repo::LogRepository;
use loan_storage::payment_repo::{NewPayment, PaymentRepository};
use rust_decimal::Decimal;
use std::str::FromStr;

fn today() -> NaiveDate {
    NaiveDate::from_ymd_opt(2026, 12, 8).unwrap()
}

fn date(y: i32, m: u32, d: u32) -> NaiveDate {
    NaiveDate::from_ymd_opt(y, m, d).unwrap()
}

fn dec(text: &str) -> Decimal {
    Decimal::from_str(text).unwrap()
}

fn money(text: &str) -> Money {
    Money::parse(text).unwrap()
}

fn database() -> Database {
    let mut db = Database::open_in_memory().unwrap();
    db.migrate().unwrap();
    db
}

fn new_loan() -> NewLoan {
    NewLoan {
        client_name: "Ana Pérez".into(),
        principal: money("1000.00"),
        monthly_rate: Rate::new(dec("0.03")),
        start_date: date(2024, 1, 1),
        notes: "préstamo de prueba".into(),
        installments: Some(10),
        frequency: Frequency::Monthly,
        due_date: Some(date(2024, 2, 1)),
        status: LoanStatus::Active,
    }
}

fn new_payment(loan_id: i64) -> NewPayment {
    NewPayment {
        loan_id,
        amount: money("100.00"),
        date: date(2024, 1, 31),
        kind: PaymentKind::Total,
        notes: "abono".into(),
        capital: money("70.00"),
        interest: money("30.00"),
        late_interest: Money::ZERO,
        extra_interest: Money::ZERO,
    }
}

#[test]
fn loan_crud_roundtrip() {
    let db = database();
    let repo = LoanRepository::new(db.connection());
    let id = repo.create(&new_loan()).unwrap();
    assert!(id > 0);

    let loan = repo.get(id).unwrap().expect("préstamo creado");
    assert_eq!(loan.client_name, "Ana Pérez");
    assert_eq!(loan.principal, money("1000"));
    assert_eq!(loan.monthly_rate.value(), dec("0.03"));
    assert_eq!(loan.start_date, date(2024, 1, 1));
    assert_eq!(loan.frequency, Frequency::Monthly);
    assert_eq!(loan.status, LoanStatus::Active);
    assert_eq!(loan.installments, Some(10));

    let mut updated = loan.clone();
    updated.notes = "otra nota".into();
    updated.principal = money("1200.00");
    assert!(repo.update(&updated).unwrap());
    let reloaded = repo.get(id).unwrap().unwrap();
    assert_eq!(reloaded.principal, money("1200"));
    assert_eq!(reloaded.notes, "otra nota");

    assert!(
        repo.transition_status(id, LoanStatus::Active, LoanStatus::Paid)
            .unwrap()
    );
    assert!(
        !repo
            .transition_status(id, LoanStatus::Active, LoanStatus::Paid)
            .unwrap()
    );
    assert_eq!(repo.get(id).unwrap().unwrap().status, LoanStatus::Paid);

    assert!(repo.delete(id).unwrap());
    assert!(repo.get(id).unwrap().is_none());
}

#[test]
fn loan_filters_and_orders() {
    let db = database();
    let repo = LoanRepository::new(db.connection());
    let first = repo.create(&new_loan()).unwrap();
    let mut second_data = new_loan();
    second_data.client_name = "Beto Ruiz".into();
    second_data.principal = money("500.00");
    second_data.start_date = date(2024, 6, 1);
    let second = repo.create(&second_data).unwrap();

    let all = repo.list(&LoanFilter::default()).unwrap();
    assert_eq!(all.len(), 2);
    assert_eq!(all[0].id, second, "orden por fecha reciente por defecto");

    let by_client = repo
        .list(&LoanFilter {
            client: Some("Ana Pérez".into()),
            ..Default::default()
        })
        .unwrap();
    assert_eq!(by_client.len(), 1);
    assert_eq!(by_client[0].id, first);

    let by_amount = repo
        .list(&LoanFilter {
            order: LoanOrder::AmountDesc,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(by_amount[0].id, first);

    assert_eq!(repo.count(&LoanFilter::default()).unwrap(), 2);
    assert_eq!(repo.all_ids().unwrap(), vec![first, second]);
}

#[test]
fn condonations_are_optimistic_and_resettable() {
    let db = database();
    let repo = LoanRepository::new(db.connection());
    let id = repo.create(&new_loan()).unwrap();

    assert!(
        repo.add_condonation(id, CondonationKind::Interest, money("10.00"), Money::ZERO)
            .unwrap()
    );
    // El valor anterior ya no coincide: la segunda aplicación debe fallar.
    assert!(
        !repo
            .add_condonation(id, CondonationKind::Interest, money("5.00"), Money::ZERO)
            .unwrap()
    );
    assert!(
        repo.add_condonation(id, CondonationKind::Interest, money("5.00"), money("10.00"))
            .unwrap()
    );

    let condoned = repo.condonations(id).unwrap();
    assert_eq!(condoned.interest, money("15.00"));

    assert!(
        repo.reset_condonations(id, Some(CondonationKind::Interest))
            .unwrap()
    );
    assert_eq!(repo.condonations(id).unwrap().interest, Money::ZERO);
}

#[test]
fn payments_roundtrip_and_totals() {
    let db = database();
    let loans = LoanRepository::new(db.connection());
    let payments = PaymentRepository::new(db.connection());
    let loan_id = loans.create(&new_loan()).unwrap();

    let payment_id = payments.insert(&new_payment(loan_id)).unwrap();
    let mut extra = new_payment(loan_id);
    extra.date = date(2024, 2, 15);
    extra.amount = money("50.00");
    extra.kind = PaymentKind::Interest;
    extra.capital = Money::ZERO;
    extra.interest = money("50.00");
    payments.insert(&extra).unwrap();

    let listed = payments.list_by_loan(loan_id).unwrap();
    assert_eq!(listed.len(), 2);
    assert_eq!(listed[0].date, date(2024, 2, 15), "más reciente primero");

    let entries = payments.entries_by_loan(loan_id).unwrap();
    assert_eq!(entries.len(), 2);
    assert_eq!(entries[0].date, date(2024, 1, 31), "orden del motor");

    let totals = payments.totals(loan_id).unwrap();
    assert_eq!(totals.total, money("150"));
    assert_eq!(totals.capital, money("70"));
    assert_eq!(totals.interest, money("80"));

    assert_eq!(
        payments.last_real_payment_date(loan_id, today()).unwrap(),
        Some(date(2024, 2, 15))
    );
    assert_eq!(payments.count(Some(loan_id)).unwrap(), 2);

    assert!(payments.delete(payment_id).unwrap());
    assert_eq!(payments.list_by_loan(loan_id).unwrap().len(), 1);
    assert_eq!(payments.delete_by_loan(loan_id).unwrap(), 1);
    assert!(payments.list_by_loan(loan_id).unwrap().is_empty());
}

#[test]
fn batch_payment_loading_groups_by_loan() {
    let db = database();
    let loans = LoanRepository::new(db.connection());
    let payments = PaymentRepository::new(db.connection());
    let first = loans.create(&new_loan()).unwrap();
    let mut second_data = new_loan();
    second_data.client_name = "Beto".into();
    let second = loans.create(&second_data).unwrap();
    payments.insert(&new_payment(first)).unwrap();
    payments.insert(&new_payment(second)).unwrap();

    let map = payments.entries_for_loans(&[first, second]).unwrap();
    assert_eq!(map[&first].len(), 1);
    assert_eq!(map[&second].len(), 1);
    let empty = payments.entries_for_loans(&[]).unwrap();
    assert!(empty.is_empty());
}

#[test]
fn clients_score_history_and_stats() {
    let db = database();
    let loans = LoanRepository::new(db.connection());
    let clients = ClientRepository::new(db.connection());
    loans.create(&new_loan()).unwrap();

    let id = clients.get_or_create("Ana Pérez", today()).unwrap();
    assert_eq!(clients.get_or_create("Ana Pérez", today()).unwrap(), id);
    assert_eq!(clients.missing_from_loans().unwrap(), Vec::<String>::new());

    let client = clients.get_by_name("Ana Pérez").unwrap().unwrap();
    assert_eq!(client.credit_score, 500);

    assert!(
        clients
            .update_score(id, 800, "buen historial", today())
            .unwrap()
    );
    let updated = clients.get(id).unwrap().unwrap();
    assert_eq!(updated.credit_score, 800);
    assert_eq!(updated.risk_category.as_db(), "BAJO");

    let history = clients.score_history(id).unwrap();
    assert_eq!(history.len(), 1);
    assert_eq!(history[0].previous, 500);
    assert_eq!(history[0].new, 800);

    assert!(clients.refresh_stats(id, today()).unwrap());
    let refreshed = clients.get(id).unwrap().unwrap();
    assert_eq!(refreshed.historical_loans, 1);
    assert_eq!(refreshed.active_loans, 1);
}

#[test]
fn config_and_logs() {
    let db = database();
    let config = ConfigRepository::new(db.connection());
    assert_eq!(config.get("clave").unwrap(), None);
    config.set("clave", "valor").unwrap();
    config.set("clave", "otro").unwrap();
    assert_eq!(config.get("clave").unwrap(), Some("otro".into()));
    assert_eq!(config.all().unwrap().len(), 1);
    assert!(config.remove("clave").unwrap());

    let logs = LogRepository::new(db.connection());
    let first = logs.append("test", "detalle", None).unwrap();
    let second = logs.append("test", "otro", Some("{\"a\":1}")).unwrap();
    assert!(second > first);
    let recent = logs.recent(10, Some("test")).unwrap();
    assert_eq!(recent.len(), 2);
    assert_eq!(recent[0].id, second);
    // `append` sella con la fecha local real: el corte debe partir de ella,
    // no de una fecha fija, para no depender del día en que se ejecute.
    let real_today = chrono::Local::now().date_naive();
    assert_eq!(logs.cleanup_old(0, real_today).unwrap(), 0);
    assert_eq!(
        logs.cleanup_old(0, real_today + chrono::Duration::days(1))
            .unwrap(),
        2
    );
    assert!(logs.recent(10, None).unwrap().is_empty());
}

#[test]
fn foreign_keys_are_enforced() {
    let db = database();
    let payments = PaymentRepository::new(db.connection());
    let result = payments.insert(&new_payment(9999));
    assert!(result.is_err(), "abono sin préstamo debe rechazarse");
}

/// Compatibilidad con la base de datos histórica real: se copia a un
/// directorio temporal (nunca se toca el original), se ejecutan las
/// migraciones (no-op) y se leen todos los préstamos y abonos.
#[test]
fn legacy_database_is_compatible() {
    let legacy = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../database.sqlite");
    if !legacy.exists() {
        eprintln!("database.sqlite no disponible; se omite la prueba de compatibilidad");
        return;
    }
    let dir = tempfile::tempdir().unwrap();
    let copy = dir.path().join("legacy.sqlite");
    std::fs::copy(&legacy, &copy).unwrap();

    let mut db = Database::open(&copy).unwrap();
    // La BD histórica no tiene la tabla de migraciones Rust: la base se
    // registra como aplicada y todas sus sentencias son idempotentes.
    db.migrate().unwrap();
    assert!(
        db.migrate().unwrap().is_empty(),
        "segunda ejecución sin cambios"
    );
    assert_eq!(db.integrity_check().unwrap(), "ok");

    let loans = LoanRepository::new(db.connection());
    let payments = PaymentRepository::new(db.connection());
    let ids = loans.all_ids().unwrap();
    assert!(!ids.is_empty());
    let entries = payments.entries_for_loans(&ids).unwrap();
    let total: usize = entries.values().map(Vec::len).sum();
    assert!(total > 0, "la BD histórica tiene abonos");
    for id in &ids {
        let loan = loans.get(*id).unwrap().expect("préstamo legible");
        assert!(loan.principal.value() >= Decimal::ZERO);
    }
}

#[test]
fn user_with_blob_password_hash_is_readable() {
    // La BD de producción guarda `password_hash` como BLOB (SQLite dinámico).
    let db = database();
    let repo = loan_storage::user_repo::UserRepository::new(db.connection());
    let hash = "$2b$12$C6UzMDM.H6dfI/f/IKcEeO7ZBqFq4J9g1nSAWvrLQhkmMZ7u0Q3dK";
    db.connection()
        .execute(
            "INSERT INTO usuarios (username, password_hash) VALUES ('legado', ?1)",
            [hash.as_bytes().to_vec()],
        )
        .unwrap();
    let user = repo.get_by_username("legado").unwrap().expect("usuario");
    assert_eq!(user.password_hash, hash);
}

#[test]
fn log_repository_retention_and_filters() {
    let db = database();
    let logs = LogRepository::new(db.connection());
    logs.append("uno", "detalle", None).unwrap();
    logs.append("dos", "otro", Some("{}")).unwrap();
    assert_eq!(logs.recent(10, Some("uno")).unwrap().len(), 1);
    assert_eq!(logs.recent(1, None).unwrap().len(), 1, "límite mínimo 1");
    let today = chrono::Local::now().date_naive();
    assert_eq!(logs.cleanup_old(0, today).unwrap(), 0, "hoy no se borra");
    assert_eq!(
        logs.cleanup_old(0, today + chrono::Duration::days(1))
            .unwrap(),
        2
    );
    assert_eq!(logs.oldest_date().unwrap(), None);
    logs.append("uno", "detalle", None).unwrap();
    assert_eq!(logs.oldest_date().unwrap(), Some(today));
}

#[test]
fn client_listing_filters_by_category_and_search() {
    let db = database();
    let repo = ClientRepository::new(db.connection());
    let today = chrono::NaiveDate::from_ymd_opt(2026, 12, 9).unwrap();
    repo.get_or_create("Ana Perez", today).unwrap();
    repo.get_or_create("Beto Ruiz", today).unwrap();

    let (all, total) = repo.list_paginated(10, 0, "", "all", "score_desc").unwrap();
    assert_eq!(total, 2);
    assert_eq!(all.len(), 2);
    let (filtered, total) = repo.list_paginated(10, 0, "beto", "all", "name").unwrap();
    assert_eq!(total, 1);
    assert_eq!(filtered[0].name, "Beto Ruiz");
    // Categoría por prefijo (el puntaje inicial 500 es MEDIO-ALTO).
    let (_, total) = repo
        .list_paginated(10, 0, "", "medio-alto", "score_asc")
        .unwrap();
    assert_eq!(total, 2);
    let (_, total) = repo
        .list_paginated(10, 0, "", "bajo", "score_desc")
        .unwrap();
    assert_eq!(total, 0);
    // Paginación más allá del final: vacía, con el total real.
    let (page, total) = repo
        .list_paginated(10, 100, "", "all", "score_desc")
        .unwrap();
    assert!(page.is_empty());
    assert_eq!(total, 2);
}

#[test]
fn user_repository_admin_guards_and_2fa_state() {
    use loan_storage::user_repo::{NewSession, SecurityLogEntry, UserRepository};
    let db = database();
    let repo = UserRepository::new(db.connection());
    let now = chrono::NaiveDate::from_ymd_opt(2026, 12, 9)
        .unwrap()
        .and_hms_opt(12, 0, 0)
        .unwrap();
    let admin = repo.create_with_role("admin", "$2b$04$hash", true).unwrap();
    let operator = repo.create("operador", "$2b$04$hash").unwrap();
    assert_eq!(repo.count().unwrap(), 2);
    assert_eq!(repo.count_active_admins().unwrap(), 1);
    // NOCASE como el original.
    assert!(repo.get_by_username("ADMIN").unwrap().is_some());
    // El último administrador no se puede eliminar ni desactivar desde el repo.
    assert!(repo.delete_user(admin).is_err());
    assert!(repo.delete_user(operator).unwrap());
    assert!(!repo.delete_user(operator).unwrap());

    repo.set_admin(admin, true).unwrap();
    repo.set_admin(admin, false).unwrap();
    assert_eq!(repo.count_active_admins().unwrap(), 0);

    // Sesiones con expiración y revocación selectiva.
    let session = NewSession {
        user_id: admin,
        token_hash: "hash-uno".into(),
        ip_address: "127.0.0.1".into(),
        user_agent: "test".into(),
        now,
        expires_at: now + chrono::Duration::hours(1),
        remember_me: false,
    };
    let id = repo.create_session(&session).unwrap();
    let other = repo
        .create_session(&NewSession {
            token_hash: "hash-dos".into(),
            ..session
        })
        .unwrap();
    assert_eq!(repo.revoke_sessions_except(Some(admin), id).unwrap(), 1);
    assert!(repo.revoke_session(id).unwrap());
    assert!(!repo.revoke_session(other).unwrap());

    // 2FA: setup, contador anti-replay y desafíos pendientes.
    assert!(repo.store_totp_setup(admin, "secreto", "[]").unwrap());
    assert!(repo.claim_totp_counter(admin, 10).unwrap());
    assert!(!repo.claim_totp_counter(admin, 10).unwrap(), "anti-replay");
    assert!(repo.claim_totp_counter(admin, 11).unwrap(), "monótono");
    assert!(!repo.claim_totp_counter(admin, 9).unwrap(), "no retrocede");
    repo.create_pending_2fa(
        "hash-pending",
        admin,
        false,
        now,
        now + chrono::Duration::minutes(5),
    )
    .unwrap();
    let pending = repo
        .get_pending_2fa("hash-pending", now)
        .unwrap()
        .expect("desafío vigente");
    assert!(
        repo.get_pending_2fa("hash-pending", now + chrono::Duration::minutes(6))
            .unwrap()
            .is_none(),
        "expirado"
    );
    assert_eq!(repo.fail_pending_2fa(pending.id).unwrap(), 1);
    assert_eq!(repo.fail_pending_2fa(pending.id).unwrap(), 2);
    repo.delete_pending_2fa(pending.id).unwrap();
    let _ = repo.cleanup_pending_2fa(now);

    // Eventos de seguridad: el detalle se trunca y se leen los recientes.
    let mut event = SecurityLogEntry::new("login", now);
    event.user_id = Some(admin);
    event.details = "x".repeat(2000);
    repo.log_security_event(&event).unwrap();
    let events = repo.recent_security_events(10).unwrap();
    assert!(events[0].details.len() <= 500);
}

#[test]
fn audit_chain_detects_tampering() {
    use loan_storage::user_repo::SecurityLogEntry;
    let db = database();
    db.set_audit_key_from_secret("clave-de-pruebas-suficientemente-larga");
    let now =
        chrono::NaiveDateTime::parse_from_str("2026-12-11 10:00:00", "%Y-%m-%d %H:%M:%S").unwrap();
    let users = loan_storage::user_repo::UserRepository::new(db.connection());
    let logs = LogRepository::new(db.connection());
    for index in 0..3 {
        let mut event = SecurityLogEntry::new(format!("evento-{index}"), now);
        event.details = format!("detalle {index}");
        users.log_security_event(&event).unwrap();
        logs.append("PRESTAMO_ANULADO", &format!("detalle {index}"), None)
            .unwrap();
    }
    let status = db.verify_audit_chain().unwrap();
    assert_eq!(status.checked, 6);
    assert!(status.broken.is_empty(), "{status:?}");
    assert_eq!(status.unverifiable, 0);

    // Alterar un detalle rompe la firma de esa fila y el enlace de la siguiente.
    db.connection()
        .execute(
            "UPDATE security_logs SET details = 'manipulado' WHERE id = 2",
            [],
        )
        .unwrap();
    let status = db.verify_audit_chain().unwrap();
    assert!(status.broken.iter().any(|broken| broken.id == 2));
    assert!(status.broken.iter().any(|broken| broken.id == 3));

    // Sin clave no se puede verificar (no se declara válido).
    let other = database();
    let mut event = SecurityLogEntry::new("login", now);
    event.details = "x".into();
    loan_storage::user_repo::UserRepository::new(other.connection())
        .log_security_event(&event)
        .unwrap();
    let status = other.verify_audit_chain().unwrap();
    assert!(!status.key_configured);
    assert_eq!(status.checked, 0);
}

#[test]
fn loan_condonations_and_status_transitions() {
    use loan_domain::entities::LoanStatus;
    use loan_storage::loan_repo::{CondonationKind, NewLoan};
    let db = database();
    let repo = LoanRepository::new(db.connection());
    let id = repo
        .create(&NewLoan {
            client_name: "Ana".into(),
            principal: money("1000"),
            monthly_rate: loan_domain::money::Rate::new(dec("0.03")),
            start_date: chrono::NaiveDate::from_ymd_opt(2024, 1, 1).unwrap(),
            notes: String::new(),
            installments: Some(10),
            frequency: loan_domain::entities::Frequency::Monthly,
            due_date: None,
            status: LoanStatus::Active,
        })
        .unwrap();

    assert!(
        repo.add_condonation(id, CondonationKind::Interest, money("10"), Money::ZERO)
            .unwrap()
    );
    assert!(
        repo.add_condonation(id, CondonationKind::Capital, money("20"), Money::ZERO)
            .unwrap()
    );
    assert!(
        repo.add_condonation(id, CondonationKind::LateInterest, money("5"), Money::ZERO)
            .unwrap()
    );
    let current = repo.condonations(id).unwrap();
    assert_eq!(current.interest, money("10"));
    assert_eq!(current.capital, money("20"));
    assert_eq!(current.late_interest, money("5"));
    // La condonación obsoleta (previous distinto) se rechaza.
    assert!(
        !repo
            .add_condonation(id, CondonationKind::Interest, money("1"), money("99"))
            .unwrap()
    );

    assert!(
        repo.reset_condonations(id, Some(CondonationKind::LateInterest))
            .unwrap()
    );
    let current = repo.condonations(id).unwrap();
    assert_eq!(current.late_interest, Money::ZERO);
    assert_eq!(current.interest, money("10"));
    assert!(repo.reset_condonations(id, None).unwrap());
    let current = repo.condonations(id).unwrap();
    assert_eq!(current.interest, Money::ZERO);
    assert_eq!(current.capital, Money::ZERO);

    assert!(repo.set_status(id, LoanStatus::Annulled).unwrap());
    assert_eq!(repo.get(id).unwrap().unwrap().status, LoanStatus::Annulled);
    assert!(!repo.set_status(999, LoanStatus::Paid).unwrap());
    // Una fecha corrupta es error de datos, no pánico.
    db.connection()
        .execute("UPDATE prestamos SET fecha = 'basura' WHERE id = ?1", [id])
        .unwrap();
    assert!(repo.get(id).is_err());
}

#[test]
fn client_categories_and_score_thresholds() {
    use loan_domain::entities::RiskLevel;
    use loan_storage::client_repo::category_for_score;
    let db = database();
    for (name, score, category) in [
        ("Bajo Uno", 800, "BAJO"),
        ("Medio Bajo", 600, "MEDIO-BAJO"),
        ("Medio Alto", 520, "MEDIO-ALTO"),
        ("Alto Uno", 300, "ALTO"),
        ("Medio Uno", 400, "MEDIO"),
    ] {
        db.connection()
            .execute(
                "INSERT INTO clientes (nombre, fecha_registro, puntaje_crediticio, categoria_riesgo)
                 VALUES (?1, '2024-01-01', ?2, ?3)",
                rusqlite::params![name, score, category],
            )
            .unwrap();
    }
    let repo = ClientRepository::new(db.connection());
    // La categoría filtra por prefijo, igual que el original: `medio` incluye
    // MEDIO, MEDIO-BAJO y MEDIO-ALTO.
    for (category, expected_total, first) in [
        ("bajo", 1, "Bajo Uno"),
        ("medio-bajo", 1, "Medio Bajo"),
        ("medio-alto", 1, "Medio Alto"),
        ("alto", 1, "Alto Uno"),
        ("medio", 3, "Medio Bajo"),
    ] {
        let (clients, total) = repo
            .list_paginated(10, 0, "", category, "score_desc")
            .unwrap();
        assert_eq!(total, expected_total, "{category}");
        assert_eq!(clients[0].name, first, "{category}");
    }
    // Orden ascendente, orden por nombre y búsqueda normalizada.
    let (asc, _) = repo.list_paginated(10, 0, "", "all", "score_asc").unwrap();
    assert_eq!(asc.first().unwrap().name, "Alto Uno");
    let (by_name, _) = repo.list_paginated(10, 0, "", "all", "name").unwrap();
    assert_eq!(by_name.first().unwrap().name, "Alto Uno");
    let (searched, total) = repo.list_paginated(10, 0, "bajo uno", "all", "").unwrap();
    assert_eq!((searched.len(), total), (1, 1));

    assert_eq!(category_for_score(800), RiskLevel::Low);
    assert_eq!(category_for_score(600), RiskLevel::Medium);
    assert_eq!(category_for_score(100), RiskLevel::High);
}

#[test]
fn corrupt_client_date_is_a_typed_error() {
    let db = database();
    db.connection()
        .execute(
            "INSERT INTO clientes
             (nombre, fecha_registro, puntaje_crediticio, categoria_riesgo, ultimo_prestamo)
             VALUES ('Corrupto', '2024-01-01', 500, 'MEDIO', 'no-es-fecha')",
            [],
        )
        .unwrap();
    let repo = ClientRepository::new(db.connection());
    let err = repo.get_by_name("Corrupto").unwrap_err();
    assert!(
        matches!(err, loan_storage::StorageError::Sqlite(_)),
        "{err}"
    );
}

#[test]
fn score_update_of_unknown_client_is_false() {
    let db = database();
    let repo = ClientRepository::new(db.connection());
    assert!(!repo.update_score(999, 700, "x", today()).unwrap());
}

#[test]
fn broken_schema_surfaces_as_errors_not_panics() {
    let db = database();
    let repo = ClientRepository::new(db.connection());
    db.connection().execute("DROP TABLE clientes", []).unwrap();
    assert!(repo.list_paginated(10, 0, "", "all", "").is_err());
    assert!(repo.get(1).is_err());
}

#[test]
fn loan_edge_queries_and_average_rate() {
    let db = database();
    let repo = LoanRepository::new(db.connection());
    // Sin préstamos la media es 0.
    assert_eq!(repo.average_rate().unwrap(), Decimal::ZERO);
    let first = repo.create(&new_loan()).unwrap();
    let mut second = new_loan();
    second.monthly_rate = Rate::new(dec("0.05"));
    repo.create(&second).unwrap();
    // (0.03 + 0.05) / 2
    assert_eq!(repo.average_rate().unwrap(), dec("0.04"));
    assert!(!repo.is_derived(first).unwrap());
    // Condenar capital y reiniciarlo.
    assert!(
        repo.add_condonation(first, CondonationKind::Capital, money("10"), Money::ZERO)
            .unwrap()
    );
    assert!(
        repo.reset_condonations(first, Some(CondonationKind::Capital))
            .unwrap()
    );
    // Fecha de vencimiento corrupta: error de datos, no pánico.
    db.connection()
        .execute(
            "UPDATE prestamos SET fecha_vencimiento = 'basura' WHERE id = ?1",
            [first],
        )
        .unwrap();
    assert!(repo.get(first).is_err());
}

#[test]
fn loan_repository_schema_errors_are_typed() {
    let db = database();
    let repo = LoanRepository::new(db.connection());
    let id = repo.create(&new_loan()).unwrap();
    let loan = repo.get(id).unwrap().unwrap();
    db.connection()
        .execute("DROP TABLE refinanciamientos", [])
        .unwrap();
    assert!(repo.is_derived(id).is_err());
    db.connection().execute("DROP TABLE prestamos", []).unwrap();
    assert!(repo.create(&new_loan()).is_err());
    assert!(repo.update(&loan).is_err());
    assert!(repo.condonations(id).is_err());
}

#[test]
fn payment_queries_cover_all_paths() {
    let db = database();
    let loans = LoanRepository::new(db.connection());
    let payments = PaymentRepository::new(db.connection());
    let loan_id = loans.create(&new_loan()).unwrap();
    // Sin abonos: no hay fecha ni totales.
    assert_eq!(
        payments
            .last_real_payment_date(loan_id, date(2024, 12, 1))
            .unwrap(),
        None
    );
    assert!(!payments.has_payments(loan_id).unwrap());
    assert_eq!(payments.count(Some(loan_id)).unwrap(), 0);
    assert_eq!(payments.count(None).unwrap(), 0);
    let payment_id = payments.insert(&new_payment(loan_id)).unwrap();
    assert_eq!(
        payments
            .last_real_payment_date(loan_id, date(2024, 12, 1))
            .unwrap(),
        Some(date(2024, 1, 31))
    );
    let totals = payments.totals(loan_id).unwrap();
    assert_eq!(totals.total, money("100"));
    assert!(payments.has_payments(loan_id).unwrap());
    assert_eq!(payments.count(Some(loan_id)).unwrap(), 1);
    assert_eq!(payments.count(None).unwrap(), 1);
    // Fecha corrupta en abonos: error tipado.
    db.connection()
        .execute(
            "UPDATE abonos SET fecha = 'basura' WHERE id = ?1",
            [payment_id],
        )
        .unwrap();
    assert!(payments.get(payment_id).is_err());
}

#[test]
fn missing_columns_in_payments_are_errors() {
    // Cada suma de `totals` falla en su propia consulta cuando falta su columna.
    for column in ["monto", "monto_capital", "monto_interes_mora"] {
        let db = database();
        let payments = PaymentRepository::new(db.connection());
        db.connection()
            .execute(&format!("ALTER TABLE abonos DROP COLUMN {column}"), [])
            .unwrap();
        assert!(payments.totals(1).is_err(), "{column}");
    }
    // `count(None)` usa `fecha`; `count(Some)` no.
    let db = database();
    let payments = PaymentRepository::new(db.connection());
    for index in [
        "idx_abonos_prestamo_fecha",
        "idx_abonos_prestamo_fecha_id",
        "idx_abonos_fecha_tipo",
    ] {
        db.connection()
            .execute(&format!("DROP INDEX {index}"), [])
            .unwrap();
    }
    db.connection()
        .execute("ALTER TABLE abonos DROP COLUMN fecha", [])
        .unwrap();
    assert!(payments.count(None).is_err());
    assert!(payments.count(Some(1)).is_ok());
    db.connection().execute("DROP TABLE abonos", []).unwrap();
    assert!(payments.count(Some(1)).is_err());
}

#[test]
fn user_sessions_locks_and_cleanup() {
    use loan_storage::user_repo::{NewSession, UserRepository};
    let db = database();
    let repo = UserRepository::new(db.connection());
    let now = date(2026, 12, 9).and_hms_opt(12, 0, 0).unwrap();
    let user = repo.create("locks", "$2b$04$hash").unwrap();
    // Usuario inexistente: sin bloqueo.
    assert!(!repo.is_locked(999, now).unwrap());
    // Un intento fallido con máximo 1 deja la cuenta bloqueada.
    assert!(repo.register_failed_attempt(user, 1, 15, now).unwrap());
    assert!(repo.is_locked(user, now).unwrap());
    // Registrar el intento de un usuario inexistente es un error, no pánico.
    assert!(repo.register_failed_attempt(999, 5, 15, now).is_err());

    let session = NewSession {
        user_id: user,
        token_hash: "hash-a".into(),
        ip_address: "127.0.0.1".into(),
        user_agent: "test".into(),
        now,
        expires_at: now + chrono::Duration::hours(1),
        remember_me: false,
    };
    repo.create_session(&session).unwrap();
    repo.create_session(&NewSession {
        token_hash: "hash-b".into(),
        ..session
    })
    .unwrap();
    // Se conserva la sesión indicada y se revoca la otra.
    assert_eq!(repo.revoke_user_sessions(user, Some("hash-a")).unwrap(), 1);
    // Limpieza: la sesión revocada se borra.
    assert!(repo.cleanup_sessions(now).unwrap() >= 1);
    // Rate limit persistente y limpieza por antigüedad.
    let epoch = now.and_utc().timestamp() as f64;
    assert_eq!(
        repo.record_rate_event("ip", "login", epoch, epoch - 60.0)
            .unwrap(),
        1
    );
    assert_eq!(repo.cleanup_rate_events(epoch + 1.0).unwrap(), 1);
}

#[test]
fn migration_checksum_and_statement_errors() {
    let mut db = database();
    db.connection()
        .execute(
            "UPDATE _rust_migrations SET checksum = 'manipulado' WHERE version = 1",
            [],
        )
        .unwrap();
    let err = db.migrate().unwrap_err();
    assert!(
        matches!(err, loan_storage::StorageError::Conflict(_)),
        "{err}"
    );

    // Una tabla preexistente incompatible hace fallar una sentencia y el
    // error se propaga en vez de ignorarse.
    let mut broken = Database::open_in_memory().unwrap();
    broken
        .connection()
        .execute("CREATE TABLE clientes (x INTEGER)", [])
        .unwrap();
    assert!(broken.migrate().is_err());

    // Acceso mutable para transacciones.
    let mut db = database();
    let tx = db.connection_mut().transaction().unwrap();
    tx.execute(
        "INSERT INTO configuracion (clave, valor) VALUES ('k', 'v')",
        [],
    )
    .unwrap();
    tx.commit().unwrap();
}

#[test]
fn payment_fecha_queries_with_broken_column_are_errors() {
    let db = database();
    let payments = PaymentRepository::new(db.connection());
    for index in [
        "idx_abonos_prestamo_fecha",
        "idx_abonos_prestamo_fecha_id",
        "idx_abonos_fecha_tipo",
    ] {
        db.connection()
            .execute(&format!("DROP INDEX {index}"), [])
            .unwrap();
    }
    db.connection()
        .execute("ALTER TABLE abonos DROP COLUMN fecha", [])
        .unwrap();
    let reference = today();
    assert!(payments.recovered_this_month(reference).is_err());
    assert!(payments.monthly_earnings(6, reference).is_err());
    assert!(payments.recent(5, reference).is_err());
}

#[test]
fn audit_chain_detects_truncation_unsigned_rows_and_preserves_cleanup() {
    use loan_storage::log_repo::LogRepository;
    use loan_storage::user_repo::{SecurityLogEntry, UserRepository};

    let db = database();
    db.set_audit_key_from_secret("clave-auditoria-muy-segura-2026");
    let users = UserRepository::new(db.connection());
    let logs = LogRepository::new(db.connection());
    let now = date(2026, 12, 12).and_hms_opt(10, 0, 0).unwrap();

    let admin = users.create("admin_sec7", "$2b$04$hash").unwrap();
    let other = users.create("user_sec7", "$2b$04$hash").unwrap();

    for i in 0..3 {
        users
            .log_security_event(&SecurityLogEntry {
                user_id: Some(other),
                action: format!("login_{i}"),
                ip_address: "127.0.0.1".into(),
                user_agent: "test".into(),
                success: true,
                details: format!("evento {i}"),
                timestamp: now + chrono::Duration::seconds(i),
            })
            .unwrap();
        logs.append("OPERACION", &format!("detalle {i}"), None)
            .unwrap();
    }
    let status = db.verify_audit_chain().unwrap();
    assert!(status.key_configured);
    assert!(status.broken.is_empty(), "{:?}", status.broken);
    assert_eq!(status.checked, 6);

    // SEC-07: delete_user no borra security_logs ni rompe la cadena.
    let err = users.delete_user(other).unwrap_err();
    assert!(matches!(err, loan_storage::StorageError::Conflict(_)));
    let _ = admin;
    assert!(db.verify_audit_chain().unwrap().broken.is_empty());

    // Purga legítima por retención actualiza checkpoint y la cadena sigue válida.
    db.connection()
        .execute(
            "INSERT INTO logs (fecha, accion, detalle) VALUES ('2020-01-01 00:00:00', 'OLD', 'pre')",
            [],
        )
        .unwrap();
    // La fila sin firma con id mayor que las firmadas debe detectarse como "sin firma".
    let unsigned = db.verify_audit_chain().unwrap();
    assert!(
        unsigned
            .broken
            .iter()
            .any(|b| b.table == "logs" && b.reason == "sin firma"),
        "{:?}",
        unsigned.broken
    );
    // Purgarla legítimamente por retención deja la cadena limpia.
    assert_eq!(logs.cleanup_old(90, date(2026, 12, 12)).unwrap(), 1);
    assert!(db.verify_audit_chain().unwrap().broken.is_empty());

    // Borrar primera fila de security_logs sin checkpoint -> truncado inicio.
    let first_id: i64 = db
        .connection()
        .query_row("SELECT MIN(id) FROM security_logs", [], |r| r.get(0))
        .unwrap();
    db.connection()
        .execute("DELETE FROM security_logs WHERE id = ?1", [first_id])
        .unwrap();
    let head_broken = db.verify_audit_chain().unwrap();
    assert!(
        head_broken
            .broken
            .iter()
            .any(|b| b.table == "security_logs" && b.reason == "truncado inicio"),
        "{:?}",
        head_broken.broken
    );

    // Borrar última fila de logs -> truncado fin.
    let last_id: i64 = db
        .connection()
        .query_row("SELECT MAX(id) FROM logs", [], |r| r.get(0))
        .unwrap();
    db.connection()
        .execute("DELETE FROM logs WHERE id = ?1", [last_id])
        .unwrap();
    let tail_broken = db.verify_audit_chain().unwrap();
    assert!(
        tail_broken
            .broken
            .iter()
            .any(|b| b.table == "logs" && b.reason == "truncado fin"),
        "{:?}",
        tail_broken.broken
    );
}

#[test]
fn user_repo_passkey_crud_sessions_and_security_log_cleanup() {
    use loan_storage::user_repo::{NewSession, SecurityLogEntry, UserRepository};
    let db = database();
    db.set_audit_key_from_secret("clave-passkey-crud-2026");
    let repo = UserRepository::new(db.connection());
    let now = date(2026, 12, 12).and_hms_opt(12, 0, 0).unwrap();
    let user = repo.create("passkey_user", "$2b$04$hash").unwrap();

    assert!(repo.webauthn_user_id(user).unwrap().is_none());
    repo.set_webauthn_user_id(user, "uuid-1").unwrap();
    // Segunda llamada no sobrescribe el UUID existente.
    repo.set_webauthn_user_id(user, "uuid-2").unwrap();
    assert_eq!(
        repo.webauthn_user_id(user).unwrap().as_deref(),
        Some("uuid-1")
    );

    assert_eq!(repo.count_passkeys(user).unwrap(), 0);
    let pk_id = repo
        .add_passkey(
            user,
            "cred-hex-1",
            r#"{"mock":true}"#,
            "Huella Pixel",
            0,
            now,
        )
        .unwrap();
    assert_eq!(repo.count_passkeys(user).unwrap(), 1);
    let list = repo.list_passkeys(user).unwrap();
    assert_eq!(list.len(), 1);
    assert_eq!(list[0].id, pk_id);
    assert_eq!(list[0].name, "Huella Pixel");

    repo.update_passkey_use(
        pk_id,
        r#"{"mock":true,"c":5}"#,
        5,
        now + chrono::Duration::minutes(2),
    )
    .unwrap();
    let updated = repo.list_passkeys(user).unwrap();
    assert_eq!(updated[0].counter, 5);
    assert!(updated[0].last_used_at.is_some());

    // Sesiones + desbloqueo + revoke_other_sessions.
    let s1 = NewSession {
        user_id: user,
        token_hash: "tok-1".into(),
        ip_address: "127.0.0.1".into(),
        user_agent: "ua".into(),
        now,
        expires_at: now + chrono::Duration::hours(2),
        remember_me: false,
    };
    let s2 = NewSession {
        token_hash: "tok-2".into(),
        ..s1.clone()
    };
    let s1_id = repo.create_session(&s1).unwrap();
    let _s2_id = repo.create_session(&s2).unwrap();
    repo.set_session_unlocked(s1_id, now + chrono::Duration::minutes(15))
        .unwrap();
    assert_eq!(repo.revoke_other_sessions(user, s1_id).unwrap(), 1);

    // Eliminar passkey (ajeno devuelve false; propio true).
    assert!(!repo.delete_passkey(user + 99, pk_id).unwrap());
    assert!(repo.delete_passkey(user, pk_id).unwrap());
    assert_eq!(repo.count_passkeys(user).unwrap(), 0);

    // Purga de security_logs antiguos mantiene cadena HMAC válida.
    repo.log_security_event(&SecurityLogEntry {
        user_id: Some(user),
        action: "old_evt".into(),
        ip_address: "127.0.0.1".into(),
        user_agent: "ua".into(),
        success: true,
        details: "antiguo".into(),
        timestamp: date(2025, 1, 1).and_hms_opt(10, 0, 0).unwrap(),
    })
    .unwrap();
    repo.log_security_event(&SecurityLogEntry {
        user_id: Some(user),
        action: "new_evt".into(),
        ip_address: "127.0.0.1".into(),
        user_agent: "ua".into(),
        success: true,
        details: "reciente".into(),
        timestamp: now,
    })
    .unwrap();
    assert_eq!(
        repo.cleanup_security_logs(90, date(2026, 12, 12)).unwrap(),
        1
    );
    assert!(db.verify_audit_chain().unwrap().broken.is_empty());
}
