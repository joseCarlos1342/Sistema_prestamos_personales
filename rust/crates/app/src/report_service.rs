//! Generación de documentos PDF (comprobantes, estados de cuenta e informes de
//! cartera) con `genpdf` y fuentes DejaVu embebidas en el binario.
//!
//! Todos los importes se reciben ya formateados por la capa que llama, para no
//! duplicar reglas de redondeo. Los documentos tienen título, metadatos, filas
//! con etiqueta/valor y total opcional; el pie explica su origen.

use genpdf::fonts::{FontData, FontFamily};
use genpdf::{Document, Element, SimplePageDecorator, elements, style};

use crate::error::AppError;

const FONT_REGULAR: &[u8] = include_bytes!("../assets/fonts/LiberationSans-Regular.ttf");
const FONT_BOLD: &[u8] = include_bytes!("../assets/fonts/LiberationSans-Bold.ttf");
const FONT_ITALIC: &[u8] = include_bytes!("../assets/fonts/LiberationSans-Italic.ttf");
const FONT_BOLD_ITALIC: &[u8] = include_bytes!("../assets/fonts/LiberationSans-BoldItalic.ttf");

/// Par etiqueta/valor de un documento.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReportRow {
    pub label: String,
    pub value: String,
}

impl ReportRow {
    pub fn new(label: impl Into<String>, value: impl Into<String>) -> Self {
        Self {
            label: label.into(),
            value: value.into(),
        }
    }
}

/// Documento a renderizar.
#[derive(Debug, Clone)]
pub struct Report {
    pub title: String,
    pub subtitle: String,
    pub generated_at: String,
    pub metadata: Vec<ReportRow>,
    pub rows: Vec<ReportRow>,
    pub total: Option<ReportRow>,
    pub footer: String,
}

impl Report {
    pub fn new(title: impl Into<String>, subtitle: impl Into<String>) -> Self {
        Self {
            title: title.into(),
            subtitle: subtitle.into(),
            generated_at: String::new(),
            metadata: Vec::new(),
            rows: Vec::new(),
            total: None,
            footer: "Documento generado automáticamente por el sistema de gestión de préstamos."
                .into(),
        }
    }
}

fn font(
    bytes: &[u8],
    builtin: printpdf::types::plugins::graphics::two_dimensional::font::BuiltinFont,
) -> Result<FontData, AppError> {
    // Se usan las fuentes estándar de PDF (no embebidas) con métricas de
    // Liberation Sans: PDFs de pocos KB y compatibles con cualquier lector.
    FontData::new(bytes.to_vec(), Some(builtin))
        .map_err(|error| AppError::Business(format!("fuente PDF inválida: {error}")))
}

/// Familia de fuentes del documento (Helvetica estándar con métricas de
/// Liberation Sans).
pub fn font_family() -> Result<FontFamily<FontData>, AppError> {
    use printpdf::types::plugins::graphics::two_dimensional::font::BuiltinFont;
    Ok(FontFamily {
        regular: font(FONT_REGULAR, BuiltinFont::Helvetica)?,
        bold: font(FONT_BOLD, BuiltinFont::HelveticaBold)?,
        italic: font(FONT_ITALIC, BuiltinFont::HelveticaOblique)?,
        bold_italic: font(FONT_BOLD_ITALIC, BuiltinFont::HelveticaBoldOblique)?,
    })
}

fn push_row(table: &mut elements::TableLayout, label: &str, value: &str) -> Result<(), AppError> {
    let mut row = table.row();
    row.push_element(elements::Paragraph::new(label));
    row.push_element(elements::Paragraph::new(value));
    row.push().map_err(pdf_error)
}

fn pdf_error(error: genpdf::error::Error) -> AppError {
    AppError::Business(format!("error generando PDF: {error}"))
}

