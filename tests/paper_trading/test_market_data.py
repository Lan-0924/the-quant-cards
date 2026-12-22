"""Live matrices: research-equivalent resampling, bar completeness and no look-ahead."""

from __future__ import annotations

import numpy as np
import pandas as pd

from shared.features.price_volume import generate_price_volume_features
from shared.data.matrix import _resample_wide
from paper_trading.market_data import (
    LiveMatrixStore,
    build_hourly_matrices,
    klines_frame,
    latest_bar_coverage,
)
from paper_trading.shadow import shadow_book
from paper_trading.universe import splice_daily_volume

from .conftest import make_klines

LEAVES = {("close", "last"), ("quote_volume", "sum"), ("taker_buy_ratio", "mean"), ("true_range", "max"), ("log_return", "std")}
ASOF = pd.Timestamp("2026-11-03 12:00", tz="UTC")


def test_matches_wide_pivot_then_resample(klines):
    """Per-symbol resampling must equal MatrixStore's pivot-then-resample."""
    live = build_hourly_matrices(klines, LEAVES, ASOF)
    for feature, agg in LEAVES:
        wide = pd.DataFrame(
            {
                s: generate_price_volume_features(df[df["timestamp"] < ASOF]).set_index("timestamp")[feature]
                for s, df in klines.items()
            }
        )
        expected = _resample_wide(wide, "1h", agg)
        got = live[(feature, agg)]
        assert got.index[-1] == ASOF - pd.Timedelta(hours=1)
        pd.testing.assert_frame_equal(got, expected, check_freq=False, check_names=False)


def test_bars_at_or_after_asof_cannot_change_the_matrices(klines):
    base = build_hourly_matrices(klines, LEAVES, ASOF)
    corrupted = {}
    for s, df in klines.items():
        df = df.copy()
        future = df["timestamp"] >= ASOF
        df.loc[future, ["open", "high", "low", "close", "volume", "quote_volume"]] *= 50.0
        corrupted[s] = df
    again = build_hourly_matrices(corrupted, LEAVES, ASOF)
    for leaf in LEAVES:
        pd.testing.assert_frame_equal(base[leaf], again[leaf])


def test_partial_current_hour_is_excluded(klines):
    """Running at HH:20 must not create a bar for the unfinished hour."""
    late = ASOF + pd.Timedelta(minutes=20)
    truncated = {s: df[df["timestamp"] < late] for s, df in klines.items()}
    got = build_hourly_matrices(truncated, LEAVES, late.floor("h"))
    assert got[("close", "last")].index[-1] == ASOF - pd.Timedelta(hours=1)


def test_missing_symbol_hours_stay_nan(klines):
    gap = klines["BBBUSDT"]
    hole = (gap["timestamp"] >= "2026-11-02 05:00") & (gap["timestamp"] < "2026-11-02 07:00")
    klines["BBBUSDT"] = gap[~hole]
    got = build_hourly_matrices(klines, LEAVES, ASOF)
    for leaf in LEAVES:
        block = got[leaf].loc["2026-11-02 05:00":"2026-11-02 06:00", "BBBUSDT"]
        assert block.isna().all(), leaf
    assert not np.isinf(got[("quote_volume", "sum")].to_numpy()).any()


def test_klines_frame_keeps_quiet_bars_and_coverage_detects_gaps(klines):
    raw = [[1_800_000_000_000 + i * 300_000, "1", "1", "1", "1", "0", 0, "0", 0, "0", "0", "0"] for i in range(3)]
    frame = klines_frame(raw, "QUIET")
    assert len(frame) == 3 and frame["num_trades"].dtype == "int64"
    assert klines_frame([], "X").empty

    trimmed = {s: df[df["timestamp"] < ASOF] for s, df in klines.items()}
    assert latest_bar_coverage(trimmed, list(trimmed), ASOF) == 1.0
    trimmed["AAAUSDT"] = trimmed["AAAUSDT"].iloc[:-1]
    assert abs(latest_bar_coverage(trimmed, list(trimmed), ASOF) - 2 / 3) < 1e-12
    assert latest_bar_coverage(trimmed, ["MISSING"], ASOF) == 0.0


def test_live_store_masks_by_membership_and_keeps_returns_unmasked(klines):
    matrices = build_hourly_matrices(klines, LEAVES, ASOF)
    month = pd.DatetimeIndex([pd.Timestamp("2026-11-01", tz="UTC")], name="month")
    membership = {"U": pd.DataFrame({"AAAUSDT": [True], "BBBUSDT": [True], "CCCUSDT": [False]}, index=month)}
    store = LiveMatrixStore(matrices, membership)
    masked = store.load_universe_matrix("close", "U", freq="1h", method="last")
    assert list(masked.columns) == ["AAAUSDT", "BBBUSDT"]
    raw = store.load_matrix("close", freq="1h", method="last", start="2026-11-02")
    assert list(raw.columns) == ["AAAUSDT", "BBBUSDT", "CCCUSDT"]
    assert raw.index[0] == pd.Timestamp("2026-11-02", tz="UTC")
    assert store.load_bar_returns().shape == matrices[("close", "last")].shape


def test_shadow_return_equals_lagged_weight_times_bar_return(klines):
    """The shadow book applies the one execution lag, in the backtest, and nowhere else."""
    matrices = build_hourly_matrices(klines, LEAVES, ASOF)
    close, qv = matrices[("close", "last")], matrices[("quote_volume", "sum")]
    rng = np.random.default_rng(0)
    raw = pd.DataFrame(rng.normal(size=close.shape), index=close.index, columns=close.columns).iloc[10:]
    weights = raw.sub(raw.mean(axis=1), axis=0)
    weights = weights.div(weights.abs().sum(axis=1), axis=0)
    funding = pd.DataFrame(columns=["symbol", "funding_time", "funding_rate"])

    returns, rows = shadow_book(weights, close, qv, funding, capital=1e6)
    bar_ret = close.pct_change()
    expected = (weights.shift(1) * bar_ret.loc[weights.index]).sum(axis=1, min_count=1)
    got = returns["flat_0bps"]
    pd.testing.assert_series_equal(got.iloc[1:], expected.iloc[1:], check_names=False, atol=1e-12, rtol=0)
    by = {r["scenario"]: r for r in rows}
    assert by["flat_6bps"]["net_return"] < by["flat_0bps"]["net_return"]
    assert by["realistic_taker"]["net_return"] < by["taker_fee"]["net_return"]


def test_splice_prefers_exact_volume_after_the_splice_date():
    days = pd.date_range("2026-08-28", periods=8, freq="D", tz="UTC")
    research = pd.DataFrame({"A": 1.0, "B": 1.0}, index=days[:5])
    approx = pd.DataFrame({"A": 2.0, "B": 2.0, "C": 2.0}, index=days[2:])
    exact = pd.DataFrame({"A": 3.0}, index=days[4:7])
    out = splice_daily_volume(research, approx, exact, days[4])
    assert out.index.is_monotonic_increasing and out.index.is_unique
    assert out.loc[days[3], "A"] == 1.0 and np.isnan(out.loc[days[3], "C"])
    assert out.loc[days[4], "A"] == 3.0 and out.loc[days[4], "B"] == 2.0
    assert out.loc[days[7], "A"] == 2.0
