# BDMS 经营驾驶舱（Management Cockpit）业界最佳实践调研 v0.1

| 项 | 值 |
|---|---|
| 文档编号 | RESEARCH-DASHBOARD-BEST-PRACTICE-v0.1 |
| 版本 | v0.1（2026-12-04） |
| 用途 | 为 DESIGN-DASHBOARD-COCKPIT-v1.0 提供业界最佳实践依据；只作设计引用，不替代既有 KPI-DICTIONARY / DELIVERY-STATE-MACHINE / PROCESS-RISK 拍板口径 |
| 访问日期 | 2026-12-04（全部网络来源） |
| 系统约束 | Python + SQLite + FastAPI + Web UI；数据为手动导入的周期快照（Excel/CSV），非实时流式；单管理者（Rex）使用，规模小 |
| 调研纪律 | 每条关键结论点回来源 URL；查不到写「未找到」；不编造 URL 或结论 |

---

## 0. 结论速览（TL;DR）

1. **统一口径**：业界标准做法是「指标即代码（metrics-as-code）+ 语义层/无头 BI（semantic layer / headless BI）」——指标在版本化文本（YAML/代码）里**定义一次**，所有消费方（UI/API/导出/AI）按指标名取数，禁止各自写聚合。BDMS 不必引入 dbt/Cube 这类重型引擎，最小可落地模式＝**受控指标注册表（registry，只存元数据，不开放运行时 SQL）+ 单一纯函数算法模块 + 物化的周期 KPI 值快照**，正好对应设计里的 `cockpit_kpi_registry` / `cockpit_kpi_engine` / `cockpit_kpi_value`。
2. **逐履约项×周期状态**：Kimball 三种事实表里，BDMS 场景＝**周期快照事实表（periodic snapshot fact）为主**（每个截止日对每个履约项定格一行，天然支持 MoM/YoY、密度均匀、无需依赖捕获每次变更），叠加 **SCD Type 2 的 effective/expire 元数据思路**做「同一状态停留时长」。不建议上 event sourcing（手动批量导入拿不到全量变更事件，过度工程）。
3. **驾驶舱信息架构**：北极星指标独占首屏主视觉、其下 4–6 张支撑 KPI 卡；每张卡必须带「对比语境」（对目标 / 环比 / 同比 / 趋势 sparkline 至少两项）；全板统一红黄绿语义；摘要在上、下钻在后（spot → click → drill）。BDMS 的 15 KPI 一次摆齐是业务硬要求，但应做**视觉分层**（北极星 2 张确收度大卡 → A 类实数卡 → B/C 占位卡），避免违背「首屏 5±2」认知负荷。
4. **风险自动判定 + 人工处置**：成熟监控/告警体系（Alertmanager / PagerDuty / Opsgenie）的核心机制是 **稳定去重键（dedup key / alias / fingerprint）+ 状态机（firing/ack/suppressed/resolved）+ 静默/抑制窗口（silence/snooze，带到期时间）+ 仅追加审计日志（activity log）**。BDMS 的 `risk_key` 幂等、ack/escalate/suppress 三动作、`suppress_until` 到期复算重开、`cockpit_risk_action` 留痕，与业界模式一一对应，方向正确。

---

## 1. 来源面 A：AI Agent / 分析智能体官方文档

### A1. dbt Semantic Layer / MetricFlow（官方文档）

- Build your metrics（dbt Developer Hub 官方）：https://docs.getdbt.com/docs/build/build-metrics-intro
  - 访问日期 2026-12-04。要点：MetricFlow 负责「在 dbt 项目里集中定义指标」并「保证数据消费者拿到一致结果（ensure consistency for data consumers）」；用 semantic models + metrics 等熟悉结构「避免重复编码（avoid duplicating coding）」「保证公司指标的数据治理（ensure data governance for company metrics）」。指标在 YAML 中定义。
- dbt 语义层把指标定义从 BI 工具里搬到转换层，定义即代码、随 Git 走 PR/评审/测试/发布；下游工具通过 Semantic Layer API「按指标名而非自己写 SQL」取数（来源：Dawiso 术语页转述 dbt 官方表述，https://www.dawiso.com/glossary/dbt-semantic-layer ，访问 2026-12-04）。
- 指标类型官方五分法：simple（单字段聚合）/ ratio（两指标相除）/ derived（指标表达式组合）/ cumulative（窗口或累计）/ conversion（漏斗转化）。BDMS 的 K1/K2 确收度＝ratio；K6/K7 及时率＝ratio；K15 时长下降＝derived（本期相对基准）。
  - 来源：https://docs.getdbt.com/docs/build/build-metrics-intro ；类型释义另见 https://www.dawiso.com/glossary/dbt-semantic-layer （访问 2026-12-04）。
