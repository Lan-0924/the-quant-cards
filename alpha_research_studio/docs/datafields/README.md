# Datafields

> The generated reference is [DATAFIELDS.md](DATAFIELDS.md) (`scripts/generate_docs.py`). The app serves the same content live (`/docs`). The text below is the 2026-12-05 audit snapshot.

**Source of truth:** `shared.data.matrix.MatrixStore.available_features()` over the matrix cache
`research_data/cache/matrix/` (files named `<feature>__<freq>__<agg>.parquet`). Formulas are in
`shared/features/price_volume.py`. The snapshot below was taken 2026-12-05.

## How a datafield is addressed

In an expression, a datafield is written `feature:aggregation`, e.g. `close:last` or `volume:sum`.

- **Construction**: features are computed on **5m** Binance klines, then aggregated to **1h**.
  Bars are labelled by their open time (`closed="left", label="left"`), so no future data enters a bar.
- **Aggregations**: `last`, `mean`, `min`, `max`, `std`, `sum`. `open` also has `first`. A bare
  feature name in the Executor means `:last`.
- **Annualisation**: 8760 bars per year.
- **NaN**: means unknown or out of universe. It is never zero- or forward-filled.

## Universes

`Universe20`, `Universe50`, `Universe80`, `Universe100`, covering 2021–2026. These are dynamic,
monthly membership sets (`membership__<universe>.parquet`), loaded with
`MatrixStore.load_universe_mask` / `load_universe_matrix`. Raw-close bar returns for PnL are *not*
masked (`shared.data.returns.bar_returns_from_close`).

Project split: train 2022-01-01 → 2026-03-31, test 2026-04-01 → 2026-09-29.

## Feature catalogue (34 cached features)

The formulas apply to the 5m bar, where o/h/l/c = OHLC, v = base volume, q = quote volume and
n = number of trades. All denominators are protected with EPS = 1e-12.

| Group | Feature | Definition (5m) |
| --- | --- | --- |
| Price | `open`, `high`, `low`, `close` | Raw OHLC |
| Price | `typical_price` | (h + l + c) / 3 |
| Price | `weighted_close` | (h + l + 2c) / 4 |
| Candle shape | `body_ratio` | (c − o) / range |
| Candle shape | `upper_shadow_ratio`, `lower_shadow_ratio` | shadow / range |
| Return | `simple_return` | c / c₋₁ − 1 |
| Return | `log_return` | ln(c / c₋₁) |
| Volume / liquidity | `volume`, `quote_volume` | Raw |
| Volume / liquidity | `dollar_volume` | c · v |
| Volume / liquidity | `vwap` | Rolling 288-bar (1 day) VWAP |
| Volume / liquidity | `adv` | 20-day average daily volume |
| Market depth | `volume_per_range`, `quote_per_range` | volume / range |
| Trade activity | `num_trades` | Raw |
| Trade activity | `trades_per_volume` | n / v |
| Trade activity | `volume_per_trade`, `quote_per_trade` | v / n, q / n |
| Trade activity | `average_trade_size`, `average_trade_quote` | v / n, q / n |
| Order flow | `taker_buy_ratio`, `taker_sell_ratio` | taker base / v |
| Order flow | `buy_quote_ratio`, `sell_quote_ratio` | taker quote / q |
| Order flow | `order_imbalance`, `quote_imbalance` | (buy − sell) / total |
| Order flow | `buy_sell_ratio` | taker buy / taker sell |
| Volatility | `true_range` | max(h, c₋₁) − min(l, c₋₁) |
| Volatility | `intrabar_volatility` | (h − l) / c |
| Volatility | `body_volatility` | \|c − o\| / c |

The feature store holds more columns, e.g. `mid_price`, `candle_body`, `gap_return` and
`trades_per_quote`. They are **not** in the matrix cache, so they cannot be simulated until the
cache is extended. Extending the cache is a change to the shared dataset and is out of scope for
the studio.

The published alpha pools use 31 of the 34 features with all six aggregations. `open`,
`typical_price` and `weighted_close` are not used.
