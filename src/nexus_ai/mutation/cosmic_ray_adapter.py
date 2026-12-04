"""Cosmic Ray adapter for NEXUS-AI mutation testing."""

import json
import os
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nexus_ai.execution.limits import ExecutionResult, ResourceLimits
from nexus_ai.mutation.models import (
    STATUS_COUNTER_FIELDS,
    Mutation,
    MutationResult,
    MutationStatus,
    MutationSummary,
    MutationTestConfig,
    count_outcomes,
)

# Cosmic Ray reports a timed-out test run as TestOutcome.KILLED with the
# literal output "timeout" (see cosmic_ray.testing.run_tests). The outcome
# value alone therefore cannot tell a timeout from a genuine kill, and the
# output has to be inspected before the outcome is mapped.
_TIMEOUT_OUTPUT = "timeout"


def is_timeout_result(work_result: Any) -> bool:
    """Whether a Cosmic Ray WorkResult represents a timeout.

    Cosmic Ray has no dedicated timeout outcome: ``run_tests`` kills the
    test process and returns ``(TestOutcome.KILLED, "timeout")``. A
    genuine kill carries the test runner's output instead, so the output
    is checked for the timeout marker first and the outcome value is only
    consulted afterwards.
    """
    output = getattr(work_result, "output", None)
    if isinstance(output, str) and output.strip().lower() == _TIMEOUT_OUTPUT:
        return True

    # A worker that timed out may also carry the marker inside a longer
    # output. Only an exact match counts, so a test whose own output
    # merely mentions the word is not mistaken for a timeout.
    return False


def work_result_to_status(work_result: Any) -> MutationStatus:
    """Map a Cosmic Ray WorkResult onto a NEXUS-AI mutation status.

    Timeouts are detected before the outcome value is mapped, so a hanging
    mutant is never reported as a killed one.
    """
    if is_timeout_result(work_result):
        return MutationStatus.TIMEOUT

    test_outcome = getattr(work_result, "test_outcome", None)
    if test_outcome is None:
        return MutationStatus.ERROR

    value = getattr(test_outcome, "value", test_outcome)
    value = str(value).lower()

    status_map = {
        "survived": MutationStatus.SURVIVED,
        "killed": MutationStatus.KILLED,
        "incompetent": MutationStatus.INCOMPETENT,
    }
    return status_map.get(value, MutationStatus.ERROR)


def run_subprocess(
    cmd: list[str],
    cwd: Path,
    timeout: int,
    env: dict[str, str] | None = None,
    python_paths: list[Path] | None = None,
) -> ExecutionResult:
    """Run a subprocess with timeout and return ExecutionResult.

    Args:
        cmd: Command to run, as an argument list (no shell).
        cwd: Working directory for the child process.
        timeout: Wall-clock limit in seconds.
        env: Extra environment variables to set.
        python_paths: Directories to prepend to ``PYTHONPATH`` so that the
            child's test run can import the project's own packages. A
            src-layout project (``src/mypkg``) is not importable from the
            project root otherwise, and the baseline run fails with
            ``ModuleNotFoundError`` before a single mutant is tried.
    """
    import subprocess

    start_time = time.perf_counter()

    try:
        process_env = os.environ.copy()
        if env:
            process_env.update(env)

        if python_paths:
            existing = process_env.get("PYTHONPATH", "")
            entries = [str(p) for p in python_paths]
            if existing:
                entries.append(existing)
            process_env["PYTHONPATH"] = os.pathsep.join(entries)

        process = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=process_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        try:
            stdout, stderr = process.communicate(timeout=timeout)
            exit_code = process.returncode
            timed_out = False
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
            exit_code = -1
            timed_out = True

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

    return ExecutionResult(
        exit_code=exit_code,
        stdout=stdout or "",
        stderr=stderr or "",
        duration_seconds=duration,
        timed_out=timed_out,
        stdout_truncated=False,
        stderr_truncated=False,
    )


