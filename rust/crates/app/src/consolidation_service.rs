//! Consolidación y refinanciamiento de préstamos, con transacciones
//! atómicas, detección de cambios concurrentes por huella de abonos y
//! reversión explícita.
//!
//! Semántica equivalente a `app/domain/services/consolidation.py`:
//! - Una consolidación crea un préstamo nuevo por la suma de saldos, marca los
//!   originales como `consolidado` y registra un asiento `consolidacion` por
//!   cada original para dejar trazabilidad financiera.
//! - Un refinanciamiento crea un préstamo nuevo por saldo + capital adicional,
//!   liquida el original con un asiento `refinanciamiento` y lo marca
//!   `refinanciado`.
//! - Las reversiones exigen que los asientos esperados sean únicos y no dejan
//!   registros huérfanos.

use chrono::NaiveDate;
use loan_domain::entities::{Frequency, Loan, LoanStatus, PaymentKind, PendingBalance};
use loan_domain::financial::{linear_payment, pending_balance, total_linear_plan};
use loan_domain::money::{Money, Rate};
use loan_storage::loan_repo::{LoanRepository, NewLoan};
use loan_storage::payment_repo::{NewPayment, PaymentRepository};
use rusqlite::Connection;
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use crate::error::AppError;
use crate::format::format_amount;

/// Entrada de consolidación.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConsolidationInput {
    pub loan_ids: Vec<i64>,
    pub client_name: String,
    pub new_rate: Option<Decimal>,
    pub installments: Option<u32>,
    pub frequency: String,
    pub include_interest: bool,
    pub notes: String,
}

impl ConsolidationInput {
    pub fn new(loan_ids: Vec<i64>, client_name: impl Into<String>) -> Self {
        Self {
            loan_ids,
            client_name: client_name.into(),
            new_rate: None,
            installments: None,
            frequency: "mensual".into(),
            include_interest: true,
            notes: String::new(),
        }
    }
}

/// Saldo de un préstamo dentro de una consolidación.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConsolidationDetail {
    pub loan_id: i64,
    pub capital: Money,
    pub interest: Money,
    /// Mora devengada (se cobra aparte del interés ordinario).
    pub late_interest: Money,
    pub total: Money,
    pub original_amount: Money,
    pub installments: Option<u32>,
    pub frequency: Frequency,
}

/// Resultado de una consolidación.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConsolidationResult {
    pub new_loan_id: i64,
    pub consolidated_amount: Money,
    pub new_rate: Decimal,
    pub installments: Option<u32>,
    pub closed_loans: Vec<i64>,
    pub details: Vec<ConsolidationDetail>,
}

/// Simulación de consolidación.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConsolidationSimulation {
    pub loans_count: usize,
    pub capital_pending: Money,
    pub total_pending: Money,
    pub current_average_rate: Decimal,
    pub new_rate: Decimal,
    pub new_installment: Option<Money>,
    pub current_estimate: Money,
    pub new_cost: Money,
    pub estimated_saving: Money,
    pub is_beneficial: bool,
}

/// Entrada de refinanciamiento.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RefinanceInput {
    pub loan_id: i64,
    pub new_rate: Option<Decimal>,
    pub installments: Option<u32>,
    pub frequency: Option<String>,
    pub additional_capital: Decimal,
    pub include_interest: bool,
    pub notes: String,
}

impl RefinanceInput {
    pub fn new(loan_id: i64) -> Self {
        Self {
            loan_id,
            new_rate: None,
            installments: None,
            frequency: None,
            additional_capital: Decimal::ZERO,
            include_interest: true,
            notes: String::new(),
        }
    }
}

/// Resultado de un refinanciamiento.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RefinanceResult {
    pub new_loan_id: i64,
    pub original_loan_id: i64,
    pub previous_amount: Money,
    pub additional_amount: Money,
    pub new_amount: Money,
    pub previous_rate: Decimal,
    pub new_rate: Decimal,
    pub installments: Option<u32>,
}

/// Simulación de refinanciamiento.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RefinanceSimulation {
    pub loan_id: i64,
    pub client_name: String,
    pub capital: Money,
    pub interest: Money,
    pub late_interest: Money,
    pub total_pending: Money,
    pub additional: Money,
    pub new_total: Money,
    pub current_rate: Decimal,
    pub new_rate: Decimal,
    pub new_installment: Option<Money>,
    pub rate_difference: Decimal,
    pub estimated_saving: Money,
}

