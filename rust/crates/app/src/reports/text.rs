//! Medición, saneado y ajuste de texto para los documentos PDF.
//!
//! Las fuentes estándar de PDF (Helvetica) usan `WinAnsiEncoding`: los
//! caracteres fuera de esa codificación se pierden silenciosamente. Aquí se
//! mapean los caracteres no soportados a equivalentes seguros y se mide el
//! ancho real con las métricas de Liberation Sans (incluida en el binario).

use rusttype::{Font, Scale};

use super::theme::FontStyle;

/// Bytes de las fuentes embebidas (métricas de medición).
const LIBERATION_REGULAR: &[u8] = include_bytes!("../../assets/fonts/LiberationSans-Regular.ttf");
const LIBERATION_BOLD: &[u8] = include_bytes!("../../assets/fonts/LiberationSans-Bold.ttf");
const LIBERATION_ITALIC: &[u8] = include_bytes!("../../assets/fonts/LiberationSans-Italic.ttf");
const LIBERATION_BOLD_ITALIC: &[u8] =
    include_bytes!("../../assets/fonts/LiberationSans-BoldItalic.ttf");

/// Factor de conversión puntos → milímetros.
pub const PT_TO_MM: f64 = 0.352_778;

/// Fuentes de medición (métricas).
pub struct Metrics {
    regular: Font<'static>,
    bold: Font<'static>,
    italic: Font<'static>,
    bold_italic: Font<'static>,
}

impl Metrics {
    /// Carga las métricas de las cuatro variantes.
    pub fn load() -> Self {
        let load = |bytes: &[u8]| {
            Font::from_bytes(bytes.to_vec()).expect("las fuentes embebidas del binario son válidas")
        };
        Self {
            regular: load(LIBERATION_REGULAR),
            bold: load(LIBERATION_BOLD),
            italic: load(LIBERATION_ITALIC),
            bold_italic: load(LIBERATION_BOLD_ITALIC),
        }
    }

    fn font(&self, style: FontStyle) -> &Font<'static> {
        match style {
            FontStyle::Regular => &self.regular,
            FontStyle::Bold => &self.bold,
            FontStyle::Italic => &self.italic,
            FontStyle::BoldItalic => &self.bold_italic,
        }
    }

    /// Escala equivalente al tamaño em de PDF.
    ///
    /// `rusttype::Scale` se define sobre la altura de píxel de la fuente
    /// (ascendente − descendente), mientras que el tamaño de PDF es el em:
    /// se corrige por `(ascendente − descendente) / units_per_em`. Sin esta
    /// corrección los textos se subestiman ~12 % y desbordan el margen.
    fn em_scale(&self, size_pt: f64, style: FontStyle) -> Scale {
        let font = self.font(style);
        let units = f32::from(font.units_per_em());
        let metrics = font.v_metrics_unscaled();
        let factor = (metrics.ascent - metrics.descent) / units;
        Scale::uniform(size_pt as f32 * factor)
    }

    /// Ancho de un texto en milímetros para un tamaño en puntos.
    pub fn width_mm(&self, text: &str, size_pt: f64, style: FontStyle) -> f64 {
        let font = self.font(style);
        let scale = self.em_scale(size_pt, style);
        let mut width = 0.0f32;
        let mut previous: Option<rusttype::GlyphId> = None;
        for ch in text.chars() {
            let glyph = font.glyph(ch);
            let id = glyph.id();
            if let Some(prev) = previous {
                width += font.pair_kerning(scale, prev, id);
            }
            width += glyph.scaled(scale).h_metrics().advance_width;
            previous = Some(id);
        }
        f64::from(width) * PT_TO_MM
    }
}

/// Mapa de caracteres Unicode fuera de WinAnsi hacia equivalentes seguros.
fn fallback(ch: char) -> Option<&'static str> {
    Some(match ch {
        '→' => "->",
        '←' => "<-",
        '≥' => ">=",
        '≤' => "<=",
        '≠' => "!=",
        '✓' | '✔' => "OK",
        '✗' | '✘' => "X",
        '₡' => "COP ",
        '€' => "EUR ",
        '×' => "x",
        '−' => "-",
        '\u{a0}' => " ",
        '\u{2009}' | '\u{202f}' => " ",
        '\u{200b}' => "",
        '\u{2026}' => "...",
        _ => return None,
    })
}

/// Deja el texto en caracteres representables con `WinAnsiEncoding`.
///
/// Conserva ASCII, Latin-1 (español completo) y la puntuación tipográfica que
/// WinAnsi sí define (guiones largos, comillas curvas, viñeta, punto medio).
pub fn sanitize(input: &str) -> String {
    let mut output = String::with_capacity(input.len());
    for ch in input.chars() {
        let code = ch as u32;
        let keep = code <= 0x7f
            || (0xa0..=0xff).contains(&code)
            || matches!(
                ch,
                '€' | '‚'
                    | 'ƒ'
                    | '„'
                    | '…'
                    | '†'
                    | '‡'
                    | 'ˆ'
                    | '‰'
                    | 'Š'
                    | '‹'
                    | 'Œ'
                    | 'Ž'
                    | '‘'
                    | '’'
                    | '“'
                    | '”'
                    | '•'
                    | '–'
                    | '—'
                    | '˜'
                    | '™'
                    | 'š'
                    | '›'
                    | 'œ'
                    | 'ž'
                    | 'Ÿ'
            );
        if keep {
            output.push(ch);
        } else if let Some(replacement) = fallback(ch) {
            output.push_str(replacement);
        } else {
            output.push('?');
        }
    }
    output
}

