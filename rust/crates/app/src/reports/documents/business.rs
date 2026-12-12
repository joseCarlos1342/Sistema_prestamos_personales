//! Informes administrativos del negocio.
//!
//! - **Ejecutivo** ([`render_executive`]): vista rápida del estado del negocio
//!   para decidir sin entrar a la aplicación.
//! - **Económico integral** ([`render_economic`]): análisis más profundo con
//!   recuperación, cartera, ganancias mensuales, flujo de caja y concentración.
//!
//! Ambos separan explícitamente conceptos que no son equivalentes: capital
//! recuperado no es ingreso, cartera pendiente no es efectivo disponible y el
//! interés devengado no es dinero cobrado. Si el sistema no registra costos
//! operativos completos, no se declara una utilidad neta.

use chrono::NaiveDate;
use loan_domain::money::Money;
use rust_decimal::prelude::ToPrimitive;

use crate::reports::canvas::{Canvas, Chrome, RenderOptions, render};
use crate::reports::charts::{self, Bar};
use crate::reports::components::{self, Cell, Column, Kpi, NoteKind, Row, Table, TitleBlock, Tone};
use crate::reports::format;
use crate::reports::theme::palette;

/// Vencimiento próximo.
#[derive(Debug, Clone)]
pub struct UpcomingDue {
    pub loan_id: i64,
    pub client: String,
    pub due_date: NaiveDate,
    pub days: i64,
    pub pending: Money,
}

/// Abono reciente con su cliente.
#[derive(Debug, Clone)]
pub struct RecentPayment {
    pub payment_id: i64,
    pub loan_id: i64,
    pub client: String,
    pub date: NaiveDate,
    pub amount: Money,
    pub interest: Money,
}

/// Información de liquidez proyectada.
#[derive(Debug, Clone)]
pub struct LiquidityInfo {
    pub initial_balance: Money,
    pub projected_final: Money,
    pub minimum_balance: Money,
    pub total_income: Money,
    pub total_expenses: Money,
    pub health: String,
    pub days: i64,
}

/// Ganancia de un mes.
#[derive(Debug, Clone)]
pub struct MonthEarning {
    /// Mes en formato `YYYY-MM`.
    pub month: String,
    pub interest: Money,
    pub late_interest: Money,
    pub extras: Money,
    pub total: Money,
}

impl MonthEarning {
    /// Etiqueta corta en español (`ene 2024`).
    pub fn label(&self) -> String {
        let mut parts = self.month.split('-');
        let year: i32 = parts.next().and_then(|part| part.parse().ok()).unwrap_or(0);
        let month: u32 = parts.next().and_then(|part| part.parse().ok()).unwrap_or(1);
        format::month_short(year, month)
    }
}

/// Semana de flujo.
#[derive(Debug, Clone)]
pub struct WeekFlow {
    pub start: NaiveDate,
    pub income: Money,
    pub expenses: Money,
    pub balance: Money,
}

/// Datos del informe ejecutivo.
#[derive(Debug, Clone)]
pub struct ExecutiveDocument {
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub active_portfolio: Money,
    pub total_pending: Money,
    pub interest_pending: Money,
    pub late_pending: Money,
    pub recovered_total: Money,
    pub recovered_capital: Money,
    pub interest_collected: Money,
    pub total_investment: Money,
    pub active_loans: i64,
    pub paid_loans: i64,
    pub overdue_loans: i64,
    pub active_clients: i64,
    pub recovery_rate_percent: rust_decimal::Decimal,
    pub upcoming: Vec<UpcomingDue>,
    pub recent: Vec<RecentPayment>,
    pub monthly_interest: Vec<MonthEarning>,
    pub liquidity: Option<LiquidityInfo>,
}

/// Datos del informe económico.
#[derive(Debug, Clone)]
pub struct EconomicDocument {
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub total_investment: Money,
    pub recovered_total: Money,
    pub recovered_capital: Money,
    pub interest_collected: Money,
    pub active_portfolio: Money,
    pub interest_pending: Money,
    pub late_pending: Money,
    pub total_pending: Money,
    pub condoned_capital: Money,
    pub condoned_interest: Money,
    pub recovery_rate_percent: rust_decimal::Decimal,
    pub payments_count: i64,
    pub monthly: Vec<MonthEarning>,
    pub liquidity: Option<LiquidityInfo>,
    pub weekly: Vec<WeekFlow>,
    pub top_clients: Vec<(String, Money)>,
}