class CosmicRayAdapter:
    """Adapter for Cosmic Ray mutation testing engine.

    This adapter provides a clean interface to Cosmic Ray's mutation testing
    capabilities while integrating with NEXUS-AI's execution and reporting
    infrastructure.
    """

    def __init__(
        self,
        config: MutationTestConfig,
        project_root: Path,
        resource_limits: ResourceLimits | None = None,
    ):
        self.config = config
        self.project_root = project_root
        self.resource_limits = resource_limits or ResourceLimits()
        self._mutations: list[Mutation] = []
        self._results: list[MutationResult] = []
        self._config_file: Path | None = None
        self._session_file: Path | None = None
        self._temp_dir: Path | None = None
        self._restore_error: str | None = None

    def _create_config_file(self) -> Path:
        """Create a Cosmic Ray config file."""
        import toml  # type: ignore[import-untyped]

        config_dict = {
            "cosmic-ray": {
                "module-path": str(self.config.source_dirs[0]) if self.config.source_dirs else ".",
                "timeout": self.config.timeout_seconds,
                "test-command": self.config.test_command,
                "baseline-timeout": self.config.baseline_timeout_seconds,
                "exclude-modules": self.config.exclude_patterns,
                "distributor": {
                    "name": "local",
                },
            }
        }

        if self.config.operators:
            config_dict["cosmic-ray"]["operators"] = self.config.operators

        if self._temp_dir is None:
            self._temp_dir = Path(tempfile.mkdtemp(prefix="nexus_ai_mutation_"))

        config_file = self._temp_dir / "cosmic-ray.toml"
        config_file.write_text(toml.dumps(config_dict))
        self._config_file = config_file
        return config_file

    def _create_session(self, mutations: list[Mutation] | None = None) -> Path:
        """Initialize a Cosmic Ray session with optional pre-selected mutations.

        ``mutations`` of ``None`` leaves the session holding every mutation
        Cosmic Ray discovered. An explicit list, including an empty one,
        replaces the session's contents with exactly those mutations, so
        the session only ever holds what the plan selected.
        """
        from cosmic_ray.work_db import WorkDB, use_db
        from cosmic_ray.work_item import WorkItem

        if self._config_file is None:
            self._create_config_file()

        if self._temp_dir is None:
            self._temp_dir = Path(tempfile.mkdtemp(prefix="nexus_ai_mutation_"))

        session_file = self._temp_dir / "session.sqlite"
        self._session_file = session_file

        # Initialize session
        cmd = [
            sys.executable,
            "-m",
            "cosmic_ray.cli",
            "init",
            "--force",
            str(self._config_file),
            str(session_file),
        ]

        result = run_subprocess(
            cmd,
            cwd=self.project_root,
            timeout=self.config.baseline_timeout_seconds,
        )

        if result.exit_code != 0:
            raise RuntimeError(f"Failed to initialize Cosmic Ray session: {result.stderr}")

        # If an explicit list of mutations was provided, replace the
        # session's contents with exactly those mutations.
        if mutations is not None:
            with use_db(session_file, mode=WorkDB.Mode.open) as db:
                db.clear()
                for mut in mutations:
                    spec = self._build_mutation_spec(mut)
                    # WorkItem.single() builds the tuple of MutationSpec the
                    # work item requires.
                    db.add_work_item(WorkItem.single(job_id=mut.mutation_id, mutation=spec))

        return session_file

    @staticmethod
    def _build_mutation_spec(mut: Mutation) -> Any:
        """Build the Cosmic Ray MutationSpec for a NEXUS-AI mutation.

        The occurrence and the definition name identify the mutant to
        Cosmic Ray. They are restored from the persisted plan, so a
        resumed session addresses the same mutants as the original run.
        """
        from cosmic_ray.work_item import MutationSpec

        occurrence = getattr(mut, "_occurrence", 0) or 0
        definition_name = getattr(mut, "_definition_name", "") or ""

        start_pos = (mut.line, mut.column)
        end_pos = (
            (mut.end_line, mut.end_column)
            if mut.end_line is not None and mut.end_column is not None
            else None
        )

        if end_pos is None or end_pos <= start_pos:
            # Cosmic Ray requires the end position to come after the start
            # position. A plan that does not record one gets the smallest
            # end position that satisfies the requirement.
            end_pos = (mut.line, mut.column + 1)

        return MutationSpec(
            module_path=Path(mut.source_file),
            operator_name=mut.operator,
            occurrence=occurrence,
            start_pos=start_pos,
            end_pos=end_pos,
            operator_args={},
            definition_name=definition_name or None,
        )

    def restore_session(self, mutations: list[Mutation]) -> Path:
        """Recreate the Cosmic Ray session for a resumed campaign.

        Session initialization does not depend on the discovery step, so a
        resumed run can rebuild an equivalent session from the persisted
        plan alone. The previously completed work items are restored as
        completed, so they are not executed a second time.
        """
        from cosmic_ray.work_db import WorkDB, use_db

        session_file = self._create_session(mutations)

        completed = self._completed_results(mutations)
        if completed:
            with use_db(session_file, mode=WorkDB.Mode.open) as db:
                for job_id, result in completed.items():
                    db.set_result(job_id, result)

        return session_file

    def _completed_results(self, mutations: list[Mutation]) -> dict[str, Any]:
        """Map the mutations that already have a result to their result.

        The executor passes the results of the earlier run in through the
        adapter's result list; each one is turned back into the Cosmic Ray
        WorkResult that produced it, so a resumed session can mark those
        work items as already completed.
        """
        by_id = {m.mutation_id: m for m in mutations}
        completed: dict[str, Any] = {}

        for result in self._results:
            mutation = by_id.get(result.mutation_id)
            if mutation is None:
                continue
            work_result = self._to_work_result(result)
            if work_result is not None:
                completed[result.mutation_id] = work_result

        return completed

    @staticmethod
    def _to_work_result(result: MutationResult) -> Any:
        """Rebuild a Cosmic Ray WorkResult from a stored mutation result."""
        from cosmic_ray.work_item import TestOutcome, WorkerOutcome, WorkResult

        outcome_map = {
            MutationStatus.KILLED: TestOutcome.KILLED,
            MutationStatus.SURVIVED: TestOutcome.SURVIVED,
            MutationStatus.INCOMPETENT: TestOutcome.INCOMPETENT,
            MutationStatus.TIMEOUT: TestOutcome.KILLED,
        }
        test_outcome = outcome_map.get(result.status)
        if test_outcome is None:
            # A status Cosmic Ray has no outcome for (error, invalid,
            # inconclusive, ...) is recorded as an incompetent mutant: the
            # work item is complete, so it must not be run again.
            test_outcome = TestOutcome.INCOMPETENT

        output = result.test_output
        if result.status == MutationStatus.TIMEOUT:
            output = _TIMEOUT_OUTPUT

        return WorkResult(
            worker_outcome=WorkerOutcome.NORMAL,
            output=output,
            test_outcome=test_outcome,
        )

    def discover_mutations(self, max_mutations: int | None = None) -> list[Mutation]:
        """Discover all possible mutations by running init and dumping the session."""
        self._create_session()

        # Dump the session to get mutations
        cmd = [
            "python",
            "-m",
            "cosmic_ray.cli",
            "dump",
            str(self._session_file),
        ]

        result = run_subprocess(
            cmd,
            cwd=self.project_root,
            timeout=self.config.baseline_timeout_seconds,
        )

        if result.exit_code != 0:
            raise RuntimeError(f"Failed to dump Cosmic Ray session: {result.stderr}")

        mutations = self._parse_session_dump(result.stdout)

        if max_mutations:
            mutations = mutations[:max_mutations]

        self._mutations = mutations
        return mutations

    def _parse_session_dump(self, output: str) -> list[Mutation]:
        """Parse Cosmic Ray dump output to extract mutations."""
        mutations = []

        # The dump outputs JSON arrays: [work_item, result] per line
        for raw_line in output.strip().split("\n"):
            line = raw_line.strip()
            if not line or not line.startswith("["):
                continue

            try:
                data = json.loads(line)
                # data is a list: [work_item, result]
                if isinstance(data, list) and len(data) > 0:
                    work_item = data[0]
                    if "mutations" in work_item:
                        for mut_data in work_item["mutations"]:
                            # Extract definition_name from operator_name or use the function name
                            operator_name = mut_data.get("operator_name", "")
                            # Parse definition_name from operator_name if possible
                            # e.g., "core/ReplaceComparisonOperator_Gt_Lt" -> not helpful
                            # Use the module_path and position to infer, but for now use a reasonable default
                            definition_name = mut_data.get("definition_name", "")
                            if not definition_name or definition_name == "__init__":
                                # Try to infer from position - not perfect but better than __init__
                                definition_name = "unknown"

                            mut = Mutation(
                                mutation_id=work_item.get("job_id", ""),
                                source_file=mut_data.get("module_path", ""),
                                line=mut_data.get("start_pos", [0, 0])[0],
                                column=mut_data.get("start_pos", [0, 0])[1],
                                end_line=mut_data.get("end_pos", [0, 0])[0] or None,
                                end_column=mut_data.get("end_pos", [0, 0])[1] or None,
                                operator=operator_name,
                                original_code="",  # Not in dump
                                mutated_code="",  # Not in dump
                                operator_category=self._categorize_operator(operator_name),
                            )
                            # Store extra metadata for session creation
                            mut._definition_name = definition_name
                            mut._occurrence = mut_data.get("occurrence", 0)
                            mutations.append(mut)
            except json.JSONDecodeError:
                continue

        self._mutations = mutations
        return mutations

    def _categorize_operator(self, operator: str) -> str:
        """Categorize Cosmic Ray operator into mutation category."""
        op_lower = operator.lower()

        if "binaryoperator" in op_lower or "augmented" in op_lower:
            return "AOR"
        elif "comparisonoperator" in op_lower:
            return "ROR"
        elif (
            "numberreplacer" in op_lower
            or "replaceconstant" in op_lower
            or "replacetruefalse" in op_lower
        ):
            return "COI"
        elif (
            "replaceorwithand" in op_lower or "replaceandwithor" in op_lower or "boolop" in op_lower
        ):
            return "LCR"
        elif "unary" in op_lower or "addnot" in op_lower:
            return "UOI"
        elif "decorator" in op_lower:
            return "DEC"
        elif "exception" in op_lower:
            return "EXC"
        else:
            return "OTHER"

    def run_baseline_tests(self) -> tuple[bool, str]:
        """Run baseline tests to ensure they pass before mutation testing."""
        test_cmd = self.config.test_command
        if self.config.test_args:
            test_cmd = f"{test_cmd} {' '.join(self.config.test_args)}"

        cmd = test_cmd.split()
        result = run_subprocess(
            cmd,
            cwd=self.project_root,
            timeout=self.config.baseline_timeout_seconds,
            python_paths=self._python_paths(),
        )

        return result.exit_code == 0, result.stdout + result.stderr

    def _python_paths(self) -> list[Path]:
        """Directories to add to ``PYTHONPATH`` for the test subprocess.

        The project root and each source directory are included so that a
        src-layout project (``src/mypkg``) can import its own package from
        the test run. Without this the baseline fails with
        ``ModuleNotFoundError`` and no mutant is ever executed.
        """
        paths = [self.project_root]
        for source_dir in self.config.source_dirs:
            resolved = Path(source_dir)
            if resolved not in paths:
                paths.append(resolved)
        return paths

    def run_all(
        self,
        max_mutations: int | None = None,
        progress_callback: Callable[..., None] | None = None,
    ) -> MutationSummary:
        """Run full mutation testing suite using Cosmic Ray's work_db API."""

        from cosmic_ray.distribution.local import LocalDistributor
        from cosmic_ray.work_db import WorkDB, use_db

        start_time = time.time()
        summary = MutationSummary(started_at=datetime.now(UTC))

        # Discover mutations
        if progress_callback:
            progress_callback(0, 0, "", "discovering")

        mutations = self.discover_mutations(max_mutations=max_mutations)
        summary.total_mutations = len(mutations)

        # Re-create session with only selected mutations
        self._create_session(mutations)

        if progress_callback:
            progress_callback(0, len(mutations), "", "baseline")

        # Run baseline tests
        baseline_start = time.time()
        baseline_ok, _baseline_output = self.run_baseline_tests()
        summary.baseline_duration_seconds = time.time() - baseline_start

        if not baseline_ok:
            summary.completed_at = datetime.now(UTC)
            summary.total_duration_seconds = time.time() - start_time
            for _ in mutations:
                summary.error += 1
            return summary

        # Execute mutations using local distributor directly
        if progress_callback:
            progress_callback(0, len(mutations), "", "running")

        # Save current working directory
        original_cwd = str(Path.cwd())
        # The distributor runs the test command in a child process that
        # inherits this process's environment, so PYTHONPATH is set here
        # rather than passed to the distributor (which does not accept it).
        # Without it a src-layout project cannot import its own package and
        # every mutant is reported as an error.
        original_pythonpath = os.environ.get("PYTHONPATH")
        python_path_entries = [str(p) for p in self._python_paths()]
        if original_pythonpath:
            python_path_entries.append(original_pythonpath)
        os.environ["PYTHONPATH"] = os.pathsep.join(python_path_entries)
        try:
            # Change to project root for correct module_path resolution
            os.chdir(self.project_root)

            with use_db(self._session_file, mode=WorkDB.Mode.open) as work_db:
                pending = list(work_db.pending_work_items)
                total_pending = len(pending)

                def on_task_complete(job_id: str, work_result: Any) -> None:
                    work_db.set_result(job_id, work_result)
                    if progress_callback:
                        status_str = work_result_to_status(work_result).value
                        for i, mut in enumerate(mutations):
                            if mut.mutation_id == job_id:
                                progress_callback(i + 1, total_pending, job_id, status_str)
                                break

                # Run local distributor
                distributor = LocalDistributor()
                distributor(
                    work_db.pending_work_items,
                    self.config.test_command,
                    self.config.timeout_seconds,
                    {},
                    on_task_complete=on_task_complete,
                )
        finally:
            os.chdir(original_cwd)
            if original_pythonpath is None:
                os.environ.pop("PYTHONPATH", None)
            else:
                os.environ["PYTHONPATH"] = original_pythonpath

        # Parse results from database
        with use_db(self._session_file, mode=WorkDB.Mode.open) as work_db:
            results = list(work_db.results)

        for job_id, result_data in results:
            status = work_result_to_status(result_data)
            mut_result = MutationResult(
                mutation_id=job_id,
                status=status,
                test_output=result_data.output or "",
                duration_seconds=0.0,  # Not available from work_db
                exit_code=0 if status == MutationStatus.SURVIVED else 1,
                error_message="",
            )
            self._results.append(mut_result)

        self._apply_counts(summary, self._results)

        # Calculate mutation score
        summary.mutation_score = summary.detection_rate

        summary.total_duration_seconds = time.time() - start_time
        summary.completed_at = datetime.now(UTC)

        return summary

    @staticmethod
    def _apply_counts(summary: MutationSummary, results: list[MutationResult]) -> None:
        """Fill the summary's outcome counters from the collected results.

        Every status has its own counter, so no outcome is grouped with
        another and none disappears from the totals.
        """
        counts = count_outcomes(result.status for result in results)
        for status_value, counter in STATUS_COUNTER_FIELDS.items():
            setattr(summary, counter, counts.get(status_value, 0))

    def generate_report(
        self,
        summary: MutationSummary,
        output_path: Path | None = None,
    ) -> dict[str, Any]:
        """Generate structured report."""
        report = {
            "summary": summary.to_dict(),
            "mutations": [m.to_dict() for m in self._mutations],
            "results": [r.to_dict() for r in self._results],
            "config": {
                "source_dirs": [str(p) for p in self.config.source_dirs],
                "test_command": self.config.test_command,
                "test_args": self.config.test_args,
                "timeout_seconds": self.config.timeout_seconds,
                "max_mutations": self.config.max_mutations,
            },
        }

        if output_path:
            output_path.write_text(json.dumps(report, indent=2))

        return report

    def cleanup(self) -> None:
        """Clean up temporary files."""
        if self._temp_dir and self._temp_dir.exists():
            import shutil

            shutil.rmtree(self._temp_dir, ignore_errors=True)


def create_cosmic_ray_adapter(
    project_root: Path,
    source_dirs: list[str],
    test_command: str = "python -m pytest",
    test_args: list[str] | None = None,
    timeout_seconds: int = 60,
    max_mutations: int | None = None,
    exclude_patterns: list[str] | None = None,
    baseline_timeout_seconds: int = 120,
    parallel_workers: int = 1,
    resource_limits: ResourceLimits | None = None,
) -> CosmicRayAdapter:
    """Factory function to create a CosmicRayAdapter with common defaults."""
    config = MutationTestConfig(
        source_dirs=[Path(d) for d in source_dirs],
        test_command=test_command,
        test_args=test_args or [],
        timeout_seconds=timeout_seconds,
        max_mutations=max_mutations,
        exclude_patterns=exclude_patterns or [],
        baseline_timeout_seconds=baseline_timeout_seconds,
        parallel_workers=parallel_workers,
    )
    return CosmicRayAdapter(config, project_root, resource_limits)
