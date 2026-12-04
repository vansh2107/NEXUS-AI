"""Tests for report generation."""

import json
from pathlib import Path

from nexus_ai.config.loader import Config
from nexus_ai.config.schema import validate_report
from nexus_ai.discovery.project import DiscoveryResult
from nexus_ai.discovery.python_env import PythonEnvironment
from nexus_ai.discovery.test_config import TestFramework
from nexus_ai.execution.subprocess_runner import ExecutionResult
from nexus_ai.reporting.json_report import (
    generate_report,
    write_json_report,
    write_markdown_report,
)


class TestReportGeneration:
    """Test report generation and validation."""

    def _make_minimal_inputs(self) -> tuple:
        """Create minimal inputs for report generation."""
        config = Config()

        # Mock discovery
        discovery = DiscoveryResult(
            project_root=Path(),
            project_type="src_layout",
            python_env=PythonEnvironment(
                version="3.12.4",
                executable="/usr/bin/python",
                packages={"pytest": "8.0.0"},
            ),
            test_framework=TestFramework(name="pytest"),
            source_dirs=[Path("src")],
            test_dirs=[Path("tests")],
            config_files={"pyproject.toml": Path("pyproject.toml")},
            python_file_count=10,
            has_tests=True,
            warnings=[],
        )

        # Mock execution result
        exec_result = ExecutionResult(
            exit_code=0,
            stdout="5 passed in 0.12s",
            stderr="",
            duration_seconds=1.5,
            timed_out=False,
            stdout_truncated=False,
            stderr_truncated=False,
        )

        return config, discovery, exec_result

    def test_generate_report_success(self) -> None:
        """Test generating a report for successful execution."""
        config, discovery, exec_result = self._make_minimal_inputs()

        report = generate_report(
            config=config,
            discovery=discovery,
            python_env=discovery.python_env,
            test_framework=discovery.test_framework,
            exec_result=exec_result,
            discovery_duration=0.1,
            report_generation_duration=0.05,
        )

        # Verify required fields
        assert report["schema_version"] == "2.0.0"
        assert "run_metadata" in report
        assert "environment" in report
        assert "baseline_results" in report
        assert "verification_methods" in report
        assert "findings" in report
        assert "reproduction_info" in report
        assert "inconclusive_results" in report
        assert "skipped_checks" in report
        assert "runtime_measurements" in report
        assert "evidence_limitations" in report

        # Verify baseline results
        assert report["baseline_results"]["exit_code"] == 0
        assert report["baseline_results"]["tests_passed"] >= 0

        # Verify skipped checks
        skipped_types = {s["check_type"] for s in report["skipped_checks"]}
        assert "property_based" in skipped_types
        assert "metamorphic" in skipped_types
        assert "mutation" in skipped_types
        assert "static_analysis" in skipped_types

    def test_generate_report_failure(self) -> None:
        """Test generating a report for failed execution."""
        config, discovery, _ = self._make_minimal_inputs()

        exec_result = ExecutionResult(
            exit_code=1,
            stdout="2 failed, 3 passed in 0.5s",
            stderr="AssertionError: Expected 5, got -1",
            duration_seconds=2.0,
            timed_out=False,
            stdout_truncated=False,
            stderr_truncated=False,
        )

        report = generate_report(
            config=config,
            discovery=discovery,
            python_env=discovery.python_env,
            test_framework=discovery.test_framework,
            exec_result=exec_result,
            discovery_duration=0.1,
            report_generation_duration=0.05,
        )

        # Should have findings for failures
        assert len(report["findings"]) > 0
        failure_findings = [f for f in report["findings"] if f["category"] == "observed_failure"]
        assert len(failure_findings) > 0

    def test_generate_report_timeout(self) -> None:
        """Test generating a report for timed out execution."""
        config, discovery, _ = self._make_minimal_inputs()

        exec_result = ExecutionResult(
            exit_code=-1,
            stdout="",
            stderr="",
            duration_seconds=300.0,
            timed_out=True,
            stdout_truncated=False,
            stderr_truncated=False,
        )

        report = generate_report(
            config=config,
            discovery=discovery,
            python_env=discovery.python_env,
            test_framework=discovery.test_framework,
            exec_result=exec_result,
            discovery_duration=0.1,
            report_generation_duration=0.05,
        )

        # Should have inconclusive result for timeout
        assert len(report["inconclusive_results"]) > 0
        timeout_results = [r for r in report["inconclusive_results"] if r["reason"] == "timeout"]
        assert len(timeout_results) > 0

    def test_report_validates_against_schema(self) -> None:
        """Test that generated report validates against JSON schema."""
        config, discovery, exec_result = self._make_minimal_inputs()

        report = generate_report(
            config=config,
            discovery=discovery,
            python_env=discovery.python_env,
            test_framework=discovery.test_framework,
            exec_result=exec_result,
            discovery_duration=0.1,
            report_generation_duration=0.05,
        )

        # Should not raise
        validate_report(report)

    def test_write_json_report(self, tmp_path: Path) -> None:
        """Test writing JSON report to file."""
        config, discovery, exec_result = self._make_minimal_inputs()

        report = generate_report(
            config=config,
            discovery=discovery,
            python_env=discovery.python_env,
            test_framework=discovery.test_framework,
            exec_result=exec_result,
            discovery_duration=0.1,
            report_generation_duration=0.05,
        )

        output_path = tmp_path / "report.json"
        write_json_report(report, output_path)

        assert output_path.exists()

        # Verify it's valid JSON
        with output_path.open("r") as f:
            loaded = json.load(f)
        assert loaded["schema_version"] == "2.0.0"

    def test_write_markdown_report(self, tmp_path: Path) -> None:
        """Test writing Markdown report to file."""
        config, discovery, exec_result = self._make_minimal_inputs()

        report = generate_report(
            config=config,
            discovery=discovery,
            python_env=discovery.python_env,
            test_framework=discovery.test_framework,
            exec_result=exec_result,
            discovery_duration=0.1,
            report_generation_duration=0.05,
        )

        output_path = tmp_path / "report.md"
        write_markdown_report(report, output_path)

        assert output_path.exists()

        content = output_path.read_text()
        assert "NEXUS-AI Verification Report" in content
        assert "Run ID:" in content
        assert "Baseline Test Results" in content
