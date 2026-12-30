"""跨 domain 语料重叠探针测试（ADR-202612-039 D5 / B4 验收 #4）。

覆盖：
- 无重叠 → overlap=0、run 不计数失败；
- 人为构造同 md5 双写 → overlap 精确检出、active pair 失败；
- retiring pair 有重叠也不计数失败（过渡期只报告）；
- 缺库 fail-closed；
- --json / main 退出码语义。
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
import sqlite3

CONFIG_DIR = Path(__file__).resolve().parents[1] / "capability-registry"
PROBE = CONFIG_DIR / "corpus_overlap.py"


def _load():
    spec = importlib.util.spec_from_file_location("corpus_overlap_tested", PROBE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["corpus_overlap_tested"] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_db(path: Path, md5s: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE doc_asset (md5 TEXT)")
    con.executemany("INSERT INTO doc_asset (md5) VALUES (?)", [(m,) for m in md5s])
    con.commit()
    con.close()


@pytest.fixture
def mod(monkeypatch, tmp_path):
    m = _load()
    monkeypatch.setattr(m, "REPO_ROOT", tmp_path)
    return m


def test_no_overlap(mod, tmp_path):
    _make_db(tmp_path / "auth.db", ["a", "b"])
    _make_db(tmp_path / "replica.db", ["c", "d"])
    r = mod.check_pair("p", "auth.db", "replica.db")
    assert r.overlap == 0
    assert r.overlapping_md5 == []
    assert r.authoritative_docs == 2 and r.replica_total == 2


def test_constructed_duplicate_is_detected(mod, tmp_path):
    # 验收 #4：人为构造 3 篇相同 md5 + 各自独有内容
    _make_db(tmp_path / "auth.db", ["dup1", "dup2", "dup3", "only-auth"])
    _make_db(tmp_path / "replica.db", ["dup1", "dup2", "dup3", "only-replica"])
    r = mod.check_pair("p", "auth.db", "replica.db")
    assert r.overlap == 3
    assert r.overlapping_md5 == ["dup1", "dup2", "dup3"]


def test_run_active_pair_blocks_retiring_does_not(mod, tmp_path):
    _make_db(tmp_path / "auth.db", ["x"])
    _make_db(tmp_path / "replica.db", ["x"])
    reg = tmp_path / "registry.yaml"
    reg.write_text(
        "corpus_pairs:\n"
        "  - name: active-dup\n"
        "    authoritative_db: auth.db\n"
        "    replica_db: replica.db\n"
        "  - name: retired-dup\n"
        "    authoritative_db: auth.db\n"
        "    replica_db: replica.db\n"
        "    status: retiring\n",
        encoding="utf-8",
    )
    results, fail = mod.run(reg)
    assert len(results) == 2
    by = {r.name: r for r in results}
    assert by["active-dup"].overlap == 1
    assert by["retired-dup"].overlap == 1
    assert fail == 1  # 仅 active 计数失败


def test_missing_db_fail_closed(mod, tmp_path):
    _make_db(tmp_path / "auth.db", ["x"])
    with pytest.raises(FileNotFoundError):
        mod.check_pair("p", "auth.db", "nope.db")


def test_md5_case_and_whitespace_normalized(mod, tmp_path):
    _make_db(tmp_path / "auth.db", ["ABC"])
    _make_db(tmp_path / "replica.db", [" abc "])
    r = mod.check_pair("p", "auth.db", "replica.db")
    assert r.overlap == 1


def test_json_payload_contains_overlap(mod, tmp_path, monkeypatch, capfd):
    _make_db(tmp_path / "auth.db", ["x"])
    _make_db(tmp_path / "replica.db", ["x"])
    reg = tmp_path / "registry.yaml"
    reg.write_text(
        "corpus_pairs:\n"
        "  - name: p\n"
        "    authoritative_db: auth.db\n"
        "    replica_db: replica.db\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "argv", ["corpus_overlap.py", "--json"])
    # main() 默认读模块级 REGISTRY（真实 registry）；测试需指向 tmp registry，
    # 否则真实 registry 无 corpus_pairs → 结果恒为空、退出码 0，断言失效。
    monkeypatch.setattr(mod, "REGISTRY", reg)
    rc = mod.main()
    assert rc == 1
    payload = json.loads(capfd.readouterr().out)
    assert payload[0]["name"] == "p" and payload[0]["overlap"] == 1
