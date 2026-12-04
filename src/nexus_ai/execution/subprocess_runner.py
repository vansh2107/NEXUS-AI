"""Subprocess runner for baseline test execution."""

import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from nexus_ai.config.loader import Config
from nexus_ai.discovery.project import DiscoveryResult
from nexus_ai.discovery.python_env import PythonEnvironment
from nexus_ai.discovery.test_config import TestFramework
from nexus_ai.execution.limits import ExecutionResult, ResourceLimits
from nexus_ai.execution.workspace import Workspace


class _MemoryMonitor:
    """Samples a process's resident memory while it runs.

    The subprocess is already reaped by the time its output is collected, so
    the peak RSS can only be observed by sampling while it is alive.
    """

    def __init__(self, pid: int, interval_seconds: float = 0.1):
        self.pid = pid
        self.interval_seconds = interval_seconds
        self.peak_mb: float | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Begin sampling in a background thread."""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> float | None:
        """Stop sampling and return the peak RSS in MB."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        return self.peak_mb

    def _run(self) -> None:
        """Sample the process until it exits or sampling is stopped."""
        try:
            import psutil

            proc = psutil.Process(self.pid)
        except Exception:
            return

        while not self._stop.is_set():
            try:
                rss = float(proc.memory_info().rss)
            except Exception:
                # The process exited; stop sampling.
                return
            if self.peak_mb is None or rss > self.peak_mb:
                self.peak_mb = rss / (1024 * 1024)
            self._stop.wait(self.interval_seconds)


