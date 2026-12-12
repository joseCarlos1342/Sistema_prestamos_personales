//! Entidades y value objects del dominio.

use chrono::NaiveDate;
use serde::{Deserialize, Serialize};

use crate::error::FinancialError;
use crate::money::{Money, Rate};

/// Frecuencia de pago de un préstamo.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
pub enum Frequency {
    Monthly,
    Biweekly,
    Weekly,
    Daily,
}

impl Frequency {
    /// Parsea el valor almacenado en la base de datos. Desconocido → mensual.
    pub fn from_db(value: &str) -> Self {
        match value.trim().to_lowercase().replace(' ', "").as_str() {
            "quincenal" => Self::Biweekly,
            "semanal" => Self::Weekly,
            "diario" => Self::Daily,
            _ => Self::Monthly,
        }
    }

    pub fn as_db(self) -> &'static str {
        match self {
            Self::Monthly => "mensual",
            Self::Biweekly => "quincenal",
            Self::Weekly => "semanal",
            Self::Daily => "diario",
        }
    }

    /// Días del período usados por los cálculos financieros.
    ///
    /// Decisión BUG-04: días reales (mensual 30, quincenal 15, semanal 7,
    /// diario 1). El original usaba 30 días para semanal/diario por defecto,
    /// lo que cobraba hasta 30× de interés; la UI solo ofrece mensual y
    /// quincenal, así que esto solo afecta a datos históricos con esos valores.
    pub fn period_days(self) -> i64 {
        match self {
            Self::Monthly => 30,
            Self::Biweekly => 15,
            Self::Weekly => 7,
            Self::Daily => 1,
        }
    }
}

/// Estado del préstamo.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum LoanStatus {
    Active,
    Paid,
    Refinanced,
    Consolidated,
    Annulled,
    /// Estado no reconocido en la base de datos. Se trata como cerrado para
    /// no operar (abonar, calcular interés) sobre un préstamo que no
    /// entendemos; nunca se asume activo.
    Unknown,
}

impl LoanStatus {
    pub fn from_db(value: &str) -> Self {
        match value.trim().to_lowercase().as_str() {
            "activo" => Self::Active,
            "pagado" => Self::Paid,
            "refinanciado" => Self::Refinanced,
            "consolidado" => Self::Consolidated,
            "anulado" => Self::Annulled,
            _ => Self::Unknown,
        }
    }

    pub fn as_db(self) -> &'static str {
        match self {
            Self::Active => "activo",
            Self::Paid => "pagado",
            Self::Refinanced => "refinanciado",
            Self::Consolidated => "consolidado",
            Self::Annulled => "anulado",
            Self::Unknown => "desconocido",
        }
    }

    /// Estados cerrados: su saldo pendiente se considera cero.
    pub fn is_closed(self) -> bool {
        !matches!(self, Self::Active)
    }
}

/// Tipo de abono tal como se almacena (texto libre) en `abonos.tipo`.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum PaymentKind {
    Capital,
    Interest,
    Total,
    CapitalInterest,
    Mixed,
    Refinancing,
    Consolidation,
    CondonationCapital,
    CondonationInterest,
    Other(String),
}

impl PaymentKind {
    pub fn from_db(value: &str) -> Self {
        match value.trim().to_lowercase().as_str() {
            "capital" => Self::Capital,
            "interes" => Self::Interest,
            "total" => Self::Total,
            "capital_interes" => Self::CapitalInterest,
            "mixto" => Self::Mixed,
            "refinanciamiento" => Self::Refinancing,
            "consolidacion" => Self::Consolidation,
            "condonacion_capital" => Self::CondonationCapital,
            "condonacion_interes" => Self::CondonationInterest,
            _ => Self::Other(value.to_string()),
        }
    }

    /// Tipos que no participan en el devengo de interés (se ignoran por
    /// completo, igual que el original).
    pub fn is_ignored_for_interest(&self) -> bool {
        matches!(
            self,
            Self::Refinancing
                | Self::Consolidation
                | Self::CondonationCapital
                | Self::CondonationInterest
        )
    }

    /// Tipos que cuentan como pago real para la fecha del último abono.
    pub fn is_real_payment(&self) -> bool {
        matches!(
            self,
            Self::Capital | Self::Interest | Self::Total | Self::Mixed | Self::CapitalInterest
        )
    }

    /// Representación canónica almacenada en `abonos.tipo`.
    pub fn as_db(&self) -> String {
        match self {
            Self::Capital => "capital".into(),
            Self::Interest => "interes".into(),
            Self::Total => "total".into(),
            Self::CapitalInterest => "capital_interes".into(),
            Self::Mixed => "mixto".into(),
            Self::Refinancing => "refinanciamiento".into(),
            Self::Consolidation => "consolidacion".into(),
            Self::CondonationCapital => "condonacion_capital".into(),
            Self::CondonationInterest => "condonacion_interes".into(),
            Self::Other(value) => value.clone(),
        }
    }
}

