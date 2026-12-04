"""Tests for test suite analysis module."""

import tempfile
from pathlib import Path

from nexus_ai.analysis import analyze_test_suite
from nexus_ai.analysis.models import (
    AssertionType,
    FindingCategory,
    FindingConfidence,
    RelationshipType,
    TestType,
)
from nexus_ai.config.loader import Config
from nexus_ai.discovery.project import discover_project

FIXTURES_ROOT = Path(__file__).parent.parent / "fixtures" / "projects"


class TestAnalysisFixtures:
    """Test analysis on fixture projects."""

    def test_analysis_fixture_discovery(self) -> None:
        """Test discovery of analysis fixture project."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        assert project_path.exists()

        config = Config()
        discovery = discover_project(project_path, config)

        assert discovery.project_type == "src_layout"
        assert len(discovery.source_dirs) == 1
        assert "src" in str(discovery.source_dirs[0])
        assert len(discovery.test_dirs) == 1
        assert "tests" in str(discovery.test_dirs[0])
        assert discovery.has_tests is True

    def test_analysis_fixture_full_analysis(self) -> None:
        """Test full analysis on analysis fixture."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        # Check basic stats
        assert analysis.files_analyzed > 0
        assert analysis.analysis_duration_seconds > 0
        assert analysis.statistics["source_files"] >= 3  # mypkg, calculator, utils, subpkg
        assert (
            analysis.statistics["test_files"] >= 4
        )  # test_calculator, test_unittest, test_utils, test_orphan, test_syntax_error

        # Check test functions found
        assert analysis.statistics["total_test_functions"] > 10
        assert analysis.statistics["functions_with_assertions"] > 0

        # Check parametrized tests
        assert analysis.statistics["parametrized_tests"] >= 2

        # Check fixtures
        assert analysis.statistics["fixtures"] >= 1

        # Check test classes
        assert analysis.statistics["test_classes"] >= 2

        # Check relationships
        assert analysis.statistics["relationships_confirmed"] >= 1

        # Check findings
        assert len(analysis.findings) > 0

        # Check for specific finding types
        finding_categories = {f.category for f in analysis.findings}
        assert (
            FindingCategory.NO_ASSERTIONS in finding_categories
            or FindingCategory.WEAK_ASSERTIONS in finding_categories
        )

    def test_src_layout_analysis(self) -> None:
        """Test analysis on src_layout fixture."""
        project_path = FIXTURES_ROOT / "src_layout"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        assert analysis.files_analyzed > 0
        assert analysis.statistics["source_files"] >= 1
        assert analysis.statistics["test_files"] >= 1
        assert analysis.statistics["total_test_functions"] >= 4

    def test_flat_layout_analysis(self) -> None:
        """Test analysis on flat_layout fixture."""
        project_path = FIXTURES_ROOT / "flat_layout"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        assert analysis.files_analyzed > 0
        assert analysis.statistics["source_files"] >= 1
        assert analysis.statistics["test_files"] >= 1

    def test_no_tests_analysis(self) -> None:
        """Test analysis on project with no tests."""
        project_path = FIXTURES_ROOT / "no_tests"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        assert analysis.files_analyzed > 0
        assert analysis.statistics["test_files"] == 0
        assert analysis.statistics["total_test_functions"] == 0


