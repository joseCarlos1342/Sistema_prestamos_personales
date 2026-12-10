//! Servicio de estadísticas y KPIs del negocio.
//!
//! Reimplementa `app/domain/services/statistics.py` sobre el motor de saldos
//! verificado. Correcciones documentadas en `rust/BEHAVIOR_CHANGES.md`:
//! - Las alertas usan el próximo vencimiento real y el saldo pendiente
//!   (sin reconstruir tablas de amortización ni mezclar magnitudes).
//! - `top_clientes` solo suma abonos reales (no reestructuraciones).
//! - `ganancias_detalladas`: el interés directo de abonos de tipo `capital` es
//!   0 y el total incluye los extras.
//! - La proyección de capital reinvertido avanza meses calendario, no 30 días.
//! - Dinero con [`Money`] (decimal exacto) en toda la API.

use chrono::{Datelike, NaiveDate};
use loan_domain::entities::{LoanStatus, PendingBalance};
use loan_domain::financial::pending_balance;
use loan_domain::money::Money;
use loan_storage::client_repo::ClientRepository;
use loan_storage::loan_repo::{LoanFilter, LoanRepository};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::Connection;

use crate::error::AppError;

/// KPIs principales del dashboard.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct KpiSummary {
    pub active_loans_with_balance: i64,
    pub paid_loans: i64,
    pub active_portfolio: Money,
    pub pending_interest: Money,
    pub total_investment: Money,
    pub total_recovered: Money,
    pub recovered_capital: Money,
    pub total_earnings: Money,
    pub payments_count: i64,
    pub unique_clients: i64,
    pub loans_this_month: i64,
    pub recovered_this_month: Money,
    pub recovery_rate_tenths: i64,
    pub average_rate: Money,
}

/// Ganancia mensual detallada.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DetailedEarning {
    pub month: String,
    pub interest: Money,
    pub late_interest: Money,
    pub extras: Money,
    pub total: Money,
}

/// Condonaciones totales.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct CondonationTotals {
    pub capital: Money,
    pub interest: Money,
    pub total: Money,
}

/// Alerta de vencimiento.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DueAlert {
    pub loan_id: i64,
    pub client: String,
    pub due_date: NaiveDate,
    /// Días desde hoy (negativo = vencida).
    pub days: i64,
    pub pending: Money,
    pub loan_amount: Money,
}

/// Rotación de cartera (préstamos pagados por mes).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RotationEntry {
    pub month: String,
    pub count: i64,
    pub amount: Money,
}

/// Top clientes por abonos reales.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TopClient {
    pub client: String,
    pub total_paid: Money,
    pub loans: i64,
}

/// Comparativa de clientes.
#[derive(Debug, Clone, PartialEq)]
pub struct ClientComparison {
    pub client: String,
    pub loans: i64,
    pub lent: Money,
    pub paid: Money,
    pub finished: i64,
    pub score: Option<i32>,
}

/// Deudor con mayor saldo.
#[derive(Debug, Clone, PartialEq)]
pub struct TopDebtor {
    pub client: String,
    pub balance: Money,
    pub percentage: f64,
    pub level: &'static str,
}

/// KPIs del centro de alertas.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct AlertKpis {
    pub overdue_loans: i64,
    pub overdue_portfolio: Money,
    pub upcoming_expirations: i64,
    pub recovery_rate_tenths: i64,
}

/// Proyección de capital por mes.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ProjectionEntry {
    pub month: String,
    pub projected: Money,
    pub kind: &'static str,
}

/// Servicio de estadísticas.
pub struct StatisticsService;

