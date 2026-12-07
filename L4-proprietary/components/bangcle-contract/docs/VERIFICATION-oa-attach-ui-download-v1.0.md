# VERIFICATION — OA 单据附件 UI 端到端直接下载 v1.0

- 组件：`L4-proprietary/components/bangcle-contract`
- 日期：2026-12-07
- 结论：**PASS**（在既有资产上补齐「界面发现→点击→下载落盘」闭环；fail-closed 全通过）
- 能力注册：`oa-attach-ui-download`（`L2-infra/components/config/capability-registry/registry.yaml`）

## 背景

Rex（Limin Ren）2026-12-07 反馈：OA 界面可手动下载完整合同附件，但既有资产只能完成半程。
排查确认能力边界：

- `services/oa/enhance/attachment.py::download_ref` 只能下载**已知 fileid** 的附件，
  fileid 需先 `oa_workflow_ones.py --capture <rid>` 抓 xhrs、再 `find_attachment_refs` 解析；
- `services/oa/browser_fallback.py` 浏览器兜底**只落正文 .txt，明确不下载附件二进制**
  （源码注释：「BDMS 不提供通用下载…附件二进制走 CubeClient.download_attachment 或人工确认」）；
- 没有「自动导航 OA 界面→发现附件→点击→浏览器下载落盘」的闭环。
  后果：无法定位到 fileid 的单据（如 KJ 课题合同）只能人工下载。

## 方案（复用既有，不重造）

新模块 `services/oa/ui_download.py`，沿用 `oa_workflow_ones.py::capture` 的
**headless Chromium + storage_state**（`~/.openclaw/data/clm-oa-recon/state.json`）姿势，
驱动真实 OA UI（泛微 e-cology 9 SPA）：

1. 打开 workflow 单据 `/spa/workflow/static4form/index.html#/main/workflow/req?requestid=<rid>`；
2. 枚举附件链接 `a.wea-field-link[title]`（href=javascript:void(0)，无 fileid）；
3. 点击附件链接 → Playwright `expect_popup` 打开文档详情页 `/spa/document/index.jsp`；
4. 在弹窗等待非零盒模型的下载图标 `i.icon-coms-download2` → `download` 事件 → `save_as`；
5. magic 校验 + 可选合同号 fail-closed 校验。

CLI：`contractctl.py oa-dl-attach <requestid> <out_dir> [--name-contains] [--expect-contract-no] [--list]`。

## 关键实测踩坑（固化进代码注释）

- CDP 9333 常驻 Chrome 用 Playwright `connect_over_cdp` 报
  `Browser context management is not supported`，且不支持下载拦截 → **本能力走 launch + storage_state，不用 CDP**。
- 附件点击不是直接下载，而是 `window.open` 文档详情页 → 必须 `expect_popup`。
- 详情页顶栏 `i.icon-coms-download` 是下拉菜单，合成事件不触发下载。
- 页面有两个 `i.icon-coms-download2`：正文区一个（约 10×10 可见，下载文档本体），
  附件列表 `.list-view-item-btn` 一个（「文档附件」tab 未展开时 0×0 不可点）。
  故用 JS 选第一个非零盒模型图标，`scrollIntoView` 后 `force=True` 点击。

## 验收标准与证据

| AC | 要求 | 证据 | 结果 |
|---|---|---|---|
| A1 | 列出单据全部附件（只读，不预知 fileid） | `list_request_attachments`；实测 634481 → `KJ190926043BC.zip` | ✅ |
| A2 | UI 点击链路端到端下载落盘 | `download_request_attachments`；实测 4660644B，magic `504b0304`(PK/zip) | ✅ |
| A3 | 会话失效 fail-closed（跳 iam 登录页即报错） | 打开单据检测 `iam.bangcle.com`；单测覆盖 magic/归一化 | ✅ |
| A4 | 文件名子串筛选零命中报错并列出实际附件 | `--name-contains DOESNOTEXIST` → 退出码 2，打印实际附件 | ✅ |
| A5 | 合同号 fail-closed：不符即删文件并报错 | `--expect-contract-no KJ190927046`（实际 043）→ 退出码 2，落盘目录为空（0 文件） | ✅ |
| A6 | magic 校验拒绝登录跳转 HTML/空文件 | `tests/unit/test_oa_ui_download.py` 5 例 | ✅ |
| A7 | 全程只读，凭据/会话仅来自 state.json | 无任何 OA 写操作；不落 cookie | ✅ |

## 真实单据复跑（只读，2026-12-07，会话经 `contractctl oa-login` 重建）

| 用例 | 命令 | 结果 |
|---|---|---|
| 列举 | `oa-dl-attach 634481 --list` | ✅ 共 1 个附件：KJ190926043BC.zip |
| 正例 | `oa-dl-attach 634481 <dir> --name-contains KJ190926043BC --expect-contract-no KJ190926043BC` | ✅ KJ190926043BC.zip 4660644B PK |
| 反例-无此名 | `oa-dl-attach 634481 <dir> --name-contains DOESNOTEXIST` | ❌ 退出码 2（零命中，列出实际附件） |
| 反例-错合同号 | `oa-dl-attach 634481 <dir> --expect-contract-no KJ190927046` | ❌ 退出码 2，文件即删（目录 0 文件） |

单元测试：`tests/unit/test_oa_ui_download.py` **5 passed**；
联动回归 `test_oa_ui_download + test_oa_attachment + test_oa_ledger` **23 passed, 1 skipped**。

## 边界（诚实声明）

- 本能力按 **requestid** 工作；要下某合同仍需先知道它挂在哪张单据（可用 OA 检索/既有流程号）。
  它解决的是「已知单据后无需预知 fileid 的界面直下」，不是「按合同号全局搜单据」。
- 仅验证了泛微 e-cology 9 当前 SPA 结构（`a.wea-field-link` / `i.icon-coms-download2`）；
  若 OA 前端改版，选择器需随之更新（代码已把选择器抽为常量）。
- 扫描件 PDF/图片只做 magic，不做内容 OCR；内容核验走 `ocr-digitalization` 资产。
