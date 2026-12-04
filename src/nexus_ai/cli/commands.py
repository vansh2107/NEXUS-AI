"""NEXUS-AI CLI commands."""

import json
import time
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from nexus_ai.analysis import TestAnalysisResult, analyze_test_suite
from nexus_ai.config.loader import Config, load_config
from nexus_ai.config.schema import validate_config, validate_report
from nexus_ai.discovery.project import DiscoveryResult, discover_project
from nexus_ai.discovery.python_env import PythonEnvironment
from nexus_ai.discovery.test_config import TestFramework, detect_test_framework
from nexus_ai.execution.subprocess_runner import BaselineRunner, ExecutionResult
from nexus_ai.execution.workspace import Workspace
from nexus_ai.mutation import (
    MutationExecutor,
    MutationSummary,
    MutationTestConfig,
    create_mutation_executor,
)
from nexus_ai.reporting.json_report import (
    generate_report,
    write_json_report,
    write_markdown_report,
)

app = typer.Typer(
    name="nexus-ai",
    help="Independent software verification and behavioural testing engine",
    add_completion=False,
    no_args_is_help=True,
)

console = Console()

# A second console used for output that originates outside NEXUS-AI (test
# suite stdout/stderr, tool output). Rich interprets ``[square bracket]``
# sequences as markup by default, so untrusted text containing a stray tag
# such as ``[/bold]`` raises MarkupError and aborts the command, and text
# such as ``[red]...`` silently renders as styled output. Markup is
# disabled for these streams so that hostile or merely unusual output is
# printed verbatim instead of crashing or being re-interpreted.
plain_console = Console(markup=False, highlight=False)


# ``typer.Exit`` derives from ``RuntimeError``, so a bare ``except
# Exception`` around a command body swallows the exit signal and replaces
# it with a generic failure. That turned a deliberate "user cancelled"
# (exit code 0) into a hard error (exit code 1) and printed a meaningless
# "Error: 0" line. Commands re-raise it untouched.
def _exit(code: int = 0) -> typer.Exit:
    """Build a ``typer.Exit`` that must not be caught by ``except Exception``."""
    return typer.Exit(code)


def _relative_to_project(path: str, project_root: Path) -> str:
    """Express ``path`` relative to ``project_root``.

    Paths outside the project (and paths that cannot be resolved) are
    returned unchanged. Reports are meant to be shareable, so they must not
    embed the analysing user's absolute directory layout.
    """
    try:
        resolved = Path(path).resolve()
        root = project_root.resolve()
        return str(resolved.relative_to(root))
    except (OSError, ValueError):
        return path


def _load_config_with_defaults(config_path: Path | None) -> Config:
    """Load configuration with validation."""
    config = load_config(config_path)
    validate_config(config)
    return config


@app.command()
def discover(
    path: Path = typer.Argument(
        ..., help="Path to Python project", exists=True, file_okay=False, dir_okay=True
    ),
    config_file: Path | None = typer.Option(
        None, "--config", "-c", help="Path to configuration file"
    ),
    output_format: str = typer.Option("table", "--format", "-f", help="Output format: table, json"),
    output_file: Path | None = typer.Option(None, "--output", "-o", help="Write output to file"),
) -> None:
    """Discover Python project structure and configuration."""
    start_time = time.perf_counter()

    try:
        config = _load_config_with_defaults(config_file)

        with console.status("[bold green]Discovering project...", spinner="dots"):
            discovery = discover_project(path, config)

        discovery_duration = time.perf_counter() - start_time

        if output_format == "json":
            output_data = discovery.to_dict()
            output_data["discovery_duration_seconds"] = discovery_duration
            json_output = json.dumps(output_data, indent=2)

            if output_file:
                output_file.write_text(json_output)
                console.print(f"[green]Discovery results written to {output_file}[/green]")
            else:
                # Print raw JSON for programmatic consumption
                print(json_output)
        else:
            # Table format
            _print_discovery_table(discovery, discovery_duration)

    except typer.Exit:
        raise
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1) from None


