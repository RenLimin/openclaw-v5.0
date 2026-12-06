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

## 7. 增补验收：第 3 单 890928（王哲·四川总工会）两处误报修复

实时发现 workflowid=757 当前 **3 单**待办：890839、890910、**890928（当天新建）**。处理 890928 时查出并修掉两处误报：

1. **跨客户锚点误召回**：最终用户「四川省总工会」短锚点退化出纯省名「四川省」，把不同法人
   「四川省医疗保障局」提前实施项目 SSXM-2025-1022-3163 召回。修复 `_end_user_anchors`：
   短锚点尾字为省/市/区/县/旗/盟/州行政区划则剔除（保留「四川省总」）。
2. **明细产品标签污染性质**：明细表产品行「服务类型目录下拉」选了 3 次「服务续签」，
   被 classify_nature 当续约信号，误判续约并要求核对原合同号。修复：性质匹配前剥离
   「产品续签/服务续签」目录标签；续约词补「续保」（890821 真凭证）。

6 单性质分类终验（全对）：890821/890834/890910=renewal，890777/890839/**890928**=new。
890928 在线复验：R4=代理商两级结构核查（**新签**，成都骤驰→四川省总工会，三重信号印证），
省医保局项目消失，不再要求核对原合同号。

- 新增单测 9–13（锚点纯地名剔除、跨法人不召回、产品标签不判续约、续保真凭证判续约、主表续约词）。
- 本任务相关全套：**533 passed, 2 skipped**（另见下方第 8 节：2 个失败为别会话写回 WIP，非本任务）。
- 三单最终在线复跑（tmp/oa-approval-20261206-final）：890839/890910 结论零副作用，890928 三处全对。

## 8. 已隔离的非本任务失败（不处理、仅留证）

全量出现 2 个失败：`test_oa_approval_log.py::test_oa_connector_real_write_rejected`、
`test_oa_writeback_capability.py::test_full_dry_run_chain_records_simulated_confirmed_effect`。
经 git 核实属**别的会话未提交 WIP**（`contract_review/ontology_bridge/oa_connector.py` 已改、
`write_endpoint.py` 与 `test_oa_writeback_capability.py` 为未跟踪新文件）：新冻结消息串
「P4.2 未闭合」与旧测试期望串「P4.2 写端点契约未闭合」不一致的半成品。与本任务
（services/oa/enhance 合同核查）无 import 交集，按「不碰并行会话 WIP」红线未改动，交还原会话收口。
