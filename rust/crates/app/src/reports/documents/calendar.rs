//! Calendario de pagos y proyección de cobranza.
//!
//! Construye los eventos esperados de cada obligación activa a partir del
//! plan de amortización del dominio (sin duplicar reglas financieras) y los
//! agrupa por semanas para consulta digital o impresión operativa.
//!
//! Los pagos esperados se distinguen de los efectivamente recibidos: aquí se
//! proyecta el plan; los abonos reales aparecen en el estado de cuenta.

use chrono::NaiveDate;
use loan_domain::amortization::{AmortizationRequest, AmortizationRow};
use loan_domain::entities::Frequency;
use loan_domain::money::{Money, Rate};

use crate::reports::canvas::{Canvas, Chrome, RenderOptions, render};
use crate::reports::components::{self, Column, Kpi, NoteKind, Row, Table, TitleBlock, Tone};
use crate::reports::format;
use crate::reports::theme::palette;

/// Estado de un evento del calendario.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EventState {
    /// La fecha esperada ya pasó.
    Overdue,
    /// Vence dentro de los próximos 7 días.
    Soon,
    /// Vence más adelante.
    Upcoming,
}

impl EventState {
    /// Etiqueta legible.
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
    /// Primer vencimiento impago calculado por el dominio.
    pub next_due: NaiveDate,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest: Money,
    pub pending: Money,
    pub days_overdue: u32,
    /// Cuotas del plan ya vencidas y aún impagas.
    pub unpaid_installments: u32,
    /// Valor esperado de esas cuotas (según el plan).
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
    /// Total esperado en el horizonte.
    pub fn expected_total(&self) -> Money {
        self.weeks
            .iter()
            .fold(Money::ZERO, |sum, week| sum + week.expected)
    }

    /// Total pendiente de obligaciones vencidas.
    pub fn overdue_total(&self) -> Money {
        self.overdue_loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.pending)
    }

    /// Número de eventos del horizonte.
    pub fn event_count(&self) -> usize {
        self.weeks.iter().map(|week| week.events.len()).sum()
    }

    /// Número de clientes con eventos o deuda vencida.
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

/// Construye las semanas y los eventos a partir de las obligaciones activas.
///
/// `horizon` es el número de días proyectados. Las cuotas vencidas impagas no
/// se listan una por una: se agregan por obligación (conteo y valor esperado)
/// para que el documento sea operativo; las semanas muestran solo el futuro.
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

    // Agrupación semanal alineada al día de corte.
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

/// Genera el PDF del calendario.
pub fn render_calendar(document: &CalendarDocument) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Proyección de cobranza",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Calendario de pagos".into(),
            reference: format!(
                "Horizonte {} días · Corte {}",
                document.horizon_days,
                format::date_short(document.cutoff)
            ),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose(canvas, document))
}

