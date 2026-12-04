"""Assertion analysis for test quality assessment."""

from nexus_ai.analysis.models import (
    AssertionType,
    FindingCategory,
    FindingConfidence,
    FindingSeverity,
    SourceFile,
    SourceTestRelationship,
    TestFile,
    TestFinding,
    TestFunction,
)


def analyze_assertions(test_files: list[TestFile]) -> list[TestFinding]:
    """Analyze assertions in test functions and generate findings."""
    findings = []

    for test_file in test_files:
        for test_func in test_file.functions:
            # Skip skipped tests
            if test_func.is_skipped:
                continue

            func_findings = _analyze_test_function_assertions(test_file, test_func)
            findings.extend(func_findings)

    return findings


def _analyze_test_function_assertions(
    test_file: TestFile, test_func: TestFunction
) -> list[TestFinding]:
    """Analyze assertions for a single test function."""
    findings = []

    # Check for no assertions
    if not test_func.has_assertions():
        findings.append(
            TestFinding(
                finding_id=f"no-assertions-{test_file.relative_path}-{test_func.name}",
                category=FindingCategory.NO_ASSERTIONS,
                severity=FindingSeverity.HIGH,
                title=f"Test function '{test_func.name}' has no recognizable assertions",
                description=(
                    f"The test function '{test_func.name}' in {test_file.relative_path} "
                    f"contains no recognizable assertion statements. This may indicate "
                    f"an incomplete test or a test that relies on side effects."
                ),
                evidence={
                    "test_file": str(test_file.relative_path),
                    "test_function": test_func.name,
                    "function_type": test_func.test_type.value,
                    "decorators": test_func.decorators,
                    "fixtures_used": test_func.fixtures_used,
                },
                reproduction_command=f"Review test at {test_file.relative_path}:{test_func.position.line}",
                confidence=FindingConfidence.HIGH,
                limitations=(
                    "Static analysis cannot detect assertions made through side effects, "
                    "custom assertion helpers, or indirect verification patterns."
                ),
                analysis_method="AST-based assertion detection",
                related_files=[str(test_file.relative_path)],
            )
        )
        return findings

    # Check for only weak assertions
    if test_func.has_only_weak_assertions():
        findings.append(
            TestFinding(
                finding_id=f"weak-assertions-{test_file.relative_path}-{test_func.name}",
                category=FindingCategory.WEAK_ASSERTIONS,
                severity=FindingSeverity.MEDIUM,
                title=f"Test function '{test_func.name}' has only weak assertions",
                description=(
                    f"The test function '{test_func.name}' in {test_file.relative_path} "
                    f"contains only weak assertion types (boolean checks, truthiness tests). "
                    f"Consider adding more specific assertions (equality, exception, type checks)."
                ),
                evidence={
                    "test_file": str(test_file.relative_path),
                    "test_function": test_func.name,
                    "assertion_types": [a.assertion_type.value for a in test_func.assertions],
                    "assertion_count": len(test_func.assertions),
                },
                reproduction_command=f"Review test at {test_file.relative_path}:{test_func.position.line}",
                confidence=FindingConfidence.MEDIUM,
                limitations=(
                    "Boolean assertions may be appropriate for certain test scenarios. "
                    "Manual review recommended."
                ),
                analysis_method="AST-based assertion classification",
                related_files=[str(test_file.relative_path)],
            )
        )

    # Check for multiple independent checks
    if len(test_func.assertions) > 3:
        # Check if they're testing different things
        assertion_types = {a.assertion_type for a in test_func.assertions}
        if len(assertion_types) > 2:
            findings.append(
                TestFinding(
                    finding_id=f"multi-checks-{test_file.relative_path}-{test_func.name}",
                    category=FindingCategory.MULTIPLE_INDEPENDENT_CHECKS,
                    severity=FindingSeverity.LOW,
                    title=f"Test function '{test_func.name}' has multiple independent assertion types",
                    description=(
                        f"The test function '{test_func.name}' in {test_file.relative_path} "
                        f"contains {len(test_func.assertions)} assertions of {len(assertion_types)} "
                        f"different types. Consider splitting into focused tests for better "
                        f"failure isolation and readability."
                    ),
                    evidence={
                        "test_file": str(test_file.relative_path),
                        "test_function": test_func.name,
                        "assertion_count": len(test_func.assertions),
                        "assertion_types": [a.assertion_type.value for a in test_func.assertions],
                    },
                    reproduction_command=f"Review test at {test_file.relative_path}:{test_func.position.line}",
                    confidence=FindingConfidence.LOW,
                    limitations=(
                        "Multiple assertions in one test can be valid for testing "
                        "a single logical scenario with multiple aspects."
                    ),
                    analysis_method="AST-based assertion counting and classification",
                    related_files=[str(test_file.relative_path)],
                )
            )

    # Check for exception assertions without matching source raises
    exception_assertions = [
        a for a in test_func.assertions if a.assertion_type == AssertionType.EXCEPTION
    ]
    if exception_assertions:
        # This would be cross-referenced with source analysis in the main analyzer
        pass

    return findings


