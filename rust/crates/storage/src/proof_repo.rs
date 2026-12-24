//! Repositorio de comprobantes de pago (`comprobantes_pago`).
//!
//! Soporta subida desde la PWA del cliente, detección de duplicados por hash
//! SHA-256 o referencia bancaria, análisis IA de visión y resolución atómica
//! (aprobación con registro de abono o rechazo con motivo).

use chrono::{NaiveDate, NaiveDateTime};
use loan_domain::money::Money;
use rusqlite::{Connection, OptionalExtension, Row, params};
use rust_decimal::Decimal;
use rust_decimal::prelude::ToPrimitive;

use crate::error::StorageError;

fn format_dt(value: NaiveDateTime) -> String {
    value.format("%Y-%m-%d %H:%M:%S").to_string()
}

/// Registro completo de un comprobante de pago.
#[derive(Debug, Clone)]
pub struct PaymentProof {
    pub id: i64,
    pub loan_id: i64,
    pub client_id: i64,
    pub client_name: String,
    pub client_phone: Option<String>,
    pub declared_amount: Money,
    pub declared_date: NaiveDate,
    pub channel: String,
    pub declared_reference: String,
    pub image_filename: String,
    pub image_sha256: String,
    pub image_mime: String,
    pub status: String,
    pub ai_status: String,
    pub ai_confidence: Option<i64>,
    pub ai_amount: Option<Money>,
    pub ai_date: Option<String>,
    pub ai_bank: String,
    pub ai_reference: String,
    pub ai_sender: String,
    pub ai_recipient: String,
    pub ai_summary: String,
    pub ai_alerts: Vec<String>,
    pub created_payment_id: Option<i64>,
    pub admin_notes: String,
    pub created_at: String,
    pub resolved_at: Option<String>,
}

/// Entrada para registrar un nuevo comprobante subido por el cliente.
#[derive(Debug, Clone)]
pub struct NewPaymentProof {
    pub loan_id: i64,
    pub client_id: i64,
    pub declared_amount: Money,
    pub declared_date: NaiveDate,
    pub channel: String,
    pub declared_reference: String,
    pub image_filename: String,
    pub image_sha256: String,
    pub image_mime: String,
}

/// Resultado del análisis de visión + validaciones cruzadas del servidor.
#[derive(Debug, Clone, Default)]
pub struct AiProofAnalysis {
    /// `verificado`, `dudoso`, `rechazado_ia`, `error`, `sin_analizar`.
    pub status: String,
    pub confidence: Option<i64>,
    pub amount: Option<Money>,
    pub date: Option<String>,
    pub bank: String,
    pub reference: String,
    pub sender: String,
    pub recipient: String,
    pub summary: String,
    pub alerts: Vec<String>,
}

/// Repositorio de comprobantes de pago.
pub struct ProofRepository<'a> {
    conn: &'a Connection,
}

impl<'a> ProofRepository<'a> {
    pub fn new(conn: &'a Connection) -> Self {
        Self { conn }
    }

    /// Inserta un nuevo comprobante en estado `pendiente`.
    pub fn insert(&self, input: &NewPaymentProof, now: NaiveDateTime) -> Result<i64, StorageError> {
        let amount = input.declared_amount.value().to_f64().unwrap_or(0.0);
        self.conn.execute(
            "INSERT INTO comprobantes_pago (
                prestamo_id, cliente_id, monto_declarado, fecha_declarada,
                canal, referencia_declarada, imagen_path, imagen_sha256,
                imagen_mime, estado, ai_estado, created_at
             ) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, 'pendiente', 'sin_analizar', ?10)",
            params![
                input.loan_id,
                input.client_id,
                amount,
                input.declared_date.to_string(),
                input.channel.trim(),
                input.declared_reference.trim(),
                input.image_filename,
                input.image_sha256,
                input.image_mime,
                format_dt(now),
            ],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    /// Obtiene un comprobante por ID con el nombre y teléfono actual del cliente.
    pub fn get_by_id(&self, id: i64) -> Result<Option<PaymentProof>, StorageError> {
        let mut stmt = self
            .conn
            .prepare(&format!("{SELECT_PROOF} WHERE cp.id = ?1"))?;
        stmt.query_row([id], map_proof)
            .optional()
            .map_err(Into::into)
    }

