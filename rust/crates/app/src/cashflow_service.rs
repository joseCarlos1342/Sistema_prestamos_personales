//! Servicio de flujo de caja proyectado.
//!
//! Reimplementa `app/domain/services/cashflow.py` con dinero exacto y
//! correcciones documentadas en `rust/BEHAVIOR_CHANGES.md`:
//! - El capital prestado excluye préstamos anulados.
//! - La proyección respeta cuotas y fecha de vencimiento.
//! - Las probabilidades de pago se ponderan igual en el flujo y en el resumen.
//! - La agrupación semanal usa la misma ventana por defecto que el resto.

use std::collections::BTreeMap;

use chrono::NaiveDate;
use loan_domain::entities::LoanStatus;
use loan_domain::financial::linear_payment;
use loan_domain::money::Money;
use loan_storage::config_repo::ConfigRepository;
use loan_storage::loan_repo::{LoanFilter, LoanRepository};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::Connection;
use rust_decimal::Decimal;

use crate::error::AppError;

/// Día del flujo proyectado.
#[derive(Debug, Clone, PartialEq)]
pub struct FlowDay {
    pub date: NaiveDate,
    pub initial_balance: Money,
    pub income: Money,
    pub expenses: Money,
    pub final_balance: Money,
    pub income_detail: Vec<FlowItem>,
    pub movement_detail: Vec<FlowItem>,
}

/// Ingreso o egreso proyectado.
#[derive(Debug, Clone, PartialEq)]
pub struct FlowItem {
    pub date: NaiveDate,
    pub loan_id: Option<i64>,
    pub client: Option<String>,
    pub concept: String,
    pub kind: &'static str,
    pub amount: Money,
    pub capital: Money,
    pub interest: Money,
    pub probability: f64,
}

/// Flujo proyectado completo.
#[derive(Debug, Clone, PartialEq)]
pub struct ProjectedFlow {
    pub start: NaiveDate,
    pub end: NaiveDate,
    pub initial_balance: Money,
    pub final_balance: Money,
    pub total_income: Money,
    pub total_expenses: Money,
    pub days: Vec<FlowDay>,
}

/// Alerta de liquidez.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LiquidityAlert {
    pub kind: &'static str,
    pub priority: &'static str,
    pub date: NaiveDate,
    pub message: String,
    pub amount: Money,
}

/// Resumen del flujo.
#[derive(Debug, Clone, PartialEq)]
pub struct FlowSummary {
    pub initial_balance: Money,
    pub projected_final: Money,
    pub interest_30d: Money,
    pub total_interest: Money,
    pub total_income: Money,
    pub total_expenses: Money,
    pub minimum_balance: Money,
    pub days: i64,
    pub health: &'static str,
    pub active_alerts: i64,
    pub critical_alerts: i64,
}

/// Capacidad de un nuevo préstamo.
#[derive(Debug, Clone, PartialEq)]
pub struct LoanCapacity {
    pub viable: bool,
    pub risk: &'static str,
    pub requested: Money,
    pub liquidity_at_date: Money,
    pub interest_until_date: Money,
    pub expenses_until_date: Money,
    pub liquidity_after: Money,
    pub message: String,
    pub recommendations: Vec<String>,
    pub alternatives: Vec<String>,
}

/// Semana agregada.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WeeklyFlow {
    pub start: NaiveDate,
    pub income: Money,
    pub expenses: Money,
    pub balance: Money,
}

/// Servicio de flujo de caja.
pub struct CashflowService;

impl CashflowService {
    /// Configuración persistida (`cashflow_<clave>`).
    pub fn config(conn: &Connection, key: &str) -> Result<Option<String>, AppError> {
        Ok(ConfigRepository::new(conn).get(&format!("cashflow_{key}"))?)
    }

    /// Guarda configuración (`cashflow_<clave>`).
    pub fn set_config(conn: &Connection, key: &str, value: &str) -> Result<(), AppError> {
        ConfigRepository::new(conn)
            .set(&format!("cashflow_{key}"), value)
            .map_err(Into::into)
    }

    /// Días de proyección configurados (por defecto 90).
    pub fn projection_days(conn: &Connection) -> Result<i64, AppError> {
        Ok(Self::config(conn, "dias_proyeccion")?
            .and_then(|value| value.parse().ok())
            .unwrap_or(90))
    }

