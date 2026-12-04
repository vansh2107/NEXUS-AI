"""Calculator module for controlled mutation benchmark.

This module contains 15 carefully designed seeded mutations across categories:
- Arithmetic operators (AOR): 4 mutations
- Comparison operators (ROR): 3 mutations
- Boolean conditions (LCR/BOR): 3 mutations
- Return values (COI): 2 mutations
- Conditional branches (ROR): 2 mutations
- Boundary conditions (COI): 1 mutation
"""

from typing import Union

Number = Union[int, float]


def add(a: Number, b: Number) -> Number:
    """Add two numbers. MUT-AOR-001: + -> -"""
    return a + b  # MUT-AOR-001


def subtract(a: Number, b: Number) -> Number:
    """Subtract b from a. MUT-AOR-002: - -> *"""
    return a - b  # MUT-AOR-002


def multiply(a: Number, b: Number) -> Number:
    """Multiply two numbers. MUT-AOR-003: * -> /"""
    return a * b  # MUT-AOR-003


def divide(a: Number, b: Number) -> Number:
    """Divide a by b. MUT-AOR-004: / -> //"""
    if b == 0:
        raise ValueError("Division by zero")
    return a / b  # MUT-AOR-004


def is_positive(x: Number) -> bool:
    """Check if x is positive. MUT-ROR-001: > -> <="""
    return x > 0  # MUT-ROR-001


def is_negative(x: Number) -> Number:
    """Check if x is negative. MUT-ROR-002: < -> >="""
    return x < 0  # MUT-ROR-002


def is_equal(a: Number, b: Number) -> bool:
    """Check if a equals b. MUT-ROR-003: == -> !="""
    return a == b  # MUT-ROR-003


def both_positive(a: Number, b: Number) -> bool:
    """Check if both are positive. MUT-LCR-001: and -> or"""
    return a > 0 and b > 0  # MUT-LCR-001


def either_positive(a: Number, b: Number) -> bool:
    """Check if either is positive. MUT-LCR-002: or -> and"""
    return a > 0 or b > 0  # MUT-LCR-002


def is_true(flag: bool) -> bool:
    """Return flag. MUT-BOR-001: True -> False"""
    return flag is True  # MUT-BOR-001


def get_default_value() -> int:
    """Return default value. MUT-COR-001: 42 -> 0"""
    return 42  # MUT-COR-001


def get_threshold() -> float:
    """Return threshold. MUT-COR-002: 1.5 -> 0.0"""
    return 1.5  # MUT-COR-002


def check_boundary(x: int) -> bool:
    """Check boundary. MUT-BND-001: 10 -> 11"""
    return x <= 10  # MUT-BND-001


def conditional_return(x: Number) -> Number:
    """Conditional return. MUT-CBR-001: if x > 0 -> if x < 0"""
    if x > 0:  # MUT-CBR-001
        return x
    return -x


def conditional_branch(x: Number) -> str:
    """Conditional branch. MUT-CBR-002: if x >= 0 -> if x <= 0"""
    if x >= 0:  # MUT-CBR-002
        return "non-negative"
    return "negative"