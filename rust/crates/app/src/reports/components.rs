//! Componentes documentales reutilizables: bloques de título, secciones,
//! indicadores, tablas paginadas con cabecera repetida, notas, totales y
//! leyendas.
//!
//! Todos comparten el mismo lenguaje visual del tema y están pensados para
//! imprimirse: el color nunca es la única señal (siempre hay texto).

use super::canvas::Canvas;
use super::text::PT_TO_MM;
use super::theme::{FontStyle, Rgb8, palette, size, space};

/// Alineación horizontal de una celda.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Align {
    Left,
    Center,
    Right,
}

/// Columna de una tabla.
#[derive(Debug, Clone)]
pub struct Column {
    /// Título de la columna.
    pub title: String,
    /// Ancho en milímetros.
    pub width: f64,
    /// Alineación del contenido.
    pub align: Align,
    /// Estilo del contenido (el encabezado siempre va en negrita).
    pub style: FontStyle,
}

impl Column {
    /// Columna de texto a la izquierda.
    pub fn text(title: impl Into<String>, width: f64) -> Self {
        Self {
            title: title.into(),
            width,
            align: Align::Left,
            style: FontStyle::Regular,
        }
    }

    /// Columna numérica a la derecha.
    pub fn number(title: impl Into<String>, width: f64) -> Self {
        Self {
            title: title.into(),
            width,
            align: Align::Right,
            style: FontStyle::Regular,
        }
    }

    /// Columna centrada.
    pub fn centered(title: impl Into<String>, width: f64) -> Self {
        Self {
            title: title.into(),
            width,
            align: Align::Center,
            style: FontStyle::Regular,
        }
    }
}

/// Celda con contenido y estilo opcional.
#[derive(Debug, Clone, Default)]
pub struct Cell {
    pub text: String,
    pub align: Option<Align>,
    pub color: Option<Rgb8>,
    pub style: Option<FontStyle>,
}

impl Cell {
    /// Celda de texto.
    pub fn new(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            ..Default::default()
        }
    }

    /// Celda con color explícito.
    pub fn colored(text: impl Into<String>, color: Rgb8) -> Self {
        Self {
            text: text.into(),
            color: Some(color),
            ..Default::default()
        }
    }

    /// Celda en negrita.
    pub fn bold(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            style: Some(FontStyle::Bold),
            ..Default::default()
        }
    }

    /// Celda alineada.
    pub fn aligned(text: impl Into<String>, align: Align) -> Self {
        Self {
            text: text.into(),
            align: Some(align),
            ..Default::default()
        }
    }
}

/// Tipo de fila.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RowKind {
    /// Fila de datos.
    Normal,
    /// Fila de total (resaltada).
    Total,
    /// Fila secundaria (texto atenuado).
    Muted,
    /// Fila de subtotal.
    Subtotal,
    /// Separador de sección a todo el ancho.
    Section,
    /// Nota a todo el ancho (texto secundario).
    Note,
}

/// Fila de una tabla.
#[derive(Debug, Clone)]
pub struct Row {
    pub cells: Vec<Cell>,
    pub kind: RowKind,
}

impl Row {
    /// Fila normal.
    pub fn new(cells: Vec<Cell>) -> Self {
        Self {
            cells,
            kind: RowKind::Normal,
        }
    }

    /// Fila de total.
    pub fn total(cells: Vec<Cell>) -> Self {
        Self {
            cells,
            kind: RowKind::Total,
        }
    }

    /// Fila de subtotal.
    pub fn subtotal(cells: Vec<Cell>) -> Self {
        Self {
            cells,
            kind: RowKind::Subtotal,
        }
    }

    /// Fila atenuada.
    pub fn muted(cells: Vec<Cell>) -> Self {
        Self {
            cells,
            kind: RowKind::Muted,
        }
    }

    /// Separador de sección.
    pub fn section(title: impl Into<String>) -> Self {
        Self {
            cells: vec![Cell::new(title)],
            kind: RowKind::Section,
        }
    }

    /// Nota a todo el ancho.
    pub fn note(text: impl Into<String>) -> Self {
        Self {
            cells: vec![Cell::new(text)],
            kind: RowKind::Note,
        }
    }
}

