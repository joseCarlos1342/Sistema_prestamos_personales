//! Sistema documental PDF basado en Typst 0.15 embebido en Rust.
//!
//! Arquitectura de capas:
//! 1. Obtención de datos (capa web / servicios de aplicación).
//! 2. Modelos financieros tipados (`documents::*`) con `Money` y `Rate` exactos.
//! 3. Formateo es-CO (`format`) y serialización JSON segura (sin inyección de marcado).
//! 4. Composición editorial (`templates/components.typ` + plantilla por documento).
//! 5. Compilación y exportación PDF nativa (`engine`) con fuentes Onest y Chivo Mono embebidas.

pub mod documents;
pub mod engine;
pub mod format;

#[cfg(test)]
pub(crate) mod test_util;
