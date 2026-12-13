//! Calendario de pagos y proyección de cobranza.
//!
//! Construye los eventos esperados de cada obligación activa a partir del plan
//! de amortización del dominio (sin duplicar reglas financieras) y los agrupa
//! por semanas para consulta digital o impresión operativa.

use chrono::NaiveDate;
use loan_domain::amortization::{AmortizationRequest, AmortizationRow};
use loan_domain::entities::Frequency;
use loan_domain::money::{Money, Rate};
use serde::Serialize;

use crate::reports::{engine, format};

/// Estado de un evento del calendario.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EventState {
    Overdue,
    Soon,
    Upcoming,
}

impl EventState {
    pub fn label(self) -> &'static str {
        match self {
            EventState::Overdue => "Vencido",
            EventState::Soon => "Próximo",
            EventState::Upcoming => "Futuro",
        }
    }
}

/// Obligación activa con su plan de pagos.
#[derive(Debug, Clone)]
pub struct CalendarLoan {
    pub loan_id: i64,
    pub client: String,
    pub principal: Money,
    pub monthly_rate: Rate,
    pub start_date: NaiveDate,
    pub due_date: Option<NaiveDate>,
    pub frequency: Frequency,
    pub installments: Option<u32>,
    pub next_due: NaiveDate,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest: Money,
    pub pending: Money,
    pub days_overdue: u32,
    pub unpaid_installments: u32,
    pub expected_overdue: Money,
}

/// Evento proyectado.
#[derive(Debug, Clone)]
pub struct CalendarEvent {
    pub date: NaiveDate,
    pub client: String,
    pub loan_id: i64,
    pub number: u32,
    pub capital: Money,
    pub interest: Money,
    pub installment: Money,
    pub state: EventState,
    pub pending: Money,
}

/// Semana agrupada.
#[derive(Debug, Clone)]
pub struct CalendarWeek {
    pub start: NaiveDate,
    pub end: NaiveDate,
    pub events: Vec<CalendarEvent>,
    pub expected: Money,
}

/// Datos del calendario.
#[derive(Debug, Clone)]
pub struct CalendarDocument {
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub horizon_days: i64,
    pub weeks: Vec<CalendarWeek>,
    pub overdue_loans: Vec<CalendarLoan>,
}

impl CalendarDocument {
    pub fn expected_total(&self) -> Money {
        self.weeks
            .iter()
            .fold(Money::ZERO, |sum, week| sum + week.expected)
    }

    pub fn overdue_total(&self) -> Money {
        self.overdue_loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.pending)
    }

    pub fn event_count(&self) -> usize {
        self.weeks.iter().map(|week| week.events.len()).sum()
    }

    pub fn client_count(&self) -> usize {
        let mut names: Vec<&str> = self
            .weeks
            .iter()
            .flat_map(|week| week.events.iter().map(|event| event.client.as_str()))
            .chain(self.overdue_loans.iter().map(|loan| loan.client.as_str()))
            .collect();
        names.sort_unstable();
        names.dedup();
        names.len()
    }
}

/// Construye las semanas y eventos a partir de las obligaciones activas.
pub fn build(
    cutoff: NaiveDate,
    horizon_days: i64,
    mut loans: Vec<CalendarLoan>,
    generated_at: String,
) -> CalendarDocument {
    let horizon_end = cutoff + chrono::Duration::days(horizon_days);
    let mut events = Vec::new();
    for loan in &mut loans {
        let rows: Vec<AmortizationRow> = match loan.installments {
            Some(installments) if installments > 0 => {
                let request = AmortizationRequest {
                    amount: loan.principal,
                    monthly_rate: loan.monthly_rate,
                    installments,
                    start: loan.start_date,
                    frequency: loan.frequency,
                    kind: loan_domain::amortization::AmortizationKind::Linear,
                    first_payment: loan.due_date,
                    initial_balance: None,
                    capital_per_period: None,
                };
                loan_domain::amortization::table(&request)
                    .into_iter()
                    .filter(|row| row.date >= loan.next_due)
                    .collect()
            }
            _ => Vec::new(),
        };
        if rows.is_empty() {
            if loan.next_due < cutoff {
                loan.unpaid_installments = 1;
                loan.expected_overdue = loan.pending;
            } else if loan.next_due <= horizon_end {
                events.push(CalendarEvent {
                    date: loan.next_due,
                    client: loan.client.clone(),
                    loan_id: loan.loan_id,
                    number: 0,
                    capital: loan.capital_pending,
                    interest: loan.interest_pending + loan.late_interest,
                    installment: loan.pending,
                    state: state_for(loan.next_due, cutoff),
                    pending: loan.pending,
                });
            }
            continue;
        }
        for row in rows {
            if row.date < cutoff {
                loan.unpaid_installments += 1;
                loan.expected_overdue += row.installment;
                continue;
            }
            if row.date > horizon_end {
                break;
            }
            events.push(CalendarEvent {
                date: row.date,
                client: loan.client.clone(),
                loan_id: loan.loan_id,
                number: row.number,
                capital: row.capital,
                interest: row.interest,
                installment: row.installment,
                state: state_for(row.date, cutoff),
                pending: loan.pending,
            });
        }
    }
    events.sort_by_key(|event| (event.date, event.loan_id));

    let mut weeks = Vec::new();
    let mut week_start = cutoff;
    for _ in 0..((horizon_days + 6) / 7) {
        let week_end = week_start + chrono::Duration::days(6);
        let week_events: Vec<CalendarEvent> = events
            .iter()
            .filter(|event| event.date >= week_start && event.date <= week_end)
            .cloned()
            .collect();
        let expected = week_events
            .iter()
            .fold(Money::ZERO, |sum, event| sum + event.installment);
        weeks.push(CalendarWeek {
            start: week_start,
            end: week_end,
            events: week_events,
            expected,
        });
        week_start = week_end + chrono::Duration::days(1);
    }

    let overdue_loans: Vec<CalendarLoan> = loans
        .into_iter()
        .filter(|loan| loan.days_overdue > 0 && !loan.pending.is_zero())
        .collect();

    CalendarDocument {
        cutoff,
        generated_at,
        horizon_days,
        weeks,
        overdue_loans,
    }
}

