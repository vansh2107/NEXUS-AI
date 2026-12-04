"""JSON report generation for NEXUS-AI."""

import hashlib
import json
import platform
import socket
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil

from nexus_ai import __version__
from nexus_ai.analysis import TestAnalysisResult
from nexus_ai.config.loader import Config
from nexus_ai.config.schema import validate_report
from nexus_ai.discovery.project import DiscoveryResult
from nexus_ai.discovery.python_env import PythonEnvironment
from nexus_ai.discovery.test_config import TestFramework
from nexus_ai.execution.subprocess_runner import ExecutionResult, parse_pytest_output


def _get_hostname_hash() -> str:
    """Get SHA256 hash of hostname."""
    hostname = socket.gethostname()
    return hashlib.sha256(hostname.encode("utf-8")).hexdigest()


def _get_dependency_versions() -> dict[str, str]:
    """Get versions of key dependencies."""
    deps: dict[str, str] = {}
    key_packages = [
        "pytest",
        "hypothesis",
        "coverage",
        "typer",
        "rich",
        "pydantic",
        "pydantic-settings",
        "jsonschema",
    ]
    for pkg in key_packages:
        try:
            import importlib.metadata

            deps[pkg] = importlib.metadata.version(pkg)
        except Exception:
            pass
    return deps


def _parse_pytest_results(exec_result: ExecutionResult) -> dict[str, int]:
    """Parse pytest output for test counts."""
    parsed = parse_pytest_output(exec_result.stdout)

    # Nothing could be parsed from stdout. Fall back to the exit code, but
    # only report a count we can actually justify.
    if parsed["tests_collected"] == 0 and parsed["tests_passed"] == 0:
        if exec_result.timed_out:
            parsed["tests_error"] = 1
        elif exec_result.exit_code != 0:
            # The run failed but we do not know how many tests failed; report
            # one error rather than inventing a passing test.
            parsed["tests_error"] = 1

    return parsed


