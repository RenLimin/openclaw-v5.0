# DESIGN — Web UI 交付根治（设计入库门 + 前端规范静态门 + 视觉 CI 接线）v1.0

> 状态：**待审核**（红线：设计未审不建设）
> 层级：L2 基础设施 · 组件 config（与 `asset_gate.py` / `release_gate.py` 同体系）
> 日期：2026-12-28 · 作者：Jerry
> 触发：owner 2026-12-28 /forecast 五问后追问——"为什么每次由我发现问题？能否从根本上解决"

---

## 1. 背景与根因（事故复盘，不放马后炮）

`/forecast` 五问（按钮乱/原生 title/手写弹窗/白底绕过主题/视觉无回归）看似前端细节，
根因审计暴露**三个机制洞**，全部有证据：

| # | 机制洞 | 证据 |
|---|---|---|
| A | **设计文档从未入库，门禁却判它"有设计"** | `DESIGN-FORECAST-FIVEPART-UI-v3.0/v3.3.md` 2026-12-24 生成，至 2026-12-28 仍 `git status ??`；`git log` 查无。`_asset_docs()` 用 `os.walk` 读**工作树存在性**而非 `git ls-files`，未入库文件照样让"生命周期·设计"门变绿 |
| B | **设计要求（v3.3 §Q7：自定义 tooltip + 同源 modal）无任何机器校验** | 前端规范散在 SKILL.md/ADR-202610-033，是文字不是门禁；实现用了原生 title、①⑤段无 modal，全部后端测试绿 |
| C | **视觉 CI 是空壳** | `web-common-visual.yml` 只 `pytest --collect-only`（注释自认"需要配置启动服务"），从不真跑；bdms 视觉用例缺 `/forecast`，无 golden |

**时间线放大了问题**：forecast 页面 2026-11-08 入库（`adb135e`），Release Gate 引擎
2026-12-27 才诞生（`5b4242e`）——存量页面早于门禁 50 天，门禁默认只管新增，存量欠账无人补。

**一句话根因**：质量规则长期停留在"设计稿 / SKILL 文字 / owner 的眼睛"，
没有转成**提交时强制、CI 兜底、对存量有基线**的机器门。这与仓库既有事故同型
（"规则只在 AGENTS.md"/"建了没接线"/"装了护栏没通电"）。

## 2. 业界最佳实践（佐证方向，非自创）

- **Shift-left / lint-as-contract**：可静态判定的规范（禁硬编码色、禁裸 DOM 弹窗、
  禁未定义设计 token）应在 pre-commit 用 lint 拦截，而非靠评审或事后像素对比。
  Stylelint（declaration-property-value-disallowed-list）、ESLint design-token 规则、
  Shopify Polaris / Atlassian ADG 的 CI token-lint 同此模式。
- **Design doc as gated artifact**：Google Design Doc/RFC 文化要求设计先于实现入库评审；
  ADR Guard 对被监视路径变更"无决策记录即 fail"。本仓 `--require-design` 已是此模式，
  只是数据源错（读工作树不读 git）。
- **Visual regression 分层**：像素对比对渲染环境敏感（字体/抗锯齿/平台），主流做法是
  **固定 CI 容器环境跑像素**，跨平台/需后端数据的场景降级为**结构断言**（DOM/控件/无 console error）。
  本仓 Release Gate L0/L2 已有结构断言，视觉门只补"固定环境可跑的部分"。

## 3. 目标 / 非目标

**目标（对应 owner 批准的 ③→①→②）**
1. **③ 设计入库门**：设计文档存在性只认 `git` 已跟踪；堵住"未入库设计让门变绿"。
   本次先把 v3.0/v3.3 补入库。
2. **③ 前端规范静态门**（新增 L0 门）：把 SKILL/ADR 的前端铁律机器化——
   禁手写 modal、禁硬编码颜色（必须走主题变量）、禁引用未定义 CSS 变量；
   提交时（staged/paths）与 CI（range）同一判定。
3. **① 存量补扫**：Release Gate 诞生前的带 Web 组件补契约或显式豁免；
   前端规范门对存量建立基线白名单（技术债显式可见，增量不复发）。
4. **② 视觉 CI 接线**：把空壳 workflow 改为真跑——固定环境可跑的（examples，file://）
   必跑必拦；需后端服务/生产数据的业务用例由既有 service_guard 自动 skip（不假绿）。

**非目标**
- 不在 CI（ubuntu）跑 bdms 等业务组件的像素对比：golden 在 arm64 macOS 截取，
  跨平台字体/抗锯齿漂移会制造误报；业务像素门保留在**本机 L2**（审核前手动跑）。
