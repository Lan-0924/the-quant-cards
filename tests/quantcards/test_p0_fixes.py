"""Regression test suite for verified P0 fixes:
1. CRITICAL-01 — Train/Test Universe Column Intersection Removal
2. HIGH-02 — Missing-Bar Return / PnL Crash Erasure Fix
3. HIGH-03 — Transaction-Cost Contract Resolution (Round-Trip)
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantcards.autoalpha import Executor, FeatureNode, OperatorNode
from quantcards.backtest import (
    BacktestConfig,
    backtest_alpha,
    backtest_portfolio,
    bar_returns_from_close,
)
from quantcards.backtest.engine import _pnl_from_weights
from scripts.quantcards.evaluate_alpha_pool import evaluate_pool


# ===========================================================================
# 1. CRITICAL-01: Split Independence / No Cross-Split Intersection
# ===========================================================================

def test_critical01_split_independence_in_evaluate_pool(tmp_path: Path, monkeypatch):
    """Prove train and OOS retain their respective symbols without cross-split intersection.

    Train has symbols [SYM_TRAIN_ONLY, SYM_COMMON_1, SYM_COMMON_2]
    OOS has symbols   [SYM_COMMON_1, SYM_COMMON_2, SYM_OOS_ONLY]

    Under the old bug: common intersection discarded SYM_TRAIN_ONLY and SYM_OOS_ONLY.
    Under the fix: train retains SYM_TRAIN_ONLY; OOS retains SYM_OOS_ONLY.
    """
    n_bars_train = 60
    n_bars_test = 40
    train_dates = pd.date_range("2024-01-01", periods=n_bars_train, freq="1h", tz="UTC")
    test_dates = pd.date_range("2024-02-01", periods=n_bars_test, freq="1h", tz="UTC")

    train_symbols = ["SYM_TRAIN_ONLY", "SYM_COMMON_1", "SYM_COMMON_2"]
    test_symbols = ["SYM_COMMON_1", "SYM_COMMON_2", "SYM_OOS_ONLY"]

    train_matrices = {
        "close": pd.DataFrame(
            100.0 + np.random.default_rng(1).normal(0, 1, size=(n_bars_train, 3)),
            index=train_dates,
            columns=train_symbols,
        ),
        "volume": pd.DataFrame(
            1000.0 + np.random.default_rng(2).normal(0, 10, size=(n_bars_train, 3)),
            index=train_dates,
            columns=train_symbols,
        ),
    }

    test_matrices = {
        "close": pd.DataFrame(
            100.0 + np.random.default_rng(3).normal(0, 1, size=(n_bars_test, 3)),
            index=test_dates,
            columns=test_symbols,
        ),
        "volume": pd.DataFrame(
            1000.0 + np.random.default_rng(4).normal(0, 10, size=(n_bars_test, 3)),
            index=test_dates,
            columns=test_symbols,
        ),
    }

    class MockMatrixStore:
        def __init__(self, config=None):
            pass

        def load_universe_matrix(self, feat, universe, freq="1h", method="last", start=None, end=None):
            # Differentiate train vs test via start date
            if start and "2024-01" in str(start):
                return train_matrices.get(feat, train_matrices["close"])
            return test_matrices.get(feat, test_matrices["close"])

    import scripts.quantcards.evaluate_alpha_pool as eval_mod
    monkeypatch.setattr(eval_mod, "MatrixStore", MockMatrixStore)

    executors = []
    orig_executor = eval_mod.Executor

    def tracking_executor(matrices, validate=False):
        exc = orig_executor(matrices, validate=validate)
        executors.append(exc)
        return exc

    monkeypatch.setattr(eval_mod, "Executor", tracking_executor)

    # Simple alpha candidate: ts_delta(close:last, 2)
    leaf = FeatureNode("close", "last")
    cand = OperatorNode("ts_delta", (leaf,), (("window", 2),))

    pool_data = {
        "universe": "MockUniverse",
        "seed": 42,
        "train_start": "2024-01-01",
        "train_end": "2024-01-03",
        "test_start": "2024-02-01",
        "test_end": "2024-02-03",
        "count": 1,
        "alphas": [
            {
                "alpha_id": cand.alpha_id(),
                "expression": cand.to_string(),
                "sign": 1.0,
                "depth": cand.depth,
                "fitness": 0.5,
                "ic": 0.05,
                "ic_ir": 1.0,
                "t_stat": 2.5,
                "observations": 50,
                "node": cand.to_dict(),
            }
        ],
    }

    pool_file = tmp_path / "alpha_pool.json"
    pool_file.write_text(json.dumps(pool_data), encoding="utf-8")

    out_dir = tmp_path / "eval_out"
    result = evaluate_pool(
        pool_path=pool_file,
        out_dir=out_dir,
        min_abs_ic=0.0001,
        min_observations=10,
        min_sharpe=-10.0,
        skip_plot=True,
    )

    # 1. Proves symbol present only in train remains in train
    # 2. Proves symbol present only in OOS remains in OOS
    # 3. Proves no cross-split intersection occurs
    assert len(executors) == 2
    is_executor = executors[0]
    oos_executor = executors[1]

    # Verify is_executor retains train-only symbol and test-only is absent
    assert "SYM_TRAIN_ONLY" in is_executor.columns
    assert "SYM_OOS_ONLY" not in is_executor.columns
    assert list(is_executor.columns) == train_symbols

    # Verify oos_executor retains OOS-only symbol and train-only is absent
    assert "SYM_OOS_ONLY" in oos_executor.columns
    assert "SYM_TRAIN_ONLY" not in oos_executor.columns
    assert list(oos_executor.columns) == test_symbols

    # Verify evaluated results generated artifacts correctly
    summary_path = out_dir / "qualification_summary.json"
    assert summary_path.exists()


def test_critical01_intra_split_column_alignment():
    """Verify that feature matrices within the same split are aligned to the reference matrix."""
    dates = pd.date_range("2024-01-01", periods=10, freq="1h")
    ref_matrix = pd.DataFrame(100.0, index=dates, columns=["BTC", "ETH", "SOL"])
    other_matrix = pd.DataFrame(500.0, index=dates, columns=["BTC", "SOL"])

    train = {"close:last": ref_matrix, "volume:mean": other_matrix}

    ref_key = "close:last" if "close:last" in train else next(iter(train))
    train_cols = train[ref_key].columns
    train = {k: v.reindex(columns=train_cols) for k, v in train.items()}

    # All matrices share the exact columns of the split reference
    assert list(train["close:last"].columns) == ["BTC", "ETH", "SOL"]
    assert list(train["volume:mean"].columns) == ["BTC", "ETH", "SOL"]
    # Missing column in other_matrix is filled with NaN (dynamic universe/missing contract)
    assert train["volume:mean"]["ETH"].isna().all()


# ===========================================================================
# 2. HIGH-02: Missing-Bar Return and PnL Handling
# ===========================================================================

def test_high02_normal_return():
    """1. Normal return: consecutive observed prices produce exact simple returns and PnL."""
    dates = pd.date_range("2024-01-01", periods=3, freq="1h")
    close = pd.DataFrame({"A": [100.0, 110.0, 121.0]}, index=dates)
    weights = pd.DataFrame({"A": [1.0, 1.0, 1.0]}, index=dates)

    ret = bar_returns_from_close(close)
    assert np.isnan(ret["A"].iloc[0])
    assert ret["A"].iloc[1] == pytest.approx(0.10)
    assert ret["A"].iloc[2] == pytest.approx(0.10)

    pnl, _ = _pnl_from_weights(weights, ret, BacktestConfig(execution_lag=1))
    # Bar 0: held is NaN -> 0.0; Bar 1: held 1.0 * 0.10 = 0.10; Bar 2: held 1.0 * 0.10 = 0.10
    assert pnl.iloc[0] == 0.0
    assert pnl.iloc[1] == pytest.approx(0.10)
    assert pnl.iloc[2] == pytest.approx(0.10)
    assert pnl.sum() == pytest.approx(0.20)


def test_high02_missing_bar_while_position_is_held():
    """2. Missing bar while position is held: interim return is 0.0, recovery return is zero if price unchanged."""
    dates = pd.date_range("2024-01-01", periods=3, freq="1h")
    close = pd.DataFrame({"A": [100.0, np.nan, 100.0]}, index=dates)
    weights = pd.DataFrame({"A": [1.0, 1.0, 1.0]}, index=dates)

    ret = bar_returns_from_close(close)
    # At t=1 (missing bar), interim return is 0.0 (holding at last price)
    assert ret["A"].iloc[1] == 0.0
    # At t=2 (recovery bar), price is 100.0 vs last price 100.0 -> return 0.0
    assert ret["A"].iloc[2] == 0.0

    pnl, _ = _pnl_from_weights(weights, ret, BacktestConfig(execution_lag=1))
    assert pnl.iloc[1] == 0.0
    assert pnl.iloc[2] == 0.0
    assert pnl.sum() == 0.0


def test_high02_missing_bar_followed_by_price_crash():
    """3. Missing bar followed by a price crash: verify 50% crash is fully captured, NOT erased."""
    dates = pd.date_range("2024-01-01", periods=5, freq="1h")
    close = pd.DataFrame({"A": [100.0, 100.0, np.nan, 50.0, 50.0]}, index=dates)
    weights = pd.DataFrame({"A": [1.0, 1.0, 1.0, 1.0, 1.0]}, index=dates)

    ret = bar_returns_from_close(close)
    # Old code produced NaN at both t=2 and t=3, causing sum(skipna=True) to yield 0.0 PnL
    # New code: t=2 interim return is 0.0; t=3 recovery return is 50/100 - 1 = -0.50
    assert ret["A"].iloc[2] == 0.0
    assert ret["A"].iloc[3] == pytest.approx(-0.50)

    pnl, _ = _pnl_from_weights(weights, ret, BacktestConfig(execution_lag=1))
    assert pnl.iloc[2] == 0.0
    assert pnl.iloc[3] == pytest.approx(-0.50)
    assert pnl.iloc[4] == 0.0
    # Total PnL across crash MUST be -0.50, never 0.0
    assert pnl.sum() == pytest.approx(-0.50)


def test_high02_universe_exit_while_position_is_held():
    """4. Universe exit while position is held:
    - If exit price is available, position realizes return upon exit.
    - If asset has open position but return is unknown/NaN, PnL is marked NaN (never faked as 0.0).
    """
    dates = pd.date_range("2024-01-01", periods=4, freq="1h")
    # Subcase A: Asset exits universe with known exit price (drops from 100 to 80)
    close_known = pd.DataFrame({"A": [100.0, 100.0, 80.0, np.nan]}, index=dates)
    # Weights: in universe at t=0, t=1; exits at t=2 (target weight NaN/0.0)
    weights = pd.DataFrame({"A": [1.0, 1.0, np.nan, np.nan]}, index=dates)

    ret_known = bar_returns_from_close(close_known)
    pnl_known, _ = _pnl_from_weights(weights, ret_known, BacktestConfig(execution_lag=1))
    # Held at t=2 is 1.0 (from t=1). Return at t=2 is -0.20. PnL is -0.20.
    # Held at t=3 is 0.0 (from t=2). PnL is 0.0.
    assert pnl_known.iloc[2] == pytest.approx(-0.20)
    assert pnl_known.iloc[3] == 0.0
    assert pnl_known.sum() == pytest.approx(-0.20)

    # Subcase B: Asset exits universe without exit price (delisted / NaN) while held
    close_unknown = pd.DataFrame({"A": [100.0, 100.0, np.nan, np.nan]}, index=dates)
    ret_unknown = bar_returns_from_close(close_unknown)
    # At t=2, close has no future price, so return is NaN
    assert np.isnan(ret_unknown["A"].iloc[2])

    pnl_unknown, _ = _pnl_from_weights(weights, ret_unknown, BacktestConfig(execution_lag=1))
    # An open position cannot have an unknown return silently converted to 0.0!
    assert np.isnan(pnl_unknown.iloc[2])


def test_high02_legitimate_unchanged_price():
    """5. Legitimate unchanged price: price observed and unchanged produces genuine 0.0 return."""
    dates = pd.date_range("2024-01-01", periods=3, freq="1h")
    close = pd.DataFrame({"A": [100.0, 100.0, 100.0]}, index=dates)
    weights = pd.DataFrame({"A": [1.0, 1.0, 1.0]}, index=dates)

    ret = bar_returns_from_close(close)
    assert ret["A"].iloc[1] == 0.0
    assert ret["A"].iloc[2] == 0.0
    # Must be non-NaN
    assert not ret["A"].iloc[1:].isna().any()

    pnl, _ = _pnl_from_weights(weights, ret, BacktestConfig(execution_lag=1))
    assert pnl.iloc[1] == 0.0
    assert pnl.iloc[2] == 0.0


def test_high02_multiple_assets_one_has_missing_data():
    """6. Multiple assets: only one asset has missing data/crash; other asset's return is unaffected."""
    dates = pd.date_range("2024-01-01", periods=3, freq="1h")
    # Asset A: normal +10% each bar
    # Asset B: missing bar at t=1, crash -50% at t=2
    close = pd.DataFrame(
        {
            "A": [100.0, 110.0, 121.0],
            "B": [100.0, np.nan, 50.0],
        },
        index=dates,
    )
    weights = pd.DataFrame(
        {
            "A": [0.5, 0.5, 0.5],
            "B": [0.5, 0.5, 0.5],
        },
        index=dates,
    )

    ret = bar_returns_from_close(close)
    assert ret["A"].iloc[1] == pytest.approx(0.10)
    assert ret["A"].iloc[2] == pytest.approx(0.10)
    assert ret["B"].iloc[1] == 0.0
    assert ret["B"].iloc[2] == pytest.approx(-0.50)

    pnl, _ = _pnl_from_weights(weights, ret, BacktestConfig(execution_lag=1))
    # Bar 1: A gives 0.5 * 0.10 = 0.05, B gives 0.5 * 0.0 = 0.0 -> total 0.05
    assert pnl.iloc[1] == pytest.approx(0.05)
    # Bar 2: A gives 0.5 * 0.10 = 0.05, B gives 0.5 * (-0.50) = -0.25 -> total -0.20
    assert pnl.iloc[2] == pytest.approx(-0.20)
    # Total PnL reflects both normal gains and crash loss: 0.05 - 0.20 = -0.15
    assert pnl.sum() == pytest.approx(-0.15)


