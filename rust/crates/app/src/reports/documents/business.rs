//! Informes administrativos del negocio: ejecutivo del dashboard e informe
//! económico integral.
//!
//! Separación financiera estricta:
//! - El capital recuperado devuelve dinero prestado, NO es ingreso.
//! - Los intereses cobrados son ingresos brutos por intereses.
//! - Los intereses pendientes y la mora son valores devengados, no cobrados.
//! - La cartera pendiente no es efectivo disponible.
//! - El flujo de caja proyectado no equivale a utilidad neta.

use chrono::NaiveDate;
use loan_domain::money::Money;
use rust_decimal::Decimal;
use serde::Serialize;

use crate::reports::{engine, format};

/// Vencimiento próximo o vencido para el resumen ejecutivo.
#[derive(Debug, Clone)]
pub struct UpcomingDue {
    pub loan_id: i64,
    pub client: String,
    pub due_date: NaiveDate,
    /// Días hasta el vencimiento (negativo si ya venció).
    pub days: i64,
    pub pending: Money,
}

/// Abono reciente.
#[derive(Debug, Clone)]
pub struct RecentPayment {
    pub payment_id: i64,
    pub loan_id: i64,
    pub client: String,
    pub date: NaiveDate,
    pub amount: Money,
    pub interest: Money,
}

/// Resumen de liquidez del flujo de caja.
#[derive(Debug, Clone)]
pub struct LiquidityInfo {
    pub initial_balance: Money,
    pub projected_final: Money,
    pub minimum_balance: Money,
    pub total_income: Money,
    pub total_expenses: Money,
    pub health: String,
    pub days: i64,
}

/// Ganancias cobradas en un mes.
#[derive(Debug, Clone)]
pub struct MonthEarning {
    pub month: String,
    pub interest: Money,
    pub late_interest: Money,
    pub extras: Money,
    pub total: Money,
}

/// Semana proyectada del flujo de caja.
#[derive(Debug, Clone)]
pub struct WeekFlow {
    pub start: NaiveDate,
    pub income: Money,
    pub expenses: Money,
    pub balance: Money,
}

/// Datos del informe ejecutivo del dashboard.
#[derive(Debug, Clone)]
pub struct ExecutiveDocument {
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub active_portfolio: Money,
    pub total_pending: Money,
    pub interest_pending: Money,
    pub late_pending: Money,
    pub recovered_total: Money,
    pub recovered_capital: Money,
    pub interest_collected: Money,
    pub total_investment: Money,
    pub active_loans: i64,
    pub paid_loans: i64,
    pub overdue_loans: i64,
    pub active_clients: i64,
    pub recovery_rate_percent: Decimal,
    pub upcoming: Vec<UpcomingDue>,
    pub recent: Vec<RecentPayment>,
    pub monthly_interest: Vec<MonthEarning>,
    pub liquidity: Option<LiquidityInfo>,
}

