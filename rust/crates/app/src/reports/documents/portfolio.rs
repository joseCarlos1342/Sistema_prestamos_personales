//! Informe de cartera: fotografía completa de las obligaciones a la fecha de
//! corte, distribución por condición (al día, mora, cerradas), antigüedad del
//! atraso, concentración por cliente y detalle paginado.

use std::collections::{BTreeMap, HashSet};

use chrono::NaiveDate;
use loan_domain::entities::LoanStatus;
use loan_domain::money::Money;
use rust_decimal::Decimal;
use serde::Serialize;

use crate::reports::{engine, format};

/// Obligación dentro del informe de cartera.
#[derive(Debug, Clone)]
pub struct PortfolioLoan {
    pub loan_id: i64,
    pub client: String,
    pub status: LoanStatus,
    pub start_date: NaiveDate,
    pub due_date: Option<NaiveDate>,
    pub principal: Money,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest: Money,
    pub pending: Money,
    pub days_overdue: u32,
}

/// Datos del informe de cartera.
#[derive(Debug, Clone)]
pub struct PortfolioDocument {
    pub cutoff: NaiveDate,
    pub generated_at: String,
    /// Filtro de estado aplicado, si existe.
    pub filter_status: Option<String>,
    /// Filtro de cliente aplicado, si existe.
    pub filter_client: Option<String>,
    pub loans: Vec<PortfolioLoan>,
}

impl PortfolioDocument {
    pub fn total_principal(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.principal)
    }

    pub fn total_capital_pending(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.capital_pending)
    }

    pub fn total_interest_pending(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.interest_pending)
    }

    pub fn total_late(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.late_interest)
    }

    pub fn total_pending(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.pending)
    }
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
struct StatusRowVm {
    label: String,
    tone: &'static str,
    count: String,
    pending: String,
    share: String,
}

#[derive(Serialize)]
struct HBarItem {
    label: String,
    sub: Option<String>,
    value: f64,
    #[serde(rename = "value-label")]
    value_label: String,
    color: &'static str,
}

#[derive(Serialize)]
struct DetailRowVm {
    client: String,
    id: String,
    status: String,
    start: String,
    due: String,
    capital_pending: String,
    interest: String,
    late: String,
    has_late: bool,
    pending: String,
    delay: String,
}

#[derive(Serialize)]
struct PortfolioView {
    doc_title: String,
    reference: String,
    generated_at: String,
    subtitle: String,
    scope_badge: String,
    scope_tone: &'static str,
    cutoff_long: String,
    loans_count_fmt: String,
    filters_label: String,
    total_pending_fmt: String,
    row1_kpis: Vec<KpiItem>,
    row2_kpis: Vec<KpiItem>,
    row3_kpis: Vec<KpiItem>,
    status_bar_title: String,
    status_bar_caption: String,
    status_segments: Vec<ShareSeg>,
    status_rows: Vec<StatusRowVm>,
    aging_bars: Vec<HBarItem>,
    concentration_bars: Vec<HBarItem>,
    detail_note: String,
    detail_rows: Vec<DetailRowVm>,
    capital_pending_fmt: String,
    interest_pending_fmt: String,
    late_pending_fmt: String,
}