    /// Lista comprobantes filtrados opcionalmente por estado (`pendiente`, `aprobado`, `rechazado`).
    pub fn list_by_status(
        &self,
        status: Option<&str>,
        limit: i64,
    ) -> Result<Vec<PaymentProof>, StorageError> {
        match status {
            Some(st) => {
                let mut stmt = self.conn.prepare(&format!(
                    "{SELECT_PROOF} WHERE cp.estado = ?1 ORDER BY cp.id DESC LIMIT ?2"
                ))?;
                let rows = stmt.query_map(params![st, limit.max(1)], map_proof)?;
                rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
            }
            None => {
                let mut stmt = self.conn.prepare(&format!(
                    "{SELECT_PROOF} ORDER BY CASE cp.estado WHEN 'pendiente' THEN 0 ELSE 1 END, cp.id DESC LIMIT ?1"
                ))?;
                let rows = stmt.query_map([limit.max(1)], map_proof)?;
                rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
            }
        }
    }

    /// Lista los comprobantes recientes de un cliente (para su portal PWA).
    pub fn list_for_client(
        &self,
        client_id: i64,
        limit: i64,
    ) -> Result<Vec<PaymentProof>, StorageError> {
        let mut stmt = self.conn.prepare(&format!(
            "{SELECT_PROOF} WHERE cp.cliente_id = ?1 ORDER BY cp.id DESC LIMIT ?2"
        ))?;
        let rows = stmt.query_map(params![client_id, limit.max(1)], map_proof)?;
        rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
    }

    /// Cuenta cuántos comprobantes pendientes tiene un préstamo específico (anti-spam).
    pub fn count_pending_for_loan(&self, loan_id: i64) -> Result<i64, StorageError> {
        self.conn
            .query_row(
                "SELECT COUNT(*) FROM comprobantes_pago
                 WHERE prestamo_id = ?1 AND estado = 'pendiente'",
                [loan_id],
                |row| row.get(0),
            )
            .map_err(Into::into)
    }

    /// Cuenta cuántos comprobantes globales están pendientes de revisión.
    pub fn count_pending(&self) -> Result<i64, StorageError> {
        self.conn
            .query_row(
                "SELECT COUNT(*) FROM comprobantes_pago WHERE estado = 'pendiente'",
                [],
                |row| row.get(0),
            )
            .map_err(Into::into)
    }

    /// Busca otro comprobante no rechazado con el mismo SHA-256 (imagen duplicada).
    pub fn find_duplicate_hash(
        &self,
        sha256: &str,
        exclude_id: i64,
    ) -> Result<Option<i64>, StorageError> {
        self.conn
            .query_row(
                "SELECT id FROM comprobantes_pago
                 WHERE imagen_sha256 = ?1 AND id != ?2 AND estado != 'rechazado'
                 ORDER BY id ASC LIMIT 1",
                params![sha256, exclude_id],
                |row| row.get(0),
            )
            .optional()
            .map_err(Into::into)
    }

    /// Busca otro comprobante no rechazado con la misma referencia bancaria extraída o declarada.
    pub fn find_duplicate_reference(
        &self,
        reference: &str,
        exclude_id: i64,
    ) -> Result<Option<i64>, StorageError> {
        let clean = normalize_reference(reference);
        if clean.len() < 4 {
            return Ok(None);
        }
        let mut stmt = self.conn.prepare(
            "SELECT id, ai_referencia, referencia_declarada FROM comprobantes_pago
             WHERE id != ?1 AND estado != 'rechazado'
               AND (ai_referencia != '' OR referencia_declarada != '')
             ORDER BY id ASC",
        )?;
        let rows = stmt.query_map([exclude_id], |row| {
            Ok((
                row.get::<_, i64>(0)?,
                row.get::<_, String>(1)?,
                row.get::<_, String>(2)?,
            ))
        })?;
        for row in rows {
            let (id, ai_ref, decl_ref) = row?;
            if (!ai_ref.is_empty() && normalize_reference(&ai_ref) == clean)
                || (!decl_ref.is_empty() && normalize_reference(&decl_ref) == clean)
            {
                return Ok(Some(id));
            }
        }
        Ok(None)
    }

