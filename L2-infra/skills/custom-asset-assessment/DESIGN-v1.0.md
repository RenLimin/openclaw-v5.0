# custom-asset-assessment 技能设计文档 (v1.0 — 已被系统级设计取代)

> **取代声明（2027-01-01）**：本文档为技能目录级**追认设计**（2026-12-31 建设顺序违规后补），
> 已被系统级设计 `docs/architecture/DESIGN-OUTLINE-system-skill-governance-v1.0.md` **取代**。
> 本文档保留作为：①追认违规记录；②R1–R7 owner 决策存档；③§2.2/§2.4/§2.5 三方对比与技能族全景的
> 技能目录级详版（系统级文档已并入其概要）。
> **系统级设计 sign-off 前，禁止任何后续建设改动**（FDE 硬门禁延续）。

---

## 0. TL;DR

- **是什么**：把「全盘梳理系统自定义资产 → 对照架构契约与 AI Agent 原生能力评估 → 产出编号整改方案」固化为可复用工作流（L2 治理技能）。
- **不重造盘点器**：编排复用 `system-asset-inventory` 引擎（`system_inventory.py`）与 `capability_registry.py` 门禁；本技能的增量价值是**评估框架、判定纪律、固定输出模板、轮次归档**。
- **当前状态**：SKILL.md v2（含 7 节固定模板 + 9 条红线）、REPORT-TEMPLATE.md、self_test.sh、报告 11/12/13 均已提交；**缺 DESIGN/VERIFICATION、registry lifecycle 仍为 stable（应回退 draft）**。
- **评审状态**：R1–R6 已于 2026-12-31 由 owner 全部拍板（见 §6 决策列）；三方系统级技能对比已补 §2.2；待 owner 最终 sign-off 后进入 BUILD。

---

## 1. 现状与约束

### 1.1 已建成的既有件（权威输入）
| 件 | 路径 | 说明 |
|---|---|---|
| SOP | `L2-infra/skills/custom-asset-assessment/SKILL.md` | 触发场景/分工/SOP 步骤 0-7/9 条红线/变更历史 |
| 模板 | `L2-infra/skills/custom-asset-assessment/REPORT-TEMPLATE.md` | 7 节输出骨架 |
| 自检 | `.../scripts/self_test.sh` | 非递归轻量探针（SOP 结构 + registry 条目 + 模板存在性） |
| 产物 | `reports/system-inventory/11、12、13` | 重评/方案报告；13 为固定模板合格版 |
| 归档 | `reports/system-inventory/archive/INDEX.md` | 轮次定稿索引（尚无 final 条目） |
| 登记 | `registry.yaml` id `skill-custom-asset-assessment`，**lifecycle=stable（存疑，见 §7）** | 176→177 entry、7 health 探针 |

### 1.2 当前缺口（对应 Rex 2026-12-31 五点）
1. 模板文件名 `REPORT-TEMPLATE.md` 过通用，不合仓内资产命名惯例。
2. 归档目录无**范围规则**（应只收正式定稿，排除临时/测试/生成物）。
3. 图谱靠人工记忆保留，**无机器校验**（11/12 曾丢图）。
4. 报告「已交付 vs 待执行」混栏风险仍在（13 已用 A/B 分栏，需固化进模板与红线）。
5. **建设顺序违规**：先建设后补设计，违反 FDE。

### 1.3 约束（仓内规则）
- 分层：L2-infra 治理域（ADR-001 分层契约）。
- 命名：仓内技能资产文件为小写 kebab-case 带版本号（`DESIGN-v1.0.md`/`VERIFICATION-v1.0.md`）。
- 门禁：新增资产须过 `capability_registry --validate/--coverage` + pre-commit/资产门禁；新增 skill 须声明 health 探针（已满足）。
- 生命周期：新建未验收应为 draft（本技能 v2 步骤 7 已固化该规则）。
- 只读边界：技能运行时只写 `reports/system-inventory/`；不改业务/配置（除非授权）。

---

## 2. 业界方案与取舍

### 2.1 三查结果（查架构 / 查官方 / 查现有资产）
- **架构**：`docs/architecture/00-system-architecture.md` §1.3 原生优先判定 + `BUILD-RULES-asset-construction-v2.0.md` FDE 五阶段。
- **官方**：OpenClaw 官方 SOUL/IDENTITY 规范（技能=可复用流程，SKILL.md 是载体）；官方无"资产评估"原生件。
- **现有资产**：`capability_registry --query 评估/盘点/审计` 命中 `system-asset-inventory`（事实盘点）与 `system-governor`（治理框架）——**事实盘点与治理框架已有，缺"评估→方案"这一环**，本技能补该环，不重复造盘点器。

