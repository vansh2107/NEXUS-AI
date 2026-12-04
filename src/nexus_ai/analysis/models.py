"""Data models for test suite analysis."""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class TestType(Enum):
    """Type of test construct."""

    FUNCTION = "function"
    CLASS = "class"
    METHOD = "method"
    FIXTURE = "fixture"
    PARAMETRIZED = "parametrized"


class AssertionType(Enum):
    """Type of assertion pattern."""

    EQUALITY = "equality"
    INEQUALITY = "inequality"
    BOOLEAN = "boolean"
    EXCEPTION = "exception"
    TYPE = "type"
    MEMBERSHIP = "membership"
    SNAPSHOT = "snapshot"
    NONE = "none"
    UNKNOWN = "unknown"


class RelationshipType(Enum):
    """Type of source-to-test relationship."""

    CONFIRMED = "confirmed"
    HEURISTIC = "heuristic"
    UNKNOWN = "unknown"


class FindingCategory(Enum):
    """Category of test quality finding."""

    NO_TESTS_FOR_SOURCE = "no_tests_for_source"
    NO_ASSERTIONS = "no_assertions"
    WEAK_ASSERTIONS = "weak_assertions"
    MULTIPLE_INDEPENDENT_CHECKS = "multiple_independent_checks"
    UNTESTED_EXCEPTION_PATH = "untested_exception_path"
    LOW_STATIC_COVERAGE = "low_static_coverage"
    TEST_WITHOUT_SOURCE = "test_without_source"
    SYNTAX_ERROR_IN_TEST = "syntax_error_in_test"