def _print_discovery_table(discovery: DiscoveryResult, duration: float) -> None:
    """Print discovery results as formatted tables."""
    console.print()
    console.print(
        Panel.fit(
            f"[bold]Project Discovery Results[/bold]\n"
            f"Path: {discovery.project_root}\n"
            f"Type: {discovery.project_type}\n"
            f"Duration: {duration:.3f}s",
            border_style="blue",
        )
    )

    # Project info table
    info_table = Table(title="Project Information")
    info_table.add_column("Property", style="cyan")
    info_table.add_column("Value", style="white")

    info_table.add_row("Project Root", str(discovery.project_root))
    info_table.add_row("Project Type", discovery.project_type)
    info_table.add_row("Python Version", discovery.python_env.version)
    info_table.add_row("Python Executable", discovery.python_env.executable)
    info_table.add_row("Test Framework", discovery.test_framework.name)
    info_table.add_row("Test Command", discovery.test_framework.test_command)
    info_table.add_row("Python Files", str(discovery.python_file_count))
    info_table.add_row("Has Tests", "Yes" if discovery.has_tests else "No")

    if discovery.python_env.virtual_env:
        info_table.add_row("Virtual Env", str(discovery.python_env.virtual_env))

    console.print(info_table)

    # Config files table
    if any(discovery.config_files.values()):
        config_table = Table(title="Configuration Files")
        config_table.add_column("File", style="cyan")
        config_table.add_column("Path", style="white")

        for name, path in discovery.config_files.items():
            if path:
                config_table.add_row(name, str(path.relative_to(discovery.project_root)))

        console.print(config_table)

    # Source directories
    if discovery.source_dirs:
        source_table = Table(title="Source Directories")
        source_table.add_column("Directory", style="cyan")
        source_table.add_column("Python Files", style="white")

        for src in discovery.source_dirs:
            rel = src.relative_to(discovery.project_root)
            console.print(f"  [cyan]{rel}[/cyan]")

    # Test directories
    if discovery.test_dirs:
        test_table = Table(title="Test Directories")
        test_table.add_column("Directory", style="cyan")
        test_table.add_column("Status", style="white")

        for test_dir in discovery.test_dirs:
            rel = test_dir.relative_to(discovery.project_root)
            has_test_files = any(test_dir.rglob("test_*.py") or test_dir.rglob("*_test.py"))
            status = "Has tests" if has_test_files else "Empty"
            console.print(f"  [cyan]{rel}[/cyan] - {status}")

    # Warnings
    if discovery.warnings:
        console.print()
        console.print(
            Panel.fit("\n".join(discovery.warnings), title="Warnings", border_style="yellow")
        )


