# DESIGN-DETAIL · 业务本体 O6：知识库使用反馈回流（feedback intake → 优化需求）

- 版本：v1.0（2026-12-18，Rex 批准方案 A：仅在基于知识库作答时收集 + 落库归集现在建）
- 层级：L2 ai-knowledge-base（引擎能力），服务于 L4 业务实例
- 上游：O1–O5（对象/关系/动作本体）。本议题补上本体闭环缺失的最后一环——
  **使用反馈 → 优化需求**的持续信号回流。
- 方法基线：BUILD-RULES（设计→评审→建设→验证）。本文档为设计，批准后建设。

---

> **实施结果（2026-12-18，已建成；Rex 批准方案 A 后落地）**
> - **发现的额外裂缝（实测）**：CLI `feedback` 命令 dest 用非法标识符 `feedback-type`
>   （Click 解析即崩，命令从来无法运行）；`feedback_cluster.py` 模块级 import
>   不存在的 `EmbeddingProvider`（整个模块 import 期 ImportError，属死代码）。均已最小修复。
> - **migration v19**：kb_feedback 增 domain_id 列 + 索引；新库 DDL 直接带列，
>   旧库 ALTER additive、幂等；版本 18→19。
> - **写入/归集**：add_feedback 透传 domain_id（api 默认取当前域）；CLI submit
>   增 answer/comment/user/doc-id；新增纯 SQL `feedback_report.py`（无 numpy 依赖）+
>   CLI `feedback report` 输出优化需求清单（低分对象/incorrect 优先/备注流）。
> - **第一层行为约定已生效**：基于知识库作答时末尾附 👍/👎/❌+备注，用户回复即落库；
>   非知识库回答不附（方案 A）。
> - **真实 pilot**：先备份（`~/.openclaw/backups/o6-feedback-*`），真实产品库
>   v18→v19 迁移成功、零丢失、二次幂等；3 条样例 submit→report 聚合正确
>   （incorrect 优先、备注流完整），随后删除样例恢复 0 行干净状态。
> - 测试：新增 7 用例；ai-kb 全量 **312 passed** 零回归。
> - embedding 聚类/自动转候选为 O6.1（需真实反馈量驱动，不预先建设）。


## 一、背景与真相（实测，非推断）

目标：每次基于 AI 知识库作答后，默认收集"本次答案 👍/👎/❌ + 备注"，
沉淀为后续知识治理（补对象 / 补关系 / 修过时事实 / O5.1 真写回）的原始需求。

实测发现该能力**早已存在但建了一半、且有裂缝**：

| 零件 | 状态 |
|---|---|
| `kb_feedback` 表（db.py:148） | ✅ 存在：query/answer/type/comment/entity/doc/chunk/user/created_at |
| `AIKB.add_feedback()` / api 封装 | ✅ 字段齐全可写 |
| 按实体/文档差评统计、`list_low_score_knowledge()` | ✅ 存在 |
| `feedback_cluster.py` 聚类 | ❌ **schema 漂移**：SQL 查 `domain_id` 列，但表无此列，一跑即 `OperationalError` |
| CLI `feedback submit` | ⚠️ 只收 query+type，**收不进 answer/comment/user** |
| 实际数据 | 0 行（真实产品库实测），从未接进使用流 |
| 归集出口（反馈→优化需求清单） | ❌ 不存在 |

结论：不是新建，是**修裂缝 + 接通入口 + 加归集出口**。

## 二、范围

### 做
1. **migration v19（additive，幂等）**：`kb_feedback` 增 `domain_id INTEGER` 列 + 索引；
   修复 feedback_cluster 的 schema 漂移；不破坏既有列与外键。
2. **写入路径贯通**：`add_feedback(domain_id, ...)`；CLI `feedback submit`
   增 `--answer/--comment/--user/--entity-id/--doc-id`，保留旧参数兼容。
3. **归集出口**：新增轻量模块 `ai_kb/feedback_report.py`（**不依赖 embedding/numpy**），
   CLI `feedback report` 产出结构化"优化需求清单"（JSON）：
   - 低分对象（按 entity 聚合 not_useful/incorrect 计数，复用现成统计）；
   - incorrect 明细（事实性错误，最高优先级）；
   - negative 备注原始流（含 query/answer 摘要，供人工定题）。
4. **第一层行为约定**：基于知识库作答时，答复末尾默认附极简评价块
   （👍有用 / 👎没用 / ❌有错 + 可选备注）；用户回复即结构化落库。
   日常闲聊/非知识库回答不附（方案 A，精准不打扰）。

### 不做（留待真实反馈积累后）
- embedding 自动主题聚类（`get_knowledge_gaps` 现仍是 TODO；0 数据上空算法无价值）；
- 任何对外推送/webhook/IM 写入（外向副作用，需单独授权）；
- 自动改知识（反馈只生成需求，不自动修事实——治理仍走 O2/O5 人确认管线）。

## 三、数据模型变更（v19）

```sql
ALTER TABLE kb_feedback ADD COLUMN domain_id INTEGER;
CREATE INDEX IF NOT EXISTS idx_kb_feedback_domain
  ON kb_feedback (domain_id, feedback_type);
```
- 旧行 domain_id 为 NULL（可接受；0 行真实数据）。
- 新库 DDL 直接含 domain_id；旧库走 ALTER。版本登记 kb_migration=19。

## 四、验收标准

1. v19 迁移幂等：全新库直接带列；旧库 ALTER 增列；重复执行不报错、不重复登记。
2. submit 可写全字段（answer/comment/user/domain_id/关联 id），统计 SQL 正常。
3. `feedback report` 在有/无数据时均输出合法 JSON（无数据→空清单，不报错）。
4. feedback_cluster 的 `get_all_feedback(domain_id)` 不再因缺列崩溃（列补齐即修复，加 1 用例守护）。
5. 真实产品库迁移成功：反馈表数据零丢失（迁前迁后行数一致）、现有其他表不动。
6. ai-kb 全量测试零回归；新增 O6 用例覆盖迁移/写入/归集。

## 五、安全与边界

- 反馈仅本地库写入，无外发；不自动改任何业务事实。
- 关联 entity/doc 为可空软关联（反馈对象可能已退役/删除，不用强约束阻断）。
- 迁移 additive，不重建表、不动 id（区别于 v18 的表重建，风险低）。

## 六、后续（O6.1，需真实反馈量驱动）

embedding 聚类定题、把高频差评自动转成 obj/link **候选**（仍走人确认，不直写）、
跨实例反馈汇总。由积累的真实反馈排序，不预先建设。
