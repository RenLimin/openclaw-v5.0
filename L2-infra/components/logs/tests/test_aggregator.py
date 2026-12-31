"""logs 聚合器测试 — 真实临时目录 + 真实文件写入，不用 mock。

覆盖 LogAggregator 的 log/query/get_stats/rotate 与 FileLogSource 读取。
"""
import importlib.util
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

COMPONENT = Path(__file__).resolve().parents[1]
SRC = COMPONENT / "src"


def _load():
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))
    spec = importlib.util.spec_from_file_location("logs_aggregator", SRC / "aggregator.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["logs_aggregator"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def agg(tmp_path):
    m = _load()
    return m, m.LogAggregator(log_dir=str(tmp_path / "logs"))


def test_log_and_query(agg):
    m, a = agg
    a.log(m.LogLevel.INFO, "bdms", "hello", trace_id="t1")
    a.log(m.LogLevel.ERROR, "delivery", "boom")
    assert len(a.query()) == 2
    assert len(a.query(level=m.LogLevel.ERROR)) == 1
    assert len(a.query(source="bdms")) == 1
    assert len(a.query(keyword="hello")) == 1


def test_query_time_window_and_limit(agg):
    m, a = agg
    now = datetime.now()
    a.log(m.LogLevel.INFO, "x", "old")
    a._entries[-1].timestamp = now - timedelta(days=30)
    a.log(m.LogLevel.INFO, "x", "new")
    assert len(a.query(start_time=now - timedelta(days=1))) == 1
    assert a.query(start_time=now - timedelta(days=1))[0].message == "new"
    for i in range(5):
        a.log(m.LogLevel.INFO, "x", f"m{i}")
    assert len(a.query(limit=3)) == 3


def test_stats(agg):
    m, a = agg
    a.log(m.LogLevel.INFO, "s1", "a")
    a.log(m.LogLevel.ERROR, "s1", "b")
    a.log(m.LogLevel.WARNING, "s2", "c")
    st = a.get_stats()
    assert st["total_entries"] == 3
    assert st["by_level"]["error"] == 1
    assert st["by_source"]["s1"] == 2
    assert set(st["sources"]) == set()


def test_rotate_force_and_size_gate(agg):
    m, a = agg
    a.log(m.LogLevel.INFO, "s", "x")  # creates aggregated.log
    log_file = Path(a._log_dir) / "aggregated.log"
    assert log_file.exists()
    # 未达大小阈值且非强制 → 不轮转
    assert a.rotate() == 0
    # force 轮转：主文件被移为 .log.1，返回值计入主文件自身
    assert a.rotate(force=True) == 1
    assert (Path(a._log_dir) / "aggregated.log.1").exists()
    assert not log_file.exists()


def test_rotation_keeps_max_files(agg):
    m, a = agg
    a._policy.max_files = 3
    for i in range(5):
        a.log(m.LogLevel.INFO, "s", "x")
        a.rotate(force=True)
    files = sorted(p.name for p in Path(a._log_dir).glob("aggregated.log*"))
    assert "aggregated.log.3" in files
    assert "aggregated.log.4" not in files


def test_register_unregister_source(agg):
    m, a = agg
    a.register_source("k", object())
    assert "k" in a.get_stats()["sources"]
    assert a.unregister_source("k") is True
    assert a.unregister_source("k") is False


def test_file_log_source_reads_lines(agg, tmp_path):
    m, a = agg
    f = tmp_path / "app.log"
    f.write_text("line1\nline2\n", encoding="utf-8")
    src = m.FileLogSource("app", str(f))
    entries = src.read_entries()
    assert [e["raw"] for e in entries] == ["line1", "line2"]


def test_file_log_source_pattern_filter(agg, tmp_path):
    m, a = agg
    f = tmp_path / "app.log"
    f.write_text("INFO ok\nERROR bad\n", encoding="utf-8")
    src = m.FileLogSource("app", str(f), pattern="ERROR")
    entries = src.read_entries()
    assert len(entries) == 1
    assert entries[0]["raw"] == "ERROR bad"


def test_file_log_source_missing_file(agg, tmp_path):
    m, a = agg
    src = m.FileLogSource("ghost", str(tmp_path / "nope.log"))
    assert src.read_entries() == []


def test_log_entry_to_dict(agg):
    m, a = agg
    e = a.log(m.LogLevel.INFO, "s", "m", trace_id="t", session_id="sid", k="v")
    d = e.to_dict()
    assert d["level"] == "info"
    assert d["trace_id"] == "t"
    assert d["session_id"] == "sid"
    assert d["metadata"] == {"k": "v"}


def test_entry_cap(agg):
    m, a = agg
    for i in range(10005):
        a.log(m.LogLevel.INFO, "s", str(i))
    # 实现语义：超过 10000 才裁剪到最近 5000；此后再增长会再次裁剪。
    # 断言内存条目不无限增长（<= 10000），并验证裁剪确实发生（< 10005）。
    assert len(a._entries) <= 10000
    assert len(a._entries) < 10005
