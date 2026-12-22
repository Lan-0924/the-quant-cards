"""Fixtures for the paper trading tests. No test here touches the network."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


def make_klines(symbol: str, start: str, bars: int, seed: int) -> pd.DataFrame:
    """Synthetic 5m klines with the raw Binance column set."""
    rng = np.random.default_rng(seed)
    ts = pd.date_range(start, periods=bars, freq="5min", tz="UTC")
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.002, bars)))
    open_ = np.concatenate([[close[0]], close[:-1]])
    spread = np.abs(rng.normal(0.0, 0.001, bars)) * close
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    volume = rng.uniform(10.0, 100.0, bars)
    buy_share = rng.uniform(0.3, 0.7, bars)
    return pd.DataFrame(
        {
            "timestamp": ts,
            "symbol": symbol,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
            "quote_volume": volume * close,
            "num_trades": rng.integers(5, 500, bars).astype("int64"),
            "taker_buy_base": volume * buy_share,
            "taker_buy_quote": volume * close * buy_share,
        }
    )


@pytest.fixture
def klines() -> dict[str, pd.DataFrame]:
    """Three symbols, three days of 5m bars starting 2026-11-01."""
    return {s: make_klines(s, "2026-11-01", 3 * 288, i) for i, s in enumerate(["AAAUSDT", "BBBUSDT", "CCCUSDT"])}
