//! Documentos de refinanciamiento en sus dos momentos:
//!
//! - **Propuesta**: simulación previa; informa sin ejecutar nada.
//! - **Comprobante**: constancia de una operación ya realizada.
//!
//! La distinción es explícita en la portada y en las notas de cada documento.

use chrono::NaiveDate;
use loan_domain::entities::Frequency;
use loan_domain::money::{Money, Rate};

use crate::reports::canvas::{Canvas, Chrome, RenderOptions, render};
use crate::reports::components::{self, Cell, Column, Kpi, NoteKind, Row, Table, TitleBlock, Tone};
use crate::reports::format;
use crate::reports::theme::palette;

/// Propuesta previa a la operación.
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

/// Comprobante de una operación realizada.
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

/// Genera la propuesta de refinanciamiento.
pub fn render_proposal(document: &RefinancingProposal) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Propuesta de refinanciamiento",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Propuesta de refinanciamiento".into(),
            reference: format!("Préstamo #{} · Propuesta", document.loan_id),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose_proposal(canvas, document))
}

/// Genera el comprobante de refinanciamiento.
pub fn render_receipt(document: &RefinancingReceipt) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Comprobante de refinanciamiento",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Comprobante de refinanciamiento".into(),
            reference: format!(
                "Operación #{} · Préstamo #{} → #{}",
                document.id, document.original_id, document.new_id
            ),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose_receipt(canvas, document))
}

fn compose_proposal(canvas: &mut Canvas, document: &RefinancingProposal) {
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: "Propuesta de refinanciamiento".into(),
            title: format!("Préstamo #{}", document.loan_id),
            subtitle: format!(
                "Cliente: {}. Simulación informativa: no modifica el préstamo.",
                document.client
            ),
            meta: vec![
                ("Fecha".into(), format::date_long(document.cutoff)),
                (
                    "Frecuencia propuesta".into(),
                    format::frequency_label(document.frequency).into(),
                ),
            ],
        },
    );

    components::section(canvas, Some("01"), "Resumen de la propuesta");
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Saldo actual", format::money(document.total_pending)).hint(
                if document.include_interest {
                    "Capital + interés pendiente"
                } else {
                    "Solo capital pendiente"
                },
            ),
            Kpi::new("Capital adicional", format::money(document.additional)).tone(Tone::Warning),
            Kpi::new("Nuevo capital", format::money(document.new_total)).tone(Tone::Brand),
            Kpi::new(
                "Nueva cuota estimada",
                document
                    .new_installment
                    .map(format::money)
                    .unwrap_or_else(|| "—".into()),
            )
            .tone(Tone::Success),
        ],
        4,
    );

    components::section(canvas, Some("02"), "Comparación de condiciones");
    let mut table = Table::new(vec![
        Column::text("Concepto", 70.0),
        Column::text("Situación actual", 40.0),
        Column::text("Propuesta", 40.0),
        Column::text("Diferencia", 33.9),
    ]);
    table.push(Row::new(vec![
        Cell::new("Capital"),
        Cell::new(format::money(document.capital)),
        Cell::new(format::money(document.new_total)),
        Cell::new(format::money(document.new_total - document.capital)),
    ]));
    table.push(Row::new(vec![
        Cell::new("Interés pendiente"),
        Cell::new(format::money(document.interest)),
        Cell::new(if document.include_interest {
            "Incluido en el nuevo capital".to_string()
        } else {
            "No incluido".to_string()
        }),
        Cell::new(""),
    ]));
    table.push(Row::new(vec![
        Cell::new("Tasa mensual"),
        Cell::new(format::rate_percent(document.current_rate)),
        Cell::new(format::rate_percent(document.new_rate)),
        Cell::new(format::percent(
            document.rate_difference.value() * rust_decimal::Decimal::ONE_HUNDRED,
        )),
    ]));
    table.push(Row::new(vec![
        Cell::new("Plazo"),
        Cell::new("—"),
        Cell::new(
            document
                .installments
                .map(|value| format!("{value} cuotas"))
                .unwrap_or_else(|| "—".into()),
        ),
        Cell::new(""),
    ]));
    table.push(Row::new(vec![
        Cell::new("Frecuencia"),
        Cell::new("—"),
        Cell::new(format::frequency_label(document.frequency)),
        Cell::new(""),
    ]));
    components::table(canvas, &table);

    components::total_banner(
        canvas,
        "Ahorro estimado en intereses",
        &format::money(document.estimated_saving),
        "Estimación del motor financiero comparando el costo del plan actual con el propuesto; no es una garantía.",
    );

    if !document.notes.trim().is_empty() {
        components::section(canvas, Some("03"), "Observaciones");
        components::paragraph(canvas, &document.notes, palette::BODY);
    }

    components::note(
        canvas,
        NoteKind::Warning,
        "Esta propuesta no ejecuta la operación",
        "El refinanciamiento solo se aplica cuando se confirma en la pantalla correspondiente. Las condiciones definitivas del nuevo préstamo quedan registradas al ejecutarlo. El ahorro estimado depende de que se mantenga el plazo y la tasa propuestos.",
    );
}

