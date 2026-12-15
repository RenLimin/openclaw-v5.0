# 设计增量 · 人工意见闭环比对（AI 建议 vs 人工裁决 gap 报告）v1.22

- 日期：2026-12-15
- 基线：
  - services/oa/approval_log.py → build_approval_chain / normalize_approval_chain（审批链归一化，纯函数可黄金夹具重放）
  - services/oa/enhance/note_types.py → build_note_types（AI 核查产物 → 22 类型/7 域 对齐人工金标准）
  - services/oa/enhance/remark.py → render_remark（输出 remark.md）
- 金标准：human-review-gap-20261214.md（2026-12-14 批次 6 单，人工裁决 vs AI 建议的 5 类能力差异 G1–G7）
- 目标：把 12-14 那次「我手工做的一次性 gap 分析」固化为**可重复资产**

## 1. 问题（实测取证）

12-14 人工审核 6 单后，AI 与人工的差异分析是**手工一次性**的：
- 读取审批链（ApprovalLogReader 实时）→ 我人工对比 → 写 human-review-gap 报告
- 无代码、无测试、无 CLI，无法在下一批合同上自动复跑

而基础都已具备：审批链归一化（approval_log.py）、AI 类型体系（note_types.py）、
remark 产物（remark.py）——缺的是把它们**串成一条比对管线**并产出 gap 报告。

## 2. 方案（纯函数比对管线，黄金夹具重放，零外部依赖）

新增 `services/oa/enhance/human_verdict.py` + CLI 子命令 `oa-gap`：

### 2.1 输入（三源）
1. **审批链**（人工侧）：`normalize_approval_chain(raw)` 归一化 entries：
   - 每个 entry 的 operator / node / action / opinion / opinion_images
   - 提取「人工裁决」：按 node 过滤评审/经理节点（_REVIEW_NODES 复用 note_types）
   - 从 opinion 文本 + 图片侧car 归一化出人工关注类型（`classify_human_opinion`）
2. **AI 建议**（AI 侧）：`build_note_types(form, body_fields, checks, ...)` 的 22 类型命中
   - 或直接读已产出的 remark.md / approval-summary.json（避免重跑管线）
3. **裁决结果**：`approval_chain.tx_status` + 各 entry action（批准/退回/补充说明）

### 2.2 比对逻辑（纯函数，逐单产出）
```
for each entry in chain_entries(评审/经理节点):
    human_focus = classify_human_opinion(entry)          # 人工关注类型（复用 note_type 字典）
    ai_hits = build_note_types(...)                      # AI 命中类型
    gap = compare(human_focus, ai_hits):
        - matched      人工关注的类型 AI 也报了 → ✅ 对齐
        - ai_missed    AI 没报但人工报了 → ❌ 漏报（gap，核心价值）
        - ai_false     AI 报了但人工没关注 → ⚠️ 噪音/偏保守（G7 类）
        - ai_over     AI 报的更细但方向一致 → 信息更全（正向）
```
- `classify_human_opinion`：复用 note_types 的 NOTE_TYPE 字典做关键词命中，
  opinion 文本 → 类型；**映射表与 note_types 同一份字典**，不另造
- 图片侧car（opinion_images 已落盘的 OCR 文本）同样进 classify

### 2.3 输出（markdown gap 报告，对齐 12-14 报告结构）
```
# 人工意见闭环比对 · {batch}（{date}）
| OA单 | 人工裁决 | AI建议 | 对齐 | 漏报 | 噪音 |
| 明细 per 单：
  - 人工意见原文（截断）
  - AI 已报 ✅ / AI 漏报 ❌（类型 + 依据）/ AI 噪音 ⚠️
| 汇总：漏报 TOP 类型 / 噪音 TOP 类型（→ 下一轮规则校准输入）
```

### 2.4 CLI
```
contractctl.py oa-gap --raw-dir <审批链raw目录> --ai-dir <approval-summary目录> [--out <md>]
```
- `--raw-dir`：含 normalize_approval_chain 可吃的 raw（黄金夹具或 _capture 落盘）
- 失败语义：审批链缺失/空 → 报错不伪造（复用 ApprovalLogUnavailable）

## 3. 安全边界

- **零写回**：只读审批链 raw + AI 产物，产出报告，不写 OA/ONES
- 纯函数比对，黄金夹具重放（无浏览器、无网络）
- `classify_human_opinion` 的映射字典与 note_types 同源，防漂移
- 不伪造人工裁决：无评审节点意见 → 该单跳过并标注「无人工意见」

## 4. 验收标准（单测）

1. 黄金夹具（12-14 六单）重放：892523 人工「请确认甲方邮箱」→ 映射
   `acceptance_email_deemed` 类，AI 未报 → **漏报 gap**（与 12-14 报告 G1 一致）
2. 892522 人工退回 3 点（使用期限/质保期/签字人）→ 命中占位符/签字人类 → AI 已报 → 对齐
3. 892520 人工无异议 vs AI 报 R1b 关注 → **噪音 gap**（与 G7 一致）
4. 无人工意见的单 → 跳过标注，不伪造
5. 同源字典断言：classify 与 note_types 用同一 NOTE_TYPE 表

## 5. 关联

- 复用：note_types.NOTE_TYPE 字典、_REVIEW_NODES、normalize_approval_chain、
  ApprovalLogUnavailable、remark 产物格式
- 不新增外部依赖；不新增调度（on_demand，批次后人工触发）
