#!/usr/bin/env python3
"""
Subagent 上下文保护辅助脚本

根据任务描述、预估步数和派发模式，计算建议的分段策略和每段 token 预算。
核心是把 AGENTS.md 中的 subagent 上下文保护规范固化为可调用脚本。

2026-12-04 修复（事故：Board Task fork session 单轮溢出）：
- 计入派发模式的「起步基线」——fork/embedded 继承父上下文，实测 71k~93k，
  旧版写死 base_prompt=8000 给出虚假安全结论；
- 固化「单轮 ≤15 tool call」硬上限作为分段依据；
- 基线逼近上限时建议改用 fresh/isolated 而非 fork。

用法:
    python3 subagent_ctx_guard.py <task_desc> <estimated_steps> \
        [--model <model_id>] [--mode fresh|isolated|fork|embedded] \
        [--baseline-tokens N] [--json]

示例:
    python3 subagent_ctx_guard.py "重构项目代码结构" 12
    python3 subagent_ctx_guard.py "批量处理 100 个文件" 40 --mode fork
"""

import json
import sys
import argparse
from pathlib import Path

# 默认模型 ctx window 配置（单位: tokens）
# 基于实测校准，保守取值（取标称值的 80% 作为有效上限）
DEFAULT_CTX_WINDOWS = {
    "coding-plan/doubao-seed-2-1-turbo": 200000,   # 标称 262144 → 80%
    "coding-plan/doubao-seed-2-0-lite-260215": 200000,
    "coding-plan/doubao-seed-code-preview-251028": 200000,
    "coding-plan/deepseek-v4-flash": 800000,       # 标称 1M → 80%
    "model-scheduling/auto": 200000,                # 保守按 doubao 算
}

# 每步预估 token 用量（经验值）
TOKENS_PER_STEP = {
    "exec_output": 2000,       # 每步 exec 输出预估
    "file_read": 5000,         # 每次文件读取预估（中等大小文件）
    "tool_call": 500,          # 工具调用开销
    "thinking": 1000,          # 思考/推理 token
    "base_prompt": 8000,       # fresh 会话基础 prompt（system + AGENTS.md 摘要）
}

OUTPUT_TOKEN_LIMIT = 2000  # 回传主会话的输出限制

# 单轮（一个 turn）内连续 tool call 的硬上限。
# 事故 2026-12-04：Board Task 用 fork/embedded session，单个 turn 内
# 连续 tool call 撑爆上下文；压缩只在轮间触发，轮内无插入点 → 直接中断。
MAX_TOOL_CALLS_PER_TURN = 15

# 不同派发模式的「起步基线 token」（任务开始前已有的上下文）。
# fork/embedded 继承父会话历史——2026-12-04 实测起步 71k~93k，取保守下限。
INHERITED_BASELINE_TOKENS = {
    "fresh": 8000,
    "isolated": 8000,
    "fork": 70000,
    "embedded": 70000,
}

# 有效上下文利用上限（标称 ctx 已在 get_ctx_window 打 8 折，再留输出/弹性）
USABLE_RATIO = 0.85


def load_openclaw_config():
    """尝试从 openclaw.json 读取模型配置"""
    cfg_path = Path.home() / ".openclaw" / "openclaw.json"
    if not cfg_path.exists():
        return {}
    try:
        with open(cfg_path) as f:
            cfg = json.load(f)
        return cfg
    except (json.JSONDecodeError, OSError):
        return {}


def get_ctx_window(model_id: str) -> int:
    """获取模型的有效 ctx window（保守值）"""
    if model_id in DEFAULT_CTX_WINDOWS:
        return DEFAULT_CTX_WINDOWS[model_id]

    cfg = load_openclaw_config()
    providers = cfg.get("models", {}).get("providers", {})
    for prov_id, prov_cfg in providers.items():
        for m in prov_cfg.get("models", []):
            if m.get("id") == model_id or f"{prov_id}/{m.get('id')}" == model_id:
                return int(m.get("contextWindow", 128000) * 0.8)

    return 100000


