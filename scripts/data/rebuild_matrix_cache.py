"""Rebuild wide feature matrix cache for all 530 symbols (HIGH-05)."""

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

from shared.data.matrix import MatrixStore, _resample_wide

logger = logging.getLogger("rebuild_matrix_cache")

FEATURE_AGGS: dict[str, list[str]] = {
    "close": ["last", "max", "mean", "min", "std", "sum"],
    "dollar_volume": ["last", "max", "mean", "min", "std", "sum"],
    "volume": ["last", "max", "mean", "min", "std", "sum"],
    "order_imbalance": ["last", "max", "mean", "min", "std", "sum"],
    "taker_buy_ratio": ["last", "max", "mean", "min", "std", "sum"],
    "true_range": ["last", "max", "mean", "min", "std", "sum"],
    "num_trades": ["last", "max", "mean", "min", "std", "sum"],
    "high": ["last", "mean"],
    "low": ["last"],
    "open": ["last"],
    "vwap": ["last"],
    "simple_return": ["last"],
    "log_return": ["last"],
}


def rebuild_feature(
    store: MatrixStore,
    feature: str,
    aggregations: list[str],
    freq: str = "1h",
) -> None:
    cache_dir = store.config.cache_dir
    cache_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Reading 5m data for feature %r across all symbols...", feature)
    t0 = time.perf_counter()

    symbols = store.available_symbols()
    series: dict[str, pd.Series] = {}

    for s in symbols:
        path = store.config.feature_dir / f"{s}.parquet"
        try:
            frame = pd.read_parquet(
                path, columns=["timestamp", feature], engine="pyarrow"
            )
        except (ValueError, KeyError):
            continue
        if frame.empty:
            continue
        col = frame.set_index("timestamp")[feature].astype("float64").sort_index()
        col = col[~col.index.duplicated(keep="last")]
        series[s] = col

    if not series:
        logger.warning("Feature %r not found in any symbol file!", feature)
        return

    wide_5m = pd.DataFrame(series).sort_index()
    wide_5m.index.name = "timestamp"
    logger.info(
        "Loaded 5m matrix for %r: %s in %.2fs",
        feature,
        wide_5m.shape,
        time.perf_counter() - t0,
    )

    for agg in aggregations:
        t_agg = time.perf_counter()
        resampled = _resample_wide(wide_5m, freq, agg).astype("float64")
        cache_path = cache_dir / f"{feature}__{freq}__{agg}.parquet"
        resampled.to_parquet(cache_path, engine="pyarrow", compression="zstd")
        logger.info(
            "Cached %s (shape: %s) in %.2fs -> %s",
            cache_path.name,
            resampled.shape,
            time.perf_counter() - t_agg,
            cache_path,
        )

    del wide_5m, series
    gc.collect()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--features",
        nargs="*",
        default=None,
        help="Features to rebuild (defaults to all 13 cached features).",
    )
    parser.add_argument("--freq", default="1h", help="Timeframe (default 1h).")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )

    store = MatrixStore()
    targets = args.features or list(FEATURE_AGGS.keys())

    t_all = time.perf_counter()
    logger.info("Starting rebuild of wide matrix cache for %d features...", len(targets))

    for i, feat in enumerate(targets, 1):
        aggs = FEATURE_AGGS.get(feat, ["last"])
        logger.info("[%d/%d] Processing %s with aggs=%s", i, len(targets), feat, aggs)
        rebuild_feature(store, feat, aggs, freq=args.freq)

    logger.info("Matrix cache rebuild finished in %.1fs", time.perf_counter() - t_all)


if __name__ == "__main__":
    main()
