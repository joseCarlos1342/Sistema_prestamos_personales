//! Motor de puntaje crediticio y límite sugerido v2 (escala unificada 0–1000).
//!
//! Funciones puras sin acceso a base de datos: calculan el desglose del puntaje
//! (5 pilares ponderados + penalizaciones explícitas con decaimiento temporal),
//! el cupo sugerido con bloqueos duros, progresión controlada por ciclos
//! pagados limpios, respeto a liquidez disponible y consejos accionables.

use serde::{Deserialize, Serialize};

/// Banda amigable del puntaje (0–1000) visible para admin y cliente.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ScoreBand {
    /// 800–1000 · riesgo BAJO.
    Excellent,
    /// 650–799 · riesgo MEDIO-BAJO.
    Good,
    /// 450–649 · riesgo MEDIO-ALTO.
    Fair,
    /// 0–449 · riesgo ALTO.
    Restricted,
}

impl ScoreBand {
    /// Clasifica un puntaje en [0, 1000].
    pub fn from_score(score: i32) -> Self {
        match score {
            s if s >= 800 => Self::Excellent,
            s if s >= 650 => Self::Good,
            s if s >= 450 => Self::Fair,
            _ => Self::Restricted,
        }
    }

    /// Etiqueta amigable para UI y portal del cliente.
    pub fn label(self) -> &'static str {
        match self {
            Self::Excellent => "Excelente",
            Self::Good => "Bueno",
            Self::Fair => "Regular",
            Self::Restricted => "Restringido",
        }
    }

    /// Categoría de riesgo almacenada en `clientes.categoria_riesgo`.
    pub fn risk_category(self) -> &'static str {
        match self {
            Self::Excellent => "BAJO",
            Self::Good => "MEDIO-BAJO",
            Self::Fair => "MEDIO-ALTO",
            Self::Restricted => "ALTO",
        }
    }
}

/// Política configurable de cupo y riesgo (cargada desde `config_riesgo`).
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct CreditPolicy {
    /// Días de mora activa a partir de los cuales el cupo baja a $0 (defecto: 1).
    pub max_overdue_days_block: u32,
    /// Máximo de préstamos activos simultáneos permitidos (defecto: 2).
    pub max_active_loans: u32,
    /// Porcentaje mínimo amortizado del primer crédito sin mora para habilitar
    /// cupo cuando el cliente aún no ha terminado ningún crédito (defecto: 60).
    pub first_loan_min_amortization_pct: u32,
    /// Días tras un refinanciamiento durante los cuales se congelan aumentos de
    /// cupo (multiplicador <= 1.0x; defecto: 90).
    pub refinance_freeze_days: i64,
    /// Multiplicador máximo sobre la base pagada limpia para clientes
    /// excelentes con 3+ ciclos (defecto: 1.5).
    pub max_multiplier: f64,
    /// Tope máximo de exposición por cliente (defecto: $5.000.000).
    pub global_client_cap: f64,
    /// Monto mínimo sugerible; por debajo se reporta $0 (defecto: $50.000).
    pub min_suggested_amount: f64,
    /// Múltiplo de redondeo hacia abajo del monto sugerido (defecto: $50.000).
    pub rounding_step: f64,
}

impl Default for CreditPolicy {
    fn default() -> Self {
        Self {
            max_overdue_days_block: 1,
            max_active_loans: 2,
            first_loan_min_amortization_pct: 60,
            refinance_freeze_days: 90,
            max_multiplier: 1.5,
            global_client_cap: 5_000_000.0,
            min_suggested_amount: 50_000.0,
            rounding_step: 50_000.0,
        }
    }
}

