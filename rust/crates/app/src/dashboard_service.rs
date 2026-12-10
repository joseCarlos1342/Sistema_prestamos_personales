//! Servicio del dashboard: métricas financieras verificables calculadas
//! desde la base de datos (sin datos simulados).

use chrono::NaiveDate;
use loan_domain::dates::next_due_date;
use loan_domain::entities::{Loan, LoanStatus, Payment, PendingBalance};
use loan_domain::financial::pending_balance;
use loan_domain::money::Money;
use loan_storage::loan_repo::{LoanFilter, LoanOrder, LoanRepository};
use loan_storage::payment_repo::PaymentRepository;
use rusqlite::Connection;

use crate::error::AppError;

/// Vencimiento próximo de un préstamo activo.
#[derive(Debug, Clone)]
pub struct UpcomingDue {
    pub loan_id: i64,
    pub client_name: String,
    pub due_date: NaiveDate,
    pub days_from_reference: i64,
    pub balance: PendingBalance,
}

/// Métricas del dashboard.
#[derive(Debug, Clone)]
pub struct DashboardMetrics {
    pub total_lent: Money,
    pub active_portfolio: Money,
    pub total_pending: Money,
    pub recovered_capital: Money,
    pub interest_collected: Money,
    pub active_loans: i64,
    pub paid_loans: i64,
    pub overdue_loans: i64,
    pub upcoming_due: Vec<UpcomingDue>,
    pub recent_payments: Vec<Payment>,
}

/// Servicio del dashboard.
pub struct DashboardService;

impl DashboardService {
    /// Calcula las métricas principales a una fecha de referencia.
    pub fn metrics(
        conn: &Connection,
        reference: NaiveDate,
        upcoming_days: i64,
        upcoming_limit: usize,
    ) -> Result<DashboardMetrics, AppError> {
        let loans_repo = LoanRepository::new(conn);
        let payments_repo = PaymentRepository::new(conn);

        let all_loans = loans_repo.list(&LoanFilter {
            limit: 1_000_000,
            order: LoanOrder::OldestFirst,
            ..Default::default()
        })?;
        let ids: Vec<i64> = all_loans.iter().map(|loan| loan.id).collect();
        let mut entries = payments_repo.entries_for_loans(&ids)?;

        let mut active_portfolio = Money::ZERO;
        let mut total_pending = Money::ZERO;
        let mut upcoming = Vec::new();
        let mut overdue = 0i64;

        for loan in &all_loans {
            if loan.status != LoanStatus::Active {
                continue;
            }
            let payments = entries.remove(&loan.id).unwrap_or_default();
            let balance = pending_balance(loan, &payments, reference);
            active_portfolio += balance.capital_pending;
            total_pending += balance.total();

            let last_payment = payments
                .iter()
                .filter(|payment| payment.kind.is_real_payment())
                .map(|payment| payment.date)
                .max();
            let due = next_due_date(loan.start_date, loan.due_date, last_payment, loan.frequency);
            let days = (due - reference).num_days();
            if days < 0 {
                overdue += 1;
            }
            if days <= upcoming_days {
                upcoming.push(UpcomingDue {
                    loan_id: loan.id,
                    client_name: loan.client_name.clone(),
                    due_date: due,
                    days_from_reference: days,
                    balance,
                });
            }
        }

        upcoming.sort_by_key(|item| (item.due_date, item.loan_id));
        upcoming.truncate(upcoming_limit);

        let active_loans = loans_repo.count(&LoanFilter {
            status: Some(LoanStatus::Active),
            ..Default::default()
        })?;
        let paid_loans = loans_repo.count(&LoanFilter {
            status: Some(LoanStatus::Paid),
            ..Default::default()
        })?;

        Ok(DashboardMetrics {
            total_lent: loans_repo.total_lent()?,
            active_portfolio,
            total_pending,
            recovered_capital: payments_repo.recovered_capital(reference)?,
            interest_collected: payments_repo.interest_collected(reference)?,
            active_loans,
            paid_loans,
            overdue_loans: overdue,
            upcoming_due: upcoming,
            recent_payments: payments_repo.recent(10, reference)?,
        })
    }
}

/// Suma saldos de una lista de préstamos ya cargados (utilidad para vistas).
pub fn total_balance(loans: &[(Loan, PendingBalance)]) -> Money {
    loans
        .iter()
        .fold(Money::ZERO, |acc, (_, balance)| acc + balance.total())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::loan_service::{CreateLoanInput, LoanService};
    use crate::payment_service::{PaymentService, RegisterPaymentInput};
    use loan_storage::db::Database;
    use rust_decimal::Decimal;

    fn db() -> Database {
        let mut db = Database::open_in_memory().unwrap();
        db.migrate().unwrap();
        db
    }

    fn date(y: i32, m: u32, d: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, d).unwrap()
    }

    fn loan(db: &Database, name: &str) -> i64 {
        LoanService::create(
            db.connection(),
            &CreateLoanInput {
                client_name: name.into(),
                principal: Decimal::from(1000),
                monthly_rate: Decimal::new(3, 2),
                start_date: date(2024, 1, 1),
                notes: String::new(),
                installments: None,
                frequency: "mensual".into(),
                due_date: Some(date(2024, 2, 1)),
            },
        )
        .unwrap()
    }

    #[test]
    fn metrics_reflect_real_operations() {
        let db = db();
        let first = loan(&db, "Ana");
        loan(&db, "Beto");
        PaymentService::register(
            db.connection(),
            &RegisterPaymentInput {
                loan_id: first,
                amount: Decimal::from(500),
                date: date(2024, 1, 31),
                notes: String::new(),
            },
            date(2024, 2, 1),
        )
        .unwrap();

        let metrics = DashboardService::metrics(db.connection(), date(2024, 2, 1), 7, 10).unwrap();
        assert_eq!(metrics.total_lent.to_string(), "2000.00");
        assert_eq!(metrics.active_loans, 2);
        assert_eq!(metrics.paid_loans, 0);
        // Ana: 530 de capital + 0.53 de interés (1 día); Beto: 1000 + 31 de interés.
        assert_eq!(metrics.total_pending.to_string(), "1561.53");
        assert_eq!(metrics.active_portfolio.to_string(), "1530.00");
        assert_eq!(metrics.recent_payments.len(), 1);
        assert!(!metrics.upcoming_due.is_empty());
    }

    #[test]
    fn overdue_counts_past_due_loans() {
        let db = db();
        loan(&db, "Ana");
        let metrics = DashboardService::metrics(db.connection(), date(2024, 3, 15), 7, 10).unwrap();
        assert_eq!(metrics.overdue_loans, 1);
    }

    #[test]
    fn inactive_loans_are_skipped_and_balances_sum() {
        let db = db();
        let id = loan(&db, "Ana");
        db.connection()
            .execute("UPDATE prestamos SET estado = 'pagado' WHERE id = ?1", [id])
            .unwrap();
        let metrics = DashboardService::metrics(db.connection(), date(2024, 2, 1), 7, 10).unwrap();
        assert_eq!(metrics.active_loans, 0);

        let stored = loan_storage::loan_repo::LoanRepository::new(db.connection())
            .get(id)
            .unwrap()
            .unwrap();
        let pairs = vec![(
            stored,
            loan_domain::entities::PendingBalance {
                capital_pending: Money::parse("10").unwrap(),
                ..Default::default()
            },
        )];
        assert_eq!(total_balance(&pairs).to_string(), "10.00");
    }
}
