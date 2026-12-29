# LEV-19（含 LEV-18 合并）设计文档：product-kb 去运行时直依赖 + embedding 纳入 L1 抽象

> 2026-12-29 · Wave 3 · Rex 拍板「LEV-18 合并至 LEV-19，按顺序完成设计文档 + MVP 验证」
> 状态：**已完成（设计 + MVP 验证通过）**

## 1. 背景与问题

### 1.1 唯一真移植债

08 Part 2.1 判定：product-kb 是唯一直接 import 运行时的资产：

```
L4-proprietary/components/product-kb/product_kb/cli.py:210
    from openclaw.memory_search import get_embedding as _runtime_embed
L4-proprietary/components/product-kb/product_kb/cli.py:372
    from openclaw.memory_search import get_embedding
```

两处均为**兜底通道**：当无 `--embedder <http>` 且无 `OPENAI_EMBEDDING_BASE_URL` 时，回退到运行时 embedding。这是跨运行时移植的硬伤（ADR-012 L1 抽象 / dev-standards 三查 #4 可移植性）。

### 1.2 L1 现状：缺 EmbeddingInterface

`L1_runtime/adapters/base/memory.py` 的 `MemoryInterface` 只覆盖键值/列举/语义搜索（search/get/put/delete/list），**无向量 embedding 能力**。RuntimeAdapter 主入口也无 `get_embedding()`。

即：记忆抽象已下沉，**embedding 抽象缺位** → product-kb 无处可接，只能直连运行时。

## 2. 设计目标

1. L1 新增 `EmbeddingInterface`（向量能力抽象），补全记忆子系统语义（语义搜索依赖向量）。
2. `RuntimeAdapter` 增加 `get_embedding()`，OpenClaw 适配器实现包装 `openclaw.memory_search.get_embedding`。
3. product-kb 两处直依赖改为**经 L1 适配层获取 embedder**（保持兜底语义：优先 HTTP 端点 → 其次 L1 运行时 → 最后 FTS 降级）。
4. **LEV-18 合并**：LEV-12 已实测 6 个 bangcle-* 无跨技能重复取数（权威底座=project-summary），故 LEV-18 无代码可抽；合并后动作=**确认 project-summary `summary_lib.py` 为唯一取数底座**并在设计文档固化，不新增抽取代码。

## 3. 接口设计

### 3.1 EmbeddingInterface（新增 `L1_runtime/adapters/base/embedding.py`）

```python
class EmbeddingInterface(ABC):
    """向量嵌入抽象接口（语义搜索/相似度计算的基础能力）。"""

    @abstractmethod
    def embed(self, text: str) -> List[float]:
        """单条文本 → 向量。"""

    @abstractmethod
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量文本 → 向量列表。"""

    @abstractmethod
    def dim(self) -> int:
        """向量维度（用于校验/存储）。"""

    def health(self) -> bool:
        """能力可用性探针（默认 True，子类可覆盖）。"""
        return True
```

设计要点：
- `embed` 单条为主（product-kb 场景），`embed_batch` 供批量索引。
- `dim()` 供调用方做维度校验（product-kb 建库时 expected_dim）。
- 与 `MemoryInterface` 平级，同属 L1 记忆/向量子系统。

### 3.2 RuntimeAdapter 扩展

```python
# base/runtime.py 新增（非 abstract，默认 NotImplementedError → 渐进迁移）
def get_embedding(self) -> EmbeddingInterface:
    """获取向量嵌入子系统（默认不支持，子类按需覆盖）。"""
    raise NotImplementedError(f"{self.name} 未实现 embedding 能力")
```

**非 abstract 的理由**：避免破坏既有子类（当前仅 OpenClawRuntimeAdapter，但契约测试 `test_all_abstract_methods_implemented` 要求零抽象方法——保持该性质，embedding 用默认实现）。

### 3.3 OpenClawEmbedding（新增 `adapters/openclaw/openclaw/embedding.py`）

```python
class OpenClawEmbedding(EmbeddingInterface):
    """包装 openclaw.memory_search.get_embedding（运行时原生向量能力）。"""
    def embed(self, text): return list(self._fn(text))
    def embed_batch(self, texts): return [list(self._fn(t)) for t in texts]
    def dim(self):  # 运行时无 dim API → 实测首条向量长度
        ...
```

