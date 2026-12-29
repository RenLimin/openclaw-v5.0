"""
OpenClaw 向量嵌入适配器（LEV-19）

包装运行时原生 `openclaw.memory_search.get_embedding`，经 L1 EmbeddingInterface
暴露给 L2-L4。product-kb 的直依赖经此抽象下沉，保持可移植性。

通道优先级（调用方职责）：HTTP 端点 → OPENAI_EMBEDDING_BASE_URL → 本运行时通道 → FTS 降级。
"""

from __future__ import annotations

from typing import List

from L1_runtime.adapters.base.embedding import EmbeddingInterface


class OpenClawEmbedding(EmbeddingInterface):
    """OpenClaw 运行时向量嵌入实现。"""

    def __init__(self) -> None:
        self._fn = None
        self._dim_cache: int | None = None
        self._load_runtime_fn()

    def _load_runtime_fn(self) -> None:
        """延迟加载运行时 get_embedding（避免 import 期硬依赖）。"""
        try:
            from openclaw.memory_search import get_embedding

            self._fn = get_embedding
        except Exception:  # noqa: BLE001
            self._fn = None

    @property
    def available(self) -> bool:
        return self._fn is not None

    def embed(self, text: str) -> List[float]:
        if self._fn is None:
            raise RuntimeError("OpenClaw embedding 通道不可用（openclaw.memory_search 未加载）")
        vec = self._fn(text)
        if hasattr(vec, "tolist"):
            vec = vec.tolist()
        return [float(x) for x in vec]

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        out: List[List[float]] = []
        for t in texts:
            try:
                out.append(self.embed(t))
            except Exception:  # noqa: BLE001
                out.append([])  # 单条失败不中断整批
        return out

    def dim(self) -> int:
        if self._dim_cache is not None:
            return self._dim_cache
        if self._fn is None:
            raise RuntimeError("OpenClaw embedding 通道不可用，无法探测维度")
        # 运行时无 dim API → 实测占位文本向量长度
        vec = self.embed("dimension probe")
        self._dim_cache = len(vec)
        return self._dim_cache

    def health(self) -> bool:
        return self.available
