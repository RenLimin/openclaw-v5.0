# DESIGN INCREMENT · OA 757 合同审批校准 v1.9 — 代理商两级核查结构化信号 + 门控解耦

- 日期：2026-12-06
- 基线：DESIGN-DETAIL-contract-approval-calibration-v1.8.md（C5 代理商转售两级核查）
- 性质：v1.8 已批准能力的**缺陷收口**（不新增资产/组件，追认制），由两单当前在批单实证驱动

## 1. 背景：两单在批实证（2026-12-06 当前 757 待办）

| 单据 | OA 表单（结构化） | 合同附件文件名 | v1.8 引擎两级核查 |
|---|---|---|---|
| 890839 | 甲方类型=代理商(value=2)；合同甲方=可信云科技；最终用户=**元鼎智能**；新签 | `元鼎智能-安全服务销售合同.doc`（**用最终用户命名**） | ❌ 未触发 |
| 890910 | 甲方类型=代理商(value=2)；合同甲方=鋆樊智辰；最终用户=**华闻期货**；续约 XSZS2411120906 | `华闻合同 1204(1).docx`（**用最终用户命名**） | ❌ 未触发 |

两份合同**正文均只写代理商甲方、无最终用户字样**（clauses json 实测：890839 仅「可信云」、890910 仅「鋆樊」），
是 C5 必须覆盖的「授权链路 + 两级验收」场景；但引擎 findings 为空。

## 2. 根因（两层）

1. **信号源不可靠**：`lineage._agent_resale_checks` 仅以「合同**文件名/甲方字符串**是否含最终用户品牌」
   判定直签 vs 转售。销售常把附件按最终用户命名（元鼎/华闻），导致 `core in name → return False` 误判直签。
   OA 表单 maindata **`field27999`（fieldname `jflx`，甲方类型，htmltype=5）= "2"** 才是结构化权威信号。
2. **门控过窄**：两级核查只在两处被调用——
   - `_fallback_renewal_by_name` 内 `hit=True`（续约且反查命中前序项目）；
   - 主入口 `nature == renewal` **且 ONES 反查到原项目之后**。
   新签（890839）在最前面 `NATURE_NEW` 分支直接 return；续约但原合同 ONES 查无（890910）在
   `original_project_not_found` / `projects 为空` 分支提前 return。两级结构核查本应针对**当前合同本身**，
   与「续约/新签」「能否反查到原项目」均无关，门控耦合错误。

## 3. 黄金校准不回归（先验证，后编码）

实测 5 单 maindata `field27999.value`：

| 单据 | value | 业务事实 | C5 期望 |
|---|---|---|---|
| 890821（v1.8 黄金单） | **2** | 华讯渠道转售宁波通商 | 触发（与 v1.8 一致）|
| 890839 | **2** | 可信云→元鼎 | **新触发** |
| 890910 | **2** | 鋆樊→华闻 | **新触发** |
| 890834（v1.8 黄金单） | 0 | 东莞证券直签续约 | 不触发（与 v1.8 一致）|
| 890777（v1.8 黄金单） | 0 | 中宏人寿直签 | 不触发（与 v1.8 一致）|

value=「0」直签 / 「2」代理商（选择框 selectvalue）。结构化信号对黄金三单结论完全一致，仅补召回两单。

## 4. 方案

### A. oa_form.py：解析结构化甲方类型
- 新增常量 `F_PARTY_TYPE = "field27999"`（甲方类型 jflx）；`OrderForm` 增 `party_type: str = ""`（取值 "0"/"2"）。
- `_parse_main_fields` 取该字段**原始 value**（选择框取 value 而非 specialobj name，避免映射漂移）。
- to_dict 带出。

### B. lineage.py：信号增强 + 门控解耦
- `_agent_resale_checks` 增参 `party_type: str = ""`：
  - **`party_type == "2"`（OA 权威=代理商）→ 直接判代理转售**，不再被文件名含最终用户品牌短路；
  - 否则回退原文件名/甲方字符串启发（保留 v1.8 对缺字段旧单的兼容）。
- 在 `check_lineage` 主入口新增**统一两级结构核查**：性质判定后、原项目追溯的各 return 之前，
  当 `party_type=="2"`（或回退启发命中）时，无论新签/续约/原项目是否查无，都产出
  `agent_two_level_contract` + `agent_two_level_acceptance` 两条「关注」级只读提示。
- 移除 renewal-hit 路径里对它的重复耦合调用（统一由主入口执行，保证只产出一次）。

### C. remark.py：渲染解耦
- R4 区块当前仅在 `nature != "new"` 时渲染；两级提示是结构核查，新增：**只要 lineage.findings 含
  agent_two_level_*，新签也渲染该结构提示**（仍只读、关注级，不抬 verdict）。

## 5. 验收标准（先于编码）

新增 `tests/unit/test_approval_calibration_v19.py`：
1. `party_type="2"` 新签 form（890839 形态，文件名含最终用户品牌）→ findings 含两条 agent_two_level_*。
2. `party_type="2"` 续约但 ONES 原项目查无（890910 形态）→ 仍含两条 agent_two_level_*（不被提前 return 吞）。
3. `party_type="0"` 直签（890834/890777 形态）→ 不产出 agent_two_level_*。
4. 无 party_type 的旧单：回退文件名启发，890821 形态（文件名不含最终用户品牌）仍触发（v1.8 C 用例不回归）。
5. OrderForm 解析：构造 field27999 value="2" 的 maindata → party_type=="2"。
6. 全量单测不回归；v1.8 12 用例 + v1.7 verdict 不变。

**verdict 不自动改变**：两单为当前在批、无 Rex ground truth，两级提示为「关注/人工」级只读信息，
是否退回仍由人工裁定；不臆造 Rex 结论。

## 6. 边界

- 全程 OA 只读；不审批/退回/转发。
- 不启用云端多模态；合同字节不出本机。
- 仅采信 OA 结构化字段 + 保留旧启发回退；未取得 27999 全集文本映射时以 value「2」为代理商判据（5 单实测）。

## 7. 增补（owner 反馈）：OA 流程标题必须人读可见

owner 反馈「单号（890839/890910）无法直接理解，要明确是哪个流程（标题）」。
根因：`--requestid` 直跑时 orchestrator 构造 `TodoItem(request_name="")`，而 OA 流程标题
（如「销售合同审核流程-曾铭-2026-12-04」）其实已由 capture 落盘在 `meta.json.title`，只是没接入报告。

修法（纯显示层，fail-open）：
- `oa_form.OrderForm` 增 `request_title`，`parse_order_form` best-effort 读 `meta.json.title`（缺失不 fail）；
- `remark.render_remark` 抬头在【审批建议】下加「流程：<标题>（OA 单号 <rid>）」；
- orchestrator 用解析到的标题回填空 `TodoItem.request_name`（summary todos 不再空）；
- CLI 终端结果行由「• 890839」改为「• <流程标题>（890839）」。
- 新增 2 个单测（抬头渲染 / to_dict）；全量 550 passed。
