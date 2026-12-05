# DESIGN — ingest 更新语义修复（HOTFIX v1.0）

- 日期：2026-12-05
- 组件：L2-infra/components/ai-knowledge-base
- 触发：FDE 阶段 3 更新 `FDE面试题30问.md`（修复 6 处失效兄弟专题链接）时发现

## 缺陷

`IngestionPipeline.ingest_single_file(..., overwrite_existing=True)` 的
"覆盖"语义不完整：

- md5 相同 → 跳过（正确）；
- md5 **不同**（文件内容已更新）→ `existing_doc` 被找到，仅复用其
  `entity_id`，然后 **INSERT 一条新 doc_asset** + 全部新 chunks；
  旧 doc_asset 与旧 chunks **永久残留**。

后果：同一文档每次更新都产生重复 doc + 重复 chunk，检索结果被旧版本
污染（FTS 命中旧文本、向量命中旧内容），`doc_asset` 表无限膨胀。
这是"更新文档"的标准场景，当前行为是缺陷。

## 方案与取舍

### 方案 A（采纳）：更新语义 = 复用 doc 行 + 重建 chunks
md5 变化且同一文件已有 doc_asset 时：
1. 复用该 `doc_asset.id`（不再 INSERT 新行）；
2. `UPDATE doc_asset SET md5=?, updated_at=now`（original_path 同源不变）；
3. `delete_doc_chunks(doc_id)`（已正确清理 chunk_fts + doc_chunk）；
4. 重新 parse / mask / chunk / embed，写入同一 doc_id。

- 优点：无残留、无重复、单文档单行、检索干净；`delete_doc_chunks`
  本就为 re-chunking 设计，路径已存在。
- 取舍：不保留"旧版本并存"（与 L2 资产库"新版本并存"红线不同——
  那是跨提交的审计链；这里是**内容已变**的同一文档，旧 chunks 是
  过期数据而非审计记录，`kb_audit_log` 已承担审计）。
- 判别依据：按 `original_path`（同一来源文件），而非仅 md5——
  md5 变 = 内容更新；path 不同 = 新文档。

### 方案 B（否决）：手动清库 / 先删后插
绕过组件、无原子性、易漏 FTS，不可审计。

## AC

- AC1：同一文件（original_path 相同）内容更新后再次 ingest →
  仍为**单条** doc_asset，md5 更新为最新；
- AC2：旧 chunks 全部清除（doc_chunk + chunk_fts 均无旧文本残留），
  chunks 数 = 新版本实际分块数；
- AC3：`kb_audit_log` 有记录（若该功能启用）；
- AC4：md5 相同重复 ingest → 跳过（行为不变，`chunks_created=0`）；
- AC5：不同路径新文件 → 新建 doc_asset（行为不变）；
- AC6：组件全量回归通过。

## 涉及文件

- `ai_kb/ingestion.py`：`ingest_single_file` 更新语义
- `ai_kb/db.py`：新增 `update_doc_asset_md5(doc_id, md5)`（或复用现有）
- `tests/test_ingest_update_semantics.py`：新增
- `docs/VERIFICATION-HOTFIX-ingest-update-semantics-v1.0.md`：新增
