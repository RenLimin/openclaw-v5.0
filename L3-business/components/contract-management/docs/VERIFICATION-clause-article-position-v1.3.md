# 验收报告 — 条款标题语义定位 + .doc 原文读取（v1.3，VERIFICATION）

| 项 | 值 |
|---|---|
| 文档 | VERIFICATION |
| 对应设计 | DESIGN-INCREMENT-clause-article-position-v1.3 |
| 验收日期 | 2026-12-01 |
| 结论 | ✅ **通过**（AC1–AC6 全达成） |

## 1. 背景
P1「必备条款误报缺失」长期靠 L4 二次确认闸兜底，根因是 L3 7 个条款提取器写死条号
（知产=第七条、保密=第四条…），真实合同 889422/889421 条号系统性错位
（知产=第六条、保密=第七条），导致漏抽。本批根治为「按条款标题语义定位」。

## 2. 改动
### L3 contract_parser.py（PARSER_VERSION v1.1 → v1.3）
- 新增 `_ARTICLE_TITLE_KEYWORDS` / `_article_title_line` / `_find_article_by_title`：
  复用 `_split_articles` 切段，仅匹配每段**标题行**关键词，多候选取首个命中段。
- 改造 7 提取器：知识产权/保密条款/不可抗力/合同解除/合同变更/项目联系人/授权签署，
  去「第N条」硬编码；无「第X条」结构时回退全文关键词（保自由文本兼容）。
- `grep "re.search(r'第.*条"` 残留硬编码 = 0。
- 新增测试 `tests/test_clause_article_title_position.py`（7 用例）。

### L4 orchestrator.py
- `_read_contract_text` 改为复用 `attachment.read_attachment_text`（单一事实源），
  修复 `.doc`(OLE2) 被误送 `digitize(file_type="docx")` 必失败的缺陷；txt/docx/pdf/doc 统一。
- 据实更新 `test_contract_parse_reliability.py`：陷阱合同 888385 错位条款（知产第五/保密第七/
  授权签署）现被 L3 正确结构化抽出，不再进 missing；合同生效（全文精确正则，非条号问题）
  仍由二次确认闸判 extractor_missed——新增「错位条款已抽出」回归。

## 3. 验收证据
| AC | 证据 |
|---|---|
| AC1 | 真实 889422/889421：知产/保密/违约/不可抗力四类全部抽出（修复前知产/保密 extractor_missed） |
| AC2 | L3 全量 **140 passed**（含自由文本 COMPLIANT fixture） |
| AC3 | test_reordered_articles_still_found：知产放第三条仍抽出，original_text 指向「第三条 知识产权」 |
| AC4 | test_title_only_not_body_keyword：关键词仅在正文、标题为「一般条款」不误命中 |
| AC5 | L3 **140 passed**（+7）；L4 **412 passed, 6 skipped**；golden rule_id 不变 |
| AC6 | `--contract-file xxx.doc` 直跑 889422/889421：转人工=0、各 1 block（错别字/默示验收），check_answer_contract 双 PASS |

## 4. 边界
- 不改 risk_engine 规则谓词、不增删 golden rule_id（本批仅提取器定位 + 文件读取）。
- 关键词只匹配段标题行，降低正文误命中；找不到返回 None（→ L4 转人工），不伪造。
- .doc 转换仅本地 textutil（shutil.which 兜底），不接公网；真实原文未入 git。

## 5. 遗留
- 「合同生效」提取器仍是全文精确短语匹配（`本合同经双方签字盖章后生效`），
  对「自双方授权代表签字并加盖公章之日起生效」等变体不结构化（仍由 L4 闸兜底）。
  非条号硬编码问题，建议后续做生效条件同义短语扩展（另立小任务，本批不动）。
