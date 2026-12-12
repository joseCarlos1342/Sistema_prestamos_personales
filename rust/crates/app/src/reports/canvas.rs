//! Lienzo de composición: flujo vertical con saltos de página, cabecera y pie
//! repetidos y numeración "Página X de Y".
//!
//! La generación es de dos pasadas: la primera cuenta páginas sin dibujar y la
//! segunda compone el PDF definitivo con el total conocido. El contenido se
//! dibuja con operaciones vectoriales de `printpdf` (texto, rectángulos y
//! líneas) usando las fuentes estándar de PDF: archivos pequeños y
//! compatibles con cualquier lector.

use std::io::BufWriter;

use printpdf::indices::{PdfLayerIndex, PdfPageIndex};
use printpdf::{
    BuiltinFont, IndirectFontRef, Line, Mm, PdfDocumentReference, PdfLayerReference, Point,
};

use super::text::{Metrics, PT_TO_MM};
use super::theme::{FontStyle, Margins, Rgb8, page, palette, size};

/// Fuentes del documento (referencias a las fuentes estándar de PDF).
pub struct Fonts {
    regular: IndirectFontRef,
    bold: IndirectFontRef,
    italic: IndirectFontRef,
    bold_italic: IndirectFontRef,
}

impl Fonts {
    fn load(doc: &PdfDocumentReference) -> Self {
        let font = |builtin| {
            doc.add_builtin_font(builtin)
                .expect("las fuentes estándar de PDF siempre están disponibles")
        };
        Self {
            regular: font(BuiltinFont::Helvetica),
            bold: font(BuiltinFont::HelveticaBold),
            italic: font(BuiltinFont::HelveticaOblique),
            bold_italic: font(BuiltinFont::HelveticaBoldOblique),
        }
    }

    fn get(&self, style: FontStyle) -> &IndirectFontRef {
        match style {
            FontStyle::Regular => &self.regular,
            FontStyle::Bold => &self.bold,
            FontStyle::Italic => &self.italic,
            FontStyle::BoldItalic => &self.bold_italic,
        }
    }
}

/// Textos fijos de cabecera y pie.
#[derive(Debug, Clone, Default)]
pub struct Chrome {
    /// Marca del sistema (cabecera izquierda).
    pub brand: String,
    /// Nombre del documento (cabecera derecha).
    pub document: String,
    /// Referencia del documento (pie izquierdo).
    pub reference: String,
    /// Fecha de generación (pie izquierdo).
    pub generated_at: String,
}

/// Opciones de renderizado.
#[derive(Debug, Clone)]
pub struct RenderOptions {
    /// Título interno del PDF (metadatos).
    pub title: String,
    /// Márgenes.
    pub margins: Margins,
    /// Cabecera y pie.
    pub chrome: Chrome,
}

impl RenderOptions {
    /// Opciones con márgenes por defecto.
    pub fn new(title: impl Into<String>, chrome: Chrome) -> Self {
        Self {
            title: title.into(),
            margins: Margins::default(),
            chrome,
        }
    }
}

/// Lienzo de una página mientras se compone.
pub struct Canvas<'a> {
    doc: PdfDocumentReference,
    fonts: &'a Fonts,
    metrics: &'a Metrics,
    page: PdfPageIndex,
    layer: PdfLayerIndex,
    page_number: u32,
    total_pages: Option<u32>,
    drawing: bool,
    y: f64,
    margins: Margins,
    chrome: Chrome,
}

impl<'a> Canvas<'a> {
    /// Coordenada inferior del área de contenido (desde el borde superior).
    fn bottom_limit(&self) -> f64 {
        page::LETTER_HEIGHT - self.margins.bottom
    }

    /// Alto útil del área de contenido.
    pub fn content_height(&self) -> f64 {
        page::LETTER_HEIGHT - self.margins.top - self.margins.bottom
    }

    /// Ancho útil del área de contenido.
    pub fn content_width(&self) -> f64 {
        page::LETTER_WIDTH - self.margins.left - self.margins.right
    }

    /// Borde izquierdo del contenido.
    pub fn left(&self) -> f64 {
        self.margins.left
    }

    /// Margen derecho del contenido (coordenada final).
    pub fn right(&self) -> f64 {
        page::LETTER_WIDTH - self.margins.right
    }

    /// Posición vertical actual (desde arriba).
    pub fn cursor(&self) -> f64 {
        self.y
    }

    /// Espacio vertical disponible antes del pie de página.
    pub fn remaining(&self) -> f64 {
        self.bottom_limit() - self.y
    }

