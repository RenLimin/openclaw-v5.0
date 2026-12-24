"""v1.25 收口：OA 会话自愈前置的持久化节流（防风控）。

不触发真实 IAM 登录：monkeypatch heal_session，验证：
- 首次过期 → 自愈一次（healed）；
- 冷却窗口内再次需要 → cooldown，heal 不被再次调用；
- heal 返回 False → failed（维持降级，不伪造）。
"""
import importlib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import services.oa.enhance.oa_session as oa_session


def _fresh_module(tmp_path, monkeypatch):
    marker = tmp_path / ".last_oa_heal"
    monkeypatch.setattr(oa_session, "_HEAL_MARKER", marker, raising=False)
    calls = {"n": 0}

    def _fake_heal():
        calls["n"] += 1
        return calls.get("ret", True)
    monkeypatch.setattr(oa_session, "heal_session", _fake_heal)
    return marker, calls


def test_first_expired_heals_once(tmp_path, monkeypatch):
    marker, calls = _fresh_module(tmp_path, monkeypatch)
    r = oa_session.ensure_oa_session()
    assert r["status"] == "healed"
    assert calls["n"] == 1


def test_cooldown_blocks_second_heal(tmp_path, monkeypatch):
    marker, calls = _fresh_module(tmp_path, monkeypatch)
    assert oa_session.ensure_oa_session()["status"] == "healed"
    # 冷却窗口内：不得再次完整登录
    r2 = oa_session.ensure_oa_session()
    assert r2["status"] == "cooldown"
    assert r2["cooldown_remaining"] > 0
    assert calls["n"] == 1  # 关键：没有第二次登录


def test_heal_failure_marked_and_throttled(tmp_path, monkeypatch):
    marker, calls = _fresh_module(tmp_path, monkeypatch)
    calls["ret"] = False
    r = oa_session.ensure_oa_session()
    assert r["status"] == "failed"
    # 失败也写 marker → 冷却，避免失败重试风暴
    r2 = oa_session.ensure_oa_session()
    assert r2["status"] == "cooldown"
    assert calls["n"] == 1


def test_cooldown_remaining_counts_down(tmp_path, monkeypatch):
    marker, calls = _fresh_module(tmp_path, monkeypatch)
    oa_session.ensure_oa_session()
    rem = oa_session.heal_cooldown_remaining(now=time.time() + 5)
    assert 0 < rem <= oa_session.HEAL_COOLDOWN_SECONDS


def test_force_bypasses_cooldown(tmp_path, monkeypatch):
    marker, calls = _fresh_module(tmp_path, monkeypatch)
    oa_session.ensure_oa_session()
    r = oa_session.ensure_oa_session(force=True)
    assert r["status"] == "healed"
    assert calls["n"] == 2


def test_runner_r2_heals_once_and_retries(monkeypatch, tmp_path):
    """runner：R2 首次 session_expired → ensure_oa_session 自愈一次 → 重试 R2。"""
    from services.oa.enhance import runner
    from services.oa.enhance.oa_form import OrderForm
    from services.oa.enhance.estimate import R2Result
    from services.oa.enhance.ones_obigation import R1Result

    # 构造内存表单（含 billid），不依赖本机 tmp/oa-pif/raw 捕获
    _form = OrderForm(request_id="894564", end_user="兴业经济研究咨询股份有限公司",
                      contract_party_a_browse="兴业经济研究咨询股份有限公司",
                      party_type="2", contract_name="测试合同", estimate_billid="9955")
    monkeypatch.setattr(runner, "parse_order_form", lambda *a, **k: _form)
    monkeypatch.setattr(runner, "ensure_ones_channel",
                        lambda: {"status": "ready", "detail": ""})
    monkeypatch.setattr(runner, "check_obligations",
                        lambda **kw: R1Result(verdict="正常"))

    class _HD:
        verdict = "正常"
        def to_dict(self):
            return {"verdict": "正常"}
    monkeypatch.setattr(runner, "check_history_delivery", lambda **kw: _HD())

    class _Lin:
        verdict = "正常"
        def to_dict(self):
            return {"verdict": "正常"}
    monkeypatch.setattr(runner, "check_lineage", lambda **kw: _Lin())
    monkeypatch.setattr(runner, "cross_agent_check", lambda *a, **k: None)
    monkeypatch.setattr(runner, "render_enhance", lambda *a, **k: "")

    calls = {"est": 0, "heal": 0}

    def _fake_estimate(**kw):
        calls["est"] += 1
        r = R2Result(billid="x")
        if calls["est"] == 1:
            r.skipped = "session_expired"
            r.verdict = "未知"
        else:
            r.verdict = "一致"
        return r
    monkeypatch.setattr(runner, "check_estimate", _fake_estimate)

    def _fake_heal():
        calls["heal"] += 1
        return {"status": "healed", "detail": "ok", "cooldown_remaining": 0}
    monkeypatch.setattr(runner, "ensure_oa_session", _fake_heal)

    out = runner.run_enhance(request_id="894564", raw_dir=Path("/nonexistent"))
    assert calls["heal"] == 1, calls
    assert calls["est"] == 2, calls          # 重试恰好一次
    assert "R2" not in out["degraded"], out["degraded"]
    assert out["oa_session"]["status"] == "healed"


def test_runner_r2_cooldown_degrades_without_retry(monkeypatch):
    """冷却中（不登录）→ R2 维持降级，且不重试 check_estimate。"""
    from services.oa.enhance import runner
    from services.oa.enhance.oa_form import OrderForm
    from services.oa.enhance.estimate import R2Result
    from services.oa.enhance.ones_obigation import R1Result

    _form = OrderForm(request_id="894564", end_user="兴业经济研究咨询股份有限公司",
                      contract_party_a_browse="兴业经济研究咨询股份有限公司",
                      party_type="2", contract_name="测试合同", estimate_billid="9955")
    monkeypatch.setattr(runner, "parse_order_form", lambda *a, **k: _form)
    monkeypatch.setattr(runner, "ensure_ones_channel",
                        lambda: {"status": "ready", "detail": ""})
    monkeypatch.setattr(runner, "check_obligations", lambda **kw: R1Result(verdict="正常"))

    class _HD:
        verdict = "正常"
        def to_dict(self):
            return {"verdict": "正常"}
    monkeypatch.setattr(runner, "check_history_delivery", lambda **kw: _HD())

    class _Lin:
        verdict = "正常"
        def to_dict(self):
            return {"verdict": "正常"}
    monkeypatch.setattr(runner, "check_lineage", lambda **kw: _Lin())
    monkeypatch.setattr(runner, "cross_agent_check", lambda *a, **k: None)
    monkeypatch.setattr(runner, "render_enhance", lambda *a, **k: "")

    calls = {"est": 0, "heal": 0}

    def _fake_estimate(**kw):
        calls["est"] += 1
        r = R2Result(billid="x")
        r.skipped = "session_expired"
        r.verdict = "未知"
        return r
    monkeypatch.setattr(runner, "check_estimate", _fake_estimate)
    monkeypatch.setattr(runner, "ensure_oa_session",
                        lambda: {"status": "cooldown", "detail": "x", "cooldown_remaining": 300})

    out = runner.run_enhance(request_id="894564", raw_dir=Path("/nonexistent"))
    assert calls["est"] == 1                 # 冷却不重试
    assert "R2" in out["degraded"]
    assert "OA_SESSION" in out["degraded"]
