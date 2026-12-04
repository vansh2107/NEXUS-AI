"""Tests for the nexus_ai package structure and metadata."""

from pathlib import Path

import nexus_ai

SEMVER_PARTS = 3


def test_package_import() -> None:
    """Test that the package can be imported."""
    assert nexus_ai is not None


def test_version_format() -> None:
    """Test that version follows semantic versioning."""
    version = nexus_ai.__version__
    assert isinstance(version, str)
    assert len(version) > 0
    # Basic semver check: major.minor.patch
    parts = version.split(".")
    assert len(parts) == SEMVER_PARTS
    for part in parts:
        assert part.isdigit() or (
            part[0].isdigit() and any(c in part for c in "abcdefghijklmnopqrstuvwxyz-")
        )


def test_metadata_present() -> None:
    """Test that required metadata is present."""
    assert hasattr(nexus_ai, "__author__")
    assert hasattr(nexus_ai, "__email__")
    assert hasattr(nexus_ai, "__license__")
    assert len(nexus_ai.__author__) > 0
    assert len(nexus_ai.__email__) > 0
    assert len(nexus_ai.__license__) > 0


def test_py_typed_exists() -> None:
    """Test that py.typed marker file exists for PEP 561."""
    package_root = Path(nexus_ai.__file__).parent
    py_typed = package_root / "py.typed"
    assert py_typed.exists(), "py.typed marker file missing for PEP 561 compliance"
