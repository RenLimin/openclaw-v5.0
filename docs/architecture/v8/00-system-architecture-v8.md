# 系统架构 v8.0（总纲）

> **定位**：本系统建设的**总纲领**——涵盖系统规则、系统资产、跨系统可移植契约。
> 本文是 v7.3 的**结构优化版**（非重建）：v7.3 全文保留为历史基线 `00-system-architecture.md`（只读）。
> **单一事实来源**：架构契约以本文为准；历史决策以 ADR 41 篇为准；资产以 registry 为准。
>
> **维护原则**：架构变了 → 改本文；架构决策变了 → 改本文 + 新增/更新 ADR；规则单点定义，投影不复制。
> **所有系统建设的起点**：任何资产/技能/文档设计与建设以本文为唯一起点（Rex 2027-01-01）。
> 2026-08-21 初始化 → 2026-08-24 运行时抽象 → v7.3 (2027-01-01 ADR 归并) → **v8.0 (2027-01-01 正式生产，W6 落位)**

---

## 0. 元信息

| 字段 | 值 |
|---|---|
| 文档版本 | **8.0**（2027-01-01 — 可移植总纲：薄总纲 + 文档集 + 中性投影；v7.3 降为历史基线） |
| 文档状态 | active |
| 决策状态 | 5 层架构锁定（ADR-012）；**41 篇 ADR accepted**（40 编号，023 双份）；L3 资产 5 件套完成；L4 组件已上线 |
| 历史基线 | `00-system-architecture.md`（v7.3，1568 行，只读，内容拆分至本版本文档集 01–13） |
| 配套文档 | 规则/规范家族权威源全表见 `07-cross-cutting.md §2`（含 conventions 6 篇 / AI-capability / RUN-RULES / RULES-MAP / REDLINES） |
| 运行时 cron | **以 launchctl / scheduler-guard 实查为准**；文档不固化易过时计数 |
| 待办 | 见 §8 演进路线（L3 完成；知识库自建系统 0/7 暂缓） |

---

## 1. 设计原则

| 原则 | 说明 |
|---|---|
| **分层自治** | 每层只依赖下层，禁止跨层调用 |
| **契约稳定** | 层间通过明确接口契约通信，契约变更走 ADR |
| **运行时抽象** | L2–L4 只依赖抽象契约，不绑定具体 Agent 运行时（ADR-012） |
| **适配隔离** | 运行时切换只改 L1 适配层，不影响上层 |
| **复用优先** | 专有业务从通用业务层继承，仅叠加专有规则 |
| **治理横切** | 安全/合规/可观测/成本/组织协作作为横切关注点贯穿所有层 |
| **演进可逆** | 扩展点允许演进，不破坏已有契约 |
| **单一来源** | 架构以本文为准；**数字不手写，手写不数字**（资产计数由 registry 生成） |
| **原生优先** | 运行时原生已有能力（并发/限流/队列/嵌套/会话），L2–L4 复用不重造 |
| **可移植优先**（v8.0 新增） | 规则单点定义、资产文件化、零机器特征硬编码；总纲可投影到多 AI 系统（§5） |

### 1.1 运行时选型原则

> AI Agent 运行时是**可变因素**，系统安装部署后由使用人指定。

| 原则 | 说明 |
|---|---|
| 安装时选型 | 安装完成后由使用人按业务需求选择运行时 |
| 最小契约 | 运行时只需满足 L1 抽象契约（§3），不要求功能对等 |
| 适配层隔离 | 每个运行时一个适配层，切换不影响 L2–L4 |
| 当前默认 | **OpenClaw**（2026-08-24），非唯一选项 |

**可选运行时**（示例）：OpenClaw ✅ 当前默认 · Claude Code 📋 · WorkBuddy 📋（v8.0 新增适配目标）· CrewAI 📋 · LangGraph 📋 · 自研 📋

> **跨系统事实源**：`AGENTS.md`（中性总纲）+ `.agents/skills/`（中性技能库）+ `adapters/`（入口生成器），见 §5。

### 1.2 开发状态标记

