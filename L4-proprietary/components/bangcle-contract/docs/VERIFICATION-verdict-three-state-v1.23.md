# VERIFICATION · 审批判级三态化 v1.23

- 日期：2026-12-15
- 设计：DESIGN-INCREMENT-verdict-three-state-v1.23.md
- 触发：Rex「你之前的审批建议不合格」——12-14 六单 AI 建议 6 单退回、人工实批 5 批准 1 退回。

## 1. 验收结果

### 1.1 六单重放（当前代码，硬门槛）✅ 6/6 与人工裁决方向一致

| OA单 | v1.22 建议 | v1.23 建议 | 人工实批 | 判定 |
|---|---|---|---|---|
| 892520 | 同意 | 同意 | 批准·无异议 | ✅ |
| 892522 | 退回补充 | 退回补充 | 退回（占位/质保/签字人） | ✅ 方向一致 |
| 892521 | 退回补充（待人工复核） | **同意** | 批准（澄清增购） | ✅ 修复 |
| 892523 | 退回补充（待人工复核） | **同意** | 批准（附条件问邮箱） | ✅ 修复 |
| 892526 | 退回补充（待人工复核） | **同意** | 批准（注提前实施已交付） | ✅ 修复 |
| 892554 | 退回补充（待人工复核） | **同意** | 批准 | ✅ 修复 |

### 1.2 意见句覆盖人工关注点（892523/892526 验收邮箱、892521/892522 占位符）
- 892523 意见句：`无异议。请业务确认以下核实项：· 验收回执邮箱 jiuqian@picopi.cn、op@picopi.cn 域归属与可达性请业务确认`——正对人工任立民问的同一邮箱。
- 892522 仍退回（block 存在），理由含占位符/签字人（G5 规则已命中）。

### 1.3 单测
- 新增 `test_verdict_three_state_v123.py` 17 用例（三态 / lineage 收窄 / note 层同源 / 核实 warn 收敛）。
- 全量 661 passed / 10 skipped（更新 6 处旧契约断言，理由记录于测试注释）。

## 2. 根因与修复（如实）

| 根因 | 修复 |
|---|---|
| derive_verdict：有任一 manual（有原文时=抽取漏检）→ 退回补充（待人工复核） | 有原文 manual → 同意；仅无原文 manual → 退回补充（待原文） |
| render_remark `_ln_hard`：level∈{异常,人工} 即抬升 | 收窄为 level=异常 且非豁免 kind（renewal_gap 等保留 v1.7 不抬升决策） |
| note_types.verdict_hits `hard` / `substantive_manual` 同源偏保守 | 同步收窄：仅异常抑制无异议；仅「合同原文未提供」manual 抑制 |
| 意见句裸「无异议」与核实 warn 脱节 | 无 block 有核实 warn → 「无异议。请业务确认以下核实项：…」 |

## 3. 改动

- `services/oa/enhance/remark.py`：derive_verdict 三态；两处 lineage 抬升收窄（render_remark + _human_opinion_legacy）；核实 warn 收敛；manual 渲染标题「待系统核实项（非合同缺陷，不阻断）」；R4 人工项总注。
- `services/oa/enhance/note_types.py`：verdict_hits hard 收窄；substantive_manual 语义反转。
- `tests/unit/test_verdict_three_state_v123.py` 新增；6 处旧断言更新。

## 4. 遗留（如实，下一增量）

- **892522 退回理由精确性**：当前 block 仍含「未见甲方官方邮箱」（对「以采购单为准」类框架合同的误报形态）；人工实际退的是占位符/质保期/验收签字人。G5 命中率与 party_a_email 误报需单独复核（设计 §6 已划出，不混入本次）。
- **note 层与 warn 层脱节**：验收邮箱/占位符是 warn，无对应 note_type（本轮以意见句收敛覆盖，未建 note_type 映射）。
- 12-14 六单审批链 raw 未落盘，history 重放受限（v1.22 已记录）。
