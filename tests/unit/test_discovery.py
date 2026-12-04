"""Tests for discovery module with fixture projects."""

import tempfile
from pathlib import Path

import pytest

from nexus_ai.config.loader import Config
from nexus_ai.discovery.project import discover_project
from nexus_ai.discovery.python_env import PythonEnvironment
from nexus_ai.discovery.test_config import detect_test_framework

FIXTURES_ROOT = Path(__file__).parent.parent / "fixtures" / "projects"


class TestDiscoveryFixtures:
    """Test discovery on various fixture projects."""

    def test_src_layout_discovery(self) -> None:
        """Test discovery of standard src-layout project."""
        project_path = FIXTURES_ROOT / "src_layout"
        assert project_path.exists()

        config = Config()
        discovery = discover_project(project_path, config)

        assert discovery.project_type == "src_layout"
        assert len(discovery.source_dirs) == 1
        assert "src" in str(discovery.source_dirs[0])
        assert len(discovery.test_dirs) == 1
        assert "tests" in str(discovery.test_dirs[0])
        assert discovery.has_tests is True
        assert discovery.python_file_count > 0
        assert discovery.config_files["pyproject.toml"] is not None

    def test_flat_layout_discovery(self) -> None:
        """Test discovery of flat-layout project."""
        project_path = FIXTURES_ROOT / "flat_layout"
        assert project_path.exists()

        config = Config()
        discovery = discover_project(project_path, config)

        assert discovery.project_type == "flat_layout"
        assert len(discovery.source_dirs) >= 1
        assert "flatpkg" in str(discovery.source_dirs[0])
        assert len(discovery.test_dirs) == 1
        assert "tests" in str(discovery.test_dirs[0])
        assert discovery.has_tests is True
        assert discovery.python_file_count > 0

    def test_flat_layout_does_not_treat_the_test_directory_as_source(self) -> None:
        """The test directory holds Python files but is not a package.

        The flat-layout scan looks for Python packages at the project
        root, and a ``tests`` directory qualifies by that test. It must
        be excluded, or the test suite's own files are mutated.
        """
        project_path = FIXTURES_ROOT / "flat_layout"

        discovery = discover_project(project_path, Config())

        # The names are compared, not the full paths: the fixture itself
        # lives under a directory called "tests".
        assert all(d.name != "tests" for d in discovery.source_dirs)
        assert all(d.name != "test" for d in discovery.source_dirs)
        assert [d.name for d in discovery.source_dirs] == ["flatpkg"]

    def test_flat_layout_source_dirs_are_deterministic(self) -> None:
        """Discovery must not depend on the order the filesystem lists."""
        project_path = FIXTURES_ROOT / "flat_layout"

        discovery = discover_project(project_path, Config())

        assert discovery.source_dirs == sorted(discovery.source_dirs)

    def test_no_tests_discovery(self) -> None:
        """Test discovery of project with no tests."""
        project_path = FIXTURES_ROOT / "no_tests"
        assert project_path.exists()

        config = Config()
        discovery = discover_project(project_path, config)

        assert discovery.project_type == "src_layout"
        assert len(discovery.source_dirs) == 1
        assert discovery.test_dirs == []
        assert discovery.has_tests is False
        assert any("No test directories found" in w for w in discovery.warnings)

    def test_failing_tests_discovery(self) -> None:
        """Test discovery of project with failing tests."""
        project_path = FIXTURES_ROOT / "failing_tests"
        assert project_path.exists()

        config = Config()
        discovery = discover_project(project_path, config)

        assert discovery.project_type == "src_layout"
        assert len(discovery.source_dirs) == 1
        assert len(discovery.test_dirs) == 1
        assert discovery.has_tests is True
        assert discovery.python_file_count > 0

    def test_malformed_config_discovery(self) -> None:
        """Test discovery handles malformed config gracefully."""
        project_path = FIXTURES_ROOT / "malformed"
        assert project_path.exists()

        config = Config()
        # Should not raise exception despite malformed pyproject.toml
        discovery = discover_project(project_path, config)

        assert discovery.project_type == "src_layout"
        assert len(discovery.source_dirs) == 1
        # Config file exists but is malformed - should be handled gracefully
        assert discovery.config_files["pyproject.toml"] is not None


class TestPythonEnvironment:
    """Test Python environment detection."""

    def test_detect_current_env(self) -> None:
        """Test detection of current Python environment."""
        env = PythonEnvironment.detect()

        assert env.version is not None
        assert "." in env.version
        assert env.executable is not None
        assert env.implementation.lower() == "cpython"

    def test_version_compatibility(self) -> None:
        """Test version compatibility check."""
        env = PythonEnvironment.detect()
        env.required_version = ">=3.12"
        assert env.is_version_compatible() is True


