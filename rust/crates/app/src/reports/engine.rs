//! Motor de composición PDF sobre Typst 0.15 embebido (100 % nativo Rust).
//!
//! Seguridad y determinismo:
//! - Las plantillas `.typ` y las fuentes `Onest` y `Chivo Mono` viven compiladas
//!   dentro del binario; no hay acceso al sistema de archivos ni red.
//! - Los datos variables de cada informe se inyectan exclusivamente como JSON en
//!   `/data.json`, nunca interpolados como código fuente Typst: esto impide por
//!   construcción cualquier inyección de marcado o código.
//! - La librería estándar de Typst, el catálogo de fuentes y las plantillas
//!   preparseadas se inicializan una sola vez (`OnceLock`) y se comparten entre
//!   todas las solicitudes concurrentes.

use std::collections::HashMap;
use std::sync::OnceLock;

use chrono::{Datelike, NaiveDate};
use serde::Serialize;
use typst::diag::{FileError, FileResult};
use typst::foundations::{Bytes, Datetime, Duration, Smart};
use typst::syntax::{FileId, RootedPath, Source, VirtualPath, VirtualRoot};
use typst::text::{Font, FontBook};
use typst::utils::LazyHash;
use typst::{Library, LibraryExt, World, WorldExt};
use typst_layout::PagedDocument;
use typst_pdf::PdfOptions;

use crate::AppError;

const ONEST_FONT: &[u8] = include_bytes!("../../assets/fonts/Onest-Variable.ttf");
const CHIVO_MONO_FONT: &[u8] = include_bytes!("../../assets/fonts/ChivoMono-Variable.ttf");

/// Plantillas estáticas embebidas en el binario.
const TEMPLATES: &[(&str, &str)] = &[
    ("/components.typ", include_str!("templates/components.typ")),
    ("/simulation.typ", include_str!("templates/simulation.typ")),
    ("/statement.typ", include_str!("templates/statement.typ")),
    ("/receipt.typ", include_str!("templates/receipt.typ")),
    (
        "/client_external.typ",
        include_str!("templates/client_external.typ"),
    ),
    (
        "/client_internal.typ",
        include_str!("templates/client_internal.typ"),
    ),
    (
        "/refinancing_proposal.typ",
        include_str!("templates/refinancing_proposal.typ"),
    ),
    (
        "/refinancing_receipt.typ",
        include_str!("templates/refinancing_receipt.typ"),
    ),
    (
        "/consolidation_proposal.typ",
        include_str!("templates/consolidation_proposal.typ"),
    ),
    (
        "/consolidation_receipt.typ",
        include_str!("templates/consolidation_receipt.typ"),
    ),
    ("/executive.typ", include_str!("templates/executive.typ")),
    ("/economic.typ", include_str!("templates/economic.typ")),
    ("/portfolio.typ", include_str!("templates/portfolio.typ")),
    ("/calendar.typ", include_str!("templates/calendar.typ")),
    ("/activity.typ", include_str!("templates/activity.typ")),
    ("/risk.typ", include_str!("templates/risk.typ")),
];

struct SharedRuntime {
    library: LazyHash<Library>,
    book: LazyHash<FontBook>,
    fonts: Vec<Font>,
    sources: HashMap<FileId, Source>,
    files: HashMap<FileId, Bytes>,
    template_ids: HashMap<&'static str, FileId>,
    data_id: FileId,
}

static RUNTIME: OnceLock<SharedRuntime> = OnceLock::new();

fn file_id(path: &str) -> FileId {
    FileId::new(RootedPath::new(
        VirtualRoot::Project,
        VirtualPath::new(path).expect("ruta virtual válida"),
    ))
}

fn runtime() -> &'static SharedRuntime {
    RUNTIME.get_or_init(|| {
        let mut book = FontBook::new();
        let mut fonts = Vec::new();
        for blob in [ONEST_FONT, CHIVO_MONO_FONT] {
            let bytes = Bytes::new(blob.to_vec());
            for font in Font::iter(bytes) {
                book.push(font.info().clone());
                fonts.push(font);
            }
        }
        let mut sources = HashMap::new();
        let mut files = HashMap::new();
        let mut template_ids = HashMap::new();
        for &(path, content) in TEMPLATES {
            let id = file_id(path);
            sources.insert(id, Source::new(id, content.to_string()));
            files.insert(id, Bytes::from_string(content.to_string()));
            template_ids.insert(path, id);
        }
        let data_id = file_id("/data.json");
        SharedRuntime {
            library: LazyHash::new(Library::default()),
            book: LazyHash::new(book),
            fonts,
            sources,
            files,
            template_ids,
            data_id,
        }
    })
}

