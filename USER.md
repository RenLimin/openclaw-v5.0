# USER.md - User Model

> 稳定偏好、风格、关系与活跃项目上下文。AI 每会话加载。
> 规范：`Always`/`Never`/`Prefer` 指令式 + `<!-- observed: YYYY-MM-DD | status: active -->` 元数据。

## 1. 基础身份

- **Name**: Rex (Limin Ren) · **System ID**: gateway-owner · **Timezone**: Asia/Shanghai · **语言**: 中英混合 · **主语言**: Python · **角色**: 全栈+管理

## 2. 沟通风格

- Always 中英混合（叙述中文，代码/命令/文件名/库名英文）
- Always 首次提及时简述专有名词，后续简称
- Prefer 简洁 — 要点列表+表格 > 长段落
- Never 客套话开头（Great question!/I'd be happy to/当然可以）
- Always 给建议带依据（命令/文件/文档/来源）
- Always 外部副作用操作前先问（发邮件/推文/公开/删除）

## 3. 响应格式

> Agent 反馈行为集中规范：`docs/architecture/RUN-RULES-agent-operation-v2.1.md` §一·b（2026-12-14 拍板，冲突以它为准）

- Always markdown 标题分节（`##`/`###`）
- Always 代码块包裹命令/代码/配置
- Always `MEDIA:<path-or-url>` 单独成行挂附件
- Always 沙箱/non-main 会话（webchat dashboard 标签页等 key≠main）给用户看文件时，产物必须落到**宿主 workspace 可解析路径**（仓库相对根的显式短路径，如 `tmp/<域>/x.md`），或走正文/`MEDIA:` 附件投递；**禁止**只给容器内路径或组件目录深层相对路径（如 `data/reports/x.md`），Control UI 按宿主 workspace 根解析会点不开。 <!-- observed: 2026-11-30 | status: active -->
- Always `<details>` 包裹可折叠深度内容，核心答案不隐藏

## 4. 工作节奏

- Prefer 先动手后汇报（可逆操作直接做）
- Prefer 批量汇报 + 并行化（独立查询→subagent 并发）
- Always 长任务先列计划+一次确认
- Always 完成且验证通过后 `commit`+`push`（2026-08-22 授权）
  - 例外先问：`push --force`、改已推送历史、删 provider/plugin/模型、改 `tools.*`
- Always **产出文档（汇报/汇总/纪要类 md）无须提交 git**；仅提交**资产相关文档**（组件、skill、模板、配置、脚本、规范）。 <!-- observed: 2026-11-19 | status: active -->

## 5. 决策风格

- Always 先复述请求再动手
- Always 多方案时列 2-4 个选项+优劣
- Prefer 最小变更 + 可逆/可回滚方案
- **拍板点**：仅不可逆操作停手确认

## 6. 关系

- 称呼：**Rex**
- 群聊中可正常发言（工作项目）
- 个人项目不可代发

## 7. 网络与代理

- Always 访问外网走代理（`http_proxy=http://127.0.0.1:7897`）
- 代理失效时 `git -c http.proxy= -c https.proxy=` 直连绕过

## 8. Don'ts

- Never 凭据写 markdown
- Never 群聊泄露 MEMORY.md/memory/
- Never 自动对外副作用（发送/支付/删除/公开）

## 9. 角色特定

- Python 优先（PEP8/type hints/asyncio）
- 全栈视角（前端+后端+部署+运维）
- 管理视角（任务分配/文档/共识）

## 10. 模型调度

- Always 回复末尾附加模型信息（见 SOUL.md §模型信息透明）
- Prefer model-scheduling 路由引擎

### 手动调用

```bash
python3 L2-infra/components/model-scheduling/scripts/router.py "任务"
python3 L2-infra/components/model-scheduling/scripts/sync_models.py
python3 L2-infra/components/model-scheduling/scripts/health_check.py
python3 L2-infra/components/model-scheduling/scripts/fetch_usage.py
```

---

SOUL.md · AGENTS.md · MEMORY.md · docs/knowledge-base/

