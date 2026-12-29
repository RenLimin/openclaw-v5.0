# LEV-11 实测判定：document-extract 是否接入 L1

> 2026-12-29 · 整改执行 Wave 2 · 状态：**判定完成（不接入）**

## 背景（08 Part 2.3 原文）

> ocr-digitalization | `document-extract`（未启用） | OCR 自研保留（官方无 OCR 签名检测）；document-extract 经 **LEV-11** 实测后决定是否补基础提取

## 实测过程（2026-12-29）

| 检查项 | 结果 |
|---|---|
| `document-extract` 插件是否安装 | **未安装**（`~/.openclaw/plugins/` 仅 feedback-guard/model-scheduling；openclaw.json 无该插件条目） |
| 是否可真机实测 | **不可**（无插件本体可调） |
| 自研 PDF 链是否已覆盖基础提取 | **已覆盖**：pdf-toolkit（页面级 merge/split/rotate/extract）+ ocr-digitalization（扫描件→文本+签名检测）+ nano-pdf（OpenClaw 内置内容编辑） |
| 官方插件是否提供自研缺失的**签名/印章检测** | **否**（官方 document-extract 无 OCR 签名检测，见 2.3 表格） |

## 判定

**document-extract 不接入 L1。** 理由：

1. **未启用**：插件未安装，接入=先引入官方运行时绑定件，违反「官方插件经 L1 抽象接入、不替换自研 L2 逻辑」原则（Part 2.3）。
2. **能力已覆盖**：自研链（pdf-toolkit + ocr-digitalization + nano-pdf）已覆盖 PDF 页面操作、扫描件 OCR、内容编辑全流程；document-extract 的「基础文本提取」已被 pdf-toolkit `extract` + OCR 文本输出覆盖。
3. **唯一缺口（签名/印章检测）官方没有**：OCR 自研的签名检测是差异化能力，官方不提供。

## 后续

- 若未来启用 document-extract：按 Part 2.3 原则，作为 L1 运行时实现之一接入抽象契约，**不替换**自研 OCR。
- 本判定不改 registry（ocr-digitalization 条目已登记，LEV-02 已回填 `runtime_binding: none`）。

---
*LEV-11 · 实测结论与 08 方案一致（「不接入」），无方案推翻，继续 Wave 2。*
