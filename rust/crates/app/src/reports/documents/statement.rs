//! Estado de cuenta de un préstamo: resumen del saldo a la fecha de corte,
//! avance de amortización y movimientos cronológicos con saldo reconstruido.

use chrono::NaiveDate;
use loan_domain::entities::{Frequency, LoanStatus};
use loan_domain::money::{Money, Rate};
use serde::Serialize;

use crate::reports::{engine, format};

/// Movimiento del estado de cuenta.
#[derive(Debug, Clone)]
pub struct StatementEntry {
    /// Identificador del abono.
    pub id: i64,
    /// Fecha del abono.
    pub date: NaiveDate,
    /// Tipo registrado.
    pub kind: String,
    /// Valor recibido.
    pub amount: Money,
    /// Aplicado a capital.
    pub capital: Money,
    /// Aplicado a interés.
    pub interest: Money,
    /// Aplicado a mora.
    pub late_interest: Money,
    /// Excedente.
    pub extra_interest: Money,
    /// Observaciones.
    pub notes: String,
    /// Saldo total pendiente inmediatamente después del movimiento.
    pub balance_after: Option<Money>,
}

/// Datos del estado de cuenta.
#[derive(Debug, Clone)]
pub struct StatementDocument {
    pub client: String,
    pub loan_id: i64,
    pub start_date: NaiveDate,
    pub due_date: Option<NaiveDate>,
    pub principal: Money,
    pub monthly_rate: Rate,
    pub frequency: Frequency,
    pub installments: Option<u32>,
    pub status: LoanStatus,
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest_pending: Money,
    pub total_pending: Money,
    pub total_paid: Money,
    pub interest_paid: Money,
    pub capital_paid: Money,
    pub condoned: Money,
    pub next_due: Option<NaiveDate>,
    /// Días de atraso a la fecha de corte.
    pub days_overdue: u32,
    pub entries: Vec<StatementEntry>,
}

#[derive(Serialize)]
struct KpiItem {
    label: String,
    value: String,
    hint: Option<String>,
    tone: &'static str,
    featured: bool,
}

#[derive(Serialize)]
struct KvItem {
    label: String,
    value: String,
    mono: bool,
    tone: &'static str,
}

#[derive(Serialize)]
struct RowVm {
    kind: &'static str,
    date: String,
    label: String,
    ref_code: String,
    amount: String,
    capital: String,
    interest: String,
    late: String,
    has_late: bool,
    balance: String,
    text: String,
}

#[derive(Serialize)]
struct StatementView {
    doc_title: String,
    reference: String,
    generated_at: String,
    title: String,
    subtitle: String,
    status_badge: String,
    status_tone: &'static str,
    cutoff_long: String,
    start_short: String,
    principal_fmt: String,
    next_due_fmt: String,
    is_overdue: bool,
    primary_kpis: Vec<KpiItem>,
    paid_kpis: Vec<KpiItem>,
    repaid_pct: f64,
    repaid_pct_label: String,
    repaid_left: String,
    repaid_right: String,
    conditions: Vec<KvItem>,
    criteria_note: String,
    entries_count_label: String,
    payments_count_short: String,
    rows: Vec<RowVm>,
    total_paid_fmt: String,
    capital_paid_fmt: String,
    interest_only_paid_fmt: String,
    late_paid_fmt: String,
    total_pending_fmt: String,
}

