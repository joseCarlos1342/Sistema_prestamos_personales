//! Documentos de refinanciamiento: propuesta previa (informativa, no ejecuta
//! cambios) y comprobante de una operación registrada.

use chrono::NaiveDate;
use loan_domain::entities::Frequency;
use loan_domain::money::{Money, Rate};
use serde::Serialize;

use crate::reports::{engine, format};

/// Propuesta previa a ejecutar un refinanciamiento.
#[derive(Debug, Clone)]
pub struct RefinancingProposal {
    pub loan_id: i64,
    pub client: String,
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub capital: Money,
    pub interest: Money,
    pub total_pending: Money,
    pub additional: Money,
    pub new_total: Money,
    pub current_rate: Rate,
    pub new_rate: Rate,
    pub new_installment: Option<Money>,
    pub rate_difference: Rate,
    pub estimated_saving: Money,
    pub installments: Option<u32>,
    pub frequency: Frequency,
    pub include_interest: bool,
    pub notes: String,
}

/// Comprobante de un refinanciamiento ya registrado en el sistema.
#[derive(Debug, Clone)]
pub struct RefinancingReceipt {
    pub id: i64,
    pub date: String,
    pub user: String,
    pub client: String,
    pub original_id: i64,
    pub new_id: i64,
    pub previous_balance: Money,
    pub original_interest: Money,
    pub additional: Money,
    pub new_total: Money,
    pub original_rate: Option<Rate>,
    pub new_rate: Rate,
    pub installments: Option<u32>,
    pub frequency: Frequency,
    pub saving: Money,
    pub rate_difference: Rate,
    pub notes: String,
    pub generated_at: String,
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
struct PairItem {
    label: String,
    value: String,
}

#[derive(Serialize)]
struct BreakdownRow {
    label: String,
    value: String,
    bold: bool,
}

#[derive(Serialize)]
struct KvItem {
    label: String,
    value: String,
    mono: bool,
    tone: &'static str,
}

#[derive(Serialize)]
struct ProposalView {
    doc_title: String,
    reference: String,
    generated_at: String,
    title: String,
    subtitle: String,
    cutoff_long: String,
    loan_ref: String,
    rate_transition: String,
    term_summary: String,
    kpis: Vec<KpiItem>,
    before_items: Vec<PairItem>,
    after_items: Vec<PairItem>,
    breakdown: Vec<BreakdownRow>,
    new_total_fmt: String,
    notes: String,
}

#[derive(Serialize)]
struct ReceiptView {
    doc_title: String,
    reference: String,
    generated_at: String,
    title: String,
    subtitle: String,
    op_ref: String,
    date_fmt: String,
    loan_transition: String,
    user: String,
    kpis: Vec<KpiItem>,
    conditions: Vec<KvItem>,
    breakdown: Vec<PairItem>,
    new_total_fmt: String,
    notes: String,
    effect_note: String,
}

/// Genera el PDF de una propuesta de refinanciamiento.
pub fn render_proposal(document: &RefinancingProposal) -> Result<Vec<u8>, crate::AppError> {
    let mut kpis = vec![
        KpiItem {
            label: "Nuevo capital financiado".into(),
            value: format::money(document.new_total),
            hint: Some("Proyección a corte".into()),
            tone: "brand",
            featured: true,
        },
        KpiItem {
            label: "Saldo actual".into(),
            value: format::money(document.total_pending),
            hint: Some(format!("Préstamo #{}", document.loan_id)),
            tone: "neutral",
            featured: false,
        },
        KpiItem {
            label: "Nueva tasa mensual".into(),
            value: format::rate_percent(document.new_rate),
            hint: Some(format!(
                "Actual: {}",
                format::rate_percent(document.current_rate)
            )),
            tone: "brand",
            featured: false,
        },
    ];
    if let Some(inst) = document.new_installment {
        kpis.push(KpiItem {
            label: "Cuota estimada".into(),
            value: format::money(inst),
            hint: Some(format::frequency_label(document.frequency).into()),
            tone: "success",
            featured: false,
        });
    }

    let term_summary = match document.installments {
        Some(n) => format!(
            "{n} cuotas · {}",
            format::frequency_label(document.frequency)
        ),
        None => format!(
            "Sin plazo fijo · {}",
            format::frequency_label(document.frequency)
        ),
    };

    let before_items = vec![
        PairItem {
            label: "Capital pendiente".into(),
            value: format::money(document.capital),
        },
        PairItem {
            label: "Intereses y mora pendientes".into(),
            value: format::money(document.interest),
        },
        PairItem {
            label: "Saldo exigible total".into(),
            value: format::money(document.total_pending),
        },
        PairItem {
            label: "Tasa de interés actual".into(),
            value: format!("{} mensual", format::rate_percent(document.current_rate)),
        },
    ];

    let mut after_items = vec![
        PairItem {
            label: "Capital adicional solicitado".into(),
            value: format::money(document.additional),
        },
        PairItem {
            label: "Capitaliza intereses".into(),
            value: if document.include_interest {
                "Sí".into()
            } else {
                "No".into()
            },
        },
        PairItem {
            label: "Nueva tasa mensual".into(),
            value: format::rate_percent(document.new_rate),
        },
        PairItem {
            label: "Plazo y frecuencia".into(),
            value: term_summary.clone(),
        },
    ];
    if let Some(inst) = document.new_installment {
        after_items.push(PairItem {
            label: "Cuota estimada".into(),
            value: format::money(inst),
        });
    }
    if document.estimated_saving.is_positive() {
        after_items.push(PairItem {
            label: "Ahorro estimado por tasa".into(),
            value: format::money(document.estimated_saving),
        });
    }

    let mut breakdown = vec![BreakdownRow {
        label: "Capital pendiente del préstamo actual".into(),
        value: format::money(document.capital),
        bold: false,
    }];
    if document.include_interest {
        breakdown.push(BreakdownRow {
            label: "Intereses y mora incluidos en el refinanciamiento".into(),
            value: format::money(document.interest),
            bold: false,
        });
    }
    if document.additional.is_positive() {
        breakdown.push(BreakdownRow {
            label: "Capital adicional solicitado".into(),
            value: format::money(document.additional),
            bold: false,
        });
    }

    let view = ProposalView {
        doc_title: format!(
            "Propuesta de refinanciamiento · Préstamo #{}",
            document.loan_id
        ),
        reference: format!(
            "Propuesta refinanciamiento · Préstamo #{}",
            document.loan_id
        ),
        generated_at: format::datetime(&document.generated_at),
        title: format!("Refinanciamiento préstamo #{}", document.loan_id),
        subtitle: format!("Preparada para {}", document.client),
        cutoff_long: format::date_long(document.cutoff),
        loan_ref: format!("#{}", document.loan_id),
        rate_transition: format!(
            "{} → {}",
            format::rate_percent(document.current_rate),
            format::rate_percent(document.new_rate)
        ),
        term_summary,
        kpis,
        before_items,
        after_items,
        breakdown,
        new_total_fmt: format::money(document.new_total),
        notes: document.notes.trim().to_string(),
    };

    engine::render_template("/refinancing_proposal.typ", &view, document.cutoff)
}

/// Genera el comprobante de un refinanciamiento ya registrado.
pub fn render_receipt(document: &RefinancingReceipt) -> Result<Vec<u8>, crate::AppError> {
    let kpis = vec![
        KpiItem {
            label: "Nuevo capital".into(),
            value: format::money(document.new_total),
            hint: Some(format!("Préstamo #{}", document.new_id)),
            tone: "brand",
            featured: true,
        },
        KpiItem {
            label: "Saldo anterior".into(),
            value: format::money(document.previous_balance),
            hint: Some(format!("Préstamo #{}", document.original_id)),
            tone: "neutral",
            featured: false,
        },
        KpiItem {
            label: "Capital adicional".into(),
            value: format::money(document.additional),
            hint: None,
            tone: "info",
            featured: false,
        },
        KpiItem {
            label: "Nueva tasa mensual".into(),
            value: format::rate_percent(document.new_rate),
            hint: document
                .original_rate
                .map(|r| format!("Anterior: {}", format::rate_percent(r))),
            tone: "success",
            featured: false,
        },
    ];

    let conditions = vec![
        KvItem {
            label: "Titular".into(),
            value: document.client.clone(),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Préstamo original cerrado".into(),
            value: format!("#{}", document.original_id),
            mono: true,
            tone: "neutral",
        },
        KvItem {
            label: "Nuevo préstamo creado".into(),
            value: format!("#{}", document.new_id),
            mono: true,
            tone: "brand",
        },
        KvItem {
            label: "Frecuencia".into(),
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
            label: "Ahorro estimado registrado".into(),
            value: if document.saving.is_positive() {
                format::money(document.saving)
            } else {
                "No aplica".into()
            },
            mono: false,
            tone: if document.saving.is_positive() {
                "success"
            } else {
                "neutral"
            },
        },
    ];

    let breakdown = vec![
        PairItem {
            label: "Saldo anterior refinanciado".into(),
            value: format::money(document.previous_balance),
        },
        PairItem {
            label: "Intereses incluidos en la operación".into(),
            value: format::money(document.original_interest),
        },
        PairItem {
            label: "Capital adicional desembolsado".into(),
            value: format::money(document.additional),
        },
    ];

    let today = NaiveDate::parse_from_str(
        document.date.split_whitespace().next().unwrap_or(""),
        "%Y-%m-%d",
    )
    .unwrap_or_else(|_| chrono::Local::now().date_naive());

    let view = ReceiptView {
        doc_title: format!("Comprobante de refinanciamiento #{}", document.id),
        reference: format!(
            "Refinanciamiento #{} · Préstamo #{} → #{}",
            document.id, document.original_id, document.new_id
        ),
        generated_at: format::datetime(&document.generated_at),
        title: format!("Refinanciamiento #{}", document.id),
        subtitle: format!("Titular: {}", document.client),
        op_ref: format!("REF-#{}", document.id),
        date_fmt: format::date_text(
            document
                .date
                .split_whitespace()
                .next()
                .unwrap_or(&document.date),
        ),
        loan_transition: format!("#{} → #{}", document.original_id, document.new_id),
        user: document.user.clone(),
        kpis,
        conditions,
        breakdown,
        new_total_fmt: format::money(document.new_total),
        notes: document.notes.trim().to_string(),
        effect_note: format!(
            "El préstamo #{} quedó cerrado con estado «refinanciado» y el saldo se consolidó en el nuevo préstamo #{} bajo las condiciones descritas.",
            document.original_id, document.new_id
        ),
    };

    engine::render_template("/refinancing_receipt.typ", &view, today)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::text_of;
    use rust_decimal::Decimal;

    #[test]
    fn proposal_clearly_states_it_is_not_executed() {
        let doc = RefinancingProposal {
            loan_id: 12,
            client: "María López".into(),
            cutoff: NaiveDate::from_ymd_opt(2026, 12, 12).unwrap(),
            generated_at: "2026-12-12 10:00".into(),
            capital: Money::parse("500000").unwrap(),
            interest: Money::parse("45000").unwrap(),
            total_pending: Money::parse("545000").unwrap(),
            additional: Money::parse("100000").unwrap(),
            new_total: Money::parse("645000").unwrap(),
            current_rate: Rate::new(Decimal::new(4, 2)),
            new_rate: Rate::new(Decimal::new(3, 2)),
            new_installment: Some(Money::parse("73100").unwrap()),
            rate_difference: Rate::new(Decimal::new(1, 2)),
            estimated_saving: Money::parse("35000").unwrap(),
            installments: Some(12),
            frequency: Frequency::Monthly,
            include_interest: true,
            notes: "Propuesta acordada telefónicamente".into(),
        };
        let pdf = render_proposal(&doc).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("PROPUESTA INFORMATIVA"));
        assert!(text.contains("María López"));
        assert!(text.contains("$645.000,00"));
    }
}
