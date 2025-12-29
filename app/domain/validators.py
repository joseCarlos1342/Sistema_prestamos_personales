"""
Consolidated Validators Module
Provides comprehensive validation and sanitization for the application.
Combines business entity validation with input sanitization.
"""

import re
import html
from typing import Any, Dict, Union, Optional, Tuple
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


# ============================================================================
# UTILITIES
# ============================================================================

def safe_float_conversion(value: Any, default: float = 0.0) -> float:
    """Conversión segura a float."""
    try:
        if value is None: return default
        if isinstance(value, str):
            value = value.strip().replace(',', '').replace('$', '')
        return float(value)
    except (ValueError, TypeError):
        return default

def safe_int_conversion(value: Any, default: int = 0) -> int:
    """Conversión segura a int."""
    try:
        if value is None: return default
        return int(float(str(value).strip()))
    except (ValueError, TypeError):
        return default


# ============================================================================
# VALIDATION RESULT
# ============================================================================

@dataclass
class ValidationResult:
    """Result of a validation operation."""
    is_valid: bool
    value: Any = None
    error_message: str = ""

    @staticmethod
    def success(value: Any) -> 'ValidationResult':
        """Create a successful validation result."""
        return ValidationResult(is_valid=True, value=value)

    @staticmethod
    def error(message: str) -> 'ValidationResult':
        """Create a failed validation result."""
        return ValidationResult(is_valid=False, error_message=message)


# ============================================================================
# INPUT SANITIZATION AND VALIDATION
# ============================================================================

