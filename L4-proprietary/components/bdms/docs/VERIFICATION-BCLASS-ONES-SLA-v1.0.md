# VERIFICATION — B 类指标接入 ONES（K6/K7/K15）v1.0

状态：**已完成（闭环）**
日期：2026-12-06
提交：`8308a355ce7aaa4211b15f5e36b01efc55b8982c`
设计：DESIGN-BCLASS-ONES-SLA-v1.0.md（owner 2026-12-06「同意，继续」审核通过）

---

## 1. 验收标准逐条核对（DESIGN §7）

| AC | 要求 | 结果 | 证据 |
|---|---|---|:---:|
| AC1 | 纯函数黄金样例 ≥6 条×3 指标，手算对拍 | **11 passed** | `tests/cockpit/test_ones_sla_golden.py` |
| AC2 | 真实数据冒烟（真实 HTTP 非 mock） | **通过** | 实施任务 23210 条 / 工单 11752 条真实直采落库（临时库 `/tmp/bclass_test.db`） |
| AC3 | SLA 套档 4 优先级 100% 单测 | **通过** | `test_k7_sla_bands`（8h/48h/168h 边界）；未知优先级不归并 `test_k7_unknown_priority_not_merged` |
| AC4 | 空值留空不进分母、coverage 正确 | **通过** | `test_k6_missing_plan_excluded_unknown`；K6 实测 unknown=8、coverage=0.385 |
| AC5 | 端到端：采集→快照→KPI→页面 | **通过** | 已挂载独立子应用 `/cockpit/`（端口 8391），K6/K7/K15 + 成熟产品清单 Web 维护闭环；真实 HTTP 子进程 E2E（非 TestClient）CRUD↔K15 联动已通过（test_mature_products_http.py，测试库样本 2/1→K15=-0.76）；**真实 Chromium 点击闭环（正式库副本 8392）通过**：空清单 K15=`—` → 加入「威胁感知」重算 **K15=+2.543（254.3%，n=47/170，live）** → 撤销重算回 `—`，零 JS 错误，截图 `output/cockpit-visual/k15-{before,after-add,after-revoke}.png`（不入库）（web/main.py 并行在途，按红线未触碰，cockpit 独立起服）。**【2026-12-08 v1.1 更新】并行会话已合入，按 owner 方案A已并入主应用，现经单端口 http://127.0.0.1:8000/cockpit/ 提供（launchd 开机自启），8391/8392 已停；见 §11。** |
| AC6 | 回归 A 类零变化 | **通过** | 全 cockpit 测试 **77 passed**（原 66 + 新增 11），无失败 |
| AC7 | 产出 VERIFICATION + registry 登记 | 本文档；**registry 登记待 M6 收口**（新增算法 ref 已在 registry 种子占位 `cockpit.ones_sla.*`，无需新增条目） |

## 2. 真实数据结果（cutoff 2026-12-06，临时库验证）

| KPI | 值 | total | eligible | timely | unknown | coverage | data_status |
|---|---|---:|---:|---:|---:|---:|---:|---|
| K6 实施部署及时率 | **0.2000** | 13 | 5 | 1 | 8 | 0.385 | live-partial |
| K7 工单解决及时率 | **0.0294** | 43 | 34 | 1 | 0 | 0.791 | live |
| K15 工单时长下降 | None | — | — | — | — | — | live-partial |

- K7 分档（近3月已解决 43 条）：普通 32 / 最低9→较低 / 较高 3；及时仅 1 条。
- K15：成熟产品清单未核定（`ones_mature_products.yaml` status=pending_owner_designation）→ 按设计 live-partial 不造假，n=0。

## 3. 诚实披露的数据质量限制（重要）

1. **K7 及时率低是数据真相，但含批量补录污染**：近 90 天「已解决」工单中 26/43 条的
   `工单开始时间节点=2025-04-08`（同一天批量补录起点）、`完成=2026-12-02`（批量关闭），
   产生 1.65 年假时长（如建行威胁感知系列）。**未人为剔除**（无法 100% 区分真假），
   已把该特征记录于此；建议后续在 ONES 侧核对 2025-04-08 批量导入批次，或在采集层标记 `batch_imported` 供分析层参考。
2. **K6 近期样本稀少**：近 3 月实际完成实施任务仅 13 条（计划日期双填仅 5 条），
   coverage 0.385 → live-partial 如实呈现；2026-06 以来实施任务计划双填率 48%（全量 22%），录入在改善。