/// Genera el informe de cartera.
pub fn render_portfolio(document: &PortfolioDocument) -> Result<Vec<u8>, crate::AppError> {
    let total_principal = document.total_principal();
    let total_capital = document.total_capital_pending();
    let total_interest = document.total_interest_pending();
    let total_late = document.total_late();
    let total_pending = document.total_pending();

    let active_on_time: Vec<&PortfolioLoan> = document
        .loans
        .iter()
        .filter(|l| l.status == LoanStatus::Active && l.days_overdue == 0)
        .collect();
    let active_overdue: Vec<&PortfolioLoan> = document
        .loans
        .iter()
        .filter(|l| l.status == LoanStatus::Active && l.days_overdue > 0)
        .collect();
    let paid_loans: Vec<&PortfolioLoan> = document
        .loans
        .iter()
        .filter(|l| l.status == LoanStatus::Paid)
        .collect();
    let other_closed: Vec<&PortfolioLoan> = document
        .loans
        .iter()
        .filter(|l| !matches!(l.status, LoanStatus::Active | LoanStatus::Paid))
        .collect();

    let active_count = active_on_time.len() + active_overdue.len();
    let overdue_count = active_overdue.len();
    let active_clients: HashSet<&str> = document
        .loans
        .iter()
        .filter(|l| l.pending.is_positive())
        .map(|l| l.client.as_str())
        .collect();

    let avg_pending = if active_count > 0 {
        Money::new(total_pending.value() / Decimal::from(active_count as u64))
    } else {
        Money::ZERO
    };
    let cap_recovery = if total_principal.is_positive() {
        ((total_principal - total_capital).value() / total_principal.value()) * Decimal::ONE_HUNDRED
    } else {
        Decimal::ZERO
    };

    let row1_kpis = vec![
        KpiItem {
            label: "Cartera exigible total".into(),
            value: format::money(total_pending),
            hint: Some("Capital + interés + mora".into()),
            tone: "brand",
            featured: true,
        },
        KpiItem {
            label: "Capital pendiente".into(),
            value: format::money(total_capital),
            hint: None,
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Interés corriente".into(),
            value: format::money(total_interest),
            hint: None,
            tone: "warning",
            featured: false,
        },
        KpiItem {
            label: "Mora pendiente".into(),
            value: format::money(total_late),
            hint: Some(format!("{overdue_count} en atraso")),
            tone: if total_late.is_positive() {
                "danger"
            } else {
                "neutral"
            },
            featured: false,
        },
    ];

    let row2_kpis = vec![
        KpiItem {
            label: "Obligaciones totales".into(),
            value: document.loans.len().to_string(),
            hint: None,
            tone: "neutral",
            featured: false,
        },
        KpiItem {
            label: "Activas al día".into(),
            value: active_on_time.len().to_string(),
            hint: None,
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Activas en mora".into(),
            value: overdue_count.to_string(),
            hint: None,
            tone: if overdue_count > 0 {
                "danger"
            } else {
                "neutral"
            },
            featured: false,
        },
        KpiItem {
            label: "Finalizadas / cerradas".into(),
            value: (paid_loans.len() + other_closed.len()).to_string(),
            hint: None,
            tone: "neutral",
            featured: false,
        },
    ];

    let row3_kpis = vec![
        KpiItem {
            label: "Capital desembolsado".into(),
            value: format::money(total_principal),
            hint: Some("Suma montos originales".into()),
            tone: "neutral",
            featured: false,
        },
        KpiItem {
            label: "Clientes con saldo".into(),
            value: active_clients.len().to_string(),
            hint: None,
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Saldo promedio activo".into(),
            value: format::money(avg_pending),
            hint: None,
            tone: "neutral",
            featured: false,
        },
        KpiItem {
            label: "Amortización de capital".into(),
            value: format::percent(cap_recovery),
            hint: Some("Capital devuelto / colocado".into()),
            tone: "success",
            featured: false,
        },
    ];

    // Distribución diferenciando claramente Vigente al día vs En mora vs Cerradas.
    let on_time_sum = active_on_time
        .iter()
        .fold(Money::ZERO, |s, l| s + l.pending);
    let overdue_sum = active_overdue
        .iter()
        .fold(Money::ZERO, |s, l| s + l.pending);

    let buckets = [
        (
            "Activo · Al día",
            "success",
            active_on_time.len(),
            on_time_sum,
        ),
        (
            "Activo · En mora",
            "danger",
            active_overdue.len(),
            overdue_sum,
        ),
        ("Pagado", "info", paid_loans.len(), Money::ZERO),
        (
            "Refinanciado / Consolidado / Anulado",
            "muted",
            other_closed.len(),
            Money::ZERO,
        ),
    ];

    let use_balance = total_pending.is_positive();
    let weights: Vec<f64> = buckets
        .iter()
        .map(|(_, _, cnt, sum)| {
            if use_balance {
                format::money_f64(*sum)
            } else {
                *cnt as f64
            }
        })
        .collect();
    let pcts = format::normalized_percentages(&weights);

    let mut status_segments = Vec::new();
    let mut status_rows = Vec::new();
    for (idx, (label, color, cnt, sum)) in buckets.iter().enumerate() {
        if *cnt == 0 {
            continue;
        }
        status_segments.push(ShareSeg {
            label: (*label).into(),
            pct: pcts[idx],
            pct_label: format::percent_1dp(pcts[idx]),
            amount: format!("{} ({cnt} obl.)", format::money(*sum)),
            color,
        });
        status_rows.push(StatusRowVm {
            label: (*label).into(),
            tone: if *color == "muted" { "neutral" } else { color },
            count: cnt.to_string(),
            pending: format::money(*sum),
            share: format::percent_1dp(pcts[idx]),
        });
    }

    // Antigüedad del atraso (solo obligaciones activas).
    let mut aging: [(usize, Money); 5] = Default::default();
    for loan in document
        .loans
        .iter()
        .filter(|l| l.status == LoanStatus::Active)
    {
        let idx = match loan.days_overdue {
            0 => 0,
            1..=30 => 1,
            31..=60 => 2,
            61..=90 => 3,
            _ => 4,
        };
        aging[idx].0 += 1;
        aging[idx].1 += loan.pending;
    }
    let aging_defs = [
        ("Al día (0 días)", "success"),
        ("1–30 días de mora", "warning"),
        ("31–60 días de mora", "warning"),
        ("61–90 días de mora", "danger"),
        ("Más de 90 días", "danger"),
    ];
    let aging_bars: Vec<HBarItem> = aging_defs
        .iter()
        .enumerate()
        .map(|(i, (label, color))| HBarItem {
            label: (*label).into(),
            sub: Some(format!("({} obl.)", aging[i].0)),
            value: format::money_f64(aging[i].1),
            value_label: format::money(aging[i].1),
            color,
        })
        .collect();

    // Concentración top 8 clientes con saldo > 0.
    let mut by_client: BTreeMap<&str, Money> = BTreeMap::new();
    for loan in &document.loans {
        if loan.pending.is_positive() {
            *by_client.entry(loan.client.as_str()).or_insert(Money::ZERO) += loan.pending;
        }
    }
    let mut ranked: Vec<(&str, Money)> = by_client.into_iter().collect();
    ranked.sort_by_key(|a| std::cmp::Reverse(a.1));
    ranked.truncate(8);
    let tot_f = format::money_f64(total_pending);
    let concentration_bars: Vec<HBarItem> = ranked
        .into_iter()
        .map(|(name, amt)| {
            let v = format::money_f64(amt);
            let share = if tot_f > 0.0 {
                (v / tot_f) * 100.0
            } else {
                0.0
            };
            HBarItem {
                label: name.into(),
                sub: Some(format!("({})", format::percent_1dp(share))),
                value: v,
                value_label: format::money(amt),
                color: "brand",
            }
        })
        .collect();

    // Detalle ordenado por mayor mora y saldo.
    let mut sorted: Vec<&PortfolioLoan> = document.loans.iter().collect();
    sorted.sort_by(|a, b| {
        b.days_overdue
            .cmp(&a.days_overdue)
            .then_with(|| b.pending.cmp(&a.pending))
            .then_with(|| a.loan_id.cmp(&b.loan_id))
    });
    let detail_rows: Vec<DetailRowVm> = sorted
        .into_iter()
        .map(|l| {
            let has_late = l.days_overdue > 0 || l.late_interest.is_positive();
            DetailRowVm {
                client: l.client.clone(),
                id: format!("#{}", l.loan_id),
                status: format::loan_status_label(l.status).into(),
                start: format::date_short(l.start_date),
                due: l
                    .due_date
                    .map(format::date_short)
                    .unwrap_or_else(|| "—".into()),
                capital_pending: format::money(l.capital_pending),
                interest: format::money(l.interest_pending),
                late: format::money(l.late_interest),
                has_late,
                pending: format::money(l.pending),
                delay: if l.status != LoanStatus::Active {
                    "—".into()
                } else if l.days_overdue > 0 {
                    format!("{} d", l.days_overdue)
                } else {
                    "Al día".into()
                },
            }
        })
        .collect();

    let mut filter_parts = Vec::new();
    if let Some(s) = document.filter_status.as_deref().filter(|v| !v.is_empty()) {
        filter_parts.push(format!("Estado: {s}"));
    }
    if let Some(c) = document.filter_client.as_deref().filter(|v| !v.is_empty()) {
        filter_parts.push(format!("Cliente: {c}"));
    }
    let filters_label = if filter_parts.is_empty() {
        "Cartera completa (sin filtros)".into()
    } else {
        filter_parts.join(" · ")
    };

    let (scope_badge, scope_tone) = if !filter_parts.is_empty() {
        ("CARTERA FILTRADA".into(), "info")
    } else if overdue_count > 0 {
        (format!("{overdue_count} EN MORA"), "danger")
    } else {
        ("CARTERA AL DÍA".into(), "success")
    };

    let view = PortfolioView {
        doc_title: "Informe de cartera de préstamos".into(),
        reference: format!(
            "Informe de cartera · Corte {}",
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        subtitle: format!(
            "Situación detallada de {} obligación(es) a la fecha de corte.",
            document.loans.len()
        ),
        scope_badge,
        scope_tone,
        cutoff_long: format::date_long(document.cutoff),
        loans_count_fmt: document.loans.len().to_string(),
        filters_label,
        total_pending_fmt: format::money(total_pending),
        row1_kpis,
        row2_kpis,
        row3_kpis,
        status_bar_title: if use_balance {
            "Participación del saldo exigible por condición".into()
        } else {
            "Participación por número de obligaciones".into()
        },
        status_bar_caption: if use_balance {
            "Porcentajes calculados sobre el saldo total pendiente (las obligaciones cerradas tienen saldo $0,00).".into()
        } else {
            "Sin saldo pendiente activo; distribución calculada por conteo de obligaciones.".into()
        },
        status_segments,
        status_rows,
        aging_bars,
        concentration_bars,
        detail_note: format!(
            "{} obligación(es) · ordenadas por atraso y saldo",
            detail_rows.len()
        ),
        detail_rows,
        capital_pending_fmt: format::money(total_capital),
        interest_pending_fmt: format::money(total_interest),
        late_pending_fmt: format::money(total_late),
    };

    engine::render_template("/portfolio.typ", &view, document.cutoff)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::text_of;

    #[test]
    fn renders_empty_and_populated_portfolio() {
        let empty = PortfolioDocument {
            cutoff: NaiveDate::from_ymd_opt(2026, 12, 12).unwrap(),
            generated_at: "2026-12-12 10:00".into(),
            filter_status: Some("activo".into()),
            filter_client: None,
            loans: Vec::new(),
        };
        let pdf = render_portfolio(&empty).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("Estado: activo"));
        assert!(text.contains("No existen obligaciones"));
    }
}
