"""HIGH-01 Regression Tests: Numerically Stable Pairwise Moments.

Covers:
- Scenario A: Catastrophic-cancellation case (E[XY] ~= E[X]E[Y])
- Scenario B: Ordinary covariance (positive, negative, varying scales)
- Scenario C: Near-zero covariance (orthogonal / independent series)
- Scenario D: Constant and near-constant series
- Scenario E: Pairwise NaN handling and alignment
- Scenario F: Small sample and insufficient observations
- Scenario G: Downstream operators (ts_corr, ts_cov, ts_beta, ts_regression_residual)
- Scenario H: Production-scale sanity check on real cached matrices
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantcards import operators as ops
from shared.paths import MATRIX_CACHE_DIR  # noqa: E402
from quantcards.operators.statistical import _pairwise_moments


def _make_frame(data: list[float] | np.ndarray, col_name: str = "A") -> pd.DataFrame:
    idx = pd.date_range("2025-01-01", periods=len(data), freq="h", tz="UTC")
    return pd.DataFrame({col_name: data}, index=idx, dtype="float64")


# ---------------------------------------------------------------------------
# Scenario A: Catastrophic-cancellation case
# ---------------------------------------------------------------------------

def test_a_catastrophic_cancellation():
    """Verify that large offsets c = 10^9 with small variance do not cancel."""
    # Construct adversarial inputs where E[XY] ~= E[X]E[Y]
    c = 1e9
    x_vals = [c + 1.0, c + 2.0, c + 3.0, c + 4.0]
    y_vals = [c + 2.0, c + 4.0, c + 6.0, c + 8.0]

    df_x = _make_frame(x_vals)
    df_y = _make_frame(y_vals)

    # True population covariance with ddof=0 is exactly 2.5
    # True var_x is 1.25, true var_y is 5.0, true corr is 1.0
    expected_cov = 2.5
    expected_corr = 1.0

    cnt, mx, my, vx, vy, cov = _pairwise_moments(df_x, df_y, window=4, min_periods=4)

    assert cov["A"].iloc[-1] == pytest.approx(expected_cov, abs=1e-12)
    assert vx["A"].iloc[-1] == pytest.approx(1.25, abs=1e-12)
    assert vy["A"].iloc[-1] == pytest.approx(5.0, abs=1e-12)

    # Downstream ts_cov and ts_corr
    res_cov = ops.ts_cov(df_x, df_y, window=4)
    res_corr = ops.ts_corr(df_x, df_y, window=4)

    assert res_cov["A"].iloc[-1] == pytest.approx(expected_cov, abs=1e-12)
    assert res_corr["A"].iloc[-1] == pytest.approx(expected_corr, abs=1e-12)


def test_a_cancellation_comparison_with_naive():
    """Demonstrate that the naive formula fails while the stable kernel succeeds."""
    c = 1e9
    s_x = pd.Series([c + 1.0, c + 2.0, c + 3.0, c + 4.0])
    s_y = pd.Series([c + 2.0, c + 4.0, c + 6.0, c + 8.0])

    # Naive formula
    mean_x = s_x.rolling(4).mean()
    mean_y = s_y.rolling(4).mean()
    mean_xy = (s_x * s_y).rolling(4).mean()
    naive_cov = mean_xy - mean_x * mean_y

    # Naive formula yields 0.0 or incorrect value due to precision loss
    assert abs(naive_cov.iloc[-1] - 2.5) > 1.0

    # New implementation computes exact 2.5
    df_x = _make_frame(s_x.to_list())
    df_y = _make_frame(s_y.to_list())
    stable_cov = ops.ts_cov(df_x, df_y, window=4)
    assert stable_cov["A"].iloc[-1] == pytest.approx(2.5, abs=1e-12)


# ---------------------------------------------------------------------------
# Scenario B: Ordinary covariance
# ---------------------------------------------------------------------------

def test_b_ordinary_covariance_positive_and_negative():
    """Verify standard positive and negative covariance matches numpy ddof=0."""
    x_vals = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
    y_pos = [2.0, 3.0, 5.0, 7.0, 11.0, 13.0, 17.0, 19.0]
    y_neg = [20.0, 18.0, 15.0, 11.0, 8.0, 5.0, 3.0, 1.0]

    df_x = _make_frame(x_vals)
    df_y_pos = _make_frame(y_pos)
    df_y_neg = _make_frame(y_neg)

    window = 5
    out_pos = ops.ts_cov(df_x, df_y_pos, window=window)
    out_neg = ops.ts_cov(df_x, df_y_neg, window=window)

    for i in range(window - 1, len(x_vals)):
        exp_pos = np.cov(x_vals[i - window + 1 : i + 1], y_pos[i - window + 1 : i + 1], ddof=0)[0, 1]
        exp_neg = np.cov(x_vals[i - window + 1 : i + 1], y_neg[i - window + 1 : i + 1], ddof=0)[0, 1]
        assert out_pos["A"].iloc[i] == pytest.approx(exp_pos, rel=1e-12)
        assert out_neg["A"].iloc[i] == pytest.approx(exp_neg, rel=1e-12)


# ---------------------------------------------------------------------------
# Scenario C: Near-zero covariance
# ---------------------------------------------------------------------------

def test_c_near_zero_covariance():
    """Verify numerical stability when true covariance is near zero."""
    # Orthogonal components
    x_vals = [1.0, -1.0, 1.0, -1.0, 1.0, -1.0]
    y_vals = [1.0, 1.0, -1.0, -1.0, 1.0, 1.0]

    df_x = _make_frame(x_vals)
    df_y = _make_frame(y_vals)

    out = ops.ts_cov(df_x, df_y, window=4)
    # Over window of length 4, sum(x * y) = 1*1 + (-1)*1 + 1*(-1) + (-1)*(-1) = 0
    # Mean of x is 0, mean of y is 0 -> cov is 0.0 exactly
    assert abs(out["A"].iloc[3]) < 1e-15
    assert abs(out["A"].iloc[4]) < 1e-15
    assert abs(out["A"].iloc[5]) < 1e-15


# ---------------------------------------------------------------------------
# Scenario D: Constant and near-constant series
# ---------------------------------------------------------------------------

def test_d_constant_series_contract():
    """Verify behavior on constant series obeys the existing contract."""
    x_const = _make_frame([5.0, 5.0, 5.0, 5.0, 5.0])
    y_vary = _make_frame([1.0, 2.0, 3.0, 4.0, 5.0])

    cov_xy = ops.ts_cov(x_const, y_vary, window=4)
    corr_xy = ops.ts_corr(x_const, y_vary, window=4)
    beta_xy = ops.ts_beta(x_const, y_vary, window=4)  # cov(x, y) / var(y)
    beta_yx = ops.ts_beta(y_vary, x_const, window=4)  # cov(y, x) / var(x)

    assert cov_xy["A"].iloc[4] == pytest.approx(0.0, abs=1e-15)
    # Correlation undefined when variance is 0 -> NaN
    assert np.isnan(corr_xy["A"].iloc[4])
    # Beta with x as dependent has 0 numerator, positive denominator -> 0.0
    assert beta_xy["A"].iloc[4] == pytest.approx(0.0, abs=1e-15)
    # Beta with x as regressor has 0 denominator -> guarded to NaN
    assert np.isnan(beta_yx["A"].iloc[4])


# ---------------------------------------------------------------------------
# Scenario E: Pairwise NaN handling and alignment
# ---------------------------------------------------------------------------

def test_e_pairwise_nan_handling():
    """Verify incomplete pairs are excluded and complete pairs counted correctly."""
    x = _make_frame([1.0, np.nan, 3.0, 4.0, 5.0])
    y = _make_frame([1.0, 2.0, np.nan, 4.0, 5.0])

    # In window [0..4]:
    # idx 0: both valid
    # idx 1: x is NaN
    # idx 2: y is NaN
    # idx 3: both valid
    # idx 4: both valid
    # Total valid pairs = 3 (idx 0, 3, 4)

    cnt, mx, my, vx, vy, cov = _pairwise_moments(x, y, window=5, min_periods=4)
    # min_periods=4 > 3 valid pairs -> NaN
    assert np.isnan(cov["A"].iloc[4])
    assert cnt["A"].iloc[4] == 3.0

    cnt2, mx2, my2, vx2, vy2, cov2 = _pairwise_moments(x, y, window=5, min_periods=3)
    # min_periods=3 <= 3 valid pairs -> valid
    assert np.isfinite(cov2["A"].iloc[4])
    # The valid pairs are (1,1), (4,4), (5,5)
    exp_cov = np.cov([1.0, 4.0, 5.0], [1.0, 4.0, 5.0], ddof=0)[0, 1]
    assert cov2["A"].iloc[4] == pytest.approx(exp_cov, rel=1e-12)


def test_e_alignment_union_preservation():
    """Verify non-overlapping symbols in outer-join are properly preserved as NaN."""
    idx = pd.date_range("2025-01-01", periods=5, freq="h", tz="UTC")
    df_x = pd.DataFrame({"BTC": [1.0, 2.0, 3.0, 4.0, 5.0], "ETH": [2.0, 3.0, 4.0, 5.0, 6.0]}, index=idx)
    df_y = pd.DataFrame({"ETH": [3.0, 4.0, 5.0, 6.0, 7.0], "SOL": [1.0, 2.0, 3.0, 4.0, 5.0]}, index=idx)

    res = ops.ts_cov(df_x, df_y, window=3)
    assert list(res.columns) == ["BTC", "ETH", "SOL"]
    assert res["BTC"].isna().all()
    assert res["SOL"].isna().all()
    assert res["ETH"].iloc[2:].notna().all()


# ---------------------------------------------------------------------------
# Scenario F: Small sample and insufficient observations
# ---------------------------------------------------------------------------

def test_f_small_sample_and_insufficient_observations():
    """Verify behavior when sample count is less than min_periods."""
    df = _make_frame([1.0, 2.0, 3.0, 4.0, 5.0])
    cnt, mx, my, vx, vy, cov = _pairwise_moments(df, df, window=5, min_periods=3)

    # Observations at row 0 (1 obs) and row 1 (2 obs) are < min_periods (3)
    assert np.isnan(cov["A"].iloc[0])
    assert np.isnan(cov["A"].iloc[1])
    assert np.isfinite(cov["A"].iloc[2])
    assert cnt["A"].iloc[0] == 1.0
    assert cnt["A"].iloc[1] == 2.0
    assert cnt["A"].iloc[2] == 3.0


# ---------------------------------------------------------------------------
# Scenario G: Downstream operators
# ---------------------------------------------------------------------------

def test_g_downstream_operators_adversarial():
    """Verify ts_beta and ts_regression_residual remain accurate under large offsets."""
    c = 1e9
    # y = 2 * x (shifted)
    x_vals = [c + 1.0, c + 2.0, c + 3.0, c + 4.0, c + 5.0]
    y_vals = [c + 2.0, c + 4.0, c + 6.0, c + 8.0, c + 10.0]

    df_x = _make_frame(x_vals)
    df_y = _make_frame(y_vals)

    beta = ops.ts_beta(df_y, df_x, window=5)  # cov(y, x) / var(x) = 2.0
    assert beta["A"].iloc[-1] == pytest.approx(2.0, rel=1e-12)

    # Since y is an exact linear function of x, residual must be 0.0
    resid = ops.ts_regression_residual(df_y, df_x, window=5)
    assert resid["A"].iloc[-1] == pytest.approx(0.0, abs=1e-6)


# ---------------------------------------------------------------------------
# Scenario H: Production-scale sanity check
# ---------------------------------------------------------------------------

def test_h_production_scale_sanity_check():
    """Test on representative production data or production-scale matrix."""
    cache_path = MATRIX_CACHE_DIR / "close__1h__last.parquet"
    vol_path = MATRIX_CACHE_DIR / "volume__1h__last.parquet"

    if cache_path.exists() and vol_path.exists():
        close = pd.read_parquet(cache_path)
        vol = pd.read_parquet(vol_path)

        # Slice 20 symbols over 2,000 bars
        symbols = close.columns[:20]
        c_sub = close.iloc[-2000:][symbols]
        v_sub = vol.iloc[-2000:][symbols]
    else:
        # Synthetic production-scale matrix
        rng = np.random.default_rng(99)
        idx = pd.date_range("2023-01-01", periods=2000, freq="h", tz="UTC")
        cols = [f"SYM_{i}" for i in range(20)]
        c_sub = pd.DataFrame(rng.standard_normal((2000, 20)) * 100 + 1000, index=idx, columns=cols)
        v_sub = pd.DataFrame(rng.standard_normal((2000, 20)) * 50 + 500, index=idx, columns=cols)

    cov = ops.ts_cov(c_sub, v_sub, window=20, min_periods=10)
    corr = ops.ts_corr(c_sub, v_sub, window=20, min_periods=10)

    # Verify no infinities
    assert not np.isinf(cov.to_numpy()).any()
    assert not np.isinf(corr.to_numpy()).any()

    # Verify bounds for correlation
    valid_corr = corr.to_numpy()
    valid_corr = valid_corr[~np.isnan(valid_corr)]
    assert valid_corr.min() >= -1.0 - 1e-12
    assert valid_corr.max() <= 1.0 + 1e-12