@app.command()
def run_baseline(
    path: Path = typer.Argument(
        ..., help="Path to Python project", exists=True, file_okay=False, dir_okay=True
    ),
    config_file: Path | None = typer.Option(
        None, "--config", "-c", help="Path to configuration file"
    ),
    auto_approve: bool = typer.Option(
        False, "--auto-approve", "-y", help="Skip interactive approval (for CI)"
    ),
    output_dir: Path | None = typer.Option(
        None, "--output-dir", "-o", help="Directory for report output"
    ),
    output_formats: list[str] = typer.Option(
        ["json", "markdown"], "--format", "-f", help="Report formats"
    ),
    analyze_tests: bool = typer.Option(
        True, "--analyze-tests/--no-analyze-tests", help="Include static test suite analysis"
    ),
) -> None:
    """Run baseline tests and generate verification report."""
    overall_start = time.perf_counter()

    try:
        config = _load_config_with_defaults(config_file)

        # Use config output directory if not specified
        if output_dir is None:
            output_dir = Path(config.output.report_directory)

        output_dir.mkdir(parents=True, exist_ok=True)

        # Discovery phase
        with console.status("[bold green]Discovering project...", spinner="dots"):
            discovery_start = time.perf_counter()
            discovery = discover_project(path, config)
            discovery_duration = time.perf_counter() - discovery_start

        console.print(f"[green]Discovered {discovery.project_type} project[/green]")

        # Detect test framework
        test_framework = detect_test_framework(discovery.project_root, discovery.test_dirs)
        python_env = PythonEnvironment.detect(discovery.project_root)

        # Execution phase
        workspace = Workspace()

        console.print()
        console.print("[bold]Running baseline tests...[/bold]")

        runner = BaselineRunner(
            config=config,
            discovery=discovery,
            python_env=python_env,
            test_framework=test_framework,
            workspace=workspace,
        )

        exec_result = runner.run(auto_approve=auto_approve)

        # Test analysis phase
        test_analysis = None
        test_analysis_duration = 0.0
        if analyze_tests and discovery.has_tests:
            with console.status("[bold green]Analyzing test suite...", spinner="dots"):
                analysis_start = time.perf_counter()
                test_analysis = analyze_test_suite(discovery, config.project.exclude_patterns)
                test_analysis_duration = time.perf_counter() - analysis_start
            console.print(
                f"[green]Test analysis complete: {test_analysis.files_analyzed} files, {len(test_analysis.findings)} findings[/green]"
            )

        # Report generation
        with console.status("[bold green]Generating report...", spinner="dots"):
            report_start = time.perf_counter()
            report = generate_report(
                config=config,
                discovery=discovery,
                python_env=python_env,
                test_framework=test_framework,
                exec_result=exec_result,
                discovery_duration=discovery_duration,
                report_generation_duration=0.0,  # Will be updated
                test_analysis=test_analysis,
                test_analysis_duration=test_analysis_duration,
            )
            report_generation_duration = time.perf_counter() - report_start

            # Update report with actual generation duration
            report["runtime_measurements"]["report_generation_duration_seconds"] = (
                report_generation_duration
            )
            report["runtime_measurements"]["total_duration_seconds"] = (
                time.perf_counter() - overall_start
            )

        # Write reports
        run_id = report["run_metadata"]["run_id"]

        for fmt in output_formats:
            if fmt == "json":
                output_path = output_dir / f"nexus-ai-report-{run_id}.json"
                write_json_report(report, output_path)
                console.print(f"[green]JSON report written to {output_path}[/green]")
            elif fmt == "markdown":
                output_path = output_dir / f"nexus-ai-report-{run_id}.md"
                write_markdown_report(report, output_path)
                console.print(f"[green]Markdown report written to {output_path}[/green]")

        # Print summary
        _print_execution_summary(exec_result, run_id, output_dir)

        workspace.cleanup()

    except typer.Exit:
        raise
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1) from None


def _print_execution_summary(exec_result: ExecutionResult, run_id: str, output_dir: Path) -> None:
    """Print execution summary to console."""
    console.print()
    console.print(
        Panel.fit(
            f"[bold]Baseline Execution Complete[/bold]\n"
            f"Run ID: {run_id}\n"
            f"Exit Code: {exec_result.exit_code}\n"
            f"Duration: {exec_result.duration_seconds:.2f}s\n"
            f"Timed Out: {'Yes' if exec_result.timed_out else 'No'}\n"
            f"Reports: {output_dir}",
            border_style="green" if exec_result.is_success() else "red",
        )
    )

    if exec_result.stdout:
        console.print("\n[bold]Stdout (last 500 chars):[/bold]")
        plain_console.print(exec_result.stdout[-500:])

    if exec_result.stderr:
        console.print("\n[bold]Stderr (last 500 chars):[/bold]")
        plain_console.print(exec_result.stderr[-500:])


@app.command()
def version() -> None:
    """Show version information."""
    from nexus_ai import __version__

    console.print(f"nexus-ai version {__version__}")


