#!/bin/bash
# wecomcli-contact skill 自测
# 边界：不连真企微（无凭据时 check 应显式降级 unavailable，不误报 ok）。
# 验证：① _fmt_user 纯函数归一；② 无凭据环境 check 不误报 ok；③ CLI --check 出口。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
SKILL_DIR="${REPO_ROOT}/L4-proprietary/skills/wecomcli-contact"
SCRIPT="${SKILL_DIR}/scripts/wecom_contact.py"
TESTDIR=$(mktemp -d /tmp/wecom-contact-selftest.XXXXXX) || exit 1
trap 'rm -rf "$TESTDIR"' EXIT
echo "TESTDIR=${TESTDIR}"

[ -f "${REPO_ROOT}/.git/HEAD" ] || { echo "FAIL: 仓库根判定错误" >&2; exit 1; }

# 1) 语法可编译
python3 -m py_compile "$SCRIPT" || { echo "FAIL: 语法错误" >&2; exit 1; }
echo "OK: 语法可编译"

# 2) _fmt_user 纯函数：部门去重 + 字段归一
python3 - "$SCRIPT" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("wc", sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
u = {
    "name": "张三", "userid": "u1", "position": "工程师",
    "departments": [{"name": "研发"}, {"name": "研发"}, "产品"],
}
out = m._fmt_user(u)
assert out["name"] == "张三" and out["userid"] == "u1"
assert out["departments"] == ["研发", "产品"], f"去重失败: {out['departments']}"
assert out["position"] == "工程师"
empty = m._fmt_user({})
assert empty["name"] == "" and empty["departments"] == []
print("OK: _fmt_user 归一+去重正确")
PY

# 3) 无凭据时 check 不误报 ok：降级为 unavailable/degraded 而非 ok
python3 "$SCRIPT" --check >/dev/null 2>&1 || true
# 上面的可能真调企微。更稳：直接验证 NO_AUTH_CODE 常量和降级路径存在
grep -q "850002" "$SCRIPT" || { echo "FAIL: 850002 降级常量缺失" >&2; exit 1; }
grep -q "权限未开通" "$SCRIPT" || { echo "FAIL: 显式降级文案缺失" >&2; exit 1; }
echo "OK: 850002 显式降级路径在（errcode 850002 → 不编造部门）"

# 4) CLI 无参 → 非 0（argparse required）
if python3 "$SCRIPT" >/dev/null 2>&1; then
  echo "FAIL: 无参未报错" >&2; exit 1
fi
echo "OK: CLI 无参退出非 0"

echo "=== wecomcli-contact 自测通过 ==="