def calc_budget(
    task_desc: str,
    estimated_steps: int,
    model_id: str,
    mode: str = "fresh",
    baseline_tokens: int | None = None,
    max_tool_calls_per_turn: int = MAX_TOOL_CALLS_PER_TURN,
) -> dict:
    """计算 subagent 任务的分段策略和 token 预算。"""
    ctx_window = get_ctx_window(model_id)

    # 起步基线：派发模式决定继承多少父上下文（事故修复核心）。
    if baseline_tokens is not None:
        base_prompt = int(baseline_tokens)
    else:
        base_prompt = INHERITED_BASELINE_TOKENS.get(mode, 8000)

    step_cost = (TOKENS_PER_STEP["exec_output"]
                 + TOKENS_PER_STEP["tool_call"]
                 + TOKENS_PER_STEP["thinking"])

    usable_ceiling = int(ctx_window * USABLE_RATIO)
    per_turn_headroom = usable_ceiling - base_prompt - OUTPUT_TOKEN_LIMIT

    # 起步基线已逼近/超过可用上限：fork 无以为继，必须换 fresh/isolated。
    baseline_overflow = base_prompt >= usable_ceiling

    # 每个 turn 的步数 = min(硬上限 15, 预算能容纳的步数)
    if per_turn_headroom > 0:
        steps_by_budget = max(1, per_turn_headroom // step_cost)
    else:
        steps_by_budget = 1
    steps_per_seg = int(min(max_tool_calls_per_turn, steps_by_budget))

    estimated_total = base_prompt + step_cost * estimated_steps + OUTPUT_TOKEN_LIMIT
    needs_segmentation = estimated_steps > steps_per_seg or baseline_overflow
    segments = max(1, (estimated_steps + steps_per_seg - 1) // steps_per_seg)
    per_seg_budget = min(
        usable_ceiling,
        base_prompt + steps_per_seg * step_cost + OUTPUT_TOKEN_LIMIT,
    )
    safe_threshold = ctx_window // 2

    if estimated_steps <= 10:
        timeout = 600
    elif estimated_steps <= 30:
        timeout = 1800
    else:
        timeout = 3600

    recommendations = []
    recommendations.append(
        f"📊 派发模式 {mode}，起步基线 ~{base_prompt:,} token；"
        f"模型有效上限 {ctx_window:,}")
    if needs_segmentation:
        recommendations.append(
            f"⚠️ 需分段：建议 {segments} 段，每段 ≤{steps_per_seg} 步，"
            f"每段预算 ~{per_seg_budget:,} tokens")
    else:
        headroom_pct = (estimated_total / usable_ceiling * 100
                        if usable_ceiling else 0)
        recommendations.append(f"✅ 单段可容纳（占有效上限 {headroom_pct:.1f}%）")
    recommendations.append(f"⏱️ 建议 runTimeoutSeconds: {timeout}s")
    recommendations.append(
        f"📝 输出回传主会话不超过 {OUTPUT_TOKEN_LIMIT:,} tokens；详细结果写入文件")

    if estimated_steps > max_tool_calls_per_turn:
        recommendations.append(
            f"🚨 预估 {estimated_steps} 步 > 单轮硬上限 {max_tool_calls_per_turn} "
            "tool call，必须拆成串行小任务（每段落盘后下一段从磁盘接力）")
    if baseline_overflow:
        recommendations.append(
            f"🚨 起步基线 ~{base_prompt:,} 已逼近有效上限 {usable_ceiling:,}："
            f"禁止用 {mode} 模式，改用 context=isolated/fresh 的全新会话")
    elif mode in ("fork", "embedded") and base_prompt > safe_threshold:
        recommendations.append(
            f"⚠️ {mode} 模式继承基线 ~{base_prompt:,} 已超 50% 安全线，"
            "优先改用 isolated/fresh；必须 fork 时先压缩父会话")

    return {
        "model": model_id,
        "mode": mode,
        "ctx_window": ctx_window,
        "safe_threshold": safe_threshold,
        "baseline_tokens": base_prompt,
        "usable_ceiling": usable_ceiling,
        "per_turn_headroom": per_turn_headroom,
        "max_tool_calls_per_turn": max_tool_calls_per_turn,
        "baseline_overflow": baseline_overflow,
        "estimated_total_tokens": estimated_total,
        "needs_segmentation": needs_segmentation,
        "segments": segments,
        "per_segment_steps": steps_per_seg,
        "per_segment_budget": per_seg_budget,
        "output_limit": OUTPUT_TOKEN_LIMIT,
        "timeout_seconds": timeout,
        "recommendations": recommendations,
        "step_cost_breakdown": {
            "base_prompt": TOKENS_PER_STEP["base_prompt"],
            "per_step_exec_output": TOKENS_PER_STEP["exec_output"],
            "per_step_tool_call": TOKENS_PER_STEP["tool_call"],
            "per_step_thinking": TOKENS_PER_STEP["thinking"],
            "per_step_total": step_cost,
        },
    }


def format_report(result: dict, task_desc: str, estimated_steps: int) -> str:
    lines = []
    lines.append("=" * 60)
    lines.append("🔒 Subagent 上下文保护评估")
    lines.append("=" * 60)
    lines.append(f"任务描述: {task_desc}")
    lines.append(f"预估步数: {estimated_steps} 步")
    lines.append(f"使用模型: {result['model']}")
    lines.append(f"派发模式: {result['mode']}")
    lines.append(f"有效 ctx: {result['ctx_window']:,} tokens（标称值 80%）")
    lines.append(f"起步基线: {result['baseline_tokens']:,} tokens")
    lines.append(f"单轮硬上限: {result['max_tool_calls_per_turn']} tool call")
    lines.append("")
    lines.append("--- 预估分析 ---")
    lines.append(f"预估总 token: ~{result['estimated_total_tokens']:,}")
    lines.append(f"是否需要分段: {'⚠️ 是' if result['needs_segmentation'] else '✅ 否'}")
    lines.append("")
    lines.append("--- 分段策略 ---")
    if result['needs_segmentation']:
        lines.append(f"建议分段数: {result['segments']} 段")
        lines.append(f"每段步数: ≤{result['per_segment_steps']} 步")
        lines.append(f"每段预算: ~{result['per_segment_budget']:,} tokens")
    else:
        lines.append("单段执行即可")
    lines.append(f"建议超时: {result['timeout_seconds']}s")
    lines.append("")
    lines.append("--- 建议清单 ---")
    for i, rec in enumerate(result['recommendations'], 1):
        lines.append(f"  {i}. {rec}")
    lines.append("")
    lines.append("=" * 60)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Subagent 上下文保护评估 — 计算分段策略和 token 预算",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    parser.add_argument("task_desc", help="任务描述")
    parser.add_argument("estimated_steps", type=int, help="预估步数")
    parser.add_argument("--model", default="coding-plan/doubao-seed-2-1-turbo",
                        help="模型 ID")
    parser.add_argument("--mode", choices=list(INHERITED_BASELINE_TOKENS),
                        default="fresh",
                        help="派发模式：fresh/isolated 基线小，fork/embedded 继承父上下文")
    parser.add_argument("--baseline-tokens", type=int, default=None,
                        help="显式指定起步基线 token（覆盖 --mode 默认值）")
    parser.add_argument("--max-tool-calls-per-turn", type=int,
                        default=MAX_TOOL_CALLS_PER_TURN,
                        help=f"单轮 tool call 硬上限（默认 {MAX_TOOL_CALLS_PER_TURN}）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")

    args = parser.parse_args()

    result = calc_budget(
        args.task_desc, args.estimated_steps, args.model,
        mode=args.mode, baseline_tokens=args.baseline_tokens,
        max_tool_calls_per_turn=args.max_tool_calls_per_turn,
    )

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(format_report(result, args.task_desc, args.estimated_steps))

    # 需要分段（或基线溢出）返回 1，否则 0
    sys.exit(1 if result['needs_segmentation'] else 0)


if __name__ == "__main__":
    main()