fn compose(canvas: &mut Canvas, document: &CalendarDocument) {
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: "Proyección de cobranza".into(),
            title: "Calendario de pagos".into(),
            subtitle: format!(
                "Pagos esperados de las próximas {} semanas, agrupados por semana.",
                document.weeks.len()
            ),
            meta: vec![
                ("Fecha de corte".into(), format::date_long(document.cutoff)),
                (
                    "Horizonte".into(),
                    format!("{} días", document.horizon_days),
                ),
            ],
        },
    );

    components::section(canvas, Some("01"), "Resumen del período");
    let unpaid: u32 = document
        .overdue_loans
        .iter()
        .map(|loan| loan.unpaid_installments)
        .sum();
    components::kpi_grid(
        canvas,
        &[
            Kpi::new(
                "Esperado en el horizonte",
                format::money(document.expected_total()),
            )
            .tone(Tone::Brand),
            Kpi::new("Vencido pendiente", format::money(document.overdue_total()))
                .tone(Tone::Danger),
            Kpi::new("Cuotas vencidas impagas", unpaid.to_string()).tone(Tone::Warning),
            Kpi::new("Clientes involucrados", document.client_count().to_string())
                .tone(Tone::Neutral),
        ],
        4,
    );
    components::small_text(
        canvas,
        "El valor esperado usa el plan de amortización contractual de cada obligación activa; no incluye intereses de mora futuros ni promesas de pago. Las cuotas vencidas se agregan por obligación en la tabla siguiente.",
        palette::MUTED,
    );

    let mut section_number = 2;
    if !document.overdue_loans.is_empty() {
        components::section(canvas, Some("02"), "Obligaciones vencidas");
        let mut table = Table::new(vec![
            Column::text("Cliente", 50.0),
            Column::centered("#", 11.0),
            Column::text("Próx. vencimiento", 22.0),
            Column::centered("Cuotas", 13.0),
            Column::number("Esperado", 26.0),
            Column::number("Mora", 22.0),
            Column::number("Saldo", 39.9),
        ]);
        for loan in &document.overdue_loans {
            table.push(Row::new(vec![
                components::Cell::new(&loan.client),
                components::Cell::aligned(loan.loan_id.to_string(), components::Align::Center),
                components::Cell::new(format::date_short(loan.next_due)),
                components::Cell::aligned(
                    loan.unpaid_installments.to_string(),
                    components::Align::Center,
                ),
                components::Cell::new(format::money(loan.expected_overdue)),
                components::Cell::colored(format::money(loan.late_interest), palette::DANGER),
                components::Cell::new(format::money(loan.pending)),
            ]));
        }
        table.push(Row::total(vec![
            components::Cell::bold("Totales"),
            components::Cell::new(""),
            components::Cell::new(""),
            components::Cell::bold(unpaid.to_string()),
            components::Cell::bold(format::money(
                document
                    .overdue_loans
                    .iter()
                    .fold(Money::ZERO, |sum, loan| sum + loan.expected_overdue),
            )),
            components::Cell::bold(format::money(
                document
                    .overdue_loans
                    .iter()
                    .fold(Money::ZERO, |sum, loan| sum + loan.late_interest),
            )),
            components::Cell::bold(format::money(document.overdue_total())),
        ]));
        components::table(canvas, &table);
        components::small_text(
            canvas,
            "El valor esperado de las cuotas vencidas es el del plan original; el saldo pendiente puede ser distinto porque incluye intereses causados y abonos parciales.",
            palette::MUTED,
        );
        section_number = 3;
    }

    components::section(
        canvas,
        Some(&format!("{section_number:02}")),
        "Pagos esperados por semana",
    );
    for (index, week) in document.weeks.iter().enumerate() {
        let label = format!(
            "Semana {} · {} – {}",
            index + 1,
            format::date_short(week.start),
            format::date_short(week.end)
        );
        canvas.ensure_space(30.0);
        let top = canvas.cursor();
        canvas.fill_band(top, 6.5, palette::SURFACE);
        canvas.text_at(
            &label,
            canvas.left() + 2.0,
            top + 1.4,
            8.5,
            crate::reports::theme::FontStyle::Bold,
            palette::INK,
        );
        let expected = format::money(week.expected);
        let width =
            canvas
                .metrics()
                .width_mm(&expected, 8.5, crate::reports::theme::FontStyle::Bold);
        canvas.text_at(
            &expected,
            canvas.right() - width - 2.0,
            top + 1.4,
            8.5,
            crate::reports::theme::FontStyle::Bold,
            palette::BRAND_DEEP,
        );
        canvas.advance(8.0);
        if week.events.is_empty() {
            canvas.text_block(
                "Sin pagos esperados esta semana.",
                7.8,
                crate::reports::theme::FontStyle::Italic,
                palette::MUTED,
                canvas.content_width(),
            );
        } else {
            let mut table = Table::new(vec![
                Column::text("Fecha", 19.0),
                Column::text("Cliente", 53.0),
                Column::centered("#", 10.0),
                Column::centered("Cuota", 12.0),
                Column::number("Capital", 23.0),
                Column::number("Interés", 21.0),
                Column::number("Cuota esperada", 25.9),
                Column::centered("Estado", 20.0),
            ]);
            table.font_size = 7.4;
            for event in &week.events {
                table.push(Row::new(vec![
                    components::Cell::new(format::date_short(event.date)),
                    components::Cell::new(&event.client),
                    components::Cell::aligned(event.loan_id.to_string(), components::Align::Center),
                    components::Cell::aligned(
                        if event.number == 0 {
                            "Saldo".to_string()
                        } else {
                            event.number.to_string()
                        },
                        components::Align::Center,
                    ),
                    components::Cell::new(format::money(event.capital)),
                    components::Cell::new(format::money(event.interest)),
                    components::Cell::new(format::money(event.installment)),
                    components::Cell::colored(
                        event.state.label(),
                        match event.state {
                            EventState::Overdue => palette::DANGER,
                            EventState::Soon => palette::WARNING,
                            EventState::Upcoming => palette::BODY,
                        },
                    ),
                ]));
            }
            components::table(canvas, &table);
        }
        components::gap(canvas, 2.0);
    }

    components::note(
        canvas,
        NoteKind::Info,
        "Diferencia entre esperado y recibido",
        "Este calendario proyecta los pagos según el plan de cada préstamo. Los pagos realmente recibidos se registran como abonos y se reflejan en el estado de cuenta; un pago esperado puede no haberse recibido todavía.",
    );
}

#[cfg(test)]
mod tests {
    use super::*;

    fn date(y: i32, m: u32, d: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, d).unwrap()
    }

    fn loan() -> CalendarLoan {
        CalendarLoan {
            loan_id: 1,
            client: "Ana".into(),
            principal: Money::parse("1200").unwrap(),
            monthly_rate: Rate::new(rust_decimal::Decimal::new(2, 2)),
            start_date: date(2026, 1, 1),
            due_date: None,
            frequency: Frequency::Monthly,
            installments: Some(12),
            next_due: date(2026, 6, 1),
            capital_pending: Money::parse("700").unwrap(),
            interest_pending: Money::parse("20").unwrap(),
            late_interest: Money::parse("10").unwrap(),
            pending: Money::parse("730").unwrap(),
            days_overdue: 190,
            unpaid_installments: 0,
            expected_overdue: Money::ZERO,
        }
    }

    #[test]
    fn overdue_installments_aggregate_and_future_events_appear() {
        let cutoff = date(2026, 12, 11);
        let document = build(cutoff, 30, vec![loan()], "ahora".into());
        assert_eq!(document.overdue_loans.len(), 1);
        // Del 01/06 al 01/12 son 7 cuotas vencidas impagas.
        assert_eq!(document.overdue_loans[0].unpaid_installments, 7);
        assert!(document.overdue_loans[0].expected_overdue.is_positive());
        // La cuota del 01/01/2027 cae dentro del horizonte.
        assert_eq!(document.event_count(), 1);
        assert!(document.expected_total().is_positive());
    }

    #[test]
    fn loan_without_schedule_projects_its_balance() {
        let cutoff = date(2026, 12, 11);
        let mut simple = loan();
        simple.installments = None;
        simple.next_due = date(2026, 12, 20);
        let document = build(cutoff, 30, vec![simple], "ahora".into());
        assert_eq!(document.event_count(), 1);
        assert_eq!(document.expected_total(), Money::parse("730").unwrap());
    }
}
