# VERIFICATION — 交付经营驾驶舱（Dashboard Cockpit）v1.0 验收报告

> 状态：**Jerry 自测全绿，待 Rex 验收** | 作者：Jerry 🦞 | 日期：2026-12-06
> 依据：`DESIGN-DASHBOARD-COCKPIT-v1.0.md`（D1–D20，Rex 已审核）
> 范围：M1–M4 + D17 候选清单；7 个本地检查点（未 push）
> 方法论：先冻结 AC 再编码；黄金基准逐行对齐；真实 HTTP + 真实浏览器自测

---

## 1. 验收结论概览

| 里程碑 | 内容 | 检查点 | 测试 |
|---|---|---|---|
| M1 | 九级状态机 + 快照底座（AC1/AC4） | `3fdaa02` | 16 |
| — | K3/K4/K5 A 类指标黄金对齐（AC2） | `3fdaa02` | 含上 |
| M2 | K1/K2 确收度（AC3）+ 受控 registry（15 KPI） | `16746c2` `cc88681` | 21→27 |
| M3 | 风险闭环引擎 + 重点客户计量（AC5/AC6） | `07a6e26` | 33 |
| 数据 | ONES CSV→快照导入 + 财报合同级聚合 | `ff42444` | 40 |
| M4 | 独立 Web 总览（真实 HTTP）+ 人工填报台账（AC7/8/9） | `d081e78` | 49 |
| D17 | 重点客户候选清单 + 真实浏览器视觉自测 | `52e280c` | 53 |
| AC5+ | 风险三动作写 API + UI（真实浏览器点击闭环） | 未提交 | **55** |

**最终：cockpit 全套 `55 passed`，零回归。**

---

## 2. AC 逐条验收（证据可复现）

### AC1 九级状态机与黄金基准逐行 100% 一致 — ✅ 通过
- `test_state_engine_golden.py`（4 用例）：202606「签约」全量 **15680 行**，引擎判定码与
  Excel BD(56) 数组公式 cached value **逐行一致**。
- 分布 `{1:3950,2:24,3:454,4:3394,5:1317,6:149,7:3415,8:232,9:2745}`。
- IFS 短路顺序：异常优先于到期；日期缺失视为未到期，落正常侧不误报。

### AC2 KPI4/5 偏差率与黄金对齐 — ✅ 通过
- `test_deviation_golden.py`（5 用例）：双口径
  KPI4 A=0.0762/B=0.8706，KPI5 A=0.0664/B=0.8238；D15 月数口径 0.3927。
  -9999/未实施/交付异常行正确剔除。
- K3 材料合格率 `test_material_quality_golden.py`（5）：K3 确收 498/514=0.9689、
  验收 454/531=0.8550。

### AC3 KPI1/2 确收度（D20 个数口径）— ✅ 通过（定义基准，非逐格对齐）
- 无个数口径黄金单元格（全公司统计均为金额口径），按 Rex 拍板锁**定义基准**回归：
  `test_recognition_definition.py`（5 用例）。
- 真实数据（202606，权威列=投影后 AD 累计实际确收）：

  | 指标 | 分母 | 交付完成率 | 财报入账率 | **财务确收率** | 在途 | 目标 |
  |---|---|---|---|---|---|---|
  | K1 新签 | 1145 | 77.9% | 60.2% | **60.0%** | 205 | 56% ✅ |
  | K2 递延 | 2567 | 68.6% | 30.2% | **30.0%** | 991 | 100% ⚠️ |
- 精确 G 命中才计分子；待核定 K1 2候选+121无合同、K2 29候选+600无合同，
  **留分母、不计分子、不静默剔除**。

### AC4 快照幂等 + 流转 — ✅ 通过
- `test_snapshot_idempotent.py`（2）+ `test_importer_ones.py`（5）：
  唯一键 `(batch_id,bi_pob_id,cutoff_date)` upsert；同文件同日重导**复用批次**，不翻倍。
- snapshot 模块提供跨 cutoff 流转时间线与风险停留（窗口回溯）。

### AC5 风险三动作留痕 + suppress 周期 — ✅ 通过（引擎 + HTTP + UI 全链路）
- `test_risk_engine.py`（8）：状态码 2/5/8→中、3/6→高；重点客户中→高自动升级；
  hit_count 累加不抹历史；转安全码 closed、关闭复发重开；
  suppress 必填 suppress_until、按稳定身份 (bi,rule) 跨 cutoff 结转、到期重开；
  ack/escalate/suppress 三动作带 operator/reason/audit_hash。
- **写 API 已开放**：`POST /cockpit/api/risks/{key}/action`（真实 HTTP 测试
  `test_web_http.py` +1：suppress 缺到期日 400、成功留痕、404、非法动作 400）。
- **UI 已开放**：风险行「确认/升级/忽略」按钮，内联原因表单（不用会被 headless
  拦截的 prompt），忽略强制选到期日；真实浏览器点击闭环 `test_web_visual.py` +1。

