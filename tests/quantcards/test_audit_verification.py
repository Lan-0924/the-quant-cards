"""Independent audit verification test suite for pool_aggregate.

Tests all 12 synthetic cases specified in Section 6 of the audit task:
1. Two alphas with correlation below 0.70.
2. Two alphas with correlation exactly 0.70.
3. A candidate that fails the required Sharpe improvement (< 20%).
4. A candidate that exceeds the required improvement (> 20%).
5. A candidate correlated with multiple retained alphas, beating one but failing another.
6. A replacement that would conflict with another retained alpha.
7. Zero and negative IS Sharpe values.
8. Missing or invalid Sharpe values (NaN, Inf, -Inf).
9. Missing or invalid correlation (NaN, Inf, calculation exceptions).
10. Duplicate alpha IDs or expressions.
11. Empty pools and insufficient correlation observations.
12. Repeat execution with identical inputs (reproducibility).
"""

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


# Case 1: Two alphas with correlation below 0.70
def test_case_1_two_alphas_below_threshold():
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=1.5)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=1.4)

    def mock_corr(x, y):
        return 0.6999

    retained, report = select_diverse_alpha_pool(
        [c1, c2], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 2
    assert [c.alpha_id for c in retained] == ["a1", "a2"]
    assert report.correlation_rejections_count == 0


# Case 2: Two alphas with correlation exactly 0.70
def test_case_2_two_alphas_exactly_threshold():
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=1.5)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=1.6)

    def mock_corr(x, y):
        return 0.7000  # Exactly at 0.70 threshold

    retained, report = select_diverse_alpha_pool(
        [c1, c2], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a1"
    assert report.correlation_rejections_count == 1
    assert report.rejections[0]["candidate_id"] == "a2"


# Case 3: A candidate that fails the required Sharpe improvement (< 20%)
def test_case_3_candidate_fails_sharpe_improvement():
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=2.0)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=2.39)  # 2.39 < 1.20 * 2.0 = 2.40

    def mock_corr(x, y):
        return 0.85

    retained, report = select_diverse_alpha_pool(
        [c1, c2], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a1"
    assert report.correlation_rejections_count == 1
    assert report.replacements_count == 0


# Case 4: A candidate that exceeds the required improvement (> 20%)
def test_case_4_candidate_exceeds_sharpe_improvement():
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=2.0)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=2.41)  # 2.41 > 1.20 * 2.0 = 2.40

    def mock_corr(x, y):
        return 0.85

    retained, report = select_diverse_alpha_pool(
        [c1, c2], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a2"
    assert report.replacements_count == 1
    assert report.replacements[0]["replaced_id"] == "a1"


# Case 5: A candidate correlated with multiple retained alphas, beating one but failing another
def test_case_5_multiple_conflicts_partial_pass():
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=2.0)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=3.0)
    c3 = PoolCandidate(alpha_id="a3", expression="expr3", is_sharpe=2.8)

    def mock_corr(x, y):
        ids = {x.alpha_id, y.alpha_id}
        if ids == {"a1", "a2"}:
            return 0.15
        if ids == {"a1", "a3"}:
            return 0.78  # conflict with a1: 2.8 > 1.2 * 2.0 = 2.4 (qualifies)
        if ids == {"a2", "a3"}:
            return 0.82  # conflict with a2: 2.8 < 1.2 * 3.0 = 3.6 (fails!)
        return 0.0

    retained, report = select_diverse_alpha_pool(
        [c1, c2, c3], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    # c3 must be rejected because it failed against a2
    assert len(retained) == 2
    assert {c.alpha_id for c in retained} == {"a1", "a2"}
    assert report.correlation_rejections_count == 1
    assert report.rejections[0]["candidate_id"] == "a3"


# Case 6: A replacement that would conflict with another retained alpha
def test_case_6_replacement_conflict_behavior():
    # If candidate c3 is correlated with retained a1 (corr 0.8) and retained a2 (corr 0.8)
    # If c3 beats a1 but DOES NOT beat a2, c3 is rejected.
    # If c3 beats BOTH a1 and a2, both a1 and a2 are replaced, leaving only c3!
    # What if c3 only correlates with a1 (corr 0.8), beats a1, but ALSO correlates with a2 (corr 0.75)?
    # Then by definition c3 correlates with BOTH a1 and a2, so it MUST beat both!
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=1.0)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=2.0)
    c3 = PoolCandidate(alpha_id="a3", expression="expr3", is_sharpe=1.5)

    def mock_corr(x, y):
        ids = {x.alpha_id, y.alpha_id}
        if ids == {"a1", "a2"}:
            return 0.10
        if ids == {"a1", "a3"}:
            return 0.80  # beats a1 (1.5 > 1.2 * 1.0)
        if ids == {"a2", "a3"}:
            return 0.75  # conflicts with a2, but 1.5 < 1.2 * 2.0
        return 0.0

    retained, report = select_diverse_alpha_pool(
        [c1, c2, c3], corr_func=mock_corr, threshold=0.70, sort_by_sharpe=False
    )
    # Cannot replace a1 and introduce conflict with a2 -> rejected!
    assert len(retained) == 2
    assert {c.alpha_id for c in retained} == {"a1", "a2"}
    assert report.correlation_rejections_count == 1


