# kb_relation 派生关系回填 验证报告

| 项 | 值 |
|---|---|
| 文档 | VERIFICATION-kb-relation-backfill |
| 版本 | v1.0 |
| 模块编码 | PKB-001 product-kb |
| 设计依据 | DESIGN-DETAIL-kb-relation-backfill-v1.0 |
| 代码提交 | `cd00a2c`（product_kb/db.py +28） |
| 验证日期 | 2026-12-16 |
| 状态 | 已验证（真实库实跑 + 幂等复测 + 空库 init 复测） |
| 性质 | 追认式（代码先落地，本文档补审计链） |

> 运行环境：Python 3.14（/opt/homebrew）；真实库
> `L4-proprietary/components/product-kb/data/product_kb.db`（gitignored 运行时数据）。

---

## 1. 验收标准与结论

| # | 验收项 | 通过标准 | 实测 | 结论 |
|---|---|---|---|---|
| V1 | 回归测试 | `pytest tests/` 全绿 | 30 passed（6 warnings，均 swigvarlink Deprecation，无关） | ✅ |
| V2 | 边分布 | 5 类派生边齐全，总数 1869 | 1052+385+202+193+37=1869 | ✅ |
| V3 | 资产全覆盖 | doc_asset 100% 有边、无悬空 | 1052/1052 (100%)，未链 0，悬空 product 边 0 | ✅ |
| V4 | 幂等 | 连跑两次行数恒定 | 1869 → 1869 | ✅ |
| V5 | 可持续 | 空库 init_db 后表已建、回填已运行 | 表存在=True，回填后 0 行（空库正常） | ✅ |
| V6 | GraphRAG 可遍历 | 多跳链路可查 | 产品163文档=6；安全服务产品线产品=66 | ✅ |

---

## 2. 实测明细

### 2.1 边分布（V2）

| subject | relation_type | object | 行数 |
|---|---|---|---|
| doc_asset | belongs_to | product | 1052 |
| sku | belongs_to | product | 385 |
| product | belongs_to | product_line | 202 |
| product | categorized_in | product_category | 193 |
| product_category | belongs_to | product_line | 37 |
| product_category | parent_of | product_category | 0（类目当前单层，逻辑保留） |
| **合计** | | | **1869** |

### 2.2 资产覆盖与完整性（V3）

- doc_asset 总数 1052，已链 belongs_to→product 1052，**覆盖率 100.0%**。
- 未链 doc_asset：0。
- object_type='product' 的悬空边（指向不存在产品）：0。

### 2.3 幂等（V4）

连续两次 `backfill_relations()`：

```
第一次 1869 / 第二次 1869 => PASS
```

DELETE+全量 INSERT 策略不累积、不残留，符合纯派生数据语义。

### 2.4 可持续性（V5，关键）

对临时空库 `/tmp/p2verify.db` 执行 `init_db()`：

```
kb_relation 表存在=True / 回填运行后行数=0 (空库正常) => PASS
```

证明回填已挂在初始化路径（db.py:157），**重建/新建 DB 自动派生关系**，
不依赖一次性脚本，消除「哑资产」根因。

### 2.5 GraphRAG 多跳查询（V6）

- 产品 163（移动威胁感知平台安全运营服务）经 kb_relation 关联文档资产：**6** 份
  （白皮书/销售一指禅/PPT/功能清单等）。
- 「安全服务产品线」下产品数：**66**（product→line 边可遍历）。

---

## 3. 实现过程中发现并修复的两个坑

1. **同 cursor 迭代+插入互相干扰**：首版用
   `for (id, pid) in cur.execute("SELECT ..."):` 循环内 `cur.execute(INSERT)`，
   导致只写入 5 条（每类各 1）。修复：查询先 `fetchall()` 物化成列表，再统一 `executemany`。
2. 已记入 DESIGN §3 红线，防回归。

---

## 4. 验收结论

V1–V6 全部通过。kb_relation 从 0 行变为 1869 条可遍历边，doc_asset 100% 入网，
回填逻辑固化进 init_db、幂等可重建。GraphRAG 五层关系图（产品线—类目—产品—SKU—文档资产）在 product-kb 侧可用。

## 5. 后续扩展约束（非本次范围）

当前 kb_relation 仅有派生边、无其他写入方，故用全量 DELETE 重建。
若未来引入手工/抽取关系，需先以 `metadata.kind='derived'` 标记派生边，
回填只 DELETE kind='derived'，避免误删人工边（见 DESIGN §3）。