- 关键边界（官方立场）：MetricFlow **不替代 dbt model**——model 建表、metric 定义聚合；没有经过测试的 mart，指标层只会「garbage-in-garbage-out」。对 BDMS 的启示：指标纯函数必须建立在已校验的导入宽表之上（对应 AC1/AC2 黄金基准对齐）。
  - 来源：https://infinisynapse.com/zh/blog/dbt-semantic-layer （转述官方文档地图，访问 2026-12-04）。
- 部署边界：MetricFlow 引擎本身已开源（Apache-2.0，2025-10 起），但**托管 Semantic Layer API（供 BI 工具查询）仍需 dbt 付费版**；指标 YAML 定义本身在自有 Git 仓库内。
  - 来源：https://www.celestinfo.com/semantic-layer-dbt-metrics.html （访问 2026-12-04）。

### A2. Cube（官方文档 / 官方文章）

- 官方「What Is Headless BI?」：https://cube.dev/articles/what-is-headless-bi （访问 2026-12-04）。
  - 明确区分两层：**semantic layer（被治理的模型：metrics/dimensions/joins/access rules）** 与 **headless BI（让该模型独立于某个看板产品被复用的分析架构）**；「每个 headless BI 背后都需要 semantic layer，否则只是把重复逻辑搬到一堆 API 里」。
  - 直击 BDMS 的核心担忧：「如果每个界面都在自己代码里算 active customer / net revenue，组织最终会得到好几个看起来都对、却没有唯一真相源的数字（several correct-looking numbers and no obvious source of truth）」。
  - 对 AI Agent 的意义：Agent 直接对原始表会每次自行推断 join/grain/口径而算错；语义层给它「certified metrics + 权限 + 可追溯回产生该数字的定义」。
- Cube 官方仓库自述（GitHub）：「Define metrics, dimensions, joins, and access rules once in code, then expose them through SQL, REST, and GraphQL APIs」「Cube Core is headless: it doesn't ship a UI」。
  - 来源：https://github.com/cube-js/cube （访问 2026-12-04）。
- 数据模型核心抽象：cube = dimensions + measures + segments；measure（聚合）与预定义 join 在服务端求值，因此「无论哪个客户端结果都一致」；并有 pre-aggregation 加速。
  - 来源：https://dbcode.io/docs/supported-databases/cube （Cube 语义层在 VS Code 的说明，访问 2026-12-04）。

### A3. Looker LookML（Google Cloud 官方文档）

- 官方「Derived tables in Looker」：https://docs.cloud.google.com/looker/docs/derived-tables （访问 2026-12-04）。
  - LookML 用 `view`（含 dimension / measure）+ `explore`（管 join）把业务口径定义在 Git 托管的 `.lkml` 工程里；measure 在核心 view 定义一次、被原生派生表（NDT）复用，官方 looker-skills 明确称这是「Single Source of Truth」并能「Code Drift Prevention」。
  - 来源：https://github.com/looker-open-source/looker-skills/blob/main/skills/lookml-view/references/derived_table.md （访问 2026-12-04）。
- LookML 的结构性局限（对 BDMS 选型有参考）：**measure 不能直接引用另一个 measure**；比率/加权/复合指标需要派生表或额外 SQL 表达式——这正是 dbt 指标组合模型更干净的地方。BDMS 的 K1（比率）、K15（相对基准的派生）应在 Python 纯函数里显式组合，不要试图在单条聚合 SQL 里嵌套。
  - 来源：https://www.unwinddata.com/lookml-guide-2026 （访问 2026-12-04）。
- LookML 与现代 YAML 语义层的构造对照（view/explore/measure/derived_table/access_filter）：
  - 来源：https://ralforion.com/orionbelt-semantic-layer/comparison/lookml （访问 2026-12-04）。

> 小结（官方文档面）：三家官方口径高度一致——**指标/measure 在受版本控制的代码或配置里定义一次，服务端统一求值，任何前端/Agent 按名字取数**；治理（唯一定义、评审、测试）比引擎本身更重要。

---

## 2. 来源面 B：对应社区方案与争论（metric layer / headless BI 社区实践与取舍）

- B1 「headless BI 与 semantic layer 之辨」（社区综述，2026）：headless 是**交付模式**（定义经 API 服务给任意前端、自身无 UI），semantic layer 是其内部**必含组件**；「每个 headless BI 都内含 semantic layer，但 semantic layer 未必 headless」。
  - 来源：https://hypequery.com/semantic-layer/headless-bi （访问 2026-12-04）。
