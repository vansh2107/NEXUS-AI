"""Flat layout package."""

def greet(name: str) -> str:
    """Return a greeting."""
    return f"Hello, {name}!"


def factorial(n: int) -> int:
    """Compute factorial."""
    if n < 0:
        raise ValueError("Factorial not defined for negative numbers")
    if n == 0:
        return 1
    return n * factorial(n - 1)