"""Regression tests for bugs found during the production-readiness audit.

Each test here pins down a specific defect that was fixed. They exist so a
future change cannot silently reintroduce the same failure.
"""

import ast
import os
import shlex
import sys
from pathlib import Path

import pytest

from nexus_ai.analysis.analyzer import _should_exclude
from nexus_ai.analysis.path_patterns import match_glob, matches_any_pattern
from nexus_ai.analysis.relationships import analyze_relationships
from nexus_ai.analysis.source_visitor import SourceFileVisitor
from nexus_ai.analysis.test_visitor import TestFileVisitor
from nexus_ai.config.loader import load_config
from nexus_ai.execution.limits import ExecutionResult
from nexus_ai.execution.subprocess_runner import (
    BaselineRunner,
    parse_pytest_output,
)
from nexus_ai.mutation.workspace import WorkspaceManager
from nexus_ai.reporting.json_report import _parse_pytest_results


class TestPackagedSchemas:
    """The installed wheel must ship the JSON schemas it validates against."""

    def test_schemas_are_inside_package(self) -> None:
        """Schemas must live under nexus_ai/schemas, not the SOURCE tree."""
        import nexus_ai

        package_root = Path(nexus_ai.__file__).parent
        schema_dir = package_root / "schemas"
        assert schema_dir.is_dir(), "packaged schemas directory missing"
        for name in ("config-v1.json", "report-v1.json", "report-v2.json"):
            assert (schema_dir / name).exists(), f"{name} missing from package"

    def test_config_schema_loads(self) -> None:
        """validate_config must find the packaged schema."""
        from nexus_ai.config.loader import Config
        from nexus_ai.config.schema import validate_config

        validate_config(Config())

    def test_schemas_match_source_of_truth(self) -> None:
        """The packaged copy must stay in sync with SOURCE/schemas."""
        import nexus_ai

        package_root = Path(nexus_ai.__file__).parent
        source_dir = package_root.parent.parent / "SOURCE" / "schemas"
        if not source_dir.is_dir():
            pytest.skip("SOURCE/schemas not available in this checkout")
        for name in ("config-v1.json", "report-v1.json", "report-v2.json"):
            packaged = (package_root / "schemas" / name).read_bytes()
            original = (source_dir / name).read_bytes()
            assert packaged == original, f"{name} differs from SOURCE/schemas"


class TestWorkspacePathResolution:
    """The mutation workspace must accept relative paths inside itself."""

    def test_artifact_dir_is_created(self, tmp_path: Path) -> None:
        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[tmp_path / "src"])
        manager.initialize()
        artifact_dir = manager.create_artifact_dir("mut-1")
        assert artifact_dir.exists()
        assert artifact_dir.name == "mut-1"

    def test_write_and_read_artifact(self, tmp_path: Path) -> None:
        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[tmp_path / "src"])
        manager.initialize()
        manager.write_artifact("mut-1", "output.txt", b"hello")
        assert manager.read_artifact("mut-1", "output.txt") == b"hello"

    def test_traversal_is_blocked(self, tmp_path: Path) -> None:
        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[tmp_path / "src"])
        manager.initialize()
        with pytest.raises(ValueError, match="traversal"):
            manager.get_workspace_path("../../etc/passwd")


class TestExcludePatterns:
    """`**` patterns must match at any directory depth."""

    @pytest.mark.parametrize(
        ("path", "pattern"),
        [
            ("a/__pycache__/x.py", "**/__pycache__/**"),
            ("a/b/__pycache__/x.py", "**/__pycache__/**"),
            ("a/b/c/__pycache__/d/x.py", "**/__pycache__/**"),
            ("src/.venv/lib/x.py", "**/.venv/**"),
            ("x/venv/a/b/c.py", "**/venv/**"),
        ],
    )
    def test_glob_excludes_at_depth(self, path: str, pattern: str) -> None:
        assert match_glob(Path(path), pattern) is True
        assert _should_exclude(Path(path), [pattern]) is True

    def test_non_matching_path_is_not_excluded(self) -> None:
        assert _should_exclude(Path("src/pkg/module.py"), ["**/__pycache__/**"]) is False

    def test_simple_name_pattern_matches_any_depth(self) -> None:
        assert matches_any_pattern(Path("a/build/x.py"), ["build"]) is True
        assert matches_any_pattern(Path("a/src/x.py"), ["build"]) is False


class TestPytestOutputParsing:
    """Only the final pytest summary may be reported as counts."""

    def test_mixed_summary(self) -> None:
        output = "collected 8 items\n\n3 failed, 2 passed, 1 skipped, 4 errors in 0.85s"
        parsed = parse_pytest_output(output)
        assert parsed["tests_collected"] == 8
        assert parsed["tests_passed"] == 2
        assert parsed["tests_failed"] == 3
        assert parsed["tests_skipped"] == 1
        assert parsed["tests_error"] == 4

    def test_all_passed(self) -> None:
        parsed = parse_pytest_output("collected 8 items\n\n8 passed in 0.12s")
        assert parsed["tests_passed"] == 8
        assert parsed["tests_failed"] == 0
        assert parsed["tests_collected"] == 8

    def test_progress_lines_are_ignored(self) -> None:
        """pytest prints '8 passed' per test; the summary line must win."""
        output = "collected 3 items\ntest_a FAILED\ntest_b PASSED\n\n1 failed, 2 passed in 0.30s"
        parsed = parse_pytest_output(output)
        assert parsed["tests_passed"] == 2
        assert parsed["tests_failed"] == 1

    def test_failed_run_does_not_report_a_passing_test(self) -> None:
        """A failing run with no parseable output must not claim a pass."""
        result = ExecutionResult(
            exit_code=1,
            stdout="",
            stderr="boom",
            duration_seconds=0.1,
            timed_out=False,
            stdout_truncated=False,
            stderr_truncated=False,
        )
        parsed = _parse_pytest_results(result)
        assert parsed["tests_passed"] == 0
        assert parsed["tests_error"] == 1


