"""Python environment detection for NEXUS-AI."""

import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class PythonEnvironment:
    """Information about the Python environment."""

    version: str
    executable: str
    implementation: str = "CPython"
    required_version: str | None = None
    virtual_env: Path | None = None
    packages: dict[str, str] = field(default_factory=dict)

    @classmethod
    def detect(cls, project_root: Path | None = None) -> "PythonEnvironment":
        """Detect the current Python environment."""
        # Current executable
        executable = sys.executable
        version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        implementation = sys.implementation.name

        # Check for virtual environment
        virtual_env = None
        if hasattr(sys, "real_prefix") or (
            hasattr(sys, "base_prefix") and sys.base_prefix != sys.prefix
        ):
            virtual_env = Path(sys.prefix)

        # Try to get installed packages
        packages = {}
        try:
            result = subprocess.run(
                [executable, "-m", "pip", "list", "--format=json"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if result.returncode == 0:
                import json

                for pkg in json.loads(result.stdout):
                    packages[pkg["name"]] = pkg["version"]
        except Exception:
            pass

        return cls(
            version=version,
            executable=executable,
            implementation=implementation,
            virtual_env=virtual_env,
            packages=packages,
        )

    def is_version_compatible(self) -> bool:
        """Check if current Python version meets requirements."""
        if not self.required_version:
            return True

        # Simple version check - in production, use packaging.version
        required = self.required_version.strip()
        if required.startswith(">="):
            min_version = required[2:]
            return self._compare_version(self.version, min_version) >= 0
        elif required.startswith("=="):
            exact = required[2:]
            return self.version == exact
        elif required.startswith("~="):
            # Compatible release
            base = required[2:]
            return self._compare_version(self.version, base) >= 0

        return True

    def _compare_version(self, v1: str, v2: str) -> int:
        """Compare two version strings. Returns -1, 0, or 1."""
        parts1 = [int(p) for p in v1.split(".")[:3]]
        parts2 = [int(p) for p in v2.split(".")[:3]]

        # Pad to same length
        while len(parts1) < 3:
            parts1.append(0)
        while len(parts2) < 3:
            parts2.append(0)

        for p1, p2 in zip(parts1, parts2, strict=False):
            if p1 < p2:
                return -1
            elif p1 > p2:
                return 1
        return 0

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "version": self.version,
            "executable": self.executable,
            "implementation": self.implementation,
            "required_version": self.required_version,
            "virtual_env": str(self.virtual_env) if self.virtual_env else None,
            "packages": self.packages,
        }