/// Abono completo tal como vive en la base de datos.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Payment {
    pub id: i64,
    pub loan_id: i64,
    pub amount: Money,
    pub date: NaiveDate,
    pub kind: PaymentKind,
    pub notes: String,
    pub capital: Money,
    pub interest: Money,
    pub late_interest: Money,
    pub extra_interest: Money,
}

impl Payment {
    /// Reduce el abono a la entrada mínima que consume el motor financiero.
    ///
    /// La mora es una parte del mismo interés (ARCH-15): el motor debe
    /// acreditarla como interés pagado; si no, el abono se registra pero el
    /// saldo no baja y la mora se puede acabar cobrando dos veces (FIN-01).
    pub fn to_entry(&self) -> PaymentEntry {
        PaymentEntry {
            id: self.id,
            date: self.date,
            kind: self.kind.clone(),
            amount: self.amount,
            capital: self.capital,
            interest: Money::new(self.interest.value() + self.late_interest.value()),
            extra_interest: self.extra_interest,
        }
    }
}

/// Abono mínimo necesario para los cálculos del motor financiero.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PaymentEntry {
    pub id: i64,
    pub date: NaiveDate,
    pub kind: PaymentKind,
    pub amount: Money,
    pub capital: Money,
    pub interest: Money,
    pub extra_interest: Money,
}

impl PaymentEntry {
    pub fn new(
        id: i64,
        date: NaiveDate,
        kind: PaymentKind,
        amount: Money,
        capital: Money,
        interest: Money,
    ) -> Self {
        Self {
            id,
            date,
            kind,
            amount,
            capital,
            interest,
            extra_interest: Money::ZERO,
        }
    }
}

/// Préstamo (entidad de dominio).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Loan {
    pub id: i64,
    pub client_name: String,
    pub principal: Money,
    pub monthly_rate: Rate,
    pub start_date: NaiveDate,
    pub notes: String,
    pub installments: Option<u32>,
    pub frequency: Frequency,
    pub due_date: Option<NaiveDate>,
    pub status: LoanStatus,
    pub capital_condoned: Money,
    pub interest_condoned: Money,
    pub late_interest_condoned: Money,
    /// Tasa mensual de mora; `None` usa la tasa del préstamo.
    pub late_rate: Option<Rate>,
}

impl Loan {
    /// Validaciones de la entidad original: monto positivo y tasa en [0, 1].
    pub fn validate(&self) -> Result<(), FinancialError> {
        if !self.principal.is_positive() {
            return Err(FinancialError::InvalidAmount);
        }
        let rate = self.monthly_rate.value();
        if rate < rust_decimal::Decimal::ZERO || rate > rust_decimal::Decimal::ONE {
            return Err(FinancialError::InvalidRate);
        }
        Ok(())
    }
}

/// Saldo pendiente desglosado de un préstamo.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct PendingBalance {
    pub capital_pending: Money,
    pub current_interest: Money,
    pub late_interest: Money,
    pub days_overdue: u32,
}

impl PendingBalance {
    pub fn total(&self) -> Money {
        self.capital_pending + self.current_interest + self.late_interest
    }
}

/// Distribución calculada de un abono antes de registrarlo.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct PaymentSplit {
    pub amount: Money,
    pub capital_pending: Money,
    pub interest_pending: Money,
    /// Mora pendiente antes del abono.
    pub late_interest_pending: Money,
    pub initial_balance: Money,
    pub capital: Money,
    pub interest: Money,
    /// Parte del abono aplicada a mora.
    pub late_interest: Money,
    pub extra_interest: Money,
    pub final_balance: Money,
}

/// Categoría de riesgo de un cliente.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum RiskLevel {
    Low,
    Medium,
    High,
}

impl RiskLevel {
    pub fn from_db(value: &str) -> Self {
        match value.trim().to_uppercase().as_str() {
            "BAJO" | "LOW" => Self::Low,
            "ALTO" | "HIGH" => Self::High,
            _ => Self::Medium,
        }
    }

    pub fn as_db(self) -> &'static str {
        match self {
            Self::Low => "BAJO",
            Self::Medium => "MEDIO",
            Self::High => "ALTO",
        }
    }
}

/// Cliente (entidad de dominio).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Client {
    pub id: i64,
    pub name: String,
    pub credit_score: i32,
    pub historical_loans: i32,
    pub historical_paid: Money,
    pub average_payment_days: f64,
    pub active_loans: i32,
    pub finished_loans: i32,
    pub risk_category: RiskLevel,
    pub registered_at: Option<NaiveDate>,
    pub last_loan: Option<NaiveDate>,
    pub notes: String,
}