def analyze_source_coverage(
    source_files: list[SourceFile],
    test_files: list[TestFile],
    relationships: list[SourceTestRelationship],
) -> list[TestFinding]:
    """Analyze source coverage based on static evidence."""
    findings = []

    # Build test coverage map
    tested_modules = set()
    for rel in relationships:
        if rel.relationship_type.value in ("confirmed", "heuristic"):
            tested_modules.add(rel.source_module)

    for source_file in source_files:
        if source_file.module_name not in tested_modules and source_file.functions:
            findings.append(
                TestFinding(
                    finding_id=f"no-tests-{source_file.module_name}",
                    category=FindingCategory.NO_TESTS_FOR_SOURCE,
                    severity=FindingSeverity.MEDIUM,
                    title=f"Source module '{source_file.module_name}' has no identifiable tests",
                    description=(
                        f"The source module '{source_file.module_name}' ({source_file.relative_path}) "
                        f"contains {len(source_file.functions)} functions and {len(source_file.classes)} classes "
                        f"but no test files were found that import or reference it. "
                        f"This suggests the module may lack test coverage."
                    ),
                    evidence={
                        "source_module": source_file.module_name,
                        "source_file": str(source_file.relative_path),
                        "function_count": len(source_file.functions),
                        "class_count": len(source_file.classes),
                        "functions": source_file.functions[:10],
                        "classes": source_file.classes[:10],
                    },
                    reproduction_command=f"Check for tests in test directories for {source_file.relative_path}",
                    confidence=FindingConfidence.MEDIUM,
                    limitations=(
                        "Static analysis cannot detect tests that use dynamic imports, "
                        "string-based imports, or test the module indirectly through "
                        "higher-level integration tests. This is a heuristic indicator, "
                        "not a measure of actual runtime coverage."
                    ),
                    analysis_method="Static import and naming convention analysis",
                    related_files=[str(source_file.relative_path)],
                )
            )

        # Check for untested exception paths
        if source_file.raises_exceptions:
            # Find test functions that test exceptions
            exception_tested = False
            for test_file in test_files:
                for test_func in test_file.functions:
                    for assertion in test_func.assertions:
                        if assertion.assertion_type == AssertionType.EXCEPTION:
                            # Check if this test relates to this source module
                            if _test_relates_to_source(test_func, test_file, source_file):
                                exception_tested = True
                                break

            if not exception_tested and source_file.raises_exceptions:
                findings.append(
                    TestFinding(
                        finding_id=f"untested-exceptions-{source_file.module_name}",
                        category=FindingCategory.UNTESTED_EXCEPTION_PATH,
                        severity=FindingSeverity.MEDIUM,
                        title=f"Source module '{source_file.module_name}' raises exceptions but no exception tests found",
                        description=(
                            f"The source module '{source_file.module_name}' raises exceptions: "
                            f"{', '.join(set(source_file.raises_exceptions))}, but no test functions "
                            f"were found that explicitly test exception handling for this module."
                        ),
                        evidence={
                            "source_module": source_file.module_name,
                            "source_file": str(source_file.relative_path),
                            "raised_exceptions": list(set(source_file.raises_exceptions)),
                        },
                        reproduction_command=(
                            f"Add exception tests for {source_file.relative_path}"
                        ),
                        confidence=FindingConfidence.LOW,
                        limitations=(
                            "Exception tests may exist but use different patterns not detected "
                            "by static analysis, or exceptions may be tested indirectly."
                        ),
                        analysis_method="Static exception raise detection and assertion cross-reference",
                        related_files=[str(source_file.relative_path)],
                    )
                )

    return findings


def _test_relates_to_source(
    test_func: TestFunction, test_file: TestFile, source_file: SourceFile
) -> bool:
    """Check if a test function relates to a source file."""
    # Check imports
    for imp in test_func.imports:
        if imp.startswith(source_file.module_name):
            return True

    # Check function name
    for source_func in source_file.functions:
        if source_func in test_func.name:
            return True

    # Check class name
    for source_class in source_file.classes:
        if source_class in test_func.name:
            return True

    return False
