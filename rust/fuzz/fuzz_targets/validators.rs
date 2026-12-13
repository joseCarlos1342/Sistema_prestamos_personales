#![no_main]

use libfuzzer_sys::fuzz_target;
use loan_domain::normalization::normalize_string;
use loan_domain::totp::decode_secret;
use loan_domain::validators::{validate_client_name, validate_password, validate_username};

fuzz_target!(|data: &[u8]| {
    if let Ok(text) = std::str::from_utf8(data) {
        let _ = validate_username(text);
        let _ = validate_password(text);
        let _ = validate_client_name(text);
        let _ = normalize_string(text);
        let _ = decode_secret(text);
    }
});