### AC6 重点客户 50 万 + 归并 + 人工核定 — ✅ 引擎通过 / 候选待核定
- `test_key_account_candidates.py`（3）+ risk 引擎用例：含税、
  **先按合同号 B 去重**（BM 合同额在履约义务行重复，错误按行 sum 会放大 N 倍）、
  再按最终用户合并多份合同。
- 候选（**只读、不自动落库**）：当年归档 **35** 家（21 家有在手风险，核定后
  **308 条中风险自动升高**）；跨年累计 180 家。页面两口径可切换。
- 人工核定勾选生效、撤销：表与引擎 `upsert_key_account` 已就绪；**真实名单未落库**，
  等 Rex 在候选页勾选（这是 D17 设计内的人工闸，非遗漏）。

### AC7 占位 KPI 显"待接入/待填报"，无假数 — ✅ 通过
- registry 15 项（A5/B3/C7）；无值时 `status=None`，前端按 data_class 派生
  A/B→待接入、C→待填报（灰色 pill）。`test_web_http.py` 断言 15 行 status 均 None。
- 人工填报 `test_manual_input.py`（4）：仅 C 类可填，A/B 拒绝手工覆盖；空值跳过不写假色。

### AC8 数据时点挂批次/截止日 — ✅ 通过
- 所有数字挂 `cutoff_date`；页面顶部显"截止日 2026-10-23"。
- 真实装载 cutoff 取 **CSV 真实导出时点**（非假装实时，D3）；批次登记 sha/行数/导入人。

### AC9 Web UI 真实浏览器 E2E — ✅ 通过（自动化真实浏览器）
- `test_web_http.py`（5）：**子进程 uvicorn 真实 TCP HTTP + urllib**，非 TestClient。
- `test_web_visual.py`（1）：**headless 系统 Chrome（Selenium）** 加载真实页面，
  断言五卡片/九级9行/KPI15行/风险行渲染、**无水平溢出**、占位 pill、候选切换，截图落盘。
- 已用真实库数据自审截图并精修 3 处视觉问题（九级条对齐、风险行底色、长标题列宽）。
- 覆盖"总览加载→KPI→风险清单→候选切换→**三动作真实点击（确认/升级/忽略）**"。

---

## 3. 真实数据装载结果（正式库，cutoff=2026-10-23）

- 15283 个唯一履约项（317 重复行按 BI 首次保留）写入快照。
- 风险 3536 条：高 566 / 中 2970；
  应验未验 1396、应结未结 1231、交付异常 427、应交未交 343、验收异常 139。
- 风险占比 23.1%。
- 说明：CSV 为 10-23 导出，与 06-30 黄金分布存在时点漂移（项目状态演进），
  引擎本身已用 06-30 黄金逐行验证；当期 ONES 重新导出后数字会变化（B 类指标同此前提）。

---

## 4. 复现命令

```bash
cd L4-proprietary/components/bdms
# 全套（53）
PYTHONPATH=src python3 -m pytest tests/cockpit/ -q
# 仅真实 HTTP + 浏览器视觉（需系统 Chrome）
PYTHONPATH=src python3 -m pytest tests/cockpit/test_web_http.py tests/cockpit/test_web_visual.py -q
# 生产入口（方案A 单端口：驾驶舱已并入主应用，launchd com.bdms.server 开机自启）
PYTHONPATH=src BDMS_DB=data/bdms.db python3 -m uvicorn bdms.web.main:app --port 8000
# 打开 http://127.0.0.1:8000/cockpit/
# 隔离调试仍可单独起子应用（任选空闲端口）：
#   PYTHONPATH=src python3 -m uvicorn bdms.modules.cockpit.web.app:app --port 8391
```

---

## 5. 已知限制 / 待 Rex 决策（不阻塞验收）

1. **D17 时间口径默认当年（35）**，页面保留跨年（180）切换；真实候选名单未落库，等勾选。
2. **B 类 KPI6/7/13/14/15**：等 Rex 用 ONES 筛选器导出**当期** CSV 后核字段、重算
   （现 ONES CSV 与 202606 财报有时点差）。
3. **MoM/YoY 趋势线**：现仅 1 个 ONES 截止点 + 06 财报期，样本不足，前端不显示趋势（防误导）。
4. ~~风险三动作 HTTP/UI~~ **已补**（写端点 + 行内操作 + 必填原因/到期日 + 全留痕）；暂无操作权限分级（默认本地单人），后续多用户再鉴权。
5. **角色视图（D11）**：一期未建（DESIGN 标注为预留）。
6. 人工填报台账模板 `config/cockpit/manual_kpi_template.csv` 字段可再细化。

---

## 6. 变更记录

- 2026-12-06 v1.0：Jerry 据 M1–M4 + D17 实建结果出具，53 测试全绿，真实数据装载与真实浏览器自测完成。
