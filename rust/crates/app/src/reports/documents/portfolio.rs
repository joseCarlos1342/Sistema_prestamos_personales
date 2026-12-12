//! Informe de cartera: situación agregada y detalle completo de obligaciones
//! a una fecha de corte.
//!
//! Está pensado para carteras grandes: la tabla pagina con cabecera repetida
//! y el informe nunca trunca registros en silencio (el límite se controla en
//! la capa de datos y produce un error explícito si se excede).

use std::collections::HashMap;

use chrono::NaiveDate;
use loan_domain::entities::LoanStatus;
use loan_domain::money::Money;
use rust_decimal::prelude::ToPrimitive;

use crate::reports::canvas::{Canvas, Chrome, RenderOptions, render};
use crate::reports::charts::{self, Bar};
use crate::reports::components::{self, Column, Kpi, NoteKind, Row, Table, TitleBlock, Tone};
use crate::reports::format;
use crate::reports::theme::palette;

/// Fila de una obligación en cartera.
#[derive(Debug, Clone)]
pub struct PortfolioLoan {
    pub loan_id: i64,
    pub client: String,
    pub status: LoanStatus,
    pub start_date: NaiveDate,
    pub due_date: Option<NaiveDate>,
    pub principal: Money,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest: Money,
    pub pending: Money,
    pub days_overdue: u32,
}

/// Datos del informe de cartera.
#[derive(Debug, Clone)]
pub struct PortfolioDocument {
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub loans: Vec<PortfolioLoan>,
}

impl PortfolioDocument {
    /// Saldo pendiente total.
    pub fn total_pending(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.pending)
    }

    /// Capital pendiente total.
    pub fn total_capital(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.capital_pending)
    }

    /// Interés pendiente total.
    pub fn total_interest(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.interest_pending)
    }

    /// Mora pendiente total.
    pub fn total_late(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.late_interest)
    }

    /// Capital desembolsado histórico (suma de montos originales).
    pub fn total_principal(&self) -> Money {
        self.loans
            .iter()
            .fold(Money::ZERO, |sum, loan| sum + loan.principal)
    }

    /// Conteo por estado.
    pub fn count_by_status(&self) -> Vec<(LoanStatus, usize, Money)> {
        let mut map: HashMap<&'static str, (LoanStatus, usize, Money)> = HashMap::new();
        for loan in &self.loans {
            let entry = map
                .entry(loan.status.as_db())
                .or_insert((loan.status, 0, Money::ZERO));
            entry.1 += 1;
            entry.2 += loan.pending;
        }
        let mut values: Vec<(LoanStatus, usize, Money)> = map.into_values().collect();
        values.sort_by_key(|entry| std::cmp::Reverse(entry.2));
        values
    }

    /// Obligaciones con atraso.
    pub fn overdue_count(&self) -> usize {
        self.loans
            .iter()
            .filter(|loan| loan.days_overdue > 0 && !loan.pending.is_zero())
            .count()
    }

    /// Distribución por antigüedad de atraso.
    pub fn aging(&self) -> Vec<(&'static str, usize, Money)> {
        let buckets: [(&str, u32, u32); 5] = [
            ("Al día", 0, 0),
            ("1–30 días", 1, 30),
            ("31–60 días", 31, 60),
            ("61–90 días", 61, 90),
            ("Más de 90 días", 91, u32::MAX),
        ];
        buckets
            .iter()
            .map(|(label, min, max)| {
                let loans: Vec<&PortfolioLoan> = self
                    .loans
                    .iter()
                    .filter(|loan| {
                        if *min == 0 {
                            loan.days_overdue == 0
                        } else {
                            loan.days_overdue >= *min && loan.days_overdue <= *max
                        }
                    })
                    .collect();
                let amount = loans
                    .iter()
                    .fold(Money::ZERO, |sum, loan| sum + loan.pending);
                (*label, loans.len(), amount)
            })
            .collect()
    }

    /// Mayores deudores por saldo.
    pub fn top_debtors(&self, limit: usize) -> Vec<(String, Money)> {
        let mut map: HashMap<String, Money> = HashMap::new();
        for loan in &self.loans {
            let entry = map.entry(loan.client.clone()).or_insert(Money::ZERO);
            *entry += loan.pending;
        }
        let mut values: Vec<(String, Money)> = map.into_iter().collect();
        values.sort_by_key(|entry| std::cmp::Reverse(entry.1));
        values.truncate(limit);
        values
    }

    /// Número de clientes distintos con obligaciones.
    pub fn client_count(&self) -> usize {
        let mut names: Vec<&str> = self.loans.iter().map(|loan| loan.client.as_str()).collect();
        names.sort_unstable();
        names.dedup();
        names.len()
    }
}

/// Genera el informe.
pub fn render_portfolio(document: &PortfolioDocument) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Informe de cartera",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Informe de cartera".into(),
            reference: format!("Corte {}", format::date_short(document.cutoff)),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose(canvas, document))
}