/// Datos para persistir una fila de `consolidaciones`.
struct ConsolidationRecord {
    new_loan_id: i64,
    today: NaiveDate,
    notes: String,
    originals: usize,
    total_capital: Money,
    total_balance: Money,
    average_rate: Decimal,
    new_amount: Money,
    new_rate: Decimal,
    installments: Option<u32>,
    frequency: String,
    estimated_saving: Money,
}

fn validate_new_conditions(
    rate: Option<Decimal>,
    installments: Option<u32>,
    frequency: &str,
) -> Result<Frequency, AppError> {
    let frequency = match frequency {
        "mensual" => Frequency::Monthly,
        "quincenal" => Frequency::Biweekly,
        _ => {
            return Err(AppError::Business(
                "La frecuencia debe ser mensual o quincenal".into(),
            ));
        }
    };
    if let Some(rate) = rate
        && (rate < Decimal::ZERO || rate > Decimal::ONE)
    {
        return Err(AppError::Business(
            "La tasa de interés debe estar entre 0% y 100%".into(),
        ));
    }
    if let Some(count) = installments
        && !(1..=360).contains(&count)
    {
        return Err(AppError::Business(
            "El número de cuotas debe ser entero entre 1 y 360".into(),
        ));
    }
    Ok(frequency)
}

fn balance_of(
    conn: &Connection,
    loan_id: i64,
    reference: NaiveDate,
) -> Result<(Loan, PendingBalance), AppError> {
    let loan = LoanRepository::new(conn)
        .get(loan_id)?
        .ok_or_else(|| AppError::Business(format!("Préstamo {loan_id} no encontrado")))?;
    let entries = PaymentRepository::new(conn).entries_by_loan(loan_id)?;
    let balance = pending_balance(&loan, &entries, reference);
    Ok((loan, balance))
}

/// Convierte un decimal exacto al REAL que usa la BD histórica.
fn decimal_to_f64(value: Decimal) -> f64 {
    use rust_decimal::prelude::ToPrimitive;
    value.to_f64().unwrap_or(0.0)
}

fn log(conn: &Connection, action: &str, detail: &str) -> Result<(), AppError> {
    loan_storage::log_repo::LogRepository::new(conn).append(action, detail, None)?;
    Ok(())
}

/// Servicio de consolidación.
pub struct ConsolidationService;

impl ConsolidationService {
    /// Simula una consolidación sin persistir nada.
    pub fn simulate(
        conn: &Connection,
        input: &ConsolidationInput,
        today: NaiveDate,
    ) -> Result<ConsolidationSimulation, AppError> {
        validate_new_conditions(input.new_rate, input.installments, &input.frequency)?;
        let mut details = Vec::new();
        let mut rates = Vec::new();
        let mut current_estimate = Decimal::ZERO;
        for loan_id in &input.loan_ids {
            let (loan, balance) = balance_of(conn, *loan_id, today)?;
            let amount = if input.include_interest {
                // El interés completo (corriente + mora) se capitaliza igual
                // que en Python, que no distingue la mora: si no, consolidar
                // condonaría la mora (FIN-03).
                balance.total()
            } else {
                balance.capital_pending
            };
            current_estimate += linear_payment(
                loan.principal,
                loan.monthly_rate,
                balance.capital_pending,
                loan.installments,
                loan.frequency,
            )
            .total
            .value();
            details.push(ConsolidationDetail {
                loan_id: *loan_id,
                capital: balance.capital_pending,
                interest: balance.current_interest,
                late_interest: balance.late_interest,
                total: amount,
                original_amount: loan.principal,
                installments: loan.installments,
                frequency: loan.frequency,
            });
            rates.push(loan.monthly_rate.value());
        }
        let total: Decimal = details.iter().map(|detail| detail.total.value()).sum();
        let capital: Decimal = details.iter().map(|detail| detail.capital.value()).sum();
        let average = if total > Decimal::ZERO {
            details
                .iter()
                .zip(&rates)
                .map(|(detail, rate)| detail.total.value() * *rate)
                .sum::<Decimal>()
                / total
        } else {
            Decimal::new(3, 2)
        };
        let new_rate = input.new_rate.unwrap_or(average);

        let new_installment = input.installments.filter(|count| *count > 0).map(|count| {
            linear_payment(
                Money::new(total),
                Rate::new(new_rate),
                Money::new(total),
                Some(count),
                Frequency::from_db(&input.frequency),
            )
            .total
        });

        let cost_current: Decimal = details
            .iter()
            .zip(&rates)
            .map(|(detail, rate)| {
                total_linear_plan(
                    detail.original_amount,
                    Rate::new(*rate),
                    detail.capital,
                    detail.installments,
                    detail.frequency,
                )
                .value()
                    + if input.include_interest {
                        detail.interest.value() + detail.late_interest.value()
                    } else {
                        Decimal::ZERO
                    }
            })
            .sum();
        let cost_new = total_linear_plan(
            Money::new(total),
            Rate::new(new_rate),
            Money::new(total),
            input.installments,
            Frequency::from_db(&input.frequency),
        );

        Ok(ConsolidationSimulation {
            loans_count: input.loan_ids.len(),
            capital_pending: Money::new(capital),
            total_pending: Money::new(total),
            current_average_rate: average,
            new_rate,
            new_installment,
            current_estimate: Money::new(current_estimate),
            new_cost: cost_new,
            estimated_saving: Money::new((cost_current - cost_new.value()).max(Decimal::ZERO)),
            is_beneficial: new_rate <= average,
        })
    }

