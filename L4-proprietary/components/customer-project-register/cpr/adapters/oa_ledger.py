"""Offline OA contract ledger adapter — implements the PDL ``ContractSource`` port.

Slice 3 of CPR (CPR-REQ-02 / CPR-REQ-14). Reads a locally exported OA contract
ledger (.xlsx via pandas, zero network), recalls contracts across **three**
customer-name columns and maps rows onto source-neutral PDL ``Contract``
objects.

Recall rule (replaces the old CDI hard-coded "first 4 characters" heuristic):
normalize every cell with ``pdl.normalize.normalize_company_name`` and match by
substring containment against the normalized customer reference. Per-row hit
columns are recorded in ``vendor_ext["matched_columns"]`` for the later
identity-slice gate0 disambiguation. This slice favours recall; exact
seller-whitelist disambiguation is deliberately out of scope.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional, Union

from pdl import (
    Contract,
    CustomerEntity,
    DedupStatus,
    EvidenceGrade,
    FetchProof,
    ResolveState,
    SourceUnavailable,
    Evidenced,
)
from pdl.normalize import normalize_company_name

SHANGHAI_TZ = timezone(timedelta(hours=8))

SOURCE_ID = "oa"
DEFAULT_CURRENCY = "CNY"
VOID_STATUSES = frozenset({"作废", "无效"})

#: Real 64-column OA ledger header names (202610 snapshot). Overridable.
DEFAULT_COLUMNS: dict[str, str] = {
    "contract_no": "合同编号！",
    "customer_name": "客户名称",
    "customer_browse": "客户名称（浏览框）",
    "end_user": "最终用户名称",
    "amount": "签约金额（元）",
    "invalid_reason": "无效原因",
    "service_start": "服务开始日期",
    "service_end": "服务结束日期",
    "seller": "签约主体",
    "seller_branch": "所属分部",
    "flow_no": "流程编号",
    "original_contract_no": "原销售合同编号",
    "product_category": "产品服务类别",
    "opportunity": "商机",
    "template_category": "合同模板类别",
    "archive_status": "合同归档状态",
}

#: Columns participating in customer recall (CPR-REQ-02: all three, the
#: browse column was the confirmed-missing one in legacy CDI code).
CUSTOMER_RECALL_COLUMNS = ("customer_name", "customer_browse", "end_user")

DEFAULT_LEDGER_PATH = Path(
    os.environ.get("CPR_OA_LEDGER_PATH",
                   str(Path.home() / ".openclaw/data/oa_exports/contract_ledger_202610.xlsx"))
)


def _clean(value: Any) -> Any:
    """Convert pandas NaN/NaT/numpy scalars/Timestamps to plain JSON-ish values."""
    try:
        import pandas as pd
    except ImportError:  # pragma: no cover - pandas is a hard dependency here
        pd = None  # type: ignore[assignment]
    if value is None:
        return None
    if pd is not None:
        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            pass
        if isinstance(value, pd.Timestamp):
            return value.date().isoformat()
    # numpy scalars → native python
    item = getattr(value, "item", None)
    if callable(item):
        try:
            return value.item()
        except (ValueError, TypeError):
            return str(value)
    return value


def _to_amount(value: Any) -> Optional[float]:
    """Coerce the OA amount cell to float; unparseable/empty → None."""
    value = _clean(value)
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> Optional[str]:
    value = _clean(value)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def effective_amounts(
    contracts: Iterable[Contract],
) -> tuple[dict[str, float], list[dict[str, Any]]]:
    """Sum valid contract amounts per currency; list excluded contracts.

    A contract is excluded when it is marked ``duplicate_of`` (PDL I-AMOUNT /
    W-DEDUP, never double-counted) or carries an invalid/void status (OA
    无效原因 non-empty maps to status ``无效``). Returns
    ``(valid_by_currency, excluded_list)``; contracts without an amount are
    neither summed nor listed.
    """
    valid: dict[str, float] = {}
    excluded: list[dict[str, Any]] = []
    for contract in contracts:
        is_dupe = contract.dedup_status == DedupStatus.DUPLICATE_OF
        is_void = (contract.status or "").strip() in VOID_STATUSES
        if is_dupe or is_void:
            if contract.amount is not None:
                reason = "duplicate_of"
                if is_void:
                    raw = contract.vendor_ext.get("invalid_reason") or contract.status
                    reason = f"invalid:{raw}"
                excluded.append({
                    "contract_no": contract.contract_no,
                    "currency": contract.currency,
                    "amount": contract.amount,
                    "reason": reason,
                    "duplicate_of": contract.duplicate_of,
                })
        elif contract.amount is not None:
            valid[contract.currency] = valid.get(contract.currency, 0.0) \
                + float(contract.amount)
    return valid, excluded


class OALedgerSource:
    """Offline OA xlsx ledger implementing ``pdl.ports.ContractSource``."""

    def __init__(
        self,
        path: Optional[Union[str, Path]] = None,
        *,
        columns: Optional[dict[str, str]] = None,
        currency: str = DEFAULT_CURRENCY,
    ) -> None:
        self.path = Path(path) if path is not None else DEFAULT_LEDGER_PATH
        self.columns = {**DEFAULT_COLUMNS, **(columns or {})}
        self.currency = currency
        self._df: Any = None
        self._df_key: Optional[tuple[str, int]] = None
        self._observed_at: Optional[str] = None

    # ------------------------------------------------------------------ #
    # internal IO
    # ------------------------------------------------------------------ #
    def _require_file(self) -> None:
        if not self.path.exists():
            # Name only in the error text; full path stays out of messages.
            raise SourceUnavailable(
                f"OA ledger file is unavailable: {self.path.name} "
                "(offline export missing; refusing to return an empty result)")

    def _load(self):
        """Read (and cache by mtime) the ledger dataframe."""
        self._require_file()
        try:
            import pandas as pd
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise SourceUnavailable(
                "pandas/openpyxl are required to read the OA ledger "
                "(install with `pip install pandas openpyxl`)") from exc
        stat = self.path.stat()
        key = (str(self.path), stat.st_mtime_ns)
        if self._df is None or self._df_key != key:
            try:
                df = pd.read_excel(self.path)
            except Exception as exc:
                raise SourceUnavailable(
                    f"OA ledger {self.path.name} could not be parsed: "
                    f"{type(exc).__name__}") from exc
            self._df = df
            self._df_key = key
            self._observed_at = datetime.fromtimestamp(
                stat.st_mtime, tz=SHANGHAI_TZ).isoformat(timespec="seconds")
        return self._df

    def _col(self, key: str) -> Optional[str]:
        name = self.columns.get(key)
        return name if name is not None and name in self._df.columns else None

    def _recall_mask(self, needle: str):
        """Boolean mask + per-row matched source columns for the three names."""
        import pandas as pd
        df = self._df
        normalized_needle = normalize_company_name(needle)
        mask = pd.Series(False, index=df.index)
        matched_per_row: dict[Any, list[str]] = {}
        for key in CUSTOMER_RECALL_COLUMNS:
            col = self._col(key)
            if col is None:
                continue
            normalized = df[col].map(
                lambda v: normalize_company_name(str(v))
                if pd.notna(v) and str(v).strip() else "")
            hit = normalized.map(
                lambda v: bool(v) and normalized_needle in v)
            for idx in df.index[hit]:
                matched_per_row.setdefault(idx, []).append(col)
            mask |= hit
        return mask, matched_per_row

    # ------------------------------------------------------------------ #
    # ContractSource port
    # ------------------------------------------------------------------ #
    def enumerate_contracts(
        self, client: Union[CustomerEntity, str]
    ) -> Iterable[Contract]:
        ref = client.canonical_name if isinstance(client, CustomerEntity) else str(client)
        df = self._load()
        mask, matched_per_row = self._recall_mask(ref)
        rows = df[mask]

        # Repeated contract numbers within the recall set: keep the first
        # occurrence as unique, flag later ones as duplicate_of that number.
        seen_numbers: set[str] = set()

        for idx, row in rows.iterrows():
            record = {k: _clean(v) for k, v in row.to_dict().items()}

            def cell(key: str) -> Any:
                col = self._col(key)
                return record.get(col) if col else None

            contract_no = _text(cell("contract_no")) or f"<missing-no-row-{idx}>"
            original_no = _text(cell("original_contract_no"))
            invalid_reason = _text(cell("invalid_reason"))
            archive_status = _text(cell("archive_status"))

            if invalid_reason:
                status = "无效"
            elif archive_status:
                status = archive_status
            else:
                status = "未归档"

            buyer = _text(cell("customer_browse")) or _text(cell("customer_name")) or ""
            seller = _text(cell("seller")) or _text(cell("seller_branch")) or ""
            end_user = _text(cell("end_user")) or ""
            amount = _to_amount(cell("amount"))

            if original_no:
                dedup_status = DedupStatus.DUPLICATE_OF
                duplicate_of = original_no
            elif contract_no in seen_numbers:
                dedup_status = DedupStatus.DUPLICATE_OF
                duplicate_of = contract_no
            else:
                dedup_status = DedupStatus.UNIQUE
                duplicate_of = None
            seen_numbers.add(contract_no)

            name = self._compose_name(record)

            vendor_ext: dict[str, Any] = dict(record)
            vendor_ext["matched_columns"] = list(matched_per_row.get(idx, []))
            vendor_ext["invalid_reason"] = invalid_reason
            vendor_ext["original_contract_no"] = original_no
            product = _text(cell("product_category"))
            if product:
                vendor_ext["product_category"] = product

            yield Contract(
                contract_no=contract_no,
                name=name,
                buyer=buyer,
                seller=seller,
                end_user=end_user,
                amount=amount,
                currency=self.currency,
                status=status,
                service_start=_text(cell("service_start")),
                service_end=_text(cell("service_end")),
                dedup_status=dedup_status,
                duplicate_of=duplicate_of,
                evidence=Evidenced(
                    grade=EvidenceGrade.VERIFIED,
                    source=SOURCE_ID,
                    observed_at=self._observed_at,
                    note=f"OA export row; matched on "
                         f"{','.join(matched_per_row.get(idx, [])) or 'no-column'}",
                ),
                vendor_ext=vendor_ext,
            )

    def resolve_candidates(self, customer_ref: str) -> list[CustomerEntity]:
        """Basic slice-3 resolution: distinct normalized names behind the recall.

        All three recall columns are scanned; surface forms that normalize to
        the same key are merged into one candidate (canonical = most frequent
        surface form). Gate0 seller-whitelist disambiguation arrives in the
        identity slice; every candidate is therefore tentatively marked
        ``resolved`` as agreed for this slice.
        """
        self._load()
        mask, _ = self._recall_mask(customer_ref)
        rows = self._df[mask]

        groups: dict[str, dict[str, Any]] = {}
        for key in CUSTOMER_RECALL_COLUMNS:
            col = self._col(key)
            if col is None:
                continue
            for raw in rows[col].tolist():
                text = _text(raw)
                if not text:
                    continue
                norm = normalize_company_name(text)
                group = groups.setdefault(
                    norm, {"surfaces": {}, "sources": set()})
                group["surfaces"][text] = group["surfaces"].get(text, 0) + 1
                group["sources"].add(col)

        candidates: list[CustomerEntity] = []
        for norm, group in groups.items():
            surfaces = sorted(group["surfaces"],
                              key=lambda s: (-group["surfaces"][s], s))
            canonical = surfaces[0]
            candidates.append(CustomerEntity(
                canonical_name=canonical,
                aliases=[s for s in surfaces if s != canonical],
                resolve_state=ResolveState.RESOLVED,
                evidence=Evidenced(
                    grade=EvidenceGrade.VERIFIED,
                    source=SOURCE_ID,
                    observed_at=self._observed_at,
                    note=f"recalled from columns: {','.join(sorted(group['sources']))}",
                ),
            ))
        candidates.sort(key=lambda c: c.canonical_name)
        return candidates

    def snapshot_proof(self) -> FetchProof:
        """Offline full-file proof: existence, mtime, size; never page-capped."""
        self._require_file()
        stat = self.path.stat()
        if self._df is None:
            self._load()
        row_count = int(len(self._df.index))
        return FetchProof(
            source=SOURCE_ID,
            source_id=SOURCE_ID,
            fetched_at=self._observed_at or datetime.fromtimestamp(
                stat.st_mtime, tz=SHANGHAI_TZ).isoformat(timespec="seconds"),
            page_capped=False,          # full offline export, not a page
            last_page_size=row_count,
            page_size=row_count,
            has_next_explicit=False,
            uri=str(self.path),
        )

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #
    def _compose_name(self, record: dict[str, Any]) -> str:
        parts = [
            record.get(self.columns["opportunity"]),
            record.get(self.columns["template_category"]),
        ]
        joined = "·".join(str(p).strip() for p in parts
                          if p is not None and str(p).strip())
        return joined or _text(record.get(self.columns["contract_no"])) \
            or "未命名合同"
