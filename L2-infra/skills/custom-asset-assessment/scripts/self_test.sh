#!/usr/bin/env bash
# custom-asset-assessment 技能自检（只读、无副作用、非递归）
# 注意：不要在本探针里调用 capability_registry.py --validate —— 该命令会遍历所有
# 资产的 health 探针，包括本文件自身，形成递归。此处只做轻量离线校验：
#   1) SOP 文档存在、含关键结构锚点
#   2) 固定模板存在（assets/report-template-v1.0.md，7 节结构 + 图谱 + 回填）
#   3) registry.yaml 存在本技能条目，含 health、lifecycle 显式声明、release_gate 契约
#   4) 归档范围规则成文（仅 final 定稿；临时/中间产物不入档）
#   5) 资产关系图谱 mermaid 逐版继承 + 相邻版本节点数偏差 ≤30%（机器兜底，杜绝靠记性）
#   6) FDE 两阶段门禁（R5）：registry lifecycle 与 DESIGN 状态一致（未 sign-off 不得 stable）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"  # scripts→技能→skills→L2-infra→根
cd "$ROOT"

SKILL="L2-infra/skills/custom-asset-assessment/SKILL.md"
TEMPLATE="L2-infra/skills/custom-asset-assessment/assets/report-template-v1.0.md"
REGISTRY="L2-infra/components/config/capability-registry/registry.yaml"
RELEASE_GATE="L2-infra/skills/custom-asset-assessment/release-gate.yaml"
ARCHIVE_DIR="reports/system-inventory/archive"

fail=0

# ── 1) SOP 结构 ──
if [ -s "$SKILL" ] && grep -q '步骤 2 · 三源取证' "$SKILL" && grep -q '判定纪律' "$SKILL"; then
  echo "[PASS] SOP 文档就位且结构完整: $SKILL ($(wc -l < "$SKILL") 行)"
else
  echo "[FAIL] SOP 文档缺失或结构不完整: $SKILL"
  fail=1
fi

# ── 2) 固定模板（新路径 assets/report-template-v1.0.md）──
if [ -s "$TEMPLATE" ] && grep -q '执行结果回填' "$TEMPLATE" && grep -q '资产关系图谱' "$TEMPLATE"; then
  echo "[PASS] 固定报告模板就位: $TEMPLATE"
else
  echo "[FAIL] 报告模板缺失或缺固定章节（图谱/回填 )"
  fail=1
fi

# ── 3) registry 条目 + health + lifecycle + release_gate ──
if grep -q 'id: skill-custom-asset-assessment' "$REGISTRY" && \
   awk '/id: skill-custom-asset-assessment/{f=1} f&&/^    health:/{print;exit}' "$REGISTRY" | grep -q 'health:'; then
  echo "[PASS] registry 条目存在且已声明 health 探针"
else
  echo "[FAIL] registry 条目缺失或未声明 health"
  fail=1
fi

# FDE 两阶段门禁（R5）：stage-2 owner sign-off 后 lifecycle=stable 且 release-gate 必须留 sign-off 指纹。
if grep -A30 'id: skill-custom-asset-assessment' "$REGISTRY" | grep -q 'lifecycle: stable' \
   && grep -q 'stable_signoff' "$RELEASE_GATE"; then
  echo "[PASS] registry lifecycle=stable 且 release-gate 留 owner stage-2 sign-off（R5 两阶段已闭环）"
else
  echo "[FAIL] lifecycle 非 stable 或 release-gate 缺 stable_signoff 指纹（未 sign-off 不得 stable，fail-closed）"
  fail=1
fi

if [ -s "$RELEASE_GATE" ] && grep -q 'fail_closed' "$RELEASE_GATE"; then
  echo "[PASS] release-gate 契约就位且 fail-closed: $RELEASE_GATE"
else
  echo "[FAIL] release-gate 契约缺失或未声明 fail_closed"
  fail=1
fi

# ── 4) 归档范围规则成文（R2/R6）──
if grep -qE '正式定稿|final|临时' "$SKILL" && grep -qE 'archive/' "$SKILL"; then
  echo "[PASS] 归档范围规则成文（仅正式 final，排除临时/测试/生成物 )"
else
  echo "[FAIL] 归档范围规则缺失（应写明仅收 final 定稿、排除临时产物 )"
  fail=1
fi

# ── 5) 图谱逐版继承 + 相邻版本节点偏差 ≤30% 机器校验 ──
# 图谱节点 = mermaid graph 块内形如 `L0[` / `L1 -->` 的节点标识；统计**唯一节点数**。
# 相邻版本比较：archive/ 下最近一份 -final 报告 与 最新 NN 报告 的 3.3 图谱节点数。
count_nodes() {  # $1 = 文件；提取 mermaid 块内所有节点标识（[ 前的 token），去重计数
  awk '/```mermaid/{f=1;next} /```/{f=0} f && /graph TD|graph LR/{g=1} g' "$1" \
    | grep -oE '[A-Za-z0-9_-]+\[' \
    | sed 's/\[$//' \
    | sort -u \
    | wc -l | tr -d ' '
}
has_mermaid() {
  grep -qE '```mermaid' "$1" && grep -q 'graph TD\|graph LR' "$1"
}

latest_report=""
latest_final=""
for f in reports/system-inventory/[0-9][0-9]-*.md; do
  [ -f "$f" ] && latest_report="$f"
done
for f in "$ARCHIVE_DIR"/ASSESSMENT-v*-final.md; do
  [ -f "$f" ] && latest_final="$f"
done

if [ -n "$latest_report" ] && has_mermaid "$latest_report"; then
  cur_nodes=$(count_nodes "$latest_report")
  echo "[PASS] 最新报告 $latest_report 含 mermaid 图谱（唯一节点数 $cur_nodes )"
  if [ -n "$latest_final" ] && has_mermaid "$latest_final"; then
    prev_nodes=$(count_nodes "$latest_final")
    # 偏差 = |cur-prev| / max(prev,1)，超 30% 判定异常（报告 11/12 丢图事故兜底）
    awk -v c="$cur_nodes" -v p="$prev_nodes" 'BEGIN{
      if (p<=0) { print "❌ 上版 final 图谱节点数为 0（疑似丢图 )"; exit 1 }
      dev = (c>p) ? (c-p)/p : (p-c)/p
      if (dev > 0.30) { printf "❌ 图谱节点数偏差 %.0f%% > 30%%（c=%d p=%d），疑似结构漂移\n", dev*100, c, p; exit 1 }
      printf "✅ 图谱节点数偏差 %.0f%% ≤ 30%%（c=%d p=%d）\n", dev*100, c, p
    }' || fail=1
  else
    echo "  （尚无 archive/-final 基线，跳过相邻版本偏差校验 )"
  fi
else
  echo "[WARN]  未找到含 mermaid 的最新报告（首次运行或报告缺失），跳过图谱校验"
fi

if [ "$fail" -eq 0 ]; then
  echo "=== custom-asset-assessment 自测通过 ==="
else
  echo "=== custom-asset-assessment 自测失败 ==="
fi
exit "$fail"
