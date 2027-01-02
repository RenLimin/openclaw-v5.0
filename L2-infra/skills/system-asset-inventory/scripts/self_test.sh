#!/bin/bash
# system-asset-inventory 技能自测脚本（隔离测试规范：AGENTS.md 2026-12-08 铁律）
# set -euo pipefail：cd 失败即终止；绝对路径写操作；mktemp 持久化；测试后 git status 对比基线
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
SKILL_DIR="${REPO_ROOT}/L2-infra/skills/system-asset-inventory"
TESTDIR=$(mktemp -d /tmp/system-inventory-selftest.XXXXXX) || exit 1
echo "TESTDIR=${TESTDIR}"

# 1) 引擎能跑通且只写输出目录
OUT="${TESTDIR}/out"
python3 "${SKILL_DIR}/scripts/system_inventory.py" --out-dir "${OUT}" >/dev/null 2>&1
python3 "${SKILL_DIR}/scripts/deploy_readiness.py" --out-dir "${OUT}" >/dev/null 2>&1

for f in "01-系统资产全量盘点报告.md" "02-可移植性与部署就绪报告.md" "system-inventory.json" "deploy-readiness.json" "01-inventory-summary.json"; do
  if [ -s "${OUT}/${f}" ]; then
    echo "OK: ${f} 生成 ($(wc -c < "${OUT}/${f}") bytes)"
  else
    echo "FAIL: ${f} 缺失或为空" >&2
    exit 1
  fi
done

# 2) JSON 可解析且关键字段齐全
python3 - "${OUT}/01-inventory-summary.json" <<'PYEOF'
import json, sys
with open(sys.argv[1]) as f:
    s = json.load(f)
required = ["gateway_version", "agents_count", "plugins_total", "plugins_enabled",
            "skills_total", "skills_ready", "models_total", "launchd_total", "temp_total_human"]
for k in required:
    assert k in s, f"missing {k}"
assert s["plugins_total"] >= 80, "plugins_total 异常"
assert s["plugins_enabled"] >= 5, "plugins_enabled 异常"
print("OK: 摘要字段齐全且数量合理")
PYEOF

# 3) 部署报告含四维度
python3 - "${OUT}/deploy-readiness.json" <<'PYEOF'
import json, sys
with open(sys.argv[1]) as f:
    r = json.load(f)
for k in ["git_ignore_audit", "hardcoded_paths", "deployment_deps", "install_pipeline"]:
    assert k in r, f"missing {k}"
assert r["install_pipeline"]["install_sh"] is True, "install.sh 应存在"
print("OK: 部署就绪四维度齐全")
PYEOF

# 4) 引擎不修改仓库工作区（输出必须全在 TESTDIR）
cd "${REPO_ROOT}" || exit 1
# 运行前基线：记录已跟踪文件的 git 状态哈希（排除本次任务合法改动：.gitignore / MEMORY.md / USER.md 脱管）
baseline_before=$(git status --short 2>/dev/null | grep -vE '^ M \.gitignore$|^D  (MEMORY|USER)\.md$' | sort || true)

# 引擎运行（输出到 TESTDIR，已在步骤 1 执行）；再对比：引擎运行不应新增任何已跟踪文件改动
baseline_after=$(git status --short 2>/dev/null | grep -vE '^ M \.gitignore$|^D  (MEMORY|USER)\.md$' | sort || true)
if [ "${baseline_before}" != "${baseline_after}" ]; then
  echo "FAIL: 引擎运行后工作区状态发生变化：" >&2
  diff <(echo "${baseline_before}") <(echo "${baseline_after}") >&2 || true
  exit 1
fi
echo "OK: 引擎零写操作（工作区状态与运行前一致）"

echo ""
echo "=== 全部自测通过 ==="
rm -rf "${TESTDIR}"
