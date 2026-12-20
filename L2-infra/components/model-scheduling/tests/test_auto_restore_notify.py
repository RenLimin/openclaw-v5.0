#!/usr/bin/env python3
"""model-scheduling v1.6 自动再准入 & 状态翻转通知 — 单元测试（TDD）。

覆盖:
  1. notify.notify() — 发送/去重（24h TTL）/ disabled/dry_run/失败不抛异常
  2. notify.format_message() — 4 类事件格式
  3. check_quota_and_restore.discover_targets() — 动态目标语义：
       - enabled:false + auto_restore:true（缺省）→ 纳入再准入候选
       - enabled:false + auto_restore:false → 跳过
       - enabled:true + usage healthy → 跳过
       - enabled:true + usage exhausted → 纳入恢复候选
       - 探测模型取 routing 链上模型（非 models.yaml 全量），每 provider ≤2
  4. enable_provider() — 精准行级替换 providers.yaml enabled:false→true，
       注释保留；已 true 不改；块缺失报错

不触网（monkeypatch subprocess / 文件）。
"""
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import notify as notify_mod  # noqa: E402
import check_quota_and_restore as cqr  # noqa: E402


class TestNotify(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(__file__).resolve().parent.parent / "config"
        # 备份真实文件，测完恢复
        self._bak = {}
        for name in ("config.yaml", "quota_state.json"):
            p = self.tmp / name
            if p.exists():
                self._bak[name] = p.read_bytes()

    def tearDown(self):
        for name, data in self._bak.items():
            (self.tmp / name).write_bytes(data)
        # 额外清理 quota_state.json 的 notify_log 测试键
        try:
            p = self.tmp / "quota_state.json"
            d = json.loads(p.read_text())
            log = d.get("notify_log", {})
            for k in list(log):
                if k.startswith("dup") or k.startswith("f1") or k.startswith("k1"):
                    log.pop(k)
            if log:
                d["notify_log"] = log
            elif "notify_log" in d:
                d.pop("notify_log")
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2))
        except Exception:
            pass

    def test_format_message_events(self):
        for ev in (notify_mod.EVENT_EXHAUSTED, notify_mod.EVENT_RESTORED,
                   notify_mod.EVENT_REENABLED):
            msg = notify_mod.format_message(ev, "coding-plan", "细节")
            self.assertIn("coding-plan", msg)
            self.assertIn("细节", msg)
        # ALL_DOWN 是全局事件，不含 provider 名
        msg = notify_mod.format_message(notify_mod.EVENT_ALL_DOWN, "", "全链挂了")
        self.assertIn("全部 provider 不可用", msg)

    def test_notify_disabled(self):
        with patch.object(notify_mod, "_load_config",
                          return_value={"enabled": False, "channel": "wecom",
                                        "target": "1313", "dedup_ttl_seconds": 86400,
                                        "dry_run": False}):
            self.assertFalse(notify_mod.notify(notify_mod.EVENT_RESTORED, "x"))

    def test_notify_dry_run(self):
        with patch.object(notify_mod, "_load_config",
                          return_value={"enabled": True, "channel": "wecom",
                                        "target": "1313", "dedup_ttl_seconds": 86400,
                                        "dry_run": True}):
            with patch.object(notify_mod, "_mark_sent"):
                self.assertTrue(notify_mod.notify(notify_mod.EVENT_RESTORED, "x",
                                                  event_key="k1"))

    def test_notify_dedup(self):
        """同一 event_key 24h 内第二次不发送。"""
        cfg = {"enabled": True, "channel": "wecom", "target": "1313",
               "dedup_ttl_seconds": 86400, "dry_run": True}
        with patch.object(notify_mod, "_load_config", return_value=cfg), \
             patch.object(notify_mod, "_mark_sent", side_effect=lambda k: None):
            self.assertTrue(notify_mod.notify(notify_mod.EVENT_RESTORED, "x", event_key="dup"))
            # 第二次：_dedup_ok 依赖 log，这里直接单测去重函数
            notify_mod._save_notify_log({"dup": {"last_ts": notify_mod.datetime.now(
                notify_mod.timezone.utc).isoformat(timespec="seconds")}})
            self.assertFalse(notify_mod._dedup_ok("dup", 86400))

    def test_notify_send_failure_no_raise(self):
        cfg = {"enabled": True, "channel": "wecom", "target": "1313",
               "dedup_ttl_seconds": 86400, "dry_run": False}
        with patch.object(notify_mod, "_load_config", return_value=cfg), \
             patch("subprocess.run", side_effect=Exception("boom")):
            self.assertFalse(notify_mod.notify(notify_mod.EVENT_RESTORED, "x",
                                               event_key="f1", force=True))


