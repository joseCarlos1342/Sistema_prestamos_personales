//! Tipos monetarios exactos.
//!
//! `Money` representa importes en centavos usando `rust_decimal::Decimal`
//! (base 10, hasta 28 dígitos significativos). Nunca se usa punto flotante.

use std::fmt;
use std::ops::{Add, AddAssign, Sub};

use rust_decimal::{Decimal, RoundingStrategy};
use serde::{Deserialize, Serialize};

/// Cuantiza un decimal a centavos con `ROUND_HALF_UP` (mitad fuera de cero),
/// equivalente a `Decimal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`.
pub fn quantize_cent(value: Decimal) -> Decimal {
    value.round_dp_with_strategy(2, RoundingStrategy::MidpointAwayFromZero)
}

/// Importe monetario exacto con 2 decimales.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
pub struct Money(Decimal);

impl Money {
    pub const ZERO: Money = Money(Decimal::ZERO);

    /// Crea un importe cuantizado a centavos.
    pub fn new(value: Decimal) -> Self {
        Self(quantize_cent(value))
    }

    /// Construye desde una cadena decimal exacta (`"1234.56"`).
    pub fn parse(text: &str) -> Result<Self, rust_decimal::Error> {
        Ok(Self::new(Decimal::from_str_exact(text)?))
    }

    /// Construye a partir de un `f64` reproduciendo la semántica de Python
    /// `Decimal(str(valor))`: se usa la representación decimal más corta que
    /// round-trips, no la expansión binaria exacta.
    ///
    /// Devuelve `None` para `NaN` e infinitos: nunca se enmascaran como 0.
    pub fn from_f64_repr(value: f64) -> Option<Self> {
        if !value.is_finite() {
            return None;
        }
        let text = format!("{value}");
        Some(Self::new(
            Decimal::from_str_exact(&text).unwrap_or(Decimal::ZERO),
        ))
    }

    /// Valor decimal interno (ya cuantizado a centavos).
    pub fn value(self) -> Decimal {
        self.0
    }

    pub fn is_zero(self) -> bool {
        self.0.is_zero()
    }

    pub fn is_positive(self) -> bool {
        self.0.is_sign_positive() && !self.0.is_zero()
    }

    pub fn is_negative(self) -> bool {
        self.0.is_sign_negative() && !self.0.is_zero()
    }

    pub fn min(self, other: Self) -> Self {
        if self.0 <= other.0 { self } else { other }
    }

    pub fn max(self, other: Self) -> Self {
        if self.0 >= other.0 { self } else { other }
    }

    /// Suma sin cuantizar (para agregados intermedios que ya son centavos).
    pub fn raw(self) -> Decimal {
        self.0
    }
}

impl Default for Money {
    fn default() -> Self {
        Self::ZERO
    }
}

impl From<Decimal> for Money {
    fn from(value: Decimal) -> Self {
        Self::new(value)
    }
}

impl From<i64> for Money {
    fn from(value: i64) -> Self {
        Self::new(Decimal::from(value))
    }
}

impl Add for Money {
    type Output = Money;
    fn add(self, rhs: Self) -> Self::Output {
        Self::new(self.0 + rhs.0)
    }
}

impl AddAssign for Money {
    fn add_assign(&mut self, rhs: Self) {
        self.0 = quantize_cent(self.0 + rhs.0);
    }
}

impl Sub for Money {
    type Output = Money;
    fn sub(self, rhs: Self) -> Self::Output {
        Self::new(self.0 - rhs.0)
    }
}

impl std::ops::SubAssign for Money {
    fn sub_assign(&mut self, rhs: Self) {
        self.0 = quantize_cent(self.0 - rhs.0);
    }
}

impl fmt::Display for Money {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{:.2}", self.0)
    }
}

/// Tasa de interés mensual expresada como fracción decimal (0.03 = 3 %).
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
pub struct Rate(Decimal);

impl Rate {
    pub const ZERO: Rate = Rate(Decimal::ZERO);

    pub fn new(value: Decimal) -> Self {
        Self(value)
    }

    /// Igual que [`Money::from_f64_repr`]: `None` para `NaN` e infinitos.
    pub fn from_f64_repr(value: f64) -> Option<Self> {
        if !value.is_finite() {
            return None;
        }
        Some(Self(
            Decimal::from_str_exact(&format!("{value}")).unwrap_or(Decimal::ZERO),
        ))
    }

    pub fn value(self) -> Decimal {
        self.0
    }

    /// Tasa efectiva de un período de `period_days` días:
    /// `tasa_mensual * días / 30` (fórmula del sistema original).
    pub fn period_rate(self, period_days: i64) -> Decimal {
        (self.0 * Decimal::from(period_days)) / Decimal::from(30)
    }
}

impl fmt::Display for Rate {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::str::FromStr;

    #[test]
    fn money_helpers_and_conversions() {
        assert!(Money::ZERO.is_zero());
        assert!(!Money::from(1i64).is_zero());
        assert_eq!(Money::from(5i64).max(Money::from(3i64)), Money::from(5i64));
        assert_eq!(Money::from(3i64).max(Money::from(5i64)), Money::from(5i64));
        assert_eq!(Money::from(5i64).min(Money::from(3i64)), Money::from(3i64));
        assert_eq!(Money::from(3i64).min(Money::from(5i64)), Money::from(3i64));
        assert_eq!(Money::from(2i64).raw(), Decimal::from(2));
        assert!(Money::parse("no-es-numero").is_err());
        assert_eq!(
            Money::from(Decimal::new(125, 2)),
            Money::from(Decimal::new(125, 2))
        );
        assert!(Money::from(-1i64).is_negative());
        assert!(!Money::ZERO.is_negative());
        let mut sum = Money::from(1i64);
        sum += Money::from(2i64);
        assert_eq!(sum, Money::from(3i64));
        assert_eq!(Rate::new(Decimal::new(25, 3)).to_string(), "0.025");
    }

    #[test]
    fn quantizes_half_up_away_from_zero() {
        assert_eq!(
            Money::new(Decimal::from_str("10.005").unwrap()).to_string(),
            "10.01"
        );
        assert_eq!(
            Money::new(Decimal::from_str("10.004").unwrap()).to_string(),
            "10.00"
        );
        assert_eq!(
            Money::new(Decimal::from_str("-10.005").unwrap()).to_string(),
            "-10.01"
        );
    }

    #[test]
    fn f64_repr_matches_python_str() {
        assert_eq!(Money::from_f64_repr(0.1).unwrap().to_string(), "0.10");
        assert_eq!(Money::from_f64_repr(0.03).unwrap().to_string(), "0.03");
        assert_eq!(
            Rate::from_f64_repr(0.03).unwrap().value(),
            Decimal::from_str("0.03").unwrap()
        );
    }

    #[test]
    fn f64_repr_rejects_non_finite_values() {
        for value in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
            assert_eq!(Money::from_f64_repr(value), None, "Money {value}");
            assert_eq!(Rate::from_f64_repr(value), None, "Rate {value}");
        }
    }

    #[test]
    fn rate_period_scales_by_days() {
        let rate = Rate::new(Decimal::from_str("0.03").unwrap());
        assert_eq!(rate.period_rate(30), Decimal::from_str("0.03").unwrap());
        assert_eq!(rate.period_rate(15), Decimal::from_str("0.015").unwrap());
    }
}
