# GitHub 远端协作制度（branch protection / review / merge / remote redlines）

> 版本：v1.0 · 2026-12-29（LEV-16 补齐）
> 配套：`docs/conventions/commit-and-config.md`（本地提交治理）+ `.github/PULL_REQUEST_TEMPLATE.md` + `.github/workflows/*`（CI 在役）
> 原则：**补齐制度缺口，不重写已有 PR 模板 / workflow / SECURITY.md**。

## 0. 现状盘点（LEV-16 登记）

| 资产 | 状态 | 说明 |
|---|---|---|
| `.github/workflows/asset-gate.yml` | ✅ 在役 | PR+push 触发，CI 服务端统一资产门禁兜底（PR 用 base 三点 diff） |
| `.github/workflows/finance-engine-ci.yml` | ✅ 在役 | FIN-L4 CI（PR+push） |
| `.github/workflows/web-common-visual.yml` | ✅ 在役 | web-common 视觉回归（PR+push+手动） |
| `.github/PULL_REQUEST_TEMPLATE.md` | ✅ 在役 | 类型/关联 Issue/测试/Decimal/Conventional Commits/rebase 清单 |
| `.github/SECURITY.md` | ✅ 在役 | 安全披露流程 |
| `.github/ISSUE_TEMPLATE/*` | ✅ 在役 | issue 分类模板 ×3 |
| **分支保护** | ❌ 缺口 | 仓库设置层，制度未文档化 |
| **评审制度** | ❌ 缺口 | 评审人规则/AI 署名/必批项未固化 |
| **合并策略** | ❌ 缺口 | merge/squash/rebase 选择规则未固化 |
| **CI 覆盖** | ⚠️ 部分 | 仅 asset-gate/finance/web-common，L2/L3 多数组件无 CI（增量补） |
| **远端红线** | ❌ 缺口 | force-push/删分支/改历史无远端制度 |

## 1. 分支保护（仓库设置 + 制度）

- **main 为唯一受保护分支**：必须开启 GitHub 分支保护：
  - **Require a pull request before merging**（禁止直推 main）
  - **Require approvals**：≥1 个 reviewer 批准（高风险改动 ≥2）
  - **Require status checks to pass**：`asset-gate`（CI 必过）+ 该组件对应的 workflow
  - **Do not allow bypassing**（管理员也须走 PR，例外：紧急 hotfix 走事后补 PR，见 §6）
- 新分支命名：`feat/<scope>-<描述>` / `fix/<scope>-<描述>` / `docs/<描述>`，与 Conventional Commits 对齐。

## 2. 评审制度

- **必批项**（reviews 必须确认，缺一不可）：
  1. Conventional Commits 格式（type/scope 合法）
  2. 测试覆盖（新增/改动必须带测试，`--skip-preflight` 需在 PR 说明理由）
  3. 不引入未登记资产（新增组件/skill 必须同步 registry）
  4. 不触碰红线（凭据/密钥不入库、不 `git add -A`、不改历史）
- **AI 助手提交的署名与披露**：AI 代提交 PR 时，PR body 必须披露「本 PR 由 AI 助手代提交」，并附任务上下文链接；**助手不得冒充人类 reviewer 批准自己的 PR**（需人类 reviewer）。
- **评审人指定**：按 `docs/conventions/dev-standards.md` 的领域分工；同域至少 1 名熟悉该组件的人。

## 3. 合并策略

| 场景 | 策略 |
|---|---|
| 常规功能/修复（单分支） | **squash merge**（合并为一个 Conventional Commit，保持 main 线性） |
| 多 commit 有独立意义（如多 LEV 批次） | **merge commit**（保留每个 LEV 独立可回滚） |
| 依赖 rebase 的协作分支 | **rebase merge**（线性历史优先时） |
| 默认 | squash（模板已要求 rebase 清单，合并时按场景选） |

- **合并前**：CI 全绿 + approvals 达成 + PR 模板勾选完整。
- **合并后**：不 force-push，不 amend 已合并 commit。

## 4. CI 覆盖（增量补齐原则）

- 现有 3 个 workflow 覆盖 asset-gate/finance/web-common；**新增组件必须补 CI**（遵循现有 workflow 模式，不重写旧的）。
- 优先级：有 Web UI 的组件（Release Gate 契约组件）→ L4 业务组件 → L2 基础设施。
- `asset-gate.yml` 是所有 PR 的**兜底门禁**（服务端资产门禁），新增 workflow 不得绕过它。

## 5. 远端红线（承接本地 §1.5，扩展远端）

- **禁止 force-push 到 main**（含 `--force-with-lease` 的滥用）；重写历史仅在「紧急安全修复 + 双人确认 + 备份」下允许，且必须事后公开说明。
- **禁止删除已合并分支的历史**；分支清理只删已 merge 的远端分支。
- **禁止在 PR 中混入无关改动**（reviewer 发现即打回）。
- **禁止把密钥/凭据提交远端**（本地 §4 凭据红线延续到远端；CI 不得打印 token）。
- **push 前**：`git status` 干净 + `safe_commit.py`（本地 §7 延续）；未经 owner 授权不 push（本地 §1.5 自动提交推送授权口径）。

## 6. 紧急 hotfix 例外

- 生产故障热修可**直推 hotfix 分支 + 快速 PR**（免 2 审，1 审即可），但必须：
  1. 事后 24h 内补完整 PR 描述
  2. 合并后立即补回归测试
  3. 记录例外原因（PR body 注明 HOTFIX）

## 7. 变更历史

- 2026-12-29 v1.0：LEV-16 创建（盘点在役 CI/PR 资产，补齐分支保护/评审/合并/远端红线制度，不重写已有资产）。
