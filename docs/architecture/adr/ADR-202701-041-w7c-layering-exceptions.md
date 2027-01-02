# ADR-202701-041: W7-C 跨层运行时适配例外与分层修正

- 状态：Accepted（owner 2027-01-02 12:40 webchat「按你的建议全部推进」）
- 日期：2027-01-02
- 关联：docs/architecture/v8/01-layering-contract.md（L91 绕过/扩展须走 ADR）；
  W7-A 审计（research/11-w7-architecture-audit.md）；W7-C 设计（research/12-w7c-refactor-design.md）

## 背景

W7-A 层依赖审计发现 27 处 L4→L2 穿透 + 1 处 L2→L4 反向依赖。
W7-C 已消除/修正三类：

| 批次 | 内容 | 状态 |
|---|---|---|
| 批次1 | 2 draft → stable | ✅ 提交 66c7590 |
| 批次A | BrowserAdapter 依赖反转（L2 BrowserPort 端口 + L4 注入） | ✅ 提交 129cae7f |
| 批次B | web-common 上收 L3（消除 6 处 L4→L2 直连） | ✅ 提交 008e8e69 + 394fef30 |
| 批次C | 剩余穿透分类处置（本 ADR + allowlist + 可逆收敛） | ✅ 本 ADR |

## 处置后的层扫描结果

- L4→L2：27 → 18（web-common 6 处已消；剩余 18 处为允许例外或待 L3 端口）
- **C7 后**：L4→L2 cat1 2 处消除（见下）→ 16
- L2→L3/L4：1 真反向（BrowserAdapter）已消；剩余 4 处为测试夹具（allowlist）
- L3→上层：0

## 例外登记（allowlist + ADR，v8 契约预留「运行时适配例外」条款）

### 类别1：合同本体业务语义 → 走 L3 contract-management 端口（优先路径）

`bangcle-contract/contract_review/ontology_bridge/*`（bridge/connector/oa_connector/registry）
引用 L2 ai-knowledge-base（AIKB/ProposalService/Toolchain/WritebackConnector/IdentityService）。
**处置**：已收敛四份重复 `_ensure_paths` 为单点 `_paths.py`（本 ADR 提交）；
**C7 已完成（2027-01-02）**：L3 `contract-management` 新增 `ontology_runtime`
运行时端口（`ensure_l2_paths()` 集中 L3→L2 路径注入 + `load_ontology()` re-export 9 符号）；
L4 侧 `_paths.py`/`_bootstrap.py` 改为 L4→L3 端口委托（只注入 L3 根，不再出现 L2 层路径
字面量），ADR-041 类别1 两条 allowlist 登记**已移除**。层扫描例外 19→15（C9 -2 + C7 -2）。

### 类别2：纯通用能力（无业务语义）→ allowlist 例外，不造 L3 薄包装

| 位置 | L2 目标 | 类别 |
|---|---|---|
| bangcle-contract/contract_review/digitize.py:110 | ocr-digitalization/scripts | OCR 通用引擎 |
| delivery-center `collectors/_browser_batch.py`（C9 已收敛） | browser-automation/scripts | 浏览器批处理（单点桥，三处调用已收） |
| customer-delivery-intelligence/runner/docx_bridge.py:14 | office-generation/src | Office 渲染引擎 |
| customer-project-register/cpr/render/check.py:18 | prompts/tools/check_answer_contract.py | 答案校验 CLI（进程外） |

理由：OCR/browser/office/prompts 均为跨层通用设施，无业务语义；L3 无对应端口组件，
硬造薄包装=过度设计。C8（2027-01-02）已补：两组件 pyproject.toml 打包定义
（office-engine / ocr-engine）+ L4 消费方路径降级 fallback（digitize 默认源由包元数据推导，docx_bridge 优先已安装包）。

### 类别3：进程外 CLI / 治理薄入口 / 测试夹具

| 位置 | 处置 |
|---|---|
| bangcle-contract/services/oa/enhance/ones_channel.py:29-30 | ensure_chrome.py 进程外调用（运维 CLI），allowlist |
| bdms/scripts/bdms_release_gate.py:18 | L2 release_gate.py 治理薄入口（方向正确），allowlist |
| customer-project-register/tests/test_render_slice8.py:36 | 测试夹具，allowlist（相对推导，可移植性正确） |
| bangcle-contract/tests/unit/test_oa_approval.py:273 | **已修**：硬编码 /Users/bangcle 绝对路径 → REPO_ROOT 相对推导 |
| knowledge-base/tests/test_kb_*.py | 测试夹具（tmp_path 字符串），allowlist |

### 类别4：已消除项复核

- BrowserAdapter 反向依赖：DIP 后 L2 无 L4 引用（browser_session 只持 BrowserPort）
- web-common：6 处 L4 直连消除，URL `/static/web-common` 不变

## 门禁联动

- 层扫描器（w7_layer_audit.py）REVIEW/allowlist 机制登记以上例外；新增例外须本 ADR 追加。
- v8 契约 01-layering-contract.md 补充「运行时适配例外 allowlist+ADR」成文条款（随本 ADR 提交）。

## 后续待办（需 owner/建设窗口）

- ~~C7：L3 contract-management 补 `ontology_runtime` 端口，消除类别1的 4 处 bridge 穿透~~ **✅ 2027-01-02 完成**：`ontology_runtime.py`（ensure_l2_paths + load_ontology 9 符号），L4 `_paths.py`/`_bootstrap.py` 改 L4→L3 委托，cat1 2 条登记移除；L3 测试 147 passed（purity 白名单 + 措辞去专有 token）、L4 666 passed
- ~~C8：ocr_engine / office-generation 打包为可安装包（消除 sys.path 手法）~~ **✅ 2027-01-02 完成（打包定义 + 双通道降级）**：两组件新增 pyproject.toml；digitize `_default_l2_scripts_dir` 改包元数据推导（未安装回退仓内），docx_bridge 优先已安装包；彻底消除需环境 `pip install -e`（PEP 668 环境策略，待执行窗口）
- ~~C9：delivery-center 三处 collector 重复回退块抽共用 `_browser_batch.py`（L4 内部收敛）~~ **✅ 2027-01-02 完成**：单点 `_browser_batch.py`（`make_batch()`/`load_browser_batch()`），三处调用收敛，穿透 3 处→1 处（allowlist 同步迁移），delivery-center 测试 252 passed；最终消除待 C8 打包

## 签名

owner Limin Ren（2027-01-02 12:40 授权「按你的建议全部推进」）
