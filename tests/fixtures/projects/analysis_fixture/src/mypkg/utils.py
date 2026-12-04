"""Utility functions."""

from typing import Any, Union


def format_result(value: Any, precision: int = 2) -> str:
    """Format a result value."""
    if isinstance(value, float):
        return f"{value:.{precision}f}"
    return str(value)


def validate_positive(value: Union[int, float]) -> bool:
    """Validate that value is positive."""
    if value <= 0:
        raise ValueError("Value must be positive")
    return True