"""Path matching helpers for exclude patterns.

``pathlib.Path.match`` does not support recursive ``**`` globs: a pattern
such as ``**/__pycache__/**`` fails to match ``a/b/__pycache__/c/d.py``
because ``**`` only matches a single path segment there. Exclude patterns
are user-facing configuration, so they are matched here with a small
recursive glob implementation that handles ``**`` correctly at any depth.
"""

from pathlib import Path, PurePosixPath

# Exclusion patterns for directory traversal. These live here rather than in
# ``discovery.project`` so that both packages can use them without creating
# an import cycle: ``discovery.project`` already imports this module, so
# defining the constant there and importing it from ``analysis`` would make
# ``analysis`` depend on ``discovery`` at runtime.
DEFAULT_EXCLUDE_PATTERNS = [
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".git",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".hypothesis",
    "build",
    "dist",
    "*.egg-info",
    "htmlcov",
    ".tox",
    ".coverage",
    "node_modules",
    ".idea",
    ".vscode",
]


def match_glob(path: str | Path, pattern: str) -> bool:
    """Match ``path`` against a glob ``pattern`` supporting recursive ``**``.

    The pattern is interpreted with forward slashes as the separator, so the
    same pattern behaves identically on Windows and POSIX.

    Args:
        path: Path to test. Only its components are considered.
        pattern: Glob pattern, e.g. ``**/__pycache__/**``.

    Returns:
        True if the path matches the pattern.
    """
    path_parts = PurePosixPath(Path(path).as_posix()).parts
    pattern_parts = PurePosixPath(pattern.replace("\\", "/")).parts

    return _match_parts(path_parts, pattern_parts)


def _match_parts(path_parts: tuple[str, ...], pattern_parts: tuple[str, ...]) -> bool:
    """Recursively match path components against pattern components."""
    if not pattern_parts:
        # Pattern exhausted: matches only if the path is exhausted too.
        return not path_parts

    head, rest = pattern_parts[0], pattern_parts[1:]

    if head == "**":
        # ``**`` matches zero or more path segments.
        if not rest:
            return True
        # Try consuming zero, then one, then two... segments.
        for i in range(len(path_parts) + 1):
            if _match_parts(path_parts[i:], rest):
                return True
        return False

    if not path_parts:
        return False

    if not Path(path_parts[0]).match(head):
        return False

    return _match_parts(path_parts[1:], rest)


def matches_any_pattern(path: str | Path, patterns: list[str]) -> bool:
    """Return True if ``path`` matches any of ``patterns``.

    Patterns that do not start with ``**`` are treated as plain directory or
    file names and matched against the path's components, which preserves the
    original behaviour for simple names like ``build`` or ``__pycache__``.
    """
    path_obj = Path(path)
    for pattern in patterns:
        if pattern.startswith("**"):
            if match_glob(path_obj, pattern):
                return True
        elif pattern in path_obj.parts:
            return True
    return False
