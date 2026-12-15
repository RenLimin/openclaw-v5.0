# BDMS 详细设计：跨模块派单机制 ＋ 收入分析「引用不代算」改造（GAP-1 + GAP-5 交付包）

> 文档编号：DESIGN-DETAIL-XMODULE-TASK-REVENUE-REFERENCE-v1.0
> 版本：v1.0（2026-12-14）
> 层级：L4 专有业务层 / BDMS
> 上游概要：`DESIGN-OUTLINE-v2.4.md` §5.2（功能②收入分析）、§6（GAP-1/GAP-5）、§8（跨模块任务协作机制）
> 状态：**待 Rex 审核**（审核通过后进入建设；本文不先于审核写实现代码）
> 关联：`DESIGN-DETAIL-REVENUE-ANALYSIS-v1.1.md`（被改造方）、`DESIGN-DETAIL-DELIVERY-REPORT-v2.1.md`（被引用方）

---

## 1. 背景与目标

### 1.1 要解决的两个 GAP（来自 v2.4 §6）

- **GAP-1**：收入分析（功能②）当前对交付月报是**硬门控/自算依赖**——
  `revenue_analysis/service.py::_require_delivery_report()` 缺当月交付月报即 `raise ImportError_`，
  与 v2.4 确立的「**引用不代算**：收入管理只读引用项目管理已生成的交付月报，缺则派单、不硬报错」边界冲突。
- **GAP-5**：系统**没有跨模块派单并闭环回填**的机制。现有 `job` 是各模块自有异步作业、
  `outbox_events` 是单向领域事件、`as_tickets` 是售后专用工单，均无"A 模块请求 → B 模块人工处理 → 结果回填 A"语义。

### 1.2 本交付包目标

1. 收入分析由"缺交付月报即报错"改为"**只读引用 ＋ 缺数派单 ＋ 状态标记（不阻塞金额侧结论）**"。
2. 新建**平台级通用跨模块任务机制**（不耦合收入/项目两个模块），首个落地场景：
   **收入管理缺交付月报 → 派单项目管理编制 → 编制完成回填 → 通知收入分析刷新引用**。
3. **充分整合已建成资产**（见 §3）：能复用的不重造，需改造的最小侵入，新建的只有任务表与薄层服务。

### 1.3 非目标（本期不做）

- 不做通用工作流引擎/多级审批流（只做单跳请求-处理-回填状态机）。
- 不改造交付月报生成引擎本身、不重算历史账期。
- 不引入消息队列/外部调度；仍为单库 SQLite、**人工触发**（符合 v2.4 决策 6：无定时任务）。
- 不触碰并行会话（cockpit/product-kb 等）的表与在途代码。

---

## 2. 业务流程（首个场景）

```
[收入分析·生成/查看某账期]
        │  查询 report_month(delivery_report, period)
        ├─ 有交付月报 ─▶ 只读引用（按 BI履约ID 关联交付完成情况），正常出分析
        │
        └─ 无交付月报 ─▶ ① 不报错、不伪造
                         ② 标记该账期 delivery_status = missing
                         ③ 幂等创建跨模块任务(请求方=revenue_analysis,
                                            目标方=delivery_report,
                                            类型=compile_delivery_report,
                                            ref=period)
                         ④ 金额侧结论照常给出（财报金额不受影响），
                            交付完成情况区显示"已派单·待编制"
                                  │
[项目管理·待办入口]  ◀──── 任务 status=open，可见、可认领
        │ 编制交付月报（复用既有 DeliveryReportService.generate / 审批流）
        │ 审批通过 approve_review
        ▼
[回填闭环] 交付月报落 report_month ─▶ 任务 status=done（结果指针=month/产物路径）
                         └▶ 写 outbox 事件 revenue_analysis.delivery_report_ready
                                  │
[收入分析] 下次打开/手动"刷新引用" ─ 检测到 ready ─ 重新引用，delivery_status=ready
```

要点：**金额（财报）始终可出**；缺的只是"交付完成情况"这一侧的关联展示，用状态显式表达，绝不用硬异常把整个功能锁死。

---

## 3. 已建成 BDMS 资产整合处理方案 ★