class BaselineRunner:
    """Runs baseline tests in a subprocess with resource limits."""

    def __init__(
        self,
        config: Config,
        discovery: DiscoveryResult,
        python_env: PythonEnvironment,
        test_framework: TestFramework,
        workspace: Workspace | None = None,
    ):
        self.config = config
        self.discovery = discovery
        self.python_env = python_env
        self.test_framework = test_framework
        self._workspace_provided = workspace is not None
        self.workspace = workspace or Workspace()
        self.limits = ResourceLimits(
            timeout_seconds=config.test_execution.timeout_seconds,
            max_output_bytes=config.test_execution.max_output_bytes,
            max_memory_mb=config.resource_limits.max_memory_mb,
            max_cpu_percent=config.resource_limits.max_cpu_percent,
        )

    def _build_command(self) -> list[str]:
        """Build the test command as a list (no shell=True)."""
        # shlex.split honours quoting, so a configured command such as
        # 'pytest -k "test foo"' keeps "test foo" as a single argument.
        try:
            cmd = shlex.split(self.config.test_execution.command, posix=os.name != "nt")
        except ValueError as e:
            raise ValueError(
                f"Invalid test command {self.config.test_execution.command!r}: {e}"
            ) from e

        if not cmd:
            raise ValueError("test_execution.command must not be empty")

        # If command is just "pytest", expand to python -m pytest so the
        # interpreter running NEXUS-AI is used rather than whatever
        # "pytest" happens to resolve to on PATH.
        if cmd == ["pytest"]:
            cmd = [sys.executable, "-m", "pytest"]

        return cmd

    def _get_working_directory(self) -> Path:
        """Get the working directory for test execution."""
        if self.config.test_execution.working_directory:
            return Path(self.config.test_execution.working_directory).resolve()
        return self.discovery.project_root

    def _get_environment(self) -> dict[str, str]:
        """Get environment variables for subprocess."""
        env = os.environ.copy()
        env.update(self.config.test_execution.environment_variables)

        # Ensure Python path includes project root and source directories
        python_path = env.get("PYTHONPATH", "")
        project_root_str = str(self.discovery.project_root)

        # Add project root
        paths_to_add = [project_root_str]

        # Add source directories for proper module discovery
        for src_dir in self.discovery.source_dirs:
            src_str = str(src_dir)
            if src_str not in python_path:
                paths_to_add.append(src_str)

        # Combine all paths
        new_python_path = os.pathsep.join(paths_to_add)
        if python_path:
            new_python_path = new_python_path + os.pathsep + python_path

        env["PYTHONPATH"] = new_python_path

        return env

    def _truncate_output(self, output: str, max_bytes: int) -> tuple[str, bool]:
        """Truncate output to max_bytes, returning truncated output and flag."""
        encoded = output.encode("utf-8", errors="replace")
        if len(encoded) <= max_bytes:
            return output, False

        # Truncate at byte boundary, then decode
        truncated = encoded[:max_bytes].decode("utf-8", errors="replace")
        return truncated + "\n... [output truncated]", True

    def _monitor_memory(self, process: subprocess.Popen[str]) -> _MemoryMonitor:
        """Start sampling the test process's memory usage while it runs.

        The process is gone by the time ``communicate()`` returns, so the
        peak has to be sampled while it is alive.
        """
        monitor = _MemoryMonitor(process.pid)
        monitor.start()
        return monitor

    def run(self, auto_approve: bool = False) -> ExecutionResult:
        """
        Run baseline tests.

        Args:
            auto_approve: If True, skip interactive approval (for CI/testing).

        Returns:
            ExecutionResult with test results.
        """
        # Require explicit approval unless auto_approve or unattended mode
        if not auto_approve and self.config.execution_approval.require_explicit_approval:
            if not self.config.execution_approval.allow_unattended:
                if not self._prompt_approval():
                    return ExecutionResult(
                        exit_code=-1,
                        stdout="",
                        stderr="Execution cancelled by user",
                        duration_seconds=0.0,
                        timed_out=False,
                        stdout_truncated=False,
                        stderr_truncated=False,
                    )

        # Build command
        cmd = self._build_command()
        cwd = self._get_working_directory()
        env = self._get_environment()

        # Create workspace for artifacts. A workspace passed in by the caller
        # wins; otherwise honour resource_limits.temp_directory.
        if not self._workspace_provided:
            self.workspace = self._build_workspace()
        self.workspace.create()

        # Record start time
        start_time = time.perf_counter()

        try:
            # Run subprocess. On POSIX the child is placed in its own process
            # group (start_new_session=True) so that a timeout can kill the
            # whole tree without killpg targeting NEXUS-AI's own group.
            process = subprocess.Popen(
                cmd,
                cwd=cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                start_new_session=(sys.platform != "win32"),
                # preexec_fn is unsafe in a threaded program. NEXUS-AI runs
                # test execution sequentially from the CLI, so no other
                # thread can be holding a lock while the child is forked.
                preexec_fn=self.limits.preexec_fn(),  # noqa: PLW1509
            )

            # Wait with timeout
            monitor = self._monitor_memory(process)
            try:
                stdout, stderr = process.communicate(timeout=self.limits.timeout_seconds)
                exit_code = process.returncode
                timed_out = False
            except subprocess.TimeoutExpired:
                self._terminate(process)

                # Try to get partial output
                stdout, stderr = process.communicate()
                exit_code = -1
                timed_out = True
            finally:
                memory_peak_mb = monitor.stop()

        except Exception as e:
            return ExecutionResult(
                exit_code=-1,
                stdout="",
                stderr=f"Failed to start process: {e}",
                duration_seconds=time.perf_counter() - start_time,
                timed_out=False,
                stdout_truncated=False,
                stderr_truncated=False,
            )

        duration = time.perf_counter() - start_time

        # Truncate output if needed
        stdout, stdout_truncated = self._truncate_output(stdout or "", self.limits.max_output_bytes)
        stderr, stderr_truncated = self._truncate_output(stderr or "", self.limits.max_output_bytes)

        # Save artifacts to workspace
        if stdout:
            self.workspace.write_artifact("stdout.txt", stdout.encode("utf-8"))
        if stderr:
            self.workspace.write_artifact("stderr.txt", stderr.encode("utf-8"))

        return ExecutionResult(
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            duration_seconds=duration,
            timed_out=timed_out,
            stdout_truncated=stdout_truncated,
            stderr_truncated=stderr_truncated,
            memory_peak_mb=memory_peak_mb,
        )

    def _terminate(self, process: subprocess.Popen[str]) -> None:
        """Terminate a timed-out test process and its children.

        The child was started in its own session (POSIX), so signalling its
        process group only affects the test run. On Windows there is no
        process group, so the child is killed directly.
        """
        try:
            if sys.platform == "win32":
                process.kill()
            else:
                os.killpg(os.getpgid(process.pid), signal.SIGTERM)
                # Give the group a moment to exit, then force it.
                try:
                    process.wait(timeout=5)
                    return
                except subprocess.TimeoutExpired:
                    os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            # Process already gone, or we may not signal it.
            try:
                process.kill()
            except OSError:
                pass

    def _print_security_banner(self) -> None:
        """Print the security warning shown before project code is executed.

        The text is deliberately ASCII-only: a Windows console defaults to
        cp1252, which cannot encode characters such as the warning emoji,
        and printing one raises UnicodeEncodeError -- aborting the command
        before the user can approve or decline.
        """
        print()
        print("=" * 60)
        print("!!  SECURITY WARNING")
        print("=" * 60)
        print()
        print("NEXUS-AI is about to execute the project's test suite.")
        print("This will run ARBITRARY CODE from the target repository.")
        print()
        print(f"Project: {self.discovery.project_root}")
        print(f"Command: {self.config.test_execution.command}")
        print(f"Timeout: {self.limits.timeout_seconds} seconds")
        print()
        print("!!  Process isolation is NOT a security sandbox.")
        print("   Malicious test code CAN potentially:")
        print("   - Access your filesystem")
        print("   - Make network connections")
        print("   - Execute system commands")
        print("   - Read environment variables")
        print()
        print("Only proceed if you TRUST this repository.")
        print("=" * 60)
        print()

    def _prompt_approval(self) -> bool:
        """Prompt user for approval to run tests."""
        self._print_security_banner()

        if not self.config.execution_approval.allow_unattended:
            try:
                response = self._read_approval_response()
            except (EOFError, KeyboardInterrupt):
                return False
            return response in ("y", "yes")

        return True

    def _read_approval_response(self) -> str:
        """Read the approval answer, giving up after the configured timeout.

        Honours ``execution_approval.approval_timeout_seconds`` so a stale
        prompt cannot block an unattended run forever. A timeout is treated as
        "no" (the safe default).
        """
        timeout = self.config.execution_approval.approval_timeout_seconds
        try:
            if not sys.stdin.isatty():
                # Non-interactive stdin (piped input): read without a timeout.
                return input("Continue? [y/N]: ").strip().lower()
        except (AttributeError, ValueError, OSError):
            pass

        try:
            return self._input_with_timeout(timeout)
        except TimeoutError:
            print(f"\nNo response within {timeout}s - treating as declined.")
            return ""

    @staticmethod
    def _input_with_timeout(timeout: int) -> str:
        """Read a line from stdin with a timeout.

        ``select()`` cannot watch a console handle on Windows: it raises
        ``OSError`` (WinError 10093) for every input object that is not a
        socket. Where ``select()`` is unusable this falls back to a blocking
        read, so the approval prompt still works on Windows consoles
        instead of aborting with an unhandled OSError.

        Raises:
            TimeoutError: If no input arrived within ``timeout`` seconds.
            EOFError: If stdin reached end-of-file.
        """
        import select

        if not sys.stdin.isatty():
            return input("Continue? [y/N]: ").strip().lower()

        print("Continue? [y/N]: ", end="", flush=True)
        try:
            ready, _, _ = select.select([sys.stdin], [], [], timeout)
        except (OSError, ValueError, AttributeError):
            # select() does not support this stdin (Windows console). Fall
            # back to a blocking read rather than failing the whole run.
            ready = None

        if ready is None:
            line = sys.stdin.readline()
            if line == "":  # EOF
                raise EOFError
            return line.strip().lower()

        if not ready:
            raise TimeoutError
        line = sys.stdin.readline()
        if line == "":  # EOF
            raise EOFError
        return line.strip().lower()

    def _build_workspace(self) -> Workspace:
        """Create the artifact workspace, honouring resource_limits.temp_directory."""
        temp_directory = self.config.resource_limits.temp_directory
        if temp_directory:
            base = Path(temp_directory)
            base.mkdir(parents=True, exist_ok=True)
            return Workspace(base_dir=base)
        return Workspace()

    def cleanup(self) -> None:
        """Clean up workspace."""
        self.workspace.cleanup()


