"""AC2-K3：收入确认材料合格率对齐黄金（交接统计!C5 确收≈0.9688）。"""
from __future__ import annotations

import csv
from pathlib import Path

import pytest

from bdms.modules.cockpit.material_quality import (
    quality_rate, combined_rate, _verdict)

D = Path(__file__).parent / "fixtures"


def _load(name):
    with open(D / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def confirm():
    return _load("golden_202606_k3_confirm.csv")


@pytest.fixture(scope="module")
def accept():
    return _load("golden_202606_k3_accept.csv")


def test_verdict_normalize():
    assert _verdict("是") == "Y"
    assert _verdict("是，7月确收") == "Y"
    assert _verdict("是-最终用户") == "Y"
    assert _verdict("否") == "N"
    assert _verdict("") is None and _verdict(None) is None


def test_confirm_rate_matches_pivot(confirm):
    r = quality_rate(confirm)
    assert r["passed"] == 498 and r["decided"] == 514
    assert abs(r["rate"] - 498 / 514) < 1e-6
    # 黄金 pivot C5=0.968811（差 1 行缓存/筛选口径），容差 1e-3
    assert abs(r["rate"] - 0.9688109161793372) < 1e-3


def test_accept_rate(accept):
    r = quality_rate(accept)
    assert r["passed"] == 454 and r["decided"] == 531
    assert r["rate"] == round(454 / 531, 6)        # 0.854991


def test_combined(confirm, accept):
    r = combined_rate(confirm, accept)
    assert r["passed"] == 498 + 454
    assert r["decided"] == 514 + 531
    assert r["rate"] == round((498 + 454) / (514 + 531), 6)


def test_unconcluded_excluded_from_denominator():
    rows = [{"accept_raw": "是"}, {"accept_raw": "否"},
            {"accept_raw": ""}, {"accept_raw": None}]
    r = quality_rate(rows)
    assert r["decided"] == 2 and r["passed"] == 1 and r["rate"] == 0.5
