# Fresh-Machine 复制 Runbook（v8.0 可移植层）

> **设计**：`14-portability.md §5`（S0–S10 十步）；档位 A（人工执行）先行，30 天演练后评估档位 B（一键 bootstrap）。
> **量化红线**：空 macOS 按本 runbook **≤120 分钟**完成复制，健康探针 **100% 绿**。
> **首次盲跑硬承诺**：2027-01-31 前完成并提交 `drill-report-2027Q1.md`（14 §9.2）。
> **零凭据原则**：复制包不含任何凭据值；凭据只走槽位清单 + 人工重放（14 §6）。

---

## S0. 前置检查（≤5 min）

| 检查项 | 命令 / 判据 |
|---|---|
| 空 macOS（或干净 VM） | 无 OpenClaw / 无本 workspace |
| 网络可用 | `curl -sI https://github.com | head -1` 返回 200 |
| owner 凭据在手 | GitHub PAT（workflow scope）+ 4 个 API key（见 S5 槽位） |
| 目标磁盘空间 | `df -h / | awk 'NR==2{print $4}'` ≥ 5G |

**失败即停**：任一项不满足 → 记录原因，不继续。

## S1. 安装 OpenClaw（≤10 min）

```bash
# 官方安装器（详见 https://docs.openclaw.ai）
curl -fsSL https://openclaw.ai/install.sh | bash
openclaw --version   # 应显示 ≥ 2026.12.1（与源 lockfile 同版本段）
```

**验收**：`openclaw --version` 正常输出；`openclaw status` 无致命错误。

## S2. Clone workspace 仓（≤10 min）

```bash
git clone https://github.com/RenLimin/openclaw-v5.0.git workspace
cd workspace
git checkout main
git rev-parse HEAD   # 记录目标 commit（复制源）
```

**验收**：`git status --porcelain` 干净；`git log --oneline -1` 与源一致。

## S3. 安装依赖（六步流水线，≤20 min）

```bash
# L0 安装层六步流水线（L0-install/installer/）
bash L0-install/installer/install.sh   # env_probe → select → install → init_adapter → verify → snapshot

# 安装 git hooks（否则 config health 探针失败：pre-commit/pre-push 未装）
# drill 2027-01-02 实测：全新 clone 后 .git/hooks 未含 canonical hooks →
# capability_registry --validate 报 config 探针失败。装后自洽。
bash L2-infra/components/config/install-hooks.sh
```

**验收**：`L0-install/contract/test_contract.py` 通过（L1 十项能力验证）；
`bash L2-infra/components/config/install-hooks.sh --check` 全绿（无「未安装/已漂移」）；
`python3 L2-infra/components/config/capability-registry/capability_registry.py --validate` 探针全过。

## S4. 恢复 state 树（≤20 min）

```bash
# 官方 backup/restore（14 §2：state 树走官方原语，不自研同步器）
openclaw backup create   # 源机器：生成备份包（含 openclaw.json / agents / skills / plugins / *.db）
openclaw backup restore  # 目标机器：恢复备份包
```

**验收**：`openclaw status` 全绿；`~/.openclaw/agents/` 8 个、`~/.openclaw/plugins/` 2 个（feedback-guard / model-scheduling）在位。

## S5. 重放凭据（≤10 min，零凭据）

> 凭据**不在复制包**；按槽位清单逐条人工重放（14 §6）：

| 槽位 | 重放命令 |
|---|---|
| `TAVILY_API_KEY` | `openclaw secrets store set TAVILY_API_KEY <value>` |
| `DEEPSEEK_API_KEY` | `openclaw secrets store set DEEPSEEK_API_KEY <value>` |
| `LONGCAT_API_KEY` | `openclaw secrets store set LONGCAT_API_KEY <value>` |
| `CODING_PLAN_API_KEY` | `openclaw secrets store set CODING_PLAN_API_KEY <value>` |
| GitHub PAT | `gh auth login`（workflow scope）+ `git credential-osxkeychain erase` 后重填 |

**验收**：`secret_scan.py`（门禁 step0）通过——复制包/暂存区无明文凭据。

## S6. 拉起调度（≤10 min）

```bash
# launchctl bootstrap + scheduler-guard 审计（14 §2.1：28 plist / manifest 登记 26）
for plist in ~/Library/LaunchAgents/ai.openclaw.*.plist ~/Library/LaunchAgents/com.bdms.*.plist; do
  launchctl bootstrap gui/$(id -u) "$plist" 2>/dev/null || true
done
python3 L2-infra/components/scheduler-guard/audit.py   # orphan/unregistered 检测
```

**验收**：`audit.py` 0 orphan；3 个未登记 plist（ledger-view / bdms.server / gateway）按 07 §F 豁免或补登记。

## S7. 健康探针全量（≤10 min）

```bash
python3 L2-infra/components/config/capability-registry/capability_registry.py --validate
python3 L2-infra/components/config/capability-registry/manifest_reconcile.py
python3 L2-infra/components/scheduler-guard/audit.py
# 各组件 health.py × N（registry health 字段全量）
```

**验收**：`--validate` 178 路径全真实 + 探针全绿；`manifest_reconcile` 三向对账一致；`audit.py` 0 异常。

## S8. 功能抽检（≥5 个核心场景，≤10 min）

| # | 场景 | 命令 / 判据 |
|---|---|---|
| 1 | registry 查询 | `capability_registry.py --query ones` 返回结果 |
| 2 | 知识库索引 | `kb_index.py --validate` 通过 |
| 3 | 资产清单 | `gen_asset_inventory.py --check` 通过 |
| 4 | finance 引擎 | `cd L3-business/components && python3 -c "from finance_engine import *; print('OK')"` |
| 5 | 中性投影 | `python3 adapters/sync-adapters.py --check` 无漂移 |
| 6 | 调度审计 | `scheduler-guard/audit.py` 0 orphan |

## S9. 对账（≤5 min）

```bash
python3 L2-infra/components/config/capability-registry/manifest_reconcile.py --strict
python3 L2-infra/components/config/capability-registry/capability_registry.py --coverage
```

**验收**：三向对账 117=117 一致；coverage 无缺口。

## S10. 签字验收（≤5 min）

- 汇总耗时：S0–S10 总时长 ≤ **120 min**
- 输出 `drill-report-<quarter>.md`（沉淀物，进经验库）：
  - 环境（源 commit / 目标机型 / OpenClaw 版本）
  - 每步耗时 + 证据（命令输出）
  - 失败/降级项清单 + 根因
  - 耗时趋势（对比上季度）

**签字**：owner 确认探针全绿 + 功能抽检通过 + ≤120min → 验收完成。

---

## Always / Never

- **Always**：每步留证据（命令 + 输出）；任一步失败即停，不跳步。
- **Never**：复制包含凭据值；跳过健康探针直接宣布完成；手工改 manifest（视为漂移）。
- **Never**：删除 `finance_engine` symlink（registry 测试依赖；跨平台兜底见 `finance-engine/finance_engine/` 兼容包）。
