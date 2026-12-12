//! Sistema documental PDF: motor de composición, tema visual y documentos.
//!
//! El flujo separa datos, modelo financiero, formateo y composición:
//! - [`canvas`] paginan y dibujan con `printpdf` (fuentes estándar de PDF).
//! - [`components`] y [`charts`] aportan las piezas visuales reutilizables.
//! - [`documents`] construye cada informe a partir de modelos tipados que
//!   reciben importes exactos (`Money`) y los formatean solo al dibujar.

pub mod canvas;
pub mod charts;
pub mod components;
pub mod documents;
pub mod format;
pub mod text;
pub mod theme;

#[cfg(test)]
pub(crate) mod test_util;

pub use canvas::{Canvas, Chrome, RenderOptions, render};
