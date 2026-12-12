//! Comprobante de abono: documento compacto de una sola página para el
//! cliente, correspondiente a un movimiento concreto.

use chrono::NaiveDate;
use loan_domain::money::Money;

use crate::reports::canvas::{Canvas, Chrome, RenderOptions, render};
use crate::reports::components::{self, Kpi, NoteKind, TitleBlock, Tone};
use crate::reports::format;
use crate::reports::theme::{FontStyle, palette, size};

/// Datos del abono seleccionado.
#[derive(Debug, Clone)]
pub struct ReceiptDocument {
    /// Nombre del cliente.
    pub client: String,
    /// Identificador del préstamo.
    pub loan_id: i64,
    /// Identificador del abono.
    pub payment_id: i64,
    /// Fecha del abono.
    pub payment_date: NaiveDate,
    /// Tipo registrado (`total`, `capital`, `interes`, …).
    pub kind: String,
    /// Marca temporal de generación.
    pub generated_at: String,
    /// Valor recibido.
    pub amount: Money,
    /// Aplicado a capital.
    pub capital: Money,
    /// Aplicado a interés corriente.
    pub interest: Money,
    /// Aplicado a mora.
    pub late_interest: Money,
    /// Excedente / interés extra.
    pub extra_interest: Money,
    /// Capital pendiente inmediatamente después del abono (si se pudo reconstruir).
    pub capital_after: Option<Money>,
    /// Interés pendiente inmediatamente después del abono.
    pub interest_after: Option<Money>,
    /// Mora pendiente inmediatamente después del abono.
    pub late_after: Option<Money>,
    /// Saldo total inmediatamente después del abono.
    pub total_after: Option<Money>,
    /// Observaciones registradas.
    pub notes: String,
}

impl ReceiptDocument {
    /// Etiqueta legible del tipo de abono.
    pub fn kind_label(&self) -> &str {
        match self.kind.as_str() {
            "total" => "Abono total",
            "capital" => "Abono a capital",
            "interes" | "interest" => "Abono a interés",
            "mixto" | "mixed" => "Abono mixto",
            "capital_interes" => "Capital + interés",
            "condonacion" => "Condonación",
            "otros" => "Otro movimiento",
            other => other,
        }
    }
}

/// Genera el comprobante.
pub fn render_receipt(document: &ReceiptDocument) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Comprobante de abono",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Comprobante de abono".into(),
            reference: format!(
                "Préstamo #{} · Abono #{}",
                document.loan_id, document.payment_id
            ),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose(canvas, document))
}

fn compose(canvas: &mut Canvas, document: &ReceiptDocument) {
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: "Comprobante de pago".into(),
            title: "Comprobante de abono".into(),
            subtitle: format!("Cliente: {}", document.client),
            meta: vec![
                ("Préstamo".into(), format!("#{}", document.loan_id)),
                ("Comprobante".into(), format!("#{}", document.payment_id)),
                (
                    "Fecha del abono".into(),
                    format::date_long(document.payment_date),
                ),
            ],
        },
    );

    // Valor recibido en grande.
    let top = canvas.cursor();
    let left = canvas.left();
    let width = canvas.content_width();
    canvas.rect(left, top, width, 22.0, palette::SURFACE);
    canvas.rect(left, top, 1.4, 22.0, palette::BRAND);
    canvas.text_at(
        "VALOR RECIBIDO",
        left + 5.0,
        top + 4.0,
        size::MICRO,
        FontStyle::Bold,
        palette::MUTED,
    );
    canvas.text_at(
        &format::money(document.amount),
        left + 5.0,
        top + 7.6,
        22.0,
        FontStyle::Bold,
        palette::INK,
    );
    canvas.text_at(
        document.kind_label(),
        left + 5.0,
        top + 17.0,
        size::SMALL,
        FontStyle::Regular,
        palette::MUTED,
    );
    canvas.advance(26.0);

    // Distribución del abono.
    components::section(canvas, Some("01"), "Aplicación del abono");
    let mut table = components::Table::new(vec![
        components::Column::text("Concepto", 140.0),
        components::Column::number("Valor", 40.0),
    ]);
    let mut push = |label: &str, value: Money| {
        table.push(components::Row::new(vec![
            components::Cell::new(label),
            components::Cell::new(format::money(value)),
        ]));
    };
    push("Capital", document.capital);
    push("Interés corriente", document.interest);
    push("Interés de mora", document.late_interest);
    push("Excedente / interés extra", document.extra_interest);
    table.push(components::Row::total(vec![
        components::Cell::bold("Total recibido"),
        components::Cell::bold(format::money(document.amount)),
    ]));
    components::table(canvas, &table);

    // Saldo después del abono.
    components::section(canvas, Some("02"), "Saldo del préstamo después del abono");
    match (
        document.capital_after,
        document.interest_after,
        document.late_after,
        document.total_after,
    ) {
        (Some(capital), Some(interest), Some(late), Some(total)) => {
            let mut kpis = vec![
                Kpi::new("Capital pendiente", format::money(capital)),
                Kpi::new("Interés pendiente", format::money(interest)),
            ];
            if !late.is_zero() {
                kpis.push(Kpi::new("Mora pendiente", format::money(late)).tone(Tone::Danger));
            }
            kpis.push(Kpi::new("Saldo total", format::money(total)).tone(Tone::Brand));
            let columns = kpis.len();
            components::kpi_grid(canvas, &kpis, columns);
            components::small_text(
                canvas,
                &format!(
                    "Saldo reconstruido a la fecha del abono ({}), no el saldo actual del préstamo.",
                    format::date_short(document.payment_date)
                ),
                palette::MUTED,
            );
        }
        _ => {
            components::note(
                canvas,
                NoteKind::Info,
                "Saldo histórico no disponible",
                "No fue posible reconstruir con exactitud el saldo inmediatamente posterior a este abono; por eso se omite en lugar de mostrar una cifra incorrecta.",
            );
        }
    }

    if !document.notes.trim().is_empty() {
        components::section(canvas, Some("03"), "Observaciones");
        components::paragraph(canvas, &document.notes, palette::BODY);
    }

    components::gap(canvas, 2.0);
    components::note(
        canvas,
        NoteKind::Legal,
        "Naturaleza del documento",
        "Comprobante informativo del movimiento registrado en el sistema. No es una factura ni un documento tributario. Los valores provienen del mismo motor financiero que calcula el préstamo.",
    );
    components::signature_lines(
        canvas,
        "Recibido por el cliente",
        "Entregado por el negocio",
    );
}