fn state_for(date: NaiveDate, cutoff: NaiveDate) -> EventState {
    if date < cutoff {
        EventState::Overdue
    } else if (date - cutoff).num_days() <= 7 {
        EventState::Soon
    } else {
        EventState::Upcoming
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
struct VBarItem {
    label: String,
    value: f64,
    #[serde(rename = "short-label")]
    short_label: String,
    color: &'static str,
}

#[derive(Serialize)]
struct OverdueVm {
    client: String,
    loan_ref: String,
    next_due: String,
    unpaid_installments: String,
    expected: String,
    late: String,
    pending: String,
}

#[derive(Serialize)]
struct EventVm {
    date: String,
    client: String,
    loan_ref: String,
    number: String,
    capital: String,
    interest: String,
    installment: String,
}

#[derive(Serialize)]
struct WeekVm {
    title: String,
    range: String,
    expected: String,
    has_events: bool,
    events: Vec<EventVm>,
}

#[derive(Serialize)]
struct CalendarView {
    doc_title: String,
    reference: String,
    generated_at: String,
    subtitle: String,
    horizon_badge: String,
    cutoff_long: String,
    horizon_label: String,
    expected_horizon_fmt: String,
    overdue_total_fmt: String,
    kpis: Vec<KpiItem>,
    weekly_bars: Vec<VBarItem>,
    weekly_max_label: String,
    weekly_mid_label: String,
    overdue_note: String,
    overdue_rows: Vec<OverdueVm>,
    overdue_loans_count: String,
    overdue_installments_sum: String,
    overdue_expected_sum: String,
    overdue_late_sum: String,
    weeks_summary_note: String,
    weeks: Vec<WeekVm>,
}

/// Genera el PDF del calendario de cobranza.
pub fn render_calendar(document: &CalendarDocument) -> Result<Vec<u8>, crate::AppError> {
    let expected_total = document.expected_total();
    let overdue_total = document.overdue_total();
    let unpaid_sum: u32 = document
        .overdue_loans
        .iter()
        .map(|l| l.unpaid_installments)
        .sum();
    let overdue_expected = document
        .overdue_loans
        .iter()
        .fold(Money::ZERO, |s, l| s + l.expected_overdue);
    let overdue_late = document
        .overdue_loans
        .iter()
        .fold(Money::ZERO, |s, l| s + l.late_interest);

    let kpis = vec![
        KpiItem {
            label: "Esperado en horizonte".into(),
            value: format::money(expected_total),
            hint: Some(format!("{} cuota(s) programada(s)", document.event_count())),
            tone: "brand",
            featured: true,
        },
        KpiItem {
            label: "Saldo vencido actual".into(),
            value: format::money(overdue_total),
            hint: Some(format!("{} obligación(es)", document.overdue_loans.len())),
            tone: if overdue_total.is_positive() {
                "danger"
            } else {
                "success"
            },
            featured: false,
        },
        KpiItem {
            label: "Cuotas vencidas impagas".into(),
            value: unpaid_sum.to_string(),
            hint: None,
            tone: if unpaid_sum > 0 { "warning" } else { "neutral" },
            featured: false,
        },
        KpiItem {
            label: "Clientes involucrados".into(),
            value: document.client_count().to_string(),
            hint: None,
            tone: "neutral",
            featured: false,
        },
    ];

    let weekly_bars: Vec<VBarItem> = document
        .weeks
        .iter()
        .enumerate()
        .map(|(i, w)| {
            let v = format::money_f64(w.expected);
            VBarItem {
                label: format!("Sem {} ({})", i + 1, w.start.format("%d/%m")),
                value: v,
                short_label: format::compact_money(v),
                color: "brand",
            }
        })
        .collect();
    let max_w = weekly_bars.iter().map(|b| b.value).fold(0.0_f64, f64::max);

    let overdue_rows: Vec<OverdueVm> = document
        .overdue_loans
        .iter()
        .map(|l| OverdueVm {
            client: l.client.clone(),
            loan_ref: format!("#{}", l.loan_id),
            next_due: format::date_short(l.next_due),
            unpaid_installments: l.unpaid_installments.to_string(),
            expected: format::money(l.expected_overdue),
            late: format::money(l.late_interest),
            pending: format::money(l.pending),
        })
        .collect();

    let weeks: Vec<WeekVm> = document
        .weeks
        .iter()
        .enumerate()
        .map(|(i, w)| WeekVm {
            title: format!("Semana {}", i + 1),
            range: format!(
                "{} – {}",
                format::date_short(w.start),
                format::date_short(w.end)
            ),
            expected: format::money(w.expected),
            has_events: !w.events.is_empty(),
            events: w
                .events
                .iter()
                .map(|e| EventVm {
                    date: format::date_short(e.date),
                    client: e.client.clone(),
                    loan_ref: format!("#{}", e.loan_id),
                    number: if e.number > 0 {
                        e.number.to_string()
                    } else {
                        "—".into()
                    },
                    capital: format::money(e.capital),
                    interest: format::money(e.interest),
                    installment: format::money(e.installment),
                })
                .collect(),
        })
        .collect();

    let view = CalendarView {
        doc_title: "Calendario de pagos y cobranza".into(),
        reference: format!(
            "Horizonte {} días · Corte {}",
            document.horizon_days,
            format::date_short(document.cutoff)
        ),
        generated_at: format::datetime(&document.generated_at),
        subtitle: format!(
            "Cuotas programadas para las próximas {} semana(s) y consolidado de vencimientos.",
            document.weeks.len()
        ),
        horizon_badge: format!("HORIZONTE {} DÍAS", document.horizon_days),
        cutoff_long: format::date_long(document.cutoff),
        horizon_label: format!(
            "{} días ({} semanas)",
            document.horizon_days,
            document.weeks.len()
        ),
        expected_horizon_fmt: format::money(expected_total),
        overdue_total_fmt: format::money(overdue_total),
        kpis,
        weekly_bars: if max_w > 0.0 { weekly_bars } else { Vec::new() },
        weekly_max_label: format::compact_money(max_w),
        weekly_mid_label: format::compact_money(max_w / 2.0),
        overdue_note: format!("{} obligación(es) con atraso", overdue_rows.len()),
        overdue_rows,
        overdue_loans_count: document.overdue_loans.len().to_string(),
        overdue_installments_sum: unpaid_sum.to_string(),
        overdue_expected_sum: format::money(overdue_expected),
        overdue_late_sum: format::money(overdue_late),
        weeks_summary_note: format!("{} cuota(s) futura(s)", document.event_count()),
        weeks,
    };

    engine::render_template("/calendar.typ", &view, document.cutoff)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::text_of;
    use rust_decimal::Decimal;

    #[test]
    fn calendar_builds_and_renders_weekly_projection() {
        let cutoff = NaiveDate::from_ymd_opt(2026, 12, 12).unwrap();
        let doc = build(
            cutoff,
            30,
            vec![CalendarLoan {
                loan_id: 5,
                client: "Ana Pérez".into(),
                principal: Money::parse("800000").unwrap(),
                monthly_rate: Rate::new(Decimal::new(25, 3)),
                start_date: NaiveDate::from_ymd_opt(2026, 11, 2).unwrap(),
                due_date: None,
                frequency: Frequency::Monthly,
                installments: Some(6),
                next_due: NaiveDate::from_ymd_opt(2027, 1, 2).unwrap(),
                capital_pending: Money::parse("600000").unwrap(),
                interest_pending: Money::parse("15000").unwrap(),
                late_interest: Money::ZERO,
                pending: Money::parse("615000").unwrap(),
                days_overdue: 0,
                unpaid_installments: 0,
                expected_overdue: Money::ZERO,
            }],
            "2026-12-12 10:00".into(),
        );
        let pdf = render_calendar(&doc).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("Ana Pérez"));
        assert!(text.contains("Calendario de pagos"));
    }
}
