"""AC1：九级状态机与黄金基准 2026交付月报「签约」BD(56) 逐行对齐。

fixture：tests/cockpit/fixtures/golden_202606_pob_state.csv（脱敏，仅判定列）
截止日 A1 = 2026-06-30。
"""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest

from bdms.modules.cockpit.state_engine import STATE_NAMES, classify, to_date

FIXTURE = Path(__file__).parent / "fixtures" / "golden_202606_pob_state.csv"
CUTOFF = date(2026, 6, 30)


def _expected_code(text: str) -> int:
    return int(text.split("：", 1)[0].split(":", 1)[0].strip())


def _load():
    with open(FIXTURE, encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def rows():
    return _load()


def test_fixture_nonempty(rows):
    assert len(rows) > 10000


def test_to_date_parses_iso_and_empty():
    assert to_date("2026-06-25") == date(2026, 6, 25)
    assert to_date("") is None
    assert to_date(None) is None


def test_all_nine_states_present_in_golden(rows):
    got = {_expected_code(r["expected_state"]) for r in rows}
    assert got == set(range(1, 10))


def test_golden_row_by_row(rows):
    """硬门禁：引擎判定码与黄金基准逐行 100% 一致。"""
    mismatches = []
    dist: dict[int, int] = {}
    for i, r in enumerate(rows):
        exp = _expected_code(r["expected_state"])
        c = classify(r, CUTOFF)
        dist[c.state_code] = dist.get(c.state_code, 0) + 1
        if c.state_code != exp:
            if len(mismatches) < 20:
                mismatches.append((i + 3, exp, c.state_code, c.state_name,
                                   r["lifecycle_ab"], r["project_status"],
                                   r["plan_delivery"], r["plan_accept"],
                                   r["baseline_close"], r["exception_ac"],
                                   c.evidence.get("branch")))
    if mismatches:
        import pprint
        pprint.pp(mismatches)
    assert not mismatches, f"{len(mismatches)}+ 行状态码与黄金基准不一致"
    # 打印分布便于人工核对
    print("\n引擎判定分布:", dict(sorted(dist.items())))
    for k in range(1, 10):
        assert STATE_NAMES[k]
