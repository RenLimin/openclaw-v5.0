"""Slice 11: ``cdi.use_cpr`` three-state feature flag (default OFF).

OFF    CDI keeps its current path; the CPR bridge is never invoked.
SHADOW CDI keeps its path; CPR runs out-of-band and emits a comparison diff.
       Shadow failure must never block CDI delivery.
ON     CDI consumes the CPR ledger. Frozen in this slice: ON requires owner
       second confirmation AND a zeroed shadow diff (ensure_cutover_authorized).

Precedence: env ``CPR_USE_CPR`` > config['cdi']['use_cpr'] > OFF.
"""
from __future__ import annotations

import os
from enum import Enum
from typing import Any, Mapping, Optional


class UseCPRMode(str, Enum):
    OFF = "off"
    SHADOW = "shadow"
    ON = "on"


_ENV_KEY = "CPR_USE_CPR"
_TRUE_TOKENS = frozenset({"on", "true", "1", "yes"})
_FALSE_TOKENS = frozenset({"off", "false", "0", "no"})
_SHADOW_TOKENS = frozenset({"shadow", "shadow_mode", "dry_run", "dry-run"})


class CutoverNotAuthorized(RuntimeError):
    """ON requested before owner sign-off and a clean shadow run."""

def parse_use_cpr(value: Any) -> UseCPRMode:
    """Lenient parse, fail-closed on unknown tokens (never silently OFF)."""
    if isinstance(value, UseCPRMode):
        return value
    if isinstance(value, bool):
        return UseCPRMode.ON if value else UseCPRMode.OFF
    if isinstance(value, int):
        if value == 1:
            return UseCPRMode.ON
        if value == 0:
            return UseCPRMode.OFF
        raise ValueError(f"cdi.use_cpr invalid integer value: {value!r}")
    if value is None:
        raise ValueError("cdi.use_cpr value is None (use 'off' explicitly)")
    token = str(value).strip().lower()
    if token in _FALSE_TOKENS:
        return UseCPRMode.OFF
    if token in _SHADOW_TOKENS:
        return UseCPRMode.SHADOW
    if token in _TRUE_TOKENS:
        return UseCPRMode.ON
    raise ValueError(
        f"cdi.use_cpr invalid value {value!r}; expected one of "
        "off/false/0 | shadow | on/true/1")


def load_mode(
    config: Optional[Mapping[str, Any]] = None,
    env: Optional[Mapping[str, str]] = None,
) -> UseCPRMode:
    """Resolve mode: env CPR_USE_CPR > config['cdi']['use_cpr'] > OFF.

    ``env`` is injectable for tests; a present-but-empty env var falls through.
    """
    environ: Mapping[str, str] = os.environ if env is None else env
    raw = environ.get(_ENV_KEY)
    if raw is not None and str(raw).strip():
        return parse_use_cpr(raw)
    if config:
        cdi_cfg = config.get("cdi")
        if isinstance(cdi_cfg, Mapping) and "use_cpr" in cdi_cfg:
            return parse_use_cpr(cdi_cfg["use_cpr"])
    return UseCPRMode.OFF


def ensure_cutover_authorized(mode: UseCPRMode, authorized: bool = False) -> None:
    """OFF/SHADOW pass through; ON is frozen until explicitly authorized.

    Flipping ON requires (1) owner second confirmation and (2) a shadow run
    with zero diff. A later slice passes ``authorized=True`` after both.
    """
    mode = parse_use_cpr(mode)
    if mode is UseCPRMode.ON and not authorized:
        raise CutoverNotAuthorized(
            "cdi.use_cpr=on is not authorized: cutover requires owner second "
            "confirmation AND a shadow run with zero diff (only_in_cpr / "
            "only_in_baseline / field_mismatches all empty). Keep the flag at "
            "'off' or 'shadow' until both conditions are met.")
