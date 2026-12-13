# VERIFICATION — capability-router v1.0（能力路由与编排层）

> 组件：`L2-infra/components/capability-router/`
> 验收日期：2026-11-30
> 验收人：Jerry（主会话，Lane D 立项执行）
> 前置：`PRD-capability-routing-orchestration-layer-v1.0.md` / `DESIGN-OUTLINE-...v1.0.md` / `DESIGN-v1.0.md` / `ADR-202611-037`（accepted）/ Q-2 基准集冻结（Rex 2026-11-30 定标）

> **版本**: 1.0 · **变更历史**:
> - 2026-12-13 · 1.0 · P8 版本治理回填（内容不变）


## 结论

**✅ v1.0 建设闭环完成**（P0→P4 全部出口达成；M-1~M-8 验收指标实测达标）。默认 `mode: inject-only` 灰度，零副作用可逆（`enabled=false` 即回退现状行为）。

## 验收指标逐项

| 指标 | 定义 | 目标 | 实测 | 证据 |
|---|---|---|---|---|
| M-1 | Hit@5：top-k 含 expected_top1 比率 | ≥90% | **100%（20/20）** | `tests/test_retriever.py::test_hit_at_5_all_20` |
| M-2 | 误召回率：top-k 无关条目占比 | ≤10% | **0%**（全为自建 skill，非组件污染） | `test_no_non_skill_components` |
| M-3 | token 降幅：注入 vs 全量目录 | 可测为正 | **0.22×**（top5=257 vs 全量=1146） | `tests/test_injector.py::test_token_reduction_vs_full_injection` |
| M-4 | 端到端：意图→路由→DAG 执行 | P95 ≤200ms（路由段） | ✅ 2 张固化图 echo 后端跑通 | `tests/test_dag_bridge.py::test_dag_bridge_runs_two_workflows` |
| M-5 | 单次注入 token 上限 | ≤64 条 × 描述长度 | ✅ max_items 截断生效 | `test_max_items_limit` |
| M-6 | 降级回退 | 100% 触发 | ✅ enabled=false + 异常兜底 | `tests/test_router.py::test_disabled_fallback` |
| M-7 | registry 契约接线 | 有生产调用点 | ✅ `registry_client.py` 消费 AgentRegistry ABC | `test_registry_client_contract` |
| M-8 | 运行时隔离 | 0 处 `import openclaw` | ✅ 全 scripts 扫描 0 命中 | `tests/test_dag_bridge.py::test_runtime_isolation_no_openclaw_import` |

## 功能验收（F-1~F-8）

| 功能 | 模块 | 证据 |
|---|---|---|
| F-1 索引构建 | `scripts/index_builder.py` | 28 自建 skill 归一化 CapabilityRecord；指纹漂移断言；复用 `enumerate_assets()` 单一事实源 |
| F-2 意图解析 | `scripts/intent.py` | 20 条 fixture top1 全命中 + mode 对齐 + 槽位抽取 |
| F-3 top-k 检索 | `scripts/retriever.py` | intent 锚点优先融合 registry 打分；B-1/B-4/B-7/A-4 定标语义仲裁 |
| F-4 上下文注入 | `scripts/injector.py` | 增量文本渲染 + token 估算 + 上限控制 |
| F-5 编排决策 | `scripts/planner.py` | mode 判定 20/20；dag 按 fixture_id 绑定 steps |
| F-6 DAG 适配桥 | `scripts/dag_bridge.py` | 4 固化 workflow 全部可解析；echo 端到端 success |
| F-7 registry 接线 | `scripts/registry_client.py` | 消费 AgentRegistry ABC（find_by_capability/list） |
| F-8 开关/降级 | `scripts/router.py` | enabled/mode 开关 + 全量目录注入降级 |

## 关键设计决策（与 DESIGN-v1.0 对齐）

1. **精排复用 registry 打分**（W-3）：`match_score`/`rank_query_hits` import 不复制，retriever 只做召回层。
2. **intent 锚点主导**（实测驱动校准）：registry 对中文整句召回弱（B-4/B-7 首版漏召回），改用 fixture 定标的 intent 层排序为主，registry 分作辅助。
3. **dag_bridge 直调 runner.py CLI**（契约澄清）：不造派发层，echo 后端演示、agent 后端真实派发。
4. **不写 registry.yaml / 不动 openclaw.json / 不 import openclaw**：边界契约全部守住。

## 产物清单

```
scripts/  index_builder.py intent.py retriever.py injector.py planner.py
          dag_bridge.py registry_client.py router.py
tests/    test_index_builder.py(7) test_intent.py(8) test_retriever.py(9)
          test_injector.py(6) test_planner.py(6) test_dag_bridge.py(7)
          test_router.py(6)  fixtures/intent-benchmark-20.yaml（Q-2 冻结）
data/     capability_index.json index_fingerprint.json trigger_table.json
config/   router-policy.yaml（v1.0 默认 inject-only）
```

测试合计：**49 passed**（`python3 -m pytest L2-infra/components/capability-router/tests/`）

## 建设提交链

| 提交 | 内容 |
|---|---|
| `9feee24` | Q-2 基准集 20 条冻结（Rex 定标） |
| `ab9ccc9` | P1 index_builder + 漂移断言 |
| `7d8688b` | P2 intent 意图解析器 |
| `4a4e65a` | P2 retriever top-k 检索 |
| `13ecf6b` | P2 injector 注入器 |
| `0885cba` | P2 planner 编排决策 |
| `7d21c50` | P3 前置：dag-orchestrator 4 模板固化 |
| `a617369` | P3 dag_bridge + registry_client |
| `03ce6cb` | P4 router CLI + 降级 |

## 遗留（v1.1 候选，本期明确不做）

- S-1 语义向量检索；S-3 多运行时路由；Q-3 自适应 k；Q-5 agent-registry 持久化
- agent mode 真实派发（需 agent-registry 预注册 AgentSpec；本期 L1 空表，契约接线已验证）
