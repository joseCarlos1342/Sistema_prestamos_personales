//! Informe cronológico de actividad económica y movimientos financieros.
//!
//! Consolida desembolsos (salidas), abonos (entradas con desglose de capital,
//! interés y mora) y operaciones de reestructuración (refinanciamientos y
//! consolidaciones) sin doble contabilización de efectivo.

use chrono::NaiveDate;
use loan_domain::money::Money;
use serde::Serialize;

use crate::reports::{engine, format};

/// Tipo de movimiento en el libro cronológico.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ActivityKind {
    Disbursement,
    Payment,
    Refinancing,
    Consolidation,
}

impl ActivityKind {
    pub fn label(self) -> &'static str {
        match self {
            Self::Disbursement => "Desembolso",
            Self::Payment => "Abono",
            Self::Refinancing => "Refinanciamiento",
            Self::Consolidation => "Consolidación",
        }
    }

    pub fn tone(self) -> &'static str {
        match self {
            Self::Disbursement => "danger",
            Self::Payment => "success",
            Self::Refinancing => "warning",
            Self::Consolidation => "info",
        }
    }
}

/// Movimiento financiero individual trazable.
#[derive(Debug, Clone)]
pub struct ActivityEntry {
    pub date: NaiveDate,
    pub kind: ActivityKind,
    pub reference: String,
    pub client: String,
    /// Entrada de efectivo (solo para abonos reales).
    pub inflow: Money,
    /// Salida de efectivo (solo para desembolsos directos, no refinanciamientos).
    pub outflow: Money,
    /// Porción de intereses cobrados (para resumen del período).
    pub interest_collected: Money,
    /// Resumen breve (aplicación o trazabilidad).
    pub detail: String,
}