/// Perfil crediticio completo de un cliente en una fecha de referencia.
#[derive(Debug, Clone, PartialEq, Default)]
pub struct CreditProfile {
    pub active_loans: u32,
    pub active_original_principal: f64,
    /// Capital realmente pendiente en préstamos activos (de `pending_balance`).
    pub real_active_capital: f64,
    /// Saldo total pendiente (capital + interés corriente + mora).
    pub real_active_total: f64,
    /// Mayor número de días de mora entre todos los préstamos activos.
    pub max_days_overdue: u32,
    /// Préstamos en estado `pagado` sin condonación.
    pub clean_paid_loans: u32,
    /// Total de préstamos en estado `pagado` (con o sin condonación).
    pub total_paid_loans: u32,
    /// Montos originales de préstamos pagados limpios, del más reciente al más antiguo.
    pub paid_clean_amounts_recent_first: Vec<f64>,
    /// Mayor monto de préstamo pagado que tuvo condonación (se pondera al 50 %).
    pub paid_condoned_max: f64,
    /// Muestras de puntualidad [0.0, 1.0] ordenadas de la más antigua a la más
    /// reciente (evaluadas contra la frecuencia real de cada préstamo y mora).
    pub punctuality_samples: Vec<f64>,
    /// Meses transcurridos desde el primer préstamo no anulado.
    pub months_active: i64,
    /// Refinanciamientos dentro de la ventana de congelamiento (<= 90 días).
    pub refinancings_recent: u32,
    /// Refinanciamientos intermedios (91–365 días).
    pub refinancings_mid: u32,
    /// Refinanciamientos antiguos (> 365 días).
    pub refinancings_old: u32,
    /// Días restantes para levantar la pausa por refinanciamiento reciente.
    pub days_until_refinance_unfreeze: Option<i64>,
    /// Consolidaciones recientes (<= 180 días) y antiguas (> 180 días).
    pub consolidations_recent: u32,
    pub consolidations_old: u32,
    /// Condonaciones de capital: recientes (<= 12 m), medias (13–24 m) y antiguas.
    pub capital_condonations_recent_12m: u32,
    pub capital_condonations_mid_24m: u32,
    pub capital_condonations_old: u32,
    /// Condonaciones de interés o mora: recientes (<= 12 m) y antiguas.
    pub interest_condonations_recent_12m: u32,
    pub interest_condonations_old: u32,
    /// Liquidez prestable disponible del negocio (si `cashflow_saldo_inicial`
    /// está configurado). `None` indica no aplicar techo de caja.
    pub available_liquidity: Option<f64>,
    /// Tope personalizado para este cliente (sobreescribe `global_client_cap`).
    pub client_cap_override: Option<f64>,
}

/// Pilar individual del puntaje crediticio.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ScoreFactor {
    pub code: &'static str,
    pub label: &'static str,
    pub weight_pct: u8,
    /// Calificación normalizada de este pilar en [0, 100].
    pub rating_pct: u8,
    pub summary: String,
}

/// Penalización explícita aplicada al puntaje base.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ScorePenalty {
    pub code: &'static str,
    pub label: &'static str,
    /// Puntos restados (valor positivo).
    pub points: i32,
    pub detail: String,
}

/// Desglose transparente del puntaje crediticio (0–1000).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ScoreBreakdown {
    pub score: i32,
    pub band: ScoreBand,
    pub risk_category: &'static str,
    pub base_score: i32,
    pub total_penalty: i32,
    pub factors: Vec<ScoreFactor>,
    pub penalties: Vec<ScorePenalty>,
}

/// Evaluación completa de cupo sugerido y elegibilidad.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CreditLimitAssessment {
    /// Monto sugerido final disponible (múltiplo de `rounding_step`, hacia abajo).
    pub suggested: f64,
    /// Disponible antes de aplicar el techo de liquidez de caja.
    pub personal_available: f64,
    /// Techo total de exposición del cliente (`min(base * mult, cap)`).
    pub total_ceiling: f64,
    /// Base histórica demostrada usada para proyectar el cupo.
    pub proven_baseline: f64,
    /// Capital realmente pendiente hoy en préstamos activos.
    pub real_active_capital: f64,
    /// Multiplicador efectivo aplicado (0.0 ..= `max_multiplier`).
    pub effective_multiplier: f64,
    /// Porcentaje de confianza derivado del puntaje (0..=100).
    pub confidence: i32,
    /// Si el cliente puede solicitar nuevo crédito hoy.
    pub eligible: bool,
    /// Si el monto final fue recortado por liquidez disponible en caja.
    pub limited_by_liquidity: bool,
    /// Si los aumentos de cupo están congelados (refinanciamiento/condonación).
    pub growth_frozen: bool,
    /// Motivo de bloqueo cuando `suggested == 0` por regla dura.
    pub block_reason: Option<String>,
    /// Justificación ejecutiva del cupo.
    pub justification: String,
    /// Consejos personalizados para mejorar el puntaje y desbloquear más cupo.
    pub tips: Vec<String>,
}

/// Evalúa la puntualidad de un pago individual contra el período esperado del
/// préstamo (con 3 días de gracia). Si el pago incluyó mora, se limita a 0.40.
pub fn payment_punctuality(gap_days: i64, expected_period_days: i64, had_late_fee: bool) -> f64 {
    let period = expected_period_days.max(1);
    let delay = (gap_days - period).max(0);
    let raw: f64 = match delay {
        0..=3 => 1.0,
        4..=10 => 0.70,
        11..=20 => 0.40,
        21..=35 => 0.20,
        _ => 0.05,
    };
    if had_late_fee { raw.min(0.40) } else { raw }
}