/// Tabla paginada.
#[derive(Debug, Clone)]
pub struct Table {
    pub columns: Vec<Column>,
    pub rows: Vec<Row>,
    /// Tamaño de texto.
    pub font_size: f64,
    /// Filas alternas con fondo.
    pub zebra: bool,
    /// Relleno vertical de cada celda (mm).
    pub row_padding: f64,
}

impl Table {
    /// Tabla con las columnas indicadas.
    pub fn new(columns: Vec<Column>) -> Self {
        Self {
            columns,
            rows: Vec::new(),
            font_size: size::TABLE,
            zebra: true,
            row_padding: 1.5,
        }
    }

    /// Añade una fila.
    pub fn push(&mut self, row: Row) {
        self.rows.push(row);
    }

    /// Ancho total de la tabla.
    pub fn width(&self) -> f64 {
        self.columns.iter().map(|column| column.width).sum()
    }

    fn line_height(&self) -> f64 {
        self.font_size * PT_TO_MM * 1.28
    }

    fn header_height(&self, canvas: &Canvas) -> f64 {
        let line_height = self.line_height();
        let lines = self
            .columns
            .iter()
            .map(|column| {
                super::text::wrap(
                    &column.title,
                    column.width - 3.0,
                    self.font_size,
                    FontStyle::Bold,
                    canvas.metrics(),
                )
                .len()
            })
            .max()
            .unwrap_or(1);
        lines as f64 * line_height + self.row_padding * 2.0
    }

    fn row_height(&self, canvas: &Canvas, row: &Row) -> f64 {
        if row.kind == RowKind::Section {
            return self.line_height() + self.row_padding * 2.0 + 1.5;
        }
        let line_height = self.line_height();
        if row.kind == RowKind::Note {
            let text = row
                .cells
                .first()
                .map(|cell| cell.text.as_str())
                .unwrap_or("");
            let lines = super::text::wrap(
                text,
                self.width() - 3.0,
                self.font_size,
                FontStyle::Italic,
                canvas.metrics(),
            )
            .len()
            .max(1);
            return lines as f64 * line_height + self.row_padding * 2.0;
        }
        let lines = row
            .cells
            .iter()
            .enumerate()
            .map(|(index, cell)| {
                let width = self
                    .columns
                    .get(index)
                    .map(|column| column.width - 3.0)
                    .unwrap_or(20.0);
                super::text::wrap(
                    &cell.text,
                    width,
                    self.font_size,
                    cell.style.unwrap_or(FontStyle::Regular),
                    canvas.metrics(),
                )
                .len()
                .max(1)
            })
            .max()
            .unwrap_or(1);
        lines as f64 * line_height + self.row_padding * 2.0
    }
}

fn column_x(table: &Table, left: f64, index: usize) -> f64 {
    left + table.columns[..index]
        .iter()
        .map(|column| column.width)
        .sum::<f64>()
}

fn draw_header(canvas: &mut Canvas, table: &Table) {
    let top = canvas.cursor();
    let height = table.header_height(canvas);
    canvas.fill_band(top, height, palette::HEADER_FILL);
    let left = canvas.left();
    let line_height = table.line_height();
    for (index, column) in table.columns.iter().enumerate() {
        let x = column_x(table, left, index);
        canvas.text_column(
            &column.title,
            x + 1.5,
            top + table.row_padding,
            column.width - 3.0,
            table.font_size,
            FontStyle::Bold,
            palette::BODY,
            line_height,
        );
    }
    canvas.hline(
        left,
        left + table.width(),
        top + height,
        palette::BORDER,
        0.4,
    );
    canvas.advance(height);
}

