"""Tests for baseline execution engine."""

from pathlib import Path

from nexus_ai.config.loader import Config
from nexus_ai.discovery.project import discover_project
from nexus_ai.discovery.python_env import PythonEnvironment
from nexus_ai.discovery.test_config import detect_test_framework
from nexus_ai.execution.subprocess_runner import BaselineRunner
from nexus_ai.execution.workspace import Workspace

FIXTURES_ROOT = Path(__file__).parent.parent / "fixtures" / "projects"


class TestBaselineExecution:
    """Test baseline test execution."""

    def test_successful_execution_src_layout(self) -> None:
        """Test successful baseline execution on src-layout project."""
        project_path = FIXTURES_ROOT / "src_layout"
        config = Config()

        discovery = discover_project(project_path, config)
        python_env = PythonEnvironment.detect(project_path)
        test_framework = detect_test_framework(project_path, discovery.test_dirs)

        workspace = Workspace()
        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=python_env,
            test_framework=test_framework,
            workspace=workspace,
        )

        # Run with auto_approve for testing
        result = runner.run(auto_approve=True)

        assert result.is_success()
        assert result.exit_code == 0
        assert result.duration_seconds > 0
        assert not result.timed_out
        assert result.stdout_truncated is False
        assert result.stderr_truncated is False

        workspace.cleanup()

    def test_successful_execution_flat_layout(self) -> None:
        """Test successful baseline execution on flat-layout project."""
        project_path = FIXTURES_ROOT / "flat_layout"
        config = Config()

        discovery = discover_project(project_path, config)
        python_env = PythonEnvironment.detect(project_path)
        test_framework = detect_test_framework(project_path, discovery.test_dirs)

        workspace = Workspace()
        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=python_env,
            test_framework=test_framework,
            workspace=workspace,
        )

        result = runner.run(auto_approve=True)

        assert result.is_success()
        assert result.exit_code == 0
        assert not result.timed_out

        workspace.cleanup()

    def test_failing_tests_execution(self) -> None:
        """Test execution on project with failing tests."""
        project_path = FIXTURES_ROOT / "failing_tests"
        config = Config()

        discovery = discover_project(project_path, config)
        python_env = PythonEnvironment.detect(project_path)
        test_framework = detect_test_framework(project_path, discovery.test_dirs)

        workspace = Workspace()
        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=python_env,
            test_framework=test_framework,
            workspace=workspace,
        )

        result = runner.run(auto_approve=True)

        # Should fail but not timeout
        assert result.is_error()
        assert result.exit_code != 0
        assert not result.timed_out

        workspace.cleanup()

    def test_no_tests_execution(self) -> None:
        """Test execution on project with no tests."""
        project_path = FIXTURES_ROOT / "no_tests"
        config = Config()

        discovery = discover_project(project_path, config)
        python_env = PythonEnvironment.detect(project_path)
        test_framework = detect_test_framework(project_path, discovery.test_dirs)

        workspace = Workspace()
        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=python_env,
            test_framework=test_framework,
            workspace=workspace,
        )

        result = runner.run(auto_approve=True)

        # pytest with no tests collected exits with code 5
        assert result.exit_code in (0, 5)  # 5 = no tests collected
        assert not result.timed_out

        workspace.cleanup()

    def test_timeout_handling(self) -> None:
        """Test that timeout is enforced."""
        project_path = FIXTURES_ROOT / "src_layout"
        config = Config()
        # Set very short timeout
        config.test_execution.timeout_seconds = 1

        discovery = discover_project(project_path, config)
        python_env = PythonEnvironment.detect(project_path)
        test_framework = detect_test_framework(project_path, discovery.test_dirs)

        workspace = Workspace()
        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=python_env,
            test_framework=test_framework,
            workspace=workspace,
        )

        # Use a command that will hang - write to a temp file to avoid quoting issues
        import tempfile

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("import time; time.sleep(10)\n")
            temp_script = f.name

        config.test_execution.command = f"python {temp_script}"

        result = runner.run(auto_approve=True)

        assert result.is_timeout()
        assert result.timed_out
        assert result.exit_code == -1

        workspace.cleanup()

    def test_output_truncation(self) -> None:
        """Test that output is truncated when exceeding limit."""
        project_path = FIXTURES_ROOT / "src_layout"
        config = Config()
        # Set very small output limit
        config.test_execution.max_output_bytes = 100

        discovery = discover_project(project_path, config)
        python_env = PythonEnvironment.detect(project_path)
        test_framework = detect_test_framework(project_path, discovery.test_dirs)

        workspace = Workspace()
        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=python_env,
            test_framework=test_framework,
            workspace=workspace,
        )

        # Command that produces lots of output - use temp file
        import tempfile

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("print('x' * 1000)\n")
            temp_script = f.name

        config.test_execution.command = f"python {temp_script}"

        result = runner.run(auto_approve=True)

        assert result.stdout_truncated is True
        assert (
            len(result.stdout.encode("utf-8")) <= 100 + 50
        )  # Allow some overhead for truncation message

        workspace.cleanup()

    def test_working_directory(self) -> None:
        """Test that working directory is respected."""
        project_path = FIXTURES_ROOT / "src_layout"
        config = Config()

        discovery = discover_project(project_path, config)
        python_env = PythonEnvironment.detect(project_path)
        test_framework = detect_test_framework(project_path, discovery.test_dirs)

        workspace = Workspace()
        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=python_env,
            test_framework=test_framework,
            workspace=workspace,
        )

        # Test with explicit working directory
        config.test_execution.working_directory = str(project_path / "tests")
        import tempfile

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("import os; print(os.getcwd())\n")
            temp_script = f.name

        config.test_execution.command = f"python {temp_script}"

        result = runner.run(auto_approve=True)

        assert "tests" in result.stdout

        workspace.cleanup()

    def test_environment_variables(self) -> None:
        """Test that environment variables are passed to subprocess."""
        project_path = FIXTURES_ROOT / "src_layout"
        config = Config()

        discovery = discover_project(project_path, config)
        python_env = PythonEnvironment.detect(project_path)
        test_framework = detect_test_framework(project_path, discovery.test_dirs)

        workspace = Workspace()
        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=python_env,
            test_framework=test_framework,
            workspace=workspace,
        )

        config.test_execution.environment_variables = {"NEXUS_AI_TEST_VAR": "test_value"}
        import tempfile

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("import os; print(os.environ.get('NEXUS_AI_TEST_VAR', 'NOT_SET'))\n")
            temp_script = f.name

        config.test_execution.command = f"python {temp_script}"

        result = runner.run(auto_approve=True)

        assert "test_value" in result.stdout

        workspace.cleanup()