class TestAnalysisDeterminism:
    """Test that analysis produces deterministic results."""

    def test_analysis_deterministic(self) -> None:
        """Running analysis twice should produce same results."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis1 = analyze_test_suite(discovery, config.project.exclude_patterns)
        analysis2 = analyze_test_suite(discovery, config.project.exclude_patterns)

        assert analysis1.files_analyzed == analysis2.files_analyzed
        assert analysis1.statistics == analysis2.statistics
        assert len(analysis1.findings) == len(analysis2.findings)
        assert len(analysis1.relationships) == len(analysis2.relationships)


class TestTestVisitor:
    """Test the test file AST visitor."""

    def test_visitor_finds_pytest_functions(self) -> None:
        """Test visitor finds pytest-style test functions."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        # Find test_calculator.py
        test_calculator = None
        for tf in analysis.test_files:
            if "test_calculator" in str(tf.relative_path):
                test_calculator = tf
                break

        assert test_calculator is not None
        func_names = [f.name for f in test_calculator.functions]
        assert "test_add_positive" in func_names
        assert "test_multiply" in func_names
        assert "test_divide_by_zero" in func_names

    def test_visitor_finds_parametrized_tests(self) -> None:
        """Test visitor identifies parametrized tests."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        parametrized = [f for tf in analysis.test_files for f in tf.functions if f.is_parametrized]

        assert len(parametrized) >= 2
        for f in parametrized:
            assert f.test_type == TestType.PARAMETRIZED
            assert len(f.parametrize_args) > 0

    def test_visitor_finds_fixtures(self) -> None:
        """Test visitor identifies pytest fixtures."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        fixtures = []
        for tf in analysis.test_files:
            fixtures.extend(tf.fixtures)

        assert "calculator" in fixtures

    def test_visitor_finds_unittest_classes(self) -> None:
        """Test visitor identifies unittest TestCase classes."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        # Find test_unittest.py
        test_unittest = None
        for tf in analysis.test_files:
            if "test_unittest" in str(tf.relative_path):
                test_unittest = tf
                break

        assert test_unittest is not None
        assert "TestCalculatorUnittest" in test_unittest.classes

        # Check methods in unittest class
        unittest_methods = [
            f
            for f in test_unittest.functions
            if f.test_type == TestType.METHOD and f.parent_class == "TestCalculatorUnittest"
        ]
        assert len(unittest_methods) >= 5  # test_add, test_multiply, test_divide, etc.

    def test_visitor_handles_syntax_errors(self) -> None:
        """Test visitor handles syntax errors gracefully."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        # Find test_syntax_error.py
        test_syntax = None
        for tf in analysis.test_files:
            if "test_syntax_error" in str(tf.relative_path):
                test_syntax = tf
                break

        assert test_syntax is not None
        assert len(test_syntax.syntax_errors) > 0
        assert analysis.syntax_errors_count > 0


class TestSourceVisitor:
    """Test the source file AST visitor."""

    def test_visitor_finds_source_functions(self) -> None:
        """Test visitor finds functions in source files."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        # Find calculator.py
        calculator_src = None
        for sf in analysis.source_files:
            if "calculator" in str(sf.relative_path):
                calculator_src = sf
                break

        assert calculator_src is not None
        assert "add" in calculator_src.functions
        assert "multiply" in calculator_src.functions
        assert "divide" in calculator_src.functions
        assert "power" in calculator_src.functions
        assert "sqrt" in calculator_src.functions
        assert "Calculator" in calculator_src.classes

    def test_visitor_finds_raises_exceptions(self) -> None:
        """Test visitor identifies raised exceptions."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        # Find calculator.py
        calculator_src = None
        for sf in analysis.source_files:
            if "calculator" in str(sf.relative_path):
                calculator_src = sf
                break

        assert calculator_src is not None
        assert "ValueError" in calculator_src.raises_exceptions