/// Dibuja una tabla con cabecera repetida en cada página.
pub fn table(canvas: &mut Canvas, table: &Table) {
    let line_height = table.line_height();
    let header_height = table.header_height(canvas);
    let heights: Vec<f64> = table
        .rows
        .iter()
        .map(|row| table.row_height(canvas, row))
        .collect();
    let mut header_on_page = false;
    let mut data_index = 0usize;

    for (index, row) in table.rows.iter().enumerate() {
        // Un total nunca debe quedar aislado: si la fila siguiente es el total
        // y esta es la última fila de datos, se exige espacio para ambas.
        let mut needed = heights[index];
        if row.kind == RowKind::Normal
            && matches!(
                table.rows.get(index + 1).map(|next| next.kind),
                Some(RowKind::Total)
            )
        {
            needed += heights[index + 1];
        }
        let required = needed + if header_on_page { 0.0 } else { header_height };
        if canvas.remaining() < required {
            canvas.page_break();
            header_on_page = false;
        }
        if !header_on_page {
            draw_header(canvas, table);
            header_on_page = true;
        }

        let top = canvas.cursor();
        let height = heights[index];
        let left = canvas.left();

        match row.kind {
            RowKind::Section => {
                canvas.fill_band(top, height, palette::SURFACE);
                canvas.text_column(
                    &row.cells
                        .first()
                        .map(|cell| cell.text.clone())
                        .unwrap_or_default(),
                    left + 1.5,
                    top + table.row_padding + 1.0,
                    table.width() - 3.0,
                    table.font_size,
                    FontStyle::Bold,
                    palette::BRAND_DEEP,
                    line_height,
                );
            }
            RowKind::Note => {
                let text = row
                    .cells
                    .first()
                    .map(|cell| cell.text.clone())
                    .unwrap_or_default();
                canvas.text_column(
                    &text,
                    left + 1.5,
                    top + table.row_padding,
                    table.width() - 3.0,
                    table.font_size,
                    FontStyle::Italic,
                    palette::MUTED,
                    line_height,
                );
            }
            RowKind::Total | RowKind::Subtotal => {
                canvas.fill_band(top, height, palette::SURFACE);
                canvas.hline(left, left + table.width(), top, palette::BRAND, 0.6);
            }
            RowKind::Normal if table.zebra && data_index % 2 == 1 => {
                canvas.fill_band(top, height, palette::SURFACE);
            }
            RowKind::Muted => {
                canvas.fill_band(top, height, palette::SURFACE);
            }
            _ => {}
        }

        if !matches!(row.kind, RowKind::Section | RowKind::Note) {
            for (column_index, column) in table.columns.iter().enumerate() {
                let Some(cell) = row.cells.get(column_index) else {
                    continue;
                };
                let x = column_x(table, left, column_index);
                let align = cell.align.unwrap_or(column.align);
                let style = cell.style.unwrap_or(match row.kind {
                    RowKind::Total | RowKind::Subtotal => FontStyle::Bold,
                    _ => column.style,
                });
                let color = cell.color.unwrap_or(match row.kind {
                    RowKind::Muted => palette::MUTED,
                    RowKind::Total => palette::INK,
                    _ => palette::BODY,
                });
                let lines = super::text::wrap(
                    &cell.text,
                    column.width - 3.0,
                    table.font_size,
                    style,
                    canvas.metrics(),
                );
                for (line_index, line) in lines.iter().enumerate() {
                    let line_width = canvas.metrics().width_mm(line, table.font_size, style);
                    let x = match align {
                        Align::Left => x + 1.5,
                        Align::Center => x + (column.width - line_width) / 2.0,
                        Align::Right => x + column.width - 1.5 - line_width,
                    };
                    canvas.text_at(
                        line,
                        x,
                        top + table.row_padding + line_index as f64 * line_height,
                        table.font_size,
                        style,
                        color,
                    );
                }
            }
            canvas.hline(
                left,
                left + table.width(),
                top + height,
                palette::BORDER,
                0.2,
            );
        }
        canvas.advance(height);
        if !matches!(row.kind, RowKind::Section | RowKind::Note) {
            data_index += 1;
        }
    }
}

/// Indicador de una tarjeta.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Tone {
    Brand,
    Success,
    Warning,
    Danger,
    Info,
    Neutral,
}

impl Tone {
    fn color(self) -> Rgb8 {
        match self {
            Tone::Brand => palette::BRAND,
            Tone::Success => palette::SUCCESS,
            Tone::Warning => palette::WARNING,
            Tone::Danger => palette::DANGER,
            Tone::Info => palette::INFO,
            Tone::Neutral => palette::MUTED,
        }
    }
}

