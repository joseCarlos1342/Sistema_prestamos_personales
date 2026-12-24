//! Servicio de riesgo: evaluación de préstamos, puntaje crediticio v2 (0–1000)
//! con desglose por pilares y límite de crédito sugerido inteligente.

use chrono::{Datelike, NaiveDate};
use loan_domain::entities::{Client, Loan, LoanStatus, PaymentKind};
use loan_domain::financial::pending_balance;
use loan_domain::normalization::normalize_string;
use loan_domain::risk::{RiskResult, classify, not_found, settled};
use loan_domain::scoring::{
    CreditLimitAssessment, CreditPolicy, CreditProfile, ScoreBand, ScoreBreakdown,
    compute_credit_limit, compute_credit_score, payment_punctuality,
};
use loan_storage::client_repo::ClientRepository;
use loan_storage::loan_repo::{LoanFilter, LoanRepository};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::{Connection, OptionalExtension};
use rust_decimal::prelude::ToPrimitive;

use crate::cashflow_service::CashflowService;
use crate::error::AppError;

/// Estadísticas resumidas del cliente (compatibilidad y diagnóstico).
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

/// Análisis crediticio completo en tiempo real (puntaje + cupo + política).
#[derive(Debug, Clone, PartialEq)]
pub struct ClientCreditAnalysis {
    pub breakdown: ScoreBreakdown,
    pub limit: CreditLimit,
    pub policy: CreditPolicy,
}

/// Categoría textual (4 niveles) a partir del puntaje en escala 0–1000.
pub fn category_for_score(score: i32) -> &'static str {
    ScoreBand::from_score(score).risk_category()
}

/// Servicio de riesgo.
pub struct RiskService;

impl RiskService {
    /// Carga la política de riesgo y cupos desde `config_riesgo` (con valores
    /// por defecto seguros si faltan claves).
    pub fn load_policy(conn: &Connection) -> CreditPolicy {
        let mut policy = CreditPolicy::default();
        let Ok(mut stmt) = conn.prepare("SELECT nombre, valor FROM config_riesgo") else {
            return policy;
        };
        let Ok(rows) = stmt.query_map([], |row| {
            Ok((row.get::<_, String>(0)?, row.get::<_, f64>(1)?))
        }) else {
            return policy;
        };
        for row in rows.flatten() {
            let (name, val) = row;
            if !val.is_finite() || val < 0.0 {
                continue;
            }
            match name.as_str() {
                "dias_mora_bloqueo" => policy.max_overdue_days_block = (val.round() as u32).max(1),
                "max_prestamos_activos" => policy.max_active_loans = (val.round() as u32).max(1),
                "pct_amortizacion_primer_credito" => {
                    policy.first_loan_min_amortization_pct = (val.round() as u32).clamp(1, 100);
                }
                "dias_pausa_refinanciamiento" => policy.refinance_freeze_days = val.round() as i64,
                "multiplicador_maximo" => policy.max_multiplier = val.clamp(1.0, 3.0),
                "tope_maximo_cliente" => policy.global_client_cap = val,
                "monto_minimo_sugerido" => policy.min_suggested_amount = val,
                "multiplo_redondeo" => policy.rounding_step = val.max(1.0),
                _ => {}
            }
        }
        policy
    }

