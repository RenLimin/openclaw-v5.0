# VERIFICATION · OA 757 合同审批校准 v1.9 — 代理商两级核查结构化信号 + 门控解耦

- 日期：2026-12-06
- 设计：DESIGN-INCREMENT-contract-approval-calibration-v1.9.md
- 范围：`field27999`（甲方类型 jflx）结构化信号接入 C5 代理商转售两级核查；门控从「续约+原项目命中」
  解耦为「当前合同结构本身」，覆盖新签/原项目查无路径
- 数据边界：仅 OA 结构化字段 + 本地合同原文（tesseract OCR，不外发），无任何云端外发

## 1. 单元测试

- 新增 `tests/unit/test_approval_calibration_v19.py`：**6 用例全过**
  1. 新签 + party_type=2 + 文件名含最终用户品牌（890839 形态）→ 仍触发两级核查（结构化信号不被文件名短路）
  2. 续约 + ONES 原项目查无（890910 形态）→ 两级核查不被提前 return 吞
  3. party_type=0 直签（890834/890777 形态）→ 不触发
  4. 无 party_type 旧单 → 回退 v1.8 文件名启发（890821 形态仍触发，黄金校准不回归）
  5. OrderForm party_type 字段解析/序列化
  6. `_agent_resale_checks` 幂等（同一 result 不重复产出）
- **全量：548 passed, 2 skipped, 1 deselected**（deselect=企微 c5 环境依赖，历版一致），零回归
- v1.8 12 用例（含 890821 两级核查）、v1.7 verdict 均不回归

## 2. 在线终验（OA + ONES 实时，只读，2026-12-06 20:50）

重跑当前 757 在批两单（`--no-discover --requestid 890839 890910`），输出 `tmp/oa-approval-20261206-v19/`：

| 单据 | OA 甲方类型 | 修复前 | v1.9 引擎 | 说明 |
|---|---|---|---|---|
| 890839 | 代理商(2) | 两级核查缺失 | ✅ R4 代理商两级结构核查（新签） | 合同正文只有代理商「可信云科技」、无最终用户「元鼎智能」→ 明确授权链路+两级验收 |
| 890910 | 代理商(2) | 两级核查缺失 | ✅ R4 关联履约（未收录）+ 两级结构核查 | 续约原合同 XSZS2411120906 ONES 查无（人工），但两级结构提示不被吞 |

verdict 不变：890839=退回补充（真实 block：验收方式未明确）、890910=退回补充（待人工复核）。
两级提示为「关注」级只读信息，不抬 verdict（两单无 Rex ground truth，不臆造结论）。

## 3. 黄金校准回归核对（5 单实测 field27999）

| 单据 | value | 修复前 C5 | v1.9 C5 | 一致 |
|---|---|---|---|---|
| 890821（v1.8 黄金） | 2 | 触发（文件名回退） | 触发（结构化） | ✅ |
| 890839 | 2 | 缺失 | 触发 | 新召回 |
| 890910 | 2 | 缺失 | 触发 | 新召回 |
| 890834（v1.8 黄金） | 0 | 不触发 | 不触发 | ✅ |
| 890777（v1.8 黄金） | 0 | 不触发 | 不触发 | ✅ |

## 4. 改动清单

- `services/oa/enhance/oa_form.py`：新增 `F_PARTY_TYPE=field27999`、`OrderForm.party_type`、解析原始 value
- `services/oa/enhance/lineage.py`：`_agent_resale_checks` 增 `party_type` 结构化信号 + 幂等；
  `check_lineage` 主入口性质判定后统一执行两级结构核查（先于一切 ONES 追溯 return）；
  移除 `_fallback_renewal_by_name` 与 renewal 分支的耦合调用（去重）
- `services/oa/enhance/remark.py`：新签（nature=new）含 agent_two_level_* findings 时渲染 R4 两级结构核查
- 新增 DESIGN-INCREMENT v1.9 / VERIFICATION v1.9；新增 6 单测

## 5. 边界

- 全程 OA 只读，无任何审批/退回/转发写操作；不启用云端多模态。
- field27999 选项全集未取全时以 value「2」为代理商判据（5 单实测稳定）。
- 旧单无 party_type 时保留 v1.8 文件名启发，不改变既有行为。

## 6. 增补验收：OA 流程标题人读可见（owner 反馈）

- 单测：v19 文件新增第 7/8 用例（抬头渲染、to_dict）；**全量 550 passed, 2 skipped, 1 deselected**。
- 在线复验（两单）：
  - 报告抬头：`流程：销售合同审核流程-曾铭-2026-12-04（OA 单号 890839）` / `…何钰其…（890910）`；
  - CLI 结果行：`• 销售合同审核流程-曾铭-2026-12-04（890839） 【审批建议】退回补充`；
  - approval-summary.json todos.request_name 由空回填为流程标题。
- 改动追加：`oa_form.py`（request_title + 读 meta.json）、`remark.py`（抬头）、
  `orchestrator.py`（TodoItem 回填）、`cli/contractctl.py`（终端行）。
