# BDMS 经营驾驶舱（Management Cockpit）详细设计 v1.0

| 项 | 值 |
|---|---|
| 文档编号 | DESIGN-DASHBOARD-COCKPIT-v1.0 |
| 版本 | v1.0 d1（2026-12-04） |
| 层级 | L4 专有业务层（BDMS）模块 |
| 模块编码 | `cockpit`（新建，区别于旧 `dashboard` 自定义看板） |
| 状态 | **已审核通过（2026-12-05 Rex）**，进入 M1 建设 |
| 权威口径 | DELIVERY-STATE-MACHINE-v1.0、KPI-DICTIONARY-v1.0、PROCESS-RISK-MAPPING-v1.0（2026-12-02 Rex 拍板，已入库 commit 028e9a5） |
| 取代关系 | 本文档取代 DESIGN-DETAIL-DASHBOARD-v2.1（2026-09 旧版，12 KPI/自由SQL多看板）作为驾驶舱建设基准；旧 `dashboard` 模块自定义看板能力收敛见 §10 |
| 调研输入 | RESEARCH-DASHBOARD-BEST-PRACTICE-v0.1（编制中）、GAP-ANALYSIS-DASHBOARD-COCKPIT-v0.1 |

---

## 0. Rex 决策基线（2026-12-04，12 条 + 数据通路 2 条，不可在建设中擅改）

| # | 决策 |
|---|---|
| D1 | 15 KPI 一次摆齐，**缺数据先占位**，保证整体 Web UI 完整；后端按数据成熟度分期 |
| D2 | 北极星＝**确收度达成差距 + 预测**（结果导向/偏经营），为首屏主视觉 |
| D3 | ONES 数据期望日频，但**无官方 API、本期不设定时任务，由 Rex 手动触发导入**；页面必须显示数据时点，不假装实时 |
| D4 | KPI1/2 财报侧：复用 revenue_analysis 履约项粒度资产，一期核实并优化/补齐口径（动态月列、合同归档日期、新签/递延聚合） |
| D5 | **逐履约项 × 每周期持久化状态**，支持 MoM/YoY、卡点停留时长、状态恶化分析 |
| D6 | 截止日：驾驶舱判定用**当天**；月报复算用**当期最后一天** |
| D7 | KPI4/5 的 -9999＝当期未填写，**不计偏差、不进扣分分母**；默认经营口径（月数），可切月报口径（系数） |
| D8 | 风险区一期仅**站内风险清单 + 确认/升级/忽略三动作留痕**（操作人/时间/原因）；通知（企微/邮件）本期不做 |
| D9 | "忽略"采用**带时限抑制**（抑制到下一周期复算重新出现），不做永久消除 |
| D10 | 重点客户：以**客户名称/最终用户名称**为维度，**年度合同金额 ≥ 50 万自动列入**；同时提供**人工核定**为重点客户的系统功能 |
| D11 | 角色固定为 项目管理部 / 客户服务部 / 交付技术部 / 全部，保留角色管理功能；部门视图＝该部门负责 KPI 子集 + 相关风险。**一期只做"交付中心总览"一个视图**，角色视图数据模型与接口预留 |
| D12 | **废弃自由聚合 SQL 数据源**，收敛为受控指标注册表；用户自定义仅限选卡片/布局，不得改口径 |
| D13 | 北极星预测模型（2026-12-05 Rex 拍板）：**M3 自底向上台账加总为主**（复用 revenue_analysis forecast_engine：YTD实际+锁定+future桶）+ **M2 近3月趋势外推作对照线**（分叉大即战略预警）；**M4 阶段转化概率加权仅预留数据结构/接口、一期不启用**（概率参数后续由 Rex 校准）；明确不做 M5 时间序列/M6 ML（月度样本不足、黑盒不可审计） |
| D14 | KPI4/5 汇总分母（2026-12-05 Rex 拍板）：**C 双口径并列**——默认 A 复刻月报（分母=全部履约项，含未填写/未实施，扣分=0 仍在总体；用真实行数，不复刻 COUNTA 把表头计入的 +1 瑕疵），同时展示 B 严格考核口径（分母=进入考核且已填写=跨月∈是/否）；Rex 需看到两者再定优化方向 |
| D15 | KPI4 经营口径＝**日历月差** `(YEAR(AE)-YEAR(AF))*12+(MONTH(AE)-MONTH(AF))`（与 Excel BS 列年月比较同款），非天数÷30；月数偏差分母参考 Excel 公式＝全量履约项（与 D14 默认 A 一致，未填写行计 0）；驾驶舱默认月数、可切月报扣分系数口径 |
| D16 | K3 材料合格率（Rex 授权按助手理解执行）：以交接表月份为提交月；财务已给结论才进分母（合格+不合格，流程中空白不进）；确收交接『财务是否接收』、验收交接『是否接收/是否合格』，凡『是』开头（含 是-最终用户/是，7月确收）判合格，『否』判不合格；同一 BI-履约ID 当月多次交接取最终结果 |
| D17 | 重点客户 50 万计量（M3）：**含税金额**（系统默认含税口径）；**同一最终用户名下多份合同合并计** 50 万；客户名称≠最终用户时**以最终用户名称为准**归并；自动列入 + 人工核定（D10） |
| D18 | 人工填报 KPI8-12（M4 前）：数据源由 Rex 按月提供；字段先由助手按理解起草台账模板，再与 Rex 渐进明细；周期暂定月 |
| D19 | B 类 KPI6/7/13/14/15 取数：本期用 Rex 提供的 ONES 筛选器 + **浏览器自动化自动导出**（与人工导出同效，非官方 API，仍属手动触发性质，不设定时任务） |
| D20 | K1/K2 确收度口径（2026-12-05 Rex 拍板）：(a) **个数单位＝履约义务**（财报 `预算执行表` G 履约ID ↔ ONES BI-履约ID 同级，YS 为预算明细变体）；当前统计均为金额口径、**无个数口径黄金单元格**，AC3 改为按 Excel 原始行**确定性推导锁"定义基准"回归 fixture**（不宣称逐格对齐）。(b) 分子严格按字典＝ONES 状态∈{交付邮件已归档,验收文件交接中,验收文件已归档} **且** 财报该履约义务已有实际入账；驾驶舱**并列展示**「交付完成率」与「财务确收率」，差额＝已交未确收在途盘。(c) G 精确命中才自动判定；未命中跑「合同号相容 + 服务名↔ONES标题相似度」仅生成**候选建议**，一律进**待核定队列**（不自动计入分子），分 `有候选待确认`/`财报无此合同` 两类；这些项**留在分母、不计分子**，绝不静默剔除。实测 202606：分母 K1=1145/K2=2567，精确命中率 89.3%/75.5%，未命中中 85% 财报无此合同号（新签未排预算）|
---