# Case 7: Zero and negative IS Sharpe
def test_case_7_zero_and_negative_sharpe():
    # Existing = 0.0, candidate = 0.5 (positive) -> qualifies
    assert qualifies_sharpe_improvement(0.5, 0.0)
    # Existing = 0.0, candidate = 0.0 -> fails
    assert not qualifies_sharpe_improvement(0.0, 0.0)
    # Existing = 0.0, candidate = -0.1 -> fails
    assert not qualifies_sharpe_improvement(-0.1, 0.0)

    # Existing = -1.0, candidate = 0.2 (positive) -> qualifies
    assert qualifies_sharpe_improvement(0.2, -1.0)
    # Existing = -1.0, candidate = -0.5 (negative) -> fails
    assert not qualifies_sharpe_improvement(-0.5, -1.0)


# Case 8: Missing or invalid Sharpe
def test_case_8_missing_or_invalid_sharpe():
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=1.5)
    c_nan = PoolCandidate(alpha_id="a_nan", expression="expr_nan", is_sharpe=float("nan"))
    c_inf = PoolCandidate(alpha_id="a_inf", expression="expr_inf", is_sharpe=float("inf"))
    c_ninf = PoolCandidate(alpha_id="a_ninf", expression="expr_ninf", is_sharpe=float("-inf"))

    def mock_corr(x, y):
        return 0.10

    retained, report = select_diverse_alpha_pool(
        [c1, c_nan, c_inf, c_ninf], corr_func=mock_corr, threshold=0.70
    )
    assert len(retained) == 1
    assert retained[0].alpha_id == "a1"
    assert report.invalid_sharpe_count == 3


# Case 9: Missing or invalid correlation
def test_case_9_missing_or_invalid_correlation():
    c1 = PoolCandidate(alpha_id="a1", expression="expr1", is_sharpe=1.5)
    c2 = PoolCandidate(alpha_id="a2", expression="expr2", is_sharpe=2.0)

    # 1. NaN correlation
    retained_nan, report_nan = select_diverse_alpha_pool(
        [c1, c2], corr_func=lambda x, y: float("nan"), threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained_nan) == 1
    assert retained_nan[0].alpha_id == "a1"
    assert report_nan.missing_corr_count == 1

    # 2. Exception in correlation
    def failing_corr(x, y):
        raise ValueError("Corrupted data panel")

    retained_exc, report_exc = select_diverse_alpha_pool(
        [c1, c2], corr_func=failing_corr, threshold=0.70, sort_by_sharpe=False
    )
    assert len(retained_exc) == 1
    assert retained_exc[0].alpha_id == "a1"
    assert report_exc.missing_corr_count == 1


# Case 10: Duplicate alpha IDs or expressions
def test_case_10_duplicate_ids_or_expressions():
    c1 = PoolCandidate(alpha_id="id1", expression="rank(close:mean)", is_sharpe=1.8)
    c2 = PoolCandidate(alpha_id="id2", expression="rank(close:mean)", is_sharpe=1.7)  # duplicate expr
    c3 = PoolCandidate(alpha_id="id1", expression="rank(volume:mean)", is_sharpe=1.6)  # duplicate id

    retained, report = select_diverse_alpha_pool(
        [c1, c2, c3], corr_func=lambda x, y: 0.1, threshold=0.70, deduplicate=True
    )
    assert report.duplicates_removed == 2
    assert len(retained) == 1
    assert retained[0].alpha_id == "id1"


# Case 11: Empty pools and insufficient correlation observations
def test_case_11_empty_pools_and_insufficient_obs():
    # 1. Empty candidates
    retained_empty, report_empty = select_diverse_alpha_pool(
        [], corr_func=lambda x, y: 0.0, threshold=0.70
    )
    assert len(retained_empty) == 0
    assert report_empty.input_count == 0

    # 2. Insufficient observations in fast_true_similarity
    # 2 assets, 10 timestamps -> < 3 assets -> returns NaN
    arr_a = np.ones((10, 2))
    arr_b = np.ones((10, 2))
    sim = fast_true_similarity(arr_a, arr_b)
    assert np.isnan(sim)


# Case 12: Repeat execution with identical inputs
def test_case_12_repeat_execution_identical_inputs():
    np.random.seed(999)
    candidates = [
        PoolCandidate(alpha_id=f"a_{i}", expression=f"expr_{i}", is_sharpe=float(np.random.uniform(0.5, 3.0)))
        for i in range(15)
    ]
    corr_matrix = np.random.uniform(0.1, 0.9, size=(15, 15))
    corr_matrix = (corr_matrix + corr_matrix.T) / 2.0
    np.fill_diagonal(corr_matrix, 1.0)

    def mock_corr(x, y):
        ix = int(x.alpha_id.split("_")[1])
        iy = int(y.alpha_id.split("_")[1])
        return float(corr_matrix[ix, iy])

    # Run 1
    ret1, rep1 = select_diverse_alpha_pool(
        candidates, corr_func=mock_corr, threshold=0.70, sort_by_sharpe=True
    )
    # Run 2
    ret2, rep2 = select_diverse_alpha_pool(
        candidates, corr_func=mock_corr, threshold=0.70, sort_by_sharpe=True
    )

    assert [c.alpha_id for c in ret1] == [c.alpha_id for c in ret2]
    assert rep1.retained_count == rep2.retained_count
    assert rep1.correlation_rejections_count == rep2.correlation_rejections_count
    assert rep1.replacements_count == rep2.replacements_count
