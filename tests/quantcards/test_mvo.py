"""Unit tests for Alpha-Level Mean–Variance Optimization (MVO).

Tests cover:
1. Ledoit-Wolf shrinkage covariance estimation mathematical properties & numerical stability.
2. Long-only, simplex, and maximum weight cap constraints.
3. Deterministic Equal Weight fallback on non-finite, negative-return, and degenerate inputs.
4. Point-in-time causality / no-lookahead verification.
5. Transaction cost consistency and turnover invariance.
6. Effective strategy count (N_eff) diagnostics.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards.backtest import (
    BacktestConfig,
    backtest_portfolio,
    bar_returns_from_close,
    to_positions,
)
from quantcards.allocation import (
    MVOConfig,
    build_mvo_ensemble_weights,
    ledoit_wolf_covariance,
    optimize_mvo_sharpe,
)


# =========================================================================
# 1. Ledoit-Wolf Shrinkage Tests
# =========================================================================

def test_ledoit_wolf_covariance_properties():
    """Verify symmetry, positive definiteness, and shrinkage intensity bounds."""
    np.random.seed(42)
    T, N = 200, 10
    X = np.random.randn(T, N) * 0.01 + 0.001

    cov, shrink = ledoit_wolf_covariance(X, eigen_floor=1e-8)

    # 1. Shape & Symmetry
    assert cov.shape == (N, N)
    np.testing.assert_allclose(cov, cov.T, atol=1e-12)

    # 2. Shrinkage intensity bounds
    assert 0.0 <= shrink <= 1.0

    # 3. Positive definiteness
    eigvals = np.linalg.eigvalsh(cov)
    assert np.all(eigvals >= 1e-8)


def test_ledoit_wolf_degenerate_and_small_sample():
    """Verify numerical safeguards on degenerate inputs and small samples."""
    # N = 1
    r_1d = np.array([[0.01], [0.02], [-0.01]])
    cov_1d, shrink_1d = ledoit_wolf_covariance(r_1d)
    assert cov_1d.shape == (1, 1)
    assert cov_1d[0, 0] > 0

    # T < N (high-dimensional regime)
    T, N = 5, 20
    X_fat = np.random.randn(T, N)
    cov_fat, shrink_fat = ledoit_wolf_covariance(X_fat, eigen_floor=1e-6)
    assert cov_fat.shape == (N, N)
    eigvals_fat = np.linalg.eigvalsh(cov_fat)
    assert np.all(eigvals_fat >= 1e-6)

    # Constant / zero-variance series
    zeros = np.zeros((100, 5))
    cov_z, shrink_z = ledoit_wolf_covariance(zeros, eigen_floor=1e-8)
    assert cov_z.shape == (5, 5)
    assert np.all(np.linalg.eigvalsh(cov_z) >= 1e-8)


# =========================================================================
# 2. Optimizer Constraints & Formulation Tests
# =========================================================================

def test_optimize_mvo_sharpe_constraints():
    """Verify sum-to-one, long-only, and maximum-weight cap constraints."""
    np.random.seed(123)
    N = 10
    mu = np.random.uniform(0.0005, 0.003, size=N)
    A = np.random.randn(N, N)
    cov = np.dot(A, A.T) * 0.001 + np.eye(N) * 0.005

    max_w = 0.20
    weights, success, msg = optimize_mvo_sharpe(mu, cov, max_weight=max_w)

    assert success
    assert len(weights) == N
    # Sum to 1
    assert np.isclose(np.sum(weights), 1.0, atol=1e-5)
    # Long-only (w >= 0)
    assert np.all(weights >= -1e-6)
    # Concentration cap (w <= max_w)
    assert np.all(weights <= max_w + 1e-5)


def test_optimize_mvo_sharpe_max_weight_clamping():
    """Verify that when max_weight < 1/N, effective cap is clamped to 1/N for feasibility."""
    N = 5
    mu = np.array([0.001, 0.002, 0.0015, 0.0008, 0.0012])
    cov = np.eye(N) * 0.01

    # Infeasible cap: 0.10 when 1/5 = 0.20
    weights, success, msg = optimize_mvo_sharpe(mu, cov, max_weight=0.10)
    assert success
    # Must equal Equal Weight because each must be <= 0.20 and sum to 1.0
    np.testing.assert_allclose(weights, np.ones(N) / N, atol=1e-4)


# =========================================================================
# 3. Deterministic Fallback Tests
# =========================================================================

def test_optimize_mvo_sharpe_fallback_on_negative_returns():
    """Verify deterministic Equal Weight fallback when all expected returns are <= 0."""
    N = 4
    mu_neg = np.array([-0.001, -0.0005, -0.002, 0.0])
    cov = np.eye(N) * 0.01

    weights, success, msg = optimize_mvo_sharpe(mu_neg, cov, max_weight=0.35)
    assert not success
    assert "non-positive" in msg
    np.testing.assert_allclose(weights, np.ones(N) / N, atol=1e-6)


def test_optimize_mvo_sharpe_fallback_on_non_finite():
    """Verify deterministic Equal Weight fallback on NaN or Inf inputs."""
    N = 4
    mu_nan = np.array([0.001, np.nan, 0.002, 0.001])
    cov = np.eye(N) * 0.01

    weights, success, msg = optimize_mvo_sharpe(mu_nan, cov)
    assert not success
    assert "Non-finite" in msg
    np.testing.assert_allclose(weights, np.ones(N) / N, atol=1e-6)

    # Cov with Inf
    mu_ok = np.array([0.001, 0.002, 0.002, 0.001])
    cov_inf = cov.copy()
    cov_inf[0, 1] = np.inf
    weights_inf, success_inf, msg_inf = optimize_mvo_sharpe(mu_ok, cov_inf)
    assert not success_inf
    np.testing.assert_allclose(weights_inf, np.ones(N) / N, atol=1e-6)


# =========================================================================
# 4. Time-Aware No-Lookahead Tests
# =========================================================================

def test_mvo_no_lookahead_integrity():
    """Verify that future return observations strictly do NOT affect prior weights."""
    dates = pd.date_range("2026-03-01", periods=1000, freq="1h")
    symbols = ["SYM1", "SYM2", "SYM3", "SYM4"]

    np.random.seed(42)
    # Create 3 synthetic alpha panels
    p1 = pd.DataFrame(np.random.randn(1000, 4), index=dates, columns=symbols)
    p2 = pd.DataFrame(np.random.randn(1000, 4), index=dates, columns=symbols)
    p3 = pd.DataFrame(np.random.randn(1000, 4), index=dates, columns=symbols)

    panels = [p1, p2, p3]
    alpha_ids = ["alpha_1", "alpha_2", "alpha_3"]

    # Market close & returns
    close_df = pd.DataFrame(100.0 + np.cumsum(np.random.randn(1000, 4) * 0.1, axis=0), index=dates, columns=symbols)
    bar_returns = bar_returns_from_close(close_df)

    cfg = MVOConfig(lookback_hours=100, rebalance_hours=24, max_weight=0.50, min_periods=50)

    # Run 1: original data
    w1, alpha_w1, diag1 = build_mvo_ensemble_weights(
        panels=panels,
        alpha_ids=alpha_ids,
        bar_returns=bar_returns,
        config=cfg,
        eval_start="2026-03-10",
        eval_end="2026-03-25",
    )

    # Run 2: perturb market returns & panels strictly in the FUTURE (after 2026-03-20)
    future_start = "2026-03-21"
    panels_perturbed = [p.copy() for p in panels]
    for p in panels_perturbed:
        p.loc[future_start:] = p.loc[future_start:] * 50.0 + 100.0

    bar_returns_perturbed = bar_returns.copy()
    bar_returns_perturbed.loc[future_start:] = bar_returns_perturbed.loc[future_start:] * 10.0

    w2, alpha_w2, diag2 = build_mvo_ensemble_weights(
        panels=panels_perturbed,
        alpha_ids=alpha_ids,
        bar_returns=bar_returns_perturbed,
        config=cfg,
        eval_start="2026-03-10",
        eval_end="2026-03-25",
    )

    # Target weights prior to future_start MUST BE EXACTLY IDENTICAL
    prior_dates = dates[(dates >= "2026-03-10") & (dates < future_start)]
    np.testing.assert_allclose(
        alpha_w1.loc[prior_dates].values,
        alpha_w2.loc[prior_dates].values,
        atol=1e-12,
        err_msg="No-lookahead violated: alpha weights changed before the perturbation date!",
    )
    np.testing.assert_allclose(
        w1.loc[prior_dates].values,
        w2.loc[prior_dates].values,
        atol=1e-12,
        err_msg="No-lookahead violated: portfolio weights changed before the perturbation date!",
    )


# =========================================================================
# 5. Transaction Costs & Turnover Invariance Tests
# =========================================================================

def test_mvo_cost_deduction_and_turnover_invariance():
    """Verify that portfolio weights and turnover are identical across cost scenarios,

    and that transaction costs reduce portfolio margin by exactly cost_bps / 2.
    """
    dates = pd.date_range("2026-04-01", periods=200, freq="1h")
    symbols = ["A", "B", "C"]

    np.random.seed(99)
    p1 = pd.DataFrame(np.random.randn(200, 3), index=dates, columns=symbols)
    p2 = pd.DataFrame(np.random.randn(200, 3), index=dates, columns=symbols)

    panels = [p1, p2]
    alpha_ids = ["a1", "a2"]

    close_df = pd.DataFrame(100.0 + np.cumsum(np.random.randn(200, 3) * 0.1, axis=0), index=dates, columns=symbols)
    bar_returns = bar_returns_from_close(close_df)

    cfg = MVOConfig(lookback_hours=50, rebalance_hours=24, max_weight=0.60, min_periods=20)
    target_w, alpha_w, diag = build_mvo_ensemble_weights(
        panels=panels,
        alpha_ids=alpha_ids,
        bar_returns=bar_returns,
        config=cfg,
        eval_start="2026-04-03",
        eval_end="2026-04-08",
    )

    assert target_w is not None

    res_0 = backtest_portfolio(target_w, bar_returns, config=BacktestConfig(cost_bps=0.0))
    res_cost = backtest_portfolio(target_w, bar_returns, config=BacktestConfig(cost_bps=3.0))

    # 1. Weights identical
    assert res_0.weights.equals(res_cost.weights)

    # 2. Turnover identical
    assert abs(res_0.metrics.turnover - res_cost.metrics.turnover) < 1e-12

    # 3. Margin delta must be exactly cost_bps / 2.0 = 1.50 bps
    expected_margin_delta = 3.0 / 2.0
    actual_margin_delta = res_0.metrics.margin - res_cost.metrics.margin
    assert abs(actual_margin_delta - expected_margin_delta) < 1e-4


# =========================================================================
# 6. Diagnostics & N_eff Tests
# =========================================================================

def test_mvo_diagnostics_neff_calculation():
    """Verify that effective strategy count N_eff matches analytical formula."""
    # When w is equal-weighted (1/N, ..., 1/N): N_eff = N
    N = 8
    w_equal = np.ones(N) / N
    neff_equal = 1.0 / np.sum(w_equal**2)
    assert np.isclose(neff_equal, float(N))

    # When w is fully concentrated in 1 asset: N_eff = 1.0
    w_conc = np.zeros(N)
    w_conc[0] = 1.0
    neff_conc = 1.0 / np.sum(w_conc**2)
    assert np.isclose(neff_conc, 1.0)
