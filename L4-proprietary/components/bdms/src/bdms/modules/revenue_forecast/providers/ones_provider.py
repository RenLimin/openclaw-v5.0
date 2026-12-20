"""ones_provider — ONES 签约项目统计数据源（Part B 数据源2）。

ONES「签约项目统计」导出 CSV（ones_exports 缓存，如 `202607周报-签约项目统计.csv`）
提供合同级交付/验收日期与状态：
  - 销售合同编号（对 forecast_line.contract_no，实测覆盖率 82.6%）
  - 预估交付完成日期 / 预算-预估交付完成日期 / 预估验收完成日期 / 实际结项日期 / 状态

映射（Rex 2026-12-14 裁决不变：金额权威=财报，ONES 提供时间维度）：
  contract_no（归一化去变体后缀 -N / &虚拟N）→ {
    est_accept_date, est_deliver_date, budget_deliver_date,
    actual_close_date, status
  }

get_status：有可用 CSV（缓存目录或显式 csv_path）→ ready；否则 not_configured。
fetch：读 CSV → 归一化合同号 → 映射 dict。纯函数（无网络）。
"""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Optional

from ..providers.base import (
    ForecastProvider,
    ProviderStatus,
    STATUS_READY,
    STATUS_NOT_CONFIGURED,
)

# 真实列头（202607 周报实证）
COL_CONTRACT = "销售合同编号"
COL_EST_ACCEPT = "预估验收完成日期"
COL_EST_DELIVER = "预估交付完成日期"
COL_BUDGET_DELIVER = "预算-预估交付完成日期"
COL_ACTUAL_CLOSE = "实际结项日期"
COL_STATUS = "状态"

# 合同号变体后缀归一化：XSZS2604220262-3 → XSZS2604220262；XSZS2311100877-2&虚拟1 → XSZS2311100877
_SUFFIX_RE = re.compile(r"[-&].*$")


def normalize_contract_no(raw: str) -> str:
    """归一化销售合同编号：去变体后缀（-N / &虚拟N）。"""
    s = (raw or "").strip()
    if not s:
        return ""
    return _SUFFIX_RE.split(s, 1)[0].strip()


class OnesProvider(ForecastProvider):
    """ONES 签约项目统计数据源。"""

    name = "ones"

    def __init__(self, csv_path: Optional[Path] = None):
        self._csv_path = Path(csv_path) if csv_path else self._default_csv()

    # ─── 默认数据源：缓存目录最新一期签约项目统计 ───
    @staticmethod
    def _default_csv() -> Optional[Path]:
        try:
            from bdms.core.paths import ones_dir
        except Exception:
            return None
        d = ones_dir()
        if not d.exists():
            return None
        hits = sorted(d.glob("*签约项目统计*.csv"))
        return hits[-1] if hits else None

    # ─── ForecastProvider 契约 ───
    def get_status(self) -> ProviderStatus:
        if self._csv_path and self._csv_path.exists():
            return ProviderStatus(self.name, STATUS_READY, "签约项目统计缓存可用")
        return ProviderStatus(
            self.name, STATUS_NOT_CONFIGURED,
            "ONES 签约项目统计缓存不可用（ones_exports 无 CSV）",
        )

    def fetch(self, obligation_ids: list[str], year: int) -> dict:
        """读 CSV → {contract_no: {dates/status}}。纯函数。"""
        if not self._csv_path or not self._csv_path.exists():
            raise FileNotFoundError(f"ONES 签约项目统计 CSV 不存在: {self._csv_path}")
        out: dict = {}
        with open(self._csv_path, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                cno = normalize_contract_no(r.get(COL_CONTRACT) or "")
                if not cno:
                    continue
                out[cno] = {
                    "est_accept_date": (r.get(COL_EST_ACCEPT) or "").strip(),
                    "est_deliver_date": (r.get(COL_EST_DELIVER) or "").strip(),
                    "budget_deliver_date": (r.get(COL_BUDGET_DELIVER) or "").strip(),
                    "actual_close_date": (r.get(COL_ACTUAL_CLOSE) or "").strip(),
                    "status": (r.get(COL_STATUS) or "").strip(),
                }
        return out
