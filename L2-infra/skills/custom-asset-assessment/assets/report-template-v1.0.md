# 自定义资产评估报告 · 固定模板 v1.0（custom-asset-assessment 输出骨架）

> 用法：每轮评估复制本文件为 `reports/system-inventory/NN-<主题>-<YYYYMMDD>.md`，逐节填写。
> **7 节主结构固定，禁止增删/改名主章节**（Rex 2026-12-31 评审固化）；编号整改项前缀按轮次递增（LEV / V5 / V6 / V7…）。
> 命名规范（R7 / V6-5）：模板文件遵循全资产命名规范——小写 kebab-case 带版本号，模板类放 `assets/`。
> 归档规则（R2 / R6）：完成并回填第 6 节后，**正式 final 定稿**复制到 `archive/ASSESSMENT-v<X.Y>-<YYYYMMDD-HHMM>-final.md`；
> 临时/测试/生成物与「用后确认为临时文件」的中间产物（如报告 12）不入 final 归档，仅在确认其为正式定稿或明确归档后登记。

# 系统自定义资产评估+整改方案（v<X.Y> · <日期> · <副标题>）

> 执行方式：按技能 `custom-asset-assessment` SOP 实跑（步骤 0→7）｜ 评估范围：<…，默认含技能自身>
> 基线快照：<YYYY-MM-DD HH:MM TZ> ｜ HEAD `<short>` ｜ branch `<>` ｜ OpenClaw <ver>
> 上一版（基线）：`archive/ASSESSMENT-v<prev>-<...>-final.md` 或 `NN-*.md`

## 1. 梳理范围
- 本轮目标：
- 纳入：（三源 + 具体层/载体，含「技能自身」时显式写明）
- 排除：（客户采集物 / recovered/tmp/sandboxes/backups / 个人记忆文件等）
- 只读边界：本轮是否仅评估不改资产；若含执行，列出已获授权项。

## 2. 相关资产目录
| 源 | 路径 / 配置键 | 内容 |
|---|---|---|
| ① 仓 L0–L4 | `L0-gateway/` `L1_runtime/` `L2-infra/{components,skills,hooks,plugins}` `L3-business/` `L4-proprietary/` `.github/` | … |
| ② 全局 | `~/.openclaw/{skills,plugin-skills,plugins,agents,bin,tools}` | … |
| ③ 配置 | `~/.openclaw/openclaw.json`（agents/bindings/plugins.entries/skills.entries/hooks.internal/cron） | … |
| 台账 SSOT | `L2-infra/components/config/capability-registry/registry.yaml` + `docs/architecture/01-asset-inventory.md` | … |

## 3. 分析评估结果

### 3.1 上一轮「已交付物」与「待执行建议」分栏（严禁混栏）
| A. 上一轮已交付（实际提交/推送） | 提交 SHA | 本轮复核 |
|---|---|---|
| … | | |
| B. 上一轮提出的待执行建议（未授权≠未完成） | 当时状态 | 本轮处置 |
| … | | |

### 3.2 三源资产总盘子（机器计数）
| 源 | 指标 | 数值 |
|---|---|---|
| ① | registry 能力（L2/L3/L4）、git tracked、自建技能 | |
| ② | skills / plugins（enabled） | |
| ③ | agents / models / launchd / secrets / databases | |
| 卫生 | 临时/备份体积 top | |

### 3.3 资产关系图谱（强制保留，随事实更新；self_test 校验相邻版本节点数偏差 ≤30%）
```mermaid
graph TD
    L0[L0-install<br/>安装流水线] --> L1[L1_runtime<br/>运行时抽象层]
    L1 --> L2[L2-infra<br/>NN 组件 + NN 技能]
    L2 --> L3[L3-business<br/>NN 组件 + NN 技能]
    L3 --> L4[L4-proprietary<br/>NN 组件 + NN 技能]
    L0 --> REG[registry.yaml<br/>能力台账]
    L1 --> REG
    L2 --> REG
    L3 --> REG
    L4 --> REG
    RG[Release Gate<br/>发布门禁] -.门禁.-> L2
```

### 3.4 逐项评估结论（编号问题）
#### V<x>-N　<标题>
- 现状（含机器证据）：
- 对照标尺（原生优先/治理4维/绑定度）：
- 判定：
- 证据命令与输出：

### 3.5 不需要动的健康项（防过度整改）
- …

## 4. 整改方案
| 编号 | 现状 | 根因 | 目标 | 具体动作 | 影响面 | 风险 | 授权级别 |
|---|---|---|---|---|---|---|---|

## 5. 执行顺序/步骤（分波次）
| 波次 | 项 | 风险 | 值守/决策点 |
|---|---|---|---|
| Wave1 文档/元数据（可自动连续） | | 低 | 自动 |
| Wave2 门禁/实测 | | 中 | 不符即停 |
| Wave3 改名/重构 | | 高 | 必须人工 |

## 6. 执行结果回填（执行后当场填；未执行保持「待执行」）
| 编号 | 执行人 | 提交 SHA | 门禁结果 | 完成时间 | 状态(待执行/已完成/已回退) |
|---|---|---|---|---|---|
| | | | | | 待执行 |

## 7. 附：方法论自检
- SOP 步骤 0–7 跑通情况：
- 需回写本技能（custom-asset-assessment）的修正点：
- 下一轮基线指针：
