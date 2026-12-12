//! Repositorio de abonos (`abonos`).

use std::collections::HashMap;

use chrono::NaiveDate;
use loan_domain::entities::{Payment, PaymentEntry, PaymentKind};
use loan_domain::money::Money;
use rusqlite::{Connection, OptionalExtension, params, params_from_iter, types::Value};

use crate::error::StorageError;
use crate::mappers::{date_from_text, money_from_real, money_to_real};

const COLUMNS: &str = "id, prestamo_id, monto, fecha, tipo, observaciones, \
     monto_capital, monto_interes, monto_interes_mora, monto_interes_extra";

const REAL_TYPES_SQL: &str = "('capital', 'interes', 'total', 'mixto', 'capital_interes')";

/// Datos para registrar un abono.
#[derive(Debug, Clone)]
pub struct NewPayment {
    pub loan_id: i64,
    pub amount: Money,
    pub date: NaiveDate,
    pub kind: PaymentKind,
    pub notes: String,
    pub capital: Money,
    pub interest: Money,
    pub late_interest: Money,
    pub extra_interest: Money,
}

/// Totales de un préstamo.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct PaymentTotals {
    pub total: Money,
    pub capital: Money,
    pub interest: Money,
}

/// Ganancia por mes.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct MonthlyEarning {
    pub month: String,
    pub amount: Money,
}

/// Acceso a la tabla `abonos`.
pub struct PaymentRepository<'a> {
    conn: &'a Connection,
}

impl<'a> PaymentRepository<'a> {
    pub fn new(conn: &'a Connection) -> Self {
        Self { conn }
    }

    fn map_row(row: &rusqlite::Row<'_>) -> rusqlite::Result<Payment> {
        let date: String = row.get(3)?;
        let kind: Option<String> = row.get(4)?;
        Ok(Payment {
            id: row.get(0)?,
            loan_id: row.get(1)?,
            amount: money_from_real(row.get(2)?)?,
            date: date_from_text(&date).map_err(|e| {
                rusqlite::Error::FromSqlConversionFailure(
                    3,
                    rusqlite::types::Type::Text,
                    Box::new(e),
                )
            })?,
            kind: PaymentKind::from_db(kind.as_deref().unwrap_or("total")),
            notes: row.get::<_, Option<String>>(5)?.unwrap_or_default(),
            capital: money_from_real(row.get(6)?)?,
            interest: money_from_real(row.get(7)?)?,
            late_interest: money_from_real(row.get(8)?)?,
            extra_interest: money_from_real(row.get(9)?)?,
        })
    }

    /// Obtiene un abono por ID.
    pub fn get(&self, id: i64) -> Result<Option<Payment>, StorageError> {
        let sql = format!("SELECT {COLUMNS} FROM abonos WHERE id = ?1");
        self.conn
            .query_row(&sql, [id], Self::map_row)
            .optional()
            .map_err(Into::into)
    }

