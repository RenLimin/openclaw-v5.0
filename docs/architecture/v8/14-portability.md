# 14 · 可移植性设计（v8.0）

> **定位**：v8.0 核心新增篇——系统可随时/简单/完整复制、优化、迭代的完整设计。
> 上游：`discovery.md`（D1/D4/D5/D6/D7）· 调研 1（官方原语）· 调研 5（跨系统适配）。
> **原则**：封装官方原语，不自研同步器；规则单点定义，投影不复制；复制包零凭据。

---

## 1. 目标与验收标准

| # | 要求 | 可测验收标准 |
|---|---|---|
| P1 | 随时复制 | 任意时刻可发起复制，无需停机 |
| P2 | 简单复制 | 按 runbook 人工可完成，步骤 ≤15 步 |
| P3 | 完整复制 | 复制后健康探针全绿 + 功能抽检通过 |
| P4 | 可优化 | 复制件可独立修改并重新分发（不回写源） |
| P5 | 可迭代 | 源系统升级后可通过同一 runbook 重新复制 |
| P6 | 跨系统 | 同一中性总纲可投影到 ≥3 个 AI 系统 |

**量化红线**：空 macOS 按 runbook **≤120 分钟**完成复制，健康探针 **100% 绿**。

---

## 2. 两树模型（复制边界）

系统物理上分为两棵树，复制 = 两树打包 + 恢复：

```mermaid
flowchart LR
  subgraph WS["① workspace 树（git 版本化）"]
    W1["docs/ · L0-L4/ · tasks/ · prompts/"]
    W2[".git/（历史 + 分支）"]
  end
  subgraph ST["② state 树（~/.openclaw/）"]
    S1["openclaw.json（配置）"]
    S2["secrets/（凭据）"]
    S3["agents/ · skills/ · plugins/"]
    S4["*.db（状态数据）"]
    S5["LaunchAgents/（调度）"]
  end
  W1 -->|官方 backup| BK["备份包"]
  S1 -->|官方 backup| BK
  S2 -->|零凭据策略| SLOT["凭据槽位清单"]
  BK -->|官方 restore| NEW["新机器"]
  SLOT -->|人工重放| NEW
```

**关键决策**：
- **workspace 树** → 走 git（clone/pull + 隔离 index）
- **state 树** → 走**官方 `openclaw backup create/verify/restore`**（调研 1 已核实原语齐备），**不自研同步器**（D5）
- **凭据** → **不进复制包**，只进槽位清单 + 人工重放指引（D6）

### 2.1 state 树逐项清单（B3 补，实测 2027-01-01）

> 两树模型不得只画目录名——每项须给 **路径 / 数量（实测）/ 来源 / 复制方式 / 重放步骤**（版本由 lockfile 承担，见 §4）。下表为清单框架，正式值由 `capability_registry.py --emit-manifest` 生成。

| 项 | 路径（实测） | 数量（实测） | 来源 | 复制方式 | 重放步骤 |
|---|---|---|---|---|---|
| 全局 skills | `~/.openclaw/skills/` | 26（arkcli-* 25 第三方 + product-kb 1 自建） | 第三方安装 / 自建 | 第三方：重装包；自建：git | runbook S4 |
| 插件自带 skills | `~/.openclaw/plugin-skills/` | 19（wecomcli-* 等） | 随插件安装 | 插件重装后自动生成 | S4 |
| 插件 | `~/.openclaw/plugins/` | 2（feedback-guard / model-scheduling） | 自建 | git + enable | S4 |
| agents | `~/.openclaw/agents/` | 8 | 配置生成 | 官方 backup | S3 |
| 调度 | `~/Library/LaunchAgents/` | 本系统 28 plist（manifest 登记 26） | launchd | `launchctl bootstrap` + manifest 登记 | S5；未登记 3 个（ledger-view / bdms.server / gateway）须豁免或登记（详见 research/07-existing-assets-audit.md §F） |
| 配置 | `~/.openclaw/openclaw.json` | 1 | 配置 | 官方 backup（脱敏快照 + 漂移检测） | S2 |
| 状态库 | `~/.openclaw/*.db` | 实测若干 | 运行时 | 官方 backup | S2 |
| 凭据 | `~/.openclaw/secrets/` + keychain | 槽位制 | — | **零凭据**，只槽位清单 | S6 人工重放 |

