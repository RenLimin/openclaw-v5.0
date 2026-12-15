# 系统级版本与变更统一规范 v1.1 设计概要

> 类型：L2 系统治理 / 规则体系
> 版本：v1.1.0
> 状态：已审核 / 已落地（owner 2026-12-15 审核通过，实施 6 步全部完成）
> 日期：2026-12-15
> 作者：Jerry（main 会话）
> 文件：/Users/bangcle/.openclaw/workspace/docs/architecture/DESIGN-OUTLINE-system-version-change-management-v1.1.md
> 关联：
> - `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` §5.4 资产变更四同步（纳入本规范并升级）
> - `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` §8.1-8.2 规则演进与版本历史（纳入本规范）
> - `docs/conventions/commit-and-config.md`（提交/凭据规范，本规范是其上位）
> - `docs/conventions/multi-session-build.md` §六（冲突防规则，本规范第 5 章将其机器化）
> - `L2-infra/components/config/capability-registry/registry.yaml`（资产版本唯一权威源）
> - `L2-infra/components/config/asset_gate.py`（机器门禁统一入口）
> - `L2-infra/components/config/safe_commit.py`（隔离 index 提交通道）
> - AGENTS.md 各红线条目（git index 共享、调试假象当事实等）

---

## 0. 问题陈述

### 现状：零散、脱节、靠自觉

系统里版本/变更相关的规则和机制**散在 8 个文件以上**，各管一段：

| 散落位置 | 管什么 | 缺口 |
|---|---|---|
| BUILD-RULES §5.4 | 资产变更「四同步」 | 只说了要同步，没说版本怎么 bump、谁来 bump、门禁怎么验 |
| BUILD-RULES §8.1-8.2 | 规则修改要「更新版本号+变更史+回链ADR」 | 仅适用于"规则"类文档，未推广到全部资产 |
| registry.yaml `version` 字段 | 资产版本号 | 普遍填 `version: 1`，与文档版本不一致、无强制校验 |
| commit-and-config §1.5 | 默认自行提交推送 | 只管提交授权，不管变更语义和版本 |
| multi-session §六 | 共享文件所有权/先读后写 | 纯约定，无机器门禁；多会话同改同文件会静默覆盖 |
| dev-standards | 开发标准 | 与提交/版本规则边界不清 |
| RUN-RULES | 运行应答规则 | 与版本/变更无交集但同属规范体系 |
| RULES-MAP | 规则地图（族 A/B/C） | 只有地图，没有统一执行层 |

**根因**：没有一个**系统级的上位规范**把"什么算变更 → 版本怎么跳 → 哪些产物要同步 → 门禁怎么验 → 多会话怎么防冲突"串起来。结果是每个组件自己理解、自己执行、质量靠作者自觉。

### 目标

建立**唯一权威、机器可执行**的系统级版本与变更统一规范，覆盖：

1. **版本管理**：统一语义化版本、版本号唯一权威源、版本三源一致；
2. **变更管理**：变更类型分类、变更触发的产物同步、变更的审计链、变更与资产生命周期的绑定；
3. **多会话防冲突**：作为变更管理的落地门禁——把"先读后写/冲突上报"从约定升级为 CAS 锁机制。

---

## 1. 核心概念与统一框架

### 1.0 业界最佳实践调研（2026-12-15，双源交叉验证）

> 依据 AGENTS 铁律：业界调研须覆盖官方文档 + 社区 + 开源方案。本设计综合以下权威源：