- B2 metrics layer 常被当作 headless BI 的同义词；设计良好的工具里「指标定义存于版本化文本（通常 YAML/JSON），并配 peer-review 工作流，只允许评审通过的改动生效」。各家定义格式：Cube 用 JSON、LookML 用类 JSON 专有语言、MetricFlow/Metriql/Transform 用 YAML。
  - 来源：Atlan「Headless BI 101」https://atlan.com/know/headless-bi-101 （访问 2026-12-04）。
- B3 社区对「工具锁定义指标」的批评：指标锁在 Tableau/Looker/Power BI 各自格式里，换可视化要全部重写；新增 AI Agent 也读不到 LookML/DAX，只能对裸表生成 SQL 而把公式算错。
  - 来源：https://dev.to/alexmercedcoder/headless-bi-how-a-universal-semantic-layer-replaces-tool-specific-models-391e （访问 2026-12-04）。
- B4 **「何时不需要正式语义层」的务实派观点（对 SQLite 小系统最重要）**：
  - 「指标对不上，根因往往是不同人为同一计算写了不同 SQL；语义层把每个指标定义一次即可」；
  - **「组织挑战（让各方就定义达成一致）比技术实现更难」**；
  - **「先从 5–10 个核心高管指标起步，不要第一天就想定义所有东西」**。
  - 来源：https://www.celestinfo.com/semantic-layer-dbt-metrics.html （访问 2026-12-04）。
- B5 语义层给 AI 用的新概念词汇：metrics layer（聚焦指标定义的旧称）、governance（「谁能查什么、哪个定义才是真的」这条规则必须落在层里，而不是落在写查询的人身上）、MCP（语义层可直接给 Agent 提供受治理指标）。
  - 来源：https://motley.ai/understand-semantic-layers （访问 2026-12-04）。
- B6 定义即代码的治理收益（社区备考/认证视角）：在 YAML 集中声明＝centralizes definitions as code，可 review/test/version control；分散在各 BI 工具或用 CSV 分发会造成 definition drift，固定数据列又缺灵活性与可审计性。
  - 来源：https://nicheelab.com/en/articles/dbt/semantic-layer （访问 2026-12-04）。

> 争论对 BDMS 的落点：BDMS 已经由 Rex 把 15 个 KPI 口径**逐条拍板**（最难的「组织对齐」已完成），缺的只是「把口径变成唯一、可测、可审计的代码资产」。这正是用最小语义层模式收益最大、成本最低的时机；无需引入独立语义层服务。

---

## 3. 来源面 C：GitHub 开源实现（star / 活跃度 / 核心数据模型）

> 数据来自 GitHub REST API（api.github.com），访问日期 2026-12-04；star/pushed_at 为当日实时读数。

| 仓库 | URL | 语言/License | Star（2026-12-04） | 最近推送 | 核心数据模型 / 启示 |
|---|---|---|---:|---|---|
| **cube-js/cube** | https://github.com/cube-js/cube | Rust（核心），License: Other（Cube 自有开源许可，NOASSERTION） | **21,342** | 2026-12-04（极活跃） | cube＝dimensions+measures+segments；定义一次经 SQL/REST/GraphQL 暴露；自带 pre-aggregation。无头、不绑 UI。 |
| **lightdash/lightdash** | https://github.com/lightdash/lightdash | TypeScript，License: Other | **6,277** | 2026-12-04（极活跃） | 自述「Agentic BI / Analytics at the speed of code」；把 dbt 模型+指标做成可探索 BI，强调指标随代码。 |
| **dbt-labs/metricflow** | https://github.com/dbt-labs/metricflow | Python，Apache-2.0 | **1,908** | 2026-12-02（活跃） | 自述「define, build, and maintain metrics in code」；semantic model(entities/dimensions/measures)+metric(simple/ratio/derived/cumulative/conversion)+time spine；查询时编译 SQL。 |
| **Zenlytic/metrics_layer** | https://github.com/Zenlytic/metrics_layer | Python，Apache-2.0 | **51** | 2026-11-11（活跃但体量小） | 自述「The open source metrics layer」；轻量、面向少量指标的开源指标层，可作为「最小指标层」形态参照。 |
| dbt-labs/dbt-core | https://github.com/dbt-labs/dbt-core | — | **未取到**（当日 GitHub API 匿名限流，多次返回 null） | — | 仅作生态背景引用；不对 star 数下结论。 |

