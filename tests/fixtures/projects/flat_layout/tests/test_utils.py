"""Tests for flatpkg utilities."""

import pytest

from flatpkg.utils import greet, factorial


def test_greet():
    assert greet("World") == "Hello, World!"
    assert greet("Alice") == "Hello, Alice!"


def test_factorial():
    assert factorial(0) == 1
    assert factorial(1) == 1
    assert factorial(5) == 120


def test_factorial_negative():
    with pytest.raises(ValueError, match="not defined for negative"):
        factorial(-1)