/// Tarjeta de indicador.
#[derive(Debug, Clone)]
pub struct Kpi {
    pub label: String,
    pub value: String,
    pub hint: Option<String>,
    pub tone: Tone,
}

impl Kpi {
    /// Indicador neutro.
    pub fn new(label: impl Into<String>, value: impl Into<String>) -> Self {
        Self {
            label: label.into(),
            value: value.into(),
            hint: None,
            tone: Tone::Brand,
        }
    }

    /// Indicador con nota al pie.
    pub fn hint(mut self, hint: impl Into<String>) -> Self {
        self.hint = Some(hint.into());
        self
    }

    /// Indicador con tono semántico.
    pub fn tone(mut self, tone: Tone) -> Self {
        self.tone = tone;
        self
    }
}

/// Rejilla de indicadores en tarjetas.
pub fn kpi_grid(canvas: &mut Canvas, kpis: &[Kpi], columns: usize) {
    let columns = columns.max(1);
    let gap = 3.0;
    let width = (canvas.content_width() - gap * (columns as f64 - 1.0)) / columns as f64;
    let height = 17.0;
    for chunk in kpis.chunks(columns) {
        canvas.ensure_space(height + gap);
        let top = canvas.cursor();
        let left = canvas.left();
        for (index, kpi) in chunk.iter().enumerate() {
            let x = left + index as f64 * (width + gap);
            canvas.rect(x, top, width, height, palette::WHITE);
            canvas.stroke_rect(x, top, width, height, palette::BORDER, 0.3);
            canvas.rect(x, top, 1.1, height, kpi.tone.color());
            canvas.text_at(
                &kpi.label.to_uppercase(),
                x + 3.2,
                top + 2.6,
                size::MICRO,
                FontStyle::Bold,
                palette::MUTED,
            );
            canvas.text_at(
                &kpi.value,
                x + 3.2,
                top + 6.2,
                size::KPI,
                FontStyle::Bold,
                palette::INK,
            );
            if let Some(hint) = &kpi.hint {
                let hint = super::text::ellipsize(
                    hint,
                    width - 4.5,
                    size::MICRO,
                    FontStyle::Regular,
                    canvas.metrics(),
                );
                canvas.text_at(
                    &hint,
                    x + 3.2,
                    top + 12.6,
                    size::MICRO,
                    FontStyle::Regular,
                    palette::MUTED,
                );
            }
        }
        canvas.advance(height + gap);
    }
}

/// Bloque de título de portada.
#[derive(Debug, Clone, Default)]
pub struct TitleBlock {
    pub kicker: String,
    pub title: String,
    pub subtitle: String,
    pub meta: Vec<(String, String)>,
}

/// Dibuja el bloque de título con una regla de acento.
pub fn title_block(canvas: &mut Canvas, block: &TitleBlock) {
    let top = canvas.cursor();
    let mut y = top;
    if !block.kicker.is_empty() {
        canvas.text_at(
            &block.kicker.to_uppercase(),
            canvas.left(),
            y,
            size::MICRO + 0.4,
            FontStyle::Bold,
            palette::BRAND,
        );
        y += 5.0;
    }
    canvas.text_at(
        &block.title,
        canvas.left(),
        y,
        size::TITLE,
        FontStyle::Bold,
        palette::INK,
    );
    y += 9.5;
    if !block.subtitle.is_empty() {
        let line_height = size::SUBTITLE * PT_TO_MM * 1.4;
        let lines = super::text::wrap(
            &block.subtitle,
            canvas.content_width(),
            size::SUBTITLE,
            FontStyle::Regular,
            canvas.metrics(),
        )
        .len();
        canvas.text_column(
            &block.subtitle,
            canvas.left(),
            y,
            canvas.content_width(),
            size::SUBTITLE,
            FontStyle::Regular,
            palette::BODY,
            line_height,
        );
        y += lines as f64 * line_height + 1.2;
    }
    if !block.meta.is_empty() {
        let line: Vec<String> = block
            .meta
            .iter()
            .map(|(label, value)| format!("{label}: {value}"))
            .collect();
        let text = line.join("  ·  ");
        let lines = super::text::wrap(
            &text,
            canvas.content_width(),
            size::SMALL,
            FontStyle::Regular,
            canvas.metrics(),
        );
        canvas.text_column(
            &text,
            canvas.left(),
            y,
            canvas.content_width(),
            size::SMALL,
            FontStyle::Regular,
            palette::MUTED,
            size::SMALL * PT_TO_MM * 1.35,
        );
        y += lines.len() as f64 * size::SMALL * PT_TO_MM * 1.35;
    }
    y += 1.5;
    canvas.hline(canvas.left(), canvas.right(), y, palette::BRAND, 1.2);
    canvas.move_to(y + 5.0);
}

