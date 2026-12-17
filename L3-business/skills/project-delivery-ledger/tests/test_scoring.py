"""T-09/T-09b/T-09c/T-16: scoring mechanism, pure, exact only via high-confidence key."""
import pytest

from pdl import enums, scoring
from pdl.scoring import LinkSignals

STRONG = LinkSignals(
    end_user_equal=True, year_equal=True, product_overlap=1.0, name_similarity=1.0,
)


def test_t09_high_score_without_key_is_never_exact():
    score = scoring.score_link(STRONG)
    assert score >= 0.99
    assert scoring.bucket(0.99) != "exact"
    assert scoring.bucket(0.99) in {"fuzzy", "none"}
    assert scoring.bucket(0.99) == "fuzzy"


def test_t09b_key_hit_with_verified_passes_exact_gate():
    assert scoring.key_hit_exact(contract_no_hit=True, verified=True) is True


def test_t09c_key_hit_but_inferred_grade_is_not_exact():
    assert scoring.key_hit_exact(contract_no_hit=True, verified=False) is False
    assert scoring.key_hit_exact(contract_no_hit=False, verified=True) is False
    # When exact gate fails on evidence grade, the pair falls back to bucket.
    s = scoring.score_link(STRONG)
    assert scoring.bucket(s) == "fuzzy"


def test_t16_score_link_is_idempotent():
    signals = LinkSignals(False, False, 0.2, 0.3)
    first = scoring.score_link(signals)
    second = scoring.score_link(
        LinkSignals(False, False, 0.2, 0.3),
        weights=scoring.DEFAULT_WEIGHTS,
    )
    assert first == second
    for _ in range(5):
        assert scoring.score_link(signals) == first
    assert scoring.bucket(first) == scoring.bucket(first)


def test_threshold_boundaries():
    # Exactly at confirm threshold => fuzzy; exactly at reject threshold => fuzzy? No:
    # score < t_reject => none; t_reject <= score => fuzzy (inclusive upper? see spec)
    assert scoring.bucket(0.85) == "fuzzy"
    assert scoring.bucket(0.55) == "fuzzy"
    assert scoring.bucket(0.549999) == "none"
    assert scoring.bucket(0.849999) == "fuzzy"
    assert scoring.bucket(1.0) == "fuzzy"  # never exact even at 1.0


def test_custom_weights_injected_are_used_and_normalized():
    signals = LinkSignals(True, True, 0.0, 0.0)
    # Vendor-neutral default gives positive weight to booleans.
    base = scoring.score_link(signals)
    shifted = scoring.score_link(
        signals,
        weights=scoring.LinkWeights(
            end_user_equal=0.8, year_equal=0.2, product_overlap=0.0, name_similarity=0.0,
        ),
    )
    assert shifted == pytest.approx(1.0)
    # Invalid weight names are rejected rather than silently vendor-locked.
    with pytest.raises(ValueError):
        scoring.LinkWeights(end_user_equal=2.0)
    with pytest.raises(ValueError):
        scoring.LinkWeights(end_user_equal=-0.1)


def test_product_overlap_and_similarity_clamped():
    signals = LinkSignals(True, True, product_overlap=2.0, name_similarity=-1.0)
    val = scoring.score_link(signals)
    assert 0.0 <= val <= 1.0
    signals2 = LinkSignals(False, False, 0.5, 0.5)
    val2 = scoring.score_link(signals2)
    assert 0.0 <= val2 <= 1.0


def test_bucket_custom_thresholds():
    assert scoring.bucket(0.7, t_confirm=0.9, t_reject=0.6) == "fuzzy"
    assert scoring.bucket(0.5, t_confirm=0.9, t_reject=0.6) == "none"