def test_high02_unheld_missing_asset_does_not_corrupt_portfolio():
    """Unheld assets with missing/delisted data must not cause portfolio PnL to become NaN."""
    dates = pd.date_range("2024-01-01", periods=3, freq="1h")
    returns = pd.DataFrame(
        {
            "HELD": [np.nan, 0.05, 0.03],
            "UNHELD": [np.nan, np.nan, np.nan],
        },
        index=dates,
    )
    weights = pd.DataFrame(
        {
            "HELD": [1.0, 1.0, 1.0],
            "UNHELD": [0.0, 0.0, 0.0],
        },
        index=dates,
    )

    pnl, _ = _pnl_from_weights(weights, returns, BacktestConfig(execution_lag=1))
    assert pnl.iloc[1] == pytest.approx(0.05)
    assert pnl.iloc[2] == pytest.approx(0.03)


# ===========================================================================
# 3. HIGH-03: Transaction-Cost Contract Resolution (Round-Trip)
# ===========================================================================

def test_high03_entry_only():
    """Entry only: buying 1.0 notional incurs exactly half of round-trip cost_bps."""
    dates = pd.date_range("2024-01-01", periods=2, freq="1h")
    # Zero returns so net PnL equals exactly -cost
    returns = pd.DataFrame({"A": [0.0, 0.0]}, index=dates)
    # Enter 1.0 notional at t=0 (held at t=1 is 1.0)
    weights = pd.DataFrame({"A": [1.0, 1.0]}, index=dates)

    res = backtest_portfolio(weights, returns, config=BacktestConfig(cost_bps=10.0, execution_lag=1))
    # Turnover on entry: |1.0 - 0.0| = 1.0
    # Expected fee for entry leg: 1.0 * (10.0 / 2e4) = 0.0005 (5 bps)
    assert res.returns.iloc[1] == pytest.approx(-0.0005)


