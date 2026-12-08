#!/usr/bin/env python3
"""proxy.py v1.3 per-provider 并发上限 + 溢出 — 测试。

设计: DESIGN-DETAIL-v1.3-concurrency-cap.md
覆盖验收标准 C1-C9:
  C1 主 provider 在途>=cap → 链首移到次 provider
  C2 在途 < cap → 链顺序不变（主仍在前）
  C3 并发竞态: N 协程同入, 落同 provider 数 ≤ cap (硬计数保证)
  C4 全 provider 满 → bounded 等待; 超时 → TimeoutError（proxy 层转 429+Retry-After）
  C5 cap 热更新: 3→2 不杀在途, 新获取立即按新容量
  C6 enabled=false → 完全等同 v1.2 (行为旁路)
  C7 不破坏 fallback: cap + spread 组合在可用 provider 内分散
  C8 真实 HTTP 端到端: 见 test_concurrency_cap_e2e（可选，默认 mock）
  C9 资产入册 (由提交时 gen_asset_inventory 保证)
"""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _fake_providers_config(num: int = 3, cap: int = 3) -> dict:
    provs = {}
    for i in range(num):
        entry = {
            "enabled": True,
            "rate_limit": {
                "requests_per_minute": 60,
                "tokens_per_minute": 100000,
            },
        }
        if cap is not None:
            entry["rate_limit"]["max_concurrent"] = cap
        provs[f"prov-{i}"] = entry
    return {"providers": provs}


def _fake_chain(num_providers: int = 3, models_per_provider: int = 2) -> list:
    chain = []
    for p in range(num_providers):
        for m in range(models_per_provider):
            chain.append({
                "id": f"prov-{p}/model-{m}",
                "provider": f"prov-{p}",
                "priority": (num_providers - p) * 100 - m * 10,
            })
    chain.sort(key=lambda x: -x["priority"])
    return chain


def _fake_routing(**overrides) -> dict:
    base = {
        "concurrency_cap": {
            "enabled": True,
            "default_cap": 3,
            "on_full": "spillover",
            "all_full_wait_seconds": 20,
        },
        "session_spread": {
            "enabled": False,
            "mode": "sticky_hash_least_busy",
            "sticky_key_sources": [],
            "least_busy_window_ratio": 0.5,
            "min_chain_length": 3,
        },
    }
    for k, v in overrides.items():
        base["concurrency_cap"][k] = v
    return base


async def _occupy(gate, pid, pconf, n=1):
    """用 cap 机制占满 n 个槽，返回 slot 列表（调用方负责 release）。"""
    slots = []
    for _ in range(n):
        s = gate.try_acquire_provider(pid, pconf)
        assert s is not None, f"占用 {pid} 失败（ unexpectedly full）"
        slots.append(s)
    return slots


async def _release_all(slots):
    for s in slots:
        await s.release()


class TestApplyCapacityCap(unittest.TestCase):
    """C1/C2/C6: _apply_capacity_cap 链重排。"""

    def _call(self, chain, gate, pconf, routing=None):
        import proxy
        with patch.object(proxy.watcher, "get", return_value=routing or _fake_routing()):
            return proxy._apply_capacity_cap(chain, gate, pconf)

    def test_inflight_below_cap_keeps_order(self):
        """C2: 在途 < cap → 链顺序不变（主仍在前）。"""
        from throttle import GlobalGate
        pconf = _fake_providers_config(3, 3)
        gate = GlobalGate(_fake_routing(), pconf)
        result = self._call(_fake_chain(3), gate, pconf)
        self.assertEqual(result[0]["provider"], "prov-0")
        self.assertEqual(len(result), 6)

    def test_inflight_equals_cap_moves_to_tail(self):
        """C1: 主 provider 在途 == cap → 其所有模型整体移到链尾。"""
        from throttle import GlobalGate

        async def _t():
            pconf = _fake_providers_config(3, 1)
            gate = GlobalGate(_fake_routing(), pconf)
            slots = await _occupy(gate, "prov-0", pconf, 1)  # prov-0 满
            try:
                result = self._call(_fake_chain(3), gate, pconf)
                self.assertEqual(result[0]["provider"], "prov-1")
                tail_providers = {m["provider"] for m in result[-2:]}
                self.assertIn("prov-0", tail_providers)
                self.assertEqual(len(result), 6)
            finally:
                await _release_all(slots)
        asyncio.run(_t())

    def test_multiple_providers_full(self):
        """prov-0、prov-1 都满 → 都移尾，prov-2 在前。"""
        from throttle import GlobalGate

        async def _t():
            pconf = _fake_providers_config(3, 1)
            gate = GlobalGate(_fake_routing(), pconf)
            s0 = await _occupy(gate, "prov-0", pconf, 1)
            s1 = await _occupy(gate, "prov-1", pconf, 1)
            try:
                result = self._call(_fake_chain(3), gate, pconf)
                self.assertEqual(result[0]["provider"], "prov-2")
                self.assertEqual(len(result), 6)
            finally:
                await _release_all(s0 + s1)
        asyncio.run(_t())

    def test_disabled_no_change(self):
        """C6: enabled=false → 原样返回。"""
        from throttle import GlobalGate
        pconf = _fake_providers_config(3, 1)
        gate = GlobalGate(_fake_routing(enabled=False), pconf)
        chain = _fake_chain(3)
        result = self._call(chain, gate, pconf, routing=_fake_routing(enabled=False))
        self.assertEqual([m["id"] for m in result], [m["id"] for m in chain])

    def test_cap_missing_uses_default(self):
        """provider 没配 max_concurrent → default_cap=3；在途1不触发降级。"""
        from throttle import GlobalGate

        async def _t():
            pconf = _fake_providers_config(3, cap=None)  # 不写 max_concurrent
            gate = GlobalGate(_fake_routing(default_cap=3), pconf)
            slots = await _occupy(gate, "prov-0", pconf, 1)
            try:
                result = self._call(_fake_chain(3), gate, pconf)
                self.assertEqual(result[0]["provider"], "prov-0")
            finally:
                await _release_all(slots)
        asyncio.run(_t())