> **lockfile 需扩展**：现 schema v1 仅 runtime/architecture/adr_set/components/skills/credentials_slots 6 段；B3 要求补 **plugins / mcp / 模型路由 / plist 指纹** 段（W4 随 manifest 生成同步）。

---

## 3. system-manifest（应然态清单）

> **问题**：无系统级「应该有什么」的清单，漂移无法机器发现（缺口 G2）。
> **方案**：扩展 `capability_registry` 为**唯一资产模型**，system-manifest 作为其**生成视图**（D4），不新建第二份清单。

```yaml
# system-manifest.yaml（生成物，不手写）
schema: system-manifest/v1
generated_from: L2-infra/components/config/capability_registry.py
generated_at: <ts>
baseline:
  registry_sha: <registry.yaml blob sha>
  architecture_version: "8.0"
  adr_count: 41
components:
  - id: INFRA-KB-001
    name: knowledge-base
    layer: L2
    version: "1.2.0"
    maturity: L3  # W4 随 registry 扩展引入（现网暂无此字段，见 08 §4.5）
    lifecycle: stable
    path: L2-infra/components/knowledge-base
    health: L2-infra/components/knowledge-base/health.py
    scheduling: null
    portable: false
  # ... registry 全量 entry（计数实时生成，不手写）
credentials_slots:
  - name: TAVILY_API_KEY
    source: secret_store
    replay: "openclaw secrets store set TAVILY_API_KEY <value>"
  # ... 槽位清单（不含值）
scheduling:
  - name: oa-reconcile-daily
    plist: ~/Library/LaunchAgents/<id>.plist
    manifest: L0-install/manifest/system-assets.yaml
    guard: scheduler-guard
```

**Always**：manifest 由 `capability_registry.py --emit-manifest` 生成；手写 manifest 视为漂移。
**机器守卫**：日级 `manifest_reconcile`（registry ↔ manifest ↔ 磁盘三向对账），不一致即告警。

---

## 4. lockfile（版本指纹）

```yaml
# system-lock.yaml（生成物）
schema: system-lock/v1
generated_at: <ts>
runtime:
  openclaw: "2026.12.1"     # 实测版本（6a27c35，2027-01-01）
  node: "v26.14.0"
  python: "3.14"
architecture: "8.0"
adr_set: "41 files / 40 ids"
components:
  INFRA-KB-001: "1.2.0"
  # ...
skills: <registry 生成，实测 32（13/8/11）>
credentials_slots: 4
```

**用途**：复制时校验「源 ↔ 目标」环境差异；差异超阈值 → 提示风险，不静默继续。

---

## 5. fresh-machine runbook（复制步骤）

> 档位 A（人工执行，D1）先行；30 天真机演练后评估档位 B（一键 bootstrap）。

```mermaid
flowchart TB
  S0["0. 前置：空 macOS + 网络 + owner 凭据在手"] --> S1
  S1["1. 安装 OpenClaw（官方安装器）"] --> S2
  S2["2. clone workspace 仓（git clone）"] --> S3
  S3["3. 安装依赖（install.sh 六步流水线）"] --> S4
  S4["4. 恢复 state（openclaw backup restore）"] --> S5
  S5["5. 重放凭据（按槽位清单逐条）"] --> S6
  S6["6. 拉起调度（launchctl load + scheduler-guard 审计）"] --> S7
  S7["7. 健康探针全量（health.py × N）"] --> S8
  S8["8. 功能抽检（≥5 个核心场景）"] --> S9
  S9["9. 对账（manifest_reconcile + 资产清单校验）"] --> S10
  S10["10. 签字验收（≤120 min）"]
```

**Always**：每步留证据（命令 + 输出）；任一步失败即停，不跳步。
**Never**：复制包含凭据值；跳过健康探针直接宣布完成。

---

## 6. 凭据槽位清单（零凭据策略）

| 槽位 | 来源 | 重放命令 | 备注 |
|---|---|---|---|
| `TAVILY_API_KEY` | secret store | `openclaw secrets store set TAVILY_API_KEY <value>` | 调研/搜索 |
| `DEEPSEEK_API_KEY` | secret store | 同上 | 模型调用 |
| `LONGCAT_API_KEY` | secret store | 同上 | 模型调用 |
| `CODING_PLAN_API_KEY` | secret store | 同上 | 编码通道 |

