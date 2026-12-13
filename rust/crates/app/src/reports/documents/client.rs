//! Informes del cliente: resumen financiero externo (compartible) e informe
//! administrativo interno (restringido a administradores).
//!
//! Los datos internos de riesgo, puntaje, límite sugerido y notas privadas
//! viven en `ClientInternal` y nunca se pasan al modelo ni a la plantilla del
//! documento externo.

use chrono::NaiveDate;
use loan_domain::entities::{Frequency, LoanStatus};
use loan_domain::money::{Money, Rate};
use serde::Serialize;

use crate::reports::{engine, format};

/// Préstamo de un cliente.
#[derive(Debug, Clone)]
pub struct ClientLoan {
    pub id: i64,
    pub date: NaiveDate,
    pub status: LoanStatus,
    pub principal: Money,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest: Money,
    pub pending: Money,
    pub rate: Rate,
    pub frequency: Frequency,
    pub installments: Option<u32>,
    pub days_overdue: u32,
    pub next_due: Option<NaiveDate>,
}

/// Pago reciente del cliente.
#[derive(Debug, Clone)]
pub struct ClientPayment {
    pub id: i64,
    pub loan_id: i64,
    pub date: NaiveDate,
    pub amount: Money,
    pub capital: Money,
    pub interest: Money,
}

/// Punto del historial de puntaje crediticio.
#[derive(Debug, Clone)]
pub struct ScorePoint {
    pub previous: i32,
    pub current: i32,
    pub reason: String,
    pub date: String,
}

/// Límite de crédito sugerido (uso interno).
#[derive(Debug, Clone)]
pub struct CreditLimitInfo {
    pub suggested: Money,
    pub confidence: i32,
    pub justification: String,
}

/// Datos compartibles del cliente (resumen externo).
#[derive(Debug, Clone)]
pub struct ClientDocument {
    pub name: String,
    pub registered_at: Option<NaiveDate>,
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub active_loans: i32,
    pub finished_loans: i32,
    pub historical_paid: Money,
    pub total_pending: Money,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest_pending: Money,
    pub loans: Vec<ClientLoan>,
    pub recent_payments: Vec<ClientPayment>,
}

