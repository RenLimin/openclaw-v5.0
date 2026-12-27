# DESIGN — 确收预测「人工审核裁决」系统内闭环 v1.0

> Bangcle Delivery Management System — 设计文档
> 模块：revenue_forecast · 人工审核（manual verdict）
> 版本：v1.0（2026-12-27）
> 作者：Jerry | 状态：**待 Rex 拍板「剔除本年」是否作为持续规则后进入建设**
> 触发：Rex 2026-12-27 完成 `#1_ONES提前调入_202611_194行` 全量人工审核（171 确认 / 12 剔除 / 11 待议），
> 要求在 BDMS 系统内完成人工审核等操作，替代线下 Excel 往返。

---

## 1. 现状与目标

### 现状
- 人工审核在线下 Excel（`data/manual_verify/`）完成，结论无法进系统、无法参与五段聚合。
- 系统已有 `forecast_line_note`（自由备注，无结构化结论）与 `/api/forecast/notes` 读写；
  以及 `forecast_suggestion`（AI 建议，status=suggested，默认不应用）。
- **无**结构化裁决表（结论枚举 / 反馈日期 / 反馈人 / 是否计入）。

### 目标
把「人工裁决」变成系统一等公民：可录入、可审计、可参与五段聚合、可在页面操作。

---

## 2. 关键前提（2026-12-27 库内实证）

1. 服务（launchd `com.bdms.server`，cwd=bdms，无 `BDMS_DB`）用默认 `COMPONENT_DIR/data/bdms.db`
   = 本轮重算的 1.9GB 库（HTTP 穿透明细实测返回 182 行，一致）。
2. Rex 判「剔除」的 12 行已随**硬门槛缺陷修复**自动不入表（无交付日→不产生提前调入），
   故本轮落裁决 = 纯标记、**零金额改动**（171 确认 + 11 待议默认计入）。
3. 「待议」本轮按 Rex 既定「未填=计入」保留，仅置顶人工复核。

---

## 3. 数据模型

### 3.1 新表 `forecast_verdict`（结构化裁决）

```sql
CREATE TABLE IF NOT EXISTS forecast_verdict (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    source TEXT NOT NULL,              -- ones_adjust / report / ones_supplement
    obligation_id TEXT NOT NULL,
    contract_no TEXT,
    verdict TEXT,                      -- 确认计入本年/剔除本年/转人工再核/待议（枚举）
    review_date TEXT,                  -- 反馈日期 YYYY-MM-DD（审计必需）
    reviewer TEXT,                     -- 反馈人
    note TEXT,                         -- 备注/原因
    counted INTEGER NOT NULL DEFAULT 1,-- 是否计入本年确收（0=剔除）
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(period, source, obligation_id)
);
```

### 3.2 与既有表的关系
- `forecast_line_note`：自由备注（保留，用于临时沟通）。
- `forecast_suggestion`：AI 建议（保留，suggested 不自动应用）。
- `forecast_verdict`：**权威人工裁决**，五段聚合据此调整。

---

## 4. 裁决 → 五段聚合的生效规则（核心）

在 `aggregate_fivepart` 内：对带 `verdict` 且 `counted=0`（剔除本年）的行**不计入**其段。

| 裁决 | counted | 对五段影响 | 备注 |
|---|---|---|---|
| 确认计入本年 | 1 | 不变（默认） | 留痕 |
| 待议 | 1 | 不变，但置顶人工复核 | 时效性，须重核 |
| 转人工再核 | 1 | 不变，标红 | — |
| 剔除本年 | 0 | 该段剔除该行金额 | 仅本裁决改变金额 |

**审计留痕**：剔除**不改写** forecast_line 金额，只在聚合层按 verdict 扣减；
原始调整行与裁决记录并存，可追溯（不改历史、只加裁决指针）。

---

## 5. API 契约

| 方法/路径 | 语义 |
|---|---|
| GET `/api/forecast/verdicts?period=&source=` | 裁决列表（join forecast_line 带金额/合同/状态/置信度） |
| POST `/api/forecast/verdicts` | 录入/更新裁决（写操作，仅本机；payload: period/source/obligation_id/verdict/review_date/reviewer/note） |
| GET `/api/forecast/verdict-summary?period=` | 结论分布（行数/金额）+ 时效告警（缺反馈日期/过期未重核） |

安全：写操作沿用现规则——仅 `127.0.0.1/::1/localhost`，否则 403。

---

## 6. 页面（forecast.html ④ 穿透明细增强）

④ ONES调整-预计确收 穿透明细（现 182 行）每行增加：
- 列：置信度（已有）、**人工裁决**（下拉枚举）、反馈日期、反馈人、备注；
- 操作：行内保存（POST verdicts）；
- 视觉：`low`/待议行标黄，剔除行标灰并显示「已剔除（聚合不计入）」；
- 顶部：结论分布条（确认/待议/剔除 行数+金额）。

---

## 7. 本轮落地范围（Rex 已授权「完成操作」）

**范围 A（本轮实现，零金额风险）**
1. `forecast_verdict` 表 + repository `upsert_verdict/list_verdicts/verdict_summary`；
2. 导入 Rex 194 行裁决（171 确认 / 12 剔除 / 11 待议，反馈日期/反馈人/备注）→ 系统内可查；
3. GET `/api/forecast/verdicts` + `verdict-summary`（只读）；
4. ④ 穿透明细返回增加 obligation_id + 裁决字段（供页面行级操作）。

**范围 B（需 Rex 拍板后做）**
5. POST `/api/forecast/verdicts` 写接口 + 页面行内裁决 UI；
6. 五段聚合接入 verdict（剔除扣减）——**依赖「剔除本年」是一次性还是持续规则的拍板**；
7. 反馈表 `collect_manual_verdict.py` 改为回写系统（而非只读导出）。

---

## 8. 待 Rex 拍板（阻塞 5/6/7）

**「剔除本年」是一次性裁决，还是持续规则？**
- 一次性：v1.0 只做标记留痕 + 人工置顶，聚合不自动扣减（金额仍由 ONES/财报自动口径）；
- 持续规则：聚合层对 verdict.counted=0 自动扣减，且新账期沿用同一裁决集。

Jerry 建议：**本轮按「一次性标记 + 聚合可选扣减」实现**，扣减开关默认关，待你确认后再开。