**Always**：槽位清单进 manifest；复制包只含槽位 + 重放指引，**零凭据值**。
**Never**：凭据写进 git / 复制包 / markdown / 记忆（红线 C-02/C-04）。
**机器守卫**：`secret_scan.py`（step 0）扫暂存区明文；复制包打包前 `--strip-secrets` 校验。

---

## 7. 机器守卫集

| 守卫 | 频率 | 作用 |
|---|---|---|
| `manifest_reconcile` | 日级 | registry ↔ manifest ↔ 磁盘三向对账 |
| `architecture_link_check` | pre-commit | 文档集断链检测 |
| `adr_census` | pre-commit（**已有**：`kb_index.py --adr-audit`，不重复建设） | ADR 跨目录普查（短号撞号/双份声明） |
| `machine_feature_scan` | pre-commit | 机器特征硬编码扫描（绝对路径/主机名/用户名） |
| `scheduler-guard` | 日级 | 调度接线对账（orphan/unregistered） |
| `kb_index --validate` | pre-commit | 知识库 schema + 索引同步 |

> 全部挂 `asset_gate.py` 单一入口（继承 BUILD-RULES §四）。

---

## 8. 跨系统投影（中性层）

> 见总纲 §5 与 `03-l1-runtime-abstraction.md` §adapters。

```mermaid
flowchart LR
  A["AGENTS.md 中性总纲<br/>（规则单点）"] --> B["adapters/sync-adapters.py<br/>（幂等生成）"]
  B --> C["claude/CLAUDE.md<br/>@import"]
  B --> D["gemini/settings.json<br/>context.fileName"]
  B --> E["workbuddy/instructions.md<br/>自定义指令"]
  B --> F["cursor/rules/*.mdc"]
  B --> G["openai/skills/*.md"]
  SK[".agents/skills/<br/>层内 skills（实测 32）"] --> B
```

**能力差异**：capability profile 声明 + 优雅降级（**降级必披露**，禁静默）。机器门禁留 Git hooks 层（与运行时无关）。

---

## 9. restore drill + 可测场景（ATAM 六要素）

### 9.1 可测场景（验收 A1，每条六要素）

| # | 场景 | 来源 | 刺激 | 环境 | 工件 | 响应 | 响应度量 |
|---|---|---|---|---|---|---|---|
| S1 复制 | 操作者 | 新 macOS 空机 | 离线/首次 | runbook + 备份包 + 槽位清单 | 按 S0–S10 执行 | ≤120 min 且探针 100% 绿 |
| S2 漂移守卫 | 审计者 | 运行 `manifest_reconcile` | 日级 | registry + manifest + 磁盘 | 对账报告 | 漂移项 = 0（发现即阻断/告警） |
| S3 凭据重放 | 操作者 | 槽位清单 4 项 | 新环境 | secret store | 重放命令逐条 | 4/4 重放成功且 secret-scan 通过 |
| S4 restore drill | 操作者 | 隔离环境触发 | 季度 | drill 环境 | drill-report | ≤120 min + 探针全绿 + 趋势不劣化 |

### 9.2 演练硬承诺

- **首次 fresh-machine 盲跑**：**≤30 天（2027-01-31 前）**完成并提交 drill-report（验收 A4；不再用「Q1 2027」软口径）。
- **频率**：此后每季度一次（Q1 2027 首次 → 硬承诺 1/31 前）。
- **做法**：在隔离环境（VM/另一用户）按 runbook 完整复制 → 健康探针 → 功能抽检 → 记录耗时。
- **准出**：≤120 min + 探针全绿 + 耗时趋势不劣化。
- **产出**：`drill-report-<quarter>.md`（沉淀物，进经验库）。

---

## 10. 版本历史

| 版本 | 日期 | 变更 |
|---|---|---|
| v8.1 | 2027-01-02 | 架构全景图落盘化：`--emit-architecture-view --architecture-view-output`（标记区间替换，生成物不手工合并，幂等）；总纲 §2 图由生成器重出（W7-D） |
| v8.0 | 2027-01-01 | 初版：两树模型 + manifest/lockfile + runbook + 凭据槽位 + 守卫集 + 跨系统投影 + drill |
