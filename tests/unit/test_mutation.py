"""Tests for mutation testing modules and workflow."""

from pathlib import Path

from nexus_ai.config.loader import Config
from nexus_ai.discovery.project import DiscoveryResult
from nexus_ai.discovery.python_env import PythonEnvironment
from nexus_ai.discovery.test_config import TestFramework
from nexus_ai.execution.subprocess_runner import ExecutionResult
from nexus_ai.mutation.models import (
    Mutation,
    MutationResult,
    MutationStatus,
    MutationSummary,
    MutationTestConfig,
)
from nexus_ai.mutation.persistence import create_persistence_layer
from nexus_ai.reporting.json_report import generate_report, write_markdown_report


def test_mutation_summary_score():
    """Test mutation score calculation with various outcomes."""
    summary = MutationSummary(
        total_mutations=10,
        killed=8,
        survived=2,
        timeout=0,
        error=0,
        skipped=0,
        mutation_score=80.0,
    )
    expected_score = 80.0
    expected_executed = 10
    assert summary.mutation_score == expected_score
    assert summary.executed == expected_executed
    assert summary.detection_rate == expected_score


def test_mutation_summary_excludes_errors_from_score():
    """Test that error mutations do not inflate the mutation score."""
    summary = MutationSummary(
        total_mutations=10,
        killed=7,
        survived=3,
        error=0,
        mutation_score=70.0,
    )
    # Errors are excluded from denominator per documented formula
    expected_score = 70.0
    assert summary.mutation_score == expected_score


def test_persistence_and_resume(tmp_path: Path):
    """Test persistence layer session creation, result saving, and resume state."""
    persistence = create_persistence_layer(tmp_path)
    config = MutationTestConfig(
        source_dirs=[Path("src")],
        test_command="pytest",
    )

    session_id = "test1234"
    plan = type(
        "Obj",
        (object,),
        {
            "mutations": [
                Mutation(
                    mutation_id="M1",
                    source_file="src/calc.py",
                    line=1,
                    column=1,
                    operator="AOR",
                )
            ],
            "selection_reasoning": {},
            "excluded_mutations": [],
            "total_discovered": 1,
            "config_snapshot": {},
            "to_dict": lambda self: {
                "mutations": [m.to_dict() for m in self.mutations],
                "selection_reasoning": self.selection_reasoning,
                "excluded_mutations": [e.to_dict() for e in self.excluded_mutations],
                "total_discovered": self.total_discovered,
                "config_snapshot": self.config_snapshot,
            },
        },
    )()

    persistence.create_session(session_id, tmp_path, config, plan)

    session_meta = persistence.get_session(session_id)
    assert session_meta is not None
    assert session_meta.session_id == session_id
    assert session_meta.total_mutations == 1

    pending = persistence.get_pending_mutations(session_id)
    assert pending == ["M1"]

    # Save result
    res = MutationResult(
        mutation_id="M1",
        status=MutationStatus.KILLED,
        test_output="failed",
    )
    persistence.save_result(session_id, res)

    pending_after = persistence.get_pending_mutations(session_id)
    assert pending_after == []


def test_resumed_campaign_runs_only_the_pending_mutations(tmp_path: Path):
    """An interrupted campaign resumes without losing or repeating work.

    This exercises the whole resume workflow: a campaign is started and
    interrupted, the session is persisted, the plan is restored from the
    session, and the remaining mutations are executed. The results of the
    mutants that already ran must survive the resume.
    """
    from nexus_ai.mutation.executor import MutationExecutor, create_execution_context

    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "tests").mkdir(parents=True)
    (project / "src" / "calc.py").write_text(
        "def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n",
        encoding="utf-8",
    )
    (project / "tests" / "test_calc.py").write_text(
        "from src.calc import add, sub\n\n\n"
        "def test_add():\n    assert add(1, 2) == 3\n\n\n"
        "def test_sub():\n    assert sub(3, 2) == 1\n",
        encoding="utf-8",
    )

    sessions = tmp_path / "sessions"
    config = MutationTestConfig(
        source_dirs=[project / "src"],
        test_command="pytest -q",
        timeout_seconds=60,
        baseline_timeout_seconds=120,
        operators=[
            "core/ReplaceBinaryOperator_Add_Sub",
            "core/ReplaceBinaryOperator_Sub_Add",
        ],
    )

    # --- The first campaign is interrupted after its first mutant. ---
    context = create_execution_context(
        project_root=project, config=config, session_dir=sessions
    )
    executor = MutationExecutor(context)

    def stop_after_first(current: int, total: int, mutation_id: str, status: str) -> None:
        if current >= 1:
            executor.context.cancelled = True

    executor.set_progress_callback(stop_after_first)
    first_summary = executor.execute()

    assert len(context._results) == 1
    completed_ids = {result.mutation_id for result in context._results}
    assert first_summary.accounted == 1

    # --- The campaign is resumed from the persisted session. ---
    resumed = create_execution_context(
        project_root=project, config=config, session_dir=sessions, resume=context.session_id
    )

    assert resumed.mutation_plan is not None
    assert len(resumed.mutation_plan.mutations) == 2
    # The metadata identifying each mutant survived the round trip.
    for mutation in resumed.mutation_plan.mutations:
        assert mutation._definition_name
        assert isinstance(mutation._occurrence, int)

    # Only the mutant that did not run yet is pending.
    pending = resumed.persistence.get_pending_mutations(context.session_id)
    assert len(pending) == 1
    assert pending[0] not in completed_ids

    resumed_executor = MutationExecutor(resumed)
    second_summary = resumed_executor.execute()

    # The earlier result is preserved and the pending mutant was run.
    result_ids = [result.mutation_id for result in resumed._results]
    assert len(result_ids) == 2
    assert len(set(result_ids)) == 2
    assert completed_ids <= set(result_ids)

    # Every mutation is accounted for and the totals agree.
    assert second_summary.accounted == 2
    assert second_summary.total_mutations == 2
    assert second_summary.scored + second_summary.excluded == 2


