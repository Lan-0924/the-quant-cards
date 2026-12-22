"""Rebuild dynamic universes from cached 5m klines with survivorship-free data (HIGH-05)."""

from __future__ import annotations

import argparse
import gc
import logging
import time
from pathlib import Path

import pandas as pd

# Allow `python scripts/<name>.py` from the repo root without an editable install.
import sys as _sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_REPO_ROOT))

from shared.data.crypto_universe.config import DEFAULT_CONFIG, Config
from shared.data.crypto_universe.export import export_universe
from shared.data.crypto_universe.universe import (
    build_monthly_universes,
    compute_adv,
    compute_daily_dollar_volume,
    compute_delisting_dates,
    compute_listing_dates,
)

logger = logging.getLogger("rebuild_universes")


class LazyOHLCV(dict):
    """Lazy dictionary that loads symbol klines on demand to save memory."""

    def __init__(self, cache_dir: Path):
        super().__init__()
        self.cache_dir = cache_dir

    def get(self, symbol: str, default=None):
        path = self.cache_dir / f"{symbol}.parquet"
        if path.exists():
            return pd.read_parquet(path)
        return default

    def __getitem__(self, symbol: str):
        res = self.get(symbol)
        if res is None:
            raise KeyError(symbol)
        return res


def compute_metrics_from_cache(kline_dir: Path) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """Compute daily dollar volume, listing dates, and delisting dates from kline cache."""
    files = sorted(kline_dir.glob("*.parquet"))
    logger.info("Found %d cached klines in %s", len(files), kline_dir)

    series = {}
    listing = {}
    delisting = {}

    for i, f in enumerate(files, 1):
        df = pd.read_parquet(f, columns=["timestamp", "close", "volume"])
        if df.empty:
            continue
        sym = f.stem
        listing[sym] = df["timestamp"].min().floor("D")
        delisting[sym] = df["timestamp"].max().floor("D")
        daily = (df["close"] * df["volume"]).groupby(df["timestamp"].dt.floor("D")).sum()
        series[sym] = daily
        if i % 100 == 0 or i == len(files):
            logger.info("Processed %d/%d symbol klines for ADV metrics", i, len(files))

    daily_dv = pd.DataFrame(series).sort_index()
    listing_dates = pd.Series(listing, name="listing_date")
    delisting_dates = pd.Series(delisting, name="delisting_date")
    return daily_dv, listing_dates, delisting_dates


def rebuild(universes_to_build: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    config = DEFAULT_CONFIG
    kline_dir = config.cache_dir
    raw_dir = config.raw_dir
    raw_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    daily_dv, listing_dates, delisting_dates = compute_metrics_from_cache(kline_dir)
    logger.info("Daily DV shape: %s in %.1fs", daily_dv.shape, time.perf_counter() - t0)

    adv30 = compute_adv(daily_dv, config.adv_window_days)
    universes = build_monthly_universes(
        adv30,
        listing_dates,
        config,
        delisting_dates=delisting_dates,
        daily_dollar_volume=daily_dv,
    )

    all_specs = [u.name for u in config.universes]
    targets = universes_to_build or all_specs

    lazy_ohlcv = LazyOHLCV(kline_dir)

    for name in targets:
        if name not in universes:
            logger.warning("Universe %s not found in computed specs", name)
            continue
        t_u = time.perf_counter()
        membership = universes[name]
        logger.info(
            "Exporting %s: %d symbol-months across %d unique symbols...",
            name,
            len(membership),
            membership["symbol"].nunique(),
        )
        export_universe(name, membership, lazy_ohlcv, config)
        logger.info(
            "Exported %s in %.1fs",
            name,
            time.perf_counter() - t_u,
        )
        gc.collect()

    logger.info("All requested universes rebuilt in %.1fs", time.perf_counter() - t0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rebuild dynamic universes from cached klines.")
    parser.add_argument(
        "--universes",
        nargs="*",
        default=None,
        help="Specific universes to rebuild (e.g. Universe20 Universe50). Default is all.",
    )
    args = parser.parse_args()
    rebuild(args.universes)