3. **K15 依赖 owner 核定成熟产品清单**：清单为空 = live-partial（不拿全量冒充成熟产品口径）。
   清单核定后无需改代码，重跑 `compute_kpis` 即出真值。
4. **客户级别字段（9Da3uSfi）实测存在但为自由文本、工单几乎不填** → 普通档按 CDE=168h 宽档（config 显式声明）。

## 4. 运行方式（可复现）

```bash
cd L4-proprietary/components/bdms
PYTHONPATH=src python3 - <<'PY'
import sqlite3
from bdms.modules.cockpit.bclass_runner import collect_and_store, compute_kpis
conn = sqlite3.connect("data/bdms.db")   # 或临时库
r = collect_and_store(conn, cutoff="2026-12-06")
k = compute_kpis(conn, batch_impl=r["batch_impl"], batch_ticket=r["batch_ticket"], cutoff="2026-12-06")
PY
```

- 采集依赖 ONES cookie（oa-live 专用 Chrome 经 CDP 导出缓存 `~/.openclaw/data/ones_cookie.json`；
  失效自动经 CDP 刷新；两者皆败 → `OnesSourceError` 显式抛，不静默 placeholder）。
- 无人值守调度（launchd + scheduler-guard manifest 登记）属 **M6 收口**，本切片未接（见 §5）。

## 5. 遗留（非本切片阻塞）
- ~~页面挂载 web/main.py~~ → 已改走独立子应用 `modules/cockpit/web/app.py`，挂载 `/cockpit/`（端口 8391）闭环（2026-12-07）；不触碰并行在途的 web/main.py。
- ~~launchd 天级调度 + scheduler-guard 登记~~ → **M6 已收口**（2026-12-08，见 §11/§12）。
- K15 成熟产品清单 owner 核定。
- 批量补录脏数据在 ONES 侧核对/采集层标记。

---

# 验收增补 v1.1 — 接入驾驶舱 + 成熟产品清单 Web UI 落库（2026-12-07）

owner 2026-12-06 拍板：**「先把 K6/K7 接进驾驶舱，BDMS 系统保留 Web UI 进行『成熟产品清单』的维护」**。

> 更正 §1 AC6 旧表述：当时写「77 passed」，实际可见命令输出为 `tests/cockpit/` **66 passed**（口径含混，特此更正）。本增补后实测 `tests/cockpit/` **72 passed**（原 66 + 新增 6）。

## 6. 本增补范围与改动

| 项 | 内容 |
|---|---|
| 新表 | `cockpit_mature_product`（product_name/match_mode/status/designated_by/designated_year/note，`UNIQUE(product_name,designated_year)`，幂等建表） |
| 仓储 | `mature_products.py`：list / active_names / add（撤销项自动重新激活）/ revoke |
| KPI 板 | `kpi_board` 由「单 cutoff join」改为**每指标各自取最新一期值**，解决 B 类 cutoff=2026-12-06 与 A 类 POB cutoff=2026-10-23 无法同显；输出新增 `value_cutoff` |
| 修真 bug | K15 取数原 SELECT 缺 `product` 却把 `r[1]`（priority）当 product；已补列并修正索引 |
| K15 口径修正 | ONES「所属产品」字段实测为**分类枚举**（其他/产品质量/产品功能…18 值），真实产品名在工单名称前缀（【威胁感知】801 条/【黑盒6.0】…）→ `_is_mature` 改为**优先 name、product 兜底**双向包含匹配 |
| 新 API | `GET /cockpit/api/mature-products`、`POST`、`POST /{id}/revoke`、`POST /cockpit/api/bclass/recompute`（仅基于最新快照重算，不重新采集） |
| 采集幂等 | `_get_or_create_batch`：同 (sha,cutoff) 复用批次，修固定虚拟 sha 重采 UNIQUE 冲突 |
| 页面 | 新增「K15 成熟产品清单维护」区（增/撤销/重算）；KPI 表加「数据截止」列；**修空数据时 KPI 表不渲染缺陷**（原 `ov.empty` 直接 return，导致无 A 类数据时 B 类也不可见） |

## 7. 正式库真实结果（`data/bdms.db`，cutoff 2026-12-06）

写库前备份：`data/bdms.db.bak-20261207-pre-bclass`（438MB）。真实快照由临时库迁入（ATTACH 遇 src 锁，改双连接分块；COUNT 权威核验 impl=23210 / ticket=11752、无重复），KPI 由 `compute_kpis` 在正式库**派生**（非拷贝派生值）。