/// Renderiza un documento a bytes PDF.
pub fn render(report: &Report) -> Result<Vec<u8>, AppError> {
    let mut document = Document::new(font_family()?);
    document.set_title(&report.title);
    document.set_font_size(10);
    document.set_line_spacing(1.2);
    let mut decorator = SimplePageDecorator::new();
    decorator.set_margins(15);
    document.set_page_decorator(decorator);
    document.set_minimal_conformance();

    document.push(
        elements::Paragraph::new(report.title.clone())
            .styled(style::Style::new().bold().with_font_size(18)),
    );
    if !report.subtitle.is_empty() {
        document.push(
            elements::Paragraph::new(report.subtitle.clone())
                .styled(style::Style::new().with_font_size(12)),
        );
    }
    if !report.generated_at.is_empty() {
        document.push(
            elements::Paragraph::new(format!("Generado: {}", report.generated_at))
                .styled(style::Style::new().italic().with_font_size(8)),
        );
    }
    document.push(elements::Break::new(2));

    if !report.metadata.is_empty() {
        let mut table = elements::TableLayout::new(vec![1, 2]);
        for row in &report.metadata {
            push_row(&mut table, &row.label, &row.value)?;
        }
        document.push(table);
        document.push(elements::Break::new(2));
    }

    if !report.rows.is_empty() {
        let mut table = elements::TableLayout::new(vec![3, 2]);
        for row in &report.rows {
            push_row(&mut table, &row.label, &row.value)?;
        }
        document.push(table);
    }

    if let Some(total) = &report.total {
        document.push(elements::Break::new(1));
        let mut table = elements::TableLayout::new(vec![3, 2]);
        push_row(&mut table, &total.label, &total.value)?;
        document.push(table.styled(style::Style::new().bold()));
    }

    if !report.footer.is_empty() {
        document.push(elements::Break::new(3));
        document.push(
            elements::Paragraph::new(report.footer.clone())
                .styled(style::Style::new().italic().with_font_size(8)),
        );
    }

    let mut output = Vec::new();
    document.render(&mut output).map_err(pdf_error)?;
    Ok(output)
}

/// Comprobante de un abono.
pub struct Receipt {
    pub client: String,
    pub loan_id: i64,
    pub payment_id: Option<i64>,
    pub date: String,
    pub amount: String,
    pub capital: String,
    pub interest: String,
    pub extra_interest: String,
    pub remaining: String,
    pub notes: String,
}

/// Genera el comprobante de abono.
pub fn payment_receipt(receipt: &Receipt, generated_at: &str) -> Result<Vec<u8>, AppError> {
    let mut report = Report::new(
        "Comprobante de abono",
        format!("Cliente: {}", receipt.client),
    );
    report.generated_at = generated_at.to_string();
    report.metadata = vec![
        ReportRow::new("Préstamo", format!("#{}", receipt.loan_id)),
        ReportRow::new(
            "Comprobante",
            receipt
                .payment_id
                .map(|id| format!("#{id}"))
                .unwrap_or_else(|| "—".into()),
        ),
        ReportRow::new("Fecha del abono", &receipt.date),
    ];
    report.rows = vec![
        ReportRow::new("Monto", &receipt.amount),
        ReportRow::new("Aplicado a capital", &receipt.capital),
        ReportRow::new("Aplicado a interés", &receipt.interest),
        ReportRow::new("Excedente (interés extra)", &receipt.extra_interest),
    ];
    report.total = Some(ReportRow::new("Saldo tras el abono", &receipt.remaining));
    if !receipt.notes.is_empty() {
        report.rows.push(ReportRow::new("Notas", &receipt.notes));
    }
    render(&report)
}

/// Fila de abono para un estado de cuenta.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StatementEntry {
    pub date: String,
    pub kind: String,
    pub amount: String,
    pub capital: String,
    pub interest: String,
}

/// Estado de cuenta de un préstamo.
pub struct Statement {
    pub client: String,
    pub loan_id: i64,
    pub start_date: String,
    pub principal: String,
    pub rate_percent: String,
    pub capital_pending: String,
    pub interest_pending: String,
    /// Mora pendiente (vacío si no hay).
    pub late_interest_pending: String,
    pub total_pending: String,
    pub entries: Vec<StatementEntry>,
}

/// Genera el estado de cuenta.
pub fn loan_statement(statement: &Statement, generated_at: &str) -> Result<Vec<u8>, AppError> {
    let mut report = Report::new("Estado de cuenta", format!("Cliente: {}", statement.client));
    report.generated_at = generated_at.to_string();
    report.metadata = vec![
        ReportRow::new("Préstamo", format!("#{}", statement.loan_id)),
        ReportRow::new("Fecha de otorgamiento", &statement.start_date),
        ReportRow::new("Monto original", &statement.principal),
        ReportRow::new("Tasa mensual", format!("{} %", statement.rate_percent)),
    ];
    for entry in &statement.entries {
        report.rows.push(ReportRow::new(
            format!("{} · {}", entry.date, entry.kind),
            format!(
                "{} (capital {} · interés {})",
                entry.amount, entry.capital, entry.interest
            ),
        ));
    }
    report.total = Some(ReportRow::new(
        "Saldo pendiente",
        format!(
            "{} (capital {} + interés {}{})",
            statement.total_pending,
            statement.capital_pending,
            statement.interest_pending,
            if statement.late_interest_pending.is_empty() {
                String::new()
            } else {
                format!(" + mora {}", statement.late_interest_pending)
            }
        ),
    ));
    render(&report)
}

