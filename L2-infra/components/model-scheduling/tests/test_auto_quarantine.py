#!/usr/bin/env python3
"""model-scheduling v1.5 自动隔离 & 网络韧性 & 人工保护期 — 单元测试（TDD）。

覆盖:
  1. classify_error() — 4xx/5xx/network 全分类
  2. structural-failure 连续阈值 → 隔离 / 未达阈值 → 不隔离
  3. 网络瞬断两阶段确认：前 2 次 DNS 失败 + 复测成功 → 清零不隔离
  4. 网络失败分级冷却：DNS=300s / 502=1800s / 连续失败升级 3600s
  5. 人工保护期：manual healthy 在保护期内失败 → 最多降 degraded，不 unreachable/exhausted
  6. never_isolate_last_provider：唯一可用 provider 不被剔空（degraded 排链尾）
  7. 冷却到期自动降级 unknown（TTL 自愈，继承现有逻辑）

不触网、不依赖真实 usage.json（用 monkeypatch 注入）。
"""
import json
import sys
import time
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _make_handler():
    """构造 ProxyHandler 实例（绕过 __init__ 的 aiohttp event loop 依赖）。"""
    import proxy
    h = proxy.ProxyHandler.__new__(proxy.ProxyHandler)
    h.request_count = 0
    h.error_count = 0
    h._fail_streak = {}
    h._last_rapid_retry = {}
    h.session = None  # type: ignore
    h.gate = None     # type: ignore
    return h


def _patch_watcher(usage=None, providers=None, config=None):
    """patch watcher.get 返回三组配置。"""
    import proxy
    usage = usage or {"providers": {}}
    providers = providers or {"providers": {}}
    config = config or {}

    def _get(name):
        if name == "usage.json":
            return usage
        if name == "providers.yaml":
            return providers
        if name == "routing.yaml":
            return {"task_routing": {"chat": {"fallback_chain": []}}}
        if name == "config.yaml":
            return config
        if name == "models.yaml":
            return {"models": []}
        return {}
    return patch.object(proxy.watcher, "get", side_effect=_get)


# ──────────────── 1. 错误分类 ────────────────

class TestClassifyError(unittest.TestCase):
    """classify_error(status_code, error_text) -> kind。"""

    def _call(self, code, text=""):
        import proxy
        return proxy.classify_error(code, text)

    def test_200_is_success(self):
        self.assertEqual(self._call(200), "success")

    def test_402_is_exhausted(self):
        self.assertEqual(self._call(402, "Payment required"), "exhausted")

    def test_429_quota_keyword_is_exhausted(self):
        self.assertEqual(
            self._call(429, "AccountQuotaExceeded monthly limit reached"),
            "exhausted",
        )

    def test_429_burst_is_ratelimit(self):
        self.assertEqual(
            self._call(429, "RequestBurstTooFast slow down"),
            "rate_limit",
        )

    def test_400_invalid_subscription_is_structural(self):
        self.assertEqual(
            self._call(400, "InvalidSubscription expired"),
            "structural_failure",
        )

    def test_400_normal_param_error_not_structural(self):
        """普通参数错误不归因 provider → unknown（不隔离）。"""
        self.assertEqual(
            self._call(400, "invalid parameter: temperature"),
            "unknown",
        )

    def test_401_is_structural(self):
        self.assertEqual(self._call(401, "unauthorized"), "structural_failure")

    def test_403_quota_keyword_is_structural(self):
        self.assertEqual(
            self._call(403, "quota exceeded access denied"),
            "structural_failure",
        )

    def test_403_forbidden_permission_is_structural(self):
        self.assertEqual(
            self._call(403, "forbidden insufficient permissions"),
            "structural_failure",
        )

    def test_404_model_not_found_is_structural(self):
        self.assertEqual(
            self._call(404, "model not found: abc-123"),
            "structural_failure",
        )

    def test_404_other_unknown(self):
        self.assertEqual(self._call(404, "page not found"), "unknown")

    def test_502_is_network_upstream(self):
        self.assertEqual(self._call(502, "Bad Gateway"), "network_upstream")

    def test_504_is_network_upstream(self):
        self.assertEqual(self._call(504, "Gateway Timeout"), "network_upstream")

    def test_500_is_upstream_error_not_isolated(self):
        """500 是服务端偶发错误，不隔离，只 fallback。"""
        self.assertEqual(self._call(500, "Internal Server Error"), "upstream_error")

    def test_network_dns_is_link(self):
        import proxy
        self.assertEqual(
            proxy.classify_network_error("ClientConnectorDNSError"),
            "network_link",
        )

    def test_network_connection_refused_is_link(self):
        import proxy
        self.assertEqual(
            proxy.classify_network_error("ClientConnectorError: Connection refused"),
            "network_link",
        )

    def test_network_timeout_is_upstream(self):
        import proxy
        self.assertEqual(
            proxy.classify_network_error("ServerTimeoutError"),
            "network_upstream",
        )


# ──────────────── 2. structural 连续阈值隔离 ────────────────

