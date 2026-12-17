"""CPR slice 8 — L4 rendering + gate2 sign-off.

- md_p2: P2 project-answer-spec report (envelope F1-F5), local only.
- xlsx: 3-sheet delivery workbook.
- check: fail-closed wiring to L2 check_answer_contract.py.
- gate2: external sign-off gate (internal may be configured to skip;
  gate0/gate1 are never skippable and are checked here again).
"""
from .check import check_report
from .gate2 import Gate2Decision, gate2_sign
from .md_p2 import render_ledger_md
from .xlsx import render_ledger_xlsx

__all__ = [
    "check_report", "Gate2Decision", "gate2_sign",
    "render_ledger_md", "render_ledger_xlsx",
]
