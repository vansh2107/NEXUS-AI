# NEXUS-AI — Architecture

**Status:** Implemented as described below. This document was originally an
architecture proposal; it now records the architecture as built, with the
unimplemented parts called out explicitly.

## 1. Architecture principles

- Local-first and modular.
- Deterministic core wherever possible.
- Explicit separation of observed results and inferred findings.
- No hidden source modification.
- Reproducible runs with versioned metadata.
- Pluggable analysis strategies.
- Safe-by-default execution controls.

## 2. High-level components

```text
CLI (typer)
 |
 v
Project Discovery ---- Configuration Loader ---- Schema Validation
 |                          (pydantic)             (jsonschema)
 v
Baseline Test Runner ---- Static Test Suite Inspector
 |                          (AST only, no execution)
 |
 +---- Mutation Testing Adapter (Cosmic Ray)
 |      |
 |      +---- Planner ---- Classifier ---- Persistence (SQLite)
 |
 v
Report Generator (JSON + Markdown), schema-validated before writing
```

Property-based and metamorphic testing are **not implemented**. The report
schema reserves sections for them, and reports mark them as skipped with a
reason rather than reporting empty results as success.

## 3. Package layout

The implemented layout:

```text
src/nexus_ai/
  __init__.py
  cli/
    main.py               entry point (`nexus-ai` console script)
    commands.py           command definitions
  config/
    loader.py             Config models (pydantic + pydantic-settings)
    schema.py             JSON Schema loading and validation
  discovery/
    project.py            layout, source/test directory detection
    python_env.py         interpreter and package discovery
    test_config.py        test framework detection
  execution/
    subprocess_runner.py  baseline test execution, timeouts, approval
    limits.py             resource limits (memory, CPU, output size)
    workspace.py          temporary artifact workspaces
  analysis/
    analyzer.py           analysis orchestrator
    assertions.py         assertion quality findings
    models.py             analysis data model
    path_patterns.py      recursive `**` glob matching for exclude patterns
    relationships.py      source-to-test relationship inference
    source_visitor.py     AST visitor for source files
    test_visitor.py       AST visitor for test files
  mutation/
    classifier.py         outcome classification (killed/survived/error/...)
    cosmic_ray_adapter.py Cosmic Ray integration
    executor.py           mutation campaign orchestration
    models.py             mutation data model
    persistence.py        SQLite session store
    planner.py            mutation selection and planning
    workspace.py          source integrity and artifact workspaces
  reporting/
    json_report.py        JSON + Markdown report generation
  schemas/                JSON Schemas, shipped inside the wheel
```

`orchestration/` was an empty placeholder and has been removed; the CLI sequences
the phases directly.

## 4. Data model

A run records:
- run ID and timestamp,
- project path **hash** (the absolute path is not stored),
- source revision,
- Python and dependency versions,
- hostname **hash** (the hostname is not stored),
- command and configuration hash,
- checks executed and skipped, with reasons,
- test results,
- mutation results,
- failures and reproduction data,
- duration and resource information, including peak memory.

A finding includes:
- stable finding ID,
- category,
- severity (with documented rules),
- evidence,
- reproduction command,
- confidence,
- limitations,
- status.

## 5. Evidence categories

- **Observed failure:** An execution failed under recorded conditions.
- **Reproduced failure:** The failure was rerun successfully using saved reproduction details.
- **Surviving mutation:** A selected code mutation was not detected by the configured tests.
- **Uncovered behaviour:** A check did not exercise a specified behaviour.
- **Candidate anomaly:** Statistical analysis found unusual behaviour; this is not automatically a defect.
- **Inferred property:** A proposed property not yet confirmed by the user.

## 6. Technology candidates

| Need | Candidate | Decision status |
|---|---|---|
| CLI | argparse / Typer | Typer selected |
| Parsing | Python AST / Tree-sitter | Python AST sufficient |
| Test runner | pytest | Selected |
| Property testing | Hypothesis | Selected |
| Coverage | coverage.py | Selected |
| Mutation testing | mutmut / Cosmic Ray | **Cosmic Ray 8.9.0 selected** (Windows compatible, Apache-2.0) |
| Graph analysis | NetworkX | Add only if required |
| Storage | SQLite | Selected |
| Reporting | JSON + Markdown | Required |
| UI | None in first CLI milestone | Deferred |

## 7. Execution and security model

Running arbitrary project tests executes arbitrary code. A child process and temporary directory improve control but are not a complete security boundary.

Initial safeguards:
- User confirmation before execution.
- Explicit project path.
- Timeouts.
- Output-size limits.
- Temporary working directory for generated artifacts.
- No automatic network access from the engine.
- No secret collection.
- Clear warning before scanning untrusted repositories.

For untrusted code, recommend running inside a properly configured container or disposable VM with restricted filesystem, network, CPU and memory access. Do not claim that ordinary subprocess execution is secure sandboxing.

## 8. Extension model

Adapters should implement a common interface:
- capability declaration,
- input requirements,
- execution,
- structured result,
- provenance,
- error and timeout handling.

This allows future language and testing integrations without coupling the orchestrator to one tool.

## 9. Architecture risks

- Python AST cannot parse other languages.
- Dynamic Python features complicate static dependency analysis.
- Mutation operators may create invalid or equivalent mutants.
- Metamorphic relations are domain-specific and cannot be safely guessed in general.
- Statistical anomaly detection is not a substitute for a correctness oracle.
