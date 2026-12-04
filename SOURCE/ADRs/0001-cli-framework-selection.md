# ADR-0001: CLI Framework Selection

**Status:** Accepted
**Date:** 2025-11-26
**Deciders:** Senior Python Systems Engineer

## Context

NEXUS-AI needs a CLI framework for the `nexus-ai` command with subcommands `discover` and `run-baseline`. The architecture document lists argparse and Typer as candidates.

## Decision

Use **Typer** for the CLI framework.

## Consequences

### Positive
- Type-safe command definitions using Python type hints
- Automatic help generation with rich formatting
- Built-in support for async commands (future-proofing)
- Integrates naturally with Rich for terminal output (already a dependency)
- Less boilerplate than argparse for subcommands with options
- Pydantic integration for configuration validation

### Negative
- Additional dependency (but Rich and Pydantic are already required)
- Slightly larger install size than stdlib argparse
- Less universal than argparse (but well-maintained and popular)

## Alternatives Considered

### argparse (stdlib)
- Pros: Zero dependencies, universally available, stable
- Cons: Verbose subcommand handling, manual type conversion, no rich help formatting, more boilerplate

### Click
- Pros: Mature, powerful, good ecosystem
- Cons: Additional dependency, callback-based API less type-safe than Typer

## Related Decisions

- ADR-0002: Rich terminal output (accepted - already in dependencies)
- ADR-0003: Pydantic for configuration (accepted - already in dependencies)

## References

- ARCHITECTURE.md §6 Technology candidates
- PRD.md §7 Functional requirements FR-01, FR-02