    /// Saldo de caja actual:
    /// `configurado + (total abonado - capital prestado) + movimientos manuales`.
    /// Los préstamos anulados no cuentan como capital prestado.
    pub fn current_balance(conn: &Connection) -> Result<Money, AppError> {
        let configured = Self::config(conn, "saldo_inicial")?
            .and_then(|value| Decimal::from_str_exact(&value).ok())
            .unwrap_or(Decimal::ZERO);

        let capital_lent: f64 = conn.query_row(
            "SELECT COALESCE(SUM(p.monto), 0) FROM prestamos p
             WHERE COALESCE(p.estado, 'activo') <> 'anulado'
               AND NOT EXISTS (SELECT 1 FROM refinanciamientos r WHERE r.prestamo_refinanciado_id = p.id)
               AND NOT EXISTS (SELECT 1 FROM consolidaciones c WHERE c.prestamo_consolidado_id = p.id)",
            [],
            |row| row.get(0),
        )?;
        let total_paid: f64 = conn.query_row(
            "SELECT COALESCE(SUM(monto), 0) FROM abonos
             WHERE tipo NOT IN ('refinanciamiento', 'consolidacion',
                                'condonacion_capital', 'condonacion_interes')",
            [],
            |row| row.get(0),
        )?;
        let movements: f64 = conn.query_row(
            "SELECT COALESCE(SUM(CASE WHEN tipo_movimiento = 'INGRESO' THEN monto ELSE 0 END), 0)
                  - COALESCE(SUM(CASE WHEN tipo_movimiento = 'EGRESO' THEN monto ELSE 0 END), 0)
             FROM movimientos_flujo_caja WHERE esta_obsoleto = 0",
            [],
            |row| row.get(0),
        )?;

        Ok(
            Money::new(configured) + Money::from_f64_repr(total_paid).unwrap_or_default()
                - Money::from_f64_repr(capital_lent).unwrap_or_default()
                + Money::from_f64_repr(movements).unwrap_or_default(),
        )
    }

    /// Proyección diaria del flujo.
    pub fn project(
        conn: &Connection,
        reference: NaiveDate,
        days: i64,
    ) -> Result<ProjectedFlow, AppError> {
        let days = days.max(0);
        let end = reference + chrono::Duration::days(days);
        let initial = Self::current_balance(conn)?;
        let projected = Self::projected_loan_income(conn, reference, end)?;
        let movements = Self::manual_movements(conn, reference, end)?;

        let mut income_by_day: BTreeMap<NaiveDate, Vec<FlowItem>> = BTreeMap::new();
        for item in projected {
            income_by_day.entry(item.date).or_default().push(item);
        }
        let mut movements_by_day: BTreeMap<NaiveDate, Vec<FlowItem>> = BTreeMap::new();
        for item in movements {
            movements_by_day.entry(item.date).or_default().push(item);
        }

        let mut balance = initial;
        let mut entries = Vec::with_capacity(days as usize);
        let mut total_income = Money::ZERO;
        let mut total_expenses = Money::ZERO;
        for offset in 0..days {
            let date = reference + chrono::Duration::days(offset);
            let income_detail = income_by_day.remove(&date).unwrap_or_default();
            let movement_detail = movements_by_day.remove(&date).unwrap_or_default();

            let mut income = Money::ZERO;
            for item in &income_detail {
                income += Money::new(
                    item.amount.value()
                        * Money::from_f64_repr(item.probability)
                            .unwrap_or_default()
                            .value(),
                );
            }
            let mut expenses = Money::ZERO;
            for item in &movement_detail {
                match item.kind {
                    "EGRESO" => expenses += item.amount,
                    _ => income += item.amount,
                }
            }

            let initial_balance = balance;
            balance = balance + income - expenses;
            total_income += income;
            total_expenses += expenses;
            entries.push(FlowDay {
                date,
                initial_balance,
                income,
                expenses,
                final_balance: balance,
                income_detail,
                movement_detail,
            });
        }

        Ok(ProjectedFlow {
            start: reference,
            end,
            initial_balance: initial,
            final_balance: balance,
            total_income,
            total_expenses,
            days: entries,
        })
    }