def parse_pytest_output(output: str) -> dict[str, int]:
    """Parse pytest output for test counts.

    Only the final summary line is considered. Earlier lines (for example the
    progress line ``8 passed`` that pytest prints per test) are ignored so
    the reported counts match the run's actual outcome.
    """
    import re

    result = {
        "tests_collected": 0,
        "tests_passed": 0,
        "tests_failed": 0,
        "tests_skipped": 0,
        "tests_error": 0,
    }

    # Look for collection count. pytest prints "collected N items" once, but
    # with -x or errors it may be "collected N items / M errors", so take the
    # last occurrence to avoid matching a nested re-run.
    collected_matches = re.findall(r"collected\s+(\d+)\s+items?", output)
    if collected_matches:
        result["tests_collected"] = int(collected_matches[-1])

    # Find the final summary line, e.g. "=== 5 passed, 2 failed in 1.23s ==="
    # or "3 failed, 2 passed, 1 skipped, 4 errors in 0.85s".
    summary_line = ""
    for line in reversed(output.splitlines()):
        if re.search(r"\b(passed|failed|skipped|errors?|xfailed|xpassed)\b", line):
            summary_line = line
            break

    if summary_line:
        counts = {
            "tests_passed": r"(\d+)\s+passed",
            "tests_failed": r"(\d+)\s+failed",
            "tests_skipped": r"(\d+)\s+skipped",
            "tests_error": r"(\d+)\s+errors?",
        }
        for key, pattern in counts.items():
            match = re.search(pattern, summary_line)
            if match:
                result[key] = int(match.group(1))

    return result


def parse_coverage_output(output: str) -> dict[str, Any] | None:
    """Parse coverage output if available."""

    # Look for the coverage summary row.
    # Expected shape: TOTAL followed by counts and a percentage.
    lines = output.split("\n")
    for line in lines:
        if "TOTAL" in line and "%" in line:
            parts = line.split()
            if len(parts) >= 4:
                try:
                    return {
                        "line_coverage_percent": float(parts[-1].rstrip("%")),
                        "branch_coverage_percent": None,
                        "files_measured": 0,
                    }
                except ValueError:
                    pass
    return None
