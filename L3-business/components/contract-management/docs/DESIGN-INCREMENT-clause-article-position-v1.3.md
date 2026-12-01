# 增量设计 — 条款提取按标题语义定位（去条号硬编码）+ .doc 原文读取（v1.3）

| 项 | 值 |
|---|---|
| 文档 | DESIGN-INCREMENT |
| 版本 | v1.0（实现版本 parser v1.3） |
| 层级 | L3 contract-management（根治）+ L4 bangcle-contract（.doc 读取） |
| 日期 | 2026-12-01 |
| 状态 | ✅ 已实现并验收（2026-12-01，L3 140 passed / L4 412 passed；.doc 直读双单验证） |
| 关联 | DESIGN-DETAIL-contract-parse-reliability-v1.0 的遗留项「条号硬编码根治」 |

## 1. 根因（实测铁证）

真实合同 889422/889421 的条款条号：
`第一条 产品…/ 第二条 付款 / 第三条 履行 / 第四条 … / 第五条 … / 第六条 知识产权 / 第七条 保密义务 / 第八条 违约责任 / 第九条 不可抗力 / 第十条 争议解决 / 第十一条 其他`

而 L3 `contract_parser.py` 7 个提取器写死条号：知产=第七条、保密=第四条、不可抗力/合同解除=第十条、合同变更=第五条、项目联系人=第九条、授权签署=第十三条。
→ 条号系统性错位，导致这些条款在真实合同上全部漏抽（P1「extractor_missed」根因），长期靠 L4 二次确认闸兜底。

## 2. 方案

### 2.1 L3：新增标题语义定位器，去条号硬编码
- 新增 `_find_article_by_title(text, title_keywords)`：
  1. 复用现有 `_split_articles(text)` 按「第X条」切段；
  2. 在每段**标题行**（第X条后的标题文字，非正文）匹配关键词集合（知识产权/著作权/版权/专利 等）；
  3. 命中返回该段全文（标题+正文）；多候选按顺序取首个命中段。
- 改造 7 个提取器：`知识产权/保密条款/不可抗力/合同解除/合同变更/项目联系人/授权签署`
  由「re.search 写死第N条」改为「标题语义定位」。
- **保留全文关键词 fallback**：合同无「第X条」结构时（如测试 fixture COMPLIANT 的自由文本），
  退回原有全文关键词正则，保证向后兼容。
- 关键词表（保守，标题级匹配）：

| 类别 | 标题关键词 |
|---|---|
| 知识产权 | 知识产权、著作权、版权、专利、成果归属 |
| 保密条款 | 保密、商业秘密 |
| 不可抗力 | 不可抗力 |
| 合同解除 | 合同解除、解除条件、终止（标题级） |
| 合同变更 | 变更、修改、补充协议 |
| 项目联系人 | 联系人、项目联系、对接人 |
| 授权签署 | 授权签署、签署人、签字盖章、授权代表 |

### 2.2 L4：.doc 原文读取复用 attachment 抽取器
- 根因：`orchestrator._read_contract_text` 对 `.doc` 错误调用 `digitize(file_type="docx")`
  （OLE2 非 zip，必失败）→ 显式 `--contract-file xxx.doc` 取原文失败。
- 修复：改为复用 `services/oa/enhance/attachment.py::read_attachment_text`
  （已支持 txt/docx/pdf/doc，.doc 走 textutil/antiword/catdoc，`shutil.which` 绝对路径兜底）。
- docx/pdf 也统一走该函数，单一事实源。

## 3. 验收标准（先定 AC 再写测试）
- AC1：✅ 真实 889422/889421 经 parse_contract，知产/保密/违约/不可抗力四类全部抽出（旧版知产/保密漏抽）。
- AC2：✅ L3 全量 140 passed（含 test_risk_engine 自由文本 COMPLIANT）。
- AC3：✅ test_reordered_articles_still_found（知产在第三条仍抽出，证据指向该段）。
- AC4：✅ test_title_only_not_body_keyword（关键词仅在正文不误命中）。
- AC5：✅ L3 140 passed（+7 新用例）、L4 412 passed 6 skipped；golden rule_id 不变。
- AC6：✅ 889422/889421 直接传 .doc（OLE2）即跑出 R3（转人工=0、各 1 block 命中批注），门禁双 PASS，不再需要手工 textutil。

## 4. 边界 / 不做
- 不改 risk_engine 规则谓词、不增减 golden rule_id（本批仅提取器定位方式 + 文件读取）。
- 关键词只匹配段标题行，降低正文误命中；找不到不伪造，维持返回 None（→ L4 转人工）。
- 不接公网 LLM；.doc 转换仅本地 textutil。
