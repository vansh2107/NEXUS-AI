# ADR-0003: Dependency Classification

**Status:** Accepted
**Date:** 2025-11-26
**Deciders:** Senior Python Systems Engineer

## Context

The current `pyproject.toml` places all dependencies under `project.dependencies` (runtime). Development-only packages (ruff, mypy, pytest-mock, pre-commit, types-setuptools, mkdocs) should be moved to optional dependency groups to keep the runtime install minimal.

## Decision

Reclassify dependencies in `pyproject.toml`:

**Runtime dependencies** (`project.dependencies`):
- `pytest>=8.0` — test execution (used by baseline runner)
- `hypothesis>=6.100` — property-based testing (future phase)
- `coverage>=7.0` — coverage measurement (used by baseline runner)
- `typer>=0.12` — CLI framework
- `rich>=13.0` — terminal output
- `pydantic>=2.0` — configuration validation
- `pydantic-settings>=2.0` — settings management
- `jsonschema>=4.20` — schema validation

**Development dependencies** (`project.optional-dependencies.dev`):
- `ruff>=0.5.0` — linting/formatting
- `mypy>=1.10` — type checking
- `pytest-mock>=3.14` — test mocking
- `pre-commit>=3.0` — git hooks
- `types-setuptools>=68.0` — type stubs

**Test dependencies** (`project.optional-dependencies.test`):
- `pytest-cov>=4.0` — coverage reporting

**Documentation dependencies** (`project.optional-dependencies.docs`):
- `mkdocs>=1.5`
- `mkdocs-material>=9.0`
- `mkdocstrings[python]>=0.25`

## Consequences

### Positive
- Minimal runtime install for end users
- Clear separation of concerns
- Faster CI installs (can install only needed groups)
- Follows Python packaging best practices

### Negative
- Users must specify `-e ".[dev,test]"` for development
- Slightly more complex installation instructions

## Alternatives Considered

### Keep all in runtime dependencies
- Pros: Simple installation
- Cons: Bloated install, dev tools in production

### Separate requirements files
- Pros: Explicit
- Cons: Not standard for modern Python packaging, harder to manage

## Related Decisions

- ADR-0001: Typer CLI (runtime)
- ADR-0002: Rich (runtime)

## References

- pyproject.toml current state
- Python Packaging User Guide: Optional dependencies