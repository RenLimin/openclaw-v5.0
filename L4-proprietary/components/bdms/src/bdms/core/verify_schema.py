"""BDMS Schema 验证脚本 — 一键验证所有表/字段/索引是否存在。

用法：
    python3 src/bdms/core/verify_schema.py          # 验证默认 DB
    python3 src/bdms/core/verify_schema.py --db path/to/bdms.db
    python3 src/bdms/core/verify_schema.py --quiet  # 只输出摘要

🔒 NO_TOKEN — 纯代码，零 AI 依赖。
"""

import sys
import re
import sqlite3
from pathlib import Path
from typing import Optional

# 确保能 import bdms
_SRC = Path(__file__).resolve().parent.parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from bdms.core.paths import DB_PATH


# ─── 预期表定义（MVP + Full 全部）───
# 格式: { 表名: { "columns": [列名...], "indexes": [索引名...] } }
# columns 只验证存在性，不验证类型（SQLite 灵活，类型是建议的）

# 2026-12-18 组件精简：期望表改为「从权威 schema 源码解析」，
# 单一数据源 = 保留侧源码里的 CREATE TABLE 语句（含模块内 schema 常量），
# 避免硬编码漂移。
_SCAN_DIRS = (
    "core",
    "modules/cockpit",
    "modules/revenue",
    "modules/revenue_analysis",
    "modules/revenue_forecast",
    "modules/master_data",
    "modules/settings",
    "modules/integration",
)


def _parse_schema_source(pkg_root: Path) -> dict[str, dict[str, list[str]]]:
    """解析保留侧源码里的 CREATE TABLE / CREATE INDEX，生成期望定义。"""
    out: dict[str, dict[str, list[str]]] = {}
    create_re = re.compile(
        r'CREATE TABLE IF NOT EXISTS\s+([a-z_]+)\s*\((.*?)\);', re.I | re.S)
    idx_re = re.compile(
        r'CREATE (?:UNIQUE )?INDEX IF NOT EXISTS\s+([a-z_]+)\s+ON\s+([a-z_]+)',
        re.I)
    for rel in _SCAN_DIRS:
        for f in (pkg_root / "src" / "bdms" / rel).rglob("*.py"):
            if "__pycache__" in str(f):
                continue
            text = f.read_text(encoding="utf-8", errors="ignore")
            for name, body in create_re.findall(text):
                cols = []
                for line in body.splitlines():
                    line = line.strip()
                    if not line or line.startswith(
                            ("--", "PRIMARY", "UNIQUE", "FOREIGN", "CHECK")):
                        continue
                    m = re.match(r'([a-z_]+)\s+', line)
                    if m:
                        cols.append(m.group(1))
                out[name] = {"columns": cols, "indexes": []}
            for idx, tbl in idx_re.findall(text):
                if tbl in out:
                    out[tbl]["indexes"].append(idx)
    return out


EXPECTED_TABLES: dict[str, dict[str, list[str]]] = {}  # main() 运行时填充
MVP_TABLES = ["job", "report_month", "md_reference", "sys_settings", "import_log",
              "rr_sheet_row", "rr_sheet_meta", "int_staging", "int_sync_log"]


def get_all_tables(conn: sqlite3.Connection) -> set[str]:
    """获取 DB 中所有表名（包括虚拟表）。"""
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
    ).fetchall()
    return {r[0] for r in rows}


def get_all_indexes(conn: sqlite3.Connection) -> set[str]:
    """获取所有索引名。"""
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'"
    ).fetchall()
    return {r[0] for r in rows}


def get_table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    """获取表的所有列名。"""
    rows = conn.execute(f"PRAGMA table_info('{table}')").fetchall()
    return {r[1] for r in rows}


