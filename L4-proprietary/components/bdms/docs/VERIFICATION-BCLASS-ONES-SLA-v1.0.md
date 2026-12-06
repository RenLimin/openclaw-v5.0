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
| AC5 | 端到端：采集→快照→KPI→页面 | **部分** | 采集→快照→KPI 全通；**页面挂载未做**（web/main.py 并行在途，按红线不触碰，KPI 值已落表可供 UI 读取） |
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
- 页面挂载 web/main.py（并行在途，红线不触碰）→ M6 收口。
- launchd 天级调度 + scheduler-guard 登记（闭环铁律：组件须有可持续触发机制）→ M6 收口。
- K15 成熟产品清单 owner 核定。
- 批量补录脏数据在 ONES 侧核对/采集层标记。