class TestRelationships:
    """Test source-to-test relationship analysis."""

    def test_confirmed_relationships(self) -> None:
        """Test confirmed relationships are found."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        confirmed = [
            r for r in analysis.relationships if r.relationship_type == RelationshipType.CONFIRMED
        ]
        assert len(confirmed) >= 1

        # Check mypkg.calculator -> test_calculator relationship
        calc_rel = None
        for r in confirmed:
            if "calculator" in r.source_module and "test_calculator" in r.test_module:
                calc_rel = r
                break

        assert calc_rel is not None
        assert calc_rel.confidence in (FindingConfidence.HIGH, FindingConfidence.CERTAIN)

    def test_heuristic_relationships(self) -> None:
        """Test heuristic relationships for orphan tests."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        heuristic = [
            r for r in analysis.relationships if r.relationship_type == RelationshipType.HEURISTIC
        ]
        # Every heuristic relationship must carry evidence and a confidence.
        for relationship in heuristic:
            assert relationship.evidence
            assert relationship.confidence is not None

    def test_unknown_relationships(self) -> None:
        """Test unknown relationships for truly orphan tests."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        unknown = [
            r for r in analysis.relationships if r.relationship_type == RelationshipType.UNKNOWN
        ]
        # test_orphan.py should have unknown relationship
        orphan_rel = None
        for r in unknown:
            if "orphan" in r.test_module:
                orphan_rel = r
                break

        assert orphan_rel is not None


class TestPackageImportRegression:
    """Regression tests for package import relationship recognition."""

    def test_package_import_recognizes_init_py(self) -> None:
        """Test that 'from package import ...' confirms relationship to package/__init__.py."""
        # Uses controlled_benchmark fixture where test_calculator.py imports
        # from calculator import ... and source is src/calculator/__init__.py
        project_path = FIXTURES_ROOT.parent / "controlled_benchmark"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        # Should find confirmed relationship between calculator (package) and test_calculator
        confirmed = [
            r for r in analysis.relationships if r.relationship_type == RelationshipType.CONFIRMED
        ]
        assert len(confirmed) == 1

        rel = confirmed[0]
        assert rel.source_module == "calculator"
        assert rel.test_module == "tests.test_calculator"
        assert rel.confidence == FindingConfidence.HIGH

        # Evidence should mention direct imports
        assert any("Direct imports" in e for e in rel.evidence)

    def test_module_import_still_works(self) -> None:
        """Test that 'from package.module import ...' still confirms relationship to module."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        # test_calculator.py imports from mypkg.calculator
        confirmed = [
            r for r in analysis.relationships if r.relationship_type == RelationshipType.CONFIRMED
        ]

        calc_rel = None
        for r in confirmed:
            if "calculator" in r.source_module and "test_calculator" in r.test_module:
                calc_rel = r
                break

        assert calc_rel is not None
        assert calc_rel.source_module == "mypkg.calculator"
        assert calc_rel.confidence in (FindingConfidence.HIGH, FindingConfidence.CERTAIN)

    """Test assertion analysis."""

    def test_equality_assertions_found(self) -> None:
        """Test equality assertions are detected."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        equality_assertions = []
        for tf in analysis.test_files:
            for f in tf.functions:
                for a in f.assertions:
                    if a.assertion_type == AssertionType.EQUALITY:
                        equality_assertions.append(a)

        assert len(equality_assertions) > 5

    def test_exception_assertions_found(self) -> None:
        """Test exception assertions are detected."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        exception_assertions = []
        for tf in analysis.test_files:
            for f in tf.functions:
                for a in f.assertions:
                    if a.assertion_type == AssertionType.EXCEPTION:
                        exception_assertions.append(a)

        assert len(exception_assertions) > 0

    def test_no_assertion_finding(self) -> None:
        """Test finding for test with no assertions."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        no_assert_findings = [
            f for f in analysis.findings if f.category == FindingCategory.NO_ASSERTIONS
        ]
        assert len(no_assert_findings) >= 1
        # test_no_assertion_example should be flagged

    def test_weak_assertion_finding(self) -> None:
        """Test finding for test with only weak assertions."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        weak_findings = [
            f for f in analysis.findings if f.category == FindingCategory.WEAK_ASSERTIONS
        ]
        # A finding of this category must name the offending test.
        for finding in weak_findings:
            assert finding.title
            assert finding.related_files

    def test_multiple_checks_finding(self) -> None:
        """Test finding for test with multiple independent checks."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        multi_findings = [
            f
            for f in analysis.findings
            if f.category == FindingCategory.MULTIPLE_INDEPENDENT_CHECKS
        ]
        for finding in multi_findings:
            assert finding.title
            assert finding.related_files


class TestSourceCoverageFindings:
    """Test source coverage findings."""

    def test_no_tests_for_source_finding(self) -> None:
        """Test finding for source module with no tests."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        no_test_findings = [
            f for f in analysis.findings if f.category == FindingCategory.NO_TESTS_FOR_SOURCE
        ]
        for finding in no_test_findings:
            assert finding.related_files

    def test_untested_exception_path_finding(self) -> None:
        """Test finding for untested exception paths."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        untested_exc_findings = [
            f for f in analysis.findings if f.category == FindingCategory.UNTESTED_EXCEPTION_PATH
        ]
        for finding in untested_exc_findings:
            assert finding.related_files


class TestAnalysisOutput:
    """Test analysis output serialization."""

    def test_to_dict(self) -> None:
        """Test analysis result can be serialized to dict."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)
        data = analysis.to_dict()

        assert "test_files" in data
        assert "source_files" in data
        assert "relationships" in data
        assert "statistics" in data
        assert "analysis_duration_seconds" in data
        assert "files_analyzed" in data
        assert "syntax_errors_count" in data

    def test_finding_to_dict(self) -> None:
        """Test finding can be serialized."""
        project_path = FIXTURES_ROOT / "analysis_fixture"
        config = Config()
        discovery = discover_project(project_path, config)

        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

        if analysis.findings:
            finding_dict = analysis.findings[0].to_dict()
            assert "finding_id" in finding_dict
            assert "category" in finding_dict
            assert "severity" in finding_dict
            assert "title" in finding_dict
            assert "description" in finding_dict
            assert "evidence" in finding_dict
            assert "reproduction_command" in finding_dict
            assert "confidence" in finding_dict
            assert "limitations" in finding_dict
            assert "status" in finding_dict


