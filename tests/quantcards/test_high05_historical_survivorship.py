"""HIGH-05 Regression Tests: Historical Survivorship Bias & Dynamic Universe.

Covers:
- Scenario A: Historical inactive symbol discovery
- Scenario B: Current active symbols unaffected
- Scenario C: Pre-listing period unavailability
- Scenario D: Post-delisting period (no fabricated prices)
- Scenario E: Dynamic universe ranking during active period
- Scenario F: Point-in-time correctness & delisting eviction
- Scenario G: No look-ahead across rebalance dates
- Scenario H: Deterministic reproducibility
- Scenario I: Existing production universe loading regression
"""

from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from shared.data.crypto_universe import (
    BinanceClient,
    Config,
    UniverseSpec,
    build_monthly_universes,
    compute_adv,
    compute_daily_dollar_volume,
    compute_delisting_dates,
    compute_listing_dates,
)
from shared.data import MatrixStore


# ---------------------------------------------------------------------------
# Scenario A: Historical inactive symbol discovery
# ---------------------------------------------------------------------------

def test_a_historical_inactive_symbol_discovered():
    """Verify that inactive/settled/break symbols are discovered when include_inactive=True."""
    mock_futures_info = {
        "symbols": [
            {"symbol": "BTCUSDT", "quoteAsset": "USDT", "contractType": "PERPETUAL", "status": "TRADING"},
            {"symbol": "ETHUSDT", "quoteAsset": "USDT", "contractType": "PERPETUAL", "status": "TRADING"},
            {"symbol": "FTMUSDT", "quoteAsset": "USDT", "contractType": "PERPETUAL", "status": "SETTLING"},
            {"symbol": "MKRUSDT", "quoteAsset": "USDT", "contractType": "PERPETUAL", "status": "SETTLING"},
            {"symbol": "BTCBUSD", "quoteAsset": "BUSD", "contractType": "PERPETUAL", "status": "TRADING"},
        ]
    }

    cfg_survivorship_free = Config(use_futures=True, include_inactive=True, extra_symbols=("LUNAUSDT",))
    client = BinanceClient(cfg_survivorship_free)
    client._get = MagicMock(return_value=mock_futures_info)

    symbols = client.get_usdt_symbols()
    # FTMUSDT and MKRUSDT (SETTLING) and LUNAUSDT (extra) must be present
    assert "FTMUSDT" in symbols
    assert "MKRUSDT" in symbols
    assert "LUNAUSDT" in symbols
    assert "BTCUSDT" in symbols
    assert "ETHUSDT" in symbols
    assert "BTCBUSD" not in symbols  # non-USDT quote


def test_a_live_trading_only_when_requested():
    """Verify that include_inactive=False still returns only TRADING symbols."""
    mock_futures_info = {
        "symbols": [
            {"symbol": "BTCUSDT", "quoteAsset": "USDT", "contractType": "PERPETUAL", "status": "TRADING"},
            {"symbol": "FTMUSDT", "quoteAsset": "USDT", "contractType": "PERPETUAL", "status": "SETTLING"},
        ]
    }
    cfg_live = Config(use_futures=True, include_inactive=False)
    client = BinanceClient(cfg_live)
    client._get = MagicMock(return_value=mock_futures_info)

    symbols = client.get_usdt_symbols()
    assert "BTCUSDT" in symbols
    assert "FTMUSDT" not in symbols


# ---------------------------------------------------------------------------
# Scenario B: Current active symbol preservation
# ---------------------------------------------------------------------------

def test_b_current_active_symbols_unaffected():
    """Verify active symbols are preserved across both spot and futures."""
    mock_spot_info = {
        "symbols": [
            {"symbol": "BTCUSDT", "quoteAsset": "USDT", "baseAsset": "BTC", "status": "TRADING"},
            {"symbol": "ETHUSDT", "quoteAsset": "USDT", "baseAsset": "ETH", "status": "TRADING"},
            {"symbol": "MATICUSDT", "quoteAsset": "USDT", "baseAsset": "MATIC", "status": "BREAK"},
            {"symbol": "BTCDOWNUSDT", "quoteAsset": "USDT", "baseAsset": "BTCDOWN", "status": "TRADING"},
        ]
    }
    cfg = Config(use_futures=False, include_inactive=True)
    client = BinanceClient(cfg)
    client._get = MagicMock(return_value=mock_spot_info)

    symbols = client.get_usdt_symbols()
    assert "BTCUSDT" in symbols
    assert "ETHUSDT" in symbols
    assert "MATICUSDT" in symbols  # recovered from BREAK
    assert "BTCDOWNUSDT" not in symbols  # leveraged token excluded


