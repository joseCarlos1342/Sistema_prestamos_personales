//! Servicio de riesgo: evaluación de préstamos y recálculo del puntaje del
//! cliente.
//!
//! Réplica de `app/domain/services/risk.py` corrigiendo dos defectos
//! documentados (`rust/BUG_REGISTER.md`): el doble conteo de mora en el factor
//! de rentabilidad (BUG-08) y el `True` devuelto aunque la actualización
//! fallara (BUG-09). El modelo de puntaje se conserva (300–850, 5 factores).

use chrono::{Datelike, NaiveDate};
use loan_domain::entities::{Client, LoanStatus};
use loan_domain::financial::pending_balance;
use loan_domain::risk::{RiskResult, classify, not_found, settled};
use loan_storage::client_repo::ClientRepository;
use loan_storage::loan_repo::{LoanFilter, LoanRepository};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::Connection;

use crate::error::AppError;

/// Estadísticas del cliente usadas por el scoring.
#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub struct ClientStats {
    pub average_payment_days: f64,
    pub total_historical_amount: f64,
    pub months_active: i64,
    pub interest_generated: f64,
}

/// Resultado del recálculo de puntaje.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ScoreUpdate {
    pub previous: i32,
    pub current: i32,
}

/// Categoría textual del original (4 niveles) a partir del puntaje.
pub fn category_for_score(score: i32) -> &'static str {
    if score >= 750 {
        "BAJO"
    } else if score >= 650 {
        "MEDIO-BAJO"
    } else if score >= 500 {
        "MEDIO-ALTO"
    } else {
        "ALTO"
    }
}

/// Servicio de riesgo.
pub struct RiskService;

impl RiskService {
    /// Evalúa un préstamo a una fecha de referencia.
    pub fn evaluate(
        conn: &Connection,
        loan_id: i64,
        reference: NaiveDate,
    ) -> Result<RiskResult, AppError> {
        let Some(loan) = LoanRepository::new(conn).get(loan_id)? else {
            return Ok(not_found());
        };
        let entries = PaymentRepository::new(conn).entries_by_loan(loan_id)?;
        let balance = pending_balance(&loan, &entries, reference);
        if balance.total() < loan_domain::money::Money::from(1i64) {
            return Ok(settled("Préstamo liquidado (Saldo $0)"));
        }
        let historical = ClientRepository::new(conn)
            .get_by_name(&loan.client_name)?
            .map(|client| client.credit_score)
            .unwrap_or(500);
        Ok(classify(historical, balance.days_overdue))
    }

