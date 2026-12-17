"""O4.5 权威源适配器：L4 product-kb（只读）→ 本体对象/link staging 候选。

铁律：
- 源库以 SQLite mode=ro 打开，物理只读；权威始终在 L4，本体只存指针。
- 只产 pending 候选（经 O2 objectify / O3 linkify），绝不自动 confirm。
- 身份用类型作用域复合键（migration v18）：SKU 与 product 共码合法。
- 无 code 对象用「来源 id 确定性派生键」+ identity_derived 标记，绝不用 name。
- 本地中文状态经 registry.normalize_status 映射，原值存 evidence.source_status。

两阶段（O3 link 端点必须是 confirmed 对象）：
  stage_object_candidates()  → 对象入 pending（人确认）
  stage_link_candidates()    → 仅为已 confirmed 对象产 link 候选（未确认者 skip）
"""
from __future__ import annotations

import os
import sqlite3
from typing import Any, Dict, List, Mapping, Optional

from ..object_registry import ObjectRegistry, RegistryError
from .. import objectify as _objectify
from .. import linkify as _linkify

PRODUCT_DOMAIN_CODE = "product"


class ProductKBSource:
    def __init__(self, source_db_path: str):
        if not os.path.exists(source_db_path):
            raise FileNotFoundError(source_db_path)
        self.source_db_path = source_db_path
        uri = f"file:{os.path.abspath(source_db_path)}?mode=ro"
        self.src = sqlite3.connect(uri, uri=True)
        self.src.row_factory = sqlite3.Row
        self._snapshot = self._fingerprint()

    def _fingerprint(self) -> Dict[str, int]:
        fp = {}
        for t in ("product_line", "product_category", "product", "sku"):
            fp[t] = self.src.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        return fp

    def assert_source_unchanged(self) -> None:
        now = self._fingerprint()
        if now != self._snapshot:
            raise RuntimeError(f"源库在适配期间发生变化：{self._snapshot} -> {now}")

    def close(self):
        self.assert_source_unchanged()
        self.src.close()

    # ---------- 读取 + 键派生 ----------

    def _line_code_map(self) -> Dict[int, str]:
        return {r["id"]: r["code"] for r in self.src.execute("SELECT id, code FROM product_line")}

    def _cat_key(self, line_codes: Mapping[int, str], row: sqlite3.Row) -> str:
        line_code = line_codes.get(row["line_id"], f"line{row['line_id']}")
        return f"cat-{line_code}-{row['id']}"

    def _load(self):
        line_codes = self._line_code_map()
        lines = [dict(r) for r in self.src.execute("SELECT * FROM product_line")]
        cats = [dict(r) for r in self.src.execute("SELECT * FROM product_category")]
        products = [dict(r) for r in self.src.execute("SELECT * FROM product")]
        skus = [dict(r) for r in self.src.execute("SELECT * FROM sku")]
        return line_codes, lines, cats, products, skus

    # ---------- 阶段一：对象候选 ----------

    def stage_object_candidates(self, db, registry: ObjectRegistry, *,
                                domain_id: int, dry_run: bool = False) -> Dict[str, Any]:
        line_codes, lines, cats, products, skus = self._load()
        rep: Dict[str, Any] = {"staged": [], "identity_derived": [],
                               "status_unmapped": [], "skipped": []}

        def stage(t: str, key: str, name: str, raw_status: Optional[str],
                  derived: bool, src_table: str, src_id: int):
            try:
                canonical = registry.normalize_status(t, raw_status) if raw_status else "active"
            except RegistryError:
                rep["status_unmapped"].append({"type": t, "key": key, "raw": raw_status})
                return
            if derived:
                rep["identity_derived"].append({"type": t, "key": key,
                                                "reason": "authoritative_missing_code",
                                                "table": src_table, "source_id": src_id})
            if dry_run:
                rep["staged"].append({"type": t, "key": key, "dry_run": True})
                return
            try:
                cid = _objectify.stage_candidate(
                    db, registry, domain_id=domain_id, object_type=t, object_key=key,
                    display_name=name, attrs={"status": canonical},
                    evidence={"source": f"product-kb:{src_table}#{src_id}",
                              "grade": "A", "source_status": raw_status},
                    proposer="adapter:product-kb",
                )
                rep["staged"].append({"type": t, "key": key, "candidate_id": cid})
            except (RegistryError, _objectify.ObjectifyError) as e:
                rep["skipped"].append({"type": t, "key": key, "reason": f"rejected:{e}"})

        for ln in lines:
            stage("product_line", ln["code"], ln["name"], "active", False,
                  "product_line", ln["id"])
        for cat in cats:
            stage("product_category", self._cat_key(line_codes, cat), cat["name"],
                  "active", True, "product_category", cat["id"])
        for p in products:
            derived = not (p.get("code") or "").strip()
            key = p["code"] if not derived else f"product-{p['id']}"
            stage("product", key, p["name"], p.get("status"), derived,
                  "product", p["id"])
        for sk in skus:
            stage("sku", sk["sku_code"], sk.get("model") or sk["sku_code"],
                  sk.get("sale_status"), False, "sku", sk["id"])

        return rep

    # ---------- 阶段二：link 候选（端点须已 confirmed） ----------

    def stage_link_candidates(self, db, registry: ObjectRegistry, *,
                              domain_id: int, dry_run: bool = False) -> Dict[str, Any]:
        line_codes, lines, cats, products, skus = self._load()
        rep: Dict[str, Any] = {"staged": [], "endpoint_unconfirmed": [], "skipped": []}

        def confirmed(t, k):
            r = db.execute(
                "SELECT id FROM entity WHERE domain_id=? AND entity_type=? AND code=?",
                (domain_id, t, k)).fetchone()
            return r is not None

        def link(subj_t, subj_key, rel, obj_t, obj_key, src):
            if not (confirmed(subj_t, subj_key) and confirmed(obj_t, obj_key)):
                rep["endpoint_unconfirmed"].append(
                    {"relation": rel, "subject": f"{subj_t}:{subj_key}",
                     "object": f"{obj_t}:{obj_key}"})
                return
            if dry_run:
                rep["staged"].append({"relation": rel, "dry_run": True})
                return
            try:
                cid = _linkify.stage_link(
                    db, registry,
                    subject={"domain_id": domain_id, "type": subj_t, "key": subj_key},
                    relation_type=rel,
                    object={"domain_id": domain_id, "type": obj_t, "key": obj_key},
                    evidence={"source": src, "grade": "A"},
                    proposer="adapter:product-kb",
                )
                rep["staged"].append({"relation": rel, "candidate_id": cid})
            except (RegistryError, _linkify.LinkifyError) as e:
                rep["skipped"].append({"relation": rel, "reason": f"rejected:{e}"})

        for p in products:
            pderived = not (p.get("code") or "").strip()
            pkey = p["code"] if not pderived else f"product-{p['id']}"
            line_code = line_codes.get(p["line_id"])
            if line_code:
                link("product", pkey, "belongs_to", "product_line", line_code,
                     f"product-kb:product#{p['id']}.line")
            cat = next((c for c in cats if c["id"] == p["category_id"]), None)
            if cat:
                link("product", pkey, "categorized_in", "product_category",
                     self._cat_key(line_codes, cat), f"product-kb:product#{p['id']}.category")
        for sk in skus:
            prod = next((p for p in products if p["id"] == sk["product_id"]), None)
            if prod:
                pderived = not (prod.get("code") or "").strip()
                pkey = prod["code"] if not pderived else f"product-{prod['id']}"
                link("sku", sk["sku_code"], "belongs_to", "product", pkey,
                     f"product-kb:sku#{sk['id']}.product")
        for cat in cats:
            lc = line_codes.get(cat["line_id"])
            if lc:
                link("product_category", self._cat_key(line_codes, cat),
                     "belongs_to", "product_line", lc,
                     f"product-kb:product_category#{cat['id']}.line")
        return rep
