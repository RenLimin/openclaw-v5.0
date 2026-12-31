"""delivery-quality 单元测试 — 用 tmp_path 隔离，不污染组件 feedback.jsonl。

覆盖 record.py 的 CLI 写入 + review.py 的聚类/复发分析/报告渲染。
组件路径由 Path(__file__).parents[N] 推导，无硬编码本机绝对路径。
"""
import importlib.util
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

COMPONENT = Path(__file__).resolve().parents[1]
RECORD = COMPONENT / "record.py"
REVIEW = COMPONENT / "review.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def rec_mod():
    return _load("dq_record", RECORD)


@pytest.fixture()
def rev_mod():
    return _load("dq_review", REVIEW)


@pytest.fixture()
def isolated(monkeypatch, tmp_path, rec_mod, rev_mod):
    """把 record/review 的 FB/REVIEWS 指向 tmp_path（模块已加载）。"""
    monkeypatch.setattr(rec_mod, "FB", tmp_path / "feedback.jsonl")
    monkeypatch.setattr(rev_mod, "FB", tmp_path / "feedback.jsonl")
    monkeypatch.setattr(rev_mod, "REVIEWS", tmp_path / "reviews")
    return tmp_path


def _rec(fb: Path, rid, ts, **kw):
    fb.parent.mkdir(parents=True, exist_ok=True)
    with fb.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"id": rid, "ts": ts, **kw}, ensure_ascii=False) + "\n")


# ── record.py ───────────────────────────────────────────────

def test_record_writes_valid_jsonl(isolated, rec_mod):
    import io
    from contextlib import redirect_stdout
    sys.argv = ["record.py", "--domain", "project", "--dimension", "data_fidelity",
                "--severity", "high", "--target", "T-1", "--finding", "类型误标",
                "--root-cause", "口径缺失", "--no-review"]
    buf = io.StringIO()
    with redirect_stdout(buf):
        rec_mod.main()
    fb = isolated / "feedback.jsonl"
    assert fb.exists()
    rec = json.loads(fb.read_text(encoding="utf-8").strip().splitlines()[0])
    assert rec["domain"] == "project"
    assert rec["dimension"] == "data_fidelity"
    assert rec["severity"] == "high"
    assert rec["finding"] == "类型误标"
    assert rec["root_cause"] == "口径缺失"
    assert rec["id"].startswith("FB-")


def test_record_next_id_increments(isolated, rec_mod):
    fb = isolated / "feedback.jsonl"
    day = datetime.now(rec_mod.TZ).strftime("%Y%m%d")
    _rec(fb, f"FB-{day}-01", datetime.now(rec_mod.TZ).isoformat(timespec="seconds"))
    _rec(fb, f"FB-{day}-02", datetime.now(rec_mod.TZ).isoformat(timespec="seconds"))
    _rec(fb, "FB-19990101-99", "1999-01-01T00:00:00+08:00")
    assert rec_mod.next_id(datetime.now(rec_mod.TZ)) == f"FB-{day}-03"


def test_record_rejects_empty_finding(isolated, rec_mod, monkeypatch):
    import io
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    sys.argv = ["record.py", "--domain", "project", "--dimension", "sourcing",
                "--severity", "low", "--no-review"]
    with pytest.raises(SystemExit):
        rec_mod.main()


# ── review.py ───────────────────────────────────────────────

def test_review_analyzes_recurrence_and_renders(isolated, rev_mod):
    fb = isolated / "feedback.jsonl"
    now = datetime.now(rev_mod.TZ)
    _rec(fb, "FB-1", (now - timedelta(days=1)).isoformat(timespec="seconds"),
         domain="project", dimension="data_fidelity", severity="high",
         status="open", root_cause="口径缺失", finding="f1")
    _rec(fb, "FB-2", now.isoformat(timespec="seconds"),
         domain="project", dimension="data_fidelity", severity="high",
         status="open", root_cause="口径缺失", finding="f2")
    a = rev_mod.analyze(rev_mod.load())
    assert a["total"] == 2
    assert a["by_status"].get("open") == 2
    assert a["recurring"], "同根因 2 条应触发复发"
    assert a["recurring"][0][0] == "口径缺失"
    assert len(a["open_fb"]) == 2


def test_review_days_filter(isolated, rev_mod):
    fb = isolated / "feedback.jsonl"
    now = datetime.now(rev_mod.TZ)
    _rec(fb, "FB-old", (now - timedelta(days=60)).isoformat(timespec="seconds"),
         domain="project", dimension="sourcing", severity="low", status="open",
         finding="old")
    _rec(fb, "FB-new", now.isoformat(timespec="seconds"),
         domain="project", dimension="sourcing", severity="low", status="open",
         finding="new")
    assert len(rev_mod.load(days=14)) == 1
    assert rev_mod.load(days=14)[0]["id"] == "FB-new"


def test_review_render_outputs_report(isolated, rev_mod):
    fb = isolated / "feedback.jsonl"
    now = datetime.now(rev_mod.TZ)
    _rec(fb, "FB-1", now.isoformat(timespec="seconds"),
         domain="contract", dimension="missing_risk_analysis", severity="medium",
         status="open", finding="缺风险分析")
    a = rev_mod.analyze(rev_mod.load())
    out = rev_mod.render(rev_mod.load(), a, None)
    assert "交付质量反馈 Review 报告" in out
    assert "缺风险分析" in out
    assert "溯源链" in out


def test_review_json_contract(isolated, rev_mod):
    fb = isolated / "feedback.jsonl"
    now = datetime.now(rev_mod.TZ)
    _rec(fb, "FB-1", now.isoformat(timespec="seconds"),
         domain="project", dimension="sourcing", severity="low", status="open", finding="f")
    a = rev_mod.analyze(rev_mod.load())
    assert a["total"] == 1
    assert a["open_fb"]
