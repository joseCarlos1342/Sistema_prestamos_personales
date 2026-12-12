//! Tema visual de los documentos PDF.
//!
//! Un único lenguaje documental para todos los informes: tinta pizarra para
//! el texto, verde teal corporativo para el acento y colores semánticos que
//! siempre van acompañados de una etiqueta textual (los documentos deben
//! seguir siendo legibles impresos en escala de grises).

use printpdf::Color;

/// Color RGB de 8 bits.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Rgb8(pub u8, pub u8, pub u8);

impl Rgb8 {
    /// Convierte a color de `printpdf` (rango 0.0–1.0).
    pub fn color(self) -> Color {
        Color::Rgb(printpdf::Rgb::new(
            f64::from(self.0) / 255.0,
            f64::from(self.1) / 255.0,
            f64::from(self.2) / 255.0,
            None,
        ))
    }
}

/// Paleta del documento.
pub mod palette {
    use super::Rgb8;

    /// Teal corporativo (acento principal).
    pub const BRAND: Rgb8 = Rgb8(15, 118, 110);
    /// Teal profundo para títulos.
    pub const BRAND_DEEP: Rgb8 = Rgb8(13, 74, 69);
    /// Tinta principal (títulos).
    pub const INK: Rgb8 = Rgb8(15, 23, 42);
    /// Texto de cuerpo.
    pub const BODY: Rgb8 = Rgb8(51, 65, 85);
    /// Texto secundario.
    pub const MUTED: Rgb8 = Rgb8(100, 116, 139);
    /// Bordes y separadores.
    pub const BORDER: Rgb8 = Rgb8(214, 221, 230);
    /// Fondo de superficies suaves.
    pub const SURFACE: Rgb8 = Rgb8(246, 248, 250);
    /// Fondo de cabecera de tabla.
    pub const HEADER_FILL: Rgb8 = Rgb8(238, 243, 243);
    /// Blanco.
    pub const WHITE: Rgb8 = Rgb8(255, 255, 255);
    /// Positivo / pagado.
    pub const SUCCESS: Rgb8 = Rgb8(21, 127, 75);
    /// Advertencia / pendiente.
    pub const WARNING: Rgb8 = Rgb8(138, 83, 0);
    /// Peligro / mora / vencido.
    pub const DANGER: Rgb8 = Rgb8(179, 38, 30);
    /// Informativo.
    pub const INFO: Rgb8 = Rgb8(29, 78, 216);
}

/// Estilo tipográfico dentro de la familia Helvetica.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FontStyle {
    Regular,
    Bold,
    Italic,
    BoldItalic,
}

/// Tamaños de texto en puntos.
pub mod size {
    /// Título de portada.
    pub const TITLE: f64 = 20.0;
    /// Subtítulo de portada.
    pub const SUBTITLE: f64 = 10.5;
    /// Título de sección.
    pub const SECTION: f64 = 11.5;
    /// Encabezado de bloque.
    pub const HEADING: f64 = 9.5;
    /// Cuerpo.
    pub const BODY: f64 = 9.0;
    /// Texto de tabla.
    pub const TABLE: f64 = 7.8;
    /// Texto pequeño.
    pub const SMALL: f64 = 7.6;
    /// Microtexto (pie, notas legales).
    pub const MICRO: f64 = 6.8;
    /// Valor de indicador (KPI).
    pub const KPI: f64 = 14.0;
}

/// Espaciados verticales en milímetros.
pub mod space {
    /// Separación entre secciones.
    pub const SECTION: f64 = 7.0;
    /// Separación entre bloques.
    pub const BLOCK: f64 = 4.0;
    /// Separación fina.
    pub const TIGHT: f64 = 2.0;
    /// Alto de línea base para texto de cuerpo (factor).
    pub const LINE: f64 = 1.38;
}

/// Márgenes de la página en milímetros.
#[derive(Debug, Clone, Copy)]
pub struct Margins {
    pub top: f64,
    pub right: f64,
    pub bottom: f64,
    pub left: f64,
}

impl Default for Margins {
    fn default() -> Self {
        Self {
            top: 17.0,
            right: 16.0,
            bottom: 17.0,
            left: 16.0,
        }
    }
}

/// Dimensiones de la página.
pub mod page {
    /// Ancho carta en mm.
    pub const LETTER_WIDTH: f64 = 215.9;
    /// Alto carta en mm.
    pub const LETTER_HEIGHT: f64 = 279.4;
}
