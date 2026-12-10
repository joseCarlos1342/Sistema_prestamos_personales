//! Repositorio de préstamos (`prestamos`).

use chrono::NaiveDate;
use loan_domain::entities::{Frequency, Loan, LoanStatus};
use loan_domain::money::{Money, Rate};
use rusqlite::{Connection, OptionalExtension, params, params_from_iter, types::Value};
use rust_decimal::Decimal;

use crate::error::StorageError;
use crate::mappers::{
    date_from_text, decimal_to_real, int_from_value, money_from_real, money_to_real,
    opt_date_from_text, rate_from_real,
};

const COLUMNS: &str = "id, nombre_cliente, monto, interes, fecha, observaciones, cuotas, \
     frecuencia_pago, fecha_vencimiento, estado, capital_condonado, \
     interes_corriente_condonado, interes_mora_condonado";

/// Datos para crear un préstamo.
#[derive(Debug, Clone)]
pub struct NewLoan {
    pub client_name: String,
    pub principal: Money,
    pub monthly_rate: Rate,
    pub start_date: NaiveDate,
    pub notes: String,
    pub installments: Option<u32>,
    pub frequency: Frequency,
    pub due_date: Option<NaiveDate>,
    pub status: LoanStatus,
}

/// Condonaciones registradas en el propio préstamo.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct Condonations {
    pub capital: Money,
    pub interest: Money,
    pub late_interest: Money,
}

/// Tipo de condonación.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CondonationKind {
    Capital,
    Interest,
    LateInterest,
}

impl CondonationKind {
    fn column(self) -> &'static str {
        match self {
            Self::Capital => "capital_condonado",
            Self::Interest => "interes_corriente_condonado",
            Self::LateInterest => "interes_mora_condonado",
        }
    }
}

/// Orden de los listados.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum LoanOrder {
    #[default]
    RecentFirst,
    OldestFirst,
    AmountDesc,
}

/// Filtro de préstamos.
#[derive(Debug, Clone, Default)]
pub struct LoanFilter {
    pub client: Option<String>,
    pub status: Option<LoanStatus>,
    pub limit: i64,
    pub offset: i64,
    pub order: LoanOrder,
}

impl LoanFilter {
    fn limit(&self) -> i64 {
        if self.limit <= 0 { 100 } else { self.limit }
    }

    fn where_clause(&self) -> (String, Vec<Value>) {
        let mut clauses = Vec::new();
        let mut values = Vec::new();
        if let Some(client) = &self.client {
            clauses.push("nombre_cliente = ?");
            values.push(Value::Text(client.clone()));
        }
        if let Some(status) = self.status {
            clauses.push("estado = ?");
            values.push(Value::Text(status.as_db().to_string()));
        }
        let sql = if clauses.is_empty() {
            String::new()
        } else {
            format!(" WHERE {}", clauses.join(" AND "))
        };
        (sql, values)
    }
}

/// Acceso a la tabla `prestamos`.
pub struct LoanRepository<'a> {
    conn: &'a Connection,
}

impl<'a> LoanRepository<'a> {
    pub fn new(conn: &'a Connection) -> Self {
        Self { conn }
    }

    /// Mapea una fila con las columnas estándar de préstamo (público para
    /// consultas de búsqueda que reutilizan la misma conversión).
    pub fn map_row_public(row: &rusqlite::Row<'_>) -> rusqlite::Result<Loan> {
        Self::map_row(row)
    }

    fn map_row(row: &rusqlite::Row<'_>) -> rusqlite::Result<Loan> {
        let start: String = row.get(4)?;
        let due: Option<String> = row.get(8)?;
        let frequency: Option<String> = row.get(7)?;
        let status: Option<String> = row.get(9)?;
        Ok(Loan {
            id: row.get(0)?,
            client_name: row.get(1)?,
            principal: money_from_real(row.get(2)?)?,
            monthly_rate: rate_from_real(row.get(3)?)?,
            start_date: date_from_text(&start).map_err(|e| {
                rusqlite::Error::FromSqlConversionFailure(
                    4,
                    rusqlite::types::Type::Text,
                    Box::new(e),
                )
            })?,
            notes: row.get::<_, Option<String>>(5)?.unwrap_or_default(),
            installments: int_from_value(row.get(6)?)
                .filter(|v| *v > 0)
                .map(|v| v as u32),
            frequency: Frequency::from_db(frequency.as_deref().unwrap_or("mensual")),
            due_date: opt_date_from_text(due).map_err(|e| {
                rusqlite::Error::FromSqlConversionFailure(
                    8,
                    rusqlite::types::Type::Text,
                    Box::new(e),
                )
            })?,
            status: LoanStatus::from_db(status.as_deref().unwrap_or("activo")),
            capital_condoned: money_from_real(row.get(10)?)?,
            interest_condoned: money_from_real(row.get(11)?)?,
            late_interest_condoned: money_from_real(row.get(12)?)?,
            // Sin columna propia en la BD histórica: se usa la tasa del préstamo.
            late_rate: None,
        })
    }

