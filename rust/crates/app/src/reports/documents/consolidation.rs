//! Documentos de consolidación de obligaciones: propuesta previa informativa
//! (no ejecuta cambios) y comprobante de una consolidación registrada.

use chrono::NaiveDate;
use loan_domain::entities::Frequency;
use loan_domain::money::{Money, Rate};
use serde::Serialize;

use crate::reports::{engine, format};

/// Obligación incluida en una propuesta de consolidación.
#[derive(Debug, Clone)]
pub struct ConsolidationSourceLoan {
    pub loan_id: i64,
    pub start_date: NaiveDate,
    pub rate: Rate,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub total_pending: Money,
}

/// Propuesta previa a ejecutar una consolidación.
#[derive(Debug, Clone)]
pub struct ConsolidationProposal {
    pub client: String,
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub loans: Vec<ConsolidationSourceLoan>,
    pub capital_pending: Money,
    pub total_pending: Money,
    pub current_average_rate: Rate,
    pub new_rate: Rate,
    pub current_estimate: Money,
    pub new_cost: Money,
    pub new_installment: Option<Money>,
    pub estimated_saving: Money,
    pub is_beneficial: bool,
    pub installments: Option<u32>,
    pub frequency: Frequency,
    pub include_interest: bool,
    pub notes: String,
}

/// Obligación original registrada en una consolidación ejecutada.
#[derive(Debug, Clone)]
pub struct ConsolidatedOriginalLoan {
    pub loan_id: i64,
    pub client: String,
    pub original_date: String,
    pub original_rate: Rate,
    pub balance_at_consolidation: Money,
}

