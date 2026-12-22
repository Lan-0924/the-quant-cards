# Crypto Futures Dataset - Binance USDT-M Perpetuals

Research dataset of the project (product D11): historical market data for Binance USDT-M perpetual futures contracts, covering raw universe kline data, an engineered feature store and the wide matrix cache used by all research code.

This folder is **not tracked by git** (≈68 GB) except this README and `samples/`. Code finds it through
`shared.paths.DATA_DIR` (override with the `QUANT_DATA_DIR` environment variable). It is produced by
`scripts/data/` (see `docs/usage/execution_guide.md` §3).

---

## Directory Structure

```
research_data/
├── raw/                   # Historical OHLCV kline data per universe tier + funding rates
├── feature_store/
│   └── price_volume/      # Engineered price & volume features, one file per symbol
├── cache/
│   ├── matrix/            # Wide <feature>__<freq>__<agg>.parquet + membership__<universe>.parquet
│   └── klines/            # Per-symbol kline cache of the downloader
├── results/               # Intermediate research results (e.g. production re-backtests)
└── samples/               # Small tracked samples (BTCUSDT3600.csv for the H&S detector demo)
```

---

## `raw/`

Contains historical 5-minute kline data for multiple **universe tiers** (U20, U50, U80, U100), where the number denotes the approximate count of top liquid USDT-M perpetual pairs included at each rebalance.

### Files

| File | Universe Size | Rows | Coverage |
|------|--------------|------|----------|
| `Universe20_2021-2026.parquet` | Top ~20 pairs | 12,363,552 | 2021-01-01 → 2026-09-29 |
| `Universe50_2021-2026.parquet` | Top ~50 pairs | 30,603,853 | 2021-01-01 → 2026-09-29 |
| `Universe80_2021-2026.parquet` | Top ~80 pairs | 47,937,637 | 2021-01-01 → 2026-09-29 |
| `Universe100_2021-2026.parquet` | Top ~100 pairs | 56,700,613 | 2021-01-01 → 2026-09-29 |

### Schema

| Column | Type | Description |
|--------|------|-------------|
| `timestamp` | `datetime64[ms, UTC]` | Candle open time (UTC, 5-minute intervals) |
| `symbol` | `category` | Trading pair symbol (e.g., `BTCUSDT`) |
| `open` | `float64` | Open price |
| `high` | `float64` | High price |
| `low` | `float64` | Low price |
| `close` | `float64` | Close price |
| `volume` | `float64` | Base asset volume |
| `quote_volume` | `float64` | Quote asset volume (USDT) |
| `num_trades` | `int64` | Number of trades |
| `taker_buy_base` | `float64` | Taker buy volume (base asset) |
| `taker_buy_quote` | `float64` | Taker buy volume (quote asset) |

### Usage

```python
import pandas as pd

from shared.paths import RAW_DIR

df = pd.read_parquet(RAW_DIR / "Universe20_2021-2026.parquet")
print(df.shape)   # (12_363_552, 11)
print(df.head())
```

---

## `feature_store/price_volume/`

Contains pre-engineered price and volume features derived from raw kline data, stored **one Parquet file per trading symbol**. Each file spans the same time range as the raw data.

- **530 symbols** total (all USDT-M pairs with sufficient history)
- **5-minute resolution**, UTC timestamps
- **Date range:** 2021-01-01 → 2026-09-29

### Schema (51 columns)

**Raw OHLCV**

| Column | Type | Description |
|--------|------|-------------|
| `timestamp` | `datetime64[ms, UTC]` | Candle open time (UTC) |
| `symbol` | `category` | Trading pair symbol |
| `open`, `high`, `low`, `close` | `float64` | OHLC prices |
| `volume` | `float64` | Base asset volume |
| `quote_volume` | `float64` | Quote asset volume |
| `num_trades` | `int64` | Number of trades |
| `taker_buy_base` | `float64` | Taker buy volume (base) |
| `taker_buy_quote` | `float64` | Taker buy volume (quote) |