## Bangcle 品牌素材
- Always 制作 Bangcle PPT 优先用官方模板目录：`/Users/bangcle/Bangcle Workspace/00. Bangcle Manual/02. Bangcle Template/PPT模版`（浅/深两套，含品牌位图）。 <!-- observed: 2026-11-09 | status: active -->

## 取数与浏览器自动化（不重复建设）
- Never 重复建设 OA / ONES 的浏览器自动化操作——已完整建成，直接复用既有能力（delivery-center collectors、ones-browser-export、clm-oa-recon）。 <!-- observed: 2026-11-10 | status: active -->
- Always 新业务需要 OA/ONES 原始数据时，先定位并调用既有自动化入口，只在其上层做编排与汇总，不自写登录/导航/抓取。 <!-- observed: 2026-11-10 | status: active -->
- Always 动手前先查**能力注册表**：`python3 L2-infra/components/config/capability-registry/capability_registry.py --query oa`（或 `ones`）。已建能力的权威入口都在表里（含 CDP 9333 / 专用 profile / SSOT）。 <!-- observed: 2026-11-20 | status: active -->
- Always 确需新建脚本时，先补 registry.yaml 条目；pre-commit 会对重复家族（OA/ONES 导出、登录、诊断类）拦截并指出权威入口。 <!-- observed: 2026-11-20 | status: active -->

## session-recovery task_tracker 改造约束（2026-11-10）
- Always task_tracker 的状态存储（SQLite）必须放在 workspace 的 memory/ 下（用户资产），OpenClaw 升级不得影响；禁止依赖或改写 Gateway 内部库/内部数据库。 <!-- observed: 2026-11-10 | status: active -->
- Always 仅用 Python stdlib（sqlite3）实现，CLI 命令语义（start/update/current/complete）向后兼容。 <!-- observed: 2026-11-10 | status: active -->

## OA 销售合同审查流程约束（2026-11-18 Rex 拍板）
- Always OA「销售合同审核流程」（workflowid 757）审查**只提供审批建议**，暂不做任何 OA 操作（不提交/不审批/不退回/不转发）。 <!-- observed: 2026-11-18 | status: active -->
- Always 审查固定增加两项核查：① 最终用户/客户对应项目**履约义务**查询（**以 ONES 实时状态为准**，BDMS 仅作项目编码线索；判异常/提示/正常）；② **概算名称**明细/单价与本流程一致性（**允许销售额超概算，超出仅提醒**）。 <!-- observed: 2026-11-18 | status: active -->
- Always 验收邮箱须明确**甲方官方邮箱**（合同 4.2「甲方指定授权___邮箱」留空=未明确，退回项）；乙方邮箱（如 `huijuan.lin@bangcle.com`/`delivery@`）作为收件/抄送邮箱属正常，不判主体错配。 <!-- observed: 2026-11-18 | status: active -->

## 浏览器自动化隔离红线（2026-11-19 Rex 拍板）
- Never 用 `osascript`/Playwright 驱动或导航**用户当前 Chrome**（含其中已打开的 OA/ONES/邮箱/webchat 标签）——会影响用户正在用的浏览器。 <!-- observed: 2026-11-19 | status: active -->
- Always 浏览器自动化在**新开的独立 Chrome 实例**执行：`--user-data-dir=<专用 profile>` + `--remote-debugging-port=<专用端口>`，Playwright `connect_over_cdp` 连接。 <!-- observed: 2026-11-19 | status: active -->
- Always 专用 profile 与端口固定：OA/ONES 取数 `~/.openclaw/data/chrome-profiles/oa-live` + `9333`；不得复用 `~/.chrome-cdp-profile`/`~/.chrome-ones-profile` 之外的现有 Chrome。 <!-- observed: 2026-11-19 | status: active -->
- Prefer 独立实例自带登录态（profile 持久化）；无登录态时用 secrets 凭据 + `iam_auth` 二步验证自动取码（IMAP `imb@bangcle.com`，60s 有效期，需「重新发送」后即时取）。 <!-- observed: 2026-11-19 | status: active -->
- Always 独立 Chrome 实例**用后自动关闭**（任务收尾即 kill 主进程并确认端口释放），不长期驻留。 <!-- observed: 2026-11-19 | status: active -->

