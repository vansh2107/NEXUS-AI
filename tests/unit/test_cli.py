"""Tests for CLI commands."""

from pathlib import Path

from typer.testing import CliRunner

from nexus_ai.cli.commands import app

FIXTURES_ROOT = Path(__file__).parent.parent / "fixtures" / "projects"

runner = CliRunner()


class TestDiscoverCommand:
    """Test discover CLI command."""

    def test_discover_src_layout(self) -> None:
        """Test discover on src-layout project."""
        result = runner.invoke(app, ["discover", str(FIXTURES_ROOT / "src_layout")])

        assert result.exit_code == 0
        assert "src_layout" in result.output or "Project Type" in result.output

    def test_discover_flat_layout(self) -> None:
        """Test discover on flat-layout project."""
        result = runner.invoke(app, ["discover", str(FIXTURES_ROOT / "flat_layout")])

        assert result.exit_code == 0

    def test_discover_json_output(self) -> None:
        """Test discover with JSON output."""
        result = runner.invoke(
            app, ["discover", str(FIXTURES_ROOT / "src_layout"), "--format", "json"]
        )

        assert result.exit_code == 0
        # Should be valid JSON
        import json

        json.loads(result.output)

    def test_discover_nonexistent_path(self) -> None:
        """Test discover on nonexistent path."""
        result = runner.invoke(app, ["discover", "/nonexistent/path"])

        assert result.exit_code != 0

    def test_discover_file_not_dir(self) -> None:
        """Test discover on a file instead of directory."""
        result = runner.invoke(
            app, ["discover", str(FIXTURES_ROOT / "src_layout" / "pyproject.toml")]
        )

        assert result.exit_code != 0


class TestRunBaselineCommand:
    """Test run-baseline CLI command."""

    def test_run_baseline_src_layout(self) -> None:
        """Test run-baseline on src-layout project with auto-approve."""
        result = runner.invoke(
            app,
            ["run-baseline", str(FIXTURES_ROOT / "src_layout"), "--auto-approve"],
        )

        assert result.exit_code == 0
        assert "Baseline Execution Complete" in result.output

    def test_run_baseline_flat_layout(self) -> None:
        """Test run-baseline on flat-layout project with auto-approve."""
        result = runner.invoke(
            app,
            ["run-baseline", str(FIXTURES_ROOT / "flat_layout"), "--auto-approve"],
        )

        assert result.exit_code == 0

    def test_run_baseline_failing_tests(self) -> None:
        """Test run-baseline on project with failing tests."""
        result = runner.invoke(
            app,
            ["run-baseline", str(FIXTURES_ROOT / "failing_tests"), "--auto-approve"],
        )

        # Should complete but with non-zero exit code from tests
        assert result.exit_code == 0  # CLI exits 0, but reports test failures

    def test_run_baseline_no_tests(self) -> None:
        """Test run-baseline on project with no tests."""
        result = runner.invoke(
            app,
            ["run-baseline", str(FIXTURES_ROOT / "no_tests"), "--auto-approve"],
        )

        assert result.exit_code == 0

    def test_run_baseline_output_dir(self, tmp_path: Path) -> None:
        """Test run-baseline with custom output directory."""
        output_dir = tmp_path / "custom_reports"
        result = runner.invoke(
            app,
            [
                "run-baseline",
                str(FIXTURES_ROOT / "src_layout"),
                "--auto-approve",
                "--output-dir",
                str(output_dir),
            ],
        )

        assert result.exit_code == 0
        assert output_dir.exists()
        # Should have at least one report file
        report_files = list(output_dir.glob("nexus-ai-report-*.json"))
        assert len(report_files) > 0

    def test_run_baseline_multiple_formats(self, tmp_path: Path) -> None:
        """Test run-baseline with multiple output formats."""
        output_dir = tmp_path / "multi_format_reports"
        result = runner.invoke(
            app,
            [
                "run-baseline",
                str(FIXTURES_ROOT / "src_layout"),
                "--auto-approve",
                "--output-dir",
                str(output_dir),
                "--format",
                "json",
                "--format",
                "markdown",
            ],
        )

        assert result.exit_code == 0
        json_files = list(output_dir.glob("nexus-ai-report-*.json"))
        md_files = list(output_dir.glob("nexus-ai-report-*.md"))
        assert len(json_files) > 0
        assert len(md_files) > 0


class TestVersionCommand:
    """Test version CLI command."""

    def test_version(self) -> None:
        """Test version command."""
        result = runner.invoke(app, ["version"])

        assert result.exit_code == 0
        assert "nexus-ai version" in result.output