补充检索（GitHub Search API，2026-12-04，关键词 `metrics layer` 按 star 排序）：开源「指标层」专用项目普遍体量很小——除 Zenlytic/metrics_layer（51★）外，其余 metrics-catalog/semantic-metrics 类项目多为个位 star。**说明独立「metrics layer 引擎」赛道高度收敛到 dbt MetricFlow 与 Cube 两家，自研一个通用指标层引擎没有规模价值；BDMS 应取其「设计模式」而非引入框架。**
- 检索入口：https://github.com/search?q=metrics+layer&type=repositories （API 查询，访问 2026-12-04）。

核心数据模型可借鉴点（不需要照搬框架）：
1. **measure（度量，原始聚合）↔ metric（指标，可由 measure/其它 metric 组合）分层**：BDMS 可在 registry 用 `algorithm_ref` 区分「直接聚合型」（如合格率/及时率）与「派生/组合型」（K15 时长下降、K4/5 双口径换算）。
2. **time spine（时间脊柱）/ agg_time_dimension**：MetricFlow 做 cumulative/period-over-period 必须有一条标准日期轴。BDMS 的「截止日 cutoff_date + 周期 grain(month/quarter/year)」就是它的最小等价物——MoM/YoY 全靠统一时间轴对齐。
3. **指标定义与物化结果分离**：定义在 registry（代码/种子），结果在 `cockpit_kpi_value`（按 batch×kpi×cutoff×grain 版本化），与 dbt「metric 定义 vs model 出数」分层一致。

---

## 4. 来源面 D：Clawhub 可复用 skill / plugin 调研

> 通过 ClawHub 公共 registry API（`https://clawhub.ai/api/v1/packages/search?q=…`）检索，访问日期 2026-12-04；检索词：dashboard / metric / KPI / business intelligence / cockpit / analytics。

**结论：没有可直接复用于「BDMS 经营驾驶舱（统一指标口径 + 履约项状态机 + 周期快照 + 风险闭环）」的 skill 或 plugin。**

- 检索 `cockpit`：**0 条结果**。
- 官方（@openclaw）相关项全是**外部系统连接器**，与自研 SQLite 经营指标无关：`@openclaw/grafana`（查 Grafana Cloud 指标/看板/告警）、`@openclaw/datadog`、`@openclaw/mixpanel`、`@openclaw/posthog`、`@openclaw/diagnostics-prometheus|otel`（导出运行时指标）、`@openclaw/motherduck`（DuckDB）。没有一个提供「指标口径治理 / 周期状态快照 / 风险 ack-suppress」模型。
- 社区 skill 里**概念上沾边但不可直接复用**的：
  - `metric-definition-catalog`（52yuanchangxing，992 下载/18 安装）：把散落指标整理成口径/公式/归属/例外/常见误用的**文档型** skill——理念与 KPI-DICTIONARY 一致，但只是写作辅助，无可执行口径或数据模型。
  - `north-star-metric`（deciqai，1450 下载/3★）：北极星指标**选型方法论**，非看板实现。
  - `dashboard`（ivangdavila，4468 下载/126 安装/4★）：从任意数据源自建本地看板、带可视化 QA 回路——通用看板生成器，**不含受控指标层/状态机**。
  - `client-dashboard`（samledger67，1308 下载/26 安装）：从 QuickBooks 出高管 KPI Excel（红绿灯评分 + 6 月 sparkline）——视觉做法可参考，但绑定 QBO、非本系统。
  - 其余（ops-dashboard、kb-dashboard、wb-usage-dashboard、company-kpi-tracker、okr-work-manager、kpi、executive-dashboard-generator、bi-measure-builder 等）分别是运维监控、知识库可视化、token 用量、上市公司财报、OKR 记录、DAX/LookML 写法辅助，均**不提供** BDMS 所需的「单一指标真相源 + 履约项九级状态快照 + 风险处置留痕」。
- 因此本期**不安装任何 Clawhub skill/plugin**；只把上述红绿灯/sparkline、北极星方法论作为信息架构旁证。BDMS 驾驶舱按自研受控模块建设。

---

## 5. 四个具体问题的明确结论

### 问题 1：统一指标口径 / 指标层的业界标准做法？如何避免同一指标多套算法？SQLite 小系统的最小可落地模式？

**结论（标准做法）**：业界标准＝metrics-as-code + semantic layer / headless BI——指标在版本化文本/代码里定义一次、服务端单一实现统一求值、所有消费方按指标名取数，并配 PR 评审/测试/版本化治理（dbt MetricFlow、Cube、LookML 三方官方一致）。多套数字的根因是「不同人为同一计算写不同 SQL / 各界面各自聚合」（Cube 官方原文）。
- 依据：https://docs.getdbt.com/docs/build/build-metrics-intro ；https://cube.dev/articles/what-is-headless-bi ；https://github.com/looker-open-source/looker-skills/blob/main/skills/lookml-view/references/derived_table.md ；https://atlan.com/know/headless-bi-101 （均访问 2026-12-04）。

