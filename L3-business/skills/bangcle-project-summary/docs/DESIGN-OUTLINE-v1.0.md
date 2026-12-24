# DESIGN-OUTLINE · bangcle-project-summary 输出格式标准化与测试补强

> 版本 v1.0（大纲，待审）· 2026-12-24 · 作者 Jerry · 状态：✅ owner 已批 Q1–Q5，v1.1 已建设（32 passed）
> 范围限定：仅 `L3-business/skills/bangcle-project-summary/`，本期不改兄弟技能、不改通用 checker、不改 P2 契约正文。

## 1. 背景与问题（实证）

同一"项目汇总"意图当前并存 ≥3 套格式：

| 产物 | 章节骨架 | 问题 |
|---|---|---|
| 华夏台账 20261029.md | 一、项目全景 / 二、交付台账（已完成/在途）/ 表注 | 中文序号；修复前产物缺信封 F4/F5 |
| 合肥梆梆 1216/1223.md | 0 溯源 / 1 总览 / 2 实体 / 3 清单 / 4 义务 / 5 交付物 / 6 风险 / 7 质量信号 | 项目级聚合报告 |
| delivery-ledger-template.md | 元信息 / 0 溯源 / 质量信号 / 台账明细(13 列) | 工作项级流水，与 P2 §4.1 章节不一致 |
| P2 project-answer-spec §4.1 | 1 总览 / 2 项目清单(8列) / 3 义务结构 / 4 交付物与内部研发 / 5 风险 / 6 质量信号 | 域契约规定的"第 4 套" |

## 2. 根因

1. **两类产物未显式区分**：技能实际既产「工作项级台账 Ledger」又产「项目级汇总报告 Report」，却共用一个技能名/模板/格式约束。
2. **模板与域契约错位**：`delivery-ledger-template`（=Ledger 13 列）与 P2 §4.1（=Report 六章）描述的不是同一产物，无人对齐。
3. **域内章节无机器强制**：format-spec-base §5 明确"域内章节不做逐标题硬正则"，通用 checker 只硬校验信封 F1–F5，章节漂移无拦截。
4. **测试盲区（承接资产展示 G2/G4）**：仅覆盖模板信封；owner 还原（Hard Rule 3）零覆盖；无端到端离线回归。

## 3. 目标 / 非目标

**目标**
- G-FMT：显式定义两类标准产物 Report / Ledger，各自唯一模板，章节/列/命名固定，对齐 P2 §1.1 维度 + §4.1 骨架 + §2.5 判据。
- G-GATE：域内格式有机器校验（章节集合/固定列/维度齐全），漂移即红。
- G-OWN：owner 还原逻辑有单测（管理员/空 → 工时/评论反推；推不出标【缺失】）。
- G-E2E：用脱敏真实快照（华夏 511 项）做 hermetic 离线端到端回归，不依赖 ONES 实时登录。

**非目标（本期不做）**
- 不改 `L2-infra` 通用 checker（F1–F5 维持通用）。
- 不改 P2/P1 契约正文（如发现需改契约，单列 issue 走 ADR-035 §10 变更治理）。
- 不动 customer-profile / obligation-summary / retrospective 兄弟技能及其共享路径 helper（原 G1 降级为环境说明，移出缺口）。
- 不回补历史产物（原 G3，待 owner 定是否重生成）。

## 4. 方案概要（详细设计待 OUTLINE 批准后写 DESIGN-DETAIL）

### 4.1 双产物标准
- 新增 `assets/project-summary-report-template.md`：项目级 Report，章节严格对齐 P2 §4.1（0 溯源 / 1 结论总览 / 2 客户实体+项目清单[8 列] / 3 履约义务结构 / 4 交付物与内部研发支撑 / 5 风险 RAG / 末 质量信号），覆盖 §1.1 七维度。
- 保留并修订 `assets/delivery-ledger-template.md`：工作项级 Ledger，维持 13 列流水，补齐信封 F1–F5；明确其定位为"报告附件/明细底稿"，不再充当汇总报告。
- SKILL.md Step 3/4 改写：按意图选产物——"汇总/现状/总览"→Report（必带）；"导出明细/台账"→Ledger；复杂客户两件套（Report + Ledger.xlsx）。
- 文件命名规范：`<客户>-项目汇总报告-YYYYMMDD.md` / `<客户>-交付台账-YYYYMMDD.{md,xlsx}`。

### 4.2 机器校验分层（关键抉择，见 Q2）
- 通用层：checker 维持只校 F1–F5（不动）。
- 域层：新增 `tests/test_summary_format_contract.py`，对两个模板**实例化后**断言：必需章节标题集合、项目清单固定 8 列、台账固定 13 列、§1.1 七维度关键词、RAG 表 6 列、风险定级可回溯。沿用现有 hermetic pytest 模式，不碰通用 checker。

