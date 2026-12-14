# VERIFICATION · G3 提前实施追认任务级强锚点补召回 v1.17

- 日期：2026-12-14
- 设计：DESIGN-INCREMENT-advance-retro-task-anchor-v1.17.md
- 金标准：human-review-gap-20261214.md G3（892526，任立民注「提前实施 SSXM-2026-1130-3238（已交付）」）

## 1. 真实根因（实测 ONES 取证，修正 gap 文档旧判断）

gap 文档称「只在未填原合同号时才扫提前实施」。实测复核：当前代码续约/补充分支已
**无条件**调 `_adv_retroactive_check`。真实漏因是**代理商项目的最终用户归属只在任务级**：

- 3238 项目名「广西塔易信息技术有限公司-鸿蒙next-提前实施…」——不含最终用户「国海证券」。
- 最终用户全称出现在任务 **401544** 名「【云端】国海证券股份有限公司-鸿蒙next应用加固-license授权」
  及 descriptionText「客户名称：国海证券股份有限公司」，license `2026-11-30 ~ 2027-02-28`。
- 既有两条召回都只看项目名：
  - `_adv_retroactive_check` 仅 `search_projects(probes)`（项目名检索）；
  - `_candidate_projects_by_name` 最终用户硬锚点仅比对项目名 → 双双误杀。

## 2. 验收结果

| 项 | 结果 | 证据 |
|---|---|---|
| 892526 无条件追认路径命中 3238 | ✅ | 真实 ONES：`adv_retroactive` 关注级，授权区间 2026-11-30~2027-02-28 |
| 3238 经任务名全称强锚点补召回 | ✅ | `_candidate_projects_by_name` 含 3238，is_advance=True |
| 候选零跨客户放宽 | ✅ | 27 个候选逐一校验项目名/任务名均含「国海证券」证据 |
| 已完成提前实施不噪音 | ✅ | 3145/3009 已完成，仅 3238 进行中报出 |
| 892520/892521/892523 无新增误报 | ✅ | 真实 ONES 端到端，3 单提前实施 findings=0 |
| 890717 probes 通道保留 | ✅ | 单测 test_v117_adv_retroactive_probes_channel_preserved |
| 短锚点防放宽 | ✅ | 单测：仅 2 字短词/通道B无任务证据 → 不召回 |
| 单测 | ✅ | lineage 27 passed（新增 5）；相关套件 78 passed / 1 skipped |

## 3. 改动

- `services/oa/enhance/lineage.py`
  - `_candidate_projects_by_name`：`_consider` 增 `task_anchor_text`；任务级通道 A
    用命中任务名+客户字段做**全称/前4字强锚点**补召回；通道 B（项目级）零放宽。
  - `_adv_retroactive_check`：重构为通道1（probes 项目级，保留）+ 通道2（任务级
    最终用户强锚点，新增）合并，按编号新近度统一产出，去重，最多 3 个；evidence
    注明召回依据与证据任务。
- `tests/unit/test_lineage.py`：+5 用例（任务锚点召回/短锚点不放宽/通道B严格/
  无条件追认命中 3238/probes 通道保留）。

## 4. 安全边界

- 强锚点只认最终用户全称或去括号前 4 字，不接受 2/3 字短词 → 不引入跨客户召回。
- 仅改候选召回；输出仍为「追认候选，需人工确认」关注级，不自动下结论。
- 零新增 ONES 请求：复用 locate_projects_by_name 已返回任务；不改空档判定与原合同主链。
