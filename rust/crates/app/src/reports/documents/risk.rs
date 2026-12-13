//! Informe administrativo de riesgo crediticio de cartera.

use chrono::NaiveDate;
use loan_domain::money::Money;
use serde::Serialize;

use crate::reports::{engine, format};

/// Préstamo evaluado por el motor de riesgo.
#[derive(Debug, Clone)]
pub struct RiskLoanItem {
    pub loan_id: i64,
    pub client: String,
    pub level: String,
    pub score: i32,
    pub default_probability: f64,
    pub days_overdue: u32,
    pub pending: Money,
    pub reason: String,
}

/// Datos del informe de riesgo crediticio.
#[derive(Debug, Clone)]
pub struct RiskDocument {
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub low_count: i64,
    pub medium_count: i64,
    pub high_count: i64,
    pub items: Vec<RiskLoanItem>,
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
struct ShareSeg {
    label: String,
    pct: f64,
    #[serde(rename = "pct-label")]
    pct_label: String,
    amount: String,
    color: &'static str,
}

#[derive(Serialize)]
struct RowVm {
    client: String,
    loan_ref: String,
    level: String,
    tone: &'static str,
    score: String,
    probability: String,
    delay: String,
    has_late: bool,
    pending: String,
    reason: String,
}

#[derive(Serialize)]
struct RiskView {
    doc_title: String,
    reference: String,
    generated_at: String,
    overall_tone: &'static str,
    cutoff_long: String,
    total_count_fmt: String,
    high_balance_fmt: String,
    total_balance_fmt: String,
    kpis: Vec<KpiItem>,
    segments: Vec<ShareSeg>,
    rows: Vec<RowVm>,
}

/// Genera el informe PDF de riesgo crediticio.
pub fn render_risk(document: &RiskDocument) -> Result<Vec<u8>, crate::AppError> {
    let mut low_bal = Money::ZERO;
    let mut med_bal = Money::ZERO;
    let mut high_bal = Money::ZERO;
    let mut total_bal = Money::ZERO;

    for item in &document.items {
        total_bal += item.pending;
        match item.level.to_uppercase().as_str() {
            "ALTO" => high_bal += item.pending,
            "MEDIO" => med_bal += item.pending,
            _ => low_bal += item.pending,
        }
    }

    let total_count = document.low_count + document.medium_count + document.high_count;
    let pcts = format::normalized_percentages(&[
        document.low_count as f64,
        document.medium_count as f64,
        document.high_count as f64,
    ]);

    let overall_tone = if document.high_count > 0 {
        "danger"
    } else if document.medium_count > 0 {
        "warning"
    } else {
        "success"
    };

    let kpis = vec![
        KpiItem {
            label: "Exposición riesgo alto".into(),
            value: format::money(high_bal),
            hint: Some(format!("{} obligación(es)", document.high_count)),
            tone: if document.high_count > 0 {
                "danger"
            } else {
                "success"
            },
            featured: true,
        },
        KpiItem {
            label: "Riesgo medio".into(),
            value: format::money(med_bal),
            hint: Some(format!("{} obligación(es)", document.medium_count)),
            tone: "warning",
            featured: false,
        },
        KpiItem {
            label: "Riesgo bajo".into(),
            value: format::money(low_bal),
            hint: Some(format!("{} obligación(es)", document.low_count)),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Saldo total evaluado".into(),
            value: format::money(total_bal),
            hint: Some(format!("{total_count} obligación(es)")),
            tone: "brand",
            featured: false,
        },
    ];

    let segments = vec![
        ShareSeg {
            label: "Riesgo bajo".into(),
            pct: pcts[0],
            pct_label: format::percent_1dp(pcts[0]),
            amount: format!("{} ({} obl.)", format::money(low_bal), document.low_count),
            color: "success",
        },
        ShareSeg {
            label: "Riesgo medio".into(),
            pct: pcts[1],
            pct_label: format::percent_1dp(pcts[1]),
            amount: format!(
                "{} ({} obl.)",
                format::money(med_bal),
                document.medium_count
            ),
            color: "warning",
        },
        ShareSeg {
            label: "Riesgo alto".into(),
            pct: pcts[2],
            pct_label: format::percent_1dp(pcts[2]),
            amount: format!("{} ({} obl.)", format::money(high_bal), document.high_count),
            color: "danger",
        },
    ];

    let mut sorted_items: Vec<&RiskLoanItem> = document.items.iter().collect();
    sorted_items.sort_by(|a, b| {
        let rank = |lvl: &str| match lvl.to_uppercase().as_str() {
            "ALTO" => 0u8,
            "MEDIO" => 1u8,
            _ => 2u8,
        };
        rank(&a.level)
            .cmp(&rank(&b.level))
            .then_with(|| b.days_overdue.cmp(&a.days_overdue))
            .then_with(|| b.pending.cmp(&a.pending))
            .then_with(|| a.loan_id.cmp(&b.loan_id))
    });

    let rows: Vec<RowVm> = sorted_items
        .into_iter()
        .map(|item| {
            let lvl = item.level.to_uppercase();
            let tone = match lvl.as_str() {
                "ALTO" => "danger",
                "MEDIO" => "warning",
                _ => "success",
            };
            RowVm {
                client: item.client.clone(),
                loan_ref: format!("#{}", item.loan_id),
                level: lvl,
                tone,
                score: item.score.to_string(),
                probability: format::percent_1dp(item.default_probability),
                delay: if item.days_overdue > 0 {
                    format!("{} d", item.days_overdue)
                } else {
                    "Al día".into()
                },
                has_late: item.days_overdue > 0,
                pending: format::money(item.pending),
                reason: item.reason.clone(),
            }
        })
        .collect();

    let view = RiskView {
        doc_title: "Informe de riesgo crediticio".into(),
        reference: format!(
            "Informe de riesgo · Corte {}",
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        overall_tone,
        cutoff_long: format::date_long(document.cutoff),
        total_count_fmt: total_count.to_string(),
        high_balance_fmt: format::money(high_bal),
        total_balance_fmt: format::money(total_bal),
        kpis,
        segments,
        rows,
    };

    engine::render_template("/risk.typ", &view, document.cutoff)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::text_of;

    #[test]
    fn renders_risk_report() {
        let doc = RiskDocument {
            cutoff: NaiveDate::from_ymd_opt(2026, 12, 12).unwrap(),
            generated_at: "2026-12-12 10:00".into(),
            low_count: 1,
            medium_count: 1,
            high_count: 1,
            items: vec![RiskLoanItem {
                loan_id: 3,
                client: "Carla Ruiz".into(),
                level: "ALTO".into(),
                score: 210,
                default_probability: 85.0,
                days_overdue: 120,
                pending: Money::parse("4869333.33").unwrap(),
                reason: "Mora prolongada superior a 90 días".into(),
            }],
        };
        let pdf = render_risk(&doc).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("Carla Ruiz"));
        assert!(text.contains("ALTO"));
        assert!(text.contains("CONFIDENCIAL"));
    }
}