/// Genera el informe ejecutivo del dashboard.
pub fn render_executive(document: &ExecutiveDocument) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Informe ejecutivo del negocio",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Informe ejecutivo".into(),
            reference: format!("Corte {}", format::date_short(document.cutoff)),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose_executive(canvas, document))
}

/// Genera el informe económico integral.
pub fn render_economic(document: &EconomicDocument) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Informe económico del negocio",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Informe económico".into(),
            reference: format!("Corte {}", format::date_short(document.cutoff)),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose_economic(canvas, document))
}

fn compose_executive(canvas: &mut Canvas, document: &ExecutiveDocument) {
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: "Resumen ejecutivo".into(),
            title: "Estado del negocio".into(),
            subtitle: "Cartera, recuperación y actividad reciente a la fecha de corte.".into(),
            meta: vec![("Fecha de corte".into(), format::date_long(document.cutoff))],
        },
    );

    components::section(canvas, Some("01"), "Indicadores principales");
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Cartera activa", format::money(document.active_portfolio))
                .tone(Tone::Brand)
                .hint("Capital pendiente"),
            Kpi::new("Saldo pendiente", format::money(document.total_pending)),
            Kpi::new(
                "Interés pendiente",
                format::money(document.interest_pending),
            )
            .tone(Tone::Warning),
            Kpi::new("Mora pendiente", format::money(document.late_pending)).tone(Tone::Danger),
        ],
        4,
    );
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Recuperado total", format::money(document.recovered_total))
                .tone(Tone::Success),
            Kpi::new(
                "Intereses cobrados",
                format::money(document.interest_collected),
            )
            .tone(Tone::Success),
            Kpi::new(
                "Tasa de recuperación",
                format::percent(document.recovery_rate_percent),
            )
            .hint("Recuperado / desembolsado"),
            Kpi::new(
                "Capital desembolsado",
                format::money(document.total_investment),
            )
            .tone(Tone::Neutral),
        ],
        4,
    );
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Préstamos activos", document.active_loans.to_string()).tone(Tone::Brand),
            Kpi::new("Préstamos finalizados", document.paid_loans.to_string()).tone(Tone::Success),
            Kpi::new("Préstamos en atraso", document.overdue_loans.to_string()).tone(Tone::Danger),
            Kpi::new("Clientes activos", document.active_clients.to_string()).tone(Tone::Neutral),
        ],
        4,
    );

    // Composición de la cartera pendiente.
    components::section(canvas, Some("02"), "Situación de cartera");
    charts::share(
        canvas,
        None,
        &[
            (
                "Capital",
                document.active_portfolio.value().to_f64().unwrap_or(0.0),
                palette::BRAND,
            ),
            (
                "Interés",
                document.interest_pending.value().to_f64().unwrap_or(0.0),
                palette::WARNING,
            ),
            (
                "Mora",
                document.late_pending.value().to_f64().unwrap_or(0.0),
                palette::DANGER,
            ),
        ],
    );
    charts::caption(
        canvas,
        "Composición del saldo pendiente. El capital es dinero prestado; el interés y la mora son valores causados, no efectivo recibido.",
    );

    // Alertas verificables.
    let mut alerts = Vec::new();
    if document.overdue_loans > 0 {
        alerts.push(format!(
            "{} préstamo{} en atraso con {} de mora pendiente.",
            document.overdue_loans,
            if document.overdue_loans == 1 { "" } else { "s" },
            format::money(document.late_pending)
        ));
    }
    if let Some(liquidity) = &document.liquidity
        && (liquidity.health.to_lowercase().contains("critic")
            || liquidity.minimum_balance.value().is_sign_negative())
    {
        alerts.push(format!(
            "Liquidez proyectada en riesgo: saldo mínimo {} en los próximos {} días.",
            format::money(liquidity.minimum_balance),
            liquidity.days
        ));
    }
    if !alerts.is_empty() {
        let alert_text = alerts.join(" ");
        components::note(canvas, NoteKind::Warning, "Alertas", &alert_text);
    }

    // Próximos vencimientos.
    components::section(canvas, Some("03"), "Próximos vencimientos");
    let mut table = Table::new(vec![
        Column::text("Cliente", 74.0),
        Column::centered("#", 14.0),
        Column::text("Vence", 30.0),
        Column::centered("Días", 26.0),
        Column::number("Saldo", 39.9),
    ]);
    if document.upcoming.is_empty() {
        table.push(Row::muted(vec![
            Cell::new("Sin vencimientos próximos registrados."),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
        ]));
    }
    for item in &document.upcoming {
        table.push(Row::new(vec![
            Cell::new(&item.client),
            Cell::aligned(item.loan_id.to_string(), components::Align::Center),
            Cell::new(format::date_short(item.due_date)),
            Cell::colored(
                if item.days < 0 {
                    format!("{} (vencido)", item.days.abs())
                } else {
                    item.days.to_string()
                },
                if item.days < 0 {
                    palette::DANGER
                } else {
                    palette::BODY
                },
            ),
            Cell::new(format::money(item.pending)),
        ]));
    }
    components::table(canvas, &table);

    // Actividad reciente.
    components::section(canvas, Some("04"), "Actividad reciente");
    let mut table = Table::new(vec![
        Column::text("Fecha", 24.0),
        Column::text("Cliente", 70.0),
        Column::centered("Abono", 14.0),
        Column::centered("Préstamo", 16.0),
        Column::number("Valor", 31.0),
        Column::number("Interés", 28.9),
    ]);
    if document.recent.is_empty() {
        table.push(Row::muted(vec![
            Cell::new("Sin abonos recientes."),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
        ]));
    }
    for payment in &document.recent {
        table.push(Row::new(vec![
            Cell::new(format::date_short(payment.date)),
            Cell::new(&payment.client),
            Cell::aligned(
                format!("#{}", payment.payment_id),
                components::Align::Center,
            ),
            Cell::aligned(format!("#{}", payment.loan_id), components::Align::Center),
            Cell::new(format::money(payment.amount)),
            Cell::new(format::money(payment.interest)),
        ]));
    }
    components::table(canvas, &table);

    // Intereses cobrados por mes.
    if !document.monthly_interest.is_empty() {
        components::section_keep(
            canvas,
            Some("05"),
            "Intereses cobrados por mes",
            document.monthly_interest.len() as f64 * 5.6 + 6.0,
        );
        let bars: Vec<Bar> = document
            .monthly_interest
            .iter()
            .map(|month| {
                Bar::new(
                    month.label(),
                    month.total.value().to_f64().unwrap_or(0.0),
                    format::money(month.total),
                )
            })
            .collect();
        charts::bars(canvas, None, &bars, palette::SUCCESS);
        charts::caption(
            canvas,
            "Intereses efectivamente cobrados (incluye mora y excedentes), agrupados por mes del abono.",
        );
    }

    // Liquidez.
    if let Some(liquidity) = &document.liquidity {
        components::section(canvas, Some("06"), "Liquidez proyectada");
        components::kpi_grid(
            canvas,
            &[
                Kpi::new("Saldo actual", format::money(liquidity.initial_balance)),
                Kpi::new(
                    "Proyectado al final",
                    format::money(liquidity.projected_final),
                )
                .tone(Tone::Brand),
                Kpi::new("Saldo mínimo", format::money(liquidity.minimum_balance)).tone(
                    if liquidity.minimum_balance.value().is_sign_negative() {
                        Tone::Danger
                    } else {
                        Tone::Success
                    },
                ),
                Kpi::new("Horizonte", format!("{} días", liquidity.days)).tone(Tone::Neutral),
            ],
            4,
        );
        components::kpi_grid(
            canvas,
            &[
                Kpi::new(
                    "Ingresos proyectados",
                    format::money(liquidity.total_income),
                )
                .tone(Tone::Success),
                Kpi::new(
                    "Egresos proyectados",
                    format::money(liquidity.total_expenses),
                )
                .tone(Tone::Warning),
                Kpi::new(
                    "Flujo neto",
                    format::money(liquidity.total_income - liquidity.total_expenses),
                ),
                Kpi::new("Salud", liquidity.health.clone()).tone(Tone::Neutral),
            ],
            4,
        );
        components::small_text(
            canvas,
            "Proyección del flujo de caja del sistema: cobros esperados y egresos registrados. No es un estado de resultados contable.",
            palette::MUTED,
        );
        components::gap(canvas, 2.0);
    }

    components::note(
        canvas,
        NoteKind::Info,
        "Alcance del informe",
        "Las cifras se calculan con el motor financiero del sistema a la fecha de corte. La cartera pendiente no es efectivo disponible y los intereses cobrados son ingresos por intereses, sin descontar costos operativos.",
    );
}

