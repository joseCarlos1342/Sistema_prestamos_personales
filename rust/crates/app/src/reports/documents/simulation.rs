//! Propuesta de financiación: simulación de préstamo para el cliente.
//!
//! Todos los valores provienen del mismo motor de amortización que valida el
//! servidor (`loan_domain::amortization::table`).

use chrono::NaiveDate;
use loan_domain::amortization::{AmortizationKind, AmortizationRow};
use loan_domain::entities::Frequency;
use loan_domain::money::{Money, Rate};
use rust_decimal::Decimal;
use serde::Serialize;

use crate::reports::{engine, format};

/// Datos de una simulación ya calculada por el motor financiero.
#[derive(Debug, Clone)]
pub struct SimulationDocument {
    /// Cliente destinatario, si se indicó.
    pub client: Option<String>,
    /// Marca temporal de generación (`YYYY-MM-DD HH:MM`).
    pub generated_at: String,
    /// Monto solicitado.
    pub amount: Money,
    /// Tasa mensual (fracción).
    pub monthly_rate: Rate,
    /// Número de cuotas.
    pub installments: u32,
    /// Frecuencia de pago.
    pub frequency: Frequency,
    /// Sistema de amortización aplicado.
    pub kind: AmortizationKind,
    /// Fecha de la simulación (inicio del calendario).
    pub start: NaiveDate,
    /// Tabla de amortización generada por el motor del dominio.
    pub rows: Vec<AmortizationRow>,
}

impl SimulationDocument {
    /// Total de capital de la tabla.
    pub fn total_capital(&self) -> Money {
        self.rows
            .iter()
            .fold(Money::ZERO, |sum, row| sum + row.capital)
    }

    /// Total de intereses de la tabla.
    pub fn total_interest(&self) -> Money {
        self.rows
            .iter()
            .fold(Money::ZERO, |sum, row| sum + row.interest)
    }

    /// Total a pagar (capital + intereses).
    pub fn total(&self) -> Money {
        self.rows
            .iter()
            .fold(Money::ZERO, |sum, row| sum + row.installment)
    }

    /// Primera cuota.
    pub fn first_installment(&self) -> Option<Money> {
        self.rows.first().map(|row| row.installment)
    }

    /// Última cuota.
    pub fn last_installment(&self) -> Option<Money> {
        self.rows.last().map(|row| row.installment)
    }

    /// Primera fecha de pago.
    pub fn first_due(&self) -> Option<NaiveDate> {
        self.rows.first().map(|row| row.date)
    }

    /// Última fecha de pago.
    pub fn last_due(&self) -> Option<NaiveDate> {
        self.rows.last().map(|row| row.date)
    }

    /// Etiqueta del sistema de amortización.
    pub fn kind_label(&self) -> &'static str {
        match self.kind {
            AmortizationKind::Linear => "Capital constante (cuota variable)",
            AmortizationKind::French => "Cuota fija (sistema francés)",
        }
    }

    /// Etiqueta breve del sistema.
    pub fn kind_short(&self) -> &'static str {
        match self.kind {
            AmortizationKind::Linear => "Sistema lineal · cuota decreciente",
            AmortizationKind::French => "Sistema francés · cuota constante",
        }
    }

    /// Plazo en unidades de la frecuencia.
    pub fn term_label(&self) -> String {
        let unit = match self.frequency {
            Frequency::Monthly => {
                if self.installments == 1 {
                    "mes"
                } else {
                    "meses"
                }
            }
            Frequency::Biweekly => {
                if self.installments == 1 {
                    "quincena"
                } else {
                    "quincenas"
                }
            }
            Frequency::Weekly => {
                if self.installments == 1 {
                    "semana"
                } else {
                    "semanas"
                }
            }
            Frequency::Daily => {
                if self.installments == 1 {
                    "día"
                } else {
                    "días"
                }
            }
        };
        format!("{} {unit}", self.installments)
    }
}

