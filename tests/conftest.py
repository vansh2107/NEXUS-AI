"""Pytest configuration and fixtures for NEXUS-AI tests."""

import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def project_root() -> Path:
    """Return the project root directory."""
    return Path(__file__).parent.parent


@pytest.fixture(scope="session")
def src_root(project_root: Path) -> Path:
    """Return the src directory."""
    return project_root / "src"


@pytest.fixture(autouse=True)
def ensure_src_on_path(src_root: Path) -> None:
    """Ensure src directory is on sys.path for imports."""
    src_str = str(src_root)
    if src_str not in sys.path:
        sys.path.insert(0, src_str)
    yield
    if src_str in sys.path:
        sys.path.remove(src_str)


@pytest.fixture
def sample_python_project(tmp_path: Path) -> Path:
    """Create a minimal Python project structure for testing."""
    project = tmp_path / "sample_project"
    project.mkdir()

    # Create a simple source module
    src = project / "src"
    src.mkdir()
    (src / "calculator.py").write_text(
        '"""Simple calculator module."""\n\n'
        "def add(a: int, b: int) -> int:\n"
        '    """Add two integers."""\n'
        "    return a + b\n\n"
        "def divide(a: int, b: int) -> float:\n"
        '    """Divide a by b."""\n'
        "    if b == 0:\n"
        '        raise ValueError("Cannot divide by zero")\n'
        "    return a / b\n"
    )

    # Create tests
    tests = project / "tests"
    tests.mkdir()
    (tests / "test_calculator.py").write_text(
        '"""Tests for calculator module."""\n\n'
        "import pytest\n\n"
        "from src.calculator import add, divide\n\n"
        "def test_add():\n"
        "    assert add(2, 3) == 5\n"
        "    assert add(-1, 1) == 0\n"
        "    assert add(0, 0) == 0\n\n"
        "def test_divide():\n"
        "    assert divide(6, 2) == 3.0\n"
        "    assert divide(5, 2) == 2.5\n\n"
        "def test_divide_by_zero():\n"
        '    with pytest.raises(ValueError, match="Cannot divide by zero"):\n'
        "        divide(1, 0)\n"
    )

    # Create pyproject.toml for the sample project
    (project / "pyproject.toml").write_text(
        "[build-system]\n"
        'requires = ["setuptools>=68.0", "wheel"]\n'
        'build-backend = "setuptools.build_meta"\n\n'
        "[project]\n"
        'name = "sample-project"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.12"\n'
        "dependencies = []\n\n"
        "[tool.setuptools.packages.find]\n"
        'where = ["src"]\n'
    )

    return project


@pytest.fixture
def temp_workspace(tmp_path: Path) -> Path:
    """Create a temporary workspace directory."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    return workspace
