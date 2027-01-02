#!/usr/bin/env python3
"""W7 只读审计：扫描 L2/L3/L4 自建代码的跨层路径引用。

口径见 research/11-w7-audit-design.md §3（W7-D01/D02/D03）。
- 排除 .venv/site-packages/node_modules/__pycache__/.git/归档
- 证据基于显式路径串（subprocess/source/sys.path/字符串都能抓到）
- Python 纯模块名 import 因各层无统一包根，误报率高，本版不硬判，只单列
输出 JSON 到 stdout 或 --out。
"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

WS = Path(__file__).resolve().parents[4]
ROOTS = {"L2": "L2-infra", "L3": "L3-business", "L4": "L4-proprietary"}
EXCLUDE_DIRS = {".venv", "venv", "site-packages", "node_modules", "__pycache__",
                ".git", "backups", "archive", "analysis_output", ".pytest_cache"}
CODE_EXT = {".py", ".sh"}
LAYER_RE = re.compile(r"(L2-infra|L3-business|L4-proprietary)")
RUNTIME_RE = re.compile(r"\b(openclaw|gateway)\b", re.IGNORECASE)

# 违规矩阵：owner 层 -> 不允许直接引用的目标层
FORBIDDEN = {
    "L4": {"L2"},                 # L4 必须经 L3；L4→L1/L0 另列 review
    "L3": {"L4"},                 # 反向依赖
    "L2": {"L3", "L4"},           # 反向依赖
}
REVIEW = {  # 不硬判违规，需人工确认是否有适配层/ADR
    "L4": {"L1", "L0"},
    "L3": {"L1", "L0"},
}


def layer_of(p: Path) -> str | None:
    rel = p.relative_to(WS)
    top = rel.parts[0]
    for lyr, root in ROOTS.items():
        if top == root:
            return lyr
    return None


def iter_files():
    for root in ROOTS.values():
        base = WS / root
        for p in base.rglob("*"):
            if not p.is_file() or p.suffix not in CODE_EXT:
                continue
            if any(part in EXCLUDE_DIRS for part in p.relative_to(WS).parts):
                continue
            yield p


# 治理横切工具白名单：职责就是扫全仓（路径串非依赖），进 allowlist 消噪
# （2027-01-02 W7：L2 引 L3/L4 的 102 条合法命中）
GOVERNANCE_TOOLS = {
    "L2-infra/components/config",
    "L2-infra/skills/system-asset-inventory",
    "L2-infra/components/system-governor",
    "L2-infra/scripts/system_full_audit.py",
    "L2-infra/skills/system-health-check",
}

# ── ADR-202701-041 运行时适配例外（精确到文件+目标层）────────────────
# 命中不计硬违规，改入 exceptions 输出（审计可见，非静默消噪）。
# 新增例外必须在 ADR-041 登记理由，禁止只在此处加白。
# 值: (允许的目标层集合, 类别, 理由)
#   cat1 合同本体语义（待 L3 ontology_runtime 端口，后续 C7）
#   cat2 纯通用能力（OCR/browser/office/prompts，无业务语义）
#   cat3 进程外 CLI / 治理薄入口 / 测试夹具
_ADR041: dict[str, tuple[set[str], str, str]] = {
    # cat1：合同本体 → L2 ai-kb（收敛单点，待 L3 端口）
    "L4-proprietary/components/bangcle-contract/_bootstrap.py": (
        {"L2"}, "cat1", "l2_aikb bootstrap（ontology 运行时路径，待 C7 L3 端口）"),
    "L4-proprietary/components/bangcle-contract/contract_review/ontology_bridge/_paths.py": (
        {"L2"}, "cat1", "ontology sys.path 单点（四份已收敛，待 C7 L3 端口）"),
    # cat2：纯通用能力
    "L4-proprietary/components/bangcle-contract/contract_review/digitize.py": (
        {"L2"}, "cat2", "OCR 通用引擎（ocr-digitalization，无业务语义）"),
    "L4-proprietary/components/delivery-center/src/delivery_center/v1/collectors/oa_collector.py": (
        {"L2"}, "cat2", "browser 批处理通用能力（待 C9 抽共用 _browser_batch）"),
    "L4-proprietary/components/delivery-center/src/delivery_center/v1/collectors/ones_collector.py": (
        {"L2"}, "cat2", "browser 批处理通用能力（待 C9 抽共用 _browser_batch）"),
    "L4-proprietary/components/customer-delivery-intelligence/runner/docx_bridge.py": (
        {"L2"}, "cat2", "Office 渲染引擎（office-generation，待 C8 打包）"),
    "L4-proprietary/components/customer-project-register/cpr/render/check.py": (
        {"L2"}, "cat2", "答案校验 CLI（prompts/tools，进程外）"),
    # cat3：进程外 CLI / 治理薄入口 / 测试夹具
    "L4-proprietary/components/bangcle-contract/services/oa/enhance/ones_channel.py": (
        {"L2"}, "cat3", "ensure_chrome.py 进程外运维 CLI"),
    "L4-proprietary/components/bdms/scripts/bdms_release_gate.py": (
        {"L2"}, "cat3", "L2 release_gate 治理薄入口（方向正确）"),
    "L4-proprietary/components/bangcle-contract/tests/unit/test_oa_approval.py": (
        {"L2"}, "cat3", "测试夹具（已改 REPO_ROOT 相对推导，进程外调校验器）"),
    "L4-proprietary/components/customer-project-register/tests/test_render_slice8.py": (
        {"L2"}, "cat3", "测试夹具（WORKSPACE_ROOT 相对推导）"),
    # L2 测试夹具：tmp_path 构造路径串，非真实反向依赖
    "L2-infra/components/knowledge-base/tests/test_kb_model_split.py": (
        {"L4"}, "cat3", "测试夹具（tmp_path 路径串）"),
    "L2-infra/components/knowledge-base/tests/test_kb_validate_fixes.py": (
        {"L3"}, "cat3", "测试夹具（tmp_path/文档串）"),
}


def target_layer(token: str) -> str:
    return {"L2-infra": "L2", "L3-business": "L3", "L4-proprietary": "L4"}[token]


def scan() -> dict:
    violations, reviews, runtime_hits, exceptions = [], [], [], []
    counts = {"L2": 0, "L3": 0, "L4": 0}
    for p in iter_files():
        owner = layer_of(p)
        if not owner:
            continue
        counts[owner] += 1
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for lineno, raw in enumerate(text.splitlines(), 1):
            stripped = raw.strip()
            if stripped.startswith("#"):
                continue  # 纯注释不算证据
            for m in LAYER_RE.finditer(raw):
                tgt = target_layer(m.group(1))
                if tgt == owner:
                    continue
                # 治理横切工具白名单：扫描全仓是职责，路径串非依赖
                rel = str(p.relative_to(WS))
                if any(rel == g or rel.startswith(g + "/") for g in GOVERNANCE_TOOLS):
                    continue
                rec = {"file": rel, "line": lineno,
                       "owner": owner, "target": tgt, "code": stripped[:160]}
                # ADR-041 登记的运行时适配例外（精确到文件+目标层）
                ex = _ADR041.get(rel)
                if ex and tgt in ex[0]:
                    rec["category"], rec["reason"] = ex[1], ex[2]
                    exceptions.append(rec)
                elif tgt in FORBIDDEN.get(owner, set()):
                    violations.append(rec)
                elif tgt in REVIEW.get(owner, set()):
                    reviews.append(rec)
            # 运行时直调候选（L3/L4 中出现 openclaw/gateway 调用）
            if owner in ("L3", "L4") and RUNTIME_RE.search(raw):
                if not stripped.startswith("#"):
                    runtime_hits.append({"file": str(p.relative_to(WS)), "line": lineno,
                                         "owner": owner, "code": stripped[:160]})
    return {"file_counts": counts, "violations": violations,
            "reviews": reviews, "runtime_hits": runtime_hits,
            "exceptions": exceptions}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    args = ap.parse_args()
    r = scan()
    out = json.dumps(r, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(out, encoding="utf-8")
    print(f"扫描自建代码文件 {sum(r['file_counts'].values())} 个 {r['file_counts']}")
    print(f"硬违规 {len(r['violations'])} | ADR-041例外 {len(r['exceptions'])} | 待确认 {len(r['reviews'])} | 运行时直调候选 {len(r['runtime_hits'])}")
    if r['violations']:
        print("❌ 存在未登记的跨层硬违规（走 ADR+allowlist 或重构消除）")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