### 4.3 owner 还原因果测试
- 新增纯函数 `owner_resolve(owner_field, timesheet_approvers, comments) -> (姓名, 证据级)`，可测、无 IO。
- 用例：owner=管理员+工时审批人→还原并标【已验证】；owner 空+评论可推→还原标【推断+依据】；均无→【缺失】。

### 4.4 离线端到端 fixture
- 华夏 json（394KB/511 项）脱敏入 `tests/fixtures/`（去账号/凭据/敏感客户字段，仅留结构）。
- 测试：fixture→台账映射→行数=511、每工作项恰一次、状态分布守恒、实例化报告过 checker PASS。

## 5. 验收标准（DoD）

- AC-F1 Report/Ledger 两模板章节列与 P2 §4.1 / 13 列逐一对应，文档明示。
- AC-F2 故意删任一必需章节/列 → 域测试红；补回 → 绿（fail-closed 自证）。
- AC-O1 owner 还原 ≥3 用例全绿，含【缺失】分支。
- AC-E1 离线 fixture 端到端：511 行守恒 + checker PASS；全程无网络/无 ONES 登录。
- AC-R 真实仓库 `pytest tests -q` 全绿；沙箱镜像路径问题以 skipif（检测 L2-infra 缺失）优雅降级而非红。

## 6. 影响面 / 风险 / 回滚

- 改动：技能内 SKILL.md + 2 模板 + tests（新增）+ fixtures（新增）+ docs。全部新增/局部修订，无外部调用方依赖模板内部结构。
- 风险：域章节断言过脆误伤 → 用"必需集合子集"而非"全文字符串相等"，允许作者加节。
- 回滚：模板/测试均为技能内文件，git revert 即可；不改通用层，无跨域影响。

## 7. 待 owner 拍板（开放问题）

- **Q1 产物组合**：每次汇总默认交付 Report+Ledger 两件套，还是按意图二选一？（建议：汇总类必出 Report，Ledger 按需/复杂客户必出）
- **Q2 校验落点**：维持"通用 checker(F1–F5) + 域 pytest(章节)"分层，还是把域章节硬校验下沉通用 checker？（建议前者，符合 format-spec §5，避免跨域脆弱）
- **Q3 模板矛盾处置**：新建 report-template + 保留 ledger-template（双产物并存），还是把 ledger-template 直接改成 §4.1 报告？（建议前者，两类产物各有价值）
- **Q4 历史产物**：华夏/合肥旧 md 是否回补重生成，还是仅标历史版本不动？（建议仅标注，不回补）
- **Q5 fixture 脱敏口径**：华夏快照入仓需脱敏到什么程度？客户名是否也假名化？（涉及仓库可见范围，请定）

---

## 8. 决策记录（owner 2026-12-24 13:24 已拍板）

| 项 | 决策 |
|---|---|
| Q1 产物组合 | ✅ 按建议：汇总/现状/总览类**必出 Report**；导出明细/台账类出 Ledger；复杂客户两件套（Report + Ledger.xlsx） |
| Q2 校验落点 | ✅ 按建议：通用 checker 维持只校 F1–F5；域章节/列校验放技能内 pytest，不下沉通用层 |
| Q3 模板矛盾 | ✅ 按建议：新建 `project-summary-report-template.md` + 保留修订 `delivery-ledger-template.md`，双产物并存 |
| Q4 历史产物 | ✅ 标记历史版本即可，不回补；相关会话已清除的产物按系统既定规则定期清除 |
| Q5 fixture 口径 | ✅ **本资产运行产出全部为临时文件、定期清除，暂不落盘** → G-E2E 方案变更，见下 |

### 8.1 Q5 引发的方案变更（G-E2E 重做）

- ❌ 原方案：华夏真实快照（394KB/511 项）脱敏入 `tests/fixtures/`。
- ✅ 新方案：**零真实客户数据落盘**。端到端回归改用 `tests/factories.py` 的**合成数据工厂**，在 pytest `tmp_path` 内动态生成结构化任务集（可指定 N 项/状态分布/owner 形态），测完即弃。
- 守恒断言不变：生成 N 项 → 台账映射 N 行、每工作项恰一次、状态分布守恒、实例化报告过 checker PASS。
- 技能资产文件（SKILL/模板/tests/docs）属建设成果，正常入仓；受"临时、不落盘"约束的是**运行期产出**（报告/台账/原始 JSON 等客户数据），不含技能本体。
- 验收 AC-E1 措辞同步改为：合成 fixture 端到端 N 行守恒 + checker PASS；全程无网络/无 ONES 登录/**无真实客户数据写入仓库**。

> 状态更新：v1.1 决策已锁定，进入建设。
