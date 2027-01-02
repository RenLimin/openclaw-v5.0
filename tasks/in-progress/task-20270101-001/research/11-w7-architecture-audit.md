# W7 · v8.0 架构符合度与资产完成度审计报告

> 日期：2027-01-02 · 阶段 W7-A（只读）  
> 扫描器：`research/w7_layer_audit.py`、`research/w7_completeness_audit.py`（均复用 registry 单一资产口径）  
> 快照：1572 个自建代码文件（L2=494 / L3=326 / L4=752，已排除 .venv/site-packages/node_modules/__pycache__）

## 0. 结论

- **资产登记无缺口**（coverage 81/81 = 100%）；**组件测试全覆盖**（49 个组件 0 个有码无测）；**组件文档全齐**（0 缺失，系统用 DESIGN/VERIFICATION/OPERATIONS 命名）。
- 真缺口集中在两处：**6 个 skill 有代码无任何测试**（可直接补）；**L4→L2 跨层技术债 27 处**（需重构，owner 裁决）。

## 1. 层依赖方向（W7-D01/D02/D03）

扫描器初报 134 条「路径引用」，经证据复核后分类：

| 方向 | 原始命中 | 复核结论 |
|---|---|---|
| L2→L3/L4 | 107 | **102 条合法**：config/system-asset-inventory/system-governor/full-audit 等**治理横切工具**，职责就是扫全仓，路径串非依赖（已进扫描器 allowlist）；4 条测试夹具；**1 条真反向依赖** ↓ |
| L4→L2 | 27 | **真架构债**，见 §1.1 |
| L3→上层 | 0 | 干净 |
| L3/L4 直连运行时 API | 164 候选→复核 | **0 真违规**：命中全是 `.openclaw/` 数据路径、端口避让注释，非 API 调用 |

> 2027-01-02 扫描器已加治理工具 allowlist，噪音 107→5（4 测试夹具 + 1 真反向）。

### 1.1 L4→L2 跨层调用（27 处，需重构，**不自动改**）

违反 01 §2「L4→L2 禁止（跨层调用）」。两类模式：

**A. 6 个 Web 应用直连 `L2/components/web-common`**（模板/静态资源）
- fin-l4、office-contract、cissp-trainer、bangcle-ppt、delivery-center(v2)、bdms 的 `web/main.py`
- 正解：web-common 是**通用 Web 基座 → 应上收到 L3**（dms-framework 已有 Web 框架契约），L4 经 L3 引用。

**B. L4 经 `sys.path.insert` 直调 L2 能力脚本**
- delivery-center collectors → `L2/browser-automation/scripts`（3 处）
- bangcle-contract → `L2/ocr-digitalization/scripts`、`L2/ai-knowledge-base`、`L2/browser-automation/ensure_chrome.py`（多处）
- customer-project-register render/check.py → `L2/prompts/tools`
- 正解：经 L3 端口/契约调用，不直接 sys.path 穿透。

### 1.2 唯一 L2→L4 反向依赖（1 处）

- `L2/components/browser-automation/scripts/browser_session.py:52` 硬编码 `sys.path` 引 `L4/bdms/src` 的 `BrowserAdapter`。
- 文件内注释已自认「本组件应自包含」——**架构倒置**：adapter 应下沉 L1/L2。重构裁决项。

## 2. 资产完成度（W7-D07/D09）

### 2.1 6 个 skill 有代码无任何测试（**本波直接补 smoke test**）

| skill | 层 | 脚本 | LOC | 可测纯逻辑 |
|---|---|---|---|---|
| meeting-minutes | L2 | verify_minutes.py 等 | 257 | UTF-8/quote 匹配/待办四要素校验 |
| ocr-digitalization | L2 | ocr_engine/backends | 1784 | 薄包装组件（组件本身有 7 测试），补 skill 冒烟 |
| pdf-toolkit | L2 | pdf_ops.py | 151 | merge/split/rotate/extract |
| ones-browser-export | L4 | oa_todo_dist/oa_workflow_ones | 642 | 只读导出，补 CLI 冒烟/降级 |
| product-manager-expert | L4 | audit_kb/rebuild_embeddings | 320 | KB 结构校验（A/B 维度） |
| wecomcli-contact | L4 | wecom_contact.py | 169 | 只读查询 + errcode 850002 显式降级 |

