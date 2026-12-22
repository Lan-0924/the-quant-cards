# Existing QuantCard system audit

- **Date**: 2026-12-05.
- **Baseline**: `main` @ `03c27b5`, working tree clean. The studio branch `alpha-research-studio` was created from it.
- **Method**: read-only inspection of the code, the data (`pyarrow` schemas, row counts, index ranges) and the published artifacts. Every statement below was checked against code or data. Anything that could not be checked is listed under **Unresolved**.

---

## 1. Implementation locations

| Concern | Location | Role for the studio |
| --- | --- | --- |
| Paths / env overrides | `shared/paths.py` (`DATA_DIR`, `QUANT_DATA_DIR`) | Read-only import |
| Matrix access | `shared/data/matrix.py` (`MatrixStore`, `MatrixStoreConfig`, `_resample_wide`, `forward_returns`) | Read-only import, behind a guard (see §9) |
| Matrix contract | `shared/data/validation.py` (`validate_matrix`) | Indirect |
| PnL returns | `shared/data/returns.py` (`bar_returns_from_close`) | Read-only import |
| Feature pipeline | `shared/features/price_volume.py` | Documentation source only. It is never run. |
| Universe construction | `shared/data/crypto_universe/{config,universe,pipeline}.py` | Documentation source only. Its outputs are read. |
| Metrics | `shared/evaluation/metrics.py` | Read-only import (Sharpe, Turnover, Fitness, MaxDD, equity) |
| Operators | `quantcards/operators/{registry,specs,math,cross_sectional,time_series,statistical,logical,utils}.py` | Read-only import |
| Expression AST | `quantcards/autoalpha/ast_nodes.py` | Read-only import |
| Expression evaluation | `quantcards/autoalpha/executor.py` (`Executor`) | Read-only import |
| Backtest | `quantcards/backtest/engine.py` (`BacktestConfig`, `to_positions`, `backtest_alpha`) | Read-only import |
| In-sample Sharpe recipe | `scripts/quantcards/pool_aggregate.py::UniverseEvaluator` | Reference only (scripts are never imported) |
| Published alphas | `artifacts/quantcards/alpha_pool/Universe{20,50,80,100}_pool/alpha_pool.json` | Read-only parity data |
| Operator spec | `docs/specs/operator_library_spec.md`, `operator_spec_addendum_v1.1.md` | Documentation source |
| Metric spec | `docs/specs/metrics_definitions_and_methodology.md` | Documentation source |

These components were removed from the codebase on 2026-12-04 and are **not present**: ARW-1, ARW-2, the Barra-style risk model, turnover-aware MVO, PattCards Branch A v1 and Branch B (root `CLAUDE.md`; git tags `*-pre-consolidation-20261204`). There is nothing of theirs to reuse or protect.

There is **no database** anywhere in the repository. Persistence is parquet, JSON and CSV files.

## 2. Cryptocurrency datasets

The dataset root is `research_data/` (untracked, ~68 GB, path from `shared.paths.DATA_DIR`). The source, per `research_data/README.md`, is **Binance USDT-M perpetual futures**.

| Dataset | Files | Schema | Coverage |
| --- | --- | --- | --- |
| Raw 5m klines per universe tier | `raw/Universe{20,50,80,100}_2021-2026.parquet` | `timestamp` (ms, UTC, candle open time), `symbol` (dictionary), `open, high, low, close, volume, quote_volume` (float64), `num_trades` (int64), `taker_buy_base, taker_buy_quote` (float64) | 2021-01-01 → 2026-09-29. Universe20 has 12,363,552 rows. |
| Feature store, 5m | `feature_store/price_volume/<SYMBOL>.parquet` (530 files) | 51 columns: id columns, the raw columns above, and 40 derived features (see §6) | Per symbol |
| Wide matrix cache, 1h | `cache/matrix/<feature>__1h__<agg>.parquet` | Index `timestamp` (`datetime64[ms, UTC]`), 530 symbol columns, float64 | 50,352 hourly bars, 2021-01-01 00:00 → 2026-09-29 23:00 UTC |
| Universe membership | `cache/matrix/membership__Universe{N}_2021-2026.parquet` | Index month start; boolean symbol columns | 63 months, 2021-07-01 → 2026-09-01 |
| Funding rates | `raw/funding_rates_2026-03-01_2026-09-30.parquet` | `symbol, funding_time, funding_rate, mark_price` | 2026-03 → 2026-09 only. **Not used by the studio.** No expression feature exists for it. |

### Cached matrices (what a simulation can use)

