"""Independent verification test suite for Section 2.2 of the audit task.

Verifies correlation calculations against trusted reference implementations (pandas / NumPy)
using synthetic return/signal panels with known properties:
1. Identical series (correlation = 1.0)
2. Negatively correlated series (correlation = -1.0)
3. Uncorrelated series (correlation ~ 0.0)
4. Correlation just below 0.70 (e.g. 0.6999)
5. Correlation exactly 0.70 within numerical tolerance
6. Correlation just above 0.70 (e.g. 0.7001)
7. Missing observations and mismatched timestamps
8. Constant series and insufficient observations (< 3 assets per timestamp)
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards.autoalpha.pca_qd import true_similarity
from quantcards.qualification.pool_aggregator import fast_true_similarity


def pandas_cross_sectional_similarity(df_a: pd.DataFrame, df_b: pd.DataFrame) -> float:
    """Independent reference implementation using pure pandas operations."""
    left, right = df_a.align(df_b, join="inner")
    both = left.notna() & right.notna()
    
    corrs = []
    for ts in left.index:
        valid_cols = both.loc[ts]
        if valid_cols.sum() < 3:
            continue
        row_a = left.loc[ts, valid_cols].astype(float)
        row_b = right.loc[ts, valid_cols].astype(float)
        
        # Pearson correlation across symbols at this timestamp
        std_a = row_a.std(ddof=0)
        std_b = row_b.std(ddof=0)
        if std_a < 1e-12 or std_b < 1e-12:
            continue
        corr = np.corrcoef(row_a.values, row_b.values)[0, 1]
        if np.isfinite(corr):
            corrs.append(corr)
            
    if not corrs:
        return float("nan")
    return float(np.mean(corrs))


# 1. Identical series
def test_identical_series():
    np.random.seed(101)
    df_a = pd.DataFrame(np.random.randn(50, 10))
    df_b = df_a.copy()

    ref = pandas_cross_sectional_similarity(df_a, df_b)
    ts = true_similarity(df_a, df_b)
    fast = fast_true_similarity(df_a, df_b)

    assert np.isclose(ref, 1.0, atol=1e-12)
    assert np.isclose(ts, 1.0, atol=1e-12)
    assert np.isclose(fast, 1.0, atol=1e-12)


# 2. Negatively correlated series
def test_negatively_correlated_series():
    np.random.seed(102)
    df_a = pd.DataFrame(np.random.randn(50, 10))
    df_b = -df_a

    ref = pandas_cross_sectional_similarity(df_a, df_b)
    ts = true_similarity(df_a, df_b)
    fast = fast_true_similarity(df_a, df_b)

    assert np.isclose(ref, -1.0, atol=1e-12)
    assert np.isclose(ts, -1.0, atol=1e-12)
    assert np.isclose(fast, -1.0, atol=1e-12)


# 3. Uncorrelated series
def test_uncorrelated_series():
    np.random.seed(103)
    # With large cross-section (500 assets), independent random normals average ~0 correlation
    df_a = pd.DataFrame(np.random.randn(100, 500))
    df_b = pd.DataFrame(np.random.randn(100, 500))

    ref = pandas_cross_sectional_similarity(df_a, df_b)
    ts = true_similarity(df_a, df_b)
    fast = fast_true_similarity(df_a, df_b)

    assert abs(ref) < 0.05
    assert np.isclose(ts, ref, atol=1e-12)
    assert np.isclose(fast, ref, atol=1e-12)


# 4. Correlation just below 0.70
def test_correlation_just_below_070():
    np.random.seed(104)
    # Generate X and Y such that corr(X, Y) = target = 0.6999
    target = 0.6999
    n_rows, n_cols = 100, 50
    x = np.random.randn(n_rows, n_cols)
    # demean each row
    x = x - x.mean(axis=1, keepdims=True)
    x = x / np.linalg.norm(x, axis=1, keepdims=True)
    
    # orthogonal noise
    z = np.random.randn(n_rows, n_cols)
    z = z - z.mean(axis=1, keepdims=True)
    proj = (x * z).sum(axis=1, keepdims=True) * x
    z_orth = z - proj
    z_orth = z_orth / np.linalg.norm(z_orth, axis=1, keepdims=True)
    
    y = target * x + np.sqrt(1 - target**2) * z_orth
    
    df_a = pd.DataFrame(x)
    df_b = pd.DataFrame(y)

    ref = pandas_cross_sectional_similarity(df_a, df_b)
    ts = true_similarity(df_a, df_b)
    fast = fast_true_similarity(df_a, df_b)

    assert np.isclose(ref, target, atol=1e-7)
    assert np.isclose(ts, target, atol=1e-7)
    assert np.isclose(fast, target, atol=1e-7)
    assert fast < 0.70


# 5. Correlation exactly 0.70 within numerical tolerance
def test_correlation_exactly_070():
    np.random.seed(105)
    target = 0.700000000000
    n_rows, n_cols = 100, 50
    x = np.random.randn(n_rows, n_cols)
    x = x - x.mean(axis=1, keepdims=True)
    x = x / np.linalg.norm(x, axis=1, keepdims=True)
    
    z = np.random.randn(n_rows, n_cols)
    z = z - z.mean(axis=1, keepdims=True)
    proj = (x * z).sum(axis=1, keepdims=True) * x
    z_orth = z - proj
    z_orth = z_orth / np.linalg.norm(z_orth, axis=1, keepdims=True)
    
    y = target * x + np.sqrt(1 - target**2) * z_orth
    
    df_a = pd.DataFrame(x)
    df_b = pd.DataFrame(y)

    ref = pandas_cross_sectional_similarity(df_a, df_b)
    ts = true_similarity(df_a, df_b)
    fast = fast_true_similarity(df_a, df_b)

    assert np.isclose(ref, 0.70, atol=1e-7)
    assert np.isclose(ts, 0.70, atol=1e-7)
    assert np.isclose(fast, 0.70, atol=1e-7)
    # Check threshold comparison
    threshold = 0.70
    assert abs(fast) >= threshold or np.isclose(fast, threshold, atol=1e-7)


# 6. Correlation just above 0.70
def test_correlation_just_above_070():
    np.random.seed(106)
    target = 0.7001
    n_rows, n_cols = 100, 50
    x = np.random.randn(n_rows, n_cols)
    x = x - x.mean(axis=1, keepdims=True)
    x = x / np.linalg.norm(x, axis=1, keepdims=True)
    
    z = np.random.randn(n_rows, n_cols)
    z = z - z.mean(axis=1, keepdims=True)
    proj = (x * z).sum(axis=1, keepdims=True) * x
    z_orth = z - proj
    z_orth = z_orth / np.linalg.norm(z_orth, axis=1, keepdims=True)
    
    y = target * x + np.sqrt(1 - target**2) * z_orth
    
    df_a = pd.DataFrame(x)
    df_b = pd.DataFrame(y)

    ref = pandas_cross_sectional_similarity(df_a, df_b)
    ts = true_similarity(df_a, df_b)
    fast = fast_true_similarity(df_a, df_b)

    assert np.isclose(ref, target, atol=1e-7)
    assert np.isclose(ts, target, atol=1e-7)
    assert np.isclose(fast, target, atol=1e-7)
    assert fast > 0.70


# 7. Missing observations and mismatched timestamps
def test_missing_observations_and_mismatched_timestamps():
    np.random.seed(107)
    # Timestamps with misalignment
    idx_a = pd.date_range("2024-01-01", periods=100, freq="1h")
    idx_b = pd.date_range("2024-01-01 05:00:00", periods=100, freq="1h")  # 5-hour offset
    
    cols = [f"asset_{i}" for i in range(10)]
    df_a = pd.DataFrame(np.random.randn(100, 10), index=idx_a, columns=cols)
    df_b = pd.DataFrame(np.random.randn(100, 10), index=idx_b, columns=cols)
    
    # Introduce NaN gaps
    df_a.iloc[10:20, 0:3] = np.nan
    df_b.iloc[15:25, 2:5] = np.nan

    ref = pandas_cross_sectional_similarity(df_a, df_b)
    ts = true_similarity(df_a, df_b)
    
    # Note: fast_true_similarity operates on aligned arrays or aligned DataFrames
    # align them first as the aggregator does
    df_a_aligned, df_b_aligned = df_a.align(df_b, join="inner")
    fast = fast_true_similarity(df_a_aligned, df_b_aligned)

    assert np.isfinite(ref)
    assert np.isclose(ts, ref, atol=1e-12)
    assert np.isclose(fast, ref, atol=1e-12)


# 8. Constant series and insufficient observations
def test_constant_series_and_insufficient_observations():
    # 8a: Constant series across assets -> standard deviation is 0 -> denominator <= EPS -> excluded
    df_const_a = pd.DataFrame(np.full((50, 10), 5.0))
    df_const_b = pd.DataFrame(np.random.randn(50, 10))

    ref = pandas_cross_sectional_similarity(df_const_a, df_const_b)
    ts = true_similarity(df_const_a, df_const_b)
    fast = fast_true_similarity(df_const_a, df_const_b)

    assert np.isnan(ref)
    assert np.isnan(ts)
    assert np.isnan(fast)

    # 8b: Insufficient observations (< 3 valid symbols per timestamp) -> excluded
    df_few_a = pd.DataFrame(np.random.randn(50, 2))  # only 2 symbols
    df_few_b = pd.DataFrame(np.random.randn(50, 2))

    ref_few = pandas_cross_sectional_similarity(df_few_a, df_few_b)
    ts_few = true_similarity(df_few_a, df_few_b)
    fast_few = fast_true_similarity(df_few_a, df_few_b)

    assert np.isnan(ref_few)
    assert np.isnan(ts_few)
    assert np.isnan(fast_few)
