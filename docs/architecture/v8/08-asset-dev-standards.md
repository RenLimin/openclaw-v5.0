# 08 · 资产开发规范（v8.0）

> **定位**：系统资产建设的**强制规范**。继承 v7.3 §7 与 `BUILD-RULES-asset-construction-v2.0.md`，
> 新增 8 条「经验硬规则」（来自 2026 年一年成败沉淀，调研 6；§4.4.1/§4.6/§4.7/§4.8 为 owner 2027-01-01 补充建议）。
> **权威分工**：本文件 = 架构层强制规范；`BUILD-RULES-v2.0.md` = 三支柱详细规则（不复制，引用）。
> **门禁**：本文件每条 Always 都有对应机器门禁（§5 门禁映射表）。

---

## 1. 文档清单（每个资产必备 5 份）

> 继承 v7.3 §7.1，未改动。

| # | 文档 | 简称 | 内容要求 | 审核人 |
|---|---|---|---|---|
| 1 | 产品需求文档 | **PRD** | 功能清单 + 验收标准 + 问题清单 + 用户故事 | Rex |
| 2 | 产品概要设计 | **DESIGN-OUTLINE** | 整体架构 + 模块划分 + 接口契约 + 数据流 | Rex |
| 3 | 产品详细设计 | **DESIGN-DETAIL** | 接口签名 + 数据模型 + 技术方案 + 逐模块定义 | Rex |
| 4 | 产品测试方案 | **VERIFICATION** | 单元/集成/E2E/性能 + **人工操作手册**（附录） | Rex |
| 5 | 产品操作手册 | **OPERATIONS** | 安装 + 启动 + 操作 + 故障排查 + FAQ | Rex |

**红线**（继承）：禁缺文档合并代码 · 禁先开发后补设计（追认仅限紧急修复）· 禁测试文档无人工手册 · 禁操作手册缺故障排查。

---

## 2. 开发流程（8 步交付物 × FDE 5 阶段门禁）

> 继承 v7.3 §7.2 与 BUILD-RULES v2.0 §一。**仲裁**：8 步 = 交付物模板；FDE 5 阶段 = 阶段门禁；互补不互斥。

| FDE 阶段 | 交付物 | 门禁 |
|---|---|---|
| 0 INTAKE（可选） | intake.md | owner：go / clarify / kill |
| 1 DISCOVERY | PRD + **三查记录** + **任务模式声明** | 0 未决项 + 可测 + 签字 |
| 2 DESIGN | DESIGN-OUTLINE + DESIGN-DETAIL + **六问自答** + ADR + acceptance.md | 双向追溯 + 简单性 + **sign-off** |
| 3 REVIEW | review.md（独立上下文逐条 met/gap/N/A） | 遗留 0 或书面接受 |
| 4 BUILD | IMPLEMENTATION-PLAN + 代码（按 Phase）+ **隔离提交** | pre-commit 0–13 全绿 |
| 5 VERIFY | VERIFICATION（含人工手册）+ OPERATIONS + **沉淀物** | 真实 HTTP/E2E + 证据 + owner 确认 |

**裁剪规则**（继承 BUILD-RULES §1.5）：低风险小改可合并 ①②、跳 ③（④⑤ 机器门禁不可省）；裁剪必须显式声明。

---

## 3. 任务模式矩阵（v8.0 新增 · 痛点 3）

> **问题**：FDE 是**建设流程骨架**，但不同性质的任务（调研/建设/运维/审计/迁移）执行方式全靠个人经验，没固化。
> **规则**：新任务启动时先**归模式**，再套对应模板。抽象层（FDE + Ontology + Harness）对所有模式一致，模式只是步骤展开方式不同。

| 模式 | 适用 | 标准步骤 | 强制交付物 | 门禁 |
|---|---|---|---|---|
| **建设型** | 新组件/新功能 | FDE 5 阶段 | PRD/DESIGN/VERIFICATION/OPERATIONS | 见 §2 |
| **调研型** | 新技术/方案评估 | 三查 → 多路并行调研 → 汇总 → 待拍板 | `discovery.md` + 来源清单 | 0 未决项 + 签字 |
| **运维型** | 故障/告警/迁移 | 告警 → 定位 → 处置 → 复盘 → 入经验库 | incident report + EXP 卡片 | 复盘入 KB |
| **审计型** | 资产盘点/合规 | 范围 → 三源对账 → 缺陷清单 → 整改建议 | audit report + 缺陷台账 | 对账口径三源一致 |
| **迁移型** | 数据/配置/资产搬迁 | 基线快照 → 模拟 → 执行 → 验证 → 回滚预案 | migration runbook | 回滚演练通过 |

