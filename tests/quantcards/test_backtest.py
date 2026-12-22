"""Backtest engine and metric tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards.backtest import (
    BacktestConfig,
    backtest_alpha,
    backtest_portfolio,
    bar_returns_from_close,
    to_positions,
)
from shared.evaluation.metrics import (
    equity_curve,
    fitness_score,
    ic_summary,
    information_coefficient,
    max_drawdown,
    sharpe_ratio,
    turnover_series,
)
from quantcards.qualification.filters import (
    ICFilterConfig,
    MetricFilterConfig,
    ic_filter,
    metric_filter,
)


@pytest.fixture
def prices() -> pd.DataFrame:
    rng = np.random.default_rng(5)
    index = pd.date_range("2024-01-01", periods=500, freq="h", tz="UTC")
    steps = rng.standard_normal((500, 4)) * 0.01
    return pd.DataFrame(
        100.0 * np.exp(steps.cumsum(axis=0)),
        index=index,
        columns=["A", "B", "C", "D"],
    )


# -- positions ----------------------------------------------------------

def test_to_positions_is_dollar_neutral(prices):
    weights = to_positions(prices)
    sums = weights.sum(axis=1).dropna()
    np.testing.assert_allclose(sums.to_numpy(), 0.0, atol=1e-12)


def test_to_positions_has_unit_gross(prices):
    weights = to_positions(prices)
    gross = weights.abs().sum(axis=1).dropna()
    np.testing.assert_allclose(gross.to_numpy(), 1.0, atol=1e-12)


def test_to_positions_respects_min_names():
    index = pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC")
    alpha = pd.DataFrame({"A": [1.0, 1.0], "B": [2.0, np.nan]}, index=index)
    weights = to_positions(alpha, min_names=2)
    assert weights.iloc[0].notna().all()
    assert weights.iloc[1].isna().all()


def test_to_positions_constant_row_is_nan():
    index = pd.date_range("2024-01-01", periods=1, freq="h", tz="UTC")
    alpha = pd.DataFrame({"A": [3.0], "B": [3.0], "C": [3.0]}, index=index)
    assert to_positions(alpha).iloc[0].isna().all()


# -- execution lag (the structural look-ahead guard) --------------------

def test_execution_lag_prevents_same_bar_fill():
    """A signal that perfectly predicts the *current* bar must not profit.

    Without the shift(1) guard this alpha would be a money printer, which is the
    classic look-ahead bug this test exists to catch.
    """
    index = pd.date_range("2024-01-01", periods=8, freq="h", tz="UTC")
    flip = [0.01, -0.01, 0.01, -0.01, 0.01, -0.01, 0.01, -0.01]
    bar_return = pd.DataFrame(
        {
            "A": flip,
            "B": [-v for v in flip],
            "C": flip,
            "D": [-v for v in flip],
        },
        index=index,
    )
    # Cheating alpha: exactly equals the contemporaneous return.
    cheating = bar_return.copy()

    lagged = backtest_alpha(cheating, bar_return)

    # The returns alternate sign, so a one-bar-stale position is always wrong:
    # profit is strictly negative instead of the +perfect score it would get if
    # the position were filled on the signal bar itself.
    assert lagged.metrics.total_return < 0

    # Sanity: the alpha really is perfectly predictive of its own bar.
    same_bar = (cheating * bar_return).sum(axis=1).sum()
    assert same_bar > 0


def test_execution_lag_zero_is_rejected():
    with pytest.raises(ValueError, match="execution_lag"):
        BacktestConfig(execution_lag=0)


def test_negative_cost_rejected():
    with pytest.raises(ValueError):
        BacktestConfig(cost_bps=-1.0)


def test_future_data_does_not_change_past_pnl(prices):
    """Corrupting the tail must not change earlier returns."""
    bar_return = bar_returns_from_close(prices)
    alpha = prices.rank(axis=1)

    before = backtest_alpha(alpha, bar_return).returns

    corrupted_alpha = alpha.copy()
    corrupted_bar = bar_return.copy()
    corrupted_alpha.iloc[400:] = 999.0
    corrupted_bar.iloc[400:] = 0.5

    after = backtest_alpha(corrupted_alpha, corrupted_bar).returns

    pd.testing.assert_series_equal(before.iloc[:399], after.iloc[:399])


# -- metrics ------------------------------------------------------------

def test_sharpe_of_constant_returns_is_nan():
    series = pd.Series([0.01] * 10)
    assert np.isnan(sharpe_ratio(series, 8760))


def test_sharpe_sign_follows_mean():
    index = pd.date_range("2024-01-01", periods=100, freq="h", tz="UTC")
    rng = np.random.default_rng(1)
    positive = pd.Series(rng.standard_normal(100) * 0.01 + 0.02, index=index)
    assert sharpe_ratio(positive, 8760) > 0
    assert sharpe_ratio(-positive, 8760) < 0


def test_max_drawdown_known_case():
    returns = pd.Series([0.1, -0.3, 0.05])
    # equity: 1.1, 0.8, 0.85 -> peak 1.1, trough 0.8
    assert max_drawdown(returns) == pytest.approx(0.30)


def test_max_drawdown_monotone_gain_is_zero():
    assert max_drawdown(pd.Series([0.01, 0.01, 0.01])) == pytest.approx(0.0)


def test_equity_curve_starts_at_one():
    curve = equity_curve(pd.Series([0.1, 0.1]))
    assert curve.iloc[0] == pytest.approx(1.1)


def test_turnover_of_static_book_is_zero():
    index = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")
    weights = pd.DataFrame({"A": [0.5] * 3, "B": [-0.5] * 3}, index=index)
    assert turnover_series(weights).iloc[1:].sum() == pytest.approx(0.0)


def test_turnover_of_full_flip_is_two():
    index = pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC")
    weights = pd.DataFrame({"A": [0.5, -0.5], "B": [-0.5, 0.5]}, index=index)
    assert turnover_series(weights).iloc[1] == pytest.approx(2.0)


def test_fitness_rewards_lower_turnover():
    high = fitness_score(2.0, 1.0, 1.0)
    low = fitness_score(2.0, 1.0, 0.25)
    assert low > high


# -- IC -----------------------------------------------------------------

def test_ic_of_perfect_signal_is_one():
    index = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")
    signal = pd.DataFrame(
        {"A": [1.0, 1.0, 1.0], "B": [2.0, 2.0, 2.0], "C": [3.0, 3.0, 3.0]},
        index=index,
    )
    forward = signal * 0.01
    ic = information_coefficient(signal, forward).dropna()
    np.testing.assert_allclose(ic.to_numpy(), 1.0)


def test_ic_of_inverted_signal_is_minus_one():
    index = pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC")
    signal = pd.DataFrame(
        {"A": [1.0, 1.0], "B": [2.0, 2.0], "C": [3.0, 3.0]}, index=index
    )
    ic = information_coefficient(signal, -signal).dropna()
    np.testing.assert_allclose(ic.to_numpy(), -1.0)


def test_ic_needs_three_symbols():
    index = pd.date_range("2024-01-01", periods=1, freq="h", tz="UTC")
    signal = pd.DataFrame({"A": [1.0], "B": [2.0]}, index=index)
    assert information_coefficient(signal, signal).isna().all()


def test_ic_is_rank_based_and_scale_invariant():
    index = pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC")
    signal = pd.DataFrame(
        {"A": [1.0, 1.0], "B": [2.0, 2.0], "C": [3.0, 3.0]}, index=index
    )
    forward = pd.DataFrame(
        {"A": [0.01, 0.01], "B": [0.02, 0.02], "C": [50.0, 50.0]}, index=index
    )
    ic = information_coefficient(signal, forward).dropna()
    np.testing.assert_allclose(ic.to_numpy(), 1.0)


def test_ic_summary_reports_ir_and_tstat():
    series = pd.Series([0.1, 0.2, 0.15, 0.05])
    mean, ir, t_stat = ic_summary(series)
    assert mean == pytest.approx(0.125)
    assert ir > 0
    assert t_stat == pytest.approx(ir * 2.0)


# -- costs --------------------------------------------------------------

def test_costs_reduce_returns(prices):
    bar_return = bar_returns_from_close(prices)
    weights = to_positions(prices.rank(axis=1))

    gross = backtest_portfolio(weights, bar_return, config=BacktestConfig())
    net = backtest_portfolio(
        weights, bar_return, config=BacktestConfig(cost_bps=10.0)
    )

    assert net.metrics.total_return < gross.metrics.total_return


def test_zero_cost_matches_frictionless(prices):
    bar_return = bar_returns_from_close(prices)
    weights = to_positions(prices.rank(axis=1))
    a = backtest_portfolio(weights, bar_return, config=BacktestConfig(cost_bps=0.0))
    b = backtest_portfolio(weights, bar_return)
    pd.testing.assert_series_equal(a.returns, b.returns)


# -- bar returns --------------------------------------------------------

def test_bar_returns_are_backward_looking():
    index = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")
    close = pd.DataFrame({"A": [100.0, 110.0, 121.0]}, index=index)
    out = bar_returns_from_close(close)["A"]
    assert np.isnan(out.iloc[0])
    assert out.iloc[1] == pytest.approx(0.10)


def test_bar_returns_zero_price_is_nan():
    index = pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC")
    close = pd.DataFrame({"A": [0.0, 5.0]}, index=index)
    assert np.isnan(bar_returns_from_close(close)["A"].iloc[1])


# -- result shape -------------------------------------------------------

def test_result_contains_yearly_table(prices):
    bar_return = bar_returns_from_close(prices)
    result = backtest_alpha(prices.rank(axis=1), bar_return)
    assert not result.yearly.empty
    assert "sharpe" in result.yearly.columns


def test_mismatched_symbols_raise(prices):
    other = prices.rename(columns={c: f"Z{c}" for c in prices.columns})
    with pytest.raises(ValueError, match="share no symbols"):
        backtest_alpha(prices, bar_returns_from_close(other))


# -- filters ------------------------------------------------------------

def test_ic_filter_rejects_low_ic(prices):
    rng = np.random.default_rng(9)
    noise = pd.DataFrame(
        rng.standard_normal(prices.shape), index=prices.index, columns=prices.columns
    )
    forward = pd.DataFrame(
        rng.standard_normal(prices.shape), index=prices.index, columns=prices.columns
    )
    result = ic_filter(noise, forward, ICFilterConfig(min_abs_ic=0.5))
    assert not result.passed
    assert result.reason == "low_ic"


def test_ic_filter_rejects_short_history(prices):
    result = ic_filter(
        prices.iloc[:10], prices.iloc[:10], ICFilterConfig(min_observations=100)
    )
    assert not result.passed
    assert result.reason == "insufficient_observations"


def test_ic_filter_accepts_strong_signal(prices):
    signal = prices.rank(axis=1)
    result = ic_filter(signal, signal * 0.01, ICFilterConfig(min_abs_ic=0.5))
    assert result.passed


def test_metric_filter_reasons():
    from shared.evaluation.metrics import PerformanceMetrics

    config = MetricFilterConfig(
        min_sharpe=1.0, max_turnover=0.5, min_fitness=0.5, max_drawdown=0.3
    )

    assert metric_filter(
        PerformanceMetrics(sharpe=0.2, turnover=0.1, fitness=1.0, max_drawdown=0.1),
        config,
    ).reason == "low_sharpe"

    assert metric_filter(
        PerformanceMetrics(sharpe=2.0, turnover=0.9, fitness=1.0, max_drawdown=0.1),
        config,
    ).reason == "high_turnover"

    assert metric_filter(
        PerformanceMetrics(sharpe=2.0, turnover=0.1, fitness=0.1, max_drawdown=0.1),
        config,
    ).reason == "low_fitness"

    assert metric_filter(
        PerformanceMetrics(sharpe=2.0, turnover=0.1, fitness=1.0, max_drawdown=0.9),
        config,
    ).reason == "high_drawdown"

    assert metric_filter(
        PerformanceMetrics(sharpe=2.0, turnover=0.1, fitness=1.0, max_drawdown=0.1),
        config,
        pool_correlation=0.95,
    ).reason == "correlated_with_pool"

    assert metric_filter(
        PerformanceMetrics(sharpe=2.0, turnover=0.1, fitness=1.0, max_drawdown=0.1),
        config,
        pool_correlation=0.1,
    ).passed


def test_metric_filter_accepts_negative_sharpe_by_magnitude():
    from shared.evaluation.metrics import PerformanceMetrics

    result = metric_filter(
        PerformanceMetrics(sharpe=-2.0, turnover=0.1, fitness=-1.0, max_drawdown=0.1),
        MetricFilterConfig(),
    )
    assert result.passed
