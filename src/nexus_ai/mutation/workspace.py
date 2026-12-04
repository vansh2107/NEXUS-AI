"""Workspace manager for mutation testing with safety checks."""

import hashlib
import shutil
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any


def _is_absolute_path(name: str) -> bool:
    """Whether a path is absolute in either POSIX or Windows syntax.

    An artifact name is untrusted input, so it is checked against both
    syntaxes and not only against the host's. A POSIX absolute path is
    not absolute on Windows, and joining it to a prefix would turn it
    into a relative path there, so a name that is absolute on any
    platform is rejected everywhere.
    """
    return PurePosixPath(name).is_absolute() or PureWindowsPath(name).is_absolute()


@dataclass
class SourceFileIntegrity:
    """Tracks integrity of a source file."""

    path: Path
    original_hash: str
    original_content: str
    size_bytes: int

    def verify(self) -> tuple[bool, str]:
        """Verify file hasn't been corrupted."""
        if not self.path.exists():
            return False, f"File missing: {self.path}"

        current_content = self.path.read_text(encoding="utf-8", errors="replace")
        current_hash = hashlib.sha256(current_content.encode("utf-8")).hexdigest()

        if current_hash != self.original_hash:
            return False, f"Hash mismatch for {self.path}"

        return True, "OK"

    def restore(self) -> bool:
        """Restore original content."""
        try:
            self.path.write_text(self.original_content, encoding="utf-8")
            return True
        except Exception:
            return False


@dataclass
class WorkspaceSnapshot:
    """Snapshot of workspace state for recovery."""

    workspace_root: Path
    source_files: dict[str, SourceFileIntegrity] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    temp_dirs: list[Path] = field(default_factory=list)

    def verify_all(self) -> list[tuple[Path, bool, str]]:
        """Verify all tracked files."""
        results = []
        for integrity in self.source_files.values():
            ok, msg = integrity.verify()
            results.append((integrity.path, ok, msg))
        return results

    def restore_all(self) -> list[tuple[Path, bool]]:
        """Restore all tracked files."""
        results = []
        for integrity in self.source_files.values():
            ok = integrity.restore()
            results.append((integrity.path, ok))
        return results


