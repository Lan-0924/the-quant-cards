"""Pre-cache wide matrices for all requested aggregations in a single pass per feature.

Aggregations: last, mean, max, min, sum, std.
"""
from __future__ import annotations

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

from shared.data.matrix import AGG_METHODS, MatrixStore, _resample_wide

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("cache_builder")


def cache_feature_aggregations(
    feature: str,
    aggregations: list[str],
    freq: str = "1h",
) -> None:
    store = MatrixStore()
    cache_dir = store.config.cache_dir
    cache_dir.mkdir(parents=True, exist_ok=True)

    # Check which aggregations are missing
    needed = [
        agg for agg in aggregations
        if not (cache_dir / f"{feature}__{freq}__{agg}.parquet").exists()
    ]
    if not needed:
        logger.info("All aggregations for %s already cached!", feature)
        return

    logger.info("Building 5m base matrix for %s (needed: %s)...", feature, needed)
    t0 = time.perf_counter()

    symbols = store.available_symbols()
    series: dict[str, pd.Series] = {}
    for symbol in symbols:
        path = store.config.feature_dir / f"{symbol}.parquet"
        try:
            frame = pd.read_parquet(path, columns=["timestamp", feature], engine="pyarrow")
        except (ValueError, KeyError):
            continue
        if frame.empty:
            continue
        col = frame.set_index("timestamp")[feature].astype("float64").sort_index()
        col = col[~col.index.duplicated(keep="last")]
        series[symbol] = col

    if not series:
        raise KeyError(f"Feature {feature!r} not found in any file")

    wide_5m = pd.DataFrame(series).sort_index()
    wide_5m.index.name = "timestamp"
    logger.info("Loaded 5m matrix for %s: %s in %.1fs", feature, wide_5m.shape, time.perf_counter() - t0)

    # Resample and write each missing aggregation
    for agg in needed:
        t_agg = time.perf_counter()
        resampled = _resample_wide(wide_5m, freq, agg).astype("float64")
        cache_path = cache_dir / f"{feature}__{freq}__{agg}.parquet"
        resampled.to_parquet(cache_path, engine="pyarrow", compression="zstd")
        logger.info("Cached %s in %.2fs -> %s", cache_path.name, time.perf_counter() - t_agg, cache_path)


def cache_memberships() -> None:
    store = MatrixStore()
    for universe in ["Universe20_2021-2026", "Universe50_2021-2026", "Universe80_2021-2026", "Universe100_2021-2026"]:
        cache_path = store.config.cache_dir / f"membership__{universe}.parquet"
        if not cache_path.exists():
            logger.info("Building membership cache for %s...", universe)
            store.monthly_membership(universe)
        else:
            logger.info("Membership cache for %s exists.", universe)


def main() -> None:
    aggs = ["last", "mean", "max", "min", "sum", "std"]
    features = ["close", "volume", "dollar_volume", "taker_buy_ratio"]

    logger.info("Checking membership caches...")
    cache_memberships()

    for feat in features:
        cache_feature_aggregations(feat, aggs)

    logger.info("All matrix caching complete!")


if __name__ == "__main__":
    main()
