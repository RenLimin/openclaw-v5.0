# DESIGN-DETAIL — forecast 从已入库财报刷新（RR 整表重建源）v1.1

> Bangcle Delivery Management System — 设计文档（定稿）
> 模块：收入管理 · 功能③ 收入预测（代码目录 revenue_forecast；增量，基于 DESIGN-DETAIL-REVENUE-FORECAST-v1.0）
> 版本：**v1.1（2026-12-14，定稿待实现）**
> 作者：Jerry | 状态：**Rex 已审 v1.0；v1.1 为据库内实证的施工定稿**
> 性质：**增量设计，不改 v1.0 已有行为**；与 v1.0 冲突处以本文为准。
> 前序：`DESIGN-DETAIL-FORECAST-RR-ADAPTER-v1.0.md`（初稿+r2，保留审计链，不回改）。
> 大纲一致性：与 `DESIGN-OUTLINE-v2.2.md`（r5，收入管理模块）主链路 / 数据源 / 手动触发哲学一致。
> 模块归属（r4 对齐）：本功能隶属统一的**「收入管理」模块（Revenue Management）·功能③「收入预测」**（核心＝月度确认收入，扩展＝收入分析/收入预测）。模块/功能为 r4 中文产品称谓，代码标识符不变：物理目录 `modules/revenue_forecast`、前缀 `forecast_` 暂保留。

---

## 0. 背景与目标

- forecast Part A v1.0 已建成，输入为**手动上传财报 Excel**（「预算执行表」「计划确收底稿」两 sheet），
  已正确落库 202609 / 202611（202611 锁定 14,633.64 万 / 动态 18,706.29 万 / 实际 12,987.25 万）。
- 26 期财报已全部摄入 `rr_sheet_row` / `rr_sheet_meta` 宽表（revenue_analysis 摄取层）。
- **目标**：提供第二个并列入口——不重新上传 Excel，直接从已入库的 `rr_sheet_row` 重建当季 forecast，
  在 BDMS 页面**手动按钮触发**（无定时任务）。
- **非目标**：本详设只覆盖 Part A（财报内履约义务），**不含 Part B 新立项增量**；不做批量历史回填（forecast 定位"最新为准 + 上版快照"）。
  > r5 注记：Part B **不再是"关闭"**——按大纲 r5 重定义为 **OA×ONES 组合源**（金额取 OA 合同报价明细「分项签约总金额」、日期取 ONES 预估交付完成日期），另立详设，依赖 GAP-2/3/4。早期"Part B 关闭"结论仅指"ONES 不直接提供确收金额"。

## 1. 架构定位：内部整表重建源，不是 Provider

- **不新增 provider、不实现 `ForecastProvider.fetch(obligation_ids, year)`**。
  该插槽（`providers/base.py`）契约是"按履约 ID 增量拉取动态字段"，预留给未来 ONES；
  RR 的语义是"整表重建"，二者不同，硬塞会扭曲契约。
- RR 是 forecast 的**第二数据入口（内部源）**，与"手动上传"并列：

```
入口①上传 Excel ─┐
                ├─→ parse_report(workbook) → engine.forecast → repository.save_result
入口②rr 重建 ───┘                                        └→ forecast 4 表（source 区分 report | rr）
```

- 数据流方向与大纲一致：下游 forecast **只读**上游已落库的 `rr_sheet_row`（与 revenue_analysis 读 rr 同一既定跨层只读模式），不反向写、不抢归属。

## 2. 关键实证事实（2026-12-14 库内核验，决定施工方式）

1. `parse_report(source, forecast_year=)` 的 `source` **直接接受内存 openpyxl Workbook**（`_load_workbook` 兼容 path/workbook）→ 重建无需落临时文件。
2. parser **除"实际逐月列"外，全部按固定列位置读**（0-based）：
   - 预算执行表：关联键 col1/4/6，金额 col8/9/10，锁定逐月 **col15..26（写死）**，年预计 col27；
   - 计划确收底稿：交付预计完成时间 col2、履约ID col7/8、动态金额 col40/41/42（写死）。
3. 唯一动态的是**实际逐月列**：`detect_actual_columns(header)` 取"col26 之后**最后一段连续 YYYYMM 表头**"。
   202609→col32..40（9 列）；202611 因中间插入 4 个分析列→col32..42（11 列）；无月份表头时回退写死区间。