    /// Ejecuta la consolidación de forma atómica.
    pub fn consolidate(
        conn: &Connection,
        input: &ConsolidationInput,
        today: NaiveDate,
    ) -> Result<ConsolidationResult, AppError> {
        validate_new_conditions(input.new_rate, input.installments, &input.frequency)?;
        if input.loan_ids.len() < 2 {
            return Err(AppError::Business(
                "Se requieren al menos 2 préstamos para consolidar".into(),
            ));
        }
        let mut unique = input.loan_ids.clone();
        unique.sort_unstable();
        unique.dedup();
        if unique.len() != input.loan_ids.len() {
            return Err(AppError::Business(
                "No se pueden repetir préstamos en una consolidación".into(),
            ));
        }

        // La transacción es IMMEDIATE: los saldos se calculan dentro para que
        // ningún escritor concurrente pueda cambiarlos entre el cálculo y la
        // inserción de los asientos.
        let tx = conn.unchecked_transaction()?;
        let result = (|| -> Result<ConsolidationResult, AppError> {
            let mut details = Vec::new();
            let mut rates = Vec::new();
            for loan_id in &input.loan_ids {
                let (loan, balance) = balance_of(&tx, *loan_id, today)?;
                if loan.status != LoanStatus::Active {
                    return Err(AppError::Business(format!(
                        "Préstamo {loan_id} no está activo"
                    )));
                }
                if loan.client_name != input.client_name {
                    return Err(AppError::Business(format!(
                        "Préstamo {loan_id} no pertenece al cliente {}",
                        input.client_name
                    )));
                }
                let amount = if input.include_interest {
                    // Al cerrar el préstamo original se cancela también su
                    // mora: el asiento la incluye para no perderla.
                    balance.total()
                } else {
                    balance.capital_pending
                };
                if amount.value() <= Decimal::ZERO {
                    return Err(AppError::Business(format!(
                        "Préstamo {loan_id} no tiene saldo para consolidar"
                    )));
                }
                details.push(ConsolidationDetail {
                    loan_id: *loan_id,
                    capital: balance.capital_pending,
                    interest: balance.current_interest,
                    late_interest: balance.late_interest,
                    total: amount,
                    original_amount: loan.principal,
                    installments: loan.installments,
                    frequency: loan.frequency,
                });
                rates.push(loan.monthly_rate.value());
            }
            let total: Decimal = details.iter().map(|detail| detail.total.value()).sum();
            // Capital del préstamo nuevo: con intereses, el saldo completo
            // (capital + interés corriente + mora) como en Python (FIN-03).
            let consolidated: Decimal = details
                .iter()
                .map(|detail| {
                    if input.include_interest {
                        detail.total.value()
                    } else {
                        detail.capital.value()
                    }
                })
                .sum();
            let total_capital: Decimal = details.iter().map(|detail| detail.capital.value()).sum();
            let average: Decimal = if total > Decimal::ZERO {
                details
                    .iter()
                    .zip(&rates)
                    .map(|(detail, rate)| detail.total.value() * *rate)
                    .sum::<Decimal>()
                    / total
            } else {
                Decimal::new(3, 2)
            };
            let new_rate = input.new_rate.unwrap_or(average);

            let list = input
                .loan_ids
                .iter()
                .map(|id| format!("#{id}"))
                .collect::<Vec<_>>()
                .join(", ");
            let notes = if input.notes.trim().is_empty() {
                format!("Consolidación de préstamos {list}")
            } else {
                format!("Consolidación de préstamos {list}. {}", input.notes)
            };

            let new_loan_id = LoanRepository::new(&tx).create(&NewLoan {
                client_name: input.client_name.clone(),
                principal: Money::new(consolidated),
                monthly_rate: Rate::new(new_rate),
                start_date: today,
                notes,
                installments: input.installments,
                frequency: Frequency::from_db(&input.frequency),
                due_date: None,
                status: LoanStatus::Active,
            })?;

            for loan_id in &input.loan_ids {
                if !LoanRepository::new(&tx).transition_status(
                    *loan_id,
                    LoanStatus::Active,
                    LoanStatus::Consolidated,
                )? {
                    return Err(AppError::Business(format!(
                        "Préstamo {loan_id} dejó de estar activo"
                    )));
                }
            }

            let record = ConsolidationRecord {
                new_loan_id,
                today,
                notes: input.notes.clone(),
                originals: input.loan_ids.len(),
                total_capital: Money::new(total_capital),
                total_balance: Money::new(total),
                average_rate: if rates.is_empty() {
                    Decimal::ZERO
                } else {
                    rates.iter().sum::<Decimal>() / Decimal::from(rates.len() as u32)
                },
                new_amount: Money::new(total),
                new_rate,
                installments: input.installments,
                frequency: input.frequency.clone(),
                estimated_saving: {
                    // Ahorro estimado = coste del plan actual - coste del nuevo
                    // (misma fórmula que la simulación, calculada aquí mismo).
                    let cost_current: Decimal = details
                        .iter()
                        .zip(&rates)
                        .map(|(detail, rate)| {
                            total_linear_plan(
                                detail.original_amount,
                                Rate::new(*rate),
                                detail.capital,
                                detail.installments,
                                detail.frequency,
                            )
                            .value()
                                + if input.include_interest {
                                    detail.interest.value() + detail.late_interest.value()
                                } else {
                                    Decimal::ZERO
                                }
                        })
                        .sum();
                    let cost_new = total_linear_plan(
                        Money::new(total),
                        Rate::new(new_rate),
                        Money::new(total),
                        input.installments,
                        Frequency::from_db(&input.frequency),
                    );
                    Money::new((cost_current - cost_new.value()).max(Decimal::ZERO))
                },
            };
            let consolidation_id = insert_consolidation(&tx, &record)?;

            for detail in &details {
                let (original, _) = balance_of(&tx, detail.loan_id, today)?;
                PaymentRepository::new(&tx).insert(&NewPayment {
                    loan_id: detail.loan_id,
                    amount: detail.total,
                    date: today,
                    kind: PaymentKind::Consolidation,
                    notes: format!(
                        "Transferencia de consolidación #{consolidation_id} al préstamo #{new_loan_id}"
                    ),
                    capital: detail.capital,
                    interest: if input.include_interest {
                        // Al cerrar el préstamo se cancela también su mora.
                        detail.interest + detail.late_interest
                    } else {
                        Money::ZERO
                    },
                    late_interest: Money::ZERO,
                    extra_interest: Money::ZERO,
                })?;
                tx.execute(
                    "INSERT INTO consolidacion_prestamos
                     (consolidacion_id, prestamo_original_id, saldo_al_consolidar,
                      interes_original, fecha_original)
                     VALUES (?1, ?2, ?3, ?4, ?5)",
                    rusqlite::params![
                        consolidation_id,
                        detail.loan_id,
                        loan_storage::mappers::money_to_real(detail.total),
                        decimal_to_f64(original.monthly_rate.value()),
                        original.start_date.to_string(),
                    ],
                )?;
            }

            log(
                &tx,
                "CONSOLIDACION",
                &format!(
                    "Préstamos {:?} consolidados en {} por ${}",
                    input.loan_ids,
                    new_loan_id,
                    format_amount(total)
                ),
            )?;

            Ok(ConsolidationResult {
                new_loan_id,
                consolidated_amount: Money::new(consolidated),
                new_rate,
                installments: input.installments,
                closed_loans: input.loan_ids.clone(),
                details: details.clone(),
            })
        })()?;
        tx.commit()?;
        let _ = crate::risk_service::RiskService::recalculate_if_changed(
            conn,
            &input.client_name,
            today,
            "Actualización automática tras consolidación",
        );
        Ok(result)
    }

