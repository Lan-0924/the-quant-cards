"""Time-series operator tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards import operators as ops

ROLLING_OPERATORS = [
    ops.ts_mean,
    ops.ts_sum,
    ops.ts_std,
    ops.ts_var,
    ops.ts_min,
    ops.ts_max,
    ops.ts_median,
    ops.ts_rank,
    ops.ts_zscore,
    ops.ts_argmax,
    ops.ts_argmin,
    ops.ts_decay_linear,
]


def frame(values: list[float]) -> pd.DataFrame:
    index = pd.date_range("2025-01-01", periods=len(values), freq="h", tz="UTC")
    return pd.DataFrame({"A": values}, index=index)


def col(out: pd.DataFrame) -> list[float]:
    return out["A"].tolist()


# -- basic aggregates ---------------------------------------------------

def test_ts_mean_values():
    out = col(ops.ts_mean(frame([1.0, 2.0, 3.0, 4.0]), window=2))
    assert np.isnan(out[0])
    assert out[1:] == pytest.approx([1.5, 2.5, 3.5])


def test_ts_sum_values():
    out = col(ops.ts_sum(frame([1.0, 2.0, 3.0]), window=2))
    assert out[1:] == pytest.approx([3.0, 5.0])


def test_ts_std_uses_ddof_zero():
    out = col(ops.ts_std(frame([1.0, 3.0]), window=2))
    assert out[1] == pytest.approx(1.0)  # ddof=1 would give sqrt(2)


def test_ts_var_uses_ddof_zero():
    out = col(ops.ts_var(frame([1.0, 3.0]), window=2))
    assert out[1] == pytest.approx(1.0)


def test_ts_min_max_median():
    data = frame([3.0, 1.0, 2.0])
    assert col(ops.ts_min(data, window=3))[2] == 1.0
    assert col(ops.ts_max(data, window=3))[2] == 3.0
    assert col(ops.ts_median(data, window=3))[2] == 2.0


def test_ts_std_constant_series_is_zero():
    out = col(ops.ts_std(frame([2.0, 2.0, 2.0]), window=3))
    assert out[2] == pytest.approx(0.0)


# -- lag operators ------------------------------------------------------

def test_ts_delta_example():
    out = col(ops.ts_delta(frame([1.0, 2.0, 4.0, 7.0]), window=2))
    assert np.isnan(out[0]) and np.isnan(out[1])
    assert out[2:] == pytest.approx([3.0, 5.0])


def test_ts_return():
    out = col(ops.ts_return(frame([100.0, 110.0, 121.0]), window=1))
    assert out[1] == pytest.approx(0.10)
    assert out[2] == pytest.approx(0.10)


def test_ts_return_zero_denominator_is_nan():
    out = col(ops.ts_return(frame([0.0, 5.0]), window=1))
    assert np.isnan(out[1])


def test_ts_log_return_non_positive_is_nan():
    out = col(ops.ts_log_return(frame([1.0, -1.0, 2.0]), window=1))
    assert np.isnan(out[1])
    assert np.isnan(out[2])  # lagged value was negative


def test_ts_log_return_value():
    out = col(ops.ts_log_return(frame([1.0, np.e]), window=1))
    assert out[1] == pytest.approx(1.0)


# -- zscore -------------------------------------------------------------

def test_ts_zscore_constant_window_is_nan():
    out = col(ops.ts_zscore(frame([2.0, 2.0, 2.0]), window=3))
    assert np.isnan(out[2])


def test_ts_zscore_value():
    out = col(ops.ts_zscore(frame([1.0, 2.0, 3.0]), window=3))
    # mean 2, population std sqrt(2/3)
    assert out[2] == pytest.approx(1.0 / np.sqrt(2 / 3))


# -- ts_rank ------------------------------------------------------------

def test_ts_rank_matches_pandas_reference():
    data = frame([1.0, 2.0, 3.0, 1.0, 5.0])
    out = ops.ts_rank(data, window=3)["A"]
    reference = data["A"].rolling(3).apply(
        lambda w: pd.Series(w).rank(pct=True).iloc[-1], raw=False
    )
    pd.testing.assert_series_equal(out, reference, check_names=False)


def test_ts_rank_ties_use_average():
    out = col(ops.ts_rank(frame([2.0, 2.0, 2.0]), window=3))
    assert out[2] == pytest.approx(2 / 3)  # average rank 2 of 3


def test_ts_rank_nan_current_is_nan():
    out = col(ops.ts_rank(frame([1.0, 2.0, np.nan]), window=3))
    assert np.isnan(out[2])


def test_ts_rank_excludes_nan_from_window():
    """NaN inside the window is skipped, not treated as an extreme value."""
    # min_periods=2 because only 2 of the 3 slots are valid.
    out = col(ops.ts_rank(frame([1.0, np.nan, 3.0]), window=3, min_periods=2))
    assert out[2] == pytest.approx(1.0)  # ranked against {1, 3} only


def test_ts_rank_min_periods_counts_valid_only():
    """The default min_periods=window makes a NaN-containing window NaN."""
    out = col(ops.ts_rank(frame([1.0, np.nan, 3.0]), window=3))
    assert np.isnan(out[2])


def test_ts_rank_in_unit_interval(panel):
    out = ops.ts_rank(panel, window=10).to_numpy()
    valid = out[~np.isnan(out)]
    assert valid.min() > 0.0
    assert valid.max() <= 1.0


# -- argmax / argmin ----------------------------------------------------

def test_ts_argmax_example():
    out = col(ops.ts_argmax(frame([1.0, 5.0, 3.0]), window=3))
    assert out[2] == 1.0  # 0=oldest, 1=middle holds the max


def test_ts_argmin_example():
    out = col(ops.ts_argmin(frame([5.0, 1.0, 3.0]), window=3))
    assert out[2] == 1.0


def test_ts_argmax_newest_convention():
    out = col(ops.ts_argmax(frame([1.0, 2.0, 9.0]), window=3))
    assert out[2] == 2.0  # window-1 == newest bar


def test_ts_argmax_tie_takes_first():
    out = col(ops.ts_argmax(frame([5.0, 5.0, 1.0]), window=3))
    assert out[2] == 0.0


def test_ts_argmin_tie_takes_first():
    out = col(ops.ts_argmin(frame([1.0, 1.0, 5.0]), window=3))
    assert out[2] == 0.0


def test_ts_argmax_never_selects_nan():
    """A NaN slot must never win, even though it is a valid position index."""
    out = col(ops.ts_argmax(frame([1.0, np.nan, 0.5]), window=3, min_periods=2))
    assert out[2] == 0.0  # position 0 (value 1.0), not position 1 (NaN)


def test_ts_argmax_insufficient_valid_is_nan():
    out = col(ops.ts_argmax(frame([1.0, np.nan, np.nan]), window=3, min_periods=3))
    assert np.isnan(out[2])


# -- decay_linear -------------------------------------------------------

def test_ts_decay_linear_example():
    out = col(ops.ts_decay_linear(frame([1.0, 2.0, 3.0]), window=3))
    assert out[2] == pytest.approx(14 / 6)


def test_ts_decay_linear_weights_newest_most():
    """Newest observation carries the largest weight."""
    rising = col(ops.ts_decay_linear(frame([0.0, 0.0, 1.0]), window=3))
    falling = col(ops.ts_decay_linear(frame([1.0, 0.0, 0.0]), window=3))
    assert rising[2] > falling[2]


def test_ts_decay_linear_skips_nan_and_renormalizes():
    out = col(ops.ts_decay_linear(frame([1.0, np.nan, 3.0]), window=3, min_periods=2))
    # weights 1 and 3 over values 1 and 3 -> (1*1 + 3*3) / (1+3)
    assert out[2] == pytest.approx(10 / 4)


def test_ts_decay_linear_min_periods_enforced():
    out = col(ops.ts_decay_linear(frame([1.0, np.nan, np.nan]), window=3))
    assert np.isnan(out[2])


# -- window / min_periods semantics -------------------------------------

@pytest.mark.parametrize("func", ROLLING_OPERATORS)
def test_window_one(func):
    out = func(frame([1.0, 2.0, 3.0]), window=1)
    assert out.notna().all().all() or func in (ops.ts_zscore,)


@pytest.mark.parametrize("func", ROLLING_OPERATORS)
def test_window_larger_than_history_is_all_nan(func):
    out = func(frame([1.0, 2.0]), window=5)
    assert out.isna().all().all()


@pytest.mark.parametrize("func", ROLLING_OPERATORS)
def test_window_equals_length(func):
    out = func(frame([1.0, 2.0, 3.0]), window=3)
    assert out.iloc[:2].isna().all().all()


@pytest.mark.parametrize("func", ROLLING_OPERATORS)
def test_min_periods_default_is_window(func):
    """With the default, the first window-1 rows must be NaN."""
    out = func(frame([1.0, 2.0, 3.0, 4.0]), window=3)
    assert out.iloc[0].isna().all()
    assert out.iloc[1].isna().all()


@pytest.mark.parametrize("func", ROLLING_OPERATORS)
def test_min_periods_override_produces_earlier_values(func):
    out = func(frame([1.0, 2.0, 3.0, 4.0]), window=3, min_periods=1)
    assert out.notna().any().any()


@pytest.mark.parametrize(
    "func", ROLLING_OPERATORS + [ops.ts_delta, ops.ts_return, ops.ts_log_return,
                                 ops.ts_backfill]
)
@pytest.mark.parametrize("bad", [0, -1, 1.5, "3", None])
def test_invalid_window_rejected(func, bad):
    with pytest.raises((TypeError, ValueError)):
        func(frame([1.0, 2.0, 3.0]), window=bad)


@pytest.mark.parametrize("func", ROLLING_OPERATORS)
@pytest.mark.parametrize("bad", [0, 5, -2])
def test_invalid_min_periods_rejected(func, bad):
    with pytest.raises(ValueError):
        func(frame([1.0, 2.0, 3.0]), window=3, min_periods=bad)


# -- structural guarantees ---------------------------------------------

@pytest.mark.parametrize("func", ROLLING_OPERATORS)
def test_symbols_are_independent(func, panel):
    """A change in one symbol must not affect another."""
    before = func(panel, window=5)

    modified = panel.copy()
    modified["A"] = modified["A"] * 100.0 + 7.0

    after = func(modified, window=5)

    pd.testing.assert_frame_equal(
        before.drop(columns=["A"]), after.drop(columns=["A"])
    )


@pytest.mark.parametrize("func", ROLLING_OPERATORS)
def test_labels_preserved(func, panel):
    out = func(panel, window=4)
    pd.testing.assert_index_equal(out.index, panel.index)
    pd.testing.assert_index_equal(out.columns, panel.columns)


@pytest.mark.parametrize("func", ROLLING_OPERATORS)
def test_input_not_mutated(func, panel):
    snapshot = panel.copy()
    func(panel, window=4)
    pd.testing.assert_frame_equal(panel, snapshot)


@pytest.mark.parametrize("func", ROLLING_OPERATORS)
def test_no_infinity_in_output(func, panel):
    out = func(panel, window=4).to_numpy()
    assert not np.isinf(out).any()


def test_chunked_kernels_match_unchunked(panel):
    """Kernel chunking must not change results at a chunk boundary."""
    from quantcards.operators import time_series as ts

    values = panel.to_numpy(dtype="float64")
    for kernel, kwargs in [
        (ts._ts_rank_kernel, {}),
        (ts._ts_decay_linear_kernel, {}),
    ]:
        reference = kernel(values, 7, 7, **kwargs)
        # rolling_blocks uses max(chunk, window); pass a tiny chunk to force
        # many blocks via a direct call.
        from quantcards.operators import utils

        original = utils._CHUNK_ROWS
        try:
            utils._CHUNK_ROWS = 8
            chunked = kernel(values, 7, 7, **kwargs)
        finally:
            utils._CHUNK_ROWS = original
        np.testing.assert_allclose(reference, chunked, equal_nan=True)
