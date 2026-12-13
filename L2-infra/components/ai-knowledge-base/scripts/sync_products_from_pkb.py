#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
同步 product_kb 产品登记册 → ai-kb bangcle-products 实例实体层。

分工契约（2026-12-13）：
- product_kb（L4 PKB-001）= 产品/服务/SKU/定价的唯一事实源（价格表 SSOT）
- ai-kb bangcle-products（L2）= 文档检索问答层；产品标准名从 product_kb 侧同步
- 本脚本只做 entity 层的 name/aliases/status 对齐，不动 doc_asset/doc_chunk/kb_relation

幂等：按 name 匹配 upsert，重复执行零副作用；不删除任何已有实体。

用法：
  python3 sync_products_from_pkb.py --dry-run        # 只打印计划
  python3 sync_products_from_pkb.py                   # 写库
  python3 sync_products_from_pkb.py --stats          # 只统计对比
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

PK_DB = os.environ.get(
    "PKB_DB",
    "/Users/bangcle/.openclaw/workspace/L4-proprietary/components/product-kb/data/product_kb.db",
)
AIKB_DB = os.environ.get(
    "AIKB_DB",
    "/Users/bangcle/.openclaw/workspace/L2-infra/components/ai-knowledge-base/instances/bangcle-products/data/bangcle-products.db",
)

# ai-kb 中 entity_type 与 product_kb product.type 的映射
TYPE_MAP = {"product": "product", "service": "service"}


def load_pkb_products(con):
    """从 product_kb 读取产品登记册（含别名）。"""
    rows = con.execute(
        """
        SELECT p.name, p.type, p.status, p.aliases, p.code, p.version_latest
        FROM product p
        WHERE p.status != 'deprecated'
        ORDER BY p.name
        """
    ).fetchall()
    out = []
    for name, ptype, status, aliases, code, ver in rows:
        alias_list = []
        if aliases:
            alias_list.extend([a.strip() for a in str(aliases).split(",") if a.strip()])
        # 补充 product_identity / product_alias 里的权威别名
        id_rows = con.execute(
            """
            SELECT pi.display_name, pa.source_key
            FROM product_identity pi
            LEFT JOIN product_alias pa ON pa.identity_id = pi.id
            WHERE pi.product_id = (SELECT id FROM product WHERE name = ?)
              AND pi.status = 'active'
            """,
            (name,),
        ).fetchall()
        for display_name, source_key in id_rows:
            if display_name and display_name != name:
                alias_list.append(display_name)
            if source_key and source_key != name:
                alias_list.append(source_key)
        # 去重保序
        seen = set()
        uniq = []
        for a in alias_list:
            if a not in seen and a != name:
                seen.add(a)
                uniq.append(a)
        out.append(
            {
                "name": name,
                "type": TYPE_MAP.get(ptype, "product"),
                "status": status or "active",      # 销售状态（正常销售/报备销售/停产等）
                "lifecycle": "active",             # ai-kb 生命周期语义固定为 active
                "aliases": uniq,
                "code": code,
                "version_latest": ver,
            }
        )
    return out


def load_aikb_entities(con):
    """读 ai-kb 现有 product/service 实体，按 name 建索引。"""
    rows = con.execute(
        """
        SELECT id, name, entity_type, aliases, status, code, metadata
        FROM entity
        WHERE entity_type IN ('product', 'service')
        """
    ).fetchall()
    by_name = {}
    for eid, name, etype, aliases, status, code, metadata in rows:
        sale_status = None
        if metadata:
            try:
                sale_status = json.loads(metadata).get("sale_status")
            except (ValueError, TypeError):
                sale_status = None
        by_name[name] = {
            "id": eid,
            "type": etype,
            "aliases": aliases or "",
            "status": status,
            "code": code,
            "sale_status": sale_status,
        }
    return by_name