## 提交授权与时机（2026-11-27 Rex 拍板）
- Always 任务收尾的提交**按既定规则直接执行，不必逐次询问**；仅在「force/rewrite 历史」「跨仓动他人分支」等不可逆外发动作前才需拍板。 <!-- observed: 2026-11-27 | status: active -->
- Always 验证通过后的代码**默认推送**（2026-12-01 owner 明令，取代「push 前需拍板」）；推送前仍 fetch 确认 fast-forward，遇静默数据分叉停手不自动 merge。 <!-- observed: 2026-12-01 | status: active -->
- Always 提交仍走隔离临时 index（`GIT_INDEX_FILE` + `update-ref` 旧值守卫），只含本任务文件；共享 `.git/index` 里他线 staged 内容原样不动、不 unstage。 <!-- observed: 2026-11-27 | status: active -->
- Always 判定真实改动量以 **HEAD→工作树**为准（`git diff` 对的是可能被并行会话污染的共享 index，会误报巨量差异）。 <!-- observed: 2026-11-27 | status: active -->
## BDMS 经营驾驶舱权威输入（2026-12-02 Rex 提供）
- Always BDMS 2026 交付中心经营驾驶舱/年度经营指标梳理以 `/Users/bangcle/Bangcle Workspace/01. Management/2026/2026经营计划/2026年度部门经营计划书-交付中心.docx` 为权威输入；指标北极星是“对标交付中心年度经营指标、实时分析趋势、识别战略级风险”，不要把 BDMS 窄化为月报生成工具。 <!-- observed: 2026-12-02 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->
## BDMS 履约项最小核算单元（2026-12-02 Rex 拍板）
- Always BDMS 全系统最小核算单元 = **履约项**，且以 **ONES 中的项目履约项**为准；通过 **BI-履约ID** 与财报数据关联，通过**标题**与 OA 系统、合同原文模糊匹配关联。新签/递延合同分类以**合同归档日期**判断（新签=2026 年内新签且计划年内确收；递延=往年签约递延到今年）。 <!-- observed: 2026-12-02 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->
## BDMS 确收度分子分母来源（2026-12-02 Rex 拍板）
- Always 计划确收月份（分母）：以 **ONES 履约义务「预算-预估交付完成日期」**为准，同时按 **BI-履约ID** 匹配财报 sheet-预算执行表「计划开始时间/计划完成时间」交叉校验，**不一致需人工核定**。
- Always 实际确收（分子）：以 **ONES 履约义务「状态」**（交付邮件已归档 / 验收文件交接中 / 验收文件已归档）为依据，同时按 **BI-履约ID** 匹配财报 sheet-预算执行表动态列「预算执行-202601/202602/…」判定**财务入账月份**；实际确收动作发生在**财务入账**。
- Always 履约项实际确收月份可修订但概率低，通过不同期间（年月）财报反映；履约义务变更通常体现为 **BI-履约ID 变更**，参考财报 sheet-计划确收底稿（需按期间版本化跟踪）。 <!-- observed: 2026-12-02 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->
## BDMS 交付偏差口径与部门映射（2026-12-02 Rex 拍板）
- Always 驾驶舱「交付偏差」采用**交付月报口径**（逐履约项 0/0.5/1 系数，Σ÷履约项数，个人/部门/中心三级），并建立与经营计划书「月数」口径（提前0.1/延期1）的**换算层**，同时展示经营口径与月报口径双视图。
- Always 项目经理→部门映射**以图例（静态字典）为权威**；BDMS 必须保留图例（特别是项目经理）**可修改功能 + 修改记录留痕**，以应对项目经理离职、调岗（变更对应部门）的业务需求。 <!-- observed: 2026-12-02 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->
## BDMS 收入确认材料合格率口径（2026-12-02 Rex 拍板）
- Always KPI 3 收入确认材料合格率：动作主体 = **PMO 提交（审批通过后）→ 财务复核**；判定记录以交付月报 sheet-确收交接 / 验收交接的「是否合格」公式为准（确收交接=财务是否接收为「是」；验收交接=是否接收为「是」）；**当月多次交接以最终结果为准**（即只计最终通过状态，不算一次通过率）；图例三组原因枚举是当前全部判定标准，BDMS 保留修改功能。 <!-- observed: 2026-12-02 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->
## BDMS 实施部署与工单SLA口径（2026-12-02 Rex 拍板）
- Always KPI 6 实施部署及时率 / KPI 7 工单解决及时率：SLA 定义以 ONES wiki 为准（https://ones.bangcle.com/wiki/#/team/RZxvwUZ8/space/Xf2tGjRs/page/3Pm5b79N）；数据源为 ONES（实施任务/售后工单视图 https://ones.bangcle.com/project/#/workspace/team/RZxvwUZ8/filter/view/BVL9LsVB），当前未在月报中单独统计。
- Always 时间边界按**移动平均**算法统计**月度/季度/年度**三个维度；**提前完成视为及时交付**。BDMS 角色 = 实时统计 + 月度/季度/年度快照统计双维度。 <!-- observed: 2026-12-02 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->
## BDMS 管理行为类KPI口径（2026-12-02 Rex 拍板）
- Always KPI 8/9/10（AI 赋能）驾驶舱呈现 = **目标值对比条**（已完成 X/4、X/2、X/2）+ 备注列记录任务进度说明。
- Always KPI 11/12（资产沉淀：行业方案 ≥10 / 知识库 ≥10）= **月度登记台账**（各团队提交数量），不挂接知识库条目数。
- Always KPI 13/14（客户投诉率）= **月度人工填报登记**；KPI 15 工单解决时长 SLA 定义以 ONES wiki 为准（https://ones.bangcle.com/wiki/#/team/RZxvwUZ8/space/Xf2tGjRs/page/WmLSZKYx），时长核定数据源为 ONES 视图（https://ones.bangcle.com/project/#/workspace/team/RZxvwUZ8/filter/view/4BBG8PZT）。 <!-- observed: 2026-12-02 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->
## BDMS 驾驶舱信息架构与剩余口径（2026-12-02 Rex 拍板）
- Always KPI 3 分母**只统计财务已给出结论的提交**；KPI 4/5 驾驶舱默认展示**经营口径（月数）**、可切换月报口径（系数）；SLA 移动平均窗口 = **3 个月滚动**（月/季/年三维度）。
- Always 驾驶舱页面形态 = **A 单页驾驶舱 + C 角色视图**结合（一屏看全 + 角色默认布局：老板战略总览 / PMO 确收明细 / 交付技术 SLA）。
- Always 必须有**风险区**：系统先**自动判定**战略风险，保留**人工标记**（确认/升级/忽略留痕）。
- Always 必须保留**月报快照对比视图**：环比（MoM）、同比（YoY）。 <!-- observed: 2026-12-02 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->
## BDMS 交付管理流程权威wiki（2026-12-02 Rex 提供）
- Always BDMS 风险区与过程进度卡点设计必须对齐当前**交付管理流程** ONES wiki：https://ones.bangcle.com/wiki/#/team/RZxvwUZ8/space/Xf2tGjRs/page/5AaFVQKU ；在风险、过程等环节明确**具体风险点 / 进度卡点**。该页 SPA+登录态，正文需 Rex 导出/粘贴后核对，不得凭空编造流程节点。 <!-- observed: 2026-12-02 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->

