"""Base Price & Volume feature generation.

Reads every raw klines parquet file (one file per symbol) and writes a new
parquet dataset containing only the generated *Price_Volume_Features* plus
the ``timestamp`` and ``symbol`` identifier columns.

Input layout::

    data/raw/klines/<SYMBOL>.parquet

Output layout::

    data/feature_store/price_volume/<SYMBOL>.parquet

All computations are fully vectorized with pandas. Parquet I/O uses the
pyarrow engine. Every generated column is ``float64`` and every denominator
is protected with ``EPS = 1e-12``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from shared.paths import FEATURE_STORE_DIR, KLINE_CACHE_DIR, RAW_DIR

logger = logging.getLogger(__name__)

#: Small constant added to every denominator to avoid division by zero.
EPS: float = 1e-12

#: Identifier columns preserved in the output.
ID_COLUMNS: tuple[str, ...] = ("timestamp", "symbol")

#: Raw OHLCV columns that should be kept alongside generated features.
ORIGINAL_COLUMNS: tuple[str, ...] = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "num_trades",
    "taker_buy_base",
    "taker_buy_quote",
)

#: Raw columns required to compute all features.
REQUIRED_COLUMNS: tuple[str, ...] = (
    "timestamp",
    "symbol",
    *ORIGINAL_COLUMNS,
)


@dataclass(frozen=True)
class FeatureConfig:
    """Configuration for rolling-window based features.

    Attributes:
        vwap_window: Rolling window (in bars) for the VWAP approximation.
            Default 288 bars = 1 day of 5-minute candles.
        bars_per_day: Number of bars per trading day (288 for 5m data).
        adv_window: ADV lookback expressed in trading days.
    """

    vwap_window: int = 288
    bars_per_day: int = 288
    adv_window: int = 20


# ---------------------------------------------------------------------------
# Feature blocks (each returns a DataFrame of float64 feature columns)
# ---------------------------------------------------------------------------

def compute_price_features(df: pd.DataFrame) -> pd.DataFrame:
    """Candle geometry / price shape features."""
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    range_ = h - l
    range_safe = range_ + EPS
    upper_shadow = h - np.maximum(o, c)
    lower_shadow = np.minimum(o, c) - l

    return pd.DataFrame(
        {
            "mid_price": (h + l) / 2.0,
            "typical_price": (h + l + c) / 3.0,
            "weighted_close": (h + l + 2.0 * c) / 4.0,
            "ohlc4": (o + h + l + c) / 4.0,
            "candle_range": range_,
            "candle_body": c - o,
            "upper_shadow": upper_shadow,
            "lower_shadow": lower_shadow,
            "body_ratio": (c - o) / range_safe,
            "upper_shadow_ratio": upper_shadow / range_safe,
            "lower_shadow_ratio": lower_shadow / range_safe,
        },
        index=df.index,
    )


def compute_return_features(df: pd.DataFrame) -> pd.DataFrame:
    """Bar-over-bar and intrabar return features."""
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    prev_close = c.shift(1)

    return pd.DataFrame(
        {
            "simple_return": (c - prev_close) / (prev_close + EPS),
            "log_return": np.log(np.maximum(c, EPS) / np.maximum(prev_close, EPS)),
            "open_close_return": (c - o) / (o + EPS),
            "high_low_return": (h - l) / (l + EPS),
            "gap_return": (o - prev_close) / (prev_close + EPS),
        },
        index=df.index,
    )


def compute_volume_features(df: pd.DataFrame, config: FeatureConfig) -> pd.DataFrame:
    """Volume / liquidity features including rolling VWAP and ADV."""
    h, l, c = df["high"], df["low"], df["close"]
    volume = df["volume"]
    quote_volume = df["quote_volume"]
    num_trades = df["num_trades"]
    range_safe = (h - l) + EPS

    typical_price = (h + l + c) / 3.0

    # Rolling VWAP approximated with the candle typical price.
    # NOTE: to switch to a cumulative intraday VWAP later, replace the two
    # rolling sums below with per-session cumulative sums.
    pv = typical_price * volume
    vwap = (
        pv.rolling(config.vwap_window, min_periods=config.vwap_window).sum()
        / (volume.rolling(config.vwap_window, min_periods=config.vwap_window).sum() + EPS)
    )

    # ADV: average daily volume (in base asset units) over the adv_window.
    adv_total_bars = config.adv_window * config.bars_per_day
    adv = (
        volume.rolling(adv_total_bars, min_periods=adv_total_bars).sum()
        / config.adv_window
    )

    return pd.DataFrame(
        {
            "dollar_volume": c * volume,
            "vwap": vwap,
            "adv": adv,
            "average_trade_size": volume / (num_trades + EPS),
            "average_trade_quote": quote_volume / (num_trades + EPS),
            "quote_per_base": quote_volume / (volume + EPS),
            "volume_per_range": volume / range_safe,
            "quote_per_range": quote_volume / range_safe,
        },
        index=df.index,
    )


def compute_order_flow_features(df: pd.DataFrame) -> pd.DataFrame:
    """Taker buy/sell order-flow features."""
    volume = df["volume"]
    quote_volume = df["quote_volume"]
    taker_buy_base = df["taker_buy_base"]
    taker_buy_quote = df["taker_buy_quote"]

    taker_sell_base = volume - taker_buy_base
    taker_sell_quote = quote_volume - taker_buy_quote

    return pd.DataFrame(
        {
            "taker_sell_base": taker_sell_base,
            "taker_sell_quote": taker_sell_quote,
            "taker_buy_ratio": taker_buy_base / (volume + EPS),
            "taker_sell_ratio": taker_sell_base / (volume + EPS),
            "buy_quote_ratio": taker_buy_quote / (quote_volume + EPS),
            "sell_quote_ratio": taker_sell_quote / (quote_volume + EPS),
            "order_imbalance": (taker_buy_base - taker_sell_base)
            / (taker_buy_base + taker_sell_base + EPS),
            "quote_imbalance": (taker_buy_quote - taker_sell_quote)
            / (taker_buy_quote + taker_sell_quote + EPS),
            "buy_sell_ratio": taker_buy_base / (taker_sell_base + EPS),
        },
        index=df.index,
    )


def compute_trade_activity_features(df: pd.DataFrame) -> pd.DataFrame:
    """Trade count / activity features."""
    volume = df["volume"]
    quote_volume = df["quote_volume"]
    num_trades = df["num_trades"]

    return pd.DataFrame(
        {
            "trades_per_volume": num_trades / (volume + EPS),
            "trades_per_quote": num_trades / (quote_volume + EPS),
            "volume_per_trade": volume / (num_trades + EPS),
            "quote_per_trade": quote_volume / (num_trades + EPS),
        },
        index=df.index,
    )


def compute_volatility_features(df: pd.DataFrame) -> pd.DataFrame:
    """Range / volatility features."""
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    prev_close = c.shift(1)

    true_range = np.maximum.reduce(
        [
            (h - l).to_numpy(),
            (h - prev_close).abs().to_numpy(),
            (l - prev_close).abs().to_numpy(),
        ]
    )

    return pd.DataFrame(
        {
            "true_range": true_range,
            "intrabar_volatility": (h - l) / (c + EPS),
            "body_volatility": (c - o).abs() / (c + EPS),
        },
        index=df.index,
    )


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def generate_price_volume_features(
    df: pd.DataFrame, config: FeatureConfig | None = None
) -> pd.DataFrame:
    """Compute all Price & Volume features for one symbol's klines frame.

    Args:
        df: Raw klines DataFrame sorted by timestamp.
        config: Optional rolling-window configuration.

    Returns:
        DataFrame containing ``timestamp``, ``symbol``, the original raw
        OHLCV(V) columns and all generated float64 feature columns. The
        original columns are preserved (not overwritten) so downstream code
        can access both raw and derived values.
    """
    config = config or FeatureConfig()

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Input frame is missing required columns: {missing}")

    blocks = [
        compute_price_features(df),
        compute_return_features(df),
        compute_volume_features(df, config),
        compute_order_flow_features(df),
        compute_trade_activity_features(df),
        compute_volatility_features(df),
    ]
    features = pd.concat(blocks, axis=1).astype("float64")

    output_cols = list(ID_COLUMNS) + list(ORIGINAL_COLUMNS)
    return pd.concat(
        [
            df[output_cols].reset_index(drop=True),
            features.reset_index(drop=True),
        ],
        axis=1,
    )


def process_file(
    input_path: Path, output_dir: Path, config: FeatureConfig | None = None
) -> Path:
    """Process one raw klines parquet file and write the feature parquet.

    Args:
        input_path: Path to ``<SYMBOL>.parquet`` in the raw dataset.
        output_dir: Destination directory for feature parquet files.

    Returns:
        Path of the written output file.
    """
    df = pd.read_parquet(input_path, engine="pyarrow")
    if df.empty or len(df.columns) == 0:
        logger.warning("Skipping empty input file: %s", input_path.name)
        return input_path

    features = generate_price_volume_features(df, config)

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / input_path.name
    features.to_parquet(output_path, engine="pyarrow", index=False)
    return output_path


def load_feature_dataset(
    feature_dir: Path | str = FEATURE_STORE_DIR,
    symbols: list[str] | None = None,
    columns: list[str] | None = None,
) -> pd.DataFrame:
    """Load the per-symbol feature files as one long-format DataFrame.

    The directory of per-symbol parquet files is treated as a single logical
    dataset with schema ``['timestamp', 'symbol', ...features]``. Only the
    requested symbols/columns are read from disk (predicate/column pushdown).

    Args:
        feature_dir: Directory containing ``<SYMBOL>.parquet`` feature files.
        symbols: Optional subset of symbols to load (e.g. ``["BTCUSDT"]``).
            Loads all symbols when ``None``.
        columns: Optional subset of columns to read. ``timestamp`` and
            ``symbol`` are always included.

    Returns:
        Long-format DataFrame sorted by ``(symbol, timestamp)``.
    """
    feature_dir = Path(feature_dir)
    files = sorted(feature_dir.glob("*.parquet"))
    if symbols is not None:
        wanted = set(symbols)
        files = [f for f in files if f.stem in wanted]
    if not files:
        raise FileNotFoundError(f"No matching feature files in {feature_dir}")

    if columns is not None:
        columns = list(dict.fromkeys([*ID_COLUMNS, *columns]))

    frames = [pd.read_parquet(f, engine="pyarrow", columns=columns) for f in files]
    df = pd.concat(frames, ignore_index=True)
    if not df.empty:
        df = df.sort_values(by=["symbol", "timestamp"], ignore_index=True)
    logger.info("Loaded %d file(s), %d rows from %s", len(files), len(df), feature_dir)
    return df


def run_pipeline(
    input_dir: Path | str | None = None,
    output_dir: Path | str = FEATURE_STORE_DIR,
    config: FeatureConfig | None = None,
) -> list[Path]:
    """Process every parquet file in ``input_dir``.

    Args:
        input_dir: Directory containing raw klines parquet files. Defaults to
            ``research_data/raw/klines`` or ``research_data/cache/klines`` if raw does not exist.
        output_dir: Directory that will receive the feature parquet files.
        config: Optional rolling-window configuration.

    Returns:
        List of written output file paths.
    """
    if input_dir is None:
        raw_path = RAW_DIR / "klines"
        cache_path = KLINE_CACHE_DIR
        input_dir = raw_path if (raw_path.exists() and any(raw_path.glob("*.parquet"))) else cache_path

    input_dir = Path(input_dir)
    output_dir = Path(output_dir)

    parquet_files = sorted(input_dir.glob("*.parquet"))
    if not parquet_files:
        logger.warning("No parquet files found in %s", input_dir)
        return []

    logger.info("Found %d parquet file(s) in %s", len(parquet_files), input_dir)

    written: list[Path] = []
    for path in parquet_files:
        try:
            output_path = process_file(path, output_dir, config)
        except Exception:
            logger.exception("Failed to process %s", path.name)
            continue
        written.append(output_path)
        logger.info("Processed %s -> %s", path.name, output_path)

    logger.info(
        "Done: %d/%d file(s) processed. Output directory: %s",
        len(written),
        len(parquet_files),
        output_dir.resolve(),
    )
    return written


def main() -> None:
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate base Price & Volume features from raw klines."
    )
    parser.add_argument(
        "--input-dir", default=None, help="Raw klines directory (defaults to research_data/raw/klines or research_data/cache/klines)."
    )
    parser.add_argument(
        "--output-dir",
        default=str(FEATURE_STORE_DIR),
        help="Feature store output directory.",
    )
    parser.add_argument(
        "--vwap-window", type=int, default=288, help="Rolling VWAP window in bars."
    )
    parser.add_argument(
        "--bars-per-day", type=int, default=288, help="Bars per trading day."
    )
    parser.add_argument(
        "--adv-window", type=int, default=20, help="ADV window in trading days."
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )

    config = FeatureConfig(
        vwap_window=args.vwap_window,
        bars_per_day=args.bars_per_day,
        adv_window=args.adv_window,
    )
    run_pipeline(args.input_dir, args.output_dir, config)


if __name__ == "__main__":
    main()