| KPI | 值 | data_status | 判定 | 数据截止 |
|---|---|---|---|---|
| K6 实施部署及时率 | **0.20** | live-partial | miss | 2026-12-06 |
| K7 工单解决及时率 | **0.029412** | live | miss | 2026-12-06 |
| K15 工单时长下降 | None（清单空） | live-partial | 待接入 | 2026-12-06 |

`/cockpit/api/kpis` 真实 HTTP 验证：K6/K7 显示真值，A 类 POB 仍取 2026-10-23，两类截止日并存。

## 8. K15 Web UI 闭环（真实 Chrome 点击，非 mock）

独立临时库（拷正式库真实快照）+ 真实 uvicorn + headless Chrome，模拟人工：

1. 初始清单空 → K15「待接入 / live-partial」（不冒充）；
2. 页面输入「威胁感知」→ 加入清单（summary 0→1 生效）；
3. 点「重算 K6/K7/K15」→ **K15=+254.3%（miss / live）**：2026 窗内 47 条、中位 **1194.53h** vs 2025 基准 170 条、中位 **337.15h**——真实数据是**恶化**非下降，如实呈现；
4. 点「撤销」→ 重算 → K15 回到 None/live-partial（撤销后重算已在正式库同步执行，避免派生值残留）。

截图（gitignore，不入库）：`output/cockpit-visual/k15-before.png`、`k15-after-add.png`、`k15-after-revoke.png`、`k15-maintain.png`。
视觉自审：无横向溢出（scrollWidth=clientWidth=1440），维护区 7 列含撤销按钮，渲染完整。

## 9. 测试

- `tests/cockpit/` **72 passed**（原 66 + 新增 `test_mature_products_http.py` 6 条：仓储增/撤销/重激活/模式默认 + 真实 HTTP 端到端 CRUD↔K15 联动 + 无快照 400）。
- 真实 HTTP：子进程 uvicorn + urllib（**不用 TestClient**）；浏览器：headless Chrome + Selenium 真实点击。
- owner 红线遵守：只改 cockpit 子应用 `modules/cockpit/web/*`，未触碰并行会话 `src/bdms/web/main.py`、`tests/test_manual_markdown_http.py`、`wecom-default-dm-1313/`。

## 10. 遗留（M6 收口，非本切片阻塞）
- ~~launchd 天级调度 + scheduler-guard manifest 登记~~ → **2026-12-08 已闭环**：`com.bdms.bclass-daily` 每天 06:30（`scripts/bclass_daily.py`：cutoff=今天、采集→重算→落 KPI、幂等复用同日批次）；kickstart 实测 exit 0；scheduler-guard 审计通过（无孤儿）。
- K15 +254% 的恶化需 owner/ONES 侧核对（是否仍受 2025-04-08→2026-12-02 批量补录时长污染；威胁感知 2025 基准 337h 是否偏乐观）。
- 成熟产品清单由 owner 在 Web UI 自行核定维护（落库即可，无需改代码/改 yaml）。


## 11. v1.1 单端口收口（2026-12-08，方案A）

owner 既定方案A：BDMS 为统一完整系统，**只占一个端口且开机自启**。并行会话合入、`web/main.py` 阻塞解除后完成收口：

- **挂载方式**：`bdms/web/main.py` 末尾 `app.include_router(_create_cockpit_app().router)`，把驾驶舱子应用**全路径路由** `/cockpit/*` 并入主应用（不重复加前缀）；cockpit schema 初始化抽为 `init_cockpit_schema()`，由主 lifespan 调用（`include_router` 不触发子应用 lifespan）；3 处异常处理对 `/cockpit/api/` 一并返回 JSON。
- **单端口**：全系统仅监听 **8000**（launchd `com.bdms.server`，RunAtLoad+KeepAlive，开机自启/崩溃拉起，默认正式库 `data/bdms.db`）。原手动 8391、临时 8392 已停。
- **真实 HTTP 复验（8000）**：`/cockpit/api/health` 200；`/cockpit/api/kpis` K6=0.2 live-partial、K7=0.029412 live、K15=None live-partial（cutoff 2026-12-06，与 8391 一致）；`/cockpit/`、`/cockpit` 200 且页面含 `mpname/kpis/K15`；既有路由 `/`、`/revenue`、`/dashboard`、`/api/health` 全 200，零回归。
- **回归**：`tests/cockpit/` **72 passed**（7.38s）。
- 手册 URL 口径已同步为 8000（`OPERATIONS-DASHBOARD-COCKPIT-v1.0.md` §1/§4）。
