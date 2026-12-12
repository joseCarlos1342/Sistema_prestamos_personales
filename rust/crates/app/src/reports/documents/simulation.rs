//! Propuesta de financiación: simulación de préstamo para el cliente.
//!
//! El documento es comercial, no técnico: condiciones claras, indicadores,
//! tabla de amortización completa y explicación breve. Todos los valores
//! provienen del mismo motor de amortización que valida el servidor.

use chrono::NaiveDate;
use loan_domain::amortization::{AmortizationKind, AmortizationRow};
use loan_domain::entities::Frequency;
use loan_domain::money::{Money, Rate};
use rust_decimal::prelude::ToPrimitive;

use crate::reports::canvas::{Canvas, Chrome, RenderOptions, render};
use crate::reports::charts::{self, Point};
use crate::reports::components::{self, Column, Kpi, NoteKind, Row, Table, TitleBlock, Tone};
use crate::reports::format;
use crate::reports::theme::palette;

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

    /// Plazo en unidades de la frecuencia.
    pub fn term_label(&self) -> String {
        let unit = match self.frequency {
            Frequency::Monthly => "meses",
            Frequency::Biweekly => "quincenas",
            Frequency::Weekly => "semanas",
            Frequency::Daily => "días",
        };
        format!("{} {unit}", self.installments)
    }
}

/// Genera el PDF de la simulación.
pub fn render_simulation(document: &SimulationDocument) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Simulación de préstamo",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Simulación de préstamo".into(),
            reference: document
                .client
                .as_ref()
                .map(|client| format!("Cliente: {client}"))
                .unwrap_or_else(|| "Propuesta de financiación".into()),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose(canvas, document))
}

