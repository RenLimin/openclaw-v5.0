---
name: project-delivery-ledger
description: "项目交付台账技能（L3 通用业务层，PDL-001）。以纯函数 validate_ledger 校验履约项/合同/验收实体的交付台账模型（不变量 + 规范化 + 评分 + 端口抽象），零 IO。作为 L4 customer-project-register（CPR）的父契约。用于交付台账生成、履约数据校验、L4 能力继承。"
---

# Project Delivery Ledger — 项目交付台账（L3 技能）

> L3 通用业务层技能（PDL，ADR-202612-038）。纯函数 `validate_ledger` 校验交付台账，零 IO。
>
> **触发场景**：交付台账生成、履约数据校验、L4 CPR 能力继承。

## 模块组成

| 模块 | 职责 |
|---|---|
| `pdl/models` | 履约项/合同/验收实体领域模型 |
| `pdl/invariants` | 台账不变量校验 |
| `pdl/normalize` | 数据规范化 |
| `pdl/scoring` | 履约评分 |
| `pdl/ports` | 端口抽象（零 IO） |
| `pdl/enums` | 状态/类型枚举 |
| `pdl/errors` | 错误定义 |

## 验收基线

- 全量单测：`python3 -m pytest L3-business/skills/project-delivery-ledger/tests -q`（68 passed）
- 登记：registry `project-delivery-ledger`（domain=delivery · lifecycle=stable · scheduling=on_demand）
- 定位：L4 CPR 父契约；与 `customer-project-register` 接口对齐

## 使用

```python
from pdl import validate_ledger
result = validate_ledger(ledger_data)  # 纯函数，零 IO
```
