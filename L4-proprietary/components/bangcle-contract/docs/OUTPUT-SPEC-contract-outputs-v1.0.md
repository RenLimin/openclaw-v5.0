# 本资产输出物规范 — 合同全文解析 · 合同审批备注信息（OUTPUT-SPEC）

| 项 | 值 |
|---|---|
| 文档 | OUTPUT-SPEC |
| 版本 | v1.2（2026-12-01 校准批次：新增 name_consistency / service_acceptance 检查；rule_set=L3-contract-management-v1.2） |
| 层级 | L4 专有业务层 |
| 组件编码 | bangcle-contract |
| 状态 | ✅ 规范已实现（对应实现：L3 risk-engine-v1.2 / L4 RULE_SET_VERSION v1.2） |
| 依据 | 实测生成代码 `report.py` / `remark.py` / `clause_extract.py` / `orchestrator.py` + ADR-035 应答契约门禁 |

> 适用范围：本组件所有面向 OA 审批与人工复核的产出。规范与代码一一对应，改动代码必须先改本规范。

---

## 0. 产物清单与落盘路径

| 产物 | 文件名模板 | 生成方 | 消费方 |
|---|---|---|---|
| 合同全文解析报告 | `contract-review-<requestid>.md` | `contract_review/report.py::build_markdown` | 人工复核、webchat 展示 |
| 条款拆解结构化数据 | `clauses-<requestid>.json` | `contract_review/clause_extract.py::extract_clauses` | 机器消费、回归校验 |
| 审批备注（可直接贴 OA） | `remark-<requestid>.md` | `services/oa/enhance/remark.py::render_remark` | OA 人工贴单 |
| 审批汇总 | `approval-summary.json` | `services/oa/enhance/orchestrator.py` | 台账、门禁 |

- 默认输出目录：`data/reports/`（CLI 可 `--out-dir` 覆盖）。
- 按 USER.md 沙箱会话规则：交付给用户时须落到宿主 workspace 可解析短路径（如 `tmp/oa-approval/<rid>/`），或走正文/附件投递。

---

## 1. 合同全文解析输出规范

### 1.1 `contract-review-<rid>.md` 章节结构（与 `build_markdown` 一一对应）

| 顺序 | 章节 | 内容 | 必需 |
|---|---|---|---|
| 0 | 报告头 | 合同引用/来源/生成时间/综合风险/产品满足度 | ✅ |
| 一 | 风险扫描 | 受控规则库命中的风险点表（级别/类别/法条/证据/建议） | ✅ |
| 二 | 产品/服务参照 | product-kb 匹配满足度表 | ✅ |
| — | 条款拆解 | `## 条款拆解`：类别/法条/摘要/问题/建议 表（`_clauses_table_md`） | 有原文时 |
| — | 风险点 | `## 风险点`：级别/状态/证据/建议 表 + 必备条款缺失表（`_risk_points_table_md`） | 有原文时 |
| 三 | 免责声明 | DISCLAIMER 常量 | ✅ |

> v1.11（2026-12-09 Rex 明令）：**只要有原文（含续约确认函/邮件代合同/其他附件），
> 一律按正式合同方式做条款拆解 + 风险点分析**（`contract-review-<rid>.md` 与
> `clauses-<rid>.json` 照常产出）。附件类型仅影响 fixed_checks 豁免与备注标注，
> 不再跳过拆解（v1.8「仅正式合同」限制废止）。无原文仍转人工，不产出拆解。

**证据回链铁律**（业界 CUAD/XBSTACK 共识 + ADR-035）：
- 每条风险点**必须**挂 `law`（仅来自 L3 受控库）+ `evidence`（原文片段，或明确写「未检出」）。
- 禁止无证据结论；禁止外造法条；法条一律回溯 L3 受控库。
- 条款缺失项必须带 `confirmation` 字段（已实现）：`confirmed_absent`（真缺）/ `extractor_missed`（疑似漏抽，转人工）+ `evidence`（原文证据）+ `matched`（命中方式）。

### 1.2 `clauses-<rid>.json` 数据契约（与 `extract_clauses` 返回值一致）

```json
{
  "request_id": "<rid>",
  "clauses": {
    "clauses": [
      {"category": "", "law": "", "summary": "", "original_text": "", "key_terms": {}, "issues": [], "suggestions": []}
    ],
    "missing_required": [{"category": "", "law": "", "description": "", "confirmation": "", "evidence": "", "matched": ""}],
    "unsupported_categories": [],
    "stats": {"categories_total": 0, "extracted": 0, "required_total": 0, "missing_required": 0}
  },
  "risk_points": {"points": [...], "overall_risk": "low", "summary": {...}, "rule_set_version": "..."},
  "degraded": [],
  "warnings": []
}
```

**诚实性规范**：
- 风险点 `source` 取值：`L3_CHECK_RULES`（受控规则）/ `L3_FORMAT_MISSED`（v1.14，版式不适配疑似漏抽）/ `CLAUSE_MISSING`（条款真缺，status=missing）/ `CLAUSE_MISSED`（疑似漏抽，status=warning，转人工，**不计**入缺失统计）。

