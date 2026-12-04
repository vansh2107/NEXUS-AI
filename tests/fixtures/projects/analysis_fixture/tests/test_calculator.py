"""Tests for calculator module using pytest."""

import pytest
from mypkg.calculator import add, multiply, divide, power, sqrt, Calculator


class TestCalculatorFunctions:
    """Test calculator functions."""

    def test_add_positive(self):
        assert add(2, 3) == 5

    def test_add_negative(self):
        assert add(-1, 1) == 0

    def test_add_floats(self):
        assert add(1.5, 2.5) == 4.0

    def test_multiply(self):
        assert multiply(3, 4) == 12

    def test_multiply_by_zero(self):
        assert multiply(5, 0) == 0

    def test_divide(self):
        assert divide(10, 2) == 5.0

    def test_divide_floats(self):
        assert divide(7, 2) == 3.5

    def test_divide_by_zero(self):
        with pytest.raises(ValueError, match="Cannot divide by zero"):
            divide(1, 0)

    def test_power(self):
        assert power(2, 3) == 8

    def test_power_fractional(self):
        assert power(4, 0.5) == 2.0

    def test_sqrt(self):
        assert sqrt(16) == 4.0

    def test_sqrt_negative(self):
        with pytest.raises(ValueError, match="negative"):
            sqrt(-1)


class TestCalculatorClass:
    """Test Calculator class."""

    def test_add_history(self):
        calc = Calculator()
        result = calc.add(2, 3)
        assert result == 5
        history = calc.get_history()
        assert len(history) == 1
        assert history[0] == ("add", 2, 3, 5)

    def test_multiply_history(self):
        calc = Calculator()
        result = calc.multiply(3, 4)
        assert result == 12
        history = calc.get_history()
        assert len(history) == 1


@pytest.fixture
def calculator():
    """Fixture providing a fresh Calculator instance."""
    return Calculator()


def test_fixture_usage(calculator):
    """Test using a fixture."""
    result = calculator.add(10, 20)
    assert result == 30


@pytest.mark.parametrize("a,b,expected", [
    (1, 2, 3),
    (0, 0, 0),
    (-1, 1, 0),
    (1.5, 2.5, 4.0),
])
def test_add_parametrized(a, b, expected):
    """Parametrized test for add."""
    assert add(a, b) == expected


@pytest.mark.parametrize("base,exp,expected", [
    (2, 3, 8),
    (5, 0, 1),
    (4, 0.5, 2.0),
])
def test_power_parametrized(base, exp, expected):
    """Parametrized test for power."""
    assert power(base, exp) == expected


def test_no_assertion_example():
    """Test with no explicit assertion (just setup)."""
    calc = Calculator()
    calc.add(1, 2)
    # No assertion - this should be flagged


def test_boolean_assertion():
    """Test with only boolean assertion."""
    calc = Calculator()
    result = calc.add(1, 2)
    assert result  # Weak assertion - just truthiness


def test_multiple_assertions():
    """Test with multiple independent assertions."""
    calc = Calculator()
    r1 = calc.add(1, 2)
    r2 = calc.multiply(3, 4)
    r3 = calc.add(5, 6)
    assert r1 == 3
    assert r2 == 12
    assert r3 == 11
    assert len(calc.get_history()) == 3