@app.command(name="analyze-tests")
def analyze_tests(
    path: Path = typer.Argument(
        ..., help="Path to Python project", exists=True, file_okay=False, dir_okay=True
    ),
    config_file: Path | None = typer.Option(
        None, "--config", "-c", help="Path to configuration file"
    ),
    output_format: str = typer.Option("table", "--format", "-f", help="Output format: table, json"),
    output_file: Path | None = typer.Option(None, "--output", "-o", help="Write output to file"),
) -> None:
    """Perform static analysis of test suite (no code execution)."""
    time.perf_counter()

    try:
        config = _load_config_with_defaults(config_file)

        with console.status("[bold green]Discovering project...", spinner="dots"):
            discovery = discover_project(path, config)

        console.print(f"[green]Discovered {discovery.project_type} project[/green]")

        if not discovery.has_tests:
            console.print("[yellow]No tests found in project[/yellow]")
            if output_format == "json":
                result = {
                    "test_files": [],
                    "source_files": [],
                    "relationships": [],
                    "findings": [],
                    "statistics": {},
                    "analysis_duration_seconds": 0.0,
                    "files_analyzed": 0,
                    "syntax_errors_count": 0,
                }
                json_output = json.dumps(result, indent=2)
                if output_file:
                    output_file.write_text(json_output)
                    console.print(f"[green]Analysis results written to {output_file}[/green]")
                else:
                    print(json_output)
            return

        with console.status("[bold green]Analyzing test suite...", spinner="dots"):
            analysis_start = time.perf_counter()
            test_analysis = analyze_test_suite(discovery, config.project.exclude_patterns)
            analysis_duration = time.perf_counter() - analysis_start

        console.print(
            f"[green]Analysis complete: {test_analysis.files_analyzed} files, {len(test_analysis.findings)} findings[/green]"
        )

        if output_format == "json":
            output_data = test_analysis.to_dict()
            output_data["analysis_duration_seconds"] = analysis_duration
            json_output = json.dumps(output_data, indent=2)

            if output_file:
                output_file.write_text(json_output)
                console.print(f"[green]Analysis results written to {output_file}[/green]")
            else:
                print(json_output)
        else:
            _print_analysis_table(test_analysis, analysis_duration)

    except typer.Exit:
        raise
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1) from None


def _print_analysis_table(analysis: TestAnalysisResult, duration: float) -> None:
    """Print test analysis results as formatted tables."""
    console.print()
    console.print(
        Panel.fit(
            f"[bold]Test Suite Analysis Results[/bold]\n"
            f"Duration: {duration:.3f}s\n"
            f"Files Analyzed: {analysis.files_analyzed}\n"
            f"Syntax Errors: {analysis.syntax_errors_count}",
            border_style="blue",
        )
    )

    # Statistics
    stats = analysis.statistics
    stats_table = Table(title="Statistics")
    stats_table.add_column("Metric", style="cyan")
    stats_table.add_column("Value", style="white")

    stats_table.add_row("Source Files", str(stats.get("source_files", 0)))
    stats_table.add_row("Test Files", str(stats.get("test_files", 0)))
    stats_table.add_row("Total Test Functions", str(stats.get("total_test_functions", 0)))
    stats_table.add_row("Total Assertions", str(stats.get("total_assertions", 0)))
    stats_table.add_row("Functions with Assertions", str(stats.get("functions_with_assertions", 0)))
    stats_table.add_row(
        "Functions without Assertions", str(stats.get("functions_without_assertions", 0))
    )
    stats_table.add_row("Parametrized Tests", str(stats.get("parametrized_tests", 0)))
    stats_table.add_row("Fixtures", str(stats.get("fixtures", 0)))
    stats_table.add_row("Test Classes", str(stats.get("test_classes", 0)))
    stats_table.add_row("Confirmed Relationships", str(stats.get("relationships_confirmed", 0)))
    stats_table.add_row("Heuristic Relationships", str(stats.get("relationships_heuristic", 0)))
    stats_table.add_row("Unknown Relationships", str(stats.get("relationships_unknown", 0)))

    console.print(stats_table)

    # Findings by severity
    findings_by_severity = stats.get("findings_by_severity", {})
    if findings_by_severity:
        sev_table = Table(title="Findings by Severity")
        sev_table.add_column("Severity", style="cyan")
        sev_table.add_column("Count", style="white")
        for sev, count in findings_by_severity.items():
            if count > 0:
                color = {
                    "critical": "red",
                    "high": "red",
                    "medium": "yellow",
                    "low": "blue",
                    "informational": "green",
                }.get(sev, "white")
                sev_table.add_row(f"[{color}]{sev}[/{color}]", str(count))
        console.print(sev_table)

    # Findings by category
    findings_by_category = stats.get("findings_by_category", {})
    if findings_by_category:
        cat_table = Table(title="Findings by Category")
        cat_table.add_column("Category", style="cyan")
        cat_table.add_column("Count", style="white")
        for cat, count in findings_by_category.items():
            if count > 0:
                cat_table.add_row(cat, str(count))
        console.print(cat_table)

    # Top findings
    if analysis.findings:
        findings_table = Table(title="Top Findings")
        findings_table.add_column("Severity", style="cyan")
        findings_table.add_column("Category", style="magenta")
        findings_table.add_column("Title", style="white")
        findings_table.add_column("File", style="dim")

        for finding in analysis.findings[:20]:  # Show top 20
            color = {
                "critical": "red",
                "high": "red",
                "medium": "yellow",
                "low": "blue",
                "informational": "green",
            }.get(finding.severity.value, "white")
            related_file = finding.related_files[0] if finding.related_files else "N/A"
            findings_table.add_row(
                f"[{color}]{finding.severity.value}[/{color}]",
                finding.category.value,
                finding.title[:80],
                related_file,
            )
        console.print(findings_table)

    # Relationships
    if analysis.relationships:
        rel_table = Table(title="Source-Test Relationships")
        rel_table.add_column("Source Module", style="cyan")
        rel_table.add_column("Test Module", style="magenta")
        rel_table.add_column("Type", style="white")
        rel_table.add_column("Confidence", style="white")
        rel_table.add_column("Evidence", style="dim")

        for rel in analysis.relationships[:20]:
            rel_table.add_row(
                rel.source_module,
                rel.test_module,
                rel.relationship_type.value,
                rel.confidence.value,
                "; ".join(rel.evidence[:2]),
            )
        console.print(rel_table)


