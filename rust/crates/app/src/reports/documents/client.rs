//! Informe de cliente en dos versiones con audiencias distintas:
//!
//! - **Externo**: resumen financiero que se puede entregar al cliente. El
//!   modelo [`ClientDocument`] contiene solo información compartible y su
//!   renderizador no recibe los datos internos: no pueden filtrarse por error.
//! - **Interno**: análisis administrativo completo. Los datos sensibles viven
//!   en [`ClientInternal`], que solo consume [`render_client_internal`].

use chrono::NaiveDate;
use loan_domain::entities::Frequency;
use loan_domain::money::{Money, Rate};

use crate::reports::canvas::{Canvas, Chrome, RenderOptions, render};
use crate::reports::components::{self, Cell, Column, Kpi, NoteKind, Row, Table, TitleBlock, Tone};
use crate::reports::format;
use crate::reports::theme::palette;

/// Obligación (préstamo) del cliente.
#[derive(Debug, Clone)]
pub struct ClientLoan {
    pub id: i64,
    pub date: NaiveDate,
    pub status: loan_domain::entities::LoanStatus,
    pub principal: Money,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest: Money,
    pub pending: Money,
    pub rate: Rate,
    pub frequency: Frequency,
    pub installments: Option<u32>,
    pub days_overdue: u32,
    pub next_due: Option<NaiveDate>,
}

/// Abono reciente.
#[derive(Debug, Clone)]
pub struct ClientPayment {
    pub id: i64,
    pub loan_id: i64,
    pub date: NaiveDate,
    pub amount: Money,
    pub capital: Money,
    pub interest: Money,
}

/// Cambio histórico de puntaje.
#[derive(Debug, Clone)]
pub struct ScorePoint {
    pub previous: i32,
    pub current: i32,
    pub reason: String,
    pub date: String,
}

/// Límite de crédito sugerido.
#[derive(Debug, Clone)]
pub struct CreditLimitInfo {
    pub suggested: Money,
    pub confidence: i32,
    pub justification: String,
}

/// Datos compartibles del cliente (informe externo).
#[derive(Debug, Clone)]
pub struct ClientDocument {
    pub name: String,
    pub registered_at: Option<NaiveDate>,
    pub cutoff: NaiveDate,
    pub generated_at: String,
    pub active_loans: i32,
    pub finished_loans: i32,
    pub historical_paid: Money,
    pub total_pending: Money,
    pub capital_pending: Money,
    pub interest_pending: Money,
    pub late_interest_pending: Money,
    pub loans: Vec<ClientLoan>,
    pub recent_payments: Vec<ClientPayment>,
}

impl ClientDocument {
    /// Obligaciones con atraso y saldo.
    pub fn overdue_loans(&self) -> usize {
        self.loans
            .iter()
            .filter(|loan| loan.days_overdue > 0 && !loan.pending.is_zero())
            .count()
    }
}

/// Datos internos (solo informe administrativo).
#[derive(Debug, Clone)]
pub struct ClientInternal {
    pub credit_score: i32,
    pub confidence_level: String,
    pub risk_category: String,
    pub historical_loans: i32,
    pub average_payment_days: Option<f64>,
    pub score_history: Vec<ScorePoint>,
    pub recommendations: Vec<String>,
    pub credit_limit: Option<CreditLimitInfo>,
    pub notes: String,
}

/// Genera el informe externo (entregable al cliente).
pub fn render_client_external(document: &ClientDocument) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Resumen financiero del cliente",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Resumen financiero".into(),
            reference: format!("Cliente: {}", document.name),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose(document, canvas, None))
}

/// Genera el informe interno (administración).
pub fn render_client_internal(
    document: &ClientDocument,
    internal: &ClientInternal,
) -> Result<Vec<u8>, crate::AppError> {
    let options = RenderOptions::new(
        "Informe interno de cliente",
        Chrome {
            brand: "Sistema de Préstamos".into(),
            document: "Informe interno · Confidencial".into(),
            reference: format!("Cliente: {}", document.name),
            generated_at: format::datetime(&document.generated_at),
        },
    );
    render(options, |canvas| compose(document, canvas, Some(internal)))
}

