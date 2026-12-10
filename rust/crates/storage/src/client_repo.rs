//! Repositorio de clientes (`clientes` e `historial_puntajes`).

use chrono::NaiveDate;
use loan_domain::entities::{Client, RiskLevel};
use rusqlite::{Connection, OptionalExtension, params};

use crate::error::StorageError;
use crate::mappers::{date_from_text, money_from_real, opt_date_from_text};

const COLUMNS: &str = "id, nombre, fecha_registro, puntaje_crediticio, categoria_riesgo, \
     total_prestamos_historicos, total_abonado_historico, promedio_dias_pago, \
     prestamos_finalizados, prestamos_activos, ultimo_prestamo, \
     observaciones_cliente, fecha_ultima_actualizacion";

/// Acceso a la tabla `clientes`.
pub struct ClientRepository<'a> {
    conn: &'a Connection,
}

impl<'a> ClientRepository<'a> {
    pub fn new(conn: &'a Connection) -> Self {
        Self { conn }
    }

    /// Mapea una fila con las columnas estándar de cliente (público para
    /// consultas de búsqueda que reutilizan la misma conversión).
    pub fn map_row_public(row: &rusqlite::Row<'_>) -> rusqlite::Result<Client> {
        Self::map_row(row)
    }

    fn map_row(row: &rusqlite::Row<'_>) -> rusqlite::Result<Client> {
        let registered: String = row.get(2)?;
        let last_loan: Option<String> = row.get(10)?;
        Ok(Client {
            id: row.get(0)?,
            name: row.get(1)?,
            credit_score: row.get::<_, Option<i64>>(3)?.unwrap_or(500) as i32,
            risk_category: RiskLevel::from_db(
                row.get::<_, Option<String>>(4)?
                    .as_deref()
                    .unwrap_or("MEDIO"),
            ),
            historical_loans: row.get::<_, Option<i64>>(5)?.unwrap_or(0) as i32,
            historical_paid: money_from_real(row.get(6)?)?,
            average_payment_days: row.get::<_, Option<f64>>(7)?.unwrap_or(0.0),
            finished_loans: row.get::<_, Option<i64>>(8)?.unwrap_or(0) as i32,
            active_loans: row.get::<_, Option<i64>>(9)?.unwrap_or(0) as i32,
            last_loan: opt_date_from_text(last_loan).map_err(|e| {
                rusqlite::Error::FromSqlConversionFailure(
                    10,
                    rusqlite::types::Type::Text,
                    Box::new(e),
                )
            })?,
            registered_at: date_from_text(&registered).ok(),
            notes: row.get::<_, Option<String>>(11)?.unwrap_or_default(),
        })
    }

    /// Obtiene un cliente por ID.
    pub fn get(&self, id: i64) -> Result<Option<Client>, StorageError> {
        let sql = format!("SELECT {COLUMNS} FROM clientes WHERE id = ?1");
        self.conn
            .query_row(&sql, [id], Self::map_row)
            .optional()
            .map_err(Into::into)
    }

    /// Obtiene un cliente por nombre exacto.
    pub fn get_by_name(&self, name: &str) -> Result<Option<Client>, StorageError> {
        let sql = format!("SELECT {COLUMNS} FROM clientes WHERE nombre = ?1");
        self.conn
            .query_row(&sql, [name], Self::map_row)
            .optional()
            .map_err(Into::into)
    }

