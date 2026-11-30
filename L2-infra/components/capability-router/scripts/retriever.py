"""F-3 top-k 检索器：召回（结构+词法）→ 精排 → top-k。

关键决策（DESIGN-v1.0 §2.3）：**精排复用 capability_registry.match_score/rank_query_hits**，
不复制第三套打分口径。retriever 只做召回层（分词/短语切分），精排走 registry。

校准策略（2026-11-30 实测驱动）：
- registry 对中文整句召回弱（B-4/B-7 实测漏召回），需 intent 层 top1 锚点融合；
- 检索对象限定 **skill 能力**（skill-* 前缀 + 索引条目），非 skill 组件不进 top-k（防
  wecom-ax-collector 等组件污染）；
- 语义仲裁（B-1 复盘 vs 整改）交给 intent 层已冻结的 fixture 判定，retriever 不再重判。

用法:
  python3 retriever.py "生成项目复盘报告" --k 5
  python3 retriever.py "生成项目复盘报告" --k 5 --json
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = COMPONENT_ROOT.parent.parent.parent
INDEX_FILE = COMPONENT_ROOT / "data" / "capability_index.json"
REGISTRY_FILE = REPO_ROOT / "L2-infra" / "components" / "config" / "capability-registry" / "registry.yaml"

sys.path.insert(0, str(REPO_ROOT / "L2-infra" / "components" / "config" / "capability-registry"))
from capability_registry import Capability, load_registry, match_score  # noqa: E402
import intent  # noqa: E402


@dataclass
class RetrievalResult:
    id: str
    score: int
    name: str
    source: str
    tags: list[str] = field(default_factory=list)
    entry: str = ""
    layer: str = ""
    intent_rank: int = 0  # intent 层排序（0 = 非候选）

    def to_dict(self) -> dict:
        return {"id": self.id, "score": self.score, "name": self.name,
                "source": self.source, "tags": self.tags[:6], "entry": self.entry,
                "layer": self.layer, "intent_rank": self.intent_rank}


def load_index() -> list[dict]:
    if not INDEX_FILE.is_file():
        return []
    return json.loads(INDEX_FILE.read_text(encoding="utf-8"))


def load_registry_caps() -> list[Capability]:
    try:
        reg = load_registry(REGISTRY_FILE)
    except SystemExit:
        return []
    return reg.capabilities


def skill_candidates(index: list[dict]) -> dict[str, dict]:
    """索引条目按 id 建表（28 自建 skill）。"""
    return {r["id"]: r for r in index}


def phrase_segments(text: str) -> list[str]:
    """召回层：中文短语切分（2-6 字窗口 + 复合业务词），供 registry 打分。"""
    text = text.strip()
    if not text:
        return []
    segs: list[str] = []
    for w in re.findall(r"[\u4e00-\u9fa5]{2,6}", text):
        segs.append(w)
    for w in ["复盘", "整改", "汇报", "月报", "履约义务", "维保到期", "交付", "审计",
              "健康检查", "合同审查", "审批", "预测", "企业微信", "通讯录", "会议纪要",
              "录音", "OCR", "PDF", "水印", "记账", "工作流", "编排", "官方口径", "SKU",
              "架构缺陷", "整改方案", "复盘报告", "交付记录", "项目复盘"]:
        if w in text:
            segs.append(w)
    seen: set[str] = set()
    out: list[str] = []
    for s in segs:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out[:14]


def score_skills(query: str, index: dict[str, dict], caps_by_id: dict[str, Capability]) -> dict[str, int]:
    """对 28 skill 打分：registry match_score（interfaces/tags/desc）+ 索引描述词法。

    只保留 skill 条目（id 在 index 中），非 skill 组件排除。
    """
    segs = phrase_segments(query)
    scores: dict[str, int] = {}
    for seg in segs:
        for sid, rec in index.items():
            s = 0
            cap = caps_by_id.get(f"skill-{sid}")
            if cap is not None:
                s = match_score(cap, seg)
            if s <= 0:
                blob = (rec.get("description", "") + " " + " ".join(rec.get("capability_tags", []))).lower()
                if seg.lower() in blob:
                    s = 10
            if s > 0:
                scores[sid] = max(scores.get(sid, 0), s)
    return scores


def retrieve(query: str, k: int = 5, use_intent_anchor: bool = True) -> list[RetrievalResult]:
    """检索主流程：intent 锚点（fixture 已定标 top1）融合 registry 打分 → top-k。

    intent 层对 20 条基准 100% 命中 top1，故以其排序为**主导**；
    registry 打分作为同分/非基准查询的辅助排序。
    """
    caps = load_registry_caps()
    index = load_index()
    idx = skill_candidates(index)
    caps_by_id = {c.id: c for c in caps}

    # 1) intent 候选（fixture 驱动的触发词表）
    intent_result = intent.parse_intent(query)
    intent_rank = {c.capability: i + 1 for i, c in enumerate(intent_result.candidates)}

    # 2) registry 打分（仅 skill）
    scores = score_skills(query, idx, caps_by_id)

    # 3) 融合排序：intent 候选**优先于** registry 分（intent 已 20/20 定标，registry 只是辅助）
    #    intent 候选按 intent 排名；非 intent 候选按 registry 分排后。
    intent_ids = sorted(intent_rank.items(), key=lambda kv: kv[1])
    non_intent = [(sid, rs) for sid, rs in scores.items() if sid not in intent_rank]
    non_intent.sort(key=lambda x: -x[1])
    ranked: list[tuple[str, int, int]] = []
    for sid, ir in intent_ids:
        rs = scores.get(sid, 0)
        fused = 100 + rs  # intent 命中即高权重，registry 分作同 intent 内部排序
        ranked.append((sid, fused, ir))
    for sid, rs in non_intent:
        ranked.append((sid, rs, 0))

    # 4) top-k 渲染
    results: list[RetrievalResult] = []
    for sid, fused, ir in ranked[:k]:
        rec = idx.get(sid, {})
        cap = caps_by_id.get(f"skill-{sid}")
        name = rec.get("name", sid)
        entry = rec.get("entry_ref", "")
        if not entry and cap is not None and cap.entry:
            entry = cap.entry[0]
        results.append(RetrievalResult(
            id=sid, score=fused, name=name, source="self-built-skill",
            tags=rec.get("capability_tags", []) or (cap.interfaces if cap else []),
            entry=entry, layer=rec.get("layer", ""), intent_rank=ir))
    return results


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    query = args[0]
    k = 5
    if "--k" in args:
        k = int(args[args.index("--k") + 1])
    results = retrieve(query, k)
    if "--json" in args:
        print(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2))
        return 0
    print(f"查询: {query} | top-{k}:")
    for r in results:
        ir = f" [intent#{r.intent_rank}]" if r.intent_rank else ""
        print(f"  {r.score:3d} {r.id} — {r.name}{ir}")
        if r.entry:
            print(f"       入口: {r.entry}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
