# 系统级技能设计大纲 v1.0 — 全资产评估·治理·整改技能体系

> 版本: v1.0 · 日期: 2027-01-01 · 状态: **DRAFT — 待 owner 评审 sign-off**
>
> 性质: **系统级（architecture-level）设计**，范围覆盖本系统**全部资产与文档**的技能化治理，
> 而非单个技能目录的局部设计。依 BUILD-RULES-asset-construction-v2.0 §8.2，
> 系统级设计大纲放 `docs/architecture/`，命名 `DESIGN-OUTLINE-<topic>-<version>.md`。
>
> 关联实现: `L2-infra/skills/custom-asset-assessment/`（首个子技能落地件）
> 取代: `L2-infra/skills/custom-asset-assessment/DESIGN-v1.0.md`（降为技能目录级追认记录，见 §9）

---

## 文档术语（Glossary）

> 本表是本文档及系统级设计文档的**编号/代码唯一解释源**；与 `docs/architecture/00-system-architecture.md`
> 冲突时以架构文档为准（架构文档为 SSOT，见 §0）。

### A. 架构分层（依 00-system-architecture §2）
| 编号 | 名称 | 含义 | 范围 |
|---|---|---|---|
| L0 | 系统安装层 | 0→1 安装 / 运行时选型 / 环境验证 | 安装流水线、适配层初始化 |
| L1 | 运行时抽象层 | Agent 运行时最小能力契约 | 适配层（当前 OpenClaw），可替换 |
| L2 | 基础设施层 | 自定义组件 / 系统资产 | components + skills（本文档主体） |
| L3 | 通用业务层 | 跨场景通用业务能力 | 继承 L2，运行时无关 |
| L4 | 专有业务层 | Bangcle 专有业务 | 继承 L3 + 专有规则 |

### B. 资产编码（依 00-system-architecture §7.4.2）
| 编号 | 格式 | 示例 |
|---|---|---|
| L2 组件 | `INFRA-<DOMAIN>-<NNN>` | `INFRA-KB-001` |
| L3 组件 | `<DOMAIN>-GEN-<NNN>` | `CLM-GEN-001` |
| L4 组件 | `<DOMAIN>-BANGCLE-<NNN>` | `CLM-BANGCLE-001` |

### C. 文档类型（依 00-system-architecture §7.4.3）
| 编号/类型 | 命名 | 示例 |
|---|---|---|
| 需求 | `PRD-<topic>-v<X.Y>.md` | `PRD-v1.0.md` |
| 系统级设计 | `DESIGN-OUTLINE-<topic>-v<X.Y>.md` | 本文档 |
| 组件级设计 | `DESIGN-DETAIL-<module>-v<X.Y>.md` / `DESIGN-v<X.Y>.md` | — |
| 验收 | `VERIFICATION-<topic>-v<X.Y>.md` | `VERIFICATION-v1.0.md` |
| 变更 | `CHANGELOG-<topic>.md` | — |

### D. 建设方法论（三支柱，依 BUILD-RULES v2.0 / RULES-MAP）
| 编号 | 名称 | 回答 | 定位 |
|---|---|---|---|
| FDE | 五阶段建设流程（INTAKE→DISCOVERY→DESIGN→REVIEW→BUILD→VERIFY） | 怎么造 | **方法论支柱**（约束建设顺序），非业务需求 |
| Ontology | 本体论五要素 MVBO（对象/关系/规则/动作/权限） | 懂什么 | **业务语义模型**，承载业务需求 |
| Harness | 可靠执行（检查点/幂等/审批中断/trace） | 怎么跑 | **运行可靠性**，非业务需求 |

### E. 规则族（依 RULES-MAP-system-norms-v1.0）
| 编号 | 名称 | 内容 |
|---|---|---|
| 族 A | 资产建设规则 | FDE / Ontology / Harness / registry / pre-commit |
| 族 B | 运行与应答规则 | P1 通用应答 / P2 域应答 / P3 技能层 |
| 族 C | 工程纪律 | 事故红线（路径假象/抽取假象/force-add/接线/git index…） |
| 族 D | 版本与变更管理 | 归档 / 变更链 |