## 1. 目标与范围

### 1.1 一期目标
1. 单页"交付中心总览"驾驶舱：15 KPI 卡（缺数据占位）+ 确收度差距/预测主区 + 九级履约项风险区 + 下钻。
2. 九级履约项状态机引擎（纯函数、可单测、与黄金基准公式逐行对齐）。
3. 逐履约项 × 周期状态快照（支持趋势/停留时长/恶化/MoM/YoY）。
4. 风险自动判定 + 三动作留痕（忽略带时限抑制）+ 重点客户 50 万规则与人工核定。
5. 手动导入驱动：Rex 人工触发 ONES CSV / 财报 Excel 导入，系统记录数据批次与时点。

### 1.2 一期不做（明确排除）
- ONES API 自动采集、launchd/cron 定时（D3）。
- 企微/邮件/站内信通知升级（canonical 已声明本期不做）。
- 多角色视图落地（仅预留，一期总览一个）。
- 用户自由 SQL、自由指标、自由多驾驶舱（D12 废弃）。
- forecast Part B（ONES 实时）不在本期；确收度预测仅基于已导入财报/ONES 数据。

### 1.3 验收标准（先于编码冻结，编码后逐条真实运行验证）
- AC1 九级状态机：用 202606 黄金基准「签约」全量行，引擎判定码与 Excel BD(56) 数组公式结果**逐行 100% 一致**。
- AC2 KPI4/5：对 202606 数据复算 BT/BX 扣分与三级统计（个人/部门/中心），与黄金基准一致；-9999/未实施/交付异常行被正确剔除。
- AC3 KPI1/2：确收度按新签/递延分组，数值与当期财报/人工口径核对一致（以人工核定后为准），并展示目标差距（56%/100%）。
- AC4 状态快照：同一批数据重复导入不产生重复快照（按 批次+履约项+截止日 幂等）；跨两批可算出状态流转与停留时长。
- AC5 风险三动作：确认/升级/忽略均落库留痕（操作人/时间/原因）；忽略带 suppress_until，下一周期复算自动重新出现。
- AC6 重点客户：年合同额≥50万自动命中；人工核定/取消生效；以客户名+最终用户名归并。
- AC7 占位 KPI（B/C 类）在无数据时明确显示"待接入/待填报"，不显示 0 或假数。
- AC8 数据时点：每张卡/每个区显示来源批次与截止日；手动导入后刷新。
- AC9 Web UI 真实浏览器 E2E（人工操作模拟，覆盖总览加载→KPI 卡→风险区筛选→三动作→下钻），非 TestClient。

