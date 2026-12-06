# DESIGN — B 类指标接入 ONES（K6 实施部署及时率 / K7 工单解决及时率 / K15 工单时长下降）v1.0

状态：**owner 已审核通过（2026-12-06 21:53「同意，继续」）→ 建设中**
日期：2026-12-06
作者：Jerry
关联：DESIGN-DASHBOARD-COCKPIT-v1.0 §B 类占位、KPI-DICTIONARY-v1.0 K6/K7/K15、RESEARCH-DASHBOARD-BEST-PRACTICE-v0.1

---

## 1. 背景与已拍板口径

驾驶舱 v1.0 已上线 A 类（K1–K5，财报/月报可得），B 类 K6/K7/K15 占位"待接入"。
本切片把 B 类接到 ONES 真实数据。两轮回访 + owner 拍板：

1. **K7 及时标准 = SLA 定义，按优先级分档（不同优先级不同 SLA）**（owner 2026-12-06 21:36）。
2. **K6 取 ONES 实施任务的计划开始/计划结束日期；空则占位留空，不编造不硬凑**（owner 2026-12-06 21:36）。
3. **K7 采用「面向客户承诺的 SLA」口径**（owner 2026-12-06 21:45，非内部 OLA）。
4. **K15 严格按经营计划书原文**（owner 2026-12-06 21:53 确认）：范围＝**成熟产品·售后工单**；
   基准＝**年度同比（2026 vs 2025）**；目标解决时长减少 **5%**。
   出处《2026年度部门经营计划书-交付中心.docx》K15 格："成熟产品售后工单解决时长减少5%"，
   权重5%，考核"全部完成计满分，每少一个百分点扣20分"。滚动3月仅作过程辅助视图，不作考核口径。

### 1.1 实地核实结论（均有接口/页面证据，memory/2026-12-06.md）

- ONES 数据走 GraphQL：`POST /project/api/project/<TEAM>/items/graphql`，cookie 鉴权。
  **纯 HTTP + cookie 实测 200**（脱离浏览器可调 `/users/me`），具备 launchd 无人值守条件；cookie 过期时用 oa-live 专用 Chrome（9333）刷新。
- filterGroup 合法语法（驼峰关联对象）：
  `{issueType:{uuid_in:[...]}, subIssueType:{uuid_in:[...]}, status:{category_in:[to_do|in_progress|done]}}`；
  时间排序 `orderBy:{createTime:DESC}`；分页 `pagination:{limit:N}`。
- 实施任务 issueType=`87NHT5Ye`（任务/产品实施），GraphQL 计划字段 `planStartDate/planEndDate`（秒级 epoch）有效；
  实际「任务开始/完成时间节点」是自定义字段（开始 uuid=`D7DEhUBB`）。
  全量 n=23210（2022-05→2026-11）：计划双填 22%（5088）；**2026-06 以来双填 48%**。
- 工单 issueType=`83ufpXoB`；优先级枚举实测为 最高/较高/普通/较低（与 SLA 四档 1:1）。
  规模：已处理 11732 / 待处理 15 / 处理中 5。完成工单有自定义「工单开始/完成时间节点」（实测 #400468 = 8.1 天）。
  ⚠️ ONES 原生「SLA合计停留时间」未配置（"依赖属性或状态缺失"），故 SLA 判定**不能**取内置字段，必须用本设计的对照表。

### 1.2 SLA 权威定义（对外客户承诺，ONES wiki space Xf2tGjRs / page WmLSZKYx）

解决时间（h=小时），对外承诺口径：

| 工单优先级 | 故障级别 | 对外·解决（S/A/B 级客户） | 对外·解决（C/D/E 级客户） |
|---|---|---|---|
| 最高 | 一级 | 8h | 8h |
| 较高 | 二级 | 48h | 48h |
| 普通 | 三级 | 72h | 7天(168h) |
| 较低 | 非故障 | 同产品迭代周期（不纳入及时率，单列） | 同 |

> 备注：wiki 同页另列响应/反馈时间（电话/线上）与内部 OLA 表（本切片不采用）。
> 页内存在历史版本数值（如 6h/36h、1h/2h），以现行表为准；SLA config 必须带 wiki page + 抓取日期版本指针。

**O-1 已核实（2026-12-06）**：字段字典 `fields` 接口确认工单**存在「客户级别」字段（9Da3uSfi）**，
但为自由文本（type 2、options 空），工单上实测几乎不填 → 无法可靠取 SAB/CDE 分级。
→ 本切片普通档**默认取较宽的 CDE=168h（7天）**，config 显式声明 `customer_grade_default: CDE`；
客户级别字段已登记 config（9Da3uSfi），待数据补齐后做 SAB/CDE 收紧，不阻塞本期。
优先级字段 uuid 实测 **field012**（枚举 最高/较高/普通/较低，与 SLA 四档 1:1）。

