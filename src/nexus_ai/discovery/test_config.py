"""Test framework detection for NEXUS-AI."""

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TestFramework:
    """Detected test framework information."""

    name: str
    version: str | None = None
    config_file: Path | None = None
    test_command: str = "python -m pytest"


def detect_test_framework(project_root: Path, test_dirs: list[Path]) -> TestFramework:
    """Detect the test framework used in a project."""
    # Check for pytest configuration
    pytest_configs = [
        "pytest.ini",
        "pyproject.toml",
        "setup.cfg",
        "tox.ini",
    ]

    for config_name in pytest_configs:
        config_path = project_root / config_name
        if config_path.exists():
            try:
                content = config_path.read_text(encoding="utf-8")
                if "pytest" in content or "[tool.pytest" in content:
                    return TestFramework(
                        name="pytest",
                        config_file=config_path,
                        test_command="python -m pytest",
                    )
            except Exception:
                pass

    # Check for pytest in test directories
    for test_dir in test_dirs:
        if test_dir.exists():
            # Look for test files that suggest pytest
            for test_file in test_dir.rglob("test_*.py"):
                try:
                    content = test_file.read_text(encoding="utf-8")
                    if "import pytest" in content or "pytest." in content:
                        return TestFramework(
                            name="pytest",
                            test_command="python -m pytest",
                        )
                except Exception:
                    pass
            for test_file in test_dir.rglob("*_test.py"):
                try:
                    content = test_file.read_text(encoding="utf-8")
                    if "import pytest" in content or "pytest." in content:
                        return TestFramework(
                            name="pytest",
                            test_command="python -m pytest",
                        )
                except Exception:
                    pass

    # Check for unittest (stdlib)
    for test_dir in test_dirs:
        if test_dir.exists():
            for test_file in test_dir.rglob("test_*.py"):
                try:
                    content = test_file.read_text(encoding="utf-8")
                    if "import unittest" in content or "unittest." in content:
                        return TestFramework(
                            name="unittest",
                            test_command="python -m unittest discover",
                        )
                except Exception:
                    pass

    # Check pyproject.toml for test configuration
    pyproject = project_root / "pyproject.toml"
    if pyproject.exists():
        try:
            import tomllib

            with pyproject.open("rb") as f:
                data = tomllib.load(f)

            # Check for pytest in dependencies
            deps = data.get("project", {}).get("dependencies", [])
            for dep in deps:
                if "pytest" in dep.lower():
                    return TestFramework(
                        name="pytest",
                        config_file=pyproject,
                        test_command="python -m pytest",
                    )

            # Check optional dependencies
            optional = data.get("project", {}).get("optional-dependencies", {})
            for deps_list in optional.values():
                for dep in deps_list:
                    if "pytest" in dep.lower():
                        return TestFramework(
                            name="pytest",
                            config_file=pyproject,
                            test_command="python -m pytest",
                        )

            # Check tool.pytest
            if "tool" in data and "pytest" in data["tool"]:
                return TestFramework(
                    name="pytest",
                    config_file=pyproject,
                    test_command="python -m pytest",
                )
        except Exception:
            pass

    # Default to pytest (most common)
    return TestFramework(
        name="pytest",
        test_command="python -m pytest",
    )


def get_pytest_version(executable: str = "python") -> str | None:
    """Get pytest version if available."""
    try:
        import subprocess

        result = subprocess.run(
            [executable, "-m", "pytest", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if result.returncode == 0:
            # The version line looks like: pytest 7.4.0
            match = re.search(r"pytest\s+(\S+)", result.stdout)
            if match:
                return match.group(1)
    except Exception:
        pass
    return None