---

## 2. 架构总览

```
[手动导入]  Rex 触发
  ONES 周报 CSV（签约/POC/异常） ──┐
  财报 Excel（预算执行/计划确收底稿）├─→ importer（复用现有 delivery_report / revenue_analysis）
  OA/合同（归档日期，后续接入）    ─┘        │
                                            ▼
                          import_batch（批次/来源/截止日/导入时间/行计数/校验）
                                            │
              ┌─────────────────────────────┼──────────────────────────────┐
              ▼                              ▼                               ▼
   履约项周期宽表(源)              cockpit_state_engine            cockpit_kpi_engine
   dr_sheet_row / 财报宽表          （九级纯函数判定）              （受控指标注册表取数）
              │                              │                               │
              │                              ▼                               ▼
              │                  cockpit_pob_state_snapshot      cockpit_kpi_value（KPI×周期快照）
              │                  （逐履约项×截止日，幂等）         （版本化、可追溯）
              │                              │                               │
              └──────────────┬───────────────┴───────────────┬───────────────┘
                             ▼                                ▼
                  cockpit_risk_item（自动风险）       cockpit_key_account（重点客户）
                             │  人工三动作（留痕）
                             ▼
                  cockpit_risk_action（ack/escalate/suppress + suppress_until）
                             │
                             ▼
              FastAPI /api/cockpit/*  →  单页 Web（总览：KPI 卡 + 确收度差距/预测 + 风险区 + 下钻）
```

设计原则（与旧版差异）：
- **口径下沉为代码资产**：状态机、KPI 算法是版本化的纯函数模块，单一实现，UI/API/导出都调它，不允许第二份算法（D12）。
- **批次驱动、时点可见**：一切数字挂到 import_batch 与截止日，手动导入即产生可追溯快照。
- **写操作收敛**：驾驶舱只写自己的快照/风险动作/重点客户表，源数据只读。

## 3. 数据模型（SQLite 新增表，cockpit_ 前缀）

### 3.1 import_batch（导入批次）
| 列 | 说明 |
|---|---|
| id PK | |
| source_kind | ones_weekly / finance_budget / finance_draft / oa_contract |
| source_file | 原始文件名 + sha256 |
| period_label | 期间（如 202606 / 2026-W49） |
| cutoff_date | **截止日**：驾驶舱判定用当天；月报复算用期末（D6） |
| imported_at / imported_by | 导入时间 / 操作人（手动=Rex） |
| row_count / status / check_note | 行数 / success,failed / 校验结论 |

### 3.2 cockpit_pob_state_snapshot（逐履约项×周期 九级状态，核心表）
| 列 | 说明 |
|---|---|
| id PK | |
| batch_id FK→import_batch | |
| cutoff_date | 判定基准日 |
| bi_pob_id | BI-履约ID（精确键；可空时用 ONES 履约项ID） |
| pob_title / project_id / project_status(I) / dept / owner | 冗余维度 |
| lifecycle_ab | AB 生命周期 8 值 |
| exception_ac | AC 异常/变更类型 |
| plan_delivery_af / plan_accept_ak / baseline_close_k | 三个到期日 |
| state_code | **1..9 九级码（引擎输出）** |
| is_key_account | 当期重点客户标记（冗余，便于风险升级） |
| 唯一约束 | (batch_id, bi_pob_id, cutoff_date) 幂等；同一截止日重导走 upsert |