    /// Obtiene un préstamo por ID.
    pub fn get(&self, id: i64) -> Result<Option<Loan>, StorageError> {
        let sql = format!("SELECT {COLUMNS} FROM prestamos WHERE id = ?1");
        self.conn
            .query_row(&sql, [id], Self::map_row)
            .optional()
            .map_err(Into::into)
    }

    /// Lista préstamos con filtro y paginación.
    pub fn list(&self, filter: &LoanFilter) -> Result<Vec<Loan>, StorageError> {
        let (where_sql, mut values) = filter.where_clause();
        let order = match filter.order {
            LoanOrder::RecentFirst => " ORDER BY fecha DESC, id DESC",
            LoanOrder::OldestFirst => " ORDER BY fecha ASC, id ASC",
            LoanOrder::AmountDesc => " ORDER BY monto DESC, id DESC",
        };
        let sql = format!("SELECT {COLUMNS} FROM prestamos{where_sql}{order} LIMIT ? OFFSET ?");
        values.push(Value::Integer(filter.limit()));
        values.push(Value::Integer(filter.offset));

        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map(params_from_iter(values), Self::map_row)?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Cuenta préstamos que cumplen el filtro.
    pub fn count(&self, filter: &LoanFilter) -> Result<i64, StorageError> {
        let (where_sql, values) = filter.where_clause();
        let sql = format!("SELECT COUNT(*) FROM prestamos{where_sql}");
        self.conn
            .query_row(&sql, params_from_iter(values), |row| row.get(0))
            .map_err(Into::into)
    }

    /// IDs de todos los préstamos (para cálculos por lote).
    pub fn all_ids(&self) -> Result<Vec<i64>, StorageError> {
        let mut stmt = self.conn.prepare("SELECT id FROM prestamos ORDER BY id")?;
        let rows = stmt.query_map([], |row| row.get(0))?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Crea un préstamo y devuelve su ID.
    pub fn create(&self, loan: &NewLoan) -> Result<i64, StorageError> {
        self.conn.execute(
            "INSERT INTO prestamos
             (nombre_cliente, monto, interes, fecha, observaciones, cuotas,
              frecuencia_pago, fecha_vencimiento, estado)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9)",
            params![
                loan.client_name,
                money_to_real(loan.principal),
                decimal_to_real(loan.monthly_rate.value()),
                loan.start_date.to_string(),
                loan.notes,
                loan.installments.map(i64::from),
                loan.frequency.as_db(),
                loan.due_date.map(|d| d.to_string()),
                loan.status.as_db(),
            ],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    /// Actualiza los campos editables de un préstamo.
    pub fn update(&self, loan: &Loan) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE prestamos SET nombre_cliente = ?1, monto = ?2, interes = ?3,
                fecha = ?4, observaciones = ?5, cuotas = ?6, frecuencia_pago = ?7,
                fecha_vencimiento = ?8, estado = ?9
             WHERE id = ?10",
            params![
                loan.client_name,
                money_to_real(loan.principal),
                decimal_to_real(loan.monthly_rate.value()),
                loan.start_date.to_string(),
                loan.notes,
                loan.installments.map(i64::from),
                loan.frequency.as_db(),
                loan.due_date.map(|d| d.to_string()),
                loan.status.as_db(),
                loan.id,
            ],
        )?;
        Ok(changed > 0)
    }

    /// Cambia el estado de un préstamo.
    pub fn set_status(&self, id: i64, status: LoanStatus) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE prestamos SET estado = ?1 WHERE id = ?2",
            params![status.as_db(), id],
        )?;
        Ok(changed > 0)
    }

    /// Cambia el estado solo si el actual coincide (transición atómica).
    pub fn transition_status(
        &self,
        id: i64,
        from: LoanStatus,
        to: LoanStatus,
    ) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE prestamos SET estado = ?1 WHERE id = ?2 AND estado = ?3",
            params![to.as_db(), id, from.as_db()],
        )?;
        Ok(changed > 0)
    }

    /// Elimina un préstamo (los abonos caen por FK ON DELETE CASCADE).
    pub fn delete(&self, id: i64) -> Result<bool, StorageError> {
        let changed = self
            .conn
            .execute("DELETE FROM prestamos WHERE id = ?1", [id])?;
        Ok(changed > 0)
    }

    /// Condonaciones registradas en el préstamo.
    pub fn condonations(&self, id: i64) -> Result<Condonations, StorageError> {
        let result = self
            .conn
            .query_row(
                "SELECT capital_condonado, interes_corriente_condonado,
                        interes_mora_condonado
                 FROM prestamos WHERE id = ?1",
                [id],
                |row| {
                    Ok(Condonations {
                        capital: money_from_real(row.get(0)?)?,
                        interest: money_from_real(row.get(1)?)?,
                        late_interest: money_from_real(row.get(2)?)?,
                    })
                },
            )
            .optional()?;
        result.ok_or(StorageError::NotFound)
    }

    /// Añade una condonación con control optimista: solo aplica si el valor
    /// almacenado sigue siendo `expected_previous`.
    pub fn add_condonation(
        &self,
        id: i64,
        kind: CondonationKind,
        amount: Money,
        expected_previous: Money,
    ) -> Result<bool, StorageError> {
        let sql = format!(
            "UPDATE prestamos SET {} = ?1
             WHERE id = ?2 AND estado = 'activo' AND {} = ?3",
            kind.column(),
            kind.column()
        );
        let changed = self.conn.execute(
            &sql,
            params![
                money_to_real(expected_previous + amount),
                id,
                money_to_real(expected_previous)
            ],
        )?;
        Ok(changed > 0)
    }

    /// Reinicia una condonación (o todas).
    pub fn reset_condonations(
        &self,
        id: i64,
        kind: Option<CondonationKind>,
    ) -> Result<bool, StorageError> {
        let sql = match kind {
            Some(CondonationKind::Capital) => {
                "UPDATE prestamos SET capital_condonado = 0 WHERE id = ?1 AND estado = 'activo'"
            }
            Some(CondonationKind::Interest) => {
                "UPDATE prestamos SET interes_corriente_condonado = 0 WHERE id = ?1 AND estado = 'activo'"
            }
            Some(CondonationKind::LateInterest) => {
                "UPDATE prestamos SET interes_mora_condonado = 0 WHERE id = ?1 AND estado = 'activo'"
            }
            None => {
                "UPDATE prestamos SET capital_condonado = 0,
                    interes_corriente_condonado = 0, interes_mora_condonado = 0
                 WHERE id = ?1 AND estado = 'activo'"
            }
        };
        let changed = self.conn.execute(sql, [id])?;
        Ok(changed > 0)
    }

    /// Indica si el préstamo es origen de un refinanciamiento o consolidación.
    pub fn is_derived(&self, id: i64) -> Result<bool, StorageError> {
        let exists: bool = self.conn.query_row(
            "SELECT EXISTS(
                SELECT 1 FROM refinanciamientos WHERE prestamo_refinanciado_id = ?1
                UNION ALL
                SELECT 1 FROM consolidaciones WHERE prestamo_consolidado_id = ?1
            )",
            [id],
            |row| row.get(0),
        )?;
        Ok(exists)
    }

    /// Suma de capital prestado (monto original de todos los préstamos).
    pub fn total_lent(&self) -> Result<Money, StorageError> {
        let total: Option<f64> =
            self.conn
                .query_row("SELECT COALESCE(SUM(monto), 0) FROM prestamos", [], |row| {
                    row.get(0)
                })?;
        Ok(money_from_real(total)?)
    }

    /// Suma de tasas registradas (para medias documentadas).
    pub fn average_rate(&self) -> Result<Decimal, StorageError> {
        let value: Option<f64> = self.conn.query_row(
            "SELECT AVG(interes) FROM prestamos WHERE interes IS NOT NULL",
            [],
            |row| row.get(0),
        )?;
        Ok(
            rust_decimal::Decimal::from_str_exact(&format!("{}", value.unwrap_or(0.0)))
                .unwrap_or(Decimal::ZERO),
        )
    }
}