- 不重写 Release Gate 三层架构、不改 service_guard 三态语义。
- 不做 CSS/JS 的全量 lint 体系（只固化本次事故对应的高价值规则，后续按需扩）。
- 不替其他会话在途文件收尾（api.py、collectors、他会话 7 个视觉 test 等不碰）。

## 4. 架构

### 4.1 三件交付物与挂载点

| 交付物 | 新增/改动 | 挂载 | 拦截形态 |
|---|---|---|---|
| D1 设计入库修正 | 改 `capability_registry.py::_asset_docs` | 既有第 6 门 `--require-design` | 设计文档必须 git 已跟踪 |
| D2 前端规范静态门 | 新增 `web_ui_convention_check.py` + asset_gate 第 15 门 | pre-commit/safe_commit/CI 三处 | 变更触达的模板违规即 exit=1 |
| D3 存量基线 + 补契约 | 生成 `web_ui_baseline.yaml`；补/豁免 4 个存量带 Web 组件 | coverage/release-gate 既有门 | 存量显式登记，增量强制 |
| D4 视觉 CI 接线 | 改 `web-common-visual.yml`（去 collect-only） | GitHub Actions | examples 真跑；业务无服务自动 skip |

### 4.2 D2 前端规范静态门规则（v1.0 只固化本次事故规则）

输入：变更集（staged / paths-file / range），只筛 `*.html` 且路径含 `/templates/`
（web-common 组件库自身与 examples 作为权威实现，纳入但走白名单）。

| 规则 | 禁用模式 | 正确做法 | 对应五问 |
|---|---|---|---|
| R1 禁手写弹窗 | 模板内联 JS 出现 `document.createElement` 且同片段构造 `position:fixed` 遮罩 | 复用 web-common `modal.js`（openModal/Modal.open） | 问3 |
| R2 禁硬编码颜色 | 元素 style 或 `<style>` 内出现 `(background\|color\|border):\s*#hex` / 裸 `#fff` | 用 `var(--c-*)` 主题变量 | 问4 |
| R3 禁未定义变量 | 引用 `var(--xxx)` 但该变量在 web-common tokens/layout/components CSS 中无定义 | 用已定义变量或先在 tokens 定义 | 问4（--c-bg-soft） |
| R4 tooltip 仅告警 | 五段/穿透类交互只挂原生 `title` 而无 `data-tip` | 自定义 data-tip 气泡（title 兜底） | 问1 |

- R1/R2/R3 = **阻断**（exit 1）；R4 = **告警**（exit 0，打印），因全站改造面大，v1.0 不阻断。
- 阈值豁免：基线文件 `web_ui_baseline.yaml` 显式登记存量命中（file:line:rule + 原因 + 登记日期），
  基线内不拦、基线外（新增/改动引入）必拦——技术债可见且不复发。
- 只读：不写文件、不改工作树。

### 4.3 误报控制（必须先验证再开阻断）

- 全仓 93 个已入库 html 实测：硬编码色集中 10 文件（bdms 24 / web-common 10 / fin-l4 2 / finance-engine 3），
  createElement 弹窗若干 → 进基线；其余为干净增量面。
- R2 允许：组件库自身定义处（web-common CSS）、白名单注释 `<!-- ui-lint-allow: R2 原因 -->`（应急可审计）。
- R3 变量定义源 = web-common `static/css/*.css` 内 `--xxx:` 声明的并集；变量未定义才报。
- 门脚本必须有 `--self-test`/隔离用例：构造违规样本→exit1、合规样本→exit0（worktree 双向验证后才接门）。

### 4.4 D4 视觉 CI 的诚实语义

- CI（ubuntu）只跑**不依赖后端服务/生产数据**的用例：examples（`file://`）。
- 业务组件（bdms/fin-l4/office-contract/delivery-center）在 CI 无服务 → service_guard 自动 skip，
  workflow **不得把全 skip 当成功掩盖**：增加一道"至少 examples 真跑且通过"的断言；
  业务用例的强制点保留在本机 Release Gate L2（人工审核前）。
- workflow 去 `--collect-only`，改为真 `pytest tests/visual/examples`，失败传 diff artifact（既有上传步骤保留）。

## 5. 验收标准（DoD，建成后逐条机器/真机验证）

1. D1：临时把某设计文件 `git rm --cached`（保留磁盘）→ `--require-design` exit=1；还原后 exit=0。
   v3.0/v3.3 已入库（`git ls-files` 可查）。
2. D2：worktree 隔离注入 ①手写 fixed 弹窗 ②`background:#fff` ③`var(--c-bg-soft)` →
   门 exit=1 且分别命中 R1/R2/R3；删除注入后 exit=0；基线内存量不拦。