**对 BDMS 的最小模式（不过度工程，三张表 + 一个纯函数模块）**：
1. `cockpit_kpi_registry`：15 行种子元数据（kpi_code、名称、权重、目标值、目标方向 ≥/≤、责任部门、类型 A/B/C、measure 还是 derived、`algorithm_ref`、口径版本）。**它只存「哪段代码/哪个函数是权威」，绝不存用户可执行的自由聚合 SQL**——这是与旧 dashboard `aggregate_sql` 的本质区别，也是对 headless-BI「治理规则落在层里、不落在写查询的人身上」的最小实现。
2. `cockpit_kpi_engine`（+ deviation.py）：每个指标**唯一一个纯函数**实现，UI/API/导出/复算全部调它；ratio 类（K1/2/3/6/7）与 derived 类（K15、K4/5 双口径）分层，禁止在单条 SQL 里嵌套（LookML measure 不能引用 measure 的教训）。算法对黄金基准逐行可测（对齐 dbt「没有测试过的 mart，指标层只是 garbage-in-garbage-out」）。
3. `cockpit_kpi_value`：按 (batch, kpi, cutoff, grain) 物化并版本化结果（含 numerator/denominator/target/status/data_status/calc_version）。定义与结果分离，复现历史数字靠批次+calc_version。
4. **统一时间轴**：以 cutoff_date + grain 作为 time spine，MoM/YoY/累计都在这根轴上对齐（MetricFlow time spine 的最小等价）。

**明确不做**：不部署 dbt MetricFlow / Cube / 独立语义层服务（对单管理者、SQLite、手动导入是过度工程，且托管 API 多为付费）；不做运行时 NL2SQL/自由 SQL 出高管数字（社区明确警示这会让模型自己编 join 产生第二套数字）。

### 问题 2：实体周期状态快照 + 流转/停留时长分析，SCD2 / event sourcing / periodic snapshot 哪种最合适、表怎么设计？

**结论：以「周期快照事实表（periodic snapshot fact）」为主，借用 SCD Type 2 的有效期元数据算停留时长；不用 event sourcing。**

依据（Kimball 官方/社区）：
- **周期快照事实表**：「一行汇总一个标准周期（日/周/月）内的测量，粒度是周期而非单笔事务；即使本期无活动也通常插一行（0/null），所以外键密度均匀」——天然产生连续时间序列，做 MoM/YoY、期末状态对比。来源：Kimball Group https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/periodic-snapshot-fact-table （访问 2026-12-04）。
- **累计快照事实表（accumulating snapshot）**：一行代表一个有明确起止、经过固定里程碑的流程实例，行被多次更新，擅长算「速度/停滞（velocity / stuck for more than n days）」；但反复 update 会**丢失中间状态历史**（索赔可能进出某状态多次）。来源：https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/accumulating-snapshot-fact-table ；Design Tip #167 https://www.kimballgroup.com/2014/06/design-tip-167-complementary-fact-table-types （访问 2026-12-04）。
- **Kimball Design Tip #145（关键折中）**：对「持续长、变化少」的流水线，最佳做法是**给累计快照加 SCD2 式有效期列**——状态变化时不改旧行而是**加新行**，并带 `snapshot start date`（生效）/ `snapshot end date`（失效）/ `current flag`；需要定期全景时再与周期快照结合。来源：https://www.kimballgroup.com/2012/05/design-tip-145-time-stamping-accumulating-snapshot-fact-tables （访问 2026-12-04）。
- Kimball 论坛口径：「快照是事实；要维度历史才用 type 2」。来源：https://kimballgroup.forumotion.net/t2496-daily-snapshot-or-scd-2 （访问 2026-12-04）。

**为什么 BDMS 选周期快照而非 event sourcing**：数据是手动导入的**周期批量快照**，系统在导入之间观察不到每次状态变更事件，无法重建完整事件流，硬套 event sourcing 既拿不全事件又过度复杂。周期快照只依赖「每个截止日导一份全量」，与手动导入天然匹配，且密度均匀、漏一次导入也只缺一格。

