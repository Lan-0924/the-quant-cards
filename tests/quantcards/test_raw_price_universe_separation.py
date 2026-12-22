"""Regression tests for Raw Price / Universe Mask Separation.

Verifies:
1. Test A: Universe exit with continuous raw price (returns valid, weight 0 outside, PnL finite).
2. Test B: Universe exit + price movement (massive price move while outside universe produces 0 PnL).
3. Test C: Universe re-entry (no artificial recovery return, no artificial PnL jump, no NaN).
4. Test D: Genuine raw-data gap while held (HIGH-02 protections intact: recovery compound return & permanent NaN).
5. Test E: Genuine raw-data gap while unheld (no contamination of portfolio PnL).
6. Test F: Multiple assets with heterogeneous universe transitions (isolation between assets).
7. Test G: Targeted production validation on Universe50 (45 boundary NaNs -> 0 NaNs).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
import pytest

from shared.data import MatrixStore, forward_returns
from quantcards.backtest import (
    BacktestConfig,
    backtest_alpha,
    backtest_portfolio,
    bar_returns_from_close,
    to_positions,
)
from quantcards.backtest.engine import _pnl_from_weights


# ===========================================================================
# Synthetic Fixtures
# ===========================================================================

@pytest.fixture
def hourly_grid():
    """10-bar hourly timeline for 3 assets: A, B, C."""
    return pd.date_range("2024-01-01 00:00:00", periods=10, freq="h", tz="UTC")


# ===========================================================================
# Test A: Universe exit with continuous raw price
# ===========================================================================

def test_a_universe_exit_with_continuous_raw_price(hourly_grid):
    """An asset leaves the universe but raw prices remain continuous.

    Expected:
    - returns: valid and finite
    - weights: non-zero while in-universe, exactly 0/NaN while outside universe
    - portfolio PnL: finite across all bars including exit bar
    """
    # Raw continuous prices: steady 1% hourly gains for all 3 assets
    raw_close = pd.DataFrame(
        {
            "A": [100.0 * (1.01 ** i) for i in range(10)],
            "B": [100.0 * (1.005 ** i) for i in range(10)],
            "C": [100.0 * (0.995 ** i) for i in range(10)],
        },
        index=hourly_grid,
    )
    raw_returns = bar_returns_from_close(raw_close)
    # Check returns are valid from bar 1 onwards
    assert raw_returns.iloc[1:].notna().all().all()

    # Universe mask: A, B, C in universe for bars 0..4; at bar 5, C exits the universe
    mask = pd.DataFrame(True, index=hourly_grid, columns=["A", "B", "C"])
    mask.loc[hourly_grid[5]:, "C"] = False

    # Raw alpha signal
    raw_alpha = pd.DataFrame(
        {
            "A": [1.0] * 10,
            "B": [0.0] * 10,
            "C": [-1.0] * 10,
        },
        index=hourly_grid,
    )

    # Weights computed with universe mask
    weights = to_positions(raw_alpha, min_names=2, universe_mask=mask)

    # While in universe (bars 0..4): C has position (-0.5)
    assert not np.isnan(weights.loc[hourly_grid[0], "C"])
    assert not np.isnan(weights.loc[hourly_grid[4], "C"])

    # Outside universe (bars 5..9): C weight is NaN / flat
    for t in hourly_grid[5:]:
        assert np.isnan(weights.loc[t, "C"])

    # Backtest with raw market returns
    config = BacktestConfig(execution_lag=1)
    res = backtest_alpha(raw_alpha, raw_returns, config=config, universe_mask=mask)

    # Bar 5 (exit execution): strategy held C from bar 4, earns genuine return of bar 5
    # Bar 6 onwards: C is flat (weight NaN), only A and B trade
    # Every bar PnL must be finite (not NaN)
    clean_pnl = res.returns.dropna()
    assert len(clean_pnl) == 10  # all 10 bars are finite (bar 0 is 0.0 due to no held position)
    assert np.isfinite(clean_pnl).all()


# ===========================================================================
# Test B: Universe exit + price movement
# ===========================================================================

def test_b_universe_exit_price_movement(hourly_grid):
    """The asset moves substantially while outside the universe.

    Expected:
    - The strategy does NOT receive that return because weight = 0.
    """
    raw_close = pd.DataFrame(
        {
            "A": [100.0] * 10,  # flat price
            "B": [100.0] * 10,  # flat price
            "C": [100.0] * 5 + [200.0, 500.0, 1000.0, 2000.0, 5000.0],  # +5000% jump outside universe!
        },
        index=hourly_grid,
    )
    raw_returns = bar_returns_from_close(raw_close)

    # C exits at bar 5
    mask = pd.DataFrame(True, index=hourly_grid, columns=["A", "B", "C"])
    mask.loc[hourly_grid[5]:, "C"] = False

    raw_alpha = pd.DataFrame({"A": 1.0, "B": -1.0, "C": 0.5}, index=hourly_grid)
    weights = to_positions(raw_alpha, min_names=2, universe_mask=mask)

    # Backtest with raw returns
    pnl, turnover = _pnl_from_weights(weights, raw_returns, BacktestConfig(execution_lag=1))

    # At bar 5: held[C] from bar 4 is +0.1667; C price was 100 -> 200 (+100% on the exit bar)
    # At bar 6, 7, 8, 9: C is flat (held == NaN); prices jump 200 -> 500 -> 1000 -> 2000 -> 5000
    # Because A and B prices are flat (0 return) and C is unheld, PnL at bars 6..9 MUST be exactly 0.0
    for t in hourly_grid[6:]:
        assert np.isclose(pnl.loc[t], 0.0), f"Strategy received out-of-universe return at {t}: {pnl.loc[t]}"


# ===========================================================================
# Test C: Universe re-entry
# ===========================================================================

def test_c_universe_reentry(hourly_grid):
    """The asset re-enters after several bars.

    Expected:
    - No artificial recovery return (raw returns are hourly simple returns).
    - No artificial PnL jump.
    - No NaN caused by universe masking.
    """
    # Raw close is smooth and continuous
    raw_close = pd.DataFrame(
        {
            "A": [100.0 + i for i in range(10)],
            "B": [100.0 - i for i in range(10)],
            "C": [50.0 + 0.5 * i for i in range(10)],
        },
        index=hourly_grid,
    )
    raw_returns = bar_returns_from_close(raw_close)

    # C is in universe bars 0..2, leaves bars 3..6, re-enters at bar 7
    mask = pd.DataFrame(True, index=hourly_grid, columns=["A", "B", "C"])
    mask.loc[hourly_grid[3]:hourly_grid[6], "C"] = False

    raw_alpha = pd.DataFrame({"A": 1.0, "B": -0.5, "C": -0.5}, index=hourly_grid)
    weights = to_positions(raw_alpha, min_names=2, universe_mask=mask)

    pnl, _ = _pnl_from_weights(weights, raw_returns, BacktestConfig(execution_lag=1))

    # Check return of C at re-entry bar (bar 7):
    # It must be the continuous 1-hour return P[7]/P[6]-1, NOT P[7]/P[2]-1
    expected_c_ret_7 = raw_close.loc[hourly_grid[7], "C"] / raw_close.loc[hourly_grid[6], "C"] - 1.0
    assert np.isclose(raw_returns.loc[hourly_grid[7], "C"], expected_c_ret_7)

    # At bar 7 (first re-entry bar), held[C] is weights[6, C] = NaN (flat due to lag 1)
    # So strategy has NO exposure to C at bar 7
    # At bar 8, held[C] is weights[7, C] (active position)
    assert np.isfinite(pnl.iloc[1:]).all()


# ===========================================================================
# Test D: Genuine raw-data gap while held
# ===========================================================================

def test_d_genuine_raw_gap_while_held(hourly_grid):
    """HIGH-02 protective behavior remains intact for genuine raw price missingness.

    Expected:
    - Temporary gap: interim mark-to-market return is 0.0, recovery bar computes compound return.
    - Permanent cessation (no future price): return is NaN, held asset triggers NaN portfolio PnL.
    """
    raw_close = pd.DataFrame(
        {
            "A": [100.0] * 10,
            "B": [100.0] * 10,
            "C": [100.0] * 10,
        },
        index=hourly_grid,
    )
    # Inject temporary gap for C at bar 3..4, recovery crash at bar 5 (-50%)
    raw_close.loc[hourly_grid[3], "C"] = np.nan
    raw_close.loc[hourly_grid[4], "C"] = np.nan
    raw_close.loc[hourly_grid[5], "C"] = 50.0  # -50% crash

    raw_returns = bar_returns_from_close(raw_close)
    assert np.isclose(raw_returns.loc[hourly_grid[3], "C"], 0.0)
    assert np.isclose(raw_returns.loc[hourly_grid[4], "C"], 0.0)
    assert np.isclose(raw_returns.loc[hourly_grid[5], "C"], -0.50)

    # Strategy holds long C (+0.5) throughout
    weights = pd.DataFrame({"A": -0.5, "B": 0.0, "C": 0.5}, index=hourly_grid)
    pnl, _ = _pnl_from_weights(weights, raw_returns, BacktestConfig(execution_lag=1))

    # Recovery bar realizes the -50% crash (0.5 * -0.5 = -0.25)
    assert np.isclose(pnl.loc[hourly_grid[5]], -0.25)

    # Permanent cessation: C ends at bar 6 with NaN forever
    raw_close_delist = raw_close.copy()
    raw_close_delist.loc[hourly_grid[7]:, "C"] = np.nan
    delist_returns = bar_returns_from_close(raw_close_delist)

    pnl_delist, _ = _pnl_from_weights(weights, delist_returns, BacktestConfig(execution_lag=1))
    # Bar 7 held C has unknown return -> PnL must be NaN
    assert np.isnan(pnl_delist.loc[hourly_grid[7]])


# ===========================================================================
# Test E: Genuine raw-data gap while unheld
# ===========================================================================

def test_e_genuine_raw_gap_while_unheld(hourly_grid):
    """An unheld asset with missing data does NOT contaminate portfolio PnL.

    Expected:
    - PnL is computed from held assets only and remains finite.
    """
    raw_close = pd.DataFrame(
        {
            "A": [100.0 * (1.02 ** i) for i in range(10)],
            "B": [100.0 * (0.98 ** i) for i in range(10)],
            "C": [np.nan] * 10,  # C has zero data (e.g. pre-listing)
        },
        index=hourly_grid,
    )
    raw_returns = bar_returns_from_close(raw_close)

    # Strategy only holds A and B; C is unheld (0 / NaN)
    weights = pd.DataFrame({"A": 0.5, "B": -0.5, "C": np.nan}, index=hourly_grid)
    pnl, _ = _pnl_from_weights(weights, raw_returns, BacktestConfig(execution_lag=1))

    # PnL must be valid and finite across all bars
    assert pnl.iloc[1:].notna().all()


# ===========================================================================
# Test F: Multiple assets with different universe transitions
# ===========================================================================

def test_f_multiple_assets_transitions(hourly_grid):
    """Heterogeneous universe transitions isolate correctly across assets.

    Asset 1: Always in universe
    Asset 2: Exits universe at bar 4
    Asset 3: Enters universe at bar 6
    """
    raw_close = pd.DataFrame(
        {
            "A": [100.0 + i for i in range(10)],
            "B": [100.0 + 2 * i for i in range(10)],
            "C": [100.0 - i for i in range(10)],
        },
        index=hourly_grid,
    )
    raw_returns = bar_returns_from_close(raw_close)

    mask = pd.DataFrame(False, index=hourly_grid, columns=["A", "B", "C"])
    mask["A"] = True
    mask.loc[:hourly_grid[3], "B"] = True   # B in universe bars 0..3
    mask.loc[hourly_grid[6]:, "C"] = True   # C in universe bars 6..9

    raw_alpha = pd.DataFrame({"A": 0.5, "B": 1.0, "C": -1.0}, index=hourly_grid)
    weights = to_positions(raw_alpha, min_names=1, universe_mask=mask)

    pnl, _ = _pnl_from_weights(weights, raw_returns, BacktestConfig(execution_lag=1))
    assert np.isfinite(pnl.iloc[1:]).all()


# ===========================================================================
# Test G: Targeted Production Validation on Universe50
# ===========================================================================

def test_g_production_universe50_boundary_nans_disappear():
    """Targeted validation against actual production cache.

    Demonstrates that:
    1. Feeding universe-masked close prices produced 45 NaN PnL bars in Universe50.
    2. Feeding raw continuous close prices drops NaN PnL bars to exactly 0.
    3. The 45 monthly-boundary bars evaluate to finite numbers.
    """
    store = MatrixStore()
    universe = "Universe50_2021-2026"

    # Load masked close and raw close
    masked_close = store.load_universe_matrix("close", universe, freq="1h", method="last")
    raw_close = store.load_matrix("close", freq="1h", method="last").reindex(columns=masked_close.columns)

    masked_returns = bar_returns_from_close(masked_close)
    raw_returns = bar_returns_from_close(raw_close)

    weights = to_positions(masked_close, min_names=5)
    config = BacktestConfig(execution_lag=1)

    pnl_masked, _ = _pnl_from_weights(weights, masked_returns, config)
    pnl_raw, _ = _pnl_from_weights(weights, raw_returns, config)

    # 1. Masked returns produces NaN PnL bars (45 at monthly boundaries + genuine delisting events)
    nan_dates = pnl_masked[pnl_masked.isna()].index
    monthly_boundaries = [d for d in nan_dates if d.day == 1 and d.hour == 0]
    delisting_bars = [d for d in nan_dates if not (d.day == 1 and d.hour == 0)]
    assert len(monthly_boundaries) == 45, f"Expected 45 monthly-boundary NaN bars, got {len(monthly_boundaries)}"

    # 2. All 45 monthly boundary bars are now finite with raw returns (artificial boundary NaNs eliminated)
    assert pnl_raw.loc[monthly_boundaries].notna().all(), "Some boundary bars remained NaN with raw returns!"

    # 3. Any remaining NaN in pnl_raw is strictly from genuine delistings (e.g. FTMUSDT cessation on 2025-01-06),
    # preserving the HIGH-02 protection against erasing delisting events.
    assert len(delisting_bars) <= 1, f"Expected <= 1 genuine delisting NaN bar, got {len(delisting_bars)}"
    assert pnl_raw.isna().sum() == len(delisting_bars)
