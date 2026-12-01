#!/bin/bash
# scheduled_promote.sh — memory-promotion-gate 的 launchd 定时入口
#
# 作用：每日在 L1 dreaming（03:00 产候选）之后，把跨日复现、低风险的记忆候选
#       幂等蒸馏进 MEMORY.md；高风险只落 pending-review，不自动写。
#
# 设计约束（吸取 2026-11-19/25 launchd 事故）：
#   - 全部绝对路径，不依赖 launchd 裸 PATH（plist 另显式声明 PATH 双保险）；
#   - promote.py --apply 自带 fail-closed：无任何 recalls 信号时退出码 2、绝不写盘；
#   - 退出码语义归一化：0=已晋升或幂等无新增，2=安全空转（无召回信号，by design）；
#     这两种都不是故障，包装后返回 0，避免 launchctl last_exit 每天误红；
#     其余非零（真异常）原样透出，交 error-scan 报警。
#
# 日志：append 到组件 logs/scheduled.log，供 observability/error-scan 巡检，不静默。
set -u

WORKSPACE="/Users/bangcle/.openclaw/workspace"
COMPONENT_DIR="$WORKSPACE/L2-infra/components/memory-promotion-gate"
PYTHON="/opt/homebrew/bin/python3"
PROMOTE="$COMPONENT_DIR/scripts/promote.py"
LOG_DIR="$COMPONENT_DIR/logs"
LOG="$LOG_DIR/scheduled.log"

mkdir -p "$LOG_DIR"
ts() { date '+%Y-%m-%d %H:%M:%S %z'; }

{
  echo "===== $(ts) scheduled memory-promotion start ====="
  "$PYTHON" "$PROMOTE" --apply
  rc=$?
  echo "promote_exit_code=$rc at $(ts)"
  echo "===== end ====="
} >> "$LOG" 2>&1

case "${rc:-1}" in
  0|2) exit 0 ;;   # 0 正常 / 2 fail-closed 安全空转
  *)   exit "$rc" ;;
esac
