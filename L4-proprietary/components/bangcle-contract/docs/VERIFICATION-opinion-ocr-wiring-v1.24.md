# VERIFICATION · 审批链意见图片 OCR 接线 v1.24

- 日期：2026-12-15
- 触发：本会话遗留任务盘点——G6（12-14 人工备注截图 OCR）采集器此前**只被独立脚本/测试调用**，
  未接进 `run_approval` 主流程，`approval-summary.json` 无意见图片证据。

## 1. 修复前状态（实测）

| 项 | 修复前 |
|---|---|
| `collect_live_opinion_evidence`（下载+OCR） | ✅ 存在（attachment.py:348），12-14 手动跑过一次（tmp/g6-collect，3 张图 OCR 成功） |
| orchestrator/CLI 调用 | ❌ 无——grep 仅测试引用 |
| `opinion_ocr` 字段 | ❌ 死字段（approval_log.py:68 定义，无赋值/渲染） |
| approval-summary.json 意见证据 | ❌ 无 |

## 2. 修复（提交内容）

- `orchestrator.py`：`run_approval` 步骤 5b——每单读完审批链后调用
  `collect_live_opinion_evidence(rid, out_dir, storage_state, do_ocr=True)`（只读：
  FileDownload 下载 + 本地 tesseract chi_sim+eng，不外发）；结果并入
  `ApprovalResult.opinion_evidence` → `approval-summary.json`。采集失败→错误标注，
  不阻断审批主流程（降级，非 fail-closed——证据采集属审计增强，非判级输入）。
- `note_types.py` 既有「该意见含 N 张图片证据，请查看附件截图」标注保留（remark 已间接提示）。

## 3. 验证

- 新增 `test_opinion_evidence_wiring_v124.py` 3 用例：
  ① to_dict 含 opinion_evidence；② run_approval 调用采集器且 OCR 并入 summary.json；
  ③ 采集失败降级不阻断。
- 全量 666 passed / 8 skipped。

## 4. 如实遗留

- `opinion_ocr` 字段（approval_log.py:68）仍为死字段——OCR 文本以
  `opinion_evidence.images[].ocr` 为准（采集器产物），该字段属历史 v1.20 声明，
  待下一增量清理或复用。
- remark 正文**不**刷 OCR 全文：tesseract 中文质量差，塞进意见句是噪音；
  原图 + json 已可审计。若需「人工意见结构参考」进意见句，走 L3 LLM 摘要（单独设计）。
