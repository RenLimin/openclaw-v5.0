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

> Agent 反馈行为集中规范：`docs/architecture/RUN-RULES-agent-operation-v1.0.md` §一·b（2026-12-14 拍板，冲突以它为准）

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