/// Información interna administrativa (nunca incluida en el resumen externo).
#[derive(Debug, Clone)]
pub struct ClientInternal {
    pub credit_score: i32,
    pub confidence_level: String,
    pub risk_category: String,
    pub historical_loans: i32,
    pub average_payment_days: Option<f64>,
    pub score_history: Vec<ScorePoint>,
    pub recommendations: Vec<String>,
    pub credit_limit: Option<CreditLimitInfo>,
    pub notes: String,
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
struct ActiveLoanVm {
    id: String,
    date: String,
    status: String,
    principal: String,
    capital_pending: String,
    interest: String,
    late: String,
    has_late: bool,
    pending: String,
    next_due: String,
    delay: String,
}

#[derive(Serialize)]
struct ClosedLoanVm {
    id: String,
    date: String,
    status: String,
    status_tone: &'static str,
    principal: String,
    rate: String,
    frequency: String,
}

#[derive(Serialize)]
struct PaymentVm {
    id: String,
    loan_id: String,
    date: String,
    amount: String,
    capital: String,
    interest: String,
}

#[derive(Serialize)]
struct ExternalView {
    doc_title: String,
    reference: String,
    generated_at: String,
    name: String,
    status_badge: String,
    status_tone: &'static str,
    cutoff_long: String,
    registered_fmt: String,
    active_count_fmt: String,
    finished_count_fmt: String,
    primary_kpis: Vec<KpiItem>,
    has_progress: bool,
    has_overdue: bool,
    repaid_pct: f64,
    repaid_pct_label: String,
    repaid_left: String,
    repaid_right: String,
    has_pending_share: bool,
    pending_segments: Vec<ShareSeg>,
    active_rows_note: String,
    active_rows: Vec<ActiveLoanVm>,
    active_principal_total: String,
    capital_pending_fmt: String,
    interest_pending_fmt: String,
    late_pending_fmt: String,
    total_pending_fmt: String,
    closed_rows_note: String,
    closed_rows: Vec<ClosedLoanVm>,
    closed_principal_total: String,
    payments_note: String,
    recent_payments: Vec<PaymentVm>,
    recent_total_fmt: String,
    recent_capital_fmt: String,
    recent_interest_fmt: String,
}

#[derive(Serialize)]
struct ScoreHistoryVm {
    date: String,
    previous: String,
    current: String,
    delta: String,
    delta_positive: bool,
    delta_negative: bool,
    reason: String,
}

#[derive(Serialize)]
struct InternalView {
    doc_title: String,
    reference: String,
    generated_at: String,
    name: String,
    cutoff_long: String,
    registered_fmt: String,
    risk_category: String,
    risk_tone: &'static str,
    credit_score: i32,
    score_short: String,
    score_band: String,
    confidence_fmt: String,
    avg_days_fmt: String,
    historical_loans_fmt: String,
    limit_suggested: Option<String>,
    limit_justification: Option<String>,
    recommendations: Vec<String>,
    score_history: Vec<ScoreHistoryVm>,
    primary_kpis: Vec<KpiItem>,
    secondary_kpis: Vec<KpiItem>,
    all_loans_note: String,
    all_rows: Vec<ActiveLoanVm>,
    all_principal_total: String,
    capital_pending_fmt: String,
    interest_pending_fmt: String,
    late_pending_fmt: String,
    total_pending_fmt: String,
    payments_note: String,
    recent_payments: Vec<PaymentVm>,
    recent_total_fmt: String,
    recent_capital_fmt: String,
    recent_interest_fmt: String,
    notes: String,
}

fn registered_label(document: &ClientDocument) -> String {
    document
        .registered_at
        .or_else(|| document.loans.iter().map(|l| l.date).min())
        .map(format::date_short)
        .unwrap_or_else(|| "—".into())
}

fn loan_to_vm(loan: &ClientLoan) -> ActiveLoanVm {
    let has_late = loan.days_overdue > 0 || loan.late_interest.is_positive();
    ActiveLoanVm {
        id: format!("#{}", loan.id),
        date: format::date_short(loan.date),
        status: format::loan_status_label(loan.status).into(),
        principal: format::money(loan.principal),
        capital_pending: format::money(loan.capital_pending),
        interest: format::money(loan.interest_pending),
        late: format::money(loan.late_interest),
        has_late,
        pending: format::money(loan.pending),
        next_due: if loan.status == LoanStatus::Active {
            loan.next_due
                .map(format::date_short)
                .unwrap_or_else(|| "—".into())
        } else {
            "—".into()
        },
        delay: if loan.status != LoanStatus::Active {
            "—".into()
        } else if loan.days_overdue > 0 {
            format!("{} d", loan.days_overdue)
        } else {
            "Al día".into()
        },
    }
}

fn payments_vm(payments: &[ClientPayment]) -> (Vec<PaymentVm>, Money, Money, Money) {
    let mut tot = Money::ZERO;
    let mut cap = Money::ZERO;
    let mut int = Money::ZERO;
    let list = payments
        .iter()
        .map(|p| {
            tot += p.amount;
            cap += p.capital;
            int += p.interest;
            PaymentVm {
                id: format!("#{}", p.id),
                loan_id: format!("#{}", p.loan_id),
                date: format::date_short(p.date),
                amount: format::money(p.amount),
                capital: format::money(p.capital),
                interest: format::money(p.interest),
            }
        })
        .collect();
    (list, tot, cap, int)
}

/// Genera el resumen financiero externo del cliente.
pub fn render_client_external(document: &ClientDocument) -> Result<Vec<u8>, crate::AppError> {
    let overdue_count = document
        .loans
        .iter()
        .filter(|l| l.status == LoanStatus::Active && l.days_overdue > 0)
        .count();
    let active_loans: Vec<&ClientLoan> = document
        .loans
        .iter()
        .filter(|l| l.status == LoanStatus::Active)
        .collect();
    let closed_loans: Vec<&ClientLoan> = document
        .loans
        .iter()
        .filter(|l| l.status != LoanStatus::Active)
        .collect();

    let active_principal = active_loans
        .iter()
        .fold(Money::ZERO, |sum, l| sum + l.principal);
    let closed_principal = closed_loans
        .iter()
        .fold(Money::ZERO, |sum, l| sum + l.principal);

    let (status_badge, status_tone) = if active_loans.is_empty() {
        ("SIN OBLIGACIONES VIGENTES".into(), "success")
    } else if overdue_count > 0 {
        (format!("{overdue_count} OBLIGACIÓN(ES) EN MORA"), "danger")
    } else {
        ("OBLIGACIONES AL DÍA".into(), "success")
    };

    let primary_kpis = vec![
        KpiItem {
            label: "Saldo pendiente total".into(),
            value: format::money(document.total_pending),
            hint: Some(format!("Al {}", format::date_short(document.cutoff))),
            tone: if overdue_count > 0 { "danger" } else { "brand" },
            featured: true,
        },
        KpiItem {
            label: "Capital pendiente".into(),
            value: format::money(document.capital_pending),
            hint: Some(format!("De {} otorgado", format::money(active_principal))),
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Interés + mora".into(),
            value: format::money(document.interest_pending + document.late_interest_pending),
            hint: Some(format!(
                "Mora: {}",
                format::money(document.late_interest_pending)
            )),
            tone: if document.late_interest_pending.is_positive() {
                "danger"
            } else {
                "warning"
            },
            featured: false,
        },
        KpiItem {
            label: "Total abonado histórico".into(),
            value: format::money(document.historical_paid),
            hint: Some("Pagos acumulados".into()),
            tone: "success",
            featured: false,
        },
    ];

    let active_p_f = format::money_f64(active_principal);
    let repaid_active = (active_p_f - format::money_f64(document.capital_pending)).max(0.0);
    let repaid_pct = if active_p_f > 0.0 {
        ((repaid_active / active_p_f) * 100.0).clamp(0.0, 100.0)
    } else {
        0.0
    };

    let cap_f = format::money_f64(document.capital_pending);
    let int_f = format::money_f64(document.interest_pending);
    let late_f = format::money_f64(document.late_interest_pending);
    let pcts = format::normalized_percentages(&[cap_f, int_f, late_f]);
    let has_pending_share = (cap_f + int_f + late_f) > 0.0;
    let pending_segments = vec![
        ShareSeg {
            label: "Capital".into(),
            pct: pcts[0],
            pct_label: format::percent_1dp(pcts[0]),
            amount: format::money(document.capital_pending),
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
            amount: format::money(document.late_interest_pending),
            color: "danger",
        },
    ];

    let active_rows: Vec<ActiveLoanVm> = active_loans.iter().map(|l| loan_to_vm(l)).collect();
    let closed_rows: Vec<ClosedLoanVm> = closed_loans
        .iter()
        .map(|l| ClosedLoanVm {
            id: format!("#{}", l.id),
            date: format::date_short(l.date),
            status: format::loan_status_label(l.status).into(),
            status_tone: match l.status {
                LoanStatus::Paid => "success",
                LoanStatus::Refinanced | LoanStatus::Consolidated => "warning",
                _ => "neutral",
            },
            principal: format::money(l.principal),
            rate: format::rate_percent(l.rate),
            frequency: format::frequency_label(l.frequency).into(),
        })
        .collect();

    let (recent_payments, rec_tot, rec_cap, rec_int) = payments_vm(&document.recent_payments);

    let view = ExternalView {
        doc_title: format!("Resumen financiero · {}", document.name),
        reference: format!(
            "Cliente: {} · Corte {}",
            document.name,
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        name: document.name.clone(),
        status_badge,
        status_tone,
        cutoff_long: format::date_long(document.cutoff),
        registered_fmt: registered_label(document),
        active_count_fmt: active_loans.len().to_string(),
        finished_count_fmt: closed_loans.len().to_string(),
        primary_kpis,
        has_progress: active_p_f > 0.0,
        has_overdue: overdue_count > 0,
        repaid_pct,
        repaid_pct_label: format::percent_1dp(repaid_pct),
        repaid_left: format!(
            "Capital amortizado: {} de {}",
            format::money(active_principal - document.capital_pending),
            format::money(active_principal)
        ),
        repaid_right: format!("Pendiente: {}", format::money(document.capital_pending)),
        has_pending_share,
        pending_segments,
        active_rows_note: format!("{} vigente(s)", active_rows.len()),
        active_rows,
        active_principal_total: format::money(active_principal),
        capital_pending_fmt: format::money(document.capital_pending),
        interest_pending_fmt: format::money(document.interest_pending),
        late_pending_fmt: format::money(document.late_interest_pending),
        total_pending_fmt: format::money(document.total_pending),
        closed_rows_note: format!("{} cerrada(s)", closed_rows.len()),
        closed_rows,
        closed_principal_total: format::money(closed_principal),
        payments_note: format!("Últimos {} abono(s)", recent_payments.len()),
        recent_payments,
        recent_total_fmt: format::money(rec_tot),
        recent_capital_fmt: format::money(rec_cap),
        recent_interest_fmt: format::money(rec_int),
    };

    engine::render_template("/client_external.typ", &view, document.cutoff)
}

/// Genera el informe administrativo interno del cliente (restringido a admin).
pub fn render_client_internal(
    document: &ClientDocument,
    internal: &ClientInternal,
) -> Result<Vec<u8>, crate::AppError> {
    let overdue_count = document
        .loans
        .iter()
        .filter(|l| l.status == LoanStatus::Active && l.days_overdue > 0)
        .count();
    let risk_upper = internal.risk_category.to_uppercase();
    let risk_tone = match risk_upper.as_str() {
        "BAJO" => "success",
        "ALTO" => "danger",
        _ => "warning",
    };

    let primary_kpis = vec![
        KpiItem {
            label: "Saldo pendiente".into(),
            value: format::money(document.total_pending),
            hint: None,
            tone: if overdue_count > 0 { "danger" } else { "brand" },
            featured: true,
        },
        KpiItem {
            label: "Total abonado".into(),
            value: format::money(document.historical_paid),
            hint: Some("Histórico acumulado".into()),
            tone: "success",
            featured: false,
        },
        KpiItem {
            label: "Obligaciones activas".into(),
            value: document.active_loans.to_string(),
            hint: Some(format!("{overdue_count} en mora")),
            tone: if overdue_count > 0 { "danger" } else { "brand" },
            featured: false,
        },
        KpiItem {
            label: "Finalizadas".into(),
            value: document.finished_loans.to_string(),
            hint: None,
            tone: "neutral",
            featured: false,
        },
    ];

    let secondary_kpis = vec![
        KpiItem {
            label: "Capital pendiente".into(),
            value: format::money(document.capital_pending),
            hint: None,
            tone: "brand",
            featured: false,
        },
        KpiItem {
            label: "Interés corriente".into(),
            value: format::money(document.interest_pending),
            hint: None,
            tone: "warning",
            featured: false,
        },
        KpiItem {
            label: "Mora pendiente".into(),
            value: format::money(document.late_interest_pending),
            hint: None,
            tone: if document.late_interest_pending.is_positive() {
                "danger"
            } else {
                "neutral"
            },
            featured: false,
        },
        KpiItem {
            label: "Préstamos históricos".into(),
            value: internal.historical_loans.to_string(),
            hint: None,
            tone: "neutral",
            featured: false,
        },
    ];

    let all_principal = document
        .loans
        .iter()
        .fold(Money::ZERO, |sum, l| sum + l.principal);
    let all_rows: Vec<ActiveLoanVm> = document.loans.iter().map(loan_to_vm).collect();
    let (recent_payments, rec_tot, rec_cap, rec_int) = payments_vm(&document.recent_payments);

    let score_history: Vec<ScoreHistoryVm> = internal
        .score_history
        .iter()
        .take(12)
        .map(|s| {
            let diff = s.current - s.previous;
            ScoreHistoryVm {
                date: format::date_text(s.date.split_whitespace().next().unwrap_or(&s.date)),
                previous: s.previous.to_string(),
                current: s.current.to_string(),
                delta: if diff > 0 {
                    format!("+{diff}")
                } else {
                    diff.to_string()
                },
                delta_positive: diff > 0,
                delta_negative: diff < 0,
                reason: s.reason.clone(),
            }
        })
        .collect();

    let (limit_suggested, limit_justification, confidence_fmt) = match &internal.credit_limit {
        Some(limit) => (
            Some(format::money(limit.suggested)),
            if limit.justification.trim().is_empty() {
                None
            } else {
                Some(limit.justification.trim().to_string())
            },
            format!("{} %", limit.confidence),
        ),
        None => (None, None, "—".into()),
    };

    let view = InternalView {
        doc_title: format!("Informe interno · {}", document.name),
        reference: format!(
            "Uso interno · Cliente: {} · Corte {}",
            document.name,
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        name: document.name.clone(),
        cutoff_long: format::date_long(document.cutoff),
        registered_fmt: registered_label(document),
        risk_category: risk_upper,
        risk_tone,
        credit_score: internal.credit_score,
        score_short: format!("{} / 1000", internal.credit_score),
        score_band: internal.confidence_level.clone(),
        confidence_fmt,
        avg_days_fmt: internal
            .average_payment_days
            .map(|d| format!("{d:.1} d").replace('.', ","))
            .unwrap_or_else(|| "—".into()),
        historical_loans_fmt: internal.historical_loans.to_string(),
        limit_suggested,
        limit_justification,
        recommendations: internal.recommendations.clone(),
        score_history,
        primary_kpis,
        secondary_kpis,
        all_loans_note: format!("{} obligación(es) totales", all_rows.len()),
        all_rows,
        all_principal_total: format::money(all_principal),
        capital_pending_fmt: format::money(document.capital_pending),
        interest_pending_fmt: format::money(document.interest_pending),
        late_pending_fmt: format::money(document.late_interest_pending),
        total_pending_fmt: format::money(document.total_pending),
        payments_note: format!("Últimos {} abono(s)", recent_payments.len()),
        recent_payments,
        recent_total_fmt: format::money(rec_tot),
        recent_capital_fmt: format::money(rec_cap),
        recent_interest_fmt: format::money(rec_int),
        notes: internal.notes.trim().to_string(),
    };

    engine::render_template("/client_internal.typ", &view, document.cutoff)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::text_of;
    use rust_decimal::Decimal;

    fn sample_external() -> ClientDocument {
        ClientDocument {
            name: "Carlos Gómez".into(),
            registered_at: NaiveDate::from_ymd_opt(2024, 1, 10),
            cutoff: NaiveDate::from_ymd_opt(2026, 12, 11).unwrap(),
            generated_at: "2026-12-11 10:00".into(),
            active_loans: 1,
            finished_loans: 1,
            historical_paid: Money::parse("500000").unwrap(),
            total_pending: Money::parse("1030000").unwrap(),
            capital_pending: Money::parse("1000000").unwrap(),
            interest_pending: Money::parse("30000").unwrap(),
            late_interest_pending: Money::ZERO,
            loans: vec![
                ClientLoan {
                    id: 2,
                    date: NaiveDate::from_ymd_opt(2026, 11, 1).unwrap(),
                    status: LoanStatus::Active,
                    principal: Money::parse("1000000").unwrap(),
                    capital_pending: Money::parse("1000000").unwrap(),
                    interest_pending: Money::parse("30000").unwrap(),
                    late_interest: Money::ZERO,
                    pending: Money::parse("1030000").unwrap(),
                    rate: Rate::new(Decimal::new(3, 2)),
                    frequency: Frequency::Monthly,
                    installments: Some(12),
                    days_overdue: 0,
                    next_due: NaiveDate::from_ymd_opt(2026, 12, 1),
                },
                ClientLoan {
                    id: 1,
                    date: NaiveDate::from_ymd_opt(2024, 1, 10).unwrap(),
                    status: LoanStatus::Paid,
                    principal: Money::parse("400000").unwrap(),
                    capital_pending: Money::ZERO,
                    interest_pending: Money::ZERO,
                    late_interest: Money::ZERO,
                    pending: Money::ZERO,
                    rate: Rate::new(Decimal::new(3, 2)),
                    frequency: Frequency::Monthly,
                    installments: Some(6),
                    days_overdue: 0,
                    next_due: None,
                },
            ],
            recent_payments: Vec::new(),
        }
    }

    #[test]
    fn external_document_never_contains_internal_risk_data() {
        let pdf = render_client_external(&sample_external()).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("Carlos Gómez"));
        assert!(text.contains("Obligaciones vigentes"));
        assert!(text.contains("Obligaciones finalizadas"));
        for forbidden in [
            "Evaluación crediticia",
            "Límite sugerido",
            "CONFIDENCIAL",
            "Notas administrativas",
            "Recomendaciones",
        ] {
            assert!(
                !text.contains(forbidden),
                "el informe externo no debe exponer '{forbidden}'"
            );
        }
    }

    #[test]
    fn internal_document_includes_risk_and_confidentiality_notice() {
        let internal = ClientInternal {
            credit_score: 720,
            confidence_level: "Bueno".into(),
            risk_category: "BAJO".into(),
            historical_loans: 2,
            average_payment_days: Some(2.5),
            score_history: vec![ScorePoint {
                previous: 680,
                current: 720,
                reason: "Pago puntual".into(),
                date: "2026-11-01".into(),
            }],
            recommendations: vec!["Apto para renovación".into()],
            credit_limit: Some(CreditLimitInfo {
                suggested: Money::parse("2000000").unwrap(),
                confidence: 80,
                justification: "Historial positivo".into(),
            }),
            notes: "Nota privada de seguimiento".into(),
        };
        let pdf = render_client_internal(&sample_external(), &internal).unwrap();
        let text = text_of(&pdf);
        for expected in [
            "CONFIDENCIAL",
            "720",
            "BAJO",
            "Apto para renovación",
            "$2.000.000,00",
            "Nota privada de seguimiento",
            "Pago puntual",
        ] {
            assert!(text.contains(expected), "falta {expected}: {text}");
        }
    }
}