# ---------------------------------------------------------------------------
# Scenario C: Pre-listing period unavailability
# ---------------------------------------------------------------------------

def test_c_pre_listing_period_unavailable():
    """Verify asset is not eligible before its listing date + 180 days."""
    dates_early = pd.date_range("2021-01-01", "2021-12-31", freq="h", tz="UTC")
    dates_late = pd.date_range("2021-07-01", "2021-12-31", freq="h", tz="UTC")

    df_old = pd.DataFrame({"timestamp": dates_early, "close": 10.0, "volume": 1000.0})
    df_new = pd.DataFrame({"timestamp": dates_late, "close": 5.0, "volume": 1000.0})
    ohlcv = {"OLD_SYM": df_old, "NEW_SYM": df_new}

    listing_dates = compute_listing_dates(ohlcv)
    assert listing_dates["NEW_SYM"] == pd.Timestamp("2021-07-01", tz="UTC")

    daily_dv = compute_daily_dollar_volume(ohlcv)
    adv = compute_adv(daily_dv, window_days=30)
    cfg = Config(
        start_date="2021-01-01",
        end_date="2021-12-31",
        min_listing_age_days=180,
        universes=(UniverseSpec("U1", entry_rank=1, exit_rank=2),),
    )

    universes = build_monthly_universes(adv, listing_dates, cfg)
    df_u1 = universes["U1"]

    # In August 2021 (only 31 days after listing), NEW_SYM must NOT be in universe
    aug_members = df_u1[df_u1["month_start"] == "2021-08-01"]["symbol"].tolist()
    assert "NEW_SYM" not in aug_members


# ---------------------------------------------------------------------------
# Scenario D: Post-delisting period (no fabricated prices)
# ---------------------------------------------------------------------------

def test_d_post_delisting_no_fabricated_prices():
    """Verify that an asset ending trading on 2021-05-20 receives no fabricated prices."""
    dates_active = pd.date_range("2021-01-01", "2021-05-20 12:00:00", freq="h", tz="UTC")
    df_delisted = pd.DataFrame({"timestamp": dates_active, "close": 100.0, "volume": 500.0})
    ohlcv = {"DELISTED_COIN": df_delisted}

    delisting_dates = compute_delisting_dates(ohlcv)
    assert delisting_dates["DELISTED_COIN"] == pd.Timestamp("2021-05-20", tz="UTC")

    daily_dv = compute_daily_dollar_volume(ohlcv)
    # Check that after May 20, daily_dv has NaN, not 0.0 or forward-filled values
    assert pd.Timestamp("2021-05-21", tz="UTC") not in daily_dv.index or np.isnan(daily_dv.loc["2021-05-21", "DELISTED_COIN"])


# ---------------------------------------------------------------------------
# Scenario E & F: Dynamic universe ranking during active period & eviction
# ---------------------------------------------------------------------------

