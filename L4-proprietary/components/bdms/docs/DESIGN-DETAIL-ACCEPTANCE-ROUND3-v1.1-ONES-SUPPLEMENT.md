# DESIGN-DETAIL — 第三轮功能3「数据源2」方向纠偏 v1.1

> 日期：2026-12-20 ｜ 作者：Jerry ｜ 状态：**待 owner 审核（未动工）**
> 上游：`DESIGN-DETAIL-ACCEPTANCE-ROUND3-v1.0.md` §2.3（本节口径被本文件**取代**）
> 性质：v1.0 把数据源2 误实现为「用 ONES 日期重算财报已有行」，owner 2026-12-20 21:05 纠正其真实语义为「**补充财报快照月之后新归档的履约义务**」。本文件记录正确口径与重做方案。

---

## 1. owner 裁定的正确语义（2026-12-20 21:05）

以财报确收 **2026.11** 为例：

| 数据源 | 范围 | 金额 | 时间维度 |
|---|---|---|---|
| **数据源1（财报）** | 「预算计划表」中**合同归档月份 ≤ 2026.11** 的全部履约义务 | 财报（已落盘 `forecast_line`，`source='report'`） | 财报底稿 |
| **数据源2（ONES+OA）** | ONES 签约项目-履约义务中，**「合同归档日期」= 2026.12** 的义务（财报 11 月快照未收录的**新增**） | **OA 销售合同信息台账-合同报价明细，按产品服务名称取分项签约金额** | ONES「预估交付完成日期」 |

- **业务核心**：财报按月出具（快照有滞后），ONES 实时更新 → 用**相同维度（履约义务＋合同归档月）**从 ONES 取财报快照之后的增量，金额走 OA 分项，再按 ONES 预估交付月做确收预估。
- 数据源2 是 **INSERT 补充行**，**不是 UPDATE 财报已有行**。

## 2. owner 对四个阻塞点的裁定

1. **分项金额来源**：OA「**销售合同信息台账 → 合同报价明细**」，按**产品服务名称**取对应分项签约金额。
2. **金额↔义务对应键**：
   - 通常：履约义务名称 取自 **产品服务名称 / 产品服务类别**；
   - **2026.09 及之后**归档：可按 **产品服务编码** 精确对应。
3. **归档月口径**：ONES 签约项目-履约义务导出的「**合同归档日期**」列（CSV 第 16 列）。
4. **ONES 取数**：**复用已有浏览器自动化能力（`OnesAdapter`），不重复建设/设计**。

## 3. 现状实证（2026-12-20）

| 项 | 实测 | 结论 |
|---|---|---|
| ONES CSV 列 | `BI-履约ID`(1)、`销售合同编号`(13)、`合同归档日期`(16)、`标题`(24，义务名)、`标准产品/服务序号`(25，=产品服务编码)、`预估交付完成日期`(31) | 维度齐全 |
| ONES 金额列 | **无任何金额列** | 金额必须走 OA |
| 本地 ONES 缓存 | 最新 `202610周报-签约项目统计.csv`，归档最晚 202609，**无 202612 行** | 需重新导出 |
| OA 合同台账主表 | 64 列，仅合同级「签约金额（元）」，**无分项** | 不能直接拆义务 |
| OA 合同报价明细 | **本地无缓存**；现有 `OaAdapter` 只导航到「合同台账」，未覆盖「合同报价明细」 | 需**扩展**适配器菜单（复用浏览器框架，非重建） |

## 4. 重做方案

### 4.1 取数链（两段，均复用现有适配器框架）
```
OnesAdapter.fetch(filter='sign')               # 复用：浏览器导出最新签约项目统计
  → 筛 合同归档日期 in {财报截止月次月}（如 202612）
  → 取 (销售合同编号, BI-履约ID, 标题, 标准产品/服务序号, 预估交付完成日期)

OaAdapter（扩展：合同报价明细菜单）             # 扩展而非重建
  → 按 销售合同编号 定位合同 → 读报价明细行
  → 键匹配（见 4.2）→ 取该义务的分项签约金额
```

