#!/usr/bin/env bash
# 共享文件锁机制的隔离自测（防误触铁律：set -euo pipefail + mktemp -d + 绝对路径）
set -euo pipefail

TESTDIR=$(mktemp -d /tmp/lock-test.XXXXXX)
trap 'rm -rf "$TESTDIR"' EXIT
cd "$TESTDIR" || exit 1
[ "$(pwd)" = "$TESTDIR" ] || { echo "❌ cwd 断言失败"; exit 1; }

SCRIPT="/Users/bangcle/.openclaw/workspace/L2-infra/components/config/shared_file_lock.py"
LOCKFILE="/Users/bangcle/.openclaw/workspace/state/locks/USER.md.lock"
fail=0

# 清理残留（真实仓库锁目录，测试前后必须干净）
rm -f "$LOCKFILE" 2>/dev/null || true

export OPENCLAW_SESSION_KEY="test-session"

echo "--- 冒烟：acquire → check → release ---"
if python3 "$SCRIPT" acquire USER.md | grep -q "已取锁"; then echo "✅ acquire"; else echo "❌ acquire 失败"; fail=1; fi
if python3 "$SCRIPT" check USER.md | grep -q "锁有效"; then echo "✅ check 通过"; else echo "❌ check 失败"; fail=1; fi
if python3 "$SCRIPT" release USER.md | grep -q "已释放"; then echo "✅ release"; else echo "❌ release 失败"; fail=1; fi

echo "--- CAS 漂移模拟：取锁后基线被推进 → check 应拦 ---"
python3 "$SCRIPT" acquire USER.md >/dev/null
python3 - "$LOCKFILE" <<'PYEOF'
import sys, yaml
p = sys.argv[1]
d = yaml.safe_load(open(p))
d["baseBlob"] = "deadbeef"  # 伪造基线（模拟他线推进 HEAD）
yaml.safe_dump(d, open(p, "w"), sort_keys=False)
PYEOF
out_cas=$(python3 "$SCRIPT" check USER.md 2>&1 || true)
if echo "$out_cas" | grep -q "CAS 失败"; then echo "✅ CAS 漂移拦截"; else echo "❌ CAS 漂移未拦: $out_cas"; fail=1; fi
rm -f "$LOCKFILE" || true

echo "--- 无锁提交 → check 应拦 ---"
out_nolock=$(python3 "$SCRIPT" check USER.md 2>&1 || true)
if echo "$out_nolock" | grep -q "无锁"; then echo "✅ 无锁拦截"; else echo "❌ 无锁未拦: $out_nolock"; fail=1; fi

echo "--- 非共享文件 → acquire 放行 ---"
if python3 "$SCRIPT" acquire tmp/random-file.md | grep -q "无需锁"; then echo "✅ 非共享文件放行"; else echo "❌ 非共享文件误拦"; fail=1; fi

# 收尾：确保无残留
rm -f "$LOCKFILE" 2>/dev/null || true

echo
if [ "$fail" -eq 0 ]; then
    echo "🎉 全部用例通过"
    exit 0
else
    echo "💥 有失败用例"
    exit 1
fi
