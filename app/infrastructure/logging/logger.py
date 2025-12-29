"""
Stub logger module for the application.
Provides basic logging functionality as a replacement for the missing logger module.
"""

import logging
import time
from functools import wraps
from typing import Any, Callable

# Configure basic logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(levelname)s] %(message)s'
)

class Logger:
    """Simple logger class to replace the missing logger module."""

    def __init__(self):
        self._logger = logging.getLogger('app')

    def info(self, message: str, *args, **kwargs):
        """Log info message."""
        self._logger.info(message, *args, **kwargs)

    def warning(self, message: str, *args, **kwargs):
        """Log warning message."""
        self._logger.warning(message, *args, **kwargs)

    def error(self, message: str, *args, **kwargs):
        """Log error message."""
        self._logger.error(message, *args, **kwargs)

    def critical(self, message: str, *args, **kwargs):
        """Log critical message."""
        self._logger.critical(message, *args, **kwargs)

    def debug(self, message: str, *args, **kwargs):
        """Log debug message."""
        self._logger.debug(message, *args, **kwargs)

    def log_security_event(self, event: str, **kwargs):
        """Log a security event."""
        self._logger.warning(f"[SECURITY] {event}: {kwargs}")

    def log_audit(self, action: str, **kwargs):
        """Log an audit event."""
        self._logger.info(f"[AUDIT] {action}: {kwargs}")

    def log_business_event(self, event: str, entity_type: str = None, **kwargs):
        """
        Log a business event.

        Args:
            event: Event name/type
            entity_type: Type of entity (loan, payment, client, etc.)
            **kwargs: Additional event data
        """
        entity_info = f" [{entity_type}]" if entity_type else ""
        self._logger.info(f"[BUSINESS{entity_info}] {event}: {kwargs}")


# Global logger instance
logger = Logger()


def log_execution_time(func: Callable) -> Callable:
    """Decorator to log execution time of a function."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start
        logger.debug(f"{func.__name__} executed in {elapsed:.3f}s")
        return result
    return wrapper


def log_errors(func: Callable) -> Callable:
    """Decorator to log errors in a function."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            logger.error(f"Error in {func.__name__}: {str(e)}")
            raise
    return wrapper