> 原则（v2.4 §1.3）：单一职责、引用不代算、最小侵入、不重复造轮子、不破坏他模块。
> 下表逐项给出"**复用 / 改造 / 新建 / 不动**"的处置与落点。所有行位均经代码实证（2026-12-14）。

### 3.1 资产处置矩阵

| # | 现役资产（实证位置） | 现状能力 | 处置 | 本包如何处理 |
|---|---|---|---|---|
| A1 | `core/db.py::report_month` 表 + `get_month_status()` / `upsert_report_month()`（db.py:99/393/407） | 记录"模块×月"是否已落盘，是判断交付月报是否存在的**权威登记** | **复用** | 收入分析改为只读 `get_month_status(conn,"delivery_report",period)`；不再据此 raise，转为状态判断 |
| A2 | `revenue_analysis/service.py::_require_delivery_report()`（:45-62，调用点 :69、：400） | 缺交付月报即 `raise ImportError_`（fail-closed 硬门控） | **改造** | 替换为 `_reference_delivery_report()`：返回 `{status: ready/missing, meta}`；missing 时触发派单（幂等），不抛异常；两处调用点同步改 |
| A3 | `job` 表 + `BaseService.generate()` 作业骨架（db.py:83；modules/base.py:587） | 模块内异步作业 pending/running/done/failed + 进度 | **复用但不混用** | 交付月报实际编制仍走既有 `job`；跨模块派单**不**塞进 job（语义不同），仅在任务结果里记录关联 job_id |
| A4 | `outbox_events` 表 + integration 既有用法（schemas_v21.py:1281；integration/service.py:170） | 单向"已发生领域事件"，无消费状态机 | **复用（仅作通知）** | 回填后写 `delivery_report.compiled` / `revenue_analysis.delivery_report_ready` 事件用于解耦通知；**不**用它承载任务状态（它无 open/done/驳回生命周期） |
| A5 | `as_tickets` / `as_ticket_history`（schemas_v21.py:590/630） | 售后工单（领域专用，0 行） | **不动** | 语义是售后维保工单，不复用为通用派单，避免污染售后域 |
| A6 | `DeliveryReportService`（delivery_report/service.py，1064 行）：`generate/generate_with_job/approve_review/reject_review/revalidate/list_review_months` | 交付月报编制+审核+校准完整闭环 | **复用** | 待办"去编制"直接跳转既有交付月报页面/调既有服务；本包**不改其引擎**，只在审批通过点挂一个"完成回填"钩子 |
| A7 | `BaseService` 分层骨架（modules/base.py：engine 纯算 / service 编排 / job） | 幂等 generate、meta_db、审计 | **复用** | 新建跨模块任务服务继承既有基类风格（轻量 service + repository），保持架构一致 |
| A8 | `core/db.py::init_db()` + `schemas.py` / `schemas_v21.py` 集中式 schema 注册（db.py:153-186） | 统一建表 + `_migrate_columns()` 轻量列迁移 | **复用+新增** | 新增 `XTASK_SCHEMA` 常量，在 init_db 序列里 `executescript`；不改老表结构（无需列迁移） |
| A9 | Web 层 `web/api.py`（/api/report/* 交付月报）、`api_v2.py`（/api/v2/*）、`main.py`（include_router）、templates | FastAPI 路由 + web-common 模板 | **复用+新增** | 新增 `/api/v2/xtasks/*`；待办入口做成独立小组件/页面，挂到既有导航；不改既有页面契约 |
| A10 | `revenue_analysis` 结果表 `ra_caliber/ra_attribution/ra_alert/ra_period`（schemas_v21.py:897-1066） | 收入分析结构化快照 | **微调（加元信息，不改业务列）** | 在生成结果/接口响应中增加 `delivery_ref: {status, task_id?}` 字段；缺数时分析照常落库，仅置状态标记 |
| A11 | web-common（L2）布局/主题/宏 | 统一 UI 外壳 | **复用** | 待办列表、状态徽标、空状态均用既有宏与主题 token，不另造样式 |

### 3.2 边界：为什么新建一张 `xmodule_task` 而不是复用 job/outbox/as_tickets

| 能力需求 | job | outbox_events | as_tickets | **xmodule_task（新）** |
|---|---|---|---|---|
| 模块内异步执行进度 | ✅ | ❌ | ❌ | 不需（引用既有 job_id） |
| 跨模块"请求方→目标方" | ❌ | 仅事件方向 | ❌（售后专用） | ✅ source/target |
| 人工待办/认领/驳回 | ❌ | ❌ | ✅但耦合售后 | ✅ 通用 |
| 生命周期状态机 open/accepted/done/rejected/cancelled | ❌ | pending/published/failed | 售后状态 | ✅ |
| 关联账期/履约义务等业务引用 | 仅 month | aggregate 自由但无约束 | 售后字段 | ✅ ref_type/ref_id 标准化 |
| 结果回填 + 回调通知请求方 | ❌ | ❌ | ❌ | ✅ result_ref + outbox 通知 |

结论：**复用 outbox 做"通知"、复用 job 做"实际编制执行"、复用 report_month 做"存在性权威"，
新建最小的 `xmodule_task` 只承担"跨模块请求的状态与归属"**，四者职责正交，不重复。

---

## 4. 数据模型（新增 1 张表 + 1 张事件日志视图，不改老表）

### 4.1 `xmodule_task`（跨模块任务，平台通用）

新增 schema 常量 `XTASK_SCHEMA`，注册进 `core/db.py::init_db()`（紧跟 OUTBOX_SCHEMA 后）。

```sql
CREATE TABLE IF NOT EXISTS xmodule_task (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    task_type     TEXT NOT NULL,          -- compile_delivery_report（首场景）；后续可扩展
    source_module TEXT NOT NULL,          -- 请求方，如 revenue_analysis
    target_module TEXT NOT NULL,          -- 处理方，如 delivery_report
    ref_type      TEXT NOT NULL,          -- 业务引用类型：period | performance_obligation_id ...
    ref_id        TEXT NOT NULL,          -- 业务引用值：YYYYMM（首场景为账期）
    status        TEXT NOT NULL DEFAULT 'open',
        -- open(待处理) | accepted(处理中) | done(已完成) | rejected(驳回) | cancelled(撤销)
    priority      TEXT NOT NULL DEFAULT 'normal',   -- low|normal|high
    title         TEXT NOT NULL,
    detail        TEXT,                   -- JSON：{period, reason, requester_page...}
    result_ref    TEXT,                   -- JSON：完成后回填 {month, report_month_id, output_path, job_id?}
    assignee      TEXT,                   -- 认领人（人工）
    created_by    TEXT,                   -- 触发方（系统/用户）
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    accepted_at   TEXT,
    done_at       TEXT,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE(task_type, source_module, target_module, ref_type, ref_id)
        -- 幂等键：同一"请求方×目标方×类型×账期"只允许一个未闭环任务（见 §5.2）
);
CREATE INDEX IF NOT EXISTS idx_xtask_target_status ON xmodule_task(target_module, status);
CREATE INDEX IF NOT EXISTS idx_xtask_source_ref ON xmodule_task(source_module, ref_type, ref_id);
CREATE INDEX IF NOT EXISTS idx_xtask_status ON xmodule_task(status);
```

- 表前缀用 `x`（cross）以区别于业务模块前缀，表明**平台横切、不属于任一业务模块**。
- 不加外键约束到业务表（SQLite 跨模块松耦合；ref 为标准化软引用）。
- 历史动作流（认领/驳回/回填）写 `outbox_events` 或在需要时补 `xmodule_task_event`（本期先不建，
  首场景仅需当前态；动作审计可由 result_ref/detail 与 outbox 时间线满足）。

### 4.2 与既有表的关系（不冗余存金额/报表内容）

```
xmodule_task.ref_id = report_month.month (target_module=delivery_report)
xmodule_task.result_ref.job_id ──▶ job.id（实际编制作业，可选）
回填通知 ──▶ outbox_events(event_type='revenue_analysis.delivery_report_ready')
收入分析侧只在响应中带 delivery_ref 状态，不新增持久业务列（A10）
```

---

## 5. 状态机与服务设计

### 5.1 状态机

```
            create(幂等)
   (none) ───────────────▶ open ──accept──▶ accepted ──complete(result)──▶ done
                             │                   │
                             └──cancel(请求方)    └──reject(reason)──▶ rejected
   闭环后若报表被重新编制/撤销：done/rejected 可由请求方 cancel 后重开（新建任务）
```

| 迁移 | 触发方 | 前置条件 | 副作用 |
|---|---|---|---|
| →open | 系统（收入分析缺数） | 同幂等键无 open/accepted 任务 | 写 outbox `xmodule_task.created` |
| open→accepted | 项目管理人工认领 | status=open | assignee、accepted_at |
| accepted→done | 系统钩子（交付月报审批通过落 report_month） | 对应账期 report_month 存在 | result_ref 回填、done_at；写 outbox `...delivery_report_ready` |
| accepted→rejected | 人工驳回（附原因） | — | detail.reject_reason；通知请求方 |
| →cancelled | 请求方（账期失效/撤销） | open/accepted/rejected | 记录原因 |

**自动完成判定**：done 不只靠人工点按钮——在交付月报 `approve_review` 成功后，
由钩子扫描该账期 `open/accepted` 的 compile_delivery_report 任务并自动置 done（防漏点）。

### 5.2 新建模块 `modules/xmodule_task/`（平台横切，薄）

```
src/bdms/modules/xmodule_task/
  __init__.py
  models.py        # XModuleTask dataclass + 状态常量
  repository.py    # CRUD：create_idempotent/get/list_by_target/list_open_by_ref/transition
  service.py       # XModuleTaskService：request/accept/complete/reject/cancel + 幂等与事件
  hooks.py         # register_report_compiled(target_module, ref_id, result_ref) 完成回填钩子
```

- **不继承重型 BaseService**（无 engine 计算/无 Excel 产物），用轻量 service + repository（A7 风格一致即可）。
- `service.request(...)`：幂等创建。同幂等键存在 open/accepted → 直接返回既有任务（不重复派单）；
  存在 done 且报表仍在 → 不重开；存在 rejected/cancelled → 允许重开一个新任务。
- 所有写操作用同一 `bdms.core.db.get_connection()`，与既有 env-aware DB_PATH 规则一致（避免 service.py:32 注释里的双库事故）。

### 5.3 收入分析侧改造（GAP-1，最小侵入）

`revenue_analysis/service.py`：

1. 删除硬门控语义，`_require_delivery_report` → 改名 `_reference_delivery_report(period)`：
   - `get_month_status(conn,"delivery_report",period)` 有 → 返回 `{status:"ready", meta}`；
   - 无 → 调 `XModuleTaskService.request(...compile_delivery_report...)`（幂等），
     返回 `{status:"missing", task_id}`，**不抛异常**。
2. 调用点：`:69 generate()` 与 `:400 _run(...)` 内两处，改为接收引用状态：
   - generate 主流程不被 missing 阻断；金额侧照常 compute/persist；
   - 把 `delivery_ref` 透传进返回结果；engine 产出的"交付完成情况"区在 missing 时给空态＋"已派单"标记，不伪造。
3. 新增 `refresh_delivery_reference(period)`：手动"刷新引用"，供前端在收到 ready 事件/用户重开时调用。
4. fail-closed 仅保留给**真正不能算**的输入（财报缺失等），不再用于"他模块数据暂缺"。

> 调用面（2026-12-14 全仓实测）：`_require_delivery_report` **仅 service.py 内部 2 处调用（:69、:400）**，
> src 其它模块与 tests 均无调用 → **可直接改名改造，无需保留 deprecated wrapper**。
> fail-closed 仅保留给真正不能算的输入（财报缺失等），不再用于"他模块数据暂缺"。

### 5.4 完成回填钩子（接入交付月报既有审批，不改引擎）

在 `DeliveryReportService.approve_review()`（delivery_report/service.py:159）成功提交后，调用：

```python
from bdms.modules.xmodule_task.hooks import register_report_compiled
register_report_compiled(conn, target_module="delivery_report",
                         ref_id=month, result_ref={...})
```

钩子只做"按 (target_module, ref_id) 找 open/accepted 任务 → 置 done → 写 outbox"，
对交付模块零反向依赖（钩子在平台模块，交付模块只调一行函数，import 方向：delivery → xmodule_task 平台层，合规）。

**接入面（实测）**：交付月报审批的真实入口仅 `web/api.py:216 DeliveryReportService().approve_review(...)`。
注意 `contract_management/wecom_handler.py` 里的 `approve_review` 是**合同审批的同名异类**，与此无关、不挂钩。
钩子必须对"**该账期没有任何任务**"幂等无副作用（`tests/test_calibration_api.py:313` 也直调 approve_review，
无任务时直接返回，不报错、不写垃圾数据）。

---

## 6. Web / API 设计

### 6.1 新增 API（挂 `api_v2.py`，prefix `/api/v2/xtasks`）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v2/xtasks` | 列表，参数 `target_module`/`source_module`/`status`/`ref_id`（项目管理待办用 target+open） |
| POST | `/api/v2/xtasks/{id}/accept` | 人工认领（body 可带 assignee） |
| POST | `/api/v2/xtasks/{id}/complete` | 手动完成（一般由钩子自动完成，此接口留作兜底/对账） |
| POST | `/api/v2/xtasks/{id}/reject` | 驳回（body: reason） |
| POST | `/api/v2/xtasks/{id}/cancel` | 请求方撤销 |
| GET | `/api/v2/xtasks/by-ref` | 参数 `source_module/ref_type/ref_id`，收入分析页查该账期任务状态 |

- 复用既有 FastAPI + api_v2 风格；返回统一 `{ok, data, error}`。
- 无登录鉴权（内网系统，与现役一致），但**所有写操作记录 created_by/assignee**，为后续接权限留口。
- 复用 `report_month`（A1）与 `xmodule_task` 联查给前端"是否已编制/任务态"。

### 6.2 收入分析页（既有 `revenue_analysis.html`，最小改动）

- "交付完成情况"区块顶部加**状态徽标**：`已引用交付月报(YYYYMM)` / `交付月报缺失·已派单编制(任务#id)` / `编制中`。
- missing 时不弹全局错误、不锁死页面；金额侧看板正常。
- 提供「刷新引用」按钮 → 调收入分析 `refresh_delivery_reference` + 重查 by-ref。

### 6.3 项目管理待办入口（新）

- 新增一个轻量页面/区块"**跨模块协作待办**"（如 `/project/tasks`，模板复用 web-common 宏与主题 token，A11）。
- 列 open/accepted 任务：标题、请求方、账期、优先级、状态、认领/去编制/驳回按钮。
- 「去编制」跳转**既有交付月报页**（`/report` 对应账期），处理完成后审批通过即自动闭环（§5.4）。
- 导航：在 web-common 布局既有导航项中加入口（仅加菜单项，不改布局结构）。

---

## 7. 测试与验收标准（先定标准，再写测试）

> 遵循 AGENTS 红线：Web/安全/访问控制用**真实 HTTP**（起 uvicorn 打 127.0.0.1），不用 FastAPI TestClient 测网络面；
> E2E 模拟真实用户操作路径。临时/隔离脚本一律 `set -euo pipefail` + 绝对路径 + mktemp -d。

### 7.1 单元（pytest，隔离库副本）
1. `request()` 幂等：同键连调 3 次只有 1 条 open；done 且报表在不重开；rejected/cancelled 可重开。
2. 状态机非法迁移拒绝（如 open 直接 complete 但 report_month 不存在 → 报错）。
3. complete 钩子：approve 后对应 open/accepted 任务变 done、result_ref 正确、写 outbox。
4. `_reference_delivery_report`：有月报→ready；无月报→missing＋任务被创建，**且不抛异常**。
5. 收入分析在 missing 下仍能产出金额侧结果，delivery_ref.status=missing。

### 7.2 集成（真实 HTTP + 真实库副本）
6. 造一个**无交付月报**的账期：POST 生成收入分析 → 200（非 500），响应 delivery_ref.status=missing、task_id 存在。
7. GET `/api/v2/xtasks?target_module=delivery_report&status=open` 能看到该任务。
8. 模拟人工：accept → 编制交付月报（既有链路）→ approve → 任务自动 done。
9. 收入分析页"刷新引用" → delivery_ref.status=ready，交付完成情况区出数。
10. reject 路径：收入分析侧状态变"已驳回"，可重开。

### 7.3 回归 / 不破坏
11. 既有交付月报编制、审批、校准、导出全链路在**未涉及任务**时行为不变（跑既有 delivery_report 测试集）。
12. 有交付月报账期的收入分析结果与改造前一致（快照对比，金额零变化）。
13. `init_db()` 在**旧库**上幂等升级：只新增 xmodule_task，老表行数/数据不变（用 1.7GB 备份的副本来验，不碰生产）。
14. 不新增任何定时任务/launchd（本包纯人工触发）；无"建成却没接线"的哑资产（GAP-5 自身就是把机制接到真实页面与钩子）。

---

## 8. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| 改 `_require_delivery_report` 漏掉其它调用点 | 残留硬报错或异常 | 建设前全仓 grep（含 tests），保留 deprecated 过渡 wrapper，§9 设为第 1 步 |
| 重复派单轰炸项目管理待办 | 噪音/失信 | 数据库 UNIQUE 幂等键 + service 幂等判定（§4.1/§5.2） |
| 人工编制后忘记点完成 | 任务挂起 | approve_review 钩子自动闭环（§5.4），手动 complete 仅兜底 |
| import 方向耦合 | 平台层被业务反向依赖 | xmodule_task 为平台横切；交付仅调平台 hooks 一行，不在平台层 import 交付业务 |
| 动到并行会话在途代码/共享 index | 污染他线 | 全程隔离 GIT_INDEX_FILE 提交；只新增文件＋最小两处定点改（service×1、approve×1），不 reset/checkout 共享 index |
| 旧库升级风险 | 数据损失 | schema 仅 CREATE TABLE IF NOT EXISTS 新表，零 ALTER 老表；在备份副本先验（§7.13） |

---

## 9. 建设任务拆解（审核通过后执行）

| # | 任务 | 触及资产 | 产出 |
|---|---|---|---|
| T0 | ✅**已实测（2026-12-14）**：硬门控仅 service.py:69/400 两处，无外部调用；交付审批入口 web/api.py:216 | A2/A6 | 已确认，见 §5.3/§5.4 |
| T1 | 新增 `XTASK_SCHEMA` 并入 init_db；旧库副本验证幂等升级 | A8 | schema + 迁移验证 |
| T2 | 新建 `modules/xmodule_task/`（models/repository/service/hooks） | A7 新建 | 平台服务 + 单测 |
| T3 | 收入分析 GAP-1 改造：引用状态化 + 派单 + refresh | A2/A10 | 改造 + 单测 |
| T4 | approve_review 挂完成回填钩子 | A6/A4 | 钩子 + 单测 |
| T5 | `/api/v2/xtasks/*` 路由 | A9 | API + HTTP 集成测试 |
| T6 | 收入分析页状态徽标＋刷新；项目管理待办页/导航入口 | A9/A11 | 页面 + E2E |
| T7 | 全量回归（delivery/ra 既有测试 + 真实 HTTP E2E + 旧库升级） | 全部 | 验收报告 |
| T8 | 文档：更新 v2.4 GAP 状态为"已闭合"、登记资产清单/手册 | 文档 | 文档闭环 |

> 调度声明（scheduling）：本包为 **on_demand（人工触发）**，无定时任务，无需 plist/manifest。

---

## 10. 决策待确认点（请 Rex 拍板）

1. **命名**：表/模块用 `xmodule_task` / 菜单"跨模块协作待办"是否 OK？（备选：`collab_task` / "协作任务"）
2. **缺数时金额侧**：默认"**照常出金额、交付侧标缺并派单**"（本设计）。确认这就是你要的，而非"缺交付月报就整页不可出"。
3. **自动闭环**：交付月报审批通过即自动把任务置 done，是否认可？还是要求项目管理人工再点一次"完成"？
4. **首个版本范围**：是否就锁定"收入分析 ↔ 交付月报"一个场景，把机制做通用但不铺开其它模块？

---

## 变更历史

| 日期 | 版本 | 内容 |
|---|---|---|
| 2026-12-14 | v1.0 | 首版：GAP-1 收入分析引用不代算改造 ＋ GAP-5 平台级跨模块派单机制；含已建成资产整合处置矩阵（复用/改造/新建/不动）、状态机、API、真实 HTTP 验收、任务拆解 |
