//! Comprobante de abono: compacto (1 hoja), claro y listo para compartir.
//!
//! Corresponde a un movimiento específico (identificado por `payment_id`) y
//! presenta el saldo reconstruido inmediatamente después de ese abono.

use chrono::NaiveDate;
use loan_domain::money::Money;
use serde::Serialize;

use crate::reports::{engine, format};

/// Datos del comprobante de un abono específico.
#[derive(Debug, Clone)]
pub struct ReceiptDocument {
    pub client: String,
    pub loan_id: i64,
    pub payment_id: i64,
    pub payment_date: NaiveDate,
    pub kind: String,
    pub generated_at: String,
    pub amount: Money,
    pub capital: Money,
    pub interest: Money,
    pub late_interest: Money,
    pub extra_interest: Money,
    /// Saldo posterior reconstruido a la fecha del movimiento.
    pub capital_after: Option<Money>,
    pub interest_after: Option<Money>,
    pub late_after: Option<Money>,
    pub total_after: Option<Money>,
    pub notes: String,
}

#[derive(Serialize)]
struct BreakdownRow {
    label: String,
    pct_label: String,
    amount: String,
    highlight: bool,
    tone: &'static str,
}

#[derive(Serialize)]
struct ShareSeg {
    label: String,
    pct: f64,
    #[serde(rename = "pct-label")]
    pct_label: String,
    amount: String,
    color: &'static str,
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
struct ReceiptView {
    doc_title: String,
    reference: String,
    generated_at: String,
    amount_fmt: String,
    subtitle: String,
    kind_badge: String,
    receipt_ref: String,
    loan_ref: String,
    payment_date_long: String,
    payment_date_short: String,
    breakdown: Vec<BreakdownRow>,
    composition: Vec<ShareSeg>,
    has_balance: bool,
    balance_context_label: String,
    balance_kpis: Vec<KpiItem>,
    notes: String,
}

/// Genera el comprobante de abono.
pub fn render_receipt(document: &ReceiptDocument) -> Result<Vec<u8>, crate::AppError> {
    let cap_f = format::money_f64(document.capital);
    let int_f = format::money_f64(document.interest);
    let late_f = format::money_f64(document.late_interest);
    let extra_f = format::money_f64(document.extra_interest);
    let pcts = format::normalized_percentages(&[cap_f, int_f, late_f, extra_f]);

    let breakdown = vec![
        BreakdownRow {
            label: "Abono a capital".into(),
            pct_label: format::percent_1dp(pcts[0]),
            amount: format::money(document.capital),
            highlight: document.capital.is_positive(),
            tone: "success",
        },
        BreakdownRow {
            label: "Interés corriente".into(),
            pct_label: format::percent_1dp(pcts[1]),
            amount: format::money(document.interest),
            highlight: false,
            tone: "neutral",
        },
        BreakdownRow {
            label: "Interés de mora".into(),
            pct_label: format::percent_1dp(pcts[2]),
            amount: format::money(document.late_interest),
            highlight: document.late_interest.is_positive(),
            tone: if document.late_interest.is_positive() {
                "danger"
            } else {
                "neutral"
            },
        },
        BreakdownRow {
            label: "Excedente / interés extra".into(),
            pct_label: format::percent_1dp(pcts[3]),
            amount: format::money(document.extra_interest),
            highlight: false,
            tone: "neutral",
        },
    ];

    let mut composition = Vec::new();
    if cap_f > 0.0 {
        composition.push(ShareSeg {
            label: "Capital".into(),
            pct: pcts[0],
            pct_label: format::percent_1dp(pcts[0]),
            amount: format::money(document.capital),
            color: "brand",
        });
    }
    if int_f > 0.0 {
        composition.push(ShareSeg {
            label: "Interés".into(),
            pct: pcts[1],
            pct_label: format::percent_1dp(pcts[1]),
            amount: format::money(document.interest),
            color: "warning",
        });
    }
    if late_f > 0.0 {
        composition.push(ShareSeg {
            label: "Mora".into(),
            pct: pcts[2],
            pct_label: format::percent_1dp(pcts[2]),
            amount: format::money(document.late_interest),
            color: "danger",
        });
    }
    if extra_f > 0.0 {
        composition.push(ShareSeg {
            label: "Excedente".into(),
            pct: pcts[3],
            pct_label: format::percent_1dp(pcts[3]),
            amount: format::money(document.extra_interest),
            color: "info",
        });
    }

    let mut balance_kpis = Vec::new();
    let has_balance = document.total_after.is_some();
    if let Some(total) = document.total_after {
        balance_kpis.push(KpiItem {
            label: "Capital pendiente".into(),
            value: format::money(document.capital_after.unwrap_or(Money::ZERO)),
            hint: None,
            tone: "brand",
            featured: false,
        });
        balance_kpis.push(KpiItem {
            label: "Interés pendiente".into(),
            value: format::money(document.interest_after.unwrap_or(Money::ZERO)),
            hint: None,
            tone: "warning",
            featured: false,
        });
        if let Some(late) = document.late_after
            && late.is_positive()
        {
            balance_kpis.push(KpiItem {
                label: "Mora pendiente".into(),
                value: format::money(late),
                hint: None,
                tone: "danger",
                featured: false,
            });
        }
        balance_kpis.push(KpiItem {
            label: "Saldo total posterior".into(),
            value: format::money(total),
            hint: Some(format!("Al {}", format::date_short(document.payment_date))),
            tone: "brand",
            featured: true,
        });
    }

    let view = ReceiptView {
        doc_title: format!("Comprobante de abono #{}", document.payment_id),
        reference: format!(
            "Préstamo #{} · Abono #{}",
            document.loan_id, document.payment_id
        ),
        generated_at: format::datetime(&document.generated_at),
        amount_fmt: format::money(document.amount),
        subtitle: format!(
            "Recibido de {} · Aplicación al préstamo #{}",
            document.client, document.loan_id
        ),
        kind_badge: format::payment_kind_label(&document.kind).to_uppercase(),
        receipt_ref: format!("#{}", document.payment_id),
        loan_ref: format!("#{}", document.loan_id),
        payment_date_long: format::date_long(document.payment_date),
        payment_date_short: format::date_short(document.payment_date),
        breakdown,
        composition,
        has_balance,
        balance_context_label: format!(
            "Histórico al {}",
            format::date_short(document.payment_date)
        ),
        balance_kpis,
        notes: document.notes.trim().to_string(),
    };

    engine::render_template("/receipt.typ", &view, document.payment_date)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::{pages_of, text_of};

    #[test]
    fn receipt_fits_on_one_page_with_historical_balance() {
        let doc = ReceiptDocument {
            client: "Ana Pérez".into(),
            loan_id: 1,
            payment_id: 4,
            payment_date: NaiveDate::from_ymd_opt(2024, 6, 15).unwrap(),
            kind: "total".into(),
            generated_at: "2026-12-12 11:00".into(),
            amount: Money::parse("500000").unwrap(),
            capital: Money::parse("436166.91").unwrap(),
            interest: Money::parse("18668.17").unwrap(),
            late_interest: Money::parse("45164.92").unwrap(),
            extra_interest: Money::ZERO,
            capital_after: Some(Money::parse("166032.09").unwrap()),
            interest_after: Some(Money::ZERO),
            late_after: Some(Money::ZERO),
            total_after: Some(Money::parse("166032.09").unwrap()),
            notes: "Pago en efectivo".into(),
        };
        let pdf = render_receipt(&doc).unwrap();
        assert_eq!(
            pages_of(&pdf),
            1,
            "el comprobante debe caber en una sola hoja"
        );
        let text = text_of(&pdf);
        assert!(text.contains("$500.000,00"));
        assert!(text.contains("$166.032,09"));
        assert!(text.contains("Ana Pérez"));
    }
}
