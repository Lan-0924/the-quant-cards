"""Tests for four-portfolio transaction cost evaluation."""

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from quantcards.backtest import BacktestConfig, backtest_portfolio, to_positions
from scripts.quantcards.evaluate_alpha_pool import build_ensemble_weights, df_to_markdown_table


def test_four_portfolio_invariance_and_cost_application():
    """Verify mathematical invariance and exact cost deduction across 4 portfolios."""
    dates = pd.date_range("2026-04-01", periods=100, freq="1h")
    symbols = ["BTC", "ETH", "SOL", "BNB"]

    np.random.seed(42)
    # 3 mock alphas
    panel1 = pd.DataFrame(np.random.randn(100, 4), index=dates, columns=symbols)
    panel2 = pd.DataFrame(np.random.randn(100, 4), index=dates, columns=symbols)
    panel3 = pd.DataFrame(np.random.randn(100, 4), index=dates, columns=symbols)

    pool_panels = [panel1, panel2, panel3]
    qual_panels = [panel1, panel2]  # subset of pool

    pool_weights = build_ensemble_weights(pool_panels)
    qual_weights = build_ensemble_weights(qual_panels)

    assert pool_weights is not None
    assert qual_weights is not None

    bar_returns = pd.DataFrame(0.001 * np.random.randn(100, 4), index=dates, columns=symbols)

    # 4 portfolio backtests
    cfg_0 = BacktestConfig(cost_bps=0.0)
    cfg_3 = BacktestConfig(cost_bps=3.0)

    res_pool_0 = backtest_portfolio(pool_weights, bar_returns, config=cfg_0)
    res_pool_3 = backtest_portfolio(pool_weights, bar_returns, config=cfg_3)
    res_qual_0 = backtest_portfolio(qual_weights, bar_returns, config=cfg_0)
    res_qual_3 = backtest_portfolio(qual_weights, bar_returns, config=cfg_3)

    # 1. Weights invariance
    assert res_pool_0.weights.equals(res_pool_3.weights)
    assert res_qual_0.weights.equals(res_qual_3.weights)

    # 2. Turnover invariance
    assert abs(res_pool_0.metrics.turnover - res_pool_3.metrics.turnover) < 1e-12
    assert abs(res_qual_0.metrics.turnover - res_qual_3.metrics.turnover) < 1e-12

    # 3. Cost deduction: per-bar cost = turnover * (3.0 / 2e4)
    # Margin = total_pnl / sum(turnover) * 1e4
    # Margin delta must be exactly 3.0 / 2.0 = 1.50 bps
    assert abs((res_pool_0.metrics.margin - res_pool_3.metrics.margin) - 1.5) < 1e-4
    assert abs((res_qual_0.metrics.margin - res_qual_3.metrics.margin) - 1.5) < 1e-4


def test_df_to_markdown_table():
    """Verify dependency-free markdown table formatter."""
    df = pd.DataFrame([
        {"Universe": "Universe20", "Portfolio": "Alpha Pool", "Alpha Count": 87, "Cost (bps)": 0.0, "Net Sharpe": 1.063},
        {"Universe": "Universe20", "Portfolio": "Alpha Pool", "Alpha Count": 87, "Cost (bps)": 3.0, "Net Sharpe": -0.030},
    ])
    md = df_to_markdown_table(df)
    assert "| Universe | Portfolio | Alpha Count | Cost (bps) | Net Sharpe |" in md
    assert "| Universe20 | Alpha Pool | 87 | 0.0 | 1.063 |" in md
    assert "| Universe20 | Alpha Pool | 87 | 3.0 | -0.030 |" in md
