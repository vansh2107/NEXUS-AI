"""Source-to-test relationship analysis."""

from pathlib import Path

from nexus_ai.analysis.models import (
    FindingConfidence,
    RelationshipType,
    SourceFile,
    SourceTestRelationship,
    TestFile,
)


def analyze_relationships(
    source_files: list[SourceFile], test_files: list[TestFile]
) -> list[SourceTestRelationship]:
    """Analyze relationships between source and test files."""
    relationships = []

    # Build lookup maps
    source_by_module = {sf.module_name: sf for sf in source_files}

    for test_file in test_files:
        # Analyze imports in test file to find source relationships.
        # A copy is used so function-level imports are not appended to the
        # TestFile's own list, which would corrupt it for later consumers.
        test_imports = list(test_file.imports)

        # Also check function-level imports
        for test_func in test_file.functions:
            test_imports.extend(test_func.imports)

        # Find source modules referenced by test file
        referenced_sources = set()

        for imp in test_imports:
            # Check direct module match
            if imp in source_by_module:
                referenced_sources.add(imp)
                continue

            # Check if import is from a source module (e.g., mypkg.calculator -> mypkg)
            parts = imp.split(".")
            for i in range(len(parts), 0, -1):
                potential_module = ".".join(parts[:i])
                if potential_module in source_by_module:
                    referenced_sources.add(potential_module)
                    break

        # Also check test file name patterns
        test_module_name = _test_file_to_module_name(test_file.relative_path)
        source_module_name = _source_file_from_test_name(test_module_name)

        if source_module_name and source_module_name in source_by_module:
            referenced_sources.add(source_module_name)

        # Create relationships
        for source_module in referenced_sources:
            source_file = source_by_module[source_module]
            relationship = _create_relationship(
                source_file, test_file, test_imports, source_module_name
            )
            relationships.append(relationship)

        # Check for test files without clear source relationships
        if not referenced_sources and test_file.functions:
            # Try heuristic matching based on directory structure
            heuristic_source = _find_heuristic_source(test_file, source_files)
            if heuristic_source:
                relationship = SourceTestRelationship(
                    source_module=heuristic_source.module_name,
                    test_module=test_module_name,
                    relationship_type=RelationshipType.HEURISTIC,
                    evidence=[f"Directory structure proximity: {heuristic_source.relative_path}"],
                    confidence=FindingConfidence.LOW,
                )
                relationships.append(relationship)
            else:
                relationship = SourceTestRelationship(
                    source_module="unknown",
                    test_module=test_module_name,
                    relationship_type=RelationshipType.UNKNOWN,
                    evidence=["No import references found", "No naming convention match"],
                    confidence=FindingConfidence.LOW,
                )
                relationships.append(relationship)

    return relationships


def _test_file_to_module_name(relative_path: Path) -> str:
    """Convert test file path to module name."""
    # Remove .py extension
    if relative_path.suffix == ".py":
        relative_path = relative_path.with_suffix("")
    # Convert path separators to dots
    return ".".join(relative_path.parts)


def _source_file_from_test_name(test_module_name: str) -> str | None:
    """Guess source module name from test module name."""
    # Remove test_ prefix or _test suffix
    parts = test_module_name.split(".")
    if not parts:
        return None

    last_part = parts[-1]
    if last_part.startswith("test_"):
        source_name = last_part[5:]  # Remove "test_"
    elif last_part.endswith("_test"):
        source_name = last_part[:-5]  # Remove "_test"
    else:
        return None

    return ".".join([*parts[:-1], source_name])


def _find_heuristic_source(
    test_file: TestFile, source_files: list[SourceFile]
) -> SourceFile | None:
    """Find source file using heuristic matching."""
    test_path = test_file.relative_path

    # Check if test is in tests/ directory and source in src/ or root
    test_parts = test_path.parts

    # Look for corresponding source in src/ layout
    if "tests" in test_parts:
        test_idx = test_parts.index("tests")
        # Get the part after tests/
        if test_idx + 1 < len(test_parts):
            test_subpath = test_parts[test_idx + 1 :]
            # Try to find matching source
            for source in source_files:
                source_parts = source.relative_path.parts
                if "src" in source_parts:
                    src_idx = source_parts.index("src")
                    if src_idx + 1 < len(source_parts):
                        source_subpath = source_parts[src_idx + 1 :]
                        # Check if they share a common prefix
                        if _paths_share_prefix(source_subpath, test_subpath):
                            return source

    # Look for flat layout matching
    for source in source_files:
        if _paths_share_prefix(source.relative_path.parts, test_path.parts):
            return source

    return None


def _paths_share_prefix(path1: tuple[str, ...], path2: tuple[str, ...]) -> bool:
    """Check if two paths share a meaningful prefix."""
    # Compare first non-test/src parts
    clean1 = [p for p in path1 if p not in ("tests", "test", "src")]
    clean2 = [p for p in path2 if p not in ("tests", "test", "src")]

    if not clean1 or not clean2:
        return False

    return clean1[0] == clean2[0]


def _create_relationship(
    source_file: SourceFile,
    test_file: TestFile,
    test_imports: list[str],
    naming_match: str | None,
) -> SourceTestRelationship:
    """Create a relationship with appropriate type and evidence."""
    evidence = []
    confidence = FindingConfidence.MEDIUM
    rel_type = RelationshipType.HEURISTIC

    # Check for direct import evidence
    direct_imports = [imp for imp in test_imports if imp.startswith(source_file.module_name)]
    if direct_imports:
        evidence.append(f"Direct imports: {', '.join(direct_imports[:3])}")
        rel_type = RelationshipType.CONFIRMED
        confidence = FindingConfidence.HIGH

    # Check for naming convention match
    if naming_match and naming_match == source_file.module_name:
        evidence.append(f"Naming convention match: {naming_match}")
        if rel_type == RelationshipType.HEURISTIC:
            rel_type = RelationshipType.CONFIRMED
            confidence = FindingConfidence.HIGH

    # Check for specific function/class references
    for test_func in test_file.functions:
        for source_func in source_file.functions:
            if source_func in test_func.name or test_func.name.endswith(f"_{source_func}"):
                evidence.append(f"Function name reference: {source_func}")
                if rel_type == RelationshipType.HEURISTIC:
                    rel_type = RelationshipType.CONFIRMED

    if not evidence:
        evidence.append("No direct evidence found")

    return SourceTestRelationship(
        source_module=source_file.module_name,
        test_module=_test_file_to_module_name(test_file.relative_path),
        relationship_type=rel_type,
        evidence=evidence,
        confidence=confidence,
    )