class TestConcurrencySemaphore(unittest.TestCase):
    """C3/C4/C5: cap 获取/竞态/等待/热更新。"""

    def test_try_acquire_hard_cap(self):
        """cap=2：第 3 个 try 返回 None；释放后可再获取。"""
        from throttle import GlobalGate

        async def _t():
            pconf = _fake_providers_config(1, cap=2)
            gate = GlobalGate(_fake_routing(), pconf)
            s1 = gate.try_acquire_provider("prov-0", pconf)
            s2 = gate.try_acquire_provider("prov-0", pconf)
            s3 = gate.try_acquire_provider("prov-0", pconf)
            self.assertIsNotNone(s1)
            self.assertIsNotNone(s2)
            self.assertIsNone(s3)
            await s2.release()
            s4 = gate.try_acquire_provider("prov-0", pconf)
            self.assertIsNotNone(s4)
            await s1.release()
            await s4.release()
        asyncio.run(_t())

    def test_concurrent_never_exceeds_cap(self):
        """C3: 10 协程争抢 cap=3 → 同一时刻在途恰 ≤ 3，最终全部完成。"""
        from throttle import GlobalGate

        async def worker(gate, pconf, state, lock):
            slot = None
            while slot is None:
                slot = gate.try_acquire_provider("prov-0", pconf)
                if slot is None:
                    await asyncio.sleep(0.002)  # 满则短暂让出（等价排队重试）
            try:
                async with lock:
                    state["inflight"] += 1
                    state["max"] = max(state["max"], state["inflight"])
                await asyncio.sleep(0.03)
                async with lock:
                    state["inflight"] -= 1
            finally:
                await slot.release()

        async def _run():
            pconf = _fake_providers_config(1, cap=3)
            gate = GlobalGate(_fake_routing(), pconf)
            state = {"inflight": 0, "max": 0}
            lock = asyncio.Lock()
            await asyncio.gather(*[worker(gate, pconf, state, lock) for _ in range(10)])
            self.assertLessEqual(state["max"], 3)
            self.assertEqual(state["inflight"], 0)
        asyncio.run(_run())

    def test_bounded_wait_timeout(self):
        """C4: 满员时 acquire_provider 带超时 → TimeoutError；释放后立即可得。"""
        from throttle import GlobalGate

        async def _t():
            pconf = _fake_providers_config(1, cap=1)
            gate = GlobalGate(_fake_routing(), pconf)
            slot = gate.try_acquire_provider("prov-0", pconf)
            self.assertIsNotNone(slot)
            with self.assertRaises(asyncio.TimeoutError):
                await gate.acquire_provider("prov-0", pconf, timeout=0.05)
            await slot.release()
            slot2 = await gate.acquire_provider("prov-0", pconf, timeout=0.05)
            self.assertIsNotNone(slot2)
            await slot2.release()
        asyncio.run(_t())

    def test_bounded_wait_wakes_on_release(self):
        """等待者在有人释放后被唤醒并拿到槽（不一定要等满超时）。"""
        from throttle import GlobalGate

        async def _t():
            pconf = _fake_providers_config(1, cap=1)
            gate = GlobalGate(_fake_routing(), pconf)
            held = gate.try_acquire_provider("prov-0", pconf)

            async def releaser():
                await asyncio.sleep(0.03)
                await held.release()

            rel_task = asyncio.create_task(releaser())
            got = await gate.acquire_provider("prov-0", pconf, timeout=1.0)
            self.assertIsNotNone(got)
            await got.release()
            await rel_task
        asyncio.run(_t())

    def test_cap_hot_decrease_no_preemption(self):
        """C5: cap 3→1：在途2不杀；held>=1 时新请求被拒；归零才放行。"""
        from throttle import GlobalGate

        async def _t():
            pconf3 = _fake_providers_config(1, cap=3)
            gate = GlobalGate(_fake_routing(), pconf3)
            s1 = gate.try_acquire_provider("prov-0", pconf3)
            s2 = gate.try_acquire_provider("prov-0", pconf3)
            self.assertIsNotNone(s1)
            self.assertIsNotNone(s2)
            pconf1 = _fake_providers_config(1, cap=1)
            gate.refresh_providers(pconf1)
            self.assertEqual(gate.provider_held("prov-0"), 2)  # 在途未被杀
            self.assertIsNone(gate.try_acquire_provider("prov-0", pconf1))
            await s1.release()
            self.assertEqual(gate.provider_held("prov-0"), 1)
            self.assertIsNone(gate.try_acquire_provider("prov-0", pconf1))
            await s2.release()
            self.assertEqual(gate.provider_held("prov-0"), 0)
            s5 = gate.try_acquire_provider("prov-0", pconf1)
            self.assertIsNotNone(s5)
            await s5.release()
        asyncio.run(_t())

    def test_disabled_always_acquires(self):
        """cap 功能关闭 → try_acquire 永远成功（fail-open，等同 v1.2）。"""
        from throttle import GlobalGate

        async def _t():
            pconf = _fake_providers_config(1, cap=1)
            gate = GlobalGate(_fake_routing(enabled=False), pconf)
            slots = [gate.try_acquire_provider("prov-0", pconf) for _ in range(5)]
            self.assertTrue(all(s is not None for s in slots))
            await _release_all(slots)
        asyncio.run(_t())


