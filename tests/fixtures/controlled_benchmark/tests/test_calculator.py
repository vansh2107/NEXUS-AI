"""Tests for calculator module - controlled mutation benchmark."""

import pytest
from calculator import (
    add, subtract, multiply, divide,
    is_positive, is_negative, is_equal,
    both_positive, either_positive, is_true,
    get_default_value, get_threshold,
    check_boundary, conditional_return, conditional_branch
)


class TestArithmetic:
    """Test arithmetic operations - should catch AOR mutations."""
    
    def test_add(self):
        assert add(2, 3) == 5
        assert add(-1, 1) == 0
        assert add(0, 0) == 0
        assert add(1.5, 2.5) == 4.0
    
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
        with pytest.raises(ValueError, match="Division by zero"):
            divide(5, 0)


class TestComparisons:
    """Test comparison operations - should catch ROR mutations."""
    
    def test_is_positive(self):
        assert is_positive(1) is True
        assert is_positive(0) is False
        assert is_positive(-1) is False
        assert is_positive(0.5) is True
    
    def test_is_negative(self):
        assert is_negative(-1) is True
        assert is_negative(0) is False
        assert is_negative(1) is False
        assert is_negative(-0.5) is True
    
    def test_is_equal(self):
        assert is_equal(5, 5) is True
        assert is_equal(5, 3) is False
        assert is_equal(0, 0) is True
        assert is_equal(-2, -2) is True


class TestBooleanLogic:
    """Test boolean logic - should catch LCR/BOR mutations."""
    
    def test_both_positive(self):
        assert both_positive(1, 2) is True
        assert both_positive(1, -1) is False
        assert both_positive(-1, 1) is False
        assert both_positive(-1, -1) is False
        assert both_positive(0, 1) is False
    
    def test_either_positive(self):
        assert either_positive(1, 2) is True
        assert either_positive(1, -1) is True
        assert either_positive(-1, 1) is True
        assert either_positive(-1, -1) is False
        assert either_positive(0, 0) is False
    
    def test_is_true(self):
        assert is_true(True) is True
        assert is_true(False) is False


class TestConstants:
    """Test constant values - should catch COR mutations."""
    
    def test_get_default_value(self):
        assert get_default_value() == 42
    
    def test_get_threshold(self):
        assert get_threshold() == 1.5


class TestBoundaries:
    """Test boundary conditions - should catch BND mutations."""
    
    def test_check_boundary(self):
        assert check_boundary(10) is True
        assert check_boundary(11) is False
        assert check_boundary(9) is True
        assert check_boundary(0) is True
        assert check_boundary(-1) is True


class TestConditionals:
    """Test conditional branches - should catch CBR mutations."""
    
    def test_conditional_return(self):
        assert conditional_return(5) == 5
        assert conditional_return(-5) == 5
        assert conditional_return(0) == 0
    
    def test_conditional_branch(self):
        assert conditional_branch(5) == "non-negative"
        assert conditional_branch(0) == "non-negative"
        assert conditional_branch(-5) == "negative"