class InputValidator:
    """Validator and sanitizer for user input data."""

    # Validation patterns
    PATTERNS = {
        'nombre': re.compile(r'^[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ\s\.\,\-]{2,100}$'),
        'email': re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'),
        'telefono': re.compile(r'^[\+]?[0-9\s\-\(\)]{7,20}$'),
        'fecha': re.compile(r'^\d{4}-\d{2}-\d{2}$'),
        'username': re.compile(r'^[a-zA-Z0-9_]{3,30}$'),
        # Minimum 8 characters
        'password': re.compile(r'^.{8,128}$'),
        'frecuencia': re.compile(r'^(mensual|quincenal|20dias)$'),
    }

    @staticmethod
    def sanitize_string(value: Any, max_length: int = 255) -> str:
        """
        Sanitize a text string by removing dangerous characters.

        Args:
            value: Value to sanitize
            max_length: Maximum allowed length

        Returns:
            Sanitized string
        """
        if not value:
            return ""

        # Convert to string and remove extra spaces
        text = str(value).strip()

        # Escape HTML to prevent XSS
        text = html.escape(text, quote=True)

        # Limit length
        text = text[:max_length]

        # Remove dangerous control characters
        text = ''.join(
            char for char in text
            if ord(char) >= 32 or char in '\t\n\r'
        )

        return text

    @staticmethod
    def validate_nombre(nombre: Any) -> tuple[bool, str]:
        """Validate person name."""
        if not nombre:
            return False, "El nombre es requerido"

        nombre_clean = InputValidator.sanitize_string(nombre, 100)

        if not InputValidator.PATTERNS['nombre'].match(nombre_clean):
            return (False, "Nombre inválido. Solo letras y espacios, "
                    "2-100 caracteres")

        return True, nombre_clean

    @staticmethod
    def validate_monto(monto: Any) -> tuple[bool, Union[Decimal, str]]:
        """Validate monetary amount."""
        if not monto:
            return False, "El monto es requerido"

        try:
            # Convert to Decimal for monetary precision
            monto_decimal = Decimal(str(monto))

            if monto_decimal <= 0:
                return False, "El monto debe ser mayor a 0"

            if monto_decimal > Decimal('999999999.99'):
                return False, "El monto es demasiado grande"

            return True, monto_decimal

        except (InvalidOperation, ValueError):
            return False, "Formato de monto inválido"

    @staticmethod
    def validate_interes(interes: Any) -> tuple[bool, Union[float, str]]:
        """Validate interest rate."""
        if interes is None or interes == "":
            return False, "La tasa de interés es requerida"

        try:
            interes_float = float(interes)

            if interes_float < 0:
                return False, "La tasa de interés no puede ser negativa"

            if interes_float > 100:
                return False, "La tasa de interés no puede superar 100%"

            return True, interes_float

        except (ValueError, TypeError):
            return False, "Formato de tasa de interés inválido"

    @staticmethod
    def validate_fecha(fecha: Any) -> tuple[bool, str]:
        """Validate ISO date format (YYYY-MM-DD)."""
        if not fecha:
            return False, "La fecha es requerida"

        fecha_str = InputValidator.sanitize_string(fecha, 10)

        if not InputValidator.PATTERNS['fecha'].match(fecha_str):
            return (False,
                    "Formato de fecha inválido (debe ser YYYY-MM-DD)")

        # Validate that it's a real date
        try:
            from datetime import datetime
            datetime.strptime(fecha_str, '%Y-%m-%d')
            return True, fecha_str
        except ValueError:
            return False, "Fecha inválida"

    @staticmethod
    def validate_username(username: Any) -> tuple[bool, str]:
        """Validate username."""
        if not username:
            return False, "El nombre de usuario es requerido"

        username_clean = InputValidator.sanitize_string(username, 30).lower()

        if not InputValidator.PATTERNS['username'].match(username_clean):
            return (False, "Usuario inválido. Solo letras, números y _, "
                    "3-30 caracteres")

        return True, username_clean

    @staticmethod
    def validate_password(password: Any) -> tuple[bool, str]:
        """Validate password."""
        if not password:
            return False, "La contraseña es requerida"

        password_str = str(password)

        if not InputValidator.PATTERNS['password'].match(password_str):
            return (False,
                    "Contraseña debe tener entre 8 y 128 caracteres")

        # Validate basic complexity
        has_alpha = any(c.isalpha() for c in password_str)
        has_digit = any(c.isdigit() for c in password_str)

        if not (has_alpha and has_digit):
            return False, "Contraseña debe contener letras y números"

        return True, password_str

    @staticmethod
    def validate_frecuencia(frecuencia: Any) -> tuple[bool, str]:
        """Validate payment frequency."""
        if not frecuencia:
            return False, "La frecuencia de pago es requerida"

        frecuencia_clean = InputValidator.sanitize_string(
            frecuencia, 20
        ).lower()

        if not InputValidator.PATTERNS['frecuencia'].match(frecuencia_clean):
            return (False, "Frecuencia inválida. Opciones: mensual, "
                    "quincenal, 20dias")

        return True, frecuencia_clean

    @staticmethod
    def validate_form_data(
        form_data: Dict[str, Any],
        rules: Dict[str, str]
    ) -> tuple[bool, Dict[str, Any], Dict[str, str]]:
        """
        Validate multiple form fields according to defined rules.

        Args:
            form_data: Form data
            rules: Validation rules {field: type}

        Returns:
            (is_valid, clean_data, errors)
        """
        clean_data = {}
        errors = {}

        for field, rule in rules.items():
            value = form_data.get(field)

            if rule == 'nombre':
                is_valid, result = InputValidator.validate_nombre(value)
            elif rule == 'monto':
                is_valid, result = InputValidator.validate_monto(value)
            elif rule == 'interes':
                is_valid, result = InputValidator.validate_interes(value)
            elif rule == 'fecha':
                is_valid, result = InputValidator.validate_fecha(value)
            elif rule == 'username':
                is_valid, result = InputValidator.validate_username(value)
            elif rule == 'password':
                is_valid, result = InputValidator.validate_password(value)
            elif rule == 'frecuencia':
                is_valid, result = InputValidator.validate_frecuencia(value)
            elif rule == 'string':
                # Generic string validation
                clean_value = InputValidator.sanitize_string(value)
                is_valid, result = True, clean_value
            else:
                # Unrecognized field - sanitize as string for security
                clean_value = InputValidator.sanitize_string(value)
                is_valid, result = True, clean_value

            if is_valid:
                clean_data[field] = result
            else:
                errors[field] = result

        is_form_valid = len(errors) == 0
        return is_form_valid, clean_data, errors


