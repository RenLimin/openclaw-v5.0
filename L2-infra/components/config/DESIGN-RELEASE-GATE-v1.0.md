# DESIGN — 系统级 Release Gate（发布门禁）v1.0

> 状态：**待审核**（红线：设计未审不建设）
> 层级：L2 基础设施 · 组件 config（与 `asset_gate.py` 同体系）
> 日期：2026-12-27 · 作者：Jerry
> 触发：BDMS 两起"后端测试全绿但功能不可用"事故（2026-12-27）

---

## 1. 背景与根因

2026-12-27 BDMS 连续两起缺陷，均**通过了全部后端 pytest（46 文件 0 失败）**却仍不可用：

| 事故 | 现象 | 根因 | 提交 |
|---|---|---|---|
| A | `/forecast` 无数据、按钮全死 | 模板 onclick 一处坏转义 → 整段内联 JS 解析失败 | `52a5eef`→修 `2b1fc6c` |
| B | `/revenue-analysis/overview/202611` 500 | 函数只认 dict，台账冻结快照是 list；测试只用旧 golden 夹具，未跑当前生产形态 | 修 `00ec0ec` |
| C（次生） | owner 被要求"硬刷新" | no-store 缓存头是事后补的；发布顺序倒置 | `6bdc898` |

**共性根因（一句话）**：交付判定停在"后端单测绿"，缺少**系统级、强制的、对真实运行形态的最后一公里验证**；且这类验证散落为各组件手写脚本（BDMS 已有 3 个 e2e 脚本但 pytest 默认不收集/用旧副本库），既不强制又重复造车。

这不是 BDMS 个例，是**系统工程缺陷**：任何带 Web UI / 常驻服务的组件都可能复发。

## 2. 业界最佳实践（2026-12 检索佐证）

- Smoke test 是"第一道发布闸"：每次发布自动跑，回答"这个构建值不值得测"，**快而浅**（screensnap / QA Labs 2026）。
- Web 发布 smoke 必查项：**加载时无红色 console error、主流程无 4xx/5xx、核心列表带数据渲染、静态资源无 404**（多份 2026 checklist 一致）。
- "release-day checklist" 明确含：**部署后对生产跑 smoke、CDN/缓存已 purge、回滚就绪**——对应本次"owner 打开即新版、零硬刷新"。
- 自动化优先级：**先自动化关键旅程的 functional smoke + 端点 API 测试**，再扩视觉/性能层。

结论：本设计的三层门禁（静态/集成/真机）正是业界 smoke pyramid 的标准形态，非自创。

## 3. 目标 / 非目标

**目标**
1. 任何 L3/L4 **带 Web UI 或常驻服务**的组件，宣称"可人工审核/可发布"前，必须通过统一的 Release Gate，且证据**机器可验证**（不能靠口头）。
2. 通用引擎在 L2 建**一次**；各组件只写**声明式契约**（不重造脚本）。
3. 覆盖今天三类缺陷：模板 JS 崩溃、真实形态 API 500、缓存/发布顺序。
4. 强制：接入**既有提交门禁链路** + 资产注册表，绕过即被阻断或显式可见。

**非目标**
- 不替代现有 pytest（逻辑正确性）/ asset_gate（资产合规）/ system-health-check（运行期巡检自愈）。
- 不做视觉回归、性能压测、跨浏览器矩阵（列入后续，非 v1.0）。
- 不做 CI 云端执行（v1.0 先在本机 + launchd；GitHub Actions 为可选扩展）。

## 4. 与现有资产的关系（复用，不重造）

| 现有资产 | 复用方式 |
|---|---|
| `skills/system-health-check/config/services.json` | **服务注册表单一事实源**：每个服务的 base_url、L1/L2 探针、fix 命令。Release Gate 读它，不另建服务清单 |
| `components/config/asset_gate.py`（staged/paths/range 三模式 + pre-commit/safe_commit/CI 三入口） | 沿用**单一判定入口 + 变更集三来源**架构；Release Gate 作为新增 gate 接入同一调用约定 |
| `capability_registry.py` / `registry.yaml` | 新增"是否带 Web UI / release 契约路径"维度，强制声明（类比既有 `scheduling:` 意图门禁） |
| BDMS `tests/e2e_all_pages.py`、`e2e_ui_regression.py`、`test_forecast_e2e.py` | 浏览器断言模式（pageerror/api 4xx/控件渲染）下沉为通用检查器；脚本本身收敛为契约引用 |
| BDMS `scripts/bdms_release_gate.py`（2026-12-27 已建，首个工作实现） | **参考实现**：通用引擎抽出后，BDMS 只留契约文件，脚本改为引擎的薄封装或删除 |

## 5. 架构

### 5.1 三层门禁金字塔

| 层 | 检查项 | 速度 | 触发点 | 拦截 |
|---|---|---|---|---|
| **L0 静态** | ① 变更触达的 HTML 模板：抽取内联 JS → `node --check`<br>② 前端 fetch/URL ↔ 后端注册路由对账（多/少/错即红） | 秒级 | **pre-commit**（按变更集，仅查触达组件） | 事故 A |
| **L1 集成** | ③ 服务须存活；契约声明的全部 GET 端点 × **当前真实账期/生产形态** → 非 2xx 即红<br>④ 所有 HTML 响应缓存头含 `no-store`（或契约显式豁免）<br>⑤ 核心只读端点返回体带数据（非空壳） | 十秒级 | **pre-push 或审核前**（服务已起时） | 事故 B、C |
| **L2 真机** | ⑥ Playwright headless 逐页加载：`pageerror=0`、console error=0、主表/核心控件非空渲染、关键按钮可点 | 分钟级 | **人工审核前必跑**（不进每次提交，避免拖慢）；launchd 可选定时 | 渲染中断/按钮死/真机才暴露的集成问题 |

