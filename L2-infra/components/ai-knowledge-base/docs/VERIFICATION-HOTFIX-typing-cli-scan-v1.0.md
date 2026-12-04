# VERIFICATION — HOTFIX: ai-knowledge-base typing 导入 & CLI scan 序列化

- 日期：2026-12-04
- 组件：L2-infra/components/ai-knowledge-base
- 触发：FDE 个人知识库实例（instances/fde-exam，gitignore）建设过程中发现
- 范围：仅 2 个源文件 + 1 个新增回归测试；未改任何公共接口与行为语义

## 缺陷与根因

### 缺陷 1（系统级隐患）：`Dict` 未导入
- `ai_kb/retrieval/query_processor.py:5` 仅 `from typing import List, Tuple, Optional`，
  但第 28 行注解使用 `Dict[str, List[str]]`。
- `ai_kb/__init__.py` 链式 import 经 search→retrieval→query_processor，故**任何**
  `from ai_kb... import`（含 L3 contract-management、L4 bangcle-contract 的 ontology 桥
  `from ai_kb.db import AIKB` / `from ai_kb.ontology import ...`）都会执行到该行。
- Python < 3.14（无 PEP 649 注解延迟求值）→ `NameError: name 'Dict' is not defined`，整包不可导入。
- 当前生产全部跑 Python 3.14.7（系统默认、bdms:8000 实测、CLI），延迟注解**巧合掩盖**了该缺陷。
- 修复：import 补 `Dict`（1 行，纯类型、零运行时行为变化）。

### 缺陷 2（CLI 专属）：scan 回显不可序列化
- `cli/main.py ingest scan` 末尾用裸 `json.dumps(result)`，而 `scan_directory()` 返回
  `{"results": {path: IngestionResult(dataclass)}}`，dataclass 非原生 JSON 可序列化 →
  `TypeError: Object of type IngestionResult is not JSON serializable`。
- 异常发生在**全部文件写入完成之后**，数据无误但进程退出码=1，严重误导自动化判断。
- 仅 CLI 受影响：API `/ingest/scan` 经 FastAPI `jsonable_encoder`（实测可编码 dataclass）；
  MCP 不暴露 scan。
- 修复：回显前用 `dataclasses.asdict` 转换嵌套 `results`，并加 `ensure_ascii=False`（中文可读）。

## 复现与回归测试
新增 `tests/test_typing_and_cli_scan_regression.py`（3 用例）：
1. `typing.get_type_hints(QueryProcessor.__init__)` 强制解析注解 —— 3.14 下同样能抓住缺陷 1（修复前 NameError，修复后通过）。
2. 公共 import 链 `import ai_kb` / `from ai_kb.db import AIKB` 可用。
3. CliRunner 端到端跑 `ai-kb ingest scan`：退出码必须 0、输出可解析为合法 JSON、嵌套 results 为 dict。

## 验证证据（Python 3.14.7，组件 .venv）
- 新回归：3 passed。
- 组件全量：**190 passed**（含 tests/integration 真实 HTTP server e2e）。
- L3 `contract-management/tests/test_ontology_l2_integration.py`：5 passed。
- L4 `bangcle-contract` ontology preflight + bridge 集成：12 passed。
- 系统 py3.14 下合同 ontology import 链（AIKB / ActionRegistry / AssemblyGate /
  IdentityService / OntologyToolchain）正常。
- 端到端 CLI：临时实例 scan 退出码 0，输出合法 JSON，无序列化异常（测完即删临时实例）。

## 改动面
```
ai_kb/retrieval/query_processor.py | 2 +-   （补 Dict）
cli/main.py                        | 8 +++++++-
tests/test_typing_and_cli_scan_regression.py | 新增
```

## 非目标 / 边界
- 不改公共 API、DB schema、检索逻辑。
- FDE 个人题库仍只在 gitignore 的 instances/fde-exam，不随本修复入库。
- 修复同时兼容 Python <3.14（消除版本耦合），但组件嵌入运行时仍以 3.14 venv 为准。
