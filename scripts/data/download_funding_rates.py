"""Download Binance USDT-M perpetual funding-rate history.

The output is a long-format parquet file with columns ``symbol``,
``funding_time`` (UTC), ``funding_rate`` (float) and ``mark_price``, written to
``research_data/raw/funding_rates_<start>_<end>.parquet``. The file is cached: symbols
already present are skipped unless ``--refresh`` is given.

Symbols default to every column of the saved MVO target-weight panels under
``artifacts/quantcards/allocation/alpha_level_mvo_6bps/*/``, i.e. every coin the published portfolios
could hold.

Usage::

    python scripts/data/download_funding_rates.py
    python scripts/data/download_funding_rates.py --start 2026-03-01 --end 2026-09-30 --symbols BTCUSDT ETHUSDT
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import RAW_DIR, MVO_6BPS_DIR  # noqa: E402
from shared.data.crypto_universe.binance_client import BinanceClient  # noqa: E402
from shared.data.crypto_universe.config import Config  # noqa: E402

logger = logging.getLogger("download_funding_rates")


def default_symbols(weights_root: Path) -> list[str]:
    symbols: set[str] = set()
    for path in weights_root.glob("Universe*/portfolio_target_weights_*.parquet"):
        symbols.update(map(str, pd.read_parquet(path).columns))
    return sorted(symbols)


def output_path(start: str, end: str) -> Path:
    return RAW_DIR / f"funding_rates_{start}_{end}.parquet"


def download(symbols: list[str], start: str, end: str, refresh: bool = False) -> pd.DataFrame:
    out = output_path(start, end)
    existing = pd.read_parquet(out) if out.exists() and not refresh else pd.DataFrame()
    done = set(existing["symbol"].unique()) if not existing.empty else set()
    # Few retries: invalid / never-listed symbols return HTTP 400 and should fail fast.
    client = BinanceClient(Config(use_futures=True, max_retries=3, retry_backoff_seconds=1.0))
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    end_ms = int((pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)).timestamp() * 1000) - 1

    frames = [existing] if not existing.empty else []
    todo = [s for s in symbols if s not in done]
    logger.info("%d symbols requested, %d cached, %d to download", len(symbols), len(done), len(todo))
    empty: list[str] = []
    for i, sym in enumerate(todo, 1):
        rows = client.get_funding_rates(sym, start_ms, end_ms)
        if not rows:
            empty.append(sym)
            # Record an explicit "no data" marker so reruns do not retry it.
            frames.append(pd.DataFrame({"symbol": [sym], "funding_time": [pd.NaT], "funding_rate": [float("nan")], "mark_price": [float("nan")]}))
            continue
        df = pd.DataFrame(rows)
        frames.append(
            pd.DataFrame(
                {
                    "symbol": sym,
                    "funding_time": pd.to_datetime(df["fundingTime"].astype("int64"), unit="ms", utc=True),
                    "funding_rate": pd.to_numeric(df["fundingRate"], errors="coerce"),
                    "mark_price": pd.to_numeric(df.get("markPrice"), errors="coerce"),
                }
            )
        )
        if i % 20 == 0:
            logger.info("  %d/%d downloaded", i, len(todo))

    result = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=["symbol", "funding_time", "funding_rate", "mark_price"]
    )
    result["funding_time"] = pd.to_datetime(result["funding_time"], utc=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    result.to_parquet(out, index=False)
    logger.info("Saved %d records for %d symbols -> %s", result["funding_rate"].notna().sum(), result["symbol"].nunique(), out)
    if empty:
        logger.warning("No funding history for %d symbols: %s", len(empty), empty)
    return result


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", default="2026-03-01", help="First UTC date (inclusive).")
    parser.add_argument("--end", default="2026-09-30", help="Last UTC date (inclusive).")
    parser.add_argument("--symbols", nargs="*", help="Symbols (default: all symbols in saved MVO weights).")
    parser.add_argument("--refresh", action="store_true", help="Re-download symbols already cached.")
    args = parser.parse_args()
    symbols = args.symbols or default_symbols(MVO_6BPS_DIR)
    download(symbols, args.start, args.end, refresh=args.refresh)


if __name__ == "__main__":
    main()
