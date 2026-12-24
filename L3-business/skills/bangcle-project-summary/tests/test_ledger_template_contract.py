#!/usr/bin/env python3
"""Ledger 模板信封闸门回归（D-09 关键路径），契约路径缺失时 skip。"""
import datetime
import re
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL_DIR / "assets" / "delivery-ledger-template.md"


def _instantiate(dest: Path, customer: str = "测试客户") -> Path:
    text = TEMPLATE.read_text(encoding="utf-8")
    today = datetime.date.today().isoformat()
    text = text.replace("YYYY-MM-DD", today).replace("【客户全称】", customer)
    dest.write_text(text, encoding="utf-8")
    return dest


class TestTemplateContract:
    def test_template_contains_envelope_sections(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        assert "> 生成时间：" in text and "契约版本" in text and "归属" in text
        assert re.search(r"^##\s*0?\.?\s*溯源链", text, re.M)
        assert re.search(r"^##.*质量信号", text, re.M)
        assert "【已验证 YYYY-MM-DD|" in text

    def test_ledger_has_13_columns(self):
        """Ledger 模板必须保留标准 13 列（P2/SKILL Schema）。"""
        from summary_lib import LEDGER_COLUMNS
        text = TEMPLATE.read_text(encoding="utf-8")
        header = next(l for l in text.splitlines() if l.startswith("| 序号"))
        cells = [c.strip() for c in header.strip("|").split("|")]
        assert cells == LEDGER_COLUMNS, f"13 列漂移：{cells}"

    def test_instantiated_passes_contract(self, tmp_path, contract_checker):
        inst = _instantiate(tmp_path / "ledger.md")
        r = subprocess.run([sys.executable, str(contract_checker), str(inst)],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, f"期望 PASS，实际 {r.returncode}\n{r.stdout}"
        assert "结果: PASS" in r.stdout

    def test_placeholder_must_block(self, tmp_path, contract_checker):
        raw = tmp_path / "raw.md"
        raw.write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
        r = subprocess.run([sys.executable, str(contract_checker), str(raw)],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 1, "未实例化占位模板应 BLOCK"
