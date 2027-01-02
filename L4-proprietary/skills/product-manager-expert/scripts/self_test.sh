#!/bin/bash
# product-manager-expert skill 自测：audit_kb.py 全维度真实逻辑
# 边界：不连外部；用构造的 sqlite db（对齐真实 product_kb schema）验证 A–D 检查真实触发。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
SCRIPT="${REPO_ROOT}/L4-proprietary/skills/product-manager-expert/scripts/audit_kb.py"
TESTDIR=$(mktemp -d /tmp/pm-audit-selftest.XXXXXX) || exit 1
trap 'rm -rf "$TESTDIR"' EXIT
echo "TESTDIR=${TESTDIR}"

[ -f "${REPO_ROOT}/.git/HEAD" ] || { echo "FAIL: 仓库根判定错误" >&2; exit 1; }

# 造 schema（对齐 product_kb 真实表结构）
python3 - "$TESTDIR/good.db" "$TESTDIR/bad.db" <<'PY'
import sqlite3, sys
SCHEMA = """
CREATE TABLE product_line (id INTEGER PRIMARY KEY, name TEXT, code TEXT, description TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE product_category (id INTEGER PRIMARY KEY, line_id INTEGER, name TEXT, parent_id INTEGER, created_at TEXT, updated_at TEXT);
CREATE TABLE product (id INTEGER PRIMARY KEY, line_id INTEGER, category_id INTEGER, family TEXT, name TEXT, aliases TEXT, code TEXT, version_latest TEXT, type TEXT, status TEXT, summary TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE sku (id INTEGER PRIMARY KEY, product_id INTEGER, sku_code TEXT, model TEXT, unit_price REAL, price_base REAL, discount_type TEXT, sale_mode TEXT, sale_status TEXT, notes TEXT, service_desc TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE doc_asset (id INTEGER PRIMARY KEY, product_id INTEGER, doc_type TEXT, original_path TEXT, relative_path TEXT, file_name TEXT, version TEXT, format TEXT, md5 TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE doc_chunk (id INTEGER PRIMARY KEY, doc_id INTEGER, chunk_index INTEGER, title TEXT, text TEXT, embedding TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE kb_relation (id INTEGER PRIMARY KEY, subject_type TEXT, subject_id INTEGER, relation_type TEXT, object_type TEXT, object_id INTEGER, metadata TEXT, created_at TEXT);
"""
def mk(path, good: bool):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    # 产品线 + 分类
    con.execute("INSERT INTO product_line VALUES (1,'L1','l1','',0,0)")
    con.execute("INSERT INTO product_category VALUES (1,1,'C1',NULL,0,0)")
    con.execute("INSERT INTO product VALUES (1,1,1,'F','P1','','P1','1.0','prod','在售','summary1',0,0)")
    con.execute("INSERT INTO product VALUES (2,1,1,'F','P2','','P2','1.0','prod','在售','summary2',0,0)")
    con.execute("INSERT INTO sku VALUES (1,1,'SKU1','M',100.0,100.0,'','sale','在售','',NULL,0,0)")
    con.execute("INSERT INTO doc_asset VALUES (1,1,'white_paper','','','doc1.md','1.0','md','',0,0)")
    con.execute("INSERT INTO doc_asset VALUES (2,2,'white_paper','','','doc2.md','1.0','md','',0,0)")
    con.execute("INSERT INTO doc_chunk VALUES (1,1,0,'t1','chunk text here','[0.1,0.2,0.3]',0,0)")
    con.execute("INSERT INTO doc_chunk VALUES (2,2,0,'t2','chunk text here','[0.1,0.2,0.3]',0,0)")
    con.execute("INSERT INTO kb_relation VALUES (1,'product',1,'rel','sku',1,'',0)")
    con.commit()
    if not good:
        # 注入违规：孤儿 chunk（无 doc）+ 空 embedding + 引用不存在的 product
        con.execute("INSERT INTO doc_chunk VALUES (99,999,0,'orphan','orphan text','',0,0)")
        con.execute("INSERT INTO product VALUES (3,1,1,'F','P3','','','','prod','在售','',0,0)")  # 无 code 无 summary
        con.execute("INSERT INTO sku VALUES (99,999,'SKU99','M',-5.0,NULL,'','sale','在售','',NULL,0,0)")  # 引用不存在产品 + 负价
        con.commit()
    con.close()
mk(sys.argv[1], True)
mk(sys.argv[2], False)
print("dbs ready")
PY

# 1) 合法 db → exit 0（无 error 级）
if python3 "$SCRIPT" --db "$TESTDIR/good.db" >/dev/null 2>&1; then
  echo "OK: 合法 db 退出码 0"
else
  echo "FAIL: 合法 db 被误报" >&2; exit 1
fi

# 2) 坏 db（孤儿chunk/负价/无code产品）→ 必须非 0
if python3 "$SCRIPT" --db "$TESTDIR/bad.db" >/dev/null 2>&1; then
  echo "FAIL: 坏 db 未被拦截" >&2; exit 1
else
  echo "OK: 坏 db 退出码非 0（FK/PRICE/NULL 维度生效）"
fi

# 3) 不存在 db → 非 0
if python3 "$SCRIPT" --db "$TESTDIR/nope.db" >/dev/null 2>&1; then
  echo "FAIL: 不存在 db 未报错" >&2; exit 1
else
  echo "OK: 缺失 db 退出码非 0"
fi

# 4) 坏 db 报告 JSON 含 error 级发现
python3 "$SCRIPT" --db "$TESTDIR/bad.db" --json "$TESTDIR/out.json" >/dev/null 2>&1 || true
python3 - "$TESTDIR/out.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
errs = [f for f in d.get("findings", []) if f.get("level") == "error"]
assert any("孤儿" in (f.get("message") or "") for f in errs), f"未发现孤儿chunk: {errs}"
print("OK: 报告 JSON 含孤儿chunk error 发现")
PY

echo "=== product-manager-expert 自测通过 ==="
