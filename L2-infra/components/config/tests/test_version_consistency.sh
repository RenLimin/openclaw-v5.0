#!/usr/bin/env bash
# 版本三源一致检查的隔离自测（防误触铁律：set -euo pipefail + mktemp -d + 绝对路径）
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../" && pwd)"

TESTDIR=$(mktemp -d /tmp/vc-test.XXXXXX)
trap 'rm -rf "$TESTDIR"' EXIT
cd "$TESTDIR" || exit 1
[ "$(pwd)" = "$TESTDIR" ] || { echo "❌ cwd 断言失败"; exit 1; }

SCRIPT="${REPO_ROOT}/L2-infra/components/config/version_consistency_check.py"
REPO="${REPO_ROOT}"

fail=0

# --- 用例 1：文档头与文件名 MAJOR.MINOR 不一致 → 应拦（exit 1 + ❌ 输出） ---
mkdir -p "$TESTDIR/case1"
printf '# T\n> 版本：v2.0.0\n' > "$TESTDIR/case1/DESIGN-x-v1.0.md"
printf '%s\n' "$TESTDIR/case1/DESIGN-x-v1.0.md" > "$TESTDIR/case1/paths.txt"
out1=$(python3 "$SCRIPT" --paths-file "$TESTDIR/case1/paths.txt" 2>&1 || true)
if echo "$out1" | grep -q "❌" && ! echo "$out1" | grep -q "通过"; then
    echo "✅ 用例1：文档头 v2.0.0 vs 文件名 v1.0 → 正确阻断"
else
    echo "❌ 用例1：未阻断！输出：$out1"; fail=1
fi

# --- 用例 2：一致场景 → 应通过 ---
mkdir -p "$TESTDIR/case2"
printf '# T\n> 版本：v1.0.0\n' > "$TESTDIR/case2/DESIGN-x-v1.0.md"
printf '%s\n' "$TESTDIR/case2/DESIGN-x-v1.0.md" > "$TESTDIR/case2/paths.txt"
out2=$(python3 "$SCRIPT" --paths-file "$TESTDIR/case2/paths.txt" 2>&1 || true)
if echo "$out2" | grep -q "通过"; then
    echo "✅ 用例2：文档头 v1.0.0 vs 文件名 v1.0 → 通过"
else
    echo "❌ 用例2：误拦！输出：$out2"; fail=1
fi

# --- 用例 3：PATCH 一致不进文件名（文档头 v1.0.1 + 文件名 v1.0）→ 应通过 ---
mkdir -p "$TESTDIR/case3"
printf '# T\n> 版本：v1.0.1\n' > "$TESTDIR/case3/DESIGN-x-v1.0.md"
printf '%s\n' "$TESTDIR/case3/DESIGN-x-v1.0.md" > "$TESTDIR/case3/paths.txt"
out3=$(python3 "$SCRIPT" --paths-file "$TESTDIR/case3/paths.txt" 2>&1 || true)
if echo "$out3" | grep -q "通过"; then
    echo "✅ 用例3：PATCH v1.0.1 + 文件名 v1.0 → 通过（PATCH 不进文件名）"
else
    echo "❌ 用例3：误拦 PATCH！输出：$out3"; fail=1
fi

echo
if [ "$fail" -eq 0 ]; then
    echo "🎉 全部用例通过"
    exit 0
else
    echo "💥 有失败用例"
    exit 1
fi