    /// Recuenta el puntaje de un cliente con el modelo de 5 factores y
    /// persiste el resultado con historial.
    pub fn recalculate_score(
        conn: &Connection,
        client_name: &str,
        reference: NaiveDate,
    ) -> Result<Option<ScoreUpdate>, AppError> {
        let clients = ClientRepository::new(conn);
        let Some(client) = clients.get_by_name(client_name)? else {
            return Ok(None);
        };
        let previous = client.credit_score;
        let stats = Self::client_stats(conn, &client, reference)?;

        // Factor 1 · puntualidad de pago (35 %).
        let average_days = if stats.average_payment_days > 0.0 {
            stats.average_payment_days
        } else {
            30.0
        };
        let payment_factor = match average_days {
            d if d <= 20.0 => 1.0,
            d if d <= 30.0 => 0.8,
            d if d <= 45.0 => 0.5,
            d if d <= 60.0 => 0.3,
            _ => 0.1,
        };

        // Factor 2 · nivel de deuda (30 %).
        let active_debt: f64 = conn.query_row(
            "SELECT COALESCE(SUM(monto), 0) FROM prestamos
             WHERE nombre_cliente = ?1 AND estado = 'activo'",
            [&client.name],
            |row| row.get(0),
        )?;
        let historical_amount = if stats.total_historical_amount > 0.0 {
            stats.total_historical_amount
        } else {
            1.0
        };
        let ratio = active_debt / historical_amount;
        let debt_factor = if ratio == 0.0 {
            1.0
        } else if ratio <= 0.20 {
            0.9
        } else if ratio <= 0.30 {
            0.7
        } else if ratio <= 0.50 {
            0.5
        } else if ratio <= 0.70 {
            0.3
        } else {
            0.1
        };

        // Factor 3 · antigüedad (15 %).
        let age_factor = match stats.months_active {
            m if m >= 24 => 1.0,
            m if m >= 12 => 0.7,
            m if m >= 6 => 0.5,
            _ => 0.3,
        };

        // Factor 4 · comportamiento reciente (10 %).
        let (recent_total, recent_paid) = recent_loans(conn, &client.name)?;
        let recent_factor = if recent_total == 0 {
            0.3
        } else {
            recent_paid as f64 / recent_total as f64
        };

        // Factor 5 · rentabilidad (10 %).
        let interest = stats.interest_generated;
        let profit_factor = if interest >= 500_000.0 {
            1.0
        } else if interest >= 200_000.0 {
            0.7
        } else if interest >= 100_000.0 {
            0.5
        } else {
            0.3
        };

        let weighted = 0.35 * payment_factor
            + 0.30 * debt_factor
            + 0.15 * age_factor
            + 0.10 * recent_factor
            + 0.10 * profit_factor;
        let mut score = (300.0 + weighted * 550.0) as i32;
        score = score.clamp(300, 850);

        // Penalización por consolidaciones (50 por operación).
        let consolidations: i64 = conn.query_row(
            "SELECT COUNT(*) FROM consolidaciones c
             JOIN prestamos p ON c.prestamo_consolidado_id = p.id
             WHERE p.nombre_cliente = ?1",
            [&client.name],
            |row| row.get(0),
        )?;
        score = (score - (consolidations as i32) * 50).clamp(300, 850);

        clients.update_score_with_category(
            client.id,
            score,
            category_for_score(score),
            "Recálculo automático de riesgo",
            reference,
        )?;
        Ok(Some(ScoreUpdate {
            previous,
            current: score,
        }))
    }

    /// Evalúa todos los préstamos (o los indicados) en lote, cargando abonos y
    /// puntajes de clientes una sola vez.
    pub fn evaluate_batch(
        conn: &Connection,
        ids: Option<&[i64]>,
        reference: NaiveDate,
    ) -> Result<Vec<LoanRisk>, AppError> {
        let loans = LoanRepository::new(conn).list(&LoanFilter {
            limit: 1_000_000,
            ..Default::default()
        })?;
        let selected: Vec<_> = loans
            .into_iter()
            .filter(|loan| ids.is_none_or(|ids| ids.contains(&loan.id)))
            .collect();
        let loan_ids: Vec<i64> = selected.iter().map(|loan| loan.id).collect();
        let mut entries = PaymentRepository::new(conn).entries_for_loans(&loan_ids)?;

        let mut scores: std::collections::HashMap<String, i32> = Default::default();
        {
            let mut statement = conn.prepare("SELECT nombre, puntaje_crediticio FROM clientes")?;
            let rows = statement.query_map([], |row| {
                Ok((
                    row.get::<_, String>(0)?,
                    row.get::<_, Option<i64>>(1)?.unwrap_or(500) as i32,
                ))
            })?;
            for row in rows {
                let (name, score) = row?;
                scores.insert(name, score);
            }
        }

        let mut results = Vec::with_capacity(selected.len());
        for loan in selected {
            let payments = entries.remove(&loan.id).unwrap_or_default();
            let balance = pending_balance(&loan, &payments, reference);
            let result = if balance.total() < loan_domain::money::Money::from(1i64) {
                settled("Préstamo liquidado (Saldo $0)")
            } else if matches!(
                loan.status,
                LoanStatus::Paid | LoanStatus::Refinanced | LoanStatus::Consolidated
            ) {
                settled(&format!("Estado: {}", loan.status.as_db()))
            } else {
                let historical = scores.get(&loan.client_name).copied().unwrap_or(500);
                classify(historical, balance.days_overdue)
            };
            results.push(LoanRisk {
                loan,
                balance,
                result,
            });
        }
        results.sort_by(|a, b| {
            b.result
                .score
                .cmp(&a.result.score)
                .then_with(|| b.balance.days_overdue.cmp(&a.balance.days_overdue))
                .then_with(|| a.loan.id.cmp(&b.loan.id))
        });
        Ok(results)
    }