### 4.2 三向匹配键（优先级）
1. **2026.09 后归档**：`ONES.标准产品/服务序号` == `OA报价明细.产品服务编码`（精确）
2. **其余**：`ONES.标题`（义务名）≈ `OA报价明细.产品服务名称/类别`（归一化后精确/包含匹配）
3. 匹配不上：**进待人工核对清单，不臆造金额**（fail-closed，页面列示未匹配项）

### 4.3 落库（INSERT 补充，不动 report 行）
- `forecast_line` 新增行：`source='ones_supplement'`（区别于 `report` 与误实现的 `'ones'`）
- 金额列 `dyn_counted`/`amount_future` = OA 分项签约金额
- `dyn_category/dyn_month` 由 ONES「预估交付完成日期」推导（复用 `ones_reroute` 纯函数）
- `contract_no/contract_name/customer` 取自 ONES；新增列或复用列记录 `bi_obligation_id`、`product_code`、`archive_month`、`match_key`、`match_status`
- 幂等键：`(period, source, bi_obligation_id)`；同参数重跑只覆盖补充行，**绝不 DELETE report 行**

### 4.4 触发与同步
- 手动 `POST /forecast/refresh {period, source:"ones_supplement"}`，**无定时任务**
- ONES/OA 任一不可用 → fail-closed，不静默降级
- 数据源1 重新上传（全量重建 report）后，补充行按月规则可重放

## 5. 对误实现代码的处置（待裁决）
v1.0 已提交 `9b27cb4`/`a4daedb` 中的 `ones_reroute` 日期重算 + `refresh_ones`（UPDATE 已有 report 行）：
- `ones_reroute` 纯函数（日期→类别/月）**保留复用**（4.3 用得到）；
- `OnesProvider`（读 CSV/归一化合同号）**保留复用**；
- `refresh_ones`（UPDATE 财报行 `source='ones'`）与正确语义不符，**建议下线/隐藏入口**，或由 owner 决定是否保留为另一个独立的「实时日期校正」功能。默认：第三轮**不暴露**该入口。

## 6. 验收标准
- [ ] 选定财报月（如 202611），ONES 筛出归档=202612 的义务，数量可与 ONES 界面对账
- [ ] 每条补充义务的金额可追溯到 OA 报价明细某产品服务行（合同号+产品服务名称/编码）
- [ ] 预估月份 = ONES 预估交付完成日期；未匹配项进人工清单、金额留空不臆造
- [ ] `forecast_line` report 行数/金额重跑前后**零变化**；补充行幂等
- [ ] overview 动态总量 = report 预测 + supplement 预测，可分列展示
- [ ] ONES/OA 不可用时显式报错

## 7. 待 owner 拍板
1. 本设计（尤其 4.2 匹配键、4.3 新 source 标记、§5 误实现处置）是否认可？
2. OA「合同报价明细」的确切菜单路径/导出形式——我首次扩展时做一次**只读探针导出**确认列名（会在本机 Chrome 操作 OA，仅导出不写入），是否授权？
3. 补充金额进预测时，是**全额按交付月一次性确收**，还是要按服务期分摊？（财报 report 侧口径需对齐）

## 8. 变更记录
- 2026-12-20 v1.0：误判数据源2=日期重算（已实现，见 §5）
- 2026-12-20 v1.1：owner 纠正=补充新增归档义务 + OA 报价分项金额；待审

---

## 9. owner 二次裁定（2026-12-20 21:28）

1. **误实现处置**：直接**清除/归档**，不保留、不隐藏（已完成，commit `e8fdf60`）。
2. **OA 报价明细取数**：授权浏览器自动化探针；owner 明确「报价明细」路径即**合同文档的下载路径**（在合同详情里下载，非台账主表导出）。复用 delivery-center 已验证的 playwright+IAM 自动登录能力（`oa_collector`），**不重复建设**。
3. **确收金额计算**：同意按时点/时段义务区分；**并参考财报中「收入确认方法」字段**作为义务类型判定的权威口径之一（与 ONES `履约类型` 互证；冲突进人工清单）。

## 10. 探针执行阻塞（2026-12-20 21:40，外部服务故障）