/// Título de sección con numeración opcional.
pub fn section(canvas: &mut Canvas, number: Option<&str>, title: &str) {
    section_keep(canvas, number, title, 0.0);
}

/// Título de sección que exige espacio para el bloque que lo sigue.
///
/// Evita títulos huérfanos al final de una página: si el contenido siguiente
/// (gráfico, tabla, nota) no cabe, la sección salta junta a la página nueva.
pub fn section_keep(canvas: &mut Canvas, number: Option<&str>, title: &str, keep: f64) {
    canvas.ensure_space(12.0 + keep);
    let top = canvas.cursor();
    let mut x = canvas.left();
    if let Some(number) = number {
        canvas.text_at(
            number,
            x,
            top + 0.4,
            size::SECTION - 2.0,
            FontStyle::Bold,
            palette::BRAND,
        );
        x += 8.0;
    }
    canvas.text_at(title, x, top, size::SECTION, FontStyle::Bold, palette::INK);
    canvas.hline(
        canvas.left(),
        canvas.right(),
        top + 5.6,
        palette::BORDER,
        0.3,
    );
    canvas.move_to(top + 8.5);
}

/// Párrafo de cuerpo.
pub fn paragraph(canvas: &mut Canvas, text: &str, color: Rgb8) {
    canvas.text_block(
        text,
        size::BODY,
        FontStyle::Regular,
        color,
        canvas.content_width(),
    );
    canvas.advance(space::TIGHT);
}

/// Párrafo pequeño.
pub fn small_text(canvas: &mut Canvas, text: &str, color: Rgb8) {
    canvas.text_block(
        text,
        size::SMALL,
        FontStyle::Regular,
        color,
        canvas.content_width(),
    );
}

/// Tipo de nota.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum NoteKind {
    Info,
    Warning,
    Legal,
    Success,
}

impl NoteKind {
    fn color(self) -> Rgb8 {
        match self {
            NoteKind::Info => palette::INFO,
            NoteKind::Warning => palette::WARNING,
            NoteKind::Legal => palette::MUTED,
            NoteKind::Success => palette::SUCCESS,
        }
    }
}

/// Nota con barra de acento.
pub fn note(canvas: &mut Canvas, kind: NoteKind, title: &str, text: &str) {
    let padding = 2.6;
    let line_height = size::SMALL * PT_TO_MM * 1.4;
    let lines = super::text::wrap(
        text,
        canvas.content_width() - padding * 2.0 - 2.0,
        size::SMALL,
        FontStyle::Regular,
        canvas.metrics(),
    );
    let height = padding * 2.0 + 4.2 + lines.len() as f64 * line_height;
    canvas.ensure_space(height);
    let top = canvas.cursor();
    let left = canvas.left();
    let width = canvas.content_width();
    canvas.rect(left, top, width, height, palette::SURFACE);
    canvas.rect(left, top, 1.1, height, kind.color());
    canvas.text_at(
        title,
        left + padding + 1.0,
        top + padding,
        size::SMALL,
        FontStyle::Bold,
        kind.color(),
    );
    for (index, line) in lines.iter().enumerate() {
        canvas.text_at(
            line,
            left + padding + 1.0,
            top + padding + 4.2 + index as f64 * line_height,
            size::SMALL,
            FontStyle::Regular,
            palette::BODY,
        );
    }
    canvas.advance(height + 2.5);
}

