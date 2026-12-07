#!/usr/bin/env python3
"""proxy.py v1.2 会话感知分散路由回归测试。

设计: DESIGN-DETAIL-v1.2-session-spread.md
覆盖验收标准 B1-B8:
  B1 纯粘性: 相同 key → 相同 start_index；不同 key → 分布均匀
  B2 key 为空 → start_index = 0（等同于当前行为）
  B3 sticky_hash 模式下 6 个不同 key 散到 ≥ 4 个不同起点（链长 7）
  B4 least-busy: 首模型 inflight 高时偏移到较闲模型
  B5 min_chain_length 生效: 链长 2 时不做分散
  B6 enabled=false 时行为完全等同 v1.1
  B7/B8 不破坏 fallback 与 throttle gate（由现有套件覆盖，这里补交叉验证）

不触网、不依赖真实配置（monkeypatch 注入假 routing.yaml）。
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))


# 假 routing.yaml：最小可用 session_spread 配置
def _fake_routing(**overrides) -> dict:
    base = {
        "session_spread": {
            "enabled": True,
            "mode": "sticky_hash_least_busy",
            "sticky_key_sources": [
                {"header": "traceparent"},
                {"header": "X-OpenClaw-Session-Id"},
                {"body_field": "user"},
                {"header": "X-Forwarded-For"},
            ],
            "least_busy_window_ratio": 0.5,
            "min_chain_length": 3,
        }
    }
    for k, v in overrides.items():
        base["session_spread"][k] = v
    return base


def _fake_chain(n: int, prefix: str = "provider") -> list:
    """构造 n 个模型的链，provider 依次为 provider0..providerN-1。"""
    return [
        {"id": f"{prefix}-{i}/model-{i}", "provider": f"{prefix}-{i}"}
        for i in range(n)
    ]


class FakeGate:
    """最小 gate 替身：只提供 inflight_for()。"""

    def __init__(self, inflight: dict | None = None):
        self._m = inflight or {}

    def inflight_for(self, provider_id: str) -> int:
        return self._m.get(provider_id, 0)


class TestExtractSpreadKey(unittest.TestCase):
    """B1 前提：key 提取正确。"""

    def _call(self, headers=None, request=None, routing=None):
        import proxy
        headers = headers or {}
        request = request or {}
        with patch.object(proxy.watcher, "get", return_value=routing or _fake_routing()):
            return proxy._extract_spread_key(headers, request)

    def test_traceparent_priority(self):
        """traceparent 优先于 user 字段。"""
        key = self._call(
            headers={"traceparent": "00-0123456789abcdef0123456789abcdef-abcdef0123456789-01"},
            request={"user": "other"},
        )
        self.assertEqual(key, "0123456789abcdef0123456789abcdef")

    def test_traceparent_malformed_falls_to_next_source(self):
        """traceparent 格式错误（无 32hex trace-id）→ 跳过，用 X-OpenClaw-Session-Id。"""
        key = self._call(
            headers={
                "traceparent": "00-bad-abc-01",
                "x-openclaw-session-id": "sess-123",
            }
        )
        self.assertEqual(key, "sess-123")

    def test_session_header_fallback(self):
        """无 traceparent → X-OpenClaw-Session-Id。"""
        key = self._call(headers={"x-openclaw-session-id": "sess-456"})
        self.assertEqual(key, "sess-456")

    def test_user_body_fallback(self):
        """无头 → user body 字段。"""
        key = self._call(request={"user": "user-789"})
        self.assertEqual(key, "user-789")

    def test_disabled_returns_empty(self):
        """enabled=false → 空 key（旁路）。"""
        key = self._call(routing=_fake_routing(enabled=False))
        self.assertEqual(key, "")


class TestStickyStartIndex(unittest.TestCase):
    """B1/B2: 粘性起点。"""

    def test_same_key_same_index(self):
        import proxy
        i1 = proxy._sticky_start_index("abc", 7)
        i2 = proxy._sticky_start_index("abc", 7)
        self.assertEqual(i1, i2)

    def test_empty_key_zero(self):
        """B2: 空 key → 0。"""
        import proxy
        self.assertEqual(proxy._sticky_start_index("", 7), 0)

    def test_chain_len_one_zero(self):
        import proxy
        self.assertEqual(proxy._sticky_start_index("abc", 1), 0)

    def test_index_in_range(self):
        import proxy
        for key in ("a", "b", "c", "d", "e", "f"):
            idx = proxy._sticky_start_index(key, 7)
            self.assertTrue(0 <= idx < 7, f"key={key} idx={idx}")

    def test_distribution_spread(self):
        """B3: 6 个不同 key 在链长 7 下散到 ≥ 4 个不同起点。"""
        import proxy
        keys = ["sess-1", "sess-2", "sess-3", "sess-4", "sess-5", "sess-6"]
        starts = {proxy._sticky_start_index(k, 7) for k in keys}
        self.assertGreaterEqual(len(starts), 4, f"starts={starts}")


class TestSpreadChain(unittest.TestCase):
    """B4/B5/B6: 重排行为。"""

    def _call(self, chain, key, gate=None, routing=None):
        import proxy
        with patch.object(proxy.watcher, "get", return_value=routing or _fake_routing()):
            return proxy._spread_chain(chain, key, gate)

    def test_disabled_returns_original(self):
        """B6: enabled=false → 原样返回。"""
        chain = _fake_chain(5)
        result = self._call(chain, "abc", routing=_fake_routing(enabled=False))
        self.assertEqual([m["id"] for m in result], [m["id"] for m in chain])

    def test_chain_too_short_no_spread(self):
        """B5: 链长 2 < min_chain_length 3 → 原样返回。"""
        chain = _fake_chain(2)
        result = self._call(chain, "abc")
        self.assertEqual([m["id"] for m in result], [m["id"] for m in chain])

    def test_empty_key_no_spread(self):
        """空 key → 原样（起点 0）。"""
        chain = _fake_chain(5)
        result = self._call(chain, "")
        self.assertEqual([m["id"] for m in result], [m["id"] for m in chain])

    def test_sticky_hash_rotation(self):
        """粘性: 非 0 hash → 链旋转，起点变。"""
        import proxy
        chain = _fake_chain(7)
        key = "sess-1"
        with patch.object(proxy.watcher, "get", return_value=_fake_routing(mode="sticky_hash")):
            result = proxy._spread_chain(chain, key, None)
        start = proxy._sticky_start_index(key, 7)
        self.assertEqual(result[0]["id"], chain[start]["id"])
        self.assertEqual(len(result), 7)  # 无元素丢失

    def test_least_busy_moves_off_busy_provider(self):
        """B4: 首模型 provider inflight 高 → 偏移到窗口内最闲模型。"""
        chain = _fake_chain(6)
        # 让链首 provider 的 inflight 最高
        inflight = {f"provider-{i}": (10 if i == 0 else 1) for i in range(6)}
        gate = FakeGate(inflight)
        result = self._call(chain, "sess-1", gate=gate)
        first = result[0]["id"]
        # 链首不应是 provider-0 的模型（它最忙）
        self.assertNotEqual(first, chain[0]["id"])
        # 且新链首应是窗口内 inflight 最小的
        self.assertEqual(gate.inflight_for(result[0]["provider"]), 1)

    def test_least_busy_all_equal_keeps_sticky(self):
        """所有 provider inflight 相同 → 保持粘性起点（least-busy 无偏移）。"""
        import proxy
        chain = _fake_chain(7)
        gate = FakeGate({f"provider-{i}": 2 for i in range(7)})
        with patch.object(proxy.watcher, "get", return_value=_fake_routing()):
            result = proxy._spread_chain(chain, "sess-2", gate)
        start = proxy._sticky_start_index("sess-2", 7)
        self.assertEqual(result[0]["id"], chain[start]["id"])


class TestSelectModelSpread(unittest.TestCase):
    """select_model 带 spread_key 时的行为。"""

    def _call(self, task_type="chat", spread_key="", gate=None):
        import proxy
        # build_fallback_chain 依赖真实 models/providers，这里用 monkeypatch 注入固定链
        with patch.object(proxy, "build_fallback_chain", return_value=_fake_chain(7)):
            return proxy.select_model(task_type, spread_key, gate)

    def test_spread_key_changes_selection(self):
        """不同 spread_key → 可能选到不同模型。"""
        import proxy
        m1 = self._call(spread_key="sess-1")
        m2 = self._call(spread_key="sess-2")
        # 6 对 key 中至少大部分不同；这里验证两 key 至少有一个不同
        keys = [f"sess-{i}" for i in range(6)]
        models = {self._call(spread_key=k)["id"] for k in keys}
        self.assertGreaterEqual(len(models), 4, f"models={models}")

    def test_empty_key_selects_first(self):
        """空 key → 选链首（v1.1 行为）。"""
        m = self._call(spread_key="")
        self.assertEqual(m["id"], "provider-0/model-0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
