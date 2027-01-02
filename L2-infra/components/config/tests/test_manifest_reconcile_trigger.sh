#!/usr/bin/env bash
# pre-commit step13（manifest 三向对账）触发判定的隔离自测。
# 目的：验证「相关 staged 路径触发 / 不相关路径跳过」的路径正则，
#       且正则直接从 git-hooks/pre-commit 源提取（源改了测试自动跟随，防漂移）。
# 防误触铁律：set -euo pipefail + mktemp -d + cd 断言 + 绝对路径写操作。
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../" && pwd)"

TESTDIR=$(mktemp -d /tmp/step13-test.XXXXXX)
trap 'rm -rf "$TESTDIR"' EXIT
cd "$TESTDIR" || exit 1
[ "$(pwd)" = "$TESTDIR" ] || { echo "❌ cwd 断言失败"; exit 1; }

REPO="${REPO_ROOT}"
HOOK="$REPO/L2-infra/components/config/git-hooks/pre-commit"
fail=0

[ -f "$HOOK" ] || { echo "❌ 未找到 hook 源: $HOOK"; exit 1; }

# 从源 step13 标记起，取第一个 grep -qE "..." 的判定正则（防漂移：源改测试跟随）
PATTERN=$(awk '/# --- 13\. manifest 三向对账/{f=1} f&&/grep -qE/{print; exit}' "$HOOK" \
          | grep -oE 'grep -qE "[^"]+"' | head -1 | sed -E 's/grep -qE "(.*)"/\1/')
[ -n "$PATTERN" ] || { echo "❌ 未能从 hook 提取 step13 路径正则"; exit 1; }
echo "ℹ 提取到正则: $PATTERN"

# 路径清单写入绝对路径文件（禁裸相对写）
printf '%s\n' \
  "L2-infra/components/x/y.py" \
  "L3-business/components/web-common/x.py" \
  "L4-proprietary/components/delivery-center/src/x.py" \
  "docs/architecture/v8/system-manifest.yaml" \
  "L2-infra/components/config/capability-registry/registry.yaml" \
  > "$TESTDIR/related.txt"

printf '%s\n' \
  "README.md" \
  "docs/architecture/v8/00-system-architecture-v8.md" \
  "docs/architecture/v8/09-evolution-roadmap.md" \
  "tasks/in-progress/task-20270101-001/research/w7_layer_audit.py" \
  "memory/2027-01-02.md" \
  "AGENTS.md" \
  > "$TESTDIR/unrelated.txt"

# 相关路径：每条都应命中
while IFS= read -r p; do
  if printf '%s\n' "$p" | grep -qE "$PATTERN"; then
    echo "✅ 相关路径触发: $p"
  else
    echo "❌ 相关路径未触发（漏判）: $p"; fail=1
  fi
done < "$TESTDIR/related.txt"

# 不相关路径：每条都应跳过（不命中）
while IFS= read -r p; do
  if printf '%s\n' "$p" | grep -qE "$PATTERN"; then
    echo "❌ 不相关路径误触发: $p"; fail=1
  else
    echo "✅ 不相关路径跳过: $p"
  fi
done < "$TESTDIR/unrelated.txt"

if [ "$fail" -ne 0 ]; then
  echo "❌ step13 触发判定测试失败"
  exit 1
fi
echo "✅ step13 触发判定测试通过（5 相关触发 / 6 不相关跳过）"