**Always**：任务启动声明 `mode`（五选一）；无 mode 不得开工。
**机器门禁**：`tasks/in-progress/*/TASK.yml` 缺 `mode` 或 mode 不在白名单 → pre-commit 阻断；`tasks/_templates/` 五模式骨架。

---

## 4. 五条经验硬规则（v8.0 新增 · 调研 6 提炼）

### 4.1 资产三查前置（痛点 1）

> **问题**：新需求从头开始，不查已有资产/已试方案。
> **根因**：三查规则已存在（BUILD-RULES §1.2），但**未前置到任务启动**，靠自觉。

**Always**：任何新业务需求进入 DISCOVERY 前，必须完成三查并**写入 `discovery.md` 三查章节**：
1. 查 registry（`capability_registry.py --query <kw>` + `--list`）
2. 查知识库经验卡（`kb_index.py --require "task/<id>"` 返回 top-5 相关 EXP/ADR/资产）
3. 查 ADR（同主题决策）

**Never**：三查章节缺失或无任何资产引用的 discovery.md 进入 DESIGN。
**机器门禁**：`asset_prerequisite_check.py`（pre-commit step 14）扫描 discovery.md 三查章节 + ≥3 资产引用。

### 4.2 资产级版本 + 并行写隔离（痛点 2）

> **问题**：版本管理混乱；并行会话/任务造成提交冲突。
> **根因**：组件无独立版本字段；共享文件写无锁；共享 index 污染（红线 C-06）。

**Always**：
- 每个组件/skill 自带语义化版本（frontmatter `version`）；**组件版本 ≠ 仓库版本**（系统级版本 = 架构文档版本，资产级版本 = 组件 frontmatter）
- 所有共享写入（registry / 资产清单 / 架构文档 / AGENTS.md）走 `safe_commit.py`（隔离临时 index + 显式路径）
- 长任务改共享文件前取 `baseBlob` 锁；提交时 baseBlob 已变 → 停手汇报，不硬覆盖

**Never**：裸 `git add -A` / 裸 `git commit` / `git add -f` / 凭失真 `git status` 做 reset/checkout。
**机器门禁**：pre-commit step 15 `version_bump_check.py`（组件代码/文档变更但 version 未升 → 阻断）；`safe_commit.py --lock` 锁模式；共享文件 `.lock.<baseBlob>`。

### 4.3 执行方案固化 = 模式矩阵 + 模板（痛点 3）

见 §3。**Always**：抽象层一致（FDE/Ontology/Harness），步骤按模式展开；**Never**：同模式任务自由发挥步骤。

### 4.4 沉淀闭环（痛点 4）

> **问题**：成功/失败案例没沉淀（现有 EXP 卡片多为事后补，不是强制输出）。

**Always**：任务进入 `done` 前必须产出 ≥1 份沉淀物（按任务性质五选一）：
1. **EXP 成功经验卡** → `docs/knowledge-base/by-category/project-experience/correct/`
2. **ATT 失败尝试卡** → `docs/knowledge-base/by-category/project-experience/attempts/`（**v8.0 新增，见 §4.4.1**）
3. **ADR** → `docs/architecture/adr/`
4. **组件升级** → registry lifecycle 推进
5. **规则更新** → AGENTS.md / 架构文档对应节

**Never**：无沉淀物的任务归档（停在 `completed-no-lessons` 等待补沉淀）。
**机器门禁**：`task archive` 前置校验（引用 ≥1 新 EXP/ATT/ADR/组件升级/规则变更）；月度沉淀审计（归档任务沉淀缺失率 >20% 告警）；EXP/ATT 纳入 `kb_index` → 与 §4.1 三查形成「沉淀→检索→复用」闭环。

#### 4.4.1 ATT 失败尝试卡（v8.0 新增 · owner 建议 2）

