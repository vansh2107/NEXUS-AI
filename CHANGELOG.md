# Changelog

All notable changes to NEXUS-AI are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- `CONTRIBUTING.md` — development workflow, code style, and the design rules
  that protect report correctness
- `SECURITY.md` — security policy, supported versions, reporting process, and
  the scope of what is *not* a vulnerability
- `CODE_OF_CONDUCT.md` — Contributor Covenant 2.1
- GitHub issue templates (bug report, feature request) and a pull request
  template
- `SOURCE/README.md` — index of the design documents and ADRs
- `LICENSE` (Apache License 2.0) and `NOTICE` (third-party attribution)
- Comprehensive `.gitignore` covering caches, build output, generated
  reports, environments, editor state, and credentials
- GitHub release for `v0.1.0`, matching the first tagged version

### Changed
- **Repository restructured**: the package moved from a `NEXUS-AI/` subdirectory
  to the repository root, so `.github/workflows/ci.yml` is now where GitHub
  Actions looks for it. Previously CI would never have run.
- **Build requirement raised to `setuptools>=77`**: the project declares a
  PEP 639 SPDX `license` expression together with `license-files`, which
  setuptools releases before 77 reject during the build. The previous
  `setuptools>=68.0` floor therefore produced a wheel that could not be
  built from source on a conforming-but-older setuptools.
- `pyproject.toml` author and maintainer fields now carry a real contact
  address instead of the reserved `example.com` placeholder, so the PyPI
  "Author" and "Maintainer" fields are actionable.
- **The PyPI distribution is named `nexus-veritas`.** The `nexus-ai` name was
  rejected by PyPI as too similar to existing projects, so the distribution
  was renamed. The installed CLI command is still `nexus-ai`, and the
  importable package is still `nexus_ai`.
- **Licensed under Apache License 2.0** (approved 2026-12-02). `pyproject.toml`
  now declares the SPDX expression `Apache-2.0` with `license-files`, and the
  superseded MIT license classifier was removed per PEP 639.
- `README.md` rewritten for public release: explicit status and maturity
  labels, a table of implemented *and* unimplemented capabilities, security
  model, configuration reference, and project layout
- The CI license job now verifies the `LICENSE` and `NOTICE` files, the
  `pyproject.toml` declaration, and the license metadata inside the built
  wheel — replacing the previous check that asserted no `LICENSE` existed
- `SOURCE/` pruned to the essential design record; historical phase and round
  reports removed
- Development status classifier updated from Pre-Alpha to Alpha

### Removed
- Generated output files (`final_test.json`, `test_analysis_output.json`)
  that embedded absolute local paths
- A stale `NEXUS-AI-project.zip` snapshot
- A desktop-assistant artifact directory (`.freebuff/`)
- Empty leftover directories at the repository root

## [0.1.0] — Initial Release

### Added
- Project discovery CLI command (`nexus-ai discover`)
- Baseline test execution CLI command (`nexus-ai run-baseline`)
- Test suite analysis CLI command (`nexus-ai analyze-tests`)
- Mutation testing CLI command (`nexus-ai analyze-mutations`)
- JSON and Markdown report generation
- Cosmic Ray mutation testing integration
- Mutation outcome classification (killed/survived/timeout/error/incompetent/inconclusive/equivalent_candidate)
- Mutation scoring (`killed / (killed + survived) * 100`, errors excluded from denominator)
- Session persistence with SQLite (session metadata, mutations, results)
- Mutation session resume (`--resume` and `--session-dir` flags)
- Source file integrity tracking (SHA-256 hashes, restore capability)
- Path traversal protection for workspace artifacts
- Workspace cleanup and session recovery
- 5 fixture projects (src-layout, flat-layout, no-tests, failing-tests, malformed)
- Analysis fixture project (pytest/unittest, fixtures, parametrize, syntax errors, orphan tests)
- Controlled mutation benchmark fixture (15 seeded mutations across operator categories)
- 110 unit tests (84 original + 26 production-readiness regression tests)
- JSON Schema v1 and v2 for reports, config-v1 schema
- Schema validation script (`scripts/validate_schemas.py`)
- GitHub Actions CI workflow (lint, test, schema validation, build, license check)
- `py.typed` marker (PEP 561)
- JSON schemas packaged inside the wheel under `nexus_ai/schemas`, so an
  installed CLI can validate configs and reports without the source tree
- Recursive `**` glob matcher (`nexus_ai.analysis.path_patterns`) used by both
  discovery and analysis for exclude patterns
- Enforcement of previously accepted-but-ignored configuration options:
  `resource_limits.max_total_duration_seconds`,
  `resource_limits.temp_directory`,
  `execution_approval.approval_timeout_seconds`
- Subprocess resource limits (memory and CPU) applied via `preexec_fn` where
  the platform supports them
- Peak memory of the test process is now measured and reported

### Fixed
- **Packaging**: the wheel shipped without its JSON schemas, so every
  installed invocation failed with `Schema not found`
- **Workspace paths**: `WorkspaceManager.get_workspace_path()` resolved
  relative paths against the process CWD, so every artifact write raised
  `Path traversal attempt detected`
- **Exclude patterns**: `**/__pycache__/**` and similar only matched one
  directory level deep, so virtualenvs and caches were analysed as source
- **Test counts**: the report took the last regex match in the whole output,
  so pytest's per-test progress lines could overwrite the final summary; a
  failing run with unparseable output reported a passing test
- **Skipped checks**: all four verification methods were hardcoded as
  `user_disabled`, including mutation testing that had just run
- **Mutation report**: wrote schema-invalid `runtime_measurements` keys and
  reported zero tests collected in mutation mode
- **Command parsing**: `str.split()` broke quoted arguments such as
  `pytest -k "test foo"`; now uses `shlex.split`
- **Process cleanup**: the timeout handler called `killpg` on a child in
  NEXUS-AI's own process group, which would kill the tool itself; the child
  now gets its own session and is killed safely
- **Config loading**: a `--config` path that did not exist was silently
  ignored and the tool ran with default settings
- **CLI registration**: `analyze-mutations` was defined after the
  `__main__` guard, so `python -m nexus_ai.cli.commands` did not expose it
- **Raise detection**: nested-function raises were attributed to the outer
  function and every raise was recorded twice
- **Marker detection**: `@pytest.mark.*` decorators were never recognised
  because `ast.Attribute.attr` holds only the final name
- **Relationship analysis**: function-level imports were appended to the
  `TestFile`'s own import list, corrupting it for later consumers
- **Duration reporting**: mutation duration was computed with
  `time.mktime` instead of a monotonic delta, so it drifted with the clock
- **Fixture**: `analysis_fixture` imported `Union` after using it, so its
  test suite could not even be collected
- **CI**: `ruff check .` aborted on the deliberately-malformed fixture; `mypy`
  failed with "Source file found twice under different module names"; the
  coverage artifact was uploaded but never generated

### Security
- Explicit execution approval prompt before running project code
- `--auto-approve` flag for CI/unattended execution
- Documented that NEXUS-AI does NOT provide secure sandboxing
- Documented intended use for trusted local repositories only
- Approval prompt now honours `approval_timeout_seconds` and treats a
  timeout as a decline
