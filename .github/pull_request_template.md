## Description

<!-- What does this change do, and why? Link any related issue. -->

## Type of change

- [ ] Bug fix (non-breaking)
- [ ] New feature (non-breaking)
- [ ] Breaking change (existing behaviour changes)
- [ ] Documentation or housekeeping

## Checklist

- [ ] I added or updated tests that cover this change
- [ ] `pytest` passes
- [ ] `ruff check .` passes
- [ ] `ruff format --check .` passes
- [ ] `mypy src/nexus_ai` passes
- [ ] `python scripts/validate_schemas.py` passes
- [ ] I updated `CHANGELOG.md`
- [ ] I updated documentation (README / `SOURCE/`) if behaviour changed

### If this is a bug fix

- [ ] The change includes a regression test that fails without the fix

### If this changes a report or schema

- [ ] `src/nexus_ai/schemas/` and `SOURCE/schemas/` are in sync
- [ ] Reports still describe what actually happened — no placeholder values,
      and a method that ran is not listed as skipped

## Security note

<!--
Does this change affect how target code is executed, how files are written,
or what appears in a report? If so, describe the review needed.
-->
