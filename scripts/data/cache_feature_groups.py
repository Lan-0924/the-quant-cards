"""Pre-cache 1h wide matrices (all six aggregations) for named feature groups.

Consolidates the former ``scripts/cache_user_features.py`` and the ad-hoc
``scratch/cache_missing_features.py``, ``scratch/cache_shadow_ratios.py``,
``scratch/cache_trade_activity_features.py`` and
``scratch/check_and_cache_9features.py`` scripts, which all re-implemented
:func:`scripts.data.cache_aggregations.cache_feature_aggregations`. Cache files are
written to the same paths (``<feature>__1h__<agg>.parquet``) with the same
computation; already-cached aggregations are skipped.

Usage::

    python scripts/data/cache_feature_groups.py                     # "user" group (previous default)
    python scripts/data/cache_feature_groups.py --group shadow_ratios trade_activity
    python scripts/data/cache_feature_groups.py --group all
    python scripts/data/cache_feature_groups.py --check --group core9   # report only, build nothing
"""

import argparse
import logging
import sys
import time
from pathlib import Path

# Add project root to sys.path
root_dir = Path(__file__).resolve().parents[2]
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from scripts.data.cache_aggregations import cache_feature_aggregations

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("cache_feature_groups")

AGGS = ["last", "max", "min", "mean", "std", "sum"]
FREQ = "1h"

FEATURE_GROUPS: dict[str, list[str]] = {
    # former scripts/cache_user_features.py
    "user": ["high", "low", "average_trade_size", "buy_quote_ratio", "sell_quote_ratio"],
    # former scratch/cache_missing_features.py
    "missing": ["quote_volume", "quote_per_range", "simple_return", "intrabar_volatility"],
    # former scratch/cache_shadow_ratios.py
    "shadow_ratios": ["upper_shadow_ratio", "lower_shadow_ratio"],
    # former scratch/cache_trade_activity_features.py
    "trade_activity": ["trades_per_volume", "volume_per_trade", "average_trade_quote", "buy_sell_ratio"],
    # former scratch/check_and_cache_9features.py
    "core9": [
        "open", "high", "low", "close",
        "average_trade_quote", "average_trade_size",
        "buy_sell_ratio", "sell_quote_ratio", "buy_quote_ratio",
    ],
}


def resolve_features(groups: list[str]) -> list[str]:
    names = list(FEATURE_GROUPS) if "all" in groups else groups
    features: list[str] = []
    for name in names:
        for feat in FEATURE_GROUPS[name]:
            if feat not in features:
                features.append(feat)
    return features


def report_status(features: list[str]) -> None:
    from shared.data import MatrixStore

    cache_dir = MatrixStore().config.cache_dir
    for feat in features:
        missing = [a for a in AGGS if not (cache_dir / f"{feat}__{FREQ}__{a}.parquet").exists()]
        status = f"MISSING {len(missing)} {missing}" if missing else f"ALL {len(AGGS)} CACHED"
        print(f"  {feat}: {status}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--group",
        nargs="+",
        default=["user"],
        choices=[*FEATURE_GROUPS, "all"],
        help="Feature group(s) to cache (default: user).",
    )
    parser.add_argument("--check", action="store_true", help="Only report cache status; build nothing.")
    args = parser.parse_args()

    features = resolve_features(args.group)
    if args.check:
        report_status(features)
        return

    t0 = time.perf_counter()
    logger.info("Starting matrix cache generation for %d features: %s", len(features), features)
    for feat in features:
        feat_t0 = time.perf_counter()
        logger.info("Processing feature: %s", feat)
        cache_feature_aggregations(feat, AGGS, freq=FREQ)
        logger.info("Feature %s completed in %.1fs", feat, time.perf_counter() - feat_t0)
    logger.info("All features cached successfully in %.1fs", time.perf_counter() - t0)


if __name__ == "__main__":
    main()
