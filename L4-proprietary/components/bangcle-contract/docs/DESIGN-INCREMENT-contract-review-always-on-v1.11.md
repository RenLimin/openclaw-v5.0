# DESIGN INCREMENT · 步骤7 条款拆解/风险点「有原文即解析」v1.11

- 日期：2026-12-09
- 基线：DESIGN-DETAIL-contract-approval-calibration-v1.8（v1.8 限「仅正式合同」）
- 性质：**核查范围放宽**（不新增规则，不改变 verdict 推导；附件类型仍用于 fixed_checks 豁免与备注标注）
- 驱动：Rex 2026-12-09 明令——「步骤7 重新声明：也需要按照正式合同解析的方式，进行拆解和风险点分析」

## 1. 需求与现状差距

| 现状（v1.8） | 要求（v1.11） |
|---|---|
| `4c) 仅正式合同才做条款拆解+风险点`：续约确认函/邮件代合同/其他附件**跳过**拆解 | **只要有原文就按正式合同方式拆解+风险点** |
| remark `contract_text = bool(ctext) and kind==contract`：非正式合同不显示条款风险段 | 有原文即显示条款拆解+风险点段 |

v1.8 限制的初衷（890834 续约邮件/890777 邮件代合同不被刷假 high、避免误判「原文缺失」）
由 **fixed_checks 的 `non_contract_kind` 豁免**承接（授权邮箱/最终用户表/版本一致对非正式合同豁免），
条款拆解与风险点**不受影响**——拆解的是原文事实，不因附件形态改变。

## 2. 方案（两处条件放宽）

```python
# orchestrator.py 4c
# 旧：if ctext and _kind.is_contract:
# 新：if ctext:          # 有原文即拆解；附件类型仅影响 fixed_checks 豁免
    _amend_mode = _nature == "amendment"
    cr = _build_contract_review(ctext, amendment_mode=_amend_mode)

# remark.py render_remark 调用处
# 旧：contract_text=bool(ctext) and res.attachment_kind.get("kind") == "contract"
# 新：contract_text=bool(ctext)   # 有原文即显示条款风险段（manual 文案「已有原文未检索到」语义正确）
```

## 3. 验收标准

1. 续约确认函（renewal_confirmation）原文存在 → `contract-review-<rid>.md` 生成、clauses 落盘、risk_points 非空
2. 邮件代合同（email_as_contract）原文存在 → 同上
3. fixed_checks 豁免不变（非正式合同授权邮箱/最终用户表/版本一致仍豁免，不误报缺失）
4. verdict 推导不变（附件类型不抬升/不压低）
5. 新增 2 单测：非正式合同有原文 → clauses/risk_points 产出；无原文 → 仍无拆解（转人工路径不变）
6. 全量回归无新增失败；fail-closed 门禁 PASS

## 4. 边界

- 附件类型仍写进 remark（`附件类型=续约确认函`），标注形态但不阻断拆解
- 非正式合同的条款拆解结果在备注里正常展示（条款缺失/风险点照实），
  由人工按附件形态解读（不自动改 verdict）
- 全程只读
