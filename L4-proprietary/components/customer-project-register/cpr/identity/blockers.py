"""CPR identity blocking (slice 5) — deterministic candidate partitioning.

Dedupe-style "prefix block + region token": names that could denote the
same entity share one block so the resolver compares only within a block.
Block keys depend solely on the normalized name, never on input order.
The block is region prefix + family marker + two distinguishing chars, so
both Chengdu companies share a block while Hefei/Hubei do not.
"""
from __future__ import annotations

import re
from collections import OrderedDict

from pdl.normalize import normalize_company_name

FAMILY_MARKER = "梆梆"
_DISTINGUISH_CHARS = 2
_NON_TOKEN = re.compile(r"[^\u4e00-\u9fff0-9a-z]+")


def block_key(name: str) -> str:
    """Deterministic block key for one candidate surface name."""
    normalized = normalize_company_name(name)
    idx = normalized.find(FAMILY_MARKER)
    if idx < 0:
        return _NON_TOKEN.sub("", normalized) or normalized
    end = idx + len(FAMILY_MARKER) + _DISTINGUISH_CHARS
    return _NON_TOKEN.sub("", normalized[:end])


def build_blocks(candidate_names: list[str]) -> "OrderedDict[str, list[str]]":
    """Partition names into sorted deterministic blocks; each name once."""
    blocks: dict[str, set[str]] = {}
    for name in candidate_names:
        blocks.setdefault(block_key(name), set()).add(name)
    return OrderedDict((k, sorted(blocks[k])) for k in sorted(blocks))
