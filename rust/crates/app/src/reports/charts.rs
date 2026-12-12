//! Gráficos vectoriales simples para los informes.
//!
//! Cada gráfico responde una pregunta concreta, siempre con etiquetas
//! numéricas: no se depende del color para interpretarlos.

use super::canvas::Canvas;
use super::components::{legend, section_keep};
use super::theme::{FontStyle, Rgb8, palette, size};

/// Barra horizontal con etiqueta y valor.
#[derive(Debug, Clone)]
pub struct Bar {
    pub label: String,
    pub value: f64,
    pub value_label: String,
    /// Color propio de la barra (si no, se usa el del gráfico).
    pub color: Option<Rgb8>,
}

impl Bar {
    /// Barra con valor ya formateado.
    pub fn new(label: impl Into<String>, value: f64, value_label: impl Into<String>) -> Self {
        Self {
            label: label.into(),
            value,
            value_label: value_label.into(),
            color: None,
        }
    }

    /// Barra con color propio.
    pub fn color(mut self, color: Rgb8) -> Self {
        self.color = Some(color);
        self
    }
}

/// Gráfico de barras horizontales.
pub fn bars(canvas: &mut Canvas, title: Option<&str>, bars: &[Bar], color: Rgb8) {
    if let Some(title) = title {
        section_keep(canvas, None, title, bars.len() as f64 * 5.6 + 2.0);
    }
    let max = bars
        .iter()
        .map(|bar| bar.value.abs())
        .fold(0.0f64, f64::max);
    if bars.is_empty() || max <= 0.0 {
        canvas.text_block(
            "Sin datos suficientes para graficar.",
            size::SMALL,
            FontStyle::Italic,
            palette::MUTED,
            canvas.content_width(),
        );
        return;
    }
    let label_width = 46.0;
    let value_width = 30.0;
    let bar_area = canvas.content_width() - label_width - value_width;
    let row_height = 5.6;
    canvas.ensure_space(bars.len() as f64 * row_height + 2.0);
    let top = canvas.cursor();
    let left = canvas.left();
    for (index, bar) in bars.iter().enumerate() {
        let y = top + index as f64 * row_height;
        let label = super::text::ellipsize(
            &bar.label,
            label_width - 2.0,
            size::SMALL,
            FontStyle::Regular,
            canvas.metrics(),
        );
        canvas.text_at(
            &label,
            left,
            y + 0.8,
            size::SMALL,
            FontStyle::Regular,
            palette::BODY,
        );
        let width = (bar.value.abs() / max) * bar_area;
        canvas.rect(left + label_width, y + 1.2, bar_area, 2.6, palette::SURFACE);
        canvas.rect(
            left + label_width,
            y + 1.2,
            width.max(0.4),
            2.6,
            bar.color.unwrap_or(color),
        );
        canvas.text_at(
            &bar.value_label,
            left + label_width + bar_area + 2.0,
            y + 0.8,
            size::SMALL,
            FontStyle::Bold,
            palette::INK,
        );
    }
    canvas.advance(bars.len() as f64 * row_height + 2.0);
}

/// Punto de una serie temporal.
#[derive(Debug, Clone)]
pub struct Point {
    pub label: String,
    pub value: f64,
    pub value_label: String,
}

impl Point {
    /// Punto con etiqueta de eje y valor formateado.
    pub fn new(label: impl Into<String>, value: f64, value_label: impl Into<String>) -> Self {
        Self {
            label: label.into(),
            value,
            value_label: value_label.into(),
        }
    }
}