    /// Cobros esperados de préstamos activos (capital constante por período).
    fn projected_loan_income(
        conn: &Connection,
        start: NaiveDate,
        end: NaiveDate,
    ) -> Result<Vec<FlowItem>, AppError> {
        let loans = LoanRepository::new(conn).list(&LoanFilter {
            status: Some(LoanStatus::Active),
            limit: 1_000_000,
            ..Default::default()
        })?;
        let ids: Vec<i64> = loans.iter().map(|loan| loan.id).collect();
        let mut entries = PaymentRepository::new(conn).entries_for_loans(&ids)?;
        let mut items = Vec::new();
        for loan in &loans {
            let payments = entries.remove(&loan.id).unwrap_or_default();
            let balance = loan_domain::financial::pending_balance(loan, &payments, start);
            let mut remaining_capital = balance.capital_pending;
            if remaining_capital.value() <= Decimal::ZERO {
                continue;
            }
            let real_payments = payments
                .iter()
                .filter(|payment| payment.kind.is_real_payment())
                .count() as i64;
            let probability = match real_payments {
                n if n >= 6 => 0.95,
                n if n >= 3 => 0.85,
                n if n >= 1 => 0.70,
                _ => 0.50,
            };
            let last_payment = payments
                .iter()
                .filter(|payment| payment.kind.is_real_payment())
                .map(|payment| payment.date)
                .max();
            let mut date = match last_payment {
                Some(last) => loan_domain::dates::next_payment_date(last, loan.frequency),
                None => match loan.due_date {
                    Some(due) if due > start => due,
                    _ => loan.start_date + chrono::Duration::days(loan.frequency.period_days()),
                },
            };
            let mut paid_installments = 0u32;
            while date <= end && remaining_capital.value() > Decimal::ZERO {
                if date >= start {
                    if let Some(installments) = loan.installments
                        && paid_installments >= installments
                    {
                        break;
                    }
                    let payment = linear_payment(
                        loan.principal,
                        loan.monthly_rate,
                        remaining_capital,
                        loan.installments,
                        loan.frequency,
                    );
                    if payment.capital.value() <= Decimal::ZERO {
                        break;
                    }
                    items.push(FlowItem {
                        date,
                        loan_id: Some(loan.id),
                        client: Some(loan.client_name.clone()),
                        concept: format!("Cuota préstamo #{}", loan.id),
                        kind: "INGRESO",
                        amount: payment.total,
                        capital: payment.capital,
                        interest: payment.interest,
                        probability,
                    });
                    remaining_capital -= payment.capital;
                    paid_installments += 1;
                }
                date = loan_domain::dates::next_payment_date(date, loan.frequency);
            }
        }
        Ok(items)
    }