| 标记 | 含义 |
|---|---|
| 📐 | 设计态（纯设计文档） |
| 📋 | 架构预留（接口已定义，待落地） |
| 🚧 | 部分就绪（核心已有，部分待开发） |
| 🔨 | 开发中 |
| 🧪 | 测试中 |
| ✅ | 已上线 |
| 🗑️ | 已废弃（全仓统一图标） |

**registry 生命周期 ↔ 文档 emoji**：`draft` ↔ 📐📋🚧🔨🧪（未验收）· `stable` ↔ ✅ · `deprecated` ↔ 🗑️ · `archived` ↔ 无 emoji。
registry 合法值 `draft/stable/deprecated/archived`（`capability_registry.py`）；现网 106 stable / 8 deprecated / 2 draft / 0 archived。

### 1.3 原生优先原则（全局开发设计规范）

> 适用：**所有 L2/L3/L4 新功能、新组件、新机制设计**。详细手册：`docs/conventions/dev-standards.md`（三查 + 六问）。

| 场景 | 做法 |
|---|---|
| 运行时原生已有能力（并发/限流/队列/嵌套/会话生命周期） | **复用，不自己做** |
| 原生之上的编排/增量逻辑 | **自建，放合适层** |
| 不同运行时行为不一致 | **L1 适配层统一抽象** |
| 运行时完全没有 | **评估后自建**（最小变更） |

**新功能设计强制 Checklist**：① 查运行时原生 → ② 查现有 L2 资产 → ③ 查现有 L3/L4 资产 → ④ 确认职责边界 → ⑤ 确认分层位置 → ⑥ 确认可移植性。**不过 Checklist 不进入建设。**

### 1.4 建设方法论定位（FDE / Ontology / Harness）

> Rex 拍板（2027-01-01）：三者是**建设方法论**，不是架构层，承载与约束业务需求。

| 支柱 | 回答 | 权威源 |
|---|---|---|
| **FDE** | 怎么造（5 阶段门禁） | `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` |
| **Ontology** | 懂什么（MVBO 语义模型） | `docs/research/RESEARCH-ontology-enterprise-semantics-v1.0.md` |
| **Harness** | 怎么跑（可靠执行） | `docs/research/RESEARCH-harness-reliable-execution-v1.0.md` |

三者**不构成独立层**，作为横切约束作用于全部层；冲突优先级：P0 身份宪法 > 架构本文 > 方法论规则。

---

## 2. 系统全景（一页 canvas）

> **本节兑现「结构清晰可见」**——一图纵览 4 层 + 横切 + 外部依赖 + 复制边界。
> 细节见文档集 01–06；契约见 §3；可移植见 §5；资产见 §6。
> ⚠️ **生成视图（B4 决策）**：本图为**手工重绘占位**（2027-01-01 落位，与设计稿一致）；W4 起由 `capability_registry.py --emit-architecture-view` 生成（不手画），生成后图注标生成命令 + 时间 + registry sha。

```mermaid
flowchart TB
  subgraph EXT["外部通道 / 依赖"]
    CH["消息通道<br/>WebChat·WeCom·Telegram…"]
    SVC["外部服务<br/>OA·GitHub·Tavily…"]
  end

  subgraph L4["L4 专有业务层（运行时无关）"]
    L4A["BDMS·合同审批<br/>FIN-L4·OCR…"]
  end
  subgraph L3["L3 通用业务层（运行时无关）"]
    L3A["DMS·PPT·模型调度<br/>技能治理…"]
  end
  subgraph L2["L2 基础设施层（只依赖 L1 契约）"]
    L2A["组件群<br/>registry·KB·backup<br/>config·scheduler…"]
  end
  subgraph L1["L1 运行时抽象层（最小契约）"]
    L1A["adapter·config·health<br/>+ adapters/ 适配槽生成器"]
  end
  subgraph L0["L0 系统安装层"]
    L0A["install 六步流水线<br/>manifest·契约测试"]
  end

  CH --> L1
  L4 --> L3 --> L2 --> L1 --> L0
  L2 -.只读.-> SVC

  subgraph X["横切关注点"]
    XC["安全·合规·可观测·成本<br/>知识管理·Prompt治理·建设方法论"]
  end
  XC -.贯穿.-> L4 & L3 & L2 & L1 & L0
```

