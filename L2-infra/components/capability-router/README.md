# capability-router — 能力路由与编排层

L2 基础设施组件：从「有能力目录/注册表/执行引擎」走到「知道该用哪个、怎么串起来」。

## 分层位置

L2 基础设施层（同层复用 `dag-orchestrator` / `capability-registry` / `agent-registry`）。对 L3/L4 暴露**契约**（不直接透传 L1）。

- 设计：`DESIGN-v1.0.md`（详设）
- 大纲：`docs/architecture/DESIGN-OUTLINE-capability-routing-orchestration-layer-v1.0.md`
- 需求：`docs/architecture/PRD-capability-routing-orchestration-layer-v1.0.md`
- ADR：`docs/architecture/adr/ADR-202611-037-capability-routing-orchestration-layer.md`（accepted）
- 基准集：`docs/architecture/intent-benchmark-20-calibration.md`（Q-2 待 Rex 定标）

## 模块

| 模块 | 职责 | 状态 |
|---|---|---|
| `scripts/index_builder.py` | F-1 能力索引构建（skill frontmatter + registry 只读） | 待建 |
| `scripts/intent.py` | F-2 意图解析（规则优先 + 词法打分） | 待建 |
| `scripts/retriever.py` | F-3 top-k 检索（召回 + 精排复用 registry 打分） | 待建 |
| `scripts/injector.py` | F-4 上下文增量注入 | 待建 |
| `scripts/planner.py` | F-5 编排决策（skill/agent/dag 三模式） | 待建 |
| `scripts/dag_bridge.py` | F-6 DAG 适配桥（调 dag-orchestrator runner.py） | 待建 |
| `scripts/registry_client.py` | F-7 agent-registry 契约客户端 | 待建 |

配置：`config/router-policy.yaml`

## 建设阶段

| 阶段 | 内容 | 阻塞 |
|---|---|---|
| P0 | Rex 定标 Q-2 → 基准集冻结 | **Q-2 四争议项待 Rex（阻塞 M-1/M-2/F-5）** |
| P1 | index_builder + 漂移断言 + schema | 无 |
| P2 | intent + retriever + injector + planner | 部分依赖 P0 |
| P3 | dag-orchestrator 模板固化 → dag_bridge + registry_client | 无 |
| P4 | 开关/降级 + M-8 门禁 + VERIFICATION + 资产清单入册 | 无 |

首版默认 `mode: inject-only`（只注入不路由），先验证零副作用再切 full-route。

## 降级保证

`enabled: false` 或任何异常 → 全量目录注入（= 现状行为）。M-6 = 100% 可回退。

## 明确不做（v1.0）

语义向量 / 学习式排序 / 多运行时路由 / 跨层 trace / 自研并发队列 / 改 registry.yaml / 动 openclaw.json。详见 DESIGN-v1.0 §1。
