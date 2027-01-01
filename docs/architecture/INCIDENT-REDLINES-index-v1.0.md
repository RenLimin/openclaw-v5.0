# 事故红线索引 v1.0 —— 族 C 工程纪律（血泪教训）

> **🚩 v8.0 落位状态**：本文件为 v1.0 权威红线，v8.0 架构落位后继续生效（最高优先级不变）。
> 已知披露：C-09（物理在 A 段）与 C-16（标题标 A、物理在 B 段）存在分级矛盾，
> 需 owner 明示裁决后方可调整；v8 落位期间**保留现状**，不擅自改写红线安全级别。
> （v8.0 落位说明见 `v8/00-system-architecture-v8.md`，架构决策见 ADR-040）

> Jerry 🦞 · 2026-12-08 · v1.0
> 定位：**本系统最高优先级的工程纪律**——每条都是真事故换来的，优先级高于族 A（资产建设）和族 B（运行应答）中的常规流程规则。
> 整合来源：AGENTS.md 全部事故红线段落（13 条）。
> 优先级：**安全红线（最高）> 数据完整性红线 > 流程红线**。
> 见 `RULES-MAP-system-norms-v1.0.md` 了解整体规则地图。

---

## 0. 优先级分层

| 优先级 | 类别 | 含义 | 触发时行为 |
|---|---|---|---|
| **S 级** | 安全红线 | 可能导致凭据外泄/客户数据泄露/越权操作 | 立即停止，汇报，不做任何妥协 |
| **A 级** | 数据完整性红线 | 可能导致代码/数据/资产损坏或丢失 | 停下来按红线处理，不图快 |
| **B 级** | 流程纪律红线 | 可能导致重复劳动/错误结论/资源浪费 | 执行对应校验流程 |

---

## 1. S 级：安全红线（最高优先级，覆盖一切）

### C-01 已登录客户端只读红线
- **事故日期**：2026-11-24（owner 当面明令，最高优先级）
- **现象**：通过企业微信/微信客户端做 AX/GUI 自动化时，有写入风险
- **铁律**：
  - 严格只读不写——绝不发送消息/触发发送/合成鼠标点击/键盘事件/设值
  - 只允许 `AXUIElementCopyAttributeValue` 系列只读 Get
  - 切会话由人工手动操作，程序不得代点
  - 唯一允许的网络出口（webhook）默认关闭，且方向只能是「读出」
- **机器门禁**：`wecom-ax-collector/tests/test_02_readonly_guard.py`（静态扫描，出现任何写入 API 即测试失败）
- **例外**：须 owner 书面授权

### C-02 明文凭据扫描红线
- **事故日期**：2026-08-21 起逐步加固
- **现象**：API key/token 被不慎写入代码或 markdown
- **铁律**：
  - 凭据只能存 `~/.openclaw/secrets/` 或 Secret Store
  - 绝不把凭据/API key/敏感身份写入任何 markdown 文件（包括记忆）
- **机器门禁**：pre-commit step 0 `secret_scan.py`（命中即阻断，先于一切自动 add）

### C-03 生成物/客户数据 force-add 入库红线
- **事故日期**：2026-11~12（四连：office-generation / bdms / contract-approval / revenue-recognition）
- **现象**：真实客户合同 OCR/审计报告被 force-add 进版本库，敏感数据外泄
- **铁律**：
  - 生成物（测试产物/运行时日志/output 报表/客户数据/.bak/state 快照）一律不入库
  - 禁止用 `git add -f` 强行加入命中忽略规则的文件
  - 确属刻意保留 → 在 `tracked_artifact.allowlist` 逐行精确登记 + 理由
- **机器门禁**：pre-commit step 10 `tracked_artifact_check.py`

### C-04 GitHub 凭据链路红线
- **事故日期**：2026-11-23
- **现象**：token 走剪贴板被清空导致丢 2 次；反复发起 device flow 7 次全超时
- **铁律**：
  - token 只走 Rex 本机终端命令字符串，不走剪贴板或聊天正文
  - device flow 授权最多发起 1 次，把一次性码交 Rex 等确认
  - 禁止无限重试——绝不重复执行相同操作超过 5 次
  - 清 keychain 旧条目：`printf 'protocol=https\nhost=github.com\n\n' | git credential-osxkeychain erase`

---

## 2. A 级：数据完整性红线（防损坏/防丢失）

### C-05 批量脚本正则截断红线
- **事故日期**：2026-11-30
- **现象**：用非贪婪正则 `.*?` 截取 frontmatter，正文里的 Markdown 分隔线 `---` 被误当结束符 → 26 个文件 3373 行被删除
- **铁律**：
  - 批量改 Markdown frontmatter 必须**逐行精确锚定** `^---$`（文件首行 + 第一个闭合行），绝不用非贪婪跨行正则
  - 写回必须保留正文（`body_start` 之后的原始行）
  - 批量脚本提交前先做**完整性校验**：对比每个改动文件与 HEAD~1 行数，任何文件行数减少即停
  - 提交信息出现异常大删除量时，先 diff 核实再提交