### 2.2 与两个既有系统级技能的逐项对比（回应 Rex Q1）

三查命中的两个系统级技能 `system-asset-inventory`（全盘梳理）与 `system-governor`（系统治理/清理编排），本技能设计时已逐项对比，确认职责不重叠、本技能补的是第三环：

| 维度 | system-asset-inventory（全盘梳理） | system-governor（资产清理/治理） | custom-asset-assessment（本技能） |
|---|---|---|---|
| 回答的问题 | 系统里**有什么**、什么状态（事实） | 现在**健不健康**、要不要自愈/清理（运行态） | 这些资产对照契约**合不合格**、**该怎么整改**（建设态） |
| 定位 | 全量盘点器（事实采集引擎） | 治理工作流·薄编排入口（不自带检测） | 评估→方案 工作流（编排 + 判定 + 模板） |
| 自带实现 | 是（`system_inventory.py`/`deploy_readiness.py`） | 否（委托 scan_errors/full_audit/tempclean/archive/guardian） | 否（委托 inventory + registry，自带评估框架/判定纪律/模板/归档） |
| 输出 | 事实 MD + 机器 JSON（A–K 11 维 + 部署就绪 A–D） | L0–L3 分级闸门回执 + 统一账本 | 7 节固定评估报告（标尺对照 + 判定 + 编号整改方案 + 图谱 + A/B 分栏） |
| 写动作 | 零写，仅写 `reports/system-inventory/` | 默认 dry-run，`--apply` 才做 L0/L1 处置（trash/归档，可回滚） | 仅写 `reports/system-inventory/`（+授权后 registry 合规字段）；不清理、不自愈 |
| 触发 | 全盘盘点/摸底/备份移植/年度审计 | 定期巡检/故障排查/变更后验证 | 轮次重评/契约符合性评估/整改方案编制 |
| 与本技能关系 | **数据源**（本技能步骤 2 调用其 `--json/--full-json`） | 正交（运行态治理 vs 建设态评估）；其 audit 结论可作评估输入 | 消费前两者事实 + registry 门禁，做"评估→方案→归档" |

**关键边界**：inventory 产出"纯事实"，governor 产出"运行态健康处置"，二者都**不做**「对照架构契约 + AI Agent 原生能力的符合性判定与编号整改方案」——这正是本技能独占的第三环。把评估并进 inventory 会污染其"零写/纯事实"契约；并进 governor 会混淆"运行态自愈"与"建设态评估"。结论：**独立技能、编排复用、互不重造**。

### 2.3 与 system-governor 清理能力的边界（避免重复造清理）
- governor 已负责临时资产清理（tempclean）、归档（archive，sha256 manifest 可回滚）、问题自愈；本技能**不执行任何删除/清理**，只在报告里产出编号建议（如 V5-5 卫生窗口），真实清理走 governor `--apply` 或 owner 授权。
- 本技能的"归档"仅指**评估报告自身**的轮次定稿归档（§3.3 命名规则），与 governor 对系统临时资产的归档是两个对象，不共用实现、不互相替代。

---

### 2.4 治理技能族整合（Rex 2026-12-31 Q1 同意）

**决策：不合并成一个巨型技能，编组为 `governance-skill-family`（三段式单向依赖）**：

```
system-asset-inventory ──事实──> system-governor ──运行态处置
        │(纯事实/零写)                │(薄编排/dry-run→--apply)
        └──────────────┬──────────────┘
                       ▼ 事实+审计回执(只读输入)
          custom-asset-assessment ──契约符合性判定+编号整改方案(只写报告)
```

- **依赖方向（单向）**：assessment `depends_on` inventory（事实源）+ registry（门禁），可选读 governor audit 回执；严禁反向（inventory/governor 不依赖 assessment）。
- **边界三条**：① assessment **不删不清**，清理一律走 governor `--apply`；② governor 不做架构契约/原生优先符合性判定；③ inventory 永久保持零写纯事实。
- **登记**：三技能在 registry notes 互声明 `family: governance-skill-family` 与 `depends_on`（schema 不支持 depends_on 字段则写 notes，沿用 V6-3 口径）。
- **双条目澄清（非重复登记）**：`system-governor`（组件 `components/system-governor/scripts/governor.py`）与 `skill-system-governor`（`skills/system-governor/SKILL.md` 入口）是同一资产的「组件 + 技能入口」两面；inventory 因脚本内聚在 `skills/.../scripts/` 下只有 `skill-system-asset-inventory` 单条目。**裸 id 与 `skill-` 前缀并存的命名不对称，纳入 R7/V6-5 统一**。