impl StatisticsService {
    /// KPIs principales a una fecha.
    pub fn kpis(conn: &Connection, reference: NaiveDate) -> Result<KpiSummary, AppError> {
        let loans = LoanRepository::new(conn).list(&LoanFilter {
            limit: 1_000_000,
            ..Default::default()
        })?;
        let paid_loans = loans
            .iter()
            .filter(|loan| loan.status == LoanStatus::Paid)
            .count() as i64;
        let ids: Vec<i64> = loans
            .iter()
            .filter(|loan| !loan.status.is_closed())
            .map(|loan| loan.id)
            .collect();
        let mut entries = PaymentRepository::new(conn).entries_for_loans(&ids)?;

        let mut active_with_balance = 0;
        let mut active_portfolio = Money::ZERO;
        let mut pending_interest = Money::ZERO;
        for loan in loans.iter().filter(|loan| !loan.status.is_closed()) {
            let payments = entries.remove(&loan.id).unwrap_or_default();
            let balance = pending_balance(loan, &payments, reference);
            if balance.total() > Money::from(1i64) {
                active_with_balance += 1;
                active_portfolio += balance.capital_pending;
                pending_interest += balance.current_interest;
            }
        }

        let payments = PaymentRepository::new(conn);
        let total_recovered = payments.recovered_total(reference)?;
        let recovered_capital = payments.recovered_capital(reference)?;
        let total_earnings = payments.interest_collected(reference)?;
        let recovered_this_month = payments.recovered_this_month(reference)?;
        let payments_count = payments.count(None)?;

        let total_investment: f64 = conn.query_row(
            "SELECT COALESCE(SUM(p.monto), 0) FROM prestamos p
             WHERE COALESCE(p.estado, 'activo') <> 'anulado'
               AND NOT EXISTS (SELECT 1 FROM refinanciamientos r WHERE r.prestamo_refinanciado_id = p.id)
               AND NOT EXISTS (SELECT 1 FROM consolidaciones c WHERE c.prestamo_consolidado_id = p.id)",
            [],
            |row| row.get(0),
        )?;
        let total_investment = Money::from_f64_repr(total_investment).unwrap_or_default();
        let recovery_rate_tenths = if total_investment.value() > rust_decimal::Decimal::ZERO {
            use rust_decimal::prelude::ToPrimitive;
            let tenths = recovered_capital.value() * rust_decimal::Decimal::ONE_HUNDRED
                / total_investment.value()
                * rust_decimal::Decimal::TEN;
            tenths.round().to_i64().unwrap_or(0)
        } else {
            0
        };

        let unique_clients: i64 = conn.query_row(
            "SELECT COUNT(DISTINCT nombre_cliente) FROM prestamos",
            [],
            |row| row.get(0),
        )?;
        let month = reference.format("%Y-%m").to_string();
        let loans_this_month: i64 = conn.query_row(
            "SELECT COUNT(*) FROM prestamos WHERE strftime('%Y-%m', fecha) = ?1",
            [&month],
            |row| row.get(0),
        )?;
        let average_rate: Option<f64> = conn.query_row(
            "SELECT AVG(interes) FROM prestamos WHERE interes IS NOT NULL",
            [],
            |row| row.get(0),
        )?;

        Ok(KpiSummary {
            active_loans_with_balance: active_with_balance,
            paid_loans,
            active_portfolio,
            pending_interest,
            total_investment,
            total_recovered,
            recovered_capital,
            total_earnings,
            payments_count,
            unique_clients,
            loans_this_month,
            recovered_this_month,
            recovery_rate_tenths,
            average_rate: Money::from_f64_repr(average_rate.unwrap_or(0.0)).unwrap_or_default(),
        })
    }