class TestStructuralQuarantine(unittest.TestCase):

    def test_structural_2_times_not_quarantined(self):
        import proxy
        h = _make_handler()
        with patch.object(proxy, "_write_provider_health") as mock_write:
            for _ in range(2):
                h._mark_structural_failure("coding-plan-2")
            mock_write.assert_not_called()

    def test_structural_3_times_quarantined(self):
        import proxy
        h = _make_handler()
        writes = []
        with patch.object(proxy, "_write_provider_health",
                          side_effect=lambda *a, **kw: (writes.append((a, kw)), True)[1]):
            for _ in range(3):
                h._mark_structural_failure("coding-plan-2")
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0][0][1], "exhausted")
        self.assertIn("structural", writes[0][0][2].lower())


# ──────────────── 3. 网络瞬断两阶段确认 + 分级冷却 ────────────────

class TestNetworkResilience(unittest.TestCase):

    def _providers(self):
        """至少两个 provider，避免触发 never_isolate_last_provider。"""
        return {
            "providers": {
                "coding-plan": {"enabled": True, "base_url": "https://x"},
                "longCat": {"enabled": True, "base_url": "https://y"},
            }
        }

    def test_dns_first_two_failures_not_isolate(self):
        """前 2 次 DNS 失败：不隔离。"""
        import proxy
        h = _make_handler()
        with _patch_watcher(providers=self._providers()), \
             patch.object(h, "_rapid_retry_probe", return_value=False), \
             patch.object(proxy, "_write_provider_health") as mock_write:
            h._handle_network_failure("coding-plan", "network_link")
            h._handle_network_failure("coding-plan", "network_link")
            mock_write.assert_not_called()

    def test_dns_rapid_retry_success_resets_streak(self):
        """复测成功 → 清零 streak，不隔离。"""
        import proxy
        h = _make_handler()
        with _patch_watcher(providers=self._providers()), \
             patch.object(h, "_rapid_retry_probe", return_value=True), \
             patch.object(proxy, "_write_provider_health") as mock_write:
            h._handle_network_failure("coding-plan", "network_link")
            h._handle_network_failure("coding-plan", "network_link")
            mock_write.assert_not_called()

    def test_dns_3rd_time_short_cooldown(self):
        """第 3 次确认失败 → 隔离，DNS 走短冷却 300s。"""
        import proxy
        h = _make_handler()
        writes = []
        with _patch_watcher(providers=self._providers()), \
             patch.object(h, "_rapid_retry_probe", return_value=False), \
             patch.object(proxy, "_write_provider_health",
                          side_effect=lambda *a, **kw: (writes.append((a, kw)), True)[1]):
            for _ in range(3):
                h._handle_network_failure("coding-plan", "network_link")
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0][0][1], "unreachable")
        self.assertEqual(writes[0][1]["cooldown"], 300)

    def test_502_upstream_long_cooldown(self):
        """502/504 服务端侧 → 长冷却 1800s。"""
        import proxy
        h = _make_handler()
        writes = []
        with _patch_watcher(providers=self._providers()), \
             patch.object(h, "_rapid_retry_probe", return_value=False), \
             patch.object(proxy, "_write_provider_health",
                          side_effect=lambda *a, **kw: (writes.append((a, kw)), True)[1]):
            for _ in range(3):
                h._handle_network_failure("coding-plan", "network_upstream")
        self.assertEqual(writes[0][1]["cooldown"], 1800)

    def test_escalation_level_1_upgrades_to_3600(self):
        """连续 2 个冷却周期仍失败 → 升级 3600s。"""
        import proxy
        h = _make_handler()
        usage = {
            "providers": {
                "coding-plan": {
                    "health": {
                        "status": "unreachable",
                        "escalation_level": 1,
                        "last_checked": _iso(datetime.now(timezone.utc) - timedelta(seconds=400)),
                        "cooldown": 300,
                    }
                },
                "longCat": {  # 确保不是最后一个 provider
                    "health": {"status": "healthy"}
                }
            }
        }
        with _patch_watcher(usage=usage, providers=self._providers()), \
             patch.object(h, "_rapid_retry_probe", return_value=False), \
             patch.object(proxy, "_write_provider_health",
                          side_effect=lambda *a, **kw: True) as mock_write:
            for _ in range(3):
                h._handle_network_failure("coding-plan", "network_link")
            kwargs = mock_write.call_args.kwargs
            self.assertGreaterEqual(kwargs.get("cooldown", 0), 3600)


# ──────────────── 4. 人工保护期 ────────────────

