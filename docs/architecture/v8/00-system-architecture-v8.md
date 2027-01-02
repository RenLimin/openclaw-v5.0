> ✅ **生成视图（B4 决策）**：本图由 `capability_registry.py --emit-architecture-view` 生成（2027-01-02，registry sha 46411257d8a9），不手画；重生成见 §2 末图注命令。

<!-- ARCH-VIEW:BEGIN -->

```mermaid
flowchart TB
  subgraph EXT["外部通道 / 依赖"]
    CH["消息通道<br/>WebChat·WeCom·Telegram…"]
    SVC["外部服务<br/>OA·GitHub·Tavily…"]
  end
  subgraph L4["L4（37 个 entry）"]
    L4_product-kb-embedding["本地按需 embedding（llama-server + embeddinggemma-300m）"]
    L4_bangcle-contract["合同智能审查（contractctl）"]
    L4_bangcle-ppt["Bangcle PPT 模板系统"]
    L4_bdms["BDMS 交付管理系统（Web + 数据库）"]
    L4_bdms-cockpit["交付经营驾驶舱（九级状态机/确收度/风险闭环/受控KPI/重点客户）"]
    L4_cissp-trainer["CISSP 训练器"]
    L4_customer-delivery-intelligence["客户交付智能工作流（CDI）"]
    L4_delivery-center["交付中心（采集器/月报/导出）"]
    L4_fin-l4["家庭个人理财 FIN-L4"]
    L4_office-contract["合同编制（contractctl，L4 持久化编排）"]
    L4_product-kb["产品知识库（查询 / 标的匹配 / OA 同步）"]
    L4_revenue-recognition["收入确认（v1）"]
    L4_more["…等 25 个"]
  end
  subgraph L3["L3（18 个 entry）"]
    L3_web-common["Web 通用（FastAPI 应用基座）"]
    L3_contract-approval["合同审批（L3 纯逻辑核心）"]
    L3_contract-management["合同管理（解析 / 审查 / 风险扫描 / 本体适配）"]
    L3_delivery-management-framework["交付管理框架（DMS CLI）"]
    L3_dms-framework["DMS 框架（成员/项目/Web UI）"]
    L3_finance-engine["财务引擎（记账/贷款/保险）"]
    L3_personal-health-engine["健康引擎（评分/生命体征）"]
    L3_personal-health-management["健康管理（档案/体检/仓储）"]
    L3_office-business["办公业务（模板/角色/知识库）"]
    L3_skill-bangcle-customer-profile["客户画像（skill）"]
    L3_skill-bangcle-obligation-summary["履约义务汇总（skill）"]
    L3_skill-bangcle-project-report["项目汇报材料（skill）"]
    L3_more["…等 6 个"]
  end
  subgraph L2["L2（62 个 entry）"]
    L2_ai-knowledge-base["AI 知识库（多 agent 实例 + 导入 + 业务本体 + 反馈回流）"]
    L2_backup["备份（SQLite 加密 / 官方全量）"]
    L2_browser-automation["浏览器自动化基础设施（隔离 Chrome 幂等管理 + 批处理会话复用）"]
    L2_config["配置管理（快照/审计/hook 安装/版本变更门禁）"]
    L2_context-guardian["上下文守护（插件）"]
    L2_feedback-guard["反馈规范守护（插件，RUN-RULES v2.1 §一·b 落地）"]
    L2_context-management["上下文管理（窗口探测 / 子代理守护 / 压缩健康门禁）"]
    L2_credentials["凭据管理（扫描 / 审计 / GitHub 同步）"]
    L2_delivery-quality["交付质量反馈（记录 / 评审）"]
    L2_gateway-safety["网关安全（安全重启 / 预检守卫）"]
    L2_knowledge-base["知识库（索引 / 检索 / 重建）"]
    L2_logs["日志收集（骨架，由 observability 代理）"]
    L2_more["…等 50 个"]
  end
  subgraph L1["L1（0 个 entry）"]
  end
  subgraph L0["L0（0 个 entry）"]
  end
  L4 --> L3
  L3 --> L2
  L2 --> L1
  L1 --> L0
  CH --> L1
  L2 -.只读.-> SVC
  subgraph X["横切关注点"]
    XC["安全·合规·可观测·成本<br/>知识管理·Prompt 治理·建设方法论"]
  end
  X -.贯穿.-> L4 & L3 & L2 & L1 & L0
```

 > 生成视图（registry 生成，不手画）：`capability_registry.py --emit-architecture-view`
 > 生成时间：2027-01-02 17:46 CST · registry sha：`46411257d8a9` · 层内 entry 数：117

<!-- ARCH-VIEW:END -->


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
> ✅ **归属图谱（B4 决策）**：图内**组件数不手写**（L4 计数由 registry 动态生成，见 §2 生成视图）；本图只画文档↔资产↔入口校验三类静态关系，属设计图，不随 registry 重绘。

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
