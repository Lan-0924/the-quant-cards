"""Export universe-filtered OHLCV data to Parquet files."""

from __future__ import annotations

import logging

import pandas as pd

from .config import Config

logger = logging.getLogger(__name__)

#: Column order of the exported files.
EXPORT_COLUMNS: list[str] = [
    "timestamp",
    "symbol",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "num_trades",
    "taker_buy_base",
    "taker_buy_quote",
]


def _filter_symbol_to_universe(
    df: pd.DataFrame, member_months: pd.DatetimeIndex
) -> pd.DataFrame:
    """Keep only rows whose month is one of the symbol's membership months."""
    bar_month = df["timestamp"].dt.tz_convert(None).dt.to_period("M")
    allowed = member_months.tz_convert(None).to_period("M")
    return df.loc[bar_month.isin(allowed)]


def export_universe(
    name: str,
    membership: pd.DataFrame,
    ohlcv: dict[str, pd.DataFrame],
    config: Config,
) -> None:
    """Write one universe parquet file containing only member-month data.

    Args:
        name: Universe name, used in the output filename.
        membership: DataFrame with ``month_start`` and ``symbol`` columns.
        ohlcv: Full per-symbol 5m OHLCV data.
        config: Pipeline configuration.
    """
    config.raw_dir.mkdir(parents=True, exist_ok=True)
    path = config.raw_dir / f"{name}_{config.output_suffix}.parquet"

    parts: list[pd.DataFrame] = []
    for symbol, group in membership.groupby("symbol", observed=True):
        df = ohlcv.get(str(symbol))
        if df is None:
            continue
        months = pd.DatetimeIndex(group["month_start"])
        part = _filter_symbol_to_universe(df, months)
        if not part.empty:
            parts.append(part[EXPORT_COLUMNS])

    if not parts:
        logger.warning("%s: no data to export", name)
        return

    out = pd.concat(parts, ignore_index=True)
    out["symbol"] = out["symbol"].astype("category")
    out = out.sort_values(["timestamp", "symbol"], ignore_index=True)
    out.to_parquet(path, index=False, compression="zstd")
    logger.info(
        "%s -> %s (%d rows, %d symbols)",
        name, path, len(out), out["symbol"].nunique(),
    )