/// Calcula la base histórica demostrada del cliente ponderando los últimos 3
/// préstamos pagados limpios (65 %) con el máximo histórico limpio (35 %).
pub fn proven_baseline(profile: &CreditProfile, policy: &CreditPolicy) -> f64 {
    if !profile.paid_clean_amounts_recent_first.is_empty() {
        let recent_max = profile
            .paid_clean_amounts_recent_first
            .iter()
            .take(3)
            .copied()
            .fold(0.0_f64, f64::max);
        let overall_max = profile
            .paid_clean_amounts_recent_first
            .iter()
            .copied()
            .fold(0.0_f64, f64::max);
        return (0.65 * recent_max + 0.35 * overall_max).max(0.0);
    }
    if profile.paid_condoned_max > 0.0 {
        return (profile.paid_condoned_max * 0.5).max(0.0);
    }
    // Primer préstamo activo sin historial pagado: si amortizó >= umbral sin
    // mora, su base es el monto que está demostrando pagar (sin crecimiento >1x).
    if profile.active_loans > 0
        && profile.max_days_overdue < policy.max_overdue_days_block
        && profile.active_original_principal > 0.0
    {
        let pct = amortization_progress(profile) * 100.0;
        if pct >= f64::from(policy.first_loan_min_amortization_pct) {
            return profile.active_original_principal;
        }
    }
    0.0
}

/// Avance de amortización de capital en préstamos activos [0.0, 1.0].
pub fn amortization_progress(profile: &CreditProfile) -> f64 {
    if profile.active_original_principal <= 0.0 {
        return 0.0;
    }
    (1.0 - (profile.real_active_capital / profile.active_original_principal)).clamp(0.0, 1.0)
}

/// Calcula el puntaje crediticio (0–1000) con desglose completo por pilares y
/// penalizaciones.
pub fn compute_credit_score(profile: &CreditProfile, policy: &CreditPolicy) -> ScoreBreakdown {
    let total_refis =
        profile.refinancings_recent + profile.refinancings_mid + profile.refinancings_old;
    let total_consols = profile.consolidations_recent + profile.consolidations_old;

    // 1. Puntualidad real contra calendario y frecuencia (35 %).
    let (punctuality_ratio, punctuality_summary) = score_punctuality(profile);

    // 2. Ciclos cerrados limpios y tasa de liquidación real (25 %).
    let (completion_ratio, completion_summary) =
        score_completion(profile, total_refis, total_consols, policy);

    // 3. Carga de deuda real y avance de amortización (20 %).
    let (debt_ratio, debt_summary) = score_debt_load(profile, policy);

    // 4. Antigüedad de la relación crediticia (10 %).
    let (tenure_ratio, tenure_summary) = score_tenure(profile.months_active);

    // 5. Comportamiento reciente: últimos 6 pagos (10 %).
    let (recent_ratio, recent_summary) = score_recent(profile);

    let weighted = 0.35 * punctuality_ratio
        + 0.25 * completion_ratio
        + 0.20 * debt_ratio
        + 0.10 * tenure_ratio
        + 0.10 * recent_ratio;
    let mut base_score = (150.0 + weighted * 850.0).round() as i32;

    // Tope de madurez (thin-file): se gana Excelente (800+) a partir de 2
    // ciclos cerrados limpios; el rango 900–1000 se reserva para 3+ ciclos.
    if profile.clean_paid_loans == 0 {
        base_score = base_score.min(720);
    } else if profile.clean_paid_loans == 1 {
        base_score = base_score.min(785);
    } else if profile.clean_paid_loans == 2 {
        base_score = base_score.min(890);
    }

    let penalties = compute_penalties(profile);
    let total_penalty: i32 = penalties.iter().map(|p| p.points).sum();
    let score = (base_score - total_penalty).clamp(0, 1000);
    let band = ScoreBand::from_score(score);

    let factors = vec![
        ScoreFactor {
            code: "puntualidad",
            label: "Puntualidad de pagos",
            weight_pct: 35,
            rating_pct: (punctuality_ratio * 100.0).round() as u8,
            summary: punctuality_summary,
        },
        ScoreFactor {
            code: "cumplimiento",
            label: "Créditos completados",
            weight_pct: 25,
            rating_pct: (completion_ratio * 100.0).round() as u8,
            summary: completion_summary,
        },
        ScoreFactor {
            code: "carga_deuda",
            label: "Carga de deuda real",
            weight_pct: 20,
            rating_pct: (debt_ratio * 100.0).round() as u8,
            summary: debt_summary,
        },
        ScoreFactor {
            code: "antiguedad",
            label: "Antigüedad",
            weight_pct: 10,
            rating_pct: (tenure_ratio * 100.0).round() as u8,
            summary: tenure_summary,
        },
        ScoreFactor {
            code: "reciente",
            label: "Tendencia reciente",
            weight_pct: 10,
            rating_pct: (recent_ratio * 100.0).round() as u8,
            summary: recent_summary,
        },
    ];

    ScoreBreakdown {
        score,
        band,
        risk_category: band.risk_category(),
        base_score,
        total_penalty,
        factors,
        penalties,
    }
}