    /// Guarda el resultado del análisis IA + validaciones cruzadas.
    pub fn update_ai_analysis(
        &self,
        id: i64,
        analysis: &AiProofAnalysis,
    ) -> Result<(), StorageError> {
        let ai_amount = analysis.amount.and_then(|m| m.value().to_f64());
        let alerts_joined = analysis.alerts.join("\n");
        self.conn.execute(
            "UPDATE comprobantes_pago
             SET ai_estado = ?1,
                 ai_confianza = ?2,
                 ai_monto = ?3,
                 ai_fecha = ?4,
                 ai_banco = ?5,
                 ai_referencia = ?6,
                 ai_remitente = ?7,
                 ai_destinatario = ?8,
                 ai_resumen = ?9,
                 ai_alertas = ?10
             WHERE id = ?11",
            params![
                analysis.status,
                analysis.confidence,
                ai_amount,
                analysis.date,
                analysis.bank,
                analysis.reference,
                analysis.sender,
                analysis.recipient,
                analysis.summary,
                alerts_joined,
                id,
            ],
        )?;
        Ok(())
    }

    /// Resuelve un comprobante pendiente (`aprobado` o `rechazado`) de forma atómica.
    pub fn resolve(
        &self,
        id: i64,
        status: &str,
        admin_notes: &str,
        created_payment_id: Option<i64>,
        now: NaiveDateTime,
    ) -> Result<bool, StorageError> {
        let updated = self.conn.execute(
            "UPDATE comprobantes_pago
             SET estado = ?1, notas_admin = ?2, abono_creado_id = ?3, resolved_at = ?4
             WHERE id = ?5 AND estado = 'pendiente'",
            params![
                status,
                admin_notes.trim(),
                created_payment_id,
                format_dt(now),
                id,
            ],
        )?;
        Ok(updated > 0)
    }
}

/// Normaliza una referencia bancaria para comparar duplicados sin espacios ni guiones.
pub fn normalize_reference(raw: &str) -> String {
    raw.chars()
        .filter(|c| c.is_ascii_alphanumeric())
        .map(|c| c.to_ascii_uppercase())
        .collect()
}

const SELECT_PROOF: &str = "
    SELECT cp.id, cp.prestamo_id, cp.cliente_id, c.nombre, c.telefono,
           cp.monto_declarado, cp.fecha_declarada, cp.canal, cp.referencia_declarada,
           cp.imagen_path, cp.imagen_sha256, cp.imagen_mime, cp.estado,
           cp.ai_estado, cp.ai_confianza, cp.ai_monto, cp.ai_fecha,
           cp.ai_banco, cp.ai_referencia, cp.ai_remitente, cp.ai_destinatario,
           cp.ai_resumen, cp.ai_alertas, cp.abono_creado_id, cp.notas_admin,
           cp.created_at, cp.resolved_at
    FROM comprobantes_pago cp
    JOIN clientes c ON c.id = cp.cliente_id
";

fn money_from_f64(value: f64) -> Money {
    Decimal::try_from(value)
        .map(Money::new)
        .unwrap_or(Money::ZERO)
}