### 2.5 系统级技能全景与分层归属（Rex 2026-12-31 Q2）

registry 共 116 条能力；技能以 `skill-` 前缀标识，**共 31 个：L2=13 / L3=7 / L4=11**。本技能归 **L2 基础设施层**（不绑定业务，定位正确）。

**L2 基础设施层 13 技能（按职能分组）**

| 分组 | 技能 | 职责 |
|---|---|---|
| 治理技能族 | system-asset-inventory / system-governor / system-health-check / **custom-asset-assessment** | 事实盘点 / 运行态治理 / 健康探针 / 契约评估整改 |
| 编排·治理支撑 | dag-orchestrator / git-index-misalignment-diagnosis / ontology-identity-gate / model-scheduling | 任务 DAG 编排 / git 错位诊断 / 身份门禁(R5 范式) / 模型调度 |
| 通用工具型 | meeting-minutes / ocr-digitalization / pdf-toolkit / role-library / web-ui-design | 会议纪要 / OCR / PDF / 角色库 / Web UI |

**治理技能族委托的 L2 底层执行器（非技能组件）**：`system-full-audit`（审计 P1-P6）、`archive-doc`（归档）、`workspace-temp-cleanup`（临时清理）、`scheduler-guard`（调度审计）、`memory-promotion-gate`（记忆晋升门禁）等——印证 governor「薄编排、处置在组件」的设计，本技能不重造它们。

**L3 通用业务层 7 技能**：bangcle-customer-profile / bangcle-obligation-summary / bangcle-project-report / bangcle-project-retrospective / bangcle-project-summary / customer-rectification-report / contract-approval。

**L4 专有业务层 11 技能**：bangcle-ppt / bangcle-project-manager-expert / bdms-revenue-forecast / bdms-web-ui-design / contract-manager-expert / customer-delivery-intelligence / fin-l4 / ones-browser-export / wecomcli-contact / product-kb / product-manager-expert。

> 分层依据：`00-system-architecture.md` §2（L2 基础设施只依赖 L1 抽象契约；L3 通用业务；L4 专有业务，须从 L3 继承）；上层只逐层依赖下层，禁止跨层/反向调用。

## 3. 架构设计

### 3.1 模块划分
```
L2-infra/skills/custom-asset-assessment/
├── SKILL.md                      # SOP（v3 待评审：本设计通过后回写 v3）
├── DESIGN-v1.0.md                # 本文档（追认设计）
├── VERIFICATION-v1.0.md          # 验收记录（设计过审后建）
├── assets/
│   └── report-template-v1.0.md   # 固定输出模板（现 REPORT-TEMPLATE.md 迁入并改名）
└── scripts/
    └── self_test.sh              # 非递归自检（增：模板存在 + 归档范围 + 图谱校验）
```

### 3.2 数据流（一次评估轮次）
```
[上一轮 final] ──读──> 步骤0 基线
                          │
步骤1 快照(HEAD/branch/status)
                          │
步骤2 三源取证 ──调用──> system_inventory.py --json/--full-json
                          │
步骤3 机器复验 ──调用──> capability_registry.py --validate/--coverage
                          │
步骤4 标尺对照（§1.3原生优先 / 治理4维 / 绑定度4级 / enabled≠in-use / 第三方分口径）
                          │
步骤5 自洽性检查（标签矛盾 / 传递依赖 / lifecycle漂移）
                          │
步骤6 按 assets/report-template-v1.0.md 产出 NN 报告（7节，含图谱、A/B分栏、回填预留）
                          │
步骤7 登记/备份/归档 ──> archive/ASSESSMENT-vX.Y-*-final.md + INDEX.md
```
**纯读**：除写 `reports/system-inventory/` 与（授权后）registry 条目外无副作用。

### 3.3 关键数据结构
- 报告编号：`V<主>.<次>-<序号>`（LEV 旧集 / V5 / V6 / V7…）。
- 归档命名：`ASSESSMENT-v<X.Y>-<YYYYMMDD-HHMM>-final.md`。
- 归档索引字段：版本/定稿时间/HEAD/对应报告/覆盖整改区间/状态。

### 3.4 执行语义要点
- **A/B 分栏强制**：报告 3.1 必须分两栏（A=有 SHA 的已交付；B=未授权未执行的建议），禁止混栏。
- **图谱强制**：报告必须含 mermaid 层级图谱；self_test 校验其存在且节点数相对上版偏差 ≤30%（机器兜底）。
- **回填真实**：执行结果只回填真实提交 SHA/门禁结果，禁止预填。

---