### F. 应答契约层（依 RULES-MAP §0）
| 编号 | 名称 |
|---|---|
| P0 | 身份宪法（SOUL/IDENTITY/USER，最高优先级） |
| P1 | 通用应答契约 |
| P2 | 域应答契约 |
| P3 | 能力技能层（SKILL.md，只讲怎么做） |

### G. 编号集与治理维度
| 编号 | 含义 |
|---|---|
| LEV / V5 / V6 / V7 | 评估编号集（前缀稳定，提交/验收可引用） |
| R1–R7 | owner 决策项（2026-12-31 拍板） |
| ADR | 架构决策记录（Architecture Decision Record） |
| 治理 4 维 | 发现 / 登记 / 版本变更 / 归档 |
| 生命周期 | draft / stable / deprecated / archived（registry 强制四选一） |
| 加载优先级 1–7 | 官方 Skills 加载顺序（1 最高） |

---

## 0. 问题陈述

### 现状
> **起点声明**：本设计以 `docs/architecture/00-system-architecture.md` 为唯一起点（架构文档 §1「单一来源」原则：系统状态以架构文档为准）。
> FDE / Ontology / Harness 是**建设方法论支柱**（怎么造 / 懂什么 / 怎么跑），用于**承载与约束业务需求**，
> 不作为问题陈述的起点；问题从架构的**分层缺口与横切盲区**出发。

对照架构文档 L0-L4 与横切关注点，系统资产（组件/技能/文档/配置/调度/凭据元信息）的**技能化治理**存在以下缺口：

1. **技能设计分散（架构 §3.3 缺口）**：各技能有自己的 SKILL.md，但架构文档未给系统级技能设计源——
   分类法、加载顺序、分层归属、生命周期、命名规范散落各技能，新增技能靠自觉对齐。
2. **评估→整改未闭环为技能（架构 §4 横切缺口）**：每次全盘评估靠人工跑流程（报告 08→14），
   无固定技能承载"对照契约评估→编号整改→回填→归档"闭环；本轮已落地 `custom-asset-assessment`，但缺系统级设计。
3. **命名/生命周期/归档规则散落（架构 §7.4 已有命名，但门禁未成文）**：命名规范（R7/V6-5）与生命周期
   门禁（draft→stable）散在 BUILD-RULES 与 registry，未在系统级设计统一成文。
4. **文档覆盖不全（架构 §7.1 文档清单缺口）**：docs/ 535 文件、`docs/architecture/` 60+ 设计文档，
   无系统级术语表与技能化消费入口。

### 目标
以**一份系统级技能设计**统一回答（不改变架构分层，只填补架构文档未覆盖的技能化治理面）：
- 系统技能体系是什么、分几层、每层哪些技能、加载顺序与前置优先级如何；
- 全资产评估→整改→归档如何作为**可复用技能**闭环（而非一次性人工流程）；
- 命名、生命周期、门禁、归档的**统一规则**；
- 技能体系如何与既有组件（inventory/governor/registry）协作而不重复建设。

---

## 1. 整体架构

### 1.0 分类依据声明（回应"事实层/治理层/评估整改层按什么分"）

**两个正交视角，不可混为一谈**：

| 视角 | 分法 | 用途 | 权威源 |
|---|---|---|---|
| **架构分层** | L0-L4（安装/运行时抽象/基础设施/通用业务/专有业务）+ 横切关注点 | 回答"资产属于哪一层、调用关系" | `00-system-architecture.md` §2 |
| **治理职能** | 事实层 / 治理层 / 评估整改层 | 回答"资产在全生命周期治理中承担什么职能" | 本设计 §1.2 |

