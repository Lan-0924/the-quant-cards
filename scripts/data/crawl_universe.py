"""CLI entry point: build historical dynamic crypto universes from Binance.

Usage:
    python scripts/data/crawl_universe.py [--futures] [--start 2021-01-01] [--end 2026-09-29]
                   [--data-dir data]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# Allow running as `python scripts/data/crawl_universe.py` from the repo root.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import DATA_DIR  # noqa: E402
from shared.data.crypto_universe.config import Config
from shared.data.crypto_universe.pipeline import run_pipeline


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build dynamic crypto universes from Binance 5m data."
    )
    parser.add_argument(
        "--futures",
        action="store_true",
        help="Use USDT-M perpetual futures instead of spot pairs.",
    )
    parser.add_argument("--start", default="2021-01-01", help="Start date (UTC).")
    parser.add_argument("--end", default="2026-09-29", help="End date (UTC, inclusive).")
    parser.add_argument("--data-dir", default=str(DATA_DIR), help="Data directory root.")
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    args = parse_args()
    from pathlib import Path

    config = Config(
        use_futures=args.futures,
        start_date=args.start,
        end_date=args.end,
        data_dir=Path(args.data_dir),
    )
    run_pipeline(config)


if __name__ == "__main__":
    main()