    /// Indica si el cursor está al inicio del área de contenido.
    pub fn at_page_top(&self) -> bool {
        (self.y - self.margins.top).abs() < 0.01
    }

    /// Número de página actual.
    pub fn page_number(&self) -> u32 {
        self.page_number
    }

    /// Métricas de texto.
    pub fn metrics(&self) -> &Metrics {
        self.metrics
    }

    fn layer(&self) -> PdfLayerReference {
        self.doc.get_page(self.page).get_layer(self.layer)
    }

    fn new_page(&mut self) {
        let (page, layer) =
            self.doc
                .add_page(Mm(page::LETTER_WIDTH), Mm(page::LETTER_HEIGHT), "Contenido");
        self.page = page;
        self.layer = layer;
        self.page_number += 1;
        self.y = self.margins.top;
        self.draw_chrome();
    }

    /// Cabecera y pie de la página actual.
    fn draw_chrome(&mut self) {
        if !self.drawing {
            return;
        }
        let left = self.margins.left;
        let right = self.right();
        if !self.chrome.brand.is_empty() {
            self.text_at(
                &self.chrome.brand.clone(),
                left,
                9.0,
                size::SMALL,
                FontStyle::Bold,
                palette::BRAND,
            );
        }
        if !self.chrome.document.is_empty() {
            let document = self.chrome.document.clone();
            let width = self
                .metrics
                .width_mm(&document, size::SMALL, FontStyle::Regular);
            self.text_at(
                &document,
                right - width,
                9.0,
                size::SMALL,
                FontStyle::Regular,
                palette::MUTED,
            );
        }
        self.hline(left, right, 14.2, palette::BORDER, 0.25);

        // Pie.
        let footer_top = page::LETTER_HEIGHT - 12.6;
        self.hline(left, right, footer_top, palette::BORDER, 0.25);
        let footer = match (
            self.chrome.reference.is_empty(),
            self.chrome.generated_at.is_empty(),
        ) {
            (false, false) => format!(
                "{} · Generado {}",
                self.chrome.reference, self.chrome.generated_at
            ),
            (false, true) => self.chrome.reference.clone(),
            (true, false) => format!("Generado {}", self.chrome.generated_at),
            (true, true) => String::new(),
        };
        if !footer.is_empty() {
            self.text_at(
                &footer,
                left,
                footer_top + 1.6,
                size::MICRO,
                FontStyle::Regular,
                palette::MUTED,
            );
        }
        let page_label = match self.total_pages {
            Some(total) => format!("Página {} de {}", self.page_number, total),
            None => format!("Página {}", self.page_number),
        };
        let page_width = self
            .metrics
            .width_mm(&page_label, size::MICRO, FontStyle::Regular);
        self.text_at(
            &page_label,
            right - page_width,
            footer_top + 1.6,
            size::MICRO,
            FontStyle::Regular,
            palette::MUTED,
        );
    }

    /// Asegura espacio vertical; si no cabe, abre página nueva.
    pub fn ensure_space(&mut self, needed: f64) {
        if needed > self.content_height() {
            // Un bloque más alto que la página no puede caber nunca: se dibuja
            // en una página nueva para no entrar en un bucle de saltos.
            if (self.y - self.margins.top).abs() > f64::EPSILON {
                self.new_page();
            }
            return;
        }
        if self.y + needed > self.bottom_limit() {
            self.new_page();
        }
    }

    /// Salto de página explícito.
    pub fn page_break(&mut self) {
        self.new_page();
    }

    /// Reserva espacio vertical sin dibujar.
    pub fn advance(&mut self, height: f64) {
        self.y += height;
    }

    /// Mueve el cursor a una posición absoluta.
    pub fn move_to(&mut self, y: f64) {
        self.y = y;
    }

    /// Dibuja una línea de texto en una posición absoluta (desde arriba).
    pub fn text_at(
        &mut self,
        text: &str,
        x: f64,
        top: f64,
        size_pt: f64,
        style: FontStyle,
        color: Rgb8,
    ) {
        if !self.drawing {
            return;
        }
        let text = super::text::sanitize(text);
        if text.trim().is_empty() {
            return;
        }
        let layer = self.layer();
        let font = self.fonts.get(style).clone();
        let baseline = page::LETTER_HEIGHT - top - size_pt * PT_TO_MM;
        layer.set_fill_color(color.color());
        layer.use_text(text, size_pt, Mm(x), Mm(baseline), &font);
    }

