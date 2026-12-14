# VERIFICATION · R4 行级续约/增购 diff + 授权区间解析加固 v1.16

- 日期：2026-12-14
- 设计：DESIGN-INCREMENT-lineage-rowdiff-license-parse-v1.16.md
- 基线：DESIGN-DETAIL-contract-lineage-r4-v1.0

## 1. 验收结果总览

| 验收项 | 结果 | 证据 |
|---|---|---|
| G4a 4014「时间：」前缀 + 唯一区间兜底 | ✅ | 真实 ONES：`license_period(4014 tasks) = 2026-01-01 ~ 2026-12-31`（任务344070，修复前空） |
| G4b 任务计划日期第三来源（跨度≥30天） | ✅ | 单测 plan_span_year/plan_span_min_30days；现场部署单日 2026-04-13 不采纳 |
| G4 回归锚点 4066/3238 不变 | ✅ | 真实 ONES 逐字符相等 |
| G4 4140/3490 真未录 → fail-closed 转人工 | ✅ | 真实 ONES 仍空；finding 消息增强「已尝试描述+计划日期」 |
| G2 892521 金标准行级 diff | ✅ | Android→续约、H5→增购，关注级 `renewal_row_diff`（真实单据端到端） |
| G2 纯续约无噪音 | ✅ | 892523（纯 Android）无 row_diff finding；892520（双 Android 行）无 |
| G2 unknown 转人工不硬判 | ✅ | 单测 orig_tasks_empty_unknown → `renewal_row_diff_unknown` 人工级 |
| G2 配置开关可回退 | ✅ | 单测 disabled → 无 finding |
| 全量回归 | ✅ | `tests/unit` 596 passed / 2 failed（两失败为基线红：P4.2 写端点文案、C5 企微探测，stash 验证与本次无关） |

## 2. 单元测试

- `tests/unit/test_license_period.py`：20 旧 + 12 新（v116）＝ 32 passed
- `tests/unit/test_lineage.py`：17 旧 + 5 新（v116 rowdiff）＝ 22 passed

## 3. 真实单据端到端（ONES 实时只读，2026-12-14）

```
892521 续约 原XSZS2512301169 → 4140
  [关注/renewal_row_diff] H5应用加固软件V3.3(H5应用加固) → 增购；
                          Android应用加固软件V7.0 → 续约（证据任务346266/346789/346181…）
  [人工/original_license_date_missing] 4140 描述/计划日期均无（真未录，如实转人工）
892523 续约 原XSZS2512221095 → 4014
  [关注/renewal_gap] 原授权至2026-12-31、新合同2027-01-01起、空档0天   ← G4a 修复使空档计算恢复
892526 续约 原XSZS2511100884 → 3490  无回归，保留代理商两级/授权缺失人工
892520 续约 原XSZS2512091015 → 4066  空档0天不变；双 Android 行无 row_diff 噪音
```

## 4. 金标准对照（人工 vs 引擎）

- 892521：人工退回点＝「安卓为续约、H5为增购」→ **引擎现在逐行输出同结论（关注级）** ✅
- 892523：人工批准前唯一保留项＝「确认甲方邮箱可回验收邮件」（G1，P2 另案）→
  引擎的空档 0 天计算本次修复，G1 不属本增量范围 ✅
- 4140/3490 授权「至 27.04.30」为人工线下口径，ONES GraphQL 可见字段无此数据 → 引擎如实转人工，
  **不编造**；推动 ONES 录入口径治理为另案。

## 5. 改动文件

- `L4-proprietary/skills/ones-browser-export/scripts/oa_workflow_ones.py`（权威源：
  project_tasks 增 plan 日期字段；前缀表+兜底；license_period 三来源）
- `L4-proprietary/components/bangcle-contract/services/oa/enhance/ones_client.py`（薄封装随源，无代码改动）
- `…/services/oa/enhance/lineage.py`（新增 `_renewal_row_diff`；续约/补充协议接入；
  license 缺失 finding 消息增强）
- `…/services/oa/enhance/product_family.py`（新增：配置驱动的族归一，不触网）
- `…/config/product_family_map.yaml`（新增：SP 编码前缀表 + ONES 任务名正则表，源自 product-kb 54 条产品 family）
- `tests/unit/test_license_period.py`、`tests/unit/test_lineage.py`

## 6. 门禁口径

- ONES 调用次数：行级 diff 复用 lineage 已加载的 tasks，**零新增请求**。
- 只读边界：全程无 OA/ONES 写操作；无对外副作用。
- 回滚：`config/product_family_map.yaml` `enabled: false` 一键关闭行级 diff；license_period 改动在权威源单文件，可独立回退。
