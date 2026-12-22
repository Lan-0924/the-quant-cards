# Module: Shared data foundation (`shared/data`, `shared/features`)

**Products:** D10 (market data collection, cleaning and normalisation), D11 (research dataset),
D4 (feature engineering, together with the operator library).

## Purpose

Download Binance USDT-M perpetual market data, clean and validate it, build point-in-time dynamic
universes, compute per-symbol features and serve them as wide, validated matrices to every
research branch.

## Responsibilities and files

| Responsibility | File |
|---|---|
| Binance REST client (klines, exchangeInfo, funding), retries, rate limiting | `shared/data/crypto_universe/binance_client.py` |
| Bulk kline download per symbol, de-duplication, schema (`OHLCV_SCHEMA`) | `shared/data/crypto_universe/downloader.py` |
| Universe construction: daily dollar volume, trailing ADV, monthly top-N (20/50/80/100) incl. delisted symbols | `shared/data/crypto_universe/universe.py` |
| Export of universe kline files (`raw/Universe*_2021-2026.parquet`) | `shared/data/crypto_universe/export.py` |
| End-to-end ingestion pipeline | `shared/data/crypto_universe/pipeline.py` |
| Settings (dates, interval, universe specs, data dir) | `shared/data/crypto_universe/config.py` |
| Per-symbol 5m features in six groups: price, return, volume, order flow, trade activity, volatility (`compute_*_features`, `generate_price_volume_features`, `run_pipeline`) | `shared/features/price_volume.py` |
| Long → wide pivot, 5m → 1h resampling (`closed="left", label="left"`), universe masking, parquet matrix cache | `shared/data/matrix.py` (`MatrixStore`, `MatrixStoreConfig`, `forward_returns`) |
| Data-contract validation (unique increasing UTC index, unique columns) | `shared/data/validation.py` (`validate_matrix`) |
| PnL return definition (gap-aware bar returns) | `shared/data/returns.py` (`bar_returns_from_close`) |
| Project paths and environment overrides | `shared/paths.py` |

## Entry points

| Script | Does |
|---|---|
| `scripts/data/crawl_universe.py` | full ingestion: download + universes + export |
| `scripts/data/rebuild_universes.py` | rebuild universe membership from downloaded klines |
| `scripts/data/download_funding_rates.py` | funding history → `research_data/raw/funding_rates_*.parquet` |
| `python -m shared.features.price_volume` | build the feature store |
| `scripts/data/build_matrix_cache.py`, `rebuild_matrix_cache.py` | wide matrix cache |
| `scripts/data/cache_aggregations.py`, `cache_feature_groups.py` | extra 1h aggregations of feature groups |
| `scripts/data/check_universe_coverage.py` | coverage / data-health check of universes vs feature store |

## Inputs and outputs

- Input: Binance public REST API (no key).
- Output (`research_data/`, see `research_data/README.md`):
  `cache/klines/` (per-symbol raw klines), `raw/Universe{20,50,80,100}_2021-2026.parquet`,
  `raw/funding_rates_*.parquet`, `feature_store/price_volume/<SYMBOL>.parquet`,
  `cache/matrix/<feature>__<freq>__<agg>.parquet`, `cache/matrix/membership__<universe>.parquet`.

## Dependencies

numpy, pandas, pyarrow, requests. No dependency on `quantcards`, `pattcards` or `paper_trading`.

## Verification

`tests/quantcards/test_high05_historical_survivorship.py` (universe construction, delisted
symbols), `tests/quantcards/test_raw_price_universe_separation.py` (returns vs universe mask),
`tests/quantcards/operators/test_no_lookahead.py` (forward returns, no look-ahead),
`tests/paper_trading/test_market_data.py` (feature generation on live klines),
`tests/quantcards/test_high01_numerical_stability.py` (real matrix cache, skipped if absent).
