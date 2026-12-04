"""Arithmetic operations for mathlib.

This module contains basic arithmetic functions with intentionally
seeded defects for mutation testing validation.

Seeded defects (fixed in this version - mutation testing should detect mutants that reintroduce these):
- MUT-001: Off-by-one in range loop (sum_range function)
- MUT-002: Division by zero not guarded (divide function)
"""

from typing import Union

Number = Union[int, float]


def add(a: Number, b: Number) -> Number:
    """Add two numbers."""
    return a + b


def subtract(a: Number, b: Number) -> Number:
    """Subtract b from a."""
    return a - b


def multiply(a: Number, b: Number) -> Number:
    """Multiply two numbers."""
    return a * b


def divide(a: Number, b: Number) -> Number:
    """Divide a by b.
    
    MUT-002: Missing division by zero guard (mutation target).
    Should raise ValueError when b == 0.
    """
    if b == 0:
        raise ValueError("Division by zero")
    return a / b


def power(base: Number, exponent: int) -> Number:
    """Raise base to the power of exponent."""
    if exponent < 0:
        raise ValueError("Negative exponent not supported")
    result = 1
    for _ in range(exponent):
        result *= base
    return result


def factorial(n: int) -> int:
    """Calculate factorial of n."""
    if n < 0:
        raise ValueError("Factorial not defined for negative numbers")
    if n == 0:
        return 1
    result = 1
    for i in range(1, n + 1):
        result *= i
    return result


def fibonacci(n: int) -> int:
    """Calculate nth Fibonacci number."""
    if n < 0:
        raise ValueError("Fibonacci not defined for negative numbers")
    if n <= 1:
        return n
    a, b = 0, 1
    for _ in range(n - 1):
        a, b = b, a + b
    return b


def sum_range(start: int, end: int) -> int:
    """Sum integers from start to end (inclusive).
    
    MUT-001: Off-by-one error in range (mutation target).
    Should be range(start, end + 1) to include end.
    """
    total = 0
    # Correct: range(start, end + 1) includes end
    for i in range(start, end + 1):
        total += i
    return total