**读图**：主链 `L4→L3→L2→L1→L0` 单向逐层（禁跨层/反向）；外部通道只进 L1；外部服务由 L2 只读调用；横切贯穿全层。

---

## 3. 分层契约（4 层 + 安装层）

> 只留契约表，细节下沉文档集（01–06）。

### 3.1 调用关系

```
L4 → L3 → L2 → L1 → L0    (允许)
L4 → L2 / L1 / L0         (禁止 — 跨层)
L3 → L4                   (禁止 — 反向)
L1 → 任何上层              (禁止 — 反向)
```

### 3.2 各层契约摘要

| 层 | 职责 | 契约 / 关键资产 | 文档 |
|---|---|---|---|
| **L0 安装** | 0→1 安装、运行时选型、环境验证 | 六步流水线 · 契约测试 · `L0-install/manifest/` | `02-l0-installation.md` |
| **L1 运行时抽象** | 最小能力契约 + 适配隔离 | adapter/config/health · **adapters/ 适配槽生成器**（v8.0 新增） | `03-l1-runtime-abstraction.md` |
| **L2 基础设施** | 自定义组件/系统资产 | registry · KB 工具链 · backup · config · scheduler-guard | `04-l2-infrastructure.md` |
| **L3 通用业务** | 跨场景通用能力 | DMS · PPT · 模型调度 · 技能治理 | `05-l3-generic-business.md` |
| **L4 专有业务** | 继承 L3 + 专有规则 | BDMS · 合同审批 · FIN-L4 · OCR | `06-l4-proprietary-business.md` |

### 3.3 运行时契约边界

| 边界 | 内容 |
|---|---|
| **可控** | L0–L4 分层、L1 抽象接口、L2–L4 组件实现、横切治理 |
| **不可控** | 运行时内部（并发/限流/队列/会话实现）、外部通道协议、外部服务行为 |
| **扩展点** | 新运行时 = 新适配层；新组件 = 按层归位；新通道 = L1 接入 |
| **工具策略** | 三态（allow/deny/ask）+ 最小授权；外部 CLI 绝对路径兜底 |
| **统一错误契约** | 结构化错误信封（code/message/stage/evidence），不抛裸异常 |

### 3.4 逻辑层 ↔ 文档 ↔ 资产归属图谱（防跨边界/资产冲突）

> **本节回应「后续开发不跨边界、不冲突」**：每个逻辑层归一篇文档、归一批资产目录；新资产先在图上定位，再开工。
> **机器可判**：registry 每个 entry 强制 `layer` + `domain` + `path`，跨层引用由 08 §4.5 成熟度门禁与 layer 校验拦截。
> ⚠️ **生成视图（B4 决策）**：本归属图谱与 §2 同为**手工重绘占位**（2027-01-01 落位）；W4 起由 `capability_registry.py --emit-architecture-view` 生成（图内不手写组件数）。

```mermaid
flowchart TB
  subgraph DOC["v8.0 文档集（每层一篇权威文档）"]
    D02["02 L0 安装"]
    D03["03 L1 运行时抽象"]
    D04["04 L2 基础设施"]
    D05["05 L3 通用业务"]
    D06["06 L4 专有业务"]
  end

  subgraph ASSET["资产目录（物理归属，禁跨层放）"]
    A02["L0-install/<br/>registry·manifest·contract"]
    A03["L1_runtime/<br/>adapters/ + 5 横切组件"]
    A04["L2-infra/components/<br/>基础设施组件群（含 browser-automation）"]
    A05["L3-business/components/<br/>通用业务组件群"]
    A06["L4-proprietary/<br/>专有组件 + 专家 skill（计数由 registry 生成）"]
  end

  subgraph ENTRY["新资产入口校验（开工前）"]
    Q1{"registry --query<br/>同能力已存在?"}
    Q2{"layer/domain<br/>归属明确?"}
  end

  D02 -.权威.-> A02
  D03 -.权威.-> A03
  D04 -.权威.-> A04
  D05 -.权威.-> A05
  D06 -.权威.-> A06

  A06 -->|继承/复用| A05 --> A04 --> A03 --> A02
  Q1 -->|≥L1 已存在: 升级,禁重做| A04
  Q1 -->|不存在| Q2 -->|按层归位| A02
```

