# SOURCE — Design and Planning Documents

This directory holds the design record for NEXUS-AI: the reasoning behind the
code, kept alongside the code it explains.

These documents are **not** user documentation. For how to install and use
NEXUS-AI, see the [README](../README.md).

## Documents

| Document | Purpose |
|----------|---------|
| [PRD.md](PRD.md) | Product requirements: the problem NEXUS-AI solves, target users, and functional/non-functional requirements. |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Module structure, data flow, and the design decisions behind the package layout. |
| [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) | Planned phases of work and what each phase delivers. |
| [DECISION_LOG.md](DECISION_LOG.md) | Log of technical decisions and their outcomes. |
| [LICENSE_DECISION.md](LICENSE_DECISION.md) | Analysis of MIT vs Apache-2.0 vs GPL-3.0, and the rationale for the chosen license. |
| [ADRs/](ADRs/) | Architecture Decision Records: one immutable document per significant decision. |
| [schemas/](schemas/) | Canonical source of the JSON Schemas for reports and configuration. |

## JSON Schemas

`schemas/` is the **source of truth** for the report and configuration schemas.
A copy is shipped inside the package at `src/nexus_ai/schemas/` so that an
installed NEXUS-AI can validate its own output without the source tree.

The two copies are kept in sync by a test
(`tests/unit/test_regressions.py::TestPackagedSchemas::test_schemas_match_source_of_truth`).
**If you change a schema, change both.**

| Schema | Validates |
|--------|-----------|
| `config-v1.json` | The `Config` object — project settings, limits, output options. |
| `report-v1.json` | The v1 JSON report structure. |
| `report-v2.json` | The v2 JSON report structure — the current one, including test suite analysis. |

## Architecture Decision Records

An ADR captures a decision that was significant enough to be worth
remembering, in the format: context, options considered, decision, and
consequences. Each ADR is immutable once accepted — a later decision
supersedes it by writing a new ADR rather than editing the old one.

| ADR | Decision |
|-----|----------|
| [0001](ADRs/0001-cli-framework-selection.md) | CLI framework selection |
| [0002](ADRs/0002-rich-terminal-output.md) | Rich terminal output |
| [0003](ADRs/0003-dependency-classification.md) | Dependency classification |