**推荐表设计（落到 `cockpit_pob_state_snapshot`）**：
- 粒度：**每个截止日 × 每个履约项一行**（periodic snapshot grain = cutoff_date + bi_pob_id）。
- 必备列：`batch_id`、`cutoff_date`、`bi_pob_id`、冗余维度（dept/owner/客户/重点客户标记）、原始判定输入（lifecycle_ab、exception_ac、AF/AK/K 三日）、`state_code(1..9)`、`evidence_json`。
- 唯一约束 `(batch_id, bi_pob_id, cutoff_date)`，同截止日重导走 **upsert**（幂等，对应 AC4）。
- **停留时长 / 流转（分析期投影，不必落额外列）**：用窗口函数对同一 bi_pob_id 按 cutoff_date 排序，比较相邻快照 state_code：
  - 流转＝相邻两格 state_code 变化（恶化＝码从正常侧 1/4/7 转入卡点侧 2/3/5/6/8；好转反之）；
  - 停留时长＝连续相同卡点状态码所占 cutoff 区间长度——这正是 Design Tip #145 的 start/end 思路，只不过在周期网格上「有变化才跨行」即可推出 start/end，无需每次 update。
- 可选（若后续要高效查「当前卡在某状态多久」）：再加一张 SCD2 式 `cockpit_pob_state_interval`（state_code、valid_from、valid_to、is_current），由快照表派生，**只追加不更新**。一期数据量小，建议先只做快照表 + 查询期窗口计算，验证查询性能后再决定是否物化为 interval 表（避免过早优化）。

### 问题 3：经营驾驶舱 KPI 卡 + 风险区 + 下钻的信息架构最佳实践？

依据与结论（访问日期均 2026-12-04）：
- **北极星独占首屏**：CEO 总览看板「一个 north-star 指标占满顶行、卡片尺寸至少是其它卡两倍」，其下 4–6 张支撑卡 + 一条趋势图。来源：https://5of10.com/articles/executive-dashboard-examples 。Domo 也主张「north-star 居顶、驱动指标像 KPI 树一样向下展开」「一屏把公司健康映射到战略优先级」：https://www.domo.com/learn/article/what-should-be-on-an-executive-dashboard 。
- **5 秒/30 秒法则与认知负荷**：首屏 4–6（最多 5–7）个主 KPI；大脑无法同时处理超过约 6 项；做「30 秒扫描测试」。来源：https://www.epcgroup.net/power-bi-kpi-visuals-dashboard-guide-2026 ；https://www.domo.com/learn/article/what-should-be-on-an-executive-dashboard 。
- **每个数字必须带语境（至少两项：对目标 / 对上期 MoM·YoY / 趋势方向 / 状态灯）**：「Revenue: $4.2M」毫无意义，「$4.2M (+12% YoY, 105% of target)」才可决策。来源：https://appdeck.com/blog/executive-dashboard-design-best-practices ；https://www.epcgroup.net/power-bi-kpi-visuals-dashboard-guide-2026 。
- **统一红黄绿语义**：绿＝达标/在轨，黄（amber）＝容忍区内但需关注/趋势向坏，红＝显著偏离、需立即行动；全板不得有第二种含义；阈值要和「会据此行动的人」一起校准、按季复盘，过敏感会让人无视颜色。来源：https://www.intelligentgraphicandcode.com/design/dashboard-design/executive-dashboards ；https://appdeck.com/blog/executive-dashboard-design-best-practices 。
- **sparkline 用法与坑**：紧贴 KPI 数字、与数字等高、最新点用圆点高亮；**必须同时给 delta/对比期**；勿让 y 轴自动 min/max（会把 0.3% 抖动放大成暴跌）；注意「上升=坏」的反向指标（成本/投诉/偏差率）箭头颜色要反转。来源：https://www.chartload.com/charts/sparkline-kpi 。
- **异常驱动 + 下钻不堆砌（spot → click → drill）**：高管页是落地页不是全部应用，先让红灯/趋势被一眼看到，一次点击展开按地区/团队/产品线/期间的拆解，明细按需出现。来源：https://www.intelligentgraphicandcode.com/design/dashboard-design/executive-dashboards ；https://lets-viz.com/blogs/executive-dashboard-best-practices-design-guide 。

