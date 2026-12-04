"""Tests for failpkg math (intentionally failing)."""

import pytest

from failpkg.math import broken_add


def test_broken_add():
    # This test will fail because broken_add subtracts instead of adds
    assert broken_add(2, 3) == 5  # Expected 5, but broken_add returns -1


def test_broken_add_negative():
    assert broken_add(-1, 1) == 0  # Expected 0, but broken_add returns -2


def test_broken_add_zero():
    assert broken_add(0, 0) == 0  # This one passes