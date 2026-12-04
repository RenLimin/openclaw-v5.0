# DESIGN-DETAIL · OA 757 销售合同审批校准 v1.8

- 日期：2026-12-04
- 触发：Rex 手动审批 3 单（890834 / 890777 / 890821）后，要求参考其实批备注优化自定义资产
- 上游：v1.7（DESIGN-DETAIL-contract-approval-calibration-v1.7.md）
- 性质：只读审批辅助；不写 OA。本文档仅固化 Rex 已拍板方案（2026-12-04 17:13「同意」）

## 0. Rex 三单实批 ground truth（从 OA 审批链 ApprovalLogReader 实读）

| 单据 | 附件实况 | Rex 实批关键口径 | v1.7 引擎偏差 |
|---|---|---|---|
| 890834 东莞证券鸿蒙续约 92000 | **续约确认邮件链 PDF**（文本层仅 200 字，扫描图片，OCR 见「确认顺延壹年」+ 客户官方邮箱） | 「原销售合同 XSZS2512010980 及本流程服务分项，请在续约确认中**明确服务分项期限**」 | 把邮件当合同正文跑 22 规则 → 8 个假 high；薄文本层图片型 PDF 未 OCR |
| 890777 中宏人寿自评估 30000 | **邮件截图 PNG**（本地 tesseract 实测读出 544 字） | 「**客户内部不走合同，用邮件截图走合同流程**，开票即回款；**参考同客户 XSZS2512301185**；非续约、无标的/交付/验收条款」 | `read_attachment_text` 无图片分支 → 直接「待原文」；对邮件套 22 规则 |
| 890821 华讯 app 加固（最终用户宁波通商银行）45000 | 厂家直下续保服务 .doc（5433 字正常） | 代理商转售：① 明确最终用户↔代理商已签约 + 是否**追认提前实施 SSXM-2025-0714-1971**（授权 2025-07-14~2026-07-13）；② 明确**两级验收方式**（我司↔代理商、代理商↔最终用户） | R4 名称反查漏掉真实 1971，错翻「2024管理与成长」/ SSXM-2023-0714-1443 |

## 1. 根因（已逐行坐实）

1. **附件不分型**：续约确认函 / 邮件截图 / 正式合同被一视同仁跑 22 条风险规则。
2. **图片分支缺失**：`attachment.read_attachment_text` 仅处理 txt/docx/pdf/doc，图片落 `return None`；
   现成 `contract_review/tesseract_cli.ocr_image()`（chi_sim+eng，支持 png/jpg/…）未被调用。
   `digitize` 对「带少量文本层的图片型 PDF」（890834：1 页 1 图 仅 200 字）也不触发 OCR。
3. **R4 名称反查两硬伤**（`lineage.py`）：
   - `_NAME_FALLBACK_EXCLUDE=("POC","提前实施","售前")` 把「提前实施」项目在召回阶段滤掉，
     与 v1.7 G2「提前实施追认」自相矛盾 → 1971（提前实施）永不可达；
   - 召回主键混入合同名渠道商「华讯」（命中均为上海华讯自有 POC），
     未以**最终用户名「宁波通商银行」做硬锚点**；fallback 只走任务级 search_obligations，
     未走项目级 search_projects（实测后者按「通商」17 条、1971 在列）。
4. **ONES 不 fail-closed**：CDP ONES 标签丢失时 `gql` 静默返回空（`{"__err":"parse","__raw":""}`），
   上层把「通道不可用」当「查无记录」（连已知存在的 SSXM-2026-0917-2503 都返回 None）。违反数据源红线。

## 2. 复用的已建资产（不重复造）

- OCR：`contract_review/tesseract_cli.ocr_image`（本地，chi_sim+eng，已实测解析 890777）。
- ONES：`ones_client`（project_by_code / search_projects / search_tasks / project_status / license_period）。
- 审批链：`services/oa/approval_log.py` ApprovalLogReader（本设计 ground truth 来源）。
- 多模态：model-scheduling proxy `127.0.0.1:3000`（doubao-seed 系列支持 image，**云端**）。

## 3. 方案

### A. 附件类型分类器（新模块 `attachment_kind.py`）
- 输入：附件文件名 + 抽取文本（OCR 后）+ 单据 lineage 性质。
- 输出四态：`contract`（正式合同）/ `renewal_confirmation`（续约/顺延确认函）/
  `email_as_contract`（客户邮件截图/邮件代走合同）/ `other`。
- 判定信号（确定性、可解释，命中多信号投票，附 evidence）：
  - 续约确认：含「顺延/续签/续期/确认续」「自动顺延」「壹年/一年」+ 邮件头（发件人/收件人/主题）；
  - 邮件代合同：邮件头特征（发件人:/收件人:/主题:/EXTERNAL/@邮箱/发送时间）且无合同条款结构（无甲方乙方/金额大写/签字盖章条款体）；
  - 正式合同：条款结构（甲乙方、价款大写、签字盖章、违约）或文件名非邮件。
