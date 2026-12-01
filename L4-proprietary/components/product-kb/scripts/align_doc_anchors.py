#!/usr/bin/env python3
"""文档目录-产品对齐：按 config/doc_dir_mapping.json 幂等创建文档归档锚点。

- anchors：价格表无条目但文档真实存在的产品 -> 建 status='文档归档' 的 product
  （无 SKU；合同匹配命中时如实返回"产品无SKU信息"，不产生定价结论）
- links 仅用于扫描期目录解析，不在此建品
- 重复执行零副作用（按 name 幂等；identity/alias 冲突跳过）

用法：
  python3 scripts/align_doc_anchors.py --db data/product_kb.db
  python3 scripts/align_doc_anchors.py --db data/product_kb.db --dry-run
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

COMPONENT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(COMPONENT_DIR))

from product_kb.db import ProductKBDB  # noqa: E402
from product_kb.identity import ProductIdentityService  # noqa: E402

CONFIG_PATH = COMPONENT_DIR / "config" / "doc_dir_mapping.json"
ANCHOR_STATUS = "文档归档"


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(COMPONENT_DIR / "data" / "product_kb.db"))
    ap.add_argument("--config", default=str(CONFIG_PATH))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    db = ProductKBDB(args.db)
    db.connect()
    svc = ProductIdentityService(db)

    # line code -> line id
    lines = {r["code"]: r["id"] for r in db.execute(
        "SELECT id, code FROM product_line").fetchall()}

    created, existed, failed = [], [], []
    try:
        for a in cfg.get("anchors", []):
            code = a["line_code"]
            line_id = lines.get(code)
            if line_id is None:
                failed.append((a["name"], f"unknown line_code {code}"))
                continue
            row = db.execute("SELECT id FROM product WHERE name=?",
                             (a["name"],)).fetchone()
            if row is not None:
                existed.append(a["name"])
                continue
            if args.dry_run:
                created.append(a["name"] + " (dry-run)")
                continue
            pid = db.create_product(
                line_id=line_id, category_id=None, name=a["name"],
                aliases=None, code=None, version_latest=None,
                type_=a.get("type", "product"), status=ANCHOR_STATUS,
                summary="文档归档锚点：%s（无 SKU，不参与定价）" % a.get("reason", ""),
                family=a["family"])
            iid = svc.register(pid, display_name=a["name"])
            # 目录名作为 doc_dir 别名（扫描期目录显式映射由配置负责，
            # 此别名供身份解析/审计可追溯）
            dir_name = a["dir"].split("/")[-1]
            try:
                svc.add_alias(iid, "doc_dir", dir_name, 1.0)
            except Exception:
                pass
            created.append(a["name"])

        # links 目标必须存在（按 name 解析），缺失即报错停手
        missing_links = []
        for l in cfg.get("links", []):
            if db.execute("SELECT id FROM product WHERE name=?",
                          (l["product"],)).fetchone() is None:
                missing_links.append(l["product"])
        if missing_links:
            print("❌ links 目标产品不存在，请核对名称：")
            for m in missing_links:
                print("   -", m)
            return 2
    finally:
        db.close()

    print(f"anchors created: {len(created)}  existed: {len(existed)}  failed: {len(failed)}")
    for n in created: print("  +", n)
    for n in failed: print("  !", n)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
