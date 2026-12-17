"""Slice 9 — live ONES browser transport (read-only).

Default suite is fully offline: token acquisition and HTTP are injected.
A real end-to-end test against the logged-in Chrome tab is opt-in via
CPR_RUN_LIVE=1 (and only when an ONES tab exists). It never prints the token.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..", "L3-business", "skills", "project-delivery-ledger"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cpr.adapters.ones_browser import (  # noqa: E402
    BrowserONESTransport,
    BrowserTokenUnavailable,
    LOGIN_INFO_KEY,
    chrome_token_provider,
)
from cpr.adapters.ones_replay import ONESTransport, _is_rate_limited  # noqa: E402


# ── offline unit tests (injected) ───────────────────────────────────
def test_satisfies_transport_protocol():
    t = BrowserONESTransport(token_provider=lambda: ("tok", "uid"),
                             poster=lambda *a, **k: {"data": {}})
    assert isinstance(t, ONESTransport)


def test_post_uses_fresh_token_and_team_endpoint():
    calls = {}

    def provider():
        calls["n"] = calls.get("n", 0) + 1
        return (f"tok{calls['n']}", "uid1")

    captured = []

    def poster(url, payload, token, user_id, *, timeout=30):
        captured.append((url, payload, token, user_id, timeout))
        return {"data": {"ok": True}}

    t = BrowserONESTransport(token_provider=provider, poster=poster)
    out = t.post_graphql("{__typename}", "TEAM1")
    assert out == {"data": {"ok": True}}
    url, payload, token, uid, timeout = captured[0]
    assert url.endswith("/team/TEAM1/items/graphql")
    assert payload == {"query": "{__typename}"}
    assert token == "tok1" and uid == "uid1"
    t.post_graphql("{x}", "TEAM1")  # token re-read per call
    assert captured[1][2] == "tok2"


def test_token_not_stored_on_transport():
    t = BrowserONESTransport(token_provider=lambda: ("SECRET", "u"),
                             poster=lambda *a, **k: {})
    t.post_graphql("{x}", "T")
    assert not hasattr(t, "token")
    for name, val in vars(t).items():
        if not callable(val):
            assert "SECRET" not in str(val), name


def test_provider_missing_token_raises():
    # simulate _chrome_tab_js returning user_id but empty login info
    import cpr.adapters.ones_browser as ob

    def fake_js(expr, *, timeout=20):
        if "user_id" in expr:
            return "uid"
        return ""

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(ob, "_chrome_tab_js", fake_js)
    try:
        with pytest.raises(BrowserTokenUnavailable):
            chrome_token_provider()
    finally:
        monkeypatch.undo()


def test_provider_bad_json_raises():
    import cpr.adapters.ones_browser as ob
    mp = pytest.MonkeyPatch()
    mp.setattr(ob, "_chrome_tab_js",
               lambda expr, *, timeout=20: "uid" if "user_id" in expr else "not-json")
    try:
        with pytest.raises(BrowserTokenUnavailable):
            chrome_token_provider()
    finally:
        mp.undo()


def test_provider_reads_nested_token():
    import cpr.adapters.ones_browser as ob
    info = json.dumps({"token": "T123", "uuid": "uid"})
    mp = pytest.MonkeyPatch()
    mp.setattr(ob, "_chrome_tab_js",
               lambda expr, *, timeout=20: "uid" if "user_id" in expr else info)
    try:
        assert chrome_token_provider() == ("T123", "uid")
    finally:
        mp.undo()


def _patch_urlopen_error(monkeypatch, code, body):
    import io
    import urllib.error

    def fake_urlopen(req, timeout=30):
        raise urllib.error.HTTPError(
            req.full_url, code, "E", {}, io.BytesIO(body))

    import cpr.adapters.ones_browser as ob
    monkeypatch.setattr(ob.urllib.request, "urlopen", fake_urlopen)


def test_401_surfaces_as_token_unavailable(monkeypatch):
    import cpr.adapters.ones_browser as ob
    _patch_urlopen_error(monkeypatch, 401, b'{"reason":"InvalidToken"}')
    with pytest.raises(BrowserTokenUnavailable):
        ob.urllib_poster("https://ones.bangcle.com/u", {"query": "{x}"}, "t", "uid")


def test_other_http_error_is_connection_error(monkeypatch):
    import cpr.adapters.ones_browser as ob
    _patch_urlopen_error(monkeypatch, 500, b"boom")
    with pytest.raises(ConnectionError):
        ob.urllib_poster("https://ones.bangcle.com/u", {"query": "{x}"}, "t", "uid")


# ── real end-to-end (opt-in, read-only, token never printed) ─────────
@pytest.mark.live
def test_live_issue_types_real():
    if os.environ.get("CPR_RUN_LIVE") != "1":
        pytest.skip("opt-in live smoke; set CPR_RUN_LIVE=1")
    t = BrowserONESTransport()
    env = t.post_graphql("{ issueTypes { uuid name key } }", "RZxvwUZ8")
    its = (env.get("data") or {}).get("issueTypes")
    assert its, "expected issueTypes from live ONES"
    names = {i.get("name") for i in its}
    assert "项目履约义务" in names
