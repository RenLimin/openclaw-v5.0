# VERIFICATION · G7 R1b 历史交付产品族关联度分级 v1.19

- 日期：2026-12-14
- 设计：DESIGN-INCREMENT-r1b-product-family-filter-v1.19.md
- 金标准：human-review-gap-20261214.md G7（892520/892523/892521 伪关注，系统性偏保守推手）

## 1. 验收结果

| 项 | 结果 | 证据 |
|---|---|---|
| 892523 异族噪音降级 | ✅ | 真实 ONES：iOS V4.0（异族）→ 提示「非本单阻断依据」；风险评估（无法归族）→ 关注+「待确认」 |
| 892520 同族相关保持 | ✅ | 真实 ONES：本单 Android V7.0 + 历史 Android → 保持关注（不误降） |
| 归不到族宁保守 | ✅ | 单测 test_v119_no_family_keeps_level_with_note：保持原级+标注 |
| 老调用方无分级 | ✅ | 单测 test_v119_no_product_codes_no_downgrade：未传产品→行为同旧版 |
| verdict 优先级修正 | ✅ | 异常>关注>提示>正常；提示级可审计 |
| remark 提示级渲染 | ✅ | 新增「提示」分支，含风险点明细 |
| 全量回归 | ✅ | test_r1b_product_family_v119（4）+ test_contract_intelligence（20）= 24 passed |

## 2. 改动

- `history_delivery.py`：`check_history_delivery` 增 `product_codes`/`product_names`
  参数；issue 组装时用 product_family 归族比对——异族降「提示」+标注、
  归不到族保持原级+「待确认」；verdict 聚合补「提示」档。
- `runner.py`：R1b 调用传入 `form.product_codes` + items product_name。
- `remark.py`：新增 hdv=「提示」渲染分支。
- `tests/unit/test_r1b_product_family_v119.py`：4 用例。

## 3. 安全边界

- **不删除任何 issue**：异族仅降级为提示，仍进 issues/备注，历史异常可见可审计。
- 归不到族不降级（标注待确认），宁保守不掩盖。
- 产品族配置与 v1.16 行级 diff 共用（product_family_map.yaml 单点维护）。
- 仅改 R1b 输出分级；R1/R2/R4 判定不动；零新增 ONES 请求。