    /// Abonos de un préstamo, del más reciente al más antiguo (vista UI).
    pub fn list_by_loan(&self, loan_id: i64) -> Result<Vec<Payment>, StorageError> {
        let sql = format!(
            "SELECT {COLUMNS} FROM abonos WHERE prestamo_id = ?1 ORDER BY fecha DESC, id DESC"
        );
        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map([loan_id], Self::map_row)?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Entradas del motor financiero ordenadas por `(fecha, id)`.
    pub fn entries_by_loan(&self, loan_id: i64) -> Result<Vec<PaymentEntry>, StorageError> {
        let sql = format!("SELECT {COLUMNS} FROM abonos WHERE prestamo_id = ?1 ORDER BY fecha, id");
        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map([loan_id], Self::map_row)?;
        let payments = rows.collect::<Result<Vec<_>, _>>()?;
        Ok(payments.iter().map(Payment::to_entry).collect())
    }

    /// Abonos de varios préstamos en una sola consulta por bloque
    /// (respeta el límite de variables de SQLite).
    pub fn entries_for_loans(
        &self,
        loan_ids: &[i64],
    ) -> Result<HashMap<i64, Vec<PaymentEntry>>, StorageError> {
        let mut result: HashMap<i64, Vec<PaymentEntry>> =
            loan_ids.iter().map(|id| (*id, Vec::new())).collect();
        for chunk in loan_ids.chunks(900) {
            let placeholders = vec!["?"; chunk.len()].join(",");
            let sql = format!(
                "SELECT {COLUMNS} FROM abonos
                 WHERE prestamo_id IN ({placeholders})
                 ORDER BY prestamo_id, fecha, id"
            );
            let params = chunk.iter().map(|id| Value::Integer(*id));
            let mut stmt = self.conn.prepare(&sql)?;
            let rows = stmt.query_map(params_from_iter(params), Self::map_row)?;
            for row in rows {
                let payment = row?;
                result
                    .entry(payment.loan_id)
                    .or_default()
                    .push(payment.to_entry());
            }
        }
        Ok(result)
    }

    /// Registra un abono y devuelve su ID.
    pub fn insert(&self, payment: &NewPayment) -> Result<i64, StorageError> {
        self.conn.execute(
            "INSERT INTO abonos
             (prestamo_id, monto, fecha, tipo, observaciones, monto_capital,
              monto_interes, monto_interes_mora, monto_interes_extra)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9)",
            params![
                payment.loan_id,
                money_to_real(payment.amount),
                payment.date.to_string(),
                payment.kind.as_db(),
                payment.notes,
                money_to_real(payment.capital),
                money_to_real(payment.interest),
                money_to_real(payment.late_interest),
                money_to_real(payment.extra_interest),
            ],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    /// Elimina un abono.
    pub fn delete(&self, id: i64) -> Result<bool, StorageError> {
        let changed = self
            .conn
            .execute("DELETE FROM abonos WHERE id = ?1", [id])?;
        Ok(changed > 0)
    }

    /// Elimina todos los abonos de un préstamo.
    pub fn delete_by_loan(&self, loan_id: i64) -> Result<usize, StorageError> {
        let changed = self
            .conn
            .execute("DELETE FROM abonos WHERE prestamo_id = ?1", [loan_id])?;
        Ok(changed)
    }

    /// Fecha del último pago real no posterior a `reference`.
    pub fn last_real_payment_date(
        &self,
        loan_id: i64,
        reference: NaiveDate,
    ) -> Result<Option<NaiveDate>, StorageError> {
        let sql = format!(
            "SELECT MAX(fecha) FROM abonos
             WHERE prestamo_id = ?1 AND tipo IN {REAL_TYPES_SQL}
               AND date(fecha) <= date(?2)"
        );
        let row: Option<Option<String>> = self
            .conn
            .query_row(&sql, params![loan_id, reference.to_string()], |row| {
                row.get(0)
            })
            .optional()?;
        match row.flatten() {
            Some(text) => Ok(Some(date_from_text(&text)?)),
            None => Ok(None),
        }
    }

    /// Totales de un préstamo excluyendo reestructuraciones y condonaciones.
    pub fn totals(&self, loan_id: i64) -> Result<PaymentTotals, StorageError> {
        let total: Option<f64> = self.conn.query_row(
            "SELECT COALESCE(SUM(monto), 0) FROM abonos
             WHERE prestamo_id = ?1 AND tipo NOT IN
             ('refinanciamiento', 'consolidacion', 'condonacion_capital', 'condonacion_interes')",
            [loan_id],
            |row| row.get(0),
        )?;
        let capital: Option<f64> = self.conn.query_row(
            "SELECT COALESCE(SUM(monto_capital), 0) +
                    COALESCE(SUM(CASE WHEN tipo = 'capital' THEN monto ELSE 0 END), 0)
             FROM abonos
             WHERE prestamo_id = ?1 AND tipo NOT IN
             ('refinanciamiento', 'consolidacion', 'condonacion_capital', 'condonacion_interes')",
            [loan_id],
            |row| row.get(0),
        )?;
        let interest: Option<f64> = self.conn.query_row(
            &format!(
                "SELECT COALESCE(SUM(
                    CASE WHEN tipo = 'interes' THEN monto
                         WHEN tipo IN ('total', 'mixto', 'capital_interes')
                             THEN COALESCE(monto_interes, 0)
                         ELSE 0 END
                    + COALESCE(monto_interes_mora, 0)
                 ), 0)
                 FROM abonos WHERE prestamo_id = ?1 AND tipo IN {REAL_TYPES_SQL}"
            ),
            [loan_id],
            |row| row.get(0),
        )?;
        Ok(PaymentTotals {
            total: money_from_real(total)?,
            capital: money_from_real(capital)?,
            interest: money_from_real(interest)?,
        })
    }