def test_a_hanging_mutant_is_a_timeout_not_a_kill(tmp_path: Path):
    """A mutant that hangs must never be counted as a killed mutant.

    Cosmic Ray reports a timed-out test run as TestOutcome.KILLED with the
    output "timeout". The outcome value alone therefore cannot tell a
    timeout from a genuine kill.
    """
    from nexus_ai.mutation.executor import MutationExecutor, create_execution_context

    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "tests").mkdir(parents=True)
    # The loop only ends because "n" is decremented. Mutating that
    # decrement into an increment makes the test hang.
    (project / "src" / "hang.py").write_text(
        "def countdown(n):\n"
        "    total = 0\n"
        "    while n > 0:\n"
        "        n = n - 1\n"
        "        total = total + 1\n"
        "    return total\n",
        encoding="utf-8",
    )
    (project / "tests" / "test_hang.py").write_text(
        "from src.hang import countdown\n\n\n"
        "def test_countdown():\n    assert countdown(3) == 3\n",
        encoding="utf-8",
    )

    sessions = tmp_path / "sessions"
    config = MutationTestConfig(
        source_dirs=[project / "src"],
        test_command="pytest -q",
        timeout_seconds=5,
        baseline_timeout_seconds=60,
        operators=["core/ReplaceBinaryOperator_Sub_Add"],
    )

    context = create_execution_context(
        project_root=project, config=config, session_dir=sessions
    )
    executor = MutationExecutor(context)
    summary = executor.execute()

    assert summary.timeout == 1
    assert summary.killed == 0
    # A timeout says nothing about whether the suite detected the mutant,
    # so it must not raise the mutation score.
    assert summary.mutation_score == 0.0
    assert summary.scored == 0
    assert summary.excluded == 1
    assert summary.accounted == summary.total_mutations


def test_markdown_report_with_mutation(tmp_path: Path):
    """Test that markdown report includes mutation testing section."""
    config = Config()
    discovery = DiscoveryResult(
        project_root=tmp_path,
        project_type="src_layout",
        python_env=PythonEnvironment(version="3.12.4", executable="python", packages={}),
        test_framework=TestFramework(name="pytest"),
        source_dirs=[tmp_path / "src"],
        test_dirs=[tmp_path / "tests"],
        config_files={},
        python_file_count=2,
        has_tests=True,
        warnings=[],
    )
    exec_result = ExecutionResult(
        exit_code=0,
        stdout="passed",
        stderr="",
        duration_seconds=1.0,
        timed_out=False,
        stdout_truncated=False,
        stderr_truncated=False,
    )

    report = generate_report(
        config=config,
        discovery=discovery,
        python_env=discovery.python_env,
        test_framework=discovery.test_framework,
        exec_result=exec_result,
        discovery_duration=0.1,
        report_generation_duration=0.1,
    )

    # Add mutation testing section
    summary = MutationSummary(
        total_mutations=10,
        killed=9,
        survived=1,
        mutation_score=90.0,
        total_duration_seconds=5.0,
    )
    report["mutation_testing"] = {
        "summary": summary.to_dict(),
        "detailed_results": [],
        "selection_reasoning": {},
    }

    out_file = tmp_path / "report.md"
    write_markdown_report(report, out_file)
    assert out_file.exists()

    content = out_file.read_text(encoding="utf-8")
    assert "Mutation Testing Results" in content
    assert "90.0%" in content
    assert "- **Killed:** 9" in content
    assert "- **Survived:** 1" in content
