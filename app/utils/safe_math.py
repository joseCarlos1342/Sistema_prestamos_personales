"""
Stub safe_math module for the application.
Provides safe mathematical operations with division by zero protection.
"""

from typing import Union


class SafeMath:
    """Safe mathematical operations with error handling."""

    @staticmethod
    def safe_divide(
        numerator: Union[int, float],
        denominator: Union[int, float],
        default: Union[int, float] = 0,
    ) -> float:
        """
        Safely divide two numbers, returning a default value if denominator is zero.

        Args:
            numerator: The number to divide
            denominator: The number to divide by
            default: Value to return if division by zero (default: 0)

        Returns:
            Result of division or default value
        """
        try:
            if denominator == 0:
                return default
            return numerator / denominator
        except (TypeError, ValueError):
            return default

    @staticmethod
    def safe_percentage(
        part: Union[int, float],
        total: Union[int, float],
        default: Union[int, float] = 0,
    ) -> float:
        """
        Safely calculate percentage (part/total * 100).

        Args:
            part: The part value
            total: The total value
            default: Value to return if total is zero (default: 0)

        Returns:
            Percentage value or default
        """
        try:
            if total == 0:
                return default
            return (part / total) * 100
        except (TypeError, ValueError):
            return default


class FinancialCalculator:
    """Financial calculation utilities."""

    @staticmethod
    def calculate_interest(principal: float, rate: float, periods: int) -> float:
        """
        Calculate simple interest.

        Args:
            principal: Principal amount
            rate: Interest rate (as decimal, e.g., 0.05 for 5%)
            periods: Number of periods

        Returns:
            Total interest amount
        """
        try:
            return principal * rate * periods
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def calculate_monthly_payment(
        principal: float, annual_rate: float, months: int
    ) -> float:
        """
        Calculate monthly payment for a loan.

        Args:
            principal: Loan principal
            annual_rate: Annual interest rate (as decimal)
            months: Number of months

        Returns:
            Monthly payment amount
        """
        try:
            if months == 0:
                return 0.0
            if annual_rate == 0:
                return principal / months

            monthly_rate = annual_rate / 12
            payment = (
                principal
                * (monthly_rate * (1 + monthly_rate) ** months)
                / ((1 + monthly_rate) ** months - 1)
            )
            return payment
        except (TypeError, ValueError, ZeroDivisionError):
            return 0.0