def plan(products, existing):
    """生成增/改计划。"""
    to_insert, to_update = [], []
    for p in products:
        e = existing.get(p["name"])
        alias_str = ",".join(p["aliases"])
        if e is None:
            to_insert.append(p)
        else:
            # 只更新有实际差异的字段（status=销售状态存 metadata，不覆盖生命周期 status）
            diffs = []
            old_aliases = {a.strip() for a in (e["aliases"] or "").split(",") if a.strip()}
            new_aliases = set(p["aliases"])
            if old_aliases != new_aliases:
                diffs.append(f"aliases {len(old_aliases)}->{len(new_aliases)}")
            if diffs or p["status"] != e.get("sale_status"):
                if p["status"] != e.get("sale_status"):
                    diffs.append(f"sale_status {e.get('sale_status')}->{p['status']}")
            if diffs:
                to_update.append((p, e, diffs))
    return to_insert, to_update


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stats", action="store_true")
    args = ap.parse_args(argv)

    if not os.path.exists(PK_DB):
        print(f"❌ PKB_DB 不存在: {PK_DB}", file=sys.stderr)
        sys.exit(1)
    if not os.path.exists(AIKB_DB):
        print(f"❌ AIKB_DB 不存在: {AIKB_DB}", file=sys.stderr)
        sys.exit(1)

    pk = sqlite3.connect(f"file:{PK_DB}?mode=ro", uri=True)
    products = load_pkb_products(pk)
    pk.close()

    aikb = sqlite3.connect(AIKB_DB)
    existing = load_aikb_entities(aikb)

    if args.stats:
        print(f"product_kb 登记册产品数: {len(products)}")
        print(f"ai-kb 现有产品/服务实体数: {len(existing)}")
        missing = [p["name"] for p in products if p["name"] not in existing]
        print(f"ai-kb 缺失（需新增）: {len(missing)}")
        for m in missing:
            print(f"  + {m}")
        aikb.close()
        return

    to_insert, to_update = plan(products, existing)
    print(f"计划: 新增 {len(to_insert)} · 更新 {len(to_update)} · 不变 {len(products) - len(to_insert) - len(to_update)}")

    if args.dry_run:
        for p in to_insert:
            print(f"  INSERT {p['type']:<8} {p['name']}  aliases={p['aliases']}")
        for p, e, diffs in to_update:
            print(f"  UPDATE {p['name']}: {', '.join(diffs)}")
        aikb.close()
        return

    if not to_insert and not to_update:
        print("✅ 已同步，无变更")
        aikb.close()
        return

    now = datetime.now(timezone.utc).isoformat()
    domain_id = aikb.execute("SELECT id FROM domain LIMIT 1").fetchone()
    if not domain_id:
        print("❌ ai-kb domain 缺失，无法写入", file=sys.stderr)
        aikb.close()
        sys.exit(1)
    domain_id = domain_id[0]

    inserted = 0
    for p in to_insert:
        code = p["code"] or "pkb_" + hashlib.md5(p["name"].encode("utf-8")).hexdigest()[:8]
        # 若 code 冲突则追加后缀
        while aikb.execute("SELECT 1 FROM entity WHERE code=?", (code,)).fetchone():
            code = f"{code}_x"
        meta = {"source": "product_kb", "synced_at": now, "sale_status": p["status"]}
        aikb.execute(
            """INSERT INTO entity
               (domain_id, entity_type, family, name, aliases, code, version_latest, status, summary, metadata, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                domain_id,
                p["type"],
                None,
                p["name"],
                ",".join(p["aliases"]),
                code,
                p["version_latest"],
                p["lifecycle"],
                None,
                json.dumps(meta, ensure_ascii=False),
                now,
                now,
            ),
        )
        inserted += 1

    updated = 0
    for p, e, _ in to_update:
        meta = {"source": "product_kb", "synced_at": now, "sale_status": p["status"]}
        aikb.execute(
            "UPDATE entity SET aliases=?, metadata=?, updated_at=? WHERE id=?",
            (",".join(p["aliases"]), json.dumps(meta, ensure_ascii=False), now, e["id"]),
        )
        updated += 1

    aikb.commit()
    aikb.close()
    print(f"✅ 完成: 新增 {inserted} · 更新 {updated}")


if __name__ == "__main__":
    main()