def verify(
    db_path: Path,
    mvp_only: bool = False,
    quiet: bool = False,
) -> tuple[bool, dict]:
    """验证 schema。

    Returns:
        (是否全部通过, 详细结果 dict)
    """
    conn = sqlite3.connect(str(db_path))
    try:
        actual_tables = get_all_tables(conn)
        actual_indexes = get_all_indexes(conn)

        expected = EXPECTED_TABLES
        if mvp_only:
            expected = {k: v for k, v in expected.items() if k in MVP_TABLES}

        missing_tables: list[str] = []
        extra_tables: list[str] = []
        missing_columns: dict[str, list[str]] = {}
        missing_indexes: dict[str, list[str]] = {}
        passed_tables: list[str] = []

        for table, spec in expected.items():
            if table not in actual_tables:
                missing_tables.append(table)
                continue

            # 检查列
            cols = get_table_columns(conn, table)
            exp_cols = set(spec["columns"])
            missing = exp_cols - cols
            if missing:
                missing_columns[table] = sorted(missing)

            # 检查索引
            exp_indexes = set(spec["indexes"])
            miss_idx = exp_indexes - actual_indexes
            if miss_idx:
                missing_indexes[table] = sorted(miss_idx)

            if not missing and not miss_idx:
                passed_tables.append(table)

        # 多余的表（实际有但预期没有）
        all_expected_names = set(expected.keys())
        extra = actual_tables - all_expected_names - {"sqlite_sequence"}
        if extra:
            extra_tables = sorted(extra)

        all_passed = (
            not missing_tables
            and not missing_columns
            and not missing_indexes
        )

        result = {
            "passed": all_passed,
            "total_expected": len(expected),
            "passed_tables": len(passed_tables),
            "missing_tables": sorted(missing_tables),
            "missing_columns": missing_columns,
            "missing_indexes": missing_indexes,
            "extra_tables": extra_tables,
        }

        if not quiet:
            _print_result(result, mvp_only=mvp_only)

        return all_passed, result
    finally:
        conn.close()


def _print_result(result: dict, mvp_only: bool = False) -> None:
    """打印验证结果。"""
    scope = "MVP" if mvp_only else "Full"
    print(f"BDMS Schema Verification ({scope} scope)")
    print("=" * 50)
    print(f"预期表数: {result['total_expected']}")
    print(f"通过表数: {result['passed_tables']}")
    print()

    if result["missing_tables"]:
        print(f"❌ 缺少 {len(result['missing_tables'])} 张表:")
        for t in result["missing_tables"]:
            print(f"   - {t}")
        print()

    if result["missing_columns"]:
        print(f"❌ {len(result['missing_columns'])} 张表缺列:")
        for t, cols in result["missing_columns"].items():
            print(f"   - {t}: {', '.join(cols)}")
        print()

    if result["missing_indexes"]:
        print(f"⚠️  {len(result['missing_indexes'])} 张表缺索引:")
        for t, idxs in result["missing_indexes"].items():
            print(f"   - {t}: {', '.join(idxs)}")
        print()

    if result["extra_tables"]:
        print(f"ℹ️  额外表（不在预期中）: {len(result['extra_tables'])} 张")
        for t in result["extra_tables"]:
            print(f"   - {t}")
        print()

    if result["passed"]:
        print("✅ ALL PASSED")
    else:
        print("❌ FAILED — 见上方详情")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="BDMS Schema 验证")
    parser.add_argument("--db", type=str, default=None,
                        help="数据库路径，默认使用配置路径")
    parser.add_argument("--mvp", action="store_true",
                        help="只验证 MVP 范围的表")
    parser.add_argument("--quiet", action="store_true",
                        help="静默模式，只输出通过/失败")
    args = parser.parse_args()

    db_path = Path(args.db) if args.db else DB_PATH
    global EXPECTED_TABLES
    if not EXPECTED_TABLES:
        EXPECTED_TABLES = _parse_schema_source(Path(__file__).resolve().parent.parent)
    passed, _ = verify(db_path, mvp_only=args.mvp, quiet=args.quiet)
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