## 4. 与契约体系的衔接

- **生命周期门禁**：本技能条目 lifecycle 回退 `draft`，直至本设计过审 + VERIFICATION 完成 + registry 补 release_gate 后才升 `stable`（落实 v2 步骤 7）。
- **覆盖率门禁**：registry 已登记（无覆盖缺口）；改模板文件名需同步 registry entry。
- **pre-commit / asset_gate**：所有变更走 safe_commit 显式路径；共享文件遵守冻结窗口。
- **归档只读**：archive/ 仅存正式定稿，不进临时/测试/生成物。

---

## 5. 验收测试集（可运行，hermetic）

| # | 用例 | 命令 | 期望 |
|---|---|---|---|
| 1 | SOP 结构完整 | `bash scripts/self_test.sh` | EXIT 0，含 SOP/模板/registry 三项 |
| 2 | 模板 7 节齐全 | `grep -c '^## ' assets/report-template-v1.0.md` | ≥7 且含「执行结果回填」「资产关系图谱」 |
| 3 | 归档范围规则 | `grep -q '临时\|测试文件' SKILL.md` | 命中（规则成文） |
| 4 | 图谱机器校验 | self_test 校验上版/本版 mermaid 节点数偏差 ≤30% | EXIT 0 |
| 5 | 三源盘点引擎可用 | `python3 L2-infra/skills/system-asset-inventory/scripts/system_inventory.py --json` | 输出 JSON，config_dangling=0 |
| 6 | registry 门禁 | `capability_registry.py --validate` / `--coverage` | EXIT 0，含本技能 health 探针 |
| 7 | lifecycle 门禁 | `--lifecycle --new-only --require-health ...` | 本技能回退 draft 后按规则判定 |
| 8 | 报告产出可复现 | 按 SOP 步骤 0-6 跑一轮 | 生成含 7 节 + 图谱 + A/B 分栏 + 回填预留的 NN 报告 |

> 设计阶段先定验收标准（上表即 acceptance 雏形）；BUILD 阶段细化为 VERIFICATION-v1.0.md。

---

## 6. 风险与未决事项（待评审拍板）

| # | 事项 | 建议 | owner 决策（2026-12-31 sign-off） |
|---|---|---|---|
| R1 | 模板文件名 | 迁 `assets/report-template-v1.0.md`（对齐命名惯例） | ✅ **同意**，BUILD 阶段迁移改名并同步 registry entry |
| R2 | 归档范围 | 仅收正式 final（完成 §6 回填 + 过门禁），排除临时/测试/生成物，机器校验 | ✅ **同意**，规则写入 SKILL + self_test 校验 |
| R3 | 图谱校验 | self_test 加「相邻版本 mermaid 节点数偏差 ≤30%」机器校验 | ✅ **同意**，杜绝靠记性 |
| R4 | lifecycle | registry 条目回退 `draft`，DESIGN+VERIFICATION+release_gate 齐备后升 `stable` | ✅ **同意**，BUILD 先回退 draft，VERIFY 通过再升 |
| R5 | 建设顺序违规 | 补设计 + 门禁固化"未过审禁建"（FDE 硬门禁） | ✅ **同意，并参考本体论补充**：采用 `ontology-identity-gate` 同构范式——agent/机器只把设计推进到 **validated**（DESIGN 存在 + 机器校验过），**升 stable/commit 仅由 owner sign-off 触发**；BUILD 阶段实现为 registry 侧 release_gate（校验 DESIGN 存在且非 DRAFT 状态标记），fail-closed。见 §6.1 |
| R6 | 12 报告定位 | 保留备查（13 已标注取代） | ✅ **同意保留**；**用后确认为临时文件后再归档**（不立即删；其参考价值结束、确认为中间临时产物后移入归档） |
| R7 | 全资产命名规范 + 技能族整合 | 编组 governance-skill-family（不合并）；制定**统一命名规则并适用于全部系统资产** | ✅ **同意**（2026-12-31）：整合方案见 §2.4；命名规范推广到技能/组件/文档/报告/模板**全部资产**，立专项 V6-5——BUILD 先出《资产命名规范》草案、本技能首批遵循，存量分批套用（含裸 id/`skill-` 前缀不对称） |

### 6.1 R5 本体论补充：两阶段提交映射
`ontology-identity-gate`（`L2-infra/skills/ontology-identity-gate/SKILL.md`）的治理范式是「agent 只到 validated，commit 永远由 human 令牌触发」。FDE 设计门禁与之同构：

