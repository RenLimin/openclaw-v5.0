"""capability-router 统一 CLI：路由/检索/注入/编排入口。

集成了 F-1~F-7 各模块，带开关/降级（F-8）：
- enabled=false → 全链路跳过，输出「全量目录注入」等价信息（现状行为）
- mode=inject-only（默认）→ 只输出注入文本；full-route → 输出 plan
- 任何异常 → fallback_policy=full-directory-injection（不中断）

用法:
  python3 router.py "生成项目复盘报告"          # 默认 inject-only
  python3 router.py "生成交付月报" --full       # full-route 输出 plan
  python3 router.py --status
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

COMPONENT_ROOT = Path(__file__).resolve().parent.parent
POLICY_FILE = COMPONENT_ROOT / "config" / "router-policy.yaml"

sys.path.insert(0, str(COMPONENT_ROOT / "scripts"))
import injector  # noqa: E402
import planner  # noqa: E402
import retriever  # noqa: E402


def load_policy() -> dict:
    return yaml.safe_load(POLICY_FILE.read_text(encoding="utf-8"))


def route(query: str, full_route: bool = False) -> dict:
    """主流程：按 policy 开关决定 inject-only 或 full-route。"""
    policy = load_policy()
    if not policy.get("enabled", True):
        # 降级：全量目录注入（现状行为等价物）
        return {
            "enabled": False,
            "fallback": policy.get("fallback_policy", "full-directory-injection"),
            "query": query,
            "injection": "[降级] 全量目录注入（enabled=false，行为与现状一致）",
            "plan": None,
        }
    try:
        if full_route or policy.get("mode") == "full-route":
            p = planner.plan_query(query)
            inj = injector.inject(query, k=policy.get("k", 5))
            return {"enabled": True, "mode": "full-route", "query": query,
                    "plan": p.to_dict(), "injection": inj.text,
                    "token_estimate": inj.token_estimate}
        else:
            inj = injector.inject(query, k=policy.get("k", 5))
            return {"enabled": True, "mode": "inject-only", "query": query,
                    "injection": inj.text, "token_estimate": inj.token_estimate,
                    "plan": None}
    except Exception as e:  # noqa: BLE001 — 降级路径必须吞掉任何异常
        return {"enabled": True, "fallback": "exception",
                "error": str(e)[:200], "query": query,
                "injection": "[降级] 全量目录注入（异常兜底）", "plan": None}


def status() -> dict:
    policy = load_policy()
    return {
        "enabled": policy.get("enabled", True),
        "mode": policy.get("mode", "inject-only"),
        "k": policy.get("k", 5),
        "max_inject_per_session": policy.get("max_inject_per_session", 64),
        "fallback_policy": policy.get("fallback_policy", "full-directory-injection"),
    }


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args or "--status" in args:
        print(json.dumps(status(), ensure_ascii=False, indent=2))
        return 0
    query = args[0]
    full_route = "--full" in args
    out = route(query, full_route=full_route)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