- 自动化链路本身就绪（playwright headless + IAM 账号密码 + 邮箱验证码自动读取，11-17 验证过）。
- 本次 IAM 服务端在 `/api/login/userlogin` 返回：
  `{"msg":"登录验证码发送失败，请联系系统管理员","code":"500"}`
  → **邮箱验证码下发通道故障/频控**，发生在"发送验证码"环节，非账号密码或协议勾选问题（已逐项排除：协议框非真实控件、userlogin 请求体正确）。
- 处置：**停止重试**（避免 owner 真实账号被锁）；待邮件通道恢复后，cookies 自动注入，探针与后续取数可直接跑通。
- 旁证：本地 98MB 台账 API raw（11700 行/158 拼音缩写键）经全键枚举，确认为**合同主表**，无报价明细子表 → 报价明细只能走合同详情文档下载路径，无法用现有 API raw 绕过登录。

---

## 11. 实现完成与验证记录

### 11.0 owner A 组规则细化（2026-12-23 20:16 / 20:27 裁定，v1.3）

**规则（合同级判定）：**
1. OA 销售合同分项**存在 0 金额分项** → 按 **SSP 相对比例**把「签约金额」**全合同重排**，
   合计与「签约金额」一致（owner 2026-12-23 确认；对照合同 `XSZS2611040865` 证明财报口径即 SSP 重分）。
2. 分项**无 0 金额分项** → 按「分项签约总金额」为准（不重排）。
3. **ZZ 后缀**=终止协议，金额为负、无 0 分项 → 按分项负金额**红冲**（不 SSP）。
4. **BC 后缀**=补充协议，可能 0 金额 → 按上述规则；签约金额=0 的补充协议重分后仍为 0（严格按规则，owner Q2 确认）。
5. **框架合同**可能 0 金额 → 同规则处理。
6. SSP=0 的可观察项（如「其他（非梆梆服务）」）保留其合同价、不参与 SSP 池。

**实现（`reallocate_by_ssp`）：**
- 只在「含 0 元分项的正数合同」触发；全合同按各组件 `列表价×数量` 占比重分对价。
- 与旧 `allocate_zero_components` 的区别：旧实现只给 0 元项补钱、非零项不动（增量式）；
  新实现是**全合同归一化重排**（ASC606 交易价格分摊）。
- ZZ 负金额项放行：`classify`/`supplement_lines`/`recognize_revenue` 不再把 `金额<=0` 当缺失。
- ZZ 负额但服务期/交付全在 forecast_year 之外 → 落 `PENDING_REVERSE` 占位（可审计，不静默消失）。
- 无方法/低置信但 2026 无确收 → 仍出 0 占位行进人工清单（修复 fail-closed 静默消失缺陷）。

**落库（202611）：** supplement 453 行 / 4,171,818 元（确认 426 行 / 4,276,410 元 + 人工 27 行）；
report 零变化（77,596 / 358,111,475）；重跑幂等。

### 11.0b owner B/C 组规则裁定（2026-12-23 21:15，v1.4）

**B 组（方法判定优先级，13 键）：**
1. 财报已存在 → 用财报「收入确认方法」（report 无产品编码 → 合同级匹配，
   `history_methods` 参数接入 classify，最高优先级）；
2. 财报无 → ONES 履约类型：`1=分次服务=时点法`、`2=不可分次服务=时段法`
   （修正原 `LTYPE_METHOD["2"]=时点` 的 bug）；
3. 仍无法 → 合同类别 / 产品服务描述（知识库兜底）。

**冲突处理**：ONES 履约类型明确时即采用（high），不再因与合同类别冲突降级进人工。

**C 组（多子义务拆分，5 键）：**
1. 财报已存在 → 按财报拆分金额确收；
2. 财报无 → ONES 拆分为分次交付子义务（【服务N/M】）→ 金额 **M 次分摊**
   （每次 1/M）；未拆分 → 确认一次；
3. 【产品】+【维保】/【部署】+【维保】（95/5 组合）→ 仍一次（软件产品政策）。