class FindingSeverity(Enum):
    """Severity of finding."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFORMATIONAL = "informational"


class FindingConfidence(Enum):
    """Confidence level of finding."""

    CERTAIN = "certain"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    SPECULATIVE = "speculative"


@dataclass
class Position:
    """Source code position."""

    line: int
    column: int
    end_line: int | None = None
    end_column: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "line": self.line,
            "column": self.column,
            "end_line": self.end_line,
            "end_column": self.end_column,
        }


@dataclass
class AssertionInfo:
    """Information about an assertion found in a test."""

    assertion_type: AssertionType
    position: Position
    code_snippet: str
    description: str
    confidence: FindingConfidence = FindingConfidence.MEDIUM

    def to_dict(self) -> dict[str, Any]:
        return {
            "assertion_type": self.assertion_type.value,
            "position": self.position.to_dict(),
            "code_snippet": self.code_snippet,
            "description": self.description,
            "confidence": self.confidence.value,
        }


@dataclass
class TestFunction:
    """Represents a test function or method."""

    name: str
    file_path: Path
    position: Position
    test_type: TestType = TestType.FUNCTION
    parent_class: str | None = None
    is_parametrized: bool = False
    parametrize_args: list[str] = field(default_factory=list)
    decorators: list[str] = field(default_factory=list)
    fixtures_used: list[str] = field(default_factory=list)
    assertions: list[AssertionInfo] = field(default_factory=list)
    markers: list[str] = field(default_factory=list)
    is_skipped: bool = False
    is_expected_failure: bool = False
    skip_reason: str | None = None
    docstring: str | None = None
    imports: list[str] = field(default_factory=list)

    def has_assertions(self) -> bool:
        return len(self.assertions) > 0

    def has_only_weak_assertions(self) -> bool:
        if not self.assertions:
            return True
        weak_types = {
            AssertionType.NONE,
            AssertionType.UNKNOWN,
            AssertionType.BOOLEAN,
        }
        return all(a.assertion_type in weak_types for a in self.assertions)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "file_path": str(self.file_path),
            "position": self.position.to_dict(),
            "test_type": self.test_type.value,
            "parent_class": self.parent_class,
            "is_parametrized": self.is_parametrized,
            "parametrize_args": self.parametrize_args,
            "decorators": self.decorators,
            "fixtures_used": self.fixtures_used,
            "assertions": [a.to_dict() for a in self.assertions],
            "markers": self.markers,
            "is_skipped": self.is_skipped,
            "is_expected_failure": self.is_expected_failure,
            "skip_reason": self.skip_reason,
            "docstring": self.docstring,
            "imports": self.imports,
        }


@dataclass
class TestFile:
    """Represents a test file."""

    path: Path
    relative_path: Path
    functions: list[TestFunction] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    fixtures: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    syntax_errors: list[str] = field(default_factory=list)
    module_docstring: str | None = None

    def all_test_functions(self) -> list[TestFunction]:
        """Get all test functions including methods in test classes."""
        return self.functions

    def to_dict(self) -> dict[str, Any]:
        return {
            # ``path`` is the project-relative path. The absolute path is
            # deliberately not emitted: reports are shared between people
            # and machines, and an absolute path leaks the analysing user's
            # directory layout and account name.
            "path": str(self.relative_path),
            "relative_path": str(self.relative_path),
            "functions": [f.to_dict() for f in self.functions],
            "classes": self.classes,
            "fixtures": self.fixtures,
            "imports": self.imports,
            "syntax_errors": self.syntax_errors,
            "module_docstring": self.module_docstring,
        }


@dataclass
class SourceFile:
    """Represents a source file."""

    path: Path
    relative_path: Path
    module_name: str
    functions: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    raises_exceptions: list[str] = field(default_factory=list)
    syntax_errors: list[str] = field(default_factory=list)
    module_docstring: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            # Project-relative, so that reports do not embed the analysing
            # user's absolute directory layout.
            "path": str(self.relative_path),
            "relative_path": str(self.relative_path),
            "module_name": self.module_name,
            "functions": self.functions,
            "classes": self.classes,
            "imports": self.imports,
            "raises_exceptions": self.raises_exceptions,
            "syntax_errors": self.syntax_errors,
            "module_docstring": self.module_docstring,
        }


@dataclass
class SourceTestRelationship:
    """Relationship between a source module and test module."""

    source_module: str
    test_module: str
    relationship_type: RelationshipType
    evidence: list[str] = field(default_factory=list)
    confidence: FindingConfidence = FindingConfidence.MEDIUM

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_module": self.source_module,
            "test_module": self.test_module,
            "relationship_type": self.relationship_type.value,
            "evidence": self.evidence,
            "confidence": self.confidence.value,
        }


@dataclass
class TestFinding:
    """A test quality finding with evidence."""

    finding_id: str
    category: FindingCategory
    severity: FindingSeverity
    title: str
    description: str
    evidence: dict[str, Any]
    reproduction_command: str
    confidence: FindingConfidence
    limitations: str
    analysis_method: str
    status: str = "new"
    related_files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "finding_id": self.finding_id,
            "category": self.category.value,
            "severity": self.severity.value,
            "title": self.title,
            "description": self.description,
            "evidence": self.evidence,
            "reproduction_command": self.reproduction_command,
            "confidence": self.confidence.value,
            "limitations": self.limitations,
            "status": self.status,
        }


@dataclass
class TestAnalysisResult:
    """Complete result of test suite analysis."""

    test_files: list[TestFile] = field(default_factory=list)
    source_files: list[SourceFile] = field(default_factory=list)
    relationships: list[SourceTestRelationship] = field(default_factory=list)
    findings: list[TestFinding] = field(default_factory=list)
    statistics: dict[str, Any] = field(default_factory=dict)
    analysis_duration_seconds: float = 0.0
    files_analyzed: int = 0
    syntax_errors_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_files": [tf.to_dict() for tf in self.test_files],
            "source_files": [sf.to_dict() for sf in self.source_files],
            "relationships": [r.to_dict() for r in self.relationships],
            "statistics": self.statistics,
            "analysis_duration_seconds": self.analysis_duration_seconds,
            "files_analyzed": self.files_analyzed,
            "syntax_errors_count": self.syntax_errors_count,
        }