/// Datos del informe de actividad financiera.
#[derive(Debug, Clone)]
pub struct ActivityDocument {
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub from: Option<NaiveDate>,
    pub to: Option<NaiveDate>,
    pub entries: Vec<ActivityEntry>,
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
struct TypeTotalVm {
    label: String,
    tone: &'static str,
    count: String,
    effect: &'static str,
    amount: String,
}

#[derive(Serialize)]
struct EntryVm {
    date: String,
    type_label: String,
    tone: &'static str,
    reference: String,
    client: String,
    inflow: String,
    outflow: String,
    detail: String,
}

#[derive(Serialize)]
struct ActivityView {
    doc_title: String,
    reference: String,
    generated_at: String,
    period_badge: String,
    period_label: String,
    cutoff_long: String,
    count_fmt: String,
    net_flow_fmt: String,
    kpis: Vec<KpiItem>,
    type_totals: Vec<TypeTotalVm>,
    cash_ops_count: String,
    detail_note: String,
    entries: Vec<EntryVm>,
    total_inflow_fmt: String,
    total_outflow_fmt: String,
}

/// Genera el PDF del informe de actividad económica y movimientos.
pub fn render_activity(document: &ActivityDocument) -> Result<Vec<u8>, crate::AppError> {
    let mut total_inflow = Money::ZERO;
    let mut total_outflow = Money::ZERO;
    let mut total_interest = Money::ZERO;

    let mut disb_count = 0usize;
    let mut disb_sum = Money::ZERO;
    let mut pay_count = 0usize;
    let mut pay_sum = Money::ZERO;
    let mut ref_count = 0usize;
    let mut cons_count = 0usize;

    for e in &document.entries {
        total_inflow += e.inflow;
        total_outflow += e.outflow;
        total_interest += e.interest_collected;
        match e.kind {
            ActivityKind::Disbursement => {
                disb_count += 1;
                disb_sum += e.outflow;
            }
            ActivityKind::Payment => {
                pay_count += 1;
                pay_sum += e.inflow;
            }
            ActivityKind::Refinancing => ref_count += 1,
            ActivityKind::Consolidation => cons_count += 1,
        }
    }

    let net_flow = total_inflow - total_outflow;

    let period_label = match (document.from, document.to) {
        (Some(f), Some(t)) => format!("{} al {}", format::date_short(f), format::date_short(t)),
        (Some(f), None) => format!("Desde {}", format::date_short(f)),
        (None, Some(t)) => format!("Hasta {}", format::date_short(t)),
        (None, None) => "Histórico completo".into(),
    };
    let period_badge = match (document.from, document.to) {
        (Some(_), _) | (_, Some(_)) => "PERÍODO FILTRADO".into(),
        (None, None) => "HISTÓRICO COMPLETO".into(),
    };

    let kpis = vec![
        KpiItem {
            label: "Flujo neto de caja".into(),
            value: format::signed(net_flow),
            hint: Some("Entradas − salidas".into()),
            tone: if net_flow.value().is_sign_negative() {
                "danger"
            } else {
                "success"
            },
            featured: true,
        },
        KpiItem {
            label: "Entradas (abonos)".into(),
            value: format::money(total_inflow),
            hint: Some(format!("{pay_count} abono(s)")),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Salidas (desembolsos)".into(),
            value: format::money(total_outflow),
            hint: Some(format!("{disb_count} préstamo(s)")),
            tone: "danger",
            featured: false,
        },
        KpiItem {
            label: "Intereses cobrados".into(),
            value: format::money(total_interest),
            hint: Some("Ingreso bruto del período".into()),
            tone: "brand",
            featured: false,
        },
    ];

    let mut type_totals = vec![
        TypeTotalVm {
            label: "Abonos recibidos".into(),
            tone: "success",
            count: pay_count.to_string(),
            effect: "Entrada de efectivo (+)",
            amount: format::money(pay_sum),
        },
        TypeTotalVm {
            label: "Desembolsos de préstamos".into(),
            tone: "danger",
            count: disb_count.to_string(),
            effect: "Salida de efectivo (−)",
            amount: format::money(disb_sum),
        },
    ];
    if ref_count > 0 {
        type_totals.push(TypeTotalVm {
            label: "Refinanciamientos".into(),
            tone: "warning",
            count: ref_count.to_string(),
            effect: "Reestructuración (sin duplicar caja)",
            amount: "Informativo".into(),
        });
    }
    if cons_count > 0 {
        type_totals.push(TypeTotalVm {
            label: "Consolidaciones".into(),
            tone: "info",
            count: cons_count.to_string(),
            effect: "Reestructuración (sin duplicar caja)",
            amount: "Informativo".into(),
        });
    }

    let entries: Vec<EntryVm> = document
        .entries
        .iter()
        .map(|e| EntryVm {
            date: format::date_short(e.date),
            type_label: e.kind.label().into(),
            tone: e.kind.tone(),
            reference: e.reference.clone(),
            client: e.client.clone(),
            inflow: if e.inflow.is_positive() {
                format::money(e.inflow)
            } else {
                String::new()
            },
            outflow: if e.outflow.is_positive() {
                format::money(e.outflow)
            } else {
                String::new()
            },
            detail: e.detail.clone(),
        })
        .collect();

    let view = ActivityView {
        doc_title: "Informe de actividad financiera y movimientos".into(),
        reference: format!(
            "Actividad financiera · Corte {}",
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        period_badge,
        period_label,
        cutoff_long: format::date_long(document.cutoff),
        count_fmt: document.entries.len().to_string(),
        net_flow_fmt: format::signed(net_flow),
        kpis,
        type_totals,
        cash_ops_count: (pay_count + disb_count).to_string(),
        detail_note: format!("{} movimiento(s) cronológicos", entries.len()),
        entries,
        total_inflow_fmt: format::money(total_inflow),
        total_outflow_fmt: format::money(total_outflow),
    };

    engine::render_template("/activity.typ", &view, document.cutoff)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::text_of;

    #[test]
    fn activity_report_renders_net_flow_without_double_counting() {
        let doc = ActivityDocument {
            cutoff: NaiveDate::from_ymd_opt(2026, 12, 12).unwrap(),
            generated_at: "2026-12-12 10:00".into(),
            from: NaiveDate::from_ymd_opt(2026, 1, 1),
            to: NaiveDate::from_ymd_opt(2026, 12, 12),
            entries: vec![
                ActivityEntry {
                    date: NaiveDate::from_ymd_opt(2026, 1, 10).unwrap(),
                    kind: ActivityKind::Disbursement,
                    reference: "P-#1".into(),
                    client: "Ana Pérez".into(),
                    inflow: Money::ZERO,
                    outflow: Money::parse("1000000").unwrap(),
                    interest_collected: Money::ZERO,
                    detail: "Desembolso inicial".into(),
                },
                ActivityEntry {
                    date: NaiveDate::from_ymd_opt(2026, 2, 10).unwrap(),
                    kind: ActivityKind::Payment,
                    reference: "AB-#1".into(),
                    client: "Ana Pérez".into(),
                    inflow: Money::parse("300000").unwrap(),
                    outflow: Money::ZERO,
                    interest_collected: Money::parse("30000").unwrap(),
                    detail: "Cap. $270k · Int. $30k".into(),
                },
            ],
        };
        let pdf = render_activity(&doc).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("-$700.000,00"), "flujo neto esperado: {text}");
        assert!(text.contains("Ana Pérez"));
        assert!(text.contains("Desembolso"));

        // Cubre filtros parciales (desde / hasta / histórico) y tipos de reestructuración.
        let cutoff = NaiveDate::from_ymd_opt(2026, 12, 12).unwrap();
        for (from, to, expected_label) in [
            (
                NaiveDate::from_ymd_opt(2026, 1, 1),
                None,
                "Desde 01/01/2026",
            ),
            (
                None,
                NaiveDate::from_ymd_opt(2026, 12, 12),
                "Hasta 12/12/2026",
            ),
            (None, None, "Histórico completo"),
        ] {
            let full = ActivityDocument {
                cutoff,
                generated_at: "2026-12-12 10:00".into(),
                from,
                to,
                entries: vec![
                    ActivityEntry {
                        date: NaiveDate::from_ymd_opt(2026, 3, 1).unwrap(),
                        kind: ActivityKind::Refinancing,
                        reference: "REF-#1".into(),
                        client: "Ana Pérez".into(),
                        inflow: Money::ZERO,
                        outflow: Money::parse("50000").unwrap(),
                        interest_collected: Money::ZERO,
                        detail: "#1 → #2".into(),
                    },
                    ActivityEntry {
                        date: NaiveDate::from_ymd_opt(2026, 4, 1).unwrap(),
                        kind: ActivityKind::Consolidation,
                        reference: "CONS-#1".into(),
                        client: "Ana Pérez".into(),
                        inflow: Money::ZERO,
                        outflow: Money::ZERO,
                        interest_collected: Money::ZERO,
                        detail: "2 obl. → #3".into(),
                    },
                    ActivityEntry {
                        date: NaiveDate::from_ymd_opt(2026, 5, 1).unwrap(),
                        kind: ActivityKind::Payment,
                        reference: "AB-#2".into(),
                        client: "Ana Pérez".into(),
                        inflow: Money::parse("100000").unwrap(),
                        outflow: Money::ZERO,
                        interest_collected: Money::parse("10000").unwrap(),
                        detail: "Abono".into(),
                    },
                ],
            };
            let bytes = render_activity(&full).unwrap();
            let rendered = text_of(&bytes);
            assert!(rendered.contains(expected_label), "{rendered}");
            assert!(rendered.contains("Refinanciamiento"), "{rendered}");
            assert!(rendered.contains("Consolidación"), "{rendered}");
        }
    }
}
