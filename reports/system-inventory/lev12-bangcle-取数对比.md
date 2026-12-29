# LEV-12 实测判定：6 个 bangcle-* 技能取数逻辑对比与权威界定

> 2026-12-29 · 整改执行 Wave 2 · 状态：**判定完成（无重复建设，权威已定）**

## 6 技能取数逻辑对比表

| 技能 | 取数源 | 数据底座 | 产出 | 权威定位 |
|---|---|---|---|---|
| **skill-bangcle-project-summary** | ONES（项目/产品/工作项/交付物/责任人，分页取全+触顶校验） | **自建台账**（Excel/MD 交付台账） | 交付台账（其他技能的事实基线） | **数据权威**（底座） |
| **skill-bangcle-obligation-summary** | 历史项目交付情况（复用 project-summary 台账）+ 子交付/子验收任务文本 + 授权开通工作项 | 复用 project-summary 台账 | 履约义务汇总表（含授权/维保到期日） | 依赖底座 |
| **skill-bangcle-project-report** | ONES + 合同台账（复用 project-summary 取数方法，不重造底座） | 复用 project-summary 台账 | 项目汇报材料（MD→docx） | 依赖底座 |
| **skill-bangcle-project-retrospective** | ONES 字段/工时/评论 + Product KB 条目（证据挂接） | 复用 project-summary 台账 + Product KB | 项目复盘建议（产品差异/优化空间） | 依赖底座 |
| **skill-bangcle-customer-profile** | 项目工作项/评论/附件 + 知识库（客户侧事实） | 复用 project-summary 台账 + 知识库 | 客户画像档案 | 依赖底座 |
| **skill-bangcle-ppt** | Bangcle PPT 模板系统（模板/字体/色板） | 模板系统（独立底座） | PPT 生成 | **独立底座**（非取数类） |

## 实测结论

1. **无重复取数建设**：只有 `project-summary` 一个**数据底座**（ONES→台账），其余 5 个技能**复用该台账**，无独立取数逻辑重复（SKILL.md 明文「复用 bangcle-project-summary 的台账与取数方法，不重造数据底座」）。
2. **权威已定**：`skill-bangcle-project-summary` 是交付台账**权威入口**；obligation-summary/project-report/retrospective/customer-profile 均为下游消费者。
3. **边界无重叠**：5 个技能的**输出差异**（台账/履约/汇报/复盘/画像）非重复，是同一底座的**多视图**。
4. **LEV-18 前提确认**：5 个技能对底座的复用是「SKILL.md 引用台账」而非「重复代码」，故 LEV-18（公共 collector 抽取）**无重复代码可抽**——取数公共逻辑已收敛在 project-summary 一处。

## 处置

- registry 无需改动（各技能条目已登记，LEV-02 已回填绑定度）。
- 08 Part 2.1「6 个 bangcle-* 去重/定权威」结论**不变**：无去重需求，权威=project-summary。
- 供 LEV-18（Wave 3）引用：公共 collector 抽取对象实为 project-summary 内的取数模块，非跨技能重复。

---
*LEV-12 · 实测结论与 08 方案一致，无方案推翻，继续 Wave 2。*
