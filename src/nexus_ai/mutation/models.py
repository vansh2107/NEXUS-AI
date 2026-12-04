"""Data models for mutation testing."""

from collections.abc import Iterable
from dataclasses import dataclass, field, fields
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any


class MutationStatus(str, Enum):
    """Status of a mutation test result."""

    KILLED = "killed"
    SURVIVED = "survived"
    TIMEOUT = "timeout"
    ERROR = "error"
    INVALID = "invalid"
    SKIPPED = "skipped"
    INCOMPETENT = "incompetent"
    INCONCLUSIVE = "inconclusive"
    EQUIVALENT_CANDIDATE = "equivalent_candidate"


# Maps every mutation status onto the summary counter that holds it. Every
# member of MutationStatus appears here, so no outcome can be dropped from a
# summary and no two outcomes are silently grouped together.
STATUS_COUNTER_FIELDS: dict[str, str] = {
    MutationStatus.KILLED.value: "killed",
    MutationStatus.SURVIVED.value: "survived",
    MutationStatus.TIMEOUT.value: "timeout",
    MutationStatus.ERROR.value: "error",
    MutationStatus.INVALID.value: "invalid",
    MutationStatus.SKIPPED.value: "skipped",
    MutationStatus.INCOMPETENT.value: "incompetent",
    MutationStatus.INCONCLUSIVE.value: "inconclusive",
    MutationStatus.EQUIVALENT_CANDIDATE.value: "equivalent_candidate",
}


def count_outcomes(statuses: Iterable[MutationStatus | str]) -> dict[str, int]:
    """Count outcomes by status name.

    Every status of ``MutationStatus`` is present in the result, so a
    summary built from these counts accounts for each mutation individually.
    """
    counts = {status.value: 0 for status in MutationStatus}
    for status in statuses:
        value = status.value if isinstance(status, MutationStatus) else str(status)
        counts[value] = counts.get(value, 0) + 1
    return counts


class MutationOperator(str, Enum):
    """Mutation operator categories (Cosmic Ray operator names)."""

    # Arithmetic
    REPLACE_BIN_OP = "ReplaceBinOp"
    REPLACE_AUGMENTED_ASSIGN = "ReplaceAugmentedAssign"

    # Comparison
    REPLACE_COMPARISON_OP = "ReplaceComparisonOperator"

    # Constants
    NUMBER_REPLACER = "NumberReplacer"
    REPLACE_CONSTANT = "ReplaceConstant"
    REPLACE_TRUE_FALSE = "ReplaceTrueFalse"

    # Logical
    REPLACE_BOOL_OP = "ReplaceBoolOp"

    # Unary
    REPLACE_UNARY_OP = "ReplaceUnaryOp"

    # Other
    REMOVE_DECORATOR = "RemoveDecorator"
    REPLACE_EXCEPTION = "ReplaceException"


