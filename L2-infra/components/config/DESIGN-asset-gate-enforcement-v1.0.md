# DESIGN — 资产门禁强制力收口（统一只读门禁 + 服务端 CI 兜底）

- 版本: v1.0（待 owner 审核）
- 日期: 2026-12-02
- 作者: Jerry（main 会话）
- 状态: 设计待审（未开工建设）
- 范围: `L2-infra/components/config/` + `.github/workflows/`
- 关联: AGENTS.md「定时任务接线红线」「资产生命周期闭环铁律」「生成物 force-add 红线」；capability-registry DESIGN-v1.1

---

## 1. 问题（实测，非推测）

命题「所有会话完成的资产都会登记、可被所有会话识别使用」当前**只在「正常本地提交」一条路径上成立**。两个强制力缺口：

### G1. 门禁逻辑只活在本地 pre-commit 的 bash 里，绕道提交只能手抄、必然抄漏
- 资产门禁（防重复/覆盖率/validate/lifecycle/frontmatter/tracked-artifact）只存在于
  `.git/hooks/pre-commit`（canonical: `config/git-hooks/pre-commit`）step 5–10。
- 本仓并行会话规范要求用 `config/safe_commit.py`（隔离 `GIT_INDEX_FILE` + `commit-tree`，
  不碰共享 index）。这条路**不触发任何 git hook**，于是 `safe_commit.run_preflight()` 自己手抄门禁，
  实测**只抄了两条**：secret-scan + `registry --validate`。
  **漏掉**：`--coverage`（强制登记本身）、`--check`（防重复建设）、
  `--lifecycle --require-design/--require-health/--require-scheduling`、
  skill frontmatter、tracked-but-ignored。
- 根因：**没有一个与 index 无关的统一门禁入口**。任何绕 hook 的提交通道都得重实现一遍，
  手抄就会和本仓多次事故同型——「组件建了/提了，但登记门禁没跑到」。

### G2. 本地 hook 是「便利」不是「控制」，零服务端兜底
- `git commit --no-verify` 可跳过全部本地 hook；隔离 plumbing 提交天然不跑 hook。
- `.github/workflows/` 现仅 `finance-engine-ci.yml`、`web-common-visual.yml`，
  **全仓资产门禁零 CI 兜底**；`pre-push` 只校验 GitHub 凭据。
- 后果：只要走绕道，未登记资产、孤儿 entry、force-add 生成物都能进 main，覆盖率 100% 是「老实人数据」。

---

## 2. 业界调研（官方 / 社区 / GitHub）

1. **本地 hook 可绕，强制策略必须在服务端。**
   git 官方：pre-commit 可被 `--no-verify` 抑制。Git Automation (git-automation.com,
   *Server-Side Hook Enforcement*)：客户端 hook「advisory / a courtesy, not a control」，
   服务端 `pre-receive` 才是 contract；但 **pre-receive 不应跑构建/执行代码**，重逻辑进 push 触发的
   pipeline，以 required status check 在 merge 前阻断。
2. **GitHub 托管仓不用裸 pre-receive，用 Actions + branch protection。**
   safeguard.sh《git no-verify bypass: why local hooks need a CI backstop》：
   「any check that must always run belongs on the server side, in CI」；
   经验法则「if someone skips it, do we want to know? yes → server-side copy」。
   REBASH/Gitleaks 指南同口径：push protection / required CI checks 是 `--no-verify` 的兜底层。
3. **monorepo catalog 合规在 CI 强制（与本仓 registry 同型）。**
   Backstage 对 monorepo 采 split 模式：每个组件一个 catalog entity，CI 用
   entity-validator（roadiehq / step-security/backstage-entity-validator）校验
   「全部组件已登记 + schema 合法 + 引用完整」，作为 required check。
   本仓 `capability_registry --coverage/--validate` 已是等价 fitness function，
   **缺的只是把它放进不可绕的 CI**，不需要换框架。