    /// Deshace una consolidación reactivando los préstamos originales.
    /// Devuelve los IDs reactivados.
    pub fn undo(conn: &Connection, consolidation_id: i64) -> Result<Vec<i64>, AppError> {
        let tx = conn.unchecked_transaction()?;
        let result = (|| -> Result<Vec<i64>, AppError> {
            let (consolidated_loan_id, date_text): (i64, String) = tx
                .query_row(
                    "SELECT prestamo_consolidado_id, fecha_consolidacion
                     FROM consolidaciones WHERE id = ?1",
                    [consolidation_id],
                    |row| Ok((row.get(0)?, row.get(1)?)),
                )
                .map_err(|_| {
                    AppError::Business(format!(
                        "No se encontró la consolidación con ID {consolidation_id}"
                    ))
                })?;

            let mut stmt = tx.prepare(
                "SELECT prestamo_original_id, saldo_al_consolidar
                 FROM consolidacion_prestamos WHERE consolidacion_id = ?1",
            )?;
            let originals: Vec<(i64, f64)> = stmt
                .query_map([consolidation_id], |row| Ok((row.get(0)?, row.get(1)?)))?
                .collect::<Result<_, _>>()?;
            drop(stmt);
            if originals.is_empty() {
                return Err(AppError::Business(
                    "No se encontraron préstamos originales vinculados".into(),
                ));
            }

            // Si el préstamo nuevo ya tiene abonos reales, deshacer dejaría
            // la contabilidad inconsistente (pagos sin préstamo vivo): se
            // bloquea en lugar de anular en silencio (H-2).
            let new_payments: i64 = tx.query_row(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?1",
                [consolidated_loan_id],
                |row| row.get(0),
            )?;
            if new_payments > 0 {
                return Err(AppError::Business(
                    "El préstamo consolidado tiene abonos: no se puede deshacer la consolidación"
                        .into(),
                ));
            }

            let pattern = format!(
                "%Transferencia de consolidación #{consolidation_id} al préstamo #{consolidated_loan_id}%"
            );
            let mut reactivated = Vec::new();
            for (loan_id, balance_value) in &originals {
                let changed = tx.execute(
                    "UPDATE prestamos SET estado = 'activo'
                     WHERE id = ?1 AND estado = 'consolidado'",
                    [loan_id],
                )?;
                if changed != 1 {
                    return Err(AppError::Business(format!(
                        "El préstamo {loan_id} ya no está consolidado"
                    )));
                }

                let count: i64 = tx.query_row(
                    "SELECT COUNT(*) FROM abonos
                     WHERE prestamo_id = ?1 AND tipo = 'consolidacion'
                       AND observaciones LIKE ?2 AND monto = ?3",
                    rusqlite::params![loan_id, pattern, balance_value],
                    |row| row.get(0),
                )?;
                if count > 1 {
                    return Err(AppError::Business(
                        "Se encontraron varios asientos de consolidación para un préstamo".into(),
                    ));
                }
                let deleted = tx.execute(
                    "DELETE FROM abonos
                     WHERE prestamo_id = ?1 AND tipo = 'consolidacion'
                       AND observaciones LIKE ?2 AND monto = ?3",
                    rusqlite::params![loan_id, pattern, balance_value],
                )?;
                if count == 1 && deleted != 1 {
                    return Err(AppError::Business(
                        "No se pudo eliminar el asiento de consolidación esperado".into(),
                    ));
                }
                tx.execute(
                    "UPDATE prestamos
                     SET observaciones = REPLACE(observaciones,
                         '[CONSOLIDADO el ' || ?1 || ' en préstamo #' || ?2 || ']', '')
                     WHERE id = ?3",
                    rusqlite::params![date_text, consolidated_loan_id, loan_id],
                )?;
                reactivated.push(*loan_id);
            }

            tx.execute(
                "DELETE FROM consolidacion_prestamos WHERE consolidacion_id = ?1",
                [consolidation_id],
            )?;
            tx.execute(
                "DELETE FROM consolidaciones WHERE id = ?1",
                [consolidation_id],
            )?;

            let payments: i64 = tx.query_row(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?1",
                [consolidated_loan_id],
                |row| row.get(0),
            )?;
            if payments == 0 {
                tx.execute(
                    "DELETE FROM prestamos WHERE id = ?1",
                    [consolidated_loan_id],
                )?;
            } else {
                tx.execute(
                    "UPDATE prestamos SET estado = 'anulado' WHERE id = ?1",
                    [consolidated_loan_id],
                )?;
            }
            Ok(reactivated)
        })()?;
        tx.commit()?;
        Ok(result)
    }
}

