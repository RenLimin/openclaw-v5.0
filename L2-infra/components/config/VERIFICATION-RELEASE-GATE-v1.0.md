# VERIFICATION — 系统级 Release Gate v1.0（验收记录）

> 验收日期：2026-12-27 · 执行：Jerry · 设计：DESIGN-RELEASE-GATE-v1.0.md
> 环境：macOS 27.2.1 · python 3.14.7 · node v26.14.0 · Playwright Chromium（headless）
> 生产服务：com.bdms.server @ 127.0.0.1:8000 · 账期 202611

## 一、交付物清单

| 资产 | 路径 | 说明 |
|---|---|---|
| 通用引擎 | `L2-infra/components/config/release_gate.py` | 一处实现，全系统复用 |
| BDMS 契约 | `L4-proprietary/components/bdms/release-gate.yaml` | 首个声明式契约 |
| cissp-trainer 契约 | `L4-proprietary/components/cissp-trainer/release-gate.yaml` | 第二组件，零定制脚本接入 |
| BDMS 薄封装 | `.../bdms/scripts/bdms_release_gate.py` | 向后兼容入口 → 引擎 |
| 门禁集成 | `asset_gate.py` 第 14 门 | pre-commit/safe_commit 强制 L0 |
| registry 义务 | `registry.yaml` bdms 声明 `release_gate:`；`--validate` 校验引用存在 | |
| 操作铁律 | `docs/architecture/RUN-RULES-agent-operation-v2.1.md` §B5 | 宣称可审核须附 PASS 证据 |
| 健康巡检并入 | `system-health-check/scripts/service_health_check.py` + `services.json` | 第④道：Gate 状态并入巡检，FAIL 显红（服务降级），未声明 n/a |

## 二、设计 DoD 逐条对账

| # | 验收标准 | 结果 | 证据 |
|---|---|---|---|
| 1 | 对已知坏提交确定性报红、对当前代码报绿（双向） | ✅ | 见 §三 故障注入 |
| 2 | 至少 1 个 BDMS 外组件仅写契约即接入 | ✅ | cissp-trainer：9 模板 JS 全过 + 13 fetch 对账 44 路由，零脚本 |
| 3 | pre-commit 强制 L0 且能阻断 | ✅ | 坏 JS → 退出码 1；正常 → 0；asset_gate 第 14 门实测 |
| 4 | 无 PASS 证据无法合规宣称可审核 | ✅ | RUN-RULES §B5 铁律 |
| 5 | 文档与 registry 对齐 | ✅ | 本文件 + registry `--validate` 通过 |
| 6 | Gate 状态并入健康巡检，过期/失败显红（第④道） | ✅ | 巡检实跑：注入 404 → Gate FAIL 服务降级显红；还原 → PASS 恢复 healthy（2026-12-28 09:03 实测） |
| 7 | 首批接入范围扩展 | ✅ | 新增 delivery-center/fin-l4/office-contract 三组件仅写契约即接 L0（PASS）；registry 4 条目声明 release_gate 义务 |
| 8 | 第①道强制：新增带 Web 资产必须声明 release_gate 契约 | ✅ | capability_registry.py 加 `--require-release-gate` 门，已登记且含 templates 的新增 Web 资产未声明契约即阻断（exit=1），声明后放行（exit=0）；asset_gate 第 7 门接入，pre-commit/safe_commit 生效 |

## 三、故障注入双向验证（核心证据）

对三个历史缺陷类型各注入一次，验证门禁**确定性报红**；每次还原后复测**报绿**。

| 注入 | 复刻事故 | 期望 | 实测 |
|---|---|---|---|
| ① 模板内联 JS 坏语法 `let __fault = ;` | `52a5eef`（整页按钮死） | L0 红 | `❌ L0 JS语法 forecast.html#0` → **FAIL** |
| ② 前端 `fetch('/api/forecast/ghost-endpoint-xyz')` | 前后端契约漂移 | L0 红 | `❌ 无后端路由: ...ghost-endpoint-xyz` → **FAIL** |
| ③ 契约 API 指向不存在端点 `/api/__fault_inject_404__` | overview 500 类 | L1 红 | `❌ L1 API ... HTTP 404` → **FAIL** |
| 还原①②③ 后 | 当前生产 | 全绿 | **RELEASE GATE: PASS**（退出码 0） |

> 注入①③改的是临时/已还原文件；②证明段级严格匹配修复后不再漏报（初版 loose 匹配曾漏报，已修，见 §四）。

## 四、建设中发现并修复的引擎缺陷（门禁自检价值）

1. **Jinja 误判**：L0 读磁盘原始模板，cissp-trainer 内联 JS 含 `{{ exam_id }}` 被 node 判错。→ 加 `_jinja_to_js` 无害化（`{{expr}}→null`，`{%/%}、{#/#}→空`）。**这是通用性缺陷，BDMS 模板恰无 Jinja 才未暴露。**
2. **路由前缀误匹配**：初版用"去 `$` 前缀匹配"容错拼接型 fetch，导致任意路径前缀（如 ghost-endpoint）被误判存在 → 漏报。→ 重写为段级严格匹配，仅允许在路由 `{参数}` 段处断开。
3. **相对路径错位**：`--contract` 传相对路径时子进程 cwd/PYTHONPATH 解析错位 → 导入失败。→ `load_contract` 统一 `resolve()` 绝对路径。
4. **BDMS 契约断言对齐真实 DOM**：原断言 `#fc-upload-btn` 实为 `uploadReport()` 死函数引用的已删元素（重构残留），修正为真实主操作 `#fc-repredict-btn`。
5. **前缀型拼接 fetch 漏报**：`fetch('/api/v1' + path)` 引号内是前缀非完整路径，初版正则误报缺失。→ 捕获引号闭合后字符判定拼接（tail 贪婪），前缀型仅校验"存在以该前缀开头的路由"（2026-12-28 接入 fin-l4 时暴露）。

## 五、运行记录（生产真机）

- 全量（L0+L1+L2）：`RELEASE GATE: PASS`，7 页面真机 0 console/pageerror、控件齐、数据在；21 API + 2 导出全 200；7 页面缓存头 no-store。
- L1 关键 API：overview/202611、summary/202611、fivepart、combined-overview 均 200（此前 500 已修 `00ec0ec`）。
- 导出：combined-export 200、forecast export 200。

## 六、局限与后续（非本轮缺口，显式列出）

- L2 真机仅人工审核前/按需，未接 launchd 定时（设计 P3）。
- 其余 Web 组件（cockpit:8391、delivery-center v2、office-business、dms-framework 等）尚未建契约；registry 采用**增量**策略（声明即校验，缺契约不阻塞存量），接入按各自节奏推进。
- CI（GitHub Actions）不跑 L1/L2（服务/浏览器不在 CI，设计非目标）。

## 七、结论

设计 DoD 5 条全部满足；三类历史缺陷均可被对应层确定性拦截；BDMS 与 cissp-trainer 两组件验证通用性；pre-commit 强制链路贯通。**系统级 Release Gate v1.0 交付完成。**
