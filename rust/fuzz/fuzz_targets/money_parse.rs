#![no_main]

use libfuzzer_sys::fuzz_target;
use loan_domain::money::Money;

fuzz_target!(|data: &[u8]| {
    if let Ok(text) = std::str::from_utf8(data) {
        let _ = Money::parse(text);
    }
});
