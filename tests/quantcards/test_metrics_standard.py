"""Hand-verifiable tests for the audited metric definitions (METRICS_AUDIT_REPORT.md).

Reference series used throughout::

    R      = [0, 0.10, -0.05, 0.02, -0.08, 0.03]
    E_t    = 1 + cumsum(R) = [1.00, 1.10, 1.05, 1.07, 0.99, 1.02]
    peak_t =                 [1.00, 1.10, 1.10, 1.10, 1.10, 1.10]
    DD_t   = E - peak      = [0, 0, -0.05, -0.03, -0.11, -0.08]
    MaxDD  = 0.11 (initial-capital units)
    mean   = 0.02 / 6
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from quantcards.backtest import BacktestConfig, backtest_portfolio
from quantcards.backtest.engine import to_positions
from shared.evaluation.metrics import (
    PERIODS_PER_YEAR_1H,
    PerformanceMetrics,
    annualized_return,
    annualized_return_from_metrics,
    annualized_volatility,
    cagr,
    calmar_from_metrics,
    calmar_ratio,
    cost_series,
    cumulative_cost,
    drawdown_from_equity,
    drawdown_series,
    equity_curve,
    ic_summary,
    information_coefficient,
    max_drawdown,
    normalize_metric_columns,
    rolling_sharpe,
    rolling_volatility,
    sharpe_ratio,
    turnover_from_weights,
    turnover_series,
)

PPY = PERIODS_PER_YEAR_1H  # 8760


@pytest.fixture
def r() -> pd.Series:
    idx = pd.date_range("2026-01-01", periods=6, freq="h", tz="UTC")
    return pd.Series([0.0, 0.10, -0.05, 0.02, -0.08, 0.03], index=idx)


# --------------------------------------------------------------------------- #
# Additive equity, MaxDD and its conventions
# --------------------------------------------------------------------------- #
def test_equity_curve_is_additive(r):
    np.testing.assert_allclose(equity_curve(r).to_numpy(), [1.00, 1.10, 1.05, 1.07, 0.99, 1.02])


def test_maxdd_by_hand(r):
    assert max_drawdown(r) == pytest.approx(0.11)


def test_drawdown_series_by_hand(r):
    np.testing.assert_allclose(drawdown_series(r).to_numpy(), [0, 0, -0.05, -0.03, -0.11, -0.08], atol=1e-15)
    assert -drawdown_series(r).min() == pytest.approx(max_drawdown(r))
    pd.testing.assert_series_equal(drawdown_from_equity(equity_curve(r)), drawdown_series(r))


def test_maxdd_is_initial_capital_units_and_can_exceed_one():
    # +0.5 then -2.0: E = [1.5, -0.5]; MaxDD = 2.0 initial-capital units (not a %).
    assert max_drawdown(pd.Series([0.5, -2.0])) == pytest.approx(2.0)


def test_maxdd_peak_excludes_initial_capital_f3():
    # Agreed convention: peaks over s >= 1. A loss on the very first bar is not a drawdown.
    assert max_drawdown(pd.Series([-0.10, 0.05])) == pytest.approx(0.0)
    # Every QuantCard backtest starts with R_1 = 0 (one-bar lag), so E_1 = E_0 and the
    # convention has no effect:
    assert max_drawdown(pd.Series([0.0, -0.10, 0.05])) == pytest.approx(0.10)


def test_maxdd_ignores_nan_bars(r):
    with_nan = r.copy()
    with_nan.iloc[2] = np.nan  # removes the -0.05 bar
    # E = [1, 1.10, 1.12, 1.04, 1.07] -> MaxDD = 1.12 - 1.04 = 0.08
    assert max_drawdown(with_nan) == pytest.approx(0.08)


# --------------------------------------------------------------------------- #
# Annualized return (F1) vs legacy CAGR, Calmar (F5)
# --------------------------------------------------------------------------- #
def test_annualized_return_by_hand(r):
    assert annualized_return(r, PPY) == pytest.approx(0.02 / 6 * 8760)  # 29.2


def test_legacy_cagr_compounds_additive_equity(r):
    # Legacy definition kept unchanged: E_T ** (PPY / T) - 1.
    assert cagr(r, PPY) == pytest.approx(1.02 ** (8760 / 6) - 1.0, rel=1e-9)
    # ...which is why it is not reported any more: it explodes relative to the arithmetic rate.
    assert cagr(r, PPY) > 1e6 * annualized_return(r, PPY)


def test_legacy_cagr_nan_when_equity_nonpositive():
    assert math.isnan(cagr(pd.Series([0.0, -1.5]), PPY))


def test_calmar_by_hand(r):
    assert calmar_ratio(r, PPY) == pytest.approx((0.02 / 6 * 8760) / 0.11)


def test_calmar_nan_without_drawdown():
    assert math.isnan(calmar_ratio(pd.Series([0.0, 0.01, 0.02]), PPY))


def test_metrics_record_helpers_match_series_functions(r):
    m = PerformanceMetrics(periods=6, total_return=0.02, max_drawdown=0.11)
    assert annualized_return_from_metrics(m, PPY) == pytest.approx(annualized_return(r, PPY))
    assert calmar_from_metrics(m, PPY) == pytest.approx(calmar_ratio(r, PPY))
    assert math.isnan(annualized_return_from_metrics(PerformanceMetrics(), PPY))


# --------------------------------------------------------------------------- #
# Sharpe / volatility (unchanged, verified against plain numpy)
# --------------------------------------------------------------------------- #
def test_sharpe_and_vol_match_numpy(r):
    x = r.to_numpy()
    sd = np.std(x, ddof=1)
    assert sharpe_ratio(r, PPY) == pytest.approx(x.mean() / sd * math.sqrt(8760))
    assert annualized_volatility(r, PPY) == pytest.approx(sd * math.sqrt(8760))


def test_rolling_sharpe_and_vol_match_numpy():
    rng = np.random.default_rng(0)
    s = pd.Series(rng.normal(0.001, 0.01, 50))
    rs = rolling_sharpe(s, 10, PPY)
    rv = rolling_volatility(s, 10, PPY)
    assert rs.iloc[:9].isna().all() and rv.iloc[:9].isna().all()
    w = s.iloc[20:30].to_numpy()
    assert rs.iloc[29] == pytest.approx(w.mean() / np.std(w, ddof=1) * math.sqrt(8760))
    assert rv.iloc[29] == pytest.approx(np.std(w, ddof=1) * math.sqrt(8760))
    # Zero-volatility window -> NaN, not inf.
    assert math.isnan(rolling_sharpe(pd.Series([0.01] * 5), 3, PPY).iloc[-1])


# --------------------------------------------------------------------------- #
# Turnover and transaction cost (F4, F10)
# --------------------------------------------------------------------------- #
def test_turnover_by_hand():
    w = pd.DataFrame({"A": [0.5, 0.5, -0.5], "B": [-0.5, -0.5, 0.5]})
    np.testing.assert_allclose(turnover_series(w).to_numpy(), [0.0, 0.0, 2.0])


def test_cost_series_round_trip_convention():
    t = pd.Series([0.0, 2.0, 1.0])
    # 6 bps round trip -> 3 bps per one-way leg.
    np.testing.assert_allclose(cost_series(t, 6.0).to_numpy(), [0.0, 2.0 * 3e-4, 1.0 * 3e-4])


def test_cumulative_cost_exact_vs_old_approximation():
    t = pd.Series([0.0, 1.0, 0.5, 0.5])
    rets = pd.Series([0.0, 0.01, np.nan, 0.02])  # bar 2 has unknown PnL
    exact = cumulative_cost(t, 6.0, rets)
    assert exact == pytest.approx((0.0 + 1.0 + 0.5) * 3e-4)
    # The old approximation used mean(turnover) over all bars * len(returns).
    old = t.mean() * len(rets) * (6.0 / 2e4)
    assert old == pytest.approx(2.0 * 3e-4)
    assert old != pytest.approx(exact)
    # Without NaN bars the two agree.
    assert cumulative_cost(t, 6.0) == pytest.approx(t.mean() * len(t) * 6.0 / 2e4)


def test_cost_reconciles_with_backtest():
    rng = np.random.default_rng(3)
    idx = pd.date_range("2026-01-01", periods=200, freq="h", tz="UTC")
    cols = list("ABCDEF")
    w = to_positions(pd.DataFrame(rng.normal(size=(200, 6)), index=idx, columns=cols))
    rets = pd.DataFrame(rng.normal(0, 0.01, (200, 6)), index=idx, columns=cols)
    gross = backtest_portfolio(w, rets, config=BacktestConfig(cost_bps=0.0))
    net = backtest_portfolio(w, rets, config=BacktestConfig(cost_bps=6.0))
    turn = turnover_from_weights(net.weights, net.returns.index)
    assert turn.dropna().mean() == pytest.approx(net.metrics.turnover, abs=1e-15)
    np.testing.assert_allclose((gross.returns - net.returns).to_numpy(), cost_series(turn, 6.0).to_numpy(), atol=1e-15)
    assert cumulative_cost(turn, 6.0, net.returns) == pytest.approx(gross.metrics.total_return - net.metrics.total_return, abs=1e-12)


# --------------------------------------------------------------------------- #
# Rank IC (F8: label only, formula unchanged)
# --------------------------------------------------------------------------- #
def test_rank_ic_by_hand():
    idx = pd.date_range("2026-01-01", periods=3, freq="h", tz="UTC")
    sig = pd.DataFrame([[1, 2, 3, 4], [4, 3, 2, 1], [1, 2, 3, np.nan]], index=idx, columns=list("ABCD"), dtype=float)
    fwd = pd.DataFrame([[0.1, 0.5, 0.9, 2.0], [0.1, 0.2, 0.3, 0.4], [3.0, 1.0, 2.0, 5.0]], index=idx, columns=list("ABCD"))
    ic = information_coefficient(sig, fwd)
    # Row 3 (A,B,C only): signal ranks [1,2,3], return ranks [3,1,2] -> Spearman = -0.5.
    np.testing.assert_allclose(ic.to_numpy(), [1.0, -1.0, -0.5])
    mean, ir, t = ic_summary(ic)
    sd = np.std([1.0, -1.0, -0.5], ddof=1)
    assert mean == pytest.approx(-0.5 / 3)
    assert ir == pytest.approx((-0.5 / 3) / sd)
    assert t == pytest.approx(ir * math.sqrt(3))


# --------------------------------------------------------------------------- #
# Column normalization
# --------------------------------------------------------------------------- #
def test_normalize_metric_columns():
    old = pd.DataFrame({"Max Drawdown": [0.2], "CAGR": [1.5], "Net Sharpe": [1.0]})
    new = normalize_metric_columns(old)
    assert list(new.columns) == ["MaxDD", "Legacy Additive-Equity Growth", "Net Sharpe"]
    # Already-standard frames are untouched.
    same = normalize_metric_columns(new)
    assert list(same.columns) == list(new.columns)