| 来源 | 关键实践 | 本规范吸收 |
|---|---|---|
| **SemVer 2.0.0 官方**（semver.org，经 GitWatchman/PkgPulse 等二次验证） | MAJOR/MINOR/PATCH 语义；0.x 阶段规则；"版本号是契约不是计数器" | §2.1 语义化版本裁剪 + §2.5 明确本系统初始版本从 1.0.0 起步（区别于 0.x 开发期） |
| **Conventional Commits 1.0.0**（spec 原文 + 社区批评文） | `feat`→MINOR、`fix`→PATCH、`BREAKING CHANGE:`/`!`→MAJOR；BREAKING-CHANGE 连字符等价 | §3.5 提交消息与变更类型联动（对齐官方映射） |
| **Keep a Changelog 1.0.0**（keepachangelog.com + 社区实践） | 为人类写非 git log；六分类（Added/Changed/Deprecated/Removed/Fixed/Security）；最新在前；ISO 日期；每个版本都有条目 | §3.3 CHANGELOG 格式升级：六分类 + Unreleased 段 + ISO 日期 + 最新在前 |
| **ITIL 4 变更管理**（变更类型 Standard/Normal/Emergency + RFC 流程） | 变更分类型、预定义审批策略、标准变更预授权、变更生命周期 RFC→评估→审批→实施→评审 | §3.1 变更分级 L1/L2/L3 对齐 ITIL Standard/Normal/Emergency 思想 + §4 变更执行 7 步法 |

**业界共识强调的几条，直接进规范**：

1. **版本号单一事实源（single source of truth）**——业界（SemVer/工具链）反复强调：版本只在一个地方定义，其余全部派生，绝不重复字符串。本规范对应：registry `version` 字段为唯一权威源（§2.2）。
2. **版本是契约，不是计数器**——大小与类型是不同轴；大改动若兼容仍是 MINOR，小改动若破坏仍是 MAJOR。本规范 §2.1 明示。
3. **changelog 面向人类**——raw git log 不是 changelog；每个版本必须有条目；分类固定。本规范 §3.3 采纳六分类。
4. **变更分级对应预授权**——低风险例行变更（Standard）可预授权免逐次审批，高风险（Normal/Emergency）需正式评估+审批。本规范 L1/L2/L3 正是此思想，且 L3 对齐 Emergency 的"事后评审"。
5. **CHANGELOG 与代码同次变更**——不要在发布日补 changelog，改代码那次就写。本规范 §3.3 强制。
6. **弃用必须有替代与时间表**——Keep a Changelog：每个 deprecation 要给替代品和移除版本。本规范 §3.4 纳入（MAJOR 迁移指引）。

### 1.1 三要素模型

任何系统内的可版本化对象（资产、文档、规则、配置）都同时有三个版本表达：

```
┌────────────┐       ┌──────────────┐       ┌──────────────┐
│  registry   │ ──►   │  文档/代码    │ ──►   │  文件名/标签  │
│  version    │       │  内版本声明   │       │  版本号       │
│ (唯一权威源) │       │ (人类可读)    │       │ (定位用)      │
└────────────┘       └──────────────┘       └──────────────┘
       │                      │                       │
       └────────────────── 三者必须一致 ──────────────┘
```

- **唯一权威源** = `registry.yaml` 中资产的 `version` 字段；
- **文档内版本声明** = 文件头部的 `> 版本：vX.Y` 或代码里的 `__version__`；
- **文件名版本** = 文件名中的 `-vX.Y`（文档类资产用，代码类资产用 git tag）。

三者不一致 = 版本漂移 = 门禁阻断。

### 1.2 变更=版本跃迁

**任何可感知的修改都是一次变更，对应一次版本跃迁。** 不是"改得大才算"，而是"改了就有语义，版本就要说话"。

变更类型 ↔ 版本位 ↔ 资产状态跃迁的映射：

| 变更类型 | 版本位 | 生命周期跃迁 | 例子 |
|---|---|---|---|
| **破坏性变更** (BREAKING) | MAJOR +1 | 通常伴生 lifecycle 状态迁移 | 接口契约改变、规范不向下兼容、数据格式升级需迁移 |
| **新增功能/章节** (FEATURE) | MINOR +1 | 常见于 DESIGN→BUILD→VERIFICATION 各阶段内的能力扩展 | 新增规则章节、新增能力、新增 API |
| **修复/勘误** (FIX) | PATCH +1 | 状态不变，仅修订 | 错别字、bug fix、措辞勘误、不改语义的澄清 |

### 1.3 变更审计链不可破