> **问题**：同一类任务反复踩同一个坑（同类失败方案被反复尝试），因为知识库只收「成功经验」（`correct/`），失败过程无处可查。

**Always**：凡任务中**试过但放弃/失败的方案**，归档前写 1 张 ATT 卡，让后来者三查时直接命中「这条路不通」。

```markdown
---
id: ATT-YYYYMMDD-NNN
title: <能力/任务> — <失败方案一句话>
date: <ts>
tags: [<能力关键词>, failed-attempt]
capability: <对应能力，如 browser-e2e>   # 同能力归并键，三查按它命中
related: [EXP-…, ADR-…, 组件 id]
layers: [L2/L3/L4]
status: dead-end | superseded-by:<X> | reverted
---
# 失败尝试
## 试了什么 / 为什么试
## 失败现象（证据，非“感觉不行”）
## 根因
## 结论（dead-end 禁再试 / 已被 X 取代 / 何种条件可重试）
```

**三查必查 ATT**：§4.1 第②查（知识库）同时检 `correct/` 与 `attempts/`；命中同能力 `dead-end` 方案而任务仍要走同路 → DISCOVERY 必须书面说明「这次为何不同」，否则不得进 DESIGN。
**机器门禁**：`kb_index.py` 新增 `attempts/` 文档类型（schema 加 `capability` 归并键）；三查校验扫到 dead-end 关键词时提醒/阻断。

### 4.5 能力成熟度 5 级 + 重建禁令（痛点 5）

> **问题**：同类能力（如浏览器自动化）反复尝试、反复重建，没工程化交付。
> **根因**：无「做到什么程度算交付」的硬标准；无「已有实现禁止重做」的约束。

| 级 | 名称 | 硬验收标准 | registry |
|---|---|---|---|
| **L0** | 概念验证 PoC | 有 demo，跑通一次目标场景 | `lifecycle: draft` |
| **L1** | 可复用脚本 | 有 CLI + README，他人能跑 | `draft` + `maturity: l1` |
| **L2** | 工程化组件 | 测试覆盖 ≥80% + 错误处理 + 健康探针 | `draft` → 申请 `stable` |
| **L3** | 稳定资产 | owner 验收 + 持续运行 ≥30 天无 P0 | `lifecycle: stable` |
| **L4** | 跨系统可移植 | 中性层适配 + 跨系统验证 | `stable` + `portable: true` |

**Always**：升线必过对应 VERIFICATION 套件（L1→L2 跑测试+探针；L2→L3 跑 30 天稳定性统计）。
**Never**：同一能力已有 ≥L1 实现时新开任务「重做」——必须走「升级现有」路径；从零开始须先在 discovery.md 证明「现有方案为何不可复用」。
**机器门禁**：`kb_index --duplicate <keyword>` 同能力检测（命中 ≥L1 → 阻断新建）；registry `maturity` 字段 + 升级套件门禁。

### 4.6 Web UI 设计与点击级 E2E 强化（v8.0 新增 · owner 建议 3）

> **问题**：BDMS 等系统开发中，Web UI 设计与功能测试（模拟人工点击）一直是弱项。
> **现状核查**：底座已存在——`L2-infra/components/browser-automation`（**stable v1.1**：隔离 Chrome + CDP 9333 + 批处理会话复用）+ skill `web-ui-design` / `bdms-web-ui-design`。**不是从零造，是把底座升级到点击级 E2E 并强制验收门禁**（符合 §4.5 重建禁令）。

**升级路径（走「升级现有」，不新建）**：

| 能力 | 当前 | 目标（maturity） | 落点 |
|---|---|---|---|
| 隔离 Chrome/CDP 会话 | ✅ stable v1.1 | 保持 | browser-automation |
| 页面动作 DSL（点击/输入/等待/断言） | ❌ 缺 | **L2** | browser-automation 新增 `page_actions.py` |
| 选择器稳定策略（role/text/data-testid，禁易变 xpath） | ❌ 缺 | **L2** | DSL 内置优先级 |
| 点击级 E2E 套件（真实用户路径） | ⚠️ 零星 | **L2→L3** | 每个 Web 资产 `tests/e2e/` |
| 视觉回归（截图对比） | ⚠️ BUILD-RULES step 7 已要求 | 门禁化 | VERIFICATION 必附截图 |