/// Evalúa el límite de crédito sugerido a partir del perfil, el puntaje y la
/// política configurada.
pub fn compute_credit_limit(
    profile: &CreditProfile,
    breakdown: &ScoreBreakdown,
    policy: &CreditPolicy,
) -> CreditLimitAssessment {
    let score = breakdown.score;
    let confidence = (score as f64 / 10.0).round() as i32;
    let baseline = proven_baseline(profile, policy);
    let cap = profile
        .client_cap_override
        .unwrap_or(policy.global_client_cap)
        .max(0.0);
    let amort_pct = (amortization_progress(profile) * 100.0).round() as u32;

    let has_recent_refi = profile.refinancings_recent > 0;
    let has_recent_cap_cond = profile.capital_condonations_recent_12m > 0;
    let has_any_cond_24m = profile.capital_condonations_recent_12m > 0
        || profile.capital_condonations_mid_24m > 0
        || profile.interest_condonations_recent_12m > 0;
    let growth_frozen = has_recent_refi || has_any_cond_24m;

    // 1. Verificación de bloqueos duros (ordenados por prioridad).
    let block_reason = if profile.max_days_overdue >= policy.max_overdue_days_block {
        Some(format!(
            "Tiene {} día(s) de mora activa. Al ponerse al día se reactivará el cupo.",
            profile.max_days_overdue
        ))
    } else if profile.active_loans >= policy.max_active_loans {
        Some(format!(
            "Ya posee el máximo de {} préstamos activos simultáneos.",
            policy.max_active_loans
        ))
    } else if has_recent_cap_cond {
        Some("Cupo restringido por condonación de capital en los últimos 12 meses.".into())
    } else if score < 450 {
        Some("Puntaje en banda Restringido (< 450). Requiere mejorar puntualidad.".into())
    } else if profile.total_paid_loans == 0 {
        if profile.active_loans == 0 {
            Some(
                "Cliente sin historial crediticio previo: asignar primer préstamo manualmente."
                    .into(),
            )
        } else if amort_pct < policy.first_loan_min_amortization_pct {
            Some(format!(
                "Primer crédito al {amort_pct} % amortizado (requiere {} % sin mora o liquidarlo).",
                policy.first_loan_min_amortization_pct
            ))
        } else {
            None
        }
    } else if baseline <= 0.0 {
        Some("Sin base histórica suficiente para proyectar cupo automático.".into())
    } else {
        None
    };

    if let Some(reason) = block_reason {
        let tips = build_tips(profile, breakdown, policy, growth_frozen, false, 0.0);
        return CreditLimitAssessment {
            suggested: 0.0,
            personal_available: 0.0,
            total_ceiling: 0.0,
            proven_baseline: baseline,
            real_active_capital: profile.real_active_capital,
            effective_multiplier: 0.0,
            confidence,
            eligible: false,
            limited_by_liquidity: false,
            growth_frozen,
            block_reason: Some(reason.clone()),
            justification: reason,
            tips,
        };
    }

    // 2. Multiplicador progresivo según puntaje y ciclos pagados limpios.
    let mut multiplier = base_multiplier(score, profile.clean_paid_loans, policy.max_multiplier);

    // En primer préstamo incompleto (>= 60 % amortizado), nunca superar 1.0x.
    if profile.clean_paid_loans == 0 {
        multiplier = multiplier.min(1.0);
    }
    // Pausa de aumentos por refinanciamiento reciente (<= 90 d): tope 1.0x.
    if has_recent_refi {
        multiplier = multiplier.min(1.0);
    }
    // Condonación (interés/mora reciente o capital 13-24m): tope conservador 0.75x.
    if has_any_cond_24m {
        multiplier = multiplier.min(0.75);
    }

    let total_ceiling = (baseline * multiplier).min(cap).max(0.0);
    let raw_personal = (total_ceiling - profile.real_active_capital).max(0.0);
    let personal_available = floor_step(raw_personal, policy.rounding_step);

    let (capped_raw, limited_by_liquidity) = match profile.available_liquidity {
        Some(liquidity) => {
            let lendable = liquidity.max(0.0);
            if lendable < raw_personal {
                (lendable, true)
            } else {
                (raw_personal, false)
            }
        }
        None => (raw_personal, false),
    };

    let rounded = floor_step(capped_raw, policy.rounding_step);
    let suggested = if rounded >= policy.min_suggested_amount {
        rounded
    } else {
        0.0
    };
    let eligible = suggested > 0.0;

    let justification = if !eligible && limited_by_liquidity {
        "Cupo temporalmente sin disponibilidad por liquidez de caja.".into()
    } else if !eligible {
        "El saldo activo actual ya cubre casi todo el cupo aprobado.".into()
    } else if limited_by_liquidity {
        format!(
            "Perfil {} ({multiplier:.2}×): cupo ajustado a la liquidez disponible en caja.",
            breakdown.band.label()
        )
    } else if growth_frozen {
        format!(
            "Cupo disponible sin aumento por pausa activa ({multiplier:.2}× sobre base demostrada)."
        )
    } else {
        format!(
            "Perfil {} ({multiplier:.2}× sobre base demostrada, descontando capital pendiente real).",
            breakdown.band.label()
        )
    };

    let tips = build_tips(
        profile,
        breakdown,
        policy,
        growth_frozen,
        limited_by_liquidity,
        multiplier,
    );

    CreditLimitAssessment {
        suggested,
        personal_available,
        total_ceiling: total_ceiling.round(),
        proven_baseline: baseline.round(),
        real_active_capital: profile.real_active_capital,
        effective_multiplier: (multiplier * 100.0).round() / 100.0,
        confidence,
        eligible,
        limited_by_liquidity,
        growth_frozen,
        block_reason: None,
        justification,
        tips,
    }
}

