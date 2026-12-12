//! Estado de cuenta de un préstamo: resumen del saldo a la fecha de corte y
//! movimientos cronológicos con saldo reconstruido tras cada abono.

use chrono::NaiveDate;
use loan_domain::entities::{Frequency, LoanStatus};
use loan_domain::money::{Money, Rate};

use crate::reports::canvas::{Canvas, Chrome, RenderOptions, render};
use crate::reports::components::{
    self, Align, Cell, Column, Kpi, NoteKind, Row, Table, TitleBlock, Tone,
};
use crate::reports::format;
use crate::reports::theme::palette;

/// Movimiento del estado de cuenta.
#[derive(Debug, Clone)]
pub struct StatementEntry {
    /// Identificador del abono.
    pub id: i64,
    /// Fecha del abono.
    pub date: NaiveDate,
    /// Tipo registrado.
    pub kind: String,
    /// Valor recibido.
    pub amount: Money,
    /// Aplicado a capital.
    pub capital: Money,
    /// Aplicado a interés.
    pub interest: Money,
    /// Aplicado a mora.
    pub late_interest: Money,
    /// Excedente.
    pub extra_interest: Money,
    /// Observaciones.
    pub notes: String,
    /// Saldo total pendiente inmediatamente después del movimiento.
    pub balance_after: Option<Money>,
}

/// Datos del estado de cuenta.
#[derive(Debug, Clone)]
pub struct StatementDocument {
    pub client: String,
    pub loan_id: i64,
    pub start_date: NaiveDate,
    pub due_date: Option<NaiveDate>,
    pub principal: Money,
    pub monthly_rate: Rate,
    pub frequency: Frequency,
    pub installments: Option<u32>,
    pub status: LoanStatus,
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest_pending: Money,
    pub total_pending: Money,
    pub total_paid: Money,
    pub interest_paid: Money,
    pub capital_paid: Money,
    pub condoned: Money,
    pub next_due: Option<NaiveDate>,
    /// Días de atraso a la fecha de corte.
    pub days_overdue: u32,
    pub entries: Vec<StatementEntry>,
}

impl StatementDocument {
    /// Etiqueta legible del tipo de movimiento.
    fn kind_label(kind: &str) -> &str {
        match kind {
            "total" => "Abono total",
            "capital" => "Capital",
            "interes" | "interest" => "Interés",
            "mixto" | "mixed" => "Mixto",
            "capital_interes" => "Capital + interés",
            "condonacion" => "Condonación",
            other => other,
        }
    }
}

/// Genera el estado de cuenta.
pub fn render_statement(document: &StatementDocument) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Estado de cuenta",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Estado de cuenta".into(),
            reference: format!(
                "Préstamo #{} · Corte {}",
                document.loan_id,
                format::date_short(document.cutoff)
            ),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose(canvas, document))
}