### 1.3 "售后 / 成熟产品" 界定实测（2026-12-06）
- **售后**：ONES 有权威视图 **4BBG8PZT「JF-产品售后工单-超7天未解决」**（219 条），
  condition = 工作项类型∈{工单 83ufpXoB / 子工单 3kHAYgap}、状态排除{已完成 WiXQ6mhf、END SmYe4rCQ}、工单开始≤7天前。
  K7/K15 工单全集用 issueType 83ufpXoB 直查；"售后"以该视图口径/工单类型界定。
- **工单起止字段 uuid**：工单开始时间节点=`SnMd7pEp`、工单完成时间节点=`SHhoWvPT`（自定义 ONESDATE）。
- **成熟产品**：工单属性与产品关联上**均无"成熟度/产品阶段"现成字段**（实测 #402629/#400468 全属性，无 GA/阶段/生命周期）。
  → 经营书"成熟产品"是业务口径，本期用 **`config/ones_mature_products.yaml` 产品线/产品清单映射**落地（owner 核定清单）；
  清单未核定前 K15 输出 `coverage` 并标 live-partial，**不**用全量冒充成熟产品口径。

---

## 2. 方案架构（复用 v1.0，不另起炉灶）

```
ONES (cookie 鉴权 GraphQL)
  └─ OnesGraphqlClient（新建，integration/adapters）
       · 纯 HTTP；cookie 由 oa-live profile 经 CDP 导出缓存，过期自动刷新
       · query_tasks(filterGroup, fields, limit/pagination)
       · query_view_detail(view_uuid)
  └─ BclassExtractor（新建，integration 或 cockpit/extractors）
       · 拉实施任务 / 工单原始记录 → 落原始快照表（可追溯、可复算）
cockpit/ones_sla.py（新建，algorithm_ref 已在 registry 占位）
       · 纯函数：implementation_rate / ticket_rate / ticket_duration_change
cockpit/snapshot.py（扩展）
       · K6/K7/K15 写值 + data_status(live/placeholder) + 分母/样本数 extra_json
config/ones_sla.yaml（新建，受控，带 wiki 版本指针）
       · 优先级→对外SLA阈值档；客户分级策略；基准期定义
```

遵循 RESEARCH 的硬约束：
- **measure / derived 分层，比率不在单条 SQL 嵌套**：及时率=ratio 纯函数（及时数/可判定数）；K15=derived（本期时长统计量相对基准）。
- **唯一纯函数**：UI/API/导出/复算全调 `ones_sla.py`。
- **空值留空**：缺计划日期或缺实际起止的记录不进分母、不计及时也不计超期，只计 `unknown`；指标 data_status 据覆盖率决定 live/live-partial/placeholder。

---

## 3. 字段映射（建设时以实测再校验，落成常量表，禁止散落魔法 uuid）

| 用途 | ONES 标识 | GraphQL 取法 |
|---|---|---|
| 团队 | RZxvwUZ8 | 路径参数 |
| 实施任务类型 | issueType 87NHT5Ye | filterGroup |
| 子实施类型 | WXm4ie9N/DJbt7nYg/TXaMJnNP/LY7Ja4Xq | subIssueType（如需细分） |
| 工单类型 | issueType 83ufpXoB | filterGroup |
| 计划开始/结束 | — | `planStartDate` / `planEndDate`（秒） |
| 实际开始(实施/工单) | 自定义 field D7DEhUBB（实施"任务开始时间节点"） | `_D7DEhUBB(unit:ONESDATE)` |
| 实际完成 | 自定义"完成时间节点"（建设时实测 uuid） | `_<uuid>(unit:ONESDATE)` |
| 状态 | status.category | to_do/in_progress/done（done 含关闭/已发布等，需归一） |
| 优先级 | 工单自定义"优先级"（最高/较高/普通/较低） | 建设时实测 field uuid |
| 权威视图 | K6 BVL9LsVB；K15 时长核定 4BBG8PZT；字典页 K7 工单视图 | user_filter_views/detail 交叉校验筛选口径 |

> 时间单位注意：任务 `createTime` 是**微秒**，`planStartDate` 是**秒**，自定义 ONESDATE 需在响应中确认单位。建设时统一转 UTC-naive datetime 并在测试里钉死。

---

## 4. 三个指标算法（验收以纯函数对黄金样例逐行测试）

### K6 实施部署及时率（3 月滚动，提前=及时）
- 集合：近 3 月**实际完成时间节点**落在窗口内的实施任务（87NHT5Ye）。
- 可判定：`planEndDate` 与实际完成都非空。及时 = 实际完成日期 ≤ planEndDate（提前/按时）。
- 输出：`rate=及时/可判定`；附 `eligible / unknown(缺日期) / coverage=可判定/全集`。
- 空值按 owner 口径留空：unknown 不进分母。
- KPI 字典 K6 视图 BVL9LsVB 是"超7天未完成"异常视图（仅未完成、480条），**不作为 K6 分母来源**，仅作风险交叉验证；K6 用全量类型直查。