- **修复路径**：坏提交未推送 → 隔离临时 index + `read-tree HEAD` + 恢复 + `commit-tree`/`update-ref` 替换

### C-06 git index 共享红线
- **事故日期**：2026-11-10 / 2026-11-19（两次）
- **现象**：多会话并行时共享 index 被污染 → `git status` 显示假删除 → 差点误 reset 破坏其他会话 WIP
- **铁律**：
  - 禁止凭失真 `git status` 就去 `git reset --mixed`/`checkout`——那会动到并行会话的在途暂存
  - 禁止把自己的 result 写进非本人任务的归档
  - 多会话提交必须用**隔离临时 index**：`GIT_INDEX_FILE=$TMPIDX git read-tree HEAD` → add → write-tree → commit-tree → update-ref
  - 发现文件被多线污染时，停手汇报，不擅自还原

### C-07 skill-sync 镜像红线
- **事故日期**：2026-11-18
- **现象**：sandbox `skills/` 里写的 skill 文件被同步删除——权威源（`L4-proprietary/skills/`）没有，下次同步就删
- **铁律**：
  - 新增/修改 skill 内容，**先写权威源**（`L4-proprietary/skills/<name>/…`），再同步/使用
  - sandbox `skills/` 只读，**禁止**当作编辑目标
  - 提交前确认主仓权威源已含该文件
  - 镜像已回拷后，sandbox 里同名文件是副本；发现 `D`/`M` 不要 `git checkout` 乱还原，先比对权威源

### C-08 调试路径假象当事实红线
- **事故日期**：2026-12-02
- **现象**：在子目录用「相对仓库根」的错误路径查 `git ls-files` → 得出 0 跟踪/51 个 .py 从未提交的假象 → 差点基于错误前提执行空 add
- **铁律**：
  - 输出「某文件/目录未跟踪/未提交/丢失/需补提交」结论前，**必须在仓库根用绝对路径做三连证**：
    1. `git ls-files <path>` 计数
    2. `git ls-files --others --exclude-standard <path>` 确有无未跟踪
    3. `git diff HEAD -- <path>` 为空 + `git log --diff-filter=A --reverse -- <path>` 有入库提交
  - 三者一致才可下结论；任一与初判矛盾即视为假象，重查 cwd 与路径口径
  - 绝不把 debug 中途、cwd/路径尚未对齐时读到的数字，写进给用户的最终事实结论或提交建议
  - 用户基于你给的前提拍板后，动手前先复核前提；前提不成立就停手、当面纠正并给证据，**绝不将错就错造空 commit**

### C-09 会话清理 / stale 误杀红线
- **事故日期**：2026-11-11 / 2026-11-17（两次）
- **现象**：未归档空闲会话被批量剪枝 → 长任务会话被 stale 误杀
- **铁律**：
  - 长任务会话必须明确标记（任务卡 + 心跳），防止被剪枝
  - 空闲会话归档前必须确认无在途工作
  - 子代理/后台任务必须有持续信号或显式 keep alive

---

## 3. B 级：流程纪律红线（防错误结论 / 防返工）

### C-10 Office 旧版 .doc 表单域读取假象红线
- **事故日期**：2026-12-06（OA 合同 890839）
- **现象**：用 `data.decode("utf-16-le")` 粗抽 WordDocument 流，把"15 日"读成空白/缓存的"5"
- **铁律**：
  - 读 .doc/.docx 关键字段（金额、账期天数、日期、账号、邮箱、数量）时，**字段真值以"权威渲染"为准**：优先 OA/Office 在线渲染视图或 PDF/截图、或用真正解析器（libreoffice/soffice 转文本、python-docx 处理 .docx、解析 OLE 表格流取 FFData 域结果）
  - **禁止**只凭对 WordDocument 原始字节的 utf-16 正则抽取就下"空白/缺失/数值=X"的结论
  - 文本抽取值与在线渲染/截图**冲突即判为假象**，以渲染真值为准
  - 绝不把"我没抽到"等同于"合同没写"。缺字段类指控属强结论，必须在权威渲染里确认确无，再上报
  - 引用合同条款支撑某风险点时，**核对所引原文与风险点是否同一主题**——引句≠相关，须做主题一致性校验

### C-11 定时任务接线红线
- **事故日期**：2026-12-01（同类第二次，第一次 2026-11-08）
- **现象**：组件建好了验收了，但 promote.py 从未接入 launchd → 验收后 4 天零运行 → 哑资产
- **铁律**：
  - 组件闭环验收项必须包含「**存在可持续触发机制**」：需自动运行的脚本必须有 launchd/cron 调度 + scheduler-guard manifest 登记，两者齐备才算闭环
  - 新增/变更 plist 后同步三处：`~/Library/LaunchAgents/` + `scheduler-guard/LaunchAgent/` 模板库 + `manifest.yaml`
  - 验证口径：launchd 任务用 `launchctl bootstrap/kickstart` 真实触发验证，**禁止仅凭 `ls plist` 或 `launchctl list` 就当已生效**
