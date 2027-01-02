#!/bin/bash
# ocr-digitalization skill 自测（轻量冒烟）
# 边界：不跑真实 OCR（依赖 rapidocr/paddle 后端与模型权重，CI 不保证）。
# 验证：① 脚本语法可编译；② CLI 缺参正确报错；③ 提示组件新版双份关系。
# 真实 OCR 引擎逻辑由组件 L2-infra/components/ocr-digitalization/tests 覆盖（7 个测试文件）。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
SKILL_SCRIPTS="${REPO_ROOT}/L2-infra/skills/ocr-digitalization/scripts"
COMPONENT_SCRIPTS="${REPO_ROOT}/L2-infra/components/ocr-digitalization/scripts"
TESTDIR=$(mktemp -d /tmp/ocr-skill-selftest.XXXXXX) || exit 1
trap 'rm -rf "$TESTDIR"' EXIT
echo "TESTDIR=${TESTDIR}"

[ -f "${REPO_ROOT}/.git/HEAD" ] || { echo "FAIL: 仓库根判定错误" >&2; exit 1; }

# 1) 语法可编译
python3 -m py_compile "${SKILL_SCRIPTS}/ocr_engine.py" "${SKILL_SCRIPTS}/ocr_backends.py" \
  || { echo "FAIL: skill 脚本语法错误" >&2; exit 1; }
echo "OK: skill 脚本语法可编译"

# 2) CLI 缺输入参数 → 非 0（argparse required）
if python3 "${SKILL_SCRIPTS}/ocr_engine.py" >/dev/null 2>&1; then
  echo "FAIL: CLI 缺参未报错" >&2; exit 1
fi
echo "OK: CLI 缺参正确退出非 0"

# 3) --help 可用（argparse 出口）
python3 "${SKILL_SCRIPTS}/ocr_engine.py" --help >/dev/null 2>&1 \
  || { echo "FAIL: --help 不可用" >&2; exit 1; }
echo "OK: CLI --help 可用"

# 4) 组件新版已存在（双份关系提示，非失败）
if [ -d "${COMPONENT_SCRIPTS}/ocr_engine" ]; then
  echo "INFO: 组件已拆包结构（scripts/ocr_engine/），skill 单文件版为旧兼容实现，重构裁决项（W7-C）"
fi

echo "=== ocr-digitalization skill 自测通过 ==="