**读图三条铁律**：
1. **一个资产只归一层一目录**（registry `layer` 单值）；拿不准层级 → 停，回 ADR-001 + 问 owner，不猜。
2. **依赖只许向下**（L4→L3→L2→L1→L0）；跨层/反向引用在 REVIEW 阶段判不合格。
3. **同能力已 ≥L1 → 走「升级现有」**（见 08 §4.5 成熟度门禁），不得新开目录重做。

> 各层资产的完整清单（随 registry 实时生成，不在此手写计数）：`01-asset-inventory.md`。

---

## 4. 横切关注点

| 关注点 | 机制 | 权威源 |
|---|---|---|
| 安全 | 凭据零入库 · 只读红线 · 明文扫描门禁 | `INCIDENT-REDLINES-index-v1.0.md` C-01/02/03 |
| 合规 | 客户数据不入库 · force-add 门禁 | 同上 C-03 |
| 可观测 | 健康探针 · 错误扫描 · 水位预警（cron isolated） | L2 组件 |
| 成本 | 模型调度 · 用量统计 | L3 model-scheduling |
| 知识管理 | Markdown 源真相 + 索引可重建 | `docs/knowledge-base/README.md` |
| Prompt 治理 | P0–P3 纵切层（ADR-035/039） | ADR 41 篇 |
| 建设方法论 | FDE / Ontology / Harness | §1.4 |
| **可移植**（v8.0） | 两树复制 · manifest · 中性投影 | `14-portability.md` |
| **工程纪律**（v8.0） | 16 红线（S/A/B 三级） | `13-lessons-index.md` |
| **规则冲突治理**（v8.0） | 优先级仲裁（P0>安全>C>A>B>P3）+ 机器识别 `rule_conflict_check` | `RULES-MAP-v1.0` §4 · 见 08 §4.7 |

---

## 5. 可移植性设计（v8.0 核心新增）

> **目标**：系统可随时/简单/完整复制、优化、迭代；跨 AI 系统（OpenClaw/WorkBuddy/OpenAI…）规则与操作一致。
> 完整设计见 `14-portability.md`。

### 5.1 三层可移植结构

```
① 总纲层（本文 + 文档集 01–15）        ← 规则/契约/资产单点定义
② 中性投影层（AGENTS.md + .agents/skills/ + adapters/）  ← 跨系统投影，不复制
③ 复制编排层（两树 backup/restore + manifest + runbook） ← 官方原语封装
```

### 5.2 六大可移植机制

| 机制 | 内容 |
|---|---|
| **两树复制** | workspace(git) + state(~/.openclaw) 统一 backup/restore 编排（不自研同步器） |
| **system-manifest** | 应然态清单（registry 视图）+ lockfile（版本指纹），日级对账 |
| **中性总纲** | `AGENTS.md` = 本文的跨系统投影；规则单点，各系统入口生成 |
| **中性技能库** | `.agents/skills/` 标准六字段；各层 skill 私有字段收敛进 metadata |
| **适配槽生成器** | `adapters/sync-adapters.py` 幂等生成各系统入口（Claude/Gemini/WorkBuddy/Cursor/OpenAI） |
| **复制验收** | fresh-machine runbook（≤120min）+ 健康探针 + 季度 restore drill |

### 5.3 能力差异与降级

能力探针 + capability profile 声明；不支持的能力**优雅降级且必披露**（禁静默）。机器门禁（pre-commit/scheduler-guard）留 Git hooks 层——与运行时无关，天然跨系统。

---

## 6. 资产与规则索引

