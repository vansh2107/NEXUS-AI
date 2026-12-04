"""Tests for utils module."""

import pytest
from mypkg.utils import format_result, validate_positive


def test_format_result_int():
    assert format_result(42) == "42"


def test_format_result_float():
    assert format_result(3.14159, precision=2) == "3.14"


def test_format_result_float_precision():
    assert format_result(2.5, precision=3) == "2.500"


def test_validate_positive():
    assert validate_positive(5) is True


def test_validate_positive_zero():
    with pytest.raises(ValueError, match="positive"):
        validate_positive(0)


def test_validate_positive_negative():
    with pytest.raises(ValueError, match="positive"):
        validate_positive(-1)