/// Comprobante de una consolidación ya ejecutada.
#[derive(Debug, Clone)]
pub struct ConsolidationReceipt {
    pub id: i64,
    pub date: String,
    pub client: String,
    pub new_loan_id: i64,
    pub original_count: i64,
    pub original_balance: Money,
    pub new_capital: Money,
    pub new_rate: Rate,
    pub installments: Option<u32>,
    pub frequency: Frequency,
    pub originals: Vec<ConsolidatedOriginalLoan>,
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
struct KvItem {
    label: String,
    value: String,
    mono: bool,
    tone: &'static str,
}

#[derive(Serialize)]
struct SourceLoanVm {
    id: String,
    date: String,
    rate: String,
    capital: String,
    interest: String,
    total: String,
}

#[derive(Serialize)]
struct ProposalView {
    doc_title: String,
    reference: String,
    generated_at: String,
    title: String,
    subtitle: String,
    cutoff_long: String,
    loans_count_fmt: String,
    rate_transition: String,
    term_summary: String,
    kpis: Vec<KpiItem>,
    before_items: Vec<PairItem>,
    after_items: Vec<PairItem>,
    original_loans: Vec<SourceLoanVm>,
    avg_rate_fmt: String,
    total_capital_fmt: String,
    total_interest_fmt: String,
    total_pending_fmt: String,
    notes: String,
}

#[derive(Serialize)]
struct OriginalLoanVm {
    id: String,
    client: String,
    date: String,
    rate: String,
    balance: String,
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
    new_loan_ref: String,
    originals_count_fmt: String,
    kpis: Vec<KpiItem>,
    conditions: Vec<KvItem>,
    original_loans: Vec<OriginalLoanVm>,
    original_balance_fmt: String,
    effect_note: String,
}

/// Genera el PDF de una propuesta de consolidación.
pub fn render_proposal(document: &ConsolidationProposal) -> Result<Vec<u8>, crate::AppError> {
    let new_principal = if document.include_interest {
        document.total_pending
    } else {
        document.capital_pending
    };
    let mut kpis = vec![
        KpiItem {
            label: "Capital consolidado".into(),
            value: format::money(new_principal),
            hint: Some(format!("Unifica {} préstamos", document.loans.len())),
            tone: "brand",
            featured: true,
        },
        KpiItem {
            label: "Saldo actual total".into(),
            value: format::money(document.total_pending),
            hint: Some(format!(
                "Capital {}",
                format::money(document.capital_pending)
            )),
            tone: "neutral",
            featured: false,
        },
        KpiItem {
            label: "Nueva tasa mensual".into(),
            value: format::rate_percent(document.new_rate),
            hint: Some(format!(
                "Media actual: {}",
                format::rate_percent(document.current_average_rate)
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

    let total_interest = document
        .loans
        .iter()
        .fold(Money::ZERO, |sum, l| sum + l.interest_pending);

    let before_items = vec![
        PairItem {
            label: "Obligaciones seleccionadas".into(),
            value: document.loans.len().to_string(),
        },
        PairItem {
            label: "Capital pendiente".into(),
            value: format::money(document.capital_pending),
        },
        PairItem {
            label: "Total exigible actual".into(),
            value: format::money(document.total_pending),
        },
        PairItem {
            label: "Tasa media actual".into(),
            value: format!(
                "{} mensual",
                format::rate_percent(document.current_average_rate)
            ),
        },
        PairItem {
            label: "Costo estimado actual".into(),
            value: format::money(document.current_estimate),
        },
    ];

    let mut after_items = vec![
        PairItem {
            label: "Nuevo capital a consolidar".into(),
            value: format::money(new_principal),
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
            label: "Costo nuevo estimado".into(),
            value: format::money(document.new_cost),
        },
    ];
    if document.is_beneficial && document.estimated_saving.is_positive() {
        after_items.push(PairItem {
            label: "Ahorro estimado".into(),
            value: format::money(document.estimated_saving),
        });
    }

    let original_loans = document
        .loans
        .iter()
        .map(|l| SourceLoanVm {
            id: format!("#{}", l.loan_id),
            date: format::date_short(l.start_date),
            rate: format::rate_percent(l.rate),
            capital: format::money(l.capital_pending),
            interest: format::money(l.interest_pending),
            total: format::money(l.total_pending),
        })
        .collect();

    let view = ProposalView {
        doc_title: format!("Propuesta de consolidación · {}", document.client),
        reference: format!(
            "Propuesta consolidación · {} · Corte {}",
            document.client,
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        title: format!("Consolidación de {} obligaciones", document.loans.len()),
        subtitle: format!("Preparada para {}", document.client),
        cutoff_long: format::date_long(document.cutoff),
        loans_count_fmt: format!("{} obligaciones", document.loans.len()),
        rate_transition: format!(
            "{} → {}",
            format::rate_percent(document.current_average_rate),
            format::rate_percent(document.new_rate)
        ),
        term_summary,
        kpis,
        before_items,
        after_items,
        original_loans,
        avg_rate_fmt: format::rate_percent(document.current_average_rate),
        total_capital_fmt: format::money(document.capital_pending),
        total_interest_fmt: format::money(total_interest),
        total_pending_fmt: format::money(document.total_pending),
        notes: document.notes.trim().to_string(),
    };

    engine::render_template("/consolidation_proposal.typ", &view, document.cutoff)
}

/// Genera el comprobante de una consolidación registrada.
pub fn render_receipt(document: &ConsolidationReceipt) -> Result<Vec<u8>, crate::AppError> {
    let kpis = vec![
        KpiItem {
            label: "Nuevo capital".into(),
            value: format::money(document.new_capital),
            hint: Some(format!("Préstamo #{}", document.new_loan_id)),
            tone: "brand",
            featured: true,
        },
        KpiItem {
            label: "Saldo consolidado".into(),
            value: format::money(document.original_balance),
            hint: Some(format!("{} préstamo(s)", document.original_count)),
            tone: "neutral",
            featured: false,
        },
        KpiItem {
            label: "Nueva tasa mensual".into(),
            value: format::rate_percent(document.new_rate),
            hint: Some(format::frequency_label(document.frequency).into()),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Cuotas pactadas".into(),
            value: document
                .installments
                .map(|n| n.to_string())
                .unwrap_or_else(|| "Sin plazo fijo".into()),
            hint: None,
            tone: "neutral",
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
            label: "Nuevo préstamo".into(),
            value: format!("#{}", document.new_loan_id),
            mono: true,
            tone: "brand",
        },
        KvItem {
            label: "Obligaciones cerradas".into(),
            value: document.original_count.to_string(),
            mono: true,
            tone: "neutral",
        },
        KvItem {
            label: "Frecuencia".into(),
            value: format::frequency_label(document.frequency).into(),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Tasa mensual".into(),
            value: format::rate_percent(document.new_rate),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Fecha operación".into(),
            value: format::date_text(
                document
                    .date
                    .split_whitespace()
                    .next()
                    .unwrap_or(&document.date),
            ),
            mono: true,
            tone: "neutral",
        },
    ];

    let original_loans = document
        .originals
        .iter()
        .map(|o| OriginalLoanVm {
            id: format!("#{}", o.loan_id),
            client: o.client.clone(),
            date: format::date_text(&o.original_date),
            rate: format::rate_percent(o.original_rate),
            balance: format::money(o.balance_at_consolidation),
        })
        .collect();

    let today = NaiveDate::parse_from_str(
        document.date.split_whitespace().next().unwrap_or(""),
        "%Y-%m-%d",
    )
    .unwrap_or_else(|_| chrono::Local::now().date_naive());

    let view = ReceiptView {
        doc_title: format!("Comprobante de consolidación #{}", document.id),
        reference: format!(
            "Consolidación #{} · Nuevo préstamo #{}",
            document.id, document.new_loan_id
        ),
        generated_at: format::datetime(&document.generated_at),
        title: format!("Consolidación #{}", document.id),
        subtitle: format!("Titular: {}", document.client),
        op_ref: format!("CONS-#{}", document.id),
        date_fmt: format::date_text(
            document
                .date
                .split_whitespace()
                .next()
                .unwrap_or(&document.date),
        ),
        new_loan_ref: format!("#{}", document.new_loan_id),
        originals_count_fmt: format!("{} obligaciones", document.original_count),
        kpis,
        conditions,
        original_loans,
        original_balance_fmt: format::money(document.original_balance),
        effect_note: format!(
            "Las {} obligaciones listadas quedaron cerradas con estado «consolidado» y sus saldos fueron unificados en el nuevo préstamo #{}.",
            document.original_count, document.new_loan_id
        ),
    };

    engine::render_template("/consolidation_receipt.typ", &view, today)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::text_of;
    use rust_decimal::Decimal;

    #[test]
    fn renders_consolidation_proposal_and_receipt() {
        let proposal = ConsolidationProposal {
            client: "Ana Pérez".into(),
            cutoff: NaiveDate::from_ymd_opt(2026, 12, 12).unwrap(),
            generated_at: "2026-12-12 10:00".into(),
            loans: vec![
                ConsolidationSourceLoan {
                    loan_id: 1,
                    start_date: NaiveDate::from_ymd_opt(2025, 1, 1).unwrap(),
                    rate: Rate::new(Decimal::new(4, 2)),
                    capital_pending: Money::parse("400000").unwrap(),
                    interest_pending: Money::parse("20000").unwrap(),
                    total_pending: Money::parse("420000").unwrap(),
                },
                ConsolidationSourceLoan {
                    loan_id: 2,
                    start_date: NaiveDate::from_ymd_opt(2025, 6, 1).unwrap(),
                    rate: Rate::new(Decimal::new(35, 3)),
                    capital_pending: Money::parse("600000").unwrap(),
                    interest_pending: Money::parse("30000").unwrap(),
                    total_pending: Money::parse("630000").unwrap(),
                },
            ],
            capital_pending: Money::parse("1000000").unwrap(),
            total_pending: Money::parse("1050000").unwrap(),
            current_average_rate: Rate::new(Decimal::new(37, 3)),
            new_rate: Rate::new(Decimal::new(3, 2)),
            current_estimate: Money::parse("1300000").unwrap(),
            new_cost: Money::parse("1200000").unwrap(),
            new_installment: Some(Money::parse("100000").unwrap()),
            estimated_saving: Money::parse("100000").unwrap(),
            is_beneficial: true,
            installments: Some(12),
            frequency: Frequency::Monthly,
            include_interest: true,
            notes: "Unificación de cartera".into(),
        };
        let pdf = render_proposal(&proposal).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("PROPUESTA INFORMATIVA"));
        assert!(text.contains("Ana Pérez"));
        assert!(text.contains("$1.050.000,00"));

        let receipt = ConsolidationReceipt {
            id: 5,
            date: "2026-12-12".into(),
            client: "Ana Pérez".into(),
            new_loan_id: 9,
            original_count: 2,
            original_balance: Money::parse("1050000").unwrap(),
            new_capital: Money::parse("1050000").unwrap(),
            new_rate: Rate::new(Decimal::new(3, 2)),
            installments: Some(12),
            frequency: Frequency::Monthly,
            originals: vec![ConsolidatedOriginalLoan {
                loan_id: 1,
                client: "Ana Pérez".into(),
                original_date: "2025-01-01".into(),
                original_rate: Rate::new(Decimal::new(4, 2)),
                balance_at_consolidation: Money::parse("420000").unwrap(),
            }],
            generated_at: "2026-12-12 10:15".into(),
        };
        let rpdf = render_receipt(&receipt).unwrap();
        let rtext = text_of(&rpdf);
        assert!(rtext.contains("CONS-#5"));
        assert!(rtext.contains("#9"));
    }
}
