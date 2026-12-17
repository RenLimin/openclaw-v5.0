"""CPR SQLite checkpoint store (slice 6) — atomic upsert + resume.

Own table ``cpr_checkpoints``; injectable path (default
storage/checkpoints/, git-ignored); schema_version mismatch raises
fail-closed rather than being silently mis-read.
"""
from __future__ import annotations

import json, sqlite3, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Union

SCHEMA_VERSION = 1
DEFAULT_CHECKPOINT_PATH = (
    Path(__file__).resolve().parents[1] / "storage" / "checkpoints" / "cpr.sqlite3")
DDL = """CREATE TABLE IF NOT EXISTS cpr_checkpoints (
  task_id TEXT PRIMARY KEY, state_json TEXT NOT NULL, current_state TEXT NOT NULL,
  updated_at REAL NOT NULL, schema_version INTEGER NOT NULL);"""

class CheckpointSchemaError(Exception):
    """Persisted row schema_version differs from this code's version."""

class CheckpointStore:
    def __init__(self, db_path: Optional[Union[str, Path]] = None, *,
                 schema_version: int = SCHEMA_VERSION) -> None:
        path = Path(db_path) if db_path is not None else DEFAULT_CHECKPOINT_PATH
        self.db_path, self.schema_version = path, schema_version
        path.expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path.expanduser()))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(DDL)
        self._conn.commit()
    def save(self, state: dict[str, Any]) -> None:
        """Atomic full-state upsert (SQLite upsert + immediate commit)."""
        state = dict(state)
        state["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(
            timespec="seconds")
        payload = json.dumps(state, ensure_ascii=False, separators=(",", ":"),
                             default=str)
        self._conn.execute(
            """INSERT INTO cpr_checkpoints(
                   task_id, state_json, current_state, updated_at, schema_version)
               VALUES (?,?,?,?,?)
               ON CONFLICT(task_id) DO UPDATE SET state_json=excluded.state_json,
                 current_state=excluded.current_state, updated_at=excluded.updated_at,
                 schema_version=excluded.schema_version""",
            (state["task_id"], payload, state["current_state"],
             time.time(), self.schema_version))
        self._conn.commit()
    def _row(self, task_id: str):
        return self._conn.execute(
            "SELECT state_json, schema_version FROM cpr_checkpoints "
            "WHERE task_id=?", (task_id,)).fetchone()
    def load(self, task_id: str) -> Optional[dict[str, Any]]:
        row = self._row(task_id)
        if row is None:
            return None
        if row["schema_version"] != self.schema_version:
            raise CheckpointSchemaError(
                f"task {task_id!r}: schema_version {row['schema_version']} "
                f"!= code {self.schema_version}")
        return json.loads(row["state_json"])
    def list_states(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT task_id, current_state, updated_at, schema_version "
            "FROM cpr_checkpoints ORDER BY updated_at DESC").fetchall()
        return [dict(r) for r in rows]
    def schema_version_of(self, task_id: str) -> Optional[int]:
        row = self._row(task_id)
        return None if row is None else int(row["schema_version"])
    def delete(self, task_id: str) -> None:
        self._conn.execute("DELETE FROM cpr_checkpoints WHERE task_id=?",
                           (task_id,))
        self._conn.commit()
    def close(self) -> None:
        self._conn.close()