fn score_punctuality(profile: &CreditProfile) -> (f64, String) {
    let base = if profile.punctuality_samples.is_empty() {
        if profile.max_days_overdue == 0 {
            0.60
        } else {
            0.10
        }
    } else {
        let sum: f64 = profile.punctuality_samples.iter().sum();
        (sum / profile.punctuality_samples.len() as f64).clamp(0.0, 1.0)
    };

    // La mora activa vigente degrada inmediatamente la puntualidad percibida.
    let overdue_cap = match profile.max_days_overdue {
        0 => 1.0,
        1..=5 => 0.60,
        6..=15 => 0.35,
        16..=30 => 0.15,
        _ => 0.05,
    };
    let effective = base.min(overdue_cap);
    let summary = if profile.max_days_overdue > 0 {
        format!("Mora activa de {} día(s).", profile.max_days_overdue)
    } else if profile.punctuality_samples.is_empty() {
        "Sin pagos registrados aún; sin mora.".into()
    } else {
        let on_time = profile
            .punctuality_samples
            .iter()
            .filter(|v| **v >= 0.85)
            .count();
        format!(
            "{on_time} de {} pagos puntuales según frecuencia.",
            profile.punctuality_samples.len()
        )
    };
    (effective, summary)
}

fn score_completion(
    profile: &CreditProfile,
    total_refis: u32,
    total_consols: u32,
    policy: &CreditPolicy,
) -> (f64, String) {
    let base = match profile.clean_paid_loans {
        0 => {
            if profile.active_loans > 0 && profile.max_days_overdue == 0 {
                let pct = amortization_progress(profile) * 100.0;
                if pct >= f64::from(policy.first_loan_min_amortization_pct) {
                    0.55
                } else {
                    0.40
                }
            } else {
                0.35
            }
        }
        1 => 0.68,
        2 => 0.80,
        3..=4 => 0.92,
        _ => 1.00,
    };

    let closed_total = profile.total_paid_loans + total_refis + total_consols;
    let ratio = if closed_total > 0 {
        f64::from(profile.clean_paid_loans) / f64::from(closed_total)
    } else {
        1.0
    };
    // Si tiene muchas reestructuraciones frente a créditos pagados, se atenúa.
    let effective = if closed_total == 0 {
        base
    } else {
        (base * (0.55 + 0.45 * ratio)).clamp(0.10, 1.0)
    };

    let summary = if profile.clean_paid_loans == 0 {
        if profile.active_loans > 0 {
            format!(
                "Primer ciclo en curso ({:.0} % amortizado).",
                amortization_progress(profile) * 100.0
            )
        } else {
            "Sin créditos liquidados aún.".into()
        }
    } else if total_refis + total_consols > 0 {
        format!(
            "{} liquidado(s) limpios · {} reestructuración(es).",
            profile.clean_paid_loans,
            total_refis + total_consols
        )
    } else {
        format!(
            "{} crédito(s) pagado(s) sin incidencias.",
            profile.clean_paid_loans
        )
    };
    (effective, summary)
}

fn score_debt_load(profile: &CreditProfile, policy: &CreditPolicy) -> (f64, String) {
    if profile.active_loans == 0 || profile.real_active_total <= 0.01 {
        return if profile.clean_paid_loans > 0 {
            (1.0, "Sin deuda activa vigente.".into())
        } else {
            (0.55, "Sin deuda activa; historial inicial.".into())
        };
    }

    let progress = amortization_progress(profile);
    let reference = proven_baseline(profile, policy)
        .max(profile.active_original_principal)
        .max(1.0);
    let exposure_ratio = profile.real_active_capital / reference;
    let exposure_score = if exposure_ratio <= 0.30 {
        0.95
    } else if exposure_ratio <= 0.60 {
        0.78
    } else if exposure_ratio <= 0.90 {
        0.60
    } else if exposure_ratio <= 1.15 {
        0.45
    } else if exposure_ratio <= 1.50 {
        0.28
    } else {
        0.12
    };

    // Combina qué tanto ha amortizado del capital activo con su exposición real.
    let mut combined = 0.55 * exposure_score + 0.45 * (0.35 + 0.65 * progress);
    if profile.active_loans > policy.max_active_loans {
        combined *= 0.65;
    }
    let combined = combined.clamp(0.05, 1.0);
    let summary = format!(
        "{} activo(s) · {:.0} % del capital ya amortizado.",
        profile.active_loans,
        progress * 100.0
    );
    (combined, summary)
}