fn compose(canvas: &mut Canvas, document: &StatementDocument) {
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: "Estado de cuenta".into(),
            title: format!("Préstamo #{}", document.loan_id),
            subtitle: format!("Cliente: {}", document.client),
            meta: vec![
                ("Corte".into(), format::date_long(document.cutoff)),
                (
                    "Estado".into(),
                    format::loan_status_label(document.status).into(),
                ),
            ],
        },
    );

    // Condiciones del préstamo.
    components::section(canvas, Some("01"), "Condiciones del préstamo");
    let mut conditions = vec![
        (
            "Monto original".to_string(),
            format::money(document.principal),
        ),
        (
            "Tasa mensual".to_string(),
            format::rate_percent(document.monthly_rate),
        ),
        (
            "Frecuencia".to_string(),
            format::frequency_label(document.frequency).to_string(),
        ),
        (
            "Fecha de otorgamiento".to_string(),
            format::date_short(document.start_date),
        ),
    ];
    if let Some(installments) = document.installments {
        conditions.push(("Cuotas".to_string(), installments.to_string()));
    }
    if let Some(due) = document.due_date {
        conditions.push((
            "Primer vencimiento acordado".to_string(),
            format::date_short(due),
        ));
    }
    if let Some(next) = document.next_due {
        conditions.push(("Próximo vencimiento".to_string(), format::date_short(next)));
    }
    if document.days_overdue > 0 {
        conditions.push((
            "Días de atraso".to_string(),
            document.days_overdue.to_string(),
        ));
    }
    components::definition_grid(canvas, &conditions, 3);

    // Saldo a la fecha de corte.
    components::section(canvas, Some("02"), "Saldo a la fecha de corte");
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Capital pendiente", format::money(document.capital_pending)),
            Kpi::new(
                "Interés pendiente",
                format::money(document.interest_pending),
            ),
            Kpi::new(
                "Mora pendiente",
                format::money(document.late_interest_pending),
            )
            .tone(Tone::Danger),
            Kpi::new("Saldo total", format::money(document.total_pending)).tone(Tone::Brand),
        ],
        4,
    );
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Capital abonado", format::money(document.capital_paid)).tone(Tone::Success),
            Kpi::new("Intereses pagados", format::money(document.interest_paid))
                .tone(Tone::Success),
            Kpi::new("Total abonado", format::money(document.total_paid)),
            Kpi::new("Condonado", format::money(document.condoned)).tone(Tone::Neutral),
        ],
        4,
    );
    components::small_text(
        canvas,
        &format!(
            "Saldo calculado con las reglas financieras del sistema a la fecha de corte {}. Los importes pendientes son informativos y pueden variar con nuevos abonos o causación de intereses.",
            format::date_short(document.cutoff)
        ),
        palette::MUTED,
    );
    components::gap(canvas, 2.0);
    components::note(
        canvas,
        NoteKind::Info,
        "Cómo leer este estado de cuenta",
        "Capital es dinero prestado que aún no se ha devuelto; interés es el costo causado por el tiempo de uso del capital; mora es la parte del interés causada por atrasos. El saldo total es la suma de los tres.",
    );

    // Movimientos.
    components::section(canvas, Some("03"), "Movimientos del préstamo");
    let mut table = Table::new(vec![
        Column::text("Fecha", 19.0),
        Column::text("Tipo", 21.0),
        Column::centered("Ref.", 10.0),
        Column::number("Valor", 26.0),
        Column::number("Capital", 26.0),
        Column::number("Interés", 24.0),
        Column::number("Mora", 18.0),
        Column::number("Saldo", 39.9),
    ]);
    table.push(Row::muted(vec![
        Cell::new(format::date_short(document.start_date)),
        Cell::new("Desembolso"),
        Cell::new(""),
        Cell::new(format::money(document.principal)),
        Cell::new(format::money(document.principal)),
        Cell::new(""),
        Cell::new(""),
        Cell::new(""),
    ]));
    for entry in &document.entries {
        table.push(Row::new(vec![
            Cell::new(format::date_short(entry.date)),
            Cell::new(StatementDocument::kind_label(&entry.kind)),
            Cell::aligned(format!("#{}", entry.id), Align::Center),
            Cell::new(format::money(entry.amount)),
            Cell::new(format::money(entry.capital)),
            Cell::new(format::money(entry.interest)),
            Cell::new(format::money(entry.late_interest)),
            Cell::new(
                entry
                    .balance_after
                    .map(format::money)
                    .unwrap_or_else(|| "—".into()),
            ),
        ]));
        if !entry.extra_interest.is_zero() {
            table.push(Row::muted(vec![
                Cell::new(""),
                Cell::new("Excedente"),
                Cell::new(""),
                Cell::new(format::money(entry.extra_interest)),
                Cell::new(""),
                Cell::new(""),
                Cell::new(""),
                Cell::new(""),
            ]));
        }
        if !entry.notes.trim().is_empty() {
            table.push(Row::note(entry.notes.clone()));
        }
    }
    if document.entries.is_empty() {
        table.push(Row::muted(vec![
            Cell::new("Sin movimientos registrados a la fecha de corte."),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
        ]));
    }
    table.push(Row::total(vec![
        Cell::bold("Totales"),
        Cell::new(""),
        Cell::new(""),
        Cell::bold(format::money(document.total_paid)),
        Cell::new(""),
        Cell::new(""),
        Cell::new(""),
        Cell::bold(format::money(document.total_pending)),
    ]));
    components::table(canvas, &table);
    components::small_text(
        canvas,
        "El saldo de cada fila se reconstruye con el motor financiero a la fecha del movimiento; un guion indica que no pudo reconstruirse con exactitud. Los abonos son definitivos: el sistema elimina el registro cuando un abono se revierte, por lo que no aparecen movimientos reversados.",
        palette::MUTED,
    );
}
