# VERIFICATION · OA 757 销售合同审批校准 v1.8

- 日期：2026-12-04
- 设计：DESIGN-DETAIL-contract-approval-calibration-v1.8.md
- 范围：附件类型分类 + 图片/薄文本扫描件本地 OCR 接线 + R4 反查修正（最终用户硬锚点/提前实施追认/代理商两级）+ ONES fail-closed
- 数据边界（Rex 2026-12-04 17:13 拍板「同意」）：默认仅本地 tesseract OCR，不外发；云端多模态默认关闭、需逐次授权。本版未启用任何云端外发。

## 1. 单元测试

- 新增 `tests/unit/test_approval_calibration_v18.py`：**12 用例全过**
  - A 附件分类（890834 续约确认 / 890777 邮件代合同 / 正式合同）；非合同 is_contract=False。
  - B PNG 走本地 OCR（mock tesseract）；薄文本层 PDF 回退 ocr_pdf。
  - C 890821：1971 入候选且打 is_advance、渠道商「华讯」自有项目被最终用户锚点滤除；
    lineage 出 adv_retroactive_candidate + agent_two_level_contract + agent_two_level_acceptance。
  - D gql 静默 `__err` → OnesUnavailable；ones_available=False → ensure_available 阻断。
  - 非合同附件三项合同条款核查豁免（无 manual）；正式合同缺原文仍转人工（不泄漏豁免）。
  - 数据边界：OCR/分类代码无远端 POST/urlopen，纯本地模块无任何 http(s) 地址。
- 更新 `tests/unit/test_lineage.py`：补全新增项目级通道/project_status 的 mock（断言不变：POC 仍排除、普通前序空档 fallback 仍成立）。
- **全量：514 passed, 2 skipped, 1 deselected**
  （deselect=test_c5_assigner_module_degrades，企微环境依赖，与本版无关，v1.7 即如此）。
- v1.7 12 用例、v1.6 拟合未回归。

## 2. 在线终验（OA + ONES 实时，只读，2026-12-04 17:39–17:40）

重跑 Rex 已手动审批的三单（`--no-discover --requestid 890834 890777 890821`），
输出 `tmp/oa-approval-20261204-v18/`：

| 单据 | Rex 实批 | v1.8 引擎 | 关键证据 |
|---|---|---|---|
| 890834 东莞证券续约 | 续约确认须明确服务分项期限（关联 XSZS2512010980），流程通过 | **同意** | 附件 method=ocr_pdf（薄文本层扫描 PDF 渲染 OCR，538 字含「顺延壹年」）→ renewal_confirmation，0 假 high；专属核查「对照原合同 XSZS2512010980 明确各服务分项期限」 |
| 890777 中宏人寿 | 客户内部不走合同、邮件截图代走、开票回款；参考同客户 XSZS；批准 | **同意** | method=ocr_image（本地 tesseract，544 字）→ email_as_contract，0 假 high；三项合同条款核查豁免（不再误判「待原文」） |
| 890821 华讯/宁波通商 | 追认提前实施 SSXM-2025-0714-1971 + 两级验收；退回补充 | **退回补充（待人工复核）** | R4 最终用户硬锚点项目级反查命中 1971（adv_retroactive_candidate，授权 2025-07-14~2026-07-13）+ agent_two_level_contract/acceptance；渠道商「上海华讯」项目被锚点滤除；保留真实甲方主体 high（docx 5433 字确无「甲方」） |

三单 verdict 与 Rex 手动结果一致。R2 概算三单均「一致」（有效会话）。

## 3. fail-closed 实测

- 排查中实证：CDP ONES 标签丢失时旧路径 `gql` 返回 `{"__err":"parse","__raw":""}`，
  连已知存在的 SSXM-2026-0917-2503 都 project_by_code=None（通道异常被当查无）。
- v1.8：`_strict_gql` 将静默错误转译为 OnesUnavailable；`ensure_available()` 阶段预检。
- 正常态探针 `ones_available() = True`（终验时）；单测覆盖不可用态上抛、禁止 0 条当真空。

## 4. 改动清单

- 新增 `services/oa/enhance/attachment_kind.py`（附件类型分类器）。
- 改 `services/oa/enhance/attachment.py`：read_attachment 返回 {text,method,quality}；
  图片本地 OCR；薄文本层 PDF 渲染 OCR 比对采信。
- 改 `services/oa/enhance/ones_client.py`：OnesUnavailable / ones_available / ensure_available / _strict_gql。
- 改 `services/oa/enhance/lineage.py`：最终用户硬锚点 + 项目级通道；提前实施改追认候选；
  代理商转售两级合同/验收核查；不再排除「提前实施」。
- 改 `services/oa/enhance/checks.py`：非合同附件三项合同条款核查豁免。
- 改 `services/oa/enhance/orchestrator.py` / `remark.py`：分类前置、非合同跳过 R3、类型专属提示。
- 新增本 VERIFICATION + DESIGN v1.8；新增/更新单测。

## 5. 边界

- 全程 OA 只读，无任何审批/退回/转发写操作。
- 未启用云端多模态；客户截图/合同字节不出本机。
- 未改 L3 受控 22 规则；非合同附件是「不套用」而非删规则。
