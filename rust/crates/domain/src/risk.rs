//! Evaluación de riesgo crediticio: reglas puras de scoring.
//!
//! Réplica de `app/domain/services/risk.py`:
//! `score = clamp(300, 850, int(histórico * 0.40 + mora * 0.60))` con la tabla
//! de mora del original. Se documentan y conservan las semánticas heredadas
//! (truncamiento de `int()`), registradas en `rust/BUG_REGISTER.md`.

use serde::{Deserialize, Serialize};

use crate::entities::RiskLevel;

/// Resultado de evaluar el riesgo de un préstamo.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RiskResult {
    pub level: RiskLevel,
    /// Probabilidad de impago en porcentaje entero (15, 45 u 80).
    pub default_probability: u8,
    pub reason: String,
    pub score: i32,
}

impl RiskResult {
    /// Probabilidad como fracción decimal (0.15, 0.45, 0.80).
    pub fn probability_fraction(&self) -> rust_decimal::Decimal {
        rust_decimal::Decimal::new(i64::from(self.default_probability), 2)
    }
}

/// Préstamo no encontrado: riesgo alto con score mínimo.
pub fn not_found() -> RiskResult {
    RiskResult {
        level: RiskLevel::High,
        default_probability: 100,
        reason: "Préstamo no encontrado".into(),
        score: 300,
    }
}

/// Préstamo liquidado o en estado cerrado: riesgo bajo.
pub fn settled(reason: &str) -> RiskResult {
    RiskResult {
        level: RiskLevel::Low,
        default_probability: 0,
        reason: reason.into(),
        score: 850,
    }
}

/// Score de mora según días de atraso (tabla del original).
pub fn overdue_score(days: u32) -> i32 {
    match days {
        0 => 850,
        1..=7 => 700,
        8..=15 => 500,
        16..=30 => 350,
        31..=60 => 200,
        61..=90 => 100,
        _ => 50,
    }
}

/// Score híbrido final: 40 % histórico del cliente + 60 % mora, truncado y
/// limitado a [300, 850].
pub fn hybrid_score(historical_score: i32, days_overdue: u32) -> i32 {
    let mora = overdue_score(days_overdue);
    let weighted = f64::from(historical_score) * 0.40 + f64::from(mora) * 0.60;
    // int() de Python trunca hacia cero.
    (weighted as i32).clamp(300, 850)
}

/// Clasifica a partir del score histórico del cliente y los días de atraso.
pub fn classify(historical_score: i32, days_overdue: u32) -> RiskResult {
    let score = hybrid_score(historical_score, days_overdue);
    let (level, probability, base) = if score >= 650 {
        (RiskLevel::Low, 15, "Buen perfil")
    } else if score >= 450 {
        (RiskLevel::Medium, 45, "Monitorear")
    } else {
        (RiskLevel::High, 80, "Riesgo Alto")
    };
    let mut reason = format!("{base} (Score: {score}).");
    if days_overdue > 0 {
        let suffix = match level {
            RiskLevel::Low => format!(" Retraso menor de {days_overdue}d."),
            RiskLevel::Medium => format!(" {days_overdue}d de atraso."),
            RiskLevel::High => format!(" Mora de {days_overdue} días."),
        };
        reason.push_str(&suffix);
    }
    RiskResult {
        level,
        default_probability: probability,
        reason,
        score,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn low_risk_with_overdue_days_mentions_delay() {
        // Score histórico altísimo y un día de atraso → nivel bajo con sufijo.
        let result = classify(850, 1);
        assert_eq!(result.level, RiskLevel::Low);
        assert!(
            result.reason.contains("Retraso menor de 1d."),
            "{}",
            result.reason
        );
    }

    #[test]
    fn overdue_table_matches_original() {
        assert_eq!(overdue_score(0), 850);
        assert_eq!(overdue_score(1), 700);
        assert_eq!(overdue_score(7), 700);
        assert_eq!(overdue_score(8), 500);
        assert_eq!(overdue_score(15), 500);
        assert_eq!(overdue_score(16), 350);
        assert_eq!(overdue_score(30), 350);
        assert_eq!(overdue_score(31), 200);
        assert_eq!(overdue_score(60), 200);
        assert_eq!(overdue_score(61), 100);
        assert_eq!(overdue_score(90), 100);
        assert_eq!(overdue_score(91), 50);
    }

    #[test]
    fn hybrid_score_truncates_and_clamps() {
        // 500*0.4 + 850*0.6 = 710
        assert_eq!(hybrid_score(500, 0), 710);
        // 300*0.4 + 50*0.6 = 150 → clamp 300
        assert_eq!(hybrid_score(300, 120), 300);
        // 850*0.4 + 850*0.6 = 850
        assert_eq!(hybrid_score(850, 0), 850);
        // Truncamiento: 501*0.4 + 700*0.6 = 620.4 → 620
        assert_eq!(hybrid_score(501, 3), 620);
        // 100*0.4 + 850*0.6 = 550
        assert_eq!(hybrid_score(100, 0), 550);
    }

    #[test]
    fn classification_levels_and_reasons() {
        let low = classify(800, 0);
        assert_eq!(low.level, RiskLevel::Low);
        assert_eq!(low.default_probability, 15);
        assert_eq!(low.reason, "Buen perfil (Score: 830).");

        let medium = classify(500, 10);
        assert_eq!(medium.level, RiskLevel::Medium);
        assert_eq!(medium.default_probability, 45);
        assert!(medium.reason.contains("Monitorear"));
        assert!(medium.reason.contains("10d de atraso"));

        let high = classify(300, 60);
        assert_eq!(high.level, RiskLevel::High);
        assert_eq!(high.default_probability, 80);
        assert!(high.reason.contains("Mora de 60 días"));
    }

    #[test]
    fn special_results() {
        assert_eq!(not_found().score, 300);
        assert_eq!(not_found().default_probability, 100);
        assert_eq!(
            settled("Préstamo liquidado (Saldo $0)").level,
            RiskLevel::Low
        );
        assert_eq!(settled("x").probability_fraction().to_string(), "0.00");
    }
}
