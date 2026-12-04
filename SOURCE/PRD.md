# Product Requirements Document — NEXUS-AI

**Version:** 0.1  
**Status:** Implemented for Phases 0, 1, 4, and most of 5. Phases 2 and 3
(property-based and metamorphic testing) are not implemented. See
[IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) for current status.  
**Product:** NEXUS-AI  
**Category:** Independent software verification and behavioural testing

## 1. Executive summary

NEXUS-AI is a local-first developer tool intended to independently challenge the behaviour of software projects. Its first version targets Python repositories. It will combine existing tests with additional checks such as property-based testing, metamorphic testing, mutation testing, and reproducible counterexample generation.

The product's value proposition is not that it can prove all code correct. It is that it can uncover additional defects or weaknesses in test suites and provide clear, reproducible evidence.

## 2. Problem statement

Passing tests does not establish that software is correct. Existing tests cover only selected examples and may share assumptions with the implementation. Static analysis catches certain classes of issues but generally cannot establish that application-specific behaviour matches intended requirements.

Developers need a practical way to challenge code independently, identify untested behaviours, and understand exactly why a verification run failed.

## 3. Product vision

Become a trusted verification layer that developers can run locally and integrate into their development workflow, with transparent evidence rather than unsupported confidence scores.

## 4. Goals

### MVP goals
1. Accept a local Python project path.
2. Discover project structure and test configuration safely.
3. Run existing tests and preserve baseline results.
4. Support explicit user-defined properties/invariants.
5. Support selected property-based and metamorphic checks.
6. Run mutation testing on a controlled subset of code.
7. Capture and minimise reproducible failing inputs where possible.
8. Produce JSON and Markdown reports.
9. Distinguish detected defects, surviving mutations, inconclusive checks, and untested areas.
10. Make runs repeatable and record tool versions/configuration.

### Non-goals for MVP
- Proving arbitrary programs correct.
- Automatic repair or rewriting of source code.
- Supporting every programming language.
- Replacing all existing test frameworks.
- Building a hosted SaaS platform.
- Requiring an LLM or paid API.
- Claiming causal explanations for failures without evidence.
- Automatically executing untrusted code without isolation.

## 5. Users and jobs-to-be-done

### Persona A — Individual developer
"I want to know whether my tests miss important edge cases before I push changes."

### Persona B — AI-assisted developer
"I want an independent check of code changes and tests produced during an AI-assisted workflow."

### Persona C — Small engineering team
"We need repeatable evidence about test effectiveness and reproducible failure reports in CI."

## 6. Core user journey

1. Install NEXUS-AI.
2. Run `nexus-ai scan <project-path>`.
3. NEXUS-AI inspects project metadata and presents the planned checks.
4. User approves execution.
5. NEXUS-AI runs the baseline test suite.
6. NEXUS-AI runs configured additional checks.
7. It records failures, surviving mutations, skipped checks, runtime and environment.
8. It emits a report with reproduction instructions.
9. User reviews findings and decides what to fix.

## 7. Functional requirements

### FR-01: Project discovery
- Detect Python version and common project/test configuration.
- Identify source and test directories.
- Do not execute project code during discovery.
- Report unsupported or ambiguous layouts.

### FR-02: Baseline execution
- Run the existing test command in a child process.
- Capture exit code, stdout, stderr, duration and environment metadata.
- Preserve baseline results separately from NEXUS-AI-generated checks.

### FR-03: Explicit properties
- Allow a developer to define properties/invariants in a documented configuration format.
- Validate configuration before execution.
- Never present inferred properties as confirmed business requirements.

### FR-04: Property-based testing
- Integrate Hypothesis for explicitly defined or safely supported properties.
- Record seeds, examples and reproduction instructions where available.
- Support shrinking/minimisation of failing examples.

### FR-05: Metamorphic testing
- Support user-defined metamorphic relations initially.
- A relation must specify the transformation and expected relationship between outputs.
- Do not invent a relation when no defensible relation is known.
- Record the basis and limitations of each relation.

### FR-06: Mutation testing
- Mutate selected expressions/statements in a controlled scope.
- Execute relevant tests against mutations.
- Classify mutations as killed, survived, timed out, or invalid.
- Explain that mutation score measures test sensitivity to selected mutations, not overall correctness.

### FR-07: Failure reproduction
- Preserve input, command, environment, seed and relevant logs.
- Minimise failing examples when supported.
- Verify that a minimised failure still reproduces before reporting it as reproducible.

### FR-08: Reporting
- Generate JSON and Markdown reports.
- Separate observed facts from inferred hypotheses.
- Include checks executed, checks skipped, errors, runtime, and limitations.
- Never show a single "correctness percentage" as if it were proof.

### FR-09: Safety and execution controls
- Require explicit user approval before executing repository code.
- Use subprocess isolation, timeouts, resource limits where available, and temporary workspaces.
- Do not access secrets or unrelated files intentionally.
- Clearly warn that process isolation is not a complete security sandbox.

## 8. Non-functional requirements

- Local-first operation.
- Reproducibility and traceability.
- Clear error messages.
- Modular architecture.
- No mandatory external network connection for core checks.
- Reasonable resource usage on a standard developer laptop.
- Deterministic checks wherever practical.
- Versioned report schema.
- No telemetry by default.

## 9. MVP acceptance criteria

The MVP is acceptable for an initial technical demonstration when:
1. It scans a supported Python sample repository without modifying its source.
2. It runs and records baseline tests.
3. It executes at least one explicit property-based test.
4. It executes at least one explicit metamorphic relation.
5. It performs mutation testing on a bounded target.
6. It records at least one deliberately seeded defect in a benchmark fixture.
7. It produces a machine-readable JSON report and readable Markdown report.
8. It can reproduce a reported failure using documented steps.
9. It reports unsupported checks and limitations honestly.
10. A clean checkout can reproduce the documented demo.

These criteria demonstrate implementation, not market validation.

## 10. Success metrics

### Technical metrics
- Additional seeded defects detected beyond baseline tests.
- Precision of reported findings on labelled benchmark cases.
- False-positive rate.
- Mutation score and mutation operator coverage.
- Failure reproduction rate.
- Median runtime and resource use.
- Run-to-run reproducibility.

### Product metrics
- Number of developers completing a first scan.
- Percentage who run it again.
- Findings accepted as useful by users.
- Time saved diagnosing a defect.
- Pilot-to-paid conversion, only after pilots exist.

## 11. Risks

- False positives can destroy trust.
- Automatically inferred properties can encode incorrect assumptions.
- Mutation testing can be slow.
- Some bugs have no simple test oracle.
- Generated tests may reproduce the same assumptions as existing tests.
- Untrusted repository execution creates security risk.
- Existing tools may already cover the proposed differentiator.
- Public benchmark performance may not translate into customer value.

## 12. Release plan

- Alpha 0: feasibility spikes and benchmark design.
- Alpha 1: Python project discovery and baseline runner.
- Alpha 2: explicit properties and Hypothesis integration.
- Alpha 3: metamorphic checks and failure minimisation.
- Alpha 4: mutation testing and evidence reports.
- Beta: held-out benchmark, external developer evaluation and CI integration.

## 13. Open product decisions

- Should the CLI be named `nexus-ai` or `nexus`?
- Should Tree-sitter be used, or is Python AST sufficient for MVP?
- Which mutation-testing library is best maintained and compatible?
- Which benchmark dataset and bug corpus can be legally and reproducibly used?
- What is the first narrowly defined verification capability that baseline tools do not already provide?
