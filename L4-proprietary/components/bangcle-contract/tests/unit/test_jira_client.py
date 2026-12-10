# -*- coding: utf-8 -*-
"""JIRA 客户端与赛迪专项检索单测（离线 mock，不打真实网络）。"""
import json
import os
import sys
from pathlib import Path

import pytest

COMPONENT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COMPONENT_ROOT))

from services.jira.client import (
    JiraClient, JiraError, JiraAuthError, JiraUnavailable, load_credentials,
)
from services.jira.saidi_search import filter_saidi, classify, _slim


# ---------- 凭据 fail-closed ----------
def test_load_credentials_missing_raises(monkeypatch, tmp_path):
    monkeypatch.delenv("JIRA_USER", raising=False)
    monkeypatch.delenv("JIRA_TOKEN", raising=False)
    missing = tmp_path / "nope.json"
    with pytest.raises(JiraError):
        load_credentials(missing)


def test_load_credentials_from_env(monkeypatch):
    monkeypatch.setenv("JIRA_USER", "u")
    monkeypatch.setenv("JIRA_TOKEN", "t")
    creds = load_credentials(Path("/nonexistent.json"))
    assert creds["user"] == "u" and creds["token"] == "t"
    assert creds["base_url"].endswith("jira.bangcle.com")


def test_load_credentials_bad_json(tmp_path):
    bad = tmp_path / "cfg.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(JiraError):
        load_credentials(bad)


# ---------- HTTP 行为（stub _get_json） ----------
def _client():
    return JiraClient(base_url="https://x", user="u", token="t")


def test_search_paginates_and_dedup(monkeypatch):
    c = _client()
    pages = [
        {"total": 3, "issues": [{"key": "A-1", "fields": {}}, {"key": "A-2", "fields": {}}]},
        {"total": 3, "issues": [{"key": "A-3", "fields": {}}]},
    ]
    calls = {"n": 0}
    def fake(path, params=None):
        r = pages[calls["n"]]; calls["n"] += 1; return r
    monkeypatch.setattr(c, "_get_json", fake)
    res = c.search("text ~ x")
    assert res["total"] == 3 and len(res["issues"]) == 3
    assert calls["n"] == 2


def test_auth_error_maps(monkeypatch):
    import urllib.request, urllib.error, io
    c = _client()
    def boom(*a, **k):
        raise urllib.error.HTTPError("u", 401, "unauth", {}, io.BytesIO(b""))
    monkeypatch.setattr(c._opener, "open", boom)
    with pytest.raises(JiraAuthError):
        c.ping()


def test_network_error_is_unavailable(monkeypatch):
    import urllib.request
    c = _client()
    def boom(*a, **k):
        raise urllib.error.URLError("conn refused")
    monkeypatch.setattr(c._opener, "open", boom)
    with pytest.raises(JiraUnavailable):
        c.ping()


# ---------- 专项过滤/分组纯逻辑 ----------
def _iss(key, summary):
    return {"key": key, "summary": summary, "project": "CCR", "status": "待办", "created": "2021-07-01"}


def test_filter_saidi_keeps_strong_drops_noise():
    issues = [
        _iss("A", "车联网专项-加固平台-验证API接口有效性"),
        _iss("B", "某银行移动威胁感知平台项目"),          # 宽词命中但非专项
        _iss("C", "中国软件评测中心-测试床专项-安全测评"),
    ]
    keep = filter_saidi(issues)
    keys = {i["key"] for i in keep}
    assert keys == {"A", "C"}


def test_classify_groups():
    issues = [
        _iss("A", "车联网专项-移动威胁感知-验证API接口有效性"),
        _iss("B", "3IN-工业APP安全技术研发与试验验证采购项目-测评平台"),
        _iss("C", "上汽大众汽车有限公司车联网移动应用安全项目-加固"),
        _iss("D", "中国软件评测中心-工业互联网平台测试床-安全测评平台"),
    ]
    g = classify(issues)
    assert any(i["key"] == "A" for i in g["车联网专项平台_API验证"])
    assert any(i["key"] == "B" for i in g["待核采购_非赛迪_3IN上海"])
    assert any(i["key"] == "C" for i in g["车企商业车联网合同"])
    assert any(i["key"] == "D" for i in g["赛迪与测试床_直属"])


def test_slim_shape():
    raw = {"key": "CCR-1", "fields": {
        "summary": "s", "project": {"key": "CCR"},
        "status": {"name": "完成"}, "created": "2020-01-01T00:00:00.000+0800"}}
    slim = _slim(raw)
    assert slim == {"key": "CCR-1", "project": "CCR", "summary": "s",
                    "status": "完成", "created": "2020-01-01"}
