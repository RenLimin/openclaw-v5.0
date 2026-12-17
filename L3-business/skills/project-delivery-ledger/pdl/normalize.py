"""PDL §6 vendor-neutral string normalization (pure functions).

Defaults contain NO vendor samples. The contract-number pattern ships as
None: L4 must inject it explicitly; when None, nothing is extracted.
"""
from __future__ import annotations

import re
from typing import Optional

# Longest suffixes first so 股份有限公司 is stripped before 有限公司.
_COMPANY_SUFFIXES = (
    "股份有限公司",
    "有限责任公司",
    "有限公司",
)

_FULLWIDTH_PUNCT = {
    "（": "(",
    "）": ")",
    "【": "[",
    "】": "]",
    "，": ",",
    "。": ".",
    "：": ":",
    "；": ";",
    "！": "!",
    "？": "?",
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
    "　": " ",
}


def normalize_text(text: str) -> str:
    """Lowercase, fold full-width ASCII/brackets to half-width, collapse spaces."""
    out_chars = []
    for ch in text:
        code = ord(ch)
        if 0xFF01 <= code <= 0xFF5E:
            out_chars.append(chr(code - 0xFEE0))
        elif code == 0x3000:
            out_chars.append(" ")
        else:
            out_chars.append(_FULLWIDTH_PUNCT.get(ch, ch))
    folded = "".join(out_chars).lower()
    return re.sub(r"\s+", " ", folded).strip()


def strip_company_suffix(name: str) -> str:
    """Strip common Chinese corporate suffixes once (input assumed normalized)."""
    text = name.strip()
    for suffix in _COMPANY_SUFFIXES:
        if text.endswith(suffix):
            return text[: -len(suffix)].strip()
    return text


def normalize_company_name(name: str) -> str:
    """Normalize then strip corporate suffix."""
    return strip_company_suffix(normalize_text(name))


def extract_contract_no(text: str, pattern: Optional[str] = None) -> Optional[str]:
    """Extract a contract number via an explicitly injected regex.

    Default ``pattern=None`` => no extraction (vendor-neutral default, C6).
    Returns None when nothing matches or the pattern is invalid.
    """
    if pattern is None:
        return None
    try:
        match = re.search(pattern, text)
    except re.error:
        return None
    return match.group(0) if match else None