    /// Lista clientes con paginación, ordenados por puntaje.
    pub fn list(&self, limit: i64, offset: i64) -> Result<Vec<Client>, StorageError> {
        let sql = format!(
            "SELECT {COLUMNS} FROM clientes
             ORDER BY puntaje_crediticio DESC, nombre
             LIMIT ?1 OFFSET ?2"
        );
        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map(params![limit.max(1), offset.max(0)], Self::map_row)?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Lista paginada con búsqueda, filtro de categoría y orden.
    ///
    /// `category` acepta las etiquetas del original (`bajo`, `medio-bajo`,
    /// `medio-alto`, `alto`) o `all`; se comparan con el prefijo almacenado.
    /// Devuelve `(clientes, total)` del filtro.
    pub fn list_paginated(
        &self,
        limit: i64,
        offset: i64,
        search: &str,
        category: &str,
        sort: &str,
    ) -> Result<(Vec<Client>, i64), StorageError> {
        let order = match sort {
            "score_asc" => "puntaje_crediticio ASC, nombre",
            "name" => "nombre COLLATE NOCASE ASC",
            _ => "puntaje_crediticio DESC, nombre",
        };
        let search = search.trim();
        let category = match category.trim().to_lowercase().as_str() {
            "bajo" => "BAJO",
            "medio-bajo" => "MEDIO-BAJO",
            "medio-alto" => "MEDIO-ALTO",
            "alto" => "ALTO",
            "medio" => "MEDIO",
            _ => "",
        };
        let filter = "WHERE (?1 = '' OR NORMALIZE(nombre) LIKE '%' || NORMALIZE(?1) || '%')
               AND (?2 = '' OR UPPER(COALESCE(categoria_riesgo, '')) LIKE ?2 || '%')";
        let total: i64 = self.conn.query_row(
            &format!("SELECT COUNT(*) FROM clientes {filter}"),
            params![search, category],
            |row| row.get(0),
        )?;
        let mut stmt = self.conn.prepare(&format!(
            "SELECT {COLUMNS} FROM clientes {filter}
             ORDER BY {order} LIMIT ?3 OFFSET ?4"
        ))?;
        let rows = stmt.query_map(
            params![search, category, limit.clamp(1, 50), offset.max(0)],
            Self::map_row,
        )?;
        let clients = rows.collect::<Result<Vec<_>, _>>()?;
        Ok((clients, total))
    }

    /// Nombres de clientes únicos registrados en préstamos pero ausentes en
    /// `clientes` (usado para la sincronización inicial).
    pub fn missing_from_loans(&self) -> Result<Vec<String>, StorageError> {
        let mut stmt = self.conn.prepare(
            "SELECT DISTINCT p.nombre_cliente FROM prestamos p
             LEFT JOIN clientes c ON c.nombre = p.nombre_cliente
             WHERE c.id IS NULL AND p.nombre_cliente IS NOT NULL
             ORDER BY p.nombre_cliente",
        )?;
        let rows = stmt.query_map([], |row| row.get(0))?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Obtiene o crea un cliente por nombre, devolviendo su ID.
    pub fn get_or_create(&self, name: &str, today: NaiveDate) -> Result<i64, StorageError> {
        if let Some(client) = self.get_by_name(name)? {
            return Ok(client.id);
        }
        self.conn.execute(
            "INSERT OR IGNORE INTO clientes
             (nombre, fecha_registro, puntaje_crediticio, categoria_riesgo,
              fecha_ultima_actualizacion)
             -- Puntaje inicial 500 → MEDIO-ALTO (cortes 750/650/500 del original).
             VALUES (?1, ?2, 500, 'MEDIO-ALTO', ?2)",
            params![name, today.to_string()],
        )?;
        self.conn
            .query_row("SELECT id FROM clientes WHERE nombre = ?1", [name], |row| {
                row.get(0)
            })
            .map_err(Into::into)
    }

    /// Actualiza el puntaje y registra el cambio en el historial
    /// (transacción atómica). La categoría se deriva del puntaje.
    pub fn update_score(
        &self,
        client_id: i64,
        new_score: i32,
        reason: &str,
        today: NaiveDate,
    ) -> Result<bool, StorageError> {
        self.update_score_with_category(
            client_id,
            new_score,
            category_for_score(new_score).as_db(),
            reason,
            today,
        )
    }

    /// Actualiza el puntaje con una categoría textual explícita (compatibilidad
    /// con las categorías históricas de 4 niveles) y registra el historial.
    pub fn update_score_with_category(
        &self,
        client_id: i64,
        new_score: i32,
        category: &str,
        reason: &str,
        today: NaiveDate,
    ) -> Result<bool, StorageError> {
        let tx = self.conn.unchecked_transaction()?;
        let previous: Option<i64> = tx
            .query_row(
                "SELECT puntaje_crediticio FROM clientes WHERE id = ?1",
                [client_id],
                |row| row.get(0),
            )
            .optional()?;
        let Some(previous) = previous else {
            return Ok(false);
        };
        tx.execute(
            "UPDATE clientes SET puntaje_crediticio = ?1, categoria_riesgo = ?2,
                fecha_ultima_actualizacion = ?3 WHERE id = ?4",
            params![new_score, category, today.to_string(), client_id],
        )?;
        tx.execute(
            "INSERT INTO historial_puntajes
             (cliente_id, puntaje_anterior, puntaje_nuevo, motivo, fecha_cambio)
             VALUES (?1, ?2, ?3, ?4, ?5)",
            params![client_id, previous, new_score, reason, today.to_string()],
        )?;
        tx.commit()?;
        Ok(true)
    }

    /// Recalcula los agregados almacenados del cliente desde préstamos y
    /// abonos reales.
    pub fn refresh_stats(&self, client_id: i64, today: NaiveDate) -> Result<bool, StorageError> {
        let changed = self.conn.execute(
            "UPDATE clientes SET
                total_prestamos_historicos =
                    (SELECT COUNT(*) FROM prestamos WHERE nombre_cliente = clientes.nombre),
                prestamos_activos =
                    (SELECT COUNT(*) FROM prestamos WHERE nombre_cliente = clientes.nombre
                     AND estado = 'activo'),
                prestamos_finalizados =
                    (SELECT COUNT(*) FROM prestamos WHERE nombre_cliente = clientes.nombre
                     AND estado = 'pagado'),
                total_abonado_historico =
                    (SELECT COALESCE(SUM(a.monto), 0) FROM abonos a
                     JOIN prestamos p ON p.id = a.prestamo_id
                     WHERE p.nombre_cliente = clientes.nombre
                       AND a.tipo IN ('capital', 'interes', 'total', 'mixto', 'capital_interes')),
                ultimo_prestamo =
                    (SELECT MAX(fecha) FROM prestamos WHERE nombre_cliente = clientes.nombre),
                fecha_ultima_actualizacion = ?1
             WHERE id = ?2",
            params![today.to_string(), client_id],
        )?;
        Ok(changed > 0)
    }

    /// Historial de puntajes de un cliente.
    pub fn score_history(&self, client_id: i64) -> Result<Vec<ScoreChange>, StorageError> {
        let mut stmt = self.conn.prepare(
            "SELECT puntaje_anterior, puntaje_nuevo, motivo, fecha_cambio
             FROM historial_puntajes WHERE cliente_id = ?1 ORDER BY fecha_cambio, id",
        )?;
        let rows = stmt.query_map([client_id], |row| {
            Ok(ScoreChange {
                previous: row.get(0)?,
                new: row.get(1)?,
                reason: row.get::<_, Option<String>>(2)?.unwrap_or_default(),
                date: row.get(3)?,
            })
        })?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }
}

/// Cambio de puntaje registrado.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ScoreChange {
    pub previous: i64,
    pub new: i64,
    pub reason: String,
    pub date: String,
}

/// Categoría de riesgo derivada del puntaje.
///
/// Umbrales alineados con el nivel de confianza del dominio. El sistema
/// original debe verificarse contra esta regla en `rust/BUG_REGISTER.md`.
pub fn category_for_score(score: i32) -> RiskLevel {
    if score >= 700 {
        RiskLevel::Low
    } else if score >= 500 {
        RiskLevel::Medium
    } else {
        RiskLevel::High
    }
}