设计原则：**便宜的检查前置（L0 拦语法），贵的检查后置（L2 把关审核态）**；任一层红即阻断，不得宣称可审核。

### 5.2 声明式契约（每组件一个，新增唯一负担）

路径约定：`<component>/release-gate.yaml`（BDMS 首个）。schema：

```yaml
service: bdms-web                 # 必须对应 services.json 的 key
base_url: http://127.0.0.1:8000
period_env: BDMS_PERIOD           # 当前真实账期来源；引擎解析实际值，禁止硬编码旧期
pages:                            # L2 真机 + L1 缓存头
  - path: /forecast
    must_contain: ["合计", "新签", "递延"]   # 主表渲染判据
    key_controls: ["#fc-upload-btn"]        # 关键控件须存在/可点
  - path: /revenue-analysis
api_get:                          # L1 全端点冒烟，{period} 运行期替换
  - /api/forecast/fivepart
  - /api/revenue-analysis/overview/{period}
exports:                          # 长超时单列
  - {path: /api/forecast/export?period={period}, timeout: 120}
cache:
  html: no-store                  # 强制；如需缓存须显式写理由
browser:
  enabled: true
  skip_paths: []
```

契约**既是文档又是机器输入**：新增页面/接口必须同步进契约，否则 L0/L1 对账直接红（防"加了页面没人验"）。

### 5.3 通用引擎（L2 建一次）

`L2-infra/components/config/release_gate.py`，子命令：

- `release_gate.py --component bdms-web [--level 0|1|2|all] [--fast]`
- `release_gate.py --all-changed --mode staged`（pre-commit 用：按变更集定位受影响组件，只跑其 L0）
- `release_gate.py --service <key>`：直接读 services.json 起的服务地址
- 输出：结构化（人读 + `--json`），末行固定 `RELEASE GATE: PASS/FAIL`，退出码 0/1（供门禁与 Agent 引用）

### 5.4 强制机制（"整个系统执行"的关键）

1. **注册即义务**：`registry.yaml` 带 Web UI 的能力必须声明 `release_gate: <契约路径>`；缺失 → `capability_registry --lifecycle --require-release-gate` 阻断（复刻现有 `--require-scheduling` 模式）。
2. **pre-commit 强制 L0**：`asset_gate` 增门，变更集触达某组件 `templates/**.html` 或前端 JS → 调引擎跑该组件 L0，失败阻断提交。
3. **pre-push / 审核前 L1+L2**：Agent 操作规则（RUN-RULES）增加硬条：
   **宣称"可人工审核"必须附上 `release_gate --level all` 的 PASS 实证（时间戳/提交 sha）**；无证据的"可审核"视为违规。这是把今天的口头承诺变成可审计动作。
4. **可见性**：system-health-check 巡检结果中并入各服务"最近一次 Gate 状态/时间"，过期或失败在健康报告显红（防"跑过一次就当一直好"）。
5. **绕过留痕**：任何 `--skip` 必须在提交信息/契约写明理由（类比调度意图豁免），无静默跳过。

## 6. 实施分期（审过后）

- **P1（通用引擎 + BDMS 迁移）**：抽 `release_gate.py`，建 BDMS 契约；现有 `bdms_release_gate.py` 收敛为引擎封装；L0 接 pre-commit。验收：对 `52a5eef`/`00ec0ec` 两版历史代码各跑一次，Gate 必须**红**；对当前代码必须**绿**（故障注入双向验证）。
- **P2（注册义务 + L1）**：registry 增 `release_gate` 维度 + 生命周期门禁；其余带 Web 组件（cockpit:8391、delivery-center 等）补契约。
- **P3（L2 真机 + 健康报告并入 + launchd 定时）**：全服务真机巡检与状态留痕。

## 7. 验收标准（Definition of Done）

1. 引擎对**已知坏提交**（事故 A/B 版本）确定性报红，对当前生产代码报绿（双向，非自证）。
2. BDMS 之外至少 1 个 Web 组件仅靠"写契约"即接入，零定制脚本（证明通用性、非重造）。
3. pre-commit 对触达模板的改动强制跑 L0 并能阻断（实测）。
4. 无 PASS 证据时，流程上无法合规宣称"可人工审核"。
5. 全量设计/验收文档入 `docs/operations` 与 registry，资产清单对齐。

## 8. 风险与对策

- **L2 慢拖慢开发** → 仅审核前/定时跑，L0/L1 前置；`--fast` 跳过浏览器。
- **测试污染生产库** → L1/L2 只做 GET 只读；需要写路径的 E2E 沿用"库副本 + 自起端口"（现有 e2e 模式），与生产形态检查分离。
- **服务未起时误报** → 引擎先读 services.json 探活，未起则明确报"服务未运行"并给 fix 命令，不混同于缺陷。
- **契约腐烂（加页面不登记）** → L0 路由/页面对账 + registry 义务双保险。
- **headless 环境差异** → 复用已验证的 Playwright Chromium 缓存（ones-export 已用）。

## 9. 决策请点

1. 是否同意"三层金字塔 + 声明式契约 + 通用引擎"总体方向？
2. 强制力度：L0 入 pre-commit（必）、L1 是否入 pre-push？L2 仅审核前 + 定时是否足够？
3. 首批接入范围：仅 BDMS，还是连同 cockpit/delivery-center 一并 P1？