/// Datos del informe económico integral del negocio.
#[derive(Debug, Clone)]
pub struct EconomicDocument {
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub total_investment: Money,
    pub recovered_total: Money,
    pub recovered_capital: Money,
    pub interest_collected: Money,
    pub active_portfolio: Money,
    pub interest_pending: Money,
    pub late_pending: Money,
    pub total_pending: Money,
    pub condoned_capital: Money,
    pub condoned_interest: Money,
    pub recovery_rate_percent: Decimal,
    pub payments_count: i64,
    pub monthly: Vec<MonthEarning>,
    pub liquidity: Option<LiquidityInfo>,
    pub weekly: Vec<WeekFlow>,
    pub top_clients: Vec<(String, Money)>,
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
struct UpcomingVm {
    client: String,
    loan_ref: String,
    due_date: String,
    days_label: String,
    is_overdue: bool,
    pending: String,
}

#[derive(Serialize)]
struct RecentVm {
    date: String,
    client: String,
    payment_ref: String,
    loan_ref: String,
    amount: String,
    interest: String,
}

#[derive(Serialize)]
struct VBarItem {
    label: String,
    value: f64,
    #[serde(rename = "short-label")]
    short_label: String,
    color: &'static str,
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
struct ExecutiveView {
    doc_title: String,
    reference: String,
    generated_at: String,
    cutoff_long: String,
    health_badge: String,
    health_tone: &'static str,
    active_loans_fmt: String,
    overdue_loans_fmt: String,
    active_clients_fmt: String,
    row1_kpis: Vec<KpiItem>,
    row2_kpis: Vec<KpiItem>,
    row3_kpis: Vec<KpiItem>,
    composition: Vec<ShareSeg>,
    alerts: Vec<String>,
    upcoming_note: String,
    upcoming: Vec<UpcomingVm>,
    recent_note: String,
    recent: Vec<RecentVm>,
    monthly_bars: Vec<VBarItem>,
    monthly_max_label: String,
    monthly_mid_label: String,
    has_liquidity: bool,
    liq_horizon: String,
    liq_row1: Vec<KpiItem>,
    liq_row2: Vec<KpiItem>,
}

#[derive(Serialize)]
struct NatureRow {
    concept: String,
    nature: String,
    value: String,
    tone: &'static str,
}

#[derive(Serialize)]
struct MonthRowVm {
    month: String,
    interest: String,
    late: String,
    has_late: bool,
    extras: String,
    total: String,
}

#[derive(Serialize)]
struct EconomicView {
    doc_title: String,
    reference: String,
    generated_at: String,
    cutoff_long: String,
    health_badge: String,
    health_tone: &'static str,
    payments_count_fmt: String,
    recovery_rate_fmt: String,
    liquidity_horizon: String,
    row1_kpis: Vec<KpiItem>,
    row2_kpis: Vec<KpiItem>,
    row3_kpis: Vec<KpiItem>,
    nature_rows: Vec<NatureRow>,
    recovered_total_fmt: String,
    monthly_note: String,
    monthly_rows: Vec<MonthRowVm>,
    monthly_interest_sum: String,
    monthly_late_sum: String,
    monthly_extras_sum: String,
    monthly_total_sum: String,
    monthly_bars: Vec<VBarItem>,
    monthly_max_label: String,
    monthly_mid_label: String,
    has_liquidity: bool,
    liq_row1: Vec<KpiItem>,
    liq_row2: Vec<KpiItem>,
    weekly_bars: Vec<VBarItem>,
    weekly_max_label: String,
    weekly_mid_label: String,
    top_clients_note: String,
    top_clients: Vec<(String, String)>,
    top_client_bars: Vec<HBarItem>,
}

fn liquidity_kpis(liq: &LiquidityInfo) -> (Vec<KpiItem>, Vec<KpiItem>, &'static str) {
    let health_upper = liq.health.to_uppercase();
    let health_tone = match health_upper.as_str() {
        "SALUDABLE" => "success",
        "DEFICIT" | "DÉFICIT" => "danger",
        _ => "warning",
    };
    let net_flow = liq.total_income - liq.total_expenses;
    let row1 = vec![
        KpiItem {
            label: "Saldo actual caja".into(),
            value: format::money(liq.initial_balance),
            hint: None,
            tone: if liq.initial_balance.value().is_sign_negative() {
                "danger"
            } else {
                "neutral"
            },
            featured: false,
        },
        KpiItem {
            label: "Proyectado al cierre".into(),
            value: format::money(liq.projected_final),
            hint: Some(format!("A {} días", liq.days)),
            tone: if liq.projected_final.value().is_sign_negative() {
                "danger"
            } else {
                "brand"
            },
            featured: false,
        },
        KpiItem {
            label: "Saldo mínimo".into(),
            value: format::money(liq.minimum_balance),
            hint: None,
            tone: if liq.minimum_balance.value().is_sign_negative() {
                "danger"
            } else {
                "neutral"
            },
            featured: false,
        },
        KpiItem {
            label: "Estado liquidez".into(),
            value: health_upper,
            hint: Some(format!("Horizonte {} días", liq.days)),
            tone: health_tone,
            featured: false,
        },
    ];
    let row2 = vec![
        KpiItem {
            label: "Ingresos proyectados".into(),
            value: format::money(liq.total_income),
            hint: Some("Cobros esperados".into()),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Egresos proyectados".into(),
            value: format::money(liq.total_expenses),
            hint: None,
            tone: "warning",
            featured: false,
        },
        KpiItem {
            label: "Flujo neto proyectado".into(),
            value: format::signed(net_flow),
            hint: Some("Ingresos − egresos".into()),
            tone: if net_flow.value().is_sign_negative() {
                "danger"
            } else {
                "brand"
            },
            featured: false,
        },
        KpiItem {
            label: "Horizonte".into(),
            value: format!("{} días", liq.days),
            hint: None,
            tone: "neutral",
            featured: false,
        },
    ];
    (row1, row2, health_tone)
}

/// Genera el informe ejecutivo del dashboard.
pub fn render_executive(document: &ExecutiveDocument) -> Result<Vec<u8>, crate::AppError> {
    let (health_badge, health_tone) = if document.overdue_loans > 0 {
        (
            format!("{} PRÉSTAMO(S) EN MORA", document.overdue_loans),
            "danger",
        )
    } else if document.active_loans > 0 {
        ("CARTERA AL DÍA".into(), "success")
    } else {
        ("SIN CARTERA ACTIVA".into(), "neutral")
    };

    let row1_kpis = vec![
        KpiItem {
            label: "Saldo pendiente total".into(),
            value: format::money(document.total_pending),
            hint: Some("Capital + interés + mora".into()),
            tone: "brand",
            featured: true,
        },
        KpiItem {
            label: "Cartera activa (capital)".into(),
            value: format::money(document.active_portfolio),
            hint: Some("Principal por cobrar".into()),
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Interés pendiente".into(),
            value: format::money(document.interest_pending),
            hint: Some("Devengado corriente".into()),
            tone: "warning",
            featured: false,
        },
        KpiItem {
            label: "Mora pendiente".into(),
            value: format::money(document.late_pending),
            hint: Some(format!("{} préstamo(s) vencidos", document.overdue_loans)),
            tone: if document.late_pending.is_positive() {
                "danger"
            } else {
                "neutral"
            },
            featured: false,
        },
    ];

    let row2_kpis = vec![
        KpiItem {
            label: "Total recuperado".into(),
            value: format::money(document.recovered_total),
            hint: Some(format!(
                "Capital: {}",
                format::money(document.recovered_capital)
            )),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Intereses cobrados".into(),
            value: format::money(document.interest_collected),
            hint: Some("Ingreso financiero bruto".into()),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Tasa de recuperación".into(),
            value: format::percent(document.recovery_rate_percent),
            hint: Some("Recuperado / desembolsado".into()),
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Capital desembolsado".into(),
            value: format::money(document.total_investment),
            hint: Some("Histórico vigente".into()),
            tone: "neutral",
            featured: false,
        },
    ];

    let row3_kpis = vec![
        KpiItem {
            label: "Préstamos activos".into(),
            value: document.active_loans.to_string(),
            hint: None,
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Préstamos finalizados".into(),
            value: document.paid_loans.to_string(),
            hint: None,
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Préstamos en atraso".into(),
            value: document.overdue_loans.to_string(),
            hint: None,
            tone: if document.overdue_loans > 0 {
                "danger"
            } else {
                "neutral"
            },
            featured: false,
        },
        KpiItem {
            label: "Clientes activos".into(),
            value: document.active_clients.to_string(),
            hint: None,
            tone: "neutral",
            featured: false,
        },
    ];

    let cap_f = format::money_f64(document.active_portfolio);
    let int_f = format::money_f64(document.interest_pending);
    let late_f = format::money_f64(document.late_pending);
    let pcts = format::normalized_percentages(&[cap_f, int_f, late_f]);
    let composition = vec![
        ShareSeg {
            label: "Capital".into(),
            pct: pcts[0],
            pct_label: format::percent_1dp(pcts[0]),
            amount: format::money(document.active_portfolio),
            color: "brand",
        },
        ShareSeg {
            label: "Interés corriente".into(),
            pct: pcts[1],
            pct_label: format::percent_1dp(pcts[1]),
            amount: format::money(document.interest_pending),
            color: "warning",
        },
        ShareSeg {
            label: "Mora".into(),
            pct: pcts[2],
            pct_label: format::percent_1dp(pcts[2]),
            amount: format::money(document.late_pending),
            color: "danger",
        },
    ];

    let mut alerts = Vec::new();
    if document.overdue_loans > 0 {
        alerts.push(format!(
            "{} préstamo(s) en atraso con {} de mora pendiente",
            document.overdue_loans,
            format::money(document.late_pending)
        ));
    }
    if let Some(liq) = &document.liquidity
        && liq.minimum_balance.value().is_sign_negative()
    {
        alerts.push(format!(
            "Liquidez proyectada en riesgo: saldo mínimo {} en los próximos {} días",
            format::money(liq.minimum_balance),
            liq.days
        ));
    }

    let upcoming: Vec<UpcomingVm> = document
        .upcoming
        .iter()
        .map(|u| {
            let is_overdue = u.days < 0;
            let days_label = if is_overdue {
                format!("{} d vencido", u.days.abs())
            } else if u.days == 0 {
                "Vence hoy".into()
            } else {
                format!("En {} d", u.days)
            };
            UpcomingVm {
                client: u.client.clone(),
                loan_ref: format!("#{}", u.loan_id),
                due_date: format::date_short(u.due_date),
                days_label,
                is_overdue,
                pending: format::money(u.pending),
            }
        })
        .collect();

    let recent: Vec<RecentVm> = document
        .recent
        .iter()
        .map(|r| RecentVm {
            date: format::date_short(r.date),
            client: r.client.clone(),
            payment_ref: format!("#{}", r.payment_id),
            loan_ref: format!("#{}", r.loan_id),
            amount: format::money(r.amount),
            interest: format::money(r.interest),
        })
        .collect();

    let monthly_bars: Vec<VBarItem> = document
        .monthly_interest
        .iter()
        .map(|m| {
            let v = format::money_f64(m.total);
            VBarItem {
                label: format::year_month_label(&m.month),
                value: v,
                short_label: format::compact_money(v),
                color: "success",
            }
        })
        .collect();
    let max_m = monthly_bars.iter().map(|b| b.value).fold(0.0_f64, f64::max);

    let (has_liquidity, liq_horizon, liq_row1, liq_row2) = match &document.liquidity {
        Some(liq) => {
            let (r1, r2, _) = liquidity_kpis(liq);
            (true, format!("Horizonte {} días", liq.days), r1, r2)
        }
        None => (false, String::new(), Vec::new(), Vec::new()),
    };

    let view = ExecutiveView {
        doc_title: "Informe ejecutivo · Estado del negocio".into(),
        reference: format!(
            "Informe ejecutivo · Corte {}",
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        cutoff_long: format::date_long(document.cutoff),
        health_badge,
        health_tone,
        active_loans_fmt: document.active_loans.to_string(),
        overdue_loans_fmt: document.overdue_loans.to_string(),
        active_clients_fmt: document.active_clients.to_string(),
        row1_kpis,
        row2_kpis,
        row3_kpis,
        composition,
        alerts,
        upcoming_note: format!("{} obligación(es) prioritarias", upcoming.len()),
        upcoming,
        recent_note: format!("Últimos {} abono(s)", recent.len()),
        recent,
        monthly_bars,
        monthly_max_label: format::compact_money(max_m),
        monthly_mid_label: format::compact_money(max_m / 2.0),
        has_liquidity,
        liq_horizon,
        liq_row1,
        liq_row2,
    };

    engine::render_template("/executive.typ", &view, document.cutoff)
}

/// Genera el informe económico integral del negocio.
pub fn render_economic(document: &EconomicDocument) -> Result<Vec<u8>, crate::AppError> {
    let (health_badge, health_tone, liq_horizon, liq_row1, liq_row2) = match &document.liquidity {
        Some(liq) => {
            let (r1, r2, tone) = liquidity_kpis(liq);
            (
                format!("LIQUIDEZ: {}", liq.health.to_uppercase()),
                tone,
                format!("{} días", liq.days),
                r1,
                r2,
            )
        }
        None => (
            "ANÁLISIS ECONÓMICO".into(),
            "brand",
            "No configurada".into(),
            Vec::new(),
            Vec::new(),
        ),
    };

    let row1_kpis = vec![
        KpiItem {
            label: "Capital desembolsado".into(),
            value: format::money(document.total_investment),
            hint: Some("Préstamos vigentes/históricos".into()),
            tone: "brand",
            featured: true,
        },
        KpiItem {
            label: "Capital recuperado".into(),
            value: format::money(document.recovered_capital),
            hint: Some("Retorno de principal".into()),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Intereses cobrados".into(),
            value: format::money(document.interest_collected),
            hint: Some("Ingreso financiero bruto".into()),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Total abonado".into(),
            value: format::money(document.recovered_total),
            hint: Some(format!("{} abono(s)", document.payments_count)),
            tone: "neutral",
            featured: false,
        },
    ];

    let row2_kpis = vec![
        KpiItem {
            label: "Cartera activa (capital)".into(),
            value: format::money(document.active_portfolio),
            hint: None,
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Interés pendiente".into(),
            value: format::money(document.interest_pending),
            hint: Some("Devengado, no cobrado".into()),
            tone: "warning",
            featured: false,
        },
        KpiItem {
            label: "Mora pendiente".into(),
            value: format::money(document.late_pending),
            hint: None,
            tone: if document.late_pending.is_positive() {
                "danger"
            } else {
                "neutral"
            },
            featured: false,
        },
        KpiItem {
            label: "Saldo total exigible".into(),
            value: format::money(document.total_pending),
            hint: None,
            tone: "brand",
            featured: false,
        },
    ];

    let row3_kpis = vec![
        KpiItem {
            label: "Tasa de recuperación".into(),
            value: format::percent(document.recovery_rate_percent),
            hint: Some("Recuperado / desembolsado".into()),
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Abonos registrados".into(),
            value: document.payments_count.to_string(),
            hint: None,
            tone: "neutral",
            featured: false,
        },
        KpiItem {
            label: "Capital condonado".into(),
            value: format::money(document.condoned_capital),
            hint: None,
            tone: "info",
            featured: false,
        },
        KpiItem {
            label: "Interés condonado".into(),
            value: format::money(document.condoned_interest),
            hint: None,
            tone: "info",
            featured: false,
        },
    ];

    let nature_rows = vec![
        NatureRow {
            concept: "Capital recuperado".into(),
            nature: "Retorno de principal (no es ingreso)".into(),
            value: format::money(document.recovered_capital),
            tone: "neutral",
        },
        NatureRow {
            concept: "Intereses cobrados (incluye mora y extras)".into(),
            nature: "Ingreso financiero bruto efectivamente recibido".into(),
            value: format::money(document.interest_collected),
            tone: "success",
        },
        NatureRow {
            concept: "Condonaciones otorgadas (capital + interés)".into(),
            nature: "Alivio / reducción sin entrada de efectivo".into(),
            value: format::money(document.condoned_capital + document.condoned_interest),
            tone: "info",
        },
    ];

    let mut m_int = Money::ZERO;
    let mut m_late = Money::ZERO;
    let mut m_ext = Money::ZERO;
    let mut m_tot = Money::ZERO;
    let mut monthly_rows = Vec::with_capacity(document.monthly.len());
    let mut monthly_bars = Vec::with_capacity(document.monthly.len());
    // Orden cronológico (más antiguo → más reciente) para tabla y gráfico.
    let mut ordered_monthly: Vec<&MonthEarning> = document.monthly.iter().collect();
    ordered_monthly.sort_by(|a, b| a.month.cmp(&b.month));
    for m in ordered_monthly {
        m_int += m.interest;
        m_late += m.late_interest;
        m_ext += m.extras;
        m_tot += m.total;
        let label = format::year_month_label(&m.month);
        let val_f = format::money_f64(m.total);
        monthly_rows.push(MonthRowVm {
            month: label.clone(),
            interest: format::money(m.interest),
            late: format::money(m.late_interest),
            has_late: m.late_interest.is_positive(),
            extras: format::money(m.extras),
            total: format::money(m.total),
        });
        monthly_bars.push(VBarItem {
            label,
            value: val_f,
            short_label: format::compact_money(val_f),
            color: "success",
        });
    }
    let max_m = monthly_bars.iter().map(|b| b.value).fold(0.0_f64, f64::max);

    let weekly_bars: Vec<VBarItem> = document
        .weekly
        .iter()
        .map(|w| {
            let v = format::money_f64(w.income);
            VBarItem {
                label: w.start.format("%d/%m").to_string(),
                value: v,
                short_label: format::compact_money(v),
                color: "brand",
            }
        })
        .collect();
    let max_w = weekly_bars.iter().map(|b| b.value).fold(0.0_f64, f64::max);

    let top_sum: f64 = document
        .top_clients
        .iter()
        .map(|(_, m)| format::money_f64(*m))
        .sum();
    let top_vals: Vec<f64> = document
        .top_clients
        .iter()
        .map(|(_, m)| format::money_f64(*m))
        .collect();
    let top_pcts = format::normalized_percentages(&top_vals);
    let top_client_bars: Vec<HBarItem> = document
        .top_clients
        .iter()
        .enumerate()
        .map(|(i, (name, amt))| HBarItem {
            label: name.clone(),
            sub: if top_sum > 0.0 {
                Some(format!("({})", format::percent_1dp(top_pcts[i])))
            } else {
                None
            },
            value: top_vals[i],
            value_label: format::money(*amt),
            color: "brand",
        })
        .collect();

    let view = EconomicView {
        doc_title: "Informe económico integral del negocio".into(),
        reference: format!(
            "Informe económico · Corte {}",
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        cutoff_long: format::date_long(document.cutoff),
        health_badge,
        health_tone,
        payments_count_fmt: document.payments_count.to_string(),
        recovery_rate_fmt: format::percent(document.recovery_rate_percent),
        liquidity_horizon: liq_horizon,
        row1_kpis,
        row2_kpis,
        row3_kpis,
        nature_rows,
        recovered_total_fmt: format::money(document.recovered_total),
        monthly_note: format!("{} mes(es) con recaudo", monthly_rows.len()),
        monthly_rows,
        monthly_interest_sum: format::money(m_int),
        monthly_late_sum: format::money(m_late),
        monthly_extras_sum: format::money(m_ext),
        monthly_total_sum: format::money(m_tot),
        monthly_bars,
        monthly_max_label: format::compact_money(max_m),
        monthly_mid_label: format::compact_money(max_m / 2.0),
        has_liquidity: document.liquidity.is_some(),
        liq_row1,
        liq_row2,
        weekly_bars,
        weekly_max_label: format::compact_money(max_w),
        weekly_mid_label: format::compact_money(max_w / 2.0),
        top_clients_note: format!("Top {} cliente(s)", document.top_clients.len()),
        top_clients: document
            .top_clients
            .iter()
            .map(|(n, m)| (n.clone(), format::money(*m)))
            .collect(),
        top_client_bars,
    };

    engine::render_template("/economic.typ", &view, document.cutoff)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::text_of;

    #[test]
    fn executive_formats_negative_liquidity_cleanly() {
        let doc = ExecutiveDocument {
            cutoff: NaiveDate::from_ymd_opt(2026, 12, 12).unwrap(),
            generated_at: "2026-12-12 11:00".into(),
            active_portfolio: Money::parse("3186448.75").unwrap(),
            total_pending: Money::parse("6551241.09").unwrap(),
            interest_pending: Money::parse("100291.74").unwrap(),
            late_pending: Money::parse("3264500.60").unwrap(),
            recovered_total: Money::parse("1250000").unwrap(),
            recovered_capital: Money::parse("1113551.25").unwrap(),
            interest_collected: Money::parse("136448.75").unwrap(),
            total_investment: Money::parse("4600000").unwrap(),
            active_loans: 4,
            paid_loans: 1,
            overdue_loans: 3,
            active_clients: 3,
            recovery_rate_percent: Decimal::new(2420, 2),
            upcoming: Vec::new(),
            recent: Vec::new(),
            monthly_interest: Vec::new(),
            liquidity: Some(LiquidityInfo {
                initial_balance: Money::new(Decimal::new(-3350000, 0)),
                projected_final: Money::new(Decimal::new(-311479431, 2)),
                minimum_balance: Money::new(Decimal::new(-3350000, 0)),
                total_income: Money::parse("235205.69").unwrap(),
                total_expenses: Money::ZERO,
                health: "DEFICIT".into(),
                days: 30,
            }),
        };
        let pdf = render_executive(&doc).unwrap();
        let text = text_of(&pdf);
        assert!(
            text.contains("-$3.350.000,00"),
            "debe usar -$ negativo: {text}"
        );
        assert!(!text.contains("$-"), "no debe contener $- mal formateado");
    }
}
