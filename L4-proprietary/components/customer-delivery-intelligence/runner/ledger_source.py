"""读取 OA 台账（既有自动化产出的原始文件），按客户筛行 —— 权威事实源。"""
from __future__ import annotations
from pathlib import Path
import pandas as pd, warnings
warnings.filterwarnings("ignore")

# 默认台账：优先取最新已落地文件（旧 202610 是 10 月快照，缺 2023 老合同）
DEFAULT_LEDGER = Path.home()/".openclaw/data/oa_exports/contract_ledger_202611.xlsx"


def _norm_customer(v: str) -> str:
    """客户主体归一化：去空白/全角，保留全称用于严格相等。"""
    if v is None:
        return ""
    return str(v).replace(" ", "").replace("　", "").strip()


def load_customer_rows(customer: str, ledger: Path | None = None) -> list[dict]:
    df = pd.read_excel(ledger or DEFAULT_LEDGER)
    # 客户列优先级：客户名称（浏览框）最完整（实测 2307110526 在此列）
    keys = ["客户名称（浏览框）", "客户名称", "最终用户名称"]
    # 严格主体口径：归一化后 == 请求客户全称（排除分行/信用卡中心等独立法人）
    target = _norm_customer(customer)
    mask = pd.Series(False, index=df.index)
    for k in keys:
        if k in df.columns:
            mask |= df[k].apply(lambda v: _norm_customer(v) == target)
    rows = df[mask].to_dict(orient="records")
    # 规整 NaN -> None
    clean = []
    for r in rows:
        clean.append({k: (None if (v is None or (isinstance(v, float) and v != v)) else v)
                      for k, v in r.items()})
    return clean