def test_high03_exit_only():
    """Exit only: liquidating 1.0 notional incurs exactly half of round-trip cost_bps."""
    dates = pd.date_range("2024-01-01", periods=3, freq="1h")
    returns = pd.DataFrame({"A": [0.0, 0.0, 0.0]}, index=dates)
    # Held at t=1 is 1.0; exits at t=1 (held at t=2 is 0.0)
    weights = pd.DataFrame({"A": [1.0, 0.0, 0.0]}, index=dates)

    # Free entry (cost_bps=0 on entry) vs exit with cost_bps
    # Here at t=2: held changes from 1.0 to 0.0 -> turnover = 1.0
    res = backtest_portfolio(weights, returns, config=BacktestConfig(cost_bps=10.0, execution_lag=1))
    # Exit leg fee: 1.0 * (10.0 / 2e4) = 0.0005
    assert res.returns.iloc[2] == pytest.approx(-0.0005)


def test_high03_complete_round_trip():
    """Complete round trip: buy 1.0 notional then sell 1.0 notional produces EXACTLY cost_bps total cost."""
    dates = pd.date_range("2024-01-01", periods=4, freq="1h")
    returns = pd.DataFrame({"A": [0.0, 0.0, 0.0, 0.0]}, index=dates)
    # t=0: buy 1.0 -> held at t=1 is 1.0 (entry)
    # t=1: sell 1.0 -> held at t=2 is 0.0 (exit)
    # t=2: flat -> held at t=3 is 0.0
    weights = pd.DataFrame({"A": [1.0, 0.0, 0.0, 0.0]}, index=dates)

    res = backtest_portfolio(weights, returns, config=BacktestConfig(cost_bps=10.0, execution_lag=1))
    # Total turnover: 1.0 (entry) + 1.0 (exit) = 2.0
    # Expected round-trip fee: 2.0 * (10.0 / 2e4) = 0.0010 (exactly 10 bps!)
    assert res.metrics.total_return == pytest.approx(-0.0010)
    assert res.returns.iloc[1] == pytest.approx(-0.0005)
    assert res.returns.iloc[2] == pytest.approx(-0.0005)
    assert res.returns.iloc[3] == 0.0


