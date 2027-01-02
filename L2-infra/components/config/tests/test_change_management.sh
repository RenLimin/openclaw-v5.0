#!/usr/bin/env bash
# 变更管理门禁的隔离自测（防误触铁律：set -euo pipefail + mktemp -d + 绝对路径）
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../" && pwd)"

TESTDIR=$(mktemp -d /tmp/cm-test.XXXXXX)
trap 'rm -rf "$TESTDIR"' EXIT
cd "$TESTDIR" || exit 1
[ "$(pwd)" = "$TESTDIR" ] || { echo "❌ cwd 断言失败"; exit 1; }

SCRIPT="${REPO_ROOT}/L2-infra/components/config/change_management_check.py"
fail=0

# --- 用例 1：改 registry 不同步 inventory → 应拦 ---
printf '%s\n' "L2-infra/components/config/capability-registry/registry.yaml" > "$TESTDIR/p1.txt"
out1=$(python3 "$SCRIPT" --paths-file "$TESTDIR/p1.txt" 2>&1 || true)
if echo "$out1" | grep -q "四同步"; then
    echo "✅ 用例1：registry 不同步 inventory → 拦"
else
    echo "❌ 用例1 未拦：$out1"; fail=1
fi

# --- 用例 2：registry + inventory 同批 → 应通过 ---
printf '%s\n' "L2-infra/components/config/capability-registry/registry.yaml" \
             "docs/architecture/01-asset-inventory.md" > "$TESTDIR/p2.txt"
out2=$(python3 "$SCRIPT" --paths-file "$TESTDIR/p2.txt" 2>&1 || true)
if echo "$out2" | grep -q "通过"; then
    echo "✅ 用例2：registry+inventory 同批 → 通过"
else
    echo "❌ 用例2 误拦：$out2"; fail=1
fi

# --- 用例 3：普通文件（不在共享/版本范围）→ 应通过 ---
printf '%s\n' "tmp/random-note.md" > "$TESTDIR/p3.txt"
out3=$(python3 "$SCRIPT" --paths-file "$TESTDIR/p3.txt" 2>&1 || true)
if echo "$out3" | grep -q "通过"; then
    echo "✅ 用例3：普通文件 → 通过"
else
    echo "❌ 用例3 误拦：$out3"; fail=1
fi

echo
if [ "$fail" -eq 0 ]; then
    echo "🎉 全部用例通过"
    exit 0
else
    echo "💥 有失败用例"
    exit 1
fi