- **Total**: 209 files. 18 GB on disk.
- **Features**: 34 features × 6 aggregations `{last, mean, min, max, std, sum}`, plus `open__1h__first`.
- **Membership**: plus 4 membership files.
- **Timeframe**: **1h only** (`freq="1h"`). No other frequency is cached.
- **Size in memory**: one matrix is about 214 MB and loads in about 1.2 s on this machine (measured for `close__1h__last`).

### Asset coverage per universe (from the membership cache)

| Universe | Members per month (min / mean / max) | Distinct symbols ever | Months |
| --- | --- | --- | --- |
| Universe20 | 20 / 22.4 / 25 | 150 | 63 |
| Universe50 | 50 / 55.4 / 59 | 277 | 63 |
| Universe80 | 59 / 86.9 / 95 | 355 | 63 |
| Universe100 | 59 / 102.7 / 119 | 392 | 63 |

Membership starts in **2021-07**, because `min_listing_age_days = 180` applies from a 2021-01-01 data start. Before 2021-07-01 no symbol is a member, so simulations cannot start earlier.

## 3. Universe methodology (as implemented)

Source: `shared/data/crypto_universe/universe.py::build_monthly_universes` and `config.py`.

- **Ranking**: at each month start, symbols are ranked by **30-day ADV of daily dollar volume** (`close × volume`, summed per UTC day). Only data strictly before the month start is used (`adv.loc[adv.index < month_start]`).
- **Eligibility**:
  - Listing age of at least 180 days.
  - Symbols that ceased trading before the month start are excluded (delisting dates, or the recent-volume fallback).
  - `include_inactive=True` keeps delisted contracts in the candidate set, to avoid survivorship bias.
- **Hysteresis** (entry / exit rank): U20 20/25, U50 50/60, U80 80/95, U100 100/120.
- **Holding period**: membership is fixed for the whole month.
- **Projection to bars**: `MatrixStore.load_universe_mask` floors each bar timestamp to its month and broadcasts. Cells outside the universe become NaN in the features (`apply_universe_mask`).

The studio **reuses this membership as-is**. It does not construct any universe of its own.

## 4. Timestamp and aggregation semantics (what `:last` means)

- **5m bars**: `timestamp` is the candle **open** time.
- **5m → 1h**: `_resample_wide` uses `resample("1h", closed="left", label="left")`. The 1h value stamped `t` aggregates the twelve 5m bars with open times in `[t, t+1h)`.
- **Aggregation suffix** (`feature:agg`), applied to those twelve 5m values:
  - `last`: the value of the final 5m bar, open time `t+55m`. For `close:last` that is the close at `t+1h`.
  - `mean`, `min`, `max`, `std`, `sum`: the pandas resampler methods.
  - For `sum`, a target bar with no observations is NaN, not 0.
  - `first` exists only for `open`.
- **Availability**: a value stamped `t` is therefore known at `t+1h`.
- **PnL return**: `bar_returns_from_close(close:last)[t] = close[t]/close[t-1] − 1`, the return realised **during** bar `t`.
  - Interior gaps give 0 on the interim bars, then the full compound return on the recovery bar.
  - Before listing or after delisting the return is NaN.
- **Execution lag**: `_pnl_from_weights` shifts weights by `execution_lag = 1`. A signal stamped `t` earns the return of bar `t+1`, so there is no look-ahead.
- **Executor keys**: features are `"<name>:<agg>"`. A bare name registered in the `Executor` is aliased to `:last`.

## 5. Operators

- **Registry**: `quantcards/operators/registry.py`. `get_operators(category)` returns `OperatorSpec(name, category, function, arity, axis, requires_window, sign_behavior, description, param_names, returns_boolean)`.
- **Count**: 52 operators. MATHEMATICAL 15, CROSS_SECTIONAL 8, TIME_SERIES 16, STATISTICAL 6, LOGICAL 7.
- The full list is in `docs/operators/OPERATORS.md`, generated from the live registry.

Verified numerical policy (`quantcards/operators/utils.py`):
- **Infinities**: every output passes `sanitize_numeric`, which maps `±Inf` to NaN.
- **Division**: `safe_div` turns a denominator with `|y| ≤ epsilon` into NaN.
- **Binary alignment**: binary operators align with an **outer join** (`align_binary`). At least one operand must be a DataFrame (`require_dataframe_operand`).
- **Window parameters**:
  - `validate_window`: an `int` > 0, where bool and float are rejected.
  - `validate_min_periods`: `1 ≤ min_periods ≤ window`; the default equals the window.
  - `validate_quantiles` and `validate_clip_bounds` check their own parameters.