/// Parte un texto en líneas que caben en `max_mm`, respetando palabras.
///
/// Las palabras más largas que el ancho disponible se cortan por caracteres.
pub fn wrap(
    text: &str,
    max_mm: f64,
    size_pt: f64,
    style: FontStyle,
    metrics: &Metrics,
) -> Vec<String> {
    let text = sanitize(text);
    let fits = |candidate: &str| metrics.width_mm(candidate, size_pt, style) <= max_mm;
    let mut lines = Vec::new();
    for raw_line in text.split('\n') {
        let mut current = String::new();
        for word in raw_line.split_whitespace() {
            let candidate = if current.is_empty() {
                word.to_string()
            } else {
                format!("{current} {word}")
            };
            if fits(&candidate) {
                current = candidate;
                continue;
            }
            if !current.is_empty() {
                lines.push(std::mem::take(&mut current));
            }
            if fits(word) {
                current = word.to_string();
                continue;
            }
            // Palabra única más ancha que la columna: corte por caracteres.
            let mut piece = String::new();
            for ch in word.chars() {
                let candidate = format!("{piece}{ch}");
                if !fits(&candidate) && !piece.is_empty() {
                    lines.push(std::mem::take(&mut piece));
                }
                piece.push(ch);
            }
            current = piece;
        }
        lines.push(current);
    }
    if lines.is_empty() {
        lines.push(String::new());
    }
    lines
}

/// Recorta un texto con elipsis si excede el ancho.
pub fn ellipsize(
    text: &str,
    max_mm: f64,
    size_pt: f64,
    style: FontStyle,
    metrics: &Metrics,
) -> String {
    let text = sanitize(text);
    if metrics.width_mm(&text, size_pt, style) <= max_mm {
        return text;
    }
    let mut output = String::new();
    for ch in text.chars() {
        let candidate = format!("{output}{ch}…");
        if metrics.width_mm(&candidate, size_pt, style) > max_mm {
            break;
        }
        output.push(ch);
    }
    format!("{}…", output.trim_end())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sanitize_keeps_spanish_and_maps_symbols() {
        assert_eq!(sanitize("Préstamo · Bogotá"), "Préstamo · Bogotá");
        assert_eq!(sanitize("mora → saldo"), "mora -> saldo");
        assert_eq!(sanitize("✓ pagado"), "OK pagado");
        assert_eq!(sanitize("A\u{200b}B"), "AB");
        assert_eq!(sanitize("₡ 100"), "COP  100");
        // Los caracteres emoji no son representables: nunca se pierden en silencio.
        assert_eq!(sanitize("ok 😀"), "ok ?");
    }

    #[test]
    fn width_matches_pdf_rendering() {
        // "pendiente" a 9 pt ocupa 39,53 pt en el PDF renderizado con
        // Helvetica (medido con pdftotext -bbox). La medición debe coincidir
        // dentro de una décima de punto.
        let metrics = Metrics::load();
        let mm = metrics.width_mm("pendiente", 9.0, FontStyle::Regular);
        let pt = mm / PT_TO_MM;
        assert!((pt - 39.53).abs() < 0.1, "medido {pt} pt");
    }

    #[test]
    fn wrap_respects_width() {
        let metrics = Metrics::load();
        let lines = wrap(
            "Comprobante de abono con un texto suficientemente largo para partirse en varias líneas",
            40.0,
            8.0,
            FontStyle::Regular,
            &metrics,
        );
        assert!(lines.len() > 1);
        for line in &lines {
            assert!(metrics.width_mm(line, 8.0, FontStyle::Regular) <= 40.0 + 0.01);
        }
    }

    #[test]
    fn wrap_breaks_very_long_words() {
        let metrics = Metrics::load();
        let lines = wrap(
            "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
            20.0,
            8.0,
            FontStyle::Regular,
            &metrics,
        );
        assert!(lines.len() > 1);
        for line in &lines {
            assert!(metrics.width_mm(line, 8.0, FontStyle::Regular) <= 20.0 + 0.01);
        }
    }

    #[test]
    fn ellipsize_shortens() {
        let metrics = Metrics::load();
        let short = ellipsize("Cliente", 30.0, 8.0, FontStyle::Regular, &metrics);
        assert_eq!(short, "Cliente");
        let long = ellipsize(
            "Cliente con un nombre extremadamente largo que no cabe",
            25.0,
            8.0,
            FontStyle::Regular,
            &metrics,
        );
        assert!(long.ends_with('…'));
        assert!(metrics.width_mm(&long, 8.0, FontStyle::Regular) <= 25.0 + 0.01);
    }
}