    /// Estadísticas agregadas por nivel de riesgo.
    pub fn risk_counts(conn: &Connection, reference: NaiveDate) -> Result<RiskCounts, AppError> {
        let results = Self::evaluate_batch(conn, None, reference)?;
        let mut counts = RiskCounts::default();
        for item in &results {
            counts.total += 1;
            match item.result.level {
                loan_domain::entities::RiskLevel::Low => counts.low += 1,
                loan_domain::entities::RiskLevel::Medium => counts.medium += 1,
                loan_domain::entities::RiskLevel::High => counts.high += 1,
            }
        }
        Ok(counts)
    }

    /// Estadísticas usadas por el scoring.
    pub fn client_stats(
        conn: &Connection,
        client: &Client,
        reference: NaiveDate,
    ) -> Result<ClientStats, AppError> {
        // Fechas de todos los abonos reales del cliente (para intervalos).
        let mut statement = conn.prepare(
            "SELECT a.fecha FROM abonos a
             JOIN prestamos p ON p.id = a.prestamo_id
             WHERE p.nombre_cliente = ?1
               AND a.tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
             ORDER BY a.fecha, a.id",
        )?;
        let dates: Vec<String> = statement
            .query_map([&client.name], |row| row.get(0))?
            .collect::<Result<_, _>>()?;
        drop(statement);

        let mut average_days = 0.0;
        if dates.len() >= 2 {
            let parsed: Vec<NaiveDate> = dates
                .iter()
                .filter_map(|text| {
                    NaiveDate::parse_from_str(text.get(..10).unwrap_or(text), "%Y-%m-%d").ok()
                })
                .collect();
            let intervals: Vec<i64> = parsed
                .windows(2)
                .map(|pair| (pair[1] - pair[0]).num_days())
                .filter(|days| *days > 0)
                .collect();
            if !intervals.is_empty() {
                average_days =
                    (intervals.iter().sum::<i64>() as f64 / intervals.len() as f64 * 10.0).round()
                        / 10.0;
            }
        }

        let total_historical: f64 = conn.query_row(
            "SELECT COALESCE(SUM(monto), 0) FROM prestamos
             WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?1) AND estado != 'anulado'",
            [&client.name],
            |row| row.get(0),
        )?;

        let first_loan: Option<String> = conn.query_row(
            "SELECT MIN(fecha) FROM prestamos WHERE nombre_cliente = ?1",
            [&client.name],
            |row| row.get(0),
        )?;
        let months_active = first_loan
            .and_then(|text| {
                NaiveDate::parse_from_str(text.get(..10).unwrap_or(&text), "%Y-%m-%d").ok()
            })
            .map(|start| {
                let months = (reference.year() - start.year()) * 12
                    + (reference.month() as i32 - start.month() as i32);
                i64::from(months.max(0))
            })
            .unwrap_or(0);

        // Mora contada una sola vez (BUG-08 corregido).
        let interest: f64 = conn.query_row(
            "SELECT COALESCE(SUM(a.monto_interes), 0) + COALESCE(SUM(a.monto_interes_mora), 0)
             FROM abonos a JOIN prestamos p ON p.id = a.prestamo_id
             WHERE p.nombre_cliente = ?1",
            [&client.name],
            |row| row.get(0),
        )?;