fn map_proof(row: &Row<'_>) -> rusqlite::Result<PaymentProof> {
    let raw_date: String = row.get(6)?;
    let declared_date = NaiveDate::parse_from_str(raw_date.trim(), "%Y-%m-%d")
        .unwrap_or_else(|_| NaiveDate::from_ymd_opt(2026, 1, 1).unwrap_or_default());
    let alerts_raw: String = row.get(22)?;
    let ai_alerts = alerts_raw
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty())
        .map(String::from)
        .collect();
    Ok(PaymentProof {
        id: row.get(0)?,
        loan_id: row.get(1)?,
        client_id: row.get(2)?,
        client_name: row.get(3)?,
        client_phone: row.get(4)?,
        declared_amount: money_from_f64(row.get::<_, f64>(5)?),
        declared_date,
        channel: row.get(7)?,
        declared_reference: row.get(8)?,
        image_filename: row.get(9)?,
        image_sha256: row.get(10)?,
        image_mime: row.get(11)?,
        status: row.get(12)?,
        ai_status: row.get(13)?,
        ai_confidence: row.get(14)?,
        ai_amount: row.get::<_, Option<f64>>(15)?.map(money_from_f64),
        ai_date: row.get(16)?,
        ai_bank: row.get(17)?,
        ai_reference: row.get(18)?,
        ai_sender: row.get(19)?,
        ai_recipient: row.get(20)?,
        ai_summary: row.get(21)?,
        ai_alerts,
        created_payment_id: row.get(23)?,
        admin_notes: row.get(24)?,
        created_at: row.get(25)?,
        resolved_at: row.get(26)?,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Database;

    fn sample_time() -> NaiveDateTime {
        NaiveDate::from_ymd_opt(2026, 12, 22)
            .unwrap()
            .and_hms_opt(12, 0, 0)
            .unwrap()
    }

    #[test]
    fn insert_duplicate_detection_analysis_and_atomic_resolve() {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        let conn = db.connection();
        conn.execute(
            "INSERT INTO clientes (nombre, puntaje_crediticio, fecha_registro) VALUES ('Laura Gómez', 750, '2026-11-01')",
            [],
        )
        .unwrap();
        let client_id = conn.last_insert_rowid();
        conn.execute(
            "INSERT INTO prestamos (nombre_cliente, cliente_id, monto, interes, fecha, estado, cuotas, frecuencia_pago)
             VALUES ('Laura Gómez', ?1, 500000, 0.05, '2026-11-01', 'activo', 4, 'mensual')",
            [client_id],
        )
        .unwrap();
        let loan_id = conn.last_insert_rowid();

        let repo = ProofRepository::new(conn);
        let id1 = repo
            .insert(
                &NewPaymentProof {
                    loan_id,
                    client_id,
                    declared_amount: Money::parse("150000").unwrap(),
                    declared_date: NaiveDate::from_ymd_opt(2026, 12, 1).unwrap(),
                    channel: "Nequi".into(),
                    declared_reference: "M-1234567".into(),
                    image_filename: "proof_1.png".into(),
                    image_sha256: "abc123sha".into(),
                    image_mime: "image/png".into(),
                },
                sample_time(),
            )
            .unwrap();
        assert_eq!(repo.count_pending().unwrap(), 1);
        assert_eq!(repo.count_pending_for_loan(loan_id).unwrap(), 1);

        // Detección de duplicados por hash y referencia normalizada.
        assert_eq!(repo.find_duplicate_hash("abc123sha", id1).unwrap(), None);
        assert_eq!(
            repo.find_duplicate_hash("abc123sha", 999).unwrap(),
            Some(id1)
        );
        assert_eq!(
            repo.find_duplicate_reference("m 123-4567", 999).unwrap(),
            Some(id1)
        );

        // Actualización de análisis IA.
        repo.update_ai_analysis(
            id1,
            &AiProofAnalysis {
                status: "verificado".into(),
                confidence: Some(96),
                amount: Some(Money::parse("150000").unwrap()),
                date: Some("2026-12-01".into()),
                bank: "Nequi".into(),
                reference: "M1234567".into(),
                sender: "3001234567".into(),
                recipient: "3109998877".into(),
                summary: "Transferencia Nequi confirmada".into(),
                alerts: vec![],
            },
        )
        .unwrap();

        let loaded = repo.get_by_id(id1).unwrap().unwrap();
        assert_eq!(loaded.ai_status, "verificado");
        assert_eq!(loaded.ai_confidence, Some(96));
        assert_eq!(loaded.ai_bank, "Nequi");

        // Resolución atómica: segunda llamada sobre mismo ID devuelve false.
        assert!(
            repo.resolve(id1, "rechazado", "Imagen borrosa", None, sample_time())
                .unwrap()
        );
        assert!(
            !repo
                .resolve(id1, "aprobado", "", None, sample_time())
                .unwrap()
        );
        // Un comprobante rechazado no bloquea reintento como duplicado.
        assert_eq!(repo.find_duplicate_hash("abc123sha", 999).unwrap(), None);
    }
}
