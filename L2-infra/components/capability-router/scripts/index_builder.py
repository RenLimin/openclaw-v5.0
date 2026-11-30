"""F-1 能力索引构建器：SKILL.md frontmatter + registry.yaml → CapabilityRecord 索引。

只读消费 capability-registry/registry.yaml（Lane A/B 持有，禁止写入）。
资产枚举复用 capability_registry.enumerate_assets()（AGENTS.md 单一事实源红线，
禁止自造目录匹配规则）。输出 data/capability_index.json + 指纹（对 registry.yaml 内容哈希）。

用法:
  python3 index_builder.py            # 重建索引
  python3 index_builder.py --check    # 漂移检查（索引指纹 != registry.yaml 指纹 → rc=1）
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
COMPONENT_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = REPO_ROOT / "L2-infra" / "components" / "config" / "capability-registry" / "registry.yaml"
INDEX_OUT = COMPONENT_ROOT / "data" / "capability_index.json"
FINGERPRINT_OUT = COMPONENT_ROOT / "data" / "index_fingerprint.json"

# 复用 capability_registry 的资产枚举（单一事实源红线），禁止自造 iterdir/glob。
sys.path.insert(0, str(REPO_ROOT / "L2-infra" / "components" / "config" / "capability-registry"))
from capability_registry import enumerate_assets, load_registry  # noqa: E402


@dataclass
class CapabilityRecord:
    """运行时中立能力记录（DESIGN-OUTLINE §5 核心抽象，不含 OpenClaw 专有字段）。"""

    id: str
    name: str
    description: str
    capability_tags: list[str] = field(default_factory=list)
    trigger_hints: list[str] = field(default_factory=list)
    entry_ref: str = ""
    runtime_requirement: str = "openclaw"  # S-3 多运行时再扩展
    source: str = "self-built-skill"  # self-built-skill | capability-registry
    layer: str = ""
    domain: str = ""
    authority: str = "authoritative"


def read_frontmatter(path: Path) -> dict | None:
    """读 Markdown frontmatter：逐行精确锚定首行 `---` 与第一个闭合 `---`。

    AGENTS.md「批量脚本正则截断红线」：禁止非贪婪跨行正则截取 frontmatter；
    此处只读不写，仍按逐行锚定实现，避免把正文分隔线误当闭合符。
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return None
    try:
        data = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError:
        return None
    return data if isinstance(data, dict) else None


def read_trigger_hints(path: Path) -> list[str]:
    """从 SKILL.md 正文「触发条件」段抽取提示词（引号字符串 + 冒号短语），限长去重。"""
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^##\s*触发条件\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    if not m:
        return []
    section = m.group(1)
    hints: list[str] = []
    for line in section.splitlines():
        line = line.strip().strip("-").strip()
        if not line or line.startswith("##"):
            continue
        for q in re.findall(r"「([^」]+)」|“([^”]+)”|\"([^\"]+)\"", line):
            hints.append(q[0] or q[1] or q[2])
        if not hints or (line and not line.startswith(("当", "收到", "需要"))):
            # 非引号行（如「生成交付月报」（需要：…））取括号前主短语
            paren = re.match(r"^(.+?)[（(]", line)
            if paren and len(paren.group(1).strip()) >= 4:
                hints.append(paren.group(1).strip())
    seen: set[str] = set()
    out: list[str] = []
    for h in hints:
        h = h.strip()
        if h and h not in seen and len(h) <= 60:
            seen.add(h)
            out.append(h)
    return out[:20]


def build_index() -> list[CapabilityRecord]:
    """遍历自建 skill（enumerate_assets 单一事实源）→ frontmatter + registry 归一化。"""
    reg = load_registry(REGISTRY_PATH)
    reg_by_skill: dict[str, object] = {}
    for c in reg.capabilities:
        if c.id.startswith("skill-"):
            reg_by_skill[c.id[len("skill-"):]] = c

    records: list[CapabilityRecord] = []
    for layer, kind, path in enumerate_assets(kind="skills"):
        skill_name = path.name
        skill_md = path / "SKILL.md"
        if not skill_md.is_file():
            continue
        fm = read_frontmatter(skill_md)
        if fm is None:
            continue
        name = str(fm.get("name") or skill_name)
        desc = str(fm.get("description") or "")
        meta = fm.get("metadata") or {}
        openclaw_meta = meta.get("openclaw") if isinstance(meta, dict) else {}

        reg_cap = reg_by_skill.get(skill_name)
        tags: list[str] = []
        if reg_cap is not None:
            tags = list(getattr(reg_cap, "interfaces", []))
        # frontmatter 侧 tags 合并（若有）
        fm_tags = fm.get("tags") or []
        if isinstance(fm_tags, list):
            for t in fm_tags:
                if str(t) not in tags:
                    tags.append(str(t))

        entry_ref = str(reg_cap.entry[0]) if reg_cap is not None and reg_cap.entry else str(skill_md)
        records.append(CapabilityRecord(
            id=skill_name,
            name=name,
            description=desc,
            capability_tags=tags[:24],
            trigger_hints=read_trigger_hints(skill_md),
            entry_ref=entry_ref,
            runtime_requirement="openclaw",
            source="self-built-skill",
            layer=layer,
            domain=str(getattr(reg_cap, "domain", "") or ""),
            authority=str(getattr(reg_cap, "authority", "authoritative") or "authoritative"),
        ))
    records.sort(key=lambda r: r.id)
    return records


def registry_fingerprint() -> str:
    """对 registry.yaml 内容做 sha256（漂移检测基准）。"""
    raw = REGISTRY_PATH.read_bytes()
    return hashlib.sha256(raw).hexdigest()


def write_index(records: list[CapabilityRecord]) -> None:
    COMPONENT_ROOT.joinpath("data").mkdir(parents=True, exist_ok=True)
    INDEX_OUT.write_text(
        json.dumps([asdict(r) for r in records], ensure_ascii=False, indent=2),
        encoding="utf-8")
    FINGERPRINT_OUT.write_text(
        json.dumps({"registry_fingerprint": registry_fingerprint(), "count": len(records)}),
        encoding="utf-8")


def check_drift() -> bool:
    """索引指纹 vs registry.yaml 当前指纹；漂移 → False（--check rc=1）。"""
    if not FINGERPRINT_OUT.is_file():
        print(f"❌ 索引指纹缺失: {FINGERPRINT_OUT}（先跑一次重建）")
        return False
    cur = registry_fingerprint()
    stored = json.loads(FINGERPRINT_OUT.read_text(encoding="utf-8"))
    if stored.get("registry_fingerprint") != cur:
        print("❌ 索引漂移：registry.yaml 已变化，重建索引（python3 scripts/index_builder.py）")
        return False
    print(f"✅ 索引与 registry.yaml 无漂移（{stored.get('count', '?')} 条）")
    return True


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if "--check" in args:
        return 0 if check_drift() else 1
    records = build_index()
    write_index(records)
    print(f"✅ 已重建能力索引: {len(records)} 条 → {INDEX_OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