## 任务执行方式（2026-12-06 Rex 明确，最高优先级工作偏好）
- Always **持续推进、非必要决策绝不停**：纯建设/可自主判断的工作一路做完并落检查点，不要把"是否继续"抛给 owner；只有真正卡业务口径/数据质量门禁时才请 owner 拍板。
- Always owner **不需值守本机**：凡能自动化的验证（含 Web UI 视觉效果）一律用浏览器自动化（headless Chrome/Selenium）自行完成截图自审与回归，不要求 owner 手动打开页面确认。 <!-- observed: 2026-12-06 | status: active -->
- Default（未拍板前我采用）：D17 重点客户"年度合同金额"默认按**当年归档**口径（2026=35 家），同时页面保留"跨年累计(180)"切换；真实名单**只进候选、不自动落库**，等 owner 勾选核定。 <!-- project: github.com/RenLimin/openclaw-v5.0 -->

## OA/P4 真写回执行红线（2026-12-06 owner 明令，最高优先级）
- Never 在没有 owner **当条明确指令**时，对泛微 OA 执行任何真实写（提交/审批/退回/转发/改单据状态/送审）。能力**要建**，但默认**冻结**——"建成写回能力" ≠ "被授权执行"。
- Always 每次真实 OA 写都必须有 owner **当次、针对具体单据+动作**的明确指令；一次性授权不延续、不泛化到其它单据。执行前复述「目标单据 + 动作 + 审批人」并等最后确认。
- Always 抓真实写请求 / 测试单据 canary 也只能在 owner 指定时间窗口、按其指令进行；抓包只读取证，写点击由 owner 人工完成（已登录客户端只读红线不变）。 <!-- observed: 2026-12-06 | status: active -->