# ============================================================================
# BUSINESS ENTITY VALIDATORS
# ============================================================================

class LoanValidator:
    """Validator for loan-related operations."""

    @staticmethod
    def validate_loan_amount(amount: Any) -> ValidationResult:
        """
        Validate loan amount.

        Args:
            amount: Amount to validate (can be string, int, or float)

        Returns:
            ValidationResult with validated amount or error
        """
        try:
            # Convert to float
            if isinstance(amount, str):
                amount = amount.strip().replace(',', '').replace('$', '')

            amount_float = float(amount)

            # Check if positive
            if amount_float <= 0:
                return ValidationResult.error("El monto del préstamo debe ser mayor a cero")

            # Check reasonable limits (100 to 10,000,000)
            if amount_float < 100:
                return ValidationResult.error(
                    "El monto del préstamo debe ser al menos $100"
                )

            if amount_float > 10_000_000:
                return ValidationResult.error(
                    "El monto del préstamo no puede exceder $10,000,000"
                )

            return ValidationResult.success(amount_float)

        except (ValueError, TypeError):
            return ValidationResult.error(
                "El monto del préstamo debe ser un número válido"
            )

    @staticmethod
    def validate_interest_rate(rate: Any) -> ValidationResult:
        """
        Validate interest rate.

        Args:
            rate: Interest rate to validate (can be string, int, or float)

        Returns:
            ValidationResult with validated rate or error
        """
        try:
            # Convert to float
            if isinstance(rate, str):
                rate = rate.strip().replace('%', '')

            rate_float = float(rate)

            # Check if non-negative
            if rate_float < 0:
                return ValidationResult.error(
                    "La tasa de interés no puede ser negativa"
                )

            # Check reasonable limits (0% to 100%)
            if rate_float > 100:
                return ValidationResult.error(
                    "La tasa de interés no puede exceder 100%"
                )

            return ValidationResult.success(rate_float)

        except (ValueError, TypeError):
            return ValidationResult.error(
                "La tasa de interés debe ser un número válido"
            )

    @staticmethod
    def validate_installments(installments: Any, required: bool = False) -> ValidationResult:
        """
        Validate number of installments.

        Args:
            installments: Number of installments to validate
            required: Whether the field is required (default: False)

        Returns:
            ValidationResult with validated installments or error
        """
        try:
            # Convert to int
            if isinstance(installments, str):
                installments = installments.strip()
                if not installments:
                    if required:
                        return ValidationResult.error(
                            "El número de cuotas es requerido"
                        )
                    else:
                        # Optional field - return None for empty values
                        # (means no installments)
                        return ValidationResult.success(None)

            # Handle None or empty values
            if installments is None or installments == '':
                if required:
                    return ValidationResult.error(
                        "El número de cuotas es requerido"
                    )
                else:
                    return ValidationResult.success(None)

            installments_int = int(installments)

            # Check if positive
            if installments_int <= 0:
                return ValidationResult.error(
                    "El número de cuotas debe ser mayor a cero"
                )

            # Check reasonable limits (1 to 360 months = 30 years)
            if installments_int > 360:
                return ValidationResult.error(
                    "El número de cuotas no puede exceder 360 (30 años)"
                )

            return ValidationResult.success(installments_int)

        except (ValueError, TypeError):
            return ValidationResult.error(
                "El número de cuotas debe ser un número entero válido"
            )

    @staticmethod
    def validate_client_name(name: Any) -> ValidationResult:
        """
        Validate client name.

        Args:
            name: Client name to validate

        Returns:
            ValidationResult with validated name or error
        """
        try:
            if not name or not isinstance(name, str):
                return ValidationResult.error("El nombre del cliente es requerido")

            name = name.strip()

            if len(name) < 2:
                return ValidationResult.error(
                    "El nombre del cliente debe tener al menos 2 caracteres"
                )

            if len(name) > 200:
                return ValidationResult.error(
                    "El nombre del cliente no puede exceder 200 caracteres"
                )

            return ValidationResult.success(name)

        except Exception:
            return ValidationResult.error(
                "El nombre del cliente debe ser texto válido"
            )


