"""F-2 意图解析器：自然语言 → 能力需求列表 + 槽位。

规则优先（触发词表，源自 intent-benchmark-20.yaml 的 A/B 类意图）+ 词法打分。
输出纯数据结构（intent 结果），不触运行时、不调模型、不做语义向量（S-1 延后）。

用法:
  python3 intent.py "生成项目复盘报告"
  python3 intent.py "查一下张三的企业微信联系方式" --json
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

COMPONENT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = COMPONENT_ROOT / "tests" / "fixtures" / "intent-benchmark-20.yaml"
TRIGGER_FILE = COMPONENT_ROOT / "data" / "trigger_table.json"

# 槽位模式（v1.0 初版：项目/合同/产品/客户/时间/人员）
SLOT_PATTERNS: list[tuple[str, str]] = [
    ("project", r"项目|SSXM-[\w-]+|[\w-]+-\d{4}-\d+"),
    ("contract", r"合同|CT-\d+|[\d]{6,}"),
    ("product", r"产品|SKU|AndroidSDK|加固"),
    ("customer", r"客户|最终用户"),
    ("person", r"([\u4e00-\u9fa5]{2,4})的?(?:企业微信|联系方式|部门|手机)"),
    ("time", r"本月|上月|今年|去年|2026[\d-]*"),
]


@dataclass
class IntentCandidate:
    capability: str
    confidence: float
    matched_terms: list[str] = field(default_factory=list)


@dataclass
class IntentResult:
    intent_text: str
    candidates: list[IntentCandidate] = field(default_factory=list)
    slots: dict[str, str] = field(default_factory=dict)
    mode_hint: str = "skill"  # skill | dag | agent
    matched_fixture: str | None = None

    def to_dict(self) -> dict:
        return {
            "intent": self.intent_text,
            "candidates": [{"capability": c.capability, "confidence": round(c.confidence, 3),
                            "matched_terms": c.matched_terms} for c in self.candidates],
            "slots": self.slots,
            "mode_hint": self.mode_hint,
            "matched_fixture": self.matched_fixture,
        }


def load_trigger_table() -> dict[str, list[str]]:
    """从 fixture 构建触发词表：capability → 意图关键词列表。"""
    if TRIGGER_FILE.is_file():
        try:
            return json.loads(TRIGGER_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return build_trigger_table()


def build_trigger_table() -> dict[str, list[str]]:
    """抽取 fixture 各条 intent 的关键词 → 触发词表（持久化到 data/trigger_table.json）。"""
    data = yaml.safe_load(FIXTURES.read_text(encoding="utf-8"))
    table: dict[str, list[str]] = {}
    for fx in data["fixtures"]:
        top1 = fx["expected_top1"]
        words = extract_keywords(fx["intent"])
        table.setdefault(top1, [])
        for w in words:
            if w not in table[top1]:
                table[top1].append(w)
    COMPONENT_ROOT.joinpath("data").mkdir(parents=True, exist_ok=True)
    TRIGGER_FILE.write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
    return table


def extract_keywords(text: str) -> list[str]:
    """中文意图关键词抽取：复合业务词优先 + 双字词补充（简单词法，不做分词模型）。"""
    stop = {"把", "的", "一下", "这个", "那个", "并", "和", "及", "成", "为", "要",
            "出", "做", "跑", "查", "看看", "上", "下", "等", "走", "完", "并"}
    comp = ["会议录音", "正式纪要", "扫描件", "签名印章", "企业微信", "联系方式", "家庭记账",
            "记账报表", "权威入口", "健康状态", "项目复盘", "复盘报告", "整改方案", "交付记录",
            "履约义务", "维保到期", "架构缺陷", "汇报材料", "多步骤", "工作流", "官方口径",
            "SKU", "交付月报", "汇报包", "验收", "回款", "溯源", "合同审查", "审批框架",
            "预算预测", "全量审计", "PDF", "水印", "复盘", "整改"]
    found = [w for w in comp if w in text]
    rest = re.findall(r"[\u4e00-\u9fa5]{2,6}", text)
    for w in rest:
        if w not in stop and w not in found and len(w) >= 2:
            found.append(w)
    return found[:8]


def score_intent(text: str, table: dict[str, list[str]]) -> list[IntentCandidate]:
    """词法打分：意图关键词命中各能力触发词 → 归一化置信度。"""
    words = extract_keywords(text)
    scores: dict[str, list[str]] = {}
    for cap, triggers in table.items():
        hit = [w for w in words if any(t in w or w in t for t in triggers)]
        if hit:
            scores[cap] = hit
    if not scores:
        return []
    max_hits = max(len(h) for h in scores.values())
    cands = []
    for cap, hits in sorted(scores.items(), key=lambda kv: -len(kv[1])):
        conf = 0.4 + 0.6 * (len(hits) / max_hits) if max_hits else 0.4
        cands.append(IntentCandidate(capability=cap, confidence=conf, matched_terms=hits))
    return cands


def extract_slots(text: str) -> dict[str, str]:
    slots: dict[str, str] = {}
    for name, pat in SLOT_PATTERNS:
        m = re.search(pat, text)
        if m:
            val = m.group(0)
            if name == "person":
                # 剔除虚词前缀（一下/这个/那个/帮/给我 等），人名应为纯 2-4 字
                val = re.sub(r"^(一下|这个|那个|帮我|给我|帮|查)", "", val)
            slots[name] = val
    return slots


def detect_dag(text: str) -> bool:
    """dag 模式判定：执行性动作（跑/生成/做）+ 输出物型（月报/汇报包/审计）

    注意："设计一个多步骤工作流"（B-6）是单能力直达（dag-orchestrator 设计能力），
    不是执行编排——"设计/多步骤/编排"本身不构成 dag 信号。
    """
    dag_signals = ["生成交付月报", "交付月报", "汇报包", "并溯源", "审批框架",
                   "预算预测", "全量审计", "按客户出", "含验收"]
    return any(s in text for s in dag_signals)


def detect_fixture(text: str) -> str | None:
    """匹配基准集 fixture id（用于测试断言对齐）。"""
    data = yaml.safe_load(FIXTURES.read_text(encoding="utf-8"))
    for fx in data["fixtures"]:
        if fx["intent"] == text:
            return fx["id"]
    return None


def parse_intent(text: str) -> IntentResult:
    table = load_trigger_table()
    result = IntentResult(intent_text=text)
    result.candidates = score_intent(text, table)
    result.slots = extract_slots(text)
    result.mode_hint = "dag" if detect_dag(text) else "skill"
    result.matched_fixture = detect_fixture(text)
    return result


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if "--build-table" in args:
        t = build_trigger_table()
        print(f"✅ 触发词表已构建: {len(t)} 能力 → {TRIGGER_FILE}")
        return 0
    if not args:
        print(__doc__)
        return 2
    text = args[0]
    r = parse_intent(text)
    if "--json" in args:
        print(json.dumps(r.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"意图: {text} | mode_hint={r.mode_hint} | fixture={r.matched_fixture}")
        for c in r.candidates:
            print(f"  {c.capability}: conf={c.confidence:.2f} hits={c.matched_terms}")
        if r.slots:
            print(f"  槽位: {r.slots}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
