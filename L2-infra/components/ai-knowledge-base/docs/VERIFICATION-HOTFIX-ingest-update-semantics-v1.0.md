# VERIFICATION — ingest 更新语义修复（HOTFIX v1.0）

- 日期：2026-12-05
- 组件：L2-infra/components/ai-knowledge-base
- 设计：docs/DESIGN-HOTFIX-ingest-update-semantics-v1.0.md
- 触发：FDE 阶段 3 更新 FDE面试题30问.md（修复 6 处失效兄弟专题链接）时发现

## 修复内容

1. `ai_kb/db.py`：
   - 新增 `get_doc_by_original_path()`（按来源路径找既有 doc）；
   - 新增 `update_doc_asset_md5()`（同文档内容更新时刷新 md5 + updated_at）；
   - 新增 `get_doc_chunk_count()`（幂等判定）。
2. `ai_kb/ingestion.py` `ingest_single_file`：
   - 同一 original_path + 新 md5 → **复用 doc 行**，刷新 md5、清旧 chunks
     （chunk_fts + doc_chunk）、重建 chunks；entity 也按 path 复用，
     避免 UNIQUE(entity.code) 冲突；
   - 同一 md5 + chunks 已存在 → **幂等跳过**（chunks_created=0）；
   - 不同路径 → 新建 doc（行为不变）。

## 验收证据

### AC1 同路径更新 → 单条 doc_asset、md5 刷新
真实 fde-exam 库重新摄取更新后的 FDE面试题30问.md：
- `doc_id=3` **复用**（未新增行）；
- md5 `ca0ab0…` → `c6f881…`（新内容）；
- 全库 doc_asset 仍 **3 条**（无重复）。
证据：`SELECT id,file_name,md5 FROM doc_asset` + `COUNT(*) = 3`。

### AC2 旧 chunks 清除、新 chunks 重建
- doc3 chunks = 36（新版本分块），FTS 无旧文本残留；
- 检索命中 doc3 chunk 1，内容为新版（含 GitHub 绝对链接）。

### AC3 幂等
同一已更新文件重跑 ingest → `chunks_created=0`、`issues=["Duplicate file skipped (same MD5, chunks present)"]`。

### AC4 回归
`pytest tests/ -q` → **196 passed**（原 192 + 新增 4：
test_same_path_new_md5_reuses_doc_row_and_rebuilds_chunks /
test_same_md5_idempotent_skip /
test_reingest_after_update_is_idempotent /
test_different_path_creates_new_doc）。

## 附带交付：FDE面试题30问.md 链接修复

6 处失效相对链接（`../03-rag-system/` 等）→ 上游 GitHub 绝对 URL
（`github.com/guocong-bincai/ai-interview-guide/tree/main/docs/...`），
6 个目录实测 HTTP 200。权威源（个人库 Learning/FDE）与实例副本
同步修改，实例已按更新语义重新摄取。