**方案取舍**：不引入 pre-commit framework / Husky / 外部 catalog 工具——
本仓门禁是自研 Python、且与「隔离 index 提交」强耦合，外加框架反而多一层漂移；
按 Backstage/CI backstop 模式，把**已有** Python 门禁抽成统一入口 + 加一个纯 stdlib/pyyaml 的
GitHub Actions 即可，改动最小、可审计。

---

## 3. 方案

### 3.1 新增统一只读门禁入口 `config/asset_gate.py`

单一事实来源，**只读、绝不 `git add`、不写 ref**。一处实现，三处调用：
pre-commit、safe_commit、CI。

门集合（对应现 pre-commit step，保持口径一致）：

| 门 | 命令（复用现成件） | 作用域 | CI 可跑 |
|---|---|---|---|
| 明文凭据 | `secret-scan/secret_scan.py` | 全仓 | ✅ |
| 清单新鲜度 | `gen_asset_inventory.py --check`（只校验，**不**重生） | 全仓 | ✅ |
| 防重复建设 | `capability_registry.py --check` | 变更集 | ✅(range) |
| 强制登记 | `capability_registry.py --coverage` | 全仓 | ✅ |
| entry/探针 | `capability_registry.py --validate [--skip-health]` | 全仓 | ✅(路径全跑；health 仅本机) |
| 生命周期·设计 | `--lifecycle --require-design` | 全量(76/76 无旧账) | ✅ |
| 生命周期·新增探针/接线 | `--lifecycle --new-only --require-health --require-scheduling` | 变更集 | ✅(range) |
| skill 可见性 | `skill_frontmatter_check.py` | 变更集(本地)/全量(CI) | ✅ |
| 生成物 force-add | `tracked_artifact_check.py` | 全仓 | ✅ |

**变更集三种来源（mode）**——这是补齐 G1 的核心：
- `--mode staged`：本地 pre-commit，用暂存区（现状）。
- `--mode paths --paths-file F`：**safe_commit 专用**，变更集=本次显式提交路径
  （隔离 index 下不能看共享暂存区，也不能把别人工作树文件算进来）。
- `--mode range --base REF --head REF`：**CI PR 用**，变更集
  =`git diff --name-only --diff-filter=ACMR <base>...<head>`（三点=merge base）。
- 全仓门（coverage / validate / tracked / 全量 design / secret）在任何 mode 下都跑全仓。

为此给 `capability_registry.py` 增加一个**变更来源**参数（不改变默认行为）：
`--changed-base REF --changed-head REF` 与 `--changed-files-from F`，
让 `_git_changed_files()` / `_new_asset_dirs()` 在 staged 之外支持 range / 显式清单；
默认仍是 staged，零回归。

**health 探针的环境边界（明确不把本机检查塞进 CI）**：
3 条探针中 `install-hooks.sh --check` 在 CI 全新 clone（`.git/hooks` 未安装）必失败，
探针验的是**本机可调用性/服务活性**，不是登记完整性。故：
- 本地 pre-commit / safe_commit：`--validate` 全跑（含探针）。
- CI：`--validate --skip-health`（只验 entry 路径完整性）。此差异在门禁输出与本文档显式标注。

### 3.2 改造 `safe_commit.py`（补 G1）

- `run_preflight()` 改为调用 `asset_gate.py --mode paths --paths-file <本次路径>`，
  替换现在手抄的 secret+validate 两条；`--skip-preflight` 保留（应急，输出告警）。
- 隔离提交语义不变（read-tree/add/write-tree/commit-tree/update-ref、不碰共享 index、提交后对账）。
- 效果：并行会话走规范通道时，**未登记/重复/缺设计/缺探针/缺 scheduling 意图/frontmatter 坏/
  force-add 生成物一律被同一套门禁拦**，和单会话本地提交等强。

### 3.3 新增 CI 兜底 `.github/workflows/asset-gate.yml`（补 G2）