- **机器门禁**：`scheduler-guard/audit.py`（orphan 检测 + intent_not_wired 检测）

### C-12 LaunchAgent PATH 声明红线
- **事故日期**：2026-11-25
- **现象**：plist 里靠 `source ~/.zshenv` 获取 PATH → launchd 下不保证生效 → 脚本静默失败
- **铁律**：
  - 禁止在 plist 里靠 `source ~/.zshenv` / `source ~/.zshrc` 获取 PATH
  - 定时任务/子进程调外部 CLI 时用**绝对路径兜底**（`shutil.which` + 候选绝对路径），禁止裸命令名依赖 PATH

### C-13 检测器口径单一事实源红线
- **事故日期**：2026-11-25
- **现象**：健康检查与 pre-commit 门禁两套口径不一致 → 监控长期说谎
- **铁律**：
  - 同一规则的判定逻辑必须**单一事实源**：asset_gate.py 是 pre-commit / safe_commit / CI 三处的同一套判定
  - 「数据源不可用」出现即视为**缺陷**，不得当作正常输出提交
  - `--check` 的「无漂移」结论只在数据源全可用时才有证明力

### C-14 Gateway 重启安全铁律
- **事故日期**：2026-10-27
- **现象**：Gateway 重启前路径未确认 → 恢复后服务异常
- **铁律**：
  - 重启前确认安装位置与更新路径
  - 保留回滚副本
  - 重启后验证服务恢复语义
  - 防死循环：长任务必须有超时/中断机制

### C-15 Node 运行时升级 + 重启恢复语义红线
- **事故日期**：2026-12-03（node 26.7.0→26.14.0）
- **现象**：Node 升级后行为变化，组件恢复语义与升级前不一致
- **铁律**：
  - 升级前记录基线版本
  - 升级后跑关键组件回归测试
  - 有行为差异立即回滚或修复，不得"先上线再说"

### C-16 隔离测试防误触红线（A 级：数据完整性）
- **事故日期**：2026-12-08（自测脚本 `$$` 跨调用不一致 → cd 失败仍在主仓继续执行）
- **现象**：隔离自测脚本用 `$$` 取临时目录（PID 每次调用不同）→ `cd /tmp/rule-self-test-<新PID>` 失败但脚本未 set -e → 在错误 cwd（真实主仓）继续执行 → **截断 registry.yaml（52KB→17B）** + **删除 .gitignore**
- **根因**：① 临时目录变量跨 exec 调用不稳定（`$$` 而非持久化路径）；② 脚本无 `set -euo pipefail`，cd 失败不终止；③ 写操作用裸相对路径（`echo ... > L2-infra/...`），cwd 错误时直接打到真实仓库；④ 测试后无 `git status` 对比基线自检
- **铁律**：
  - 隔离/临时测试脚本**必须**以 `set -euo pipefail` 开头（cd 失败即终止）
  - `cd "$TESTDIR"` 必须带 `|| exit 1` 保护，且 cd 后断言 cwd
  - 测试写文件**必须**用**绝对路径**（`"$TESTDIR/..."`），禁止裸相对路径
  - 临时目录用 `mktemp -d` + 持久化路径，禁止跨调用不稳定的 `$$`
  - 测试结束**必须** `git status` 对比基线，发现意外改动立即恢复（`git checkout --` 或汇报）
- **机器门禁**：pre-commit step 12 `isolation_test_safety_check.py`（新增/修改的 shell 测试脚本必须 set -euo pipefail + cd 保护 + 绝对路径写操作）
- **同类教训**：与 C-06（git index 共享）同族——隔离环境操作必须物理隔离，不得依赖「cwd 恰好正确」

---

## 4. 触发与处置

**遇到任何红线疑似触发时**：
1. **立即停止当前操作**——尤其是写操作、删除操作、推送操作
2. **三连证确认**（如适用）：用权威方法核实，不凭 debug 中间读数下结论
3. **按红线处置**：对照本索引对应条目执行标准处置流程
4. **记录**：高严重度（S/A 级）须记录到对应事故复盘或 delivery-quality
5. **升级**：不确定是否触发 → 问 owner，不赌

---

## 5. 版本历史

| 版本 | 日期 | 变更 |
|---|---|---|
| v1.0 | 2026-12-08 | 事故红线索引初版：15 条红线，分 S/A/B 三级，整合自 AGENTS.md 全部事故段落 |
| v1.1 | 2026-12-08 | 新增 C-16 隔离测试防误触红线（registry.yaml 被截断事故）：set -euo pipefail + cd 保护 + 绝对路径写操作，机器门禁 pre-commit step 12 |

### 相关文件

- `AGENTS.md` — 各红线原始出处（事故详情 + 根因分析）
- `docs/architecture/RULES-MAP-system-norms-v1.0.md` — 全系统规则地图
- `L2-infra/components/config/asset_gate.py` — 机器门禁统一入口
- `L2-infra/components/scheduler-guard/` — 调度接线门禁