**对 BDMS 的落地映射**：
- 视觉分层化解「15 KPI 一次摆齐（D1）」与「首屏 5±2」的矛盾：L1 北极星主区＝新签/递延确收度 2 张大卡（实际率 vs 56%/100% 目标的差距条 + 差距金额 + 趋势/预测 sparkline，D2）；L2＝A 类实数 KPI 卡栅格；L3＝B/C 类统一占位卡（「待 ONES 视图接入/待人工填报」+录入入口），保证版面完整但不与实数卡争夺注意力。
- 每张实数卡固定四件套：当前值、对目标差距、MoM/YoY、状态灯；偏差率/投诉率等「越低越好」的反向指标，灯色与箭头方向反转（对应 K4/5/13/14/15）。
- 红黄绿阈值要显式存进 registry 并由 Rex 校准（KPI 目标方向 ≥/≤ 已有，缺 amber 容差带，建议补一个 tolerance 字段；不过度做，先按 met/partial/miss 三态）。
- 风险区与 KPI 卡同级可见、按高/中分组、可一键下钻到履约项明细再到单履约项状态时间线（恶化/停留），符合 exception-based + drill-down。
- 页首必须显示数据时点与批次（D3/D8 AC8），「不假装实时」本身也符合「刷新频率匹配决策节奏而非追求实时」的业界观点（https://www.domo.com/learn/article/what-should-be-on-an-executive-dashboard）。

### 问题 4：自动判定风险 + 人工处置（确认/升级/忽略带抑制窗口）+ 留痕审计的成熟模式？

**结论：直接对标监控告警领域的 alert lifecycle 模式——稳定身份键 + 生命周期状态机 + 静默/抑制（带到期）+ 仅追加活动日志 + 去重/防抖。BDMS 现有 risk 设计与该模式高度一致。**

依据（访问日期均 2026-12-04）：
- **稳定去重身份键**：PagerDuty Events API 用 `dedup_key`（无 dedup_key 的 trigger 每次都建一条新告警）；Opsgenie 用 `alias`（同一 alias 只保留一条 open 告警，重复命中只累加 Count 并追加 activity log，不重复打扰）；Alertmanager 用标签集的 `fingerprint`（注解不参与身份）。来源：https://alertescalation.com/guides/alert-deduplication-and-grouping 。
- **去重/分组/抑制/路由 + 告警疲劳**：Alertmanager 的核心职责是 deduplication、grouping、inhibition、silencing、按严重度 label 路由；Opsgenie Edge Delta 文档给出「用 alias 去重、P1 留给真正危急、配置 suppression windows（常见 20–30 分钟）」等实践。来源：https://zairalabs.ai/guide/tools/alertmanager ；https://docs.edgedelta.com/send-to-opsgenie ；https://drdroid.io/engineering-tools/best-practices-for-alerting-using-opsgenie 。
- **重复通知间隔与抑制是有时限的**：Alertmanager 用 `repeat_interval` 控制重复提醒节奏，silence/inhibition 都按 label matcher + 时间窗生效（不是永久删除信号源）。来源：https://vibeinfra.id/blog/prometheus-alertmanager-tutorial.html 。
- **端到端事件生命周期在 PagerDuty/Opsgenie，Alertmanager 负责触发后的初筛与投递**；ack / 升级（escalation）/ 未解决自动升级是标准动作。来源：https://offline.ramybrook.com/hub/1y4klxq/ramybrook-alertmanager-manage-your-alerts-effectively-1764800969 。

**对 BDMS 的落地映射（逐机制对应）**：
| 业界机制 | BDMS 落地 | 评价 |
|---|---|---|
| dedup_key / alias / fingerprint | `risk_key = cutoff + bi_pob_id + rule_code`（幂等身份） | ✅ 正确；同一风险重复命中不新建，只更新 |
| firing → ack → escalated → suppressed → resolved | `risk_item.current_status(open/ack/escalated/suppressed/closed)` | ✅ 与业界状态机一致 |
| silence/snooze/suppression window（带到期，非永久） | suppress 必填 `suppress_until`（默认下期截止日），到期复算自动重开；无永久删除（D9） | ✅ 正是「有时限抑制」，避免被忽略风险永久消失 |
| activity log（仅追加，计数+留痕） | `cockpit_risk_action` 仅追加（operator/action_at/reason/action），+ audit_hash | ✅ 对应；建议同键重复命中也保留计数/最近复算时间，便于看「反复出现」 |
| inhibition / 分组 / flap 防抖 | 一期按高/中分组、状态码筛选；异常码 3/6 优先于到期判定（状态机内短路） | ⚠️ 一期手动批量、判定频率低，flap（抖动）风险小，可不做；若未来周期变密再补「连续 N 期恶化才升级」防抖 |
| 严重度驱动升级 + 重点对象提级 | 2/5/8→中、3/6→高；命中重点客户 auto_escalated | ✅ 符合「按 impact/urgency 分级 + 关键对象提级」 |
| 自动恢复（resolved）留快照 | 状态转 1/4/7/9 后下期复算自动 closed 并留痕 | ✅ 对应 send_resolved/自动恢复，且保留历史 |

