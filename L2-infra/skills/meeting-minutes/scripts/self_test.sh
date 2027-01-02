#!/bin/bash
# meeting-minutes 技能自测（隔离测试规范：set -euo pipefail + mktemp + 绝对路径 + git 基线）
# 边界：纯本地校验逻辑（UTF-8/引用匹配/待办/必填模块），不连任何外部服务。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
SKILL_DIR="${REPO_ROOT}/L2-infra/skills/meeting-minutes"
SCRIPT="${SKILL_DIR}/scripts/verify_minutes.py"
TESTDIR=$(mktemp -d /tmp/meeting-minutes-selftest.XXXXXX) || exit 1
trap 'rm -rf "$TESTDIR"' EXIT
echo "TESTDIR=${TESTDIR}"

# 基线自检：确认在仓库根（隔离测试防误触红线）
[ -f "${REPO_ROOT}/.git/HEAD" ] || { echo "FAIL: 仓库根判定错误" >&2; exit 1; }

# 1) 合格纪要：五模块齐全 + 待办列表
GOOD="${TESTDIR}/good.md"
cat > "$GOOD" <<'EOF'
## 背景
测试背景。
## 根因
测试根因。
## 方案
测试方案。
## 待办
- 任务：补文档；负责人：Rex；截止：2027-01-10；状态：进行中
## 结论
测试结论。
EOF
if python3 "$SCRIPT" --file "$GOOD" >/dev/null 2>&1; then
  echo "OK: 合格纪要退出码 0"
else
  echo "FAIL: 合格纪要被误判" >&2; exit 1
fi

# 2) 缺模块 + 空待办 → 必须非 0
BAD="${TESTDIR}/bad.md"
printf '## 背景\n只有背景。\n' > "$BAD"
if python3 "$SCRIPT" --file "$BAD" >/dev/null 2>&1; then
  echo "FAIL: 缺模块纪要未被拦截" >&2; exit 1
else
  echo "OK: 不合格纪要退出码非 0"
fi

# 3) 废弃术语检测
if python3 "$SCRIPT" --file "$GOOD" --deprecated "测试背景" >/dev/null 2>&1; then
  echo "FAIL: 废弃术语未被检测" >&2; exit 1
else
  echo "OK: 废弃术语正确拦截"
fi

# 4) 引用匹配：引用必须能在转写中找到
TR="${TESTDIR}/transcript.txt"
printf '发言人说了这样一句完整的话用于匹配测试。\n' > "$TR"
Q="${TESTDIR}/quote.md"
cat > "$Q" <<'EOF'
## 背景
> 这样一句完整的话用于匹配
## 根因
x
## 方案
x
## 待办
- a
## 结论
x
EOF
if python3 "$SCRIPT" --file "$Q" --transcript "$TR" >/dev/null 2>&1; then
  echo "OK: 合法引用匹配通过"
else
  echo "FAIL: 合法引用未匹配（模糊归一失效？）" >&2; exit 1
fi

# 5) 文件不存在 → 非 0
if python3 "$SCRIPT" --file "${TESTDIR}/nope.md" >/dev/null 2>&1; then
  echo "FAIL: 不存在文件未报错" >&2; exit 1
else
  echo "OK: 缺失文件退出码非 0"
fi

echo "=== meeting-minutes 自测通过 ==="
