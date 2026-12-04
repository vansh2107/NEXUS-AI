"""Tests with syntax error."""

import pytest
from mypkg.calculator import add

def test_syntax_error(
    # Missing closing parenthesis and colon
    assert add(1, 2) == 3