    /// Movimientos manuales no obsoletos en el rango.
    fn manual_movements(
        conn: &Connection,
        start: NaiveDate,
        end: NaiveDate,
    ) -> Result<Vec<FlowItem>, AppError> {
        let mut statement = conn.prepare(
            "SELECT id, fecha_movimiento, tipo_movimiento, concepto, monto, cliente_nombre
             FROM movimientos_flujo_caja
             WHERE date(fecha_movimiento) BETWEEN date(?1) AND date(?2)
               AND esta_obsoleto = 0
             ORDER BY fecha_movimiento, id",
        )?;
        let rows = statement.query_map(
            rusqlite::params![start.to_string(), end.to_string()],
            |row| {
                let date_text: String = row.get(1)?;
                let kind: String = row.get(2)?;
                Ok(FlowItem {
                    date: NaiveDate::parse_from_str(
                        date_text.get(..10).unwrap_or(&date_text),
                        "%Y-%m-%d",
                    )
                    .map_err(|e| {
                        rusqlite::Error::FromSqlConversionFailure(
                            1,
                            rusqlite::types::Type::Text,
                            Box::new(e),
                        )
                    })?,
                    loan_id: None,
                    client: row.get(5)?,
                    concept: row.get(3)?,
                    kind: if kind == "EGRESO" {
                        "EGRESO"
                    } else {
                        "INGRESO"
                    },
                    amount: Money::from_f64_repr(row.get::<_, Option<f64>>(4)?.unwrap_or(0.0))
                        .unwrap_or_default(),
                    capital: Money::ZERO,
                    interest: Money::ZERO,
                    probability: 1.0,
                })
            },
        )?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Alertas de liquidez: primer día con saldo negativo y primer día con
    /// saldo bajo (0 < saldo < 1,000,000) en los primeros 30 días.
    pub fn alerts(flow: &ProjectedFlow) -> Vec<LiquidityAlert> {
        let mut alerts = Vec::new();
        if let Some(day) = flow.days.iter().find(|day| day.final_balance.is_negative()) {
            alerts.push(LiquidityAlert {
                kind: "SALDO_NEGATIVO",
                priority: "ALTA",
                date: day.date,
                message: format!("Saldo negativo proyectado: ${}", day.final_balance),
                amount: day.final_balance,
            });
        }
        if let Some(day) = flow.days.iter().take(30).find(|day| {
            !day.final_balance.is_negative() && day.final_balance < Money::from(1_000_000i64)
        }) {
            alerts.push(LiquidityAlert {
                kind: "SALDO_BAJO",
                priority: "MEDIA",
                date: day.date,
                message: format!("Saldo bajo proyectado: ${}", day.final_balance),
                amount: day.final_balance,
            });
        }
        alerts
    }

    /// Resumen del flujo.
    pub fn summary(conn: &Connection, flow: &ProjectedFlow) -> Result<FlowSummary, AppError> {
        let cutoff = flow.start + chrono::Duration::days(30);
        let mut interest_30d = Money::ZERO;
        let mut total_interest = Money::ZERO;
        for day in &flow.days {
            let day_interest = day.income_detail.iter().fold(Money::ZERO, |acc, item| {
                acc + Money::new(
                    item.interest.value()
                        * Money::from_f64_repr(item.probability)
                            .unwrap_or_default()
                            .value(),
                )
            });
            total_interest += day_interest;
            if day.date <= cutoff {
                interest_30d += day_interest;
            }
        }
        let minimum = flow
            .days
            .iter()
            .map(|day| day.final_balance)
            .min()
            .unwrap_or(flow.initial_balance);
        let health = if minimum.is_negative() {
            "DEFICIT"
        } else if minimum < Money::from(1_000_000i64) {
            "RIESGO"
        } else if minimum < Money::from(3_000_000i64) {
            "PRECAUCION"
        } else {
            "SALUDABLE"
        };
        let active_alerts: i64 = conn.query_row(
            "SELECT COUNT(*) FROM alertas_flujo_caja WHERE leida = 0",
            [],
            |row| row.get(0),
        )?;
        Ok(FlowSummary {
            initial_balance: flow.initial_balance,
            projected_final: flow.final_balance,
            interest_30d,
            total_interest,
            total_income: flow.total_income,
            total_expenses: flow.total_expenses,
            minimum_balance: minimum,
            days: flow.days.len() as i64,
            health,
            active_alerts,
            critical_alerts: 0,
        })
    }

    /// Flujo agrupado por semanas de 7 días.
    pub fn weekly_flow(flow: &ProjectedFlow) -> Vec<WeeklyFlow> {
        flow.days
            .chunks(7)
            .map(|week| WeeklyFlow {
                start: week[0].date,
                income: week.iter().fold(Money::ZERO, |acc, day| acc + day.income),
                expenses: week.iter().fold(Money::ZERO, |acc, day| acc + day.expenses),
                balance: week[week.len() - 1].final_balance,
            })
            .collect()
    }

    /// Analiza si un nuevo préstamo es viable a la fecha de entrega.
    pub fn analyze_capacity(
        conn: &Connection,
        amount: Money,
        delivery_date: NaiveDate,
        interest_only: bool,
        reference: NaiveDate,
    ) -> Result<LoanCapacity, AppError> {
        let days = Self::projection_days(conn)?;
        let flow = Self::project(conn, reference, days)?;
        let mut liquidity_at_date = flow.initial_balance;
        let mut accumulated_interest = Money::ZERO;
        let mut expenses_until = Money::ZERO;
        for day in &flow.days {
            if day.date <= delivery_date {
                accumulated_interest += day
                    .income_detail
                    .iter()
                    .fold(Money::ZERO, |acc, item| acc + item.interest);
                expenses_until += day.expenses;
            }
            if day.date == delivery_date {
                liquidity_at_date = day.final_balance;
                break;
            }
        }

        let available = if interest_only {
            accumulated_interest
        } else {
            liquidity_at_date
        };
        let viable = available >= amount;
        let risk = if viable && available >= Money::new(amount.value() * Decimal::from(2)) {
            "BAJO"
        } else if viable && available.value() >= amount.value() * Decimal::new(15, 1) {
            "MEDIO"
        } else if viable {
            "ALTO"
        } else {
            "CRITICO"
        };

        let mut recommendations = Vec::new();
        let mut alternatives = Vec::new();
        if viable {
            recommendations.push("Hay fondos suficientes a la fecha indicada.".to_string());
            if matches!(risk, "ALTO" | "MEDIO") {
                recommendations
                    .push("Asegurar los cobros previstos antes de desembolsar.".to_string());
            }
        } else {
            let missing = amount - available;
            recommendations.push(format!("Faltan ${missing} de liquidez disponible."));
            if !interest_only && accumulated_interest.is_positive() {
                alternatives.push(format!(
                    "Máximo prestable usando solo intereses: ${accumulated_interest}"
                ));
            }
            alternatives.push("Postergar la fecha de entrega.".to_string());
            alternatives.push("Reducir el monto solicitado.".to_string());
        }

        Ok(LoanCapacity {
            viable,
            risk,
            requested: amount,
            liquidity_at_date,
            interest_until_date: accumulated_interest,
            expenses_until_date: expenses_until,
            liquidity_after: available - amount,
            message: if interest_only {
                "Evaluado con solo intereses".to_string()
            } else {
                "Evaluado con liquidez total".to_string()
            },
            recommendations,
            alternatives,
        })
    }

    /// Registra un movimiento manual y devuelve su ID.
    pub fn register_movement(
        conn: &Connection,
        date: NaiveDate,
        kind: &str,
        concept: &str,
        amount: Money,
        client: Option<&str>,
        notes: Option<&str>,
    ) -> Result<i64, AppError> {
        if concept.trim().is_empty() {
            return Err(AppError::Business("El concepto es obligatorio".into()));
        }
        if !amount.is_positive() {
            return Err(AppError::Business("El monto debe ser mayor a cero".into()));
        }
        let kind = match kind.to_uppercase().as_str() {
            "INGRESO" => "INGRESO",
            "EGRESO" => "EGRESO",
            _ => {
                return Err(AppError::Business(
                    "El tipo debe ser INGRESO o EGRESO".into(),
                ));
            }
        };
        let tx = conn.unchecked_transaction()?;
        let id = (|| -> Result<i64, AppError> {
            tx.execute(
                "INSERT INTO movimientos_flujo_caja
                 (fecha_movimiento, tipo_movimiento, concepto, monto, cliente_nombre,
                  observaciones, es_automatico, esta_obsoleto)
                 VALUES (?1, ?2, ?3, ?4, ?5, ?6, 0, 0)",
                rusqlite::params![
                    date.to_string(),
                    kind,
                    concept.trim(),
                    loan_storage::mappers::money_to_real(amount),
                    client,
                    notes,
                ],
            )?;
            let id = tx.last_insert_rowid();
            let detail = format!(
                "{kind} manual #{id}: {} por ${} ({date})",
                concept.trim(),
                crate::format::format_amount(amount.value()),
            );
            let audit = serde_json::json!({
                "movimiento_id": id,
                "tipo": kind,
                "concepto": concept.trim(),
                "monto": amount.value().to_string(),
                "fecha": date.to_string(),
                "cliente": client,
            })
            .to_string();
            loan_storage::log_repo::LogRepository::new(&tx).append(
                "MOVIMIENTO_FLUJO",
                &detail,
                Some(&audit),
            )?;
            Ok(id)
        })()?;
        tx.commit()?;
        Ok(id)
    }

    /// Elimina un movimiento manual (los automáticos no se borran).
    pub fn delete_movement(conn: &Connection, id: i64) -> Result<bool, AppError> {
        let tx = conn.unchecked_transaction()?;
        let changed = (|| -> Result<bool, AppError> {
            let deleted = tx.execute(
                "DELETE FROM movimientos_flujo_caja WHERE id = ?1 AND es_automatico = 0",
                [id],
            )? > 0;
            if deleted {
                let audit = serde_json::json!({ "movimiento_id": id }).to_string();
                loan_storage::log_repo::LogRepository::new(&tx).append(
                    "MOVIMIENTO_FLUJO_ELIMINADO",
                    &format!("Movimiento manual #{id} eliminado"),
                    Some(&audit),
                )?;
            }
            Ok(deleted)
        })()?;
        if changed {
            tx.commit()?;
        }
        Ok(changed)
    }

    /// Alertas persistidas sin leer.
    pub fn active_alerts(conn: &Connection) -> Result<Vec<StoredAlert>, AppError> {
        let mut statement = conn.prepare(
            "SELECT id, tipo, mensaje, fecha, leida FROM alertas_flujo_caja
             WHERE leida = 0 ORDER BY fecha DESC, id DESC",
        )?;
        let rows = statement.query_map([], |row| {
            Ok(StoredAlert {
                id: row.get(0)?,
                kind: row.get(1)?,
                message: row.get(2)?,
                date: row.get(3)?,
                read: row.get::<_, Option<i64>>(4)?.unwrap_or(0) != 0,
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Marca una alerta como leída.
    pub fn mark_alert_read(conn: &Connection, id: i64) -> Result<bool, AppError> {
        let changed = conn.execute(
            "UPDATE alertas_flujo_caja SET leida = 1 WHERE id = ?1",
            [id],
        )?;
        Ok(changed > 0)
    }
}

/// Alerta persistida.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StoredAlert {
    pub id: i64,
    pub kind: String,
    pub message: String,
    pub date: String,
    pub read: bool,
}