每次变更必须留下可追溯的审计链：**变更原因 → 设计文档 → 实现 → 验证 → registry 入册 → 版本号 → 提交记录**，环环相扣。

这是已有红线（"禁止把建设后内容回改进历史版本正文冒充当初设计"）的系统化表达。

---

## 2. 版本管理规范

### 2.1 语义化版本（裁剪适配文档+代码混合资产）

采用 SemVer 2.0 的裁剪版，版本号格式 `MAJOR.MINOR.PATCH`：

- **MAJOR**：破坏性变更，不向下兼容。旧版必须保留并存，不得就地覆盖。必须提供迁移指引。
- **MINOR**：向下兼容的新增功能/章节/能力。
- **PATCH**：向下兼容的修复/勘误，不改语义、不改接口、不改契约。

**初始版本**：新资产从 `v1.0.0` 起步（而非 `v0.x`），因为本系统所有入册资产默认即 production。

### 2.2 版本号唯一权威源

`registry.yaml` 中每个资产的 `version` 字段 = 该资产版本号的**唯一权威源**。

- 文档文件名版本、文档内版本声明、代码 `__version__` **必须**与 registry 对齐；
- 修改版本号必须**从 registry 发起**，其余位置作为派生表达同步更新；
- 任何一处与 registry 不一致即视为版本漂移，门禁阻断。

### 2.3 版本三源一致检查（增量门禁策略）

> owner 2026-12-15 指示：资产清理已做过一轮存量一致性梳理，不回头翻旧账。

| 场景 | 策略 | 理由 |
|---|---|---|
| 提交改动了版本化文档的版本号 / registry version | **阻断**（必须三源一致） | 增量强保证 |
| 提交未改任何版本号 | **不检查**（零摩擦） | 存量已清理，不翻旧账 |
| PATCH 级勘误（不改版本号） | 不检查，靠 git 历史追踪 | 符合 PATCH 定义 |

### 2.4 版本命名与文件组织

| 资产类型 | 版本位置 | 文件名 |
|---|---|---|
| 架构/规范文档 | 头部 `> 版本：vX.Y.Z` + registry | `<PREFIX>-<name>-vX.Y.md`（MAJOR.MINOR 在文件名，PATCH 仅在头部/registry） |
| 组件 DESIGN/VERIFICATION | 头部 + registry | 组件目录内 `DESIGN-vX.Y.md` |
| 代码/脚本 | `__version__` 或 `version.py` + registry | 不体现在文件名，靠 git tag 标记版本 |
| 规则/配置 | 头部 + registry + 变更史表格 | 同文档类 |
| ADR | 无版本号（单篇决策即事实，不可改） | `ADR-YYYY-MM-<id>-<title>.md` |

**为什么文件名只到 MINOR**：PATCH 级勘误频繁，每次改文件名会导致大量引用链断裂。PATCH 只在头部和 registry 体现，文件名保持稳定。这与你之前"文件名同步升级 v2.0"的要求不冲突——MAJOR/MINOR 升级时文件名同步，PATCH 不同步。

---

## 3. 变更管理规范

### 3.1 变更分类与触发

所有变更按影响面分三类，对应不同的同步与审批要求：

| 级别 | 定义 | 同步要求 | 审批 |
|---|---|---|---|
| **L1 局部变更** | 单资产内的 PATCH/MINOR，不影响其他资产契约 | 该资产的三源一致 + 自身测试 | 默认 owner 授权自行执行 |
| **L2 跨资产变更** | 改动影响 ≥2 个资产的接口/契约，或 MINOR 升级但有跨资产联动 | BUILD-RULES §5.4「四同步」（registry + inventory + 知识库索引 + 测试）+ 受影响资产一并 bump | 默认自行执行，需在变更史注明受影响范围 |
| **L3 系统级变更** | MAJOR 破坏性变更、根规则修改、架构级调整 | 四同步 + 所有受影响资产评估 + 迁移指引 + ADR（如属架构决策） | **必须** owner 拍板后执行 |

### 3.2 资产变更四同步（升级并固化）

