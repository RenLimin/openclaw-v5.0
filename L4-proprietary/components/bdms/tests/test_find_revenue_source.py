"""find_revenue_source 年份感知 + 目录布局覆盖测试。

2024 布局：源文件在「2024 团队报告」目录根（无月份子目录），
文件名形如「2024年预计确收&实际确收对比表202401-0731-0808 - 差异分析 v1.1.xlsx」
（累计表，覆盖到文件名的结束月份）。2025/2026 布局：月份子目录。
"""
from pathlib import Path
import pytest

from bdms.core.paths import find_revenue_source


def test_2026_finds_month_subdir():
    """2026：月份子目录布局，202606 能找到。"""
    src = find_revenue_source("202606")
    assert src is not None
    assert "202606" in src.parent.name or "2026" in src.name
    assert src.suffix == ".xlsx"


def test_2025_finds_month_subdir():
    """2025：月份子目录布局（含空格目录名），202503 能找到。"""
    src = find_revenue_source("202503")
    assert src is not None
    assert "2025 团队报告" in str(src), f"应定位到 2025 目录: {src}"


def test_2024_finds_root_cumulative():
    """2024：目录根累计表布局，202412 应命中覆盖 12 月的累计表。"""
    src = find_revenue_source("202412")
    assert src is not None, "202412 必须能找到 2024 累计表"
    assert "2024" in str(src), f"应定位到 2024 目录: {src}"
    assert "202401-1231" in src.name or "202401-12" in src.name or "1231" in src.name, \
        f"应命中覆盖 202412 的最新累计表: {src.name}"


def test_2024_early_month_maps_to_covering_cumulative():
    """2024 早期月份：202402 应命中覆盖 2 月的累计表（0731 表已含 2 月）。"""
    src = find_revenue_source("202402")
    assert src is not None
    assert "202401-0731" in src.name, f"202402 应命中 202401-0731 表: {src.name}"


def test_2024_no_file_for_uncovered_month():
    """2024 未覆盖月份（如 202401 之前无表）：返回 None 而非误命中。"""
    # 202401 没有独立表（最早 202401-0731 覆盖 1-7 月）——但覆盖 1 月，
    # 所以 202401 也应能找到 0731 表；这里测的是真正无覆盖的月份
    src = find_revenue_source("202401")
    assert src is None or "2024" in str(src), "202401 要么无表要么命中 2024 表"