    /// Dibuja texto envuelto a partir del cursor y avanza el cursor.
    ///
    /// Devuelve el alto consumido.
    pub fn text_block(
        &mut self,
        text: &str,
        size_pt: f64,
        style: FontStyle,
        color: Rgb8,
        max_width: f64,
    ) -> f64 {
        let lines = super::text::wrap(text, max_width, size_pt, style, self.metrics);
        let line_height = size_pt * PT_TO_MM * super::theme::space::LINE;
        let x = self.margins.left;
        let top = self.y;
        for (index, line) in lines.iter().enumerate() {
            self.text_at(
                line,
                x,
                top + index as f64 * line_height,
                size_pt,
                style,
                color,
            );
        }
        let consumed = lines.len() as f64 * line_height;
        self.y += consumed;
        consumed
    }

    /// Texto envuelto en una columna concreta, sin mover el cursor global.
    ///
    /// Devuelve el número de líneas dibujadas.
    #[allow(clippy::too_many_arguments)]
    pub fn text_column(
        &mut self,
        text: &str,
        x: f64,
        top: f64,
        max_width: f64,
        size_pt: f64,
        style: FontStyle,
        color: Rgb8,
        line_height: f64,
    ) -> usize {
        let lines = super::text::wrap(text, max_width, size_pt, style, self.metrics);
        for (index, line) in lines.iter().enumerate() {
            self.text_at(
                line,
                x,
                top + index as f64 * line_height,
                size_pt,
                style,
                color,
            );
        }
        lines.len()
    }

    /// Línea horizontal.
    pub fn hline(&mut self, x1: f64, x2: f64, y: f64, color: Rgb8, thickness: f64) {
        self.line_segment(x1, y, x2, y, color, thickness);
    }

    /// Segmento de recta arbitrario (coordenadas desde arriba).
    pub fn line_segment(
        &mut self,
        x1: f64,
        y1: f64,
        x2: f64,
        y2: f64,
        color: Rgb8,
        thickness: f64,
    ) {
        if !self.drawing {
            return;
        }
        let layer = self.layer();
        layer.set_outline_color(color.color());
        layer.set_outline_thickness(thickness);
        let mut line = Line::from_iter([
            (Point::new(Mm(x1), Mm(page::LETTER_HEIGHT - y1)), false),
            (Point::new(Mm(x2), Mm(page::LETTER_HEIGHT - y2)), false),
        ]);
        line.set_stroke(true);
        line.set_closed(false);
        layer.add_shape(line);
    }

    /// Rectángulo relleno (coordenadas desde arriba).
    pub fn rect(&mut self, x: f64, top: f64, width: f64, height: f64, fill: Rgb8) {
        if !self.drawing {
            return;
        }
        let layer = self.layer();
        layer.set_fill_color(fill.color());
        let bottom = page::LETTER_HEIGHT - top - height;
        let top_y = page::LETTER_HEIGHT - top;
        let mut shape = Line::from_iter([
            (Point::new(Mm(x), Mm(bottom)), false),
            (Point::new(Mm(x + width), Mm(bottom)), false),
            (Point::new(Mm(x + width), Mm(top_y)), false),
            (Point::new(Mm(x), Mm(top_y)), false),
        ]);
        shape.set_fill(true);
        shape.set_closed(true);
        layer.add_shape(shape);
    }

    /// Rectángulo con borde.
    pub fn stroke_rect(
        &mut self,
        x: f64,
        top: f64,
        width: f64,
        height: f64,
        color: Rgb8,
        thickness: f64,
    ) {
        if !self.drawing {
            return;
        }
        let layer = self.layer();
        layer.set_outline_color(color.color());
        layer.set_outline_thickness(thickness);
        let bottom = page::LETTER_HEIGHT - top - height;
        let top_y = page::LETTER_HEIGHT - top;
        let mut shape = Line::from_iter([
            (Point::new(Mm(x), Mm(bottom)), false),
            (Point::new(Mm(x + width), Mm(bottom)), false),
            (Point::new(Mm(x + width), Mm(top_y)), false),
            (Point::new(Mm(x), Mm(top_y)), false),
        ]);
        shape.set_stroke(true);
        shape.set_closed(true);
        layer.add_shape(shape);
    }

    /// Banda horizontal a todo el ancho del contenido.
    pub fn fill_band(&mut self, top: f64, height: f64, fill: Rgb8) {
        let left = self.margins.left;
        let width = self.content_width();
        self.rect(left, top, width, height, fill);
    }
}

impl std::fmt::Debug for Canvas<'_> {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("Canvas")
            .field("page", &self.page_number)
            .field("y", &self.y)
            .finish()
    }
}