class TestDiscoverTargets(unittest.TestCase):
    """用临时 providers/routing/usage 文件测 discover_targets。"""

    def setUp(self):
        self.cfgdir = Path(__file__).resolve().parent.parent / "config"
        self._bak = {n: (self.cfgdir / n).read_bytes()
                     for n in ("providers.yaml", "routing.yaml", "usage.json")
                     if (self.cfgdir / n).exists()}
        self.models = [
            {"id": "coding-plan/a", "provider": "coding-plan", "status": "exhausted"},
            {"id": "coding-plan-2/b", "provider": "coding-plan-2", "status": "active"},
            {"id": "deepseek/c", "provider": "deepseek", "status": "active"},
            {"id": "longCat/d", "provider": "longCat", "status": "active"},
        ]

    def tearDown(self):
        for n, d in self._bak.items():
            (self.cfgdir / n).write_bytes(d)

    def _write(self, providers, routing, usage):
        (self.cfgdir / "providers.yaml").write_text(json.dumps(providers))
        (self.cfgdir / "routing.yaml").write_text(json.dumps(routing))
        (self.cfgdir / "usage.json").write_text(json.dumps(usage))

    def test_disabled_auto_restore_default_true(self):
        self._write(
            {"providers": {"deepseek": {"enabled": False, "base_url": "x"}}},
            {"task_routing": {"chat": {"fallback_chain": ["deepseek/c"]}}},
            {"providers": {}},
        )
        ts = cqr.discover_targets(self.models)
        self.assertTrue(any(t["provider"] == "deepseek" and t["disabled"] for t in ts))

    def test_disabled_auto_restore_false_skipped(self):
        self._write(
            {"providers": {"deepseek": {"enabled": False, "auto_restore": False}}},
            {"task_routing": {"chat": {"fallback_chain": ["deepseek/c"]}}},
            {"providers": {}},
        )
        ts = cqr.discover_targets(self.models)
        self.assertFalse(any(t["provider"] == "deepseek" for t in ts))

    def test_enabled_healthy_skipped(self):
        self._write(
            {"providers": {"longCat": {"enabled": True}}},
            {"task_routing": {"chat": {"fallback_chain": ["longCat/d"]}}},
            {"providers": {"longCat": {"health": {"status": "healthy"}}}},
        )
        ts = cqr.discover_targets(self.models)
        self.assertFalse(any(t["provider"] == "longCat" for t in ts))

    def test_enabled_exhausted_included(self):
        self._write(
            {"providers": {"coding-plan": {"enabled": True}}},
            {"task_routing": {"chat": {"fallback_chain": ["coding-plan/a"]}}},
            {"providers": {"coding-plan": {"health": {"status": "exhausted"}}}},
        )
        ts = cqr.discover_targets(self.models)
        t = [x for x in ts if x["provider"] == "coding-plan"]
        self.assertEqual(len(t), 1)
        self.assertFalse(t[0]["disabled"])

    def test_chain_models_capped_at_2(self):
        chain = ["coding-plan/a"] * 5
        self._write(
            {"providers": {"coding-plan": {"enabled": True}}},
            {"task_routing": {"chat": {"fallback_chain": chain}}},
            {"providers": {"coding-plan": {"health": {"status": "exhausted"}}}},
        )
        ts = cqr.discover_targets(self.models)
        t = [x for x in ts if x["provider"] == "coding-plan"][0]
        self.assertLessEqual(len(t["models"]), 2)