> v1.14（2026-12-11，892403 实证）**非标准版式疑似漏抽保护**：
> 文本层抽取成功但结构化关键词未命中时（如叙述式「本服务合同由 A（客户）与 B（服务提供方）签订」、
> 价目表合计金额），L3 high 规则不得直接判 high fail。`risk_points` 在 L4 适配层计算
> 「合同存在性强信号」（标题词且正文≥300字 / ≥2组织主体 / 金额 / 签署盖章 / 日期，命中≥3）：
> - 强信号成立：high fail 降级 `level=low / status=warning / source=L3_FORMAT_MISSED`，
>   evidence 标注「合同存在强信号（命中 N/5…），疑似抽取器不适配版式，转人工核对」，
>   **不计 fail、不抬 overall**；`degraded` 追加 `EXTRACTOR_FORMAT_MISMATCH`，remark R3 行体现「疑似漏抽」。
> - 强证据不足（极简/空白合同）：维持原 high fail，**不借保护放水**。
> - 法条仍只来自 L3（`L3_FORMAT_MISSED` 仅改 level/status/source/evidence，不造法条）；L3 受控库不改。
>
> v1.14 **R4 弱信号抑制**：OA 甲方结构化名为空时，按合同性质分流——新签（nature=new）信号不足
> **不判转售**（禁止用合同名顶替名义方，892403）；续约/框架保留 v1.8 合同名启发（890821）。
> 甲方与我司同字号（如「梆梆」）判集团内部授权，finding kind=`intragroup_authorization`，
> 中性文案，不用「代理商/授权断裂」措辞（891787）。权威信号 `party_type=="2"` 不受影响。
- `degraded` 非空 = 数据源降级，输出必须显式标注，**不得**伪装为「无风险」。
- `unsupported_categories`（无提取器类别）**不参与缺失判定**，须随报告展示，供人工知晓覆盖盲区。
- 修复后：`missing_required` 每项必带 `confirmation`（`confirmed_absent` / `extractor_missed`）与 `evidence`。

---

## 2. 合同审批备注信息输出规范（`remark-<rid>.md`）

### 2.1 正文结构（与 `render_remark` 逐行对应，可直接贴 OA）

```
【审批建议】<退回补充 / 同意 / 退回补充（待原文）/ 退回补充（待人工复核）>
流程：<流程标题>（OA 单号 <rid>）            ← v1.9：流程标题置顶
【审批意见】                                ← v1.10：人工风格业务判断短句（对齐 Rex 实批黄金标注）
  1. <业务判断句>…                          ← 无异议 / 追认 / 原合同关联 / 分项覆盖 / 公有云 / 人工句
合同：<名称>（<requestid>，<金额> 元，<客户>）
退回项（需关闭后重提）：      ← 仅存在 block 时
  1. ...
提示项（不阻断）：            ← 仅存在 warn 时
  1. ...
待人工复核（已有合同原文…）：  ← 仅存在 manual 时；无原文则「待人工（合同原文未提供…）」
R1 履约义务：<判定>（ONES 实时 <时点>）        ← 降级须附原因（非「无风险」）
R2 概算一致性：<判定>（概算 <x> / 本单 <y>）
R1b 历史交付盘点：<判定>（命中 <n> 行 / 风险点 <m> 条）   ← 未收录≠正常，须显式说明
R3 合同全文风险点：<overall>（条款 <a>/<b> 类｜风险 <n> 条：高x/中y/低z｜必备真缺 <k1>｜疑似漏抽 <k2>）
  1. [level] category — evidence       ← 仅高/中风险（最多 3 条）；疑似漏抽类（CLAUSE_MISSED）默认转人工，不抬风险
  （完整条款表+风险点见 contract-review-<rid>.md）
⚠️ 数据源降级：<R1=ONES 实时、R1b=BDMS 快照…>；以上结论绑定 requestid+读取时间，需人工复核。  ← 仅降级时
```

**v1.10「审批意见」段（人工风格）**：由 `human_opinion()` 纯函数合成，逐条对应
Rex 实批黄金标注（`tmp/oa-approval-20261204/groundtruth757.json` 五单）：
- verdict=同意 且无 block → 「无异议」（890747）；提前实施起始早于新合同起期 → 追加追认句（890717）；
- 无 block 且 amend_signed_chain 命中 → 「注：原销售合同XSZS…对应签约项目SSXM-…（交付状态）」（890780）；
- 无 block 且公有云 → 「公有云软件交付，不涉及安装部署，请按标准模板」（890790）；
- 有 block → 只点最关键业务项：分项覆盖（890793）/ 负向冲减 / 公有云；
- verdict 被 R4/lineage 抬升（≠同意）→ 输出人工句（授权链路/两级验收、原合同反查失败）。
不改变 verdict 推导；只呈现。核查清单与溯源链保留（fail-closed 门禁依赖）。

