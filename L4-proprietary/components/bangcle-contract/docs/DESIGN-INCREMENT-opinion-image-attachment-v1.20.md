# 设计增量 · G6 审批意见图片附件提取管线 v1.20

- 日期：2026-12-14
- 基线：approval_log.normalize_opinion / note_types.read_chain_entries_from_raw
- 金标准：human-review-gap-20261214.md G6（892523×1、892522×2 人工意见截图被静默丢弃）

## 1. 问题（实测取证）

- OA 审批意见 `log_remarkHtml` 可内嵌 `<img src="/weaver/weaver.file.FileDownload?fileid=…">`
  图片（892522/892523 人工退回证据截图）；
- `normalize_opinion` 只做去标签纯文本化，图片引用被**静默丢弃**，评审只看 remark
  文本会漏掉人工退回的核心依据；
- 本次专项补抓（tmp/human-review-20261214/*.png）才发现；若评审完全依赖 remark 会丢证据。

## 2. 方案（管线级，纯函数不触网）

1. `approval_log.extract_opinion_images(html)`：从 remark HTML 提取 `<img>` 的
   src（FileDownload 引用），去重、strip 引号。**纯函数，不下载、不 OCR**。
2. `ApprovalEntry` 增 `opinion_images: List[str]`（默认空，asdict 自动携带）；
   `build_approval_chain` 填充。
3. `note_types.read_chain_entries_from_raw`：条目增 `opinion_images`。
4. `note_types` A3 跨部门意见渲染：节点含图片 → 标注「该意见含 N 张图片证据，
   请查看附件截图」（892522/892523 人工截图形态）。
5. OCR 闭环（机会型）：本地已落盘图片（tmp/human-review-20261214/）可经
   `contract_review.tesseract_cli.ocr_image` 识别并入（实测 tesseract 可用，
   892523 截图识别出 mingxin.zhang@bangcle.com / delivery@bangcle.com 邮箱）。
   附件下载侧（OA 会话有效时自动落盘）待会话恢复后补端到端验证。

## 3. 安全边界

- 纯函数：提取不触网；OCR 本地 tesseract（chi_sim+eng）不外发。
- `normalize_opinion` 行为不变（现有单测全绿）——图片不混入文本，只进独立字段。
- 缺图/无图 → 空列表，不影响既有条目。

## 4. 验收标准

- 单测：extract_opinion_images 对 FileDownload src 提取/多图去重/无图空；
  normalize_opinion 不变；build_approval_chain 携带 images；
  read_chain_entries_from_raw 从 xhrs 提取 images。
- 回归：test_oa_approval_log 全绿（除既有红 test_oa_connector_real_write_rejected）。