        Ok(ClientStats {
            average_payment_days: average_days,
            total_historical_amount: total_historical,
            months_active,
            interest_generated: interest,
        })
    }

    /// Límite de crédito sugerido (sin redondeos de float a centenas).
    pub fn credit_limit(
        conn: &Connection,
        client_name: &str,
        reference: NaiveDate,
    ) -> Result<Option<CreditLimit>, AppError> {
        let Some(client) = ClientRepository::new(conn).get_by_name(client_name)? else {
            return Ok(None);
        };
        let max_paid: Option<f64> = conn.query_row(
            "SELECT MAX(monto) FROM prestamos
             WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?1) AND estado = 'pagado'",
            [client_name],
            |row| row.get(0),
        )?;
        let max_paid = max_paid.unwrap_or(100_000.0);
        let factor = match client.credit_score {
            s if s >= 750 => 1.5,
            s if s >= 650 => 1.2,
            s if s >= 500 => 0.9,
            _ => 0.5,
        };
        let active_debt: f64 = conn.query_row(
            "SELECT COALESCE(SUM(monto), 0) FROM prestamos
             WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?1) AND estado = 'activo'",
            [client_name],
            |row| row.get(0),
        )?;
        let suggested = (max_paid * factor - active_debt).max(0.0).round();
        let confidence = ((f64::from(client.credit_score) / 850.0) * 100.0) as i32;
        let justification = if client.credit_score >= 750 {
            "Cliente con excelente historial y puntaje alto."
        } else if active_debt > suggested {
            "Carga elevada: la deuda activa supera el límite sugerido."
        } else if factor < 1.0 {
            "Se recomienda cautela: puntaje por debajo del nivel medio."
        } else {
            "Historial y capacidad de pago adecuados."
        };
        let _ = reference;
        Ok(Some(CreditLimit {
            suggested,
            confidence,
            justification: justification.to_string(),
            max_paid,
            active_debt,
        }))
    }

    /// Recomendaciones estratégicas para un cliente (misma lógica que el
    /// sistema original: sobreendeudamiento, crecimiento, consolidación,
    /// seguimiento e historial breve).
    pub fn recommendations(
        conn: &Connection,
        client_name: &str,
        reference: NaiveDate,
    ) -> Result<Vec<Recommendation>, AppError> {
        let Some(client) = ClientRepository::new(conn).get_by_name(client_name)? else {
            return Ok(Vec::new());
        };
        let limit = Self::credit_limit(conn, client_name, reference)?;
        let (debt, suggested) = limit
            .map(|limit| (limit.active_debt, limit.suggested))
            .unwrap_or((0.0, 0.0));
        let average_days = client.average_payment_days;
        let score = client.credit_score;
        let total = client.historical_loans;
        let mut items = Vec::new();

        if debt > suggested * 1.2 && debt > 0.0 {
            items.push(Recommendation::new(
                "RESTRICCIÓN",
                "CAPACIDAD EXCEDIDA. Detener nuevos créditos hasta reducir deuda actual.",
                1,
            ));
        } else if score >= 700 && suggested > debt + 100_000.0 && average_days <= 5.0 {
            let message = if total > 5 {
                "VIP: Cliente leal e impecable. Ofrecer tasa preferencial."
            } else {
                "OPORTUNIDAD: Perfil sólido. Aumentar cupo en próximo desembolso."
            };
            items.push(Recommendation::new("CRECIMIENTO", message, 2));
        }
        if client.active_loans > 2 {
            items.push(Recommendation::new(
                "ESTRUCTURA",
                &format!(
                    "CONSOLIDAR: Posee {} préstamos activos. Unificar para control.",
                    client.active_loans
                ),
                3,
            ));
        }
        if average_days > 15.0 {
            items.push(Recommendation::new(
                "SEGUIMIENTO",
                "ALERTA PREVENTIVA: Retrasos frecuentes. Acortar plazos o frecuencia de abono.",
                4,
            ));
        } else if total < 2 {
            items.push(Recommendation::new(
                "NUEVO",
                "HISTORIAL BREVE: Validar referencias antes de incrementos fuertes.",
                5,
            ));
        }
        if items.is_empty() && score >= 650 {
            items.push(Recommendation::new(
                "MANTENER",
                "COMPORTAMIENTO ESTABLE. Mantener condiciones actuales.",
                10,
            ));
        }
        items.sort_by_key(|item| item.priority);
        Ok(items)
    }
}

/// Recomendación estratégica para un cliente.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Recommendation {
    pub kind: String,
    pub message: String,
    pub icon: String,
    pub priority: i32,
}