    /// Persiste la política de riesgo y cupos en `config_riesgo` con auditoría.
    pub fn save_policy(
        conn: &Connection,
        policy: &CreditPolicy,
        today: NaiveDate,
    ) -> Result<(), AppError> {
        let tx = conn.unchecked_transaction()?;
        let entries: [(&str, f64, &str); 8] = [
            (
                "dias_mora_bloqueo",
                f64::from(policy.max_overdue_days_block.max(1)),
                "Días de mora activa para bloquear cupo a $0",
            ),
            (
                "max_prestamos_activos",
                f64::from(policy.max_active_loans.max(1)),
                "Máximo de préstamos activos simultáneos",
            ),
            (
                "pct_amortizacion_primer_credito",
                f64::from(policy.first_loan_min_amortization_pct.clamp(1, 100)),
                "Porcentaje mínimo amortizado en primer crédito sin mora",
            ),
            (
                "dias_pausa_refinanciamiento",
                policy.refinance_freeze_days.max(0) as f64,
                "Días de pausa en aumentos de cupo tras refinanciamiento",
            ),
            (
                "multiplicador_maximo",
                policy.max_multiplier.clamp(1.0, 3.0),
                "Multiplicador máximo de cupo para clientes excelentes",
            ),
            (
                "tope_maximo_cliente",
                policy.global_client_cap.max(0.0),
                "Tope máximo de exposición por cliente",
            ),
            (
                "monto_minimo_sugerido",
                policy.min_suggested_amount.max(0.0),
                "Monto mínimo sugerible de cupo",
            ),
            (
                "multiplo_redondeo",
                policy.rounding_step.max(1.0),
                "Múltiplo de redondeo hacia abajo del cupo sugerido",
            ),
        ];
        let date_str = today.to_string();
        for (name, value, desc) in entries {
            tx.execute("DELETE FROM config_riesgo WHERE nombre = ?1", [name])?;
            tx.execute(
                "INSERT INTO config_riesgo (nombre, valor, descripcion, fecha_actualizacion)
                 VALUES (?1, ?2, ?3, ?4)",
                rusqlite::params![name, value, desc, date_str],
            )?;
        }
        let audit = serde_json::to_string(policy).ok();
        loan_storage::log_repo::LogRepository::new(&tx).append(
            "CONFIG_RIESGO",
            &format!(
                "Política de riesgo actualizada: mora>={}d, máx activos={}, mult={:.2}x, tope=${:.0}",
                policy.max_overdue_days_block,
                policy.max_active_loans,
                policy.max_multiplier,
                policy.global_client_cap
            ),
            audit.as_deref(),
        )?;
        tx.commit()?;
        Ok(())
    }

    /// Tope personalizado de cupo para un cliente (`None` = usa el tope global).
    pub fn client_cap_override(conn: &Connection, client_id: i64) -> Option<f64> {
        let key = format!("tope_cliente:{client_id}");
        conn.query_row(
            "SELECT valor FROM config_riesgo WHERE nombre = ?1 ORDER BY id DESC LIMIT 1",
            [&key],
            |row| row.get::<_, f64>(0),
        )
        .optional()
        .ok()
        .flatten()
        .filter(|v| v.is_finite() && *v >= 0.0)
    }

    /// Define o elimina el tope personalizado de un cliente en `config_riesgo`.
    pub fn set_client_cap(
        conn: &Connection,
        client_id: i64,
        client_name: &str,
        cap: Option<f64>,
        today: NaiveDate,
    ) -> Result<(), AppError> {
        let key = format!("tope_cliente:{client_id}");
        let tx = conn.unchecked_transaction()?;
        tx.execute("DELETE FROM config_riesgo WHERE nombre = ?1", [&key])?;
        let detail = if let Some(value) = cap.filter(|v| v.is_finite() && *v > 0.0) {
            tx.execute(
                "INSERT INTO config_riesgo (nombre, valor, descripcion, fecha_actualizacion)
                 VALUES (?1, ?2, ?3, ?4)",
                rusqlite::params![
                    &key,
                    value,
                    format!("Tope personalizado para {client_name}"),
                    today.to_string(),
                ],
            )?;
            format!("Tope personalizado para {client_name} (#{client_id}): ${value:.0}")
        } else {
            format!(
                "Tope personalizado eliminado para {client_name} (#{client_id}); usa tope global"
            )
        };
        loan_storage::log_repo::LogRepository::new(&tx).append("CONFIG_RIESGO", &detail, None)?;
        tx.commit()?;
        Ok(())
    }

    /// Evalúa un préstamo individual a una fecha de referencia.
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

