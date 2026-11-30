"""F-4 上下文增量注入器：top-k CapabilityRecord → 增量上下文文本。

只产出字符串，不持久化、不 truncate（压缩归运行时，B-5）。
每会话注入上限 max_inject_per_session（config/router-policy.yaml，默认 64）由上层控制，
本模块按 k 渲染固定条数。

用法:
  python3 injector.py "生成项目复盘报告" --k 5
  python3 injector.py "生成项目复盘报告" --k 3 --json
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

COMPONENT_ROOT = Path(__file__).resolve().parent.parent
POLICY_FILE = COMPONENT_ROOT / "config" / "router-policy.yaml"

sys.path.insert(0, str(COMPONENT_ROOT / "scripts"))
import retriever  # noqa: E402


@dataclass
class InjectionResult:
    text: str
    token_estimate: int
    count: int

    def to_dict(self) -> dict:
        return {"text": self.text, "token_estimate": self.token_estimate, "count": self.count}


def load_policy() -> dict:
    return yaml.safe_load(POLICY_FILE.read_text(encoding="utf-8"))


def estimate_tokens(text: str) -> int:
    """粗估 token：中文按字计（≈1 token/字），ASCII 按 4 字符 1 token。"""
    if not text:
        return 0
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    ascii_chars = len(text) - cjk
    return cjk + (ascii_chars // 4 if ascii_chars >= 4 else (1 if ascii_chars else 0))


def _load_full_index() -> list[dict]:
    """全量索引（28 自建 skill），供 token 降幅对比基准。"""
    import json
    idx_file = COMPONENT_ROOT / "data" / "capability_index.json"
    if not idx_file.is_file():
        return []
    return json.loads(idx_file.read_text(encoding="utf-8"))


def render_injection(results: list[retriever.RetrievalResult], max_items: int | None = None) -> str:
    """渲染 top-k 能力目录为增量文本（对齐既有 skill 描述风格）。"""
    if not results:
        return ""
    items = results[:max_items] if max_items else results
    lines = [
        "【能力路由 · 可用能力目录（增量）】",
        "以下能力可用于当前意图，按优先级排列：",
    ]
    for i, r in enumerate(items, 1):
        tags = "、".join(r.tags[:5]) if r.tags else ""
        lines.append(f"{i}. {r.name}（{r.id}）")
        if tags:
            lines.append(f"   能力标签: {tags}")
        if r.entry:
            lines.append(f"   入口: {r.entry}")
    lines.append("—— 能力目录结束 ——")
    return "\n".join(lines)


def inject(query: str, k: int | None = None, max_items: int | None = None) -> InjectionResult:
    """主流程：retrieve → 渲染。k 默认取 policy。"""
    policy = load_policy()
    k = k or int(policy.get("k", 5))
    results = retriever.retrieve(query, k=k)
    text = render_injection(results, max_items=max_items)
    return InjectionResult(text=text, token_estimate=estimate_tokens(text), count=len(results))


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    query = args[0]
    k = None
    if "--k" in args:
        k = int(args[args.index("--k") + 1])
    r = inject(query, k=k)
    if "--json" in args:
        print(json.dumps(r.to_dict(), ensure_ascii=False, indent=2))
        return 0
    print(f"意图: {query} | 注入 {r.count} 条 | 估算 {r.token_estimate} tokens")
    print(r.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