| 本体论两阶段 | 本技能 FDE 门禁映射 |
|---|---|
| agent propose → 机器 validate | 起草 DESIGN/VERIFICATION + 跑 self_test/registry 门禁到 validated |
| commit 仅 human 令牌触发 | registry `lifecycle: stable` 仅由 owner sign-off 触发；未 sign-off 一律 draft（fail-closed） |
| fail-closed（未配置/未注入即拒绝） | 无 DESIGN 或 DESIGN 仍带 DRAFT 标记 → release_gate 拒绝升 stable |
| 决策指纹审计（发起者+审批者） | 报告/registry 记录设计提交 SHA + owner sign-off 时间，可审计 |

BUILD 阶段据此实现，不新造身份系统，仅复用「validated→human-commit」语义落到 registry release_gate。

---

## 7. 未决项与 sign-off（0 未决项为准出门禁）
- [x] R1–R6 评审结论（owner，2026-12-31 全部同意，R5 含本体论补充、R6 含"用后确认临时再归档"）
- [x] Q1 三方系统级技能对比（已补 §2.2/§2.3）
- [x] Q1 三技能重复/整合判定（不重复、编组不合并，见 §2.4）；R7 全资产命名规范立项 V6-5
- [x] Q2 系统级技能全景与分层归属（见 §2.5）
- [ ] V6-5《全资产命名规范》草案（BUILD 阶段产出，本技能首批遵循，存量分批套用）
- [ ] 本设计最终 sign-off（owner 确认 §2.2/§2.4/§2.5 对比整合 与 §6 R1-R7 决策无异议后，进入 BUILD）

## 8. 事故记录（追认披露，不美化）
- **违规**：本技能 SKILL/脚本先建成，DESIGN 后补，违反 FDE「未过审禁止开工」。
- **根因**：把"固化技能"当"写文档小事"，未按正式资产流程走；且把「增量」错误应用到报告结构要素（图谱/三源表），导致丢图。
- **纠正**：补本设计（追认）+ VERIFICATION；registry 回退 draft；SKILL v3 固化规则；机器门禁兜底。
- **永久避免**：①FDE 硬门禁（设计未过审 → 不得升 stable/不得据以产出对外文档）；②机器校验（图谱/归档范围）替代记性；③A/B 分栏模板化。

## 9. 参考文档（链接钉版 `75d312c5`，仅读本主文档即可，其余按需点开）

**本技能相关**
- 现行 SOP（v2）：[SKILL.md](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/L2-infra/skills/custom-asset-assessment/SKILL.md)
- 固定输出模板：[REPORT-TEMPLATE.md](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/L2-infra/skills/custom-asset-assessment/REPORT-TEMPLATE.md)
- 自检探针：[scripts/self_test.sh](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/L2-infra/skills/custom-asset-assessment/scripts/self_test.sh)

**历轮报告（13 为当前合格版；12 结构不合格被取代、保留备查；11 为事实基线）**
- [13-v5.2 固定模板合格版](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/reports/system-inventory/13-系统自定义资产评估整改方案-v5.2固定模板-20261231.md)
- [12-含技能自评（旧版）](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/reports/system-inventory/12-系统自定义资产评估整改方案-含技能自评-20261231.md)
- [11-v5.0 全盘重评（事实基线）](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/reports/system-inventory/11-系统自定义资产全盘重评-20261231.md)
- [08-重构版（资产关系图谱来源 §1.5）](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/reports/system-inventory/08-系统资产全量评估-重构版.md)
- [archive/INDEX.md（轮次归档索引）](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/reports/system-inventory/archive/INDEX.md)

**规则依据**
- [BUILD-RULES-asset-construction-v2.0.md（FDE 五阶段/六问）](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/docs/architecture/BUILD-RULES-asset-construction-v2.0.md)
- [00-system-architecture.md（分层契约/原生优先）](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/docs/architecture/00-system-architecture.md)
- [registry.yaml（本技能条目 id=skill-custom-asset-assessment）](https://github.com/RenLimin/openclaw-v5.0/blob/75d312c5/L2-infra/components/config/capability-registry/registry.yaml)

## 10. 调研来源（本地路径）
- 仓内：`00-system-architecture.md` §1.3、`BUILD-RULES-asset-construction-v2.0.md`、`08/11/12/13` 报告、`dag-orchestrator/DESIGN-v1.0.md`（结构范例）。
- 官方：OpenClaw SOUL/IDENTITY 规范（技能载体定义）。
- 现有资产：`system-asset-inventory`、`system-governor`、`capability_registry.py`。

---
**准出**：本设计经 owner 评审 sign-off 后，进入 BUILD（补 VERIFICATION、SKILL v3、模板迁移、门禁），再 VERIFY。
