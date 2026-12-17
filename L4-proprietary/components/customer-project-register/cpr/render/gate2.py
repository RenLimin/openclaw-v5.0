"""Gate2 — external sign-off gate (slice 8).

Only audience=external is mandatory; internal may be configured to skip
(approved=True with a recorded skip event). gate0/gate1 are never skippable:
their pass state plus S5_READY are re-checked here, and validate_ledger is
re-run as the final zero-ERROR check before external release.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Optional

from pdl.invariants import validate_ledger

from ..engine import SHANGHAI_TZ, S5_READY


@dataclass
class Gate2Decision:
    approved: bool
    reason: str
    skip_reason: Optional[str] = None
    error_codes: list[str] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)


def gate2_sign(ledger, audience: str, config: Optional[dict] = None, *,
               clock: Optional[Callable[[], datetime]] = None) -> Gate2Decision:
    config = config or {}
    now = (clock or (lambda: datetime.now(tz=SHANGHAI_TZ)))()
    at = now.isoformat(timespec="seconds")

    if audience == "internal" and config.get("skip"):
        reason = str(config.get("skip_reason",
                                "internal audience: gate2 skipped by config"))
        return Gate2Decision(
            approved=True, reason="gate2 skipped (internal)", skip_reason=reason,
            events=[{"seq": 1, "at": at, "kind": "gate2_skip",
                     "audience": audience, "skip_reason": reason}])

    # gate0/gate1 never skippable; S5_READY required.
    if not config.get("gate0_passed", False):
        return Gate2Decision(False, "gate0 未通过：实体消歧未确认，禁止签发")
    if not config.get("gate1_passed", False):
        return Gate2Decision(False, "gate1 未通过：fuzzy 链接未人工裁决，禁止签发")
    if config.get("state") != S5_READY:
        return Gate2Decision(
            False, f"状态非 S5_READY（当前 {config.get('state')!r}），禁止签发")

    # Final zero-ERROR re-validation (fail-closed).
    report = validate_ledger(ledger, now=now)
    codes = report.codes("error")
    if codes:
        return Gate2Decision(
            False, f"validate_ledger 存在 ERROR：{', '.join(codes)}",
            error_codes=codes,
            events=[{"seq": 1, "at": at, "kind": "gate2_reject",
                     "audience": audience, "error_codes": codes}])
    return Gate2Decision(
        True, "S5_READY + gate0/gate1 通过 + validate 零 ERROR",
        events=[{"seq": 1, "at": at, "kind": "gate2_approve",
                 "audience": audience}])
