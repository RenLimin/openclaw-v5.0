"""K15 成熟产品清单仓储（Web UI 维护，落库不手改 yaml）。

幂等：(product_name, designated_year) 唯一；active/revoked 软状态。
K15 计算只读 status=active 清单。
"""
from __future__ import annotations

import sqlite3
from typing import Optional


def list_mature_products(conn: sqlite3.Connection, year: int = 2026,
                         include_revoked: bool = True) -> list[dict]:
    sql = """SELECT id, product_name, match_mode, status, designated_by,
                    designated_year, note, created_at, updated_at
             FROM cockpit_mature_product WHERE designated_year=?"""
    if not include_revoked:
        sql += " AND status='active'"
    sql += " ORDER BY status='active' DESC, product_name"
    return [dict(r) for r in conn.execute(sql, (year,)).fetchall()]


def active_names(conn: sqlite3.Connection, year: int = 2026) -> tuple[list[str], str]:
    """返回 (产品名列表, 匹配模式)。多条模式不一致时以 contains 为安全默认。"""
    rows = list_mature_products(conn, year, include_revoked=False)
    names = [r["product_name"] for r in rows]
    modes = {r["match_mode"] for r in rows}
    match = "exact" if modes == {"exact"} else "contains"
    return names, match


def add_mature_product(conn: sqlite3.Connection, *, product_name: str,
                       match_mode: str = "contains", year: int = 2026,
                       designated_by: str = "Rex", note: str = "") -> dict:
    name = product_name.strip()
    if not name:
        raise ValueError("产品名不能为空")
    if match_mode not in ("contains", "exact"):
        raise ValueError("match_mode 仅 supports contains/exact")
    existing = conn.execute(
        "SELECT id, status FROM cockpit_mature_product WHERE product_name=? AND designated_year=?",
        (name, year)).fetchone()
    if existing:
        conn.execute(
            """UPDATE cockpit_mature_product
               SET status='active', match_mode=?, designated_by=?, note=?,
                   updated_at=datetime('now','localtime')
               WHERE id=?""",
            (match_mode, designated_by, note, existing["id"]))
        conn.commit()
        return {"id": existing["id"], "reactivated": existing["status"] != "active"}
    cur = conn.execute(
        """INSERT INTO cockpit_mature_product
           (product_name, match_mode, status, designated_by, designated_year, note)
           VALUES (?,?,'active',?,? ,?)""",
        (name, match_mode, designated_by, year, note))
    conn.commit()
    return {"id": int(cur.lastrowid), "reactivated": False}


def revoke_mature_product(conn: sqlite3.Connection, product_id: int,
                          operator: str = "Rex") -> bool:
    cur = conn.execute(
        "UPDATE cockpit_mature_product SET status='revoked', designated_by=?, "
        "updated_at=datetime('now','localtime') WHERE id=? AND status='active'",
        (operator, product_id))
    conn.commit()
    return cur.rowcount > 0