**强制规则**：
- **Always**：含 Web UI 的资产，VERIFICATION 必须含**点击级 E2E**——模拟人工点击跑**真实用户路径**（登录→核心操作→断言结果），禁只用 API/TestClient 代替（继承 BUILD-RULES §6.2 铁律，升格为 Web 资产准出门禁）。
- **Always**：真实 HTTP + 真实浏览器（browser-automation CDP），禁 FastAPI TestClient 测 Cookie/访问控制/交互。
- **Always**：进度反馈类页面遵循进度条铁律（>10s 操作必有实时进度）。
- **Never**：用易变绝对 xpath/坐标当主选择器；E2E 无证据（命令+截图）不得宣称通过。
- **首个试点**：BDMS（owner 点名弱项）；跑通后抽象为 L2 通用能力回写 browser-automation。
- **机器门禁**：pre-commit 不拦（运行期），但 **VERIFY 阶段**校验 Web 资产 `tests/e2e/` 存在且证据齐全；`task archive` 无 e2e 证据阻断。

### 4.7 规则冲突识别与仲裁（v8.0 新增 · owner 建议 4）

> **问题**：规则散在 P0 身份宪法 / 架构总纲 / BUILD-RULES / RUN-RULES / RULES-MAP / AGENTS / 16 红线 / 各 skill，靠人脑记得住，冲突时不知听谁。
> **现状核查**：优先级与仲裁**逻辑已存在**（`RULES-MAP-system-norms-v1.0.md` §4：P0 > 安全红线 > 族C 工程纪律 > 族A 建设 > 族B 应答 > P3 技能；BUILD-RULES §8），但**无机器识别**。v8.0 = 继承优先级 + 补机器守卫。

**优先级序（继承，不重定）**：

```
P0 身份宪法
  > 安全/不可逆红线（C-01 客户端只读 · C-02 凭据 · C-03 客户数据）
  > 族C 工程纪律红线（C-04~C-08）
  > 族A 资产建设规则（BUILD-RULES + 机器门禁）
  > 族B 运行应答规则（RUN-RULES P1/P2）
  > P3 技能局部规则
```

**冲突仲裁 6 条**（继承 RULES-MAP §4，摘要）：安全/不可逆 > 一切流程 · 防数据损坏 > 效率便利 · 机器门禁判定 > 文档描述 · P1 通用 > P2 域特定 > P3 局部 · 同层冲突看更新日期+ADR · 判不了 escalate owner（不赌）。

**机器识别（v8.0 新增）**：
- **规则登记**：每条机器可执行规则有唯一 `rule_id` + `family`（A/B/C）+ `priority` + `authority`（权威文件）+ `machine_gate`（对应 hook），登记进规则登记表（registry 旁）。
- **`rule_conflict_check.py`**：① 同一行为被多规则约束且动作矛盾 → 报 conflict；② 文档规则与机器门禁实际行为不一致（「文档说拦、门禁没拦」）→ 报 drift；③ 规则无权威源/多权威源 → 报 dangling。
- **触发**：pre-commit（规则文件变更时）+ 月度审计；冲突输出「建议按优先级取 X，需 owner 确认」，**不自动改规则**。

**Always**：新增规则必须声明 family + priority + authority + machine_gate（继承 BUILD-RULES §8.1）；无登记的规则不具强制力。
**Never**：下位规则覆盖上位（如 skill 局部规则凌驾安全红线）；发现冲突就地静默忽略。

### 4.8 架构文档家族自适用（dogfooding，v8.0 新增 · owner 建议）

> **问题/担心**：架构文档及其家族的变更，会不会跳过它自己制定的变更管理规则？
> **核查结论**：部分守（00-system-architecture 在 shared-files A 层，必走 safe_commit + 锁；asset_gate step12/13 在跑），但有真缺口：L3「owner 拍板 + ADR」只是文字无机器强制；conventions/、RULES-MAP、REDLINES、v8 文档集不在锁清单；v7.3 只读基线无机器保护。

