"""T-16 + §6: vendor-neutral string normalization; contract-no pattern injected only."""
import pytest

from pdl import normalize


def test_company_suffix_stripping():
    assert normalize.strip_company_suffix("xx有限公司") == "xx"
    assert normalize.strip_company_suffix("xx股份有限公司") == "xx"
    assert normalize.strip_company_suffix("xx有限责任公司") == "xx"
    assert normalize.strip_company_suffix("acme") == "acme"
    # Suffix stripping is applied after width/bracket normalization consistently.
    assert normalize.normalize_company_name("ＡＢＣ有限公司") == "abc"


def test_full_half_width_bracket_normalization():
    assert normalize.normalize_text("xx（北京）") == normalize.normalize_text("xx(北京)")
    assert normalize.normalize_text("ＡＢＣ　１２３") == "abc 123"
    assert normalize.normalize_text("  a  b ") == "a b"


def test_normalize_company_name_equivalence():
    assert normalize.normalize_company_name("xx（北京）有限公司") == "xx(北京)"
    assert normalize.normalize_company_name("xx(北京)有限公司") == "xx(北京)"


def test_extract_contract_no_default_none_does_not_extract():
    # Default pattern MUST be None: no built-in vendor sample whatsoever.
    assert normalize.extract_contract_no("anything XSZS123-4 here") is None
    assert normalize.extract_contract_no("plain text", pattern=None) is None


def test_extract_contract_no_injected_pattern():
    # L4 injects the pattern explicitly (e.g. a vendor code); L3 ships no default.
    text = "合同编号 XSZS-2026-001 已归档"
    assert normalize.extract_contract_no(text, pattern=r"XSZS[0-9A-Za-z-]+") == "XSZS-2026-001"
    assert normalize.extract_contract_no("no number here", pattern=r"XSZS[0-9A-Za-z-]+") is None


def test_extract_contract_no_invalid_pattern_returns_none():
    assert normalize.extract_contract_no("abc", pattern="(") is None
