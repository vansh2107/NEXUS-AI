# NEXUS-AI

[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-Apache--2.0-green.svg)](LICENSE)
[![CI](https://github.com/vansh2107/NEXUS-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/vansh2107/NEXUS-AI/actions/workflows/ci.yml)
[![Typed](https://img.shields.io/badge/typing-typed-informational.svg)](src/nexus_ai/py.typed)

**Independent software verification and behavioural testing engine for Python.**

NEXUS-AI challenges software behaviour rather than trusting that code compiles
or that its author-written tests are sufficient. It statically analyses a test
suite, executes it under bounded resources, applies mutations to see whether
those tests actually detect defects, and produces machine-readable,
schema-validated evidence.

> **Status:** pre-1.0 (Alpha). The CLI, reports, and mutation engine work
> today; the API is not yet stable and may change between minor versions.

---

## Table of Contents

- [Why](#why)
- [What It Does](#what-it-does)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Commands](#commands)
- [Reports](#reports)
- [Configuration](#configuration)
- [Security Model](#security-model)
- [Development](#development)
- [Project Layout](#project-layout)
- [Known Limitations](#known-limitations)
- [Contributing](#contributing)
- [License](#license)

---

## Why

A test suite that passes tells you very little. The tests may not assert
anything meaningful, may not reach the code that matters, or may simply
mirror the implementation's own mistakes.

NEXUS-AI produces independent evidence:

- **Are the assertions real?** It finds tests with no assertions, weak
  boolean assertions, and assertions that cannot fail.
- **Is the code under test reached?** It maps source modules to test files and
  flags source with no test coverage at all.
- **Would the tests catch a bug?** It mutates your source code and reports the
  mutations your suite failed to detect.
- **What was actually run?** Every report is validated against a versioned
  JSON Schema, and states what did *not* run as explicitly as what did.

## What It Does

| Capability | Command | Status |
|------------|---------|--------|
| Project discovery | `nexus-ai discover <path>` | Working |
| Baseline test execution | `nexus-ai run-baseline <path>` | Working |
| Static test suite analysis | `nexus-ai analyze-tests <path>` | Working |
| Mutation testing | `nexus-ai analyze-mutations <path>` | Working |
| JSON + Markdown reports | `--format json --format markdown` | Working |
| Mutation session resume | `--resume <id> --session-dir <dir>` | Working |
| Property-based testing | — | Not implemented |
| Metamorphic testing | — | Not implemented |

The report schema reserves sections for property-based and metamorphic
testing. Those methods are **not implemented**; reports mark them as skipped
with a reason rather than reporting empty results as success.

## Installation

### Requirements

- Python **3.12** or **3.13**
- `pip`

### From PyPI

```bash
pip install nexus-veritas
```

The distribution is named `nexus-veritas`; the CLI command it installs is
still `nexus-ai`.

### From source

```bash
git clone https://github.com/vansh2107/NEXUS-AI.git
cd NEXUS-AI
pip install .
```

### Development install

```bash
git clone https://github.com/vansh2107/NEXUS-AI.git
cd NEXUS-AI
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev,test]"
```

Verify:

```bash
nexus-ai version
nexus-ai --help
```

## Quick Start

```bash
# 1. See what NEXUS-AI makes of your project
nexus-ai discover ./myproject

# 2. Run the test suite and produce a report
nexus-ai run-baseline ./myproject --output-dir ./reports

# 3. Statically analyse the test suite
nexus-ai analyze-tests ./myproject

# 4. Find out whether your tests would catch a bug
nexus-ai analyze-mutations ./myproject --max-mutations 20
```

Each command that executes project code asks for confirmation first. See
[Security Model](#security-model).

## Commands

### `discover`

Maps the project: layout (src or flat), source and test directories,
configuration files, detected test framework, and Python environment.

```bash
nexus-ai discover ./myproject --format json
```

### `run-baseline`

Runs the project's test suite in a subprocess with a timeout and output
limits, then writes a verification report.

```bash
nexus-ai run-baseline ./myproject \
  --output-dir ./reports \
  --format json --format markdown
```

### `analyze-tests`

Statically analyses test functions, assertions, fixtures, parametrisation, and
source-to-test relationships. **Executes nothing** — safe on any codebase.

```bash
nexus-ai analyze-tests ./myproject --format table
```

### `analyze-mutations`

Applies mutations to your source and measures whether the test suite detects
them.

```bash
# See what would be mutated, without running anything
nexus-ai analyze-mutations ./myproject --dry-run

# Run a bounded mutation campaign
nexus-ai analyze-mutations ./myproject --max-mutations 20 --source-dir src

# Resume after an interruption
nexus-ai analyze-mutations ./myproject --resume <session-id> --session-dir ./sessions
```

**Mutation score** is `killed / (killed + survived) × 100`. Outcomes that do
not show whether the suite detected the mutant — timeouts, errors, invalid,
incompetent, inconclusive, and equivalent-candidate mutants — and mutants that
were never run (skipped) are excluded from the denominator. Every outcome is
counted separately, so the excluded counts and the score denominator always
add up to the total number of mutants.

A timeout is not a kill. Cosmic Ray reports a timed-out test run as a killed
mutant, so NEXUS-AI inspects the result before mapping it: a hanging mutant is
counted as a timeout and never as a successful detection.

`--session-dir` chooses where session state is kept. Without it, a session is
created under the system temporary directory and its ID is not printed, so
`--resume` needs an explicit `--session-dir` to be usable. A resumed run
reports the results of the whole session — the mutants tested in the earlier
run and the ones tested now — not only the latter. The Cosmic Ray session is
rebuilt from the persisted plan, so a mutant keeps the metadata that
identifies it, and a mutant that already ran is not run again.

## Reports

Reports are validated against a versioned JSON Schema
([`SOURCE/schemas/report-v2.json`](SOURCE/schemas/report-v2.json)) before
being written. A report that cannot be validated is not produced.

### JSON

| Section | Contents |
|---------|----------|
| `run_metadata` | Run ID, timestamp, version, project path **hash**, configuration hash, git revision |
| `environment` | Python version, platform, CPU, memory, dependency versions, hostname **hash** |
| `baseline_results` | Command, exit code, duration, counts (collected/passed/failed/skipped/error) |
| `verification_methods` | Per-method status: enabled, what ran, and what was skipped and why. The `mutation` section carries the mutation score's inputs and the per-mutant detail |
| `test_suite_analysis` | Test files, source files, relationships, statistics, findings |
| `findings` | Findings with category, severity, evidence, confidence, reproduction command |
| `runtime_measurements` | Total, discovery, baseline, verification, report generation, peak memory |
| `evidence_limitations` | What was *not* covered, assumptions, and scope limits |

Reports contain a hash of the project path rather than the path itself, and a
hash of the hostname rather than the hostname. File paths inside
`test_suite_analysis` and in the per-mutant detail are project-relative, so
a report can be shared without disclosing the analysing user's directory
layout.

### Markdown

The same content, formatted for reading: metadata, environment, baseline
results, verification method status, mutation results, findings with severity
and confidence, runtime measurements, and evidence limitations.

## Configuration

Every command accepts `--config <path>` pointing at a JSON file:

```json
{
  "project": {
    "path": ".",
    "source_directories": ["src"],
    "test_directories": ["tests"]
  },
  "test_execution": {
    "command": "python -m pytest",
    "timeout_seconds": 300,
    "max_output_bytes": 1048576
  },
  "resource_limits": {
    "max_total_duration_seconds": 1800,
    "max_memory_mb": 2048,
    "max_cpu_percent": 80
  },
  "execution_approval": {
    "require_explicit_approval": true,
    "allow_unattended": false
  }
}
```

Settings can also be supplied through environment variables using the
`NEXUS_AI_` prefix with `__` for nesting:

```bash
export NEXUS_AI__TEST_EXECUTION__TIMEOUT_SECONDS=600
```

See [`SOURCE/PRD.md`](SOURCE/PRD.md) for the full configuration reference.

## Security Model

> **NEXUS-AI is intended for trusted local repositories only.**

NEXUS-AI executes code from the repository it analyses. That code runs with
your user permissions. It can read your files, make network connections, and
run commands. **Process isolation is not a security sandbox.**

Controls that are in place:

1. **Explicit approval** — project code is not executed until you confirm.
   `--auto-approve` is opt-in and intended for CI on trusted repositories.
2. **No accidental auto-approval** — `allow_unattended` defaults to `false`.
3. **Bounded execution** — subprocess timeouts (300s baseline, 60s per
   mutation by default) and output truncation at 1 MB.
4. **Total run budget** — `max_total_duration_seconds` caps the whole run.
5. **Source integrity** — SHA-256 hashes of affected files are captured before
   mutation and verified afterwards.
6. **Path-traversal protection** — workspace artifact paths are resolved and
   confirmed to stay inside the workspace directory. Both the baseline
   workspace and the mutation workspace enforce this.
7. **Approval timeout** — an unanswered prompt is treated as a decline.
   On POSIX the prompt itself is bounded by
   `approval_timeout_seconds`; on Windows, where a console cannot be
   watched with `select()`, the read blocks until the user answers.
8. **No markup interpretation of tool output** — test output is printed
   verbatim, so a stray `[tag]` in a test's output cannot be mistaken for
   terminal markup.

Resource limits (memory, CPU) are applied via `resource.setrlimit` on POSIX
systems. On Windows, only wall-clock timeouts and output truncation are
enforced.

Report security issues privately — see [SECURITY.md](SECURITY.md).

## Development

```bash
pip install -e ".[dev,test]"
```

| Command | Checks |
|---------|--------|
| `pytest` | Test suite |
| `pytest --cov=src/nexus_ai --cov-report=html` | Coverage |
| `ruff check .` | Lint |
| `ruff format --check .` | Formatting |
| `mypy src/nexus_ai` | Type checking (strict) |
| `python scripts/validate_schemas.py` | JSON Schema validity |
| `python -m build && twine check dist/*` | Package build and metadata |

All of these run in CI on every push and pull request, across Linux, macOS,
and Windows on Python 3.12 and 3.13.

## Project Layout

```
src/nexus_ai/
  analysis/     AST-based test and source analysis
  config/       Configuration model, loading, schema validation
  discovery/    Project layout, Python environment, test framework detection
  execution/    Subprocess execution, resource limits, workspaces
  mutation/     Mutation planning, execution, classification, persistence
  reporting/    JSON and Markdown report generation
  cli/          Typer command-line interface

tests/
  unit/         Unit tests
  fixtures/     Sample projects and mutation benchmarks

SOURCE/         Design documents, ADRs, JSON Schemas
scripts/        Schema validation
```

## Known Limitations

- **Python projects only.**
- **No secure sandboxing** — see [Security Model](#security-model).
- **Property-based and metamorphic testing are not implemented**, though the
  report schema reserves space for them.
- **Mutation testing rewrites source files.** NEXUS-AI snapshots and restores
  them, but work on a clean checkout.
- **No resource isolation on Windows** beyond timeouts.
- **The public API is not stable** before 1.0.

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md)
first — it covers the development workflow, the code style rules, and the
design rules that protect report correctness.

## License

Copyright 2026 NEXUS-AI Contributors.

Licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for
third-party attribution, and
[SOURCE/LICENSE_DECISION.md](SOURCE/LICENSE_DECISION.md) for the rationale.