fn compose(canvas: &mut Canvas, document: &PortfolioDocument) {
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: "Cartera de préstamos".into(),
            title: "Informe de cartera".into(),
            subtitle: format!(
                "Situación de {} obligaciones a la fecha de corte.",
                document.loans.len()
            ),
            meta: vec![("Fecha de corte".into(), format::date_long(document.cutoff))],
        },
    );

    components::section(canvas, Some("01"), "Situación general");
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Cartera pendiente", format::money(document.total_pending()))
                .tone(Tone::Brand),
            Kpi::new("Capital pendiente", format::money(document.total_capital())),
            Kpi::new(
                "Interés pendiente",
                format::money(document.total_interest()),
            )
            .tone(Tone::Warning),
            Kpi::new("Mora pendiente", format::money(document.total_late())).tone(Tone::Danger),
        ],
        4,
    );
    let active = document
        .loans
        .iter()
        .filter(|loan| loan.status == LoanStatus::Active)
        .count();
    let paid = document
        .loans
        .iter()
        .filter(|loan| loan.status == LoanStatus::Paid)
        .count();
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Obligaciones", document.loans.len().to_string()),
            Kpi::new("Activas", active.to_string()).tone(Tone::Brand),
            Kpi::new("En atraso", document.overdue_count().to_string()).tone(Tone::Danger),
            Kpi::new("Finalizadas", paid.to_string()).tone(Tone::Success),
        ],
        4,
    );
    components::kpi_grid(
        canvas,
        &[
            Kpi::new(
                "Capital desembolsado",
                format::money(document.total_principal()),
            )
            .tone(Tone::Neutral)
            .hint("Suma de montos originales"),
            Kpi::new("Clientes con saldo", document.client_count().to_string()),
            Kpi::new(
                "Saldo promedio",
                if document.loans.is_empty() {
                    format::money(Money::ZERO)
                } else {
                    format::money(Money::new(
                        document.total_pending().value()
                            / rust_decimal::Decimal::from(document.loans.len()),
                    ))
                },
            ),
            Kpi::new(
                "Recuperación de capital",
                format::percent(
                    (document.total_principal().value() - document.total_capital().value())
                        .max(rust_decimal::Decimal::ZERO)
                        / document
                            .total_principal()
                            .value()
                            .max(rust_decimal::Decimal::ONE)
                        * rust_decimal::Decimal::ONE_HUNDRED,
                ),
            )
            .tone(Tone::Success),
        ],
        4,
    );

    // Distribución por estado.
    if !document.loans.is_empty() {
        components::section(canvas, Some("02"), "Distribución por estado");
        let by_status = document.count_by_status();
        let use_amounts = !document.total_pending().is_zero();
        let parts: Vec<(&str, f64, crate::reports::theme::Rgb8)> = by_status
            .iter()
            .map(|(status, count, amount)| {
                let value = if use_amounts {
                    amount.value().to_f64().unwrap_or(0.0)
                } else {
                    *count as f64
                };
                (
                    format::loan_status_label(*status),
                    value,
                    status_color(*status),
                )
            })
            .collect();
        charts::share(canvas, None, &parts);
        let mut table = Table::new(vec![
            Column::text("Estado", 90.0),
            Column::centered("Obligaciones", 30.0),
            Column::number("Saldo pendiente", 40.0),
            Column::number("Participación", 23.9),
        ]);
        for (status, count, amount) in &by_status {
            let share = if document.total_pending().is_zero() {
                rust_decimal::Decimal::ZERO
            } else {
                amount.value() / document.total_pending().value()
                    * rust_decimal::Decimal::ONE_HUNDRED
            };
            table.push(Row::new(vec![
                components::Cell::new(format::loan_status_label(*status)),
                components::Cell::aligned(count.to_string(), components::Align::Center),
                components::Cell::new(format::money(*amount)),
                components::Cell::new(format::percent(share)),
            ]));
        }
        components::table(canvas, &table);

        // Antigüedad de mora.
        components::section(canvas, Some("03"), "Antigüedad del atraso");
        let aging = document.aging();
        let bars: Vec<Bar> = aging
            .iter()
            .map(|(label, count, amount)| {
                let tone = if *label == "Al día" {
                    palette::SUCCESS
                } else if *label == "Más de 90 días" {
                    palette::DANGER
                } else {
                    palette::WARNING
                };
                Bar::new(
                    format!("{label} ({count})"),
                    amount.value().to_f64().unwrap_or(0.0),
                    format::money(*amount),
                )
                .color(tone)
            })
            .collect();
        charts::bars(canvas, None, &bars, palette::DANGER);
        charts::caption(
            canvas,
            "Saldo pendiente por rango de días de atraso. La clasificación usa la fecha de corte.",
        );

        // Concentración.
        let debtors: Vec<(String, Money)> = document
            .top_debtors(8)
            .into_iter()
            .filter(|(_, amount)| amount.is_positive())
            .collect();
        if debtors.len() > 1 {
            components::section(canvas, Some("04"), "Concentración por cliente");
            let bars: Vec<Bar> = debtors
                .iter()
                .map(|(name, amount)| {
                    Bar::new(
                        name.clone(),
                        amount.value().to_f64().unwrap_or(0.0),
                        format::money(*amount),
                    )
                })
                .collect();
            charts::bars(canvas, None, &bars, palette::BRAND);
            charts::caption(
                canvas,
                "Ocho clientes con mayor saldo pendiente. La concentración alta aumenta el riesgo de la cartera.",
            );
        }
    }

    // Detalle.
    components::section(
        canvas,
        Some(if document.loans.is_empty() {
            "03"
        } else {
            "05"
        }),
        "Detalle de obligaciones",
    );
    let mut table = Table::new(vec![
        Column::text("Cliente", 20.0),
        Column::centered("#", 8.0),
        Column::text("Estado", 14.0),
        Column::text("Inicio", 18.0),
        Column::text("Vence", 18.0),
        Column::number("Capital", 23.0),
        Column::number("Interés", 20.5),
        Column::number("Mora", 24.0),
        Column::number("Saldo", 24.4),
        Column::centered("Atraso", 14.0),
    ]);
    for loan in &document.loans {
        table.push(Row::new(vec![
            components::Cell::new(&loan.client),
            components::Cell::aligned(loan.loan_id.to_string(), components::Align::Center),
            components::Cell::new(format::loan_status_label(loan.status)),
            components::Cell::new(format::date_short(loan.start_date)),
            components::Cell::new(
                loan.due_date
                    .map(format::date_short)
                    .unwrap_or_else(|| "—".into()),
            ),
            components::Cell::new(format::money(loan.principal)),
            components::Cell::new(format::money(loan.interest_pending)),
            components::Cell::colored(
                format::money(loan.late_interest),
                if loan.late_interest.is_zero() {
                    palette::BODY
                } else {
                    palette::DANGER
                },
            ),
            components::Cell::new(format::money(loan.pending)),
            components::Cell::new(if loan.days_overdue > 0 {
                format!("{} d", loan.days_overdue)
            } else {
                "Al día".into()
            }),
        ]));
    }
    table.push(Row::total(vec![
        components::Cell::bold("Totales"),
        components::Cell::new(""),
        components::Cell::new(""),
        components::Cell::new(""),
        components::Cell::new(""),
        components::Cell::bold(format::money(document.total_principal())),
        components::Cell::bold(format::money(document.total_interest())),
        components::Cell::bold(format::money(document.total_late())),
        components::Cell::bold(format::money(document.total_pending())),
        components::Cell::new(""),
    ]));
    components::table(canvas, &table);

    components::note(
        canvas,
        NoteKind::Info,
        "Criterios del informe",
        "El saldo de cada obligación se calcula con el motor financiero del sistema a la fecha de corte: capital pendiente + interés corriente + mora. El capital desembolsado es la suma de los montos originales y no representa dinero disponible. La fecha de vencimiento es la acordada en el préstamo, si existe.",
    );
}

