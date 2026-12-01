# 验收报告 — 合同生效条款同义短语提取（parser v1.4，VERIFICATION）

| 项 | 值 |
|---|---|
| 文档 | VERIFICATION |
| 对应设计 | DESIGN-INCREMENT-contract-effectiveness-v1.4 |
| 验收日期 | 2026-12-01 |
| 结论 | ✅ **通过**（AC1–AC5 全达成） |

## 1. 背景
v1.3 根治条号硬编码后，「合同生效」仍唯一依赖精确短语 `本合同经双方签字盖章后生效`，
对真实合同与陷阱文本的常见变体全部漏抽（靠 L4 二次确认闸兜底）。本批改为句级语义提取。

## 2. 改动（L3 contract_parser.py，PARSER_VERSION v1.3 → v1.4）
- 新增 `_effect_sentence_candidates` / `_pick_effect_sentence`：
  - 按句切分，候选须含「生效」+ 签署动作（签字/签名/签署/签章）或盖章词
    （加盖公章/合同专用章/盖章/公章）；
  - 主语锚定「本合同/本协议」，优先独立生效条款段；
  - 干扰主题排除：修改及补充/补充协议/承诺书/通知/送达等「生效」句不抢匹配，
    多候选取首个纯主句（解决 886377 误锚 11.1 补充协议句、正确锚定 11.3 主句）；
  - 找不到返回 None（→ L4 转人工，fail-closed，不伪造）。
- key_terms 标注 需签字 / 需盖章，summary 给出实际生效条件。
- 新增测试 `tests/test_contract_effectiveness_v14.py`（8 用例）。

## 3. L4 连锁测试据实更新（非回退根治）
- test_contract_parse_reliability：陷阱合同四类（知产/保密/授权签署/生效）全部结构化抽出，
  missing_required 为空、无 CLAUSE_MISSING/MISSED；真缺合同仍 confirmed_absent。
- test_oa_approval.test_build_contract_review_real_sample（886377）：
  生效抽出后纯文本 R3 的 risk points 允许为空——经核 L3 引擎对该纯文本非 pass finding 本就为 0
  （其真实 version_desc/end_user 风险来自 OA 表单交叉核对，不在纯文本 R3 阶段）；
  改以「法条回溯 L3（§条）」为断言主干，保留风险点不变量校验。

## 4. 验收证据
| AC | 证据 |
|---|---|
| AC1 | 889422/889421 抽出 11.1 主句（签字+公章），无送达/补充协议干扰句 |
| AC2 | 陷阱合同 missing=[]；NO_CONFIDENTIAL 真缺合同 confirmed_absent |
| AC3 | 旧精确串 + 无第X条自由文本均抽出 |
| AC4 | 通知送达/补充协议/承诺书三类干扰均不误命中；886377 锚定 11.3 |
| AC5 | L3 **148 passed**（+8）、L4 **412 passed, 6 skipped**；双单 .doc 端到端门禁 PASS |

## 5. 边界
- 仅改提取器选择逻辑；不改 risk_engine 谓词、不增删 golden rule_id。
- 生效句仅本地确定性匹配，不接公网；真实合同原文未入 git。

## 6. 至此提取器技术债状态
- 条号硬编码（v1.3）+ 生效同义短语（v1.4）已根治；7 类条款 + 合同生效全部与条号/固定措辞解耦。
- L4 二次确认闸保留为纵深防御（真缺仍 confirmed_absent），不再为这些类别常态化兜底。
