"""
EmbeddingInterface — 向量嵌入抽象接口

语义搜索 / 相似度计算的基础能力。与 MemoryInterface 平级，同属 L1
记忆与向量子系统（MemoryInterface 的语义搜索在实现上依赖向量能力）。

L2-L4 只依赖此接口获取 embedder，不直接调用具体运行时的 embedding API。

LEV-19：product-kb 的 `openclaw.memory_search.get_embedding` 直依赖经此抽象下沉。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List


class EmbeddingInterface(ABC):
    """向量嵌入抽象接口。

    所有运行时适配器的向量子系统必须实现本接口。
    接口设计为最小能力集：单条嵌入 + 批量嵌入 + 维度声明。
    """

    @abstractmethod
    def embed(self, text: str) -> List[float]:
        """单条文本 → 向量。

        Args:
            text: 输入文本。

        Returns:
            向量（float 列表）。无可用通道时抛 RuntimeError，由调用方降级。
        """
        ...

    @abstractmethod
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量文本 → 向量列表。

        Args:
            texts: 输入文本列表。

        Returns:
            与输入等长的向量列表；单条失败时该条为空列表（不中断整批）。
        """
        ...

    @abstractmethod
    def dim(self) -> int:
        """向量维度。

        Returns:
            向量维度（正整数）。用于调用方做维度校验/存储对齐。
        """
        ...

    def health(self) -> bool:
        """能力可用性探针（默认 True，子类可覆盖做真通道探测）。"""
        return True
