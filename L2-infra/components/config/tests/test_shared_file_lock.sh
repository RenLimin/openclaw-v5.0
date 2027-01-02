#!/usr/bin/env bash
# 共享文件锁 v1.1 隔离自测（token 凭证模型，无会话 env 注入）
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../" && pwd)"

TESTDIR=$(mktemp -d /tmp/lock-test.XXXXXX)
trap 'rm -rf "$TESTDIR"' EXIT
cd "$TESTDIR" || exit 1
[ "$(pwd)" = "$TESTDIR" ] || { echo "❌ cwd 断言失败"; exit 1; }

SCRIPT="${REPO_ROOT}/L2-infra/components/config/shared_file_lock.py"
LOCKDIR="${REPO_ROOT}/state/locks"
TARGET="AGENTS.md"
fail=0

cleanup() {
    rm -f "$LOCKDIR"/* 2>/dev/null || true
}
trap 'rm -rf "$TESTDIR"; cleanup' EXIT
cleanup

# 关键：不注入 OPENCLAW_SESSION_KEY/SESSION_KEY，模拟真实 exec 环境
unset OPENCLAW_SESSION_KEY SESSION_KEY 2>/dev/null || true

echo "--- 1. acquire → holderLabel=unknown-session:<pid>（真实环境行为） ---"
out=$(python3 "$SCRIPT" acquire "$TARGET" 2>&1)
if echo "$out" | grep -q "holderLabel=unknown-session:"; then
    echo "✅ holderLabel 正确识别无会话环境"
else
    echo "❌ holderLabel 不对: $out"
    fail=1
fi
if echo "$out" | grep -q "lockToken="; then
    echo "✅ 返回了 lockToken"
else
    echo "❌ 没返回 lockToken"
    fail=1
fi

echo "--- 2. 便利 token 文件自动生成 ---"
TOKENFILE="$LOCKDIR/AGENTS.md.token"
if [ -f "$TOKENFILE" ] && [ -s "$TOKENFILE" ]; then
    echo "✅ token 文件存在且非空"
    TOKEN=$(cat "$TOKENFILE")
else
    echo "❌ token 文件缺失"
    fail=1
    TOKEN=""
fi

echo "--- 3. 无 token 的 release 应拦（模拟另一个会话拿不到 token） ---"
# 先移走 token 便利文件，模拟"另一个会话"
mv "$TOKENFILE" "$TESTDIR/my.token"
out_nok=$(python3 "$SCRIPT" release "$TARGET" 2>&1 || true)
if echo "$out_nok" | grep -q "token 不匹配"; then
    echo "✅ 无 token 无法释放（正确拦截）"
else
    echo "❌ 无 token 居然释放了: $out_nok"
    fail=1
fi

echo "--- 4. 带错 token 的 refresh 应拦 ---"
out_bad=$(python3 "$SCRIPT" refresh "$TARGET" --token "deadbeefdeadbeef" 2>&1 || true)
if echo "$out_bad" | grep -q "token 不匹配"; then
    echo "✅ 错 token 无法续期（正确拦截）"
else
    echo "❌ 错 token 居然续期了: $out_bad"
    fail=1
fi

echo "--- 5. 带对 token 的 release 成功 ---"
mv "$TESTDIR/my.token" "$TOKENFILE"
out_ok=$(python3 "$SCRIPT" release "$TARGET" 2>&1)
if echo "$out_ok" | grep -q "已释放"; then
    echo "✅ 有 token 能释放"
    [ ! -f "$TOKENFILE" ] && echo "✅ token 文件同步清理" || { echo "❌ token 文件残留"; fail=1; }
else
    echo "❌ 有 token 释放失败: $out_ok"
    fail=1
fi

echo "--- 6. check 只验存在+TTL+CAS，不验 token（门禁不关心持有者） ---"
python3 "$SCRIPT" acquire "$TARGET" >/dev/null
# 改 baseBlob 伪造 CAS 漂移
LOCKFILE="$LOCKDIR/AGENTS.md.lock"
python3 - "$LOCKFILE" <<'PYEOF'
import sys, yaml
p = sys.argv[1]
d = yaml.safe_load(open(p))
d["baseBlob"] = "deadbeef"
yaml.safe_dump(d, open(p, "w"), sort_keys=False)
PYEOF
out_cas=$(python3 "$SCRIPT" check "$TARGET" 2>&1 || true)
if echo "$out_cas" | grep -q "CAS 失败"; then
    echo "✅ check 正确拦截 CAS 漂移（不验 token）"
else
    echo "❌ CAS 漂移没拦住: $out_cas"
    fail=1
fi
# 复原 baseBlob
python3 - "$LOCKFILE" "$REPO_ROOT" <<'PYEOF'
import sys, yaml, subprocess
p = sys.argv[1]
repo_root = sys.argv[2]
d = yaml.safe_load(open(p))
r = subprocess.run(["git", "rev-parse", "HEAD:AGENTS.md"], capture_output=True, text=True,
                   cwd=repo_root)
d["baseBlob"] = r.stdout.strip()
yaml.safe_dump(d, open(p, "w"), sort_keys=False)
PYEOF
python3 "$SCRIPT" release "$TARGET" >/dev/null

echo "--- 7. status 只读查看 ---"
python3 "$SCRIPT" acquire "$TARGET" >/dev/null
out_st=$(python3 "$SCRIPT" status "$TARGET" 2>&1)
if echo "$out_st" | grep -q "锁有效"; then
    echo "✅ status 显示锁有效"
else
    echo "❌ status 不对: $out_st"
    fail=1
fi
python3 "$SCRIPT" release "$TARGET" >/dev/null
out_st2=$(python3 "$SCRIPT" status "$TARGET" 2>&1)
if echo "$out_st2" | grep -q "无锁"; then
    echo "✅ status 显示无锁"
else
    echo "❌ status 不对: $out_st2"
    fail=1
fi

echo "--- 8. 非共享文件 acquire 放行 ---"
if python3 "$SCRIPT" acquire "tmp/random.md" 2>&1 | grep -q "无需锁"; then
    echo "✅ 非共享文件放行"
else
    echo "❌ 非共享文件误拦"
    fail=1
fi

cleanup
echo
if [ "$fail" -eq 0 ]; then
    echo "🎉 全部 8 组用例通过"
    exit 0
else
    echo "💥 有失败用例"
    exit 1
fi
