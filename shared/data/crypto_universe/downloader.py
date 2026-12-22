"""Historical 5-minute OHLCV downloader with per-symbol parquet caching."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .binance_client import KLINE_COLUMNS, BinanceClient
from .config import Config

logger = logging.getLogger(__name__)

#: Final storage schema (column -> dtype).
OHLCV_SCHEMA: dict[str, str] = {
    "open": "float64",
    "high": "float64",
    "low": "float64",
    "close": "float64",
    "volume": "float64",
    "quote_volume": "float64",
    "num_trades": "int64",
    "taker_buy_base": "float64",
    "taker_buy_quote": "float64",
}


def to_millis(date_str: str) -> int:
    """Convert a ``YYYY-MM-DD`` date string to a UTC epoch in milliseconds."""
    dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def klines_to_dataframe(raw: list[list], symbol: str) -> pd.DataFrame:
    """Convert raw Binance kline rows into a typed OHLCV DataFrame."""
    if not raw:
        return pd.DataFrame()

    df = pd.DataFrame(raw, columns=KLINE_COLUMNS)
    out = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                df["open_time"].astype("int64"), unit="ms", utc=True
            ),
            "symbol": symbol,
        }
    )
    for col, dtype in OHLCV_SCHEMA.items():
        out[col] = pd.to_numeric(df[col], errors="coerce").astype(dtype)
    out["symbol"] = out["symbol"].astype("category")
    out = out.drop_duplicates(subset="timestamp").sort_values("timestamp").reset_index(drop=True)

    # Trim trailing fabricated candles after permanent cessation (HIGH-05):
    # When a token settles/delists, Binance fills subsequent candles with flat
    # settlement prices and 0 trades/volume. Remove trailing 0-activity rows.
    active_mask = (out["volume"] > 0) | (out["num_trades"] > 0)
    if active_mask.any():
        last_active = active_mask[active_mask].index[-1]
        out = out.iloc[: last_active + 1]
    else:
        return pd.DataFrame()

    return out


class Downloader:
    """Downloads and caches full-history 5m OHLCV data for many symbols."""

    def __init__(self, config: Config, client: BinanceClient) -> None:
        self._config = config
        self._client = client
        config.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, symbol: str) -> Path:
        return self._config.cache_dir / f"{symbol}.parquet"

    def download_symbol(self, symbol: str) -> pd.DataFrame:
        """Return the full 5m history for ``symbol`` (from cache if present)."""
        cache = self._cache_path(symbol)
        if cache.exists():
            return pd.read_parquet(cache)

        cfg = self._config
        start_ms = to_millis(cfg.start_date)
        # end of end_date (inclusive): next midnight minus 1 ms
        end_ms = to_millis(cfg.end_date) + 24 * 3600 * 1000 - 1

        raw = self._client.get_klines(symbol, start_ms, end_ms)
        df = klines_to_dataframe(raw, symbol)
        # Persist even if empty so we don't re-hit the API for dead symbols.
        df.to_parquet(cache, index=False)
        return df

    def download_all(self, symbols: list[str]) -> dict[str, pd.DataFrame]:
        """Download every symbol, returning only non-empty frames."""
        result: dict[str, pd.DataFrame] = {}
        total = len(symbols)
        for i, symbol in enumerate(symbols, 1):
            try:
                df = self.download_symbol(symbol)
            except Exception:
                logger.exception("Failed to download %s — skipping", symbol)
                continue
            if df.empty:
                logger.info("[%d/%d] %s: no data in range", i, total, symbol)
                continue
            logger.info("[%d/%d] %s: %d rows", i, total, symbol, len(df))
            result[symbol] = df
        return result
