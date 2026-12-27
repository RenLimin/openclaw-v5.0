"""生产库变更日志 — 所有写操作的可审计留痕（append-only）。

设计（owner 2026-12-27 要求「增加生产数据的数据库的变更日志」）：
  - 任何对生产库（data/bdms.db）的结构/数据变更都先记一条意图，
    变更后回填结果；只读查询不记。
  - 只允许 INSERT（append-only），禁止 UPDATE/DELETE 历史行；
    程序化写入一律经 log_change()，且不提供任何改历史行的公开接口。
  - 默认 DB_PATH 由 core.paths 决定（生产库）；测试/临时库用 db_path 显式传入。
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

TABLE = "schema_change_log"


def _default_db_path() -> Optional[Path]:
    try:
        from .paths import DB_PATH
        return Path(DB_PATH)
    except Exception:
        return None


def _ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {TABLE} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope TEXT NOT NULL,
            target TEXT NOT NULL,
            action TEXT NOT NULL,
            actor TEXT,
            reason TEXT,
            sql_text TEXT,
            rows_before INTEGER,
            rows_after INTEGER,
            detail TEXT,
            status TEXT DEFAULT 'done',
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            finished_at TEXT
        )
    """)
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_scl_scope ON {TABLE}(scope, target)")
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_ccl_created ON {TABLE}(created_at)")


def log_change(
    scope: str,
    target: str,
    action: str,
    *,
    reason: str,
    actor: str = "local",
    sql_text: str = "",
    rows_before: Optional[int] = None,
    rows_after: Optional[int] = None,
    detail: Optional[dict] = None,
    status: str = "done",
    db_path: Optional[str] = None,
    conn: Optional[sqlite3.Connection] = None,
) -> int:
    """记录一条生产库变更（append-only）。返回日志行 id。

    db_path 缺省 → 生产库（core.paths.DB_PATH）。conn 传入则复用该连接（不提交）。
    """
    own = conn is None
    if own:
        path = db_path or str(_default_db_path() or "")
        if not path:
            return -1
        conn = sqlite3.connect(path)
    try:
        _ensure_table(conn)
        cur = conn.execute(
            f"""INSERT INTO {TABLE}
                (scope, target, action, actor, reason, sql_text, rows_before,
                 rows_after, detail, status, created_at, finished_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,datetime('now','localtime'),
                        datetime('now','localtime'))""",
            (scope, target, action, actor, reason, sql_text,
             rows_before, rows_after,
             json.dumps(detail, ensure_ascii=False) if detail else None,
             status),
        )
        if own:
            conn.commit()
        return int(cur.lastrowid)
    finally:
        if own:
            conn.close()


def list_changes(limit: int = 50, scope: Optional[str] = None,
                 db_path: Optional[str] = None) -> list[dict]:
    """读变更日志（审计用；只读）。"""
    path = db_path or str(_default_db_path() or "")
    if not path:
        return []
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        where = ""
        params: list = []
        if scope:
            where = " WHERE scope=?"
            params.append(scope)
        rows = conn.execute(
            f"SELECT * FROM {TABLE}{where} ORDER BY id DESC LIMIT ?",
            params + [limit],
        ).fetchall()
        cols = [d[0] for d in conn.execute(
            f"SELECT * FROM {TABLE} LIMIT 0").description]
        return [dict(zip(cols, r)) for r in rows]
    finally:
        conn.close()
