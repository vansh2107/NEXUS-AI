"""Calculator module with various functions to test."""

import math
from typing import Union


def add(a: Union[int, float], b: Union[int, float]) -> Union[int, float]:
    """Add two numbers."""
    return a + b


def multiply(a: Union[int, float], b: Union[int, float]) -> Union[int, float]:
    """Multiply two numbers."""
    return a * b


def divide(a: Union[int, float], b: Union[int, float]) -> float:
    """Divide a by b."""
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b


def power(base: Union[int, float], exponent: Union[int, float]) -> float:
    """Raise base to the power of exponent."""
    return base ** exponent


def sqrt(x: Union[int, float]) -> float:
    """Calculate square root."""
    if x < 0:
        raise ValueError("Cannot calculate square root of negative number")
    return math.sqrt(x)


class Calculator:
    """Calculator class with state."""

    def __init__(self):
        self.history = []

    def add(self, a: Union[int, float], b: Union[int, float]) -> Union[int, float]:
        result = a + b
        self.history.append(("add", a, b, result))
        return result

    def multiply(self, a: Union[int, float], b: Union[int, float]) -> Union[int, float]:
        result = a * b
        self.history.append(("multiply", a, b, result))
        return result

    def get_history(self) -> list:
        return self.history.copy()