fn score_tenure(months: i64) -> (f64, String) {
    let m = months.max(0);
    let ratio = match m {
        0 => 0.25,
        1..=2 => 0.38,
        3..=5 => 0.52,
        6..=11 => 0.68,
        12..=17 => 0.82,
        18..=23 => 0.92,
        _ => 1.00,
    };
    let summary = if m == 0 {
        "Relación reciente (< 1 mes).".into()
    } else if m == 1 {
        "1 mes de historial.".into()
    } else {
        format!("{m} meses de historial.")
    };
    (ratio, summary)
}

fn score_recent(profile: &CreditProfile) -> (f64, String) {
    if profile.punctuality_samples.is_empty() {
        return if profile.max_days_overdue == 0 {
            (0.60, "Sin pagos recientes evaluables.".into())
        } else {
            (0.10, "Atraso en curso sin pagos recientes.".into())
        };
    }
    let slice_start = profile.punctuality_samples.len().saturating_sub(6);
    let recent = &profile.punctuality_samples[slice_start..];
    let avg = (recent.iter().sum::<f64>() / recent.len() as f64).clamp(0.0, 1.0);
    let effective = if profile.max_days_overdue > 0 {
        avg.min(0.30)
    } else {
        avg
    };
    let summary = format!(
        "Últimos {} pagos con cumplimiento del {:.0} %.",
        recent.len(),
        effective * 100.0
    );
    (effective, summary)
}

fn compute_penalties(profile: &CreditProfile) -> Vec<ScorePenalty> {
    let mut penalties = Vec::new();

    if profile.max_days_overdue > 0 {
        let pts = match profile.max_days_overdue {
            1..=5 => 40,
            6..=15 => 100,
            16..=30 => 180,
            31..=60 => 260,
            _ => 350,
        };
        penalties.push(ScorePenalty {
            code: "mora_activa",
            label: "Mora activa",
            points: pts,
            detail: format!("{} día(s) de atraso vigente.", profile.max_days_overdue),
        });
    }

    let refi_pts = ((profile.refinancings_recent as i32) * 60
        + (profile.refinancings_mid as i32) * 30
        + (profile.refinancings_old as i32) * 10)
        .min(150);
    if refi_pts > 0 {
        let total =
            profile.refinancings_recent + profile.refinancings_mid + profile.refinancings_old;
        penalties.push(ScorePenalty {
            code: "refinanciamientos",
            label: "Refinanciamientos",
            points: refi_pts,
            detail: format!(
                "{total} refinanciamiento(s) ({} reciente(s)).",
                profile.refinancings_recent
            ),
        });
    }

    let consol_pts = ((profile.consolidations_recent as i32) * 50
        + (profile.consolidations_old as i32) * 20)
        .min(120);
    if consol_pts > 0 {
        let total = profile.consolidations_recent + profile.consolidations_old;
        penalties.push(ScorePenalty {
            code: "consolidaciones",
            label: "Consolidaciones",
            points: consol_pts,
            detail: format!("{total} consolidación(es) registrada(s)."),
        });
    }

    let cond_pts = ((profile.capital_condonations_recent_12m as i32) * 180
        + (profile.capital_condonations_mid_24m as i32) * 120
        + (profile.capital_condonations_old as i32) * 70
        + (profile.interest_condonations_recent_12m as i32) * 90
        + (profile.interest_condonations_old as i32) * 40)
        .min(250);
    if cond_pts > 0 {
        penalties.push(ScorePenalty {
            code: "condonaciones",
            label: "Condonaciones",
            points: cond_pts,
            detail: "Préstamos con capital o intereses condonados.".into(),
        });
    }

    penalties
}

