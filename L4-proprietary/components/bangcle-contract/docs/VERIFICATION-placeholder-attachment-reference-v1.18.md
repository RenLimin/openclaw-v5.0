# VERIFICATION · G5 空白占位符/附件援引链/验收签字人身份 v1.18

- 日期：2026-12-14
- 设计：DESIGN-INCREMENT-placeholder-attachment-reference-v1.18.md
- 金标准：human-review-gap-20261214.md G5（892522 京东框架合同，人工退回点 1/2/3）

## 1. 验收结果

| 项 | 结果 | 证据 |
|---|---|---|
| G5-a 空白占位符扫描 | ✅ | 单测：`【】`/下划线/「字段：」空行→warn；关键字段分档（质保期/使用期限/验收标准等） |
| G5-b 附件援引链校验 | ✅ | 单测：892522 形态（援引采购单+未内嵌字段）→warn；字段落值无空白→pass；窗口空白→「不可执行」warn |
| G5-c 验收签字人身份 | ✅ | 单测：仅「甲方签字后生效」无职务→warn；「甲方项目负责人签字」→pass；无验收条款→不报 |
| run_fixed_checks 接入 | ✅ | 端到端单测：892522 形态 3 项全 warn，既有 L2 三项（邮箱/最终用户表/版本）未破坏 |
| 全量回归 | ✅ | test_contract_review_always_on_v111 + test_falsepositive_v114 + 新 G5 = 29 passed |

## 2. 边界说明（如实）

- **892522 采购单 docx 附件无法现场核验**：OA 会话已过期（FileDownload 返回登录跳转页
  HTML 而非文档，实测 AttachmentError「下载内容非文档」）。本增量在**正文层**完成：
  人工退回 3 点全部可在正文（4.4 验收签字 / 5.6 援引采购单）命中；
  附件字段落值校验在附件可下载的单据（编排层 fetch_contract_text 并入附件文本）
  自动生效，附件不可得时如实报「正文未见关键字段落值，若附件未随附请补充」——不伪造。
- 全部 warn 级，不阻断审批，对齐人工「退回补充」语义；零新增 ONES/OA 请求。

## 3. 改动

- `services/oa/enhance/checks.py`：新增 `_check_placeholder_blanks` /
  `_check_attachment_reference_gap` / `_check_acceptance_signer_identity`，
  `run_fixed_checks` L2 末尾接入（有正文才查）。
- `tests/unit/test_placeholder_g5_v118.py`：10 用例。

## 4. 遗留（诚实标注）

- 附件层「采购单【】字段落值校验」需 OA 会话有效时下载附件才能端到端验证；
  本次已保证正文层命中人工退回 3 点，附件层代码路径就绪待会话恢复后补验。
