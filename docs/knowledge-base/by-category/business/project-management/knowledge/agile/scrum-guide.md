---
title: "Scrum 指南要点"
id: PM-010
description: "Scrum 框架的核心概念、角色、事件和工件"
source: "Scrum Guide 2020 (Schwaber & Sutherland)"
version: "Scrum Guide 2020"
category: "industry-practice"
dimension: "project-management"
stage: "manage"
sub_area: "agile"
type: "industry-practice"
tags: ["project-management", "agile", "scrum", "framework"]
related: [PM-005, PM-012]
last_reviewed: "2026-09-06"
---

# Scrum 指南要点

> Scrum 是轻量化的敏捷框架，通过迭代增量方式交付价值。

## 核心概念

### 经验主义
Scrum 基于经验主义——知识来自经验，决策基于所见。
三个支柱：透明（Transparency）、检视（Inspection）、适应（Adaptation）。

### Scrum 价值观
- **承诺**：对 Sprint 目标负责
- **专注**：聚焦 Sprint 工作
- **开放**：透明面对挑战
- **尊重**：尊重彼此的能力和贡献
- **勇气**：做正确的事，解决难题

## 三个角色

| 角色 | 职责 | 不做 |
|------|------|------|
| **产品负责人（PO）** | 最大化产品价值，管理 Product Backlog | 不做技术决策、不分配任务 |
| **Scrum Master** | 促进 Scrum 实践，移除障碍 | 不做项目管理、不做团队领导 |
| **开发团队** | 交付可用的增量 | 不接受外部任务指派 |

## 五个事件

| 事件 | 时长（4 周 Sprint） | 目的 |
|------|---------------------|------|
| **Sprint** | 2-4 周 | 所有其他事件的容器 |
| **Sprint 计划** | ≤ 8 小时 | 定义 Sprint 目标和计划 |
| **每日站会** | ≤ 15 分钟 | 检视进度，调整计划 |
| **Sprint 评审** | ≤ 4 小时 | 展示增量，收集反馈 |
| **Sprint 回顾** | ≤ 3 小时 | 改进流程 |

## 三个工件

| 工件 | 目的 | 承诺 |
|------|------|------|
| **Product Backlog** | 产品需求的有序列表 | Product Goal |
| **Sprint Backlog** | Sprint 中选中的任务 + 计划 | Sprint Goal |
| **增量** | 达到"完成"定义的可工作产品 | Definition of Done |

## 关键实践

### Definition of Done（完成的定义）
团队对"完成"的共同理解，确保增量质量。
- 代码审查通过
- 测试通过
- 文档更新
- 可部署

### Product Backlog 管理
- 按价值排序
- 细化（Refinement）持续进行
- 每个条目有清晰的验收标准

### Sprint 执行
- Sprint 目标不变
- 每日检视进度
- 必要时调整 Sprint Backlog

## 适用场景

- ✅ 需求不明确或频繁变化
- ✅ 需要快速交付和反馈
- ✅ 跨职能自组织团队
- ❌ 需求极其稳定且可预测
- ❌ 团队无法频繁交付

## 注意事项

- Scrum 是框架而非银弹，需要结合 [tailoring.md](../pmbok-8th/tailoring.md) 裁剪
- 避免"伪 Scrum"：仪式齐全但无自组织和经验主义
- 产品负责人和 Scrum Master 角色不可兼任（责任冲突）
- Sprint 目标一旦确定应保持稳定，变更走 [change-request.md](../../templates/change-request.md)

## 参考资料

- Scrum Guide: https://scrumguides.org/
- Ken Schwaber & Jeff Sutherland, "The Scrum Guide" (2020)