将 BUILD-RULES §5.4 从"建议"升级为**强制门禁**（由 asset_gate 执行）：

1. **`registry.yaml` 本体** — 版本号、状态、描述同步更新；
2. **`docs/architecture/01-asset-inventory.md` 资产清单** — 生成器自动重算；
3. **`docs/knowledge-base/` 派生索引** — 如 capability_index 指纹，生成器自动重算；
4. **测试** — 回归用例 + 新增功能用例，全部通过。

L2/L3 变更在此基础上追加：受影响资产清单、迁移指引、ADR 回链。

### 3.3 变更历史的强制格式

所有版本化文档末尾必须有「变更历史」表格，格式统一：

```markdown
## 变更历史

| 版本 | 日期 | 变更摘要 | 关联 ADR / 任务 |
|---|---|---|---|
| v1.1.0 | 2026-12-15 | 新增 XX 功能 | / |
| v1.0.0 | 2026-12-01 | 初版 | ADR-202612-001 |
```

新增 `CHANGELOG.md` 作为系统级总变更日志（按版本聚合各资产变更），面向 owner 做全局变更视图。

### 3.4 变更与资产生命周期打通

版本跃迁嵌入 registry 既有 lifecycle 状态机：

```
DESIGN v1.0.0 ──建设完成──► BUILD v1.0.0 ──验证通过──► REGISTERED v1.0.0
   │             │                │             │              │
   │ MINOR       │ BREAKING       │ PATCH       │              │
   │ v1.1.0      │ v2.0.0         │ v1.0.1      │              │
```

- lifecycle 状态迁移（DESIGN→BUILD→REGISTERED→DEPRECATED）**不一定** bump 版本；
- 但每次版本 bump **必须**对应一次变更，且变更类型与版本位一致；
- 门禁：bump 版本时校验变更类型与版本位的匹配（如声明 BREAKING 却只 bump PATCH → 阻断）。

### 3.5 提交消息与变更类型的联动

commit message 的 `type` 字段（Conventional Commits）必须与变更类型对齐：

| commit type | 对应变更级别 | 版本位 |
|---|---|---|
| `feat` | 新增功能 | MINOR |
| `fix` | bug 修复 / 勘误 | PATCH |
| `feat!` / body 含 `BREAKING CHANGE:` | 破坏性变更 | MAJOR |
| `docs` | 文档改动（不改语义） | PATCH 或不 bump |
| `refactor` / `perf` / `test` / `chore` | 不改变对外行为 | 通常不 bump 版本 |

门禁：若 commit 含 `BREAKING CHANGE` 但 registry 版本未 bump MAJOR → 阻断。

---

## 4. 变更执行流程（端到端）

标准变更 7 步法（对齐 delivery-acceptance 7 步法的精神）：

| Step | 动作 | 产出 | 门禁 |
|---|---|---|---|
| 1 | 判断变更级别（L1/L2/L3）和对应版本位 | 变更类型 + 目标版本号 | 类型-版本位一致性检查 |
| 2 | 检查共享/关联资产，评估影响面 | 受影响资产清单 | L2/L3 必须有清单 |
| 3 | L3 变更先报 owner 拍板；L1/L2 默认授权 | owner 指令（L3 才需） | / |
| 4 | 实施（代码/文档/配置）+ 更新三源版本 | 修改后的产物 | 三源一致检查 |
| 5 | 执行测试与回归 | 测试全绿 | 测试门禁（已有） |
| 6 | 同步四产物（registry / inventory / 知识库 / 测试） | 四产物对齐 | 四同步门禁（asset_gate） |
| 7 | 提交（safe_commit 隔离 index）+ 推送 + 更新变更史 | 提交记录 | 提交格式 + fast-forward |

---

## 4.5 现有规范统一映射（owner 2026-12-15 指示）

> 把系统中散落的版本/变更/提交相关规范统一梳理、归入本规范体系，不重复建设、不推翻既有，只做归拢和上位化。

### 4.5.1 归拢策略