4. `rr_sheet_meta.columns` 存的是**字母列键**（202611 预算表 A..AT 共 46 列；底稿 A..AZ 共 52 列），
   `rr_sheet_row.data` 是 `{字母列: 值}` JSON；**宽表不保存原始中文表头**。
5. 字母列与 parser 0-based 列位一一对应：`column_index_from_string(letter)-1`（A→0 … P→15 … AG→32）。
6. 宽表行只存数据行：202611 预算表 11494 = 源 11497 − 3（前三行表头/标题），底稿 39544 = 39547 − 3；
   即宽表 `row_index=1` 对应源 **第 4 数据行**（parser `DATA_START_ROW=4`）。
7. 逐月列在宽表中**确有数据**（202611 预算表 P..AQ 各约 2,500–3,000 行非零；底稿 AK..AR 非零），整表可重建。

## 3. 重建器设计（rr_rebuild.py，新增）

新增 `modules/revenue_forecast/rr_rebuild.py`，**不依赖为"人类可读导出"设计的 exporter**
（exporter 注入列宽/合并/golden 布局，且其 `_header_map` 不识别宽表字母列，会引入无关复杂度）。

```python
def rebuild_workbook(conn, period: str, year: int) -> openpyxl.Workbook
```

步骤：
1. `db.load_sheet_rows(conn, period, "预算执行表", prefix="rr")` → (cols_b, rows_b)；底稿同理。
   任一为空 → 抛 `RRRefreshError("该期财报未导入: {period}")`（API 转 400）。
2. 新建 Workbook，建两 sheet（名取 forecast parser 常量 `SHEET_BUDGET/SHEET_DRAFT`，与 revenue_analysis `config` 同名）。
3. **写第 3 行表头**（parser `HEADER_ROW=3`），按字母列的 0-based 位置：
   - 静态列：用 revenue_analysis `importer.BUDGET_COLUMNS`（预算）/ `DRAFT_COLUMNS`（底稿）的中文表头还原；
   - 预算锁定列 col15..26：写 `{year}01..{year}12`；
   - 实际列：col32 起连续 N 列写 `{year}01..{year}0N`。**N 由账期 `period` 推出**（如 202611→11），
     并与宽表实际存在的列做**存在性校验**（第 32..(31+N) 列必须都在 cols_b，否则报错，不静默截断）；
   - 中间分析列（202611 的 col28..31）写非月份标签或留空 → `detect_actual_columns` 自然跳过、锁定 col32..42。
4. **写数据行**：宽表 `row_index` 从 1 起，写入 sheet 第 `row_index + 3` 行（对齐 parser `DATA_START_ROW=4`），
   值按字母列定位原样写回（数值类型保留），不重算、不补值。
5. 返回内存 Workbook。

> 年度参数化：J/K/L 静态列位随年度漂移（2026 vs 2025），复用 importer 已处理年度差异的版式常量；
> 无法识别版式（列缺失/位置越界）一律**报错拒绝**，禁止猜测落位。

## 4. 服务编排（service.py 增量）

`ForecastService` 新增：
```python
def start_refresh(self, period: str, source: str = "rr") -> int   # 建 job，返回 job_id
def run_refresh_job(self, job_id: int, period: str, year: int)    # 后台：rebuild → run 既有计算落库
```
- `run_refresh_job` 内部：`rebuild_workbook` → 复用与上传完全相同的后段
  （有效行校验 → `engine.forecast` → `repo.save_result(source_file=f"rr://{period}")`）。
- **抽取共用后段**：把 `run_upload_job` 中 parse 之后的"校验→计算→落库"提为内部方法 `_compute_and_save`，
  上传与刷新共用，保证两条入口计算口径**绝对一致**，不复制逻辑。
- 进度条铁律：refresh 复用既有 job + 阶段进度（parse/classify/calc/save），前端轮询 `/forecast/progress/{job_id}`。

## 5. API（web/api.py §6 增量，真实 HTTP）

