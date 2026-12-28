"""来源穿透（owner 2026-12-28）：各穿透明细行须带 来源系统/源字段/计入规则 三列。"""
import pytest

from bdms.modules.revenue_forecast import summary_expect
from bdms.modules.revenue_forecast import repository as repo_mod


def _row(**kw):
    base = {"A": "新签", "B": "C1", "C": "E", "D": "202610", "E": "P1", "F": "N",
            "G": "G1", "H": "时点法", "I": 1000.0, "J": 0.0, "AD": 0.0,
            "AA": 1000.0, "AR": 0.0}
    base.update(kw)
    return base


def test_expect_detail_has_source_columns():
    rows = summary_expect.build_expect_detail([_row()], "202611")
    assert rows
    for k in ("source_system", "source_field", "include_rule"):
        assert rows[0][k], f"② 缺 {k}"


def test_disappeared_detail_has_source_columns():
    rows = summary_expect.build_disappeared_detail([_row(AR=500.0)])
    assert rows
    for k in ("source_system", "source_field", "include_rule"):
        assert rows[0][k], f"③ 缺 {k}"


def test_query_lines_injects_source_by_source():
    class _Row:
        def __init__(self, d): self._d = d
        def __getitem__(self, k): return self._d[k]
        def keys(self): return self._d.keys()
    base = {"source": "report", "dyn_in_plan": 0, "obligation_id": "O1"}
    r = repo_mod.ForecastRepository.__new__(repo_mod.ForecastRepository)
    # 直接测模块级装饰函数
    items = [dict(base)]
    repo_mod._decorate_source(items, "report")
    assert items[0]["source_system"] == "财报·预算执行表"
    assert "AD" in items[0]["source_field"]
    items2 = [dict(base, source="ones_supplement")]
    repo_mod._decorate_source(items2, "ones_supplement")
    assert items2[0]["source_system"] == "ONES·工作项"
    assert "⑤" in items2[0]["include_rule"]