> 该表即"周期快照事实表 + SCD 思路"：每个截止日全量定格一份履约项状态；流转/停留时长由相邻 cutoff 的 state_code 窗口比较得出（详见调研结论章）。

### 3.3 cockpit_kpi_registry（受控指标注册表，D12）
代码/种子内置 15 行，**不开放运行时自由 SQL**：kpi_code、名称、权重、目标值、目标方向(≥/≤)、责任部门、类型、data_class(A现有/B待ONES视图/C人工填报)、algorithm_ref(引擎函数名)、口径版本、enabled。 **容差字段 tolerance**（amber 容忍带，红黄绿三态 met/partial/miss 用；初值由 Rex 校准、按季复盘）。

### 3.4 cockpit_kpi_value（KPI×周期 值快照，版本化）
batch_id、kpi_code、cutoff_date、period_grain(month/quarter/year)、value、unit、numerator、denominator、target、status(met/partial/miss)、data_status(ok/placeholder/manual)、calc_version；唯一 (batch_id,kpi_code,cutoff_date,period_grain)。

### 3.5 cockpit_risk_item（自动风险项）
由状态码 2/3/5/6/8 及 PROCESS-RISK 规则生成：risk_key（幂等键= cutoff+bi_pob_id+rule_code）、state_code、rule_code、level(中/高)、title、evidence_json（判定依据，留存到期日/异常类型）、auto_escalated（重点客户是否自动升级）、current_status(open/ack/escalated/suppressed/closed)。 **hit_count / last_recalc_at**（同一 risk_key 重复命中累加计数并刷新最近复算时间，便于识别反复出现，仅更新不抹历史）。

### 3.6 cockpit_risk_action（人工处置留痕，D8/D9）
risk_fk、action(ack/escalate/suppress)、operator、action_at、reason、suppress_until（仅 suppress；=下一周期截止日，到期复算自动重开）、audit_hash。

### 3.7 cockpit_key_account（重点客户，D10）
customer_name、end_user_name、annual_amount、auto_rule_hit(年额≥50万)、manual_designated(人工核定)、designated_by/at、effective_year、status；唯一 (customer_name,end_user_name,effective_year)。归并规则（同名/最终用户）在 master_data 维护别名表。

### 3.8 cockpit_role_view（角色视图，一期仅预留，D11）
role_code(项目管理部/客户服务部/交付技术部/全部)、kpi_code 集合、风险过滤维度；一期只 seed "全部=交付中心总览"。

---

## 4. 九级状态机引擎（cockpit_state_engine）

纯函数 `classify(row, cutoff) -> (state_code, evidence)`，严格实现 DELIVERY-STATE-MACHINE §1 的 IFS 短路顺序，自上而下：

| 码 | 判定（全部 AND） |
|---|---|
| 1 | AB∈前段{实施未开始,义务已拆分,实施进行中,实施已完成,交付邮件交接中} 且 (AF≥cutoff 或 AF 空) 且 AC≠交付异常 |
| 2 | 同前段 且 AF<cutoff 且 AC≠交付异常 |
| 3 | 同前段 且 AC=交付异常 |
| 4 | AB∈{交付邮件已归档,验收文件交接中} 且 (AK≥cutoff 或 AK空) 且 AC≠验收异常 |
| 5 | 同组 且 AK<cutoff 且 AC≠验收异常 |
| 6 | 同组 且 AC=验收异常 |
| 7 | I≠已归档 且 AB=验收文件已归档 且 (K≥cutoff 或 K空) |
| 8 | I≠已归档 且 AB=验收文件已归档 且 K<cutoff |
| 9 | I=已归档 |

实现铁律：
- 日期空值＝未到期（落正常侧），不误报；异常 AC 优先于到期判断；交付段(1-3)/验收段(4-6)按 AB 硬分界。
- 输入日期统一为 date；AF/AK/K 来源即 CSV col32/37/11；I=col9；AB=col28；AC=col29。
- evidence_json 记录命中分支与比较值，保证可审计。
- AC1 验收：以黄金基准「签约」BD(56) 全量逐行对齐（黄金基准读 cached value，引擎读源列重算）。

## 5. KPI 引擎与 15 指标映射（cockpit_kpi_engine + registry）