fn insert_consolidation(conn: &Connection, record: &ConsolidationRecord) -> Result<i64, AppError> {
    conn.execute(
        "INSERT INTO consolidaciones (
            prestamo_consolidado_id, fecha_consolidacion, observaciones,
            total_prestamos_originales, total_capital_original,
            total_saldo_original, promedio_interes_original, nuevo_capital,
            nueva_tasa_interes, nuevas_cuotas, nueva_frecuencia,
            ahorro_interes_estimado, reduccion_cuota_mensual
         ) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, 0)",
        rusqlite::params![
            record.new_loan_id,
            record.today.to_string(),
            record.notes,
            record.originals as i64,
            loan_storage::mappers::money_to_real(record.total_capital),
            loan_storage::mappers::money_to_real(record.total_balance),
            decimal_to_f64(record.average_rate),
            loan_storage::mappers::money_to_real(record.new_amount),
            decimal_to_f64(record.new_rate),
            record.installments.map(i64::from),
            record.frequency,
            loan_storage::mappers::money_to_real(record.estimated_saving),
        ],
    )?;
    Ok(conn.last_insert_rowid())
}

/// Servicio de refinanciamiento.
pub struct RefinancingService;

impl RefinancingService {
    /// Simula un refinanciamiento.
    pub fn simulate(
        conn: &Connection,
        input: &RefinanceInput,
        today: NaiveDate,
    ) -> Result<RefinanceSimulation, AppError> {
        let frequency = input.frequency.clone().unwrap_or_else(|| "mensual".into());
        validate_new_conditions(input.new_rate, input.installments, &frequency)?;
        if input.additional_capital < Decimal::ZERO {
            return Err(AppError::Business(
                "El capital adicional no puede ser negativo".into(),
            ));
        }
        let (loan, balance) = balance_of(conn, input.loan_id, today)?;
        // Base del préstamo nuevo: el saldo completo con intereses, incluida
        // la mora, igual que Python (que no la distingue) (FIN-03).
        let base = if input.include_interest {
            balance.total()
        } else {
            balance.capital_pending
        };
        let new_total = base + Money::new(input.additional_capital);
        let new_rate = input.new_rate.unwrap_or(loan.monthly_rate.value());
        let new_installment = input.installments.filter(|count| *count > 0).map(|count| {
            linear_payment(
                new_total,
                Rate::new(new_rate),
                new_total,
                Some(count),
                Frequency::from_db(&frequency),
            )
            .total
        });
        let mut current_cost = total_linear_plan(
            loan.principal,
            loan.monthly_rate,
            balance.capital_pending,
            loan.installments,
            loan.frequency,
        );
        if input.include_interest {
            current_cost += balance.current_interest + balance.late_interest;
        }
        let new_cost = total_linear_plan(
            new_total,
            Rate::new(new_rate),
            new_total,
            input.installments,
            Frequency::from_db(&frequency),
        );
        Ok(RefinanceSimulation {
            loan_id: loan.id,
            client_name: loan.client_name.clone(),
            capital: balance.capital_pending,
            interest: balance.current_interest,
            late_interest: balance.late_interest,
            // Saldo informativo completo (con la mora clasificada); el
            // préstamo nuevo solo incorpora intereses si se piden.
            total_pending: balance.total(),
            additional: Money::new(input.additional_capital),
            new_total,
            current_rate: loan.monthly_rate.value(),
            new_rate,
            new_installment,
            rate_difference: loan.monthly_rate.value() - new_rate,
            estimated_saving: Money::new(
                (current_cost.value() - new_cost.value()).max(Decimal::ZERO),
            ),
        })
    }

