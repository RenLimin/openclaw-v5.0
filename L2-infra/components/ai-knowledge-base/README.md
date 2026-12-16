# AI Knowledge Base (ai-knowledge-base)

> L2 Infrastructure Component · 企业级 AI 知识库 — 跨 Agent 可复制、多格式接入、混合检索、强制来源引用

## 特性

- **多格式文档接入**：MD / TXT / HTML / CSV / JSON / Word / Excel / PPT / PDF / 图片 OCR
- **智能切片**：章节切片 + 固定大小切片 + 重叠上下文
- **质量检测**：内容质量评分 + PII 检测脱敏（手机号/身份证/邮箱/银行卡/API Key）
- **四类存储**：关系表 + SQLite FTS5 全文索引 + 向量索引 + 知识图谱（GraphRAG）
- **混合检索**：实体精确匹配 + FTS 关键词 + 向量相似度，多路召回 + 融合排序
- **强制来源引用**：每个回答必须附原始文档来源（文件名+类型+原文片段+置信度）
- **ABAC 权限**：文档级权限，检索时过滤（非应用层）
- **四种接入**：REST API / MCP Server / CLI / Python SDK
- **审计日志**：所有操作可追溯
- **模板实例化**：基于模板一键创建新知识库

## 快速开始

```bash
# 1. 创建实例（脚本自动初始化数据库 + 目录 + 配置）
bash scripts/init_kb.sh my-kb

# 2. 启动 REST API 服务
python3 -m api.server --host 0.0.0.0 --port 8000
# 或
python3 ai-kb serve --host 0.0.0.0 --port 8000

# 3. 上传文档
curl -X POST http://127.0.0.1:8000/api/v1/instances/my-kb/ingest/upload \
  -F "file=@docs/product.md"

# 4. 查询（带来源引用）
curl -X POST http://127.0.0.1:8000/api/v1/instances/my-kb/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"APP加固有什么功能","top_k":5,"format":"markdown"}'
```

## CLI

```bash
ai-kb instance create <code> --name "名称"        # 创建实例
ai-kb ingest upload <code> <file>                # 上传文档
ai-kb ingest scan <code> <dir>                   # 扫描目录批量导入
ai-kb query <code> "问题" --top-k 5 --markdown   # 查询（带来源）
ai-kb entity list <code>                         # 实体列表
ai-kb feedback submit <code> --query "问题" --type useful  # 反馈
ai-kb health                                     # 健康检查
ai-kb serve --host 0.0.0.0 --port 8000           # 启动服务
```

## REST API 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 健康检查 |
| GET | `/api/v1/instances` | 实例列表 |
| POST | `/api/v1/instances` | 创建实例 |
| POST | `/api/v1/instances/{code}/query` | 查询（带来源引用） |
| POST | `/api/v1/instances/{code}/ingest/upload` | 上传文档 |
| POST | `/api/v1/instances/{code}/ingest/scan` | 目录扫描导入 |
| GET | `/api/v1/instances/{code}/entities` | 实体列表 |
| POST | `/api/v1/instances/{code}/feedback` | 提交反馈 |
| GET | `/api/v1/instances/{code}/stats` | 实例统计 |
| GET | `/api/v1/mcp/tools` | MCP 工具描述符 |

## MCP 接入（其他 Agent 使用）

```python
from mcp.server import KBMCPHandler
handler = KBMCPHandler("./data/ai-kb.db", "my-kb")
tools = handler.list_tools()                      # 工具描述符
result = handler.call_tool("kb_query", {"question": "..."})
```

## 架构

```
接入层: parsers/ (MD/TXT/HTML/CSV/JSON/Word/Excel/PPT/PDF/OCR)
        ↓
处理层: chunker/ (章节+固定切片) → quality/ (质量+PII脱敏) → ingestion/ (流水线)
        ↓
存储层: db.py (SQLite) — entity / doc_asset / doc_chunk / kb_relation / FTS5
        embedding.py (向量) / graphrag.py (知识图谱)
        ↓
检索层: retrieval/ — entity_search + fts_search + vector_search → fusion
        ↓
服务层: api/ (REST) + mcp/ (MCP) + cli/ (CLI) + guardrails/ (风险防护)
```

## 运营本体（Operational Ontology）

> Palantir 范式在本组件的落地：Object（读模型）+ **Action（动词）** + 写治理。设计见 `docs/DESIGN-DETAIL-operational-ontology-v1.0.md`。

| 层 | 模块 | 能力 |
|---|---|---|
| **P1 身份层** | `ai_kb/ontology/identity.py` | 权威身份注册/别名/解析/归并（CWA 边界） |
| **P2 动力学层** | `ai_kb/ontology/actions.py` | ActionRegistry：动作/函数/写回步骤注册（装配期 gate 隔离） |
| **P3 Proposal Gate** | `ai_kb/ontology/proposal.py` · `decision.py` | LLM 只提议 → 符号层校验 → review/commit 才写回；决策即数据 |
| **P3 输出侧校验** | `ai_kb/guardrails/output_guard.py` | ABAC → JSON Schema → 前置条件 → 状态机 固定链 |
| **P4 连接器** | `ai_kb/ontology/connectors/` | WritebackConnector 抽象 + Saga 补偿 + 人工对账降级 |

**运行时接线**：REST `/ontology/proposals` 与 MCP `get_ontology_services` 均调用 `kb.init_ontology_tables()`（幂等，v8-v11 全表）。装配期注册 action/function 用 L3 `scripts/register_ontology_functions.py`（gate 开启），运行期 gate 关闭、结构注册一律拒绝。

```bash
# 装配期（一次性，注册 L3 handler + action types）
python3 ../contract-management/scripts/register_ontology_functions.py <db_path>

# 运行期（只读发现 + propose）
# REST: GET /ontology/action-types · POST /ontology/proposals
```

## 文档

- `docs/PRD-v1.0.md` — 产品需求
- `docs/DESIGN-OUTLINE-v1.0.md` — 总体设计
- `docs/DESIGN-DETAIL-*.md` — 详细设计（数据模型/接入层/检索层/服务层/风险防护/模板化/运营本体）
- `docs/OPERATIONS-v1.0.md` — 运维手册
- `docs/IMPLEMENTATION-PLAN-v1.0.md` — 实施计划
- `docs/VERIFICATION-P{1-4}-*.md` — 运营本体 P1-P4 验收

## 测试

```bash
python3 -m pytest tests/ -v
```

---

## 已退役：Bangcle 产品专家实例（2026-12-16）

`agents/bangcle-product-expert/` 与 `instances/bangcle-products/`（870 篇双写语料）已按
[ADR-202612-039](../../../docs/architecture/adr/ADR-202612-039-knowledge-system-reconciliation.md)
D1 方案 A 退役：产品知识的唯一权威在 L4 `product-kb`，产品问答统一走在役
`product-manager-expert` skill；本仓库回归「通用 RAG 引擎」定位，不持有专有语料副本。

- 退役范围：`agents/bangcle-product-expert/` 全部资产、`scripts/sync_products_from_pkb.py`、
  `scripts/fallback_catalog_relations.py` 及测试、实例数据目录 `instances/bangcle-products/`、
  `instances/fix-smoke/`
- 数据备份：`~/.openclaw/backups/kb-reconciliation-b3-20261216/`（SHA256 见同目录）
- 受跟踪文件可从 git 历史恢复
- 在役实例：`instances/ai-fde/`
