"""Project discovery for NEXUS-AI."""

import hashlib
import re
from pathlib import Path
from typing import Any

from nexus_ai.analysis.path_patterns import DEFAULT_EXCLUDE_PATTERNS, matches_any_pattern
from nexus_ai.config.loader import Config
from nexus_ai.discovery.python_env import PythonEnvironment
from nexus_ai.discovery.test_config import TestFramework, detect_test_framework


class ProjectType:
    """Project layout types."""

    SRC_LAYOUT = "src_layout"
    FLAT_LAYOUT = "flat_layout"
    UNKNOWN = "unknown"


class DiscoveryResult:
    """Result of project discovery."""

    def __init__(
        self,
        project_root: Path,
        project_type: str,
        python_env: PythonEnvironment,
        test_framework: TestFramework,
        source_dirs: list[Path],
        test_dirs: list[Path],
        config_files: dict[str, Path | None],
        python_file_count: int,
        has_tests: bool,
        warnings: list[str],
    ):
        self.project_root = project_root
        self.project_type = project_type
        self.python_env = python_env
        self.test_framework = test_framework
        self.source_dirs = source_dirs
        self.test_dirs = test_dirs
        self.config_files = config_files
        self.python_file_count = python_file_count
        self.has_tests = has_tests
        self.warnings = warnings

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "project_root": str(self.project_root),
            "project_type": self.project_type,
            "python_version": self.python_env.version,
            "python_executable": self.python_env.executable,
            "test_framework": self.test_framework.name,
            "test_framework_version": self.test_framework.version,
            "source_directories": [str(d) for d in self.source_dirs],
            "test_directories": [str(d) for d in self.test_dirs],
            "config_files": {k: str(v) if v else None for k, v in self.config_files.items()},
            "python_file_count": self.python_file_count,
            "has_tests": self.has_tests,
            "warnings": self.warnings,
        }

    def project_path_hash(self) -> str:
        """Compute SHA256 hash of project path."""
        return hashlib.sha256(str(self.project_root).encode("utf-8")).hexdigest()


# Exclusion patterns for directory traversal.
#
# The canonical definition lives in ``analysis.path_patterns`` so that the
# analysis and discovery packages can share it without an import cycle. It
# is re-exported here because ``discovery.project.DEFAULT_EXCLUDE_PATTERNS``
# is part of this module's public surface.
__all__ = ["DEFAULT_EXCLUDE_PATTERNS", "DiscoveryResult", "ProjectType", "discover_project"]


def _should_exclude(path: Path, exclude_patterns: list[str]) -> bool:
    """Check if a path should be excluded based on patterns."""
    return matches_any_pattern(path, exclude_patterns)


def _count_python_files(
    root: Path,
    exclude_patterns: list[str],
    max_depth: int = 10,
) -> int:
    """Count Python files in a directory tree."""
    count = 0
    try:
        for py_file in root.rglob("*.py"):
            # Check depth
            try:
                rel = py_file.relative_to(root)
                if len(rel.parts) > max_depth:
                    continue
            except ValueError:
                continue

            if not _should_exclude(py_file, exclude_patterns):
                count += 1
    except (OSError, PermissionError):
        pass
    return count


def _find_config_files(root: Path) -> dict[str, Path | None]:
    """Find Python project configuration files."""
    configs: dict[str, Path | None] = {
        "pyproject.toml": None,
        "setup.py": None,
        "setup.cfg": None,
        "requirements.txt": None,
        "requirements-dev.txt": None,
        "requirements-test.txt": None,
        "Pipfile": None,
        "poetry.lock": None,
    }

    for name in configs:
        path = root / name
        if path.exists() and path.is_file():
            configs[name] = path

    # Also check for requirements/*.txt
    req_dir = root / "requirements"
    if req_dir.exists() and req_dir.is_dir():
        for req_file in req_dir.glob("*.txt"):
            configs[f"requirements/{req_file.name}"] = req_file

    return configs


def _detect_project_type(
    root: Path, config_files: dict[str, Path | None]
) -> tuple[str, list[Path], list[Path]]:
    """Detect project layout type and source/test directories."""
    source_dirs = []
    test_dirs = []

    # Check for src layout
    src_dir = root / "src"
    if src_dir.exists() and src_dir.is_dir():
        # Look for Python packages in src
        has_python_pkg = any(
            item.is_dir() and not item.name.startswith(".") for item in src_dir.iterdir()
        )
        if has_python_pkg:
            source_dirs.append(src_dir)
            # Test dirs typically at root level
            for test_name in ["tests", "test"]:
                test_path = root / test_name
                if test_path.exists() and test_path.is_dir():
                    test_dirs.append(test_path)
            return ProjectType.SRC_LAYOUT, source_dirs, test_dirs

    # Check for flat layout (package at root)
    for item_path in root.iterdir():
        if item_path.is_dir() and not item_path.name.startswith("."):
            # A test directory holds Python files but is not a source
            # directory, so it must not be mistaken for a package.
            if item_path.name in ("tests", "test"):
                continue
            # Check if it looks like a Python package
            if (item_path / "__init__.py").exists() or any(item_path.glob("*.py")):
                source_dirs.append(item_path)

    # Test directories
    for test_name in ["tests", "test"]:
        test_path = root / test_name
        if test_path.exists() and test_path.is_dir():
            test_dirs.append(test_path)

    if source_dirs:
        # The order of root.iterdir() is filesystem dependent, so the
        # source directories are sorted to keep discovery deterministic
        # across platforms.
        source_dirs.sort()
        return ProjectType.FLAT_LAYOUT, source_dirs, test_dirs

    return ProjectType.UNKNOWN, [], []