/// Renderiza un documento completo.
///
/// `build` se ejecuta dos veces: la primera para contar páginas y la segunda
/// para dibujar con la numeración completa. Debe ser determinista.
pub fn render<F>(options: RenderOptions, build: F) -> Result<Vec<u8>, crate::AppError>
where
    F: Fn(&mut Canvas),
{
    let metrics = Metrics::load();
    let page_count = {
        let (doc, page, layer) = printpdf::PdfDocument::new(
            options.title.clone(),
            Mm(page::LETTER_WIDTH),
            Mm(page::LETTER_HEIGHT),
            "Contenido",
        );
        let fonts = Fonts::load(&doc);
        let mut canvas = Canvas {
            doc,
            fonts: &fonts,
            metrics: &metrics,
            page,
            layer,
            page_number: 1,
            total_pages: None,
            drawing: false,
            y: options.margins.top,
            margins: options.margins,
            chrome: options.chrome.clone(),
        };
        build(&mut canvas);
        canvas.page_number
    };

    let (doc, page, layer) = printpdf::PdfDocument::new(
        options.title,
        Mm(page::LETTER_WIDTH),
        Mm(page::LETTER_HEIGHT),
        "Contenido",
    );
    let fonts = Fonts::load(&doc);
    let mut canvas = Canvas {
        doc,
        fonts: &fonts,
        metrics: &metrics,
        page,
        layer,
        page_number: 1,
        total_pages: Some(page_count),
        drawing: true,
        y: options.margins.top,
        margins: options.margins,
        chrome: options.chrome,
    };
    canvas.draw_chrome();
    build(&mut canvas);

    let mut output = Vec::new();
    {
        let mut writer = BufWriter::new(&mut output);
        // Conformidad mínima: sin perfil ICC ni metadatos XMP incrustados.
        // Mantiene el PDF válido y ligero (el perfil FOGRA39 por defecto pesa
        // más de 600 KB en cada documento).
        let doc = canvas
            .doc
            .with_conformance(printpdf::PdfConformance::Custom(
                printpdf::CustomPdfConformance {
                    requires_icc_profile: false,
                    requires_xmp_metadata: false,
                    ..Default::default()
                },
            ));
        doc.save(&mut writer)
            .map_err(|error| crate::AppError::Business(format!("error generando PDF: {error}")))?;
    }
    if output.is_empty() {
        return Err(crate::AppError::Business(
            "el motor PDF no produjo contenido".into(),
        ));
    }
    Ok(output)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn text_of(pdf: &[u8]) -> String {
        let document = lopdf::Document::load_mem(pdf).expect("PDF válido");
        let pages: Vec<u32> = document.get_pages().keys().copied().collect();
        let raw = document.extract_text(&pages).unwrap_or_default();
        raw.split_whitespace().collect::<Vec<_>>().join(" ")
    }

    #[test]
    fn renders_multipage_with_page_numbers() {
        let options = RenderOptions::new(
            "Prueba",
            Chrome {
                brand: "Sistema de Préstamos".into(),
                document: "Prueba".into(),
                reference: "Ref-1".into(),
                generated_at: "11/12/2026".into(),
            },
        );
        let pdf = render(options, |canvas| {
            for index in 0..180 {
                canvas.ensure_space(6.0);
                canvas.text_block(
                    &format!("Fila número {index} con texto suficiente"),
                    size::BODY,
                    FontStyle::Regular,
                    palette::BODY,
                    canvas.content_width(),
                );
            }
        })
        .unwrap();
        assert!(pdf.starts_with(b"%PDF"));
        let document = lopdf::Document::load_mem(&pdf).unwrap();
        assert!(document.get_pages().len() > 2);
        let text = text_of(&pdf);
        assert!(text.contains("Página 1 de"), "texto: {text}");
        assert!(text.contains("Fila número 179"));
    }

    #[test]
    fn page_break_creates_new_page() {
        let options = RenderOptions::new("Salto", Chrome::default());
        let pdf = render(options, |canvas| {
            canvas.text_block(
                "Primera",
                size::BODY,
                FontStyle::Regular,
                palette::INK,
                100.0,
            );
            canvas.page_break();
            canvas.text_block(
                "Segunda",
                size::BODY,
                FontStyle::Regular,
                palette::INK,
                100.0,
            );
        })
        .unwrap();
        let document = lopdf::Document::load_mem(&pdf).unwrap();
        assert_eq!(document.get_pages().len(), 2);
        let text = text_of(&pdf);
        assert!(text.contains("Primera"));
        assert!(text.contains("Segunda"));
    }
}