class TestExecutionResult:
    """Test ExecutionResult class."""

    def test_is_success(self) -> None:
        from nexus_ai.execution.limits import ExecutionResult

        result = ExecutionResult(
            exit_code=0,
            stdout="",
            stderr="",
            duration_seconds=1.0,
            timed_out=False,
            stdout_truncated=False,
            stderr_truncated=False,
        )
        assert result.is_success() is True

    def test_is_timeout(self) -> None:
        from nexus_ai.execution.limits import ExecutionResult

        result = ExecutionResult(
            exit_code=-1,
            stdout="",
            stderr="",
            duration_seconds=1.0,
            timed_out=True,
            stdout_truncated=False,
            stderr_truncated=False,
        )
        assert result.is_timeout() is True

    def test_is_error(self) -> None:
        from nexus_ai.execution.limits import ExecutionResult

        result = ExecutionResult(
            exit_code=1,
            stdout="",
            stderr="",
            duration_seconds=1.0,
            timed_out=False,
            stdout_truncated=False,
            stderr_truncated=False,
        )
        assert result.is_error() is True


class TestWorkspace:
    """Test Workspace class."""

    def test_workspace_creation(self) -> None:
        with Workspace() as workspace:
            path = workspace.path
            assert path.exists()
            assert path.is_dir()

        # Should be cleaned up
        assert not path.exists()

    def test_write_read_artifact(self) -> None:
        with Workspace() as workspace:
            artifact_path = workspace.write_artifact("test.txt", b"Hello, World!")
            assert artifact_path.exists()

            content = workspace.read_artifact("test.txt")
            assert content == b"Hello, World!"