**Price Aggregates**

| Column | Type | Description |
|--------|------|-------------|
| `mid_price` | `float64` | `(high + low) / 2` |
| `typical_price` | `float64` | `(high + low + close) / 3` |
| `weighted_close` | `float64` | `(high + low + 2×close) / 4` |
| `ohlc4` | `float64` | `(open + high + low + close) / 4` |

**Candle Structure**

| Column | Type | Description |
|--------|------|-------------|
| `candle_range` | `float64` | `high - low` |
| `candle_body` | `float64` | `|close - open|` |
| `upper_shadow` | `float64` | Upper wick length |
| `lower_shadow` | `float64` | Lower wick length |
| `body_ratio` | `float64` | Body as fraction of range |
| `upper_shadow_ratio` | `float64` | Upper wick as fraction of range |
| `lower_shadow_ratio` | `float64` | Lower wick as fraction of range |

**Returns**

| Column | Type | Description |
|--------|------|-------------|
| `simple_return` | `float64` | Close-to-close simple return |
| `log_return` | `float64` | Close-to-close log return |
| `open_close_return` | `float64` | Open-to-close return within bar |
| `high_low_return` | `float64` | High-to-low return within bar |
| `gap_return` | `float64` | Previous close to current open |

**Volume & Liquidity**

| Column | Type | Description |
|--------|------|-------------|
| `dollar_volume` | `float64` | Close × volume |
| `vwap` | `float64` | Volume-weighted average price |
| `adv` | `float64` | Average daily volume proxy |
| `average_trade_size` | `float64` | Average volume per trade |
| `average_trade_quote` | `float64` | Average quote value per trade |
| `quote_per_base` | `float64` | Quote volume / base volume |
| `volume_per_range` | `float64` | Volume / candle range |
| `quote_per_range` | `float64` | Quote volume / candle range |

**Order Flow**

| Column | Type | Description |
|--------|------|-------------|
| `taker_sell_base` | `float64` | Taker sell volume (base) |
| `taker_sell_quote` | `float64` | Taker sell volume (quote) |
| `taker_buy_ratio` | `float64` | Taker buy / total volume |
| `taker_sell_ratio` | `float64` | Taker sell / total volume |
| `buy_quote_ratio` | `float64` | Taker buy quote / total quote volume |
| `sell_quote_ratio` | `float64` | Taker sell quote / total quote volume |
| `order_imbalance` | `float64` | Buy volume − sell volume (normalized) |
| `quote_imbalance` | `float64` | Buy quote − sell quote (normalized) |
| `buy_sell_ratio` | `float64` | Taker buy / taker sell volume |
| `trades_per_volume` | `float64` | Trades / volume |
| `trades_per_quote` | `float64` | Trades / quote volume |
| `volume_per_trade` | `float64` | Volume / number of trades |
| `quote_per_trade` | `float64` | Quote volume / number of trades |

**Volatility**

| Column | Type | Description |
|--------|------|-------------|
| `true_range` | `float64` | True Range (Wilder) |
| `intrabar_volatility` | `float64` | `(high − low) / open` |
| `body_volatility` | `float64` | `|close − open| / open` |

### Usage

```python
import pandas as pd
from shared.paths import FEATURE_STORE_DIR   # research_data/feature_store/price_volume

# Load a single symbol
df = pd.read_parquet(FEATURE_STORE_DIR / "BTCUSDT.parquet")
print(df.shape)       # (604224, 51)
print(df.dtypes)
print(df.head())

# Load multiple symbols efficiently
symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
frames = [pd.read_parquet(FEATURE_STORE_DIR / f"{s}.parquet") for s in symbols]
combined = pd.concat(frames, ignore_index=True)
```

---

## Notes

- All timestamps are in **UTC** and use 5-minute bar frequency.
- Universe files are long-format (stacked by symbol); the feature store is split by symbol for efficient per-asset loading.
- File sizes range from ~3 MB (short-history pairs) to ~200 MB (major pairs like BTCUSDT).