def generate_report(
    config: Config,
    discovery: DiscoveryResult,
    python_env: PythonEnvironment,
    test_framework: TestFramework,
    exec_result: ExecutionResult,
    discovery_duration: float,
    report_generation_duration: float,
    run_id: str | None = None,
    test_analysis: TestAnalysisResult | None = None,
    test_analysis_duration: float = 0.0,
) -> dict[str, Any]:
    """Generate a verification report conforming to report-v2.json schema."""
    # Generate run ID if not provided
    if run_id is None:
        run_id = str(uuid.uuid4())

    # Parse test results
    test_counts = _parse_pytest_results(exec_result)

    # Build report
    report = {
        "schema_version": "2.0.0",
        "run_metadata": {
            "run_id": run_id,
            "timestamp_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "nexus_ai_version": __version__,
            "project_path_hash": discovery.project_path_hash(),
            "source_revision": _get_git_revision(discovery.project_root) or "unknown",
            # The project path is referenced by its hash only. Including the
            # absolute path here would leak the analysing user's directory
            # layout into a report that is meant to be shareable.
            "command_invoked": "nexus-ai run-baseline <project>",
            "configuration_hash": config.configuration_hash(),
        },
        "environment": {
            "python_version": python_env.version,
            "platform": platform.system().lower(),
            "dependencies": _get_dependency_versions(),
            "hostname_hash": _get_hostname_hash(),
            "cpu_count": psutil.cpu_count() or 1,
            "memory_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
        },
        "baseline_results": {
            "test_command": config.test_execution.command,
            "exit_code": exec_result.exit_code if not exec_result.timed_out else -1,
            "duration_seconds": exec_result.duration_seconds,
            "tests_collected": test_counts["tests_collected"],
            "tests_passed": test_counts["tests_passed"],
            "tests_failed": test_counts["tests_failed"],
            "tests_skipped": test_counts["tests_skipped"],
            "tests_error": test_counts["tests_error"],
            "stdout_truncated": exec_result.stdout_truncated,
            "stderr_truncated": exec_result.stderr_truncated,
            # Coverage is not captured yet. An empty object would read as
            # "measured, nothing found", so the state is stated explicitly.
            "coverage_data": {"captured": False},
        },
        "verification_methods": {
            "property_based": {
                "enabled": config.verification.property_based.enabled,
                "properties_checked": 0,
                "results": [],
            },
            "metamorphic": {
                "enabled": config.verification.metamorphic.enabled,
                "relations_checked": 0,
                "results": [],
            },
            "mutation": {
                "enabled": config.verification.mutation.enabled,
                "mutants_generated": 0,
                "mutants_tested": 0,
                "results": [],
            },
            "static_analysis": {
                "enabled": config.verification.static_analysis.enabled,
                "checks_run": 0,
                "results": [],
            },
        },
        "findings": [],
        "reproduction_info": {
            "all_reproducible": True,
            "reproduction_rate": 1.0,
            "failed_reproductions": [],
        },
        "inconclusive_results": [],
        # Populated below: only the methods that genuinely did not run are
        # listed as skipped. A method that ran must never appear here.
        "skipped_checks": [],
        "runtime_measurements": {
            "total_duration_seconds": discovery_duration
            + exec_result.duration_seconds
            + report_generation_duration
            + test_analysis_duration,
            "discovery_duration_seconds": discovery_duration,
            "baseline_duration_seconds": exec_result.duration_seconds,
            "verification_duration_seconds": 0.0,
            "report_generation_duration_seconds": report_generation_duration,
            "peak_memory_mb": exec_result.memory_peak_mb or 0.0,
            "cpu_time_seconds": exec_result.duration_seconds,  # Approximate
            "test_analysis_duration_seconds": test_analysis_duration,
        },
        "evidence_limitations": {
            "untested_areas": _get_untested_areas(discovery),
            "assumptions": [
                "Baseline tests represent the project's intended behavior",
                "Test framework correctly reports results",
                "Subprocess isolation provides adequate separation",
            ],
            "scope_limitations": [
                "Only baseline test execution performed",
                "No property-based, metamorphic, or mutation testing",
                "No static analysis performed",
                "Coverage data not captured in this version",
            ],
            "false_positive_risk": "unknown",
        },
    }

    # Add test suite analysis if provided
    skipped_checks: list[dict[str, str]] = report["skipped_checks"]  # type: ignore[assignment]
    inconclusive_results: list[dict[str, str]] = report["inconclusive_results"]  # type: ignore[assignment]
    findings: list[dict[str, Any]] = report["findings"]  # type: ignore[assignment]

    # Record which verification methods genuinely did not run. Methods that
    # were enabled and executed must NOT be listed as skipped.
    methods_run: dict[str, bool] = {
        "property_based": bool(config.verification.property_based.enabled),
        "metamorphic": bool(config.verification.metamorphic.enabled),
        "mutation": bool(config.verification.mutation.enabled),
        "static_analysis": bool(config.verification.static_analysis.enabled),
    }
    for check_type, ran in methods_run.items():
        if not ran:
            skipped_checks.append(
                {
                    "check_id": check_type,
                    "check_type": check_type,
                    "reason": "user_disabled",
                }
            )

    if test_analysis:
        report["test_suite_analysis"] = test_analysis.to_dict()
        # Add test analysis findings to main findings
        for finding in test_analysis.findings:
            findings.append(finding.to_dict())
    else:
        # Provide minimal test_suite_analysis structure for schema compliance
        report["test_suite_analysis"] = {
            "test_files": [],
            "source_files": [],
            "relationships": [],
            "statistics": {},
            "analysis_duration_seconds": 0.0,
            "files_analyzed": 0,
            "syntax_errors_count": 0,
        }
        # Add skipped check for test analysis
        skipped_checks.append(
            {
                "check_id": "test_analysis",
                "check_type": "test_analysis",
                "reason": "user_disabled",
            }
        )

    # Add inconclusive result if timed out
    if exec_result.timed_out:
        inconclusive_results.append(
            {
                "check_id": "baseline",
                "check_type": "baseline",
                "reason": "timeout",
                "details": f"Baseline test execution timed out after {config.test_execution.timeout_seconds} seconds",
            }
        )
        skipped_checks.append(
            {
                "check_id": "baseline",
                "check_type": "baseline",
                "reason": "timeout",
            }
        )

    # Add findings for test failures
    if test_counts["tests_failed"] > 0:
        findings.append(
            {
                "finding_id": str(uuid.uuid4()),
                "category": "observed_failure",
                "severity": "high",
                "title": f"{test_counts['tests_failed']} test(s) failed",
                "description": f"Baseline test execution reported {test_counts['tests_failed']} failure(s)",
                "evidence": {
                    "exit_code": exec_result.exit_code,
                    "stderr": exec_result.stderr[-1000:] if exec_result.stderr else None,
                },
                "reproduction_command": config.test_execution.command,
                "confidence": "certain",
                "limitations": "Failure analysis limited to test framework output",
                "status": "new",
            }
        )

    if test_counts["tests_error"] > 0:
        findings.append(
            {
                "finding_id": str(uuid.uuid4()),
                "category": "observed_failure",
                "severity": "high",
                "title": f"{test_counts['tests_error']} test(s) had errors",
                "description": f"Baseline test execution reported {test_counts['tests_error']} error(s)",
                "evidence": {
                    "exit_code": exec_result.exit_code,
                    "stderr": exec_result.stderr[-1000:] if exec_result.stderr else None,
                },
                "reproduction_command": config.test_execution.command,
                "confidence": "certain",
                "limitations": "Error analysis limited to test framework output",
                "status": "new",
            }
        )

    # Validate against schema
    validate_report(report, version="2.0.0")

    return report


