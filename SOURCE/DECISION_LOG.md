# NEXUS-AI — Decision Log

## D-001 — Product direction
**Decision:** Focus on independent software verification and behavioural testing.  
**Reason:** The goal is a developer-facing product with a substantive technical engine, rather than an industry-specific dashboard or an AI API wrapper.  
**Status:** Accepted.

## D-002 — Project name
**Decision:** Use NEXUS-AI as the project and product name.  
**Status:** Accepted by project owner.  
**Note:** Trademark, domain and naming conflicts have not been checked.

## D-003 — Initial language
**Decision:** Start with Python.  
**Reason:** Accessible development and benchmark ecosystem; manageable scope.  
**Status:** Implemented.

## D-004 — Local-first MVP
**Decision:** Begin with a local CLI and no mandatory paid API.  
**Reason:** Low-cost reproducibility and direct developer workflow.  
**Status:** Implemented.

## D-005 — No correctness guarantee
**Decision:** Reports must communicate evidence and uncertainty; never claim arbitrary code is proven correct.  
**Reason:** Testing and statistical analysis cannot establish universal correctness.  
**Status:** Accepted design principle. Enforced by the `evidence_limitations` report section and by the rule that a method which did not run must always be listed in `skipped_checks`.

## D-006 — No automatic code modification in MVP
**Decision:** NEXUS-AI will report findings but will not automatically rewrite source code.  
**Reason:** Keep the verification system independent and reduce risk.  
**Status:** Implemented. Mutation testing is the one exception: it writes mutations into the target source, and restores the originals afterwards with SHA-256 verification.

## D-007 — Product approval gate
**Decision:** Do not expand into Studio, Cloud or multi-language support until benchmark and user validation demonstrate value.  
**Status:** Accepted project principle.

## D-008 — Mutation engine: Cosmic Ray over custom AST prototype
**Decision:** Use Cosmic Ray 8.9.0 with a custom NEXUS-AI adapter instead of the experimental AST-based mutation prototype.  
**Reason:** Round 05 evaluation showed mutmut blocked on Windows (platform check + `resource` module); Cosmic Ray functional with 91.5% mutation score on controlled benchmark; custom prototype works but sequential only. Cosmic Ray provides mature operator set, local distributor, session management, and Windows compatibility.  
**Status:** Accepted.  
**Note:** The custom AST prototype that was evaluated here was removed once
Cosmic Ray was adopted. The reasoning it produced is recorded in this entry.

## D-009 — Test intelligence: Package import recognition fix
**Decision:** Fix `_compute_module_name` in `source_visitor.py` to strip `.__init__` suffix, and check longer import prefixes first in `relationships.py`.  
**Reason:** Round 05 validation found false positive `no_tests_for_source` on well-tested module due to `from package import ...` not recognized as confirming relationship to `package/__init__.py`.  
**Status:** Implemented and regression tested.

## D-010 — License: Apache License 2.0
**Decision:** Release under the Apache License 2.0.  
**Reason:** Explicit patent grant, which matters for a tool that executes arbitrary code; permissive enough for commercial adoption and CI embedding; consistent with the rest of the Python testing ecosystem (Cosmic Ray, mutmut, coverage.py).  
**Status:** Accepted by project owner on 2026-12-02. Full analysis in [LICENSE_DECISION.md](LICENSE_DECISION.md).

## D-011 — Repository layout: package at repository root
**Decision:** Keep the package, workflow, and documentation at the repository root rather than nested under a `NEXUS-AI/` directory.  
**Reason:** GitHub Actions only discovers workflows in `.github/workflows/` at the repository root. With the package nested one level down, CI would never have run.  
**Status:** Implemented.

## D-012 — Schemas shipped inside the package
**Decision:** Distribute a copy of the JSON Schemas at `src/nexus_ai/schemas/`, with `SOURCE/schemas/` as the canonical source.  
**Reason:** An installed NEXUS-AI validates every config and report it produces. Without the schemas in the wheel, every installed invocation failed with `Schema not found`.  
**Status:** Implemented. A regression test fails if the two copies drift apart.
