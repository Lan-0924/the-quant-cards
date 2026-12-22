"""Build the wide feature-matrix cache.

Reading ~450 long-format parquet files and pivoting them costs far more than
every operator in a research run combined. This script materialises the wide
``timestamp x symbol`` matrices once so later runs are a single parquet read.

Usage::

    python scripts/data/build_matrix_cache.py --features close volume dollar_volume
    python scripts/data/build_matrix_cache.py --all --freq 1h
"""

from __future__ import annotations

import argparse
import logging
import time

# Allow `python scripts/<name>.py` from the repo root without an editable install.
import sys as _sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_REPO_ROOT))

from shared.data import MatrixStore

logger = logging.getLogger("build_matrix_cache")

#: Features needed by the default AutoAlpha search space.
CORE_FEATURES: tuple[str, ...] = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "num_trades",
    "dollar_volume",
    "vwap",
    "simple_return",
    "log_return",
    "candle_range",
    "candle_body",
    "body_ratio",
    "upper_shadow_ratio",
    "lower_shadow_ratio",
    "taker_buy_ratio",
    "order_imbalance",
    "quote_imbalance",
    "buy_sell_ratio",
    "true_range",
    "intrabar_volatility",
    "average_trade_size",
    "volume_per_range",
    "trades_per_volume",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", nargs="*", default=None)
    parser.add_argument("--all", action="store_true", help="cache every feature")
    parser.add_argument("--freq", default="1h")
    parser.add_argument("--method", default="last")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    store = MatrixStore()

    if args.all:
        features = store.available_features()
    elif args.features:
        features = args.features
    else:
        available = set(store.available_features())
        features = [f for f in CORE_FEATURES if f in available]

    logger.info("caching %d features at freq=%s", len(features), args.freq)
    for i, feature in enumerate(features, 1):
        started = time.perf_counter()
        try:
            matrix = store.load_matrix(
                feature, freq=args.freq, method=args.method, use_cache=True
            )
        except (KeyError, FileNotFoundError) as exc:
            logger.warning("[%d/%d] %s skipped: %s", i, len(features), feature, exc)
            continue
        logger.info(
            "[%d/%d] %-24s %s in %.1fs",
            i,
            len(features),
            feature,
            matrix.shape,
            time.perf_counter() - started,
        )


if __name__ == "__main__":
    main()