| code | 指标 | 类 | 一期算法/数据 | 占位策略 |
|---|---|---|---|---|
| K1 | 新签确收度 | A | Σ实际确收/Σ计划应确收（新签，归档年=当年），BI-ID 关联财报动态月列，目标56% | 数据缺→placeholder |
| K2 | 递延确收度 | A | 同 K1，签约年<当年，目标100% | placeholder |
| K3 | 材料合格率 | A | 财务已结论提交中合格占比（确收/验收交接"是否接收=是"），当月多次取最终 | placeholder |
| K4 | 交付计划偏差率 | A | 经营口径月数(默认)/月报系数 BT 双视图；-9999 剔除；三级统计 | placeholder |
| K5 | 实际交付偏差率 | A | 同上，BX；未实施=0、AE/AG 缺=-9999 剔除 | placeholder |
| K6 | 实施部署及时率 | B | 需 ONES 实施任务视图（暂无通路）；3月滚动、提前=及时 | **占位"待接入"** |
| K7 | 工单解决及时率 | B | 需 ONES 工单视图 | 占位 |
| K15 | 工单时长下降 | B | 需 ONES 工单时长视图，较基准 -5% | 占位 |
| K8/K9/K10 | AI 赋能 | C | 人工台账，目标 4/2/2 项 | 占位+录入入口 |
| K11/K12 | 资产沉淀 | C | 人工月度台账（团队提交数），目标10/10 | 占位+录入 |
| K13/K14 | 客户投诉率 | C | 人工填报：13 投诉/当年交付项目；14 投诉/(实施+工单)，目标≤1% | 占位+录入 |

K1/2 一期优化项（D4，AC3）：① 统一 93/45 列双布局的「预算执行-YYYYMM」取数为"当期实际确收（财务入账月）"；② 接入并校验合同归档日期，落地新签/递延分类；③ 履约项粒度聚合到两组并接年度目标，产出差距=实际率−目标率与差距金额。
预测（D2/D13 北极星）：**M3 台账加总为主**——年度投影=YTD实际确收+锁定口径(今年到期必交)+future桶(在途)，复用 `revenue_analysis/forecast_engine.py`，再换算新签/递延确收度%年末落点(投影确收÷计划应确收)；**M2 对照线**——近3月实际确收节奏的移动平均/线性外推（纯Python无重依赖），与 M3 投影分叉超阈值时高亮战略预警；**M4 预留**——按九级状态的阶段转化概率加权（乐观/中性/悲观情景），一期只建概率参数表与接口、UI 不露出、不参与合计；不做 M5(ARIMA/ETS)/M6(ML)。全程标注"基于已导入批次，非 ONES 实时"。

## 6. 风险闭环与重点客户

- 风险生成：状态码 2/5/8→中；3/6→高（DELIVERY-STATE §3）；PROCESS-RISK 的 SLA/POC/提前实施等 B 类规则一期随数据缺位仅登记 rule_code、不产出（避免无米之判）。
- 自动升级：命中 cockpit_key_account 的客户，中风险自动提级并置 auto_escalated。
- 三动作（D8）：ack 确认 / escalate 升级 / suppress 忽略。全部写 cockpit_risk_action（operator/at/reason）。
- 忽略语义（D9）：suppress 必填 suppress_until（默认=下一周期截止日）；在 suppress_until 前的同一 risk_key 不重复打扰，到期后下一截止日复算重新 open。**不提供永久删除**。
- 关闭：状态码转 1/4/7/9 后，下一周期复算自动 closed（留快照）。

---

## 7. 接口与 Web（FastAPI，路径前缀 /api/cockpit）

| 方法 路径 | 作用 |
|---|---|
| GET /overview?cutoff=&role=all | 总览聚合：15 KPI 卡（含 data_status/placeholder）+ 确收度差距/预测 + 风险计数 |
| GET /kpis?cutoff=&grain=month | KPI 值列表（带 numerator/denominator/target/批次时点） |
| GET /kpis/{code}/drill | 单 KPI 下钻到履约项明细 |
| GET /risks?level=&state=&dept=&key= | 风险清单（分页/筛选） |
| POST /risks/{key}/action | 三动作（ack/escalate/suppress + reason + suppress_until），写留痕 |
| GET /pobs/{id}/timeline | 逐履约项状态流转/停留时长（跨 cutoff） |
| GET /key-accounts / POST /key-accounts | 重点客户列表 / 人工核定或取消 |
| POST /import/ones-weekly · /import/finance | **手动导入触发**（Rex 操作），返回 batch_id 与校验结果 |
| GET /batches | 批次/数据时点列表 |