## 驾驶舱页面交互习惯（2026-12-09 Rex 明确，要求记住）
- Always 经营驾驶舱页面必须**单页可显示**：信息量克制、默认一屏看全，**禁止整页长滚**；实现为固定视口 + 手风琴折叠面板（同一时间只展开一个大面板）+ 各表内部滚动。
- Always 明细信息走**穿透查看（drill-down）**：点击卡片/表格行 → 右侧抽屉展示口径、全字段、同客户关联明细等；首屏只放总览，不把明细平铺造成下滚。 <!-- observed: 2026-12-09 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->

## BDMS 数据库恢复路径（2026-12-15 事故后固化）
- Always BDMS 生产库 = `L4-proprietary/components/bdms/data/bdms.db`（1.8GB，非 1MB；若看到 page_count=1 / 4096 字节 = 已被破坏）。
- **备份还原源**：`L4-proprietary/components/bdms/backups/bdms_pre_purge_20261214_120238.db`（2026-12-14 12:02 清空前完整快照，rr 762842 行；.bak 同内容双保险）。
- 还原三步：① `cp 备份 data/bdms.db` ② 重放清空（dr_sheet_row/dr_sheet_meta/dr_import_validation/dr_review_status/report_month 五表 + job#3/#4）③ forecast 上传 202609/202611（源 Excel 在 `data/forecast_uploads/`）+ `bclass_daily.py --cutoff` 补当日 ONES 批次。
- Always sqlite3 CLI 在本机被 OpenClaw 门禁拦截，用 python3 sqlite3 模块操作。
- Never sqlite `Connection.backup()` 方向写反（`d.backup(s)` 会把空库覆盖源库）——本次事故根因，已留证 `data/bdms.db.CORRUPTED-empty-by-jerry-20261215_1104`。 <!-- observed: 2026-12-15 | status: active -->

## 文件链接默认直开（2026-12-15 Rex 明确）
- Always 向 Rex 提供本机文件时，默认附上**可直接打开的文件链接/绝对路径**（如 `/Users/bangcle/.openclaw/workspace/...`），不要只给相对路径或纯文档名；设计/规范类交付物尤甚。 <!-- observed: 2026-12-15 | status: active -->

## CPR 真实接线授权边界（2026-12-17 Rex 授权，仅信息备注，无实际操作）
- Always CPR（客户项目汇总台账引擎）真实 ONES/OA 接线与 CDI 四实例回归：Rex **已授权推进**（含真实系统读取），但 **2026-12-17 本轮只做信息备注/整理，不做任何实际操作**；后续任何真实数据抓取/回归执行前，先复述「目标系统 + 读取范围 + 是否写」并等 Rex 确认。
- Always CPR 真实 ONES transport：token 只从已登录 Chrome ONES 标签的 `localStorage['_ones_json_login_info'].token` 读取（**2026-12-17 实测：裸 `ct` 键是失效旧值，返回 401 InvalidToken；真 token 在 `_ones_json_login_info.token`**，user_id 同页取），每次调用现取现用、仅存进程内存，**禁止**打印/写入任何文件/仓库/记忆；仍受「已登录 IM/客户端只读」红线约束。
- Always CDI 接线采用 `cdi.use_cpr` feature flag 灰度两步切换，切换即真实系统生效前必须再经 Rex 确认。 <!-- observed: 2026-12-17 | status: active --> <!-- project: github.com/RenLimin/openclaw-v5.0 -->