**实现修复：**
- `split_multi_sub_obligations`：分次检测用**分母** M 分摊（原 bug 用分子 n=1 → /1）；
- `classify_with_review`：amount 保留义务自身分摊值（原覆盖为 agg 全额 → C 组 5 倍虚增）；
- `supplement_lines`：用 `o.amount` 而非 agg；
- IN_PIPELINE 占位分类：`future_period`（2027 起服务，金额 0）/
  `multi_sub_split:N`（交付 2027，金额=分摊额）/ `low_confidence_or_zero`（真 0 元）；
- `history_methods` 真正接入（财报方法优先）。

**落库（202611）：** supplement 524 行 / 4,654,249 元
（确认 456 行 / 4,644,841 元 + 人工 68 行 / 9,408 元）；report 零变化（77,596/358,111,475）；
B+C 确认增量 = 368,431（B 328,431 + C 40,000），幂等验证通过。

### 11.1 owner 三条政策裁定（2026-12-22 11:25）

1. **时点/时段**：数据源为财报 → 完全沿用财报既定方式；数据源为 ONES → 按本模块判定（ONES 履约类型 > 标题交付形态 > OA 合同类别交叉校验，冲突进人工）。
2. **0 元附赠组件**：按**列表价(SSP)相对比例**分摊合同价；0 元合同计入但标记。
3. **软件产品（非公有云）含维保**：交付确认 **95%**，剩余 **5%** 按维保摊至服务期（公司现行政策）。

### 11.2 数据源实证（customid=233 API 直连，替代旧「逐合同下载」结论）
- Cube count=29517；28155 有效分项行 + 1362 空占位（无分项老合同 LEFT JOIN 占位）＝29517 ✅
- 物理主键 `randomFieldSubKeyd_id` 唯一；`id` 是合同 id 非分项行键
- 分页必须用 `current`（`page` 是 11 月遗留 bug）；并发每 worker 独立 session/dataKey
- 125 合同「分项合计 = 合同总额」0 差异，均 20,124,108 元；382 义务编码 382/382 命中

### 11.3 实现清单
- `bdms/modules/revenue_forecast/ones_supplement.py`：聚合/SSP/子义务去重/方法判定/收入切分/行生成（纯函数，TDD 13 测试）
- `oa_collector.py`：新增 `collect_contract_items_api()`（customid=233，current 分页，subkey 去重，count 对账）；修复 `collect_contract_ledger_api` 的 `page`→`current` bug
- `forecast_line` 表重建：幂等键 `(period, source, obligation_id, dyn_month)`，补充列 `bi_obligation_id/product_code/dyn_month/confidence/basis/human_review`

### 11.4 落库结果（202611 账期，v1.2 首版）
- report 行：77596 行 / 358,111,475 元，重跑前后**零变化** ✅
- 补充行（source='ones_supplement'）：**406 条 / 4,267,245 元**，重复执行幂等（ON CONFLICT DO NOTHING）✅
- 方法分布：时段法 270 行 / 软件产品95/5 136 行（高置信 182 行 / 中 224 行）
- 人工清单：39 键（0 元 21 + 冲突 18），fail-closed 不进确认行

### 11.5 待人工核对（39 键，v1.2）
- **18 冲突键**：ONES 履约类型=「1：分次服务」（时点）但 OA 合同类别=安全服务（时段）——政策冲突，取 ONES 优先并进人工
- **21 零金额键**：打包合同 0 元组件（按 SSP 分摊待人工确认）+ 0 元合同 XSZS2609200714BC

### 11.6 第一版合并确认收入预算（2026-12-23 22:10，v1.5，今晚建设）

**目标**：明早交付基于 2026.11 财报（source='report'）+ 当前 ONES 系统数据
（source='ones_supplement'）的第一版**合并**确认收入预算。

**关键事实（实证）**：supplement 125 合同 / 361 义务与 report 9,622 合同
**零合同重叠、零义务重叠** → 合并 = 纯加法，无重复计算风险。
supplement 唯一键为 `UNIQUE(period, source, obligation_id, dyn_month)`（一条义务拆多月不撞约束）。

**建设项与验收标准：**

1. **supplement 生产化持久化**（repository 新方法 `save_supplement_result`）：
   - 只 `DELETE ... WHERE period=? AND source='ones_supplement'`，绝不碰 report；
   - 单事务写 forecast_line；幂等（重跑行数/金额不变）；
   - 不复用 report 专用 `save_result`（其 DELETE 不分 source，会误删 supplement）。
   - 验收：:memory: 单测——先存 report 行再存 supplement，report 行仍在；重跑 supplement 不翻倍。

