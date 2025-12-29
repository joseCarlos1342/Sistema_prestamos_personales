"""
Stub app_constants module for the application.
Provides application-wide constants.
"""


class LoanConstants:
    """Loan-related constants."""

    # Default interest rates
    DEFAULT_RATE = 0.05  # 5%
    MIN_RATE = 0.01      # 1%
    MAX_RATE = 0.50      # 50%

    # Loan amount limits
    MIN_AMOUNT = 100
    MAX_AMOUNT = 1000000

    # Loan duration limits (in months)
    MIN_DURATION = 1
    MAX_DURATION = 360  # 30 years


class PaymentConstants:
    """Payment-related constants."""

    # Payment frequencies
    MONTHLY = 'mensual'
    BIWEEKLY = 'quincenal'
    TWENTY_DAYS = '20dias'

    # Payment types
    TOTAL = 'total'
    CAPITAL_INTEREST = 'capital_interes'

    # Days for alerts
    ALERT_DAYS = 3


class AppConstants:
    """General application constants."""

    # Pagination
    DEFAULT_PAGE_SIZE = 50
    MAX_PAGE_SIZE = 1000

    # Date formats
    DATE_FORMAT = '%Y-%m-%d'
    DATETIME_FORMAT = '%Y-%m-%d %H:%M:%S'

    # Currency
    CURRENCY_SYMBOL = '$'
    CURRENCY_CODE = 'USD'

    # Session
    SESSION_TIMEOUT = 3600  # 1 hour in seconds
