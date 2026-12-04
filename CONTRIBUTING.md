# Contributing to NEXUS-AI

Thanks for your interest in improving NEXUS-AI. This document explains how to
get a change reviewed and merged.

## Code of Conduct

This project follows the [Contributor Covenant](https://www.contributor-covenant.org/).
By participating you are expected to uphold it.

## Getting Started

```bash
git clone https://github.com/vansh2107/NEXUS-AI.git
cd NEXUS-AI
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev,test]"
```

Verify your setup:

```bash
pytest
nexus-ai version
```

## Development Workflow

1. **Open an issue first** for anything beyond a trivial fix. This avoids
   duplicated effort and lets us agree on the approach before you write code.
2. **Branch from `main`**: `git checkout -b feature/short-description`.
3. **Write tests first.** Every bug fix should come with a regression test
   that fails without the fix. `tests/unit/test_regressions.py` is where
   production-readiness regressions are pinned down.
4. **Keep the gates green.** CI runs all of the following, and they must pass
   before a pull request can merge:

   | Command | What it checks |
   |---------|----------------|
   | `pytest` | Test suite |
   | `ruff check .` | Lint |
   | `ruff format --check .` | Formatting |
   | `mypy src/nexus_ai` | Type checking (strict mode) |
   | `python scripts/validate_schemas.py` | JSON Schema validity |
   | `python -m build && twine check dist/*` | Package builds and metadata is valid |

5. **Commit with clear messages.** Explain *why* in the body, not just *what*.
6. **Open a pull request** and describe the change and how you verified it.

## Code Style

- **Type everything.** `mypy` runs in strict mode. New public functions need
  complete annotations, including return types.
- **Format with Ruff.** Run `ruff format .` before committing.
- **Follow the existing structure.** The package is split into `analysis`,
  `config`, `discovery`, `execution`, `mutation`, and `reporting`. Keep new
  code in the module that owns the concern.
- **Document public APIs.** Every public function gets a docstring explaining
  what it does, its arguments, what it returns, and what it raises.

## Important Design Rules

These are not style preferences — breaking them breaks correctness.

### Never execute untrusted code implicitly

NEXUS-AI runs code from the repository it analyses. Any change that runs
target code must preserve the explicit-approval flow. Do not add implicit
execution, and do not make `--auto-approve` the default.

### Reports must state what actually happened

A verification tool that lies about its results is worse than no tool. When
you add a check or a field:

- Report the real outcome, not a placeholder.
- A method that ran must never appear in `skipped_checks`.
- A method that did not run must always appear there with a reason.
- Counts must come from the actual output, not from an inference that guesses.

### Schemas are the contract

`src/nexus_ai/schemas/` is the canonical copy shipped inside the wheel.
`SOURCE/schemas/` holds the source of truth. If you change a schema, update
both — `tests/unit/test_regressions.py` fails if they drift apart.

## Reporting Bugs

Please include:

- NEXUS-AI version (`nexus-ai version`)
- Python version and operating system
- The target project's layout (src or flat)
- The exact command you ran and what it printed
- A minimal reproduction if you have one

Do **not** include proprietary source code. A small synthetic reproduction is
far more useful.

## Security Issues

Please do not open a public issue for a security vulnerability. See
[SECURITY.md](SECURITY.md) for the private reporting process.

## Licensing

NEXUS-AI is licensed under the Apache License 2.0. By contributing you agree
that your contributions are licensed under the same terms. See
[LICENSE](LICENSE) and [NOTICE](NOTICE).

The rationale behind the license choice is recorded in
[SOURCE/LICENSE_DECISION.md](SOURCE/LICENSE_DECISION.md).
