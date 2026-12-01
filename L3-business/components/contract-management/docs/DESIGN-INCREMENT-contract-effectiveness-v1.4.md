# 增量设计：合同生效条款同义短语提取（parser v1.4）

| 项 | 值 |
|---|---|
| 文档 | DESIGN-INCREMENT（增量，追认 v1.3 之后的最后一项提取器技术债） |
| 对应能力 | L3 contract-management / contract_parser |
| 日期 | 2026-12-01 |
| 状态 | ✅ 已实现并验收 |
| 前置 | DESIGN-INCREMENT-clause-article-position-v1.3 |
| 版本 | PARSER_VERSION v1.3 → v1.4 |
| 原则 | 受控确定性规则、本地、不接公网、fail-closed；不改 risk_engine 谓词与 golden rule_id |

## 1. 问题（真实样本取证）
v1.3 根治条号硬编码后，「合同生效」仍唯一依赖精确短语 `本合同经双方签字盖章后生效`，
对真实合同/陷阱文本的常见变体全部漏抽（只能靠 L4 二次确认闸兜底）：

| 来源 | 实际表述 |
|---|---|
| 889422/889421 11.1 | 本合同经**双方法定代表人或授权代表**签字**并加盖公章或合同专用章后**生效 |
| 888385 陷阱 11.1 | 本合同自**双方授权代表**签字并加盖公章**之日起**生效 |
| 旧精确串 | 本合同经双方签字盖章后生效 |

同文还有干扰句，不得误判为主合同生效：
- 违约条款「通知自送达甲方…之日起生效」（无双方签署动作）
- 「补充协议经甲乙双方…后生效」（主语是补充协议，非本合同）

## 2. 方案（句级语义，不再堆精确串）
新增 `_pick_effect_sentence`：
1. 优先 `_find_article_by_title(text,"合同生效")` 段内取句（有独立生效条款时）；
   否则全文取句。
2. 按 `。；\n` 切句，候选句须同时含「生效」与签署动作词
   （签字/签名/签署/签章）或盖章词（盖章/加盖公章/合同专用章/公章）。
3. 锚定主句：句中须含「本合同/本协议」（排除「通知…送达生效」「补充协议…生效」）；
   多候选取**首个含「本合同」**句。
4. key_terms 标注是否要求签字、是否要求盖章；找不到返回 None（→ L4 转人工，不伪造）。

## 3. 验收标准
- AC1：✅ 两单 11.1 主句抽出（签字+公章，key_terms 需签字/需盖章均 True），不含送达/补充协议干扰句。
- AC2：✅ 陷阱合同生效抽出、missing_required 为空；NO_CONFIDENTIAL 真缺合同仍报 confirmed_absent（fail-closed 不破）。
- AC3：✅ test_legacy_exact_phrase_backward_compat / test_free_text_no_articles 通过。
- AC4：✅ test_notice_effective_is_noise_not_main + test_supplement_agreement_is_noise（886377 锚定 11.3 主句）+ test_commitment_letter_effective_is_noise。
- AC5：✅ L3 148 passed（v1.3 140 + 8 新用例）、L4 412 passed 6 skipped；golden rule_id 不变；真实原文不入库。