新增，挂载位置与现有 forecast endpoints 同段：
```
POST /api/forecast/refresh
  body: {"period": "202611", "source": "rr"}
  resp: {"job_id": <int>}      # 异步，与 upload 同模式
```
- 缺期 / 版式无法识别 → 400 + 中文原因；恒等式坏 / 无有效行 → job failed，**current 不切换、保留上版**（同上传契约）。
- 幂等：同 period 重复刷新 → 覆盖重建（upsert），不产生重复版本。
- 验收用真实 HTTP（uvicorn 起服 + 请求），**禁 FastAPI TestClient**（网络/契约测试铁律）。

## 6. 落库与前端

- 复用 v1.0 四表（`forecast_period/line/monthly/totals`），结构不改；
  `forecast_period.source_file='rr://{period}'`，`forecast_line.source='rr'`
  （repository 现预留 `report|ones`，`rr` 为第三取值，扩展预留位、不改既有取值语义）。
- 前端「确收预测」页加按钮「**从已入库财报刷新**」（选账期 → 触发 → 进度条 → 完成刷新概览）；
  `/forecast/overview`、`/forecast/monthly` 展示逻辑不变，可按 source 标识来源。

## 7. 边界与异常

| 情况 | 行为 |
|---|---|
| period 无 rr 预算表/底稿 | 400「该期财报未导入」 |
| 宽表列缺失 / 实际月列位置越界 / 版式不可识别 | job failed，明确报错，**不猜测落位、不静默** |
| 底稿与预算表零关联（无有效行） | job failed，复用上传同款校验文案 |
| 恒等式不符 | 记 issues，不阻断解析但不切 current（同 v1.0） |
| 并行触发 | 复用 v1.0 job 机制（串行/拒绝后发） |
| 手动上传 | **保留**，两源并存，source 区分 |

## 8. 验收标准（真实数据 + 真实 HTTP）

1. `POST /api/forecast/refresh {period:202611}` → job done；`forecast_period` 出现 `source_file='rr://202611'`、is_current=1。
2. **黄金锚点（rr 重建结果必须与已上传的 202611 一致）**：锁定 14,633.64 万 / 动态 18,706.29 万 / 实际 12,987.25 万，
   且与直接聚合 `rr_sheet_row` 202611 的结果 ±0.01 元一致；gap 4,072.65 万。
3. **同输入等价性**：同一期 rr 重建 vs Excel 上传，`forecast_line/monthly/totals` 逐行金额一致（差异仅 source/source_file）。
4. 幂等：连刷 2 次，行数不变、created_at 更新、无重复版本。
5. 缺期→400；版式坏/零关联→job failed 且 current 保留上版。
6. 真实 HTTP 全链路（按钮→job→轮询→概览）；不破坏既有 forecast 88 项测试 + 全仓测试；新增重建器单测（含列漂移/缺列/年度）。

## 9. 明确不做

- 不实现 provider/fetch；Part A 不依赖 ONES/OA（Part B 组合源另立详设，见大纲 r5）；
- 不做 26 期批量历史回填（仅按选定账期单期刷新；如未来需要另立项）；
- 不改 v1.0 上传/导出/查询既有契约；不引入定时任务/调度。

## 10. 变更记录

| 日期 | 版本 | 内容 |
|---|---|---|
| 2026-12-14 | v1.0 | 初稿（RRProvider 设想），待审核 |
| 2026-12-14 | v1.0-r2 | 冲突核查：改整表重建源，不新增 provider/不实现 fetch，source 加 `rr` |
| 2026-12-14 | **v1.1** | 据库内实证定稿：parser 吃内存 Workbook；列位写死+实际列按连续月份表头；宽表存字母列不存表头；row_index 偏 3；新建独立 `rr_rebuild.py`（不复用 exporter）；抽 `_compute_and_save` 共用后段；补同输入等价性验收 |
| 2026-12-14 | v1.1-r3note | 模块归属措辞对齐大纲 r3（确认收入模块·功能③）；技术设计不变 |
| 2026-12-14 | v1.1-r4note | 模块/功能更名对齐大纲 r4：「收入管理」·功能③「收入预测」；代码标识符与技术设计不变 |
| 2026-12-14 | v1.1-r5note | Part B 表述对齐大纲 r5：由"关闭"改为 OA×ONES 组合源（金额=OA分项报价、日期=ONES plan_end），另立详设、依赖 GAP-2/3/4；本详设范围仍仅 Part A |