fn compose(canvas: &mut Canvas, document: &SimulationDocument) {
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: "Propuesta de financiación".into(),
            title: "Simulación de préstamo".into(),
            subtitle: document
                .client
                .as_ref()
                .map(|client| format!("Preparada para: {client}"))
                .unwrap_or_else(|| {
                    "Proyección informativa del plan de pagos de un préstamo.".into()
                }),
            meta: vec![
                ("Fecha".into(), format::date_long(document.start)),
                ("Moneda".into(), "Peso colombiano (COP)".into()),
            ],
        },
    );

    // Indicadores principales.
    let fixed = document.kind == AmortizationKind::French;
    let mut kpis = Vec::new();
    if fixed {
        kpis.push(
            Kpi::new(
                "Cuota fija",
                format::money(document.first_installment().unwrap_or(Money::ZERO)),
            )
            .hint("Misma cuota cada período"),
        );
    } else {
        kpis.push(
            Kpi::new(
                "Cuota inicial",
                format::money(document.first_installment().unwrap_or(Money::ZERO)),
            )
            .hint("La cuota disminuye cada período"),
        );
        kpis.push(
            Kpi::new(
                "Última cuota",
                format::money(document.last_installment().unwrap_or(Money::ZERO)),
            )
            .hint("Cuota final del plan"),
        );
    }
    kpis.push(
        Kpi::new("Total intereses", format::money(document.total_interest()))
            .tone(Tone::Warning)
            .hint("Costo del crédito"),
    );
    kpis.push(
        Kpi::new("Total a pagar", format::money(document.total()))
            .tone(Tone::Brand)
            .hint("Capital + intereses"),
    );
    components::kpi_grid(canvas, &kpis, if fixed { 3 } else { 4 });

    // Condiciones.
    components::section(canvas, Some("01"), "Condiciones de la simulación");
    let mut conditions = vec![
        (
            "Monto solicitado".to_string(),
            format::money(document.amount),
        ),
        (
            "Tasa de interés mensual".to_string(),
            format::rate_percent(document.monthly_rate),
        ),
        ("Periodicidad de la tasa".to_string(), "Mensual".to_string()),
        (
            "Frecuencia de pago".to_string(),
            format::frequency_label(document.frequency).to_string(),
        ),
        (
            "Número de cuotas".to_string(),
            document.installments.to_string(),
        ),
        (
            "Sistema de amortización".to_string(),
            document.kind_label().to_string(),
        ),
        ("Plazo".to_string(), document.term_label()),
    ];
    if let Some(first) = document.first_due() {
        conditions.push((
            "Primera fecha de pago".to_string(),
            format::date_short(first),
        ));
    }
    if let Some(last) = document.last_due() {
        conditions.push(("Última fecha de pago".to_string(), format::date_short(last)));
    }
    components::definition_grid(canvas, &conditions, 3);
    components::gap(canvas, 2.0);

    // Tabla de amortización.
    components::section(canvas, Some("02"), "Plan de amortización");
    let mut table = Table::new(vec![
        Column::centered("#", 10.0),
        Column::text("Fecha", 24.0),
        Column::number("Cuota", 32.0),
        Column::number("Capital", 32.0),
        Column::number("Interés", 30.0),
        Column::number("Saldo", 33.0),
    ]);
    for row in &document.rows {
        table.push(Row::new(vec![
            components::Cell::aligned(row.number.to_string(), components::Align::Center),
            components::Cell::new(format::date_short(row.date)),
            components::Cell::new(format::money(row.installment)),
            components::Cell::new(format::money(row.capital)),
            components::Cell::new(format::money(row.interest)),
            components::Cell::new(format::money(row.balance)),
        ]));
    }
    table.push(Row::total(vec![
        components::Cell::new(""),
        components::Cell::bold("Totales"),
        components::Cell::bold(format::money(document.total())),
        components::Cell::bold(format::money(document.total_capital())),
        components::Cell::bold(format::money(document.total_interest())),
        components::Cell::bold(format::money(Money::ZERO)),
    ]));
    components::table(canvas, &table);

    // Gráficos.
    components::section_keep(canvas, Some("03"), "Evolución del saldo", 55.0);
    let step = (document.rows.len() / 8).max(1);
    let points: Vec<Point> = document
        .rows
        .iter()
        .enumerate()
        .filter(|(index, _)| index % step == 0 || *index == document.rows.len() - 1)
        .map(|(_, row)| {
            Point::new(
                format::date_short(row.date),
                row.balance.value().to_f64().unwrap_or(0.0),
                format::money(row.balance),
            )
        })
        .collect();
    charts::line(canvas, None, &points, palette::BRAND);
    charts::caption(
        canvas,
        "Saldo de capital pendiente después de cada cuota. La última cuota liquida el saldo.",
    );

    charts::share(
        canvas,
        Some("Composición del total a pagar"),
        &[
            (
                "Capital",
                document.total_capital().value().to_f64().unwrap_or(0.0),
                palette::BRAND,
            ),
            (
                "Intereses",
                document.total_interest().value().to_f64().unwrap_or(0.0),
                palette::WARNING,
            ),
        ],
    );

    // Cómo funciona.
    components::section(canvas, Some("04"), "Cómo leer esta propuesta");
    let explanation = [
        format!(
            "El préstamo es de {} con una tasa de interés mensual de {}. Los pagos se realizan con frecuencia {}.",
            format::money(document.amount),
            format::rate_percent(document.monthly_rate),
            format::frequency_label(document.frequency).to_lowercase()
        ),
        "Cada pago cubre primero los intereses causados en el período y el resto se aplica al capital, por lo que el saldo pendiente disminuye con cada cuota.".to_string(),
        if fixed {
            "En el sistema de cuota fija el valor del pago es constante; cambia la proporción que se aplica a intereses y a capital.".to_string()
        } else {
            "En el sistema de capital constante el abono al capital es igual en cada cuota; por eso la cuota total disminuye a medida que baja el saldo.".to_string()
        },
        "La tabla no incluye cargos, comisiones ni seguros: el sistema no registra cargos distintos de los intereses.".to_string(),
    ];
    for item in &explanation {
        components::paragraph(canvas, item, palette::BODY);
    }

    components::note(
        canvas,
        NoteKind::Warning,
        "Esta simulación es una proyección",
        "No constituye por sí misma una aprobación, un desembolso ni una oferta vinculante. Las condiciones definitivas del crédito se acuerdan en el contrato y pueden variar según la evaluación del negocio. Los valores corresponden exactamente al plan calculado por el sistema con los datos ingresados.",
    );
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::{pages_of, text_of};

    fn sample() -> SimulationDocument {
        let start = NaiveDate::from_ymd_opt(2026, 12, 11).unwrap();
        let request = loan_domain::amortization::AmortizationRequest::new(
            Money::parse("1000").unwrap(),
            Rate::new(rust_decimal::Decimal::new(3, 2)),
            4,
            start,
        );
        let rows = loan_domain::amortization::table(&request);
        SimulationDocument {
            client: Some("Ana Pérez".into()),
            generated_at: "2026-12-11 10:00".into(),
            amount: Money::parse("1000").unwrap(),
            monthly_rate: Rate::new(rust_decimal::Decimal::new(3, 2)),
            installments: 4,
            frequency: Frequency::Monthly,
            kind: AmortizationKind::Linear,
            start,
            rows,
        }
    }

    #[test]
    fn totals_match_the_amortization_table() {
        let document = sample();
        let capital: rust_decimal::Decimal =
            document.rows.iter().map(|row| row.capital.value()).sum();
        let interest: rust_decimal::Decimal =
            document.rows.iter().map(|row| row.interest.value()).sum();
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
            "Plan de amortización",
            "Capital constante",
            "Esta simulación es una proyección",
            "no incluye cargos",
        ] {
            assert!(text.contains(expected), "falta {expected}: {text}");
        }
        assert!(pages_of(&pdf) >= 1);
    }

    #[test]
    fn many_installments_paginate() {
        let start = NaiveDate::from_ymd_opt(2026, 1, 1).unwrap();
        let request = loan_domain::amortization::AmortizationRequest::new(
            Money::parse("100000").unwrap(),
            Rate::new(rust_decimal::Decimal::new(2, 2)),
            360,
            start,
        );
        let mut document = sample();
        document.rows = loan_domain::amortization::table(&request);
        document.installments = 360;
        let pdf = render_simulation(&document).unwrap();
        assert!(pages_of(&pdf) > 5, "360 cuotas deben ocupar varias páginas");
        let text = text_of(&pdf);
        assert!(text.contains("360"));
        assert!(text.contains("Totales"));
    }
}