class TestCommandBuilding:
    """Quoted arguments must survive command parsing."""

    def test_quoted_argument_is_kept_whole(self) -> None:
        cmd = shlex.split('python -m pytest -k "test foo"', posix=os.name != "nt")
        assert cmd[-1] in ("test foo", '"test foo"')

    def test_empty_command_is_rejected(self) -> None:
        from nexus_ai.config.loader import Config
        from nexus_ai.discovery.project import DiscoveryResult
        from nexus_ai.discovery.python_env import PythonEnvironment
        from nexus_ai.discovery.test_config import TestFramework

        config = Config()
        config.test_execution.command = "   "
        python_env = PythonEnvironment(version="3.12.0", executable=sys.executable)
        framework = TestFramework(name="pytest")
        runner = BaselineRunner(
            config=config,
            discovery=DiscoveryResult(
                project_root=Path(),
                project_type="src_layout",
                python_env=python_env,
                test_framework=framework,
                source_dirs=[],
                test_dirs=[],
                config_files={},
                python_file_count=0,
                has_tests=False,
                warnings=[],
            ),
            python_env=python_env,
            test_framework=framework,
        )
        with pytest.raises(ValueError, match="empty"):
            runner._build_command()


class TestConfigLoading:
    """A missing --config file must not silently fall back to defaults."""

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            load_config(tmp_path / "does-not-exist.json")

    def test_none_uses_defaults(self) -> None:
        assert load_config(None) is not None


class TestRaiseAttribution:
    """Nested-function raises must not be double-counted."""

    def test_nested_raise_is_not_duplicated(self, tmp_path: Path) -> None:
        source = (
            "def outer():\n"
            "    def inner():\n"
            '        raise ValueError("inner")\n'
            '    raise KeyError("outer")\n'
        )
        path = tmp_path / "mod.py"
        path.write_text(source, encoding="utf-8")

        visitor = SourceFileVisitor(path, tmp_path)
        visitor.visit(ast.parse(source))
        result = visitor.finalize()

        assert result.raises_exceptions.count("ValueError") == 1
        assert result.raises_exceptions.count("KeyError") == 1

    def test_bare_raise_is_detected(self, tmp_path: Path) -> None:
        source = "def f():\n    raise ValueError\n"
        path = tmp_path / "mod.py"
        path.write_text(source, encoding="utf-8")

        visitor = SourceFileVisitor(path, tmp_path)
        visitor.visit(ast.parse(source))
        assert "ValueError" in visitor.finalize().raises_exceptions


class TestPytestMarkDetection:
    """`@pytest.mark.*` decorators must be recognised."""

    def test_mark_decorated_function_is_a_test(self, tmp_path: Path) -> None:
        source = "import pytest\n@pytest.mark.slow\ndef check():\n    pass\n"
        path = tmp_path / "test_marks.py"
        path.write_text(source, encoding="utf-8")

        visitor = TestFileVisitor(path, tmp_path)
        visitor.visit(ast.parse(source))
        result = visitor.finalize()

        assert [f.name for f in result.functions] == ["check"]
        assert result.functions[0].markers == ["slow"]

    def test_skip_marker_sets_skipped(self, tmp_path: Path) -> None:
        source = "import pytest\n@pytest.mark.skip\ndef check():\n    pass\n"
        path = tmp_path / "test_marks.py"
        path.write_text(source, encoding="utf-8")

        visitor = TestFileVisitor(path, tmp_path)
        visitor.visit(ast.parse(source))
        result = visitor.finalize()

        assert result.functions[0].is_skipped is True
        assert "skip" in result.functions[0].markers


class TestRelationshipAnalysisDoesNotMutateInput:
    """analyze_relationships must not modify the TestFile it is given."""

    def test_imports_are_not_polluted(self, tmp_path: Path) -> None:
        from nexus_ai.analysis.models import Position, TestFile, TestFunction

        test_file = TestFile(
            path=tmp_path / "test_x.py",
            relative_path=Path("tests/test_x.py"),
            imports=["mypkg"],
        )
        test_file.functions.append(
            TestFunction(
                name="test_x",
                file_path=tmp_path / "test_x.py",
                position=Position(line=1, column=0),
                imports=["mypkg.extra"],
            )
        )
        original = list(test_file.imports)

        analyze_relationships([], [test_file])

        assert test_file.imports == original


class TestArtifactPathTraversalIsBlocked:
    """Workspace artifact writes must not escape the workspace directory."""

    def test_execution_workspace_write_is_blocked(self, tmp_path: Path) -> None:
        from nexus_ai.execution.workspace import Workspace

        workspace = Workspace(base_dir=tmp_path)
        workspace.create()

        with pytest.raises(ValueError, match="traversal"):
            workspace.write_artifact("../escaped.txt", b"payload")

        assert not (tmp_path / "escaped.txt").exists()

    def test_execution_workspace_read_is_blocked(self, tmp_path: Path) -> None:
        from nexus_ai.execution.workspace import Workspace

        secret = tmp_path / "secret.txt"
        secret.write_bytes(b"secret")

        workspace = Workspace(base_dir=tmp_path)
        workspace.create()

        with pytest.raises(ValueError, match="traversal"):
            workspace.read_artifact("../secret.txt")

    def test_execution_workspace_absolute_path_is_blocked(self, tmp_path: Path) -> None:
        from nexus_ai.execution.workspace import Workspace

        workspace = Workspace(base_dir=tmp_path)
        workspace.create()
        outside = tmp_path / "outside.txt"

        with pytest.raises(ValueError, match="traversal"):
            workspace.write_artifact(str(outside), b"payload")

        assert not outside.exists()

    def test_execution_workspace_allows_nested_write(self, tmp_path: Path) -> None:
        from nexus_ai.execution.workspace import Workspace

        workspace = Workspace(base_dir=tmp_path)
        workspace.create()

        path = workspace.write_artifact("nested/dir/stdout.txt", b"ok")

        assert path.exists()
        assert path.read_bytes() == b"ok"
        assert str(path.resolve()).startswith(str(workspace.path.resolve()))

    def test_mutation_workspace_artifact_name_cannot_escape(self, tmp_path: Path) -> None:
        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[tmp_path / "src"])
        manager.initialize()

        # Three levels up from artifacts/<id>/ leaves the workspace.
        with pytest.raises(ValueError, match="traversal"):
            manager.write_artifact("mut-1", "../../../escaped.txt", b"payload")

        assert not (tmp_path / "escaped.txt").exists()

    def test_mutation_workspace_absolute_artifact_name_cannot_escape(self, tmp_path: Path) -> None:
        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[tmp_path / "src"])
        manager.initialize()

        outside = tmp_path / "outside.txt"
        with pytest.raises(ValueError, match="traversal"):
            manager.write_artifact("mut-1", str(outside), b"payload")

        assert not outside.exists()

    def test_mutation_workspace_still_writes_inside(self, tmp_path: Path) -> None:
        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[tmp_path / "src"])
        manager.initialize()

        manager.write_artifact("mut-1", "output.txt", b"hello")

        assert manager.read_artifact("mut-1", "output.txt") == b"hello"

    @pytest.mark.parametrize(
        "name",
        [
            "/tmp/nexus_evil/outside.txt",
            "C:/Windows/evil.txt",
            "C:\\Windows\\evil.txt",
        ],
    )
    def test_mutation_workspace_rejects_foreign_absolute_names(
        self, tmp_path: Path, name: str
    ) -> None:
        """An absolute name is rejected in either path syntax.

        The artifact name is untrusted input, so it is checked against
        both the POSIX and the Windows syntax. A POSIX absolute path is
        not absolute on Windows, and joining it to a prefix would turn it
        into a relative path there, so a name that is absolute on any
        platform must be rejected everywhere.
        """
        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[tmp_path / "src"])
        manager.initialize()

        with pytest.raises(ValueError, match="traversal"):
            manager.write_artifact("mut-1", name, b"payload")


