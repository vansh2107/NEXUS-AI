# Security Policy

## Supported Versions

NEXUS-AI is pre-1.0. Security fixes are applied to the latest released
version and to `main`.

| Version | Supported |
|---------|-----------|
| 0.1.x   | ✅        |
| < 0.1   | ❌        |

## Reporting a Vulnerability

**Please do not open a public issue for a security vulnerability.**

Report it privately via GitHub's
[private vulnerability reporting](https://github.com/vansh2107/NEXUS-AI/security/advisories/new),
or by email to the maintainers listed in `pyproject.toml`.

Please include:

- A description of the issue and its impact
- Steps to reproduce
- The NEXUS-AI version, Python version, and operating system
- Any proof-of-concept code

You can expect an acknowledgement within a week. Once a fix is ready, we will
coordinate a release and credit you in the advisory unless you prefer
otherwise.

## Scope

### In scope

Anything that lets an attacker:

- Execute code they should not be able to execute
- Read or write files outside the intended scope
- Escape the workspace or defeat the path-traversal protections
- Cause NEXUS-AI to report a verification result that did not occur
- Leak secrets, credentials, or environment variables into a report
- Tamper with the target project's source files
- Cause a denial of service through unbounded resource consumption

### Out of scope

NEXUS-AI is **not** a sandbox. The following are known, documented behaviour
rather than vulnerabilities:

- **Running a malicious repository's test suite can compromise your machine.**
  NEXUS-AI executes the target project's code in a subprocess with the same
  user permissions as NEXUS-AI itself. That code can read your files, make
  network connections, and run commands. Only analyse repositories you trust.
  See the security model in the [README](README.md#security-model).
- **Mutating code can change your source files.** Mutation testing writes
  mutations into the target project. NEXUS-AI snapshots and restores affected
  files, and verifies their SHA-256 hashes, but this is a safety net rather
  than a guarantee. Work on a clean checkout.
- **No resource isolation on Windows.** Memory and CPU limits are applied on
  POSIX systems via `resource.setrlimit`. On Windows only wall-clock timeouts
  and output truncation are enforced.

## Security Model in Brief

NEXUS-AI is designed to be safe by default for **trusted local repositories**:

1. **Explicit approval** — project code is not executed until you confirm.
   `--auto-approve` is opt-in and intended for CI on trusted repositories.
2. **Bounded execution** — subprocess timeouts (300s baseline, 60s per
   mutation by default) and output truncation at 1 MB.
3. **Source integrity** — SHA-256 hashes of affected files are captured before
   mutation and verified afterwards.
4. **Path-traversal protection** — workspace artifact paths are resolved and
   confirmed to stay inside the workspace directory.
5. **Report hygiene** — reports contain a hash of the project path rather than
   the path itself, and a hash of the hostname rather than the hostname.

The limits above are engineering controls against accidents, not a security
boundary against a hostile repository.