| 现有文件 | 现状 | 归拢动作 |
|---|---|---|
| **BUILD-RULES-asset-construction-v2.0.md** §5.4 四同步 | 建议级，散在建设规则 | **上位化**：四同步升级为强制门禁，规则引用指向本规范 §3.2 |
| **BUILD-RULES** §8.1-8.2 规则演进 | 仅规则类文档 | **泛化**：推广到全部资产，并入本规范 §2/§3 |
| **commit-and-config.md** §1.5 提交授权 | 只管提交 | **保留**：提交格式/凭据/授权仍归它管；版本语义由本规范 §3.5 补充 |
| **multi-session-build.md** §六 防冲突 | 纯约定 | **机器化**：升级为共享文件锁+CAS 门禁（本规范 §5） |
| **dev-standards.md** | 开发标准 | **保持独立**：管开发风格/代码质量，与本规范不重叠；仅交叉引用 |
| **RUN-RULES-agent-operation-v2.1.md** | 运行应答 | **保持独立**：管 Agent 反馈行为；版本语义不适用；仅交叉引用 |
| **RULES-MAP-system-norms-v1.0.md** | 规则地图 | **更新**：新增族 D「版本与变更管理」指向本规范 |
| **capability-registry/registry.yaml** | 版本字段普遍 version:1 | **激活**：成为版本唯一权威源，三源一致检查强制 |

### 4.5.2 新建/更新文件清单

| 动作 | 文件 | 内容 |
|---|---|---|
| 新建 | `docs/conventions/version-management.md` | **本规范的落地执行版**（精简、面向 agent 日常遵守，不含门禁实现细节） |
| 新建 | `CHANGELOG.md`（根目录） | 系统级总变更日志（Keep a Changelog 六分类格式） |
| 新建 | `L2-infra/components/config/shared-files.yaml` | 共享文件清单（S/A/B 分层） |
| 新建 | `L2-infra/components/config/shared_file_lock.py` | 编辑租约锁工具 |
| 更新 | `commit-and-config.md` | 增加共享文件提交通道 + 版本联动 commit type 说明 |
| 更新 | `multi-session-build.md` | §六 指向本规范 §5（机器化） |
| 更新 | `RULES-MAP-system-norms-v1.0.md` | 增加族 D 映射 |
| 更新 | `BUILD-RULES-asset-construction-v2.0.md` | §5.4/§8 引用本规范（上位） |
| 更新 | `asset_gate.py` | 增加版本三源一致、变更类型匹配、四同步强制门禁 |
| 更新 | `safe_commit.py` + pre-commit | 共享文件持锁 + CAS 校验 |

### 4.5.3 优先级关系（并入 RULES-MAP 族 D）

```
本规范（version-management.md） = 版本/变更唯一权威源
  ├─ 上位：BUILD-RULES（资产建设）/ commit-and-config（提交执行）
  └─ 下位：multi-session-build（多会话执行）/ dev-standards / RUN-RULES
```

冲突仲裁：版本/变更语义冲突时**以本规范为准**；执行细节冲突以对应执行规范（commit-and-config / multi-session）为准。

## 5. 多会话共享文件防冲突（变更管理的落地门禁）

> 把 multi-session §六 的「文件所有权 / 先读后写 / 冲突上报」从约定升级为机器可执行的机制。这是变更管理在"多会话并发编辑"场景下的具体落地。

### 5.1 根因（必须认清，否则方案会做错）

所有会话共用**一个物理工作目录**，同一文件磁盘上只有一份。两会话同改 F 时，后写者**写盘瞬间**就已覆盖先写者——发生在 git 之前，commit 门禁无法事后合并。

结论：不是"提交时检测合并"（数据早没了），而是**变更执行前必须串行化 + 基于最新版本变更（CAS）**，把 lost update 在写盘前挡掉。

### 5.2 共享文件清单（分层）

新增 `L2-infra/components/config/shared-files.yaml`，按并发概率分三层：

