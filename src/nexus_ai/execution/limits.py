"""Execution limits and resource management for NEXUS-AI."""

import platform
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

try:
    import resource
except ImportError:
    resource = None  # type: ignore[assignment]

HAS_RESOURCE: bool = resource is not None


# The resource module and its members are looked up once, here, rather
# than at each call site. The module exists on POSIX and not on Windows,
# and the two platforms disagree about which members it defines, so the
# lookups happen through helpers that take the module as an argument. A
# per-call-site "type: ignore" cannot satisfy both platforms: it is
# needed where the module is missing and flagged as unused where the
# member is present.
def _rlimit(module: Any, constant: str) -> int | None:
    """Return a resource limit constant, or None where it is absent."""
    return getattr(module, constant, None)


def _setrlimit(module: Any, constant: int, limits: tuple[int, int]) -> None:
    """Set a resource limit, ignoring platforms that lack the call."""
    module.setrlimit(constant, limits)


RLIMIT_AS: int | None = _rlimit(resource, "RLIMIT_AS") if resource is not None else None
RLIMIT_CPU: int | None = _rlimit(resource, "RLIMIT_CPU") if resource is not None else None


@dataclass
class ResourceLimits:
    """Resource limits for subprocess execution."""

    timeout_seconds: int = 300
    max_output_bytes: int = 1048576  # 1 MB
    max_memory_mb: int | None = None
    max_cpu_percent: int | None = None

    def apply_memory_limit(self) -> None:
        """Apply memory limit to the current process (Unix only)."""
        if (
            self.max_memory_mb is not None
            and platform.system() != "Windows"
            and HAS_RESOURCE
            and resource is not None
            and RLIMIT_AS is not None
        ):
            try:
                limit_bytes = self.max_memory_mb * 1024 * 1024
                _setrlimit(resource, RLIMIT_AS, (limit_bytes, limit_bytes))
            except (ValueError, OSError):
                # Limit not supported or permission denied
                pass

    def apply_cpu_limit(self) -> None:
        """Apply a CPU time limit to the current process (Unix only).

        ``max_cpu_percent`` is a percentage, which the OS resource module
        cannot express; ``RLIMIT_CPU`` is CPU *seconds*. A percentage of the
        timeout is used as a coarse ceiling on CPU time.
        """
        if (
            self.max_cpu_percent is not None
            and platform.system() != "Windows"
            and HAS_RESOURCE
            and resource is not None
            and RLIMIT_CPU is not None
        ):
            try:
                cpu_seconds = max(1, int(self.timeout_seconds * self.max_cpu_percent / 100))
                _setrlimit(resource, RLIMIT_CPU, (cpu_seconds, cpu_seconds))
            except (ValueError, OSError):
                pass

    def preexec_fn(self) -> Callable[[], None] | None:
        """Return a callable that applies these limits in the child process.

        Used as ``subprocess.Popen(preexec_fn=...)`` so the limits apply to
        the test run rather than to NEXUS-AI itself. Returns None where the
        platform cannot support the limits (Windows has no ``resource``).

        Note: ``preexec_fn`` is not thread-safe. The subprocess must be
        started from a single-threaded context, which is the case for the
        CLI's sequential execution path.
        """
        if platform.system() == "Windows" or not HAS_RESOURCE or resource is None:
            return None

        if self.max_memory_mb is None and self.max_cpu_percent is None:
            return None

        def _apply() -> None:
            self.apply_memory_limit()
            self.apply_cpu_limit()

        return _apply

    def describe(self) -> dict[str, Any]:
        """Describe which limits are actually enforceable on this platform."""
        supported = platform.system() != "Windows" and HAS_RESOURCE
        return {
            "timeout_seconds": self.timeout_seconds,
            "max_output_bytes": self.max_output_bytes,
            "max_memory_mb": self.max_memory_mb,
            "max_cpu_percent": self.max_cpu_percent,
            "memory_limit_enforced": supported and self.max_memory_mb is not None,
            "cpu_limit_enforced": supported and self.max_cpu_percent is not None,
        }


@dataclass
class ExecutionResult:
    """Result of a subprocess execution."""

    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool
    stdout_truncated: bool
    stderr_truncated: bool
    memory_peak_mb: float | None = None

    def is_success(self) -> bool:
        """Check if execution was successful (exit code 0)."""
        return self.exit_code == 0 and not self.timed_out

    def is_timeout(self) -> bool:
        """Check if execution timed out."""
        return self.timed_out

    def is_error(self) -> bool:
        """Check if execution had an error (non-zero exit, not timeout)."""
        return self.exit_code != 0 and not self.timed_out