class TestTestFrameworkDetection:
    """Test test framework detection."""

    def test_detect_pytest_in_src_layout(self) -> None:
        """Test pytest detection in src-layout project."""
        project_path = FIXTURES_ROOT / "src_layout"
        test_dirs = [project_path / "tests"]

        framework = detect_test_framework(project_path, test_dirs)

        assert framework.name == "pytest"
        assert framework.test_command == "python -m pytest"

    def test_detect_pytest_in_flat_layout(self) -> None:
        """Test pytest detection in flat-layout project."""
        project_path = FIXTURES_ROOT / "flat_layout"
        test_dirs = [project_path / "tests"]

        framework = detect_test_framework(project_path, test_dirs)

        assert framework.name == "pytest"

    def test_no_tests_returns_pytest_default(self) -> None:
        """Test default pytest when no tests found."""
        project_path = FIXTURES_ROOT / "no_tests"
        test_dirs = []

        framework = detect_test_framework(project_path, test_dirs)

        # Should default to pytest
        assert framework.name == "pytest"


class TestDiscoveryDeterminism:
    """Test that discovery produces deterministic results."""

    def test_discovery_deterministic(self) -> None:
        """Running discovery twice should produce same results."""
        project_path = FIXTURES_ROOT / "src_layout"
        config = Config()

        discovery1 = discover_project(project_path, config)
        discovery2 = discover_project(project_path, config)

        assert discovery1.project_type == discovery2.project_type
        assert discovery1.source_dirs == discovery2.source_dirs
        assert discovery1.test_dirs == discovery2.test_dirs
        assert discovery1.python_file_count == discovery2.python_file_count
        assert discovery1.has_tests == discovery2.has_tests


class TestExclusionRules:
    """Test that exclusion rules work correctly."""

    def test_excludes_venv(self) -> None:
        """Test that virtual environments are excluded."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)

            # Create a fake venv with Python files
            venv = tmp_path / ".venv" / "lib" / "site-packages" / "fake_pkg"
            venv.mkdir(parents=True)
            (venv / "module.py").write_text("# fake module\n")

            # Create actual project
            src = tmp_path / "src" / "real_pkg"
            src.mkdir(parents=True)
            (src / "module.py").write_text("# real module\n")

            # Create minimal pyproject.toml
            (tmp_path / "pyproject.toml").write_text("""
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.build_meta"

[project]
name = "test"
version = "1.0.0"
requires-python = ">=3.12"
""")

            config = Config()
            discovery = discover_project(tmp_path, config)

            # Should count only real_pkg files, not venv
            assert discovery.python_file_count == 1


class TestNestedDirectoryHandling:
    """Test handling of nested directory structures."""

    def test_nested_source_dirs(self) -> None:
        """Test discovery with nested source directories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)

            # Create nested structure
            src = tmp_path / "src" / "pkg" / "subpkg"
            src.mkdir(parents=True)
            (src / "module.py").write_text("# nested module\n")
            (tmp_path / "src" / "pkg" / "__init__.py").write_text("")
            (tmp_path / "src" / "pkg" / "subpkg" / "__init__.py").write_text("")

            (tmp_path / "pyproject.toml").write_text("""
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.build_meta"

[project]
name = "test"
version = "1.0.0"
requires-python = ">=3.12"
""")

            config = Config()
            discovery = discover_project(tmp_path, config)

            assert discovery.project_type == "src_layout"
            assert discovery.python_file_count >= 1


class TestConfigurationValidation:
    """Test configuration loading and validation."""

    def test_default_config(self) -> None:
        """Test default configuration loads correctly."""
        config = Config()

        assert config.schema_version == "1.0.0"
        assert config.project.python_version == "3.12"
        assert config.test_execution.timeout_seconds == 300
        assert config.execution_approval.require_explicit_approval is True

    def test_config_from_file(self) -> None:
        """Test loading configuration from file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "config.json"
            config_path.write_text("""
{
    "schema_version": "1.0.0",
    "project": {
        "path": ".",
        "python_version": "3.13",
        "source_directories": ["src"],
        "test_directories": ["tests"],
        "exclude_patterns": ["**/__pycache__/**"]
    },
    "test_execution": {
        "command": "pytest",
        "timeout_seconds": 600,
        "max_output_bytes": 2097152,
        "capture_coverage": true,
        "working_directory": ".",
        "environment_variables": {}
    },
    "verification": {
        "property_based": {"enabled": false},
        "metamorphic": {"enabled": false},
        "mutation": {"enabled": false},
        "static_analysis": {"enabled": false}
    },
    "resource_limits": {
        "max_total_duration_seconds": 3600,
        "max_memory_mb": 4096,
        "max_cpu_percent": 90,
        "temp_directory": "/tmp"
    },
    "output": {
        "report_formats": ["json", "markdown"],
        "report_directory": "./reports",
        "include_artifacts": true,
        "log_level": "DEBUG"
    },
    "execution_approval": {
        "require_explicit_approval": true,
        "approval_timeout_seconds": 120,
        "allow_unattended": false
    }
}
""")

            config = Config.from_file(config_path)

            assert config.project.python_version == "3.13"
            assert config.test_execution.timeout_seconds == 600
            assert config.output.log_level == "DEBUG"

    def test_invalid_config_raises(self) -> None:
        """Test that invalid configuration raises error."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "config.json"
            config_path.write_text("""
{
    "schema_version": "1.0.0",
    "project": {
        "path": ".",
        "python_version": "3.12",
        "source_directories": [],
        "test_directories": ["tests"],
        "exclude_patterns": []
    }
}
""")

            with pytest.raises((ValueError, Exception), match="source_directories"):
                Config.from_file(config_path)
