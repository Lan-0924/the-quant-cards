"""Mandatory no-look-ahead tests (spec section 23).

The principle: compute an operator, then overwrite a *future* row with an absurd
value and recompute. Every output value at or before the modification must be
bit-identical. Any operator that peeks forward fails this immediately.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards import operators as ops

#: Unary time-series operators and the kwargs used to exercise them.
UNARY_CASES = [
    (ops.ts_mean, {"window": 3}),
    (ops.ts_sum, {"window": 3}),
    (ops.ts_std, {"window": 3}),
    (ops.ts_var, {"window": 3}),
    (ops.ts_min, {"window": 3}),
    (ops.ts_max, {"window": 3}),
    (ops.ts_median, {"window": 3}),
    (ops.ts_rank, {"window": 4}),
    (ops.ts_zscore, {"window": 4}),
    (ops.ts_argmax, {"window": 4}),
    (ops.ts_argmin, {"window": 4}),
    (ops.ts_decay_linear, {"window": 4}),
    (ops.ts_delta, {"window": 2}),
    (ops.ts_return, {"window": 2}),
    (ops.ts_log_return, {"window": 2}),
    (ops.ts_backfill, {"window": 3}),
    (ops.ts_skew, {"window": 5}),
    (ops.ts_kurtosis, {"window": 6}),
]

BINARY_CASES = [
    (ops.ts_corr, {"window": 5}),
    (ops.ts_cov, {"window": 5}),
    (ops.ts_beta, {"window": 5}),
    (ops.ts_regression_residual, {"window": 5}),
]

CUT = 12  # rows [0, CUT) must be unaffected by changes at CUT and later.


@pytest.fixture
def series() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    index = pd.date_range("2025-01-01", periods=20, freq="h", tz="UTC")
    frame = pd.DataFrame(
        rng.uniform(1.0, 5.0, size=(20, 3)), index=index, columns=["A", "B", "C"]
    )
    frame.iloc[5, 2] = np.nan
    return frame


@pytest.fixture
def other() -> pd.DataFrame:
    rng = np.random.default_rng(8)
    index = pd.date_range("2025-01-01", periods=20, freq="h", tz="UTC")
    return pd.DataFrame(
        rng.uniform(1.0, 5.0, size=(20, 3)), index=index, columns=["A", "B", "C"]
    )


@pytest.mark.parametrize("func,kwargs", UNARY_CASES)
def test_unary_operator_ignores_future(series, func, kwargs):
    before = func(series, **kwargs)

    corrupted = series.copy()
    corrupted.iloc[CUT:] = 999_999.0

    after = func(corrupted, **kwargs)

    pd.testing.assert_frame_equal(before.iloc[:CUT], after.iloc[:CUT])


@pytest.mark.parametrize("func,kwargs", BINARY_CASES)
def test_binary_operator_ignores_future(series, other, func, kwargs):
    before = func(series, other, **kwargs)

    corrupted_x = series.copy()
    corrupted_y = other.copy()
    corrupted_x.iloc[CUT:] = 999_999.0
    corrupted_y.iloc[CUT:] = -999_999.0

    after = func(corrupted_x, corrupted_y, **kwargs)

    pd.testing.assert_frame_equal(before.iloc[:CUT], after.iloc[:CUT])


def test_ts_backfill_never_uses_future_values():
    """A gap must be filled from the past, never from the following bar."""
    index = pd.date_range("2025-01-01", periods=5, freq="h", tz="UTC")
    x = pd.DataFrame({"A": [1.0, np.nan, np.nan, 4.0, 5.0]}, index=index)

    out = ops.ts_backfill(x, window=2)["A"].tolist()

    # Rows 1 and 2 must carry the *past* value 1.0, not the future 4.0.
    assert out[0] == 1.0
    assert out[1] == 1.0
    assert out[2] == 1.0
    assert out[3] == 4.0


def test_ts_backfill_respects_window_limit():
    """A gap longer than the window stays NaN."""
    index = pd.date_range("2025-01-01", periods=6, freq="h", tz="UTC")
    x = pd.DataFrame({"A": [1.0, np.nan, np.nan, np.nan, np.nan, 6.0]}, index=index)

    out = ops.ts_backfill(x, window=2)["A"].tolist()

    assert out[1] == 1.0
    assert out[2] == 1.0
    assert np.isnan(out[3])
    assert np.isnan(out[4])


def test_rolling_window_is_right_aligned():
    """The window must be [t-n+1, t], including the current bar."""
    index = pd.date_range("2025-01-01", periods=5, freq="h", tz="UTC")
    x = pd.DataFrame({"A": [1.0, 2.0, 3.0, 4.0, 5.0]}, index=index)

    out = ops.ts_mean(x, window=3)["A"]

    assert np.isnan(out.iloc[0])
    assert np.isnan(out.iloc[1])
    assert out.iloc[2] == pytest.approx(2.0)  # (1+2+3)/3
    assert out.iloc[4] == pytest.approx(4.0)  # (3+4+5)/3


def test_forward_returns_are_not_usable_as_feature():
    """Sanity guard on the evaluation helper: it deliberately looks ahead."""
    from shared.data import forward_returns

    index = pd.date_range("2025-01-01", periods=4, freq="h", tz="UTC")
    close = pd.DataFrame({"A": [100.0, 110.0, 121.0, 121.0]}, index=index)

    fr = forward_returns(close, 1)["A"]

    assert fr.iloc[0] == pytest.approx(0.10)
    assert np.isnan(fr.iloc[-1])