2. **合并预算只读视图**（repository `get_combined_*`，不改 forecast_totals schema）：
   - 合并动态逐月 = report dynamic_due + supplement DUE_2026（按 dyn_month）；
   - 合并 pipeline = report pipeline + supplement IN_PIPELINE/PENDING_REVERSE 占位；
   - 实时从 forecast_line/monthly 聚合，零写入风险。
   - 验收：合并 DUE 合计 = 102,950,765(report) + 4,644,841(supplement) = 107,595,606。

3. **财报方法自动接入**（history_methods builder）：
   - 从 report forecast_line 按合同聚合 revenue_method：全含"时段"→时段法、全"时点"→时点法、
     混合/缺失→None（不覆盖，交 ONES 判）；
   - 接入 generate_supplement 全量链路（当前 B/C 合同不在 report，属前瞻能力）。
   - 验收：纯函数单测（全时段/全时点/混合三态）。

4. **第三层产品描述兜底（轻量）**：财报与 ONES 都无信号时，按产品编码/标题关键词
   （维保/评估/测评/服务→时段；软件/许可/授权/部署→软件95-5/时点），basis 标注
   "产品描述推断"，confidence=low 进人工（fail-closed，不静默自动确认）。

5. **合并预算 Excel 交付**：新导出器产出
   `确认收入预算_202611_财报+ONES_v1.xlsx`：
   - Sheet 汇总（report/supplement/合并 三列，锁定/动态/pipeline/实际/gap）；
   - Sheet 动态逐月合并（12 月 + pipeline + 合计）；
   - Sheet ONES补充明细（524 行，含 dyn_month/方法/置信/依据/人工标记）；
   - Sheet 人工与红冲清单（IN_PIPELINE / PENDING_REVERSE / 低置信）。
   - 验收：openpyxl 读回校验各 sheet 合计与 SQL 聚合一致。

**不做**：不 push；不改 report 任何行；第三层不接外部知识库（仅编码/标题关键词，
真实数据无键触发，标记为前瞻兜底）。

### 11.7 v1.5 建设完成与第一版合并预算落库（2026-12-23 22:35）

**建设闭环（TDD，112 passed 含 api/e2e/export）：**
1. `repository.save_supplement_result`：source 隔离单事务持久化（只删/写
   ones_supplement），幂等；`save_result` 的 DELETE 同步收窄到 source='report'，
   财报重传不再误删 supplement；UNIQUE=(period,source,obligation_id,dyn_month)。
2. 合并预算只读视图：`get_combined_dynamic_monthly` / `get_combined_overview`
   （实时从 forecast_line 聚合，零写入）；`query_lines` 加 source 参数默认 report，
   防 supplement 污染旧财报导出。
3. `contract_revenue_methods`：财报合同级方法聚合（统一才采纳、混合不覆盖），
   生产脚本自动接入 history_methods（本期 7,060 合同，因零重叠无键触发，属前瞻闭环）。
4. 第三层 `_description_method`：财报/ONES 均无信号时按关键词推断，low 必进人工；
   真实数据 0 命中（确认行/人工不变 456/4,644,841、68）。
5. `combined_exporter.CombinedBudgetExporter`：4 sheet 合并预算 Excel；
   service 加 save_supplement/contract_revenue_methods/get_combined_*；
   生产脚本 `scripts/persist_ones_supplement.py`（仓库内、走 repository）。

**第一版合并确认收入预算（202611）落库与交付：**
- 备份 data/bdms.db.bak.20261223_2215；生产路径重落 524 行，幂等通过；report 零变化。
- 合并动态 DUE = 102,950,765(report) + 4,644,841(ONES) = **107,595,606**；
- 合并 pipeline/占位 = 84,112,098 + 9,408 = **84,121,506**；动态口径合计 **191,717,112**；
- 锁定 146,336,387；实际 YTD 129,872,458（均仅财报口径）；
- 交付：`确认收入预算_202611_财报+ONES_v1.xlsx`（汇总/动态逐月合并/ONES补充524行/人工红冲68行）。

