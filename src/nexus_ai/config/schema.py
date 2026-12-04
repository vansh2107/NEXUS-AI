"""Configuration schema validation for NEXUS-AI."""

import json
from pathlib import Path
from typing import Any, cast

from jsonschema import Draft7Validator  # type: ignore[import-untyped]

from nexus_ai.config.loader import Config

# Cache for loaded schemas
_SCHEMA_CACHE: dict[str, dict[str, Any]] = {}


def _schema_dir() -> Path:
    """Return the directory holding the packaged JSON schemas.

    Schemas ship inside the package (``nexus_ai/schemas``) so that an
    installed wheel works standalone. The repository copy under
    ``SOURCE/schemas`` remains the canonical source and is kept in sync by
    ``tests/unit/test_package.py``.
    """
    return Path(__file__).parent.parent / "schemas"


def _load_schema(schema_name: str) -> dict[str, Any]:
    """Load a JSON schema shipped with the package."""
    if schema_name in _SCHEMA_CACHE:
        return _SCHEMA_CACHE[schema_name]

    schema_path = _schema_dir() / f"{schema_name}.json"

    if not schema_path.exists():
        raise FileNotFoundError(f"Schema not found: {schema_path}")

    with schema_path.open("r", encoding="utf-8") as f:
        schema = json.load(f)

    _SCHEMA_CACHE[schema_name] = schema
    return cast(dict[str, Any], schema)


def validate_config(config: Config) -> None:
    """Validate a Config object against the config-v1.json schema."""
    schema = _load_schema("config-v1")
    validator = Draft7Validator(schema)

    # Convert Config to dict for validation
    config_dict = config.model_dump(mode="json")

    errors = list(validator.iter_errors(config_dict))
    if errors:
        messages = []
        for error in errors:
            path = " -> ".join(str(p) for p in error.absolute_path)
            messages.append(f"{path}: {error.message}")
        raise ValueError("Configuration validation failed:\n" + "\n".join(messages))


def validate_report(report_dict: dict[str, Any], version: str = "2.0.0") -> None:
    """Validate a report dictionary against the report schema."""
    # Map version to schema file name
    if version.startswith("2."):
        schema_name = "report-v2"
    else:
        schema_name = "report-v1"

    try:
        schema = _load_schema(schema_name)
    except FileNotFoundError:
        # Fallback to v1
        schema = _load_schema("report-v1")
    validator = Draft7Validator(schema)

    errors = list(validator.iter_errors(report_dict))
    if errors:
        messages = []
        for error in errors:
            path = " -> ".join(str(p) for p in error.absolute_path)
            messages.append(f"{path}: {error.message}")
        raise ValueError("Report validation failed:\n" + "\n".join(messages))