class PaymentValidator:
    """Validator for payment-related operations."""

    @staticmethod
    def validate_payment_amount(amount: Any) -> ValidationResult:
        """
        Validate payment amount.

        Args:
            amount: Amount to validate (can be string, int, or float)

        Returns:
            ValidationResult with validated amount or error
        """
        try:
            # Convert to float
            if isinstance(amount, str):
                amount = amount.strip().replace(',', '').replace('$', '')

            amount_float = float(amount)

            # Check if positive
            if amount_float <= 0:
                return ValidationResult.error(
                    "El monto del abono debe ser mayor a cero"
                )

            # Check reasonable limits (minimum $1)
            if amount_float < 1:
                return ValidationResult.error(
                    "El monto del abono debe ser al menos $1"
                )

            # Check maximum (no payment should exceed 100 million)
            if amount_float > 100_000_000:
                return ValidationResult.error(
                    "El monto del abono no puede exceder $100,000,000"
                )

            return ValidationResult.success(amount_float)

        except (ValueError, TypeError):
            return ValidationResult.error(
                "El monto del abono debe ser un número válido"
            )

    @staticmethod
    def validate_payment_type(payment_type: Any) -> ValidationResult:
        """
        Validate payment type.

        Args:
            payment_type: Payment type to validate

        Returns:
            ValidationResult with validated type or error
        """
        valid_types = ['total', 'capital_interes', 'capital', 'interes']

        try:
            if not payment_type or not isinstance(payment_type, str):
                return ValidationResult.error("El tipo de abono es requerido")

            payment_type = payment_type.strip().lower()

            if payment_type not in valid_types:
                types_str = ', '.join(valid_types)
                return ValidationResult.error(
                    f"Tipo de abono inválido. Debe ser uno de: {types_str}"
                )

            return ValidationResult.success(payment_type)

        except Exception:
            return ValidationResult.error("El tipo de abono debe ser texto válido")


class DateValidator:
    """Validator for date-related operations."""

    @staticmethod
    def validate_date(date_str: Any) -> ValidationResult:
        """
        Validate date string.

        Args:
            date_str: Date string to validate (format: YYYY-MM-DD)

        Returns:
            ValidationResult with validated date or error
        """
        from datetime import datetime

        try:
            if not date_str or not isinstance(date_str, str):
                return ValidationResult.error("La fecha es requerida")

            # Try to parse the date
            parsed_date = datetime.strptime(
                date_str.strip(), '%Y-%m-%d'
            ).date()

            return ValidationResult.success(parsed_date)

        except ValueError:
            return ValidationResult.error(
                "La fecha debe tener el formato YYYY-MM-DD"
            )
        except Exception:
            return ValidationResult.error("Fecha inválida")


# ============================================================================
# DECORATOR FOR AUTOMATIC VALIDATION
# ============================================================================

def validate_form(validation_rules: Dict[str, str]):
    """
    Decorator for automatic form validation in Flask routes.

    Args:
        validation_rules: Dictionary with validation rules {field: type}

    Example:
        @validate_form({'nombre': 'nombre', 'monto': 'monto'})
        def create_loan(validated_data=None):
            # validated_data contains clean data
            pass
    """
    def decorator(func):
        from functools import wraps

        @wraps(func)
        def wrapper(*args, **kwargs):
            from flask import request, flash, redirect

            if request.method == 'POST':
                is_valid, clean_data, errors = InputValidator.validate_form_data(
                    request.form.to_dict(), validation_rules
                )

                if not is_valid:
                    for field, error in errors.items():
                        flash(f'{field}: {error}', 'danger')
                    return redirect(request.url)

                # Add clean data to function context
                kwargs['validated_data'] = clean_data

            return func(*args, **kwargs)

        return wrapper
    return decorator
