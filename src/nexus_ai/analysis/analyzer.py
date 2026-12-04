"""Main test suite analyzer orchestrator."""

from __future__ import annotations

import ast
import time
from pathlib import Path
from typing import TYPE_CHECKING

from nexus_ai.analysis.assertions import analyze_assertions, analyze_source_coverage
from nexus_ai.analysis.models import (
    FindingCategory,
    SourceFile,
    TestAnalysisResult,
    TestFile,
)
from nexus_ai.analysis.path_patterns import DEFAULT_EXCLUDE_PATTERNS, matches_any_pattern
from nexus_ai.analysis.relationships import analyze_relationships
from nexus_ai.analysis.source_visitor import SourceFileVisitor
from nexus_ai.analysis.test_visitor import TestFileVisitor

# NOTE: ``DiscoveryResult`` is imported only for typing. It is imported under
# ``TYPE_CHECKING`` on purpose: importing it at runtime creates a cycle
# (discovery.project -> analysis.path_patterns -> analysis.__init__ ->
# analysis.analyzer -> discovery.project) that makes ``import
# nexus_ai.discovery.project`` fail when it is the first module imported.
if TYPE_CHECKING:
    from nexus_ai.discovery.project import DiscoveryResult


def _should_exclude(path: Path, exclude_patterns: list[str]) -> bool:
    """Check if a path should be excluded based on patterns."""
    return matches_any_pattern(path, exclude_patterns)


def _collect_python_files(
    root: Path, exclude_patterns: list[str], max_depth: int = 10
) -> list[Path]:
    """Collect Python files in a directory tree."""
    files = []
    try:
        for py_file in root.rglob("*.py"):
            try:
                rel = py_file.relative_to(root)
                if len(rel.parts) > max_depth:
                    continue
            except ValueError:
                continue

            if not _should_exclude(py_file, exclude_patterns):
                files.append(py_file)
    except (OSError, PermissionError):
        pass
    return files


def analyze_test_suite(
    discovery: DiscoveryResult,
    config_exclude_patterns: list[str] | None = None,
) -> TestAnalysisResult:
    """
    Perform static analysis of test suite.

    This function performs static inspection only - it never executes
    discovered Python files.
    """
    start_time = time.perf_counter()

    exclude_patterns = config_exclude_patterns or DEFAULT_EXCLUDE_PATTERNS

    result = TestAnalysisResult()

    # Collect source files
    source_files = []
    for src_dir in discovery.source_dirs:
        py_files = _collect_python_files(src_dir, exclude_patterns)
        for py_file in py_files:
            try:
                source_file = _analyze_source_file(py_file, discovery.project_root)
                if source_file:
                    source_files.append(source_file)
            except Exception:
                # Log error but continue
                pass

    # Collect test files
    test_files = []
    for test_dir in discovery.test_dirs:
        py_files = _collect_python_files(test_dir, exclude_patterns)
        for py_file in py_files:
            try:
                test_file = _analyze_test_file(py_file, discovery.project_root)
                if test_file:
                    test_files.append(test_file)
            except Exception:
                pass

    # Analyze relationships
    relationships = analyze_relationships(source_files, test_files)

    # Analyze assertions
    assertion_findings = analyze_assertions(test_files)

    # Analyze source coverage
    coverage_findings = analyze_source_coverage(source_files, test_files, relationships)

    # Combine findings
    all_findings = assertion_findings + coverage_findings

    # Compute statistics
    total_test_functions = sum(len(test_file.functions) for test_file in test_files)
    total_assertions = sum(
        len(test_func.assertions) for test_file in test_files for test_func in test_file.functions
    )
    functions_with_assertions = sum(
        1
        for test_file in test_files
        for test_func in test_file.functions
        if test_func.has_assertions()
    )
    functions_without_assertions = total_test_functions - functions_with_assertions

    syntax_errors = sum(len(test_file.syntax_errors) for test_file in test_files) + sum(
        len(sf.syntax_errors) for sf in source_files
    )

    result.test_files = test_files
    result.source_files = source_files
    result.relationships = relationships
    result.findings = all_findings
    result.files_analyzed = len(source_files) + len(test_files)
    result.syntax_errors_count = syntax_errors
    result.analysis_duration_seconds = time.perf_counter() - start_time
    result.statistics = {
        "source_files": len(source_files),
        "test_files": len(test_files),
        "total_test_functions": total_test_functions,
        "total_assertions": total_assertions,
        "functions_with_assertions": functions_with_assertions,
        "functions_without_assertions": functions_without_assertions,
        "parametrized_tests": sum(
            1
            for test_file in test_files
            for test_func in test_file.functions
            if test_func.is_parametrized
        ),
        "fixtures": sum(len(test_file.fixtures) for test_file in test_files),
        "test_classes": sum(len(tf.classes) for tf in test_files),
        "relationships_confirmed": sum(
            1 for r in relationships if r.relationship_type.value == "confirmed"
        ),
        "relationships_heuristic": sum(
            1 for r in relationships if r.relationship_type.value == "heuristic"
        ),
        "relationships_unknown": sum(
            1 for r in relationships if r.relationship_type.value == "unknown"
        ),
        "findings_by_severity": {
            "critical": sum(1 for f in all_findings if f.severity.value == "critical"),
            "high": sum(1 for f in all_findings if f.severity.value == "high"),
            "medium": sum(1 for f in all_findings if f.severity.value == "medium"),
            "low": sum(1 for f in all_findings if f.severity.value == "low"),
            "informational": sum(1 for f in all_findings if f.severity.value == "informational"),
        },
        "findings_by_category": {
            cat.value: sum(1 for f in all_findings if f.category.value == cat.value)
            for cat in FindingCategory
        }
        if all_findings
        else {},
    }

    return result


def _analyze_source_file(file_path: Path, project_root: Path) -> SourceFile | None:
    """Analyze a single source file."""
    try:
        content = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None

    try:
        tree = ast.parse(content, filename=str(file_path))
    except SyntaxError as e:
        source_file = SourceFile(
            path=file_path,
            relative_path=file_path.relative_to(project_root),
            module_name=_compute_module_name(file_path, project_root),
            syntax_errors=[f"Syntax error at line {e.lineno}: {e.msg}"],
        )
        return source_file

    visitor = SourceFileVisitor(file_path, project_root)
    visitor.visit(tree)
    return visitor.finalize()


def _analyze_test_file(file_path: Path, project_root: Path) -> TestFile | None:
    """Analyze a single test file."""
    try:
        content = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None

    try:
        tree = ast.parse(content, filename=str(file_path))
    except SyntaxError as e:
        test_file = TestFile(
            path=file_path,
            relative_path=file_path.relative_to(project_root),
            syntax_errors=[f"Syntax error at line {e.lineno}: {e.msg}"],
        )
        return test_file

    visitor = TestFileVisitor(file_path, project_root)
    visitor.visit(tree)
    return visitor.finalize()


def _compute_module_name(file_path: Path, project_root: Path) -> str:
    """Compute Python module name from file path."""
    rel = file_path.relative_to(project_root)
    if rel.suffix == ".py":
        rel = rel.with_suffix("")
    module_name = ".".join(rel.parts)
    # Handle src-layout: remove 'src' prefix if present
    if module_name.startswith("src."):
        module_name = module_name[4:]
    return module_name
