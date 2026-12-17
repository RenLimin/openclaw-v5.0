"""PDL §5 fuzzy link scoring — mechanism only, no vendor weight tables, no LLM.

Pure functions: same inputs always give same outputs. ``bucket`` can only ever
return ``fuzzy``/``none`` (review C10): a high score alone NEVER produces
``exact``. ``exact`` comes exclusively from the high-confidence key path,
expressed by :func:`key_hit_exact`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .enums import LinkConfidence


@dataclass(frozen=True)
class LinkSignals:
    end_user_equal: bool
    year_equal: bool
    product_overlap: float  # 0..1
    name_similarity: float  # 0..1


@dataclass(frozen=True)
class LinkWeights:
    """Injected weights. Mechanism ships neutral defaults; L4 injects values."""

    end_user_equal: float = 0.30
    year_equal: float = 0.20
    product_overlap: float = 0.25
    name_similarity: float = 0.25

    def __post_init__(self) -> None:
        for name in (
            "end_user_equal",
            "year_equal",
            "product_overlap",
            "name_similarity",
        ):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not 0.0 <= float(value) <= 1.0:
                raise ValueError(f"weight {name} must be within [0, 1], got {value!r}")


DEFAULT_WEIGHTS = LinkWeights()


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def score_link(signals: LinkSignals, weights: Optional[LinkWeights] = None) -> float:
    """Return deterministic 0..1 link score. Never calls out / never uses an LLM."""
    w = weights if weights is not None else DEFAULT_WEIGHTS
    total = w.end_user_equal + w.year_equal + w.product_overlap + w.name_similarity
    raw = (
        w.end_user_equal * (1.0 if signals.end_user_equal else 0.0)
        + w.year_equal * (1.0 if signals.year_equal else 0.0)
        + w.product_overlap * _clamp01(signals.product_overlap)
        + w.name_similarity * _clamp01(signals.name_similarity)
    )
    if total <= 0:
        return 0.0
    return _clamp01(raw / total)


def bucket(
    score: float,
    t_confirm: float = 0.85,
    t_reject: float = 0.55,
) -> str:
    """Bucket a keyless pair. Returns ONLY ``fuzzy`` or ``none`` (never exact).

    ``score >= t_reject`` => fuzzy (human gate1 required); below => none.
    ``t_confirm`` marks the strong-fuzzy band but the label stays fuzzy; exact
    is impossible here by construction (PDL-REQ-09 / review C10).
    """
    score = _clamp01(score)
    if score >= t_reject:
        return LinkConfidence.FUZZY.value
    return LinkConfidence.NONE.value


def key_hit_exact(contract_no_hit: bool, verified: bool) -> bool:
    """The ONLY gate to ``exact``: high-confidence contract-no key hit AND
    verified evidence. A high score can never enter this path."""
    return bool(contract_no_hit) and bool(verified)
