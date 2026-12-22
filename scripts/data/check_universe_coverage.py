"""Check whether symbols in the universe parquet files exist in the feature store.

For every ``research_data/raw/*.parquet`` file, extract the unique symbols and
verify that a corresponding ``<SYMBOL>.parquet`` file exists in
``research_data/feature_store/price_volume``.

Usage:
    python scripts/data/check_universe_coverage.py
    python scripts/data/check_universe_coverage.py --universe-dir research_data/raw --feature-dir research_data/feature_store/price_volume
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[2]  # project root
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import RAW_DIR, FEATURE_STORE_DIR  # noqa: E402


def load_universe_symbols(universe_file: Path) -> set[str]:
    """Return the set of unique symbols in a universe parquet file."""
    df = pd.read_parquet(universe_file, columns=["symbol"], engine="pyarrow")
    return set(df["symbol"].astype(str).unique())


def load_feature_store_symbols(feature_dir: Path) -> set[str]:
    """Return the set of symbols available in the feature store (from file stems)."""
    return {p.stem for p in feature_dir.glob("*.parquet")}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check universe symbol coverage in the feature store."
    )
    parser.add_argument(
        "--universe-dir",
        type=Path,
        default=RAW_DIR,
        help="Directory containing universe parquet files.",
    )
    parser.add_argument(
        "--feature-dir",
        type=Path,
        default=FEATURE_STORE_DIR,
        help="Directory containing per-symbol feature parquet files.",
    )
    args = parser.parse_args()

    universe_files = sorted(args.universe_dir.glob("*.parquet"))
    if not universe_files:
        print(f"No universe parquet files found in {args.universe_dir}", file=sys.stderr)
        return 1

    if not args.feature_dir.is_dir():
        print(f"Feature store directory not found: {args.feature_dir}", file=sys.stderr)
        return 1

    available = load_feature_store_symbols(args.feature_dir)
    print(f"Feature store: {len(available)} symbol(s) in {args.feature_dir}\n")

    any_missing = False
    for universe_file in universe_files:
        symbols = load_universe_symbols(universe_file)
        missing = sorted(symbols - available)
        covered = len(symbols) - len(missing)

        status = "OK" if not missing else "MISSING"
        print(f"[{status}] {universe_file.name}: {covered}/{len(symbols)} symbols covered")
        if missing:
            any_missing = True
            for sym in missing:
                print(f"    - {sym}")
        print()

    if any_missing:
        print("Result: some universe symbols are missing from the feature store.")
        return 2

    print("Result: all universe symbols are available in the feature store.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
