"""Mutation executor that orchestrates the full mutation testing workflow."""

import tempfile
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nexus_ai.analysis.analyzer import TestAnalysisResult
from nexus_ai.mutation.classifier import OutcomeClassifier, create_classifier
from nexus_ai.mutation.cosmic_ray_adapter import (
    CosmicRayAdapter,
    create_cosmic_ray_adapter,
    work_result_to_status,
)
from nexus_ai.mutation.models import (
    STATUS_COUNTER_FIELDS,
    Mutation,
    MutationResult,
    MutationStatus,
    MutationSummary,
    MutationTestConfig,
    count_outcomes,
)
from nexus_ai.mutation.persistence import (
    PersistenceLayer,
    create_persistence_layer,
)
from nexus_ai.mutation.planner import MutationPlan, MutationPlanner
from nexus_ai.mutation.workspace import WorkspaceManager, create_workspace_manager


@dataclass
class ExecutionContext:
    """Context for mutation execution."""

    session_id: str
    session_dir: Path
    config: MutationTestConfig
    project_root: Path
    analysis_result: TestAnalysisResult | None = None
    mutation_plan: MutationPlan | None = None
    adapter: CosmicRayAdapter | None = None
    persistence: PersistenceLayer | None = None
    workspace: WorkspaceManager | None = None
    classifier: OutcomeClassifier | None = None
    started_at: datetime = field(default_factory=datetime.now)
    cancelled: bool = False
    _results: list[MutationResult] = field(default_factory=list)