/// Fila del informe de cartera.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PortfolioRow {
    pub loan_id: i64,
    pub client: String,
    pub status: String,
    pub principal: String,
    pub pending: String,
}

/// Informe agregado de la cartera.
pub struct PortfolioReport {
    pub rows: Vec<PortfolioRow>,
    pub total_lent: String,
    pub total_pending: String,
    pub active: i64,
    pub paid: i64,
    pub overdue: i64,
}

/// Genera el informe de cartera.
pub fn portfolio_report(
    report_data: &PortfolioReport,
    generated_at: &str,
) -> Result<Vec<u8>, AppError> {
    let mut report = Report::new("Informe de cartera", "Resumen de préstamos");
    report.generated_at = generated_at.to_string();
    report.metadata = vec![
        ReportRow::new("Préstamos activos", report_data.active.to_string()),
        ReportRow::new("Préstamos pagados", report_data.paid.to_string()),
        ReportRow::new("Préstamos en mora", report_data.overdue.to_string()),
        ReportRow::new("Capital prestado", &report_data.total_lent),
    ];
    for row in &report_data.rows {
        report.rows.push(ReportRow::new(
            format!("#{} · {} ({})", row.loan_id, row.client, row.status),
            format!("prestado {} · pendiente {}", row.principal, row.pending),
        ));
    }
    report.total = Some(ReportRow::new(
        "Total pendiente",
        &report_data.total_pending,
    ));
    render(&report)
}

/// Fila del informe de cliente.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ClientLoanRow {
    pub loan_id: i64,
    pub date: String,
    pub status: String,
    pub principal: String,
    pub pending: String,
}

/// Informe de un cliente con su historial de préstamos.
pub struct ClientReport {
    pub client: String,
    pub score: i32,
    pub level: String,
    pub risk: String,
    pub active_loans: i64,
    pub finished_loans: i64,
    pub total_paid: String,
    pub total_pending: String,
    pub loans: Vec<ClientLoanRow>,
}

