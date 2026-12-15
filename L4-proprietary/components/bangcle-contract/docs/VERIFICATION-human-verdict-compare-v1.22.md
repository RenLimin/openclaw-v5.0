# VERIFICATION · 人工意见闭环比对 v1.22

- 日期：2026-12-15
- 设计：DESIGN-INCREMENT-human-verdict-compare-v1.22.md
- 金标准：human-review-gap-20261214.md（2026-12-14 六单人工裁决 vs AI 建议）

## 1. 验收结果

| 项 | 结果 | 证据 |
|---|---|---|
| 黄金夹具重放（892523 邮箱） | ✅ | CLI 端到端：审批链 raw → 人工「请确认验收邮箱」→ `ai_missed` 漏报（与 12-14 G1 一致） |
| 892522 占位/签字人 | ✅ | 单测：人工退回 3 点 → `placeholder_blanks`/`signer_identity` 命中，AI 已报 → matched |
| 892520 无异议 vs AI 噪音 | ✅ | 单测：人工无异议、AI 报 R1b 关注 → `ai_false`（G7 噪音语义） |
| 无人工意见跳过 | ✅ | 单测：无评审节点 → `no_human`，不伪造 |
| 图片侧car 并入 | ✅ | 单测：opinion_images OCR 文本并入命中 `signer_identity` |
| 类型同源防漂移 | ✅ | 单测：human_verdict 9 个既有类型名全部出现在 note_types.py |
| 全量回归 | ✅ | 643 passed / 10 skipped（新增 18 项） |

## 2. 边界（关键设计决策）

- **零写回**：只读审批链 raw + AI 产物（approval-summary.json），产出报告，不写 OA/ONES。
- **纯函数可重放**：classify / compare / render 全部纯函数，黄金夹具单测覆盖，不触网不启浏览器。
- **不伪造人工裁决**：无评审节点意见 → `no_human` 跳过标注；人工意见无关键词命中 → 不产生关注点。
- **关键词表与既有类型同源**：既有 9 类型名与 note_types.py 逐一断言一致（防漂移）；G5 三类型对应 checks.py 核查名。
- **不新增调度**：on_demand，批次审核后人工触发（与 oa-approval 同）。

## 3. 改动

- `services/oa/enhance/human_verdict.py`：新增模块（classify_human_opinion /
  extract_human_focuses / compare_verdict / render_gap_report / run_batch_compare）。
- `cli/contractctl.py`：新增 `oa-gap` 子命令。
- `tests/unit/test_human_verdict_v122.py`：新增 18 用例。

## 4. 遗留（如实）

- 12-14 六单审批链 raw 未落盘（当时实时读取），故无法对历史六单做全量重放——
  已用黄金意见文本构造夹具覆盖语义；下一批起审批链 raw 落盘即可全量复跑。
- 增购/续约判定（892521 人工澄清）未列入关键词表——行级 diff 已由 R4 lineage
  承担（G2 已修），关键词表只收「意见文本可自证」的类型，避免过拟合。