```yaml
# ====== S 层：必然并发（根身份/记忆/全局规范）======
- path: USER.md                  layer: S  mode: append-primary
- path: MEMORY.md                layer: S  mode: append-primary
- path: AGENTS.md                layer: S  mode: append-primary
- path: SOUL.md                  layer: S  mode: mixed
- path: IDENTITY.md              layer: S  mode: mixed
- path: DREAMS.md                layer: S  mode: append-primary
- path: docs/conventions/*.md    layer: S  mode: append-primary  # 通配
- path: CHANGELOG.md             layer: S  mode: append-primary  # 本规范新增

# ====== A 层：高频并发（架构/资产/注册表）======
- path: L2-infra/components/config/capability-registry/registry.yaml  layer: A  mode: structured
- path: docs/architecture/01-asset-inventory.md                       layer: A  mode: generated
- path: docs/architecture/00-system-architecture.md                   layer: A  mode: mixed
- path: docs/architecture/BUILD-RULES-*.md                            layer: A  mode: append-primary
- path: docs/architecture/RUN-RULES-*.md                              layer: A  mode: append-primary

# ====== B 层：中频（知识库索引等）======
- path: docs/knowledge-base/INDEX.md      layer: B  mode: generated
- path: docs/knowledge-base/README.md     layer: B  mode: append-primary
```

**不在清单里的文件**：默认属组件私有，按任务卡 `artifacts` 声明处理。组件 README 不纳入——归组件所有者，跨线同改概率极低。

### 5.3 机制：编辑租约锁 + CAS（乐观锁）

锁目录：`state/locks/`（遵循 state 命名空间隔离，`.gitignore` 排除，不入库）。

锁文件结构（v1.1.1 修正）：

```yaml
path: USER.md
lockToken: 7f3a9c1e2b8d4f06          # 一次性随机凭证（16 hex），release/refresh 必须携带
holderLabel: unknown-session:47867    # best-effort 留痕，不参与授权（见 §5.5）
baseBlob: <git rev-parse HEAD:USER.md，取锁时基线>
acquiredAt: 2026-12-15T14:00:00+08:00
exiresAt: 2026-12-15T14:05:00+08:00   # TTL 默认 5 分钟
```

规则：

1. 对共享文件执行变更前**必须取锁**，锁内记录 `baseBlob = HEAD:<file>`，同时生成随机 `lockToken`；
2. 文件被他人持锁且未过期 → 不得写盘，排队或上报主会话（对应 multi-session §六「冲突上报」）；
3. **提交时 CAS 校验**：锁内 `baseBlob` 必须 == 当前 `HEAD:<file>`，否则阻断（取锁后已被他线提交推进，工作树基于旧版）；
4. TTL 到期自动失效，允许接管但留痕；成功提交后由持有者凭 token 释放（或等 TTL）；
5. `release` / `refresh` 必须带正确的 `lockToken`，防止其他会话误释放他人锁。

### 5.4 便利工具

- `shared_file_lock.py acquire/release/refresh/status/check <path>`：锁生命周期全套子命令，同会话内 token 自动写入 `state/locks/<safe>.token`，release/refresh 免手敲；
- `append-safe <path> --text "..."`：S 层追加为主的文件，一键「取锁→读最新→追加」，锁保持到提交后释放；
- `check-staged`：pre-commit/safe_commit/CI 三通道统一入口，遍历暂存区共享文件逐一校验；
- 所有提交走同一套 `safe_commit.py` 隔离 index 通道，与现有提交流程不串。

### 5.5 机制边界（v1.1.1 实测修正，勿假设更多）

**实测发现**：OpenClaw exec **不向子进程注入会话标识变量**（OPENCLAW_SESSION_KEY/SESSION_KEY 均不存在），
所有会话调用都 fallback 成 `unknown-session`。原设计的「按会话名鉴权」无法实现——这不是代码 bug，是前提不成立。

因此锁的承诺范围明确为：