fn base_multiplier(score: i32, clean_paid_loans: u32, max_multiplier: f64) -> f64 {
    let max_mult = max_multiplier.max(1.0);
    let raw = if score < 450 {
        0.0
    } else if score < 650 {
        // Banda Regular: 0.70 → 0.90
        let t = f64::from(score - 450) / 200.0;
        0.70 + t * 0.20
    } else if score < 800 {
        // Banda Bueno: 1.00 → 1.25
        let t = f64::from(score - 650) / 150.0;
        1.00 + t * 0.25
    } else {
        // Banda Excelente: 1.25 → max_mult (defecto 1.50)
        let t = f64::from(score - 800) / 200.0;
        1.25 + t * (max_mult - 1.25).max(0.0)
    };

    // Progresión gradual por ciclos pagados limpios.
    let cycle_cap = match clean_paid_loans {
        0 => 1.00,
        1 => 1.15,
        2 => 1.35,
        _ => max_mult,
    };
    raw.min(cycle_cap).min(max_mult)
}

fn floor_step(value: f64, step: f64) -> f64 {
    if value <= 0.0 {
        return 0.0;
    }
    if step <= 0.0 {
        return value.floor();
    }
    (value / step).floor() * step
}

fn build_tips(
    profile: &CreditProfile,
    breakdown: &ScoreBreakdown,
    policy: &CreditPolicy,
    growth_frozen: bool,
    limited_by_liquidity: bool,
    effective_multiplier: f64,
) -> Vec<String> {
    let mut tips = Vec::new();
    if profile.max_days_overdue >= policy.max_overdue_days_block {
        tips.push(
            "Ponte al día con tu cuota vencida para recuperar puntos y reactivar tu cupo.".into(),
        );
    }
    if profile.active_loans >= policy.max_active_loans {
        tips.push(format!(
            "Liquida uno de tus {} préstamos activos para habilitar un nuevo crédito.",
            profile.active_loans
        ));
    }
    if profile.total_paid_loans == 0 && profile.active_loans > 0 {
        let pct = (amortization_progress(profile) * 100.0).round() as u32;
        if pct < policy.first_loan_min_amortization_pct {
            let missing = policy.first_loan_min_amortization_pct - pct;
            tips.push(format!(
                "Te falta amortizar {missing} % de tu primer préstamo sin mora para desbloquear tu primer cupo adicional."
            ));
        } else {
            tips.push("Termina de pagar tu primer préstamo al día para pasar a banda Excelente y aumentar tu cupo.".into());
        }
    }
    if let Some(days) = profile.days_until_refinance_unfreeze
        && days > 0
    {
        tips.push(format!(
            "Mantén tus pagos puntuales {days} día(s) más para levantar la pausa de aumento por refinanciamiento."
        ));
    }
    if !growth_frozen && profile.max_days_overdue == 0 && profile.clean_paid_loans == 1 {
        tips.push(
            "Completa 1 préstamo más sin mora para entrar a banda Excelente (800+) y subir tu cupo hasta 1,35×.".into(),
        );
    } else if !growth_frozen
        && profile.max_days_overdue == 0
        && profile.clean_paid_loans == 2
        && effective_multiplier < policy.max_multiplier
    {
        tips.push(format!(
            "Completa 1 préstamo más sin mora para acceder al multiplicador máximo ({:.1}×).",
            policy.max_multiplier
        ));
    }
    if limited_by_liquidity {
        tips.push("Tu cupo personal es mayor, pero hoy está limitado temporalmente por disponibilidad de caja.".into());
    }
    if tips.is_empty() && breakdown.score >= 800 {
        tips.push(
            "Excelente historial: mantén tus pagos puntuales para conservar tu cupo preferencial."
                .into(),
        );
    }
    tips.truncate(3);
    tips
}

#[cfg(test)]
mod tests {
    use super::*;

    fn policy() -> CreditPolicy {
        CreditPolicy::default()
    }

    #[test]
    fn overdue_client_is_hard_blocked_from_new_credit() {
        let profile = CreditProfile {
            active_loans: 1,
            active_original_principal: 1_000_000.0,
            real_active_capital: 400_000.0,
            real_active_total: 450_000.0,
            max_days_overdue: 1,
            clean_paid_loans: 3,
            total_paid_loans: 3,
            paid_clean_amounts_recent_first: vec![1_000_000.0, 800_000.0, 500_000.0],
            punctuality_samples: vec![1.0, 1.0, 1.0, 1.0],
            months_active: 18,
            ..Default::default()
        };
        let score = compute_credit_score(&profile, &policy());
        let limit = compute_credit_limit(&profile, &score, &policy());
        assert_eq!(limit.suggested, 0.0);
        assert!(!limit.eligible);
        assert!(
            limit
                .block_reason
                .as_deref()
                .unwrap()
                .contains("mora activa")
        );
    }

    #[test]
    fn two_active_loans_blocks_third_loan() {
        let profile = CreditProfile {
            active_loans: 2,
            active_original_principal: 800_000.0,
            real_active_capital: 300_000.0,
            real_active_total: 310_000.0,
            clean_paid_loans: 4,
            total_paid_loans: 4,
            paid_clean_amounts_recent_first: vec![1_000_000.0; 4],
            punctuality_samples: vec![1.0; 8],
            months_active: 24,
            ..Default::default()
        };
        let score = compute_credit_score(&profile, &policy());
        let limit = compute_credit_limit(&profile, &score, &policy());
        assert_eq!(limit.suggested, 0.0);
        assert!(!limit.eligible);
        assert!(limit.block_reason.unwrap().contains("máximo de 2"));
    }