class WorkspaceManager:
    """Manages disposable workspaces for mutation testing.

    Safety features:
    - Preserves original source files with integrity hashes
    - Calculates and verifies source hashes
    - Prevents path traversal attacks
    - Keeps generated artifacts separate from source
    - Supports cleanup and interrupted-session recovery
    - Documents that this is NOT secure sandboxing

    WARNING: This workspace isolation is NOT a security sandbox.
    Mutated code runs in the same process environment and can:
    - Access the filesystem
    - Make network connections
    - Execute system commands
    - Read environment variables
    """

    def __init__(
        self,
        project_root: Path,
        source_dirs: list[Path],
        workspace_dir: Path | None = None,
    ):
        self.project_root = project_root.resolve()
        self.source_dirs = [d.resolve() for d in source_dirs]
        # Whether this manager created the workspace directory itself. Only a
        # directory NEXUS-AI created may be removed automatically; a
        # caller-supplied ``--session-dir`` belongs to the user even if its
        # name happens to look like one of ours.
        self._owns_workspace_dir = workspace_dir is None
        self.workspace_dir = workspace_dir or Path(tempfile.mkdtemp(prefix="nexus_ai_workspace_"))
        self.workspace_dir.mkdir(parents=True, exist_ok=True)

        self._snapshot: WorkspaceSnapshot | None = None
        self._source_file_map: dict[str, Path] = {}  # relative -> absolute
        self._initialized = False

    def initialize(self) -> WorkspaceSnapshot:
        """Initialize workspace by capturing source file integrity."""
        if self._initialized and self._snapshot is not None:
            return self._snapshot

        self._snapshot = WorkspaceSnapshot(workspace_root=self.workspace_dir)

        # Track all source files
        for source_dir in self.source_dirs:
            if not source_dir.exists():
                continue

            for py_file in source_dir.rglob("*.py"):
                if "__pycache__" in str(py_file):
                    continue

                try:
                    rel_path = py_file.relative_to(self.project_root)
                except ValueError:
                    # File outside project root - skip for safety
                    continue

                content = py_file.read_text(encoding="utf-8", errors="replace")
                file_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

                integrity = SourceFileIntegrity(
                    path=py_file,
                    original_hash=file_hash,
                    original_content=content,
                    size_bytes=len(content.encode("utf-8")),
                )

                self._snapshot.source_files[str(rel_path)] = integrity
                self._source_file_map[str(rel_path)] = py_file

        self._initialized = True
        return self._snapshot

    def verify_integrity(self) -> list[tuple[Path, bool, str]]:
        """Verify all source files maintain integrity."""
        if not self._snapshot:
            return []

        return self._snapshot.verify_all()

    def restore_sources(self) -> list[tuple[Path, bool]]:
        """Restore all source files to original state."""
        if not self._snapshot:
            return []

        return self._snapshot.restore_all()

    def get_workspace_path(self, relative_path: str) -> Path:
        """Get a path within the workspace directory (prevents traversal).

        The returned path is guaranteed to live inside the workspace. A
        relative input is resolved against the workspace root; an absolute
        input must already be inside it.
        """
        workspace_root = self.workspace_dir.resolve()
        candidate = Path(relative_path)

        if candidate.is_absolute():
            resolved = candidate.resolve()
        else:
            resolved = (workspace_root / candidate).resolve()

        try:
            resolved.relative_to(workspace_root)
        except ValueError:
            raise ValueError(f"Path traversal attempt detected: {relative_path}") from None

        return resolved

    def create_artifact_dir(self, mutation_id: str) -> Path:
        """Create a directory for mutation artifacts."""
        artifact_dir = self.get_workspace_path(f"artifacts/{mutation_id}")
        artifact_dir.mkdir(parents=True, exist_ok=True)
        return artifact_dir

    def write_artifact(self, mutation_id: str, name: str, content: bytes) -> Path:
        """Write an artifact file.

        Both the mutation id and the artifact name are resolved through
        ``get_workspace_path``, so neither can escape the workspace
        directory.

        The artifact name is checked on its own before it is joined to the
        artifact directory. An absolute name is rejected outright:
        joining it to a prefix would otherwise turn it into a relative
        path on POSIX, where the leading separator is simply treated as
        another directory name. The name is untrusted input, so it is
        checked against both path syntaxes and not only the host's.
        """
        if _is_absolute_path(name):
            raise ValueError(f"Path traversal attempt detected: {name}")

        self.create_artifact_dir(mutation_id)
        artifact_path = self.get_workspace_path(f"artifacts/{mutation_id}/{name}")
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_path.write_bytes(content)
        return artifact_path

    def read_artifact(self, mutation_id: str, name: str) -> bytes | None:
        """Read an artifact file."""
        artifact_path = self.get_workspace_path(f"artifacts/{mutation_id}/{name}")
        if artifact_path.exists():
            return artifact_path.read_bytes()
        return None

    def list_artifacts(self, mutation_id: str) -> list[Path]:
        """List artifacts for a mutation."""
        artifact_dir = self.get_workspace_path(f"artifacts/{mutation_id}")
        if not artifact_dir.exists():
            return []
        return list(artifact_dir.iterdir())

    @contextmanager
    def mutation_context(self, mutation_id: str, source_file: str):  # type: ignore[no-untyped-def]
        """Context manager for running a mutation test.

        This is where the actual mutation would be applied and tested.
        The workspace manager ensures source integrity is maintained.
        """
        # In this implementation, Cosmic Ray handles the actual mutation
        # This context manager provides the safety infrastructure
        try:
            yield self
        finally:
            # Always verify and restore after each mutation
            if self._snapshot:
                self._snapshot.restore_all()

    def get_source_file(self, relative_path: str) -> Path | None:
        """Get absolute path to a source file."""
        return self._source_file_map.get(relative_path)

    def get_source_content(self, relative_path: str) -> str | None:
        """Get original content of a source file."""
        integrity = self._snapshot.source_files.get(relative_path) if self._snapshot else None
        return integrity.original_content if integrity else None

    def cleanup(self, force: bool = False) -> None:
        """Clean up workspace.

        Args:
            force: If True, remove the workspace even if it was supplied by
                the caller. If False, only a directory NEXUS-AI created
                itself is removed.
        """
        if not self.workspace_dir.exists():
            return

        # Safety check: only auto-cleanup a directory this manager created.
        # A caller-supplied directory belongs to the user, whatever it is
        # named.
        if not force and not self._owns_workspace_dir:
            return

        shutil.rmtree(self.workspace_dir, ignore_errors=True)

    def get_recovery_info(self) -> dict[str, Any]:
        """Get information needed for session recovery."""
        if not self._snapshot:
            return {}

        return {
            "workspace_dir": str(self.workspace_dir),
            "project_root": str(self.project_root),
            "source_dirs": [str(d) for d in self.source_dirs],
            "tracked_files": len(self._snapshot.source_files),
            "file_hashes": {k: v.original_hash for k, v in self._snapshot.source_files.items()},
        }


def create_workspace_manager(
    project_root: Path,
    source_dirs: list[Path],
    workspace_dir: Path | None = None,
) -> WorkspaceManager:
    """Factory function to create a workspace manager."""
    return WorkspaceManager(project_root, source_dirs, workspace_dir)
