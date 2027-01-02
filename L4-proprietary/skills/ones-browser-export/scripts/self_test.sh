#!/bin/bash
# ones-browser-export skill 自测
# 边界：不连真实 ONES（需 storage_state 会话）；只测纯函数 + 无会话显式降级 + 语法。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
SCRIPTS="${REPO_ROOT}/L4-proprietary/skills/ones-browser-export/scripts"
TESTDIR=$(mktemp -d /tmp/ones-export-selftest.XXXXXX) || exit 1
trap 'rm -rf "$TESTDIR"' EXIT
echo "TESTDIR=${TESTDIR}"

[ -f "${REPO_ROOT}/.git/HEAD" ] || { echo "FAIL: 仓库根判定错误" >&2; exit 1; }

# 1) 语法可编译
python3 -m py_compile "${SCRIPTS}/oa_workflow_ones.py" "${SCRIPTS}/oa_todo_dist.py" \
  || { echo "FAIL: 语法错误" >&2; exit 1; }
echo "OK: 语法可编译"

# 2) 纯函数：中文日期→ISO / code_of 抽取 / 授权类任务门控
python3 - "${SCRIPTS}/oa_workflow_ones.py" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("ow", sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

# norm_date：中文/斜杠/点分隔 → ISO，幂等
assert m.norm_date("2026年8月11日") == "2026-08-11", m.norm_date("2026年8月11日")
assert m.norm_date("2026/11/18") == "2026-11-18"
assert m.norm_date("2026.1.5") == "2026-01-05"
assert m.norm_date("2026-08-11") == "2026-08-11"  # 幂等
# code_of：从项目名抽 SSXM 编号
assert m.code_of("【SSXM-2026-014】销售合同") == "SSXM-2026-014"
assert m.code_of("无编号项目") == ""
# _is_license_task：授权/续期/维保 命中；普通任务不命中
assert m._is_license_task("License 续期")
assert m._is_license_task("维保服务")
assert not m._is_license_task("普通开发任务")
print("OK: 纯函数（日期/编号/授权门控）正确")
PY

# 3) 无会话显式降级：ones_available 在无 ONES_CDP 时应返回 False，不 hang 不报 ok
python3 - "${SCRIPTS}/oa_workflow_ones.py" <<'PY'
import importlib.util, sys, os
os.environ.pop("ONES_CDP_URL", None)
spec = importlib.util.spec_from_file_location("ow", sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
# monkeypatch 掉浏览器探测（真探测会尝试连 CDP）
import types
m._shared_cdp = lambda: {}
m.chrome_eval = lambda js, timeout=120: ""
try:
    ok = m.ones_available()
    assert ok is False, f"无会话时应不可用, got {ok}"
    print("OK: 无会话 ones_available 显式 False（不 hang）")
except SystemExit:
    print("OK: 无会话 ones_available 显式退出")
PY

# 4) oa_todo_dist 无会话 → 非 0（playwright 连不上 storage_state）
if python3 "${SCRIPTS}/oa_todo_dist.py" --max-pages 1 >/dev/null 2>&1; then
  echo "FAIL: 无会话 oa_todo_dist 未报错（可能误连?）" >&2; exit 1
fi
echo "OK: 无会话 oa_todo_dist 退出非 0（显式失败而非静默）"

echo "=== ones-browser-export 自测通过 ==="