> 治理职能三层的**定义与范围**（本文档只给定义，不新建架构层）：
> - **事实层（Observe）**：只读采集"系统有什么"，零写、不判断、不处置。范围：inventory 引擎 + 三源扫描。
> - **治理层（Govern）**：运行态处置与门禁，dry-run 优先，执行清理/归位。范围：governor audit + `--apply`。
> - **评估整改层（Assess）**：对照契约判定符合性，产出编号整改方案，只写报告不执行清理。范围：assessment 工作流 + 归档。
>
> **与架构分层的映射**：三层治理职能**横跨** L2 基础设施层（资产所在层），不构成新层；
> 业务技能（L3/L4）可被事实层采集、被评估层审计，但不属治理族。

### 1.1 架构图（治理职能视角，叠加于 L0-L4）

```
┌─────────────────────────────────────────────────────────────┐
│  system-skill-governance 体系（本设计）                       │
│                                                             │
│  ┌──────────────┐   ┌──────────────┐   ┌─────────────────┐  │
│  │ 事实层        │   │ 治理层        │   │ 评估整改层       │  │
│  │ inventory    │   │ governor     │   │ custom-asset-   │  │
│  │ (A-K 盘点)   │   │ (L0-L3 闸门) │   │ assessment      │  │
│  └──────┬───────┘   └──────┬───────┘   │ (评估→方案→归档) │  │
│         │ 纯事实(零写)       │ 运行态处置 │ └───────┬─────────┘  │
│         └────────┬──────────┘           │         │            │
│                  ▼                      ▼         ▼            │
│          registry.yaml（能力台账 SSOT）  ←── 所有技能登记于此    │
│          docs/architecture/（系统级设计 SSOT）                  │
└─────────────────────────────────────────────────────────────┘
```

### 1.2 分层归属与加载顺序（依官方 Skills 规范 + ADR-012）

| 优先级 | 来源 | 本系统对应 |
|---|---|---|
| 1 最高 | Workspace skills | `L2-infra/skills/`（自建 L2 技能，13 个） |
| 2 | Project agent skills | `skills/` / `.agents/skills/`（按执行工作区） |
| 3 | Personal agent skills | `~/.agents/skills` |
| 4 | Managed/local | `<state-dir>/skills` |
| 5 | Workshop | `workshop-skills`（本系统禁用于治理技能） |
| 6 | Bundled/Custodian | 官方自带（arkcli-*、插件自带） |
| 7 最低 | Extra dirs / plugins | `skills.load.extraDirs` + 插件技能 |

**分层归属**（依 00-system-architecture §2，逐层依赖、禁跨层）：
- **L2 基础设施层**：13 技能（治理族 4 + 编排支撑 4 + 通用工具 5）——本设计主体
- **L3 通用业务层**：7 技能（bangcle-customer-profile 等，继承 L2）
- **L4 专有业务层**：11 技能（bangcle-ppt 等，绑定业务）

---

## 2. 块 1：技能体系与加载（Skills Taxonomy & Loading）

### 2.1 技能分类法（三轴）
| 轴 | 取值 | 说明 |
|---|---|---|
| 职能 | 治理族 / 编排支撑 / 通用工具 / 业务技能 | 治理族=本设计核心 |
| 层级 | L2 / L3 / L4 | 逐层依赖，禁跨层 |
| 生命周期 | draft / stable / deprecated / archived | registry 强制四选一 |

### 2.2 治理技能族（三段式单向依赖）
```
system-asset-inventory（纯事实·零写）
        │ 事实
        ▼
system-governor（运行态治理·dry-run→--apply）
        │ audit 回执（只读输入）
        ▼
custom-asset-assessment（契约评估→编号整改→回填→归档）
```
- **边界三条**：① assessment 不删不清，清理走 governor `--apply`；② governor 不做契约/原生优先判定；
  ③ inventory 永久零写。
- **依赖方向**：assessment `depends_on` inventory + registry；严禁反向。
- **登记**：registry notes 声明 `family: governance-skill-family` + `depends_on`（schema 不支持字段则 notes）。