**审计要点**：确认/升级/忽略三类动作都写仅追加日志（操作人/时间/原因/抑制到期），风险项本体的状态变化也要可回溯到是「系统复算」还是「人工动作」——这与语义层「数字可追溯回产生它的定义」、告警系统「activity log 追加不改写」是同一条可审计原则。

---

## 6. 对 BDMS 一期：可采纳点 / 明确不采纳点

### 6.1 可采纳（建议写进/已契合 DESIGN）
1. **指标即代码的最小语义层**：registry 只存元数据与 `algorithm_ref`、不存可执行自由 SQL；单一纯函数引擎；结果物化版本化。直接支撑 D12「废弃自由聚合 SQL」。（dbt/Cube/LookML 官方）
2. **measure / derived 分层 + 比率不嵌套单 SQL**：K1/2/3/6/7 走 ratio 纯函数，K15、K4/5 双口径走显式 derived；全部对黄金基准逐行测试。（LookML 局限 + dbt GIGO 警示）
3. **统一时间轴（time spine 最小版）**：cutoff_date × grain 对齐 MoM/YoY/累计；K6/7 的 3 月滚动即 cumulative window 思路。（MetricFlow time spine）
4. **逐履约项×截止日周期快照为唯一状态底座**，相邻 cutoff 窗口比较算流转/停留；后续如需再派生 SCD2 interval 表，先不物化。（Kimball 周期快照 + Design Tip #145）
5. **首屏视觉分层**：北极星 2 张大卡 → A 类实数卡（值/对目标/MoM·YoY/状态灯四件套）→ B/C 占位卡；反向指标灯色反转；sparkline 不自动缩放、必带 delta。（高管看板 5 秒法则/红绿灯/sparkline 规范）
6. **风险按 alert lifecycle 建模**：risk_key 幂等、五态状态机、suppress_until 时限抑制、仅追加 action 日志、自动 closed 留快照；同键重复命中保留计数。（Alertmanager/PagerDuty/Opsgenie）
7. **每张卡/每个区显示批次与截止日**，手动导入、不假装实时。（D3 + 刷新节奏匹配决策节奏）
8. **先 5–10 个核心高管指标做深**的治理思想——BDMS 北极星 + A 类先行（M1/M2）、B/C 占位，正是该思想的体现。（社区「不要第一天定义一切」）

### 6.2 明确不采纳（一期排除，防止过度工程）
1. **不引入 dbt MetricFlow / Cube / LightDash / 独立 metrics layer 引擎或其服务**：单管理者 + SQLite + 手动导入，框架与其数据仓库/云/多客户端假设不匹配，且 MetricFlow 托管 API、Cube 企业能力多为商业许可（Cube License 非标准 Apache）。只取设计模式。
2. **不引入独立 headless BI 查询服务 / SQL-API 层**：消费方只有自家 Web/API/导出，一个纯函数模块即可保证单一实现。
3. **不做运行时自由 SQL / NL2SQL 出高管数字**：社区明确这会绕过治理产生第二套数字；用户自定义仅限选卡/布局（D12）。
4. **不做 event sourcing / 不要求捕获每次状态变更事件**：手动周期快照天然拿不到全量事件；周期快照已满足 MoM/YoY/停留/恶化。
5. **一期不物化 SCD2 interval 表、不做复杂 flap 防抖/inhibition 规则**：数据量小、判定频率低（手动触发），先在查询期用窗口算流转/停留；待周期变密或性能证明确有需要再加。
6. **不安装任何 Clawhub dashboard/metric/KPI 类 skill/plugin**：检索无贴合「统一口径+九级状态快照+风险闭环」的可复用资产（cockpit 关键词 0 结果；官方项均为外部系统连接器）；自研受控模块。
7. **不追求实时刷新**：与手动导入、决策节奏不符；用「数据时点可见」替代实时幻觉。

---

## 7. 未找到 / 存证说明

- **Clawhub 上无任何 `cockpit` 命中（0 条）**，也未找到提供「统一指标口径治理 + 实体周期状态快照 + 风险 ack/suppress 留痕」组合能力的 skill/plugin（已在 §4 列明沾边但不可复用项）。
- **dbt-core 当日 star 数未取到**：GitHub 匿名 REST API 在调研时段对该仓库多次限流返回 null，故只引用其生态角色、不给具体 star 数字（不臆造）。
- 所有 GitHub star/pushed_at 为 2026-12-04 实时读数，会随时间变化；引用时以该日期为准。
- 本调研只产出本文件，未修改任何代码或其它文档，未执行 git add/commit。