fn compose(document: &ClientDocument, canvas: &mut Canvas, internal: Option<&ClientInternal>) {
    let is_internal = internal.is_some();
    components::title_block(
        canvas,
        &TitleBlock {
            kicker: if is_internal {
                "Informe administrativo interno".into()
            } else {
                "Resumen financiero".into()
            },
            title: document.name.clone(),
            subtitle: if is_internal {
                "Análisis completo del cliente: historial, comportamiento de pago y evaluación de riesgo. Documento confidencial.".into()
            } else {
                "Situación de sus obligaciones y de sus pagos con el negocio.".into()
            },
            meta: vec![
                ("Fecha de corte".into(), format::date_long(document.cutoff)),
                (
                    "Cliente desde".into(),
                    document
                        .registered_at
                        .map(format::date_short)
                        .unwrap_or_else(|| "—".into()),
                ),
            ],
        },
    );

    if is_internal {
        components::note(
            canvas,
            NoteKind::Legal,
            "Documento interno",
            "Contiene evaluaciones de riesgo, puntajes y notas internas. No debe entregarse al cliente.",
        );
    }

    // Resumen financiero.
    components::section(canvas, Some("01"), "Resumen financiero");
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Obligaciones activas", document.active_loans.to_string()).tone(Tone::Brand),
            Kpi::new("Saldo pendiente", format::money(document.total_pending)).tone(Tone::Warning),
            Kpi::new(
                "Total abonado histórico",
                format::money(document.historical_paid),
            )
            .tone(Tone::Success),
            Kpi::new(
                "Obligaciones finalizadas",
                document.finished_loans.to_string(),
            )
            .tone(Tone::Neutral),
        ],
        4,
    );
    components::kpi_grid(
        canvas,
        &[
            Kpi::new("Capital pendiente", format::money(document.capital_pending)),
            Kpi::new(
                "Interés pendiente",
                format::money(document.interest_pending),
            ),
            Kpi::new(
                "Mora pendiente",
                format::money(document.late_interest_pending),
            )
            .tone(Tone::Danger),
            Kpi::new(
                "Obligaciones en atraso",
                document.overdue_loans().to_string(),
            )
            .tone(Tone::Danger),
        ],
        4,
    );

    // Evaluación (solo interno).
    if let Some(internal) = internal {
        components::section(canvas, Some("02"), "Evaluación crediticia interna");
        components::kpi_grid(
            canvas,
            &[
                Kpi::new("Puntaje", internal.credit_score.to_string())
                    .hint(internal.confidence_level.clone()),
                Kpi::new("Categoría de riesgo", internal.risk_category.clone()).tone(Tone::Warning),
                Kpi::new(
                    "Días promedio de pago",
                    internal
                        .average_payment_days
                        .map(|days| format!("{days:.1} días"))
                        .unwrap_or_else(|| "—".into()),
                ),
                Kpi::new(
                    "Préstamos históricos",
                    internal.historical_loans.to_string(),
                ),
            ],
            4,
        );
        if let Some(limit) = &internal.credit_limit {
            components::definition_grid(
                canvas,
                &[
                    ("Límite sugerido".into(), format::money(limit.suggested)),
                    ("Confianza".into(), format!("{} %", limit.confidence)),
                ],
                2,
            );
            components::small_text(
                canvas,
                &format!("Justificación del límite: {}", limit.justification),
                palette::MUTED,
            );
            components::gap(canvas, 1.5);
        }
        if !internal.recommendations.is_empty() {
            components::section(canvas, None, "Recomendaciones");
            for recommendation in &internal.recommendations {
                components::paragraph(canvas, &format!("· {recommendation}"), palette::BODY);
            }
        }
        if !internal.notes.trim().is_empty() {
            components::note(
                canvas,
                NoteKind::Legal,
                "Notas del administrador",
                &internal.notes,
            );
        }
    }

    // Obligaciones.
    components::section(
        canvas,
        Some(if is_internal { "03" } else { "02" }),
        "Obligaciones",
    );
    let mut table = Table::new(vec![
        Column::text("Obligación", 18.0),
        Column::text("Fecha", 19.0),
        Column::text("Estado", 19.0),
        Column::number("Capital", 24.0),
        Column::number("Interés", 22.0),
        Column::number("Mora", 21.0),
        Column::number("Saldo", 25.0),
        Column::text("Próx. vencimiento", 22.0),
        Column::centered("Atraso", 13.9),
    ]);
    for loan in &document.loans {
        table.push(Row::new(vec![
            Cell::new(format!("#{}", loan.id)),
            Cell::new(format::date_short(loan.date)),
            Cell::new(format::loan_status_label(loan.status)),
            Cell::new(format::money(loan.principal)),
            Cell::new(format::money(loan.interest_pending)),
            Cell::colored(
                format::money(loan.late_interest),
                if loan.late_interest.is_zero() {
                    palette::BODY
                } else {
                    palette::DANGER
                },
            ),
            Cell::new(format::money(loan.pending)),
            Cell::new(
                loan.next_due
                    .map(format::date_short)
                    .unwrap_or_else(|| "—".into()),
            ),
            Cell::new(if loan.days_overdue > 0 {
                format!("{} d", loan.days_overdue)
            } else {
                "Al día".into()
            }),
        ]));
    }
    if document.loans.is_empty() {
        table.push(Row::muted(vec![
            Cell::new("Sin obligaciones registradas."),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
            Cell::new(""),
        ]));
    }
    table.push(Row::total(vec![
        Cell::bold("Totales"),
        Cell::new(""),
        Cell::new(""),
        Cell::new(""),
        Cell::bold(format::money(document.interest_pending)),
        Cell::bold(format::money(document.late_interest_pending)),
        Cell::bold(format::money(document.total_pending)),
        Cell::new(""),
        Cell::new(""),
    ]));
    components::table(canvas, &table);

    // Pagos recientes.
    if !document.recent_payments.is_empty() {
        components::section(
            canvas,
            Some(if is_internal { "04" } else { "03" }),
            "Pagos recientes",
        );
        let mut table = Table::new(vec![
            Column::text("Abono", 16.0),
            Column::text("Obligación", 20.0),
            Column::text("Fecha", 22.0),
            Column::number("Valor", 30.0),
            Column::number("Capital", 30.0),
            Column::number("Interés", 30.0),
        ]);
        for payment in &document.recent_payments {
            table.push(Row::new(vec![
                Cell::new(format!("#{}", payment.id)),
                Cell::new(format!("#{}", payment.loan_id)),
                Cell::new(format::date_short(payment.date)),
                Cell::new(format::money(payment.amount)),
                Cell::new(format::money(payment.capital)),
                Cell::new(format::money(payment.interest)),
            ]));
        }
        components::table(canvas, &table);
        components::small_text(
            canvas,
            "Se muestran los abonos más recientes registrados a la fecha de corte.",
            palette::MUTED,
        );
    }

    // Historial de puntaje (solo interno).
    if let Some(internal) = internal
        && !internal.score_history.is_empty()
    {
        components::section(canvas, Some("05"), "Historial de puntaje");
        let mut table = Table::new(vec![
            Column::text("Fecha", 26.0),
            Column::centered("Anterior", 24.0),
            Column::centered("Nuevo", 24.0),
            Column::text("Motivo", 100.0),
        ]);
        for point in &internal.score_history {
            table.push(Row::new(vec![
                Cell::new(&point.date),
                Cell::new(point.previous.to_string()),
                Cell::bold(point.current.to_string()),
                Cell::new(&point.reason),
            ]));
        }
        components::table(canvas, &table);
    }

    if !is_internal {
        components::gap(canvas, 2.0);
        components::note(
            canvas,
            NoteKind::Info,
            "Sobre este documento",
            "Este resumen muestra el saldo calculado por el sistema a la fecha de corte indicada. Las obligaciones finalizadas ya no tienen saldo pendiente. Si tiene dudas sobre un movimiento, consulte el estado de cuenta de cada préstamo.",
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reports::test_util::text_of;

    fn sample() -> ClientDocument {
        ClientDocument {
            name: "Ana Pérez".into(),
            registered_at: NaiveDate::from_ymd_opt(2024, 1, 1),
            cutoff: NaiveDate::from_ymd_opt(2026, 12, 11).unwrap(),
            generated_at: "2026-12-11 10:00".into(),
            active_loans: 1,
            finished_loans: 0,
            historical_paid: Money::parse("950").unwrap(),
            total_pending: Money::parse("364.30").unwrap(),
            capital_pending: Money::parse("167.13").unwrap(),
            interest_pending: Money::parse("50.25").unwrap(),
            late_interest_pending: Money::parse("146.91").unwrap(),
            loans: vec![ClientLoan {
                id: 1,
                date: NaiveDate::from_ymd_opt(2024, 1, 1).unwrap(),
                status: loan_domain::entities::LoanStatus::Active,
                principal: Money::parse("1000").unwrap(),
                capital_pending: Money::parse("167.13").unwrap(),
                interest_pending: Money::parse("50.25").unwrap(),
                late_interest: Money::parse("146.91").unwrap(),
                pending: Money::parse("364.30").unwrap(),
                rate: Rate::new(rust_decimal::Decimal::new(3, 2)),
                frequency: Frequency::Monthly,
                installments: Some(10),
                days_overdue: 879,
                next_due: NaiveDate::from_ymd_opt(2024, 7, 15),
            }],
            recent_payments: vec![],
        }
    }

    fn internal() -> ClientInternal {
        ClientInternal {
            credit_score: 500,
            confidence_level: "Regular".into(),
            risk_category: "MEDIO".into(),
            historical_loans: 2,
            average_payment_days: Some(12.5),
            score_history: vec![ScorePoint {
                previous: 480,
                current: 500,
                reason: "Pago puntual".into(),
                date: "2026-01-01".into(),
            }],
            recommendations: vec!["Validar referencias".into()],
            credit_limit: Some(CreditLimitInfo {
                suggested: Money::parse("100").unwrap(),
                confidence: 58,
                justification: "Carga elevada".into(),
            }),
            notes: "Cliente puntual".into(),
        }
    }

    #[test]
    fn external_report_never_includes_internal_data() {
        let pdf = render_client_external(&sample()).unwrap();
        let text = text_of(&pdf);
        assert!(text.contains("Ana Pérez"));
        assert!(text.contains("364,30"));
        for forbidden in [
            "Puntaje",
            "Categoría de riesgo",
            "MEDIO",
            "Recomendaciones",
            "Historial de puntaje",
            "Límite sugerido",
            "Cliente puntual",
        ] {
            assert!(
                !text.contains(forbidden),
                "el informe externo no debe contener {forbidden}: {text}"
            );
        }
    }

    #[test]
    fn internal_report_includes_evaluation() {
        let pdf = render_client_internal(&sample(), &internal()).unwrap();
        let text = text_of(&pdf);
        for expected in [
            "PUNTAJE",
            "500",
            "MEDIO",
            "Recomendaciones",
            "LÍMITE SUGERIDO",
        ] {
            assert!(text.contains(expected), "falta {expected}: {text}");
        }
    }
}