@app.command(name="analyze-mutations")
def analyze_mutations(
    path: Path = typer.Argument(
        ..., help="Path to Python project", exists=True, file_okay=False, dir_okay=True
    ),
    config_file: Path | None = typer.Option(
        None, "--config", "-c", help="Path to configuration file"
    ),
    auto_approve: bool = typer.Option(
        False,
        "--auto-approve",
        "-y",
        help="Skip interactive approval (for CI). NOT RECOMMENDED for untrusted code.",
    ),
    output_dir: Path | None = typer.Option(
        None, "--output-dir", "-o", help="Directory for report output"
    ),
    output_formats: list[str] = typer.Option(
        ["json"], "--format", "-f", help="Report formats: json, markdown"
    ),
    timeout: int = typer.Option(60, "--timeout", "-t", help="Test timeout per mutation (seconds)"),
    baseline_timeout: int = typer.Option(
        120, "--baseline-timeout", help="Baseline test timeout (seconds)"
    ),
    max_mutations: int | None = typer.Option(
        None, "--max-mutations", "-m", help="Maximum mutations to test"
    ),
    source_dir: list[Path] = typer.Option(
        [], "--source-dir", "-s", help="Source directory to mutate (can specify multiple)"
    ),
    exclude: list[str] = typer.Option([], "--exclude", "-e", help="Exclude pattern for modules"),
    operators: list[str] = typer.Option(
        [], "--operator", help="Specific operators to use (default: all)"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Discover mutations but do not execute them"
    ),
    resume: str | None = typer.Option(None, "--resume", help="Resume from session ID"),
    session_dir: Path | None = typer.Option(
        None, "--session-dir", help="Custom session directory for persistence"
    ),
    test_args: list[str] = typer.Option(
        [], "--test-args", help="Additional arguments passed to test command"
    ),
) -> None:
    """Run mutation testing on a Python project.

    This command discovers mutations using Cosmic Ray, optionally filters them
    using static test intelligence, and executes them against the test suite.

    WARNING: This executes ARBITRARY CODE from the target repository.
    Only use --auto-approve in trusted environments.
    """
    overall_start = time.perf_counter()

    try:
        config = _load_config_with_defaults(config_file)

        # Use config output directory if not specified
        if output_dir is None:
            output_dir = Path(config.output.report_directory)

        output_dir.mkdir(parents=True, exist_ok=True)

        # Discovery phase
        with console.status("[bold green]Discovering project...", spinner="dots"):
            discovery_start = time.perf_counter()
            discovery = discover_project(path, config)
            discovery_duration = time.perf_counter() - discovery_start

        console.print(f"[green]Discovered {discovery.project_type} project[/green]")

        if not discovery.has_tests:
            console.print(
                "[red]No tests found in project. Mutation testing requires a test suite.[/red]"
            )
            raise typer.Exit(1)

        # Detect test framework
        test_framework = detect_test_framework(discovery.project_root, discovery.test_dirs)
        python_env = PythonEnvironment.detect(discovery.project_root)

        # Build mutation test config
        source_dirs = source_dir if source_dir else discovery.source_dirs
        if not source_dirs:
            console.print("[red]No source directories found to mutate[/red]")
            raise typer.Exit(1)

        mutation_config = MutationTestConfig(
            source_dirs=source_dirs,
            test_command=test_framework.test_command,
            test_args=test_args,
            timeout_seconds=timeout,
            baseline_timeout_seconds=baseline_timeout,
            max_mutations=max_mutations,
            exclude_patterns=exclude,
            operators=operators if operators else None,
            workspace_dir=session_dir,
            max_total_duration_seconds=config.resource_limits.max_total_duration_seconds,
        )

        # Security warning
        if not auto_approve:
            console.print()
            console.print(
                Panel.fit(
                    "[bold red]!!  SECURITY WARNING[/bold red]\n\n"
                    "Mutation testing EXECUTES ARBITRARY CODE from the target repository.\n"
                    "This will run the project's test suite MULTIPLE TIMES with MUTATED CODE.\n\n"
                    "Malicious or buggy test code CAN potentially:\n"
                    "  - Access your filesystem\n"
                    "  - Make network connections\n"
                    "  - Execute system commands\n"
                    "  - Read environment variables\n\n"
                    "Only proceed if you TRUST this repository.\n"
                    "Process isolation is NOT a security sandbox.",
                    border_style="red",
                )
            )

            try:
                response = typer.confirm("Continue with mutation testing?")
                if not response:
                    console.print("[yellow]Cancelled by user[/yellow]")
                    raise _exit(0)
            except (typer.Abort, KeyboardInterrupt):
                console.print("\n[yellow]Cancelled by user[/yellow]")
                raise _exit(0) from None

        console.print()
        console.print("[bold]Running mutation testing...[/bold]")

        # Run static test analysis first for intelligent mutation selection
        test_analysis = None
        with console.status(
            "[bold green]Analyzing test suite for mutation selection...", spinner="dots"
        ):
            analysis_start = time.perf_counter()
            test_analysis = analyze_test_suite(discovery, config.project.exclude_patterns)
            analysis_duration = time.perf_counter() - analysis_start

        console.print(
            f"[green]Test analysis complete: {test_analysis.files_analyzed} files, {len(test_analysis.findings)} findings[/green]"
        )

        if dry_run:
            console.print("[yellow]Dry run mode - discovering mutations only[/yellow]")
            _run_dry_run(discovery, mutation_config, test_analysis, output_dir, output_formats)
            return

        # Create and execute mutation test
        executor = create_mutation_executor(
            project_root=discovery.project_root,
            config=mutation_config,
            analysis_result=test_analysis,
            session_dir=session_dir,
            resume=resume,
        )

        def progress_callback(current: int, total: int, mutation_id: str, status: str) -> None:
            if total > 0:
                pct = (current / total) * 100
                console.print(f"  [{pct:5.1f}%] {mutation_id[:12]:12s} -> {status}")
            else:
                console.print(f"  {status}: {mutation_id}")

        executor.set_progress_callback(progress_callback)

        with console.status("[bold green]Running mutations...", spinner="dots"):
            summary = executor.execute()

        # Generate report
        with console.status("[bold green]Generating report...", spinner="dots"):
            report = _generate_mutation_report(
                config=config,
                discovery=discovery,
                python_env=python_env,
                test_framework=test_framework,
                test_analysis=test_analysis,
                mutation_summary=summary,
                executor=executor,
                discovery_duration=discovery_duration,
                analysis_duration=analysis_duration,
                overall_start=overall_start,
            )

        # Write reports
        run_id = report["run_metadata"]["run_id"]
        for fmt in output_formats:
            if fmt == "json":
                output_path = output_dir / f"nexus-ai-mutation-{run_id}.json"
                write_json_report(report, output_path)
                console.print(f"[green]JSON report written to {output_path}[/green]")
            elif fmt == "markdown":
                output_path = output_dir / f"nexus-ai-mutation-{run_id}.md"
                write_markdown_report(report, output_path)
                console.print(f"[green]Markdown report written to {output_path}[/green]")

        # Print summary
        _print_mutation_summary(summary, run_id, output_dir)

    except typer.Exit:
        raise
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1) from None