    /// Construye el análisis crediticio completo en vivo (sin mutar BD).
    pub fn analyze_client(
        conn: &Connection,
        client_name: &str,
        reference: NaiveDate,
    ) -> Result<Option<ClientCreditAnalysis>, AppError> {
        let Some(client) = ClientRepository::new(conn).get_by_name(client_name)? else {
            return Ok(None);
        };
        let policy = Self::load_policy(conn);
        let profile = Self::build_credit_profile(conn, &client, reference, &policy)?;
        let breakdown = compute_credit_score(&profile, &policy);
        let assessment = compute_credit_limit(&profile, &breakdown, &policy);
        Ok(Some(ClientCreditAnalysis {
            breakdown,
            limit: CreditLimit::from_assessment(&assessment),
            policy,
        }))
    }

    /// Recalcula el puntaje de un cliente con el motor v2 (0–1000) y persiste
    /// el resultado con historial.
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
        let policy = Self::load_policy(conn);
        let profile = Self::build_credit_profile(conn, &client, reference, &policy)?;
        let breakdown = compute_credit_score(&profile, &policy);

        clients.update_score_with_category(
            client.id,
            breakdown.score,
            breakdown.risk_category,
            "Recálculo automático de riesgo (v2)",
            reference,
        )?;
        Ok(Some(ScoreUpdate {
            previous,
            current: breakdown.score,
        }))
    }

    /// Recalcula y persiste solo si cambió el puntaje o la categoría de riesgo
    /// (evita duplicar filas idénticas en `historial_puntajes` tras cada abono
    /// o mantenimiento periódico).
    pub fn recalculate_if_changed(
        conn: &Connection,
        client_name: &str,
        reference: NaiveDate,
        reason: &str,
    ) -> Result<Option<ScoreUpdate>, AppError> {
        let clients = ClientRepository::new(conn);
        let Some(client) = clients.get_by_name(client_name)? else {
            return Ok(None);
        };
        let previous = client.credit_score;
        let policy = Self::load_policy(conn);
        let profile = Self::build_credit_profile(conn, &client, reference, &policy)?;
        let breakdown = compute_credit_score(&profile, &policy);
        let current_cat: Option<String> = conn
            .query_row(
                "SELECT categoria_riesgo FROM clientes WHERE id = ?1",
                [client.id],
                |row| row.get(0),
            )
            .optional()?
            .flatten();
        if previous == breakdown.score && current_cat.as_deref() == Some(breakdown.risk_category) {
            return Ok(None);
        }
        clients.update_score_with_category(
            client.id,
            breakdown.score,
            breakdown.risk_category,
            reason,
            reference,
        )?;
        Ok(Some(ScoreUpdate {
            previous,
            current: breakdown.score,
        }))
    }

    /// Recalcula el puntaje de todos los clientes registrados que hayan cambiado
    /// y devuelve cuántos se actualizaron.
    pub fn recalculate_all(conn: &Connection, reference: NaiveDate) -> Result<usize, AppError> {
        let clients = ClientRepository::new(conn).list(100_000, 0)?;
        let mut updated = 0usize;
        for client in clients {
            if Self::recalculate_if_changed(
                conn,
                &client.name,
                reference,
                "Actualización periódica de riesgo",
            )?
            .is_some()
            {
                updated += 1;
            }
        }
        Ok(updated)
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
                scores.insert(normalize_string(&name), score);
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
                let historical = scores
                    .get(&normalize_string(&loan.client_name))
                    .copied()
                    .unwrap_or(500);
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

    /// Construye el perfil crediticio puro a partir del historial completo en BD.
    pub fn build_credit_profile(
        conn: &Connection,
        client: &Client,
        reference: NaiveDate,
        policy: &CreditPolicy,
    ) -> Result<CreditProfile, AppError> {
        let mut profile = CreditProfile::default();
        let loan_repo = LoanRepository::new(conn);
        let payment_repo = PaymentRepository::new(conn);

        // Todos los préstamos del cliente (insensible a mayúsculas/tildes),
        // ordenados del más reciente al más antiguo.
        let mut id_stmt = conn.prepare(
            "SELECT id FROM prestamos
             WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?1)
             ORDER BY fecha DESC, id DESC",
        )?;
        let loan_ids: Vec<i64> = id_stmt
            .query_map([&client.name], |row| row.get(0))?
            .collect::<Result<_, _>>()?;
        drop(id_stmt);

        let mut loans: Vec<Loan> = Vec::with_capacity(loan_ids.len());
        for id in loan_ids {
            if let Some(loan) = loan_repo.get(id)?
                && loan.status != LoanStatus::Annulled
            {
                loans.push(loan);
            }
        }

        let mut earliest_start: Option<NaiveDate> = None;
        let mut timed_samples: Vec<(NaiveDate, f64)> = Vec::new();

        for loan in &loans {
            earliest_start = Some(match earliest_start {
                Some(prev) => prev.min(loan.start_date),
                None => loan.start_date,
            });
            let payments = payment_repo.list_by_loan(loan.id)?;
            let entries: Vec<_> = payments.iter().map(|p| p.to_entry()).collect();
            let principal = loan.principal.value().to_f64().unwrap_or(0.0);

            // Condonaciones en este préstamo.
            let cond_date = payments
                .iter()
                .map(|p| p.date)
                .max()
                .unwrap_or(loan.start_date);
            let cond_age = (reference - cond_date).num_days().max(0);
            let has_cap_cond = loan.capital_condoned.is_positive();
            let has_int_cond =
                loan.interest_condoned.is_positive() || loan.late_interest_condoned.is_positive();
            if has_cap_cond {
                if cond_age <= 365 {
                    profile.capital_condonations_recent_12m += 1;
                } else if cond_age <= 730 {
                    profile.capital_condonations_mid_24m += 1;
                } else {
                    profile.capital_condonations_old += 1;
                }
            }
            if has_int_cond {
                if cond_age <= 365 {
                    profile.interest_condonations_recent_12m += 1;
                } else {
                    profile.interest_condonations_old += 1;
                }
            }

            match loan.status {
                LoanStatus::Active => {
                    let balance = pending_balance(loan, &entries, reference);
                    let total_pending = balance.total().value().to_f64().unwrap_or(0.0);
                    let cap_pending = balance.capital_pending.value().to_f64().unwrap_or(0.0);
                    if total_pending >= 1.0 {
                        profile.active_loans += 1;
                        profile.active_original_principal += principal;
                        profile.real_active_capital += cap_pending;
                        profile.real_active_total += total_pending;
                        profile.max_days_overdue =
                            profile.max_days_overdue.max(balance.days_overdue);
                    }
                }
                LoanStatus::Paid => {
                    profile.total_paid_loans += 1;
                    if !has_cap_cond && !has_int_cond {
                        profile.clean_paid_loans += 1;
                        profile.paid_clean_amounts_recent_first.push(principal);
                    } else {
                        profile.paid_condoned_max = profile.paid_condoned_max.max(principal);
                    }
                }
                _ => {}
            }

            // Muestras de puntualidad real contra la frecuencia de ESTE préstamo.
            let expected_period = loan.frequency.period_days().max(1);
            let mut real_payments: Vec<_> = payments
                .iter()
                .filter(|p| {
                    matches!(
                        p.kind,
                        PaymentKind::Capital
                            | PaymentKind::Interest
                            | PaymentKind::Total
                            | PaymentKind::CapitalInterest
                            | PaymentKind::Mixed
                    )
                })
                .collect();
            real_payments.sort_by_key(|p| (p.date, p.id));

            let mut prev_date = loan.start_date;
            for (idx, payment) in real_payments.iter().enumerate() {
                let had_late = payment.late_interest.is_positive();
                let gap = if idx == 0 {
                    if let Some(first_due) = loan.due_date {
                        let delay = (payment.date - first_due).num_days().max(0);
                        expected_period + delay
                    } else {
                        (payment.date - loan.start_date).num_days().max(0)
                    }
                } else {
                    (payment.date - prev_date).num_days().max(0)
                };
                timed_samples.push((
                    payment.date,
                    payment_punctuality(gap, expected_period, had_late),
                ));
                prev_date = payment.date;
            }
        }

        timed_samples.sort_by_key(|(date, _)| *date);
        profile.punctuality_samples = timed_samples.into_iter().map(|(_, s)| s).collect();

        profile.months_active = earliest_start
            .map(|start| {
                let months = (reference.year() - start.year()) * 12
                    + (reference.month() as i32 - start.month() as i32);
                i64::from(months.max(0))
            })
            .unwrap_or(0);

        // Refinanciamientos con decaimiento temporal.
        let mut refi_stmt = conn.prepare(
            "SELECT r.fecha_refinanciamiento
             FROM refinanciamientos r
             JOIN prestamos p ON p.id = r.prestamo_original_id
             WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?1)",
        )?;
        let refi_dates: Vec<String> = refi_stmt
            .query_map([&client.name], |row| row.get(0))?
            .collect::<Result<_, _>>()?;
        drop(refi_stmt);
        for raw in refi_dates {
            let age = parse_date_prefix(&raw)
                .map(|d| (reference - d).num_days().max(0))
                .unwrap_or(180);
            if age <= policy.refinance_freeze_days {
                profile.refinancings_recent += 1;
                let left = (policy.refinance_freeze_days - age).max(1);
                profile.days_until_refinance_unfreeze = Some(
                    profile
                        .days_until_refinance_unfreeze
                        .map_or(left, |prev| prev.max(left)),
                );
            } else if age <= 365 {
                profile.refinancings_mid += 1;
            } else {
                profile.refinancings_old += 1;
            }
        }

        // Consolidaciones con decaimiento temporal.
        let mut cons_stmt = conn.prepare(
            "SELECT c.fecha_consolidacion
             FROM consolidaciones c
             JOIN prestamos p ON p.id = c.prestamo_consolidado_id
             WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?1)",
        )?;
        let cons_dates: Vec<String> = cons_stmt
            .query_map([&client.name], |row| row.get(0))?
            .collect::<Result<_, _>>()?;
        drop(cons_stmt);
        for raw in cons_dates {
            let age = parse_date_prefix(&raw)
                .map(|d| (reference - d).num_days().max(0))
                .unwrap_or(180);
            if age <= 180 {
                profile.consolidations_recent += 1;
            } else {
                profile.consolidations_old += 1;
            }
        }

        // Liquidez prestable real del negocio (si flujo de caja está configurado).
        if CashflowService::config(conn, "saldo_inicial")?.is_some() {
            let balance = CashflowService::current_balance(conn)?
                .value()
                .to_f64()
                .unwrap_or(0.0);
            let reserve = CashflowService::config(conn, "umbral_liquidez")?
                .and_then(|v| v.parse::<f64>().ok())
                .unwrap_or(0.0);
            profile.available_liquidity = Some((balance - reserve).max(0.0));
        }

        // Tope personalizado opcional por cliente (`tope_cliente:<id>` en config_riesgo).
        let override_key = format!("tope_cliente:{}", client.id);
        let custom_cap: Option<f64> = conn
            .query_row(
                "SELECT valor FROM config_riesgo WHERE nombre = ?1",
                [&override_key],
                |row| row.get(0),
            )
            .optional()
            .ok()
            .flatten();
        profile.client_cap_override = custom_cap.filter(|v| v.is_finite() && *v >= 0.0);

        Ok(profile)
    }

    /// Estadísticas resumidas del cliente.
    pub fn client_stats(
        conn: &Connection,
        client: &Client,
        reference: NaiveDate,
    ) -> Result<ClientStats, AppError> {
        let mut statement = conn.prepare(
            "SELECT a.fecha FROM abonos a
             JOIN prestamos p ON p.id = a.prestamo_id
             WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?1)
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
                .filter_map(|text| parse_date_prefix(text))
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
            "SELECT MIN(fecha) FROM prestamos
             WHERE NORMALIZE(nombre_cliente) = NORMALIZE(?1) AND estado != 'anulado'",
            [&client.name],
            |row| row.get(0),
        )?;
        let months_active = first_loan
            .as_deref()
            .and_then(parse_date_prefix)
            .map(|start| {
                let months = (reference.year() - start.year()) * 12
                    + (reference.month() as i32 - start.month() as i32);
                i64::from(months.max(0))
            })
            .unwrap_or(0);

        let interest: f64 = conn.query_row(
            "SELECT COALESCE(SUM(a.monto_interes), 0) + COALESCE(SUM(a.monto_interes_mora), 0)
             FROM abonos a JOIN prestamos p ON p.id = a.prestamo_id
             WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?1)",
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

    /// Límite de crédito sugerido inteligente (motor v2).
    pub fn credit_limit(
        conn: &Connection,
        client_name: &str,
        reference: NaiveDate,
    ) -> Result<Option<CreditLimit>, AppError> {
        Ok(Self::analyze_client(conn, client_name, reference)?.map(|analysis| analysis.limit))
    }

    /// Recomendaciones estratégicas para un cliente basadas en el análisis v2.
    pub fn recommendations(
        conn: &Connection,
        client_name: &str,
        reference: NaiveDate,
    ) -> Result<Vec<Recommendation>, AppError> {
        let Some(client) = ClientRepository::new(conn).get_by_name(client_name)? else {
            return Ok(Vec::new());
        };
        let policy = Self::load_policy(conn);
        let profile = Self::build_credit_profile(conn, &client, reference, &policy)?;
        let breakdown = compute_credit_score(&profile, &policy);
        let limit = compute_credit_limit(&profile, &breakdown, &policy);

        let mut items = Vec::new();

        if profile.max_days_overdue >= policy.max_overdue_days_block {
            items.push(Recommendation::new(
                "RESTRICCIÓN",
                &format!(
                    "MORA ACTIVA ({} días). Detener nuevos créditos hasta regularizar el pago.",
                    profile.max_days_overdue
                ),
                1,
            ));
        } else if let Some(reason) = &limit.block_reason {
            items.push(Recommendation::new("RESTRICCIÓN", reason, 1));
        } else if breakdown.score >= 800 && limit.eligible {
            let message = if profile.clean_paid_loans >= 3 {
                "VIP: Cliente leal e impecable. Habilitado para cupo preferencial hasta 1,5×."
            } else {
                "OPORTUNIDAD: Perfil sólido y puntual. Apto para ampliación gradual de cupo."
            };
            items.push(Recommendation::new("CRECIMIENTO", message, 2));
        }

        if profile.active_loans >= policy.max_active_loans {
            items.push(Recommendation::new(
                "ESTRUCTURA",
                &format!(
                    "CONSOLIDAR O LIQUIDAR: Posee {} préstamos activos (límite {}).",
                    profile.active_loans, policy.max_active_loans
                ),
                3,
            ));
        }

        if limit.growth_frozen {
            items.push(Recommendation::new(
                "SEGUIMIENTO",
                "PAUSA DE CRECIMIENTO: Refinanciamiento o condonación reciente; no elevar cupo aún.",
                4,
            ));
        }

        if limit.limited_by_liquidity {
            items.push(Recommendation::new(
                "LIQUIDEZ",
                "TECHO DE CAJA: El cliente califica por más cupo, pero está acotado por liquidez disponible.",
                5,
            ));
        }

        if profile.total_paid_loans == 0 && profile.active_loans <= 1 {
            items.push(Recommendation::new(
                "NUEVO",
                "HISTORIAL INICIAL: Validar cumplimiento del primer ciclo antes de ampliar cupo.",
                6,
            ));
        }

        if items.is_empty() && breakdown.score >= 650 {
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
            "LIQUIDEZ" => "💧",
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

/// Límite de crédito calculado (v2 con compatibilidad de campos previos).
#[derive(Debug, Clone, PartialEq)]
pub struct CreditLimit {
    /// Monto disponible sugerido (redondeado hacia abajo a múltiplos de $50.000).
    pub suggested: f64,
    /// Confianza en porcentaje (0–100).
    pub confidence: i32,
    pub justification: String,
    /// Base histórica demostrada (antes `max_paid`).
    pub max_paid: f64,
    /// Capital realmente pendiente hoy (antes monto original activo).
    pub active_debt: f64,
    /// Disponible personal antes de aplicar el techo de liquidez en caja.
    pub personal_available: f64,
    /// Techo total de exposición del cliente.
    pub total_ceiling: f64,
    /// Multiplicador efectivo aplicado.
    pub effective_multiplier: f64,
    /// Si califica para nuevo crédito hoy.
    pub eligible: bool,
    /// Si fue recortado por liquidez disponible en caja.
    pub limited_by_liquidity: bool,
    /// Si tiene pausa de aumento de cupo por refinanciamiento/condonación.
    pub growth_frozen: bool,
    /// Motivo de bloqueo duro si `eligible == false`.
    pub block_reason: Option<String>,
    /// Consejos accionables para subir puntaje y cupo.
    pub tips: Vec<String>,
}

impl CreditLimit {
    fn from_assessment(a: &CreditLimitAssessment) -> Self {
        Self {
            suggested: a.suggested,
            confidence: a.confidence,
            justification: a.justification.clone(),
            max_paid: a.proven_baseline,
            active_debt: a.real_active_capital,
            personal_available: a.personal_available,
            total_ceiling: a.total_ceiling,
            effective_multiplier: a.effective_multiplier,
            eligible: a.eligible,
            limited_by_liquidity: a.limited_by_liquidity,
            growth_frozen: a.growth_frozen,
            block_reason: a.block_reason.clone(),
            tips: a.tips.clone(),
        }
    }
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

fn parse_date_prefix(text: &str) -> Option<NaiveDate> {
    NaiveDate::parse_from_str(text.get(..10).unwrap_or(text), "%Y-%m-%d").ok()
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

    fn client(conn: &rusqlite::Connection, name: &str) -> i64 {
        loan_storage::client_repo::ClientRepository::new(conn)
            .get_or_create(name, date(2026, 1, 1))
            .unwrap()
    }

    #[test]
    fn score_categories_cover_unified_0_to_1000_ranges() {
        assert_eq!(category_for_score(950), "BAJO");
        assert_eq!(category_for_score(800), "BAJO");
        assert_eq!(category_for_score(799), "MEDIO-BAJO");
        assert_eq!(category_for_score(650), "MEDIO-BAJO");
        assert_eq!(category_for_score(649), "MEDIO-ALTO");
        assert_eq!(category_for_score(450), "MEDIO-ALTO");
        assert_eq!(category_for_score(449), "ALTO");
        assert_eq!(category_for_score(0), "ALTO");
    }

    #[test]
    fn evaluation_handles_missing_loan() {
        let db = db();
        let result = RiskService::evaluate(db.connection(), 999, date(2026, 1, 1)).unwrap();
        assert_eq!(result.level, loan_domain::entities::RiskLevel::High);
        assert!(result.reason.contains("no encontrado"));
    }

    #[test]
    fn recalculation_rewards_punctual_veteran_and_penalizes_overdue() {
        let db = db();
        {
            let conn = db.connection();
            client(conn, "Ana");
            // 3 préstamos pagados puntualmente en 2 años.
            conn.execute(
                "INSERT INTO prestamos (id, nombre_cliente, monto, interes, fecha, frecuencia_pago, estado)
                 VALUES (1, 'Ana', 500000, 0.05, '2024-01-01', 'mensual', 'pagado'),
                        (2, 'Ana', 800000, 0.05, '2024-09-01', 'mensual', 'pagado'),
                        (3, 'Ana', 1000000, 0.05, '2025-06-01', 'mensual', 'pagado')",
                [],
            )
            .unwrap();
            conn.execute(
                "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes)
                 VALUES (1, 525000, '2024-02-01', 'total', 500000, 25000),
                        (2, 840000, '2024-10-01', 'total', 800000, 40000),
                        (3, 1050000, '2025-07-01', 'total', 1000000, 50000)",
                [],
            )
            .unwrap();
        }
        let update = RiskService::recalculate_score(db.connection(), "Ana", date(2026, 6, 1))
            .unwrap()
            .expect("cliente existente");
        assert!(
            update.current >= 850,
            "veterana puntual: {}",
            update.current
        );

        let limit = RiskService::credit_limit(db.connection(), "Ana", date(2026, 6, 1))
            .unwrap()
            .unwrap();
        assert!(limit.eligible);
        assert!(
            limit.suggested >= 1_300_000.0,
            "cupo progresivo: {}",
            limit.suggested
        );
        assert_eq!(limit.suggested % 50_000.0, 0.0);

        // Si abre un préstamo y cae en mora, el puntaje baja y el cupo se bloquea a $0.
        db.connection()
            .execute(
                "INSERT INTO prestamos (id, nombre_cliente, monto, interes, fecha, fecha_vencimiento, estado)
                 VALUES (4, 'Ana', 1000000, 0.05, '2026-04-01', '2026-05-01', 'activo')",
                [],
            )
            .unwrap();
        let overdue_analysis =
            RiskService::analyze_client(db.connection(), "Ana", date(2026, 6, 1))
                .unwrap()
                .unwrap();
        assert!(overdue_analysis.breakdown.score < update.current);
        assert_eq!(overdue_analysis.limit.suggested, 0.0);
        assert!(!overdue_analysis.limit.eligible);
    }

    #[test]
    fn real_pending_capital_is_used_instead_of_original_principal() {
        let db = db();
        {
            let conn = db.connection();
            client(conn, "Carlos");
            // 1 préstamo pagado de $1M y 1 activo de $1M con $800k ya amortizados.
            conn.execute(
                "INSERT INTO prestamos (id, nombre_cliente, monto, interes, fecha, fecha_vencimiento, estado)
                 VALUES (1, 'Carlos', 1000000, 0.05, '2025-01-01', '2025-02-01', 'pagado'),
                        (2, 'Carlos', 1000000, 0.05, '2026-05-01', '2026-06-15', 'activo')",
                [],
            )
            .unwrap();
            conn.execute(
                "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes)
                 VALUES (1, 1050000, '2025-02-01', 'total', 1000000, 50000),
                        (2, 850000, '2026-05-20', 'total', 800000, 50000)",
                [],
            )
            .unwrap();
        }
        let limit = RiskService::credit_limit(db.connection(), "Carlos", date(2026, 6, 1))
            .unwrap()
            .unwrap();
        // Capital pendiente real = $200.000 (NO $1.000.000).
        assert_eq!(limit.active_debt, 200_000.0);
        assert!(limit.eligible);
        assert!(
            limit.suggested >= 800_000.0,
            "cupo real: {}",
            limit.suggested
        );
    }

    #[test]
    fn policy_overrides_from_config_riesgo_are_applied() {
        let db = db();
        let conn = db.connection();
        conn.execute(
            "INSERT INTO config_riesgo (nombre, valor, descripcion, fecha_actualizacion)
             VALUES ('tope_maximo_cliente', 2000000, 'Tope', '2026-01-01'),
                    ('max_prestamos_activos', 1, 'Estricto', '2026-01-01'),
                    ('dias_mora_bloqueo', 5, 'Tolerancia', '2026-01-01')",
            [],
        )
        .unwrap();
        let policy = RiskService::load_policy(conn);
        assert_eq!(policy.global_client_cap, 2_000_000.0);
        assert_eq!(policy.max_active_loans, 1);
        assert_eq!(policy.max_overdue_days_block, 5);
    }

    #[test]
    fn recalculate_if_changed_avoids_duplicate_history_rows() {
        let db = db();
        client(db.connection(), "Ana");
        let first =
            RiskService::recalculate_if_changed(db.connection(), "Ana", date(2026, 1, 1), "auto")
                .unwrap();
        assert!(first.is_some());
        let second =
            RiskService::recalculate_if_changed(db.connection(), "Ana", date(2026, 1, 2), "auto")
                .unwrap();
        assert!(second.is_none());
        let rows: i64 = db
            .connection()
            .query_row("SELECT COUNT(*) FROM historial_puntajes", [], |r| r.get(0))
            .unwrap();
        assert_eq!(rows, 1);
    }

    #[test]
    fn missing_client_returns_none_and_empty_recommendations() {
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
    fn batch_evaluation_covers_settled_states_and_sorting() {
        let db = db();
        {
            let conn = db.connection();
            client(conn, "Ana");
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
        assert!(
            results
                .windows(2)
                .all(|w| w[0].result.score >= w[1].result.score)
        );
        let counts = RiskService::risk_counts(db.connection(), date(2026, 6, 1)).unwrap();
        assert_eq!(counts.total, 3);
        assert_eq!(counts.low + counts.medium + counts.high, counts.total);
    }
}