- **非合同附件不跑 22 条 R3 规则**，改走类型专属核查并在备注显式标注类型，避免假 high。

### B. 图片 / 薄文本层扫描件 OCR 接线
- `read_attachment_text` 增加图片分支：`suffix in IMAGE_FORMATS → tesseract_cli.ocr_image`（本地）。
- PDF 分支：先取文本层；若**每页平均文本量低于阈值且含整页位图**（扫描型），回退 OCR（pdfplumber 渲染→tesseract）。
- 返回结构携带 `extract_method`（native/ocr_image/ocr_pdf）与 OCR 标记，供备注与数据边界判定。
- **数据边界（Rex 拍板）**：默认仅本地 OCR（tesseract，不外发）；
  仅当本地 OCR 置信度/字数不足时才考虑多模态——**优先本地 VLM；云端多模态默认关闭，需逐次授权**。
  本版不启用任何云端外发；预留 `vision` 钩子但默认 `disabled`，合同/客户截图不出本机。

### C. R4 反查修正（`lineage.py`）
- C1 召回锚点：名称反查以**最终用户 end_user 为硬锚点**；代理商/合同名实体（华讯等渠道商）
  仅作风险提示，**不作为召回主键**（项目名必须通过最终用户锚点校验方可入候选）。
- C2 召回通道增补项目级：在任务级 `locate_projects_by_name` 之外，并走
  `ones_client.search_projects(最终用户短词/全称)`（890821 实证 1971 由此命中）。
- C3 提前实施不再硬排除：从 `_NAME_FALLBACK_EXCLUDE` 移除「提前实施」，改为**追认候选**单独成类
  （`kind=adv_retroactive_candidate`），标「进行中提前实施，请确认是否追认」，与 G2 对齐；
  POC/售前仍排除（占位噪音）。
- C4 排序：进行中、授权区间与新单衔接（结束日临近新起算）、产品类别命中、最终用户硬锚点者优先；
  890821 应收敛 SSXM-2025-0714-1971 为首选追认候选。
- C5 代理商转售两级核查：识别合同名/当事人含渠道商而最终用户不同 → 增 findings：
  `agent_two_level_contract`（明确最终用户↔代理商已签合同）、
  `agent_two_level_acceptance`（明确我司↔代理商、代理商↔最终用户两级验收方式）。

### D. ONES fail-closed（`ones_client.py`）
- 暴露 `ones_available()`（复用权威脚本同名探针：CDP+ONES 标签+ct 登录态）。
- 封装 `_require_ones()`：查询前预检；`gql` 返回 `__err`/空 parse 时上抛 `OnesUnavailable`，
  **绝不返回「0 条=查无」**。R1/R1b/R4 捕获后显式 degraded（数据源不可用），verdict 抬升/转人工。
- 不改变既有正常路径返回；仅在通道异常时由「静默空」变「显式不可用」。

## 4. 验收标准（先于编码）

以三单实批为黄金 ground truth，新增 `tests/unit/test_approval_calibration_v18.py`：

1. **附件分类**：890834 OCR 文本→`renewal_confirmation`；890777 OCR 文本→`email_as_contract`；
   正常合同文本→`contract`。非合同类型 `build_risk_points` 不被调用（0 假 high）。
2. **图片 OCR 接线**：`read_attachment_text(png)` 经 tesseract 返回非空且含「中宏/发票/报价单」等字样（mock tesseract，单测不触网）。
3. **薄文本 PDF 回退**：构造「文本层极短+整页图」PDF → extract_method=ocr_pdf（用 mock，不依赖真实扫描）。
4. **R4 890821**：以 end_user=宁波通商银行为锚，候选首选 `SSXM-2025-0714-1971`（mock ones_client 返回实测形态）；
   出现 adv_retroactive_candidate + agent_two_level_acceptance；渠道商「华讯」不作召回主键。
5. **fail-closed**：ones_available=False / gql __err → 抛 OnesUnavailable，上层 degraded 含 ONES_UNAVAILABLE，
   不得出现「0 条=正常/查无」。
6. **不回归**：v1.7 的 12 用例 + 全量单测通过；v1.6 14 单拟合、v1.7 校准 verdict 不变（890780 同意等）。
7. **数据边界**：全仓静态检查——默认路径无任何把图片/合同字节发往非 127.0.0.1 的调用；vision 钩子默认 disabled。

在线终验（ONES/OA 实时，只读）：重跑三单，备注口径对齐 Rex 实批；ONES 不可用时 fail-closed。

## 5. 不做 / 边界

- 不做任何 OA 写操作（审批/退回/转发仍人工闸）。
- 本版不启用云端多模态（数据边界，见 B）。
- 不改 L3 受控规则库 22 条；非合同附件是「不套用」而非「删规则」。
- 890777「参考同客户 XSZS2512301185」：作为邮件代合同类型的历史参照提示输出（只读检索该合同交付/开票口径），不伪造其条款。
