# GAP-ASSESSMENT — 项目汇总资产 vs PRD/主设计（2026-12-23）

> 触发：owner 要求「收尾本轮任务，并重新评估项目汇总资产是否与设计文档以及业务需求一致」。
> 方法：以 PRD v1.0（13 功能/9 AC）对照**实际代码**逐项核查（非文档勾选）。

## 1. 核查结论（2026-12-23 16:49）

| PRD 要求 | 当时代码实证 | 状态 |
|---|---|---|
| F6 合同条款 9 维拆解（原文→范围/里程碑/验收/付款/质保/IP/违约/摘录） | N4 仅 11 行透传；build 只取台账「验收条件」单字段；scope.deliverables/clauseExtracts 全空 | ❌ 未达成 |
| F7 履约义务（IFRS15 五步 + 时段/时点法 + 分摊） | P3 从台账占位（单义务/point_in_time），未复用已建成的 ones_supplement | ❌ 未达成 |
| AC6 跨客户一致 / 全局编码 | P1 编号硬编码 `PROJ-2026-CCB-` | ❌ 必现 bug |
| AC3 golden 黄金基准回归 | 仅建行 202610 旧产物，台账升级+lineItems 后未回归 | ⚠ 过期 |
| F5/F8/F10/F11 六类产物 + 渲染 | 六类 IR 生成、md 渲染通 | ✅ 骨架级 |
| 血缘（F13/AC4） | 202611 台账升级后 LEDGER_URI 仍标 202610（已随 cd549ce 修复） | ✅ 已修 |

## 2. 处置（owner 2026-12-23 20:16 批准「继续全部执行」；定位=能力，不落盘数据）

| # | 建设 | 复用资产（不重复建设） | 落地 |
|---|---|---|---|
| 1 | **F6 条款接线** | L3 `contract-management.parse_contract`（29 维，v1.4） | `runner/clause_source.py`：合同全文 → CDI 九维薄映射；无原文 → None 不臆造 |
| 2 | **F7 义务接线** | bdms `ones_supplement`（obligations_from_items/classify_cdi_obligations 新增适配，复用 classify/recognize 规则） | N5 对每合同按 SKU 生成义务 + 收入方法判定（软件 95/5、时段/时点） |
| 3 | **P1 编号去 CCB** | — | `_customer_code()`：客户派生稳定码（hashlib，非内置 hash 随机盐） |
| 4 | **golden 回归固化** | 既有 `golden/ccb-2026/v1.0/` | `tests/test_golden_backward.py`：旧 IR 兼容加载/round-trip/渲染 |

## 3. 验证结果（真实数据，仅验证能力、不落盘）

- 目标合同 `XSZS2307110526`：F7 生成 **10 条义务**（按 SKU 分摊），合计 8,180,000 对账平；软件产品 95/5 判定正确；全量 22 合同 → 49 条义务
- F6：合同全文文本 → 九维条款映射（scope/acceptance/payment/ip/breach/clauseExtracts 原文摘录带血缘）；无原文（台账只有「验收条件」单字段）→ 回退台账字段 + warning，不臆造
- P1 编号：交行→CUST27075（确定性、跨客户唯一）
- golden：旧建行 IR 兼容加载/round-trip/渲染 3/3 通过
- 测试：CDI 22/22（17 旧+5 新）、bdms 17/17，零回归

## 4. 已知边界（能力如此设计，非缺陷）

1. **F6 的输入源**：当前 N4 无「合同全文」通道，条款增强只能消费台账验收条件原文。真正全文解析需接 OA 合同附件下载（clm-oa-recon 通道）——属新取数能力，本期未做（避免扩大范围）。
2. **付款分期金额**：L3 parser 给出定性（一次性/分期）但无数值拆分 → 保持台账保守映射（single 全额）+ needs_human，不臆造分期金额。
3. **P3 recognizedAmount**：保持台账归档口径，月度确收在 bdms `recognize_revenue` 侧（不混入 CDI 汇总）。
4. **无分项老合同**：lineItems=[]、P3 保留台账占位 + warning，不阻塞。
5. **交行 22 份中 XSZS200603217 分项不平（14.8 万≠106 万）**：needs_human 待人工核 OA 卡片，能力正确 fail-closed。

## 5. 后续建议（未列入本期，按 owner 优先级）

- OA 合同附件原文下载通道（clm-oa-recon）→ 让 F6 吃到真实全文
- 交行/建行双 golden 冻结
- 独立法人主体（香港分行/太平洋信用卡中心）分组策略