#[derive(Serialize)]
struct KpiItem {
    label: String,
    value: String,
    hint: Option<String>,
    tone: &'static str,
    featured: bool,
}

#[derive(Serialize)]
struct KvItem {
    label: String,
    value: String,
    mono: bool,
    tone: &'static str,
}

#[derive(Serialize)]
struct ShareSeg {
    label: String,
    pct: f64,
    #[serde(rename = "pct-label")]
    pct_label: String,
    amount: String,
    color: &'static str,
}

#[derive(Serialize)]
struct CurvePt {
    label: String,
    value: f64,
}

#[derive(Serialize)]
struct RowVm {
    number: String,
    date: String,
    installment: String,
    capital: String,
    interest: String,
    balance: String,
}

#[derive(Serialize)]
struct SimulationView {
    doc_title: String,
    reference: String,
    generated_at: String,
    subtitle: String,
    amount_fmt: String,
    rate_fmt: String,
    term_summary: String,
    start_long: String,
    system_short: String,
    kpis: Vec<KpiItem>,
    conditions: Vec<KvItem>,
    composition: Vec<ShareSeg>,
    curve_points: Vec<CurvePt>,
    curve_max_label: String,
    curve_mid_label: String,
    curve_start_label: String,
    rows_count_label: String,
    rows: Vec<RowVm>,
    total_fmt: String,
    total_capital_fmt: String,
    total_interest_fmt: String,
    explanation: Vec<String>,
}

