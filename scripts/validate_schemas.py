#!/usr/bin/env python3
"""Validate JSON schemas for NEXUS-AI."""

import json
import sys
from pathlib import Path

import jsonschema
from jsonschema import Draft7Validator


def load_schema(path: Path) -> dict:
    """Load a JSON schema from file."""
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def validate_schema(schema: dict, schema_name: str) -> bool:
    """Validate that a schema is a valid JSON Schema Draft 7."""
    try:
        Draft7Validator.check_schema(schema)
    except jsonschema.SchemaError as e:
        print(f"[FAIL] {schema_name}: Invalid schema - {e.message}")
        return False
    else:
        print(f"[OK] {schema_name}: Valid JSON Schema Draft 7")
        return True


def validate_instance_against_schema(instance: dict, schema: dict, name: str) -> bool:
    """Validate an instance against a schema."""
    try:
        validator = Draft7Validator(schema)
        errors = list(validator.iter_errors(instance))
    except Exception as e:
        print(f"[FAIL] {name}: Validation error - {e}")
        return False
    else:
        if errors:
            print(f"[FAIL] {name}: Validation failed")
            for error in errors:
                print(f"  - {error.json_path}: {error.message}")
            return False
        print(f"[OK] {name}: Valid instance")
        return True


def _minimal_report() -> dict:
    """Return minimal valid report instance."""
    return {
        "schema_version": "1.0.0",
        "run_metadata": {
            "run_id": "00000000-0000-0000-0000-000000000000",
            "timestamp_utc": "2025-01-01T00:00:00Z",
            "nexus_ai_version": "0.1.0",
            "project_path_hash": "a" * 64,
            "source_revision": "abc123",
            "command_invoked": "nexus-ai scan .",
            "configuration_hash": "b" * 64,
        },
        "environment": {
            "python_version": "3.12.4",
            "platform": "linux",
            "dependencies": {},
            "hostname_hash": "c" * 64,
            "cpu_count": 8,
            "memory_total_gb": 16.0,
        },
        "baseline_results": {
            "test_command": "pytest",
            "exit_code": 0,
            "duration_seconds": 1.5,
            "tests_collected": 10,
            "tests_passed": 10,
            "tests_failed": 0,
            "tests_skipped": 0,
            "tests_error": 0,
            "stdout_truncated": False,
            "stderr_truncated": False,
            "coverage_data": {"captured": False},
        },
        "verification_methods": {
            "property_based": {"enabled": False, "properties_checked": 0, "results": []},
            "metamorphic": {"enabled": False, "relations_checked": 0, "results": []},
            "mutation": {
                "enabled": False,
                "mutants_generated": 0,
                "mutants_tested": 0,
                "results": [],
            },
            "static_analysis": {"enabled": False, "checks_run": 0, "results": []},
        },
        "findings": [],
        "reproduction_info": {
            "all_reproducible": True,
            "reproduction_rate": 1.0,
            "failed_reproductions": [],
        },
        "inconclusive_results": [],
        "skipped_checks": [],
        "runtime_measurements": {
            "total_duration_seconds": 2.0,
            "discovery_duration_seconds": 0.1,
            "baseline_duration_seconds": 1.5,
            "verification_duration_seconds": 0.0,
            "report_generation_duration_seconds": 0.1,
            "peak_memory_mb": 100.0,
            "cpu_time_seconds": 1.8,
        },
        "evidence_limitations": {
            "untested_areas": [],
            "assumptions": [],
            "scope_limitations": [],
            "false_positive_risk": "unknown",
        },
    }


def _minimal_config() -> dict:
    """Return minimal valid config instance."""
    return {
        "schema_version": "1.0.0",
        "project": {
            "path": ".",
            "python_version": "3.12",
            "source_directories": ["src"],
            "test_directories": ["tests"],
            "exclude_patterns": ["**/__pycache__/**"],
        },
        "test_execution": {
            "command": "pytest",
            "timeout_seconds": 300,
            "max_output_bytes": 1048576,
            "capture_coverage": True,
            "working_directory": ".",
            "environment_variables": {},
        },
        "verification": {
            "property_based": {
                "enabled": False,
                "properties_file": "",
                "max_examples_per_property": 100,
                "phases": ["explicit", "reuse", "generate", "shrink"],
                "deadline_ms": 5000,
                "seed": None,
            },
            "metamorphic": {
                "enabled": False,
                "relations_file": "",
                "max_examples_per_relation": 50,
                "seed": None,
            },
            "mutation": {
                "enabled": False,
                "target_paths": ["src"],
                "operators": ["AOR"],
                "max_mutants": 100,
                "timeout_per_mutant_seconds": 30,
                "parallel_workers": 1,
                "seed": None,
            },
            "static_analysis": {"enabled": False, "checks": []},
        },
        "resource_limits": {
            "max_total_duration_seconds": 1800,
            "max_memory_mb": 2048,
            "max_cpu_percent": 80,
            "temp_directory": "/tmp",
        },
        "output": {
            "report_formats": ["json", "markdown"],
            "report_directory": "./reports",
            "include_artifacts": True,
            "log_level": "INFO",
        },
        "execution_approval": {
            "require_explicit_approval": True,
            "approval_timeout_seconds": 60,
            "allow_unattended": False,
        },
    }


def main() -> int:
    """Main validation entry point."""
    schemas_dir = Path(__file__).parent.parent / "SOURCE" / "schemas"
    if not schemas_dir.exists():
        print(f"Schemas directory not found: {schemas_dir}")
        return 1

    schemas = {
        "report-v1.json": load_schema(schemas_dir / "report-v1.json"),
        "config-v1.json": load_schema(schemas_dir / "config-v1.json"),
    }

    all_valid = True

    # Validate schemas themselves
    for name, schema in schemas.items():
        if not validate_schema(schema, name):
            all_valid = False

    # Validate minimal valid instances against each schema
    if all_valid:
        if not validate_instance_against_schema(
            _minimal_report(), schemas["report-v1.json"], "Minimal report"
        ):
            all_valid = False

        if not validate_instance_against_schema(
            _minimal_config(), schemas["config-v1.json"], "Minimal config"
        ):
            all_valid = False

    if all_valid:
        print("\n[OK] All schemas and instances validated successfully")
        return 0
    else:
        print("\n[FAIL] Validation failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