### 11.8 BDMS 系统合并口径展示（2026-12-24 11:40，v1.6）

**API（4 新端点，真实 HTTP 测试 6 passed）：**
- GET /api/forecast/combined-overview：report/ones_supplement/合并 三口径总览
- GET /api/forecast/combined-monthly：合并动态逐月（财报 DUE + ONES DUE + 合并 pipeline）
- GET /api/forecast/supplement-lines：ONES 补充明细分页（source 过滤）
- GET /api/forecast/combined-export：合并预算 4-sheet Excel 下载
- service.get_lines 加 source 参数；/forecast/lines 默认 report 不被 supplement 污染

**前端 forecast.html（实测页面 + node --check）：**
- 概览 4 卡 → 6 卡：新增「ONES 补充确收（DUE）」「合并动态口径」
- 月度图三口径：锁定 / 动态 / 合并动态（财报+ONES，12月 + Pipeline）
- 明细表来源切换：财报 / ONES 补充 / 合并（全部）；列适配 supplement
  （产品编码/确认月份/置信度/人工标记）
- 导出按钮 ×2：财报口径 / 合并预算
- 实测（真实库 202611）：合并 DUE 107,595,606、pipeline 84,121,506、
  动态总额 191,717,112；supplement 明细 524 行；页面 4 元素齐备；导出 36,568B

### 11.9 数据源1调整层（财报为基 + ONES 微调，2026-12-24 11:30，v1.7）

**owner 需求（2026-12-24 11:20）：**
> 针对数据源1（财报数据）：按 BI 履约 ID 对应关系查找 ONES 相应记录，
> 按对应记录的「预估交付完成日期」「履约项异常/变更备注」调整对应的预计可确收金额；
> 基于财报数据做预估，不对财报数据做任何改动。

**设计（source 隔离的调整覆盖层）：**
- 新模块 `ones_adjust.py`（纯函数 + TDD）：产出 `source='ones_adjust'` 的调整行，
  **不改任何 report 行**（reuse save_supplement_result 的隔离持久化，source 不同天然隔离）。
- 关联键：report.obligation_id == ONES.BI-履约ID（ONES 已填 21 行）；
  兜底 合同号 + 标题归一化（ONES 标题含【服务N/M】【产品】前缀）。
- 调整规则（基于 ONES 两字段，仅影响预计可确收金额与桶/月份）：
  1. 异常/变更备注非空：取消/终止/不执行 → 金额归 0（PENDING_REVERSE 或 human_review）；
     延期 → 桶/月份按新交付日期重排。
  2. 预估交付完成日期：跨年（2027+）→ DUE_2026 移 pipeline/未来（金额保留）；
     年内 → 按该日期重排 dyn_month（时段法按天切分）。
  3. 不改变金额总量（重排/移桶），除非备注明确取消。
- 输出列：adjust_reason（新增语义字段）→ 复用 human_review 记录原因 + 原金额保留在备注。
- 展示：合并视图可选「含调整」开关；导出 Excel 加「调整清单」sheet。

### 11.10 数据源1调整层实现与生产化（2026-12-24 12:00，v1.8）

**实现（TDD，新增 16 测试）：**
- `ones_adjust.py`（纯函数）：ReportLine/OnesRow/AdjustLine 数据类；
  match_report_ones（BI-履约ID 精确 + 合同号&标题兜底）；apply_adjustment 规则：
  1) 异常备注含 取消/终止/不执行 → 金额归 0（PENDING_REVERSE，human_review 留原因）；
  2) 预估交付日期跨年 → DUE 移 IN_PIPELINE（金额保留、月份置 None）；
  3) 年内日期不同 → 重排 dyn_month；备注含延期 → 重排+标记；
  4) 无差异 → None。金额守恒（除非明确取消）。纯函数不写 report。
- `repository`：save_source_result 泛化（source 参数），save_adjust_result 薄封装；
  adjust 行 amount_future 存被覆盖原金额；get_combined_overview 加 adjust 与
  combined_adjusted 口径（调整后 DUE = 财报 DUE − 被覆盖原额 + 调整行 DUE；
  pipeline = 财报 pipeline + 移出 + 红冲）。
