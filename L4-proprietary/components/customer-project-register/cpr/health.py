"""CPR health/entry probe — registry-visible smoke (offline, deterministic)."""
from __future__ import annotations

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[4]
PDL = _REPO / "L3-business" / "skills" / "project-delivery-ledger"


def _import_paths() -> None:
    if str(PDL) not in sys.path:
        sys.path.insert(0, str(PDL))
    here = str(Path(__file__).resolve().parents[1])
    if here not in sys.path:
        sys.path.insert(0, here)


def smoke() -> tuple[int, str]:
    """Return (exit_code, message). Exit 0 only when core imports + defaults hold."""
    try:
        _import_paths()
        from cpr.feature_flag import UseCPRMode, load_mode  # noqa: F401
        from cpr.adapters import OALedgerSource, ReplayTransport  # noqa: F401
        mode = load_mode(None, None)
        if mode is not UseCPRMode.OFF:
            return 1, f"default mode must be OFF, got {mode}"
        return 0, f"CPR health OK (default mode {mode.value})"
    except Exception as exc:  # pragma: no cover
        return 1, f"CPR health FAILED: {type(exc).__name__}: {exc}"


if __name__ == "__main__":
    code, msg = smoke()
    print(msg)
    raise SystemExit(code)
