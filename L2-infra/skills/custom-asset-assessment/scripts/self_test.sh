#!/usr/bin/env bash
# custom-asset-assessment 技能自检（只读、无副作用、非递归）
# 注意：不要在本探针里调用 capability_registry.py --validate —— 该命令会遍历所有
# 资产的 health 探针，包括本文件自身，形成递归。此处只做轻量离线校验：
#   1) SOP 文档存在、含关键结构锚点
#   2) registry.yaml 中存在本技能条目且含 health 字段
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"  # scripts→技能→skills→L2-infra→根
cd "$ROOT"

SKILL="L2-infra/skills/custom-asset-assessment/SKILL.md"
TEMPLATE="L2-infra/skills/custom-asset-assessment/REPORT-TEMPLATE.md"
REGISTRY="L2-infra/components/config/capability-registry/registry.yaml"

fail=0

if [ -s "$SKILL" ] && grep -q '步骤 2 · 三源取证' "$SKILL" && grep -q '判定纪律' "$SKILL"; then
  echo "✅ SOP 文档就位且结构完整: $SKILL ($(wc -l < "$SKILL") 行)"
else
  echo "❌ SOP 文档缺失或结构不完整: $SKILL"
  fail=1
fi

if [ -s "$TEMPLATE" ] && grep -q '执行结果回填' "$TEMPLATE" && grep -q '资产关系图谱' "$TEMPLATE"; then
  echo "✅ 固定报告模板就位: $TEMPLATE"
else
  echo "❌ 报告模板缺失或缺固定章节（图谱/回填）"
  fail=1
fi

if grep -q 'id: skill-custom-asset-assessment' "$REGISTRY" && \
   awk '/id: skill-custom-asset-assessment/{f=1} f&&/^    health:/{print;exit}' "$REGISTRY" | grep -q 'health:'; then
  echo "✅ registry 条目存在且已声明 health 探针"
else
  echo "❌ registry 条目缺失或未声明 health"
  fail=1
fi

if [ "$fail" -eq 0 ]; then
  echo "=== custom-asset-assessment 自测通过 ==="
else
  echo "=== custom-asset-assessment 自测失败 ==="
fi
exit "$fail"
