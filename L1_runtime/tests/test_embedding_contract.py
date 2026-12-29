"""
EmbeddingInterface 契约测试（LEV-19）

验证：
1. EmbeddingInterface 是 ABC 且导出正确。
2. RuntimeAdapter.get_embedding 默认抛 NotImplementedError（非抽象，不破坏零抽象方法契约）。
3. OpenClawEmbedding 实例化 + 接口实现 + 维度一致性（真机通道可用时）。
"""

import pytest

from L1_runtime.adapters.base import EmbeddingInterface, RuntimeAdapter
from L1_runtime.adapters.openclaw.openclaw.runtime_adapter import OpenClawRuntimeAdapter


class TestEmbeddingInterfaceContract:
    """EmbeddingInterface 契约。"""

    def test_is_abc(self):
        assert issubclass(EmbeddingInterface, object)
        assert getattr(EmbeddingInterface, "__abstractmethods__", None)

    def test_abstract_methods(self):
        names = set(EmbeddingInterface.__abstractmethods__)
        assert names == {"embed", "embed_batch", "dim"}

    def test_health_default_true(self):
        class _Stub(EmbeddingInterface):
            def embed(self, text):
                return [0.0]

            def embed_batch(self, texts):
                return [[0.0] for _ in texts]

            def dim(self):
                return 1

        assert _Stub().health() is True


class TestRuntimeAdapterEmbeddingDefault:
    """RuntimeAdapter 默认行为：get_embedding 不实现。"""

    def test_default_raises_not_implemented(self):
        # 构造最小具体子类（仅实现其余抽象方法）
        class _Minimal(RuntimeAdapter):
            name = "minimal"

            def health_check(self):
                raise NotImplementedError

            def get_config(self, key):
                raise NotImplementedError

            def set_config(self, key, value):
                raise NotImplementedError

            def execute_tool(self, name, params):
                raise NotImplementedError

            def get_memory(self, scope="default"):
                raise NotImplementedError

            def get_channel(self, name):
                raise NotImplementedError

            def get_sandbox(self):
                raise NotImplementedError

            def get_credentials(self):
                raise NotImplementedError

        m = _Minimal()
        with pytest.raises(NotImplementedError):
            m.get_embedding()

    def test_not_in_abstractmethods(self):
        assert "get_embedding" not in RuntimeAdapter.__abstractmethods__


class TestOpenClawEmbedding:
    """OpenClawEmbedding 实现。"""

    def test_instance_and_available_property(self):
        adapter = OpenClawRuntimeAdapter()
        emb = adapter.get_embedding()
        assert isinstance(emb, EmbeddingInterface)
        assert isinstance(emb.available, bool)

    def test_embed_shape_if_available(self):
        adapter = OpenClawRuntimeAdapter()
        emb = adapter.get_embedding()
        if not emb.available:
            pytest.skip("openclaw.memory_search 运行时通道不可用")
        vec = emb.embed("健康体检报告")
        assert isinstance(vec, list)
        assert len(vec) > 0
        assert all(isinstance(x, float) for x in vec)
        assert emb.dim() == len(vec)

    def test_embed_batch_partial_failure(self):
        adapter = OpenClawRuntimeAdapter()
        emb = adapter.get_embedding()
        if not emb.available:
            pytest.skip("openclaw.memory_search 运行时通道不可用")
        out = emb.embed_batch(["a", "b", "c"])
        assert len(out) == 3