### 2.3 加载与前置（依官方 Gating 规范）
- **Gating**：技能可声明 `requires.bins / requires.env / requires.config / os`——本体系 L2 治理技能
  统一声明 `requires.bins: [python3, git]`（自检/取证所需），缺依赖时技能不加载（fail-closed）。
- **分组发现**：官方支持 `skills/<group>/<skill>/SKILL.md` 分组；本体系 L2 技能按职能分组目录组织，
  `name` frontmatter 与目录名对齐（官方命名规则：小写字母/数字/连字符）。
- **注入 vs 按需**：治理技能默认 `disable-model-invocation: false`（常驻上下文），
  高频评估技能（custom-asset-assessment）保持可被模型调用。

---

## 3. 块 2：全资产评估→整改闭环（核心价值）

### 3.1 流程（SOP，固化 7 步）
```
步骤0 定位上一版(final) → 步骤1 基线快照(HEAD/status) → 步骤2 三源取证(inventory --json/--full-json)
→ 步骤3 机器复验(validate/coverage/lifecycle) → 步骤4 标尺对照(原生优先/治理4维/绑定度4级)
→ 步骤5 自洽性检查(标签矛盾/依赖/漂移) → 步骤6 产出报告(7节固定模板+A/B分栏+图谱+回填预留)
→ 步骤7 登记/回填/归档(仅 final 定稿 → archive/ASSESSMENT-vX.Y-*-final.md + INDEX)
```

### 3.2 固定输出模板（7 节，禁增删）
1. 梳理范围 2. 相关资产目录 3. 分析评估结果（3.1 A/B 分栏；3.3 图谱强制保留）
4. 整改方案 5. 执行顺序/波次 6. 执行结果回填（预留）7. 方法论自检

### 3.3 机器门禁（替代靠记性）
| 校验 | 命令 | 阈值 |
|---|---|---|
| 结构完整 | `self_test.sh` | exit 0（SOP/模板/registry/归档范围） |
| 图谱继承 | self_test mermaid 节点 | 相邻版本偏差 ≤30% |
| 生命周期 | `--lifecycle --new-only` | 新增资产须 DESIGN |
| 登记覆盖 | `--validate` / `--coverage` | 100% |
| 归档范围 | self_test | 仅 final 定稿，排除临时/测试/生成物 |

### 3.4 编号整改集
- 前缀稳定（LEV / V5 / V6 / V7…），提交/验收单可引用；
- A/B 分栏强制：A=实际提交 SHA 的已交付；B=未授权建议，严禁混栏。

---

## 4. 块 3：统一规则（命名·生命周期·归档）

### 4.1 全资产命名规范（R7 / V6-5 草案）
| 资产类型 | 规则 | 示例 |
|---|---|---|
| 技能 | `skill-<kebab>`，目录与 frontmatter name 对齐 | `skill-custom-asset-assessment` |
| 组件 | `<kebab>`，与技能入口共用时裸 id（双条目 notes 注明同源） | `system-governor` ↔ `skill-system-governor` |
| 系统级设计 | `DESIGN-OUTLINE-<topic>-v<X.Y>.md` / `DESIGN-DETAIL-<module>-v<X.Y>.md` → `docs/architecture/` | 本文档 |
| 组件级设计 | `DESIGN-v<X.Y>.md` / `VERIFICATION-v<X.Y>.md` → 组件目录 | `DESIGN-v1.0.md` |
| 模板 | `assets/<kebab>-v<X.Y>.md` | `assets/report-template-v1.0.md` |
| 评估报告 | `NN-<主题>-<YYYYMMDD>.md` | `14-…-20261231.md` |
| 归档定稿 | `ASSESSMENT-v<X.Y>-<YYYYMMDD-HHMM>-final.md` | `ASSESSMENT-v6.0-20261231-2355-final.md` |
| 门禁契约 | `<kebab>/release-gate.yaml` | `release-gate.yaml` |