impl Client {
    /// Nivel de confianza derivado del puntaje crediticio.
    pub fn confidence_level(&self) -> &'static str {
        match self.credit_score {
            s if s >= 800 => "Excelente",
            s if s >= 600 => "Bueno",
            s if s >= 400 => "Regular",
            _ => "Bajo",
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn frequency_legacy_fallback_is_preserved() {
        assert_eq!(Frequency::Monthly.period_days(), 30);
        assert_eq!(Frequency::Biweekly.period_days(), 15);
        // Comportamiento heredado: semanal/diario caen a 30 días.
        assert_eq!(Frequency::Weekly.period_days(), 7);
        assert_eq!(Frequency::Daily.period_days(), 1);
    }

    #[test]
    fn status_roundtrip() {
        for status in [
            LoanStatus::Active,
            LoanStatus::Paid,
            LoanStatus::Refinanced,
            LoanStatus::Consolidated,
            LoanStatus::Annulled,
        ] {
            assert_eq!(LoanStatus::from_db(status.as_db()), status);
        }
        // Un estado corrupto nunca se trata como activo.
        assert_eq!(LoanStatus::from_db(""), LoanStatus::Unknown);
        assert_eq!(LoanStatus::from_db("cancelado?"), LoanStatus::Unknown);
        assert!(LoanStatus::Unknown.is_closed());
        assert!(LoanStatus::Paid.is_closed());
        assert!(!LoanStatus::Active.is_closed());
    }

    #[test]
    fn payment_kind_parsing() {
        assert_eq!(PaymentKind::from_db("TOTAL"), PaymentKind::Total);
        assert_eq!(
            PaymentKind::from_db("capital_interes"),
            PaymentKind::CapitalInterest
        );
        assert_eq!(
            PaymentKind::from_db("otro"),
            PaymentKind::Other("otro".into())
        );
        assert!(PaymentKind::Refinancing.is_ignored_for_interest());
        assert!(PaymentKind::Capital.is_real_payment());
    }

    #[test]
    fn frequency_and_risk_level_roundtrip() {
        assert_eq!(Frequency::from_db("semanal"), Frequency::Weekly);
        assert_eq!(Frequency::from_db("DIARIO"), Frequency::Daily);
        assert_eq!(Frequency::from_db("rara"), Frequency::Monthly);
        assert_eq!(Frequency::Monthly.as_db(), "mensual");
        assert_eq!(Frequency::Biweekly.as_db(), "quincenal");
        assert_eq!(Frequency::Weekly.as_db(), "semanal");
        assert_eq!(Frequency::Daily.as_db(), "diario");
        assert_eq!(RiskLevel::from_db("alto"), RiskLevel::High);
        assert_eq!(RiskLevel::from_db("low"), RiskLevel::Low);
        assert_eq!(RiskLevel::from_db("?"), RiskLevel::Medium);
        assert_eq!(RiskLevel::Low.as_db(), "BAJO");
        assert_eq!(RiskLevel::Medium.as_db(), "MEDIO");
        assert_eq!(RiskLevel::High.as_db(), "ALTO");
    }

    #[test]
    fn payment_kind_as_db_roundtrip() {
        for kind in [
            PaymentKind::Capital,
            PaymentKind::Interest,
            PaymentKind::Total,
            PaymentKind::CapitalInterest,
            PaymentKind::Mixed,
            PaymentKind::Refinancing,
            PaymentKind::Consolidation,
            PaymentKind::CondonationCapital,
            PaymentKind::CondonationInterest,
            PaymentKind::Other("otro".into()),
        ] {
            assert_eq!(PaymentKind::from_db(&kind.as_db()), kind);
        }
        assert_eq!(LoanStatus::Unknown.as_db(), "desconocido");
    }

    #[test]
    fn payment_reduces_to_entry() {
        let payment = Payment {
            id: 7,
            loan_id: 1,
            amount: Money::new(rust_decimal::Decimal::from(150)),
            date: NaiveDate::from_ymd_opt(2024, 2, 1).unwrap(),
            kind: PaymentKind::Total,
            notes: "nota".into(),
            capital: Money::new(rust_decimal::Decimal::from(120)),
            interest: Money::new(rust_decimal::Decimal::from(30)),
            late_interest: Money::ZERO,
            extra_interest: Money::ZERO,
        };
        let entry = payment.to_entry();
        assert_eq!(entry.id, 7);
        assert_eq!(entry.date, payment.date);
        assert_eq!(entry.kind, PaymentKind::Total);
        assert_eq!(entry.amount, payment.amount);
        assert_eq!(entry.capital, payment.capital);
        assert_eq!(entry.interest, payment.interest);
    }

    #[test]
    fn late_interest_is_credited_as_interest_in_the_engine_entry() {
        // FIN-01: la mora pagada es parte del mismo interés; si `to_entry` la
        // descarta, el abono se registra pero el saldo no baja.
        let payment = Payment {
            id: 8,
            loan_id: 1,
            amount: Money::parse("1000").unwrap(),
            date: NaiveDate::from_ymd_opt(2024, 4, 1).unwrap(),
            kind: PaymentKind::Total,
            notes: String::new(),
            capital: Money::ZERO,
            interest: Money::ZERO,
            late_interest: Money::parse("1000").unwrap(),
            extra_interest: Money::ZERO,
        };
        assert_eq!(payment.to_entry().interest, Money::parse("1000").unwrap());

        // Y el motor descuenta ese interés del saldo.
        let loan = Loan {
            id: 1,
            client_name: "Cliente".into(),
            principal: Money::parse("1000").unwrap(),
            monthly_rate: Rate::new(rust_decimal::Decimal::new(3, 2)),
            start_date: NaiveDate::from_ymd_opt(2024, 1, 1).unwrap(),
            notes: String::new(),
            installments: Some(10),
            frequency: Frequency::Monthly,
            due_date: Some(NaiveDate::from_ymd_opt(2024, 2, 1).unwrap()),
            status: LoanStatus::Active,
            capital_condoned: Money::ZERO,
            interest_condoned: Money::ZERO,
            late_interest_condoned: Money::ZERO,
            late_rate: None,
        };
        let until = NaiveDate::from_ymd_opt(2024, 4, 1).unwrap();
        let balance = crate::financial::pending_balance(&loan, &[], until);
        assert!(
            balance.late_interest.is_positive(),
            "el caso debe tener mora"
        );
        // Un abono que cubre el saldo completo (capital + interés + mora).
        let settlement = Payment {
            id: 9,
            loan_id: 1,
            amount: balance.total(),
            date: until,
            kind: PaymentKind::Total,
            notes: String::new(),
            capital: balance.capital_pending,
            interest: balance.current_interest,
            late_interest: balance.late_interest,
            extra_interest: Money::ZERO,
        };
        assert_eq!(
            crate::financial::pending_balance(&loan, &[settlement.to_entry()], until).total(),
            Money::ZERO,
            "la mora pagada debe acreditarse: sin FIN-01 el préstamo no liquida"
        );
    }

    #[test]
    fn loan_entity_validation_checks_amount_and_rate() {
        use rust_decimal::Decimal;
        let mut loan = Loan {
            id: 1,
            client_name: "Ana".into(),
            principal: Money::new(Decimal::from(1000)),
            monthly_rate: crate::money::Rate::new(Decimal::new(3, 2)),
            start_date: NaiveDate::from_ymd_opt(2024, 1, 1).unwrap(),
            notes: String::new(),
            installments: None,
            frequency: Frequency::Monthly,
            due_date: None,
            status: LoanStatus::Active,
            capital_condoned: Money::ZERO,
            interest_condoned: Money::ZERO,
            late_interest_condoned: Money::ZERO,
            late_rate: None,
        };
        assert_eq!(loan.validate(), Ok(()));
        loan.principal = Money::ZERO;
        assert_eq!(loan.validate(), Err(FinancialError::InvalidAmount));
        loan.principal = Money::new(Decimal::from(100));
        loan.monthly_rate = crate::money::Rate::new(Decimal::new(-1, 2));
        assert_eq!(loan.validate(), Err(FinancialError::InvalidRate));
        loan.monthly_rate = crate::money::Rate::new(Decimal::new(15, 1));
        assert_eq!(loan.validate(), Err(FinancialError::InvalidRate));
    }

    #[test]
    fn client_confidence_levels() {
        let mut client = Client {
            id: 1,
            name: "Ana".into(),
            credit_score: 810,
            historical_loans: 0,
            historical_paid: Money::ZERO,
            average_payment_days: 0.0,
            active_loans: 0,
            finished_loans: 0,
            risk_category: RiskLevel::Low,
            registered_at: None,
            last_loan: None,
            notes: String::new(),
        };
        assert_eq!(client.confidence_level(), "Excelente");
        client.credit_score = 650;
        assert_eq!(client.confidence_level(), "Bueno");
        client.credit_score = 450;
        assert_eq!(client.confidence_level(), "Regular");
        client.credit_score = 100;
        assert_eq!(client.confidence_level(), "Bajo");
    }
}