### K7 工单解决及时率（对外 SLA，3 月滚动）
- 集合：近 3 月**已解决**（status 归一为 done 且有完成时间节点）工单（83ufpXoB）。
- 耗时（小时）= 完成时间节点 − 开始时间节点。
- SLA 阈值：按优先级查 config；客户分级按 O-1 结论。及时 = 耗时 ≤ 阈值小时数。
- 较低/非故障（"同迭代周期"）不纳入及时率，单列计数。
- 输出：`rate=及时/可判定`，附分档明细（每档：样本/及时/超时/中位数耗时）。
- 在途工单超 SLA 不进及时率分母，输出 `open_overdue` 预警计数（供 PROCESS-RISK #12 复用）。

### K15 工单时长下降（derived，经营书口径：成熟产品售后工单，年度同比 -5%）
- 集合：当年（2026）售后工单（83ufpXoB/3kHAYgap）中，**所属产品∈成熟产品清单**且已解决、起止齐全者。
- 时长（小时）= 完成时间节点 SHhoWvPT − 开始时间节点 SnMd7pEp。
- 统计量：**中位数**（抗长尾）。
- `change=(2026 期中位数 − 2025 同期中位数)/2025 同期中位数`，目标 **≤ −0.05**。
- 基准＝**2025 年度同比**（owner 拍板，非滚动3月）；考核映射经营书"每少1个百分点扣20分"。
- 成熟产品清单未核定 → K15 data_status=live-partial 并输出 coverage，绝不拿全量顶替。

### 三态与 data_status
- 复用 `classify_status`：无值→占位。新增覆盖率门槛（建议覆盖率<20% 或可判定样本<30 → live-partial 并在 UI 标灰；完全无数据 → placeholder）。具体阈值验收时定，写进 config。

---

## 5. 数据模型 / 快照扩展

- 新建原始表：`ones_impl_task_snapshot`、`ones_ticket_snapshot`
  （task_uuid, number, 优先级, 状态category, 计划起止, 实际起止, 拉取批次, 原始json摘要）。
- `cockpit_kpi_value` 写 K6/K7/K15：value + data_status + `extra_json` 存 eligible/unknown/coverage/分档明细。
- 迁移走现有 schema 版本机制，幂等；不破坏 A 类既有数据。

## 6. 采集与调度（闭环铁律：可持续触发）

- 采集脚本建成后**必须**接 launchd（天级）+ scheduler-guard manifest 登记 + scheduling 意图声明，三齐才算闭环；
  用 `launchctl kickstart` 真实触发验证，禁止只看 plist 存在。
- cookie 刷新失败 → 明确报错（"数据源不可用=缺陷"），不得静默产 placeholder 冒充成功。

## 7. 验收标准（先定，再写测试）

1. **纯函数黄金样例**：K6/K7/K15 各 ≥6 条构造样例（及时/超时/跨月/缺计划/缺实际/较低档），手算对拍，比率与 K15 变化逐行一致。
2. **真实数据冒烟（真实 HTTP，非 mock 网络）**：用 live cookie 各拉一页，断言字段非空率、时间单位换算正确，落库行数=拉取行数。
3. **SLA 套档**：四个优先级 + 客户分级（O-1）映射 100% 单测覆盖；未知优先级不静默归并，报 unknown。
4. **空值留空**：缺日期记录不进分母，coverage/unknown 计数正确，UI 显示"部分可得"而非假率。
5. **端到端**：采集→快照→KPI 值→驾驶舱页面 K6/K7/K15 由占位变真值（或 live-partial），三态颜色与容差正确。
6. **回归**：A 类 K1–K5 数值零变化；pre-commit 全绿。
7. 产出 `VERIFICATION-BCLASS-ONES-SLA-v1.0.md`（证据：截图/查询/样例对拍），完成后当日 registry 登记 + coverage 100%。

## 8. 取舍与风险

- 用 GraphQL 直查而非浏览器导出：稳定、可无人值守、字段全；代价是 cookie 生命周期管理（用 oa-live 刷新兜底）。
- 计划日期全量仅 22%：如实呈现覆盖率，近期 48% 说明录入改善；不用历史稀疏段稀释结论，支持按时间窗看趋势。
- ONES 内置 SLA 不可用 → 自维护 SLA config（带 wiki 版本），wiki 改阈值时需有刷新/对账机制（后续可加 wiki 页变更检测）。
- 不碰任何对外写操作；只读 ONES。

## 9. 开放点收口
- ~~O-1 客户级别~~：已核实无字段，默认 CDE 宽档。
- ~~O-2 K15 基准/范围~~：owner 拍板＝成熟产品售后工单、2025 年度同比、-5%（见 §1.3 / §4 K15）。
- **遗留（不阻塞 K6/K7）**：成熟产品清单 `config/ones_mature_products.yaml` 需 owner 核定；核定前 K15 live-partial。

> 2026-02-06 owner「同意，继续」=审核通过，进入建设。
