# VERIFICATION — 资产门禁强制力收口（asset_gate 统一只读门禁 + CI 兜底）

- 版本: v1.0
- 日期: 2026-12-02
- 作者: Jerry（main 会话）
- 对应设计: `L2-infra/components/config/DESIGN-asset-gate-enforcement-v1.0.md`
- 状态: 完成（owner 已批准 git 设置，本机实跑验证）

---

## 验收结论

**6 条验收标准全部达成（机器证据见下），139 项 config 测试全绿（含新增 6+6），
覆盖率仍 76/76=100%，hook 漂移=0。** 三处调用同一套门禁，隔离通道不再可绕登记。

---

## 逐条验收证据

### 1. 单一来源 ✅
pre-commit / safe_commit / CI 三处都调 `asset_gate.py`，grep 无第二份手抄门禁序列：
- `git-hooks/pre-commit` step 5–11 收敛为 `asset_gate.py --mode staged`（原 237 行 → 126 行，step 1–4 写操作保留）。
- `safe_commit.py run_preflight()` 改为 `asset_gate.py --mode paths --paths-file <本次路径>`（原手抄 secret+validate 两条 → 整组统一门禁）。
- `.github/workflows/asset-gate.yml` → `asset_gate.py --mode range --base <PR base> --head <PR head> --skip-health`。

### 2. G1 负例（tmp 真实 git 仓端到端）✅
`tests/test_asset_gate.py`（6 用例，全绿）：
- `test_missing_gate_script_fail_closed`：门禁脚本缺失 → rc=1（fail-closed，不静默放行）。
- `test_gate_failure_blocks`：任一门禁非零 → 整体 FAIL。
- `test_staged_mode_passes` / `test_paths_mode_passes` / `test_range_mode_passes`：三 mode 端到端 PASS。
- `test_skip_health_flag_accepted`：CI 变体可跑。

### 3. range 模式（CI 判定）✅
`tests/test_capability_registry.py` 新增 6 用例，全绿：
- `test_git_changed_files_range`：三点 diff 取 base...head。
- `test_git_changed_files_from`：显式路径清单（忽略注释/空行）。
- `test_new_asset_dirs_from_explicit_files`：HEAD 中已存在的不算新增。
- `test_check_range_mode_wires_changed_base_head`：range 接线 detect_duplicates。
- `test_lifecycle_range_mode_flags_new_asset`：base...head 引入无设计新资产 → rc=1。
- **过程中抓到一个真 bug 并修复**：range 模式下 `_new_asset_dirs` 原以 `HEAD` 判「是否新增」，
  而 range 的 head 已含新增资产 → 永远误判存量。修复为 `exists_ref=base`（区间起点），
  测试先行暴露（TDD 验证）。

### 4. CI 口径本地可复现 ✅
- 用当前 main 历史 `--mode range --base HEAD~1 --head HEAD --skip-health` 实跑：**结果 PASS**
  （防重复 5 个 .py / 强制登记 100% / 自校验 134 条 entry / frontmatter 29 份 / tracked 3 项 / 伪 UTC 1398 文件）。
- workflow YAML 结构校验通过：触发 pull_request+push+workflow_dispatch，steps 4，含 fetch-depth:0 与 range 调用。
- ⚠️ 边界（设计 §3.3 显式声明）：health 探针验本机可调用性，CI 用 `--skip-health` 只验 entry 路径完整性。

### 5. 零回归 ✅
- `pytest L2-infra/components/config/tests/` = **139 passed**（原 128 + asset_gate 6 + registry 新增 6，1 个 registry 旧用例因断言修正顺带更新）。
- `--coverage` = 76/76 100%（registry.yaml 的 config 条目已登记 asset_gate 入口，entry 可调用）。
- `install-hooks.sh --check` = pre-commit/pre-push 均「已安装且一致」。

### 6. 文档/规则四同步 ✅
- AGENTS.md：隔离提交规则段更新（统一门禁 asset_gate 替代手抄 secret scan；
  safe_commit 预检说明升级；门禁单一入口新规则）。
- 资产清单已重生入库（`docs/architecture/01-asset-inventory.md`，含 config 组件最新 entry）。
- DESIGN/VERIFICATION 均已落盘（本目录）。

---

## 交付物清单

| 文件 | 类型 |
|---|---|
| `L2-infra/components/config/asset_gate.py` | 新增：统一只读门禁入口 |
| `L2-infra/components/config/DESIGN-asset-gate-enforcement-v1.0.md` | 新增：设计文档 |
| `.github/workflows/asset-gate.yml` | 新增：CI 服务端兜底 |
| `L2-infra/components/config/tests/test_asset_gate.py` | 新增：6 用例 |
| `L2-infra/components/config/capability-registry/capability_registry.py` | 改：range/files_from 变更来源 + exists_ref 修复 |
| `L2-infra/components/config/capability-registry/registry.yaml` | 改：config 条目登记 asset_gate 入口 |
| `L2-infra/components/config/safe_commit.py` | 改：预检 → 统一门禁 |
| `L2-infra/components/config/git-hooks/pre-commit` | 改：step 5–11 收敛统一门禁 |
| `L2-infra/components/config/tests/test_capability_registry.py` | 改：+6 用例 |
| `docs/architecture/01-asset-inventory.md` | 改：重生（登记同步） |
| `AGENTS.md` | 改：规则四同步 |

---

## 遗留（owner 操作，非本机可完成）

1. **branch protection**：在 GitHub 仓 settings 把 `asset-gate` job 设为 required status check
   —— 未开前 CI 是「可审计红线告警」不是硬闸（设计 §3.3 已如实声明）。
2. **推送**：`.github/workflows/*` 需 token 含 workflow scope，按凭据红线由 Rex 本机推送，
   助手只 commit 不 push。
