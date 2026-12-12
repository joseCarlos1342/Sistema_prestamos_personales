//! Utilidades compartidas por las pruebas de los documentos.

/// Texto extraído de un PDF (palabras separadas por espacios simples).
pub fn text_of(pdf: &[u8]) -> String {
    let document = lopdf::Document::load_mem(pdf).expect("PDF válido");
    let pages: Vec<u32> = document.get_pages().keys().copied().collect();
    let raw = document.extract_text(&pages).unwrap_or_default();
    raw.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// Número de páginas de un PDF.
pub fn pages_of(pdf: &[u8]) -> usize {
    lopdf::Document::load_mem(pdf)
        .expect("PDF válido")
        .get_pages()
        .len()
}
