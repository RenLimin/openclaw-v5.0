# DESIGN INCREMENT · OA 流程附件审计器「真实附件判定」v1.13

- 日期：2026-12-10
- 基线：browser_fallback（OA 会话自愈 refresh_oa_session / heal_session）；oa-approval 流程附件下载
- 驱动：课题项目四源采集时，4 个 OA 流程批量下载**全部抓到同名 KJ190926043BC.zip**
  （634481/282101/282109/320032），经 DOM 级核验实际这 4 个流程的附件字段均为空——
  旧脚本「找第一个文件链接就点」的粗逻辑把页面残留元素当成附件。

## 1. 根因

1. **附件定位逻辑脆弱**：只找 `a[href*=.zip|pdf…]` 或「文档附件」文本，泛微表单附件组件
   （wea-upload 的 `wea-upload-list`）是 `div` + 异步渲染，`innerText` 抓不到文件名；
   一旦页面有残留下载元素，就误点并保存成「流程附件」。
2. **无空附件判定**：附件字段值为空（`wea-upload-list` 无文件项）时没有显式结论，
   旧脚本直接跳过，导致「没有附件」被误读为「抓取失败」。
3. **无归档输出**：流程表单正文（标题/字段/审批链/附件状态）没有结构化落盘，
   审计复核时只能重开页面。

## 2. 方案

新增 `services/oa/enhance/workflow_audit.py`（只读，不写 OA）：

- `audit_workflow_attachment(rid, page)` → DOM 级判定：
  - 遍历表单所有 `wea-upload-list`（泛微附件组件），取**已上传文件项**
    （`.wea-upload-list > div` 内文件名/链接），空列表 = 无附件（显式 `attachments: []`）；
  - 同时抓「相关资源」tab 的文件链接；
  - 返回 `WorkflowAttachmentResult(rid, title, attachments, rel_resources, empty_upload_fields)`。
- `archive_workflow(rid, page, out_dir)` → 抓取完整表单正文（含审批链），
  落盘 `<out_dir>/OA流程-<rid>-<标题摘要>.md`，附件状态作为显式章节。
- 核心判空函数 `extract_wea_upload_items(html)` **纯逻辑可单测**（不触网），
  与浏览器 I/O 解耦（沿用 approval_log 的黄金夹具思路）。
- CLI 子命令 `contractctl.py oa-workflow-audit --requestid <rid> [--out <dir>]`：
  会话失效自动调 `refresh_oa_session()` 自愈（复用 browser_fallback），
  输出 JSON + Markdown 归档，附 `attachments: []` 显式标注。

## 3. 验收标准

- 单元测试（黄金夹具，不触网）：空 upload-list → `attachments: []`；
  含文件项的 upload-list → 提取到文件名；「相关资源」链接独立归类。
- 端到端（真实 OA）：282101/282109/320032 三流程复核 → 附件为空、正文归档成功、
  审批链完整（8 条）。
- 会话过期场景：storage_state 过期 → `refresh_oa_session()` 自愈后继续，不中断。
- 全量 pytest 无回归。