> **数字不手写**：以下全部计数/清单由 registry/脚本实时生成，文档只留权威源与生成命令；快照值见 `research/07-existing-assets-audit.md`（2027-01-01）。

| 类别 | 权威源（生成） | 生成/校验命令 |
|---|---|---|
| 全部能力（组件/skill/脚本/文档混合 entry） | `L2-infra/components/config/capability-registry/registry.yaml` | `capability_registry.py --list/--validate` |
| 分层组件目录（L1 5 / L2 / L3 / L4） | registry `layer` 字段 + 磁盘对账 | `capability_registry.py --coverage` |
| 资产清单 | `docs/architecture/01-asset-inventory.md` | `gen_asset_inventory.py --check` |
| 架构决策 | `docs/architecture/adr/` | ADR 跨目录普查（门禁 step 3） |
| 经验卡片（成功 EXP + 失败 ATT） | `docs/knowledge-base/by-category/project-experience/{correct,attempts}/` | `kb_index.py --validate` |
| 事故红线 | `INCIDENT-REDLINES-index-v1.0.md`（16 条 S/A/B） | 事故驱动 |
| 机器门禁 | `asset_gate.py` 单一入口（pre-commit/safe_commit/CI） | 实际 step 以 asset_gate 为准 |
| 技能（仓内 → `.agents/skills/` 投影） | 各层 `skills/` | adapters 生成 |
| 运行时/部署资产 | `L0-install/manifest/`（system-assets / deployment-map） | 安装层 |
| 调度 | 28 plist ↔ `scheduler-guard/manifest.yaml` 对账 | `scheduler-guard/audit.py` |

---

## 7. 决策记录

**41 篇 ADR accepted**（40 编号，`ADR-202609-023` 权威稿+组件副本双份）。索引见 `docs/architecture/adr/` 与 `10-decision-records.md`。

关键决策（近期）：ADR-001 分层 · ADR-012 运行时抽象 · ADR-035/039 Prompt 治理 · ADR-037 L0 Gateway 移交运行时 · ADR-040 ADR 权威目录。

---

## 8. 演进路线

| 阶段 | 状态 | 内容 |
|---|---|---|
| 一：基座搭建 | ✅ 已上线（2026-08-21~24） | 4 层架构 · registry · 知识库工具链 |
| 二：业务能力沉淀 | 🚧 进行中 | L4 已启动；L3 完成 |
| 三：自建知识库系统 | 📋 暂缓 | 触发条件 0/7（ADR-202608-003） |
| 四：企业级治理 | 📋 规划中 | 治理/可观测/成本 |
| **五：可移植化**（v8.0 新增） | 🚧 当前 | 中性层 + 复制编排 + 机器守卫 |

> 详细见 `09-evolution-roadmap.md`（修正过时计数）。

---

## 9. 依赖与发布

- **强依赖**：OpenClaw（运行时）· Python 3.14（cron 环境用绝对路径）· git
- **选型边界**：运行时可变（ADR-012）· 不绑定云厂商 · 不锁死模型
- **发布**：组件级 SemVer；架构文档变更走 §10 规则
- **状态回写**：每次迭代更新 §1.2 状态 + 版本号/日期

### 9.1 运行时服务管理（继承 v7.3 §9.1.1，REVIEW M2 补回）

> 运行时以系统服务方式启动，通过 LaunchAgent(macOS) 或 systemd(Linux) 管理。

**当前服务**（实测）：运行时核心服务 ✅ 运行中 · 监听 loopback · 不可动；调度类服务（28 plist，manifest 登记 26）见 `14-portability.md §2.1`。

**治理规则（强制）**：
1. 新增任何系统服务必须同步登记到本节 + `scheduler-guard/manifest.yaml`（C-11）
2. 清理 workspace 目录时必须同步停用对应服务
3. 监听地址默认绑 `127.0.0.1`；全网卡暴露需显式理由

### 9.2 选型边界（继承 v7.3 §9.2）