/// Genera el informe de cliente.
pub fn client_report(report: &ClientReport, generated_at: &str) -> Result<Vec<u8>, AppError> {
    let mut document = Report::new(
        "Informe de cliente",
        format!(
            "{} · puntaje {} ({})",
            report.client, report.score, report.level
        ),
    );
    document.generated_at = generated_at.to_string();
    document.metadata = vec![
        ReportRow::new("Categoría de riesgo", &report.risk),
        ReportRow::new("Préstamos activos", report.active_loans.to_string()),
        ReportRow::new("Préstamos finalizados", report.finished_loans.to_string()),
        ReportRow::new("Total abonado histórico", &report.total_paid),
    ];
    for row in &report.loans {
        document.rows.push(ReportRow::new(
            format!("#{} · {} ({})", row.loan_id, row.date, row.status),
            format!("prestado {} · pendiente {}", row.principal, row.pending),
        ));
    }
    document.total = Some(ReportRow::new(
        "Saldo pendiente total",
        &report.total_pending,
    ));
    render(&document)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn text_of(pdf: &[u8]) -> String {
        let document = lopdf::Document::load_mem(pdf).expect("PDF válido");
        let pages: Vec<u32> = document.get_pages().keys().copied().collect();
        let raw = document.extract_text(&pages).unwrap_or_default();
        // La extracción separa las palabras por posicionamiento: se colapsan
        // los espacios para comparar contenido.
        raw.split_whitespace().collect::<Vec<_>>().join(" ")
    }

    #[test]
    fn report_renders_valid_pdf_with_text() {
        let mut report = Report::new("Comprobante de prueba", "Cliente: Ana Pérez");
        report.generated_at = "2026-12-08 10:00".into();
        report.metadata = vec![ReportRow::new("Préstamo", "#7")];
        report.rows = vec![
            ReportRow::new("Monto", "1.234,56"),
            ReportRow::new("Aplicado a capital", "1.000,00"),
        ];
        report.total = Some(ReportRow::new("Saldo", "234,56"));
        let pdf = render(&report).unwrap();
        assert!(pdf.starts_with(b"%PDF"));
        let text = text_of(&pdf);
        assert!(
            text.contains("Comprobante de prueba"),
            "texto extraído: {text}"
        );
        assert!(text.contains("1.234,56"));
        assert!(text.contains("234,56"));
    }

    #[test]
    fn receipt_includes_all_amounts() {
        let receipt = Receipt {
            client: "Ana Pérez".into(),
            loan_id: 3,
            payment_id: Some(9),
            date: "2024-01-31".into(),
            amount: "$100,00".into(),
            capital: "$70,00".into(),
            interest: "$30,00".into(),
            extra_interest: "$0,00".into(),
            remaining: "$930,00".into(),
            notes: "Abono parcial".into(),
        };
        let pdf = payment_receipt(&receipt, "2026-12-08").unwrap();
        let text = text_of(&pdf);
        for expected in [
            "Comprobante de abono",
            "Ana Pérez",
            "#3",
            "100,00",
            "70,00",
            "30,00",
            "930,00",
            "Abono parcial",
        ] {
            assert!(text.contains(expected), "falta {expected} en: {text}");
        }
    }

    #[test]
    fn long_documents_paginate() {
        let mut report = Report::new("Informe largo", "");
        for index in 0..120 {
            report.rows.push(ReportRow::new(
                format!("Fila {index}"),
                format!("Valor {index}"),
            ));
        }
        let pdf = render(&report).unwrap();
        let document = lopdf::Document::load_mem(&pdf).unwrap();
        assert!(
            document.get_pages().len() > 1,
            "debe paginar en varias hojas"
        );
        let text = text_of(&pdf);
        assert!(text.contains("Fila 0"));
        assert!(text.contains("Fila 119"));
    }

    #[test]
    fn receipt_without_id_or_notes() {
        let receipt = Receipt {
            client: "Ana".into(),
            loan_id: 1,
            payment_id: None,
            date: "2024-01-31".into(),
            amount: "$10,00".into(),
            capital: "$10,00".into(),
            interest: "$0,00".into(),
            extra_interest: "$0,00".into(),
            remaining: "$990,00".into(),
            notes: String::new(),
        };
        let text = text_of(&payment_receipt(&receipt, "2026-12-08").unwrap());
        assert!(text.contains("Comprobante de abono"));
        assert!(!text.contains("Notas"));
    }

    #[test]
    fn report_without_footer_still_renders() {
        let mut report = Report::new("Sin pie", "");
        report.footer = String::new();
        let pdf = render(&report).unwrap();
        assert!(pdf.starts_with(b"%PDF"));
    }

    #[test]
    fn statement_with_late_interest() {
        let statement = Statement {
            client: "Beto".into(),
            loan_id: 2,
            start_date: "2024-01-01".into(),
            principal: "$1.000,00".into(),
            rate_percent: "3,00".into(),
            capital_pending: "$500,00".into(),
            interest_pending: "$15,00".into(),
            late_interest_pending: "$7,00".into(),
            total_pending: "$522,00".into(),
            entries: Vec::new(),
        };
        let text = text_of(&loan_statement(&statement, "2026-12-08").unwrap());
        assert!(text.contains("mora"));
        assert!(text.contains("7,00"));
    }

    #[test]
    fn client_report_lists_loans() {
        let report = ClientReport {
            client: "Ana".into(),
            score: 700,
            level: "Bueno".into(),
            risk: "BAJO".into(),
            active_loans: 1,
            finished_loans: 2,
            total_paid: "$100,00".into(),
            total_pending: "$50,00".into(),
            loans: vec![ClientLoanRow {
                loan_id: 1,
                date: "2024-01-01".into(),
                status: "activo".into(),
                principal: "$1.000,00".into(),
                pending: "$50,00".into(),
            }],
        };
        let text = text_of(&client_report(&report, "2026-12-08").unwrap());
        assert!(text.contains("Informe de cliente"));
        assert!(text.contains("50,00"));
    }

    #[test]
    fn statement_and_portfolio_render() {
        let statement = Statement {
            client: "Beto".into(),
            loan_id: 1,
            start_date: "2024-01-01".into(),
            principal: "$1.000,00".into(),
            rate_percent: "3,00".into(),
            capital_pending: "$500,00".into(),
            interest_pending: "$15,00".into(),
            late_interest_pending: String::new(),
            total_pending: "$515,00".into(),
            entries: vec![StatementEntry {
                date: "2024-01-31".into(),
                kind: "total".into(),
                amount: "$100,00".into(),
                capital: "$70,00".into(),
                interest: "$30,00".into(),
            }],
        };
        let text = text_of(&loan_statement(&statement, "2026-12-08").unwrap());
        assert!(text.contains("Estado de cuenta"));
        assert!(text.contains("515,00"));
        assert!(!text.contains("mora"));

        let portfolio = PortfolioReport {
            rows: vec![PortfolioRow {
                loan_id: 1,
                client: "Ana".into(),
                status: "activo".into(),
                principal: "$1.000,00".into(),
                pending: "$1.030,00".into(),
            }],
            total_lent: "$1.000,00".into(),
            total_pending: "$1.030,00".into(),
            active: 1,
            paid: 0,
            overdue: 1,
        };
        let text = text_of(&portfolio_report(&portfolio, "2026-12-08").unwrap());
        assert!(text.contains("Informe de cartera"));
        assert!(text.contains("1.030,00"));
    }
}