def _run_dry_run(
    discovery: DiscoveryResult,
    mutation_config: MutationTestConfig,
    test_analysis: TestAnalysisResult,
    output_dir: Path,
    output_formats: list[str],
) -> None:
    """Run mutation discovery without execution."""
    from nexus_ai.mutation import create_cosmic_ray_adapter

    adapter = create_cosmic_ray_adapter(
        project_root=discovery.project_root,
        source_dirs=[str(d) for d in mutation_config.source_dirs],
        test_command=mutation_config.test_command,
        test_args=mutation_config.test_args,
        timeout_seconds=mutation_config.timeout_seconds,
        max_mutations=mutation_config.max_mutations,
        exclude_patterns=mutation_config.exclude_patterns,
        baseline_timeout_seconds=mutation_config.baseline_timeout_seconds,
    )

    with console.status("[bold green]Discovering mutations...", spinner="dots"):
        mutations = adapter.discover_mutations()

    console.print(f"[green]Discovered {len(mutations)} mutations[/green]")

    # Show mutation breakdown
    by_category: dict[str, int] = {}
    for m in mutations:
        cat = m.operator_category or "UNKNOWN"
        by_category[cat] = by_category.get(cat, 0) + 1

    table = Table(title="Mutation Breakdown (Dry Run)")
    table.add_column("Category", style="cyan")
    table.add_column("Count", style="white")
    for cat, count in sorted(by_category.items()):
        table.add_row(cat, str(count))
    console.print(table)

    # Save dry run report
    if output_formats:
        from nexus_ai.mutation import MutationSummary

        summary = MutationSummary(total_mutations=len(mutations))
        for m in mutations:
            if m.operator_category == "AOR":
                summary.killed += 0  # Placeholder
        report = {
            "mode": "dry_run",
            "summary": summary.to_dict(),
            "mutations": [m.to_dict() for m in mutations],
            "config": {
                "source_dirs": [str(d) for d in mutation_config.source_dirs],
                "test_command": mutation_config.test_command,
                "timeout_seconds": mutation_config.timeout_seconds,
                "max_mutations": mutation_config.max_mutations,
            },
        }
        for fmt in output_formats:
            if fmt == "json":
                output_path = output_dir / "nexus-ai-mutation-dryrun.json"
                output_path.write_text(json.dumps(report, indent=2))
                console.print(f"[green]Dry run report written to {output_path}[/green]")

    adapter.cleanup()


