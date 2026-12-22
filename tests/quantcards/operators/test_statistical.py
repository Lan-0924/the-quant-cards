"""Statistical operator tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards import operators as ops

BINARY = [ops.ts_corr, ops.ts_cov, ops.ts_beta, ops.ts_regression_residual]


def frame(values: list[float], name: str = "A") -> pd.DataFrame:
    index = pd.date_range("2025-01-01", periods=len(values), freq="h", tz="UTC")
    return pd.DataFrame({name: values}, index=index)


def col(out: pd.DataFrame, name: str = "A") -> list[float]:
    return out[name].tolist()


# -- ts_corr ------------------------------------------------------------

def test_ts_corr_perfect_positive():
    x = frame([1.0, 2.0, 3.0, 4.0])
    y = frame([2.0, 4.0, 6.0, 8.0])
    out = col(ops.ts_corr(x, y, window=4))
    assert out[3] == pytest.approx(1.0)


def test_ts_corr_perfect_negative():
    x = frame([1.0, 2.0, 3.0, 4.0])
    y = frame([4.0, 3.0, 2.0, 1.0])
    out = col(ops.ts_corr(x, y, window=4))
    assert out[3] == pytest.approx(-1.0)


def test_ts_corr_within_bounds(panel):
    other = panel.iloc[::-1].set_axis(panel.index)
    out = ops.ts_corr(panel, other, window=20).to_numpy()
    valid = out[~np.isnan(out)]
    assert valid.min() >= -1.0
    assert valid.max() <= 1.0


def test_ts_corr_constant_series_is_nan():
    x = frame([1.0, 1.0, 1.0, 1.0])
    y = frame([1.0, 2.0, 3.0, 4.0])
    out = col(ops.ts_corr(x, y, window=4))
    assert np.isnan(out[3])


# -- ts_cov / ts_beta ---------------------------------------------------

def test_ts_cov_uses_ddof_zero():
    x = frame([1.0, 2.0, 3.0])
    y = frame([1.0, 2.0, 3.0])
    out = col(ops.ts_cov(x, y, window=3))
    assert out[2] == pytest.approx(2 / 3)  # population variance of [1,2,3]


def test_ts_beta_unit_slope():
    x = frame([1.0, 2.0, 3.0, 4.0])
    out = col(ops.ts_beta(x, x, window=4))
    assert out[3] == pytest.approx(1.0)


def test_ts_beta_double_slope():
    y = frame([1.0, 2.0, 3.0, 4.0])
    x = frame([2.0, 4.0, 6.0, 8.0])
    out = col(ops.ts_beta(x, y, window=4))
    assert out[3] == pytest.approx(2.0)


def test_ts_beta_zero_variance_denominator_is_nan():
    x = frame([1.0, 2.0, 3.0])
    y = frame([5.0, 5.0, 5.0])
    out = col(ops.ts_beta(x, y, window=3))
    assert np.isnan(out[2])


# -- regression residual ------------------------------------------------

def test_regression_residual_is_zero_for_exact_fit():
    y = frame([1.0, 2.0, 3.0, 4.0, 5.0])
    x = frame([3.0, 5.0, 7.0, 9.0, 11.0])  # x = 1 + 2y exactly
    out = col(ops.ts_regression_residual(x, y, window=5))
    assert out[4] == pytest.approx(0.0, abs=1e-9)


def test_regression_residual_nonzero_when_x_deviates():
    y = frame([1.0, 2.0, 3.0, 4.0, 5.0])
    x = frame([3.0, 5.0, 7.0, 9.0, 20.0])
    out = col(ops.ts_regression_residual(x, y, window=5))
    assert abs(out[4]) > 1.0


def test_regression_residual_matches_manual_ols():
    rng = np.random.default_rng(3)
    n = 30
    y_values = rng.standard_normal(n)
    x_values = 0.5 + 1.5 * y_values + rng.standard_normal(n) * 0.1
    x, y = frame(list(x_values)), frame(list(y_values))

    window = 10
    out = ops.ts_regression_residual(x, y, window=window)["A"].to_numpy()

    # Manual OLS on the final window only.
    xs = x_values[-window:]
    ys = y_values[-window:]
    beta = np.cov(xs, ys, ddof=0)[0, 1] / np.var(ys)
    alpha = xs.mean() - beta * ys.mean()
    expected = x_values[-1] - (alpha + beta * y_values[-1])

    assert out[-1] == pytest.approx(expected, rel=1e-9)


def test_regression_residual_zero_variance_is_nan():
    x = frame([1.0, 2.0, 3.0])
    y = frame([4.0, 4.0, 4.0])
    out = col(ops.ts_regression_residual(x, y, window=3))
    assert np.isnan(out[2])


# -- pairwise NaN policy (addendum A4) ---------------------------------

@pytest.mark.parametrize("func", BINARY)
def test_pairwise_nan_excludes_incomplete_pairs(func):
    """A one-sided NaN must not count toward min_periods."""
    x = frame([1.0, 2.0, np.nan, 4.0])
    y = frame([1.0, 2.0, 3.0, 4.0])
    out = func(x, y, window=4, min_periods=4)
    # Only 3 complete pairs exist, so a min_periods of 4 must yield NaN.
    assert np.isnan(out["A"].iloc[3])


@pytest.mark.parametrize("func", BINARY)
def test_pairwise_nan_allows_when_min_periods_met(func):
    x = frame([1.0, 2.0, np.nan, 4.0, 5.0])
    y = frame([1.0, 3.0, 3.0, 5.0, 6.0])
    out = func(x, y, window=5, min_periods=3)
    assert np.isfinite(out["A"].iloc[4])


@pytest.mark.parametrize("func", BINARY)
def test_symbols_are_paired_not_crossed(func):
    """BTC must be compared only with BTC."""
    index = pd.date_range("2025-01-01", periods=10, freq="h", tz="UTC")
    rng = np.random.default_rng(1)
    x = pd.DataFrame(rng.standard_normal((10, 2)), index=index, columns=["P", "Q"])
    y = pd.DataFrame(rng.standard_normal((10, 2)), index=index, columns=["P", "Q"])

    before = func(x, y, window=5)

    x_mod = x.copy()
    x_mod["Q"] = x_mod["Q"] * 50.0
    y_mod = y.copy()
    y_mod["Q"] = y_mod["Q"] * -3.0

    after = func(x_mod, y_mod, window=5)

    pd.testing.assert_series_equal(before["P"], after["P"])


# -- skew / kurtosis ---------------------------------------------------

def test_ts_skew_symmetric_is_zero():
    out = col(ops.ts_skew(frame([1.0, 2.0, 3.0]), window=3))
    assert out[2] == pytest.approx(0.0)


def test_ts_skew_requires_three_points():
    out = col(ops.ts_skew(frame([1.0, 2.0]), window=2))
    assert np.isnan(out[1])


def test_ts_kurtosis_is_excess():
    """Excess kurtosis of a normal sample is near 0, not near 3."""
    rng = np.random.default_rng(11)
    values = list(rng.standard_normal(500))
    out = ops.ts_kurtosis(frame(values), window=500)["A"].iloc[-1]
    assert abs(out) < 1.0


# -- structural --------------------------------------------------------

@pytest.mark.parametrize("func", BINARY)
def test_input_not_mutated(func, panel):
    other = panel * 1.1
    snapshot_x, snapshot_y = panel.copy(), other.copy()
    func(panel, other, window=10)
    pd.testing.assert_frame_equal(panel, snapshot_x)
    pd.testing.assert_frame_equal(other, snapshot_y)


@pytest.mark.parametrize("func", BINARY)
def test_no_infinity(func, panel):
    out = func(panel, panel * 0.5 + 1.0, window=10).to_numpy()
    assert not np.isinf(out).any()


@pytest.mark.parametrize("func", BINARY)
def test_alignment_union(func):
    index = pd.date_range("2025-01-01", periods=6, freq="h", tz="UTC")
    x = pd.DataFrame({"A": range(6), "B": range(6)}, index=index, dtype="float64")
    y = pd.DataFrame({"B": range(6), "C": range(6)}, index=index, dtype="float64")
    out = func(x, y, window=3)
    assert list(out.columns) == ["A", "B", "C"]
    assert out["A"].isna().all()
    assert out["C"].isna().all()
