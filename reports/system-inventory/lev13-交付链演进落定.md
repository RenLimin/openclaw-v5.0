# LEV-13 实测落定：DMF / dms-framework / BDMS / CDI 交付链演进关系

> 2026-12-29 · 整改执行 Wave 2 · 状态：**演进关系已落定（含 BDMS 收尾复核）**

## 实测证据

| 维度 | delivery-management-framework (DMF) | dms-framework | BDMS | CDI |
|---|---|---|---|---|
| 层 | L3 | L3 | L4 | L4 |
| 最早提交 | `5ce9869`（DMF 独立出现） | `46842cc`（分层重构即存在，**更早**） | `8c5e975`（L4 交付管理系统） | — |
| 定位 | 交付管理**DDD 骨架**（Project/WorkItem/RACI/状态机/事件总线/模块注册） | 交付管理**框架引擎**（dms.py init/project/schema/module + Web UI + L4 继承机制） | 交付管理**业务系统**（确收/收入分析/利润管理，Web+DB） | 客户交付智能工作流（下游消费） |
| 代码互引 | 无（独立实现） | 无 | 引用 dms 系数据 | 引用 BDMS 数据 |
| runtime_binding（LEV-02） | path_cli | path_cli | path_cli（v4.3 复核） | path_cli |

## 落定结论

**交付链演进关系（L3 框架 → L4 业务）：**

```
dms-framework（L3 框架引擎，最古）──演进──▶ DMF（L3 DDD 骨架，项目/RACI/状态机）
        │                                            │
        └─────────────── 演进 ──▶ BDMS（L4 业务权威，确收/收入/利润）
                                          │
                                          └──消费──▶ CDI（L4 客户交付智能）
```

1. **dms-framework 是交付管理底座的最早形态**（分层重构即有）；**DMF 是其领域模型深化**（DDD 骨架），两者无代码耦合、定位互补（框架 vs 骨架）。
2. **BDMS 是 L4 业务权威**：确收/收入分析/利润管理，承接 DMS 系数据，业务上替代 DMS 系的财务视角。
3. **CDI 是 BDMS 下游**：客户交付智能工作流消费 BDMS 数据。
4. **BDMS 收尾复核（v4.3 已做）**：绑定度定为 🟡 path_cli（openclaw CLI×30/python3×37/读 openclaw.json），非🔴；本次落定后，08 Part 2.4 交付域「演进关系由 LEV-13 核实落定；BDMS 结论待收敛复核」→ **已落定、已复核**。

## registry 处置

- LEV-06 已给 4 条目补演进注记（DMF→dms-framework→BDMS→CDI），与本次落定一致，无需再改。

---
*LEV-13 · 实测结论与 08 方案一致（演进关系为框架→骨架→业务→下游），BDMS 收敛复核完成，继续 Wave 2。*