def _generate_mutation_report(
    config: Config,
    discovery: DiscoveryResult,
    python_env: PythonEnvironment,
    test_framework: TestFramework,
    test_analysis: TestAnalysisResult,
    mutation_summary: MutationSummary,
    executor: MutationExecutor,
    discovery_duration: float,
    analysis_duration: float,
    overall_start: float,
) -> dict[str, Any]:
    """Generate mutation testing report."""
    from nexus_ai.execution.limits import ExecutionResult
    from nexus_ai.reporting.json_report import generate_report

    # Mutation mode does not run a separate baseline test execution here;
    # the baseline is executed inside the mutation executor. Pass an empty
    # result so the baseline section reports "not measured" rather than
    # claiming zero tests collected and zero failures.
    no_baseline = ExecutionResult(
        exit_code=0,
        stdout="",
        stderr="",
        duration_seconds=0.0,
        timed_out=False,
        stdout_truncated=False,
        stderr_truncated=False,
        memory_peak_mb=None,
    )

    # Build base report
    report = generate_report(
        config=config,
        discovery=discovery,
        python_env=python_env,
        test_framework=test_framework,
        exec_result=no_baseline,
        discovery_duration=discovery_duration,
        report_generation_duration=0.0,
        test_analysis=test_analysis,
        test_analysis_duration=analysis_duration,
    )

    # Mutation testing ran, so it must not be reported as skipped.
    report["skipped_checks"] = [
        c for c in report["skipped_checks"] if c.get("check_type") != "mutation"
    ]

    # The report schema describes each mutation result with a fixed set of
    # fields (mutant_id, location, operator, original_code, mutated_code,
    # status, killing_test). ``MutationResult.to_dict()`` carries the raw
    # execution record instead, so the results are mapped onto the schema
    # shape here rather than being copied in verbatim.
    plan_mutations: dict[str, Any] = {}
    plan = getattr(executor.context, "mutation_plan", None)
    if plan is not None:
        plan_mutations = {m.mutation_id: m for m in plan.mutations}

    schema_results: list[dict[str, Any]] = []
    for result in getattr(executor.context, "_results", []):
        mutation = plan_mutations.get(result.mutation_id)
        if mutation is not None:
            # The mutation's source file is recorded as an absolute path by
            # Cosmic Ray. It is made project-relative here so the report
            # does not embed the analysing user's directory layout.
            location = _relative_to_project(mutation.source_file, discovery.project_root)
            location = f"{location}:{mutation.line}"
            operator = mutation.operator
            original_code = mutation.original_code
            mutated_code = mutation.mutated_code
        else:
            location = result.mutation_id
            operator = ""
            original_code = ""
            mutated_code = ""

        schema_results.append(
            {
                "mutant_id": result.mutation_id,
                "location": location,
                "operator": operator,
                "original_code": original_code,
                "mutated_code": mutated_code,
                "status": result.status.value,
                "killing_test": None,
            }
        )

    # Populate the mutation verification method from the real results.
    report["verification_methods"]["mutation"] = {
        "enabled": True,
        "mutants_generated": mutation_summary.total_mutations,
        # Every mutation that was accounted for, whatever its outcome. The
        # count must agree with the per-mutant detail below, so no outcome
        # disappears from the totals.
        "mutants_tested": len(schema_results),
        "results": schema_results,
    }

    # Update durations. The report schema declares
    # runtime_measurements.additionalProperties = false, so only the keys the
    # schema allows may be written.
    report["runtime_measurements"]["discovery_duration_seconds"] = discovery_duration
    report["runtime_measurements"]["verification_duration_seconds"] = (
        mutation_summary.total_duration_seconds
    )
    report["runtime_measurements"]["total_duration_seconds"] = time.perf_counter() - overall_start

    # The mutation summary is reported through the schema's
    # ``verification_methods.mutation`` section; the report schema forbids
    # extra top-level keys, so nothing is added outside it. Validate the
    # finished report so a mutation run cannot emit a document that does not
    # conform to the published schema.
    validate_report(report, version="2.0.0")

    return report