def _parse_python_version_from_config(config_files: dict[str, Path | None]) -> str | None:
    """Extract Python version requirement from configuration files."""
    # Try pyproject.toml
    pyproject_path = config_files.get("pyproject.toml")
    if pyproject_path is not None:
        try:
            import tomllib

            with pyproject_path.open("rb") as f:
                data = tomllib.load(f)
            # Check project.requires-python
            if "project" in data and "requires-python" in data["project"]:
                return str(data["project"]["requires-python"])
            # Check tool.poetry.dependencies.python
            if "tool" in data and "poetry" in data["tool"]:
                deps = data["tool"]["poetry"].get("dependencies", {})
                if "python" in deps:
                    return str(deps["python"])
        except Exception:
            pass

    # Try setup.py / setup.cfg
    for config_name in ["setup.py", "setup.cfg"]:
        config_path = config_files.get(config_name)
        if config_path is not None:
            try:
                content = config_path.read_text(encoding="utf-8")
                # Look for python_requires or similar
                match = re.search(r"python_requires\s*=\s*[\"']([^\"']+)[\"']", content)
                if match:
                    return match.group(1)
                match = re.search(r"requires-python\s*=\s*([^\s]+)", content)
                if match:
                    return match.group(1)
            except Exception:
                pass

    return None


def discover_project(
    path: str | Path,
    config: Config | None = None,
) -> DiscoveryResult:
    """
    Discover Python project structure and configuration.

    This function performs static inspection only - it never executes
    discovered Python files.
    """
    project_root = Path(path).resolve()

    if not project_root.exists():
        raise FileNotFoundError(f"Project path does not exist: {project_root}")

    if not project_root.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project_root}")

    # Use config exclusions or defaults
    exclude_patterns = config.project.exclude_patterns if config else DEFAULT_EXCLUDE_PATTERNS

    warnings = []

    # Find configuration files
    config_files = _find_config_files(project_root)

    # Detect project type and directories
    project_type, source_dirs, test_dirs = _detect_project_type(project_root, config_files)

    if project_type == ProjectType.UNKNOWN:
        warnings.append(
            "Could not determine project layout. No recognizable source directories found."
        )

    # Override with config if provided
    if config:
        # Use configured source directories if they exist, otherwise keep detected
        configured_source = [
            (project_root / d).resolve() for d in config.project.source_directories
        ]
        configured_source_existing = [d for d in configured_source if d.exists() and d.is_dir()]
        if configured_source_existing:
            source_dirs = configured_source_existing

        # Use configured test directories if they exist, otherwise keep detected
        configured_test = [(project_root / d).resolve() for d in config.project.test_directories]
        configured_test_existing = [d for d in configured_test if d.exists() and d.is_dir()]
        if configured_test_existing:
            test_dirs = configured_test_existing

    # Validate directories exist
    source_dirs = [d for d in source_dirs if d.exists() and d.is_dir()]
    test_dirs = [d for d in test_dirs if d.exists() and d.is_dir()]

    if not source_dirs:
        warnings.append("No source directories found or accessible.")

    # Detect Python environment
    python_env = PythonEnvironment.detect(project_root)

    # Override with config if provided
    if config and config.project.python_version:
        python_env.required_version = config.project.python_version

    # Detect test framework
    test_framework = detect_test_framework(project_root, test_dirs)

    # Count Python files
    python_file_count = 0
    for src_dir in source_dirs:
        python_file_count += _count_python_files(src_dir, exclude_patterns)
    for test_dir in test_dirs:
        python_file_count += _count_python_files(test_dir, exclude_patterns)

    # Check if tests exist
    has_tests = len(test_dirs) > 0 and any(
        list(d.rglob("test_*.py")) or list(d.rglob("*_test.py")) for d in test_dirs
    )

    if not has_tests:
        if test_dirs:
            warnings.append("Test directories exist but no test files found.")
        else:
            warnings.append("No test directories found.")

    return DiscoveryResult(
        project_root=project_root,
        project_type=project_type,
        python_env=python_env,
        test_framework=test_framework,
        source_dirs=source_dirs,
        test_dirs=test_dirs,
        config_files=config_files,
        python_file_count=python_file_count,
        has_tests=has_tests,
        warnings=warnings,
    )
