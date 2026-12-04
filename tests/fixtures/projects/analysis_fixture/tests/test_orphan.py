"""Tests for non-existent module."""

import pytest


def test_nonexistent_module():
    """Test that imports a non-existent module."""
    # This test doesn't relate to any source module
    assert True


def test_another_orphan():
    """Another orphan test."""
    assert 1 + 1 == 2