fn compose_receipt(canvas: &mut Canvas, document: &RefinancingReceipt) {
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: "Operación realizada".into(),
            title: "Comprobante de refinanciamiento".into(),
            subtitle: format!("Cliente: {}", document.client),
            meta: vec![
                ("Operación".into(), format!("#{}", document.id)),
                ("Fecha".into(), format::date_text(&document.date)),
                ("Usuario".into(), document.user.clone()),
            ],
        },
    );

    components::section(canvas, Some("01"), "Resultado de la operación");
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Saldo previo", format::money(document.previous_balance))
                .hint("Capital + interés al refinanciar"),
            Kpi::new("Capital adicional", format::money(document.additional)).tone(Tone::Warning),
            Kpi::new("Nuevo capital total", format::money(document.new_total)).tone(Tone::Brand),
            Kpi::new(
                "Nueva tasa mensual",
                format::rate_percent(document.new_rate),
            )
            .tone(Tone::Success),
        ],
        4,
    );

    components::section(canvas, Some("02"), "Composición del nuevo capital");
    let mut table = Table::new(vec![
        Column::text("Concepto", 130.0),
        Column::number("Valor", 53.9),
    ]);
    table.push(Row::new(vec![
        Cell::new("Saldo pendiente del préstamo original"),
        Cell::new(format::money(document.previous_balance)),
    ]));
    if !document.original_interest.is_zero() {
        table.push(Row::new(vec![
            Cell::new("Interés incluido en la base"),
            Cell::new(format::money(document.original_interest)),
        ]));
    }
    table.push(Row::new(vec![
        Cell::new("Capital adicional desembolsado"),
        Cell::new(format::money(document.additional)),
    ]));
    table.push(Row::total(vec![
        Cell::bold("Nuevo capital total"),
        Cell::bold(format::money(document.new_total)),
    ]));
    components::table(canvas, &table);

    components::section(canvas, Some("03"), "Condiciones resultantes");
    components::definition_grid(
        canvas,
        &[
            (
                "Tasa anterior".into(),
                document
                    .original_rate
                    .map(format::rate_percent)
                    .unwrap_or_else(|| "—".into()),
            ),
            ("Tasa nueva".into(), format::rate_percent(document.new_rate)),
            (
                "Diferencia de tasa".into(),
                format::percent(
                    document.rate_difference.value() * rust_decimal::Decimal::ONE_HUNDRED,
                ),
            ),
            (
                "Cuotas".into(),
                document
                    .installments
                    .map(|value| value.to_string())
                    .unwrap_or_else(|| "—".into()),
            ),
            (
                "Frecuencia".into(),
                format::frequency_label(document.frequency).into(),
            ),
            ("Ahorro estimado".into(), format::money(document.saving)),
        ],
        3,
    );

    if !document.notes.trim().is_empty() {
        components::section(canvas, Some("04"), "Observaciones");
        components::paragraph(canvas, &document.notes, palette::BODY);
    }

    components::note(
        canvas,
        NoteKind::Success,
        "Operación registrada",
        &format!(
            "El préstamo #{} fue refinanciado en el préstamo #{} y el original quedó cerrado como refinanciado. Este comprobante refleja la operación almacenada y puede revertirse desde el historial de refinanciamientos.",
            document.original_id, document.new_id
        ),
    );
    components::signature_lines(canvas, "Firma del cliente", "Firma del negocio");
}

#[cfg(test)]
mod tests {
    use super::*;

    fn date(y: i32, m: u32, d: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, d).unwrap()
    }

    fn money(text: &str) -> Money {
        Money::parse(text).unwrap()
    }

    #[test]
    fn renders_proposal_and_receipt_as_pdf() {
        let proposal = RefinancingProposal {
            loan_id: 7,
            client: "Ana Pérez".into(),
            cutoff: date(2026, 12, 11),
            generated_at: "2026-12-11 10:00:00".into(),
            capital: money("1000"),
            interest: money("120"),
            total_pending: money("1120"),
            additional: money("100"),
            new_total: money("1220"),
            current_rate: Rate::new(rust_decimal::Decimal::new(3, 2)),
            new_rate: Rate::new(rust_decimal::Decimal::new(25, 3)),
            new_installment: Some(money("200")),
            rate_difference: Rate::new(rust_decimal::Decimal::new(5, 3)),
            estimated_saving: money("30"),
            installments: Some(6),
            frequency: Frequency::Monthly,
            include_interest: true,
            notes: "Propuesta".into(),
        };
        let bytes = render_proposal(&proposal).unwrap();
        assert!(bytes.starts_with(b"%PDF"));
        assert!(bytes.len() > 1000);

        let receipt = RefinancingReceipt {
            id: 3,
            date: "2026-12-11".into(),
            user: "admin".into(),
            client: "Ana Pérez".into(),
            original_id: 7,
            new_id: 8,
            previous_balance: money("1120"),
            original_interest: money("120"),
            additional: money("100"),
            new_total: money("1220"),
            original_rate: Some(Rate::new(rust_decimal::Decimal::new(3, 2))),
            new_rate: Rate::new(rust_decimal::Decimal::new(25, 3)),
            installments: Some(6),
            frequency: Frequency::Biweekly,
            saving: money("30"),
            rate_difference: Rate::new(rust_decimal::Decimal::new(5, 3)),
            notes: "Comprobante".into(),
            generated_at: "2026-12-11 10:00:00".into(),
        };
        let bytes = render_receipt(&receipt).unwrap();
        assert!(bytes.starts_with(b"%PDF"));
        assert!(bytes.len() > 1000);
    }
}