class MutationExecutor:
    """Executes mutation testing with full workflow management."""

    def __init__(self, context: ExecutionContext):
        self.context = context
        self._progress_callback: Callable[..., None] | None = None

    def set_progress_callback(self, callback: Callable[[int, int, str, str], None]) -> None:
        """Set progress callback function."""
        self._progress_callback = callback

    def _emit_progress(self, current: int, total: int, mutation_id: str, status: str) -> None:
        """Emit progress update."""
        if self._progress_callback:
            self._progress_callback(current, total, mutation_id, status)

    def execute(self) -> MutationSummary:
        """Execute the full mutation testing workflow."""
        # Initialize components
        self._initialize_components()

        # Load or create mutation plan
        if self.context.mutation_plan is None:
            self._discover_and_plan()

        # Initialize persistence with plan
        self._initialize_persistence()

        # Restore the Cosmic Ray session. On a resumed run the session is
        # rebuilt from the persisted plan, so it does not depend on the
        # discovery step having run in this process.
        if not self._ensure_cosmic_ray_session():
            return self._create_failed_summary("Failed to restore the Cosmic Ray session")

        # Run baseline tests
        if not self._run_baseline():
            return self._create_failed_summary("Baseline tests failed")

        # Execute mutations
        summary = self._execute_mutations()

        # Finalize
        self._finalize(summary)

        return summary

    def _initialize_components(self) -> None:
        """Initialize all components."""
        # Create classifier
        self.context.classifier = create_classifier()

        # Create Cosmic Ray adapter
        self.context.adapter = create_cosmic_ray_adapter(
            project_root=self.context.project_root,
            source_dirs=[str(d) for d in self.context.config.source_dirs],
            test_command=self.context.config.test_command,
            test_args=self.context.config.test_args,
            timeout_seconds=self.context.config.timeout_seconds,
            max_mutations=self.context.config.max_mutations,
            exclude_patterns=self.context.config.exclude_patterns,
            baseline_timeout_seconds=self.context.config.baseline_timeout_seconds,
        )

        # Create workspace manager
        self.context.workspace = create_workspace_manager(
            project_root=self.context.project_root,
            source_dirs=self.context.config.source_dirs,
            workspace_dir=self.context.config.workspace_dir,
        )
        self.context.workspace.initialize()

    def _discover_and_plan(self) -> None:
        """Discover mutations and create execution plan."""
        self._emit_progress(0, 0, "", "discovering")

        assert self.context.adapter is not None
        all_mutations = self.context.adapter.discover_mutations()

        planner = MutationPlanner(
            config=self.context.config,
            project_root=self.context.project_root,
            analysis_result=self.context.analysis_result,
        )
        self.context.mutation_plan = planner.create_plan(all_mutations)

    def _ensure_cosmic_ray_session(self) -> bool:
        """Make sure the adapter has a Cosmic Ray session holding the plan.

        Session initialization does not depend on the discovery step, so
        the session can always be rebuilt from the plan. A resumed run
        needs this: the previous run's temporary session directory is gone
        by then, and the session has to be recreated from the persisted
        plan.

        The work items that already have a result are marked as completed,
        so a mutant that already ran is not run a second time.
        """
        assert self.context.adapter is not None
        assert self.context.persistence is not None

        mutations = self.context.mutation_plan.mutations if self.context.mutation_plan else []

        if self._session_holds_plan(mutations):
            return True

        # The results of the earlier run are handed to the adapter so that
        # the restored session knows which mutants are already done.
        previous_results = self.context.persistence.get_results(self.context.session_id)
        self.context.adapter._results = list(previous_results)

        try:
            self.context.adapter.restore_session(mutations)
        except Exception as e:
            self._emit_progress(0, len(mutations), "", "session_restore_failed")
            self.context.persistence.update_session_status(
                self.context.session_id, "session_restore_failed"
            )
            self.context.adapter._restore_error = str(e)
            return False

        return True

    def _session_holds_plan(self, mutations: list[Mutation]) -> bool:
        """Whether the adapter's session already holds exactly the plan.

        The session left behind by the discovery step holds every
        mutation Cosmic Ray found, which is not the same set as the
        selected plan. The work items are compared so that such a
        session is rebuilt rather than used.
        """
        adapter = self.context.adapter
        if adapter is None:
            return False

        session_file = adapter._session_file
        if session_file is None or not session_file.exists():
            return False

        try:
            from cosmic_ray.work_db import WorkDB, use_db

            with use_db(str(session_file), mode=WorkDB.Mode.open) as work_db:
                job_ids = {item.job_id for item in work_db.work_items}
        except Exception:
            return False

        return job_ids == {mutation.mutation_id for mutation in mutations}

    def _initialize_persistence(self) -> None:
        """Initialize persistence layer.

        When resuming, the session row already exists in the database.
        Re-creating it would violate the primary key, so the existing
        session is marked as running instead.
        """
        self.context.persistence = create_persistence_layer(self.context.session_dir)

        existing = self.context.persistence.get_session(self.context.session_id)
        if existing is not None:
            self.context.persistence.update_session_status(self.context.session_id, "running")
            return

        self.context.persistence.create_session(
            session_id=self.context.session_id,
            project_root=self.context.project_root,
            config=self.context.config,
            mutation_plan=self.context.mutation_plan,
        )

    def _run_baseline(self) -> bool:
        """Run baseline tests."""
        self._emit_progress(
            0,
            len(self.context.mutation_plan.mutations) if self.context.mutation_plan else 0,
            "",
            "baseline",
        )

        assert self.context.adapter is not None
        baseline_ok, _baseline_output = self.context.adapter.run_baseline_tests()

        if not baseline_ok:
            self._emit_progress(0, 0, "", "baseline_failed")
            if self.context.persistence:
                self.context.persistence.update_session_status(
                    self.context.session_id, "baseline_failed"
                )
        else:
            self._emit_progress(
                0,
                len(self.context.mutation_plan.mutations) if self.context.mutation_plan else 0,
                "",
                "baseline_passed",
            )

        return baseline_ok

    def _execute_mutations(self) -> MutationSummary:
        """Execute all mutations."""
        if not self.context.mutation_plan:
            return MutationSummary()

        mutations = self.context.mutation_plan.mutations
        total = len(mutations)

        self._emit_progress(0, total, "", "running")

        summary = MutationSummary(
            total_mutations=total,
            started_at=datetime.now(UTC),
        )

        assert self.context.adapter is not None
        assert self.context.persistence is not None
        assert self.context.classifier is not None

        # Collect per-mutation results for reporting. On resume, the results
        # already recorded in the database are loaded first so that the
        # report covers the whole session, not only the mutations executed
        # in this run.
        self.context._results = self.context.persistence.get_results(self.context.session_id)

        # Get pending mutations from persistence (for resume support)
        pending_ids = self.context.persistence.get_pending_mutations(self.context.session_id)
        pending_mutations = [m for m in mutations if m.mutation_id in pending_ids]

        # Wall-clock budget for the whole mutation run. Monotonic clock so
        # that a system clock change cannot extend or shorten the budget.
        run_start = time.monotonic()
        max_total_seconds = self.context.config.max_total_duration_seconds

        for i, mutation in enumerate(pending_mutations):
            if self.context.cancelled:
                self._emit_progress(i, total, mutation.mutation_id, "cancelled")
                break

            if max_total_seconds and (time.monotonic() - run_start) >= max_total_seconds:
                self._emit_progress(i, total, mutation.mutation_id, "budget_exceeded")
                summary.skipped += total - i
                break

            self._emit_progress(i, total, mutation.mutation_id, "running")

            # Execute single mutation
            result = self._execute_single_mutation(mutation)

            # Classify outcome
            classified = self.context.classifier.classify(result)

            # Update status based on classification
            result.status = classified.status

            # Save result
            self.context.persistence.save_result(self.context.session_id, result, classified)
            self.context._results.append(result)

            self._emit_progress(i + 1, total, mutation.mutation_id, result.status.value)

        # The summary describes the whole session, not only the mutations
        # executed in this invocation: on resume, the results recorded
        # earlier must still be counted.
        self._summarize_results(summary, self.context._results)

        # Calculate mutation score with transparent formula
        summary.mutation_score = self._calculate_mutation_score(summary)
        summary.total_duration_seconds = time.monotonic() - run_start
        summary.completed_at = datetime.now(UTC)

        return summary

    @staticmethod
    def _summarize_results(summary: MutationSummary, results: list[MutationResult]) -> None:
        """Recompute the summary counts from a set of mutation results.

        Every status has its own counter, so no outcome is grouped with
        another and none disappears from the totals. The sum of the
        counters equals the number of results that were accounted for.
        """
        counts = count_outcomes(result.status for result in results)
        for status_value, counter in STATUS_COUNTER_FIELDS.items():
            setattr(summary, counter, counts.get(status_value, 0))

    def _execute_single_mutation(self, mutation: Mutation) -> MutationResult:
        """Execute a single mutation test."""
        assert self.context.adapter is not None

        # Use the adapter's execute_mutation method
        # But we need to handle the session properly
        # The adapter already has a session with selected mutations
        # We'll use Cosmic Ray's work_db directly for individual execution
        import os

        from cosmic_ray.distribution.local import LocalDistributor
        from cosmic_ray.work_db import WorkDB, use_db

        start_time = time.time()

        # Create a temporary session for this single mutation
        # Or use the existing session and filter
        # For now, use the adapter's approach but track individual results

        # We'll use the existing session file and run just this mutation
        # by using the local distributor with a single work item
        with use_db(str(self.context.adapter._session_file), mode=WorkDB.Mode.open) as work_db:
            # Find the work item for this mutation
            work_item = None
            for item in work_db.pending_work_items:
                if item.job_id == mutation.mutation_id:
                    work_item = item
                    break

            if not work_item:
                # Check if already completed
                for job_id, result in work_db.results:
                    if job_id == mutation.mutation_id:
                        # Already done, reconstruct result
                        return self._reconstruct_result(job_id, result)

            if work_item:
                # Execute just this work item
                result_holder = {}

                def on_complete(job_id: str, work_result: Any) -> None:
                    result_holder["result"] = work_result

                # Change to project root for correct module resolution.
                # The distributor's test subprocess inherits this process's
                # environment, so PYTHONPATH is set here to let a src-layout
                # project import its own package. Without it the test run
                # fails with ModuleNotFoundError and every mutant is
                # misreported as an error.
                original_cwd = str(Path.cwd())
                original_pythonpath = os.environ.get("PYTHONPATH")
                python_path_entries = [str(self.context.project_root)]
                for source_dir in self.context.config.source_dirs:
                    entry = str(source_dir)
                    if entry not in python_path_entries:
                        python_path_entries.append(entry)
                if original_pythonpath:
                    python_path_entries.append(original_pythonpath)
                os.environ["PYTHONPATH"] = os.pathsep.join(python_path_entries)
                try:
                    os.chdir(str(self.context.project_root))
                    distributor = LocalDistributor()
                    distributor(
                        [work_item],
                        self.context.config.test_command,
                        self.context.config.timeout_seconds,
                        {},
                        on_task_complete=on_complete,
                    )
                finally:
                    os.chdir(original_cwd)
                    if original_pythonpath is None:
                        os.environ.pop("PYTHONPATH", None)
                    else:
                        os.environ["PYTHONPATH"] = original_pythonpath

                if "result" in result_holder:
                    work_result = result_holder["result"]
                    duration = time.time() - start_time

                    # Convert Cosmic Ray result to our format. A timeout is
                    # detected before the outcome value is mapped, so a
                    # hanging mutant is never counted as a killed one.
                    status = work_result_to_status(work_result)

                    return MutationResult(
                        mutation_id=mutation.mutation_id,
                        status=status,
                        test_output=work_result.output or "",
                        duration_seconds=duration,
                        exit_code=0 if status == MutationStatus.SURVIVED else 1,
                        error_message="",
                    )

        # Fallback
        duration = time.time() - start_time
        return MutationResult(
            mutation_id=mutation.mutation_id,
            status=MutationStatus.ERROR,
            test_output="Failed to execute mutation",
            duration_seconds=duration,
            exit_code=-1,
            error_message="Mutation not found in session",
        )

    def _reconstruct_result(self, job_id: str, work_result: Any) -> MutationResult:
        """Reconstruct MutationResult from Cosmic Ray WorkResult."""
        status = work_result_to_status(work_result)

        return MutationResult(
            mutation_id=job_id,
            status=status,
            test_output=work_result.output or "",
            duration_seconds=0.0,
            exit_code=0 if status == MutationStatus.SURVIVED else 1,
            error_message="",
        )

    def _calculate_mutation_score(self, summary: MutationSummary) -> float:
        """Calculate mutation score with transparent formula.

        Formula: killed / (killed + survived) * 100

        Outcomes that do not show whether the test suite detected the
        mutant (timeout, error, invalid, incompetent, inconclusive,
        equivalent candidate) and outcomes that were never run (skipped)
        are EXCLUDED from the denominator and reported separately. This is
        documented and explicit.
        """
        return summary.detection_rate

    def _create_failed_summary(self, reason: str) -> MutationSummary:
        """Create a summary for failed execution."""
        total = len(self.context.mutation_plan.mutations) if self.context.mutation_plan else 0
        summary = MutationSummary(
            total_mutations=total,
            error=total,
            started_at=datetime.now(UTC),
            completed_at=datetime.now(UTC),
        )
        return summary

    def _finalize(self, summary: MutationSummary) -> None:
        """Finalize execution."""
        if self.context.persistence:
            status = "completed" if not self.context.cancelled else "cancelled"
            self.context.persistence.update_session_status(self.context.session_id, status)

        # Release the temporary workspace. The workspace manager creates its
        # directory eagerly, so leaving it behind leaks one temp directory
        # per mutation run. Only a workspace that NEXUS-AI itself created
        # under the system temp directory is removed; a caller-supplied
        # ``--session-dir`` is left alone.
        if self.context.workspace:
            self.context.workspace.cleanup()

        # Release the Cosmic Ray adapter's temporary session directory for
        # the same reason.
        if self.context.adapter:
            self.context.adapter.cleanup()

        self._emit_progress(
            summary.killed + summary.survived + summary.timeout + summary.error,
            summary.total_mutations,
            "",
            "completed" if not self.context.cancelled else "cancelled",
        )

    def cancel(self) -> None:
        """Request cancellation of execution."""
        self.context.cancelled = True


