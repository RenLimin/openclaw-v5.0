# VERIFICATION — serve 启动导入修复（HOTFIX v1.0）

- 日期：2026-12-04
- 组件：L2-infra/components/ai-knowledge-base
- 触发：FDE 阶段 3「纳入 OpenClaw 知识库」做真实 HTTP E2E 时发现
- 关联：FDE 个人备考实例 `instances/fde-exam`（gitignored，不入共享库）

## 缺陷

`cli/main.py` 的 `serve` 回调写的是：

```python
from ai_kb.api.server import run_server
```

但 REST 服务实际位于**顶层包** `api/server.py`；`ai_kb/api.py` 是一个
**模块文件**，会遮蔽任何 `ai_kb.api` 子包。导入因此抛
`ModuleNotFoundError: No module named 'ai_kb.api.server'; 'ai_kb.api' is not a package`，
导致 `ai-kb serve` 经 CLI **完全无法启动**（导入是回调内惰性执行，--help 测不出来）。

## 修复

`cli/main.py`：

```python
from api.server import run_server  # REST server lives in top-level api/ package
```

## 验收标准与证据

### AC1 回调内惰性导入可解析
新增 `tests/test_serve_import_regression.py`（2 用例）：
- 用 CliRunner 真正调用 `serve` 命令、桩掉 `run_server`（避免起 uvicorn/占端口），
  断言回调内惰性导入成功且参数透传正确；
- 直接 `from api.server import run_server` 断言可调用。
结果：`2 passed`。

### AC2 真实 HTTP 服务可启动并服务 fde-exam 实例
用组件 `.venv`（llama_cpp 0.3.38 + embeddinggemma-300m Q8 在位），
以指向 fde DB 的 YAML（`database.path`，run_server 期望 YAML 而非实例 config.json）
启动：`serve --config <yaml> --host 127.0.0.1 --port 8011`。

- `GET /health` →
  `{"status":"healthy","version":"1.0.0","instances_loaded":1,"instances":["fde-exam"]}`
- fde-exam 实例：3 文档 / 86 chunks / 全部 3072 维向量非空。

### AC3 真实 HTTP 混合检索 + 强制来源引用
`POST /api/v1/instances/fde-exam/query`，真实 HTTP（非 TestClient）：

| 问题 | confidence | 命中文档 |
|---|---|---|
| FDE 认证怎么报名？考试形式和费用 | medium | 面试30问 |
| RAG 检索增强生成的流程 | medium | 面试30问, 模拟题库 |
| 模型量化与推理加速原理 | high | 认证知识库, 模拟题库, 面试30问 |
| 怎么备考 FDE 认证 | medium | 面试30问, 认证知识库 |

三文档（doc 1/2/3）全部可经混合检索命中；每个 source 强制携带
`doc_id / file_name / chunk_index / snippet`，无来源即不构成答案。

### AC4 全量回归
`pytest tests/ -q` → **192 passed**（原 190 + 本次新增 2）。

### AC5 端口卫生
验证用临时服务（127.0.0.1:8011）验证后已停止，端口释放；未触碰并行会话
占用的 8000（bdms）。临时 YAML 位于 /tmp，不入库。

## 备注（环境口径）

查询/摄取必须使用组件 `.venv/bin/python`（含 llama_cpp）；系统 `python3`
无 llama_cpp 时 `embed_text` 返回 None，检索降级为纯 FTS，语义近、字面不匹配
的文档会漏检（曾导致认证知识库 doc2 假性 0 命中）。长期 agent 入口应走
`.venv` 启动的 HTTP 服务，而非依赖 cwd 的 `-m cli.main`（该模块入口需在组件
根目录运行）。
