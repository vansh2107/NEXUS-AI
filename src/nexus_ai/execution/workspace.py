"""Temporary workspace management for NEXUS-AI."""

import shutil
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path


class Workspace:
    """Manages a temporary workspace for NEXUS-AI artifacts."""

    def __init__(self, base_dir: Path | None = None, prefix: str = "nexus_ai_"):
        self.base_dir = base_dir or Path(tempfile.gettempdir())
        self.prefix = prefix
        self._path: Path | None = None

    def create(self) -> Path:
        """Create a new temporary workspace directory."""
        self._path = Path(tempfile.mkdtemp(prefix=self.prefix, dir=self.base_dir))
        return self._path

    @property
    def path(self) -> Path:
        """Get the workspace path, creating if necessary."""
        if self._path is None:
            return self.create()
        return self._path

    def cleanup(self) -> None:
        """Remove the workspace directory."""
        if self._path and self._path.exists():
            shutil.rmtree(self._path, ignore_errors=True)
            self._path = None

    def __enter__(self) -> "Workspace":
        self.create()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.cleanup()

    def resolve_artifact_path(self, name: str) -> Path:
        """Resolve an artifact name to a path inside the workspace.

        The name is joined to the workspace root and then resolved, so a
        name containing ``..`` or an absolute path cannot escape the
        workspace. The containment check is done on the resolved path, which
        also catches symlinks that point outside the workspace.

        Raises:
            ValueError: If the resolved path is not inside the workspace.
        """
        workspace_root = self.path.resolve()
        candidate = Path(name)
        resolved = (candidate if candidate.is_absolute() else workspace_root / candidate).resolve()

        try:
            resolved.relative_to(workspace_root)
        except ValueError:
            raise ValueError(f"Path traversal attempt detected: {name}") from None

        return resolved

    def write_artifact(self, name: str, content: bytes) -> Path:
        """Write an artifact to the workspace.

        The name must resolve to a path inside the workspace; traversal
        attempts are rejected rather than written outside it.
        """
        artifact_path = self.resolve_artifact_path(name)
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_path.write_bytes(content)
        return artifact_path

    def read_artifact(self, name: str) -> bytes:
        """Read an artifact from the workspace."""
        return self.resolve_artifact_path(name).read_bytes()


@contextmanager
def temporary_workspace(
    base_dir: Path | None = None, prefix: str = "nexus_ai_"
) -> Generator[Path, None, None]:
    """Context manager for temporary workspace."""
    workspace = Workspace(base_dir, prefix)
    try:
        yield workspace.create()
    finally:
        workspace.cleanup()
