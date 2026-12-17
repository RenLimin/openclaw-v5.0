"""Fail-closed wiring to L2 check_answer_contract.py (slice 8, local only).

The rendered report MUST pass the L2 answer-contract checker; a missing
tool or a non-zero exit blocks delivery — never silently ignored. The tool
path is injectable for tests (fake scripts simulating exit 0/1).
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional, Tuple

_COMPONENT_ROOT = Path(__file__).resolve().parents[2]
_WORKSPACE_ROOT = _COMPONENT_ROOT.parents[2]
DEFAULT_TOOL_PATH = (_WORKSPACE_ROOT / "L2-infra" / "prompts" / "tools"
                     / "check_answer_contract.py")


def check_report(report_md: str,
                 tool_path: Optional[os.PathLike] = None
                 ) -> Tuple[bool, str]:
    """Write report to a temp file and run check_answer_contract.py.

    Returns (ok, output). ok is True only when the tool exists AND exits 0.
    """
    tool = Path(tool_path) if tool_path else DEFAULT_TOOL_PATH
    if not tool.exists():
        return False, (f"check_answer_contract 工具不存在：{tool}；"
                       "交付阻断（fail-closed，禁止静默跳过）")
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8",
                                     delete=False) as fh:
        fh.write(report_md)
        tmp_path = fh.name
    try:
        try:
            proc = subprocess.run([sys.executable, str(tool), tmp_path],
                                  capture_output=True, text=True)
        except OSError as exc:  # interpreter/tool not executable
            return False, f"check_answer_contract 调用失败：{exc}；交付阻断"
        output = proc.stdout + proc.stderr
        if proc.returncode != 0:
            return False, (f"check_answer_contract 退出码 {proc.returncode}"
                           "（阻断交付）\n" + output)
        return True, output
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