- ✅ **承诺**：TTL 时间窗软互斥（未过期他人 acquire 被拒）+ 提交时 CAS 基线比对（防 lost update 的真正底线）；
- ❌ **不承诺**：按会话的强所有权鉴权（token 在同 OS 用户下可读，仅减手敲，非强身份）；不承诺绝对防并发（极小窗口非原子，CAS 兜底）；不跨机器/跨仓库；
- **安全底线 = CAS，不是锁。** 锁的价值是「更早提醒、降低合并成本」，严格序列化做不到也没必要。

详见 `docs/conventions/version-management.md` §3.4。

---

## 6. 机器门禁总表（在哪里验、验什么、怎么拦）

所有检查统一挂在 `asset_gate.py`（已有资产统一门禁）扩展，不新建第二套门禁体系。

| 门禁项 | 触发条件 | 校验内容 | 通道 | 级别 |
|---|---|---|---|---|
| 版本三源一致 | 提交改动了任何版本号 | 文件名=文档内=registry | safe_commit / pre-commit / CI | 阻断 |
| 变更类型-版本位匹配 | commit 含 BREAKING 或 bump MAJOR | 声明类型与实际版本位一致 | safe_commit / pre-commit | 阻断 |
| 资产变更四同步 | 改动了 registry 资产 | inventory / 知识库索引 / 测试同步 | asset_gate | 阻断 |
| 共享文件持锁 | 提交命中 shared-files.yaml | 存在有效锁（TTL 内）；不验持有者（见 §5.5） | safe_commit / pre-commit | 阻断 |
| 共享文件 CAS | 提交命中共享文件且有锁 | baseBlob == HEAD:<file> | safe_commit / pre-commit | 阻断 |
| 变更史表格存在 | bump MINOR/MAJOR | 文档尾部有变更史表格且新增一行 | asset_gate | 阻断（文档类）/ 告警（代码类） |
| L3 变更 owner 审批 | MAJOR 或根规则修改 | 有 owner 指令可追溯 | 人工 / commit message 引用 | 建议级（先不强制机器化） |

**三通道同判原则**（沿用现有架构哲学）：`safe_commit`（隔离通道）、`pre-commit`（共享 index 通道）、CI（远端通道）三者跑同一套校验，结论必须一致。

---

## 7. 实施计划（6 步，✅ 已于 2026-12-15 全部落地）

每步独立可验证、独立提交推送（验证通过后按 commit-and-config §1.5 默认自行执行）。

1. **规范成文 + 现有规范统一映射（最低风险）**：
   - 新建 `docs/conventions/version-management.md`（落地执行版）
   - 新建根 `CHANGELOG.md`（六分类格式初始骨架）
   - 更新 BUILD-RULES §5.4/§8、commit-and-config、multi-session-build、RULES-MAP 引用指针（§4.5.2 表格所列更新项）
2. **版本三源一致门禁**：
   - 扩展 `asset_gate.py`：版本号改动时校验文件名=文档内=registry 三源一致
   - 单元测试：一致通过、不一致阻断、未改版本零拦截
3. **变更管理门禁**：
   - 变更类型-版本位匹配检查（BREAKING↔MAJOR 等）
   - 资产变更四同步检查（已有部分基础，补全为强制）
   - 变更史表格存在性检查（文档类 bump MINOR/MAJOR 时）
   - CHANGELOG Unreleased 段更新检查（文档类 bump 时）
4. **共享文件锁与 CAS**：
   - 新增 `shared-files.yaml`（S+A 层上线，B 层后置）
   - 新增 `shared_file_lock.py`（acquire/release/refresh/append-safe）
   - 扩展 `safe_commit.py` + pre-commit 两通道挂锁/CAS 校验
   - 单元测试：抢锁、CAS 漂移阻断、TTL 接管、普通文件零影响
5. **收口与入册**：
   - registry 入册本能力（L2 / scheduled: on_demand）
   - 资产清单 + 知识库索引自动更新
   - README / 使用说明
   - CHANGELOG 写入本规范 v1.0 首条记录
6. **回归验证**：全门禁跑通 + 存量零拦截确认（增量门禁不翻旧账）

---

## 8. 风险与约束