@dataclass
class Mutation:
    """Represents a single mutation applied to source code."""

    mutation_id: str
    source_file: str
    line: int
    column: int
    end_line: int | None = None
    end_column: int | None = None
    operator: str = ""
    original_code: str = ""
    mutated_code: str = ""
    operator_category: str = ""  # e.g., "AOR", "ROR", "COI", "LCR", "BOR"
    _definition_name: str = ""
    _occurrence: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize the mutation, including the metadata a session needs.

        ``_definition_name`` and ``_occurrence`` identify the mutant to
        Cosmic Ray. They must survive a round trip through the session
        store, otherwise a resumed session cannot rebuild an equivalent
        Cosmic Ray session and every mutant is mis-addressed.
        """
        return {
            "mutation_id": self.mutation_id,
            "source_file": self.source_file,
            "line": self.line,
            "column": self.column,
            "end_line": self.end_line,
            "end_column": self.end_column,
            "operator": self.operator,
            "original_code": self.original_code,
            "mutated_code": self.mutated_code,
            "operator_category": self.operator_category,
            "_definition_name": self._definition_name,
            "_occurrence": self._occurrence,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Mutation":
        """Rebuild a mutation from its serialized form.

        Unknown keys are ignored and missing keys take their defaults, so a
        plan written by an older version of NEXUS-AI can still be restored.
        """
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)


@dataclass
class MutationResult:
    """Result of running tests against a mutation."""

    mutation_id: str
    status: MutationStatus
    test_output: str = ""
    duration_seconds: float = 0.0
    exit_code: int = 0
    error_message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "mutation_id": self.mutation_id,
            "status": self.status.value,
            "test_output": self.test_output,
            "duration_seconds": self.duration_seconds,
            "exit_code": self.exit_code,
            "error_message": self.error_message,
        }


@dataclass
class MutationSummary:
    """Summary of mutation testing results.

    Every ``MutationStatus`` has its own counter, so no outcome is grouped
    with another and none disappears from the totals. The sum of the
    outcome counters is always ``total_mutations``.
    """

    total_mutations: int = 0
    killed: int = 0
    survived: int = 0
    timeout: int = 0
    error: int = 0
    invalid: int = 0
    skipped: int = 0
    incompetent: int = 0
    inconclusive: int = 0
    equivalent_candidate: int = 0
    mutation_score: float = 0.0
    total_duration_seconds: float = 0.0
    baseline_duration_seconds: float = 0.0
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @property
    def accounted(self) -> int:
        """Number of mutations accounted for by the outcome counters."""
        return sum(
            getattr(self, counter)
            for counter in STATUS_COUNTER_FIELDS.values()
        )

    @property
    def executed(self) -> int:
        """Mutations that were run, i.e. everything except the skipped ones."""
        return self.accounted - self.skipped

    @property
    def scored(self) -> int:
        """Denominator of the mutation score: killed + survived.

        Outcomes that do not show whether the test suite detected the
        mutant (timeout, error, invalid, incompetent, inconclusive,
        equivalent candidate) and outcomes that were never run (skipped)
        are excluded from the denominator and reported separately.
        """
        return self.killed + self.survived

    @property
    def excluded(self) -> int:
        """Mutations excluded from the mutation score's denominator."""
        return self.accounted - self.scored

    @property
    def detection_rate(self) -> float:
        """Percentage of scored mutants that the test suite killed."""
        if self.scored == 0:
            return 0.0
        return self.killed / self.scored * 100

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_mutations": self.total_mutations,
            "killed": self.killed,
            "survived": self.survived,
            "timeout": self.timeout,
            "error": self.error,
            "invalid": self.invalid,
            "skipped": self.skipped,
            "incompetent": self.incompetent,
            "inconclusive": self.inconclusive,
            "equivalent_candidate": self.equivalent_candidate,
            "mutation_score": self.mutation_score,
            "detection_rate": self.detection_rate,
            "scored_mutations": self.scored,
            "excluded_mutations": self.excluded,
            "total_duration_seconds": self.total_duration_seconds,
            "baseline_duration_seconds": self.baseline_duration_seconds,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


@dataclass
class MutationTestConfig:
    """Configuration for mutation testing."""

    source_dirs: list[Path] = field(default_factory=list)
    test_command: str = "python -m pytest"
    test_args: list[str] = field(default_factory=list)
    timeout_seconds: int = 60
    max_mutations: int | None = None
    exclude_patterns: list[str] = field(default_factory=list)
    operators: list[str] | None = None  # None = use all available
    baseline_timeout_seconds: int = 120
    parallel_workers: int = 1
    workspace_dir: Path | None = None
    max_total_duration_seconds: int = 1800

    def to_cosmic_ray_config(self) -> dict[str, Any]:
        """Convert to Cosmic Ray compatible config dict."""
        return {
            "timeout": self.timeout_seconds,
            "test_command": self.test_command,
            "test_args": self.test_args,
            "baseline_timeout": self.baseline_timeout_seconds,
            "exclude_modules": self.exclude_patterns,
        }
