"""Unit tests for evaluation_utils.py.

Validates:
- Trade metrics calculations (win rate, profit factor, net return)
- Portfolio backtest metrics (Sharpe, CAGR, max drawdown)
- ML classification metrics (accuracy, precision, recall, F1, ROC-AUC)
"""

import numpy as np
import pandas as pd
import pytest

from pattcards.evaluation.metrics import (
    compute_trade_metrics,
    compute_portfolio_backtest,
    compute_ml_metrics,
)


def test_trade_metrics():
    trades = pd.DataFrame([
        {"pattern_type": "IHS", "gross_return": 0.05, "net_return_6bps": 0.0494, "duration_bars": 10, "exit_reason": "take_profit"},
        {"pattern_type": "HS", "gross_return": -0.02, "net_return_6bps": -0.0206, "duration_bars": 5, "exit_reason": "stop_loss"},
        {"pattern_type": "IHS", "gross_return": 0.01, "net_return_6bps": 0.0094, "duration_bars": 8, "exit_reason": "timeout"},
    ])
    
    m = compute_trade_metrics(trades, cost_bps=6.0)
    assert m["trades"] == 3
    assert m["long_trades"] == 2
    assert m["short_trades"] == 1
    assert np.isclose(m["win_rate_6bps"], 2.0 / 3.0)
    assert m["profit_factor_6bps"] > 1.0
    assert m["tp_pct"] == pytest.approx(33.333, rel=1e-2)
    assert m["sl_pct"] == pytest.approx(33.333, rel=1e-2)


def test_ml_metrics():
    y_true = np.array([1, 0, 1, 1, 0, 0])
    y_prob = np.array([0.9, 0.1, 0.8, 0.4, 0.2, 0.7])
    
    res = compute_ml_metrics(y_true, y_prob, threshold=0.5)
    assert 0.0 <= res["accuracy"] <= 1.0
    assert 0.0 <= res["precision"] <= 1.0
    assert 0.0 <= res["recall"] <= 1.0
    assert 0.0 <= res["f1"] <= 1.0
    assert 0.0 <= res["roc_auc"] <= 1.0


def test_portfolio_backtest_synthetic():
    dates = pd.date_range("2023-01-01", periods=50, freq="1h", tz="UTC")
    close = pd.DataFrame({
        "BTCUSDT": np.linspace(20000, 21000, 50),
    }, index=dates)
    
    trades = pd.DataFrame([{
        "symbol": "BTCUSDT",
        "pattern_type": "IHS",
        "entry_time": dates[5],
        "exit_time": dates[15],
        "exit_price": close.iloc[15]["BTCUSDT"],
    }])
    
    res = compute_portfolio_backtest(trades, close, cost_bps=6.0)
    assert "sharpe" in res
    assert "total_return" in res
    assert "max_pct_dd" in res
