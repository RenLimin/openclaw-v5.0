#!/usr/bin/env python3
"""跨 domain 语料重叠探针（ADR-202612-039 D5 / B4）。

根治「authority 按域隔离（knowledge vs product）导致同内容双写对治理隐身」：
对声明在 registry.yaml ``corpus_pairs`` 的每一对 (权威库, 副本实例库)，
按 ``doc_asset.md5`` 做内容哈希对账。

用法：
    python3 corpus_overlap.py             # 读 registry 声明跑全部 pair
    python3 corpus_overlap.py --json      # machine-readable
退出码：任一 pair 交集非零（或探针执行失败）即 1，供 coverage/pre-commit 阻断。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
REGISTRY = Path(__file__).resolve().parent / "registry.yaml"


@dataclass
class PairResult:
    name: str
    authoritative_db: str
    replica_db: str
    authoritative_docs: int
    replica_total: int
    overlap: int
    overlapping_md5: list[str]
    error: str = ""
    status: str = "active"  # active=交集非零阻断；retiring=过渡期只报告


def _md5_set(db_path: Path) -> tuple[set[str], int]:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT md5 FROM doc_asset").fetchall()
    finally:
        con.close()
    vals = {(m or "").strip().lower() for (m,) in rows if m}
    return vals, len(rows)


def check_pair(name: str, auth_rel: str, rep_rel: str, status: str = "active") -> PairResult:
    auth = REPO_ROOT / auth_rel
    rep = REPO_ROOT / rep_rel
    if not auth.exists() or not rep.exists():
        raise FileNotFoundError(f"数据库不存在 {auth_rel} / {rep_rel}")
    a_set, a_n = _md5_set(auth)
    r_set, r_n = _md5_set(rep)
    inter = sorted(a_set & r_set)
    return PairResult(
        name=name,
        authoritative_db=auth_rel,
        replica_db=rep_rel,
        authoritative_docs=a_n,
        replica_total=r_n,
        overlap=len(inter),
        overlapping_md5=inter,
        status=status,
    )


def run(registry_path: Path | None = None) -> tuple[list[PairResult], int]:
    # 默认参数在 def 时绑定，monkeypatch 模块常量无法生效；改为调用时解析，
    # 让测试可用 tmp registry 驱动 main() 的退出码语义。
    if registry_path is None:
        registry_path = REGISTRY
    raw = yaml.safe_load(registry_path.read_text(encoding="utf-8")) or {}
    pairs = raw.get("corpus_pairs") or []
    results: list[PairResult] = []
    fail = 0
    for p in pairs:
        try:
            r = check_pair(p["name"], p["authoritative_db"], p["replica_db"],
                           p.get("status", "active"))
        except Exception as exc:  # fail-closed：探针坏了不静默放行
            r = PairResult(
                name=p["name"],
                authoritative_db=p.get("authoritative_db", ""),
                replica_db=p.get("replica_db", ""),
                authoritative_docs=0, replica_total=0, overlap=0,
                overlapping_md5=[], error=str(exc),
                status=p.get("status", "active"),
            )
            print(f"❌ 探针执行失败 [{p['name']}]: {exc}")
        results.append(r)
        enforcing = r.status != "retiring"
        if r.error:
            fail += 1  # 探针执行失败永远 fail-closed
        elif r.overlap > 0 and enforcing:
            fail += 1
    return results, fail


def main() -> int:
    ap = argparse.ArgumentParser(description="跨 domain 语料重叠探针")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    results, fail = run()
    if args.json:
        print(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2))
        return 1 if fail else 0
    print(f"语料重叠探针 — {len(results)} 对库")
    for r in results:
        rate = (r.overlap / r.replica_total * 100) if r.replica_total else 0
        tag = "（retiring 过渡期不阻断）" if r.status == "retiring" and r.overlap else ""
        flag = "❌" if (r.error or (r.overlap and r.status != "retiring")) else ("⚠️ " if r.overlap else "✅")
        print(f"{flag} [{r.name}] 权威库 {r.authoritative_docs} 篇 / "
              f"副本库 {r.replica_total} 篇 / 交集 {r.overlap}（{rate:.1f}%）{tag}")
        print(f"   权威库: {r.authoritative_db}")
        print(f"   副本库: {r.replica_db}")
        if r.error:
            print(f"   错误: {r.error}")
        elif r.overlap:
            for h in r.overlapping_md5[:5]:
                print(f"   重复 md5: {h}")
            if r.overlap > 5:
                print(f"   … 共 {r.overlap} 条")
    if results:
        print("\n口径：权威库与副本库 doc_asset.md5 交集必须为 0；非零即双写复发。")
    else:
        print("（registry.yaml 未声明 corpus_pairs）")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