/// Banda de total.
pub fn total_banner(canvas: &mut Canvas, label: &str, value: &str, detail: &str) {
    let height = 14.0;
    canvas.ensure_space(height + 2.0);
    let top = canvas.cursor();
    let left = canvas.left();
    let width = canvas.content_width();
    canvas.rect(left, top, width, height, palette::SURFACE);
    canvas.rect(left, top, 1.4, height, palette::BRAND);
    canvas.text_at(
        label,
        left + 4.0,
        top + 3.2,
        size::HEADING,
        FontStyle::Bold,
        palette::INK,
    );
    if !detail.is_empty() {
        canvas.text_at(
            detail,
            left + 4.0,
            top + 8.2,
            size::MICRO,
            FontStyle::Regular,
            palette::MUTED,
        );
    }
    let value_width = canvas.metrics().width_mm(value, 13.0, FontStyle::Bold);
    canvas.text_at(
        value,
        left + width - value_width - 4.0,
        top + 4.2,
        13.0,
        FontStyle::Bold,
        palette::BRAND_DEEP,
    );
    canvas.advance(height + 3.0);
}

/// Leyenda de colores (siempre con etiqueta textual).
pub fn legend(canvas: &mut Canvas, entries: &[(&str, Rgb8)]) {
    canvas.ensure_space(6.0);
    let top = canvas.cursor();
    let mut x = canvas.left();
    for (label, color) in entries {
        canvas.rect(x, top + 1.0, 2.2, 2.2, *color);
        canvas.text_at(
            label,
            x + 3.2,
            top,
            size::MICRO,
            FontStyle::Regular,
            palette::BODY,
        );
        x += 3.2
            + canvas
                .metrics()
                .width_mm(label, size::MICRO, FontStyle::Regular)
            + 5.0;
    }
    canvas.advance(5.0);
}

/// Rejilla de pares etiqueta/valor (condiciones, datos de la operación).
pub fn definition_grid(canvas: &mut Canvas, items: &[(String, String)], columns: usize) {
    let columns = columns.max(1);
    let gap = 5.0;
    let width = (canvas.content_width() - gap * (columns as f64 - 1.0)) / columns as f64;
    let row_height = 8.4;
    for chunk in items.chunks(columns) {
        canvas.ensure_space(row_height);
        let top = canvas.cursor();
        let left = canvas.left();
        for (index, (label, value)) in chunk.iter().enumerate() {
            let x = left + index as f64 * (width + gap);
            canvas.text_at(
                &label.to_uppercase(),
                x,
                top,
                size::MICRO,
                FontStyle::Regular,
                palette::MUTED,
            );
            let value = super::text::ellipsize(
                value,
                width,
                size::HEADING,
                FontStyle::Regular,
                canvas.metrics(),
            );
            canvas.text_at(
                &value,
                x,
                top + 3.1,
                size::HEADING,
                FontStyle::Regular,
                palette::INK,
            );
        }
        canvas.advance(row_height);
    }
}

/// Espacio vertical en blanco.
pub fn gap(canvas: &mut Canvas, height: f64) {
    canvas.advance(height);
}

/// Firma manuscrita simulada: dos líneas con etiqueta.
pub fn signature_lines(canvas: &mut Canvas, left_label: &str, right_label: &str) {
    canvas.ensure_space(20.0);
    let top = canvas.cursor() + 10.0;
    let width = (canvas.content_width() - 20.0) / 2.0;
    let left = canvas.left();
    canvas.hline(left, left + width, top, palette::BORDER, 0.4);
    canvas.hline(
        left + width + 20.0,
        left + width * 2.0 + 20.0,
        top,
        palette::BORDER,
        0.4,
    );
    canvas.text_at(
        left_label,
        left,
        top + 2.0,
        size::MICRO,
        FontStyle::Regular,
        palette::MUTED,
    );
    canvas.text_at(
        right_label,
        left + width + 20.0,
        top + 2.0,
        size::MICRO,
        FontStyle::Regular,
        palette::MUTED,
    );
    canvas.advance(18.0);
}
