#!/usr/bin/env python3
"""v1.3 C8 真实 HTTP 端到端：cap=1 时并发 3 请求 → 主1/次1/再次1。

按 AGENTS.md：真实起 socket server + 真实 HTTP 客户端，不用 TestClient。
- 3 个 aiohttp 假上游（各自记录命中数，hold 住一小段时间制造真实并发）
- 真实 asyncio.start_server 跑 ProxyHandler
- 临时隔离配置（monkeypatch watcher.get / get_api_key），不碰生产 config
"""
import asyncio
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import aiohttp
from aiohttp import web

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))


class FakeUpstreams:
    def __init__(self):
        self.hits = {"a": 0, "b": 0, "c": 0}
        self._apps = {}
        self._runners = []
        self.ports = {}

    async def start(self):
        for name in ("a", "b", "c"):
            app = web.Application()
            app["name"] = name
            app.router.add_post("/v1/chat/completions", self._make_handler(name))
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, "127.0.0.1", 0)
            await site.start()
            port = runner.addresses[0][1]
            self._runners.append(runner)
            self.ports[name] = port

    def _make_handler(self, name):
        async def handler(request: web.Request):
            self.hits[name] += 1
            await asyncio.sleep(0.3)  # hold 住，制造真实并发窗口
            body = json.dumps({
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "model": name,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": name},
                             "finish_reason": "stop"}],
            }).encode()
            return web.Response(body=body, content_type="application/json")
        return handler

    async def stop(self):
        for r in self._runners:
            await r.cleanup()


class TestConcurrencyCapE2E(unittest.TestCase):
    def test_cap1_three_concurrent_spread_one_each(self):
        asyncio.run(self._run())

    async def _run(self):
        import proxy

        up = FakeUpstreams()
        await up.start()
        try:
            def model(mid, prov):
                return {
                    "id": mid, "model_id": mid.split("/")[1], "provider": prov,
                    "status": "active", "priority": 100,
                    "context_window": 262144, "input_types": ["text"],
                }

            providers_config = {"providers": {}}
            for name in ("a", "b", "c"):
                providers_config["providers"][f"prov-{name}"] = {
                    "enabled": True,
                    "base_url": f"http://127.0.0.1:{up.ports[name]}/v1",
                    "api_type": "openai-completions",
                    "rate_limit": {"requests_per_minute": 60,
                                   "tokens_per_minute": 100000,
                                   "max_concurrent": 1},
                }

            models_config = {"models": [
                model("prov-a/m1", "prov-a"),
                model("prov-b/m1", "prov-b"),
                model("prov-c/m1", "prov-c"),
            ]}

            routing_config = {
                # 关掉 v1.1 全局闸门（gate fail-open）和 v1.2 spread，隔离测 cap
                "throttle": {"enabled": False},
                "session_spread": {"enabled": False},
                "concurrency_cap": {
                    "enabled": True, "default_cap": 1,
                    "on_full": "spillover", "all_full_wait_seconds": 5,
                },
                "task_routing": {
                    "chat": {"fallback_chain": ["prov-a/m1", "prov-b/m1", "prov-c/m1"]},
                },
            }
            usage_config = {"providers": {}}

            configs = {
                "providers.yaml": providers_config,
                "models.yaml": models_config,
                "routing.yaml": routing_config,
                "usage.json": usage_config,
            }

            with patch.object(proxy.watcher, "get", side_effect=lambda k: configs.get(k, {})), \
                 patch.object(proxy, "get_api_key", return_value="test-key"):
                handler = proxy.ProxyHandler()
                server = await asyncio.start_server(
                    handler.handle_request, "127.0.0.1", 0)
                port = server.sockets[0].getsockname()[1]
                try:
                    payload = json.dumps({
                        "model": "model-scheduling/auto",
                        "messages": [{"role": "user", "content": "hi"}],
                        "stream": False,
                    })

                    async def one_call():
                        async with aiohttp.ClientSession() as s:
                            async with s.post(
                                f"http://127.0.0.1:{port}/v1/chat/completions",
                                data=payload,
                                headers={"Content-Type": "application/json"},
                                timeout=aiohttp.ClientTimeout(total=10),
                            ) as resp:
                                txt = await resp.text()
                                return resp.status, txt

                    results = await asyncio.gather(*[one_call() for _ in range(3)])
                finally:
                    server.close()
                    await server.wait_closed()
                    await handler.session.close()

            statuses = [r[0] for r in results]
            self.assertEqual(statuses, [200, 200, 200],
                             f"HTTP 状态: {statuses}, bodies: {[r[1][:200] for r in results]}")
            # 核心断言：cap=1 → 每个 provider 恰好 1 次（主1/次1/再次1，零超卖）
            self.assertEqual(up.hits, {"a": 1, "b": 1, "c": 1},
                             f"上游命中分布应为 1/1/1，实际 {up.hits}")
        finally:
            await up.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