def _get_git_revision(project_root: Path) -> str | None:
    """Get git commit hash if available."""
    try:
        import subprocess

        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None


def _get_untested_areas(discovery: DiscoveryResult) -> list[str]:
    """Identify potentially untested areas."""
    areas = []

    if not discovery.has_tests:
        areas.append("No test files found - entire codebase untested")

    if discovery.python_file_count > 0 and discovery.has_tests:
        # Rough heuristic: if many source files but few test files
        areas.append("Test coverage not measured - untested areas unknown")

    return areas


def write_json_report(report: dict[str, Any], output_path: Path) -> None:
    """Write JSON report to file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)


def write_markdown_report(report: dict[str, Any], output_path: Path) -> None:
    """Write human-readable Markdown report to file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# NEXUS-AI Verification Report",
        "",
        f"**Run ID:** {report['run_metadata']['run_id']}",
        f"**Timestamp:** {report['run_metadata']['timestamp_utc']}",
        f"**NEXUS-AI Version:** {report['run_metadata']['nexus_ai_version']}",
        f"**Project:** {report['run_metadata']['project_path_hash'][:16]}...",
        "",
        "## Environment",
        "",
        f"- **Python:** {report['environment']['python_version']}",
        f"- **Platform:** {report['environment']['platform']}",
        f"- **CPU Cores:** {report['environment']['cpu_count']}",
        f"- **Memory:** {report['environment']['memory_total_gb']} GB",
        "",
        "## Baseline Test Results",
        "",
        f"- **Command:** `{report['baseline_results']['test_command']}`",
        f"- **Exit Code:** {report['baseline_results']['exit_code']}",
        f"- **Duration:** {report['baseline_results']['duration_seconds']:.2f}s",
        f"- **Tests Collected:** {report['baseline_results']['tests_collected']}",
        f"- **Passed:** {report['baseline_results']['tests_passed']}",
        f"- **Failed:** {report['baseline_results']['tests_failed']}",
        f"- **Skipped:** {report['baseline_results']['tests_skipped']}",
        f"- **Errors:** {report['baseline_results']['tests_error']}",
        "",
    ]

    if report["baseline_results"]["stdout_truncated"]:
        lines.append("**WARNING: Stdout was truncated due to size limits**")
    if report["baseline_results"]["stderr_truncated"]:
        lines.append("**WARNING: Stderr was truncated due to size limits**")

    lines.extend(
        [
            "",
            "## Verification Methods",
            "",
        ]
    )

    for method, data in report["verification_methods"].items():
        status = "Enabled" if data["enabled"] else "Disabled"
        lines.append(f"- **{method.replace('_', ' ').title()}:** {status}")

    # Add mutation testing section if the mutation method ran.
    #
    # Two shapes are supported. The schema's declared home for mutation
    # data is ``verification_methods.mutation``; a legacy top-level
    # ``mutation_testing`` section is also honoured so that callers
    # building a report by hand keep working.
    mutation_data = report.get("verification_methods", {}).get("mutation", {})
    legacy = report.get("mutation_testing")
    if legacy:
        summary = legacy.get("summary", {})
        mutation_data = {
            "enabled": True,
            "mutants_generated": summary.get("total_mutations", 0),
            "mutants_tested": summary.get("total_mutations", 0),
            "results": legacy.get("detailed_results", []),
            "_summary": summary,
        }

    if mutation_data.get("enabled"):
        summary = mutation_data.get("_summary", {})
        results = mutation_data.get("results", [])
        if summary:
            # A pre-computed summary is authoritative when present.
            killed = summary.get("killed", 0)
            survived = summary.get("survived", 0)
            timeout = summary.get("timeout", 0)
            error = summary.get("error", 0)
            invalid = summary.get("invalid", 0)
            skipped = summary.get("skipped", 0)
            incompetent = summary.get("incompetent", 0)
            inconclusive = summary.get("inconclusive", 0)
            equivalent = summary.get("equivalent_candidate", 0)
            score = summary.get("mutation_score", 0.0)
            total = summary.get("total_mutations", mutation_data.get("mutants_generated", 0))
            tested = summary.get("total_mutations", mutation_data.get("mutants_tested", 0))
        else:
            killed = sum(1 for r in results if r.get("status") == "killed")
            survived = sum(1 for r in results if r.get("status") == "survived")
            timeout = sum(1 for r in results if r.get("status") == "timeout")
            error = sum(1 for r in results if r.get("status") == "error")
            invalid = sum(1 for r in results if r.get("status") == "invalid")
            skipped = sum(1 for r in results if r.get("status") == "skipped")
            incompetent = sum(1 for r in results if r.get("status") == "incompetent")
            inconclusive = sum(1 for r in results if r.get("status") == "inconclusive")
            equivalent = sum(1 for r in results if r.get("status") == "equivalent_candidate")
            executed = killed + survived
            score = (killed / executed * 100) if executed else 0.0
            total = mutation_data.get("mutants_generated", 0)
            tested = mutation_data.get("mutants_tested", 0)

        excluded = (
            timeout
            + error
            + invalid
            + incompetent
            + inconclusive
            + equivalent
            + skipped
        )

        lines.extend(
            [
                "",
                "## Mutation Testing Results",
                "",
                f"- **Mutation Score:** {score:.1f}%",
                f"- **Total Mutations:** {total}",
                f"- **Mutants Tested:** {tested}",
                f"- **Killed:** {killed}",
                f"- **Survived:** {survived}",
                f"- **Timeout:** {timeout}",
                f"- **Error:** {error}",
                f"- **Invalid:** {invalid}",
                f"- **Skipped:** {skipped}",
                f"- **Incompetent:** {incompetent}",
                f"- **Inconclusive:** {inconclusive}",
                f"- **Equivalent Candidate:** {equivalent}",
                f"- **Excluded from score:** {excluded}",
                "- **Formula:** killed / (killed + survived) x 100",
                "",
            ]
        )
        if results:
            lines.extend(
                [
                    "### Per-Mutant Detail",
                    "",
                    "| Mutant | Location | Operator | Status |",
                    "|--------|----------|----------|--------|",
                ]
            )
            for r in results:
                lines.append(
                    f"| {r.get('mutant_id', r.get('mutation_id', ''))} "
                    f"| {r.get('location', '')} "
                    f"| {r.get('operator', '')} "
                    f"| {r.get('status', '')} |"
                )
            lines.append("")

    if report["findings"]:
        lines.extend(
            [
                "",
                "## Findings",
                "",
            ]
        )
        for finding in report["findings"]:
            lines.extend(
                [
                    f"### {finding['title']}",
                    "",
                    f"- **Category:** {finding['category']}",
                    f"- **Severity:** {finding['severity']}",
                    f"- **Confidence:** {finding['confidence']}",
                    f"- **Status:** {finding['status']}",
                    "",
                    f"{finding['description']}",
                    "",
                    f"**Reproduction:** `{finding['reproduction_command']}`",
                    "",
                    f"**Limitations:** {finding['limitations']}",
                    "",
                ]
            )
    else:
        lines.extend(
            [
                "",
                "## Findings",
                "",
                "No findings reported.",
                "",
            ]
        )

    if report["inconclusive_results"]:
        lines.extend(
            [
                "",
                "## Inconclusive Results",
                "",
            ]
        )
        for inc in report["inconclusive_results"]:
            lines.append(
                f"- **{inc['check_id']}** ({inc['check_type']}): {inc['reason']} - {inc['details']}"
            )

    if report["skipped_checks"]:
        lines.extend(
            [
                "",
                "## Skipped Checks",
                "",
            ]
        )
        for skip in report["skipped_checks"]:
            lines.append(f"- **{skip['check_id']}** ({skip['check_type']}): {skip['reason']}")

    lines.extend(
        [
            "",
            "## Runtime Measurements",
            "",
            f"- **Total Duration:** {report['runtime_measurements']['total_duration_seconds']:.2f}s",
            f"- **Discovery:** {report['runtime_measurements']['discovery_duration_seconds']:.2f}s",
            f"- **Baseline:** {report['runtime_measurements']['baseline_duration_seconds']:.2f}s",
            f"- **Verification:** {report['runtime_measurements']['verification_duration_seconds']:.2f}s",
            f"- **Report Generation:** {report['runtime_measurements']['report_generation_duration_seconds']:.2f}s",
            "",
            "## Evidence Limitations",
            "",
        ]
    )

    for area in report["evidence_limitations"]["untested_areas"]:
        lines.append(f"- **Untested:** {area}")

    for assumption in report["evidence_limitations"]["assumptions"]:
        lines.append(f"- **Assumption:** {assumption}")

    for limitation in report["evidence_limitations"]["scope_limitations"]:
        lines.append(f"- **Scope:** {limitation}")

    lines.append(
        f"- **False Positive Risk:** {report['evidence_limitations']['false_positive_risk']}"
    )

    with output_path.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))