    /// Ganancias mensuales detalladas (más reciente primero).
    pub fn detailed_earnings(
        conn: &Connection,
        months: i64,
        reference: NaiveDate,
    ) -> Result<Vec<DetailedEarning>, AppError> {
        let mut statement = conn.prepare(
            "SELECT strftime('%Y-%m', fecha) AS mes,
                    SUM(CASE WHEN tipo = 'interes' THEN monto
                             WHEN tipo IN ('total', 'mixto', 'capital_interes')
                                 THEN COALESCE(monto_interes, 0)
                             ELSE 0 END),
                    SUM(COALESCE(monto_interes_mora, 0)),
                    SUM(COALESCE(monto_interes_extra, 0))
             FROM abonos
             WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
               AND date(fecha) <= date(?1)
             GROUP BY strftime('%Y-%m', fecha)
             ORDER BY mes DESC LIMIT ?2",
        )?;
        let rows = statement.query_map(
            rusqlite::params![reference.to_string(), months.max(0)],
            |row| {
                let interest = Money::from_f64_repr(row.get::<_, Option<f64>>(1)?.unwrap_or(0.0))
                    .unwrap_or_default();
                let late = Money::from_f64_repr(row.get::<_, Option<f64>>(2)?.unwrap_or(0.0))
                    .unwrap_or_default();
                let extras = Money::from_f64_repr(row.get::<_, Option<f64>>(3)?.unwrap_or(0.0))
                    .unwrap_or_default();
                Ok(DetailedEarning {
                    month: row.get::<_, Option<String>>(0)?.unwrap_or_default(),
                    interest,
                    late_interest: late,
                    extras,
                    total: interest + late + extras,
                })
            },
        )?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Totales de condonaciones registradas en préstamos.
    pub fn total_condonations(conn: &Connection) -> Result<CondonationTotals, AppError> {
        let (capital, interest, late): (Option<f64>, Option<f64>, Option<f64>) = conn.query_row(
            "SELECT SUM(COALESCE(capital_condonado, 0)),
                        SUM(COALESCE(interes_corriente_condonado, 0)),
                        SUM(COALESCE(interes_mora_condonado, 0))
                 FROM prestamos",
            [],
            |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?)),
        )?;
        let capital = Money::from_f64_repr(capital.unwrap_or(0.0)).unwrap_or_default();
        let interest = Money::from_f64_repr(interest.unwrap_or(0.0)).unwrap_or_default()
            + Money::from_f64_repr(late.unwrap_or(0.0)).unwrap_or_default();
        Ok(CondonationTotals {
            capital,
            interest,
            total: capital + interest,
        })
    }

    /// Intereses extra cobrados.
    pub fn extra_earnings(conn: &Connection, reference: NaiveDate) -> Result<Money, AppError> {
        let value: Option<f64> = conn.query_row(
            "SELECT COALESCE(SUM(monto_interes_extra), 0) FROM abonos
             WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
               AND date(fecha) <= date(?1)",
            [reference.to_string()],
            |row| row.get(0),
        )?;
        Ok(Money::from_f64_repr(value.unwrap_or(0.0)).unwrap_or_default())
    }

    /// Alertas de vencimiento separadas en próximas y vencidas.
    pub fn due_alerts(
        conn: &Connection,
        reference: NaiveDate,
        window_days: i64,
    ) -> Result<(Vec<DueAlert>, Vec<DueAlert>), AppError> {
        let loans = LoanRepository::new(conn).list(&LoanFilter {
            status: Some(LoanStatus::Active),
            limit: 1_000_000,
            ..Default::default()
        })?;
        let ids: Vec<i64> = loans.iter().map(|loan| loan.id).collect();
        let mut entries = PaymentRepository::new(conn).entries_for_loans(&ids)?;

        let mut upcoming = Vec::new();
        let mut overdue = Vec::new();
        for loan in &loans {
            let payments = entries.remove(&loan.id).unwrap_or_default();
            let balance = pending_balance(loan, &payments, reference);
            if balance.total() <= Money::ZERO {
                continue;
            }
            let last_payment = payments
                .iter()
                .filter(|payment| payment.kind.is_real_payment())
                .map(|payment| payment.date)
                .max();
            let due = loan_domain::dates::next_due_date(
                loan.start_date,
                loan.due_date,
                last_payment,
                loan.frequency,
            );
            let days = (due - reference).num_days();
            let alert = DueAlert {
                loan_id: loan.id,
                client: loan.client_name.clone(),
                due_date: due,
                days,
                pending: balance.total(),
                loan_amount: loan.principal,
            };
            if days < 0 {
                overdue.push(alert);
            } else if days <= window_days {
                upcoming.push(alert);
            }
        }
        upcoming.sort_by_key(|alert| (alert.due_date, alert.loan_id));
        overdue.sort_by_key(|alert| (alert.due_date, alert.loan_id));
        Ok((upcoming, overdue))
    }

    /// Rotación de cartera: préstamos pagados agrupados por mes de último pago.
    pub fn portfolio_rotation(
        conn: &Connection,
        months: i64,
    ) -> Result<Vec<RotationEntry>, AppError> {
        let mut statement = conn.prepare(
            "WITH prestamos_pagados AS (
                SELECT p.id, p.monto, MAX(a.fecha) AS fecha_pago
                FROM prestamos p JOIN abonos a ON a.prestamo_id = p.id
                WHERE p.estado = 'pagado'
                GROUP BY p.id
             )
             SELECT strftime('%Y-%m', fecha_pago) AS mes, COUNT(*), SUM(monto)
             FROM prestamos_pagados
             GROUP BY strftime('%Y-%m', fecha_pago)
             ORDER BY mes DESC LIMIT ?1",
        )?;
        let rows = statement.query_map([months.max(1)], |row| {
            Ok(RotationEntry {
                month: row.get::<_, Option<String>>(0)?.unwrap_or_default(),
                count: row.get(1)?,
                amount: Money::from_f64_repr(row.get::<_, Option<f64>>(2)?.unwrap_or(0.0))
                    .unwrap_or_default(),
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Top clientes por abonos reales.
    pub fn top_clients(conn: &Connection, limit: i64) -> Result<Vec<TopClient>, AppError> {
        let mut statement = conn.prepare(
            "SELECT p.nombre_cliente, SUM(a.monto), COUNT(DISTINCT p.id)
             FROM prestamos p JOIN abonos a ON a.prestamo_id = p.id
             WHERE a.tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
             GROUP BY p.nombre_cliente
             ORDER BY SUM(a.monto) DESC LIMIT ?1",
        )?;
        let rows = statement.query_map([limit.max(1)], |row| {
            Ok(TopClient {
                client: row.get(0)?,
                total_paid: Money::from_f64_repr(row.get::<_, Option<f64>>(1)?.unwrap_or(0.0))
                    .unwrap_or_default(),
                loans: row.get(2)?,
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Comparativa por cliente (préstamos activos y pagados).
    pub fn client_comparison(conn: &Connection) -> Result<Vec<ClientComparison>, AppError> {
        let _ = ClientRepository::new(conn); // el JOIN se hace en SQL
        let mut statement = conn.prepare(
            "WITH prestamos_resumen AS (
                SELECT nombre_cliente, COUNT(*) AS total_prestamos, SUM(monto) AS total_prestado,
                       SUM(CASE WHEN estado = 'pagado' THEN 1 ELSE 0 END) AS prestamos_pagados
                FROM prestamos WHERE estado IN ('activo', 'pagado') GROUP BY nombre_cliente
             ), pagos_resumen AS (
                SELECT p.nombre_cliente, COALESCE(SUM(a.monto), 0) AS total_abonado
                FROM prestamos p LEFT JOIN abonos a ON a.prestamo_id = p.id
                    AND a.tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
                WHERE p.estado IN ('activo', 'pagado') GROUP BY p.nombre_cliente
             )
             SELECT pr.nombre_cliente, pr.total_prestamos, pr.total_prestado,
                    COALESCE(pa.total_abonado, 0), pr.prestamos_pagados, c.puntaje_crediticio
             FROM prestamos_resumen pr
             LEFT JOIN pagos_resumen pa ON pa.nombre_cliente = pr.nombre_cliente
             LEFT JOIN clientes c ON c.nombre = pr.nombre_cliente
             ORDER BY pr.total_prestado DESC LIMIT 20",
        )?;
        let rows = statement.query_map([], |row| {
            Ok(ClientComparison {
                client: row.get(0)?,
                loans: row.get(1)?,
                lent: Money::from_f64_repr(row.get::<_, Option<f64>>(2)?.unwrap_or(0.0))
                    .unwrap_or_default(),
                paid: Money::from_f64_repr(row.get::<_, Option<f64>>(3)?.unwrap_or(0.0))
                    .unwrap_or_default(),
                finished: row.get(4)?,
                score: row.get(5)?,
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Mayores deudores por saldo pendiente.
    pub fn top_debtors(
        conn: &Connection,
        limit: usize,
        reference: NaiveDate,
    ) -> Result<Vec<TopDebtor>, AppError> {
        let loans = LoanRepository::new(conn).list(&LoanFilter {
            status: Some(LoanStatus::Active),
            limit: 1_000_000,
            ..Default::default()
        })?;
        let ids: Vec<i64> = loans.iter().map(|loan| loan.id).collect();
        let mut entries = PaymentRepository::new(conn).entries_for_loans(&ids)?;
        let mut by_client: std::collections::BTreeMap<String, Money> = Default::default();
        let mut total = Money::ZERO;
        for loan in &loans {
            let payments = entries.remove(&loan.id).unwrap_or_default();
            let balance: PendingBalance = pending_balance(loan, &payments, reference);
            if balance.total() > Money::from(1i64) {
                *by_client
                    .entry(loan.client_name.clone())
                    .or_insert(Money::ZERO) += balance.total();
                total += balance.total();
            }
        }
        let mut debtors: Vec<(String, Money)> = by_client.into_iter().collect();
        debtors.sort_by_key(|entry| std::cmp::Reverse(entry.1));
        debtors.truncate(limit);
        Ok(debtors
            .into_iter()
            .map(|(client, balance)| {
                let percentage = if total.value() > rust_decimal::Decimal::ZERO {
                    (balance.value() / total.value() * rust_decimal::Decimal::ONE_HUNDRED)
                        .to_string()
                        .parse::<f64>()
                        .unwrap_or(0.0)
                } else {
                    0.0
                };
                let level = if percentage >= 20.0 {
                    "alto"
                } else if percentage >= 10.0 {
                    "medio"
                } else {
                    "bajo"
                };
                TopDebtor {
                    client,
                    balance,
                    percentage: (percentage * 10.0).round() / 10.0,
                    level,
                }
            })
            .collect())
    }

    /// KPIs del centro de alertas.
    pub fn alert_kpis(conn: &Connection, reference: NaiveDate) -> Result<AlertKpis, AppError> {
        let (upcoming, overdue) = Self::due_alerts(conn, reference, 7)?;
        let overdue_portfolio: Money = overdue
            .iter()
            .fold(Money::ZERO, |acc, alert| acc + alert.pending);
        let total_investment: f64 = conn.query_row(
            "SELECT COALESCE(SUM(p.monto), 0) FROM prestamos p
             WHERE COALESCE(p.estado, 'activo') <> 'anulado'
               AND NOT EXISTS (SELECT 1 FROM refinanciamientos r WHERE r.prestamo_refinanciado_id = p.id)
               AND NOT EXISTS (SELECT 1 FROM consolidaciones c WHERE c.prestamo_consolidado_id = p.id)",
            [],
            |row| row.get(0),
        )?;
        let total_paid: f64 = conn.query_row(
            "SELECT COALESCE(SUM(CASE WHEN tipo = 'capital' THEN monto
                                      WHEN tipo IN ('total', 'mixto', 'capital_interes') THEN monto_capital
                                      ELSE 0 END), 0)
             FROM abonos
             WHERE tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')
               AND date(fecha) <= date(?1)",
            [reference.to_string()],
            |row| row.get(0),
        )?;
        let recovery_rate_tenths = if total_investment > 0.0 {
            ((total_paid / total_investment * 100.0) * 10.0).round() as i64
        } else {
            0
        };
        Ok(AlertKpis {
            overdue_loans: overdue.len() as i64,
            overdue_portfolio,
            upcoming_expirations: upcoming.len() as i64,
            recovery_rate_tenths,
        })
    }

    /// Proyección del capital reinvertido (media histórica con crecimiento
    /// lineal del 2 % mensual).
    pub fn project_reinvested(
        conn: &Connection,
        months: usize,
        reference: NaiveDate,
    ) -> Result<Vec<ProjectionEntry>, AppError> {
        let mut statement = conn.prepare(
            "SELECT strftime('%Y-%m', fecha) AS mes, SUM(monto) AS total_prestado
             FROM prestamos
             WHERE estado <> 'anulado'
               AND NOT EXISTS (SELECT 1 FROM refinanciamientos r WHERE r.prestamo_refinanciado_id = prestamos.id)
               AND NOT EXISTS (SELECT 1 FROM consolidaciones c WHERE c.prestamo_consolidado_id = prestamos.id)
             GROUP BY strftime('%Y-%m', fecha) ORDER BY mes DESC LIMIT 12",
        )?;
        let history: Vec<f64> = statement
            .query_map([], |row| row.get::<_, Option<f64>>(1))?
            .collect::<Result<Vec<_>, _>>()?
            .into_iter()
            .map(|value| value.unwrap_or(0.0))
            .collect();
        if history.is_empty() {
            return Ok(Vec::new());
        }
        let average = history.iter().sum::<f64>() / history.len() as f64;
        let mut entries = Vec::with_capacity(months);
        let mut year = reference.year();
        let mut month = reference.month();
        for index in 0..months {
            entries.push(ProjectionEntry {
                month: format!("{year:04}-{month:02}"),
                projected: Money::from_f64_repr(average * (1.0 + index as f64 * 0.02))
                    .unwrap_or_default(),
                kind: "proyeccion",
            });
            month += 1;
            if month > 12 {
                month = 1;
                year += 1;
            }
        }
        Ok(entries)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::NaiveDate;
    use loan_storage::db::Database;

    fn date(y: i32, m: u32, d: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, d).unwrap()
    }

    #[test]
    fn condonation_totals_sum_each_kind() {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        {
            let conn = db.connection();
            conn.execute(
                "INSERT INTO prestamos
                 (nombre_cliente, monto, interes, fecha, capital_condonado,
                  interes_corriente_condonado, interes_mora_condonado)
                 VALUES ('Ana', 1000, 0.03, '2024-01-01', 10, 20, 5),
                        ('Beto', 500, 0.02, '2024-01-01', 1, 2, 3)",
                [],
            )
            .unwrap();
            conn.execute(
                "INSERT INTO clientes (nombre, fecha_registro, puntaje_crediticio)
                 VALUES ('Ana', '2024-01-01', 700), ('Beto', '2024-01-01', 550)",
                [],
            )
            .unwrap();
            conn.execute(
                "INSERT INTO abonos (prestamo_id, monto, fecha, tipo, monto_capital, monto_interes)
                 VALUES (1, 300, '2024-02-01', 'total', 250, 50)",
                [],
            )
            .unwrap();
        }
        let totals = StatisticsService::total_condonations(db.connection()).unwrap();
        assert_eq!(totals.capital.to_string(), "11.00");
        assert_eq!(totals.interest.to_string(), "30.00", "interés + mora");
        assert_eq!(totals.total.to_string(), "41.00");
        let kpis = StatisticsService::kpis(db.connection(), date(2026, 6, 1)).unwrap();
        assert_eq!(kpis.unique_clients, 2);
        assert!(kpis.active_portfolio.is_positive());
        let clients = StatisticsService::top_clients(db.connection(), 5).unwrap();
        assert!(!clients.is_empty());
        let _ = StatisticsService::detailed_earnings(db.connection(), 6, date(2026, 6, 1)).unwrap();
        let _ = StatisticsService::extra_earnings(db.connection(), date(2026, 6, 1)).unwrap();
        let _ = StatisticsService::due_alerts(db.connection(), date(2026, 6, 1), 7).unwrap();
        let _ = StatisticsService::portfolio_rotation(db.connection(), 6).unwrap();
        let _ = StatisticsService::client_comparison(db.connection()).unwrap();
        let _ = StatisticsService::top_debtors(db.connection(), 5, date(2026, 6, 1)).unwrap();
        let _ = StatisticsService::alert_kpis(db.connection(), date(2026, 6, 1)).unwrap();
    }
}