impl Recommendation {
    fn new(kind: &str, message: &str, priority: i32) -> Self {
        let icon = match kind {
            "RESTRICCIÓN" => "⛔",
            "CRECIMIENTO" => "🚀",
            "ESTRUCTURA" => "⚖️",
            "SEGUIMIENTO" => "⏰",
            "NUEVO" => "🌱",
            _ => "✅",
        };
        Self {
            kind: kind.to_string(),
            message: message.to_string(),
            icon: icon.to_string(),
            priority,
        }
    }
}

/// Límite de crédito calculado.
#[derive(Debug, Clone, PartialEq)]
pub struct CreditLimit {
    pub suggested: f64,
    pub confidence: i32,
    pub justification: String,
    pub max_paid: f64,
    pub active_debt: f64,
}

/// Préstamo evaluado con su riesgo.
#[derive(Debug, Clone)]
pub struct LoanRisk {
    pub loan: loan_domain::entities::Loan,
    pub balance: loan_domain::entities::PendingBalance,
    pub result: RiskResult,
}

/// Conteo por nivel de riesgo.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct RiskCounts {
    pub low: i64,
    pub medium: i64,
    pub high: i64,
    pub total: i64,
}

fn recent_loans(conn: &Connection, client_name: &str) -> Result<(i64, i64), AppError> {
    let mut statement = conn.prepare(
        "SELECT estado FROM prestamos WHERE nombre_cliente = ?1
         ORDER BY fecha DESC, id DESC LIMIT 3",
    )?;
    let states: Vec<Option<String>> = statement
        .query_map([client_name], |row| row.get(0))?
        .collect::<Result<_, _>>()?;
    let total = states.len() as i64;
    let paid = states
        .iter()
        .filter(|state| state.as_deref() == Some("pagado"))
        .count() as i64;
    Ok((total, paid))
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::NaiveDate;
    use loan_storage::db::Database;

    fn date(y: i32, m: u32, d: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, d).unwrap()
    }

    fn db() -> Database {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        db
    }

    /// Cliente con un préstamo y dos abonos separados `interval` días.
    fn db_with_payments(interval: i64) -> Database {
        let db = db();
        let conn = db.connection();
        loan_storage::client_repo::ClientRepository::new(conn)
            .get_or_create("Ana", date(2026, 1, 1))
            .unwrap();
        conn.execute(
            "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha)
             VALUES ('Ana', 1000, 0.03, '2026-01-01')",
            [],
        )
        .unwrap();
        let first = date(2026, 1, 10);
        let second = first + chrono::Duration::days(interval);
        for (index, day) in [first, second].iter().enumerate() {
            conn.execute(
                "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes)
                 VALUES (1, 100, ?1, 'total', 70, 30)",
                [day.to_string()],
            )
            .unwrap();
            let _ = index;
        }
        db
    }

    #[test]
    fn score_categories_cover_all_ranges() {
        assert_eq!(category_for_score(850), "BAJO");
        assert_eq!(category_for_score(750), "BAJO");
        assert_eq!(category_for_score(700), "MEDIO-BAJO");
        assert_eq!(category_for_score(650), "MEDIO-BAJO");
        assert_eq!(category_for_score(550), "MEDIO-ALTO");
        assert_eq!(category_for_score(500), "MEDIO-ALTO");
        assert_eq!(category_for_score(499), "ALTO");
    }

    #[test]
    fn evaluation_handles_missing_loan() {
        let db = db();
        let result = RiskService::evaluate(db.connection(), 999, date(2026, 1, 1)).unwrap();
        assert_eq!(result.level, loan_domain::entities::RiskLevel::High);
        assert!(result.reason.contains("no encontrado"));
    }

    #[test]
    fn recalculation_covers_payment_intervals() {
        // Cada intervalo cae en un tramo distinto del factor de puntualidad.
        for interval in [10, 25, 40, 50, 70] {
            let db = db_with_payments(interval);
            let update = RiskService::recalculate_score(db.connection(), "Ana", date(2026, 6, 1))
                .unwrap()
                .expect("cliente existente");
            assert!(
                (300..=850).contains(&update.current),
                "intervalo {interval}"
            );
        }
        let db = db();
        assert_eq!(
            RiskService::recalculate_score(db.connection(), "Nadie", date(2026, 1, 1)).unwrap(),
            None
        );
        assert_eq!(
            RiskService::credit_limit(db.connection(), "Nadie", date(2026, 1, 1)).unwrap(),
            None
        );
        assert!(
            RiskService::recommendations(db.connection(), "Nadie", date(2026, 1, 1))
                .unwrap()
                .is_empty()
        );
    }

    #[test]
    fn recommendations_flag_overindebtedness_and_stability() {
        let db = db();
        {
            let conn = db.connection();
            loan_storage::client_repo::ClientRepository::new(conn)
                .get_or_create("Ana", date(2026, 1, 1))
                .unwrap();
            // Deuda activa muy por encima del límite sugerido.
            conn.execute(
                "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha)
                 VALUES ('Ana', 5000000, 0.03, '2026-01-01')",
                [],
            )
            .unwrap();
        }
        let items = RiskService::recommendations(db.connection(), "Ana", date(2026, 6, 1)).unwrap();
        assert!(items.iter().any(|item| item.kind == "RESTRICCIÓN"));
        assert_eq!(
            items.first().unwrap().priority,
            1,
            "ordenadas por prioridad"
        );
    }

    fn client(conn: &rusqlite::Connection, name: &str) -> i64 {
        loan_storage::client_repo::ClientRepository::new(conn)
            .get_or_create(name, date(2026, 1, 1))
            .unwrap()
    }

    #[test]
    fn recalculation_covers_debt_age_and_profit_ranges() {
        // ratio = deuda activa / histórico total. Cada pareja (pagado, activo)
        // cae en un tramo distinto del factor de deuda.
        for (paid, active) in [
            (900, 100), // 0.10
            (800, 200), // 0.20
            (700, 300), // 0.30
            (500, 500), // 0.50
            (300, 700), // 0.70
            (100, 900), // 0.90
            (1000, 0),  // ratio 0
        ] {
            let db = db();
            {
                let conn = db.connection();
                client(conn, "Ana");
                conn.execute(
                    "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha, estado)
                     VALUES ('Ana', ?1, 0.03, '2024-01-01', 'pagado'),
                            ('Ana', ?2, 0.03, '2024-01-01', 'activo')",
                    [paid, active],
                )
                .unwrap();
            }
            let update = RiskService::recalculate_score(db.connection(), "Ana", date(2026, 6, 1))
                .unwrap()
                .expect("cliente existente");
            assert!((300..=850).contains(&update.current), "{paid}/{active}");
        }

        // Antigüedad: 24, 12 y 6 meses desde el primer préstamo.
        for start in ["2024-01-01", "2025-01-01", "2025-06-01"] {
            let db = db();
            {
                let conn = db.connection();
                client(conn, "Ana");
                conn.execute(
                    "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha)
                     VALUES ('Ana', 1000, 0.03, ?1)",
                    [start],
                )
                .unwrap();
            }
            assert!(
                RiskService::recalculate_score(db.connection(), "Ana", date(2026, 1, 1))
                    .unwrap()
                    .is_some(),
                "{start}"
            );
        }

        // Rentabilidad: interés cobrado en cada tramo.
        for interest in [500_000, 200_000, 100_000, 1_000] {
            let db = db();
            {
                let conn = db.connection();
                client(conn, "Ana");
                conn.execute(
                    "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha)
                     VALUES ('Ana', 1000, 0.03, '2024-01-01')",
                    [],
                )
                .unwrap();
                conn.execute(
                    "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_interes)
                     VALUES (1, 100, '2024-02-01', 'total', ?1)",
                    [interest],
                )
                .unwrap();
            }
            assert!(
                RiskService::recalculate_score(db.connection(), "Ana", date(2026, 1, 1))
                    .unwrap()
                    .is_some(),
                "{interest}"
            );
        }
    }

    #[test]
    fn batch_evaluation_covers_settled_states_and_sorting() {
        let db = db();
        {
            let conn = db.connection();
            client(conn, "Ana");
            // Liquidado por saldo: abono total que cubre capilla e interés.
            conn.execute(
                "INSERT INTO prestamos (id, nombre_cliente, monto, interes, fecha, estado)
                 VALUES (1, 'Ana', 1000, 0.03, '2026-01-01', 'activo'),
                        (2, 'Ana', 1000, 0.03, '2026-01-01', 'pagado'),
                        (3, 'Ana', 500, 0.03, '2026-01-01', 'activo')",
                [],
            )
            .unwrap();
            conn.execute(
                "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes)
                 VALUES (1, 5000, '2026-01-02', 'total', 1000, 30)",
                [],
            )
            .unwrap();
        }
        let results = RiskService::evaluate_batch(db.connection(), None, date(2026, 6, 1)).unwrap();
        assert_eq!(results.len(), 3);
        // Ordenado por score descendente.
        assert!(
            results
                .windows(2)
                .all(|w| w[0].result.score >= w[1].result.score)
        );
        let counts = RiskService::risk_counts(db.connection(), date(2026, 6, 1)).unwrap();
        assert_eq!(counts.total, 3);
        assert_eq!(counts.low + counts.medium + counts.high, counts.total);
    }

    #[test]
    fn credit_limit_factors_and_justifications() {
        let db = db();
        {
            let conn = db.connection();
            let id = client(conn, "Ana");
            conn.execute(
                "INSERT INTO prestamos (nombre_cliente, monto, interes, fecha, estado)
                 VALUES ('Ana', 2000, 0.03, '2024-01-01', 'pagado')",
                [],
            )
            .unwrap();
            for (score, expected_factor) in [(800, 1.5), (700, 1.2), (550, 0.9), (300, 0.5)] {
                conn.execute(
                    "UPDATE clientes SET puntaje_crediticio = ?1 WHERE id = ?2",
                    [score, id],
                )
                .unwrap();
                let limit = RiskService::credit_limit(conn, "Ana", date(2026, 1, 1))
                    .unwrap()
                    .expect("cliente existente");
                assert_eq!(limit.max_paid, 2000.0);
                assert!(limit.suggested >= 0.0);
                assert!(!limit.justification.is_empty(), "{expected_factor}");
            }
        }
    }

    #[test]
    fn recommendations_cover_growth_structure_tracking_and_maintenance() {
        let db = db();
        let conn = db.connection();
        let id = client(conn, "Ana");
        // Crecimiento VIP: score alto, deuda 0 y muchos préstamos históricos.
        conn.execute(
            "UPDATE clientes SET puntaje_crediticio = 800, promedio_dias_pago = 1,
                total_prestamos_historicos = 6, prestamos_activos = 0 WHERE id = ?1",
            [id],
        )
        .unwrap();
        let items = RiskService::recommendations(conn, "Ana", date(2026, 1, 1)).unwrap();
        assert!(
            items
                .iter()
                .any(|i| i.kind == "CRECIMIENTO" && i.message.contains("VIP"))
        );
        // Crecimiento normal (<= 5 préstamos históricos).
        conn.execute(
            "UPDATE clientes SET total_prestamos_historicos = 2 WHERE id = ?1",
            [id],
        )
        .unwrap();
        let items = RiskService::recommendations(conn, "Ana", date(2026, 1, 1)).unwrap();
        assert!(
            items
                .iter()
                .any(|i| i.kind == "CRECIMIENTO" && i.message.contains("OPORTUNIDAD"))
        );
        // Estructura: más de 2 préstamos activos.
        conn.execute(
            "UPDATE clientes SET prestamos_activos = 3 WHERE id = ?1",
            [id],
        )
        .unwrap();
        let items = RiskService::recommendations(conn, "Ana", date(2026, 1, 1)).unwrap();
        assert!(items.iter().any(|i| i.kind == "ESTRUCTURA"));
        // Seguimiento: promedio de días alto.
        conn.execute(
            "UPDATE clientes SET promedio_dias_pago = 20 WHERE id = ?1",
            [id],
        )
        .unwrap();
        let items = RiskService::recommendations(conn, "Ana", date(2026, 1, 1)).unwrap();
        assert!(items.iter().any(|i| i.kind == "SEGUIMIENTO"));
        // Mantener: perfil estable sin otras señales.
        conn.execute(
            "UPDATE clientes SET puntaje_crediticio = 650, promedio_dias_pago = 1,
                total_prestamos_historicos = 3, prestamos_activos = 0 WHERE id = ?1",
            [id],
        )
        .unwrap();
        conn.execute("DELETE FROM prestamos", []).unwrap();
        let items = RiskService::recommendations(conn, "Ana", date(2026, 1, 1)).unwrap();
        assert!(items.iter().any(|i| i.kind == "MANTENER" && i.icon == "✅"));
        // Historial breve: sin préstamos y sin señales de seguimiento.
        conn.execute(
            "UPDATE clientes SET puntaje_crediticio = 400, total_prestamos_historicos = 0,
                prestamos_activos = 0 WHERE id = ?1",
            [id],
        )
        .unwrap();
        let items = RiskService::recommendations(conn, "Ana", date(2026, 1, 1)).unwrap();
        assert!(items.iter().any(|i| i.kind == "NUEVO"));
    }

    #[test]
    fn recalculation_without_loans_uses_defaults() {
        let db = db();
        {
            let conn = db.connection();
            client(conn, "Ana");
        }
        // Sin préstamos: sin historial ni antigüedad (factores por defecto).
        let update = RiskService::recalculate_score(db.connection(), "Ana", date(2026, 1, 1))
            .unwrap()
            .expect("cliente existente");
        assert!((300..=850).contains(&update.current));
    }

    #[test]
    fn batch_counts_medium_risk_and_closed_status() {
        let db = db();
        {
            let conn = db.connection();
            let id = client(conn, "Ana");
            conn.execute(
                "UPDATE clientes SET puntaje_crediticio = 300 WHERE id = ?1",
                [id],
            )
            .unwrap();
            conn.execute(
                "INSERT INTO prestamos (id, nombre_cliente, monto, interes, fecha, estado)
                 VALUES (1, 'Ana', 1000, 0.03, '2026-01-01', 'refinanciado'),
                        (2, 'Ana', 500, 0.03, '2026-01-01', 'activo')",
                [],
            )
            .unwrap();
        }
        // Fecha sin mora: el activo se clasifica por el puntaje histórico.
        let counts = RiskService::risk_counts(db.connection(), date(2026, 1, 15)).unwrap();
        assert_eq!(counts.total, 2);
        // El préstamo refinanciado se informa como liquidado.
        let results =
            RiskService::evaluate_batch(db.connection(), None, date(2026, 1, 15)).unwrap();
        // Un préstamo cerrado tiene saldo cero: se informa como liquidado
        // (la rama por estado es defensiva, ver nota en el código).
        assert!(
            results
                .iter()
                .any(|item| item.result.reason.contains("liquidado"))
        );
        // El activo con puntaje histórico bajo cae en riesgo medio.
        assert!(counts.medium >= 1, "{counts:?}");
    }

    #[test]
    fn batch_ties_break_by_id() {
        let db = db();
        {
            let conn = db.connection();
            client(conn, "Ana");
            // Dos préstamos idénticos: mismo score y mismos días de atraso.
            conn.execute(
                "INSERT INTO prestamos (id, nombre_cliente, monto, interes, fecha)
                 VALUES (1, 'Ana', 1000, 0.03, '2026-01-01'),
                        (2, 'Ana', 1000, 0.03, '2026-01-01')",
                [],
            )
            .unwrap();
        }
        let results = RiskService::evaluate_batch(db.connection(), None, date(2026, 2, 1)).unwrap();
        assert_eq!(results.len(), 2);
        // Empate total: gana el id menor.
        assert_eq!(results[0].loan.id, 1);
        assert_eq!(results[1].loan.id, 2);
    }

    #[test]
    fn batch_evaluation_with_and_without_filter() {
        let db = db_with_payments(10);
        let all = RiskService::evaluate_batch(db.connection(), None, date(2026, 6, 1)).unwrap();
        assert_eq!(all.len(), 1);
        let none =
            RiskService::evaluate_batch(db.connection(), Some(&[]), date(2026, 6, 1)).unwrap();
        assert!(none.is_empty());
        let one =
            RiskService::evaluate_batch(db.connection(), Some(&[1]), date(2026, 6, 1)).unwrap();
        assert_eq!(one.len(), 1);
    }
}