def _print_mutation_summary(summary: MutationSummary, run_id: str, output_dir: Path) -> None:
    """Print mutation testing summary."""
    console.print()
    border_color = (
        "green"
        if summary.mutation_score >= 80
        else "yellow"
        if summary.mutation_score >= 50
        else "red"
    )
    console.print(
        Panel.fit(
            f"[bold]Mutation Testing Complete[/bold]\n"
            f"Run ID: {run_id}\n"
            f"Mutation Score: {summary.mutation_score:.1f}%\n"
            f"Total: {summary.total_mutations} | Killed: {summary.killed} | Survived: {summary.survived}\n"
            f"Timeout: {summary.timeout} | Error: {summary.error} | Skipped: {summary.skipped}\n"
            f"Duration: {summary.total_duration_seconds:.2f}s\n"
            f"Reports: {output_dir}",
            border_style=border_color,
        )
    )

    # Show score breakdown
    console.print()
    console.print("[bold]Mutation Score Breakdown:[/bold]")
    console.print(f"  Killed (numerator):     {summary.killed}")
    console.print(f"  Survived (denominator): {summary.survived}")
    console.print(f"  Scored (killed + survived): {summary.scored}")
    console.print("  Formula: killed / (killed + survived) * 100")
    console.print(f"  = {summary.killed} / {summary.scored} * 100 = {summary.mutation_score:.1f}%")

    console.print()
    console.print("[bold]Excluded from score (not scored):[/bold]")
    console.print(f"  Timeout:                {summary.timeout}")
    console.print(f"  Error:                  {summary.error}")
    console.print(f"  Invalid:                {summary.invalid}")
    console.print(f"  Incompetent:            {summary.incompetent}")
    console.print(f"  Inconclusive:            {summary.inconclusive}")
    console.print(f"  Equivalent candidate:   {summary.equivalent_candidate}")
    console.print(f"  Skipped:                {summary.skipped}")
    console.print(f"  Total excluded:         {summary.excluded}")


if __name__ == "__main__":
    app()