def test_high03_multiple_simultaneous_trades():
    """Portfolio with multiple simultaneous trades: verifies exact monetary cost attribution."""
    dates = pd.date_range("2024-01-01", periods=3, freq="1h")
    returns = pd.DataFrame(
        {"A": [0.0, 0.0, 0.0], "B": [0.0, 0.0, 0.0], "C": [0.0, 0.0, 0.0]},
        index=dates,
    )
    # t=0: weights: A=0.6, B=-0.4, C=0.0 -> held at t=1: A=0.6, B=-0.4, C=0.0
    #      Turnover at t=1 = |0.6| + |-0.4| = 1.0
    #      Expected cost at t=1 = 1.0 * (10.0 / 2e4) = 0.0005 (5 bps)
    # t=1: weights: A=0.2, B=0.0, C=0.8 -> held at t=2: A=0.2, B=0.0, C=0.8
    #      Turnover at t=2 = |0.2 - 0.6| + |0.0 - (-0.4)| + |0.8 - 0.0| = 0.4 + 0.4 + 0.8 = 1.6
    #      Expected cost at t=2 = 1.6 * (10.0 / 2e4) = 0.0008 (8 bps)
    weights = pd.DataFrame(
        {
            "A": [0.6, 0.2, 0.2],
            "B": [-0.4, 0.0, 0.0],
            "C": [0.0, 0.8, 0.8],
        },
        index=dates,
    )

    res = backtest_portfolio(weights, returns, config=BacktestConfig(cost_bps=10.0, execution_lag=1))
    assert res.returns.iloc[1] == pytest.approx(-0.0005)
    assert res.returns.iloc[2] == pytest.approx(-0.0008)
    # Total cost = 0.0005 + 0.0008 = 0.0013 (13 bps)
    assert res.metrics.total_return == pytest.approx(-0.0013)
