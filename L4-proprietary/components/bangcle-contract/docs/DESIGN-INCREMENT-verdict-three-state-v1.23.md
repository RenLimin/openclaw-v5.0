# 设计增量 · 审批判级三态化（机器缺口不得转嫁给申请人）v1.23

- 日期：2026-12-15
- 触发：Rex 2026-12-15「你之前的审批建议不合格」。用**当前代码**（G1–G7 修完后）
  离线重放 12-14 六单，仍 4/6 误判退回，人工实批为 5 批准 / 1 退回。
- 结论：问题不在功能缺失，在**判级哲学**——把「机器没能自动核实」当成「合同有缺陷」，
  以「退回补充（需申请人关闭重提）」形式转嫁给了无法补该数据的申请人。

## 1. 实测取证（当前代码离线重放，ONES 侧用 12-14 快照，form/body/checks/合同实时重算）

| OA单 | 当前建议 | 人工实批 | 判定 | 顶成退回的直接原因 |
|---|---|---|---|---|
| 892520 | 同意 | 批准·无异议 | ✅ | — |
| 892522 | 退回补充 | 退回 | ✅方向 | checks 有 block（但理由错配，见 §6 遗留） |
| 892521 | 退回补充（待人工复核） | 批准 | ❌ | manual「最终用户信息表未检索到」+ lineage original_license_date_missing(人工) |
| 892523 | 退回补充（待人工复核） | 批准(附条件问邮箱) | ❌ | lineage original_license_date_missing(人工)（checks 已无 manual） |
| 892526 | 退回补充（待人工复核） | 批准(注提前实施已交付) | ❌ | manual 抽取漏检 + original_license_date_missing(人工) |
| 892554 | 退回补充（待人工复核） | 批准 | ❌ | manual「最终用户信息表未检索到」 |

## 2. 根因（三处判级代码，同一错误）

1. `remark.derive_verdict`：`有任一 manual → 退回补充（待人工复核/待原文）`。
   有合同原文时的 manual 只有两类——`party_a_email`「未检索到甲方授权邮箱条款」、
   `end_user_table`「未检索到最终用户信息表条款」——都是**抽取召回失败**，不是合同缺条款。
2. `render_remark` 的 `_ln_hard`：`level∈{异常,人工}` 即抬升 verdict 为退回。
   但逐一审视 lineage 全部 9 个 `level=人工` kind，**无一是申请人能补的合同缺陷**：
   - original_license_date_missing（ONES 无授权结束日，G4 数据缺口）
   - new_service_start_missing（起算日解析不到）
   - original_project_not_found（填了号 ONES 反查无项目）
   - amend_chain_unavailable / cross_agent_unavailable（检索失败）
   - renewal_row_diff_unknown（产品族识别不了）
   - service_period_proof（ONES 无日期可佐证）
   - framework_consistency / cross_agent_manual / original_contract_missing
     （需人工线下核对/澄清，非关闭重提能解决）
3. `note_types.verdict_hits` 的 `hard`（含 level=人工）与 `build_note_types.substantive_manual`
   （含「有原文的抽取漏检 manual」）抑制了 `verdict_no_objection`，与 remark 层不同源却同向偏保守。

## 3. 新判级契约（三态）

| 态 | 触发 | 结论 | 处置 |
|---|---|---|---|
| ① 真·合同实质缺陷 | checks/note 的 **block**（规则能在合同文本举证）；终止 `abnormal_report`(level=异常)；A2 已交付已验收仍续约/终止 | 退回补充 / 不同意 | 列退回项，必附合同证据 |
| ② 申请人须补材料 | **无合同原文**（附件都没给，manual 文案含「合同原文未提供」） | 退回补充（待原文） | 请补合同附件 |
| ③ 机器/数据核实缺口 + 一切关注提示 | 有原文的抽取漏检 manual；lineage level=人工 / 关注 / 提示（含 renewal_origin_name_fallback） | **同意** | 正文单列「待系统/业务核实项（非合同缺陷，不构成退回理由）」 |

Rex 拍板口径：**A**——第③态结论直接给「同意」，不制造中性假退回。

## 4. 精确改动

### 4.1 `remark.py :: derive_verdict`
```python
if any(c.level == "block" for c in checks):
    return "退回补充"
if not contract_text and any(c.level == "manual" for c in checks):
    return "退回补充（待原文）"
return "同意"
# 删除：有原文 + manual → 待人工复核
```

### 4.2 `remark.py :: render_remark` lineage 抬升收窄
- `_ln_hard` 由 `level in ("异常","人工")` 收窄为 `level == "异常"`（仅 abnormal_report 真实异常任务保留；终止场景双保险）。
- 删除 `_ln_review_kinds`（renewal_origin_name_fallback）对 verdict 的抬升——名称反查不确定=系统不确定，正文提示即可。
- `_ln_need_review = bool(_ln_hard)`。

### 4.3 `note_types.py` 同源收窄
- `verdict_hits` 的 `hard`：`level in ("异常","人工")` → `level == "异常"`。
- `build_note_types.substantive_manual`：反转语义，仅「合同原文未提供」manual
  抑制无异议（与 derive_verdict 待原文态对齐）；有原文的抽取漏检 manual 不再抑制。
  ```python
  substantive_manual = any(
      c.level == "manual" and "合同原文未提供" in c.message for c in checks)
  ```

### 4.4 文案（不伪造、不吓人）
- 有原文 manual 渲染区标题改为：`待系统核实项（已有原文但机器未检索到，非合同缺陷，不阻断）`。
- R4 段当存在 level=人工 finding 时追加总注：`以下为系统未能从 ONES 自动核实/需业务线下确认项，非合同退回理由。`

## 5. 验收

- **六单重放（黄金，硬门槛）**：892520/892521/892523/892526/892554 = 同意；
  892522 = 退回补充。即 5 批准对齐 + 1 退回对齐，建议结论 6/6 与人工裁决方向一致。
- 单测：
  1. 有原文 + 仅抽取漏检 manual → derive_verdict=同意（旧=待人工复核）。
  2. 无原文 + manual → 仍「退回补充（待原文）」（不回退）。
  3. block 存在 → 退回补充（不回退）。
  4. lineage 仅含 original_license_date_missing(人工) → 不抬升，verdict=同意。
  5. lineage 含 abnormal_report(异常，终止) → 仍抬升。
  6. renewal_origin_name_fallback 单 finding → 同意（不再抬升）。
  7. note 层：有原文抽取漏检 manual → 允许 verdict_no_objection；无原文 manual → 抑制。
- 全量既有测试不回归（受影响旧断言同步改到新契约，逐条核心理由记录）。

## 6. 不在本次范围（如实记录）

- 892522 退回**理由精确性**：人工退的是占位符/质保期/验收签字人（G5 已加规则），
  当前 block 仍含「未见甲方官方邮箱」。判级修完后单独复核 G5 命中率与 party_a_email
  对「以采购单为准」类合同的误报，作为下一增量，不混入本次判级改造。

## 7. 安全/回滚

- 纯判级与文案改动，零写回、零外部调用；纯函数可黄金夹具重放。
- 回滚：还原 derive_verdict / 两处 hard 收窄 / substantive_manual 三处即可。