3. D2 接入 asset_gate 第 15 门，staged/paths/range 三模式均生效；pre-commit 真实拦截一次演练。
4. D3：4 个存量带 Web 组件（dms-framework/finance-engine/bangcle-ppt/web-common）
   要么有 release-gate 契约、要么 registry 写 `release_gate_exempt` 理由；`--require-release-gate` 全绿。
   存量违规全部进 `web_ui_baseline.yaml`，无"野生"命中。
5. D4：`web-common-visual.yml` 在 PR 上真跑 examples 且通过；断网/无服务时业务用例显式 skip 而非假绿；
   至少 examples 通过的断言存在。
6. 全量 `asset_gate --mode all` 绿；bdms Release Gate L0/L1 真机 PASS；
   不夹带、不修改其他会话在途文件；用 safe_commit 精确提交。

## 6. 风险与回滚

- 风险：静态规则误伤（如合法内联色）。缓解：基线 + 行内豁免注释 + R4 先告警；规则可单条 `--disable R2`。
- 风险：CI 改 workflow 与他会话冲突。缓解：只动 `web-common-visual.yml` 一个文件，提交前确认无在途修改。
- 回滚：D2 门在 asset_gate 中以独立门号接入，回退只需删第 15 门调用；D1/D3/D4 均为独立提交，可单独 revert。

## 7. 提交计划（每步独立可回滚，均走 safe_commit）

- C1 设计文档（本文件）+ 补 v3.0/v3.3 入库（dogfooding：设计先于代码）
- C2 D1 `_asset_docs` git 跟踪修正 + 隔离双向验证
- C3 D2 `web_ui_convention_check.py` + 自测 + asset_gate 第 15 门
- C4 D3 存量基线 + 4 组件契约/豁免
- C5 D4 视觉 CI workflow 接线

---

## 8. 交付记录（v1.1，2026-12-28）

owner 批准"全部做，按 ③→①→②"，已全量落地，5 个提交（HEAD=e9f0a61，已推）：

| 提交 | 交付物 | DoD 对应 |
|---|---|---|
| `d792d9f` | 设计本文 + 补入库五段 UI 设计 v3.0/v3.3（dogfooding：设计先于代码） | — |
| `580a80f` | D1 `_asset_docs` 只认 git 已跟踪 | DoD#1 ✅（未跟踪假设计不计入；已入库设计仍计入） |
| `c1aa7b4` | D2 `web_ui_convention_check.py`（R1-R4）+ asset_gate 第 15 门 + forecast 自身 2 处背景改净 | DoD#2/#3 ✅（worktree 双向：违规三规则齐中 exit1；合规+豁免 exit0） |
| `5cbbc28` | D3 3 契约（dms-framework/bangcle-ppt）+ 2 实证豁免（finance-engine Web 断链、web-common 纯库） | DoD#4 ✅ |
| `e9f0a61` | D4 视觉 CI 接线 + bdms 视觉用例对齐真实路由（删 2 个下线页用例+golden，更新陈旧 golden） | DoD#5 ✅（examples 真跑；业务无服务自动 skip） |

**验收终态**：asset_gate 全量 PASS（15 门）；全组件 Release Gate L0 PASS（含新增 2 契约）；
健康巡检健康 1/Gate PASS；bdms 视觉 8 用例 + examples 全 PASS；HEAD=origin/main。

**门禁补扫抓出的新真实缺陷（根治价值的实证）**：
1. finance-engine Web 层断链：`web/__init__.py`/`run_web.py` import `finance_engine.core.web.main`，
   但 `core/` 下无 `web/` → 任何 web 启动 ModuleNotFoundError（已按实证豁免登记）。
2. bdms 视觉用例指向已下线页（/dashboard、/report 404，2026-12-18 第二轮精简）却仍挂 golden；
   现用例与 7 条真实路由对齐。
3. bdms 旧 golden 截于 2026-11-02，未随 12-18/12-20 演进更新（陈旧基准，非回归）。

**遗留（已闭环，2026-12-28）**：finance-engine Web 修复 → 已立任务 `task-20261228-finance-web-and-bdms-forecast` 并按 `ADR-202609-030` 根治：L3 侧错位 Web/CLI/服务副本（`5ce9869` 拆分残留，import 指向不存在的 `core.web`）已移除，Web/CLI/服务归 L4 `fin-l4`；registry 已解除 `release_gate_exempt` 并补 L0 契约。详见 `DESIGN-FINANCE-WEB-FIX-v1.0.md`；
存量前端技术债 10 个签名在 `web_ui_baseline.yaml`，清债后 `--update-baseline` 收敛。