    /// Ejecuta el refinanciamiento de forma atómica.
    pub fn refinance(
        conn: &Connection,
        input: &RefinanceInput,
        today: NaiveDate,
    ) -> Result<RefinanceResult, AppError> {
        let frequency = input.frequency.clone().unwrap_or_else(|| "mensual".into());
        validate_new_conditions(input.new_rate, input.installments, &frequency)?;
        if input.additional_capital < Decimal::ZERO {
            return Err(AppError::Business(
                "El capital adicional no puede ser negativo".into(),
            ));
        }

        // La transacción es IMMEDIATE: el saldo y el ahorro estimado se
        // calculan íntegramente dentro para que ningún escritor concurrente
        // pueda cambiar el estado entre la lectura y la liquidación (FIN-03).
        let tx = conn.unchecked_transaction()?;
        let (result, client_name) = (|| -> Result<(RefinanceResult, String), AppError> {
            let (loan, balance) = balance_of(&tx, input.loan_id, today)?;
            if loan.status != LoanStatus::Active {
                return Err(AppError::Business(format!(
                    "Préstamo {} no está activo",
                    input.loan_id
                )));
            }
            // La mora se incluye en el préstamo nuevo cuando se capitalizan
            // intereses, igual que Python (FIN-03).
            let base = if input.include_interest {
                balance.total()
            } else {
                balance.capital_pending
            };
            let settled = if input.include_interest {
                balance.total()
            } else {
                balance.capital_pending
            };
            if settled.value() <= Decimal::ZERO {
                return Err(AppError::Business(format!(
                    "Préstamo {} no tiene saldo para refinanciar",
                    input.loan_id
                )));
            }
            let new_total = base + Money::new(input.additional_capital);
            let new_rate = input.new_rate.unwrap_or(loan.monthly_rate.value());

            let new_loan_id = LoanRepository::new(&tx).create(&NewLoan {
                client_name: loan.client_name.clone(),
                principal: new_total,
                monthly_rate: Rate::new(new_rate),
                start_date: today,
                notes: format!(
                    "Refinanciamiento de préstamo #{}. {}",
                    input.loan_id, input.notes
                ),
                installments: input.installments,
                frequency: Frequency::from_db(&frequency),
                due_date: None,
                status: LoanStatus::Active,
            })?;

            PaymentRepository::new(&tx).insert(&NewPayment {
                loan_id: input.loan_id,
                amount: settled,
                date: today,
                kind: PaymentKind::Refinancing,
                notes: format!("Saldo liquidado por refinanciamiento en préstamo #{new_loan_id}"),
                capital: balance.capital_pending,
                interest: if input.include_interest {
                    balance.current_interest
                } else {
                    Money::ZERO
                },
                late_interest: if input.include_interest {
                    balance.late_interest
                } else {
                    Money::ZERO
                },
                extra_interest: Money::ZERO,
            })?;

            let observation = format!("[REFINANCIADO el {today} en préstamo #{new_loan_id}]");
            tx.execute(
                "UPDATE prestamos
                 SET estado = 'refinanciado',
                     observaciones = COALESCE(observaciones || ' ', '') || ?1
                 WHERE id = ?2",
                rusqlite::params![observation, input.loan_id],
            )?;

            let mut current_cost = total_linear_plan(
                loan.principal,
                loan.monthly_rate,
                balance.capital_pending,
                loan.installments,
                loan.frequency,
            );
            if input.include_interest {
                current_cost += balance.current_interest + balance.late_interest;
            }
            let new_cost = total_linear_plan(
                new_total,
                Rate::new(new_rate),
                new_total,
                input.installments,
                Frequency::from_db(&frequency),
            );
            let estimated_saving =
                Money::new((current_cost.value() - new_cost.value()).max(Decimal::ZERO));
            let rate_difference = loan.monthly_rate.value() - new_rate;

            tx.execute(
                "INSERT INTO refinanciamientos (
                    prestamo_original_id, prestamo_refinanciado_id,
                    fecha_refinanciamiento, usuario, observaciones,
                    saldo_pendiente_original, interes_original,
                    cuotas_restantes_original, capital_adicional,
                    nuevo_capital_total, nueva_tasa_interes, nuevas_cuotas,
                    nueva_frecuencia, ahorro_interes_estimado, diferencia_tasa,
                    reduccion_cuota_estimada
                 ) VALUES (?1, ?2, ?3, 'Sistema', ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, 0)",
                rusqlite::params![
                    input.loan_id,
                    new_loan_id,
                    today.to_string(),
                    input.notes,
                    loan_storage::mappers::money_to_real(settled),
                    decimal_to_f64(loan.monthly_rate.value()),
                    0,
                    decimal_to_f64(input.additional_capital),
                    loan_storage::mappers::money_to_real(new_total),
                    decimal_to_f64(new_rate),
                    input.installments.map(i64::from),
                    frequency,
                    loan_storage::mappers::money_to_real(estimated_saving),
                    decimal_to_f64(rate_difference),
                ],
            )?;

            log(
                &tx,
                "REFINANCIAMIENTO",
                &format!(
                    "Préstamo {} refinanciado como {} por ${}",
                    input.loan_id,
                    new_loan_id,
                    format_amount(new_total.value())
                ),
            )?;

            Ok((
                RefinanceResult {
                    new_loan_id,
                    original_loan_id: input.loan_id,
                    previous_amount: base,
                    additional_amount: Money::new(input.additional_capital),
                    new_amount: new_total,
                    previous_rate: loan.monthly_rate.value(),
                    new_rate,
                    installments: input.installments,
                },
                loan.client_name,
            ))
        })()?;
        tx.commit()?;
        let _ = crate::risk_service::RiskService::recalculate_if_changed(
            conn,
            &client_name,
            today,
            "Actualización automática tras refinanciamiento",
        );
        Ok(result)
    }

    /// Deshace un refinanciamiento reactivando el préstamo original.
    pub fn undo(conn: &Connection, refinancing_id: i64) -> Result<(), AppError> {
        let tx = conn.unchecked_transaction()?;
        (|| -> Result<(), AppError> {
            let (original_id, new_id, balance, date_text): (i64, i64, f64, String) = tx
                .query_row(
                    "SELECT prestamo_original_id, prestamo_refinanciado_id,
                            saldo_pendiente_original, fecha_refinanciamiento
                     FROM refinanciamientos WHERE id = ?1",
                    [refinancing_id],
                    |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?, row.get(3)?)),
                )
                .map_err(|_| {
                    AppError::Business(format!(
                        "No se encontró el refinanciamiento con ID {refinancing_id}"
                    ))
                })?;

            // Mismo criterio que en consolidación: no se deshace si el
            // préstamo nuevo ya recibió abonos (H-2).
            let new_payments: i64 = tx.query_row(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?1",
                [new_id],
                |row| row.get(0),
            )?;
            if new_payments > 0 {
                return Err(AppError::Business(
                    "El préstamo refinanciado tiene abonos: no se puede deshacer el refinanciamiento"
                        .into(),
                ));
            }

            let entries: i64 = tx.query_row(
                "SELECT COUNT(*) FROM abonos
                 WHERE prestamo_id = ?1 AND tipo = 'refinanciamiento' AND monto = ?2",
                rusqlite::params![original_id, balance],
                |row| row.get(0),
            )?;
            if entries != 1 {
                return Err(AppError::Business(
                    "El asiento de refinanciamiento esperado no es único".into(),
                ));
            }

            tx.execute(
                "DELETE FROM refinanciamientos WHERE id = ?1",
                [refinancing_id],
            )?;

            let reactivated = tx.execute(
                "UPDATE prestamos SET estado = 'activo'
                 WHERE id = ?1 AND estado = 'refinanciado'",
                [original_id],
            )?;
            if reactivated != 1 {
                return Err(AppError::Business(format!(
                    "El préstamo {original_id} ya no está refinanciado"
                )));
            }

            let deleted = tx.execute(
                "DELETE FROM abonos
                 WHERE prestamo_id = ?1 AND tipo = 'refinanciamiento' AND monto = ?2",
                rusqlite::params![original_id, balance],
            )?;
            if deleted != 1 {
                return Err(AppError::Business(
                    "No se pudo eliminar el asiento de refinanciamiento esperado".into(),
                ));
            }

            tx.execute(
                "UPDATE prestamos SET observaciones = REPLACE(observaciones, ?1, '')
                 WHERE id = ?2",
                rusqlite::params![
                    format!("[REFINANCIADO el {date_text} en préstamo #{new_id}]"),
                    original_id
                ],
            )?;

            let payments: i64 = tx.query_row(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?1",
                [new_id],
                |row| row.get(0),
            )?;
            if payments == 0 {
                // La tabla `logs` es append-only encadenada por HMAC (SEC-07):
                // nunca borrar filas históricas; el asiento REFINANCIAMIENTO_DESHECHO
                // deja constancia de la reversión.
                tx.execute("DELETE FROM prestamos WHERE id = ?1", [new_id])?;
            } else {
                tx.execute(
                    "UPDATE prestamos SET estado = 'anulado' WHERE id = ?1",
                    [new_id],
                )?;
            }

            log(
                &tx,
                "REFINANCIAMIENTO_DESHECHO",
                &format!(
                    "Se deshizo el refinanciamiento {refinancing_id}. \
                     Reactivado original #{original_id}, anulado/borrado nuevo #{new_id}"
                ),
            )?;
            Ok(())
        })()?;
        tx.commit()?;
        Ok(())
    }
}