struct DocumentWorld<'a> {
    rt: &'a SharedRuntime,
    main: FileId,
    data: Bytes,
    today: NaiveDate,
}

impl World for DocumentWorld<'_> {
    fn library(&self) -> &LazyHash<Library> {
        &self.rt.library
    }

    fn book(&self) -> &LazyHash<FontBook> {
        &self.rt.book
    }

    fn main(&self) -> FileId {
        self.main
    }

    fn source(&self, id: FileId) -> FileResult<Source> {
        self.rt
            .sources
            .get(&id)
            .cloned()
            .ok_or_else(|| FileError::NotFound(id.get().vpath().get_with_slash().into()))
    }

    fn file(&self, id: FileId) -> FileResult<Bytes> {
        if id == self.rt.data_id {
            return Ok(self.data.clone());
        }
        self.rt
            .files
            .get(&id)
            .cloned()
            .ok_or_else(|| FileError::NotFound(id.get().vpath().get_with_slash().into()))
    }

    fn font(&self, index: usize) -> Option<Font> {
        self.rt.fonts.get(index).cloned()
    }

    fn today(&self, _offset: Option<Duration>) -> Option<Datetime> {
        Datetime::from_ymd(
            self.today.year(),
            self.today.month() as u8,
            self.today.day() as u8,
        )
    }
}

/// Compila la plantilla indicada con los datos serializados a JSON y devuelve
/// los bytes del PDF generado.
pub fn render_template<T: Serialize>(
    template_path: &str,
    data: &T,
    today: NaiveDate,
) -> Result<Vec<u8>, AppError> {
    let rt = runtime();
    let main = *rt
        .template_ids
        .get(template_path)
        .ok_or_else(|| AppError::Business(format!("Plantilla PDF desconocida: {template_path}")))?;

    let json = serde_json::to_string(data).map_err(|err| {
        AppError::Business(format!("Error al serializar datos del informe: {err}"))
    })?;

    let world = DocumentWorld {
        rt,
        main,
        data: Bytes::from_string(json),
        today,
    };

    let compiled = typst::compile::<PagedDocument>(&world);
    let document = compiled.output.map_err(|errors| {
        let details = errors
            .iter()
            .map(|e| {
                let loc = e
                    .span
                    .id()
                    .and_then(|id| {
                        let src = world.source(id).ok()?;
                        let range = world.range(e.span)?;
                        let line = src.lines().byte_to_line(range.start)? + 1;
                        let col = src.lines().byte_to_column(range.start)? + 1;
                        Some(format!(
                            "{}:{line}:{col}: ",
                            id.get().vpath().get_with_slash()
                        ))
                    })
                    .unwrap_or_default();
                format!("{loc}{}", e.message)
            })
            .collect::<Vec<_>>()
            .join("; ");
        AppError::Business(format!(
            "Error al componer documento PDF ({template_path}): {details}"
        ))
    })?;

    let options = PdfOptions {
        creator: Smart::Custom(Some("Sistema de Gestión de Préstamos".to_string())),
        ..Default::default()
    };

    typst_pdf::pdf(&document, &options).map_err(|errors| {
        let details = errors
            .iter()
            .map(|e| e.message.as_str())
            .collect::<Vec<_>>()
            .join("; ");
        AppError::Business(format!(
            "Error al exportar PDF ({template_path}): {details}"
        ))
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unknown_template_and_compile_errors_are_reported() {
        let today = NaiveDate::from_ymd_opt(2026, 12, 12).unwrap();
        let err = render_template("/no-existe.typ", &serde_json::json!({}), today).unwrap_err();
        assert!(err.to_string().contains("desconocida"), "{err}");

        // Plantilla válida con estructura JSON incompatible produce error formateado con ubicación.
        let err = render_template("/activity.typ", &serde_json::json!({"invalido": 1}), today)
            .unwrap_err();
        assert!(err.to_string().contains("Error al componer"), "{err}");

        // Cobertura directa de World::today, source NotFound y file NotFound.
        let rt = runtime();
        let world = DocumentWorld {
            rt,
            main: rt.template_ids["/activity.typ"],
            data: Bytes::from_string("{}".to_string()),
            today,
        };
        let dt = world.today(None).unwrap();
        assert_eq!(
            (dt.year(), dt.month(), dt.day()),
            (Some(2026), Some(12), Some(12))
        );
        let missing = file_id("/inexistente.typ");
        assert!(world.source(missing).is_err());
        assert!(world.file(missing).is_err());
    }
}
