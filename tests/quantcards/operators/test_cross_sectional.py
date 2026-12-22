"""Cross-sectional operator tests, including timestamp-isolation (spec 24)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards import operators as ops

CS_OPERATORS = [
    ops.rank,
    ops.signed_rank,
    ops.zscore,
    ops.demean,
    ops.scale_l1,
    ops.scale_l2,
    ops.scale_maxabs,
    ops.winsorize,
]


def row(values: list[float]) -> pd.DataFrame:
    """One-row frame with generic symbol names."""
    columns = [f"S{i}" for i in range(len(values))]
    index = pd.date_range("2025-01-01", periods=1, freq="h", tz="UTC")
    return pd.DataFrame([values], index=index, columns=columns)


# -- acceptance examples from spec section 25 ---------------------------

def test_rank_percentile_example():
    out = ops.rank(row([1.0, 2.0, 3.0])).iloc[0].tolist()
    assert out == pytest.approx([1 / 3, 2 / 3, 1.0])


def test_demean_example():
    out = ops.demean(row([1.0, 2.0, 3.0])).iloc[0].tolist()
    assert out == pytest.approx([-1.0, 0.0, 1.0])


def test_scale_l1_example():
    out = ops.scale_l1(row([-2.0, 1.0, 3.0])).iloc[0].tolist()
    assert out == pytest.approx([-2 / 6, 1 / 6, 3 / 6])


# -- NaN exclusion -----------------------------------------------------

def test_rank_excludes_nan_and_preserves_it():
    out = ops.rank(row([1.0, 2.0, np.nan])).iloc[0]
    assert out.iloc[0] == pytest.approx(0.5)
    assert out.iloc[1] == pytest.approx(1.0)
    assert np.isnan(out.iloc[2])


def test_demean_excludes_nan_from_mean():
    out = ops.demean(row([1.0, 3.0, np.nan])).iloc[0]
    assert out.iloc[0] == pytest.approx(-1.0)
    assert out.iloc[1] == pytest.approx(1.0)
    assert np.isnan(out.iloc[2])


@pytest.mark.parametrize("func", CS_OPERATORS)
def test_nan_positions_stay_nan(func):
    data = row([1.0, np.nan, 3.0, -2.0])
    out = func(data)
    assert np.isnan(out.iloc[0, 1])
    assert out.notna().iloc[0, 0]


# -- signed_rank -------------------------------------------------------

def test_signed_rank_preserves_sign():
    out = ops.signed_rank(row([-4.0, -1.0, 0.0, 2.0, 9.0])).iloc[0].tolist()
    assert out[0] < 0 and out[1] < 0
    assert out[2] == 0.0
    assert out[3] > 0 and out[4] > 0
    assert out[0] == pytest.approx(-1.0)   # most negative -> -1
    assert out[4] == pytest.approx(1.0)    # most positive -> +1


def test_signed_rank_all_negative():
    out = ops.signed_rank(row([-3.0, -2.0, -1.0])).iloc[0].tolist()
    assert all(v < 0 for v in out)
    assert out[0] == pytest.approx(-1.0)
    assert out[2] == pytest.approx(-1 / 3)


def test_signed_rank_all_positive():
    out = ops.signed_rank(row([1.0, 2.0, 3.0])).iloc[0].tolist()
    assert out == pytest.approx([1 / 3, 2 / 3, 1.0])


def test_signed_rank_zeros_and_nan():
    out = ops.signed_rank(row([0.0, 0.0, np.nan])).iloc[0]
    assert out.iloc[0] == 0.0
    assert out.iloc[1] == 0.0
    assert np.isnan(out.iloc[2])


def test_signed_rank_ties_use_average():
    out = ops.signed_rank(row([2.0, 2.0, 4.0])).iloc[0].tolist()
    assert out[0] == pytest.approx(out[1])
    assert out[2] == pytest.approx(1.0)


# -- zero variance / zero denominator ----------------------------------

def test_zscore_constant_row_is_nan():
    out = ops.zscore(row([5.0, 5.0, 5.0])).iloc[0]
    assert out.isna().all()


def test_zscore_single_valid_value_is_nan():
    out = ops.zscore(row([5.0, np.nan, np.nan])).iloc[0]
    assert np.isnan(out.iloc[0])


def test_scale_l1_zero_row_is_nan():
    out = ops.scale_l1(row([0.0, 0.0, 0.0])).iloc[0]
    assert out.isna().all()


def test_scale_l2_zero_row_is_nan():
    assert ops.scale_l2(row([0.0, 0.0])).iloc[0].isna().all()


def test_scale_maxabs_zero_row_is_nan():
    assert ops.scale_maxabs(row([0.0, 0.0])).iloc[0].isna().all()


def test_scale_l1_sums_to_one():
    out = ops.scale_l1(row([-2.0, 1.0, 3.0])).iloc[0]
    assert out.abs().sum() == pytest.approx(1.0)


def test_demean_sums_to_zero():
    out = ops.demean(row([1.0, 5.0, 9.0, -3.0])).iloc[0]
    assert out.sum() == pytest.approx(0.0)


# -- winsorize ---------------------------------------------------------

def test_winsorize_clips_outliers():
    data = row([-100.0, 1.0, 2.0, 3.0, 100.0])
    out = ops.winsorize(data, 0.2, 0.8).iloc[0]
    assert out.min() > -100.0
    assert out.max() < 100.0


def test_winsorize_rejects_bad_quantiles():
    data = row([1.0, 2.0, 3.0])
    with pytest.raises(ValueError):
        ops.winsorize(data, 0.8, 0.2)
    with pytest.raises(ValueError):
        ops.winsorize(data, -0.1, 0.9)
    with pytest.raises(ValueError):
        ops.winsorize(data, 0.1, 1.5)


# -- timestamp isolation (spec section 24) -----------------------------

@pytest.mark.parametrize("func", CS_OPERATORS)
def test_cross_sectional_isolation(func, panel):
    """Changing timestamp t+1 must not alter the output at timestamp t."""
    before = func(panel)

    modified = panel.copy()
    modified.iloc[100] = modified.iloc[100] * 1000.0 + 5.0

    after = func(modified)

    pd.testing.assert_frame_equal(before.iloc[:100], after.iloc[:100])
    pd.testing.assert_frame_equal(before.iloc[101:], after.iloc[101:])


@pytest.mark.parametrize("func", CS_OPERATORS)
def test_single_column_input(func):
    data = row([3.0])
    out = func(data)
    assert out.shape == (1, 1)


@pytest.mark.parametrize("func", CS_OPERATORS)
def test_input_not_mutated(func, panel):
    snapshot = panel.copy()
    func(panel)
    pd.testing.assert_frame_equal(panel, snapshot)


@pytest.mark.parametrize("func", CS_OPERATORS)
def test_labels_preserved(func, panel):
    out = func(panel)
    pd.testing.assert_index_equal(out.index, panel.index)
    pd.testing.assert_index_equal(out.columns, panel.columns)
