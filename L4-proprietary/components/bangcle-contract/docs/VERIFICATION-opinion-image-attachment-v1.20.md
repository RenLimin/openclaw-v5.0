# VERIFICATION · G6 审批意见图片附件提取管线 v1.20

- 日期：2026-12-14
- 设计：DESIGN-INCREMENT-opinion-image-attachment-v1.20.md
- 金标准：human-review-gap-20261214.md G6

## 1. 验收结果

| 项 | 结果 | 证据 |
|---|---|---|
| extract_opinion_images 提取 FileDownload src | ✅ | 单测 3 用例（单图/多图去重/无图空） |
| normalize_opinion 行为不变 | ✅ | 单测：纯文本去标签，图片不混入 |
| build_approval_chain 携带 opinion_images | ✅ | 单测：退回节点 1 图 → entries[0].opinion_images=1 |
| read_chain_entries_from_raw 提取 | ✅ | 单测：xhrs 2 图 → 提取 2 |
| A3 跨部门意见标注图片证据 | ✅ | note_types 渲染并入「含 N 张图片证据」 |
| OCR 机会型可用 | ✅ | 实测 tesseract：892523 截图识别出验收邮箱（mingxin.zhang@ / delivery@bangcle.com） |
| 回归 | ✅ | test_oa_approval_log 43 passed/1 skipped（1 既有红 test_oa_connector_real_write_rejected 与本次无关，stash 验证） |

## 2. 改动

- `approval_log.py`：`extract_opinion_images`（新）、`_IMG_SRC_RE/_IMG_ALT_RE`、
  `ApprovalEntry.opinion_images`（新字段，默认空）。
- `note_types.py`：`read_chain_entries_from_raw` 条目增 opinion_images；
  A3 渲染标注图片证据。
- `tests/unit/test_opinion_images_g6_v120.py`：5 用例。

## 3. 边界与遗留（如实）

- **附件下载侧待会话恢复补验**：当前 OA 会话过期（FileDownload 返回登录跳转页），
  图片自动落盘→OCR→并入 remark 的端到端链路在会话恢复后验证；本次已保证
  「HTML 图片引用提取」在捕获侧完成，OCR 机会型就绪（tesseract 实测可用）。
- 纯函数不触网；normalize_opinion 兼容性保持。

## 4. 端到端补验（2026-12-14 17:35，OA 会话有效窗口实测）

会话实测存活（storage_state 2.6h 前刷新），用现成资产跑通完整闭环：

| 环节 | 结果 | 证据 |
|---|---|---|
| 实时读审批链 | ✅ | ApprovalLogReader 读 892522 → 4 节点，苑小旭 1 图 + 任立民 2 图 fileid |
| FileDownload 下载 | ✅ | CubeClient 带 cookie 下载 3 张，HTTP200 `image/png`，PNG magic 校验通过（35840/99161/77019 B），非登录页 |
| 本地 OCR | ✅ | tesseract：任立民 img2 识别采购单单价 **19,000.00**（人工退回金额依据）；img1 验收条款（验收地点多个/采购数量交付时间可调整） |
| 编排入口 | ✅ | `collect_live_opinion_evidence` 落 sidecar `opinion-images-892522.json`（count=3） |
| 降级 | ✅ | reader 抛错（会话失效）/CubeClient 不可用 → error 标注不伪造（单测覆盖） |

### 新增生产代码
- `attachment.fetch_opinion_images_with_ocr`：带会话下载意见截图 + magic 校验 + 本地 OCR，单项失败隔离。
- `attachment.collect_live_opinion_evidence`：按需入口（实时读链→下载→OCR→sidecar JSON），
  与离线批处理解耦（raw xhrs 通常只缓存提交节点，完整链含图需实时浏览器）。
- `_is_image_magic`：PNG/JPEG/GIF/BMP/WEBP 判定，登录跳转 HTML/OLE2 文档拒收。
- 单测 `test_opinion_image_fetch_g6_v120.py`：5 用例（注入假 reader/打桩下载，绝不触网）。

### G5 附件层同步补验（892522）
真实采购单 docx 经 `fetch_contract_text` 下载（20649 字）→ `_check_attachment_reference_gap`
= **pass**（正文援引《采购单、交货地址清单》关键字段已落值、援引链完整）。
人工退回点更深一层是「采购单 19,000 vs 合同/概算金额一致性」（跨文档金额比对），
超出 G5「援引链/字段落值」既定范围，记为后续增量建议（不擅自扩张）。

### 勘误（2026-12-14 17:45）：撤回上文「19,000 vs 概算金额一致性」后续增量建议

上文末段「人工退回点是采购单 19,000 vs 合同/概算金额一致性（跨文档金额比对）」
**前提错误，撤回**。复核真实采购单 docx（fetch_contract_text 下载，20649 字）后：

- 正文金额字段**全部为 `【】` 空白占位符**——价格形式、产品含税单价/含税总价/
  不含税总价、产品数量均空白；19,000.00 仅见于《采购单》明细。
- 故这**不是「正文金额 vs 采购单金额矛盾」**，而是「正文关键字段空白占位」——
  已被 G5 `placeholder_blanks` 在真实正文命中 **warn**（价款及支付方式/产品数量/
  含税单价/总价/不含税总价逐项列出）；`acceptance_signer_identity` 同单命中 warn。
- G5 三项在 892522 真实正文实测：`placeholder_blanks`=warn、
  `acceptance_signer_identity`=warn、`attachment_reference_gap`=pass
  （援引《采购单》动作后的落值窗口完整；与全文其他金额字段空白不矛盾）。

结论：G5 已覆盖该退回点，**不需要**新增「跨文档金额一致性」增量。
教训：截图 OCR 到 19,000 后未核对正文金额实际为空白，就臆造了「金额矛盾」gap，
属 debug 中途读数当结论；已用权威正文三连证更正。
