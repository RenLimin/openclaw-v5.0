#!/bin/bash
# 遗留任务 B4：89GB 清理 —— trash 软删除脚本（可恢复）
# 铁律：只走 /usr/bin/trash；绝不 rm -rf；set -euo pipefail；绝对路径
# 范围：~/.openclaw/tmp 陈旧子项（保留运行时）+ 明确废弃备份子目录
# 决策依据：Rex 2026-12-30 00:18 授权「非 BDMS 相关都可删」
set -euo pipefail

TRASH="/usr/bin/trash"
[ -x "$TRASH" ] || { echo "FATAL: trash 不可用，中止"; exit 1; }

declare -a TARGETS=(
  # === tmp 陈旧子项 ===
  ${HOME}/.openclaw/tmp/tmp*
  ${HOME}/.openclaw/tmp/pytest-of-bangcle
  ${HOME}/.openclaw/tmp/openclaw-git-backup-*
  ${HOME}/.openclaw/tmp/playwright-artifacts-*
  ${HOME}/.openclaw/tmp/TemporaryDirectory.*
  ${HOME}/.openclaw/tmp/mat-debug-*.log
  ${HOME}/.openclaw/tmp/openclaw-exec-*.log
  ${HOME}/.openclaw/tmp/openclaw-web-fetch-*.log
  ${HOME}/.openclaw/tmp/openclaw-tool-result-*.log
  ${HOME}/.openclaw/tmp/tt-int-*
  ${HOME}/.openclaw/tmp/ra_p2_*
  ${HOME}/.openclaw/tmp/ra_colchk_*
  ${HOME}/.openclaw/tmp/test_office_contract_e2e.db-*
  ${HOME}/.openclaw/tmp/fin-dash-test-*
  ${HOME}/.openclaw/tmp/safeidx.*
  ${HOME}/.openclaw/tmp/openpyxl.*
  ${HOME}/.openclaw/tmp/selenium-manager*
  ${HOME}/.openclaw/tmp/openclaw-update-run-handoff-*
  ${HOME}/.openclaw/tmp/openclaw-npm-plugin-rollback-*
  ${HOME}/.openclaw/tmp/openclaw-managed-peer-plan-*
  ${HOME}/.openclaw/tmp/openclaw-501
  ${HOME}/.openclaw/tmp/openclaw-501.state.lock
  ${HOME}/.openclaw/tmp/node-workspace-transfer
  ${HOME}/.openclaw/tmp/fs-safe-*
  ${HOME}/.openclaw/tmp/a6dbg.*
  ${HOME}/.openclaw/tmp/agent-cli
  ${HOME}/.openclaw/tmp/agent-git
  ${HOME}/.openclaw/tmp/oc-br-*
  ${HOME}/.openclaw/tmp/plugin-captures
  # === backups 明确废弃子目录（有 workspace 对应物/清理残留）===
  ${HOME}/.openclaw/backups/douyin_output-cleanup-20260906
  ${HOME}/.openclaw/backups/workspace-cleanup-20260904
  ${HOME}/.openclaw/backups/o6-feedback-20261218-112612
)

# 保护：运行时活文件绝不 trash
PROTECTED=(
  ${HOME}/.openclaw/tmp/node-compile-cache
  ${HOME}/.openclaw/tmp/agent-git/git
  ${HOME}/.openclaw/tmp/openclaw-501
  ${HOME}/.openclaw/tmp/plugin-captures
)

total_freed=0
trashed_count=0
for pat in "${TARGETS[@]}"; do
  # 逐个匹配（glob 可能多文件）
  for t in $pat; do
    [ -e "$t" ] || continue
    # 跳过保护项
    skip=0
    for p in "${PROTECTED[@]}"; do
      if [ "$t" = "$p" ] || [ "$t" = "${p%/}" ]; then skip=1; break; fi
    done
    [ "$skip" -eq 1 ] && { echo "⛔ 跳过保护项: $t"; continue; }
    # 跳过运行时仍打开的文件（lsof）
    if lsof "$t" >/dev/null 2>&1; then
      echo "⛔ 跳过被占用: $t"
      continue
    fi
    sz=$(du -sh "$t" 2>/dev/null | cut -f1)
    "$TRASH" "$t" && { echo "🗑  trashed ${sz}: $t"; trashed_count=$((trashed_count+1)); }
  done
done

echo ""
echo "=== 完成: trashed $trashed_count 项 ==="
echo "tmp 剩余: $(du -sh ${HOME}/.openclaw/tmp 2>/dev/null | cut -f1)"