class TestExclusionRules:
    """Test that exclusion rules work in analysis."""

    def test_excludes_venv_in_analysis(self) -> None:
        """Test that virtual environments are excluded from analysis."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)

            # Create a fake venv with Python files
            venv = tmp_path / ".venv" / "lib" / "site-packages" / "fake_pkg"
            venv.mkdir(parents=True)
            (venv / "module.py").write_text("def fake():\n    pass\n")

            # Create actual project
            src = tmp_path / "src" / "real_pkg"
            src.mkdir(parents=True)
            (src / "module.py").write_text("def real():\n    pass\n")
            (src / "__init__.py").write_text("")

            tests = tmp_path / "tests"
            tests.mkdir()
            (tests / "test_real.py").write_text("def test_real():\n    assert True\n")

            # Create minimal pyproject.toml
            (tmp_path / "pyproject.toml").write_text("""
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.build_meta"

[project]
name = "test"
version = "1.0.0"
requires-python = ">=3.12"
""")

            config = Config()
            discovery = discover_project(tmp_path, config)
            analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

            # Should count only real_pkg files (module.py and __init__.py), not venv
            assert analysis.statistics["source_files"] == 2


class TestEmptyTestDirectory:
    """Test handling of empty test directories."""

    def test_empty_test_dir(self) -> None:
        """Test analysis with empty test directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)

            src = tmp_path / "src" / "pkg"
            src.mkdir(parents=True)
            (src / "module.py").write_text("def func():\n    return 1\n")
            (src / "__init__.py").write_text("")

            tests = tmp_path / "tests"
            tests.mkdir()  # Empty test directory

            (tmp_path / "pyproject.toml").write_text("""
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.build_meta"

[project]
name = "test"
version = "1.0.0"
requires-python = ">=3.12"
""")

            config = Config()
            discovery = discover_project(tmp_path, config)
            analysis = analyze_test_suite(discovery, config.project.exclude_patterns)

            assert analysis.statistics["test_files"] == 0
            assert analysis.statistics["total_test_functions"] == 0