    #[test]
    fn first_loan_unlocks_only_at_60_percent_amortized_and_caps_at_1x() {
        let mut profile = CreditProfile {
            active_loans: 1,
            active_original_principal: 1_000_000.0,
            real_active_capital: 500_000.0, // 50 % amortizado
            real_active_total: 520_000.0,
            punctuality_samples: vec![1.0, 1.0],
            months_active: 3,
            ..Default::default()
        };
        let score = compute_credit_score(&profile, &policy());
        assert!(
            score.score <= 720,
            "sin cerrar primer préstamo no pasa de 720"
        );
        let limit = compute_credit_limit(&profile, &score, &policy());
        assert_eq!(limit.suggested, 0.0);
        assert!(!limit.eligible);

        // Al 65 % amortizado sin mora se habilita hasta 1.0x - deuda real = 650k.
        profile.real_active_capital = 350_000.0;
        profile.real_active_total = 360_000.0;
        let score = compute_credit_score(&profile, &policy());
        let limit = compute_credit_limit(&profile, &score, &policy());
        assert!(limit.eligible);
        assert!(limit.effective_multiplier <= 1.0);
        assert_eq!(limit.suggested, 650_000.0);
    }

    #[test]
    fn excellent_veteran_reaches_1_5x_and_respects_liquidity_and_rounding() {
        let mut profile = CreditProfile {
            active_loans: 1,
            active_original_principal: 1_000_000.0,
            real_active_capital: 220_000.0, // real capital, NOT 1_000_000!
            real_active_total: 230_000.0,
            clean_paid_loans: 5,
            total_paid_loans: 5,
            paid_clean_amounts_recent_first: vec![1_000_000.0, 1_000_000.0, 900_000.0],
            punctuality_samples: vec![1.0; 12],
            months_active: 26,
            ..Default::default()
        };
        let score = compute_credit_score(&profile, &policy());
        assert!(score.score >= 900, "veterano impecable: {}", score.score);
        assert_eq!(score.band, ScoreBand::Excellent);

        // 1_000_000 * ~1.48 - 220_000 ≈ 1_260_000 -> múltiplo de 50k.
        let limit = compute_credit_limit(&profile, &score, &policy());
        assert!(limit.eligible);
        assert_eq!(limit.suggested % 50_000.0, 0.0);
        assert!(limit.suggested >= 1_200_000.0);
        assert!(!limit.limited_by_liquidity);

        // Con liquidez ajustada de $630.000 -> recorta a $600.000 (múltiplo 50k).
        profile.available_liquidity = Some(630_000.0);
        let capped = compute_credit_limit(&profile, &score, &policy());
        assert_eq!(capped.suggested, 600_000.0);
        assert!(capped.limited_by_liquidity);
        assert!(capped.personal_available >= 1_200_000.0);
    }

    #[test]
    fn recent_refinancing_freezes_growth_and_capital_condonation_blocks() {
        let mut profile = CreditProfile {
            active_loans: 0,
            clean_paid_loans: 4,
            total_paid_loans: 4,
            paid_clean_amounts_recent_first: vec![1_000_000.0; 4],
            punctuality_samples: vec![1.0; 8],
            months_active: 20,
            refinancings_recent: 1,
            days_until_refinance_unfreeze: Some(45),
            ..Default::default()
        };
        let score = compute_credit_score(&profile, &policy());
        let limit = compute_credit_limit(&profile, &score, &policy());
        assert!(limit.growth_frozen);
        assert!(limit.effective_multiplier <= 1.0);
        assert!(limit.tips.iter().any(|t| t.contains("45 día(s)")));

        // Condonación de capital en últimos 12 meses bloquea cupo.
        profile.capital_condonations_recent_12m = 1;
        let score = compute_credit_score(&profile, &policy());
        let limit = compute_credit_limit(&profile, &score, &policy());
        assert!(!limit.eligible);
        assert_eq!(limit.suggested, 0.0);
    }

    #[test]
    fn punctuality_evaluates_against_loan_frequency() {
        // Mensual cada 30 días -> 1.0; semanal cada 18 días -> 0.40 (11 días tarde).
        assert_eq!(payment_punctuality(30, 30, false), 1.0);
        assert_eq!(payment_punctuality(33, 30, false), 1.0);
        assert_eq!(payment_punctuality(18, 7, false), 0.40);
        assert_eq!(payment_punctuality(30, 30, true), 0.40);
    }
}