**架构文档家族范围**（本条款适用）：`docs/architecture/00-03*`、`BUILD-RULES*`、`RUN-RULES*`、`RULES-MAP*`、`INCIDENT-REDLINES*`、`docs/conventions/*`、v8 文档集 01–15、`AGENTS.md`。

**Always**：
- 该家族任何变更一律按 **L3 系统级变更**走（version-management §2.1）：FDE 对应阶段 + **owner sign-off + ADR + 迁移指引**；紧急修复走追认。
- 必须走 `safe_commit.py`（隔离 index）+ 共享文件锁/CAS；上述家族全部纳入 `shared-files.yaml` A 层。
- 每次变更必须有变更史表格（继承 step12）+ ADR 回链。
- **元规则自举**：`version-management.md` 自身的修改 = 最高门槛（owner + ADR），防「管规则的规则」被悄悄改。

**Never**：裸 git 改架构家族文件；不附 ADR/sign-off 落 L3 变更；就地覆盖只读历史基线（v7.3 仅放行「加迁移指针」一次白名单）。

**机器门禁**：新增 `architecture_change_gate.py`（step 16）——触达家族清单 → 校验关联 ADR id + sign-off 标记，缺则阻断；v7.3 基线目录默认拒写。

> **v8.0 自身即首个自适用样本**：W6 正式落位 `docs/architecture/` 前补 ADR + owner sign-off + 迁移指引。

---

## 5. 门禁映射表（规则 → 机器执行）

| 规则 | 门禁 | 状态 |
|---|---|---|
| §4.1 三查前置 | `asset_prerequisite_check.py`（step 14） | 待建 |
| §4.2 版本+隔离 | `version_bump_check.py`（step 15）+ `safe_commit.py --lock` | 待建 |
| §3 任务模式 | TASK.yml `mode` 白名单 | 待建 |
| §4.4 沉淀闭环 | `task archive` 前置校验 + 月度审计（含 ATT） | 待建 |
| §4.4.1 失败尝试 | `kb_index` 新增 `attempts/` 类型 + dead-end 命中检测 | 待建 |
| §4.5 成熟度 | `kb_index --duplicate` + registry `maturity` | 待建 |
| §4.6 Web 点击级 E2E | VERIFY 阶段 e2e 证据校验 + archive 阻断 | 待建（底座 stable v1.1） |
| §4.7 规则冲突 | `rule_conflict_check.py`（conflict/drift/dangling） | 待建 |
| §4.8 架构家族自适用 | `architecture_change_gate.py`（step 16：ADR+sign-off+基线保护）+ 扩 shared-files A 层 | 待建 |
| 已有（继承） | step 0–13（凭据/清单/KB/契约/防重/登记/自校验/生命周期/SKILL/生成物/UTC/调度） | ✅ 在跑 |

> **原则**（继承 BUILD-RULES §四）：规则必须转成机器门禁，能机器判的一律做成 hook/CI/状态机，禁止只停留在文档。

---

## 6. 命名规则（继承 v7.3 §7.4，2027-01-01 补回完整表）

### 6.1 目录 / 组件命名

| 层级 | 位置 | 规则 | 示例 |
|---|---|---|---|
| L2 | `L2-infra/components/<name>` | 全小写 kebab-case，名词性，基础设施能力 | `ai-knowledge-base` / `model-scheduling` |
| L3 | `L3-business/components/<name>` | 全小写 kebab-case，通用业务能力 | `contract-management` / `finance-engine` |
| L4 | `L4-proprietary/components/<name>` | 全小写 kebab-case；Bangcle 专有实例以 `bangcle-` 前缀 | `bangcle-contract` / `product-kb` |

规则：
- 一律 **kebab-case**（小写 + 连字符），不用下划线/驼峰/空格
- 名称用**名词/名词短语**，不带动词、版本号、公司名以外的限定词
- L4 专有实例默认加 `bangcle-` 前缀（历史命名如 `product-kb` 保留兼容）
- **L4 专家统一入口（skill）不强制 `bangcle-` 前缀**：`*-manager-expert` / `*-expert` 类统一入口属于 skill（位于 `L4-proprietary/skills/`），用于意图识别与路由协调；`product-manager-expert`（PME-001）、`contract-manager-expert`（CME-001）、`bangcle-project-manager-expert`（PJME-001）三种写法均合规（Rex 拍板，2026-10-30，方案 A）

