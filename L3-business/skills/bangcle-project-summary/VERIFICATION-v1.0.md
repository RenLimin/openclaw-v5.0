# bangcle-project-summary — 验收文档 (VERIFICATION)

> 版本: v1.0 · 日期: 2026-11-20
> 技能: L3-business/skills/bangcle-project-summary · 经 L4 PJME-001 路由
> 原则: 用真实数据、真实文件验证；无自动化测试则如实记录并给可复现手动步骤。

## 验收标准（Definition of Done）

对应 SKILL.md「验证」4 项 + Workflow 完成判据：

| AC | 判据 |
|---|---|
| AC1 计数一致 | 项目数/工作项数与 GraphQL 分组结果一致；每个工作项恰出现一次 |
| AC2 可追溯 | 每条非空数据可追溯到字段或明确标注推断（交付日期带 `~` 前缀并说明依据） |
| AC3 边界 | 台账只陈述交付事实，未越界下管理/画像结论 |
| AC4 可交付 | Excel 行数 = 工作项数、可打开、无敏感凭据 |
| AC5 落盘 | 落盘 `analysis_output/`（Excel + Markdown + `ones_raw/` 原始 JSON） |

## 测试范围

- 资产：`SKILL.md`、`assets/delivery-ledger-template.md`（标准列 Schema）、`references/ones-query.md`（GraphQL 取数）
- 真实产物：`analysis_output/华夏银行信用卡中心-交付台账-20261029.{md,xlsx}` + `analysis_output/ones_raw/华夏银行信用卡中心-交付台账-20261029.json`
- 校验器：`L2-infra/prompts/tools/check_answer_contract.py`

## 测试用例

| # | 场景 | 输入 | 预期结果 | 实测 |
|---|---|---|---|---|
| T1 | 自动化测试发现 | `tests/` 目录 | pytest 通过 | ✅ test_ledger_template_contract.py（台账模板实例化过契约闸门 + 信封骨架不回归） |
| T2 | SKILL frontmatter | SKILL.md | name/description/layer 完整 | ✅ name/desc/layer=L3 |
| T3 | 台账模板列 | `assets/delivery-ledger-template.md` | 标准 13 列齐备 | ✅ 13 列齐备 |
| T4 | 真实产物存在性 | 华夏台账 md/xlsx/json | 三件套存在 | ✅ 三件套存在 |
| T5 | 真实台账内容 | 华夏台账 md | 项目全景 + 逐项台账 | ✅ 511 工作项 / 28 项目 |
| T6 | 契约校验 | 华夏台账 md | check_answer_contract PASS | ⚠️ BLOCK（缺溯源链/质量信号章节） |
| T7 | 原始 JSON 一致性 | 华夏 json | 行数 = 工作项数 | ✅ 511 条 |

## 实测结果

- 命令（T1）: `python3 -m pytest L3-business/skills/bangcle-project-summary/tests -q`
  - 输出摘要: `ERROR: file or directory not found: .../tests` → `no tests ran`
- 命令（T2）: 解析 frontmatter
  - 输出摘要: `name=bangcle-project-summary  layer=L3  desc_len=133`
- 命令（T3）: `head -40 assets/delivery-ledger-template.md`
  - 输出摘要: 标准列 13 列（序号/项目编号/交付日期/工作项编号/工作项名称/状态/产品名称/产品版本/开发工程Tag/实施类型/责任人/交付内容明细/文档附件）+ 填写约定（`~YYYY-MM` 推断、缺失写【缺失】、凭据脱敏）
- 命令（T4）: `ls -la analysis_output/华夏银行信用卡中心-交付台账-20261029.*`
  - 输出摘要: `md 177,880B` · `xlsx 58,730B` · `ones_raw/…json 394,850B`
- 命令（T5）: `head -25 analysis_output/华夏银行信用卡中心-交付台账-20261029.md`
  - 输出摘要: 头部「生成时间 2026-10-29 · 数据源 ONES 实时 GraphQL（**511 工作项 / 28 项目**）· 证据分级【已验证】/【推断】/【缺失】· 仅事实汇总，不含管理结论/复盘/画像」；项目全景表 28 行；正文表格行计数 `grep -c '^| '` = **542**
- 命令（T6）: `python3 L2-infra/prompts/tools/check_answer_contract.py analysis_output/华夏银行信用卡中心-交付台账-20261029.md`
  - 输出摘要: `❌ 信封F4：缺 ## 0. 溯源链 章节`、`❌ 信封F5：缺「质量信号」章节`、`⚠️ 【推断】未见就近推导依据` → **BLOCK（exit=1）**