fn compose_economic(canvas: &mut Canvas, document: &EconomicDocument) {
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: "Análisis económico".into(),
            title: "Informe económico integral".into(),
            subtitle: "Recuperación, cartera, ganancias y liquidez del negocio.".into(),
            meta: vec![("Fecha de corte".into(), format::date_long(document.cutoff))],
        },
    );

    components::section(canvas, Some("01"), "Panorama financiero");
    components::kpi_grid(
        canvas,
        &[
            Kpi::new(
                "Capital desembolsado",
                format::money(document.total_investment),
            )
            .tone(Tone::Neutral)
            .hint("Préstamos vigentes"),
            Kpi::new(
                "Capital recuperado",
                format::money(document.recovered_capital),
            )
            .tone(Tone::Success),
            Kpi::new(
                "Intereses cobrados",
                format::money(document.interest_collected),
            )
            .tone(Tone::Success),
            Kpi::new("Total abonado", format::money(document.recovered_total)).tone(Tone::Brand),
        ],
        4,
    );
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Cartera activa", format::money(document.active_portfolio)).tone(Tone::Brand),
            Kpi::new(
                "Interés pendiente",
                format::money(document.interest_pending),
            )
            .tone(Tone::Warning),
            Kpi::new("Mora pendiente", format::money(document.late_pending)).tone(Tone::Danger),
            Kpi::new("Saldo pendiente", format::money(document.total_pending)),
        ],
        4,
    );
    components::kpi_grid(
        canvas,
        &[
            Kpi::new(
                "Tasa de recuperación",
                format::percent(document.recovery_rate_percent),
            )
            .hint("Recuperado / desembolsado"),
            Kpi::new("Abonos registrados", document.payments_count.to_string()).tone(Tone::Neutral),
            Kpi::new(
                "Condonado (capital)",
                format::money(document.condoned_capital),
            )
            .tone(Tone::Neutral),
            Kpi::new(
                "Condonado (interés)",
                format::money(document.condoned_interest),
            )
            .tone(Tone::Neutral),
        ],
        4,
    );

    // Recuperación: qué es ingreso y qué no.
    components::section(canvas, Some("02"), "Recuperación acumulada");
    let mut table = Table::new(vec![
        Column::text("Concepto", 108.0),
        Column::text("Naturaleza", 40.0),
        Column::number("Valor", 35.9),
    ]);
    table.push(Row::new(vec![
        Cell::new("Capital recuperado"),
        Cell::new("No es ingreso: devuelve dinero prestado"),
        Cell::new(format::money(document.recovered_capital)),
    ]));
    table.push(Row::new(vec![
        Cell::new("Intereses cobrados (incluye mora y extras)"),
        Cell::new("Ingreso por intereses"),
        Cell::new(format::money(document.interest_collected)),
    ]));
    table.push(Row::new(vec![
        Cell::new("Condonaciones otorgadas"),
        Cell::new("No es dinero recibido"),
        Cell::new(format::money(
            document.condoned_capital + document.condoned_interest,
        )),
    ]));
    table.push(Row::total(vec![
        Cell::bold("Total abonado por clientes"),
        Cell::bold("Capital + intereses"),
        Cell::bold(format::money(document.recovered_total)),
    ]));
    components::table(canvas, &table);
    components::small_text(
        canvas,
        "El capital recuperado y las condonaciones no son ingresos del negocio; solo los intereses cobrados lo son. El total abonado mezcla ambos conceptos y sirve únicamente como control de caja.",
        palette::MUTED,
    );

    // Ganancias mensuales.
    if !document.monthly.is_empty() {
        components::section_keep(canvas, Some("03"), "Ganancias por mes", 70.0);
        let mut table = Table::new(vec![
            Column::text("Mes", 60.0),
            Column::number("Interés", 32.0),
            Column::number("Mora", 28.0),
            Column::number("Extras", 28.0),
            Column::number("Total", 35.9),
        ]);
        let mut chrono = document.monthly.clone();
        chrono.reverse();
        let mut accumulated = Money::ZERO;
        for month in &chrono {
            accumulated += month.total;
            table.push(Row::new(vec![
                Cell::new(month.label()),
                Cell::new(format::money(month.interest)),
                Cell::new(format::money(month.late_interest)),
                Cell::new(format::money(month.extras)),
                Cell::bold(format::money(month.total)),
            ]));
        }
        table.push(Row::total(vec![
            Cell::bold("Acumulado"),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::bold(format::money(accumulated)),
        ]));
        components::table(canvas, &table);
        let bars: Vec<Bar> = chrono
            .iter()
            .map(|month| {
                Bar::new(
                    month.label(),
                    month.total.value().to_f64().unwrap_or(0.0),
                    format::money(month.total),
                )
            })
            .collect();
        charts::bars(canvas, None, &bars, palette::SUCCESS);
    }

    // Flujo de caja.
    if let Some(liquidity) = &document.liquidity {
        components::section_keep(canvas, Some("04"), "Flujo de caja proyectado", 44.0);
        components::kpi_grid(
            canvas,
            &[
                Kpi::new("Saldo actual", format::money(liquidity.initial_balance)),
                Kpi::new(
                    "Proyectado al final",
                    format::money(liquidity.projected_final),
                )
                .tone(Tone::Brand),
                Kpi::new("Saldo mínimo", format::money(liquidity.minimum_balance)).tone(
                    if liquidity.minimum_balance.value().is_sign_negative() {
                        Tone::Danger
                    } else {
                        Tone::Success
                    },
                ),
                Kpi::new("Horizonte", format!("{} días", liquidity.days)).tone(Tone::Neutral),
            ],
            4,
        );
        components::kpi_grid(
            canvas,
            &[
                Kpi::new(
                    "Ingresos proyectados",
                    format::money(liquidity.total_income),
                )
                .tone(Tone::Success),
                Kpi::new(
                    "Egresos proyectados",
                    format::money(liquidity.total_expenses),
                )
                .tone(Tone::Warning),
                Kpi::new(
                    "Flujo neto",
                    format::money(liquidity.total_income - liquidity.total_expenses),
                ),
                Kpi::new("Salud", liquidity.health.clone()).tone(Tone::Neutral),
            ],
            4,
        );
        if !document.weekly.is_empty() {
            let bars: Vec<Bar> = document
                .weekly
                .iter()
                .map(|week| {
                    Bar::new(
                        format::date_short(week.start),
                        week.income.value().to_f64().unwrap_or(0.0),
                        format::money(week.income),
                    )
                })
                .collect();
            charts::bars(canvas, None, &bars, palette::BRAND);
            charts::caption(
                canvas,
                "Ingresos proyectados por semana. El saldo acumulado considera también los egresos registrados.",
            );
        }
        components::small_text(
            canvas,
            "El flujo de caja proyectado no equivale a utilidad: mide dinero que entra y sale en un horizonte, no el resultado contable.",
            palette::MUTED,
        );
    }

    // Concentración de clientes.
    if document.top_clients.len() > 1 {
        components::section_keep(canvas, Some("05"), "Principales clientes por abonos", 30.0);
        let mut table = Table::new(vec![
            Column::text("Cliente", 120.0),
            Column::number("Total abonado", 40.0),
            Column::number("Participación", 23.9),
        ]);
        let total: rust_decimal::Decimal = document
            .top_clients
            .iter()
            .map(|(_, amount)| amount.value())
            .sum();
        for (name, amount) in &document.top_clients {
            let share = if total.is_zero() {
                rust_decimal::Decimal::ZERO
            } else {
                amount.value() / total * rust_decimal::Decimal::ONE_HUNDRED
            };
            table.push(Row::new(vec![
                Cell::new(name),
                Cell::new(format::money(*amount)),
                Cell::new(format::percent(share)),
            ]));
        }
        components::table(canvas, &table);
        components::small_text(
            canvas,
            "Participación calculada solo sobre los clientes listados (los de mayor abono).",
            palette::MUTED,
        );
    }

    components::note(
        canvas,
        NoteKind::Warning,
        "Limitaciones de este informe",
        "El sistema no registra costos operativos completos, por lo que no se declara utilidad neta. La cartera pendiente no es efectivo disponible; el interés pendiente es un valor causado, no cobrado; y las condonaciones reducen lo exigible sin generar ingresos.",
    );
}