/// Genera el estado de cuenta.
pub fn render_statement(document: &StatementDocument) -> Result<Vec<u8>, crate::AppError> {
    let is_overdue = document.status == LoanStatus::Active && document.days_overdue > 0;
    let (status_badge, status_tone) = match document.status {
        LoanStatus::Active if is_overdue => (
            format!("ACTIVO · EN MORA ({} DÍAS)", document.days_overdue),
            "danger",
        ),
        LoanStatus::Active => ("ACTIVO · AL DÍA".to_string(), "success"),
        LoanStatus::Paid => ("PAGADO · SALDO EN CERO".to_string(), "success"),
        LoanStatus::Refinanced => ("REFINANCIADO".to_string(), "warning"),
        LoanStatus::Consolidated => ("CONSOLIDADO".to_string(), "warning"),
        LoanStatus::Annulled => ("ANULADO".to_string(), "neutral"),
        LoanStatus::Unknown => ("ESTADO DESCONOCIDO".to_string(), "neutral"),
    };

    let primary_kpis = vec![
        KpiItem {
            label: "Saldo total a corte".into(),
            value: format::money(document.total_pending),
            hint: Some(format!("Al {}", format::date_short(document.cutoff))),
            tone: if is_overdue { "danger" } else { "brand" },
            featured: true,
        },
        KpiItem {
            label: "Capital pendiente".into(),
            value: format::money(document.capital_pending),
            hint: Some("Principal por devolver".into()),
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Interés corriente".into(),
            value: format::money(document.interest_pending),
            hint: Some("Causado al corte".into()),
            tone: "warning",
            featured: false,
        },
        KpiItem {
            label: "Mora pendiente".into(),
            value: format::money(document.late_interest_pending),
            hint: Some(if is_overdue {
                format!("{} días de atraso", document.days_overdue)
            } else {
                "Sin intereses moratorios".into()
            }),
            tone: if document.late_interest_pending.is_positive() {
                "danger"
            } else {
                "neutral"
            },
            featured: false,
        },
    ];

    let paid_kpis = vec![
        KpiItem {
            label: "Total abonado".into(),
            value: format::money(document.total_paid),
            hint: Some(format!("{} abono(s)", document.entries.len())),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Capital abonado".into(),
            value: format::money(document.capital_paid),
            hint: None,
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Intereses pagados".into(),
            value: format::money(document.interest_paid),
            hint: Some("Incluye mora cobrada".into()),
            tone: "neutral",
            featured: false,
        },
        KpiItem {
            label: "Condonaciones".into(),
            value: format::money(document.condoned),
            hint: None,
            tone: if document.condoned.is_positive() {
                "info"
            } else {
                "neutral"
            },
            featured: false,
        },
    ];

    let principal_f = format::money_f64(document.principal);
    let repaid_cap = if document.status == LoanStatus::Paid {
        principal_f
    } else {
        (principal_f - format::money_f64(document.capital_pending)).clamp(0.0, principal_f)
    };
    let repaid_pct = if principal_f > 0.0 {
        ((repaid_cap / principal_f) * 100.0).clamp(0.0, 100.0)
    } else {
        0.0
    };

    let conditions = vec![
        KvItem {
            label: "Titular".into(),
            value: document.client.clone(),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Monto original".into(),
            value: format::money(document.principal),
            mono: false,
            tone: "brand",
        },
        KvItem {
            label: "Tasa de interés mensual".into(),
            value: format::rate_percent(document.monthly_rate),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Frecuencia de pago".into(),
            value: format::frequency_label(document.frequency).into(),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Cuotas pactadas".into(),
            value: document
                .installments
                .map(|n| n.to_string())
                .unwrap_or_else(|| "Sin plazo fijo".into()),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Estado / Atraso".into(),
            value: if is_overdue {
                format!(
                    "{} · {} días en mora",
                    format::loan_status_label(document.status),
                    document.days_overdue
                )
            } else {
                format::loan_status_label(document.status).into()
            },
            mono: false,
            tone: if is_overdue { "danger" } else { "success" },
        },
    ];

    let mut rows = Vec::with_capacity(document.entries.len() * 2 + 1);
    rows.push(RowVm {
        kind: "disbursement",
        date: format::date_short(document.start_date),
        label: "Desembolso inicial".into(),
        ref_code: "—".into(),
        amount: format::money(document.principal),
        capital: format::money(document.principal),
        interest: "—".into(),
        late: "—".into(),
        has_late: false,
        balance: format::money(document.principal),
        text: String::new(),
    });

    let mut interest_only_sum = Money::ZERO;
    let mut late_sum = Money::ZERO;

    for entry in &document.entries {
        interest_only_sum += entry.interest;
        late_sum += entry.late_interest;
        rows.push(RowVm {
            kind: "payment",
            date: format::date_short(entry.date),
            label: format::payment_kind_label(&entry.kind).into(),
            ref_code: format!("#{}", entry.id),
            amount: format::money(entry.amount),
            capital: format::money(entry.capital),
            interest: format::money(entry.interest),
            late: format::money(entry.late_interest),
            has_late: entry.late_interest.is_positive(),
            balance: entry
                .balance_after
                .map(format::money)
                .unwrap_or_else(|| "—".into()),
            text: String::new(),
        });
        let trimmed = entry.notes.trim();
        if !trimmed.is_empty() {
            rows.push(RowVm {
                kind: "note",
                date: String::new(),
                label: String::new(),
                ref_code: String::new(),
                amount: String::new(),
                capital: String::new(),
                interest: String::new(),
                late: String::new(),
                has_late: false,
                balance: String::new(),
                text: format!("Nota abono #{}: {trimmed}", entry.id),
            });
        }
    }

    let next_due_fmt = if document.status == LoanStatus::Active {
        document
            .next_due
            .or(document.due_date)
            .map(format::date_short)
            .unwrap_or_else(|| "—".into())
    } else {
        "Finalizado".into()
    };

    let view = StatementView {
        doc_title: format!("Estado de cuenta · Préstamo #{}", document.loan_id),
        reference: format!(
            "Préstamo #{} · Corte {}",
            document.loan_id,
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        title: format!("Préstamo #{}", document.loan_id),
        subtitle: format!("Titular: {}", document.client),
        status_badge,
        status_tone,
        cutoff_long: format::date_long(document.cutoff),
        start_short: format::date_short(document.start_date),
        principal_fmt: format::money(document.principal),
        next_due_fmt,
        is_overdue,
        primary_kpis,
        paid_kpis,
        repaid_pct,
        repaid_pct_label: format::percent_1dp(repaid_pct),
        repaid_left: format!(
            "Amortizado: {} de {}",
            format::money(document.capital_paid),
            format::money(document.principal)
        ),
        repaid_right: format!(
            "Capital pendiente: {}",
            format::money(document.capital_pending)
        ),
        conditions,
        criteria_note: format!(
            "Saldos calculados con el motor financiero del sistema al {}. Capital es el dinero prestado aún pendiente; interés es el costo corriente del período; mora es el interés causado por atraso. El saldo total es la suma exacta de los tres conceptos.",
            format::date_short(document.cutoff)
        ),
        entries_count_label: format!("{} movimiento(s) de abono", document.entries.len()),
        payments_count_short: format!("{} reg.", document.entries.len()),
        rows,
        total_paid_fmt: format::money(document.total_paid),
        capital_paid_fmt: format::money(document.capital_paid),
        interest_only_paid_fmt: format::money(interest_only_sum),
        late_paid_fmt: format::money(late_sum),
        total_pending_fmt: format::money(document.total_pending),
    };

    engine::render_template("/statement.typ", &view, document.cutoff)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::{pages_of, text_of};
    use rust_decimal::Decimal;

    fn sample() -> StatementDocument {
        StatementDocument {
            client: "Ana Pérez".into(),
            loan_id: 7,
            start_date: NaiveDate::from_ymd_opt(2026, 1, 1).unwrap(),
            due_date: NaiveDate::from_ymd_opt(2026, 2, 1).unwrap().into(),
            principal: Money::parse("1000000").unwrap(),
            monthly_rate: Rate::new(Decimal::new(3, 2)),
            frequency: Frequency::Monthly,
            installments: Some(10),
            status: LoanStatus::Active,
            cutoff: NaiveDate::from_ymd_opt(2026, 3, 1).unwrap(),
            generated_at: "2026-03-01 09:00".into(),
            capital_pending: Money::parse("800000").unwrap(),
            interest_pending: Money::parse("24000").unwrap(),
            late_interest_pending: Money::ZERO,
            total_pending: Money::parse("824000").unwrap(),
            total_paid: Money::parse("230000").unwrap(),
            interest_paid: Money::parse("30000").unwrap(),
            capital_paid: Money::parse("200000").unwrap(),
            condoned: Money::ZERO,
            next_due: NaiveDate::from_ymd_opt(2026, 4, 1),
            days_overdue: 0,
            entries: vec![StatementEntry {
                id: 1,
                date: NaiveDate::from_ymd_opt(2026, 2, 1).unwrap(),
                kind: "total".into(),
                amount: Money::parse("230000").unwrap(),
                capital: Money::parse("200000").unwrap(),
                interest: Money::parse("30000").unwrap(),
                late_interest: Money::ZERO,
                extra_interest: Money::ZERO,
                notes: "Pago oportuno".into(),
                balance_after: Some(Money::parse("800000").unwrap()),
            }],
        }
    }

    #[test]
    fn renders_statement_with_disbursement_and_totals() {
        let pdf = render_statement(&sample()).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("Préstamo #7"));
        assert!(text.contains("Ana Pérez"));
        assert!(text.contains("Desembolso inicial"));
        assert!(text.contains("Pago oportuno"));
        assert!(text.contains("$824.000,00"));
        assert_eq!(pages_of(&pdf), 1);
    }
}