class TestWorkspaceCleanupRespectsOwnership:
    """Cleanup must not delete a directory the user supplied."""

    def test_user_supplied_directory_survives_cleanup(self, tmp_path: Path) -> None:
        """A user directory that looks like ours must not be removed."""
        user_dir = tmp_path / "nexus_ai_workspace_USER_DATA"
        user_dir.mkdir()
        (user_dir / "session.db").write_bytes(b"important")

        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[], workspace_dir=user_dir)
        manager.cleanup()

        assert user_dir.exists()
        assert (user_dir / "session.db").read_bytes() == b"important"

    def test_self_created_directory_is_removed(self, tmp_path: Path) -> None:
        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[])
        created = manager.workspace_dir
        assert created.exists()

        manager.cleanup()

        assert not created.exists()

    def test_force_removes_a_user_supplied_directory(self, tmp_path: Path) -> None:
        user_dir = tmp_path / "user_dir"
        user_dir.mkdir()

        manager = WorkspaceManager(project_root=tmp_path, source_dirs=[], workspace_dir=user_dir)
        manager.cleanup(force=True)

        assert not user_dir.exists()


class TestModulesImportIndependently:
    """No module may fail to import because of an import cycle."""

    @pytest.mark.parametrize(
        "module_name",
        [
            "nexus_ai.analysis",
            "nexus_ai.analysis.analyzer",
            "nexus_ai.analysis.path_patterns",
            "nexus_ai.cli.commands",
            "nexus_ai.config.loader",
            "nexus_ai.discovery.project",
            "nexus_ai.discovery.python_env",
            "nexus_ai.discovery.test_config",
            "nexus_ai.execution.subprocess_runner",
            "nexus_ai.execution.workspace",
            "nexus_ai.mutation.executor",
            "nexus_ai.mutation.workspace",
            "nexus_ai.reporting.json_report",
        ],
    )
    def test_module_imports_as_first_import(self, module_name: str) -> None:
        """Each module must import cleanly in a fresh interpreter.

        ``discovery.project`` used to fail with an ImportError when it was
        the first module imported, because ``analysis.analyzer`` imported
        it back at runtime.
        """
        import subprocess

        result = subprocess.run(
            [sys.executable, "-c", f"import {module_name}"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stderr


class TestCliExitCodesArePreserved:
    """``typer.Exit`` must not be swallowed by ``except Exception``."""

    def test_cancelling_mutation_run_exits_zero(self) -> None:
        from typer.testing import CliRunner

        from nexus_ai.cli.commands import app

        runner = CliRunner()
        result = runner.invoke(
            app,
            ["analyze-mutations", "tests/fixtures/projects/src_layout"],
            input="n\n",
        )

        # "no" at the confirmation prompt is a deliberate cancellation.
        assert result.exit_code == 0, result.output
        assert "Cancelled by user" in result.output
        # The generic error handler must not have run.
        assert "Error:" not in result.output


class TestConsoleOutputIsCodepageSafe:
    """Console output must survive a legacy Windows console codepage.

    A default Windows console uses cp1252, which cannot encode characters
    such as the warning emoji. Printing one raised UnicodeEncodeError and
    aborted the command -- including the security prompt, which is the
    tool's primary safety gate.
    """

    @pytest.mark.parametrize("codepage", ["cp1252", "cp437", "cp850", "ascii"])
    def test_source_contains_no_console_unsafe_characters(self, codepage: str) -> None:
        import nexus_ai

        package_root = Path(nexus_ai.__file__).parent
        offenders: list[str] = []

        for py_file in sorted(package_root.rglob("*.py")):
            for lineno, line in enumerate(
                py_file.read_text(encoding="utf-8").splitlines(), start=1
            ):
                for char in line:
                    if ord(char) > 127:
                        try:
                            char.encode(codepage)
                        except UnicodeEncodeError:
                            offenders.append(f"{py_file.name}:{lineno} {hex(ord(char))}")
                        break

        assert offenders == [], f"not encodable in {codepage}: {offenders}"

    def test_approval_banner_is_printable_on_cp1252(self, capsys) -> None:
        from nexus_ai.analysis import analyze_test_suite  # noqa: F401  (import order)
        from nexus_ai.config.loader import Config
        from nexus_ai.discovery.project import discover_project
        from nexus_ai.discovery.python_env import PythonEnvironment
        from nexus_ai.discovery.test_config import detect_test_framework
        from nexus_ai.execution.subprocess_runner import BaselineRunner

        config = Config()
        discovery = discover_project(Path.cwd(), config)
        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=PythonEnvironment.detect(discovery.project_root),
            test_framework=detect_test_framework(discovery.project_root, discovery.test_dirs),
        )

        # The banner must be encodable in the console's own codepage.
        runner._print_security_banner()
        printed = capsys.readouterr().out
        assert "SECURITY WARNING" in printed
        printed.encode(sys.stdout.encoding or "cp1252")

    def test_missing_tests_exits_one_with_a_clear_message(self) -> None:
        from typer.testing import CliRunner

        from nexus_ai.cli.commands import app

        runner = CliRunner()
        result = runner.invoke(app, ["analyze-mutations", "tests/fixtures/projects/no_tests"])

        assert result.exit_code == 1
        assert "No tests found in project" in result.output
        assert "Error:" not in result.output


class TestUntrustedOutputIsNotRichMarkup:
    """Test output must never be interpreted as Rich markup."""

    def test_hostile_markup_does_not_crash_the_summary(self, tmp_path: Path) -> None:
        from nexus_ai.cli.commands import _print_execution_summary
        from nexus_ai.execution.limits import ExecutionResult

        exec_result = ExecutionResult(
            exit_code=1,
            stdout="collected 1 item\n\nE   assert 1 == 2 [/notatag]\n1 failed in 0.01s",
            stderr="",
            duration_seconds=0.1,
            timed_out=False,
            stdout_truncated=False,
            stderr_truncated=False,
        )

        # Must not raise: a stray closing tag used to raise MarkupError.
        _print_execution_summary(exec_result, "run-id", tmp_path)


class TestWindowsApprovalPromptDoesNotCrash:
    """The approval prompt must work where select() cannot watch stdin."""

    def test_unsupported_select_falls_back_to_blocking_read(self, monkeypatch) -> None:
        import select

        from nexus_ai.execution.subprocess_runner import BaselineRunner

        def raising_select(*args, **kwargs):  # type: ignore[no-untyped-def]
            raise OSError(10093, "WSAStartup failed")

        monkeypatch.setattr(select, "select", raising_select)

        class _FakeStdin:
            def isatty(self) -> bool:
                return True

            def readline(self) -> str:
                return "y\n"

        monkeypatch.setattr(sys, "stdin", _FakeStdin())

        answer = BaselineRunner._input_with_timeout(5)

        assert answer == "y"


class TestMutationClassifierDistinguishesCollectionErrors:
    """pytest's normal 'collected N items' line is not a collection error."""

    def _classify(self, output: str, exit_code: int):  # type: ignore[no-untyped-def]
        from nexus_ai.mutation.classifier import OutcomeClassifier
        from nexus_ai.mutation.models import MutationResult, MutationStatus

        result = MutationResult(
            mutation_id="m",
            status=MutationStatus.SURVIVED,
            test_output=output,
            duration_seconds=0.1,
            exit_code=exit_code,
        )
        return OutcomeClassifier().classify(result)

    def test_passing_run_is_not_a_collection_error(self) -> None:
        outcome = self._classify("collected 4 items\n\n4 passed in 0.10s", 0)
        assert outcome.status.value == "survived"

    def test_assertion_failure_is_killed(self) -> None:
        outcome = self._classify(
            "collected 4 items\n\nE   assert 1 == 2\n\n1 failed, 3 passed in 0.10s",
            1,
        )
        assert outcome.status.value == "killed"
        assert outcome.failure_type.value == "assertion_failure"

    def test_real_collection_error_is_incompetent(self) -> None:
        outcome = self._classify(
            "ERROR collecting tests/test_x.py\nModuleNotFoundError: No module named 'x'",
            1,
        )
        assert outcome.status.value == "incompetent"

    def test_import_error_is_incompetent(self) -> None:
        outcome = self._classify("ImportError: cannot import name 'y'", 1)
        assert outcome.status.value == "incompetent"


class TestReportsDoNotLeakAbsolutePaths:
    """Reports are shareable, so they must not embed local directories."""

    def _generate(self, tmp_path: Path):  # type: ignore[no-untyped-def]
        from nexus_ai.analysis import analyze_test_suite
        from nexus_ai.config.loader import Config
        from nexus_ai.discovery.project import discover_project
        from nexus_ai.discovery.python_env import PythonEnvironment
        from nexus_ai.discovery.test_config import detect_test_framework
        from nexus_ai.execution.limits import ExecutionResult
        from nexus_ai.reporting.json_report import generate_report

        config = Config()
        project = tmp_path / "project"
        (project / "src").mkdir(parents=True)
        (project / "tests").mkdir(parents=True)
        (project / "src" / "mod.py").write_text("def f():\n    return 1\n", encoding="utf-8")
        (project / "tests" / "test_mod.py").write_text(
            "def test_f():\n    assert True\n", encoding="utf-8"
        )

        discovery = discover_project(project, config)
        analysis = analyze_test_suite(discovery, config.project.exclude_patterns)
        exec_result = ExecutionResult(
            exit_code=0,
            stdout="collected 1 item\n\n1 passed in 0.01s",
            stderr="",
            duration_seconds=0.1,
            timed_out=False,
            stdout_truncated=False,
            stderr_truncated=False,
        )
        return generate_report(
            config=config,
            discovery=discovery,
            python_env=PythonEnvironment.detect(project),
            test_framework=detect_test_framework(project, discovery.test_dirs),
            exec_result=exec_result,
            discovery_duration=0.1,
            report_generation_duration=0.1,
            test_analysis=analysis,
        )

    def test_report_contains_no_absolute_paths(self, tmp_path: Path) -> None:
        report = self._generate(tmp_path)

        offenders: list[str] = []

        def walk(value: object) -> None:
            if isinstance(value, dict):
                for item in value.values():
                    walk(item)
            elif isinstance(value, list):
                for item in value:
                    walk(item)
            elif isinstance(value, str):
                if str(tmp_path) in value:
                    offenders.append(value)

        walk(report)
        assert offenders == [], f"absolute paths leaked into the report: {offenders[:5]}"

    def test_test_and_source_paths_are_relative(self, tmp_path: Path) -> None:
        report = self._generate(tmp_path)

        test_file = report["test_suite_analysis"]["test_files"][0]
        source_file = report["test_suite_analysis"]["source_files"][0]

        assert not Path(test_file["path"]).is_absolute()
        assert not Path(source_file["path"]).is_absolute()
        assert test_file["path"] == str(Path("tests") / "test_mod.py")

    def test_command_invoked_does_not_leak_the_path(self, tmp_path: Path) -> None:
        report = self._generate(tmp_path)

        assert str(tmp_path) not in report["run_metadata"]["command_invoked"]


class TestMutationReportConformsToSchema:
    """The mutation report must validate against report-v2.json."""

    def test_mutation_report_validates(self, tmp_path: Path) -> None:
        from nexus_ai.analysis.models import TestAnalysisResult
        from nexus_ai.cli.commands import _generate_mutation_report
        from nexus_ai.config.loader import Config
        from nexus_ai.config.schema import validate_report
        from nexus_ai.discovery.project import discover_project
        from nexus_ai.discovery.python_env import PythonEnvironment
        from nexus_ai.discovery.test_config import detect_test_framework
        from nexus_ai.mutation.executor import ExecutionContext
        from nexus_ai.mutation.models import (
            Mutation,
            MutationResult,
            MutationStatus,
            MutationSummary,
            MutationTestConfig,
        )
        from nexus_ai.mutation.planner import MutationPlan

        config = Config()
        project = tmp_path / "project"
        (project / "src").mkdir(parents=True)
        (project / "tests").mkdir(parents=True)
        (project / "src" / "mod.py").write_text("def f():\n    return 1\n", encoding="utf-8")
        (project / "tests" / "test_mod.py").write_text(
            "def test_f():\n    assert True\n", encoding="utf-8"
        )

        discovery = discover_project(project, config)
        mutation = Mutation(
            mutation_id="m1",
            source_file=str(project / "src" / "mod.py"),
            line=2,
            column=0,
            operator="core/ReplaceBinaryOperator",
        )
        plan = MutationPlan(mutations=[mutation], total_discovered=1)
        context = ExecutionContext(
            session_id="s1",
            session_dir=tmp_path / "sessions",
            config=MutationTestConfig(source_dirs=discovery.source_dirs),
            project_root=project,
            mutation_plan=plan,
        )
        context._results = [
            MutationResult(
                mutation_id="m1",
                status=MutationStatus.KILLED,
                test_output="1 failed",
                duration_seconds=0.2,
                exit_code=1,
            )
        ]

        class _StubExecutor:
            def __init__(self, ctx: ExecutionContext) -> None:
                self.context = ctx

        summary = MutationSummary(total_mutations=1, killed=1, mutation_score=100.0)
        report = _generate_mutation_report(
            config=config,
            discovery=discovery,
            python_env=PythonEnvironment.detect(project),
            test_framework=detect_test_framework(project, discovery.test_dirs),
            test_analysis=TestAnalysisResult(relationships=[]),
            mutation_summary=summary,
            executor=_StubExecutor(context),  # type: ignore[arg-type]
            discovery_duration=0.1,
            analysis_duration=0.1,
            overall_start=0.0,
        )

        # Must not raise.
        validate_report(report, version="2.0.0")

        mutation_section = report["verification_methods"]["mutation"]
        assert len(mutation_section["results"]) == 1
        entry = mutation_section["results"][0]
        assert entry["mutant_id"] == "m1"
        assert entry["status"] == "killed"
        # The location must be project-relative.
        assert not Path(entry["location"].rsplit(":", 1)[0]).is_absolute()


class TestMutationExecutionSetsPythonPath:
    """A src-layout project must be importable from the test subprocess."""

    def test_python_paths_include_project_root_and_sources(self, tmp_path: Path) -> None:
        from nexus_ai.mutation.cosmic_ray_adapter import CosmicRayAdapter
        from nexus_ai.mutation.models import MutationTestConfig

        source_dir = tmp_path / "src"
        source_dir.mkdir()
        config = MutationTestConfig(source_dirs=[source_dir])
        adapter = CosmicRayAdapter(config, project_root=tmp_path)

        paths = adapter._python_paths()

        assert tmp_path in paths
        assert source_dir in paths

    def test_run_subprocess_forwards_python_path(self, tmp_path: Path) -> None:
        from nexus_ai.mutation.cosmic_ray_adapter import run_subprocess

        result = run_subprocess(
            [
                sys.executable,
                "-c",
                "import os,sys; sys.stdout.write(os.environ.get('PYTHONPATH',''))",
            ],
            cwd=tmp_path,
            timeout=30,
            python_paths=[tmp_path],
        )

        assert result.exit_code == 0
        assert str(tmp_path) in result.stdout


class TestMutationSessionResume:
    """Resuming a session must reuse the existing session row."""

    def _context(self, tmp_path: Path, session_id: str = "s1"):  # type: ignore[no-untyped-def]
        from nexus_ai.mutation.executor import ExecutionContext
        from nexus_ai.mutation.models import MutationTestConfig

        return ExecutionContext(
            session_id=session_id,
            session_dir=tmp_path / "sessions",
            config=MutationTestConfig(),
            project_root=tmp_path,
        )

    def test_resume_does_not_violate_the_primary_key(self, tmp_path: Path) -> None:
        """Creating the session twice must not raise an IntegrityError."""
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.planner import MutationPlan

        executor = MutationExecutor(self._context(tmp_path))
        executor.context.mutation_plan = MutationPlan(mutations=[], total_discovered=0)

        executor._initialize_persistence()
        # A resumed run must not try to INSERT the session a second time.
        executor._initialize_persistence()

        assert executor.context.persistence is not None
        session = executor.context.persistence.get_session("s1")
        assert session is not None
        assert session.status == "running"

    def test_resume_restores_previously_recorded_results(self, tmp_path: Path) -> None:
        """The results of an earlier run must still be reported after a resume."""
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import MutationResult, MutationStatus
        from nexus_ai.mutation.planner import MutationPlan

        executor = MutationExecutor(self._context(tmp_path))
        executor.context.mutation_plan = MutationPlan(mutations=[], total_discovered=0)
        executor._initialize_persistence()

        assert executor.context.persistence is not None
        executor.context.persistence.save_result(
            "s1",
            MutationResult(
                mutation_id="m1",
                status=MutationStatus.KILLED,
                test_output="1 failed",
                duration_seconds=0.1,
                exit_code=1,
            ),
        )

        # A fresh executor over the same session directory resumes it.
        resumed = MutationExecutor(self._context(tmp_path))
        resumed.context.mutation_plan = MutationPlan(mutations=[], total_discovered=0)
        resumed._initialize_persistence()

        assert resumed.context.persistence is not None
        stored = resumed.context.persistence.get_results("s1")
        assert len(stored) == 1
        assert stored[0].status == MutationStatus.KILLED

    def test_summary_counts_cover_the_whole_session(self, tmp_path: Path) -> None:
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import MutationResult, MutationStatus, MutationSummary

        summary = MutationSummary()
        results = [
            MutationResult(mutation_id="m1", status=MutationStatus.KILLED),
            MutationResult(mutation_id="m2", status=MutationStatus.SURVIVED),
            MutationResult(mutation_id="m3", status=MutationStatus.TIMEOUT),
        ]

        MutationExecutor._summarize_results(summary, results)

        assert summary.killed == 1
        assert summary.survived == 1
        assert summary.timeout == 1
        assert summary.error == 0

    def test_mutation_metadata_survives_serialization(self) -> None:
        """The occurrence and definition name identify a mutant to Cosmic Ray."""
        from nexus_ai.mutation.models import Mutation

        mutation = Mutation(
            mutation_id="m1",
            source_file="src/calc.py",
            line=2,
            column=4,
            operator="core/ReplaceBinaryOperator_Add_Sub",
            _definition_name="add",
            _occurrence=3,
        )

        data = mutation.to_dict()

        assert data["_definition_name"] == "add"
        assert data["_occurrence"] == 3

        restored = Mutation.from_dict(data)

        assert restored._definition_name == "add"
        assert restored._occurrence == 3
        assert restored.mutation_id == "m1"
        assert restored.operator == "core/ReplaceBinaryOperator_Add_Sub"

    def test_from_dict_tolerates_an_older_plan(self) -> None:
        """A plan written before the metadata was stored must still restore."""
        from nexus_ai.mutation.models import Mutation

        restored = Mutation.from_dict(
            {
                "mutation_id": "m1",
                "source_file": "src/calc.py",
                "line": 2,
                "column": 4,
                "operator": "core/ReplaceBinaryOperator_Add_Sub",
            }
        )

        assert restored.mutation_id == "m1"
        assert restored._definition_name == ""
        assert restored._occurrence == 0

    def test_resume_restores_the_plan_with_its_metadata(self, tmp_path: Path) -> None:
        """A resumed run must rebuild the plan and keep the metadata."""
        from nexus_ai.mutation.executor import create_execution_context
        from nexus_ai.mutation.models import Mutation, MutationTestConfig
        from nexus_ai.mutation.persistence import create_persistence_layer
        from nexus_ai.mutation.planner import MutationPlan

        sessions = tmp_path / "sessions"
        persistence = create_persistence_layer(sessions)

        plan = MutationPlan(
            mutations=[
                Mutation(
                    mutation_id="m1",
                    source_file="src/calc.py",
                    line=2,
                    column=4,
                    operator="core/ReplaceBinaryOperator_Add_Sub",
                    _definition_name="add",
                    _occurrence=3,
                )
            ],
            total_discovered=1,
        )
        persistence.create_session("s1", tmp_path, MutationTestConfig(), plan)

        context = create_execution_context(
            project_root=tmp_path,
            config=MutationTestConfig(),
            session_dir=sessions,
            resume="s1",
        )

        assert context.mutation_plan is not None
        restored = context.mutation_plan.mutations[0]
        assert restored._definition_name == "add"
        assert restored._occurrence == 3

    def test_resume_rebuilds_the_cosmic_ray_session(self, tmp_path: Path) -> None:
        """A resumed run must have a usable Cosmic Ray session.

        The previous run's temporary session directory is gone by the time
        the run is resumed, so the session has to be rebuilt from the
        persisted plan. Without it the run fails with
        ``FileNotFoundError: File does not exist: None``.
        """
        from cosmic_ray.work_db import WorkDB, use_db

        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import Mutation
        from nexus_ai.mutation.planner import MutationPlan

        source = tmp_path / "src"
        source.mkdir()
        (source / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")

        executor = MutationExecutor(
            _context_with_plan(
                tmp_path,
                MutationPlan(
                    mutations=[
                        Mutation(
                            mutation_id="m1",
                            source_file=str(source / "calc.py"),
                            line=2,
                            column=4,
                            operator="core/ReplaceBinaryOperator_Add_Sub",
                            _definition_name="add",
                            _occurrence=0,
                        )
                    ],
                    total_discovered=1,
                ),
            )
        )
        executor._initialize_components()
        executor._initialize_persistence()

        assert executor._ensure_cosmic_ray_session() is True

        session_file = executor.context.adapter._session_file
        assert session_file is not None
        assert session_file.exists()

        with use_db(str(session_file), mode=WorkDB.Mode.open) as work_db:
            job_ids = [item.job_id for item in work_db.work_items]

        assert job_ids == ["m1"]

    def test_resume_does_not_reexecute_completed_mutations(self, tmp_path: Path) -> None:
        """A completed mutant must stay completed across a resume."""
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import (
            Mutation,
            MutationResult,
            MutationStatus,
        )
        from nexus_ai.mutation.planner import MutationPlan

        source = tmp_path / "src"
        source.mkdir()
        (source / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")

        plan = MutationPlan(
            mutations=[
                Mutation(
                    mutation_id="m1",
                    source_file=str(source / "calc.py"),
                    line=2,
                    column=4,
                    operator="core/ReplaceBinaryOperator_Add_Sub",
                    _definition_name="add",
                    _occurrence=0,
                )
            ],
            total_discovered=1,
        )
        executor = MutationExecutor(_context_with_plan(tmp_path, plan))
        executor._initialize_components()
        executor._initialize_persistence()

        # The earlier run completed this mutant.
        executor.context.persistence.save_result(
            "s1",
            MutationResult(mutation_id="m1", status=MutationStatus.KILLED, test_output="failed"),
        )

        assert executor._ensure_cosmic_ray_session() is True

        # The restored session must know the mutant is already done, so it
        # is not pending any more.
        pending = executor.context.persistence.get_pending_mutations("s1")
        assert pending == []

    def test_the_session_holds_exactly_the_planned_mutations(self, tmp_path: Path) -> None:
        """The session must not hold mutations the plan did not select.

        Discovery leaves every mutation Cosmic Ray found in the session.
        The session is rebuilt so that it holds exactly the plan.
        """
        from cosmic_ray.work_db import WorkDB, use_db

        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import Mutation
        from nexus_ai.mutation.planner import MutationPlan

        source = tmp_path / "src"
        source.mkdir()
        (source / "calc.py").write_text(
            "def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n",
            encoding="utf-8",
        )

        plan = MutationPlan(
            mutations=[
                Mutation(
                    mutation_id="m1",
                    source_file=str(source / "calc.py"),
                    line=2,
                    column=4,
                    operator="core/ReplaceBinaryOperator_Add_Sub",
                    _definition_name="add",
                    _occurrence=0,
                )
            ],
            total_discovered=2,
        )
        executor = MutationExecutor(_context_with_plan(tmp_path, plan))
        executor._initialize_components()
        executor._initialize_persistence()

        assert executor._ensure_cosmic_ray_session() is True

        session_file = executor.context.adapter._session_file
        with use_db(str(session_file), mode=WorkDB.Mode.open) as work_db:
            job_ids = [item.job_id for item in work_db.work_items]

        assert job_ids == ["m1"]

    def test_resume_reports_an_invalid_session_explicitly(self, tmp_path: Path) -> None:
        """A session that cannot be restored must fail with a clear reason."""
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import Mutation
        from nexus_ai.mutation.planner import MutationPlan

        source = tmp_path / "src"
        source.mkdir()
        (source / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")

        plan = MutationPlan(
            mutations=[
                Mutation(
                    mutation_id="m1",
                    source_file=str(source / "calc.py"),
                    line=2,
                    column=4,
                    operator="core/ReplaceBinaryOperator_Add_Sub",
                )
            ],
            total_discovered=1,
        )
        executor = MutationExecutor(_context_with_plan(tmp_path, plan))
        executor._initialize_components()
        executor._initialize_persistence()

        def failing_restore(mutations):  # type: ignore[no-untyped-def]
            raise RuntimeError("no session file")

        executor.context.adapter.restore_session = failing_restore  # type: ignore[method-assign]

        assert executor._ensure_cosmic_ray_session() is False

        session = executor.context.persistence.get_session("s1")
        assert session is not None
        assert session.status == "session_restore_failed"


def _context_with_plan(tmp_path: Path, plan):  # type: ignore[no-untyped-def]
    """Build an execution context that already carries a mutation plan."""
    from nexus_ai.mutation.executor import ExecutionContext
    from nexus_ai.mutation.models import MutationTestConfig

    return ExecutionContext(
        session_id="s1",
        session_dir=tmp_path / "sessions",
        config=MutationTestConfig(source_dirs=[tmp_path / "src"]),
        project_root=tmp_path,
        mutation_plan=plan,
    )


class TestMutationTimeoutIsNotKilled:
    """A timed-out mutant must never be counted as a killed mutant.

    Cosmic Ray has no timeout outcome: ``cosmic_ray.testing.run_tests``
    kills the test process and returns ``(TestOutcome.KILLED, "timeout")``.
    The outcome value alone therefore cannot tell a timeout from a genuine
    kill, and the output has to be inspected before the outcome is mapped.
    """

    @staticmethod
    def _work_result(output, outcome):  # type: ignore[no-untyped-def]
        from cosmic_ray.work_item import WorkerOutcome, WorkResult

        return WorkResult(
            worker_outcome=WorkerOutcome.NORMAL,
            output=output,
            test_outcome=outcome,
        )

    def test_timeout_output_is_mapped_to_timeout(self) -> None:
        from cosmic_ray.work_item import TestOutcome

        from nexus_ai.mutation.cosmic_ray_adapter import work_result_to_status
        from nexus_ai.mutation.models import MutationStatus

        work_result = self._work_result("timeout", TestOutcome.KILLED)

        assert work_result_to_status(work_result) == MutationStatus.TIMEOUT

    def test_genuine_kill_is_preserved(self) -> None:
        from cosmic_ray.work_item import TestOutcome

        from nexus_ai.mutation.cosmic_ray_adapter import work_result_to_status
        from nexus_ai.mutation.models import MutationStatus

        work_result = self._work_result("1 failed, 3 passed", TestOutcome.KILLED)

        assert work_result_to_status(work_result) == MutationStatus.KILLED

    def test_survived_and_incompetent_are_mapped(self) -> None:
        from cosmic_ray.work_item import TestOutcome

        from nexus_ai.mutation.cosmic_ray_adapter import work_result_to_status
        from nexus_ai.mutation.models import MutationStatus

        survived = self._work_result("4 passed", TestOutcome.SURVIVED)
        incompetent = self._work_result("Traceback...", TestOutcome.INCOMPETENT)

        assert work_result_to_status(survived) == MutationStatus.SURVIVED
        assert work_result_to_status(incompetent) == MutationStatus.INCOMPETENT

    def test_output_that_merely_mentions_timeout_is_not_a_timeout(self) -> None:
        """A test whose own output mentions a timeout is still a kill."""
        from cosmic_ray.work_item import TestOutcome

        from nexus_ai.mutation.cosmic_ray_adapter import work_result_to_status
        from nexus_ai.mutation.models import MutationStatus

        work_result = self._work_result(
            "FAILED test_x - TimeoutError: took too long", TestOutcome.KILLED
        )

        assert work_result_to_status(work_result) == MutationStatus.KILLED

    def test_timed_out_mutant_is_not_counted_as_killed(self) -> None:
        """The summary of a timed-out campaign must show a timeout."""
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import MutationResult, MutationStatus, MutationSummary

        summary = MutationSummary()
        results = [MutationResult(mutation_id="m1", status=MutationStatus.TIMEOUT)]

        MutationExecutor._summarize_results(summary, results)

        assert summary.timeout == 1
        assert summary.killed == 0
        # A timeout says nothing about whether the suite detected the
        # mutant, so it must not raise the mutation score.
        assert summary.mutation_score == 0.0
        assert summary.scored == 0
        assert summary.excluded == 1

    def test_executor_reconstructs_a_timeout_result(self) -> None:
        """A stored timeout must be restored as a timeout."""
        from cosmic_ray.work_item import TestOutcome

        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import MutationStatus

        executor = MutationExecutor.__new__(MutationExecutor)
        work_result = self._work_result("timeout", TestOutcome.KILLED)

        result = executor._reconstruct_result("m1", work_result)

        assert result.status == MutationStatus.TIMEOUT


class TestMutationOutcomeAccounting:
    """Every outcome must be accounted for and counted separately."""

    def test_every_status_has_its_own_counter(self) -> None:
        from nexus_ai.mutation.models import STATUS_COUNTER_FIELDS, MutationStatus

        assert set(STATUS_COUNTER_FIELDS) == {status.value for status in MutationStatus}
        # No two outcomes share a counter.
        assert len(set(STATUS_COUNTER_FIELDS.values())) == len(MutationStatus)

    def test_outcomes_are_not_grouped_together(self) -> None:
        """Incompetent, inconclusive and equivalent candidates are distinct."""
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import MutationResult, MutationStatus, MutationSummary

        summary = MutationSummary()
        results = [
            MutationResult(mutation_id="m1", status=MutationStatus.INCOMPETENT),
            MutationResult(mutation_id="m2", status=MutationStatus.INCONCLUSIVE),
            MutationResult(mutation_id="m3", status=MutationStatus.EQUIVALENT_CANDIDATE),
            MutationResult(mutation_id="m4", status=MutationStatus.INVALID),
            MutationResult(mutation_id="m5", status=MutationStatus.ERROR),
        ]

        MutationExecutor._summarize_results(summary, results)

        assert summary.incompetent == 1
        assert summary.inconclusive == 1
        assert summary.equivalent_candidate == 1
        assert summary.invalid == 1
        assert summary.error == 1
        assert summary.accounted == 5

    def test_no_outcome_disappears_from_the_totals(self) -> None:
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import MutationResult, MutationStatus, MutationSummary

        summary = MutationSummary()
        results = [
            MutationResult(mutation_id=f"m{i}", status=status)
            for i, status in enumerate(MutationStatus)
        ]

        MutationExecutor._summarize_results(summary, results)

        assert summary.accounted == len(MutationStatus)
        assert summary.total_mutations == 0  # not set by the helper
        summary.total_mutations = summary.accounted
        assert summary.accounted == summary.total_mutations

    def test_score_denominator_matches_the_displayed_breakdown(self) -> None:
        """The score denominator and the excluded counts must add up."""
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import MutationResult, MutationStatus, MutationSummary

        summary = MutationSummary()
        results = [
            MutationResult(mutation_id="m1", status=MutationStatus.KILLED),
            MutationResult(mutation_id="m2", status=MutationStatus.KILLED),
            MutationResult(mutation_id="m3", status=MutationStatus.SURVIVED),
            MutationResult(mutation_id="m4", status=MutationStatus.TIMEOUT),
            MutationResult(mutation_id="m5", status=MutationStatus.SKIPPED),
        ]

        MutationExecutor._summarize_results(summary, results)
        summary.total_mutations = len(results)
        summary.mutation_score = MutationExecutor._calculate_mutation_score(None, summary)

        assert summary.scored == 3
        assert summary.excluded == 2
        assert summary.accounted == summary.total_mutations
        assert summary.scored + summary.excluded == summary.total_mutations
        assert summary.mutation_score == pytest.approx(200 / 3)

    def test_excluded_outcomes_do_not_inflate_the_score(self) -> None:
        """Only killed and survived count towards the score."""
        from nexus_ai.mutation.executor import MutationExecutor
        from nexus_ai.mutation.models import MutationResult, MutationStatus, MutationSummary

        summary = MutationSummary()
        results = [
            MutationResult(mutation_id="m1", status=MutationStatus.KILLED),
            MutationResult(mutation_id="m2", status=MutationStatus.SURVIVED),
            MutationResult(mutation_id="m3", status=MutationStatus.TIMEOUT),
            MutationResult(mutation_id="m4", status=MutationStatus.INVALID),
            MutationResult(mutation_id="m5", status=MutationStatus.INCOMPETENT),
        ]

        MutationExecutor._summarize_results(summary, results)
        summary.mutation_score = MutationExecutor._calculate_mutation_score(None, summary)

        assert summary.mutation_score == pytest.approx(50.0)

    def test_persistence_summary_keeps_outcomes_distinct(self, tmp_path: Path) -> None:
        from nexus_ai.mutation.models import MutationResult, MutationStatus
        from nexus_ai.mutation.persistence import create_persistence_layer

        persistence = create_persistence_layer(tmp_path)
        from nexus_ai.mutation.models import MutationTestConfig

        persistence.create_session("s1", tmp_path, MutationTestConfig(), None)
        for mutation_id, status in (
            ("m1", MutationStatus.KILLED),
            ("m2", MutationStatus.INCOMPETENT),
            ("m3", MutationStatus.INVALID),
        ):
            persistence.save_result("s1", MutationResult(mutation_id=mutation_id, status=status))

        summary = persistence.get_session_summary("s1")

        assert summary is not None
        assert summary.killed == 1
        assert summary.incompetent == 1
        assert summary.invalid == 1
        assert summary.accounted == 3
        assert summary.total_mutations == 3

    def test_markdown_report_distinguishes_timeouts_from_kills(self, tmp_path: Path) -> None:
        """The breakdown must list the timeout count separately."""
        from nexus_ai.mutation.models import MutationSummary
        from nexus_ai.reporting.json_report import write_markdown_report

        summary = MutationSummary(
            total_mutations=4,
            killed=1,
            survived=1,
            timeout=1,
            invalid=1,
            mutation_score=50.0,
        )
        report = {
            "run_metadata": {
                "run_id": "r1",
                "timestamp_utc": "t",
                "nexus_ai_version": "1",
                "project_path_hash": "0" * 64,
            },
            "environment": {
                "python_version": "3.12",
                "platform": "win32",
                "cpu_count": 1,
                "memory_total_gb": 1.0,
            },
            "baseline_results": {
                "test_command": "pytest",
                "exit_code": 0,
                "duration_seconds": 0.0,
                "tests_collected": 0,
                "tests_passed": 0,
                "tests_failed": 0,
                "tests_skipped": 0,
                "tests_error": 0,
                "stdout_truncated": False,
                "stderr_truncated": False,
            },
            "verification_methods": {
                "property_based": {"enabled": False},
                "metamorphic": {"enabled": False},
                "static_analysis": {"enabled": False},
                "mutation": {"enabled": True, "_summary": summary.to_dict(), "results": []},
            },
            "findings": [],
            "inconclusive_results": [],
            "skipped_checks": [],
            "runtime_measurements": {
                "total_duration_seconds": 0.0,
                "discovery_duration_seconds": 0.0,
                "baseline_duration_seconds": 0.0,
                "verification_duration_seconds": 0.0,
                "report_generation_duration_seconds": 0.0,
            },
            "evidence_limitations": {
                "untested_areas": [],
                "assumptions": [],
                "scope_limitations": [],
                "false_positive_risk": "unknown",
            },
        }

        out_file = tmp_path / "report.md"
        write_markdown_report(report, out_file)
        content = out_file.read_text(encoding="utf-8")

        assert "- **Killed:** 1" in content
        assert "- **Timeout:** 1" in content
        assert "- **Invalid:** 1" in content
        assert "- **Excluded from score:** 2" in content
        assert "50.0%" in content
