# NEXUS-AI — Implementation Roadmap

**Status legend:** ✅ Complete · 🔶 In progress · ⬜ Not started

## Project foundation

Before feature implementation:
- ✅ Keep `.gitignore` at repository root.
- ✅ Keep `README.md` at repository root.
- ✅ Keep source-of-truth project documents in `SOURCE/`.
- ✅ Make each implementation milestone independently runnable.
- ✅ Add tests and update documentation with every milestone.

## Phase 0 — Feasibility and research ✅

Deliverables:
- ✅ Competitive feature matrix for Qodo, Diffblue, Sonar, TestMu AI, Hypothesis, mutation-testing tools and relevant research prototypes.
- ✅ Technical spikes for property-based, metamorphic and mutation testing.
- ✅ A small labelled benchmark with known defects.
- ✅ A written decision identifying one narrow capability to pursue.

Exit gate:
- ✅ Evidence that the proposed capability is not merely a reimplementation of an existing tool.
- ✅ A reproducible benchmark showing a measurable gap or a clearly justified integration opportunity.

## Phase 1 — Project discovery and baseline runner ✅

Deliverables:
- ✅ CLI command to inspect a Python repository.
- ✅ Project/test configuration discovery.
- ✅ User confirmation before execution.
- ✅ Subprocess-based baseline test runner.
- ✅ JSON run record.
- ✅ Timeouts and output limits.
- ✅ **Test suite static analysis**.
- ✅ **Source-to-test relationship inference**.
- ✅ **Assertion quality analysis**.
- ✅ **Quality findings generation**.
- ✅ **JSON + Markdown reports with test analysis**.

Exit gate:
- ✅ Runs on at least three differently structured Python sample repositories without modifying source files.
- ✅ Test analysis works on pytest/unittest projects with fixtures and parametrization.
- ✅ Reports validate against schema v2.0.0.

## Phase 2 — Explicit properties and property-based testing ⬜

Deliverables:
- Versioned property configuration.
- Hypothesis adapter.
- Seed and failing-example capture.
- Reproduction command.

Exit gate:
- Finds seeded boundary-condition defects in benchmark fixtures.

**Note:** the report schema already reserves a `property_based` section, and
reports mark it as skipped with a reason until this phase lands. The
`hypothesis` dependency is declared but not yet used.

## Phase 3 — Metamorphic testing ⬜

Deliverables:
- User-defined transformation and relation format.
- Relation validation.
- Test execution and counterexample capture.
- Clear handling of missing or invalid oracles.

Exit gate:
- Demonstrates useful checks on functions where exact expected outputs are difficult to enumerate but valid metamorphic relations are known.

**Note:** as with Phase 2, the report schema reserves a `metamorphic` section
and reports mark it as skipped until this phase lands.

## Phase 4 — Mutation testing and test-strength analysis ✅

Deliverables:
- ✅ Mutation adapter (Cosmic Ray).
- ✅ Killed/survived/invalid/timed-out classifications.
- ✅ Bounded mutation scope, with a total-run time budget.
- ✅ Test-strength report.

Exit gate:
- ✅ Reproducible mutation results and acceptable runtime on benchmark repositories.

## Phase 5 — Evidence reporting and CLI polish 🔶

Deliverables:
- ✅ Markdown and JSON reports.
- ✅ Findings with evidence and reproduction steps.
- ✅ Skipped-check explanations.
- ⬜ Run comparison (diffing two runs against each other).
- ✅ Documentation and packaging.

Exit gate:
- ✅ Clean install and repeatable end-to-end demo.

**Remaining:** run comparison between two runs.

## Phase 6 — Independent evaluation ⬜

Deliverables:
- Held-out bug set.
- Baseline comparison.
- False-positive analysis.
- Runtime/resource report.
- External developer feedback.

Exit gate:
- Evidence of a useful advantage and no critical trust or safety flaw.

## Phase 7 — Product expansion (only if validated) ⬜

Possible additions:
- Git diff-aware analysis.
- GitHub Actions integration.
- SDK.
- Desktop/web Studio.
- Team features and enterprise controls.
- Additional languages.

Do not build these before the core engine demonstrates value.