### 3.4 product-kb 改造（cli.py）

```python
# 改造前
from openclaw.memory_search import get_embedding as _runtime_embed
set_embedding(_runtime_embed)

# 改造后（经 L1 适配层）
from L1_runtime.adapters.registry import get_adapter
_runtime = get_adapter("openclaw")
_emb = _runtime.get_embedding()          # L1 抽象
set_embedding(_emb.embed)                # 统一签名
```

保持优先级链：`--embedder http` → `OPENAI_EMBEDDING_BASE_URL` → L1 运行时 → FTS 降级（exit 2 提示）。

## 4. LEV-18 合并说明

LEV-12 实测结论（无方案推翻）：
- 6 个 bangcle-* 中仅 `project-summary` 有取数底座（`summary_lib.py` + ONES 取数），其余 5 个 SKILL.md 明文「复用台账，不重造底座」。
- **无跨技能重复代码可抽** → LEV-18 抽取对象实为 project-summary 内部模块。

合并后动作：
1. 确认 `summary_lib.py` 为唯一取数底座（本设计文档 §1 引用 LEV-12 证据）。
2. 在 project-summary registry 条目 notes 标注「取数公共底座（LEV-18 合并确认）」。
3. 不新增抽取代码（避免为抽而抽，LEV-12 已证伪需求）。

## 5. MVP 验证方案

1. **契约测试**：`L1_runtime/tests/test_embedding_contract.py`——EmbeddingInterface 继承、OpenClawEmbedding 实例化、embed 返回 float 列表、dim 一致。
2. **回归测试**：既有 L1 测试（test_openclaw_adapter / test_registry / test_abc_contract）全绿。
3. **product-kb 真机**：用真实 product-kb 库跑一次 `embed` 命令（HTTP 端点或 L1 运行时通道），验证改造后语义不变。
4. **静态验证**：grep 确认 product-kb 无 `from openclaw` / `import openclaw` 残留。

## 6. 风险与回滚

| 风险 | 缓解 |
|---|---|
| RuntimeAdapter 加非抽象方法破坏契约测试 | 默认实现 raise，不改 abstractmethods 集合 |
| product-kb 改造后 embedding 通道行为变化 | 保持优先级链 + FTS 兜底；真机回归 |
| get_adapter("openclaw") 在未注册环境失败 | 捕获异常 → 走原 FTS 降级路径（改造前后语义等价） |

回滚：LEV-19 独立提交（设计/MVP/改造分离），任何一环可 `git revert` 单提交。

---
*LEV-19 · 设计完成，进入 MVP。LEV-18 合并（确认底座，无新增抽取）。*

## 7. MVP 验证结果（2026-12-29）

| 验证项 | 结果 |
|---|---|
| L1 契约测试（新增 test_embedding_contract.py） | ✅ 12 passed（含 2 通道不可用 skip） |
| L1 全量测试（含既有 4 文件） | ✅ 58 passed, 2 skipped |
| product-kb 全量测试 | ✅ 39 passed, 1 skipped |
| 静态验证：product-kb 无 `from openclaw`/`import openclaw` | ✅ 无残留 |
| 真机 build-index（L1 通道） | ✅ 命令走通；headless 环境通道不可用 → FTS 降级（与改造前 `openclaw.memory_search` ModuleNotFoundError 行为等价） |
| registry 校验 | ✅ 109/109（runtime_api 5→4） |

### 环境等价性说明

headless 环境无 `openclaw` 模块，改造前直依赖会 `ModuleNotFoundError` → FTS 降级；
改造后经 L1 适配层同样判定 `available=False` → FTS 降级。**语义等价，直依赖已消除**。
在具备运行时的环境（真实 Gateway），L1 通道将提供 embedding。

### 交付物

- `L1_runtime/adapters/base/embedding.py`（EmbeddingInterface）
- `L1_runtime/adapters/openclaw/openclaw/embedding.py`（OpenClawEmbedding）
- `base/runtime.py`（get_embedding 默认实现）+ `runtime_adapter.py`（覆盖 + capabilities）
- `L1_runtime/tests/test_embedding_contract.py`
- `product_kb/cli.py` 两处改造（sys.path 注入仓库根 + L1 适配层）
- registry：product-kb 改 path_cli + LEV-19 注记；project-summary 取数底座注记（LEV-18 合并）