### 2.2 组件：测试 0 缺口、文档 0 缺口 ✅

## 3. 生命周期收口（W7-D05/D06）

### 3.1 2 个 draft —— 已转 stable（2027-01-02 owner W7-C sign-off）

owner 2027-01-02 12:40 webchat「按你的建议全部推进」= stage-2 sign-off，两资产已置 `lifecycle: stable`：
- `customer-project-register`（CPR）：转 stable 前复验 **190 passed / 3 skipped**（3 skip 均为 `CPR_RUN_LIVE=1` opt-in 真实外部冲烟，已逐条复核为设计内跳过）；`cpr/health.py` OK。**`cdi.use_cpr` 运行时三态 flag 仍默认 off**（独立安全门，不随 stable 自动开）。已在 VERIFICATION-v1.0.md 留 Stage-2 记录。
- `skill-custom-asset-assessment`：self_test 全过；release-gate.yaml 补 `stable_signoff` 指纹 + promoted_from_head；self_test 的 FDE 断言已从 draft 分支联动改为 stable+signoff 分支（fail-closed 保持）。

### 3.2 8 个 deprecated —— 物理归档终态已达成，无需删除（2027-01-02 核实）

ones-export / ones-auth / script-output-compressor / script-self-audit / script-session-ctx-watch / session-isolation-sharing / cissp-learning / bdms-revenue-analysis-legacy。
核实结论：8 个的 entry 已全部落在 `.deprecated/` 目录（L2 `L2-infra/{scripts,components}/.deprecated/`、L4 `L4-proprietary/components/.deprecated/`），registry 已标 deprecated —— **归档终态已达成**。删除属不可逆，且归档不影响调度/入口，保留即为正确终态，不再做物理删除。

## 4. 调度健康（W7-D10）

`scheduler-guard/audit.py --json` rc=0：inconsistent/unscheduled/orphan/unwired/failed/hygiene 六项全 0（本轮前已修复，见提交 4464adb3）。

## 5. W7-B 直接补齐清单（已完成）

- [x] B1–B6：为 §2.1 六个 skill 补 self_test.sh（隔离 mktemp、set -euo pipefail、绝对路径、git 基线自检）：
  - meeting-minutes（合格/缺模块/废弃术语/引用匹配/缺失文件）
  - pdf-toolkit（merge/split/rotate/extract/越界页码，真实 pypdf 往返）
  - ocr-digitalization（语法/CLI 缺参/--help；组件 7 测试已覆盖引擎；单文件版为旧兼容实现→W7-C 重构）
  - product-manager-expert（audit_kb 合法/坏 db/缺失 db/JSON 报告，构造真实 schema 夹具）
  - wecomcli-contact（_fmt_user 归一去重/850002 降级路径/CLI 无参）
  - ones-browser-export（纯函数日期/编号/授权门控；无会话显式降级不 hang）
- [x] B7：层依赖扫描器治理工具 allowlist（噪音 107→5），已纳入审计脚本。

**完成度缺口已清零：组件 0 无测 / skill 0 无测 / 文档 0 缺失。**

## 6. W7-C 裁决清单（不擅动）

- C1：web-common 上收 L3 + 6 个 L4 Web 应用改经 L3（重构）。
- C2：browser/ocr/aikb 的 L4 sys.path 穿透改 L3 端口（重构）。
- C3：browser_session.py 的 BrowserAdapter 下沉 L1/L2（架构倒置修复）。
- C4：2 个 draft 是否转 stable。
- C5：8 个 deprecated 是否归档/删除。
- C6（既有）：C-09/C-16 安全级别仍待 owner 明示。