class TestSpreadAndCapInteraction(unittest.TestCase):
    """C7: cap 满 provider 移尾后，spread 在剩余可用段内分散。"""

    def test_spread_within_available_providers(self):
        from throttle import GlobalGate

        async def _t():
            pconf = _fake_providers_config(3, cap=1)
            gate = GlobalGate(_fake_routing(), pconf)
            slots = await _occupy(gate, "prov-0", pconf, 1)  # 主满
            try:
                chain = _fake_chain(3, 2)
                capped = self._apply(gate, chain, pconf)
                available = [m for m in capped if m["provider"] != "prov-0"]
                self.assertEqual(len(available), 4)
                with patch.object(
                    __import__("proxy").watcher, "get",
                    return_value={**_fake_routing(),
                                  "session_spread": {
                                      "enabled": True,
                                      "mode": "sticky_hash_least_busy",
                                      "sticky_key_sources": [],
                                      "least_busy_window_ratio": 0.5,
                                      "min_chain_length": 3}},
                ):
                    import proxy
                    spread = proxy._spread_chain(available, "some-key", gate)
                self.assertEqual(len(spread), 4)
                self.assertNotEqual(spread[0]["provider"], "prov-0")
            finally:
                await _release_all(slots)
        asyncio.run(_t())

    def _apply(self, gate, chain, pconf):
        import proxy
        with patch.object(proxy.watcher, "get", return_value=_fake_routing()):
            return proxy._apply_capacity_cap(chain, gate, pconf)


if __name__ == "__main__":
    unittest.main(verbosity=2)

class TestCapWaitWakeup(unittest.TestCase):
    """condvar 唤醒正确性：高竞争 + 错峰释放，不得丢唤醒/误超时。"""

    def test_many_waiters_all_served_no_lost_wakeup(self):
        from throttle import GlobalGate

        async def _t():
            pconf = _fake_providers_config(1, cap=2)
            gate = GlobalGate(_fake_routing(all_full_wait_seconds=5), pconf)
            N = 12
            done = {"n": 0}
            import asyncio as _a
            order = []

            async def client(i):
                slot = await gate.acquire_provider("prov-0", pconf, timeout=5)
                order.append(("in", i))
                done["n"] += 1
                await _a.sleep(0.02)
                await slot.release()
                order.append(("out", i))

            # 每 15ms 放一个客户端进来，制造持续排队
            tasks = []
            for i in range(N):
                tasks.append(_a.create_task(client(i)))
                await _a.sleep(0.015)
            await _a.gather(*tasks)
            self.assertEqual(done["n"], N, "所有等待者都必须被服务（无丢唤醒）")
            self.assertEqual(gate.provider_held("prov-0"), 0)
        asyncio.run(_t())
