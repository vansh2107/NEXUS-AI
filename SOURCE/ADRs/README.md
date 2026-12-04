# Architecture Decision Records (ADRs)

This directory contains Architecture Decision Records for NEXUS-AI.

## ADR Format

Each ADR is a Markdown file named `NNNN-title-with-dashes.md` where `NNNN` is a zero-padded sequence number.

### Template

```markdown
# ADR-NNNN: Title

**Status:** Proposed | Accepted | Superseded | Deprecated
**Date:** YYYY-MM-DD
**Deciders:** [List of people who made the decision]
**Technical Story:** [Link to issue/PR if applicable]

## Context

What is the issue that we're seeing that is motivating this decision or change?

## Decision

What is the change that we're proposing and/or doing?

## Consequences

### Positive
- Benefit 1
- Benefit 2

### Negative
- Drawback 1
- Drawback 2

### Neutral
- Observation 1

## Alternatives Considered

### Alternative 1: [Name]
- Pros
- Cons
- Why not chosen

### Alternative 2: [Name]
- Pros
- Cons
- Why not chosen

## Related Decisions

- ADR-NNNN: [Title]
- ADR-NNNN: [Title]

## References

- [Link to relevant docs, issues, research]
```

## Decision Statuses

| Status | Meaning |
|--------|---------|
| **Proposed** | Under discussion, not yet agreed |
| **Accepted** | Agreed and implemented (or ready to implement) |
| **Superseded** | Replaced by a later ADR (reference the new ADR) |
| **Deprecated** | No longer relevant, but not replaced |

## Numbering

- ADRs are numbered sequentially starting from 0001
- Numbers are never reused
- If an ADR is superseded, it keeps its number; the new ADR gets the next number

## Relationship to DECISION_LOG.md

The existing `SOURCE/DECISION_LOG.md` captures early product-level decisions (D-001 through D-007). These are **product decisions**, not architecture decisions. They remain as historical record.

New architecture decisions (technical implementation choices) should be recorded as ADRs in this directory. Product decisions that affect architecture may be cross-referenced.

## Index

| ADR | Title | Status |
|-----|-------|--------|
| [0001](0001-cli-framework-selection.md) | CLI framework selection | Accepted |
| [0002](0002-rich-terminal-output.md) | Rich terminal output | Accepted |
| [0003](0003-dependency-classification.md) | Dependency classification | Accepted |

*This index will be maintained as ADRs are added.*