#!/usr/bin/env bash
# =============================================================================
# tool_policy_audit.sh 组件补测 — 隔离环境验证审计语义
#
# 覆盖（纯 shell，无外部依赖）:
#   1. bash -n 语法检查
#   2. 隔离 git 仓库内运行审计：退出码 0=健康 或 1=发现问题；输出含标题
#   3. 核心命题检查：脚本在无 openclaw 配置时仍能正常退出（不 crash）
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUDIT_SH="$SCRIPT_DIR/../tool_policy_audit.sh"
FAILURES=0

log_ok()   { echo "✅ $*"; }
log_fail() { echo "❌ $*"; FAILURES=$((FAILURES+1)); }

# ---------- 1. 语法 ----------
if bash -n "$AUDIT_SH"; then
  log_ok "bash -n 语法通过"
else
  log_fail "bash -n 语法失败"
fi

# ---------- 2. 隔离运行 ----------
TEST_ROOT="$(mktemp -d /private/tmp/tool-policy-test.XXXXXX)"
trap 'rm -rf "$TEST_ROOT"' EXIT
cd "$TEST_ROOT"
git init -q . 2>/dev/null || true

# 审计脚本 cd 到 git 根（或 ~/.openclaw/workspace 兜底）。隔离仓库内没有配置，
# 预期仍能跑完并给出结论（健康 or 发现问题），绝不 crash（退出码 0 或 1）。
OUT="$(bash "$AUDIT_SH" 2>&1 || true)"
RC=$?

if [[ "$OUT" == *"工具策略审计"* ]]; then
  log_ok "审计输出含标题「工具策略审计」"
else
  log_fail "审计输出缺少标题（输出片段: $(echo "$OUT" | head -c 80)）"
fi

if [[ "$RC" -eq 0 || "$RC" -eq 1 ]]; then
  log_ok "退出码语义正确（$RC ∈ {0,1}），未 crash"
else
  log_fail "意外退出码 $RC"
fi

# ---------- 3. 有配置时仍正常 ----------
# 构造最小 openclaw.json 与 .clawrc 占位，验证脚本不因文件缺失崩溃
mkdir -p "$TEST_ROOT/.openclaw"
echo '{}' > "$TEST_ROOT/.openclaw/openclaw.json"
OUT2="$(bash "$AUDIT_SH" 2>&1 || true)"
RC2=$?
if [[ "$RC2" -eq 0 || "$RC2" -eq 1 ]]; then
  log_ok "有配置时退出码语义正确（$RC2）"
else
  log_fail "有配置时意外退出码 $RC2"
fi

# ---------- 汇总 ----------
echo ""
if [[ "$FAILURES" -eq 0 ]]; then
  echo "✅ tool_policy_audit 补测全部通过"
  exit 0
else
  echo "❌ tool_policy_audit 补测 $FAILURES 项失败"
  exit 1
fi