| 类别 | 可选 | 不可选 |
|---|---|---|
| Agent 运行时 | OpenClaw / Claude Code / CrewAI / LangGraph / 自研 | 不满足 L1 最小契约的运行时 |
| 知识库系统 | Markdown + frontmatter（当前）/ 自建系统（演进） | 强依赖单一外部 SaaS |
| 凭据管理 | SecretRef(env/file/exec) | 硬编码到 markdown |
| 工具来源 | 运行时 built-in + approved plugins | 绕过 L1 抽象层 |

---

## 10. 架构文档变更规则

1. 架构变更 → 改本文 + 文档集对应篇
2. 决策变更 → 新增/更新 ADR（编号不可变，撞号用 canonical/copy_of）
3. v7.3（`00-system-architecture.md`）为**只读历史基线**，不再更新
4. 本文与文档集冲突时以本文为准；本文与 ADR 冲突时以 ADR 为准（决策层更高）

---

## 11. 术语表

| 术语 | 含义 |
|---|---|
| L0–L4 | 安装/运行时抽象/基础设施/通用业务/专有业务层 |
| FDE | 5 阶段门禁建设流程（DISCOVERY→DESIGN→REVIEW→BUILD→VERIFY） |
| Ontology | 业务语义模型（MVBO 五要素） |
| Harness | 运行可靠性（检查点/幂等/审批中断/trace/调度对账） |
| ADR | 架构决策记录（编号不可变身份） |
| registry | 能力注册表（唯一资产模型） |
| 中性总纲 | `AGENTS.md`，跨系统规则投影 |
| 适配槽 | `adapters/`，每 AI 系统入口文件生成器 |
| capability profile | 能力声明（用于跨系统降级） |

> 完整术语见 `11-glossary.md`。

---

## 12. 变更历史

| 版本 | 日期 | 变更 |
|---|---|---|
| 8.0 | 2027-01-01 | **可移植总纲**：薄总纲 + 文档集 + 中性投影；新增 §5 可移植设计、§2 一页 canvas、§3.4 层↔文档↔资产归属图谱、§4 规则冲突治理；v7.3 降历史基线 |
| 7.3 | 2027-01-01 | ADR 权威目录归并（41 篇/40 编号/023 双份）；§8 决策表补全；全库活引用改道 |
| 7.2 | 2026-12 | §7.2 开发流程仲裁（8 步交付物 × FDE 5 阶段） |
| 7.0 | 2026-10 | §1.4 建设方法论定位；§11 术语扩充；§14 问题索引 |
| — | 2026-08 | 初始化 → 运行时抽象范式 |

---

## 13. 相关文档（文档集导航）

| 文档 | 内容 |
|---|---|
| `01-layering-contract.md` | 分层契约（§2/§3 细节） |
| `02-l0-installation.md` | L0 安装层 |
| `03-l1-runtime-abstraction.md` | L1 运行时抽象 + **adapters 适配槽** |
| `04-l2-infrastructure.md` | L2 基础设施（组件清单 registry 生成） |
| `05-l3-generic-business.md` | L3 通用业务 |
| `06-l4-proprietary-business.md` | L4 专有业务 |
| `07-cross-cutting.md` | 横切关注点（§4 细节） |
| `08-asset-dev-standards.md` | 资产开发规范（FDE 8 步 × 5 阶段） |
| `09-evolution-roadmap.md` | 演进路线 |
| `10-decision-records.md` | 41 ADR 索引 |
| `11-glossary.md` | 术语表 |
| `12-change-history.md` | 变更历史 |
| `13-lessons-index.md` | 近一年问题沉淀（16 红线 + 6 根因） |
| `14-portability.md` | **可移植性完整设计** |
| `15-constitution.md` | **宪法条款**（S/A 级 8 红线升格） |
| `INCIDENT-REDLINES-index-v1.0.md`（同目录） | 事故红线全索引（B 级 8 条留此） |

> **外部权威源不复制**：版本/变更、提交、验收、Git 协作、多会话、AI 能力工程、运行应答、规则地图等主题的唯一权威文件，见 `07-cross-cutting.md §2`（规则/规范家族表）。

---

> **本总纲是纲，不是全部**。细节下沉文档集；规则单点定义；投影不复制；数字不手写。