所有读响应携带 `batch_id` 与 `cutoff_date`，前端在页首显示"数据截至 YYYY-MM-DD（批次…）"（D3）。

## 8. 单页 Web UI（一期总览，D1/D2/D11）

信息架构（自上而下）：
1. 页首：数据时点 + 手动「导入更新」入口 + 截止日（驾驶舱=当天）。
2. **北极星主区**：新签确收度 / 递延确收度 大卡——实际率 vs 目标（56%/100%）差距条 + 差距金额 + 趋势/预测 sparkline（MoM/YoY）。
3. 15 KPI 卡栅格：A 类真实值、B/C 类**统一占位态**（"待 ONES 视图接入"/"待人工填报"+录入入口），保证版面完整不跳变（D1）。
4. 九级风险区：按 高/中 分组，状态码筛选、重点客户标记、三动作按钮、忽略到下期提示。
5. 下钻：KPI/风险 → 履约项明细 → 单履约项状态时间线（恶化/停留时长）。

## 9. 文件结构（新增模块，不动并行会话在改的 web/main.py 既有内容，新增路由以独立 router 挂载）

```
src/bdms/modules/cockpit/
  __init__.py
  state_engine.py        # 九级纯函数（AC1）
  kpi_engine.py          # 受控 registry + 15 KPI 算法（AC2/AC3）
  deviation.py           # KPI4/5：-9999 剔除 + 月数/系数双口径
  snapshot.py            # 幂等状态快照、流转/停留时长（AC4）
  risk.py                # 风险生成 + 三动作 + suppress（AC5）
  key_account.py         # 50万规则 + 人工核定 + 归并（AC6）
  importer_hook.py       # 手动导入批次接线（复用现有 importer）
  service.py / api.py    # 聚合服务 + FastAPI router
  migrations/cockpit_0001.sql
src/bdms/web/templates/cockpit.html
tests/cockpit/test_state_engine_golden.py   # 黄金基准逐行（AC1）
tests/cockpit/test_deviation_golden.py      # BT/BX 对齐（AC2）
tests/cockpit/test_kpi_recognition.py       # K1/K2（AC3）
tests/cockpit/test_snapshot_idempotent.py   # AC4
tests/cockpit/test_risk_actions.py          # AC5
tests/cockpit/test_key_account.py           # AC6
tests/cockpit/test_placeholder_ui.py + e2e_cockpit_real_browser.py（AC7/8/9）
```

## 10. 与旧 dashboard 模块关系（D12）

- 新建 `cockpit` 为经营驾驶舱权威实现；旧 `dashboard` 的 SQL 数据源注册（dashboard_data_source.aggregate_sql 自由 SQL）**停用写入口、降级不暴露**，既有自定义多看板在一期不删数据但不在新驾驶舱提供自由 SQL 编辑。
- 旧 dashboard 已验证可复用：快照机制（_write/_read_snapshot）、下钻 drill_down、月报 connector——cockpit 在这些只读能力上取数，不重复造。

## 11. 建设分期（手动导入前提下）

- **M1 状态机+快照底座**：state_engine（黄金逐行 AC1）+ import_batch + snapshot 幂等（AC4）。
- **M2 A 类 KPI**：deviation（AC2）+ K1/2/3（AC3）+ 受控 registry + cockpit_kpi_value。
- **M3 风险闭环+重点客户**：risk/key_account（AC5/6）。
- **M4 总览 Web + 占位 + E2E**：cockpit.html/API（AC7/8/9），北极星主区，B/C 占位。
- **M5 验收**：VERIFICATION 报告 + registry 入册（走资产生命周期闭环）。
- B 类（K6/7/15）待 ONES 视图数据可得后另立切片；C 类录入台账可在 M4 占位后补。

## 12. 测试策略
- 黄金基准对齐是硬门禁：状态机与 BT/BX 必须与 Excel 逐行一致才允许合并。
- 真实数据跑通：用 202606/202608 实际 CSV+财报导入。
- Web 安全/交互用真实 HTTP + 人工模拟浏览器 E2E（遵守不用 TestClient 测网络/操作路径的规范）。

