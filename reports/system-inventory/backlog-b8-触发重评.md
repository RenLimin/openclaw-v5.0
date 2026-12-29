# B8 触发式重评报告 — 三源对账 + registry 自校验 + 绑定度重扫

> 任务：task-20261229-backlog g9 · 执行：Jerry（无人值守）· 时点：2026-12-30 00:50 (+08:00)
> 触发：本卡 g1→g7 完成后收尾重评（B8 定义：「遗留触发项重评 — 触发时执行」）
> 快照基线：HEAD=a1a3eca2（g5 提交时）

## 1. 三源对账（workspace 仓 / 全局 ~/.openclaw / openclaw.json）

### 源 1：workspace 仓（git 版本化自建）
- 组件目录：**50 个**（git 跟踪、非隐藏；排除 `.deprecated` 归档区）
- skills 目录：**31 个**（git 跟踪）
- 与 registry 绑定：50 个组件中 **49 个有 registry 条目**；唯一"缺口"`finance_engine` 为 **symlink 别名**（→ finance-engine），真实组件 `finance-engine` 已在 registry（domain=finance）✅

### 源 2：全局 ~/.openclaw/
- `skills/`：44 个（arkcli-* 等官方/npm 自带 + 自建）
- `plugin-skills/`：19 个（tavily/canvas/browser-automation/wecomcli-* 等，对应已启插件）
- `plugins/`：feedback-guard + model-scheduling（自建）
- `agents/`：9 个（main/ms-*/wecom-default-dm-1313 等）
- `bin/`：git-credential-openclaw-file；`tools/`：llama.cpp + node

### 源 3：openclaw.json 配置
- **plugins.entries：10 个 enabled**（longcat/tavily/wecom-openclaw-plugin/llama-cpp/openclaw-weixin/context-guardian/session-boundary-guard/deepseek/skill-workshop/feedback-guard）
- **skills.entries：1 个 enabled**（openmaic）；其余 12 个显式 disabled
- **hooks.internal.entries：3 个 enabled**（session-memory/compaction-guard/answer-contract-guard）

### 配置悬空检测（enabled=true 但无落点）
| enabled 项 | 落点 | 状态 |
|---|---|---|
| plugins 10 个 | ~/.openclaw/plugins/（feedback-guard/model-scheduling）+ 官方插件 | ✅ 有落点 |
| skill openmaic | ~/.openclaw/skills/ | ✅ 有落点 |
| hooks 3 个 | L2 组件（compaction-guard/answer-contract-guard/session-memory 对应脚本） | ✅ 有落点 |
| **悬空项** | — | **0 个** ✅ |

## 2. registry 自校验

```
注册表自校验: 检查 173 条 entry 路径
✅ lifecycle 字段：115/115 全填写且合法
✅ runtime_binding 字段：115/115 合法（path_cli 64 / plugin 5 / none 42 / runtime_api 4）
✅ 全部 entry 路径真实存在（173 条），health 探针通过（6 条：browser-automation/config/
   personal-health-management/skill-system-health-check/skill-system-asset-inventory/
   customer-project-register）
```
**结论：registry 自校验通过（115/115，无孤儿 entry、无非法字段）。**
本批 g1（domain 回填）+ g2（authority 回填）+ g3（deprecated 补标 6 条）后计数 109→115，全绿。

## 3. 绑定度重扫（registry ↔ 实际资产）

| 检查项 | 结果 |
|---|---|
| workspace 组件 ↔ registry | 50 组件中 49 有条目，finance_engine 别名已由 finance-engine 覆盖 → **缺口 0** |
| registry 条目 ↔ 文件存在性 | 173 条 entry 路径全部真实存在（validate 实查）→ **孤儿 0** |
| 已归档 ↔ 标记 | g3 补标 6 条 deprecated（3 死件脚本 + session-isolation-sharing + cissp-learning + bdms 旧稿）→ **漏标 0** |
| 调度意图 ↔ 实际接线 | memory-promotion-gate（scheduled）launchd 03:30 + manifest 登记 ✅；system-full-audit（scheduled）双 launchd ✅ |
| 配置悬空 | enabled=true 无落点 **0 项** |

## 4. 本批累计成果（g1→g7）

| goal | 交付 | 状态 |
|---|---|---|
| g1 | registry domain 回填 47 条 → 109/109 | done（8dab6c9） |
| g2 | memory-promotion-gate authority=authoritative | done（5e66b13） |
| g3 | deprecated 核查补标 6 条 → 115/115 | done（164681c） |
| g4 | B4a 资产盘点报告（实测 ≈60G，可 trash ≈30G） | done（3f811ca） |
| g5 | git gc --aggressive：.git 1.8G→133M（释放≈1.67G） | done（a1a3eca2） |
| g6 | B4b 清理体系扩展设计（tempcleanctl v2，可回收≈27.5G） | done（96fdd761） |
| g7 | 知识库架构图（ADR-039 D1/D3） | done（1f288dbc） |
| g8 | delivery-center M1 采集层任务卡 | in-progress（独立卡 task-20261230-m1-collector） |
| g9 | 本报告 | done |

## 5. 结论与建议

1. **系统无配置悬空、无 registry 孤儿、无组件缺口** → 三源对账 + 绑定度全绿。
2. **剩余待办**（均需 Rex 拍板，非无人值守范围）：
   - B4 实际删除（≈27.5G 可回收）→ 按 g6 设计走 trash + Rex 确认清单
   - B3 filter-repo 改历史 → 单独授权（g5 已用安全 gc 释放 1.67G，剩余收益低）
   - g8 采集层编码 → task-20261230-m1-collector 独立窗口
3. **注意**：bdms 数据面为动态资产（采集层建设中），本报告的绑定度结论在采集层收敛后需复核一次（对齐执行协议）。

## 6. 快照声明

- 时点 2026-12-30 00:50；bdms 采集层（task-20261230-m1-collector）在建设中，其绑定度/计数结论待收敛后复核。
- git 工作树：仅 2 个 owner 的 20261218 交付报告未跟踪（红线，未提交）。