- **Cross-sectional operators** skip NaN cells, which stay NaN.

The worked example in the brief, `sub(signed_sqrt(upper_shadow_ratio:last), demean(body_ratio:last))`, is verified piece by piece:

| Token | Actual definition | Source |
| --- | --- | --- |
| `upper_shadow_ratio` | `(high − max(open, close)) / (high − low + 1e-12)` per 5m bar | `price_volume.py::compute_price_features` |
| `body_ratio` | `(close − open) / (high − low + 1e-12)` per 5m bar | same |
| `:last` | The 1h bar takes the last 5m value (§4) | `matrix.py::_resample_wide` |
| `signed_sqrt(x)` | `sign(x) · sqrt(|x|)`, element-wise, ±Inf → NaN | `math.py::signed_sqrt` |
| `demean(x)` | `x[t,i] − mean_i(x[t,:])`, NaN excluded from the mean and kept NaN | `cross_sectional.py::demean` |
| `sub(x, y)` | `x − y`, outer-aligned, ±Inf → NaN | `math.py::sub` |

## 6. Datafields

- **Simulatable**: 34 features are in the 1h matrix cache:
  - Prices: `open, high, low, close, typical_price, weighted_close, vwap`
  - Candle shape: `body_ratio, upper_shadow_ratio, lower_shadow_ratio`
  - Returns: `simple_return, log_return`
  - Volume and liquidity: `volume, quote_volume, dollar_volume, adv`
  - Trade activity: `num_trades, average_trade_size, average_trade_quote, volume_per_trade, quote_per_trade, trades_per_volume`
  - Market depth: `volume_per_range, quote_per_range`
  - Order flow: `taker_buy_ratio, taker_sell_ratio, buy_quote_ratio, sell_quote_ratio, order_imbalance, quote_imbalance, buy_sell_ratio`
  - Volatility: `true_range, intrabar_volatility, body_volatility`
- **In the feature store but not cached**, so they **cannot** be simulated without changing the shared dataset:
  - `mid_price, ohlc4, candle_range, candle_body, upper_shadow, lower_shadow`
  - `open_close_return, high_low_return, gap_return`
  - `quote_per_base, taker_sell_base, taker_sell_quote, trades_per_quote`
  - and the raw `taker_buy_base`, `taker_buy_quote`
- Formulas, units and validity conditions per field are in `docs/datafields/DATAFIELDS.md`. They were transcribed from `price_volume.py`, which uses `EPS = 1e-12` in every denominator, `vwap_window = 288` 5m bars and `adv_window = 20` days of 288 bars.

## 7. Expression syntax and semantics

- **Canonical form**: the string from `Node.to_string()` (`ast_nodes.py`):
  - operator: `op(child, …, key=value, …)`
  - feature: `name:agg`
  - constant: `f"{float(v):g}"`
- **Identity**: an alpha's identity is this canonical string (`alpha_id` = a hash of it).
- **Construction checks**: `OperatorNode.__post_init__` enforces the registered arity and a required `window`.
- **Parser**: **none exists.** Alphas are stored as the JSON `node` (`to_dict` / `node_from_dict`) next to the `expression` string.
- **Published pools**: 479 alphas over 31 features and 40 operators, with every aggregation used. The only parameter that appears is `window`, and there are no constants.
- **Evaluation**:
  - Bottom-up recursive evaluation with a cache of sub-expressions (`Executor.evaluate`).
  - Constants are broadcast to full panels.
  - Operator `ValueError` / `TypeError` exceptions become `ExecutionError`.
- **Sign**: AutoAlpha negates alphas with negative IC and stores `sign` separately. The `expression` string itself carries no sign.

The full specification is in `docs/expression_language/EXPRESSION_SPECIFICATION.md`.

## 8. Simulation and evaluation (as implemented)

`backtest_alpha(alpha, bar_returns, config, universe_mask=None)` runs these steps:

1. **Positions** (`to_positions`): per bar, demean across valid names, then divide by the sum of absolute values. This gives dollar-neutral, unit-gross weights. Rows with fewer than `min_names` (3) valid names get no position.
2. **PnL** (`_pnl_from_weights`): `held = weights.shift(1)`. A bar's PnL is `Σ held·r`. Unheld names contribute 0. If a held name has an unknown return, the bar PnL is NaN. A bar with no held names earns 0.
3. **Turnover** (`turnover_series(held)`): `Σ|w_t − w_{t−1}|` per bar, with NaN treated as 0.
4. **Cost**: `turnover × cost_bps / 2e4`, where `cost_bps` is the **round-trip** cost.
5. **Metrics** (`_summarize` → `PerformanceMetrics`, computed on net returns with NaN bars dropped):
   - **Sharpe** = `mean/std(ddof=1) · √8760`, risk-free rate 0.
   - **Turnover** = the mean of the per-bar one-way turnover (an hourly figure).
   - **Fitness** = `fitness_score(sharpe, total_return, turnover) = sharpe · √(|total_return| / max(turnover, 1e-12))`, where `total_return` is the additive sum of net returns.
   - **MaxDD** = `max_t(max_{s≤t} E_s − E_t)` with `E = 1 + cumsum(r)`, in initial-capital units.
   - **Equity**: `equity_curve = 1 + cumsum(net)`. PnL is additive, not compounded.

Two different metrics are both called "fitness" in the repository:
- **AutoAlpha search fitness** = |mean rank IC|. It is an IC statistic, used only for search.
- **`PerformanceMetrics.fitness`** is the WorldQuant-style formula above.

The studio reports only the **second**, because IC statistics are excluded from its metrics.

**Parity recipe** for the published `is_sharpe` (`scripts/quantcards/pool_aggregate.py::UniverseEvaluator`):
- `load_universe_matrix` for every leaf plus `close:last`, over the train window 2022-01-01 → 2026-03-31.
- Columns aligned to the masked `close:last`. Raw close from `load_matrix` (unmasked), reindexed to those columns. `Executor(validate=False)`.
- `panel × sign`, `to_positions`, `_pnl_from_weights` at cost 0, Sharpe on `gross.dropna()` at 8760.

At cost 0 this is identical to `backtest_alpha(...).metrics.sharpe`.

## 9. Integration limitations and compatibility issues

| # | Issue | Consequence for the studio |
| --- | --- | --- |
| L1 | `MatrixStore.load_matrix` **builds and writes** `cache/matrix/<f>__<freq>__<agg>.parquet` when it is missing. `monthly_membership` writes the membership cache when it is missing. | The studio adapter must check that the cache file exists **before** calling either. If it is missing, the adapter raises "data unavailable" and never builds anything. The shared dataset is never modified. |
| L2 | Only the `1h` frequency is cached. | "Simulation frequency" offers `1h` only. |
| L3 | Membership starts in 2021-07. | Simulation start ≥ 2021-07-01 and end ≤ 2026-09-29. |
| L4 | There is no string parser. | The studio implements one and proves it equivalent on all 479 stored pairs and on random trees from `quantcards.autoalpha.search_space`. |
| L5 | Numerics depend on pandas/numpy versions. The root pins `pandas>=2,<4` and the operator tests assert rank, rolling skew and kurtosis, and quantile defaults. Root `.venv` has pandas 3.0.5, numpy 2.5.1, pyarrow 25.0.0. | The backend venv pins exactly these versions. |
| L6 | `Executor` evaluates whatever matrices it is given. Columns must already be aligned. | The adapter aligns every feature to the masked `close:last` columns, as the parity recipe does. |
| L7 | There is no warm-up: rolling windows start at the simulation start, so early bars are NaN. This matches the QuantCard in-sample evaluation. | The studio documents this and adds no warm-up setting. |
| L8 | A held position with an unknown return makes that bar's PnL NaN, and NaN bars are dropped from the metrics. | This is documented, not changed. |
| L9 | Importing the repo modules writes `__pycache__` folders (gitignored) into the repo. | The backend sets `sys.dont_write_bytecode = True` before importing. |
| L10 | The repo code is only importable from the repo root (`pythonpath = ["."]`), and an editable install would write egg-info at the root. | The backend adds `QUANTCARD_REPO_ROOT` to `sys.path` at runtime instead. |
| L11 | Memory: about 214 MB per full 1h matrix (530 columns). | The adapter keeps only the universe's ever-member columns and the requested window. Capacity is set from the benchmark. |

## 10. Unresolved

- **U1**: whether the raw klines were downloaded through the futures endpoint. `Config.base_url` defaults to the spot API, while the crawl script has a `--futures` flag and the dataset README states USDT-M perpetuals. The studio states "Binance USDT-M perpetuals (per dataset README)" and does not claim more.
- **U2**: operators whose spec and code differ in an edge case. These are marked `requires_verification` in the operator registry docs; none is known at audit time.
- **U3**: whether the target backend server has a copy of `research_data/cache/matrix` (18 GB). This could not be verified without touching the server.
