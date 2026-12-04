"""Persistence layer for mutation testing session management."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nexus_ai.mutation.models import (
    STATUS_COUNTER_FIELDS,
    MutationResult,
    MutationStatus,
    MutationSummary,
    MutationTestConfig,
    count_outcomes,
)
from nexus_ai.mutation.planner import MutationPlan


@dataclass
class SessionMetadata:
    """Metadata for a mutation testing session."""

    session_id: str
    project_root: str
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    status: str  # "running", "completed", "interrupted", "resumed"
    total_mutations: int = 0
    completed_mutations: int = 0
    mutation_plan: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "project_root": self.project_root,
            "config": self.config,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "status": self.status,
            "total_mutations": self.total_mutations,
            "completed_mutations": self.completed_mutations,
            "mutation_plan": self.mutation_plan,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SessionMetadata":
        return cls(
            session_id=data["session_id"],
            project_root=data["project_root"],
            config=data["config"],
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            status=data["status"],
            total_mutations=data.get("total_mutations", 0),
            completed_mutations=data.get("completed_mutations", 0),
            mutation_plan=data.get("mutation_plan"),
        )


class PersistenceLayer:
    """Manages persistence of mutation testing sessions."""

    def __init__(self, session_dir: Path):
        self.session_dir = session_dir
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self._db_path = self.session_dir / "session.db"
        self._init_db()

    def _init_db(self) -> None:
        """Initialize the SQLite database."""
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    project_root TEXT NOT NULL,
                    config TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total_mutations INTEGER DEFAULT 0,
                    completed_mutations INTEGER DEFAULT 0,
                    mutation_plan TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS mutations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    mutation_id TEXT NOT NULL,
                    source_file TEXT NOT NULL,
                    line INTEGER NOT NULL,
                    column INTEGER NOT NULL,
                    end_line INTEGER,
                    end_column INTEGER,
                    operator TEXT NOT NULL,
                    original_code TEXT,
                    mutated_code TEXT,
                    operator_category TEXT,
                    definition_name TEXT,
                    occurrence INTEGER DEFAULT 0,
                    FOREIGN KEY (session_id) REFERENCES sessions (session_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    mutation_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    test_output TEXT,
                    duration_seconds REAL DEFAULT 0.0,
                    exit_code INTEGER DEFAULT 0,
                    error_message TEXT,
                    classified_status TEXT,
                    failure_type TEXT,
                    confidence REAL,
                    evidence TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions (session_id)
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_mutations_session
                ON mutations (session_id)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_results_session
                ON results (session_id)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_results_mutation
                ON results (mutation_id)
            """)

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager for database connections."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def create_session(
        self,
        session_id: str,
        project_root: Path,
        config: MutationTestConfig,
        mutation_plan: MutationPlan | None = None,
    ) -> SessionMetadata:
        """Create a new mutation testing session."""
        now = datetime.now(UTC)
        metadata = SessionMetadata(
            session_id=session_id,
            project_root=str(project_root),
            config=self._config_to_dict(config),
            created_at=now,
            updated_at=now,
            status="running",
            total_mutations=len(mutation_plan.mutations) if mutation_plan else 0,
            mutation_plan=mutation_plan.to_dict() if mutation_plan else None,
        )

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions
                (session_id, project_root, config, created_at, updated_at, status, total_mutations, mutation_plan)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    metadata.session_id,
                    metadata.project_root,
                    json.dumps(metadata.config),
                    metadata.created_at.isoformat(),
                    metadata.updated_at.isoformat(),
                    metadata.status,
                    metadata.total_mutations,
                    json.dumps(metadata.mutation_plan) if metadata.mutation_plan else None,
                ),
            )

            # Store mutations
            if mutation_plan:
                for mut in mutation_plan.mutations:
                    conn.execute(
                        """
                        INSERT INTO mutations
                        (session_id, mutation_id, source_file, line, column, end_line, end_column,
                         operator, original_code, mutated_code, operator_category, definition_name, occurrence)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            session_id,
                            mut.mutation_id,
                            mut.source_file,
                            mut.line,
                            mut.column,
                            mut.end_line,
                            mut.end_column,
                            mut.operator,
                            mut.original_code,
                            mut.mutated_code,
                            mut.operator_category,
                            mut._definition_name,
                            mut._occurrence,
                        ),
                    )

        return metadata

    def get_session(self, session_id: str) -> SessionMetadata | None:
        """Get session metadata by ID."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()

            if not row:
                return None

            return SessionMetadata.from_dict(
                {
                    "session_id": row["session_id"],
                    "project_root": row["project_root"],
                    "config": json.loads(row["config"]),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "status": row["status"],
                    "total_mutations": row["total_mutations"],
                    "completed_mutations": row["completed_mutations"],
                    "mutation_plan": json.loads(row["mutation_plan"])
                    if row["mutation_plan"]
                    else None,
                }
            )

    def update_session_status(
        self, session_id: str, status: str, completed_mutations: int | None = None
    ) -> None:
        """Update session status."""
        with self._connect() as conn:
            if completed_mutations is not None:
                conn.execute(
                    "UPDATE sessions SET status = ?, updated_at = ?, completed_mutations = ? WHERE session_id = ?",
                    (status, datetime.now(UTC).isoformat(), completed_mutations, session_id),
                )
            else:
                conn.execute(
                    "UPDATE sessions SET status = ?, updated_at = ? WHERE session_id = ?",
                    (status, datetime.now(UTC).isoformat(), session_id),
                )

    def save_result(
        self,
        session_id: str,
        result: MutationResult,
        classified_outcome: Any | None = None,
    ) -> None:
        """Save a mutation result."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO results
                (session_id, mutation_id, status, test_output, duration_seconds, exit_code, error_message,
                 classified_status, failure_type, confidence, evidence, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    result.mutation_id,
                    result.status.value,
                    result.test_output,
                    result.duration_seconds,
                    result.exit_code,
                    result.error_message,
                    classified_outcome.status.value if classified_outcome else None,
                    classified_outcome.failure_type.value if classified_outcome else None,
                    classified_outcome.confidence if classified_outcome else None,
                    json.dumps(classified_outcome.evidence) if classified_outcome else None,
                    datetime.now(UTC).isoformat(),
                ),
            )

            # Update completed count
            conn.execute(
                "UPDATE sessions SET completed_mutations = completed_mutations + 1, updated_at = ? WHERE session_id = ?",
                (datetime.now(UTC).isoformat(), session_id),
            )

    def get_results(self, session_id: str) -> list[MutationResult]:
        """Get all results for a session."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM results WHERE session_id = ? ORDER BY id", (session_id,)
            ).fetchall()

            results = []
            for row in rows:
                result = MutationResult(
                    mutation_id=row["mutation_id"],
                    status=MutationStatus(row["status"]),
                    test_output=row["test_output"],
                    duration_seconds=row["duration_seconds"],
                    exit_code=row["exit_code"],
                    error_message=row["error_message"],
                )
                results.append(result)
            return results

    def get_pending_mutations(self, session_id: str) -> list[str]:
        """Get mutation IDs that haven't been tested yet."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT m.mutation_id
                FROM mutations m
                LEFT JOIN results r ON m.mutation_id = r.mutation_id AND m.session_id = r.session_id
                WHERE m.session_id = ? AND r.mutation_id IS NULL
                ORDER BY m.id
                """,
                (session_id,),
            ).fetchall()

            return [row["mutation_id"] for row in rows]

    def get_session_summary(self, session_id: str) -> MutationSummary | None:
        """Generate summary from stored results.

        Every status has its own counter, so no outcome is grouped with
        another and none disappears from the totals.
        """
        results = self.get_results(session_id)
        if not results:
            return None

        summary = MutationSummary()
        summary.total_mutations = len(results)
        summary.started_at = datetime.now(UTC)  # Would be from session metadata
        summary.completed_at = datetime.now(UTC)

        counts = count_outcomes(r.status for r in results)
        for status_value, counter in STATUS_COUNTER_FIELDS.items():
            setattr(summary, counter, counts.get(status_value, 0))

        summary.mutation_score = summary.detection_rate

        return summary

    def list_sessions(self) -> list[SessionMetadata]:
        """List all sessions."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM sessions ORDER BY created_at DESC").fetchall()

            sessions = []
            for row in rows:
                sessions.append(
                    SessionMetadata.from_dict(
                        {
                            "session_id": row["session_id"],
                            "project_root": row["project_root"],
                            "config": json.loads(row["config"]),
                            "created_at": row["created_at"],
                            "updated_at": row["updated_at"],
                            "status": row["status"],
                            "total_mutations": row["total_mutations"],
                            "completed_mutations": row["completed_mutations"],
                            "mutation_plan": json.loads(row["mutation_plan"])
                            if row["mutation_plan"]
                            else None,
                        }
                    )
                )
            return sessions

    def delete_session(self, session_id: str) -> None:
        """Delete a session and all its data."""
        with self._connect() as conn:
            conn.execute("DELETE FROM results WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM mutations WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))

    def _config_to_dict(self, config: MutationTestConfig) -> dict[str, Any]:
        """Convert config to dict for storage."""
        return {
            "source_dirs": [str(d) for d in config.source_dirs],
            "test_command": config.test_command,
            "test_args": config.test_args,
            "timeout_seconds": config.timeout_seconds,
            "max_mutations": config.max_mutations,
            "exclude_patterns": config.exclude_patterns,
            "operators": config.operators,
            "baseline_timeout_seconds": config.baseline_timeout_seconds,
            "parallel_workers": config.parallel_workers,
            "workspace_dir": str(config.workspace_dir) if config.workspace_dir else None,
        }


def create_persistence_layer(session_dir: Path) -> PersistenceLayer:
    """Factory function to create a persistence layer."""
    return PersistenceLayer(session_dir)
