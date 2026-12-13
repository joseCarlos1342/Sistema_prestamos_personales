#![no_main]

use libfuzzer_sys::fuzz_target;
use loan_storage::mappers::date_from_text;

fuzz_target!(|data: &[u8]| {
    if let Ok(text) = std::str::from_utf8(data) {
        let _ = date_from_text(text);
    }
});