class TestManualOverrideProtection(unittest.TestCase):

    def _providers(self):
        return {
            "providers": {
                "coding-plan": {"enabled": True, "base_url": "https://x"},
                "longCat": {"enabled": True, "base_url": "https://y"},
            }
        }

    def _usage(self, status="healthy", manual=True, protection_minutes=20):
        now = datetime.now(timezone.utc)
        health = {
            "status": status,
            "last_checked": _iso(now - timedelta(minutes=5)),
        }
        if manual:
            health["manual"] = True
            health["manual_until"] = _iso(now + timedelta(minutes=protection_minutes))
        return {"providers": {"coding-plan": {"health": health}}}

    def test_within_protection_only_downgrades_to_degraded(self):
        """保护期内网络失败 → 最多 degraded，不 unreachable。"""
        import proxy
        h = _make_handler()
        providers = {"providers": {"coding-plan": {"enabled": True, "base_url": "https://x"}}}
        writes = []
        with _patch_watcher(usage=self._usage(manual=True, protection_minutes=20),
                            providers=self._providers()), \
             patch.object(h, "_rapid_retry_probe", return_value=False), \
             patch.object(proxy, "_write_provider_health",
                          side_effect=lambda *a, **kw: (writes.append((a, kw)), True)[1]):
            # 达到阈值（3 次），但因保护期只写 degraded
            for _ in range(3):
                h._handle_network_failure("coding-plan", "network_upstream")
        statuses = [a[1] for a, _ in writes]
        self.assertIn("degraded", statuses)
        self.assertNotIn("unreachable", statuses)

    def test_out_of_protection_normal_isolate(self):
        """保护期过期 → 正常隔离为 unreachable。"""
        import proxy
        h = _make_handler()
        providers = {"providers": {"coding-plan": {"enabled": True, "base_url": "https://x"}}}
        writes = []
        with _patch_watcher(usage=self._usage(manual=True, protection_minutes=-10),
                            providers=self._providers()), \
             patch.object(h, "_rapid_retry_probe", return_value=False), \
             patch.object(proxy, "_write_provider_health",
                          side_effect=lambda *a, **kw: (writes.append((a, kw)), True)[1]):
            for _ in range(3):
                h._handle_network_failure("coding-plan", "network_upstream")
        statuses = [a[1] for a, _ in writes]
        self.assertIn("unreachable", statuses)

    def test_no_manual_flag_normal_behavior(self):
        """无 manual → 正常隔离。"""
        import proxy
        h = _make_handler()
        providers = {"providers": {"coding-plan": {"enabled": True, "base_url": "https://x"}}}
        writes = []
        with _patch_watcher(usage=self._usage(manual=False), providers=self._providers()), \
             patch.object(h, "_rapid_retry_probe", return_value=False), \
             patch.object(proxy, "_write_provider_health",
                          side_effect=lambda *a, **kw: (writes.append((a, kw)), True)[1]):
            for _ in range(3):
                h._handle_network_failure("coding-plan", "network_upstream")
        statuses = [a[1] for a, _ in writes]
        self.assertIn("unreachable", statuses)


# ──────────────── 5. 最后 provider 不剔除 ────────────────
class TestNeverIsolateLastProvider(unittest.TestCase):

    def test_last_provider_becomes_degraded(self):
        import proxy
        h = _make_handler()
        with patch.object(h, "_is_last_available_provider", return_value=True), \
             patch.object(h, "_rapid_retry_probe", return_value=False), \
             patch.object(proxy, "_write_provider_health") as mock_write:
            for _ in range(3):
                h._handle_network_failure("coding-plan", "network_link")
            self.assertEqual(mock_write.call_args[0][1], "degraded")
            self.assertIn("最后可用", mock_write.call_args[0][2])

    def test_not_last_provider_normal_isolate(self):
        import proxy
        h = _make_handler()
        with patch.object(h, "_is_last_available_provider", return_value=False), \
             patch.object(h, "_rapid_retry_probe", return_value=False), \
             patch.object(proxy, "_write_provider_health") as mock_write:
            for _ in range(3):
                h._handle_network_failure("coding-plan", "network_link")
            self.assertEqual(mock_write.call_args[0][1], "unreachable")


# ──────────────── 6. _get_provider_health TTL 兼容 ────────────────

class TestGetProviderHealthV15(unittest.TestCase):

    def _call(self, health):
        import proxy
        fake_usage = {"providers": {"coding-plan": {"health": health}}}
        with patch.object(proxy.watcher, "get", return_value=fake_usage):
            return proxy._get_provider_health("coding-plan")

    def test_unreachable_short_cooldown_within_still_unreachable(self):
        recent = _iso(datetime.now(timezone.utc) - timedelta(seconds=100))
        self.assertEqual(
            self._call({"status": "unreachable", "last_checked": recent, "cooldown": 300}),
            "unreachable",
        )

    def test_unreachable_short_cooldown_expired_becomes_unknown(self):
        old = _iso(datetime.now(timezone.utc) - timedelta(seconds=400))
        self.assertEqual(
            self._call({"status": "unreachable", "last_checked": old, "cooldown": 300}),
            "unknown",
        )

    def test_unreachable_no_cooldown_fallback_default_ttl(self):
        """无 cooldown 字段 → 走默认 3600s TTL（兼容旧数据）。"""
        old = _iso(datetime.now(timezone.utc) - timedelta(seconds=4000))
        self.assertEqual(
            self._call({"status": "unreachable", "last_checked": old}),
            "unknown",
        )

    def test_manual_protected_healthy_stays_healthy(self):
        now = datetime.now(timezone.utc)
        self.assertEqual(
            self._call({
                "status": "healthy",
                "manual": True,
                "manual_until": _iso(now + timedelta(minutes=20)),
                "last_checked": _iso(now),
            }),
            "healthy",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
