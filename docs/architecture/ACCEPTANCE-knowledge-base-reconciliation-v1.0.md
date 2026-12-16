# ACCEPTANCE — 知识库体系架构对账与边界收敛（kb-reconciliation v1.0）

- 日期：2026-12-16
- 验收人：Jerry 🦞（owner 已确认 P1–P5 并授权 B3 删除）
- 依据：[DESIGN-OUTLINE-knowledge-base-reconciliation-v1.0.md](./DESIGN-OUTLINE-knowledge-base-reconciliation-v1.0.md) §5
- ADR：[ADR-202612-039-knowledge-system-reconciliation.md](./adr/ADR-202612-039-knowledge-system-reconciliation.md)

## 验收结论：5/5 通过

| # | 标准 | 结果 | 证据 |
|---|---|---|---|
| 1 | ADR accepted 且被 03 号文档/资产清单引用 | ✅ | ADR-202612-039；`03-knowledge-base-architecture.md`、`01-asset-inventory.md` 均含指针 |
| 2 | validate 分治全绿；stats 不混算业务库 layer/stage；saas 46 篇 category 回归受控枚举 | ✅ | `kb_index.py --validate` → 全部通过；grep `^category: .*/` 业务库零命中；双模型 stats |
| 3 | md5 交集为 0；fix-smoke 消失且备份留存；registry 4 资产 type 齐备 | ✅ | instances/ 仅剩 ai-fde；探针「无语料双写」；4 资产 type=tool/service；备份 58MB+SHA256 |
| 4 | 探针在 coverage 中真实跑过并报出人为构造重复样本 | ✅ | test_corpus_overlap.py 6 用例（构造 3 篇双写精确检出、active 阻断/retiring 不阻断、fail-closed、--json rc）；retiring 期实测 776 篇交集被报告 |
| 5 | 297 篇 Markdown 正文零删除 | ✅ | 957e668→HEAD 全量 diff：46 处 `-` 行全部是 saas 非法 category frontmatter 值，正文零删除（80 insertions 为 runtime_skill/reference_only 声明） |

## 提交链（B1→B4）

| 阶段 | 提交 | 内容 |
|---|---|---|
| B1 | 957e668 | ADR-202612-039（accepted，知识体系分层与引擎边界） |
| B2 | 9fff12b | kb_index 三维/业务双模型分治；saas 46 篇 category 修正；README/stats |
| B3 | f8390cb | 4 个知识资产补 type 字段 |
| B4 | d671813 | corpus_overlap 探针 + coverage 接入；21 角色 runtime_skill 映射（4/17） |
| B3 | f01b697 | bangcle-products 实例/agent/专用脚本退役；探针交集归零 |

## 测试

- ai-knowledge-base 引擎：**228 passed**（退役后回归）
- knowledge-base 校验器：**70 passed**（含角色映射 4 用例）
- 语料重叠探针：**6 passed**
- coverage（PDL 在途移走后）：rc=0，「无覆盖缺口、无语料双写」

## 退役与回滚

- 删除磁盘数据：`instances/bangcle-products/`（185MB/870 篇）、`instances/fix-smoke/`、`agents/instances/`
- git 删除：`agents/bangcle-product-expert/`、`sync_products_from_pkb.py`、`fallback_catalog_relations.py` 及测试
- 备份：`~/.openclaw/backups/kb-reconciliation-b3-20261216/aikb-instances-bangcle-products-fix-smoke.tar.gz`
  SHA256 `77e7ef2a70b113fe0d7f7baa63e59991f4dbeeda270d7f8bb77fc24ebdc40ff2`
- 回滚：解包备份到 ai-knowledge-base/ + `git revert f01b697`；产品问答改由 product-manager-expert 路由

## 已知不影响项

- 常驻服务 `ai.openclaw.personal-kb`（PID 实测）只加载 `instances/ai-fde/data/ai-fde.db`，退役零影响
- catalog_normalizer.py 默认 catalog 缺失时优雅降级（loaded=False），引擎通用能力保留
- 其他会话 bdms WIP 在全程隔离提交中原样保留，未卷入
