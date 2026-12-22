# Crypto Dynamic Universe Builder

Builds historical dynamic crypto universes (Universe20/50/80/100) from
Binance 5-minute OHLCV data over 2021-01-01 → 2025-12-31.

## Install

```powershell
pip install -r requirements.txt
```

## Run

```powershell
# Spot USDT pairs (default)
python scripts/crawl_universe.py

# USDT-M perpetual futures instead
python scripts/crawl_universe.py --futures

# Custom range / output location
python scripts/crawl_universe.py --start 2021-01-01 --end 2025-12-31 --data-dir data
```

## Pipeline

| Step | Module | Description |
|------|--------|-------------|
| 1 | `crypto_universe/binance_client.py` | Fetch all `TRADING` USDT pairs (leveraged tokens excluded); retries + rate-limit handling |
| 2 | `crypto_universe/downloader.py` | Paginated 5m klines download (1000/request), cached per symbol under `data/cache/klines/` |
| 3 | `crypto_universe/universe.py` | Daily dollar volume = Σ(close × volume); ADV30 = 30-day rolling mean |
| 4 | `crypto_universe/universe.py` | Monthly rebalance, listing age ≥ 180 days, hysteresis entry/exit ranks (20/25, 50/60, 80/95, 100/120), fixed within month |
| 5 | `crypto_universe/export.py` | Zstd-compressed Parquet, sorted by timestamp then symbol |

## Outputs

```
data/raw/
  Universe20_2021-2025.parquet
  Universe50_2021-2025.parquet
  Universe80_2021-2025.parquet
  Universe100_2021-2025.parquet
```

Columns: `timestamp, symbol, open, high, low, close, volume, quote_volume,
num_trades, taker_buy_base, taker_buy_quote`.

## Notes

- Downloads are cached; re-running resumes without re-hitting the API.
- No look-ahead: each month's ranking uses the last ADV30 value strictly
  before the rebalance date.
- Listing date is proxied by the first observed bar; symbols listed before
  the sample start automatically satisfy the age filter after mid-2021.
- A full 5-year, ~400-symbol 5m download is large (hundreds of millions of
  rows) and can take many hours on first run.