    /// Efectivo cobrado en pagos reales no posteriores a `reference`.
    pub fn recovered_total(&self, reference: NaiveDate) -> Result<Money, StorageError> {
        let sql = format!(
            "SELECT COALESCE(SUM(monto), 0) FROM abonos
             WHERE tipo IN {REAL_TYPES_SQL} AND date(fecha) <= date(?1)"
        );
        let total: Option<f64> = self
            .conn
            .query_row(&sql, [reference.to_string()], |row| row.get(0))?;
        Ok(money_from_real(total)?)
    }

    /// Capital aplicado a pagos reales.
    pub fn recovered_capital(&self, reference: NaiveDate) -> Result<Money, StorageError> {
        let sql = format!(
            "SELECT COALESCE(SUM(
                CASE WHEN tipo = 'capital' THEN monto
                     WHEN tipo IN ('total', 'mixto', 'capital_interes')
                         THEN COALESCE(monto_capital, 0)
                     ELSE 0 END
             ), 0) FROM abonos
             WHERE tipo IN {REAL_TYPES_SQL} AND date(fecha) <= date(?1)"
        );
        let total: Option<f64> = self
            .conn
            .query_row(&sql, [reference.to_string()], |row| row.get(0))?;
        Ok(money_from_real(total)?)
    }

    /// Intereses cobrados (incluye mora).
    pub fn interest_collected(&self, reference: NaiveDate) -> Result<Money, StorageError> {
        let sql = format!(
            "SELECT COALESCE(SUM(
                CASE WHEN tipo = 'interes' THEN monto
                     WHEN tipo IN ('total', 'mixto', 'capital_interes')
                         THEN COALESCE(monto_interes, 0)
                     ELSE 0 END
                + COALESCE(monto_interes_mora, 0)
             ), 0) FROM abonos
             WHERE tipo IN {REAL_TYPES_SQL} AND date(fecha) <= date(?1)"
        );
        let total: Option<f64> = self
            .conn
            .query_row(&sql, [reference.to_string()], |row| row.get(0))?;
        Ok(money_from_real(total)?)
    }

    /// Efectivo cobrado durante el mes de `reference`.
    pub fn recovered_this_month(&self, reference: NaiveDate) -> Result<Money, StorageError> {
        let sql = format!(
            "SELECT COALESCE(SUM(monto), 0) FROM abonos
             WHERE strftime('%Y-%m', fecha) = strftime('%Y-%m', ?1)
               AND tipo IN {REAL_TYPES_SQL}
               AND date(fecha) <= date(?1)"
        );
        let total: Option<f64> = self
            .conn
            .query_row(&sql, [reference.to_string()], |row| row.get(0))?;
        Ok(money_from_real(total)?)
    }

    /// Ganancias por mes (más reciente primero).
    pub fn monthly_earnings(
        &self,
        months: i64,
        reference: NaiveDate,
    ) -> Result<Vec<MonthlyEarning>, StorageError> {
        let sql = format!(
            "SELECT strftime('%Y-%m', fecha) AS mes,
                    SUM(CASE WHEN tipo = 'interes' THEN monto
                             WHEN tipo IN ('total', 'mixto', 'capital_interes')
                                 THEN COALESCE(monto_interes, 0)
                             ELSE 0 END
                        + COALESCE(monto_interes_extra, 0)
                        + COALESCE(monto_interes_mora, 0))
             FROM abonos
             WHERE tipo IN {REAL_TYPES_SQL} AND date(fecha) <= date(?1)
             GROUP BY strftime('%Y-%m', fecha)
             ORDER BY mes DESC
             LIMIT ?2"
        );
        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map(params![reference.to_string(), months.max(0)], |row| {
            Ok(MonthlyEarning {
                month: row.get::<_, Option<String>>(0)?.unwrap_or_default(),
                amount: money_from_real(row.get(1)?)?,
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Abonos recientes de todos los préstamos (vista de actividad).
    pub fn recent(&self, limit: i64, reference: NaiveDate) -> Result<Vec<Payment>, StorageError> {
        let sql = format!(
            "SELECT {COLUMNS} FROM abonos
             WHERE date(fecha) <= date(?1)
             ORDER BY fecha DESC, id DESC LIMIT ?2"
        );
        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map(params![reference.to_string(), limit.max(1)], Self::map_row)?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Abonos más recientes de un conjunto de préstamos (máximo `limit`).
    ///
    /// Se consulta por bloques para respetar el límite de variables de SQLite
    /// y se mezclan los resultados para conservar el orden global.
    pub fn recent_for_loans(
        &self,
        loan_ids: &[i64],
        limit: i64,
    ) -> Result<Vec<Payment>, StorageError> {
        if loan_ids.is_empty() || limit <= 0 {
            return Ok(Vec::new());
        }
        let mut result = Vec::new();
        for chunk in loan_ids.chunks(900) {
            let placeholders = vec!["?"; chunk.len()].join(",");
            let sql = format!(
                "SELECT {COLUMNS} FROM abonos
                 WHERE prestamo_id IN ({placeholders})
                 ORDER BY fecha DESC, id DESC LIMIT ?"
            );
            let mut values: Vec<Value> = chunk.iter().map(|id| Value::Integer(*id)).collect();
            values.push(Value::Integer(limit));
            let mut stmt = self.conn.prepare(&sql)?;
            let rows = stmt.query_map(params_from_iter(values), Self::map_row)?;
            for row in rows {
                result.push(row?);
            }
        }
        result.sort_by_key(|payment| {
            (
                std::cmp::Reverse(payment.date),
                std::cmp::Reverse(payment.id),
            )
        });
        result.truncate(limit as usize);
        Ok(result)
    }

    /// Indica si el préstamo tiene algún abono (de cualquier tipo).
    pub fn has_payments(&self, loan_id: i64) -> Result<bool, StorageError> {
        let exists: bool = self.conn.query_row(
            "SELECT EXISTS(SELECT 1 FROM abonos WHERE prestamo_id = ?1)",
            [loan_id],
            |row| row.get(0),
        )?;
        Ok(exists)
    }

    /// Cuenta abonos (agrupando capital+interés del mismo día y préstamo,
    /// igual que el original).
    pub fn count(&self, loan_id: Option<i64>) -> Result<i64, StorageError> {
        let count = match loan_id {
            Some(id) => self.conn.query_row(
                "SELECT COUNT(*) FROM abonos
                 WHERE prestamo_id = ?1 AND tipo NOT IN
                 ('refinanciamiento', 'consolidacion', 'condonacion_capital', 'condonacion_interes')",
                [id],
                |row| row.get(0),
            )?,
            None => self.conn.query_row(
                "SELECT COUNT(*) FROM (
                    SELECT prestamo_id, fecha FROM abonos
                     WHERE tipo NOT IN ('total', 'capital_interes', 'refinanciamiento',
                                        'consolidacion', 'condonacion_capital', 'condonacion_interes')
                    GROUP BY prestamo_id, fecha
                    UNION ALL
                    SELECT prestamo_id, fecha FROM abonos
                     WHERE tipo IN ('total', 'capital_interes')
                 )",
                [],
                |row| row.get(0),
            )?,
        };
        Ok(count)
    }
}