---

## 13. 业界最佳实践调研与方案取舍（来源详见 RESEARCH-DASHBOARD-BEST-PRACTICE-v0.1）

> 调研覆盖四来源面（2026-12-04）：AI/分析平台官方文档（dbt MetricFlow/Semantic Layer、Cube、Looker LookML）、社区 metric layer/headless BI 争论、GitHub 开源实现（Cube 21.3k★ / Lightdash 6.3k★ / dbt-labs/metricflow 1.9k★ / metrics_layer）、Clawhub（cockpit 关键词 0 命中、无可复用资产）。

### 13.1 采纳的模式
1. **指标即代码的最小语义层**（dbt/Cube/LookML 官方一致）：registry 只存元数据+algorithm_ref、绝不存可执行自由 SQL；每个指标唯一纯函数；结果物化版本化。直接落实 D12，根除"同一指标多套数字"。
2. **measure/derived 分层、比率不在单条 SQL 嵌套**（LookML "measure 不能引用 measure" 教训）：K1/2/3/6/7 走 ratio 纯函数；K15、K4/5 双口径走显式 derived。算法对黄金基准逐行可测（dbt：未测的 mart 是 GIGO）。
3. **统一时间轴 time spine（最小版）**：cutoff_date×grain 对齐 MoM/YoY/累计；K6/7 的 3 月滚动即 cumulative window。
4. **周期快照事实表为唯一状态底座 + SCD2 有效期思路算停留**（Kimball 周期快照 + Design Tip #145）：每 cutoff×履约项一行；流转/停留用相邻 cutoff 窗口比较。**SCD2 interval 表一期不物化**，先查询期窗口计算，性能证明确需再加。**不用 event sourcing**——手动周期批量拿不到全量变更事件。
5. **首屏信息架构**（高管看板 5 秒法则）：北极星 2 张大卡 → A 类实数卡（当前值/对目标差距/MoM·YoY/红黄灯四件套）→ B/C 占位卡；反向指标（偏差率/投诉率，越低越好）灯色与箭头反转；sparkline 不自动缩放 y 轴且必带 delta。
6. **风险按 alert lifecycle 建模**（PagerDuty dedup_key / Opsgenie alias / Alertmanager fingerprint+silence）：risk_key 幂等、五态、suppress_until 时限抑制、仅追加 action 日志、自动 closed 留快照、重复命中计数（已落到 §3.5）。
7. 每张卡/区显示批次与截止日，手动导入不假装实时（"刷新频率匹配决策节奏"）。

### 13.2 明确不采纳（防过度工程）
- 不引入 dbt MetricFlow / Cube / LightDash / 独立 headless BI 服务（单管理者+SQLite+手动导入不匹配；多为商业许可/付费 API），只取设计模式。
- 不做运行时自由 SQL / NL2SQL 出高管数字（会绕过治理产生第二套数字，D12）。
- 不做 event sourcing；一期不物化 SCD2 interval、不做 flap 防抖/inhibition（手动触发频率低，未来周期变密再补"连续 N 期恶化才升级"）。
- 不安装任何 Clawhub dashboard/metric 类资产（无贴合能力，自研受控模块）。

## 14. 变更记录
| 日期 | 版本 | 变更 | 状态 |
|---|---|---|---|
| 2026-12-04 | v1.0 d1 | 初稿：Rex 14 条决策 + 九级状态机/15 KPI/风险闭环/重点客户数据模型与接口 + 业界调研取舍 | 待 Rex 审核 |
| 2026-12-05 | v1.0 | Rex 审核通过；D13 预测模型定稿（M3主+M2对照+M4预留）；进入 M1 建设 | **已审核通过** |
| 2026-12-05 | v1.1 | 增补 D14-D19：KPI4/5 双口径分母、日历月差经营口径、K3 跨月归属、重点客户含税/最终用户归并、人工填报、ONES 浏览器自动化导出 | M2 建设中 |
| 2026-12-05 | v1.2 | 增补 D20：K1/K2 个数确收度口径（履约义务单位、交付率/财务率并列、精确匹配+模糊候选待核定队列、定义基准代替黄金格）| M2 建设中 |