| 风险 | 缓解 |
|---|---|
| 门禁过多拖慢提交 | 仅在改动版本号/共享文件时触发，普通提交零额外开销；S 层用 append-safe 秒级完成 |
| agent 不取锁直接写盘 | 提交门禁兜底——无锁提交不进去；写盘覆盖可能发生但进不了版本库，强制走合并（CAS 为最终防线，见 §5.5） |
| 僵死锁 | TTL + holderLabel 留痕 + 接管留痕；持有者凭 token 释放或等 TTL 过期 |
| 三源一致误判 | 增量策略：不改版本号就不检查；只对 bump 触发，存量零摩擦 |
| 单一工作树物理限制 | 本方案是"串行化+快速失败"，不是"神奇合并"；彻底隔离需多 worktree，后续可选演进 |
| 规则太多记不住 | 机器门禁是主力，人不用记；人只需要知道"改共享文件用 append-safe / 改版本号会自动校验" |

**后续可选演进（不在本期）**：

1. `git worktree` 按会话物理隔离工作目录（改动大，单独立项）；
2. B 层共享文件纳入锁与门禁；
3. 任务卡 `artifacts` 含共享文件时启动自动预警；
4. L3 变更审批的机器化（commit 必须引用 owner 指令消息 ID）。

---

## 9. 验收标准

### 9.1 版本管理
- [x] `version-management.md` 成文，SemVer 裁剪 + 三源一致 + 变更等级定义清晰
- [x] 改动版本号时三源一致检查生效，不一致阻断
- [x] 存量未改版本次提交零拦截

### 9.2 变更管理
- [x] 资产变更四同步从建议升级为强制门禁
- [x] BREAKING ↔ MAJOR 匹配检查生效
- [x] bump MINOR/MAJOR 时变更史表格存在性检查生效（文档类）
- [x] `CHANGELOG.md` 存在且格式规范（六分类 + Unreleased + ISO 日期 + 最新在前）

### 9.3 现有规范统一映射
- [x] BUILD-RULES / commit-and-config / multi-session-build / RULES-MAP 四文件引用指针已更新，指向本规范
- [x] 无重复建设：旧规范中版本/变更语义内容已归拢，不留两套口径
- [x] RULES-MAP 新增族 D「版本与变更管理」

### 9.4 多会话防冲突
- [x] 两会话同改共享文件：第二者无锁或基线漂移时提交确定性阻断
- [x] `append-safe` 串行追加两线内容，最终都在、无丢失
- [x] 普通文件提交零变化（回归验证）
- [x] 僵死锁 TTL 接管可用且留痕
- [x] safe_commit / pre-commit 两通道判定一致

### 9.5 收口
- [x] 能力入 registry + 资产清单 + 知识库索引
- [x] 相关文档引用指针全部更新
- [x] 全门禁回归跑通，存量零拦截

---

## 变更历史

| 版本 | 日期 | 变更摘要 | 关联 |
|---|---|---|---|
| v1.1.0 | 2026-12-15 | **首次入库 + 落地定稿**：6 步实施计划全部完成（§7 标记 ✅，§9 验收 17/17 通过）；§5.3/5.5 锁模型按实测修正为 token 凭证（exec 无会话 env 注入，CAS 为安全底线）；文件名从 v1.0 升级 v1.1（MINOR：含业界最佳实践 + 规范统一映射）；状态「待审核」→「已落地」 | 落地提交 0d2c857…158eaba；config v1.1.1 |
| v1.0.0 | 2026-12-15 | 初版：以版本+变更为统一主框架的系统级规范；含三源一致、四同步升级、L1/L2/L3 变更分级（对齐 ITIL）、共享文件锁+CAS 门禁；**v1.1 迭代**：①吸收业界最佳实践（SemVer/Conventional Commits/Keep a Changelog/ITIL 四源）②新增 §4.5 现有规范统一映射（8 文件归拢）③CHANGELOG 升级六分类格式 ④实施计划扩为 6 步 | owner 指示：统一梳理现有规范 + 业界最佳实践优化 |