def create_execution_context(
    project_root: Path,
    config: MutationTestConfig,
    analysis_result: TestAnalysisResult | None = None,
    session_dir: Path | None = None,
    resume: str | None = None,
) -> ExecutionContext:
    """Factory function to create an execution context."""
    if resume and session_dir:
        persistence = create_persistence_layer(session_dir)
        session_meta = persistence.get_session(resume)
        if session_meta and session_meta.mutation_plan:
            plan_data = session_meta.mutation_plan
            # The plan is restored through Mutation.from_dict so that the
            # metadata identifying a mutant (its occurrence and its
            # definition name) survives the round trip. Without it the
            # resumed Cosmic Ray session addresses the wrong mutants.
            mutations = [Mutation.from_dict(m) for m in plan_data.get("mutations", [])]
            excluded = [Mutation.from_dict(m) for m in plan_data.get("excluded_mutations", [])]
            plan = MutationPlan(
                mutations=mutations,
                selection_reasoning=plan_data.get("selection_reasoning", {}),
                excluded_mutations=excluded,
                total_discovered=plan_data.get("total_discovered", len(mutations)),
                config_snapshot=plan_data.get("config_snapshot", {}),
            )
            return ExecutionContext(
                session_id=resume,
                session_dir=session_dir,
                config=config,
                project_root=project_root,
                analysis_result=analysis_result,
                mutation_plan=plan,
                persistence=persistence,
            )

    session_id = str(uuid.uuid4())[:8]
    session_dir = session_dir or Path(tempfile.gettempdir()) / f"nexus_ai_mutation_{session_id}"

    return ExecutionContext(
        session_id=session_id,
        session_dir=session_dir,
        config=config,
        project_root=project_root,
        analysis_result=analysis_result,
    )


def create_mutation_executor(
    project_root: Path,
    config: MutationTestConfig,
    analysis_result: TestAnalysisResult | None = None,
    session_dir: Path | None = None,
    resume: str | None = None,
) -> MutationExecutor:
    """Factory function to create a mutation executor."""
    context = create_execution_context(project_root, config, analysis_result, session_dir, resume)
    return MutationExecutor(context)