- 触发：`pull_request`(main/master) + `push`(main) + `workflow_dispatch`。
- job：`ubuntu-latest` + Python 3.12，`pip install pyyaml`（门禁零其他第三方依赖）；
  `actions/checkout@v4` 设 `fetch-depth: 0`（拿得到 merge base）。
- 执行：`asset_gate.py --mode range --base origin/main --head <PR head> --validate-skip-health`。
- 这是「不可被提交者跳过」的一份；但**只有 owner 在 GitHub 仓 settings 打开
  branch protection → 把该 job 设为 required status check 后才硬阻断 merge**。
  未开保护前它是「可审计的红线告警」，不是硬闸——如实标注，不假装有强制力。

### 3.4 pre-commit canonical 收口

- `git-hooks/pre-commit` step 5–10 的**判定**改调 `asset_gate.py --mode staged`，
  保留现有中文 echo/exit 文案与 step 编号；step 1/3 这类**会 `git add` 重生**的动作留在 bash
  （safe_commit/CI 不跑写操作，只跑 `--check` 只读校验）。
- 改完跑 `install-hooks.sh` 同步到 `.git/hooks/`，`--check` 漂移=0。

---

## 4. 验收标准（先于代码定稿）

1. **单一来源**：pre-commit、safe_commit、CI 三处都调 `asset_gate.py`；
   grep 不到第二份手抄的门禁序列。
2. **G1 负例（tmp 真实 git 仓端到端）**：
   - 隔离通道提交「未登记新组件目录」→ safe_commit 预检 rc=1 阻断；
   - 新组件已登记但缺 `health`/缺 `scheduling` → rc=1；
   - 三者补齐 → rc=0；
   - 已登记存量资产的普通改动不误伤（new-only 语义在 paths 模式成立）。
3. **range 模式**：构造 base/head 两个提交，head 加入未登记资产 →
   `asset_gate --mode range` rc=1；补登记后 rc=0。
4. **CI 口径本地可复现**：用当前 main 历史跑 range 模式（base=HEAD~1）全绿；
   workflow YAML 通过 `actionlint`（或最小 YAML 解析 + 结构校验）。
5. **零回归**：`pytest L2-infra/components/config/tests/` 全绿（含新增用例）；
   `--coverage` 仍 76/76=100%；`install-hooks.sh --check` 漂移=0。
6. **文档/规则四同步**：registry 若新增字段无（复用现成 flag），
   更新 AGENTS.md（隔离提交必跑全门禁→现为自动）、config README/运维说明、
   资产清单；CI required-check 的 owner 操作步骤写入 VERIFICATION。

## 5. 边界 / 不做

- 不自动 push、不替 owner 开 branch protection（GitHub 设置，owner 操作）。
- 推送 `.github/workflows/*` 需 token 含 `workflow` scope：按凭据红线，由 Rex 在本机推送，
  助手只负责 commit（safe_commit 不 push）。
- 不把 health 探针/服务活性搬进 CI（环境耦合，见 §3.1）。
- 不改 registry 既有默认行为与存量 86 条数据；新 flag 默认关闭、纯增量。
- 缺口「组件能力靠会话主动 `--query`（拉模式、关键词召回）」属**可发现性**另议，不在本次强制力范围。

## 6. 变更文件清单（预估）

- 新增 `L2-infra/components/config/asset_gate.py`
- 新增 `L2-infra/components/config/tests/test_asset_gate.py`
- 改 `capability-registry/capability_registry.py`（+range/显式清单变更来源，默认不变）
- 改 `capability-registry/tests/test_capability_registry.py`（新判定用例）
- 改 `safe_commit.py`（预检改调统一入口）+ `tests/test_safe_commit.py`
- 改 `git-hooks/pre-commit`（step 5–10 调统一入口）+ 重装到 `.git/hooks/`
- 新增 `.github/workflows/asset-gate.yml`
- 文档：本 DESIGN → VERIFICATION；AGENTS.md / config README / 资产清单同步
