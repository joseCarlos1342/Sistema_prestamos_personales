//! Normalización de texto para comparaciones y para la función SQL
//! `NORMALIZE` (equivalente a `app/utils/normalization.py`).

use unicode_normalization::UnicodeNormalization;
use unicode_normalization::char::is_combining_mark;

/// Elimina diacríticos (NFD → filtra marcas de combinación → NFC).
pub fn strip_accents(text: &str) -> String {
    text.nfd()
        .filter(|c| !is_combining_mark(*c))
        .collect::<String>()
        .nfc()
        .collect()
}

/// Colapsa espacios múltiples y recorta.
fn collapse_spaces(text: &str) -> String {
    text.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// Normaliza para comparaciones: minúsculas, sin acentos, espacios simples.
pub fn normalize_string(text: &str) -> String {
    let lowered = text.trim().to_lowercase();
    collapse_spaces(&strip_accents(&lowered))
}

/// Normaliza un nombre de cliente para almacenamiento: sin acentos, espacios
/// simples y Title Case (`'ramón cardona' → 'Ramon Cardona'`).
pub fn normalize_client_name(name: &str) -> String {
    let stripped = collapse_spaces(&strip_accents(name.trim()));
    stripped
        .split(' ')
        .map(title_word)
        .collect::<Vec<_>>()
        .join(" ")
}

/// Reproduce `str.title()` a nivel de palabra: primera letra en mayúscula y
/// el resto en minúsculas.
fn title_word(word: &str) -> String {
    let mut chars = word.chars();
    match chars.next() {
        Some(first) => first.to_uppercase().collect::<String>() + &chars.as_str().to_lowercase(),
        None => String::new(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn strips_accents_and_collapses_spaces() {
        assert_eq!(normalize_string("  Ramón   Cardona "), "ramon cardona");
        assert_eq!(normalize_string("ÑANDÚ"), "nandu");
        assert_eq!(normalize_string(""), "");
    }

    #[test]
    fn client_names_are_title_cased() {
        assert_eq!(normalize_client_name("ramón cardona"), "Ramon Cardona");
        assert_eq!(
            normalize_client_name("ALEJANDRO CAICEDO "),
            "Alejandro Caicedo"
        );
        assert_eq!(normalize_client_name("victor  bahamon"), "Victor Bahamon");
        assert_eq!(normalize_client_name("  jorge reyes  "), "Jorge Reyes");
        assert_eq!(normalize_client_name(""), "");
    }
}
