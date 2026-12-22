"""Tests for pool_aggregate correlation-based selection and deduplication."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards.autoalpha.pca_qd import true_similarity
from quantcards.qualification.pool_aggregator import (
    AggregationReport,
    PoolCandidate,
    fast_true_similarity,
    qualifies_sharpe_improvement,
    select_diverse_alpha_pool,
)


def test_qualifies_sharpe_improvement_positive():
    """Candidate must improve strictly by more than 20% when existing Sharpe is positive."""
    # exactly 20% improvement -> False
    assert not qualifies_sharpe_improvement(1.20, 1.0)
    # strictly more than 20% -> True
    assert qualifies_sharpe_improvement(1.21, 1.0)
    # less than 20% -> False
    assert not qualifies_sharpe_improvement(1.15, 1.0)
    # lower Sharpe -> False
    assert not qualifies_sharpe_improvement(0.8, 1.0)


def test_qualifies_sharpe_improvement_zero_and_negative():
    """Zero and negative existing Sharpe values follow the documented policy."""
    # Existing Sharpe = 0.0: candidate must be strictly positive
    assert qualifies_sharpe_improvement(0.01, 0.0)
    assert not qualifies_sharpe_improvement(0.0, 0.0)
    assert not qualifies_sharpe_improvement(-0.1, 0.0)

    # Existing Sharpe < 0.0: candidate must be strictly higher and positive
    assert qualifies_sharpe_improvement(0.1, -0.5)
    # Candidate higher but still negative -> False
    assert not qualifies_sharpe_improvement(-0.2, -0.5)
    # Candidate non-positive -> False
    assert not qualifies_sharpe_improvement(0.0, -0.5)


def test_qualifies_sharpe_improvement_invalid_sharpe():
    """Missing, NaN, and infinite Sharpe values return False."""
    assert not qualifies_sharpe_improvement(float("nan"), 1.0)
    assert not qualifies_sharpe_improvement(1.5, float("nan"))
    assert not qualifies_sharpe_improvement(float("inf"), 1.0)
    assert not qualifies_sharpe_improvement(1.5, float("inf"))
    assert not qualifies_sharpe_improvement(float("-inf"), 1.0)


def test_fast_true_similarity_numerical_equivalence():
    """fast_true_similarity must match true_similarity within floating point precision."""
    np.random.seed(42)
    df_a = pd.DataFrame(np.random.randn(200, 20))
    df_b = pd.DataFrame(np.random.randn(200, 20))
    # Inject missing values
    df_a.iloc[0:10, 0:3] = np.nan
    df_b.iloc[5:15, 2:5] = np.nan

    sim_orig = true_similarity(df_a, df_b)
    sim_fast = fast_true_similarity(df_a, df_b)
    assert np.isfinite(sim_orig)
    assert np.isclose(sim_orig, sim_fast, atol=1e-12)


def test_two_alphas_below_threshold_retained():
    """Two alphas with correlation below 0.70 are both retained."""
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=1.5)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=1.4)

    def mock_corr(x, y):
        return 0.69

    retained, report = select_diverse_alpha_pool(
        [c1, c2], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 2
    assert [c.alpha_id for c in retained] == ["a1", "a2"]
    assert report.correlation_rejections_count == 0


def test_two_alphas_exactly_threshold_trigger_high_correlation():
    """Two alphas with correlation exactly 0.70 trigger the high-correlation rule."""
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=1.5)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=1.6)  # 1.6 < 1.2 * 1.5 = 1.8

    def mock_corr(x, y):
        return 0.70  # Exactly at threshold

    retained, report = select_diverse_alpha_pool(
        [c1, c2], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a1"
    assert report.correlation_rejections_count == 1
    assert report.rejections[0]["candidate_id"] == "a2"
    assert report.rejections[0]["reason"] == "HIGH_CORRELATION_INSUFFICIENT_SHARPE_IMPROVEMENT"


def test_insufficient_sharpe_improvement_rejected():
    """Candidate with less than 20% IS Sharpe improvement is rejected."""
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=2.0)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=2.35)  # +17.5% (< 20%)

    def mock_corr(x, y):
        return 0.85

    retained, report = select_diverse_alpha_pool(
        [c1, c2], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a1"
    assert report.correlation_rejections_count == 1
    assert report.replacements_count == 0


def test_strictly_more_than_20_percent_improvement_replaces_existing():
    """Candidate with strictly more than 20% IS Sharpe improvement replaces correlated alpha."""
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=2.0)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=2.50)  # +25% (> 20%)

    def mock_corr(x, y):
        return 0.85

    retained, report = select_diverse_alpha_pool(
        [c1, c2], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a2"
    assert report.replacements_count == 1
    assert report.replacements[0]["replaced_id"] == "a1"
    assert report.replacements[0]["candidate_id"] == "a2"


def test_multiple_conflicts_must_beat_all_conflicting_alphas():
    """Candidate correlated with multiple retained alphas must satisfy improvement against every conflicting alpha."""
    # a1 (sharpe 2.0) and a2 (sharpe 3.0) are uncorrelated with each other
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=2.0)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=3.0)
    # c3 is correlated with both a1 and a2
    c3 = PoolCandidate(alpha_id="a3", expression="expr3", is_sharpe=2.6)

    def mock_corr(x, y):
        ids = {x.alpha_id, y.alpha_id}
        if ids == {"a1", "a2"}:
            return 0.10
        if ids == {"a1", "a3"}:
            return 0.80
        if ids == {"a2", "a3"}:
            return 0.75
        return 0.0

    # c3 beats a1 (2.6 > 1.2 * 2.0 = 2.4), but NOT a2 (2.6 < 1.2 * 3.0 = 3.6)
    # Therefore, c3 MUST be rejected!
    retained, report = select_diverse_alpha_pool(
        [c1, c2, c3], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 2
    assert {c.alpha_id for c in retained} == {"a1", "a2"}
    assert report.correlation_rejections_count == 1
    assert report.rejections[0]["candidate_id"] == "a3"

    # Now test when candidate beats BOTH conflicting alphas (e.g. Sharpe 3.7 > 3.6 and > 2.4)
    c3_super = PoolCandidate(alpha_id="a3", expression="expr3", is_sharpe=3.7)
    retained_super, report_super = select_diverse_alpha_pool(
        [c1, c2, c3_super], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained_super) == 1
    assert retained_super[0].alpha_id == "a3"
    assert report_super.replacements_count == 2
    assert {r["replaced_id"] for r in report_super.replacements} == {"a1", "a2"}


def test_zero_and_negative_sharpe_replacement():
    """Zero and negative Sharpe replacement behaves according to policy."""
    c_zero = PoolCandidate(alpha_id="a_zero", expression="expr_zero", is_sharpe=0.0)
    c_pos = PoolCandidate(alpha_id="a_pos", expression="expr_pos", is_sharpe=0.5)

    def mock_corr(x, y):
        return 0.80

    # Positive replaces zero
    retained, report = select_diverse_alpha_pool(
        [c_zero, c_pos], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a_pos"
    assert report.replacements_count == 1

    # Negative cannot replace negative even if higher (e.g. -0.2 vs -0.8)
    c_neg1 = PoolCandidate(alpha_id="a_neg1", expression="expr_neg1", is_sharpe=-0.8)
    c_neg2 = PoolCandidate(alpha_id="a_neg2", expression="expr_neg2", is_sharpe=-0.2)
    retained_neg, report_neg = select_diverse_alpha_pool(
        [c_neg1, c_neg2], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained_neg) == 1
    assert retained_neg[0].alpha_id == "a_neg1"
    assert report_neg.correlation_rejections_count == 1


def test_missing_and_invalid_sharpe_excluded():
    """Candidates with missing, NaN, or infinite Sharpe are excluded before correlation filtering."""
    c_valid = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=1.5)
    c_nan = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=float("nan"))
    c_inf = PoolCandidate(alpha_id="a3", expression="expr3", is_sharpe=float("inf"))

    def mock_corr(x, y):
        return 0.1

    retained, report = select_diverse_alpha_pool(
        [c_valid, c_nan, c_inf], corr_func=mock_corr, threshold=0.70
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a1"
    assert report.invalid_sharpe_count == 2


def test_missing_correlation_does_not_silently_pass():
    """Missing or NaN correlation does not assume zero and safely rejects candidate."""
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=2.0)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=2.5)

    def mock_corr_nan(x, y):
        return float("nan")

    retained, report = select_diverse_alpha_pool(
        [c1, c2], corr_func=mock_corr_nan, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a1"
    assert report.missing_corr_count == 1
    assert report.rejections[0]["candidate_id"] == "a2"
    assert "MISSING_CORRELATION" in report.rejections[0]["reason"]


def test_duplicate_expressions_handled_correctly():
    """Duplicate alpha expressions are deduplicated prior to filtering."""
    c1 = PoolCandidate(alpha_id="a1", expression="rank(close:mean)", is_sharpe=2.0)
    c2 = PoolCandidate(alpha_id="a2", expression="rank(close:mean)", is_sharpe=1.8)
    c3 = PoolCandidate(alpha_id="a3", expression="rank(volume:mean)", is_sharpe=1.5)

    def mock_corr(x, y):
        return 0.1

    retained, report = select_diverse_alpha_pool(
        [c1, c2, c3], corr_func=mock_corr, threshold=0.70, deduplicate=True
    )
    assert report.duplicates_removed == 1
    assert len(retained) == 2
    assert {c.expression for c in retained} == {"rank(close:mean)", "rank(volume:mean)"}


def test_final_retained_pool_satisfies_diversity_invariant():
    """The final retained pool must contain no pair with correlation >= threshold."""
    # Test random candidate pool
    np.random.seed(123)
    n = 20
    sharpes = np.random.uniform(0.5, 3.0, size=n)
    candidates = [
        PoolCandidate(alpha_id=f"alpha_{i}", expression=f"expr_{i}", is_sharpe=float(sharpes[i]))
        for i in range(n)
    ]

    # Symmetric correlation matrix
    corr_mat = np.random.uniform(0.1, 0.95, size=(n, n))
    corr_mat = (corr_mat + corr_mat.T) / 2.0
    np.fill_diagonal(corr_mat, 1.0)

    def mock_matrix_corr(x, y):
        idx_x = int(x.alpha_id.split("_")[1])
        idx_y = int(y.alpha_id.split("_")[1])
        return float(corr_mat[idx_x, idx_y])

    retained, report = select_diverse_alpha_pool(
        candidates, corr_func=mock_matrix_corr, threshold=0.70, sort_by_sharpe=True
    )

    # Invariant: No pair in retained has correlation >= 0.70
    for i, a1 in enumerate(retained):
        for a2 in retained[i + 1 :]:
            pair_corr = abs(mock_matrix_corr(a1, a2))
            assert pair_corr < 0.70, f"Pair {a1.alpha_id} and {a2.alpha_id} has correlation {pair_corr:.3f} >= 0.70"
