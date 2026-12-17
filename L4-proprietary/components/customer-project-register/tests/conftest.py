"""Test bootstrap: expose PDL skill + CPR component root on sys.path."""
from __future__ import annotations

import pathlib
import sys

_COMPONENT_ROOT = pathlib.Path(__file__).resolve().parents[1]
_WORKSPACE_ROOT = _COMPONENT_ROOT.parents[2]
_PDL_SKILL = _WORKSPACE_ROOT / "L3-business" / "skills" / "project-delivery-ledger"
for _p in (str(_COMPONENT_ROOT), str(_PDL_SKILL)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def pytest_configure(config):
    config.addinivalue_line("markers", "live: real OA ledger smoke test (opt-in)")