class TestReenableIntegration(unittest.TestCase):
    """集成：disabled + auto_restore:true 的 provider 探活成功 → 自动拨回 enabled:true + 通知。"""

    def setUp(self):
        self.cfgdir = Path(__file__).resolve().parent.parent / "config"
        self._bak = {n: (self.cfgdir / n).read_bytes()
                     for n in ("providers.yaml", "routing.yaml", "usage.json", "quota_state.json", "config.yaml")
                     if (self.cfgdir / n).exists()}

    def tearDown(self):
        for n, d in self._bak.items():
            (self.cfgdir / n).write_bytes(d)
        # 清理 quota_state.json 的 notify_log 测试键
        try:
            p = self.cfgdir / "quota_state.json"
            d = json.loads(p.read_text())
            log = d.get("notify_log", {})
            for k in list(log):
                if k.startswith("test:"):
                    log.pop(k)
            if log:
                d["notify_log"] = log
            elif "notify_log" in d:
                d.pop("notify_log")
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2))
        except Exception:
            pass

    def test_reenable_full_chain(self):
        (self.cfgdir / "providers.yaml").write_text(
            "providers:\n"
            "  coding-plan-2:\n"
            "    enabled: false\n"
            "    auto_restore: true\n"
            "    base_url: x\n",
            encoding="utf-8")
        (self.cfgdir / "routing.yaml").write_text(
            json.dumps({"task_routing": {"chat": {"fallback_chain": ["coding-plan-2/doubao-seed-2-1-turbo"]}}}),
            encoding="utf-8")
        (self.cfgdir / "usage.json").write_text("{}", encoding="utf-8")
        (self.cfgdir / "quota_state.json").write_text("{}", encoding="utf-8")
        (self.cfgdir / "config.yaml").write_text(
            "notify:\n  enabled: true\n  channel: wecom\n  target: '1313'\n  dedup_ttl_seconds: 86400\n  dry_run: true\n",
            encoding="utf-8")

        models = [{"id": "coding-plan-2/doubao-seed-2-1-turbo",
                   "provider": "coding-plan-2", "status": "active"}]

        with patch.object(cqr, "check_model_quota", return_value=(True, "OK")), \
             patch.object(notify_mod, "notify", return_value=True) as m_notify:
            class A:
                dry_run = False
            cqr._run_checks(A())

        # providers.yaml 已拨回 true
        text = (self.cfgdir / "providers.yaml").read_text(encoding="utf-8")
        self.assertIn("enabled: true", text)
        # 通知被调用，事件为 reenabled
        m_notify.assert_called_once()
        args = m_notify.call_args[0]
        self.assertEqual(args[0], notify_mod.EVENT_REENABLED)
        self.assertIn("coding-plan-2", args[1])


class TestEnableProvider(unittest.TestCase):
    def setUp(self):
        self.p = Path(__file__).resolve().parent.parent / "config" / "providers.yaml"
        self._bak = self.p.read_bytes()

    def tearDown(self):
        self.p.write_bytes(self._bak)

    def test_enable_flips_false_to_true_keeps_comments(self):
        self.p.write_text(
            "providers:\n"
            "  deepseek:\n"
            "    enabled: false  # 余额耗尽暂停\n"
            "    notes: keep me\n"
            "    auto_restore: true\n"
            "  other:\n"
            "    enabled: false\n",
            encoding="utf-8")
        self.assertTrue(cqr.enable_provider("deepseek"))
        text = self.p.read_text(encoding="utf-8")
        self.assertIn("enabled: true  # 余额耗尽暂停", text)
        self.assertIn("notes: keep me", text)
        self.assertIn("auto_restore: true", text)
        # 其他 provider 不受影响
        self.assertIn("  other:\n    enabled: false", text)

    def test_enable_already_true_noop(self):
        self.p.write_text("providers:\n  x:\n    enabled: true\n", encoding="utf-8")
        self.assertFalse(cqr.enable_provider("x"))

    def test_enable_missing_block(self):
        self.p.write_text("providers:\n  y:\n    enabled: false\n", encoding="utf-8")
        self.assertFalse(cqr.enable_provider("notexist"))


if __name__ == "__main__":
    unittest.main()