/// Gráfico de línea con área suave para evolución de saldos.
pub fn line(canvas: &mut Canvas, title: Option<&str>, points: &[Point], color: Rgb8) {
    if let Some(title) = title {
        section_keep(canvas, None, title, 48.0);
    }
    if points.len() < 2 {
        canvas.text_block(
            "Sin datos suficientes para graficar la evolución.",
            size::SMALL,
            FontStyle::Italic,
            palette::MUTED,
            canvas.content_width(),
        );
        return;
    }
    let height = 42.0;
    canvas.ensure_space(height + 12.0);
    let top = canvas.cursor();
    let left = canvas.left();
    let y_label_width = 22.0;
    let plot_left = left + y_label_width;
    let plot_width = canvas.content_width() - y_label_width - 2.0;
    let plot_top = top + 3.0;
    let plot_height = height - 10.0;
    let plot_bottom = plot_top + plot_height;
    let max = points
        .iter()
        .map(|point| point.value)
        .fold(f64::MIN, f64::max);
    let min = points
        .iter()
        .map(|point| point.value)
        .fold(f64::MAX, f64::min)
        .min(0.0);
    let span = (max - min).max(1.0);

    // Rejilla y etiquetas del eje Y.
    for step in 0..=2 {
        let fraction = step as f64 / 2.0;
        let value = min + span * fraction;
        let y = plot_bottom - plot_height * fraction;
        canvas.hline(plot_left, plot_left + plot_width, y, palette::BORDER, 0.2);
        let label = format_compact(value);
        let width = canvas
            .metrics()
            .width_mm(&label, size::MICRO, FontStyle::Regular);
        canvas.text_at(
            &label,
            plot_left - width - 2.0,
            y - 1.2,
            size::MICRO,
            FontStyle::Regular,
            palette::MUTED,
        );
    }

    let x_at = |index: usize| plot_left + plot_width * index as f64 / (points.len() - 1) as f64;
    let y_at = |value: f64| plot_bottom - plot_height * (value - min) / span;

    // Área bajo la curva.
    for index in 0..points.len() - 1 {
        let x1 = x_at(index);
        let x2 = x_at(index + 1);
        let y1 = y_at(points[index].value);
        let y2 = y_at(points[index + 1].value);
        // Aproximación del área con barras verticales finas entre puntos.
        let steps = 6;
        for step in 0..steps {
            let t = step as f64 / steps as f64;
            let x = x1 + (x2 - x1) * t;
            let y = y1 + (y2 - y1) * t;
            canvas.rect(
                x,
                y,
                (x2 - x1) / steps as f64 + 0.1,
                plot_bottom - y,
                palette::SURFACE,
            );
        }
    }
    // Línea.
    for index in 0..points.len() - 1 {
        canvas.line_segment(
            x_at(index),
            y_at(points[index].value),
            x_at(index + 1),
            y_at(points[index + 1].value),
            color,
            0.9,
        );
    }
    // Etiqueta del último valor.
    let last = points.last().expect("hay al menos dos puntos");
    let last_x = x_at(points.len() - 1);
    let last_y = y_at(last.value);
    canvas.rect(last_x - 0.8, last_y - 0.8, 1.6, 1.6, color);
    let label_width = canvas
        .metrics()
        .width_mm(&last.value_label, size::MICRO, FontStyle::Bold);
    canvas.text_at(
        &last.value_label,
        (last_x - label_width).max(plot_left),
        last_y - 4.0,
        size::MICRO,
        FontStyle::Bold,
        palette::INK,
    );

    // Etiquetas del eje X: primera, intermedia y última.
    let indexes = [0, points.len() / 2, points.len() - 1];
    for index in indexes {
        let label = &points[index].label;
        let width = canvas
            .metrics()
            .width_mm(label, size::MICRO, FontStyle::Regular);
        let x = (x_at(index) - width / 2.0).clamp(left, left + canvas.content_width() - width);
        canvas.text_at(
            label,
            x,
            plot_bottom + 2.0,
            size::MICRO,
            FontStyle::Regular,
            palette::MUTED,
        );
    }
    canvas.advance(height + 6.0);
}

/// Formato compacto para ejes: 1.2M, 340k, 980.
fn format_compact(value: f64) -> String {
    let abs = value.abs();
    if abs >= 1_000_000.0 {
        format!("{:.1}M", value / 1_000_000.0)
    } else if abs >= 1_000.0 {
        format!("{:.0}k", value / 1_000.0)
    } else {
        format!("{value:.0}")
    }
}

/// Barra de participación 100% con leyenda.
pub fn share(canvas: &mut Canvas, title: Option<&str>, parts: &[(&str, f64, Rgb8)]) {
    if let Some(title) = title {
        section_keep(canvas, None, title, 16.0);
    }
    let total: f64 = parts.iter().map(|(_, value, _)| value.abs()).sum();
    if parts.is_empty() || total <= 0.0 {
        canvas.text_block(
            "Sin datos suficientes para graficar.",
            size::SMALL,
            FontStyle::Italic,
            palette::MUTED,
            canvas.content_width(),
        );
        return;
    }
    canvas.ensure_space(14.0);
    let top = canvas.cursor();
    let left = canvas.left();
    let width = canvas.content_width();
    let mut x = left;
    for (index, (_, value, color)) in parts.iter().enumerate() {
        let mut segment = (value.abs() / total) * width;
        if index == parts.len() - 1 {
            segment = left + width - x;
        }
        canvas.rect(x, top, segment.max(0.3), 4.2, *color);
        x += segment;
    }
    let mut legend_entries = Vec::new();
    let mut labels = Vec::new();
    for (label, value, color) in parts {
        legend_entries.push((*label, *color));
        labels.push(format!("{label} {:.0} %", value.abs() / total * 100.0));
    }
    canvas.advance(6.0);
    legend(canvas, &legend_entries);
    canvas.text_block(
        &labels.join("  ·  "),
        size::MICRO,
        FontStyle::Regular,
        palette::MUTED,
        canvas.content_width(),
    );
    canvas.advance(1.0);
}

/// Encabezado de una tarjeta de gráfico con título y nota.
pub fn caption(canvas: &mut Canvas, text: &str) {
    canvas.text_block(
        text,
        size::MICRO,
        FontStyle::Italic,
        palette::MUTED,
        canvas.content_width(),
    );
    canvas.advance(1.0);
}