### 6.2 组件编码（ID）

| 层级 | 前缀 | 格式 | 示例 |
|---|---|---|---|
| L2 | `INFRA-` | `<PREFIX><DOMAIN>-<NNN>` | `INFRA-KB-001` |
| L3 | 业务域缩写 | `<DOMAIN>-GEN-<NNN>` | `CLM-GEN-001` |
| L4 | 业务域缩写 | `<DOMAIN>-BANGCLE-<NNN>` | `CLM-BANGCLE-001` |

- 编码大写、连字符分隔；`GEN` = 通用（L3），`BANGCLE` = Bangcle 实例（L4）
- 历史编码（如 `SCA-001`、`ADR-018`）在原文档保留，新组件统一按本表

### 6.3 文档命名规范

| 类型 | 命名规则 | 示例 |
|------|---------|------|
| 需求 | `PRD-<topic>-<version>.md` | `PRD-v1.0.md` |
| 大纲 | `DESIGN-OUTLINE-<topic>-<version>.md` | `DESIGN-OUTLINE-v1.0.md` |
| 详细设计 | `DESIGN-DETAIL-<module>-<version>.md` | `DESIGN-DETAIL-CONTRACT-STATE-v1.0.md` |
| 测试方案 | `VERIFICATION-<topic>-<version>.md` | `VERIFICATION-v1.0.md` |
| 操作手册 | `OPERATIONS-<topic>-<version>.md` | `OPERATIONS-v1.0.md` |
| 开发计划 | `IMPLEMENTATION-PLAN-<version>.md` | `IMPLEMENTATION-PLAN-v1.0.md` |
| 验收报告 | `VERIFICATION-<phase>-<version>.md` | `VERIFICATION-Phase1-v1.0.md` |
| 变更记录 | `CHANGELOG-<topic>.md` | `CHANGELOG.md` |

- version 语义化：`v1.0` 起，小修订 `v1.1`，大版本 `v2.0`

### 6.4 Python 包 / 模块 / CLI 命名

| 对象 | 规则 | 示例 |
|---|---|---|
| Python 包目录 | snake_case | `contract_management/` |
| 模块文件 | snake_case | `state_machine.py` |
| CLI 命令 | 小写，组件简称 + `ctl` | `contractctl` |
| 类名 | PascalCase 名词 | `ContractService` |
| 常量 | UPPER_SNAKE | `MAX_RETRY` |

---

## 7. 操作手册模板（继承 v7.3 §7.5，未改动）

`OPERATIONS-*.md` 必含 6 章：① 安装与启动（依赖/步骤/命令/健康检查）② 操作指南（场景 + 预期 + 截图）③ 配置说明（路径 + 字段 + 默认值）④ 故障排查（症状→原因→解决 + 日志 + 错误码）⑤ FAQ ⑥ 附录（API/表结构/外部依赖）。

---

## 8. 临时产物约定（继承 v7.3 §7.4.5，未改动）

临时区：`analysis_output/` · `scripts/tmp/` · `tmp/` · `scratch/`；标记二选一（命名 / `.openclaw-temp.json`）；**未标记不删**，删除只用 `trash`；TTL 默认 7 天（中间数据）/30 天（台账）；清理走 cron `isolated` + dry-run。

---

## 9. 文档覆盖情况（继承 v7.3 §7.6）

33 个资产（2026-10-04 快照：L2 19 / L3 7 / L4 7）5 件套已补齐。**v8.0 起改为 registry 生成视图**（当前规模以 registry 为准，数字不手写），见 `01-asset-inventory.md`。

---

## 10. 版本历史

| 版本 | 日期 | 变更 |
|---|---|---|
| v8.0 | 2027-01-01 | 新增 §3 任务模式矩阵 + §4 八条经验硬规则（三查前置/版本隔离/模式固化/沉淀闭环[含 ATT]/成熟度5级/Web 点击级 E2E/规则冲突识别/架构家族自适用）+ §5 门禁映射；继承 v7.3 §7 与 BUILD-RULES v2.0 |
| v7.3 | 2026-12 | §7.2 开发流程仲裁（8 步 × FDE 5 阶段） |