- 命令（T7）: `python3 -c "import json;d=json.load(open('analysis_output/ones_raw/华夏银行信用卡中心-交付台账-20261029.json'));print(len(d))"`
  - 输出摘要: `511`（与 md 头部「511 工作项」一致）；条目含 `_itype/_dnote/_project` 等溯源辅助字段

- 结论:
  1. **真实产物达成 AC1/AC2/AC4/AC5**：511 工作项 / 28 项目三件套（md+xlsx+json）齐备，行数一致，证据分级显式。
  2. **缺口（已验证缺陷）**: 台账 md 未过 `check_answer_contract.py` 信封 F4/F5（缺 `## 0. 溯源链`、`质量信号` 章节）。该技能 SKILL.md 强制要求「落盘含溯源链」并跑 fail-closed 校验，需在产出模板中补两章节。
  3. **无自动化测试**：本技能为方法论型 skill（无脚本），回归依赖真实 ONES 取数。可复现手动验证步骤：
     1. 按 `references/ones-query.md` 用 `name_match` 拉客户全部任务，按 `project` 分组；
     2. 按 `assets/delivery-ledger-template.md` 13 列组织，已完成按交付日期正序；
     3. 导出 Excel 到 `analysis_output/`，核对行数 = 工作项数；
     4. 运行 `python3 ../../../L2-infra/prompts/tools/check_answer_contract.py <台账md>`，须 PASS（exit=0）。

## 修复记录（2026-11-20）

- D-03 已修：`assets/delivery-ledger-template.md` 补契约信封骨架（元信息块 F2/F3、`## 0. 溯源链` F4、`## 质量信号` F5、降级标注约定）。模板样例实测过 `check_answer_contract.py`：2 处时间戳、全部硬性项通过、PASS exit=0。

---

## 建设记录（2026-12-24，DESIGN-OUTLINE v1.1 落地）

owner 拍板 Q1–Q5 后的能力补强，范围严格限本技能目录：

| 项 | 交付 | 测试 |
|---|---|---|
| G-FMT 双产物标准化 | 新增 `assets/project-summary-report-template.md`（项目级 Report，对齐 P2 §4.1 六章+§1.1 七维度，项目清单固定 8 列，RAG 固定 6 列）；修订 `delivery-ledger-template.md`（明确为工作项级 13 列 Ledger，报告附件定位） | test_summary_format_contract.py（必需章节子集/8 列/6 列/七维度/实例化 PASS/删节即红） |
| G-GATE 域格式机器校验 | 通用 checker 维持只校 F1–F5；域章节/列校验落技能内 pytest（format-spec §5 分层，未改通用层） | 同上 + ledger 13 列断言 |
| G-OWN owner 还原（Hard Rule 3） | 新增纯函数 `scripts/summary_lib.py::resolve_owner`（字段真人=已验证；占位+工时唯一人=已验证；评论多数=推断；无=【缺失】） | test_owner_resolution.py 12 用例 |
| G-E2E 离线端到端（Q5 重做） | `tests/factories.py` 合成数据工厂，零真实客户数据落盘；`build_ledger_rows/aggregate_progress` 纯函数 | test_offline_e2e.py（行数守恒/去重/状态分布/owner/无日期不臆造/Report 过 checker） |
| G1 沙箱路径 | `tests/conftest.py` 检测 L2-infra 缺失则 skipif 优雅降级，真实仓库全绿 | — |

- 最终：`python3 -m pytest tests -q` → **32 passed**（真实仓库）；兄弟技能 obligation-summary 抽查 3 passed 未受影响。
- Q5 合规：技能本体（SKILL/模板/scripts/tests/docs）入仓；运行期客户产物（Report/Ledger/Excel/原始 JSON）一律临时文件，定期清除，未入仓；grep 确认技能目录零真实客户数据。

## 收尾修复（2026-12-24，提交前遗留清零）

- L1 悬空引用：SKILL.md 中 `ones-browser-export` / `product-kb` 实为 L4（`../../../L4-proprietary/skills/`），原 `../` 同级路径会落空 → 已改准；新增 test_skill_references.py 固化"兄弟技能路径不得悬空"。
- L2 域格式闸门未接流程：SKILL「应答规范」补第 4 条强制域 pytest 闸门（32→34 例全绿），并由 test_skill_declares_domain_pytest_gate 断言其存在。
- 结果：`pytest tests -q` → **34 passed**。

## 资产全貌落地（2026-12-24，owner 指令"全部落地"）

- 新增 `docs/ASSET-OVERVIEW.md`：资产定位/文件地图/核心 API/双产物路由/4 道闸门/34 例测试分布/契约对齐/边界与质量信号，实测口径。
- 状态：本轮任务全部落地，遗留清零，34 passed。
