# 知识库

> 系统建设的知识沉淀中枢。本知识库按 **3 维矩阵** 组织：层级 × 阶段 × 类别。

> **口径分治（2026-12-16，[ADR-202612-039](../architecture/adr/ADR-202612-039-knowledge-system-reconciliation.md) D2）**：技术库沿用三维矩阵（layer/stage 必填）；业务知识库（`by-category/business/`，以 `dimension` 或 `kb_model: business` 标识）采用 **业务维度 × 角色 × 知识类型** 模型，豁免 layer/stage，`category` 取维度级受控枚举（禁止层级路径）。校验与统计由 `kb_index.py` 自动按模型分治。

> **角色库定位（2026-12-16，[ADR-202612-039](../architecture/adr/ADR-202612-039-knowledge-system-reconciliation.md) D4）**：`roles/*/` 四件套是**角色能力参考知识**，不自动等于可运行 agent。每个角色 AGENTS.md 用 `runtime_skill: <在役 skill>` 声明运行时映射（映射目标必须真实存在）；无对应 skill 的标 `reference_only: true`。21 个角色现状：4 个有映射、17 个参考专用。

## 1. 三维模型

```
              设计 (Design)        开发 (Develop)        管理 (Manage)
         ┌──────────────────┬──────────────────┬──────────────────┐
系统层   │   system-design   │  system-develop  │  system-manage  │
(L1)     │                  │                  │                  │
         ├──────────────────┼──────────────────┼──────────────────┤
基础     │ infra-design     │ infra-develop    │ infra-manage    │
设施层   │                  │                  │                  │
(L2)     │                  │                  │                  │
         ├──────────────────┼──────────────────┼──────────────────┤
通用     │ generic-design   │ generic-develop  │ generic-manage  │
业务层   │                  │                  │                  │
(L3)     │                  │                  │                  │
         ├──────────────────┼──────────────────┼──────────────────┤
专有     │ proprietary-     │ proprietary-     │ proprietary-     │
业务层   │ design           │ develop          │ manage          │
(L4)     │                  │                  │                  │
         └──────────────────┴──────────────────┴──────────────────┘

每一格包含 3 类知识:
  · 业界实践 (industry-practices)
  · 理论知识 (theoretical-knowledge)
  · 项目经验 (project-experience) — 正确 & 错误
```

## 2. 目录结构

```
knowledge-base/
├── README.md                    (本文件)
├── INDEX.md                     (按主题/标签的快速索引，§5 自动生成)
│
├── by-layer/                    (按层级 — 唯一物理纵深视角)
│   ├── L2-infrastructure/{knowledge,roles}
│   ├── L3-generic-business/knowledge/
│   └── L4-proprietary-business/knowledge/
│
├── by-category/                 (按类别 — 知识类型视角)
│   ├── industry/                (业界实践；现含 personal-finance/)
│   ├── business/                (业务知识库：finance/project-management/
│   │                             methodology/saas-development/contract-management/
│   │                             software-development/cross-border-ecommerce/
│   │                             after-sales/implementation)
│   └── project-experience/      (项目经验)
│       ├── adr/                 (架构决策记录)
│       ├── correct/             (经验卡片 — 含踩坑复盘，kind 字段区分正/反)
│       └── README.md            (经验沉淀模型说明)
│
├── oa-contract-review-workflow.md
├── oa-project-implementation-workflows.md
│
└── templates/                   (模板)
    ├── KB-ARTICLE.md
    ├── EXPERIENCE-CARD.md
    ├── ADR.md
    └── LIBRARY-ITEM.md
```

> **物理落地说明（2026-12-13 校对）**：ADR-202608-002 三维矩阵中的
> **阶段维（design/develop/manage）与横切维不设物理目录**——由 frontmatter
> `stage` / `tags` 字段承载，经 `kb_index.py` 查询；横切主题以 tag
> （security/observability/compliance 等）检索。错误经验不单独建 `incorrect/`
> 目录，统一放 `correct/` 并以 frontmatter `kind: correct|incorrect` 区分。
> ADR 历史正文保留原始设计描述不改写，以此处实现现状为准。

## 3. 使用规范

### 3.1 添加知识时

每条知识必须明确：
1. **层级** (L1~L4) — 适用于哪些层
2. **阶段** (design/develop/manage) — 在哪个阶段使用
3. **类别** (industry/theory/experience) — 知识类型
4. **元数据** — 标题、标签、日期、来源、置信度

### 3.2 命名规范

- 知识文章：`KB-<序号>-<短描述>.md` (如 `KB-001-openclaw-skill-system.md`)
- 经验卡片：`EXP-<YYYYMMDD>-<短描述>.md`
- ADR：`ADR-<YYYYMM>-<短描述>.md`
- 横切专题：`CC-<主题>.md`

### 3.3 元数据规范 (frontmatter)

每篇文档必须以 YAML frontmatter 开头：

```yaml
---
title: 知识标题
layers: [L1, L2]                # 适用层级
stage: design                  # 主要阶段
category: industry-practice    # 类别
tags: [tag1, tag2]
created: 2026-08-21
updated: 2026-08-21
confidence: high               # high | medium | low
sources:                       # 来源（业界实践/理论必须有，经验可选）
  - title: 来源标题
    url: https://...
    accessed: 2026-08-21
---
```

### 3.4 检索策略

- **已知层级** → `by-layer/<L>/knowledge|roles/`
- **已知阶段** → 不设物理目录：`kb_index.py --query layer=L2 stage=manage`
- **已知类别** → `by-category/<industry|business|project-experience>/`
- **主题/标签检索** → `INDEX.md` §5 自动区，或 `kb_index.py --query tag=<tag>`

## 4. 经验沉淀模型

详见 `by-category/project-experience/README.md`，核心规则：

- **日常/零散工作** → 经验卡片 (EXPERIENCE-CARD.md)
- **定期/架构设计** → ADR (ADR.md)
- **触发升级**：影响 ≥2 层、涉及 L1/L2 契约、需多模块对齐 → 必须升级为 ADR

## 5. 自建知识库系统 (演进目标)

详见 `../architecture/00-system-architecture.md` §5.3。
- 当前：Markdown 文件 + 元数据
- 目标：自建系统，支持人机协作阅读、跨系统移植
- 迁移策略：文件形式保留为**导出格式**

## 6. 相关文档

- 系统架构：`../architecture/00-system-architecture.md`
- 经验模型：`by-category/project-experience/README.md`
- 模板：`templates/`