**v1.15「note_type 类型层」（对齐人工金标准 21 单 22 类型，一期 C/A/B/D）**：
由 `build_note_types()`（`services/oa/enhance/note_types.py`）从现有 form/body_fields/
clauses/risk_points/lineage/审批链条目确定性映射，每类产出 NoteTypeHit
`{note_type, domain(A..G), level(block/adv/pass), content_points[], evidence, source, requires_human}`。
- 一期类型：C 税务（`tax_software_copyright_split` 软著按 13% 分项 /
  `tax_service_split` 服务化全文一致 / `tax_product_service_split` 产品13%+服务6% 拆分）；
  A 结论（`verdict_no_objection` / `verdict_reject` / `verdict_defer_other_dept`）；
  B 验收（`acceptance_clarify` / `acceptance_email_deemed`）；D（`consist_date_range`）。
- 【审批建议】随类型定稿：命中 `verdict_reject` → **不同意**；存在任意 note block 且原判定同意 → **退回补充**。
- 【审批意见】在 v1.10 短句基础上叠加各类型 content_points；有退回类型时剔除与之一致的裸「无异议」占位，杜绝矛盾输出。
- 诚实边界：疑似软著（白名单外）仅标 `requires_human`、税率已 13% 不打扰；多税率「6%和13%」视为已拆分不报；
  信号不足（如跨部门财务意见未在审批链、合同次数不可靠抽取）不强判；不引入 LLM、不伪造台账事实。
- 不传 `body_text` 时类型层不构建，输出完全等同 v1.10（向后兼容）。

**结论推导（fail-closed，与 `derive_verdict` 一致）**：
- 存在 `block` → **退回补充**
- 无 block 但存在 `manual` → 有原文 → **退回补充（待人工复核）**；无原文 → **退回补充（待原文）**
- 否则 → **同意**
- 合同编号缺失仅 `warn`，不阻断、不作退回理由（AC6 口径，证据注明编号来源）。

### 2.2 ADR-035 应答契约脚注（fail-closed 门禁，缺则 BLOCK）

分隔线 `---` 之后，两行 `>` 引用：

```
> 溯源链：OA workflowid=757 单据 <rid>（body.txt + xhrs.json）→ 固定核查 L1/L2 → 本备注；R1 ONES GraphQL 实时（读取时点 <t>）→ 履约义务判定；R2 OA 概算卡片 billid <id> 只读 → 概算一致性判定；R1b BDMS dr_sheet_row 快照（读取时点 <t>）→ 历史交付问题盘点=<判定>；R3 合同原文（<来源>，本地不外发）→ L3 contract_parser/CHECK_RULES（rule_set=<v>）→ 条款拆解+风险点（overall=<x>）
> 【已验证 <日期>｜OA 单据 <rid>】合同名称/金额/服务期/合同编号；【已验证 <日期>｜ONES GraphQL】R1=<判定>；【已验证 <日期>｜OA 卡片 billid <id>】R2=<判定>；【已验证 <日期>｜BDMS 快照】R1b=<判定>（命中 <n> 行）；【已验证 <日期>｜L3 受控规则库】R3 条款=<a> 类／风险点=<n>（overall=<x>，rule_set=<v>）
```

**时间戳规范**：每个来源段必须带 `【已验证 <YYYY-MM-DD>｜<来源>】`；R1 必须带读取时点（`queried_at`），不能只写生成日期。降级段必须追加 `（⚠️ 数据源降级，不伪造）` 或同义显式说明。

---

## 3. 一致性门禁（自动化校验项）

| # | 门禁 | 实现 |
|---|---|---|
| G1 | 备注必须含「【已验证 日期｜来源】」时间戳 + 溯源链 | `tests/unit/test_oa_approval.py::test_remark_has_answer_contract_footer` |
| G2 | R3 段与契约脚注必须同时存在（有原文时） | `test_remark_r3_section_and_contract_gate` |
| G3 | 真实样本回归：条款/风险点数据与 `clauses-<rid>.json` 一致 | `test_build_contract_review_real_sample` |
| G4 | 无原文时 L2 转人工、R3 显式「未执行（未提供原文）」 | `test_l2_without_contract_text_is_manual` |
| G6 | 受控库版本可追溯：L3 `PARSER_VERSION` 与 L4 `RULE_SET_VERSION` 递增同步 | 版本常量 + 脚注 rule_set 校验 |
| G5 | 888385 误报率=0、违约金分槽、点分日期、confirmation 三态 | 已实现：L4 `tests/unit/test_contract_parse_reliability.py`（8 用例）+ L3 `tests/test_penalty_period_reliability.py`（7 用例） |

**修改纪律**：任何改变产物结构/字段/措辞口径的改动，必须同步更新本 OUTPUT-SPEC 并递增版本；`check_answer_contract` 类门禁对新产出全 PASS 后方可提交。

---

## 4. 边界
- 本规范不改变 OA 只读红线（不提交/不审批/不退回）。
- 合同原文本地处理不外发（公网 LLM 语义轨默认关闭）。
- 无原文时不得伪造全文分析（fail-closed 转人工）。
