# custom-asset-assessment 技能设计文档 (v1.0 DRAFT — 待评审)

> **裁剪说明（显式声明，BUILD-RULES §1.5）**：本技能为**中风险新建**，按规则应走完整 FDE 五阶段。但实际建设顺序违规——SKILL.md 与脚本已先建成（HEAD `2dc853c4`/`65b45ada`/`bc5fbb1b`），本文档为**追认设计**。此违规已记入 §8 事故记录，**本设计文档评审通过前，禁止任何后续建设改动**（把"先设计后建设"从口头规则变成硬门禁：设计未过审 → registry 条目不得升 stable、不得据此产出对外文档）。

---

## 0. TL;DR

- **是什么**：把「全盘梳理系统自定义资产 → 对照架构契约与 AI Agent 原生能力评估 → 产出编号整改方案」固化为可复用工作流（L2 治理技能）。
- **不重造盘点器**：编排复用 `system-asset-inventory` 引擎（`system_inventory.py`）与 `capability_registry.py` 门禁；本技能的增量价值是**评估框架、判定纪律、固定输出模板、轮次归档**。
- **当前状态**：SKILL.md v2（含 7 节固定模板 + 9 条红线）、REPORT-TEMPLATE.md、self_test.sh、报告 11/12/13 均已提交；**缺 DESIGN/VERIFICATION、registry lifecycle 仍为 stable（应回退 draft）**。
- **待评审拍板**：①命名规范（模板文件名）；②归档范围规则；③图谱机器校验；④本技能 lifecycle 回退与重升条件。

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

### 2.2 为什么不做成 system-asset-inventory 的一部分
- system-asset-inventory 定位"只读盘点，输出事实"（A-K 维度 + 部署就绪）；评估需要"标尺对照 + 判定 + 方案"，属不同关注点。合并会破坏其"零写操作/纯事实"契约。
- 结论：**独立技能，编排复用**（已是现状），保持单一职责。

---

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

| # | 事项 | 选项 | 建议 |
|---|---|---|---|
| R1 | 模板文件名 | 保留 `REPORT-TEMPLATE.md` vs 迁 `assets/report-template-v1.0.md` | **后者**（对齐命名惯例） |
| R2 | 归档范围 | 全收 vs 仅正式 final | **仅 final**，规则写入 SKILL + self_test 校验 |
| R3 | 图谱校验 | 仅红线成文 vs 加机器校验（偏差≤30%） | **机器校验**（杜绝靠记性） |
| R4 | lifecycle | 维持 stable vs 回退 draft 待验收 | **回退 draft**，验收后升 stable |
| R5 | 建设顺序违规 | 补设计即可 vs 补设计+门禁固化"未过审禁建" | **后者**（FDE 硬门禁） |
| R6 | 12 报告定位 | 删除 vs 保留备查 | **保留**，已在 13 标注被取代 |

---

## 7. 未决项（0 未决项为准出门禁）
- [ ] R1-R6 评审结论（owner）
- [ ] 本设计 sign-off（owner）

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