def test_e_f_dynamic_universe_active_and_evicted():
    """Verify delisted asset is admitted while trading and evicted after cessation."""
    dates = pd.date_range("2021-01-01", "2021-12-31", freq="D", tz="UTC")

    # S1: permanent top token
    # S2: delisted on May 20 (high volume Jan-May)
    # S3: lower volume token promoted after S2 delists
    adv = pd.DataFrame({
        "S1": 1000.0,
        "S2": 500.0,
        "S3": 200.0,
    }, index=dates)

    listing_dates = pd.Series({
        "S1": pd.Timestamp("2020-01-01", tz="UTC"),
        "S2": pd.Timestamp("2020-01-01", tz="UTC"),
        "S3": pd.Timestamp("2020-01-01", tz="UTC"),
    })
    delisting_dates = pd.Series({
        "S1": pd.Timestamp("2021-12-31", tz="UTC"),
        "S2": pd.Timestamp("2021-05-20", tz="UTC"),  # delisted on May 20
        "S3": pd.Timestamp("2021-12-31", tz="UTC"),
    })

    cfg = Config(
        start_date="2021-01-01",
        end_date="2021-12-31",
        min_listing_age_days=180,
        universes=(UniverseSpec("TOP2", entry_rank=2, exit_rank=2),),
    )

    universes = build_monthly_universes(
        adv, listing_dates, cfg, delisting_dates=delisting_dates
    )
    top2 = universes["TOP2"]

    # Active in May (before May 20): S2 ranks 2nd and is in universe
    may_members = top2[top2["month_start"] == "2021-05-01"]["symbol"].tolist()
    assert "S2" in may_members
    assert "S1" in may_members
    assert "S3" not in may_members

    # Evicted in June (after May 20): S2 ceased trading, S3 promoted
    june_members = top2[top2["month_start"] == "2021-06-01"]["symbol"].tolist()
    assert "S2" not in june_members
    assert "S1" in june_members
    assert "S3" in june_members

    # Remains evicted in July
    july_members = top2[top2["month_start"] == "2021-07-01"]["symbol"].tolist()
    assert "S2" not in july_members


# ---------------------------------------------------------------------------
# Scenario G: No look-ahead across rebalance dates
# ---------------------------------------------------------------------------

def test_g_no_lookahead_metadata_independence():
    """Modifying future observations in late 2021 must not change Jan 2021 universe."""
    dates = pd.date_range("2021-01-01", "2021-12-31", freq="D", tz="UTC")
    adv1 = pd.DataFrame({"A": 100.0, "B": 50.0}, index=dates)
    adv2 = adv1.copy()
    # Greatly boost B's volume in November 2021
    adv2.loc["2021-11-01":, "B"] = 99999.0

    listing_dates = pd.Series({"A": pd.Timestamp("2020-01-01", tz="UTC"), "B": pd.Timestamp("2020-01-01", tz="UTC")})
    cfg = Config(start_date="2021-01-01", end_date="2021-12-31", universes=(UniverseSpec("U1", entry_rank=1, exit_rank=1),))

    u1_run1 = build_monthly_universes(adv1, listing_dates, cfg)["U1"]
    u1_run2 = build_monthly_universes(adv2, listing_dates, cfg)["U1"]

    # Membership in March 2021 must be completely identical
    march1 = u1_run1[u1_run1["month_start"] == "2021-03-01"]["symbol"].tolist()
    march2 = u1_run2[u1_run2["month_start"] == "2021-03-01"]["symbol"].tolist()
    assert march1 == march2 == ["A"]


# ---------------------------------------------------------------------------
# Scenario H: Deterministic reproducibility
# ---------------------------------------------------------------------------

def test_h_reproducibility():
    """Identical input parameters must yield bitwise-identical universe outputs."""
    dates = pd.date_range("2021-01-01", "2021-06-01", freq="D", tz="UTC")
    adv = pd.DataFrame({"X": 10.0, "Y": 20.0, "Z": 15.0}, index=dates)
    listing_dates = pd.Series({
        "X": pd.Timestamp("2020-01-01", tz="UTC"),
        "Y": pd.Timestamp("2020-01-01", tz="UTC"),
        "Z": pd.Timestamp("2020-01-01", tz="UTC"),
    })
    cfg = Config(start_date="2021-01-01", end_date="2021-06-01")

    res1 = build_monthly_universes(adv, listing_dates, cfg)
    res2 = build_monthly_universes(adv, listing_dates, cfg)

    for name in res1:
        pd.testing.assert_frame_equal(res1[name], res2[name])


# ---------------------------------------------------------------------------
# Scenario I: Existing production universe regression
# ---------------------------------------------------------------------------

def test_i_production_universe_regression():
    """Verify that MatrixStore loads existing production universes correctly."""
    store = MatrixStore()
    for universe in ["Universe20_2021-2026", "Universe50_2021-2026", "Universe80_2021-2026", "Universe100_2021-2026"]:
        try:
            membership = store.monthly_membership(universe)
            assert not membership.empty
            assert membership.shape[1] > 0  # has symbol columns
            assert membership.shape[0] > 0  # has monthly timestamps
        except FileNotFoundError:
            pytest.skip(f"Universe file {universe} not in data directory")