fn status_color(status: LoanStatus) -> crate::reports::theme::Rgb8 {
    match status {
        LoanStatus::Active => palette::BRAND,
        LoanStatus::Paid => palette::SUCCESS,
        LoanStatus::Annulled => palette::MUTED,
        LoanStatus::Refinanced | LoanStatus::Consolidated => palette::INFO,
        LoanStatus::Unknown => palette::WARNING,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn date(y: i32, m: u32, d: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, d).unwrap()
    }

    fn loan(id: i64, client: &str, days: u32, pending: &str) -> PortfolioLoan {
        PortfolioLoan {
            loan_id: id,
            client: client.into(),
            status: LoanStatus::Active,
            start_date: date(2024, 1, 1),
            due_date: None,
            principal: Money::parse("1000").unwrap(),
            capital_pending: Money::parse(pending).unwrap(),
            interest_pending: Money::ZERO,
            late_interest: Money::ZERO,
            pending: Money::parse(pending).unwrap(),
            days_overdue: days,
        }
    }

    #[test]
    fn aging_buckets_cover_every_loan() {
        let document = PortfolioDocument {
            cutoff: date(2026, 12, 11),
            generated_at: "ahora".into(),
            loans: vec![
                loan(1, "Ana", 0, "100"),
                loan(2, "Ana", 15, "200"),
                loan(3, "Beto", 45, "300"),
                loan(4, "Beto", 75, "400"),
                loan(5, "Carla", 120, "500"),
            ],
        };
        let aging = document.aging();
        assert_eq!(aging.iter().map(|(_, count, _)| count).sum::<usize>(), 5);
        assert_eq!(aging[0].1, 1);
        assert_eq!(aging[4].1, 1);
        let total: rust_decimal::Decimal = aging.iter().map(|(_, _, amount)| amount.value()).sum();
        assert_eq!(total, document.total_pending().value());
        // Concentración ordenada por saldo acumulado por cliente.
        let debtors = document.top_debtors(3);
        assert_eq!(debtors[0].0, "Beto");
        assert_eq!(debtors[0].1, Money::parse("700").unwrap());
        assert_eq!(debtors[1].0, "Carla");
    }
}
