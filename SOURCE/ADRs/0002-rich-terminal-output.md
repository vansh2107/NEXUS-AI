# ADR-0002: Rich Terminal Output

**Status:** Accepted
**Date:** 2025-11-26
**Deciders:** Senior Python Systems Engineer

## Context

NEXUS-AI needs to produce human-readable output for discovery results, baseline execution status, and reports. The architecture requires clear warnings, progress indication, and formatted output.

## Decision

Use **Rich** for all terminal output including:
- Progress bars and spinners
- Formatted tables for discovery results
- Syntax-highlighted JSON output
- Warning/error panels
- Confirmation prompts with styling

## Consequences

### Positive
- Consistent, professional terminal UI
- Built-in progress tracking for long-running operations
- Syntax highlighting for JSON/config output
- Cross-platform (Windows, macOS, Linux)
- Already in dependencies (no additional cost)
- Accessible (supports NO_COLOR, FORCE_COLOR)

### Negative
- Additional dependency (but small, well-maintained)
- Terminal capabilities vary; graceful degradation needed

## Alternatives Considered

### Plain print() / sys.stdout
- Pros: Zero dependencies, universal
- Cons: No formatting, no progress, no colors, poor UX

### colorama / termcolor
- Pros: Lightweight coloring
- Cons: No tables, no progress, no panels, no markup

## Related Decisions

- ADR-0001: Typer CLI framework (accepted - integrates with Rich)
- ADR-0003: Pydantic for configuration (accepted)

## References

- ARCHITECTURE.md §7 Execution and security model (clear warnings required)
- PRD.md §7 FR-09 (explicit user approval, clear warnings)