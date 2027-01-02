# W7-C 跨层架构债重构设计（v1.0，2027-01-02）

> 依据：W7-A 只读审计（research/11-w7-architecture-audit.md）+ 两个只读侦察子代理产出
> （web-common 上收 / sys.path 穿透 / BrowserAdapter 反向依赖）。
> 分层契约：`docs/architecture/v8/01-layering-contract.md`（只允许 L4→L3→L2→L1→L0；
> 禁止 L4→L2、L3→L4、L2→L3/L4；运行时适配例外需 allowlist+ADR）。

## 1. 问题清单（证据）

| # | 类别 | 位置 | 问题 |
|---|---|---|---|
| C1 | 放错层 | `L2-infra/components/web-common` | 业务 UI 共享库放 L2，被 6 个 L4 Web app 以文件路径引用（L4→L2 直连） |
| C2 | 反向依赖 | `L2-infra/components/browser-automation/scripts/browser_session.py:45-51,263` | 硬编码 sys.path 指向 `L4-proprietary/components/bdms/src` 引 BrowserAdapter（L2→L4） |
| C3 | L4→L2 穿透×14 | 见 §3 | sys.path.insert / 路径常量 / subprocess CLI，三类：合同本体语义、纯通用能力、测试/CLI |

## 2. 处置原则

- **依赖反转（DIP）优先**：L2 定义端口契约，L4 注入实现，方向 L4→L2 变 L4→L3→L2 或显式例外。
- **不硬造 L3 薄包装**：纯通用能力（OCR/browser/office/prompts 工具）无业务语义，造 L3 端口=过度设计。
  → 走 v8 契约预留的「运行时适配例外：allowlist + ADR」。
- **合同业务语义**（ai_kb 本体 5 处）→ 正确归宿是 L3 `contract-management` 端口。
- **测试/CLI**：扫描白名单 + 修可移植性硬编码（`/Users/bangcle/...` 绝对路径）。
- 每批独立提交、可回滚；生成物（system-manifest/registry 派生文件）由生成脚本重出，不手改。

## 3. 批次设计

### 批次 A（C2 BrowserAdapter 反向依赖——最高优先，消除唯一 L2→L4）

侦察结论（w7c_syspath）：BrowserAdapter **不能下沉 L2**——含 `oa_*`/`ones_*` 业务方法（硬编码
bangcle.com、IAM 验证码流）、import `bdms.core.config/paths`，且被 bdms 内部 + bangcle-contract
多处复用。browser_session 真正只需极小契约面：`launch(cdp_url)/navigate(url,...)/close()` +
`context/page` 属性。

方案（DIP）：
1. L2 新增 `scripts/ports.py`：`BrowserPort` Protocol（launch/navigate/close + context/page 属性）。
2. L2 新增 `scripts/cdp_adapter.py`：Playwright-CDP 默认实现（无业务语义，从 bdms 版复制精简）。
3. `browser_session.py`：
   - 删 L45-51 bdms/src sys.path 硬编码。
   - `acquire()` 改 factory 注入：构造参数/env `BROWSER_ADAPTER_FACTORY`（entry-point 字符串延迟
     import）→ 无注入用 L2 默认 CDP 实现。
4. L4 接线：bdms BrowserAdapter 结构性满足 BrowserPort（零改动继承）；delivery-center 两 collector
   传 factory；删 1741-1746 / 767-772 的 bdms path 补丁；`getattr(adapter,'_context')` 改走公开属性。
5. 回归：browser_session 单测用 fake factory；delivery-center 批处理 E2E 用真实 CDP。

影响面：L2 改 2 文件+新增 2；L4 接线 3 处；bdms/bangcle-contract 既有调用零改动。
风险：默认 CDP 无 IAM cookie 池（纯 CDP 复用已登录 profile，登录态在 ensure_chrome 管理的专用
profile 内，可接受）。

### 批次 B（C1 web-common 上收 L3）

侦察待回（w7c_webcommon），预计方案：物理移 `L2-infra/components/web-common` →
`L3-business/components/web-common`，同步改 6 个 L4 app 路径常量 + registry 条目 layer/id +
生成物重出 + 文档。风险：L2 内有无运行时消费者（若 L2 web 服务渲染它则 L2→L3 反向，需先确认）。

### 批次 C（C3 十四处 L4→L2 穿透）

按侦察分类：
- **合同本体 5 处**（_bootstrap + ontology_bridge 四件套）：优先 L3 `contract-management` 补
  `ontology_runtime` 薄端口（集中 sys.path + re-export ProposalService/AIKB/Toolchain/
  WritebackConnector/SagaContext/IdentityService），L4 改 import L3 端口 → 四处 L4 穿透全消；
  `_bootstrap` 的 l2_aikb 是测试引导，收敛到统一 conftest 后删除。
  - 顺手收敛：ontology_bridge 四份重复 `_ensure_paths` → 单点 `_paths.py`。
- **纯通用能力 6 处**（OCR 1 / browser 批处理 3 / office 1 / prompts CLI 1）：ADR + 层扫描
  allowlist（扫描器 w7_layer_audit.py 已有 REVIEW/allowlist 机制）；v8 契约补「运行时适配例外
  allowlist+ADR」成文条款。中期可选：把 ocr_engine / office-generation 打包为可安装包消除 sys.path。
- **测试/CLI 3 处**（ensure_chrome 进程外、release_gate 薄入口、test_render_slice8）：allowlist；
  **必修** test_oa_approval.py:273 硬编码 `/Users/bangcle/...` 绝对路径 → 相对推导范式
  （同 test_render_slice8.py L34-36 写法）。

## 4. 验收

- 层扫描：L4→L2 硬违规 27 → 仅剩 allowlist 登记例外；L2→L3/L4 = 0。
- 各组件测试全绿；web-common 上收后 6 个 L4 app 渲染回归（至少静态路径断言）。
- ADR 落档（docs/architecture/adr/ADR-202701-xxx-w7c-layering-exceptions.md）。
- registry/manifest/投影三向对账一致；audit rc=0。

## 5. Owner 授权边界（2027-01-02 12:40 webchat「按你的建议全部推进」）

- ✅ 已授权：2 draft→stable（已提交 66c7590）、deprecated 归档终态确认（不删除）、三类跨层重构、ADR。
- ⛔ 不擅动：`cdi.use_cpr` 运行时 flag、REDLINES/C-09/C-16 安全级别、删除 deprecated 资产。
- 跨层重构各批次独立提交可回滚；遇到与侦察结论冲突的现场证据先停手汇报。
