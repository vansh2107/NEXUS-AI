"""Outcome classifier for mutation testing results."""

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from nexus_ai.mutation.models import MutationResult, MutationStatus


class TestFailureType(str, Enum):
    """Classification of test failure types."""

    ASSERTION_FAILURE = "assertion_failure"
    COLLECTION_ERROR = "collection_error"
    IMPORT_ERROR = "import_error"
    SYNTAX_ERROR = "syntax_error"
    INFRASTRUCTURE_ERROR = "infrastructure_error"
    UNKNOWN = "unknown"


@dataclass
class ClassifiedOutcome:
    """Classified mutation outcome with evidence."""

    status: MutationStatus
    failure_type: TestFailureType
    evidence: list[str]
    confidence: float  # 0.0 to 1.0
    raw_output: str
    exit_code: int
    duration_seconds: float


class OutcomeClassifier:
    """Classifies mutation test outcomes into semantic categories."""

    # Patterns for different failure types. Declared as tuples so the shared
    # class-level data cannot be mutated by an instance.
    ASSERTION_PATTERNS = (
        r"assert\s+.*\s*==\s*.*",
        r"AssertionError",
        r"assert\s+\w+\s*(==|!=|<|>|<=|>=)\s*\w+",
        r"Expected:.*Actual:",
        r"assert\s+\w+\s+is\s+(True|False|None)",
    )

    COLLECTION_PATTERNS = (
        # NOTE: a bare "collected N items" is pytest's normal startup line and
        # appears in every successful run, so it must NOT be treated as a
        # collection error. Only an explicit collection failure counts.
        r"ERROR collecting",
        r"ERRORS collecting",
        r"error collecting",
        r"errors? while collecting",
        r"ImportError while collecting",
        r"ModuleNotFoundError",
        r"no tests ran",
        r"collected\s+\d+\s+items.*(?:error|ERROR)",
    )

    IMPORT_PATTERNS = (
        r"ImportError:",
        r"ModuleNotFoundError:",
        r"cannot import name",
        r"No module named",
        r"ImportError while loading",
    )

    SYNTAX_PATTERNS = (
        r"SyntaxError:",
        r"IndentationError:",
        r"TabError:",
        r"invalid syntax",
    )

    INFRASTRUCTURE_PATTERNS = (
        r"PermissionError:",
        r"OSError:",
        r"ConnectionError:",
        r"TimeoutError:",
        r"Resource temporarily unavailable",
        r"disk full",
        r"no space left",
        r"Segmentation fault",
        r"Killed",
        r"Out of memory",
        r"MemoryError",
    )

    def __init__(self) -> None:
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        """Compile regex patterns for performance."""
        self.assertion_re = [
            re.compile(p, re.IGNORECASE | re.MULTILINE) for p in self.ASSERTION_PATTERNS
        ]
        self.collection_re = [
            re.compile(p, re.IGNORECASE | re.MULTILINE) for p in self.COLLECTION_PATTERNS
        ]
        self.import_re = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in self.IMPORT_PATTERNS]
        self.syntax_re = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in self.SYNTAX_PATTERNS]
        self.infra_re = [
            re.compile(p, re.IGNORECASE | re.MULTILINE) for p in self.INFRASTRUCTURE_PATTERNS
        ]

    def classify(
        self, result: MutationResult, mutation_source: Path | None = None
    ) -> ClassifiedOutcome:
        """Classify a mutation result into semantic outcome."""
        output = result.test_output
        exit_code = result.exit_code
        status = result.status

        # Handle timeout
        if status == MutationStatus.TIMEOUT or exit_code == -1:
            return ClassifiedOutcome(
                status=MutationStatus.TIMEOUT,
                failure_type=TestFailureType.INFRASTRUCTURE_ERROR,
                evidence=["Test execution timed out"],
                confidence=0.95,
                raw_output=output,
                exit_code=exit_code,
                duration_seconds=result.duration_seconds,
            )

        # Handle baseline errors (no mutation applied)
        if status == MutationStatus.ERROR and not output:
            return ClassifiedOutcome(
                status=MutationStatus.ERROR,
                failure_type=TestFailureType.INFRASTRUCTURE_ERROR,
                evidence=["No test output captured"],
                confidence=0.5,
                raw_output=output,
                exit_code=exit_code,
                duration_seconds=result.duration_seconds,
            )

        # Classify by failure type
        failure_type = self._classify_failure_type(output)

        # Determine final status based on exit code and failure type
        final_status = self._determine_status(status, exit_code, failure_type, output)

        # Build evidence
        evidence = self._build_evidence(output, failure_type, exit_code)

        # Calculate confidence
        confidence = self._calculate_confidence(failure_type, exit_code, output)

        return ClassifiedOutcome(
            status=final_status,
            failure_type=failure_type,
            evidence=evidence,
            confidence=confidence,
            raw_output=output,
            exit_code=exit_code,
            duration_seconds=result.duration_seconds,
        )

    def _classify_failure_type(self, output: str) -> TestFailureType:
        """Classify the type of test failure from output."""
        # Check for infrastructure errors first (highest priority)
        for pattern in self.infra_re:
            if pattern.search(output):
                return TestFailureType.INFRASTRUCTURE_ERROR

        # Check for syntax errors
        for pattern in self.syntax_re:
            if pattern.search(output):
                return TestFailureType.SYNTAX_ERROR

        # Check for import errors
        for pattern in self.import_re:
            if pattern.search(output):
                return TestFailureType.IMPORT_ERROR

        # Check for collection errors
        for pattern in self.collection_re:
            if pattern.search(output):
                return TestFailureType.COLLECTION_ERROR

        # Check for assertion failures
        for pattern in self.assertion_re:
            if pattern.search(output):
                return TestFailureType.ASSERTION_FAILURE

        return TestFailureType.UNKNOWN

    def _determine_status(
        self,
        original_status: MutationStatus,
        exit_code: int,
        failure_type: TestFailureType,
        output: str,
    ) -> MutationStatus:
        """Determine the final mutation status based on classification."""
        # If already classified as timeout/error by runner, respect that
        if original_status in (MutationStatus.TIMEOUT, MutationStatus.ERROR):
            # But upgrade ERROR to more specific if we can
            if (
                original_status == MutationStatus.ERROR
                and failure_type == TestFailureType.ASSERTION_FAILURE
            ):
                return MutationStatus.KILLED
            if (
                original_status == MutationStatus.ERROR
                and failure_type == TestFailureType.INFRASTRUCTURE_ERROR
            ):
                return (
                    MutationStatus.INCONCLUSIVE
                    if MutationStatus.INCONCLUSIVE in MutationStatus.__members__.values()
                    else MutationStatus.ERROR
                )
            return original_status

        # Exit code 0 = tests passed = mutation survived
        if exit_code == 0:
            return MutationStatus.SURVIVED

        # Non-zero exit code with assertion failure = killed
        if failure_type == TestFailureType.ASSERTION_FAILURE:
            return MutationStatus.KILLED

        # Import/collection/syntax errors = incompetent (mutation made code invalid)
        if failure_type in (
            TestFailureType.IMPORT_ERROR,
            TestFailureType.COLLECTION_ERROR,
            TestFailureType.SYNTAX_ERROR,
        ):
            return MutationStatus.INCOMPETENT

        # Infrastructure errors = inconclusive
        if failure_type == TestFailureType.INFRASTRUCTURE_ERROR:
            return MutationStatus.INCONCLUSIVE

        # Unknown failures = error
        return MutationStatus.ERROR

    def _build_evidence(
        self, output: str, failure_type: TestFailureType, exit_code: int
    ) -> list[str]:
        """Build evidence list from output."""
        evidence = []

        # Extract relevant lines
        lines = output.split("\n")
        for raw_line in lines[-20:]:  # Last 20 lines usually have the failure
            line = raw_line.strip()
            if line and any(
                keyword in line.lower()
                for keyword in ["error", "fail", "assert", "traceback", "exception"]
            ):
                evidence.append(line)

        # Add failure type
        evidence.insert(0, f"Failure type: {failure_type.value}")
        evidence.insert(1, f"Exit code: {exit_code}")

        return evidence[:10]  # Limit evidence

    def _calculate_confidence(
        self, failure_type: TestFailureType, exit_code: int, output: str
    ) -> float:
        """Calculate classification confidence."""
        if failure_type == TestFailureType.ASSERTION_FAILURE:
            return 0.95
        elif failure_type == TestFailureType.INFRASTRUCTURE_ERROR:
            return 0.85
        elif failure_type in (TestFailureType.IMPORT_ERROR, TestFailureType.SYNTAX_ERROR):
            return 0.90
        elif failure_type == TestFailureType.COLLECTION_ERROR:
            return 0.80
        elif exit_code == 0:
            return 0.95  # Survived
        else:
            return 0.50