/// Genera el PDF de la simulación.
pub fn render_simulation(document: &SimulationDocument) -> Result<Vec<u8>, crate::AppError> {
    let fixed = document.kind == AmortizationKind::French;
    let total_capital = document.total_capital();
    let total_interest = document.total_interest();
    let total = document.total();

    let mut kpis = Vec::new();
    if fixed {
        kpis.push(KpiItem {
            label: "Cuota fija estimada".into(),
            value: format::money(document.first_installment().unwrap_or(Money::ZERO)),
            hint: Some("Mismo valor en cada período".into()),
            tone: "brand",
            featured: true,
        });
    } else {
        kpis.push(KpiItem {
            label: "Primera cuota".into(),
            value: format::money(document.first_installment().unwrap_or(Money::ZERO)),
            hint: Some("Cuota más alta; baja cada período".into()),
            tone: "brand",
            featured: true,
        });
        kpis.push(KpiItem {
            label: "Última cuota".into(),
            value: format::money(document.last_installment().unwrap_or(Money::ZERO)),
            hint: Some("Cuota final del plan".into()),
            tone: "neutral",
            featured: false,
        });
    }
    kpis.push(KpiItem {
        label: "Total intereses".into(),
        value: format::money(total_interest),
        hint: Some("Costo financiero proyectado".into()),
        tone: "warning",
        featured: false,
    });
    kpis.push(KpiItem {
        label: "Total a pagar".into(),
        value: format::money(total),
        hint: Some("Capital + intereses".into()),
        tone: "brand",
        featured: false,
    });

    let period_days = document.frequency.period_days();
    let period_rate = document.monthly_rate.period_rate(period_days) * Decimal::ONE_HUNDRED;

    let mut conditions = vec![
        KvItem {
            label: "Monto solicitado".into(),
            value: format::money(document.amount),
            mono: false,
            tone: "brand",
        },
        KvItem {
            label: "Tasa de interés mensual".into(),
            value: format::rate_percent(document.monthly_rate),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Tasa por período".into(),
            value: format!(
                "{} ({})",
                format::percent(period_rate),
                format::frequency_label(document.frequency).to_lowercase()
            ),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Frecuencia de pago".into(),
            value: format::frequency_label(document.frequency).into(),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Número de cuotas".into(),
            value: format!("{} ({})", document.installments, document.term_label()),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Sistema de amortización".into(),
            value: document.kind_label().into(),
            mono: false,
            tone: "neutral",
        },
        KvItem {
            label: "Primera fecha estimada".into(),
            value: document
                .first_due()
                .map(format::date_short)
                .unwrap_or_else(|| "—".into()),
            mono: true,
            tone: "neutral",
        },
        KvItem {
            label: "Última fecha estimada".into(),
            value: document
                .last_due()
                .map(format::date_short)
                .unwrap_or_else(|| "—".into()),
            mono: true,
            tone: "neutral",
        },
        KvItem {
            label: "Cargos y comisiones".into(),
            value: "$0,00 (sin cargos adicionales)".into(),
            mono: false,
            tone: "success",
        },
    ];
    if let Some(client) = &document.client {
        conditions.insert(
            0,
            KvItem {
                label: "Destinatario".into(),
                value: client.clone(),
                mono: false,
                tone: "neutral",
            },
        );
    }

    let cap_f = format::money_f64(total_capital);
    let int_f = format::money_f64(total_interest);
    let pcts = format::normalized_percentages(&[cap_f, int_f]);
    let composition = vec![
        ShareSeg {
            label: "Capital prestado".into(),
            pct: pcts[0],
            pct_label: format::percent_1dp(pcts[0]),
            amount: format::money(total_capital),
            color: "brand",
        },
        ShareSeg {
            label: "Intereses del plan".into(),
            pct: pcts[1],
            pct_label: format::percent_1dp(pcts[1]),
            amount: format::money(total_interest),
            color: "warning",
        },
    ];

    // Puntos de evolución del saldo (incluye saldo inicial en fecha de simulación).
    let mut curve_points = Vec::new();
    let max_val = format::money_f64(document.amount);
    if !document.rows.is_empty() {
        curve_points.push(CurvePt {
            label: format::date_short(document.start),
            value: max_val,
        });
        let step = (document.rows.len() / 12).max(1);
        for (idx, row) in document.rows.iter().enumerate() {
            if (idx + 1) % step == 0 || idx == document.rows.len() - 1 {
                curve_points.push(CurvePt {
                    label: format::date_short(row.date),
                    value: format::money_f64(row.balance),
                });
            }
        }
    }

    let rows: Vec<RowVm> = document
        .rows
        .iter()
        .map(|row| RowVm {
            number: row.number.to_string(),
            date: format::date_short(row.date),
            installment: format::money(row.installment),
            capital: format::money(row.capital),
            interest: format::money(row.interest),
            balance: format::money(row.balance),
        })
        .collect();

    let explanation = vec![
        format!(
            "El crédito proyectado es por {} con una tasa mensual de {} y pagos con frecuencia {} durante {}.",
            format::money(document.amount),
            format::rate_percent(document.monthly_rate),
            format::frequency_label(document.frequency).to_lowercase(),
            document.term_label()
        ),
        "Cada pago cubre primero los intereses causados sobre el saldo vigente del período y el resto amortiza directamente el capital.".into(),
        if fixed {
            "Bajo el sistema de cuota fija (francés), el valor de la cuota se mantiene constante y la proporción destinada a capital aumenta con cada pago.".into()
        } else {
            "Bajo el sistema de capital constante (lineal), el abono a capital es igual en cada período y la cuota total disminuye progresivamente a medida que baja el saldo.".into()
        },
        "Esta tabla no incluye cargos, seguros ni comisiones adicionales: el sistema únicamente liquida intereses sobre saldo.".into(),
    ];

    let view = SimulationView {
        doc_title: "Simulación de préstamo".into(),
        reference: document
            .client
            .as_ref()
            .map(|c| format!("Propuesta · Cliente: {c}"))
            .unwrap_or_else(|| "Propuesta de financiación".into()),
        generated_at: format::datetime(&document.generated_at),
        subtitle: document
            .client
            .as_ref()
            .map(|c| format!("Preparada especialmente para {c}"))
            .unwrap_or_else(|| {
                "Proyección comercial informativa del plan de pagos y amortización.".into()
            }),
        amount_fmt: format::money(document.amount),
        rate_fmt: format::rate_percent(document.monthly_rate),
        term_summary: format!(
            "{} · {}",
            document.term_label(),
            format::frequency_label(document.frequency)
        ),
        start_long: format::date_long(document.start),
        system_short: document.kind_short().into(),
        kpis,
        conditions,
        composition,
        curve_points,
        curve_max_label: format::compact_money(max_val),
        curve_mid_label: format::compact_money(max_val / 2.0),
        curve_start_label: format!("Inicio {}", format::money(document.amount)),
        rows_count_label: format!("{} cuotas proyectadas", document.rows.len()),
        rows,
        total_fmt: format::money(total),
        total_capital_fmt: format::money(total_capital),
        total_interest_fmt: format::money(total_interest),
        explanation,
    };

    engine::render_template("/simulation.typ", &view, document.start)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::{pages_of, text_of};

    fn sample() -> SimulationDocument {
        let start = NaiveDate::from_ymd_opt(2026, 12, 11).unwrap();
        let request = loan_domain::amortization::AmortizationRequest::new(
            Money::parse("1000000").unwrap(),
            Rate::new(Decimal::new(3, 2)),
            12,
            start,
        );
        let rows = loan_domain::amortization::table(&request);
        SimulationDocument {
            client: Some("Ana Pérez".into()),
            generated_at: "2026-12-11 10:00".into(),
            amount: Money::parse("1000000").unwrap(),
            monthly_rate: Rate::new(Decimal::new(3, 2)),
            installments: 12,
            frequency: Frequency::Monthly,
            kind: AmortizationKind::Linear,
            start,
            rows,
        }
    }

    #[test]
    fn totals_match_the_amortization_table() {
        let document = sample();
        let capital: Decimal = document.rows.iter().map(|row| row.capital.value()).sum();
        let interest: Decimal = document.rows.iter().map(|row| row.interest.value()).sum();
        assert_eq!(document.total_capital().value(), capital);
        assert_eq!(document.total_interest().value(), interest);
        assert_eq!(
            document.total().value(),
            document.total_capital().value() + document.total_interest().value()
        );
        assert_eq!(document.rows.last().unwrap().balance, Money::ZERO);
    }

    #[test]
    fn document_renders_conditions_and_disclaimer() {
        let pdf = render_simulation(&sample()).unwrap();
        let text = text_of(&pdf);
        for expected in [
            "Ana Pérez",
            "Condiciones de la simulación",
            "Plan de amortización completo",
            "Capital constante",
            "proyección informativa",
            "sin cargos adicionales",
        ] {
            assert!(text.contains(expected), "falta {expected}: {text}");
        }
        assert!(pages_of(&pdf) >= 1);
    }

    #[test]
    fn french_amortization_renders_fixed_installment() {
        let mut doc = sample();
        doc.kind = AmortizationKind::French;
        let mut req = loan_domain::amortization::AmortizationRequest::new(
            doc.amount,
            doc.monthly_rate,
            doc.installments,
            doc.start,
        );
        req.kind = AmortizationKind::French;
        doc.rows = loan_domain::amortization::table(&req);
        let pdf = render_simulation(&doc).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("Cuota fija"), "falta Cuota fija: {text}");
        assert!(text.contains("sistema francés"), "falta sistema francés");
    }

    #[test]
    fn many_installments_paginate() {
        let start = NaiveDate::from_ymd_opt(2026, 1, 1).unwrap();
        let request = loan_domain::amortization::AmortizationRequest::new(
            Money::parse("10000000").unwrap(),
            Rate::new(Decimal::new(2, 2)),
            360,
            start,
        );
        let mut document = sample();
        document.amount = Money::parse("10000000").unwrap();
        document.rows = loan_domain::amortization::table(&request);
        document.installments = 360;
        let pdf = render_simulation(&document).unwrap();
        assert!(pages_of(&pdf) > 5, "360 cuotas deben ocupar varias páginas");
        let text = text_of(&pdf);
        assert!(text.contains("360"));
        assert!(text.contains("Totales del plan"));
    }
}