- `scripts/persist_ones_adjust.py`：读 report 只读视图 + ONES JSON → 调整 → 落库（幂等）。
- API：supplement-lines 支持 source=ones_adjust；前端概览加「ONES 调整」卡、
  明细来源加 ones_adjust 选项。

**真实数据结果（202611）：** report 39,544 行 / ONES 382 行，BI-履约ID 精确命中 0
（ONES 已填 BI-履约ID 的 21 行全是 12 月新归档合同，与 11 月财报快照零重叠；
异常备注非空 0 行）→ 调整行 0，链路已闭环，数据到位即生效。
端到端复验：构造跨年匹配对 → DUE 100,000 移出 → 调整后 DUE 0 / pipeline 100,000 ✅

**口径定义（v1.8）：**
- 调整行 amount_future = 被覆盖的财报原金额（供扣除）；
- 调整后 DUE = 财报 DUE − 被覆盖原额 + 调整行 DUE 部分；
- 调整后 pipeline = 财报 pipeline + 调整行 IN_PIPELINE + PENDING_REVERSE。

### 11.11 全量 ONES 数据源修正（2026-12-24 11:45，v1.9）

**owner 纠正（11:36）：** 「基于2026.11财报，按BI履约ID应可在ONES全部找到对应记录」
——根因：原脚本只取「2026-12 归档」382 行子集（补充口径），非 ONES 全量。

**修正：**
- 默认数据源改为 `ones_exports/签约项目统计_1791429914.csv`（109,153 行，
  BI-履约ID 非空 15,600，含「预估交付完成日期」「履约项异常/变更备注」）；
- 实测命中：BI-履约ID 精确 14,866 行（37.6%）+ 合同号兜底 4,597 → 19,463（49.2%）。
- **规则细化**：月份重排仅对 ONES 交付日期 ≥ 账期月的「未来计划」生效
  （历史交付不回填），避免 2,168 条历史回填虚增；收敛为 839 行。
  （跨年移出 19 行 1,704,845 元；DUE 重排 21,050,063 元）

**口径（202611，真实库）：**
- 调整后合并 DUE = 105,890,761（原 107,595,606，移出跨年 1,704,845）；
- 调整后 pipeline = 85,826,351；动态总额守恒 191,717,112（未变，只移桶）。
- Excel 汇总新增「ONES调整」「调整后合并」两列。
- 全量回归 93 passed；report 行零变化（39,544）。

### 11.12 调整层完整进 BDMS 展示（2026-12-24 13:15，v2.0）

owner 要求「上述逻辑完整展示到 BDMS 系统」。补齐三处缺口：

1. **调整后逐月口径**（repository.get_combined_dynamic_monthly）：
   新增 adjusted_months / adjusted_pipeline / adjusted_due_total /
   adjusted_moved_pipeline / adjusted_reverse。
   - 被覆盖原额按 report 行 **due_date 月份**归集（report.dyn_month 多为 NULL，
     引擎按 due_date 归月进 forecast_monthly；首版误用 dyn_month 致 DUE 虚高 21M，已修）；
   - 调整行 DUE 按新 dyn_month 归集；非 DUE（移出/红冲）进 pipeline。
   - 公式：调整后月(m)=合并月(m)−原额(原月m)+调整DUE(新月m)；守恒。
2. **前端第 4 口径**：月度图按钮「调整后合并（财报+ONES调整覆盖层）」，
   Chart 读 adjusted_months/adjusted_pipeline（琥珀色）；明细表 ones_adjust 视图
   金额列显示「财报原额 → 调整后」，人工标记列翻译为可读原因（重排N月/跨年移出/取消归0）。
3. **Excel 动态逐月合并 sheet**：加「调整后金额/调整后万元」双列 + pipeline/合计双口径。

真实库（202611）HTTP+文件验证：调整后 DUE 105,890,760.71 / pipeline 85,826,351.20 /
总额守恒 191,717,111.91；11月 13,681,529（降）、12月 29,533,931（升，未来计划后移）。
回归 98 passed, 1 deselected；新增 4 测试（逐月重排/跨年 + 导出双口径）。