### 4.2 生命周期门禁（FDE 两阶段，R5）
- **机器只到 validated**：DESIGN 存在 + self_test 通过 + 门禁全绿；
- **升 stable 仅 owner sign-off**：release-gate.yaml `fail_closed: true`；
- 缺 DESIGN / 仍 DRAFT / 无 VERIFICATION → 拒绝升 stable（fail-closed）。

### 4.3 归档规则（R2/R6）
- 仅收**正式 final 定稿**（完成 §6 回填 + 过门禁）→ `archive/ASSESSMENT-v<X.Y>-<…>-final.md` + INDEX；
- 临时/测试/生成物不入档；中间产物（如报告 12）用后经 owner 确认为临时文件再归档。

---

## 5. 与既有组件的关系（不重复建设）

| 组件 | 本体系职责 | 复用/委托 |
|---|---|---|
| system-asset-inventory | 事实数据源 | assessment 步骤 2 调用其引擎 |
| system-governor | 运行态治理/清理 | assessment 不执行清理，委托 governor `--apply` |
| capability-registry | 能力台账 + 门禁 | 所有技能登记于此，validate/coverage 兜底 |
| system-full-audit | 审计探针（P1-P6） | governor audit 委托；assessment 可选读回执 |
| scheduler-guard / archive-doc / temp-cleanup | 调度/归档/清理执行器 | 治理族底层，不重造 |

---

## 6. 实施计划（分 4 迭代）

| 迭代 | 内容 | 状态 |
|---|---|---|
| I1 | custom-asset-assessment 技能 BUILD 闭环（模板/self_test/release-gate/VERIFICATION） | ✅ 已交付（`904e9d59`/`e7febdb8`） |
| I2 | 本系统级 DESIGN-OUTLINE（本文档） | ✅ 本次产出，待评审 |
| I3 | V6-5 全资产命名规范存量套用（Wave3 人工） | ⏳ 待 owner 排期 |
| I4 | 治理族 registry 统一声明（family/depends_on 存量） | ⏳ Wave1 授权后 |

---

## 7. 风险与约束

| 风险 | 缓解 |
|---|---|
| 系统级文档与技能目录级文档双轨漂移 | 本文档 §9 明确取代关系；技能目录 DESIGN 降为追认记录 |
| 命名规范套用破坏存量（改名/重构） | Wave3 必须人工，逐项 owner 排期，禁批量自动 |
| 门禁误伤（DESIGN 移走后 --require-design 报缺） | registry `docs:` 字段兜底 + `_asset_docs_with_registry` 架构级路径支持 |
| 覆盖范围过大导致设计失焦 | 本文档只做体系级设计，子技能 DETAIL 另立 |

---

## 8. 验收标准

1. 系统级设计文档存在且结构合规（OUTLINE 0-9 章，`docs/architecture/`）；
2. registry 本技能条目 `docs:` 指向新文档，`--lifecycle --new-only` 通过；
3. 技能目录旧 DESIGN 标记取代关系，不产生门禁缺口；
4. self_test / validate / coverage 全绿（回归不破）；
5. 命名规范草案成文（§4.1），本技能首批遵循。

---

## 9. 取代与追溯

- **取代**：`L2-infra/skills/custom-asset-assessment/DESIGN-v1.0.md`（2026-12-31 追认设计，技能目录级）
  被本文档（系统级）取代；其 §2.2/§2.4/§2.5 三方对比与技能族全景内容**并入**本文档 §1/§2，
  决策记录（R1-R7）保留在技能目录级文档备查。
- **追溯链**：INTAKE（2026-12-31 Rex 评审五点）→ DESIGN（本文档 + 追认文档）→ BUILD（已交付）
  → VERIFY（VERIFICATION-v1.0.md 八用例 PASS）→ 本设计 sign-off 后升 stable。

---
**准出**：本系统级设计经 owner 评审 sign-off 后生效；技能目录级旧 DESIGN 标记取代；
registry 补 `docs:` 字段；后续全资产技能治理按本文档执行。