# Extend MutationStatus with INCONCLUSIVE and EQUIVALENT_CANDIDATE
def extend_mutation_status() -> None:
    """Add missing status values to MutationStatus if not present."""
    from nexus_ai.mutation.models import MutationStatus

    # Check if already extended
    if hasattr(MutationStatus, "INCONCLUSIVE"):
        return

    # We need to recreate the enum with additional values
    # This is a workaround since we can't modify the enum after creation
    return


class ExtendedMutationStatus(str, Enum):
    """Extended mutation status with all required categories."""

    KILLED = "killed"
    SURVIVED = "survived"
    TIMEOUT = "timeout"
    ERROR = "error"
    INVALID = "invalid"
    SKIPPED = "skipped"
    INCOMPETENT = "incompetent"
    INCONCLUSIVE = "inconclusive"
    EQUIVALENT_CANDIDATE = "equivalent_candidate"

    @classmethod
    def from_base(cls, base_status: MutationStatus) -> "ExtendedMutationStatus":
        """Convert base status to extended."""
        mapping = {
            MutationStatus.KILLED: cls.KILLED,
            MutationStatus.SURVIVED: cls.SURVIVED,
            MutationStatus.TIMEOUT: cls.TIMEOUT,
            MutationStatus.ERROR: cls.ERROR,
            MutationStatus.INVALID: cls.INVALID,
            MutationStatus.SKIPPED: cls.SKIPPED,
        }
        return mapping.get(base_status, cls.ERROR)


def create_classifier() -> OutcomeClassifier:
    """Factory function to create an outcome classifier."""
    return OutcomeClassifier()
