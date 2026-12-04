"""Tests for arithmetic module."""

import pytest
from mathlib.arithmetic import (
    add,
    subtract,
    multiply,
    divide,
    power,
    factorial,
    fibonacci,
    sum_range,
)


class TestArithmetic:
    """Test basic arithmetic operations."""

    def test_add_positive(self):
        assert add(2, 3) == 5
        assert add(-1, 1) == 0
        assert add(0, 0) == 0

    def test_add_floats(self):
        assert add(1.5, 2.5) == 4.0
        assert abs(add(0.1, 0.2) - 0.3) < 1e-10

    def test_subtract(self):
        assert subtract(5, 3) == 2
        assert subtract(0, 5) == -5
        assert subtract(-2, -3) == 1

    def test_multiply(self):
        assert multiply(3, 4) == 12
        assert multiply(-2, 3) == -6
        assert multiply(0, 100) == 0

    def test_divide(self):
        assert divide(10, 2) == 5
        assert divide(7, 2) == 3.5
        assert divide(-6, 2) == -3

    def test_divide_by_zero(self):
        """Test that division by zero raises ValueError.
        
        This test should catch MUT-002 (missing division by zero guard).
        """
        with pytest.raises(ValueError, match="Division by zero"):
            divide(5, 0)

    def test_power(self):
        assert power(2, 3) == 8
        assert power(5, 0) == 1
        assert power(2, 1) == 2

    def test_power_negative_exponent(self):
        with pytest.raises(ValueError, match="Negative exponent"):
            power(2, -1)

    def test_factorial(self):
        assert factorial(0) == 1
        assert factorial(1) == 1
        assert factorial(5) == 120
        assert factorial(10) == 3628800

    def test_factorial_negative(self):
        with pytest.raises(ValueError, match="negative"):
            factorial(-1)

    def test_fibonacci(self):
        assert fibonacci(0) == 0
        assert fibonacci(1) == 1
        assert fibonacci(2) == 1
        assert fibonacci(3) == 2
        assert fibonacci(5) == 5
        assert fibonacci(10) == 55

    def test_fibonacci_negative(self):
        with pytest.raises(ValueError, match="negative"):
            fibonacci(-1)

    def test_sum_range(self):
        """Test sum_range function.
        
        This test should catch MUT-001 (off-by-one error).
        sum_range(1, 5) should return 1+2+3+4+5 = 15, not 10.
        """
        assert sum_range(1, 5) == 15  # 1+2+3+4+5
        assert sum_range(1, 1) == 1
        assert sum_range(0, 3) == 6  # 0+1+2+3
        assert sum_range(-2, 2) == 0  # -2 + -1 + 0 + 1 + 2 = 0

    @pytest.mark.parametrize("start,end,expected", [
        (1, 1, 1),
        (1, 2, 3),
        (1, 3, 6),
        (1, 10, 55),
        (5, 5, 5),
    ])
    def test_sum_range_parametrized(self, start, end, expected):
        assert sum_range(start, end) == expected